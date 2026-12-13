//! Storage management: state reading, unified runtime dir, locking, and CCR persistence.

use crate::lock::acquire_sidecar_lock;
pub use crate::lock::atomic_write_file;
use crate::protocol::{GuidanceRepo, ReminderEntry};
use regex::Regex;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use sha2::{Digest, Sha256};
use std::collections::HashMap;
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

/// Snapshot of docs/tdq/state.json (read-only mirror; only tdq_state.py writes state).
#[derive(Debug, Clone, Deserialize, Serialize, Default)]
pub struct TdqState {
    pub active_request: Option<String>,
    pub lane: Option<String>,
    pub phase: Option<String>,
    pub spec_approved: Option<bool>,
    pub plan_approved: Option<bool>,
    pub quick_approved: Option<bool>,
    pub muc_gat: Option<String>,
    pub muc_qc: Option<String>,
    pub loai_request: Option<String>,
    pub spec_file: Option<String>,
    #[serde(default)]
    pub spec_sha256: Option<String>,
    #[serde(default)]
    pub spec_drifted: Option<bool>,
    pub plan_file: Option<String>,
    #[serde(default)]
    pub plan_sha256: Option<String>,
    pub implement_mode: Option<String>,
    pub implement_pause: Option<Value>,
    pub doc_lang: Option<String>,
    pub work_kind: Option<String>,
    pub domain_id: Option<String>,
    pub downgrade_locked: Option<bool>,
    #[serde(default)]
    pub archify_bo_qua: Option<Value>,
    #[serde(default)]
    pub eval_enabled: Option<Value>,
    pub plan_descriptor: Option<Value>,
    pub quick_descriptor: Option<Value>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub active_persona: Option<String>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub secondary_lenses: Vec<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub origin_domain_id: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub domain_source: Option<String>,
    pub updated_at: Option<String>,
}

/// Per-invocation read-only cache for `state.json` and `config.json` (1 disk read max each).
#[derive(Debug)]
pub struct InvocationContext {
    workspace_root: PathBuf,
    state_cache: OnceLock<Option<(Value, TdqState)>>,
    config_cache: OnceLock<Option<Value>>,
}

impl InvocationContext {
    /// Create a lazy read-only cache scoped to one hook or CLI invocation.
    pub fn new(workspace_root: &Path) -> Self {
        Self {
            workspace_root: workspace_root.to_path_buf(),
            state_cache: OnceLock::new(),
            config_cache: OnceLock::new(),
        }
    }

    /// Return the workspace root path.
    pub fn workspace_root(&self) -> &Path {
        &self.workspace_root
    }

    fn load_state_pair(&self) -> Option<&(Value, TdqState)> {
        self.state_cache
            .get_or_init(|| {
                let path = self.workspace_root.join("docs").join("tdq").join("state.json");
                let raw = fs::read_to_string(&path).ok()?;
                let val: Value = serde_json::from_str(&raw).ok()?;
                if !val.is_object() {
                    return None;
                }
                let typed: TdqState = serde_json::from_value(val.clone()).ok()?;
                Some((val, typed))
            })
            .as_ref()
    }

    /// Return cached raw JSON `Value` of `docs/tdq/state.json`.
    pub fn state_value(&self) -> Option<&Value> {
        self.load_state_pair().map(|pair| &pair.0)
    }

    /// Return cached typed `TdqState` mirror of `docs/tdq/state.json`.
    pub fn state(&self) -> Option<&TdqState> {
        self.load_state_pair().map(|pair| &pair.1)
    }

    /// Return cached raw JSON `Value` of `docs/tdq/config.json`.
    pub fn config_value(&self) -> Option<&Value> {
        self.config_cache
            .get_or_init(|| {
                let path = self.workspace_root.join("docs").join("tdq").join("config.json");
                let raw = fs::read_to_string(&path).ok()?;
                let val: Value = serde_json::from_str(&raw).ok()?;
                if val.is_object() {
                    Some(val)
                } else {
                    None
                }
            })
            .as_ref()
    }
}

/// Read docs/tdq/state.json safely (read-only, never writes to state.json).
pub fn read_tdq_state(workspace_root: &Path) -> Option<TdqState> {
    let state_path = workspace_root.join("docs").join("tdq").join("state.json");
    let content = fs::read_to_string(&state_path).ok()?;
    serde_json::from_str(&content).ok()
}

/// Return normalized phase or `"idle"` when missing/invalid.
pub fn effective_phase(state: &TdqState) -> &str {
    match state.phase.as_deref().unwrap_or("idle") {
        p @ ("idle" | "analyze" | "spec" | "plan" | "mode" | "implement" | "qc" | "report") => p,
        _ => "idle",
    }
}

/// Hash document content starting at the first `## ` heading (matching `sha256_noi_dung`).
pub fn sha256_noi_dung_str(raw: &str) -> String {
    let norm = raw.replace("\r\n", "\n");
    let mut offset = 0usize;
    let mut found = false;
    for line in norm.split_inclusive('\n') {
        if line.starts_with("## ") {
            found = true;
            break;
        }
        offset += line.len();
    }
    let slice = if found { &norm.as_bytes()[offset..] } else { norm.as_bytes() };
    format!("{:x}", Sha256::digest(slice))
}

/// Return true when a non-fenced heading starts a `## QC vòng <N>` / `## QC round <N>` block.
pub fn is_qc_round_heading(line: &str) -> bool {
    let Some(rest) = line.strip_prefix("## ") else {
        return false;
    };
    let lower = rest.trim_start().to_lowercase();
    let Some(after_qc) = lower.strip_prefix("qc") else {
        return false;
    };
    if !after_qc.starts_with(char::is_whitespace) {
        return false;
    }
    let after_sp = after_qc.trim_start();
    for kw in ["vòng", "vong", "round"] {
        if let Some(after_kw) = after_sp.strip_prefix(kw) {
            if after_kw.starts_with(char::is_whitespace) {
                let tail = after_kw.trim_start();
                let digits = tail.bytes().take_while(|b| b.is_ascii_digit()).count();
                if digits > 0 {
                    let next = tail[digits..].chars().next();
                    return next.is_none_or(|c| !c.is_alphanumeric());
                }
            }
        }
    }
    false
}

fn normalize_plan_checkbox_line(line: &str) -> String {
    let trimmed = line.trim_start_matches([' ', '\t']);
    let indent_len = line.len() - trimmed.len();
    let indent = &line[..indent_len];
    let Some(after_bullet) = trimmed
        .strip_prefix("- ")
        .or_else(|| trimmed.strip_prefix("* "))
    else {
        return line.to_string();
    };
    let bullet_char = &trimmed[..2];
    let after_ws = after_bullet.trim_start_matches([' ', '\t']);
    let bytes = after_ws.as_bytes();
    if bytes.len() >= 3
        && bytes[0] == b'['
        && matches!(bytes[1], b' ' | b'~' | b'x' | b'X' | b'>')
        && bytes[2] == b']'
        && (bytes.len() == 3 || matches!(bytes[3], b' ' | b'\t'))
    {
        return format!("{}{}[.]{}", indent, bullet_char, &after_ws[3..]);
    }
    line.to_string()
}

fn step_fence_state(fence: Option<char>, line: &str) -> (Option<char>, bool) {
    let trimmed = line.trim_start();
    let marker = if trimmed.starts_with("```") {
        Some('`')
    } else if trimmed.starts_with("~~~") {
        Some('~')
    } else {
        None
    };
    match (fence, marker) {
        (None, Some(ch)) => (Some(ch), true),
        (Some(prev), Some(ch)) if prev == ch => (None, true),
        (prev, _) => (prev, prev.is_some()),
    }
}

fn collapse_canonical_lines(kept: Vec<(String, bool)>) -> String {
    let mut out: Vec<String> = Vec::new();
    let mut prev_blank = false;
    for (line, in_fence) in kept {
        if !in_fence && line.trim().is_empty() {
            if !out.is_empty() && !prev_blank {
                out.push(String::new());
            }
            prev_blank = true;
            continue;
        }
        prev_blank = false;
        out.push(line);
    }
    while out.last().is_some_and(|l| l.trim().is_empty()) {
        out.pop();
    }
    if out.is_empty() {
        String::new()
    } else {
        format!("{}\n", out.join("\n"))
    }
}

/// Canonical plan SHA-256 normalizing checkbox states (`[.]`) and stripping `## QC vòng <N>` blocks.
pub fn canonical_plan_sha256_str(raw: &str) -> String {
    let norm = raw.replace("\r\n", "\n").replace('\r', "\n");
    let lines: Vec<&str> = norm.lines().collect();
    let start = lines.iter().position(|l| l.starts_with("## ")).unwrap_or(0);
    let mut kept: Vec<(String, bool)> = Vec::new();
    let mut fence: Option<char> = None;
    let mut skipping_qc = false;
    for &line in &lines[start..] {
        let (next_fence, in_fence) = step_fence_state(fence, line);
        let toggled = next_fence != fence;
        fence = next_fence;
        if !in_fence && !toggled && line.starts_with("## ") {
            skipping_qc = is_qc_round_heading(line);
        }
        if skipping_qc {
            continue;
        }
        let body = if in_fence || toggled {
            line.to_string()
        } else {
            normalize_plan_checkbox_line(line)
        };
        kept.push((body, in_fence || toggled));
    }
    let canonical = collapse_canonical_lines(kept);
    format!("{:x}", Sha256::digest(canonical.as_bytes()))
}

/// Compute `canonical_plan_sha256_str` from a plan file on disk.
pub fn canonical_plan_sha256(path: &Path) -> std::io::Result<String> {
    let raw = fs::read_to_string(path)?;
    Ok(canonical_plan_sha256_str(&raw))
}

fn resolve_state_doc_path(workspace_root: &Path, rel: &str) -> PathBuf {
    let p = Path::new(rel);
    if p.is_absolute() {
        p.to_path_buf()
    } else {
        workspace_root.join(p)
    }
}

/// Return true when approved spec content on disk drifted from stored `spec_sha256`.
pub fn is_spec_drifted(state: &TdqState, workspace_root: Option<&Path>) -> bool {
    if state.spec_drifted == Some(true) {
        return true;
    }
    if state.spec_approved != Some(true) {
        return false;
    }
    let (Some(root), Some(rel), Some(sha)) = (
        workspace_root,
        state.spec_file.as_deref().map(str::trim).filter(|s| !s.is_empty()),
        state.spec_sha256.as_deref().map(str::trim).filter(|s| !s.is_empty()),
    ) else {
        return false;
    };
    let path = resolve_state_doc_path(root, rel);
    fs::read_to_string(&path)
        .map(|txt| sha256_noi_dung_str(&txt) != sha)
        .unwrap_or(true)
}

/// Return true when approved plan structure on disk drifted from canonical `plan_sha256`.
pub fn is_plan_drifted(state: &TdqState, workspace_root: Option<&Path>) -> bool {
    if state.plan_approved != Some(true) {
        return false;
    }
    let (Some(root), Some(rel), Some(sha)) = (
        workspace_root,
        state.plan_file.as_deref().map(str::trim).filter(|s| !s.is_empty()),
        state.plan_sha256.as_deref().map(str::trim).filter(|s| !s.is_empty()),
    ) else {
        return false;
    };
    let path = resolve_state_doc_path(root, rel);
    canonical_plan_sha256(&path)
        .map(|actual| actual != sha)
        .unwrap_or(true)
}

/// Return missing or drifted approval gate, checking disk hashes when `workspace_root` is given.
pub fn cong_dang_cho_with_cwd(state: &TdqState, workspace_root: Option<&Path>) -> Option<&'static str> {
    let lane = state.lane.as_deref();
    match lane {
        Some("quick") => (state.quick_approved != Some(true)).then_some("quick"),
        Some("full") => {
            if state.spec_approved != Some(true) || is_spec_drifted(state, workspace_root) {
                Some("spec")
            } else if state.plan_approved != Some(true) || is_plan_drifted(state, workspace_root) {
                Some("plan")
            } else if effective_phase(state) == "mode"
                && state.implement_mode.as_deref().map(str::trim).unwrap_or("").is_empty()
            {
                Some("mode")
            } else {
                None
            }
        }
        _ => {
            if state.spec_approved != Some(true) || is_spec_drifted(state, workspace_root) {
                Some("spec")
            } else if state.plan_approved != Some(true) || is_plan_drifted(state, workspace_root) {
                Some("plan")
            } else if state.quick_approved != Some(true) {
                Some("quick")
            } else {
                None
            }
        }
    }
}

/// Return the missing approval gate for the active lane, mirroring `tdq_state.cong_dang_cho`.
pub fn cong_dang_cho(state: &TdqState) -> Option<&'static str> {
    cong_dang_cho_with_cwd(state, None)
}

/// Compute canonical runtime directory (`docs/tdq/.tdq-runtime/`) without creating it on disk.
pub fn runtime_dir_path(workspace_root: &Path) -> PathBuf {
    workspace_root.join("docs").join("tdq").join(".tdq-runtime")
}

/// Ensure and return the single canonical runtime directory (`docs/tdq/.tdq-runtime/`).
pub fn get_runtime_dir(workspace_root: &Path) -> PathBuf {
    let dir = runtime_dir_path(workspace_root);
    let _ = fs::create_dir_all(&dir);
    dir
}

/// Resolve Antigravity persistent setup-state dir matching `tdq_setup_state.resolve_plugin_data_dir`.
pub fn resolve_setup_state_dir_with(
    state_dir_env: Option<&str>,
    khong_cham_may: Option<&str>,
    plugin_data: Option<&str>,
    gemini_cfg: Option<&str>,
    home_dir: Option<&Path>,
) -> Option<PathBuf> {
    if let Some(dir) = state_dir_env.map(str::trim).filter(|s| !s.is_empty()) {
        return Some(PathBuf::from(dir));
    }
    let no_touch = khong_cham_may.map(str::trim) == Some("1");
    if !no_touch {
        if let Some(pd) = plugin_data.map(str::trim).filter(|s| !s.is_empty()) {
            return Some(PathBuf::from(pd));
        }
    }
    if let Some(cfg) = gemini_cfg.map(str::trim).filter(|s| !s.is_empty()) {
        let p = PathBuf::from(cfg);
        let base = if p.file_name().and_then(|n| n.to_str()) == Some("config") {
            p.parent().unwrap_or(&p).to_path_buf()
        } else {
            p
        };
        return Some(
            base.join("antigravity")
                .join("plugin_data")
                .join("tdq-workflow-agy"),
        );
    }
    home_dir.map(|h| {
        h.join(".gemini")
            .join("antigravity")
            .join("plugin_data")
            .join("tdq-workflow-agy")
    })
}

/// O(1) stat check for `setup-pending.flag` without touching disk if absent.
pub fn setup_pending_flag_exists() -> bool {
    let state_env = std::env::var("TDQ_SETUP_STATE_DIR").ok();
    let no_touch = std::env::var("TDQ_KHONG_CHAM_MAY").ok();
    let plugin_data = std::env::var("PLUGIN_DATA").ok();
    let gemini_cfg = std::env::var("GEMINI_CONFIG_DIR").ok();
    let home = std::env::var_os("HOME")
        .filter(|v| !v.is_empty())
        .or_else(|| std::env::var_os("USERPROFILE").filter(|v| !v.is_empty()))
        .map(PathBuf::from);
    resolve_setup_state_dir_with(
        state_env.as_deref(),
        no_touch.as_deref(),
        plugin_data.as_deref(),
        gemini_cfg.as_deref(),
        home.as_deref(),
    )
    .map(|dir| dir.join("setup-pending.flag").is_file())
    .unwrap_or(false)
}

/// Return canonical `turns-<sid>.jsonl` path inside `docs/tdq/.tdq-runtime/`.
pub fn shard_turn_path(workspace_root: &Path, sid: &str) -> PathBuf {
    runtime_dir_path(workspace_root).join(format!("turns-{}.jsonl", sid))
}

/// Return canonical `pending-reminders-<sid>.jsonl` path inside `docs/tdq/.tdq-runtime/`.
pub fn pending_reminders_path(workspace_root: &Path, sid: &str) -> PathBuf {
    runtime_dir_path(workspace_root).join(format!("pending-reminders-{}.jsonl", sid))
}

/// Return ISO timestamp seconds string from Unix epoch without external crates.
pub fn now_iso_utc() -> String {
    let secs = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs();
    let days = (secs / 86_400) as i64;
    let rem = secs % 86_400;
    let (y, m, d) = civil_from_days(days);
    format!(
        "{:04}-{:02}-{:02}T{:02}:{:02}:{:02}Z",
        y,
        m,
        d,
        rem / 3_600,
        (rem % 3_600) / 60,
        rem % 60
    )
}

fn civil_from_days(z: i64) -> (i64, u32, u32) {
    let z = z + 719_468;
    let era = if z >= 0 { z } else { z - 146_096 } / 146_097;
    let doe = (z - era * 146_097) as u64;
    let yoe = (doe - doe / 1_460 + doe / 36_524 - doe / 146_096) / 365;
    let y = (yoe as i64) + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    (y + if m <= 2 { 1 } else { 0 }, m as u32, d as u32)
}

/// Parse ISO-8601 UTC timestamp (`YYYY-MM-DDTHH:MM:SSZ`) into Unix epoch seconds.
pub fn parse_iso_utc_epoch(raw: &str) -> Option<u64> {
    let s = raw.trim();
    if s.len() < 19 || !s.is_ascii() {
        return None;
    }
    let b = s.as_bytes();
    if b[4] != b'-' || b[7] != b'-' || (b[10] != b'T' && b[10] != b' ') || b[13] != b':' || b[16] != b':' {
        return None;
    }
    let y = s[0..4].parse::<i64>().ok()?;
    let m = s[5..7].parse::<u32>().ok()?;
    let d = s[8..10].parse::<u32>().ok()?;
    let hh = s[11..13].parse::<u64>().ok()?;
    let mm = s[14..16].parse::<u64>().ok()?;
    let ss = s[17..19].parse::<u64>().ok()?;
    if !(1..=12).contains(&m) || !(1..=31).contains(&d) || hh > 23 || mm > 59 || ss > 59 {
        return None;
    }
    let y_adj = y - i64::from(m <= 2);
    let era = if y_adj >= 0 { y_adj } else { y_adj - 399 } / 400;
    let yoe = (y_adj - era * 400) as u64;
    let doy = (153 * u64::from(if m > 2 { m - 3 } else { m + 9 }) + 2) / 5 + u64::from(d) - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    let days = era * 146_097 + doe as i64 - 719_468;
    if days < 0 {
        return None;
    }
    Some((days as u64) * 86_400 + hh * 3_600 + mm * 60 + ss)
}

/// Stashed UI question metadata captured at `PreToolUse` for Antigravity `transcriptPath` bridge.
#[derive(Debug, Clone, Serialize, Deserialize, Default, PartialEq)]
pub struct PendingUiCall {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub step_idx: Option<i64>,
    #[serde(default)]
    pub tool_call_id: String,
    #[serde(default)]
    pub tool_name: String,
    #[serde(default)]
    pub questions: Vec<Value>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub pending_gate: Option<String>,
    #[serde(default)]
    pub captured_at: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub transcript_path: Option<String>,
}

/// Per-session turn-meta JSON shared with `_common.py` (`turn-meta-<sid>.json`).
#[derive(Debug, Clone, Serialize, Deserialize, Default, PartialEq)]
pub struct TurnMeta {
    #[serde(default)]
    pub last_user_sig: String,
    #[serde(default)]
    pub turn_closed: bool,
    #[serde(default)]
    pub prompt_sha: String,
    #[serde(default)]
    pub phase_anchor: String,
    #[serde(default)]
    pub mode: String,
    #[serde(default)]
    pub git_grants: Vec<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub pending_ui_call: Option<PendingUiCall>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub active_hat_req: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub active_hat_key: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub active_lens_sig: Option<String>,
    #[serde(default)]
    pub analyze_chat_turns: u32,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub last_analyze_stop_ts: Option<String>,
    #[serde(default)]
    pub analyze_chat_wait_sec: f64,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub analyze_request_slug: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub consult_probes_sig: Option<String>,
}

/// Read up to 3 concise domain diagnostic probes from `.tdq-runtime/domain-probes.json` (<= 280 chars).
pub fn read_runtime_probes_summary(workspace_root: &Path) -> Option<String> {
    let path = workspace_root.join("docs").join("tdq").join(".tdq-runtime").join("domain-probes.json");
    let raw = fs::read_to_string(path).ok()?;
    let val: serde_json::Value = serde_json::from_str(&raw).ok()?;
    let arr = val.get("probes")?.as_array()?;
    let items: Vec<&str> = arr.iter().filter_map(|v| v.as_str()).map(str::trim).filter(|s| !s.is_empty()).take(3).collect();
    if items.is_empty() {
        return None;
    }
    let joined = items.join("; ");
    let mut out = String::new();
    for ch in joined.chars() {
        if out.len() + ch.len_utf8() > 277 {
            out.push_str("...");
            break;
        }
        out.push(ch);
    }
    Some(out)
}

/// Aggregate plain-chat interview turns and wait seconds across all `turn-meta-*.json` for `slug`.
pub fn sum_analyze_chat_stats(workspace_root: &Path, slug: &str) -> (u32, f64) {
    let rt_dir = workspace_root.join("docs").join("tdq").join(".tdq-runtime");
    let Ok(entries) = fs::read_dir(&rt_dir) else {
        return (0, 0.0);
    };
    let (mut turns, mut wait_sec) = (0u32, 0.0f64);
    for entry in entries.flatten() {
        let name = entry.file_name();
        let n = name.to_string_lossy();
        if !n.starts_with("turn-meta-") || !n.ends_with(".json") {
            continue;
        }
        let Ok(raw) = fs::read_to_string(entry.path()) else { continue };
        let Ok(meta) = serde_json::from_str::<TurnMeta>(&raw) else { continue };
        if meta.analyze_request_slug.as_deref() == Some(slug) {
            turns = turns.saturating_add(meta.analyze_chat_turns);
            if meta.analyze_chat_wait_sec.is_finite() && meta.analyze_chat_wait_sec > 0.0 {
                wait_sec += meta.analyze_chat_wait_sec;
            }
        }
    }
    (turns, wait_sec)
}

/// Compute active Two-Hat consulting vs execution posture from TDQ state.
pub fn compute_hat(state: &TdqState) -> &'static str {
    if matches!(effective_phase(state), "analyze" | "spec") || cong_dang_cho(state).is_some() {
        "CONSULT"
    } else {
        "GON"
    }
}

/// Render `<domain>` or `<domain>:<persona>` active expert lens identifier.
pub fn format_active_lens(state: &TdqState) -> String {
    let domain = state
        .domain_id
        .as_deref()
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or("code-build");
    let persona = state
        .active_persona
        .as_deref()
        .map(str::trim)
        .filter(|s| !s.is_empty());
    match persona {
        Some(p) if !p.eq_ignore_ascii_case(domain) => format!("{}:{}", domain, p),
        _ => domain.to_string(),
    }
}

/// Build latch comparison signature including domain, persona, and secondary lenses.
pub fn active_lens_sig(state: &TdqState) -> String {
    let base = format_active_lens(state);
    let secs: Vec<&str> = state
        .secondary_lenses
        .iter()
        .map(|s| s.trim())
        .filter(|s| !s.is_empty())
        .collect();
    if secs.is_empty() {
        base
    } else {
        format!("{}|{}", base, secs.join(","))
    }
}

fn expand_home_with<F: Fn(&str) -> Option<String>>(raw: &str, get_env: &F) -> PathBuf {
    let home = if cfg!(windows) {
        get_env("USERPROFILE").or_else(|| get_env("HOME"))
    } else {
        get_env("HOME").or_else(|| get_env("USERPROFILE"))
    }
    .map(|s| s.trim().to_string())
    .filter(|s| !s.is_empty());
    if raw == "~" {
        if let Some(h) = home {
            return PathBuf::from(h);
        }
    } else if let Some(rest) = raw.strip_prefix("~/").or_else(|| raw.strip_prefix("~\\")) {
        if let Some(h) = home {
            return PathBuf::from(h).join(rest);
        }
    }
    PathBuf::from(raw)
}

/// Resolve TDQ long-term user memory directory with explicit env lookup closure.
pub fn resolve_memory_home_with<F: Fn(&str) -> Option<String>>(get_env: F) -> Option<PathBuf> {
    if let Some(explicit) = get_env("TDQ_MEMORY_DIR")
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty())
    {
        return Some(expand_home_with(&explicit, &get_env));
    }
    if get_env("TDQ_KHONG_CHAM_MAY").is_some_and(|v| v.trim() == "1") {
        return None;
    }
    if let Some(cfg) = get_env("GEMINI_CONFIG_DIR")
        .map(|s| s.trim().trim_end_matches(['/', '\\']).to_string())
        .filter(|s| !s.is_empty())
    {
        let base = expand_home_with(&cfg, &get_env);
        let root = if base
            .file_name()
            .and_then(|n| n.to_str())
            .is_some_and(|n| n.eq_ignore_ascii_case("config"))
        {
            base.parent().map(Path::to_path_buf).unwrap_or(base)
        } else {
            base
        };
        return Some(root.join("tdq-memory"));
    }
    let home = if cfg!(windows) {
        get_env("USERPROFILE").or_else(|| get_env("HOME"))
    } else {
        get_env("HOME").or_else(|| get_env("USERPROFILE"))
    }
    .map(|s| s.trim().to_string())
    .filter(|s| !s.is_empty())?;
    Some(PathBuf::from(home).join(".gemini").join("tdq-memory"))
}

/// Resolve TDQ long-term user memory directory using process environment variables.
pub fn resolve_memory_home() -> Option<PathBuf> {
    resolve_memory_home_with(|k| std::env::var(k).ok())
}

/// Per-session weighted burden checkpoint (`checkpoint-<sid>.json`).
#[derive(Debug, Clone, Serialize, Deserialize, Default, PartialEq)]
pub struct BurdenCheckpoint {
    #[serde(default)]
    pub score: u32,
    #[serde(default)]
    pub reminded_at_score: u32,
}

pub fn burden_checkpoint_path(workspace_root: &Path, sid: &str) -> PathBuf {
    runtime_dir_path(workspace_root).join(format!("checkpoint-{}.json", sid))
}

fn is_investigate_implement_active(workspace_root: &Path) -> bool {
    let spath = workspace_root.join("docs").join("tdq").join("state.json");
    let Ok(raw) = fs::read_to_string(&spath) else {
        return false;
    };
    if !raw.contains("investigate") {
        return false;
    }
    let Some(state) = read_tdq_state(workspace_root) else {
        return false;
    };
    state.work_kind.as_deref() == Some("investigate") && effective_phase(&state) == "implement"
}

/// Reset weighted burden score for `sid` (on artifact shard write or `evidence add/merge`).
pub fn reset_burden_checkpoint(workspace_root: &Path, sid: &str) {
    if sid.trim().is_empty() {
        return;
    }
    let cpath = burden_checkpoint_path(workspace_root, sid);
    if !cpath.exists() {
        return;
    }
    let _guard = acquire_sidecar_lock(&cpath, Duration::from_millis(200));
    let zero = BurdenCheckpoint::default();
    if let Ok(bytes) = serde_json::to_vec(&zero) {
        let _ = atomic_write_file(&cpath, &bytes);
    }
}

/// Increment weighted burden points for `sid`; queue `[TDQ:DOC]` once when `score >= 40`.
pub fn maybe_bump_burden(workspace_root: &Path, sid: &str, points: u32) {
    if points == 0 || sid.trim().is_empty() || !is_investigate_implement_active(workspace_root) {
        return;
    }
    let cpath = burden_checkpoint_path(workspace_root, sid);
    let Ok(_guard) = acquire_sidecar_lock(&cpath, Duration::from_millis(200)) else {
        return;
    };
    let mut cp: BurdenCheckpoint = fs::read_to_string(&cpath)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default();
    cp.score = cp.score.saturating_add(points);
    if cp.score >= 40 && cp.reminded_at_score < 40 {
        cp.reminded_at_score = cp.score;
        let detail = format!(
            "Investigate burden={}pts >= 40 — write checkpoint into shard or evidence add.",
            cp.score
        );
        if queue_pending_reminder(workspace_root, sid, "DOC", &detail) {
            append_turn_row(
                workspace_root,
                sid,
                &serde_json::json!({
                    "ts": now_iso_utc(),
                    "kind": "remind",
                    "event": "remind",
                    "session": sid,
                    "code": "DOC",
                    "source_event": "PreToolUse",
                }),
            );
        }
    }
    if let Ok(bytes) = serde_json::to_vec(&cp) {
        let _ = atomic_write_file(&cpath, &bytes);
    }
    if std::env::var("TDQ_LOG").as_deref() != Ok("0") {
        eprintln!(
            "[{}] tdq-dispatch: burden sid={} score={}",
            now_iso_utc(),
            sid,
            cp.score
        );
    }
}

/// Return path to canonical `turn-meta-<sid>.json` inside `docs/tdq/.tdq-runtime/`.
pub fn turn_meta_path(workspace_root: &Path, sid: &str) -> PathBuf {
    get_runtime_dir(workspace_root).join(format!("turn-meta-{}.json", sid))
}

/// Return path to canonical search ledger (`docs/tdq/.tdq-search.jsonl`).
pub fn search_ledger_path(workspace_root: &Path) -> PathBuf {
    workspace_root
        .join("docs")
        .join("tdq")
        .join(".tdq-search.jsonl")
}

/// Return path to canonical read ledger (`docs/tdq/.tdq-read.jsonl`).
pub fn read_ledger_path(workspace_root: &Path) -> PathBuf {
    workspace_root
        .join("docs")
        .join("tdq")
        .join(".tdq-read.jsonl")
}

/// Return current Unix epoch seconds as f64 matching Python `time.time()`.
pub fn unix_timestamp_f64() -> f64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs_f64()
}

/// Compute ledger scope key (`yc:<req>` or `phien:<sid>`) mirroring `search_observe.khoa_hien_tai`.
pub fn khoa_hien_tai(state: Option<&TdqState>, sid: &str) -> String {
    if let Some(st) = state {
        if effective_phase(st) != "idle" {
            if let Some(ref req) = st.active_request {
                if !req.trim().is_empty() {
                    return format!("yc:{}", req);
                }
            }
        }
    }
    format!("phien:{}", sid)
}

fn parse_tz_offset_secs(iso: &str) -> i64 {
    let b = iso.trim().as_bytes();
    if b.len() < 6 {
        return 0;
    }
    let tail = &b[b.len() - 6..];
    let sign = match tail[0] {
        b'+' => 1_i64,
        b'-' => -1_i64,
        _ => return 0,
    };
    if tail[3] != b':' {
        return 0;
    }
    let hh = std::str::from_utf8(&tail[1..3])
        .ok()
        .and_then(|s| s.parse::<i64>().ok());
    let mm = std::str::from_utf8(&tail[4..6])
        .ok()
        .and_then(|s| s.parse::<i64>().ok());
    match (hh, mm) {
        (Some(h), Some(m)) if h <= 14 && m < 60 => sign * (h * 3600 + m * 60),
        _ => 0,
    }
}

/// Compute today's `docs/workinglog/YYYY-MM-DD.md` path honoring state `updated_at` TZ offset.
pub fn today_log_rel_for_state(state: Option<&TdqState>) -> String {
    let secs = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs() as i64;
    let offset = state
        .and_then(|s| s.updated_at.as_deref())
        .map(parse_tz_offset_secs)
        .unwrap_or(0);
    let local_days = (secs + offset).max(0) / 86_400;
    let (y, m, d) = civil_from_days(local_days);
    format!("docs/workinglog/{:04}-{:02}-{:02}.md", y, m, d)
}

/// Append one JSON row to `turns-<sid>.jsonl` fail-open under sidecar lock.
pub fn append_turn_row(workspace_root: &Path, sid: &str, row: &Value) {
    let path = shard_turn_path(workspace_root, sid);
    let _ = append_jsonl_record(&path, row);
}

/// Read `docs/tdq/.tdq-runtime/turn-meta-<sid>.json` fail-open.
pub fn read_turn_meta(workspace_root: &Path, sid: &str) -> Option<TurnMeta> {
    let path = runtime_dir_path(workspace_root).join(format!("turn-meta-{}.json", sid));
    let content = fs::read_to_string(&path).ok()?;
    serde_json::from_str(&content).ok()
}

/// Persist `docs/tdq/.tdq-runtime/turn-meta-<sid>.json` under sidecar lock.
pub fn write_turn_meta(workspace_root: &Path, sid: &str, meta: &TurnMeta) -> Result<(), String> {
    let path = get_runtime_dir(workspace_root).join(format!("turn-meta-{}.json", sid));
    let _guard = acquire_sidecar_lock(&path, Duration::from_millis(200))?;
    let data = serde_json::to_vec(meta).map_err(|e| e.to_string())?;
    atomic_write_file(&path, &data).map_err(|e| e.to_string())
}

/// Mark `turn_closed = true` in `turn-meta-<sid>.json` matching `_common.mark_turn_closed`.
pub fn mark_turn_closed(workspace_root: &Path, sid: &str) {
    if sid.trim().is_empty() {
        return;
    }
    let mut meta = read_turn_meta(workspace_root, sid).unwrap_or_default();
    if meta.turn_closed && meta.git_grants.is_empty() && meta.pending_ui_call.is_none() {
        return;
    }
    meta.turn_closed = true;
    meta.git_grants.clear();
    meta.pending_ui_call = None;
    let _ = write_turn_meta(workspace_root, sid, &meta);
}

/// Subagent registration entry inside `sessions.json`.
#[derive(Debug, Clone, Deserialize, Default)]
pub struct SessionRoleRecord {
    #[serde(default)]
    pub role: String,
    #[serde(default)]
    pub task: String,
}

/// Look up subagent role registered in `docs/tdq/.tdq-runtime/sessions.json`.
pub fn read_sessions_role(workspace_root: &Path, sid: &str) -> Option<SessionRoleRecord> {
    let path = runtime_dir_path(workspace_root).join("sessions.json");
    let content = fs::read_to_string(&path).ok()?;
    let map: HashMap<String, SessionRoleRecord> = serde_json::from_str(&content).ok()?;
    map.get(sid).cloned()
}

/// Persist subagent role into `docs/tdq/.tdq-runtime/sessions.json` (write-once per `sid`).
pub fn register_sessions_role(workspace_root: &Path, sid: &str, role: &str, task: &str) {
    if sid.trim().is_empty() || role.trim().is_empty() {
        return;
    }
    let path = get_runtime_dir(workspace_root).join("sessions.json");
    let _guard = acquire_sidecar_lock(&path, Duration::from_millis(200));
    let mut map: serde_json::Map<String, Value> = fs::read_to_string(&path)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default();
    if map.contains_key(sid) {
        return;
    }
    map.insert(
        sid.to_string(),
        serde_json::json!({
            "role": role,
            "task": task,
            "at": unix_timestamp_f64(),
        }),
    );
    if let Ok(data) = serde_json::to_vec_pretty(&map) {
        let _ = atomic_write_file(&path, &data);
    }
}

/// Task checkbox state mirroring `tdq_state.plan_tick_state()`.
#[derive(Debug, Clone, Default)]
pub struct PlanTickState {
    pub exists: bool,
    pub total: usize,
    pub doing_count: usize,
    pub dispatched_count: usize,
    pub done_count: usize,
    pub dod_total: usize,
    pub dod_done_count: usize,
    pub sha: String,
}

impl PlanTickState {
    pub fn has_doing(&self) -> bool {
        self.doing_count > 0 || self.dispatched_count > 0
    }

    pub fn all_done(&self) -> bool {
        self.total > 0 && self.done_count == self.total
    }
}

/// Parse a task checkbox line matching `^\s*-\s*\[( |~|x|>)\]\s*\*\*([A-Za-z][A-Za-z0-9.]*)\*\*` without Regex.
pub fn parse_task_checkbox(line: &str) -> Option<char> {
    let after_dash = line.trim_start().strip_prefix('-')?;
    let rest = after_dash.trim_start().as_bytes();
    if rest.len() < 3 || rest[0] != b'[' || rest[2] != b']' {
        return None;
    }
    let mark = match rest[1] {
        b' ' | b'~' | b'x' | b'>' => rest[1] as char,
        _ => return None,
    };
    let after_bold = std::str::from_utf8(&rest[3..]).ok()?.trim_start().strip_prefix("**")?.as_bytes();
    if after_bold.is_empty() || !after_bold[0].is_ascii_alphabetic() {
        return None;
    }
    let mut i = 1;
    while i < after_bold.len() && (after_bold[i].is_ascii_alphanumeric() || after_bold[i] == b'.') {
        i += 1;
    }
    if after_bold.get(i..i + 2) == Some(b"**") {
        Some(mark)
    } else {
        None
    }
}

/// Parse a DoD Q-checkbox line matching `- [ ] Q1 ...` or `- [ ] **Q1** ...` without Regex.
pub fn parse_dod_q_checkbox(line: &str) -> Option<char> {
    let after_dash = line.trim_start().strip_prefix('-')?;
    let rest = after_dash.trim_start().as_bytes();
    if rest.len() < 3 || rest[0] != b'[' || rest[2] != b']' {
        return None;
    }
    let mark = match rest[1] {
        b' ' | b'~' | b'x' | b'>' => rest[1] as char,
        _ => return None,
    };
    let tail = std::str::from_utf8(&rest[3..]).ok()?;
    if !tail.chars().next().is_some_and(char::is_whitespace) {
        return None;
    }
    let after_box = tail.trim_start();
    if let Some(bold_inner) = after_box.strip_prefix("**") {
        let end = bold_inner.find("**")?;
        let label = &bold_inner[..end];
        let valid = label.starts_with('Q')
            && label.len() >= 2
            && label[1..].bytes().all(|b| b.is_ascii_digit());
        return valid.then_some(mark);
    }
    let after_q = after_box.strip_prefix('Q')?;
    let digits_len = after_q.bytes().take_while(|b| b.is_ascii_digit()).count();
    if digits_len == 0 {
        return None;
    }
    let after_digits = after_q[digits_len..].chars().next();
    if after_digits.is_some_and(|c| c.is_ascii_alphanumeric() || c == '_') {
        return None;
    }
    Some(mark)
}

/// Inspect active plan file checkboxes and SHA-256 hash.
pub fn read_plan_tick_state(workspace_root: &Path, state: &TdqState) -> PlanTickState {
    let rel_or_abs = match state.plan_file.as_deref() {
        Some(p) if !p.trim().is_empty() => PathBuf::from(p),
        _ => match state.active_request.as_deref() {
            Some(req) if !req.trim().is_empty() => {
                PathBuf::from("docs").join("tdq").join("plan").join(format!("{}.md", req))
            }
            _ => return PlanTickState::default(),
        },
    };
    let plan_path = if rel_or_abs.is_absolute() {
        rel_or_abs
    } else {
        workspace_root.join(rel_or_abs)
    };
    let Ok(bytes) = fs::read(&plan_path) else {
        return PlanTickState::default();
    };
    let sha = format!("{:x}", Sha256::digest(&bytes));
    let content = String::from_utf8_lossy(&bytes);
    let (mut total, mut doing_count, mut dispatched_count, mut done_count) = (0, 0, 0, 0);
    let (mut dod_total, mut dod_done_count) = (0, 0);
    for line in content.lines() {
        if let Some(mark) = parse_dod_q_checkbox(line) {
            dod_total += 1;
            if mark == 'x' {
                dod_done_count += 1;
            }
        } else if let Some(mark) = parse_task_checkbox(line) {
            total += 1;
            match mark {
                '~' => doing_count += 1,
                '>' => dispatched_count += 1,
                'x' => done_count += 1,
                _ => {}
            }
        }
    }
    PlanTickState {
        exists: true,
        total,
        doing_count,
        dispatched_count,
        done_count,
        dod_total,
        dod_done_count,
        sha,
    }
}

/// Read JSONL rows from `turns-<sid>.jsonl` fail-open.
pub fn read_turn_rows(workspace_root: &Path, sid: &str) -> Vec<Value> {
    let path = shard_turn_path(workspace_root, sid);
    let Ok(content) = fs::read_to_string(&path) else {
        return Vec::new();
    };
    content
        .lines()
        .filter_map(|line| {
            let trimmed = line.trim();
            if trimmed.is_empty() {
                None
            } else {
                serde_json::from_str::<Value>(trimmed).ok()
            }
        })
        .collect()
}

/// Count source `code_edit` observations for a given `plan_sha` in the current turn.
pub fn count_code_edits_for_sha(workspace_root: &Path, sid: &str, plan_sha: &str) -> usize {
    read_turn_rows(workspace_root, sid)
        .iter()
        .filter(|row| {
            row.get("kind").and_then(|v| v.as_str()) == Some("observe")
                && row.get("event").and_then(|v| v.as_str()) == Some("code_edit")
                && row.get("plan_sha").and_then(|v| v.as_str()) == Some(plan_sha)
        })
        .count()
}

/// Return true if reminder `code` was already recorded in `turns-<sid>.jsonl`.
pub fn already_reminded(workspace_root: &Path, sid: &str, code: &str) -> bool {
    let clean = code
        .trim()
        .trim_start_matches("[TDQ:")
        .trim_end_matches(']')
        .to_ascii_uppercase();
    read_turn_rows(workspace_root, sid).iter().any(|row| {
        let is_remind = row.get("kind").and_then(|v| v.as_str()) == Some("remind")
            || row.get("event").and_then(|v| v.as_str()) == Some("remind");
        if !is_remind {
            return false;
        }
        let row_code = row
            .get("code")
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim()
            .trim_start_matches("[TDQ:")
            .trim_end_matches(']')
            .to_ascii_uppercase();
        row_code == clean
    })
}

/// Queue a deduplicated dual-channel reminder into `pending-reminders-<sid>.jsonl`.
pub fn queue_pending_reminder(workspace_root: &Path, sid: &str, code: &str, detail: &str) -> bool {
    let qpath = pending_reminders_path(workspace_root, sid);
    let Ok(_guard) = acquire_sidecar_lock(&qpath, Duration::from_millis(200)) else {
        return false;
    };
    let entry = GuidanceRepo::build_reminder_entry(code, detail);
    if let Ok(existing) = fs::read_to_string(&qpath) {
        for line in existing.lines() {
            if let Ok(prev) = serde_json::from_str::<ReminderEntry>(line) {
                if prev.code.eq_ignore_ascii_case(&entry.code) {
                    return false;
                }
            }
        }
    }
    let Ok(mut raw) = serde_json::to_string(&entry) else {
        return false;
    };
    raw.push('\n');
    let Ok(mut file) = OpenOptions::new().create(true).append(true).open(&qpath) else {
        return false;
    };
    file.write_all(raw.as_bytes()).is_ok() && file.flush().is_ok()
}

/// Atomically read and clear `pending-reminders-<sid>.jsonl` under sidecar lock.
pub fn pop_pending_reminders(workspace_root: &Path, sid: &str) -> Vec<ReminderEntry> {
    let qpath = pending_reminders_path(workspace_root, sid);
    if !qpath.is_file() {
        return Vec::new();
    }
    let Ok(_guard) = acquire_sidecar_lock(&qpath, Duration::from_millis(200)) else {
        return Vec::new();
    };
    let Ok(content) = fs::read_to_string(&qpath) else {
        return Vec::new();
    };
    let rows: Vec<ReminderEntry> = content
        .lines()
        .filter_map(|line| {
            let trimmed = line.trim();
            if trimmed.is_empty() {
                None
            } else {
                serde_json::from_str::<ReminderEntry>(trimmed).ok()
            }
        })
        .collect();
    if !rows.is_empty() {
        let _ = fs::remove_file(&qpath);
    }
    rows
}

/// Clean stale runtime files in legacy and canonical `.tdq-runtime/` dirs older than max_age.
pub fn clean_old_runtime_files(workspace_root: &Path, max_age: Duration) -> usize {
    let mut cleaned = 0;
    let dirs = [
        workspace_root.join(".tdq-runtime"),
        workspace_root.join("docs").join("tdq").join(".tdq-runtime"),
    ];

    let now = SystemTime::now();

    for dir in &dirs {
        if let Ok(entries) = fs::read_dir(dir) {
            for entry in entries.flatten() {
                let path = entry.path();
                if path.is_file() {
                    if let Ok(meta) = path.metadata() {
                        if let Ok(modified) = meta.modified() {
                            if let Ok(elapsed) = now.duration_since(modified) {
                                if elapsed > max_age && fs::remove_file(&path).is_ok() {
                                    cleaned += 1;
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    cleaned
}

/// Append a JSON record to a JSONL log file under sidecar lock protection.
pub fn append_jsonl_record(log_path: &Path, record: &Value) -> Result<(), String> {
    if let Some(parent) = log_path.parent() {
        let _ = fs::create_dir_all(parent);
    }
    let _guard = acquire_sidecar_lock(log_path, Duration::from_millis(200))?;

    let mut line = serde_json::to_string(record).map_err(|e| e.to_string())?;
    line.push('\n');

    let mut file = OpenOptions::new()
        .create(true)
        .append(true)
        .open(log_path)
        .map_err(|e| e.to_string())?;

    file.write_all(line.as_bytes()).map_err(|e| e.to_string())?;
    file.flush().map_err(|e| e.to_string())?;

    Ok(())
}

/// CCR thresholds: content > 32KB or >= 200 lines.
pub const CCR_BYTE_LIMIT: usize = 32 * 1024;
pub const CCR_LINE_LIMIT: usize = 200;

struct SecretRule {
    regex: Regex,
    replacement: &'static str,
}

fn ccr_secret_rules() -> &'static [SecretRule] {
    static RULES: OnceLock<Vec<SecretRule>> = OnceLock::new();
    RULES.get_or_init(|| {
        let specs: &[(&str, &str)] = &[
            (
                r"(?s)-----BEGIN [A-Z0-9 ]{0,32}PRIVATE KEY-----.{0,16384}?-----END [A-Z0-9 ]{0,32}PRIVATE KEY-----",
                "***",
            ),
            (
                r#"(?i)(\\"(?:[a-z0-9_-]{0,48}[_-])?(?:api[_-]?key|access[_-]?token|refresh[_-]?token|client[_-]?secret|secret[_-]?key|private[_-]?key|secret|token|password|passwd|authorization)\\"\s*:\s*\\")((?:[^"\\\r\n]|\\[^"\r\n])+)(\\")"#,
                "${1}***${3}",
            ),
            (
                r#"(?i)("(?:[a-z0-9_-]{0,48}[_-])?(?:api[_-]?key|access[_-]?token|refresh[_-]?token|client[_-]?secret|secret[_-]?key|private[_-]?key|secret|token|password|passwd|authorization)"\s*:\s*")((?:[^"\\\r\n]|\\.)+)(")"#,
                "${1}***${3}",
            ),
            (
                r#"(?i)\b((?:[a-z0-9_-]{0,48}[_-])?(?:api[_-]?key|access[_-]?token|refresh[_-]?token|client[_-]?secret|secret[_-]?key|private[_-]?key|secret|token|password|passwd|authorization)\s*=\s*")((?:[^"\\\r\n]|\\.)+)(")"#,
                "${1}***${3}",
            ),
            (
                r#"(?i)\b(authorization\s*:\s*digest\s+)((?:[a-z0-9_-]+=(?:\\?"(?:[^"\\\r\n]|\\[^"\r\n])*\\?"|[^\s,"'\\\r\n]+)(?:\s*,\s*[a-z0-9_-]+=(?:\\?"(?:[^"\\\r\n]|\\[^"\r\n])*\\?"|[^\s,"'\\\r\n]+))*)|[^\s"'&\r\n]+)"#,
                "${1}***",
            ),
            (
                r#"(?i)\b(authorization\s*:\s*(?:(?:bearer|basic|token|api-?key|digest)\s+)?)([^\s"'&\r\n]+)"#,
                "${1}***",
            ),
            (
                r#"(?i)([?&][^?=&\s]{0,64}(?:key|token|secret|password|passwd|pwd|credential|auth)[^?=&\s]{0,64}=)([^&\s"'#]+)"#,
                "${1}***",
            ),
            (
                r#"(?i)(^|[\s"'])(--?[a-z0-9._-]{0,64}?(?:key|token|secret|password|passwd|pwd|credential|auth)[a-z0-9._-]{0,64}[=\s])([^\s&"'\r\n]+)"#,
                "${1}${2}***",
            ),
            (
                r#"\b([A-Z][A-Z0-9_]{0,64}(?:KEY|TOKEN|SECRET|PASSWORD|PASSWD|PWD|CREDENTIAL|AUTH)[A-Z0-9_]{0,64}=)([^\s&"'\r\n]+)"#,
                "${1}***",
            ),
            (
                r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b",
                "***",
            ),
        ];
        specs
            .iter()
            .filter_map(|(pat, rep)| {
                Regex::new(pat).ok().map(|regex| SecretRule {
                    regex,
                    replacement: rep,
                })
            })
            .collect()
    })
}

/// Redact credentials and tokens from CCR cache text before writing `.txt` to disk.
pub fn redact_ccr_secrets(content: &str) -> String {
    let mut current = std::borrow::Cow::Borrowed(content);
    for rule in ccr_secret_rules() {
        if let std::borrow::Cow::Owned(replaced) = rule.regex.replace_all(&current, rule.replacement)
        {
            current = std::borrow::Cow::Owned(replaced);
        }
    }
    current.into_owned()
}

fn collect_home_path_variants() -> Vec<String> {
    let mut raw_dirs = Vec::new();
    for key in ["HOME", "USERPROFILE"] {
        if let Ok(val) = std::env::var(key) {
            raw_dirs.push(val);
        }
    }
    let mut set = std::collections::BTreeSet::new();
    for raw in raw_dirs {
        let cleaned = raw.trim().trim_end_matches(['/', '\\']);
        if cleaned.len() < 4 || cleaned == "~" {
            continue;
        }
        let fwd = cleaned.replace('\\', "/");
        let bwd = cleaned.replace('/', "\\");
        set.insert(fwd);
        if bwd.contains('\\') {
            set.insert(bwd.replace('\\', "\\\\"));
        }
        set.insert(bwd);
    }
    let mut variants: Vec<String> = set.into_iter().collect();
    variants.sort_by(|a, b| b.len().cmp(&a.len()).then_with(|| a.cmp(b)));
    variants
}

fn is_home_path_tail(ch: char) -> bool {
    ch.is_ascii_alphanumeric() || matches!(ch, '.' | '_' | '-')
}

/// Replace current user home directory paths (forward and backslash forms) with `~`.
pub fn mask_home_paths(content: &str) -> String {
    let mut out = content.to_string();
    for variant in collect_home_path_variants() {
        let ci = cfg!(windows)
            || (variant.len() >= 2
                && variant.as_bytes()[0].is_ascii_alphabetic()
                && variant.as_bytes()[1] == b':');
        let hay = if ci { out.to_ascii_lowercase() } else { out.clone() };
        let needle = if ci { variant.to_ascii_lowercase() } else { variant.clone() };
        if !hay.contains(&needle) {
            continue;
        }
        let mut rebuilt = String::with_capacity(out.len());
        let mut cursor = 0usize;
        while let Some(pos) = hay[cursor..].find(&needle) {
            let start = cursor + pos;
            let end = start + needle.len();
            let boundary_ok = out[end..].chars().next().is_none_or(|c| !is_home_path_tail(c));
            rebuilt.push_str(&out[cursor..start]);
            if boundary_ok {
                rebuilt.push('~');
            } else {
                rebuilt.push_str(&out[start..end]);
            }
            cursor = end;
        }
        rebuilt.push_str(&out[cursor..]);
        out = rebuilt;
    }
    out
}

/// Store large response in CCR store and return reference marker if threshold exceeded.
pub fn check_and_store_ccr(content: &str, workspace_root: &Path) -> Option<String> {
    let bytes_len = content.len();
    let lines_count = content.lines().count();

    if bytes_len <= CCR_BYTE_LIMIT && lines_count < CCR_LINE_LIMIT {
        return None;
    }

    use std::collections::hash_map::DefaultHasher;
    use std::hash::{Hash, Hasher};

    let mut hasher = DefaultHasher::new();
    content.hash(&mut hasher);
    let hash_id = format!("{:016x}", hasher.finish());

    let ccr_dir = get_runtime_dir(workspace_root).join("ccr");
    let _ = fs::create_dir_all(&ccr_dir);
    let ccr_file = ccr_dir.join(format!("{}.txt", hash_id));

    let redacted = redact_ccr_secrets(content);
    let _ = atomic_write_file(&ccr_file, redacted.as_bytes());

    Some(format!(
        "[CCR:{} bytes={} lines={}]",
        hash_id, bytes_len, lines_count
    ))
}

/// State tracking consecutive stops to detect infinite loops.
#[derive(Debug, Serialize, Deserialize, Default)]
pub struct StopStreak {
    #[serde(default)]
    pub sha: String,
    #[serde(default)]
    pub count: u32,
}

/// Increment consecutive stop counter when `plan_sha` stays unchanged.
pub fn record_stop_streak(workspace_root: &Path, plan_sha: &str) -> u32 {
    let streak_path = workspace_root
        .join("docs")
        .join("tdq")
        .join("stop_streak.json");
    let _guard = acquire_sidecar_lock(&streak_path, Duration::from_millis(200));

    let mut current: StopStreak = fs::read_to_string(&streak_path)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default();

    if !plan_sha.is_empty() && current.sha == plan_sha {
        current.count += 1;
    } else {
        current.sha = plan_sha.to_string();
        current.count = 1;
    }

    if let Ok(data) = serde_json::to_vec(&current) {
        let _ = atomic_write_file(&streak_path, &data);
    }

    current.count
}

/// Reset consecutive stop streak to zero without locking/writing if absent or already zero.
pub fn reset_stop_streak(workspace_root: &Path) {
    let streak_path = workspace_root
        .join("docs")
        .join("tdq")
        .join("stop_streak.json");
    if !streak_path.exists() {
        return;
    }
    if let Ok(raw) = fs::read_to_string(&streak_path) {
        if let Ok(prev) = serde_json::from_str::<StopStreak>(&raw) {
            if prev.count == 0 {
                return;
            }
        }
    }
    let _guard = acquire_sidecar_lock(&streak_path, Duration::from_millis(200));

    let current = StopStreak {
        sha: String::new(),
        count: 0,
    };
    if let Ok(data) = serde_json::to_vec(&current) {
        let _ = atomic_write_file(&streak_path, &data);
    }
}

/// Read-gate ledger entry persisted in `docs/tdq/.tdq-read.jsonl`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ReadLedgerRow {
    pub ts: f64,
    pub session: String,
    pub path: String,
    pub dau: i64,
    pub cuoi: i64,
    pub byte: u64,
    pub mtime: i64,
    pub da_nhac: bool,
}

const READ_LEDGER_STALE_SECS: f64 = 6.0 * 3600.0;
const READ_LEDGER_CAP: usize = 400;

/// Load active session rows from `docs/tdq/.tdq-read.jsonl` fail-open.
pub fn read_read_ledger_rows(workspace_root: &Path, sid: &str) -> Vec<ReadLedgerRow> {
    let path = workspace_root.join("docs").join("tdq").join(".tdq-read.jsonl");
    let Ok(raw) = fs::read_to_string(&path) else {
        return Vec::new();
    };
    let now = unix_timestamp_f64();
    raw.lines()
        .filter_map(|ln| serde_json::from_str::<ReadLedgerRow>(ln.trim()).ok())
        .filter(|r| r.session == sid && (now - r.ts) <= READ_LEDGER_STALE_SECS)
        .collect()
}

/// Append one read-gate row into `docs/tdq/.tdq-read.jsonl` under sidecar lock, capping at 400 rows.
pub fn append_read_ledger_row(workspace_root: &Path, row: &ReadLedgerRow) {
    let path = workspace_root.join("docs").join("tdq").join(".tdq-read.jsonl");
    if let Some(parent) = path.parent() {
        let _ = fs::create_dir_all(parent);
    }
    let _guard = acquire_sidecar_lock(&path, Duration::from_millis(200));
    let Ok(line) = serde_json::to_string(row) else {
        return;
    };
    let existing = fs::read_to_string(&path).unwrap_or_default();
    let lines: Vec<&str> = existing.lines().filter(|l| !l.trim().is_empty()).collect();
    if lines.len() >= READ_LEDGER_CAP {
        let keep_from = lines.len().saturating_sub(READ_LEDGER_CAP / 2);
        let mut out = lines[keep_from..].join("\n");
        if !out.is_empty() {
            out.push('\n');
        }
        out.push_str(&line);
        out.push('\n');
        let _ = atomic_write_file(&path, out.as_bytes());
        return;
    }
    if let Ok(mut file) = OpenOptions::new().create(true).append(true).open(&path) {
        let _ = file.write_all(format!("{}\n", line).as_bytes());
        let _ = file.flush();
    }
}

/// Read rows for the active search/session scope from `docs/tdq/.tdq-search.jsonl`.
pub fn read_search_ledger_scope(workspace_root: &Path, khoa: &str, sid: &str) -> Vec<Value> {
    let path = search_ledger_path(workspace_root);
    let Ok(raw) = fs::read_to_string(&path) else {
        return Vec::new();
    };
    let session_key = format!("phien:{}", sid);
    let now = unix_timestamp_f64();
    raw.lines()
        .filter_map(|ln| serde_json::from_str::<Value>(ln.trim()).ok())
        .filter(|row| {
            let rk = row.get("khoa").and_then(|v| v.as_str()).unwrap_or("");
            if rk == khoa {
                true
            } else if rk == session_key {
                let ts = row.get("ts").and_then(|v| v.as_f64()).unwrap_or(0.0);
                (now - ts) <= READ_LEDGER_STALE_SECS
            } else {
                false
            }
        })
        .collect()
}

/// Return true if a concept query happened and fewer than 10 searches occurred since.
pub fn is_search_window_unlocked(workspace_root: &Path, khoa: &str, sid: &str) -> bool {
    let rows = read_search_ledger_scope(workspace_root, khoa, sid);
    let mut saw_concept = false;
    let mut searches_since = 0usize;
    for row in &rows {
        match row.get("loai").and_then(|v| v.as_str()) {
            Some("khai_niem") => {
                saw_concept = true;
                searches_since = 0;
            }
            Some("tim") if row.get("tinh_cua_so").and_then(|v| v.as_bool()).unwrap_or(true) => {
                searches_since += 1;
            }
            _ => {}
        }
    }
    saw_concept && searches_since < 10
}

/// Return LSP circuit breaker reason (`trang_thai_lsp` mirror) if open, else None.
pub fn lsp_circuit_breaker_reason(workspace_root: &Path, khoa: &str, sid: &str) -> Option<&'static str> {
    let rows = read_search_ledger_scope(workspace_root, khoa, sid);
    let mut consecutive_errors = 0usize;
    let mut last_blast_outcome: Option<&str> = None;
    for row in &rows {
        if row.get("loai").and_then(|v| v.as_str()) != Some("lsp_ket_qua") {
            continue;
        }
        let outcome = row.get("outcome").and_then(|v| v.as_str()).unwrap_or("");
        let tool = row.get("cong_cu").and_then(|v| v.as_str()).unwrap_or("");
        if tool.contains("blast_radius") {
            last_blast_outcome = Some(outcome);
        }
        if matches!(outcome, "timeout" | "error") {
            consecutive_errors += 1;
        } else if matches!(outcome, "ok" | "empty") {
            consecutive_errors = 0;
        }
    }
    if matches!(last_blast_outcome, Some("timeout" | "error")) {
        return Some("blast_radius_that_bai");
    }
    if consecutive_errors >= 2 {
        return Some("nhieu_loi_lien_tiep");
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_read_state_json() {
        let tmp = std::env::temp_dir().join(format!("tdq_storage_test_{}", std::process::id()));
        let state_dir = tmp.join("docs").join("tdq");
        let _ = fs::create_dir_all(&state_dir);

        let sample = r#"{
            "active_request": "2026-11-19-demo",
            "lane": "full",
            "phase": "spec",
            "spec_approved": true,
            "muc_gat": "full"
        }"#;
        fs::write(state_dir.join("state.json"), sample).unwrap();

        let state = read_tdq_state(&tmp).unwrap();
        assert_eq!(state.active_request.as_deref(), Some("2026-11-19-demo"));
        assert_eq!(state.phase.as_deref(), Some("spec"));
        assert_eq!(state.spec_approved, Some(true));
        assert_eq!(state.muc_gat.as_deref(), Some("full"));
        assert_eq!(cong_dang_cho(&state), Some("plan"));
        assert_eq!(
            get_runtime_dir(&tmp),
            tmp.join("docs").join("tdq").join(".tdq-runtime")
        );

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_turn_meta_pending_and_plan_tick() {
        let tmp = std::env::temp_dir().join(format!("tdq_runtime_unified_{}", std::process::id()));
        let _ = fs::create_dir_all(tmp.join("docs").join("tdq").join("plan"));

        let meta = TurnMeta {
            last_user_sig: "ui:10:t".to_string(),
            turn_closed: false,
            prompt_sha: "abc123".to_string(),
            ..Default::default()
        };
        assert!(write_turn_meta(&tmp, "s1", &meta).is_ok());
        mark_turn_closed(&tmp, "s1");
        assert!(read_turn_meta(&tmp, "s1").unwrap().turn_closed);

        assert!(queue_pending_reminder(&tmp, "s1", "TICK", "edit 5"));
        assert!(!queue_pending_reminder(&tmp, "s1", "TICK", "dup"));
        let popped = pop_pending_reminders(&tmp, "s1");
        assert_eq!(popped.len(), 1);
        assert!(pop_pending_reminders(&tmp, "s1").is_empty());

        let plan_rel = "docs/tdq/plan/2026-11-19-demo.md";
        fs::write(
            tmp.join(plan_rel),
            "- [x] **T1.1** done\n- [~] **T1.2** doing\n- [>] **T1.3** sub\n- [ ] **T2.1** todo\n",
        )
        .unwrap();
        let st = TdqState {
            active_request: Some("2026-11-19-demo".to_string()),
            plan_file: Some(plan_rel.to_string()),
            ..Default::default()
        };
        let tick = read_plan_tick_state(&tmp, &st);
        assert!(tick.exists);
        assert_eq!(tick.total, 4);
        assert_eq!(tick.doing_count, 1);
        assert_eq!(tick.dispatched_count, 1);
        assert_eq!(tick.done_count, 1);

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_append_jsonl() {
        let tmp = std::env::temp_dir().join(format!("tdq_jsonl_test_{}", std::process::id()));
        let _ = fs::create_dir_all(&tmp);
        let log_file = tmp.join("test.jsonl");

        let rec1 = serde_json::json!({"turn": 1, "status": "ok"});
        let rec2 = serde_json::json!({"turn": 2, "status": "ok"});

        assert!(append_jsonl_record(&log_file, &rec1).is_ok());
        assert!(append_jsonl_record(&log_file, &rec2).is_ok());

        let lines: Vec<String> = fs::read_to_string(&log_file)
            .unwrap()
            .lines()
            .map(|s| s.to_string())
            .collect();
        assert_eq!(lines.len(), 2);

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_ccr_threshold() {
        let tmp = std::env::temp_dir().join(format!("tdq_ccr_test_{}", std::process::id()));
        let _ = fs::create_dir_all(&tmp);

        let small = "hello world\n".repeat(50);
        assert!(check_and_store_ccr(&small, &tmp).is_none());

        let large_lines = "line item\n".repeat(250);
        let marker = check_and_store_ccr(&large_lines, &tmp);
        assert!(marker.is_some());
        assert!(marker.unwrap().contains("[CCR:"));

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_stop_streak() {
        let tmp = std::env::temp_dir().join(format!("tdq_streak_test_{}", std::process::id()));
        let _ = fs::create_dir_all(tmp.join("docs").join("tdq"));

        assert_eq!(record_stop_streak(&tmp, "sha1"), 1);
        assert_eq!(record_stop_streak(&tmp, "sha1"), 2);
        assert_eq!(record_stop_streak(&tmp, "sha2"), 1);
        reset_stop_streak(&tmp);
        assert_eq!(record_stop_streak(&tmp, "sha1"), 1);

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_turn_meta_git_grants_lifecycle_and_default() {
        let tmp = std::env::temp_dir().join(format!("tdq_turn_grants_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        let _ = fs::create_dir_all(get_runtime_dir(&tmp));

        let legacy_json = r#"{"last_user_sig":"ui:1","turn_closed":false,"prompt_sha":"abc","phase_anchor":"implement","mode":"subagent"}"#;
        let legacy: TurnMeta = serde_json::from_str(legacy_json).unwrap();
        assert!(legacy.git_grants.is_empty());

        let granted = TurnMeta {
            last_user_sig: "ui:2".to_string(),
            turn_closed: false,
            prompt_sha: "def".to_string(),
            git_grants: vec!["push".to_string(), "reset_hard".to_string()],
            ..Default::default()
        };
        assert!(write_turn_meta(&tmp, "s_grants", &granted).is_ok());
        let loaded = read_turn_meta(&tmp, "s_grants").unwrap();
        assert_eq!(loaded.git_grants, vec!["push", "reset_hard"]);

        mark_turn_closed(&tmp, "s_grants");
        let closed = read_turn_meta(&tmp, "s_grants").unwrap();
        assert!(closed.turn_closed);
        assert!(closed.git_grants.is_empty());

        let stale = TurnMeta {
            turn_closed: true,
            git_grants: vec!["clean_f".to_string()],
            ..Default::default()
        };
        assert!(write_turn_meta(&tmp, "s_stale", &stale).is_ok());
        mark_turn_closed(&tmp, "s_stale");
        let cleaned = read_turn_meta(&tmp, "s_stale").unwrap();
        assert!(cleaned.turn_closed);
        assert!(cleaned.git_grants.is_empty());

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_resolve_setup_state_dir_precedence() {
        let home = PathBuf::from("/fake/home");
        assert_eq!(
            resolve_setup_state_dir_with(Some("/override"), Some("1"), Some("/pd"), None, Some(&home)),
            Some(PathBuf::from("/override"))
        );
        // TDQ_KHONG_CHAM_MAY=1 ignores PLUGIN_DATA cleanly
        assert_eq!(
            resolve_setup_state_dir_with(None, Some("1"), Some("/real/plugin_data"), Some("/fake/home/.gemini/config"), Some(&home)),
            Some(PathBuf::from("/fake/home/.gemini/antigravity/plugin_data/tdq-workflow-agy"))
        );
        // Normal host mode honors PLUGIN_DATA
        assert_eq!(
            resolve_setup_state_dir_with(None, None, Some("/real/plugin_data"), None, Some(&home)),
            Some(PathBuf::from("/real/plugin_data"))
        );
    }

    #[test]
    fn test_tdq_state_p1_domain_fields_and_legacy_deserialization() {
        let with_p1 = r#"{
            "schema_version": 6,
            "active_request": "2026-11-26-p1-demo",
            "work_kind": "build",
            "domain_id": "research-rca",
            "downgrade_locked": true
        }"#;
        let parsed: TdqState = serde_json::from_str(with_p1).unwrap();
        assert_eq!(parsed.domain_id.as_deref(), Some("research-rca"));
        assert_eq!(parsed.downgrade_locked, Some(true));

        let legacy = r#"{"schema_version":6,"active_request":"2026-11-25-legacy","work_kind":"investigate"}"#;
        let parsed_legacy: TdqState = serde_json::from_str(legacy).unwrap();
        assert_eq!(parsed_legacy.domain_id, None);
        assert_eq!(parsed_legacy.downgrade_locked, None);
    }

    #[test]
    fn test_ccr_redacts_secrets_before_writing_txt() {
        let tmp = std::env::temp_dir().join(format!("tdq_ccr_redact_test_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(&tmp).unwrap();

        let jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.signature12345";
        let secret_block = format!(
            "Authorization: Bearer sk-live-999\n\
             Authorization: Digest username=\"u1\", realm=\"r1\", response=\"digest-secret-888\"\n\
             {{\"api_key\": \"secret-json-\\\"val\\\"-123\", \"tavily_api_key\": \"tvly-pref-321\", \"ok\": \"visible\"}}\n\
             {{\\\"token\\\": \\\"escaped-tok-456\\\"}}\n\
             jwt={}\n\
             https://api.example.com/v1?tavilyApiKey=url-key-789&x=1\n\
             OPENAI_API_KEY=\"env-quoted-000\"\n",
            jwt
        );
        let padding = "normal log line without secrets\n".repeat(1200);
        let payload = format!("{}{}", secret_block, padding);
        assert!(payload.len() > CCR_BYTE_LIMIT);

        let marker = check_and_store_ccr(&payload, &tmp).expect("must offload >32KB payload");
        let hash_id = marker
            .strip_prefix("[CCR:")
            .and_then(|s| s.split_whitespace().next())
            .expect("valid CCR marker");
        let saved_path = get_runtime_dir(&tmp).join("ccr").join(format!("{}.txt", hash_id));
        let saved = fs::read_to_string(&saved_path).expect("saved .txt must exist");

        assert!(!saved.contains("sk-live-999"), "Bearer secret leaked");
        assert!(!saved.contains("digest-secret-888"), "Digest secret leaked");
        assert!(!saved.contains("secret-json"), "Escaped JSON value leaked");
        assert!(!saved.contains("tvly-pref-321"), "Vendor-prefixed JSON key leaked");
        assert!(!saved.contains("escaped-tok-456"), "Escaped JSON secret leaked");
        assert!(!saved.contains(jwt), "JWT leaked");
        assert!(!saved.contains("url-key-789"), "URL query secret leaked");
        assert!(!saved.contains("env-quoted-000"), "Quoted ENV secret leaked");
        assert!(saved.contains("Authorization: Bearer ***"));
        assert!(saved.contains("Authorization: Digest ***"));
        assert!(saved.contains("\"ok\": \"visible\""));

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_runtime_dir_path_lazy_and_invocation_context() {
        let tmp = std::env::temp_dir().join("tdq_test_inv_ctx");
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs").join("tdq")).unwrap();
        let state_json = r#"{"phase":"implement","lane":"full","plan_file":"docs/tdq/plan/demo.md"}"#;
        fs::write(tmp.join("docs").join("tdq").join("state.json"), state_json).unwrap();
        fs::write(
            tmp.join("docs").join("tdq").join("config.json"),
            r#"{"enforcement_level":"strict"}"#,
        )
        .unwrap();

        let lazy_dir = runtime_dir_path(&tmp);
        assert!(!lazy_dir.exists(), "runtime_dir_path must not create directory");

        let ctx = InvocationContext::new(&tmp);
        assert_eq!(ctx.state().and_then(|s| s.phase.as_deref()), Some("implement"));
        assert_eq!(
            ctx.config_value()
                .and_then(|v| v.get("enforcement_level"))
                .and_then(|v| v.as_str()),
            Some("strict")
        );

        // Second access returns cached value even if file is deleted.
        let _ = fs::remove_file(tmp.join("docs").join("tdq").join("state.json"));
        assert_eq!(ctx.state().and_then(|s| s.phase.as_deref()), Some("implement"));
        assert!(!lazy_dir.exists(), "read-only context checks must not create .tdq-runtime");

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_parse_task_checkbox_and_reset_stop_streak_noop() {
        assert_eq!(parse_task_checkbox("- [ ] **T1.1** do work"), Some(' '));
        assert_eq!(parse_task_checkbox("  - [~] **T2.3** doing"), Some('~'));
        assert_eq!(parse_task_checkbox("- [x] **T3.1** done"), Some('x'));
        assert_eq!(parse_task_checkbox("- [>] **T1.4** dispatched"), Some('>'));
        assert_eq!(parse_task_checkbox("- [ ] plain bullet"), None);
        assert_eq!(parse_task_checkbox("- [?] **T1.1** bad mark"), None);

        let tmp = std::env::temp_dir().join("tdq_test_streak_noop");
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs").join("tdq")).unwrap();
        reset_stop_streak(&tmp);
        let streak_path = tmp.join("docs").join("tdq").join("stop_streak.json");
        assert!(!streak_path.exists(), "absent stop_streak.json must stay absent");

        fs::write(&streak_path, r#"{"sha":"abc","count":0}"#).unwrap();
        reset_stop_streak(&tmp);
        let after_raw = fs::read_to_string(&streak_path).unwrap();
        assert!(after_raw.contains("\"abc\""), "count==0 must skip rewrite");

        fs::write(&streak_path, r#"{"sha":"abc","count":2}"#).unwrap();
        reset_stop_streak(&tmp);
        let reset_raw = fs::read_to_string(&streak_path).unwrap();
        assert!(reset_raw.contains("\"count\":0"), "count>0 must reset to 0");

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_parse_dod_q_checkbox_and_read_plan_tick_state() {
        assert_eq!(parse_dod_q_checkbox("- [ ] Q1 `AGENTS.md` check"), Some(' '));
        assert_eq!(parse_dod_q_checkbox("  - [x] **Q2** token lock"), Some('x'));
        assert_eq!(parse_dod_q_checkbox("- [~] Q10 working"), Some('~'));
        assert_eq!(parse_dod_q_checkbox("- [>] Q3: dispatched"), Some('>'));
        assert_eq!(parse_dod_q_checkbox("- [ ] **QC1.1** qc fix task"), None);
        assert_eq!(parse_dod_q_checkbox("- [ ] Quick check"), None);
        assert_eq!(parse_dod_q_checkbox("- [ ] Q1a sub"), None);
        assert_eq!(parse_dod_q_checkbox("- [ ] plain bullet"), None);
        assert_eq!(parse_task_checkbox("- [ ] plain bullet"), None);

        let tmp = std::env::temp_dir().join(format!("tdq_dod_q_tick_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs/tdq/plan")).unwrap();
        let plan_rel = "docs/tdq/plan/2026-12-01-dod.md";
        fs::write(
            tmp.join(plan_rel),
            "- [x] **T1.1** done\n- [ ] Q1 unbolded\n- [x] **Q2** bolded\n- [ ] plain bullet\n",
        )
        .unwrap();
        let st = TdqState {
            active_request: Some("2026-12-01-dod".to_string()),
            plan_file: Some(plan_rel.to_string()),
            ..Default::default()
        };
        let tick = read_plan_tick_state(&tmp, &st);
        assert_eq!(tick.total, 1);
        assert_eq!(tick.done_count, 1);
        assert_eq!(tick.dod_total, 2);
        assert_eq!(tick.dod_done_count, 1);

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_compute_hat_and_resolve_memory_home() {
        let mut st = TdqState {
            active_request: Some("req-hat".to_string()),
            lane: Some("full".to_string()),
            phase: Some("analyze".to_string()),
            ..Default::default()
        };
        assert_eq!(compute_hat(&st), "CONSULT");
        st.phase = Some("spec".to_string());
        assert_eq!(compute_hat(&st), "CONSULT");
        st.phase = Some("implement".to_string());
        assert_eq!(compute_hat(&st), "CONSULT"); // awaiting spec_approved
        st.spec_approved = Some(true);
        st.plan_approved = Some(true);
        assert_eq!(compute_hat(&st), "GON");

        st.domain_id = Some("security".to_string());
        st.active_persona = Some("sec-auditor".to_string());
        st.secondary_lenses = vec!["devops".to_string()];
        assert_eq!(format_active_lens(&st), "security:sec-auditor");
        assert_eq!(active_lens_sig(&st), "security:sec-auditor|devops");

        let from_explicit = resolve_memory_home_with(|k| match k {
            "TDQ_MEMORY_DIR" => Some("/custom/mem".to_string()),
            "TDQ_KHONG_CHAM_MAY" => Some("1".to_string()),
            _ => None,
        });
        assert_eq!(from_explicit, Some(PathBuf::from("/custom/mem")));

        let blocked = resolve_memory_home_with(|k| match k {
            "TDQ_KHONG_CHAM_MAY" => Some("1".to_string()),
            "HOME" => Some("/home/u".to_string()),
            _ => None,
        });
        assert_eq!(blocked, None);

        let from_gem = resolve_memory_home_with(|k| match k {
            "GEMINI_CONFIG_DIR" => Some("/home/u/.gemini/config/".to_string()),
            _ => None,
        });
        assert_eq!(from_gem, Some(PathBuf::from("/home/u/.gemini/tdq-memory")));

        let from_home = resolve_memory_home_with(|k| match k {
            "HOME" => Some("/home/u".to_string()),
            _ => None,
        });
        assert_eq!(from_home, Some(PathBuf::from("/home/u/.gemini/tdq-memory")));
    }

    #[test]
    fn test_tdq_state_plan_and_quick_descriptor_deserialization() {
        let with_descriptors = r#"{
            "schema_version": 6,
            "active_request": "2026-12-05-ops-demo",
            "lane": "full",
            "phase": "implement",
            "plan_approved": true,
            "plan_descriptor": {
                "request": "2026-12-05-ops-demo",
                "file": "docs/tdq/plan/2026-12-05-ops-demo.md",
                "assurance": "cli-verified",
                "pre_approved_ops": ["git:worktree-clean", "mcp:context7"],
                "pre_approved_ops_excluded": ["git:push"],
                "ops_section_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
                "pre_approved_scope": "implement|qc"
            },
            "quick_descriptor": {
                "request": "2026-12-05-ops-demo",
                "pre_approved_ops": [],
                "ops_section_sha256": null
            }
        }"#;
        let parsed: TdqState = serde_json::from_str(with_descriptors).unwrap();
        let pd = parsed.plan_descriptor.as_ref().expect("plan_descriptor present");
        let ops = pd
            .get("pre_approved_ops")
            .and_then(|v| v.as_array())
            .expect("pre_approved_ops array");
        assert_eq!(ops.len(), 2);
        assert_eq!(ops[0].as_str(), Some("git:worktree-clean"));
        assert_eq!(ops[1].as_str(), Some("mcp:context7"));
        assert_eq!(
            pd.get("ops_section_sha256").and_then(|v| v.as_str()),
            Some("e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")
        );
        assert!(parsed.quick_descriptor.is_some());

        let legacy: TdqState = serde_json::from_str(r#"{"active_request":"legacy"}"#).unwrap();
        assert_eq!(legacy.plan_descriptor, None);
        assert_eq!(legacy.quick_descriptor, None);
    }
}
