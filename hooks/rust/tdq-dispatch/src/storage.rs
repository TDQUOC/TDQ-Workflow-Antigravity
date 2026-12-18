//! Storage management: state reading, unified runtime dir, locking, and CCR persistence.

use crate::lock::acquire_sidecar_lock;
pub use crate::lock::atomic_write_file;
use crate::protocol::{GuidanceRepo, ReminderEntry};
use regex::Regex;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, HashMap};
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::Command;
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
    #[serde(default)]
    pub nhanh_goc: Option<String>,
    #[serde(default)]
    pub lech_spec: Vec<Value>,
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

fn flush_qc_round_buf(
    qc_buf: &mut Vec<(String, bool, Option<String>)>,
    non_qc_ids: &[String],
    kept: &mut Vec<(String, bool)>,
) {
    let has_shadow = qc_buf.iter().any(|(_, _, tid_opt)| {
        tid_opt.as_ref().is_some_and(|tid| {
            !tid.to_ascii_lowercase().starts_with("qc")
                || non_qc_ids.iter().any(|x| x.eq_ignore_ascii_case(tid))
        })
    });
    for (text, raw_flag, _) in qc_buf.drain(..) {
        if has_shadow {
            kept.push((text, raw_flag));
        }
    }
}

/// Canonical plan SHA-256 normalizing checkbox states (`[.]`) and stripping safe trailing `## QC vòng <N>` blocks.
/// Hashes from line 1 (index 0) so top-of-file edits cannot escape integrity checks.
pub fn canonical_plan_sha256_str(raw: &str) -> String {
    canonical_plan_sha256_slice(raw, false)
}

/// Legacy v2.7.0 plan SHA-256 hashing from the first `## ` heading (compatibility only).
pub fn canonical_plan_sha256_v1_str(raw: &str) -> String {
    canonical_plan_sha256_slice(raw, true)
}

fn canonical_plan_sha256_slice(raw: &str, legacy_skip_top: bool) -> String {
    let norm = raw.replace("\r\n", "\n").replace('\r', "\n");
    let lines: Vec<&str> = norm.lines().collect();
    let start = if legacy_skip_top {
        lines.iter().position(|l| l.starts_with("## ")).unwrap_or(0)
    } else {
        0
    };
    let (mut kept, mut qc_buf, mut non_qc_ids) = (Vec::new(), Vec::new(), Vec::new());
    let (mut fence, mut in_qc, mut seen_main_task) = (None, false, false);
    for &line in &lines[start..] {
        let (next_fence, in_fence) = step_fence_state(fence, line);
        let toggled = next_fence != fence;
        fence = next_fence;
        let plain = !(in_fence || toggled);
        if plain && line.starts_with("## ") {
            if in_qc {
                flush_qc_round_buf(&mut qc_buf, &non_qc_ids, &mut kept);
            }
            in_qc = seen_main_task && is_qc_round_heading(line);
        }
        let body = if plain { normalize_plan_checkbox_line(line) } else { line.to_string() };
        let tid = if plain { parse_task_line(line).map(|(_, id, _)| id) } else { None };
        if in_qc {
            qc_buf.push((body, !plain, tid));
            continue;
        }
        if let Some(id) = tid {
            seen_main_task = true;
            non_qc_ids.push(id);
        }
        kept.push((body, !plain));
    }
    flush_qc_round_buf(&mut qc_buf, &non_qc_ids, &mut kept);
    let canonical = collapse_canonical_lines(kept);
    format!("{:x}", Sha256::digest(canonical.as_bytes()))
}

/// Match plan text against stored `plan_sha256`, allowing legacy v1 only for pre-v2.8.0 descriptors.
pub fn plan_text_matches_stored_sha(
    raw: &str,
    stored_sha: &str,
    plan_descriptor: Option<&Value>,
) -> bool {
    if canonical_plan_sha256_str(raw) == stored_sha {
        return true;
    }
    let hash_ver = plan_descriptor
        .and_then(|d| d.get("canonical_hash_version"))
        .and_then(Value::as_i64)
        .unwrap_or(1);
    hash_ver < 2 && canonical_plan_sha256_v1_str(raw) == stored_sha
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
    fs::read_to_string(&path)
        .map(|txt| !plan_text_matches_stored_sha(&txt, sha, state.plan_descriptor.as_ref()))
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
pub fn epoch_secs_to_iso_utc(secs: u64) -> String {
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

pub fn now_iso_utc() -> String {
    let secs = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs();
    epoch_secs_to_iso_utc(secs)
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

fn acquire_sidecar_lock_logged(
    op: &str,
    path: &Path,
    timeout: Duration,
) -> Option<crate::lock::SidecarLockGuard> {
    match acquire_sidecar_lock(path, timeout) {
        Ok(guard) => Some(guard),
        Err(err) => {
            crate::anti_hang::warn_log(op, &format!("lock failed for {}: {}", path.display(), err));
            None
        }
    }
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
    let Some(_guard) = acquire_sidecar_lock_logged("reset_burden_checkpoint", &cpath, Duration::from_millis(200)) else {
        return;
    };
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
    let Some(_guard) = acquire_sidecar_lock_logged("register_sessions_role", &path, Duration::from_millis(200)) else {
        return;
    };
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

fn strip_bullet_checkbox(line: &str) -> Option<(char, &str)> {
    let trimmed = line.trim_start();
    let after_bullet = trimmed.strip_prefix('-').or_else(|| trimmed.strip_prefix('*'))?;
    let rest = after_bullet.trim_start().as_bytes();
    if rest.len() < 3 || rest[0] != b'[' || rest[2] != b']' {
        return None;
    }
    let mark = match rest[1] {
        b' ' | b'~' | b'x' | b'>' => rest[1] as char,
        _ => return None,
    };
    Some((mark, std::str::from_utf8(&rest[3..]).ok()?))
}

/// Parse a task checkbox line matching `^\s*[-*]\s*\[( |~|x|>)\]\s*\*\*([A-Za-z][A-Za-z0-9.]*)\*\*` without Regex.
pub fn parse_task_checkbox(line: &str) -> Option<char> {
    let (mark, tail) = strip_bullet_checkbox(line)?;
    let after_bold = tail.trim_start().strip_prefix("**")?.as_bytes();
    if after_bold.is_empty() || !after_bold[0].is_ascii_alphabetic() {
        return None;
    }
    let mut i = 1;
    while i < after_bold.len() && (after_bold[i].is_ascii_alphanumeric() || after_bold[i] == b'.') {
        i += 1;
    }
    (after_bold.get(i..i + 2) == Some(b"**")).then_some(mark)
}

/// Parse a DoD Q-checkbox line matching `- [ ] Q1 ...` or `* [ ] **Q1** ...` without Regex.
pub fn parse_dod_q_checkbox(line: &str) -> Option<char> {
    let (mark, tail) = strip_bullet_checkbox(line)?;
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
    (!after_digits.is_some_and(|c| c.is_ascii_alphanumeric() || c == '_')).then_some(mark)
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

fn should_clean_runtime_entry(
    path: &Path,
    now: SystemTime,
    max_age: Duration,
    keep_ledger_name: Option<&str>,
) -> bool {
    if !path.is_file() {
        return false;
    }
    if keep_ledger_name.is_some_and(|keep| path.file_name().and_then(|n| n.to_str()) == Some(keep)) {
        return false;
    }
    path.metadata()
        .ok()
        .and_then(|m| m.modified().ok())
        .and_then(|mod_t| now.duration_since(mod_t).ok())
        .is_some_and(|elapsed| elapsed > max_age)
}

/// Clean stale runtime files in legacy and canonical `.tdq-runtime/` dirs, keeping active ledger.
pub fn clean_old_runtime_files(workspace_root: &Path, max_age: Duration) -> usize {
    let mut cleaned = 0;
    let dirs = [
        workspace_root.join(".tdq-runtime"),
        workspace_root.join("docs").join("tdq").join(".tdq-runtime"),
    ];
    let keep_ledger = read_tdq_state(workspace_root)
        .and_then(|s| s.active_request)
        .filter(|s| !s.trim().is_empty())
        .map(|s| format!("spec-ledger-{}.json", s.trim()));
    let now = SystemTime::now();
    for dir in &dirs {
        if let Ok(entries) = fs::read_dir(dir) {
            for entry in entries.flatten() {
                let path = entry.path();
                if should_clean_runtime_entry(&path, now, max_age, keep_ledger.as_deref())
                    && fs::remove_file(&path).is_ok()
                {
                    cleaned += 1;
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
    let Some(_guard) = acquire_sidecar_lock_logged("record_stop_streak", &streak_path, Duration::from_millis(200)) else {
        return 0;
    };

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
    let Some(_guard) = acquire_sidecar_lock_logged("reset_stop_streak", &streak_path, Duration::from_millis(200)) else {
        return;
    };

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
    let Some(_guard) = acquire_sidecar_lock_logged("append_read_ledger_row", &path, Duration::from_millis(200)) else {
        return;
    };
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

pub const SDD2_MOC: &str = "2026-12-14-0000";

const SDD2_ROOT_FILES: [&str; 7] = [
    "CLAUDE.md",
    "AGENTS.md",
    "Cargo.toml",
    "pyproject.toml",
    "package.json",
    "pyrightconfig.json",
    "tdq-config.json",
];

const SDD2_MIRROR_PAIRS: [(&str, &str); 3] = [
    ("skills/", "plugins/tdq-workflow-agy/skills/"),
    ("scripts/", "plugins/tdq-workflow-agy/scripts/"),
    ("agents/", "plugins/tdq-workflow-agy/agents/"),
];

/// Canonical core hub paths whose modification invalidates all `M<k>` verification cones.
pub const CORE_HUB_FILES: &[&str] = &[
    "Cargo.toml",
    "hooks/rust/tdq-dispatch/Cargo.toml",
    "hooks.json",
    "plugins/tdq-workflow-agy/hooks.json",
    "hooks/rust/tdq-dispatch/src/storage.rs",
    "hooks/rust/tdq-dispatch/src/sandbox.rs",
    "hooks/rust/tdq-dispatch/src/events/stop_streak.rs",
    "hooks/rust/tdq-dispatch/src/events/pre_tool_use/mod.rs",
    "hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs",
    "hooks/rust/tdq-dispatch/src/events/pre_tool_use/swarm_scope.rs",
    "hooks/rust/tdq-dispatch/src/events/pre_tool_use/v2_policy.rs",
    "hooks/rust/tdq-dispatch/src/events/pre_tool_use/plan_grants.rs",
    "hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs",
    "hooks/rust/tdq-dispatch/src/cli/verify_cmd.rs",
    "hooks/rust/tdq-dispatch/src/cli/finish_cmd.rs",
    "hooks/rust/tdq-dispatch/src/cli/archify_status.rs",
    "hooks/rust/tdq-dispatch/src/cli/spec_cmd.rs",
    "hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd/**",
    "hooks/rust/tdq-dispatch/src/cli/team_cmd/**",
    "hooks/rust/tdq-dispatch/src/cli/state_cmd/gates.rs",
    "hooks/rust/tdq-dispatch/src/cli/state_cmd/lifecycle.rs",
    "hooks/rust/tdq-dispatch/src/cli/state_cmd/approve.rs",
    "hooks/rust/tdq-dispatch/src/cli/state_cmd/schema.rs",
    "scripts/tdq_state.py",
    "scripts/tdq_verify.py",
    "scripts/tdq_state_gates.py",
    "scripts/tdq_sandbox.py",
    "scripts/tdq_state_lifecycle.py",
    "scripts/tdq_state_io.py",
    "scripts/tdq_plan_scaffold.py",
    "scripts/tdq_meta_gate.py",
    "scripts/doc_lint.py",
    "scripts/tdq_finish.py",
    "scripts/tdq_archify.py",
    "scripts/tdq_team.py",
    "scripts/tdq_spec_sync.py",
    "tools/build_agy_plugin.py",
    "tools/patches/agy_*",
    "bin/*",
    "plugins/tdq-workflow-agy/bin/*",
    "hooks/rust/tdq-dispatch/prebuilt/**",
];

/// Orderly 4-tier path/scope classification outcome shared across PreToolUse and git-diff gates.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ScopeTierDecision {
    AllowDeclared,
    AllowExempt,
    WarningOnly {
        subrule: String,
        rule_id: String,
        message: String,
    },
    HubBackupRequired {
        reason: String,
    },
    DenyBlock {
        reason: String,
    },
}

/// Structured non-blocking warning written to `docs/tdq/artifacts/<slug>/scope-warnings.jsonl`.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct ScopeWarningRecord {
    pub ts: String,
    pub phase: String,
    pub req_id: String,
    pub tier: String,
    pub subrule: String,
    pub path: String,
    pub rule_id: String,
    pub blocking: bool,
    pub message: String,
}

/// Structured evaluation returned by `evaluate_git_diff_scope`.
#[derive(Debug, Clone, Default)]
pub struct GitDiffScopeReport {
    pub blocking: Vec<String>,
    pub hub_backup_required: Vec<String>,
    pub warnings: Vec<ScopeWarningRecord>,
    pub has_unverified_ssot: bool,
}

fn is_false(v: &bool) -> bool {
    !*v
}

#[derive(Debug, Clone)]
pub struct ParsedPlanTask {
    pub id: String,
    pub files: Vec<String>,
    pub m_ids: Vec<String>,
    pub test_cmd: String,
    pub fallback_cmd: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct SpecLedgerEntry {
    pub id: String,
    pub kind: String,
    pub owner_task: String,
    pub allowed_files: Vec<String>,
    pub test_cmd: String,
    pub cmd_sha256: String,
    pub receipt: Option<Value>,
    #[serde(default, skip_serializing_if = "is_false")]
    pub touches_hub: bool,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub related_tests: Vec<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub fallback_cmd: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub fallback_cmd_sha256: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub fallback_receipt: Option<Value>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct SpecLedger {
    pub schema_version: u32,
    pub slug: String,
    pub plan_sha256: String,
    pub allowed_files: Vec<String>,
    pub entries: Vec<SpecLedgerEntry>,
}

/// Compute lowercase hex SHA-256 over arbitrary bytes.
pub fn sha256_hex_bytes(data: &[u8]) -> String {
    format!("{:x}", Sha256::digest(data))
}

/// Compute lowercase hex SHA-256 over UTF-8 text.
pub fn sha256_hex_str(s: &str) -> String {
    sha256_hex_bytes(s.as_bytes())
}

/// Return true when slug begins with `YYYY-MM-DD-HHMM` and is `>= SDD2_MOC`.
pub fn is_sdd2_slug(slug: Option<&str>) -> bool {
    let Some(s) = slug else {
        return false;
    };
    let b = s.as_bytes();
    let valid_prefix = b.len() >= 15
        && b[0..4].iter().all(u8::is_ascii_digit)
        && b[4] == b'-'
        && b[5..7].iter().all(u8::is_ascii_digit)
        && b[7] == b'-'
        && b[8..10].iter().all(u8::is_ascii_digit)
        && b[10] == b'-'
        && b[11..15].iter().all(u8::is_ascii_digit);
    valid_prefix && &s[..15] >= SDD2_MOC
}

/// Canonical path `docs/tdq/.tdq-runtime/spec-ledger-<slug>.json`.
pub fn spec_ledger_path(workspace_root: &Path, slug: &str) -> PathBuf {
    runtime_dir_path(workspace_root).join(format!("spec-ledger-{}.json", slug))
}

/// Normalize slash direction, `./`, `//`, and `..` segments cleanly.
pub fn normalize_scope_path(raw: &str, keep_trailing_slash: bool) -> String {
    let s = raw.trim().replace('\\', "/");
    if s.is_empty() {
        return String::new();
    }
    let had_slash = s.ends_with('/');
    let leading_slash = s.starts_with('/');
    let mut stack: Vec<&str> = Vec::new();
    for part in s.split('/') {
        if part.is_empty() || part == "." {
            continue;
        }
        if part == ".." {
            if stack.last().is_some_and(|p| *p != "..") {
                stack.pop();
            } else if !leading_slash {
                stack.push("..");
            }
        } else {
            stack.push(part);
        }
    }
    let mut out = if leading_slash { "/".to_string() } else { String::new() };
    out.push_str(&stack.join("/"));
    if keep_trailing_slash && had_slash && !out.is_empty() && !out.ends_with('/') {
        out.push('/');
    }
    out
}

fn split_top_level_braces(inner: &str) -> Vec<String> {
    let mut parts = Vec::new();
    let mut buf = String::new();
    let mut depth = 0i32;
    for ch in inner.chars() {
        match ch {
            '{' => {
                depth += 1;
                buf.push(ch);
            }
            '}' => {
                depth -= 1;
                buf.push(ch);
            }
            ',' if depth == 0 => {
                parts.push(std::mem::take(&mut buf));
            }
            _ => buf.push(ch),
        }
    }
    parts.push(buf);
    parts
}

/// Expand `{a,b}` brace globs deterministically up to `cap` variants.
pub fn expand_brace_globs(pattern: &str, cap: usize) -> Vec<String> {
    let Some(open_idx) = pattern.find('{') else {
        return vec![pattern.to_string()];
    };
    let mut depth = 0i32;
    let mut close_idx = None;
    for (idx, ch) in pattern[open_idx..].char_indices() {
        if ch == '{' {
            depth += 1;
        } else if ch == '}' {
            depth -= 1;
            if depth == 0 {
                close_idx = Some(open_idx + idx);
                break;
            }
        }
    }
    let Some(close_i) = close_idx else {
        return vec![pattern.to_string()];
    };
    let (prefix, inner, suffix) = (&pattern[..open_idx], &pattern[open_idx + 1..close_i], &pattern[close_i + 1..]);
    let mut out = Vec::new();
    for alt in split_top_level_braces(inner) {
        for tail in expand_brace_globs(suffix, cap) {
            let combined = format!("{}{}{}", prefix, alt, tail);
            for expanded in expand_brace_globs(&combined, cap) {
                if !out.contains(&expanded) {
                    out.push(expanded);
                }
                if out.len() >= cap {
                    return out;
                }
            }
        }
    }
    if out.is_empty() { vec![pattern.to_string()] } else { out }
}

/// Return pattern plus bidirectional 6-surface plugin mirror counterparts.
pub fn mirror_variants(norm_pat: &str) -> Vec<String> {
    let mut out = vec![norm_pat.to_string()];
    let low = norm_pat.to_lowercase();
    for (a, b) in SDD2_MIRROR_PAIRS {
        let a_dir = a.trim_end_matches('/');
        let b_dir = b.trim_end_matches('/');
        if low.starts_with(a) {
            let cand = format!("{}{}", b, &norm_pat[a.len()..]);
            if !out.contains(&cand) {
                out.push(cand);
            }
        } else if low == a_dir && !out.iter().any(|x| x == b_dir) {
            out.push(b_dir.to_string());
        } else if low.starts_with(b) {
            let cand = format!("{}{}", a, &norm_pat[b.len()..]);
            if !out.contains(&cand) {
                out.push(cand);
            }
        } else if low == b_dir && !out.iter().any(|x| x == a_dir) {
            out.push(a_dir.to_string());
        }
    }
    out
}

/// Exempt `tests/`, `docs/tdq/`, and `docs/workinglog/` from product `Chạm:` lock.
pub fn is_exempt_scope_path(rel_norm: &str) -> bool {
    let low = normalize_scope_path(rel_norm, false).to_lowercase();
    matches!(low.as_str(), "tests" | "docs/tdq" | "docs/workinglog")
        || low.starts_with("tests/")
        || low.starts_with("docs/tdq/")
        || low.starts_with("docs/workinglog/")
}

fn fold_scope_case(s: &str) -> String {
    if cfg!(any(target_os = "macos", target_os = "windows")) {
        s.to_lowercase()
    } else {
        s.to_string()
    }
}

fn strip_glob_prefix(pat: &str) -> Option<&str> {
    if let Some(p) = pat.strip_suffix("/**") {
        Some(p.trim_end_matches('/'))
    } else if let Some(p) = pat.strip_suffix("/*") {
        Some(p.trim_end_matches('/'))
    } else {
        pat.strip_suffix('/').map(|p| p.trim_end_matches('/'))
    }
}

fn glob_to_regex(pat: &str) -> Option<Regex> {
    let mut rx = String::from(if cfg!(any(target_os = "macos", target_os = "windows")) {
        "(?i)^"
    } else {
        "^"
    });
    let mut rest = pat;
    while !rest.is_empty() {
        if let Some(after) = rest.strip_prefix("**/") {
            rx.push_str("(?:.*/)?");
            rest = after;
        } else if let Some(after) = rest.strip_prefix("**") {
            rx.push_str(".*");
            rest = after;
        } else if let Some(after) = rest.strip_prefix('*') {
            rx.push_str("[^/]*");
            rest = after;
        } else if let Some(ch) = rest.chars().next() {
            rx.push_str(&regex::escape(&ch.to_string()));
            rest = &rest[ch.len_utf8()..];
        }
    }
    rx.push('$');
    Regex::new(&rx).ok()
}

fn has_windows_drive_prefix(s: &str) -> bool {
    let b = s.as_bytes();
    b.len() >= 2 && b[0].is_ascii_alphabetic() && b[1] == b':'
}

fn is_bare_wildcard_scope_pattern(np: &str) -> bool {
    let clean = np.trim_end_matches('/');
    if clean.is_empty()
        || clean == "."
        || clean == ".."
        || clean.starts_with('/')
        || clean.starts_with("../")
        || has_windows_drive_prefix(clean)
    {
        return true;
    }
    clean.split('/').all(|seg| matches!(seg, "" | "." | "*" | "**"))
}

fn is_protected_scope_path(norm_rel: &str) -> bool {
    let low = norm_rel.trim_end_matches('/').to_ascii_lowercase();
    is_scope_warnings_rel(&low)
        || matches!(
            low.as_str(),
            "docs/tdq"
                | "docs/tdq/state.json"
                | "docs/tdq/state.md"
                | "docs/tdq/mcp-policy.json"
                | "docs/tdq/.tdq-runtime"
                | ".tdq-runtime"
                | ".git"
                | "memory"
                | "docs/tdq/memory"
                | ".gemini/tdq-memory"
        )
        || low.starts_with("docs/tdq/.tdq-runtime/")
        || low.starts_with(".tdq-runtime/")
        || low.starts_with(".git/")
        || low.starts_with("memory/")
        || low.starts_with("docs/tdq/memory/")
        || low.starts_with(".gemini/tdq-memory/")
}

fn has_balanced_braces(s: &str) -> bool {
    let mut depth = 0i32;
    for ch in s.chars() {
        match ch {
            '{' => depth += 1,
            '}' => {
                depth -= 1;
                if depth < 0 {
                    return false;
                }
            }
            _ => {}
        }
    }
    depth == 0
}

fn is_valid_single_scope_target(raw_clean: &str) -> bool {
    let mut t = raw_clean.trim();
    while let Some(rest) = t.strip_prefix("./") {
        t = rest;
    }
    let clean = t.trim_end_matches('/');
    if clean.is_empty()
        || clean == "."
        || clean == ".."
        || clean.starts_with('/')
        || has_windows_drive_prefix(clean)
        || clean.contains('\0')
        || clean.chars().any(|c| matches!(c, '*' | '?' | '[' | ']'))
        || clean.split('/').any(|seg| seg == "..")
    {
        return false;
    }
    let norm = normalize_scope_path(clean, false);
    !norm.is_empty() && !is_bare_wildcard_scope_pattern(&norm) && !is_protected_scope_path(&norm)
}

/// Validate and normalize `tdq state lech add --kind scope --target <rel_path>`.
pub fn validate_lech_scope_target(raw_target: &str) -> Result<String, String> {
    let s = raw_target.trim().replace('\\', "/");
    let mut trimmed = s.as_str();
    while let Some(rest) = trimmed.strip_prefix("./") {
        trimmed = rest;
    }
    if trimmed.is_empty() || !has_balanced_braces(trimmed) {
        return Err("lech add --kind scope requires a valid workspace-relative --target <rel_path>.".into());
    }
    let first_brace = trimmed.find('{');
    let first_slash = trimmed.find('/');
    if first_brace.is_some_and(|bi| first_slash.is_none_or(|si| bi < si)) {
        return Err("lech add --kind scope rejects root-wide brace expansions.".into());
    }
    let expanded = expand_brace_globs(trimmed, 256);
    if expanded.iter().any(|exp| !is_valid_single_scope_target(exp)) {
        return Err("lech add --kind scope rejects wildcards, '..', external paths, and protected TDQ/git paths.".into());
    }
    let norm_t = normalize_scope_path(trimmed, true);
    if norm_t.is_empty() || is_bare_wildcard_scope_pattern(&norm_t) || is_protected_scope_path(&norm_t) {
        return Err("lech add --kind scope requires a non-protected workspace-relative --target <rel_path>.".into());
    }
    Ok(norm_t)
}

/// Return true when target matches pattern after brace, mirror, prefix, and glob expansion.
pub fn scope_pattern_matches(pattern: &str, target: &str) -> bool {
    let norm_t = normalize_scope_path(target, false);
    if norm_t.is_empty() || norm_t.starts_with('/') || norm_t == ".." || norm_t.starts_with("../") {
        return false;
    }
    let t_cmp = fold_scope_case(&norm_t);
    for exp in expand_brace_globs(pattern, 256) {
        let np = normalize_scope_path(&exp, true);
        if is_bare_wildcard_scope_pattern(&np) {
            continue;
        }
        for var in mirror_variants(&np) {
            if is_bare_wildcard_scope_pattern(&var) {
                continue;
            }
            if let Some(dir_base) = strip_glob_prefix(&var) {
                if dir_base.is_empty() {
                    continue;
                }
                let b_cmp = fold_scope_case(dir_base);
                if t_cmp == b_cmp || t_cmp.starts_with(&format!("{}/", b_cmp)) {
                    return true;
                }
            } else if var.contains('*') {
                if glob_to_regex(&var).is_some_and(|re| re.is_match(&norm_t)) {
                    return true;
                }
            } else if t_cmp == fold_scope_case(&var) {
                return true;
            }
        }
    }
    false
}

/// Return normalized targets for active `lech_spec` entries with `kind == "scope"`.
pub fn extract_lech_scope_targets(lech_spec: &[Value]) -> Vec<String> {
    let mut out = Vec::new();
    for item in lech_spec {
        if item.get("kind").and_then(Value::as_str) != Some("scope") {
            continue;
        }
        let st = item.get("trang_thai").and_then(Value::as_str).unwrap_or("");
        if !matches!(st, "cho" | "duyet") {
            continue;
        }
        let raw = item.get("target").and_then(Value::as_str).unwrap_or("");
        let tgt = normalize_scope_path(raw, true);
        if !tgt.is_empty() && !out.contains(&tgt) {
            out.push(tgt);
        }
    }
    out
}

/// Return exact normalized targets for active `lech_spec` entries with `kind == "hub_scope"` and non-empty `backup_ref`.
pub fn extract_lech_hub_scope_targets(lech_spec: &[Value]) -> Vec<String> {
    let mut out = Vec::new();
    for item in lech_spec {
        if item.get("kind").and_then(Value::as_str) != Some("hub_scope") {
            continue;
        }
        let st = item.get("trang_thai").and_then(Value::as_str).unwrap_or("");
        if !matches!(st, "cho" | "duyet") {
            continue;
        }
        let backup_ref = item.get("backup_ref").and_then(Value::as_str).unwrap_or("").trim();
        if backup_ref.is_empty() {
            continue;
        }
        let raw = item.get("target").and_then(Value::as_str).unwrap_or("");
        let tgt = normalize_scope_path(raw, false);
        if !tgt.is_empty() && !out.contains(&tgt) {
            out.push(tgt);
        }
    }
    out
}

/// Return true when `norm_rel` targets `docs/tdq/artifacts/*/scope-warnings.jsonl`.
pub fn is_scope_warnings_rel(norm_rel: &str) -> bool {
    let low = norm_rel.trim_end_matches('/').to_ascii_lowercase();
    low.starts_with("docs/tdq/artifacts/") && low.ends_with("/scope-warnings.jsonl")
}

fn is_tier1_exempt_doc(norm_rel: &str) -> bool {
    let low = norm_rel.trim_end_matches('/').to_ascii_lowercase();
    low == "docs/tdq"
        || low.starts_with("docs/tdq/")
        || low == "docs/workinglog"
        || low.starts_with("docs/workinglog/")
}

fn is_exempt_boundary(low_parts: &[String]) -> bool {
    matches!(
        low_parts.iter().map(String::as_str).collect::<Vec<_>>().as_slice(),
        ["tests"] | ["docs", "tdq"] | ["docs", "workinglog"] | ["docs", "architecture"]
    )
}

fn strip_lexical_workspace_prefix<'a>(raw_fwd: &'a str, root: &Path) -> Option<&'a str> {
    let mut prefixes = vec![root.to_string_lossy().replace('\\', "/").trim_end_matches('/').to_string()];
    if let Some(canon) = canonical_or_ancestor(root) {
        let c = canon.trim_end_matches('/').to_string();
        if !prefixes.contains(&c) {
            prefixes.push(c);
        }
    }
    let folded_raw = fold_scope_case(raw_fwd);
    for pfx in prefixes {
        if pfx.is_empty() {
            continue;
        }
        let fp = fold_scope_case(&format!("{pfx}/"));
        if folded_raw.starts_with(&fp) {
            return Some(&raw_fwd[fp.len()..]);
        }
    }
    None
}

fn check_parts_not_symlink(workspace_root: Option<&Path>, parts: &[String], rel_str: &str) -> Result<(), String> {
    let Some(root) = workspace_root else {
        return Ok(());
    };
    let mut cur = root.to_path_buf();
    for seg in parts {
        cur.push(seg);
    }
    if fs::symlink_metadata(&cur).is_ok_and(|m| m.file_type().is_symlink()) {
        return Err(format!("Symlink component blocked: {rel_str}"));
    }
    Ok(())
}

fn walk_rel_segments_strict(rel_str: &str, workspace_root: Option<&Path>) -> Result<String, String> {
    let mut parts: Vec<String> = Vec::new();
    let mut low_parts: Vec<String> = Vec::new();
    let mut exempt_floor: Option<usize> = None;
    for seg in rel_str.split(['/', '\\']) {
        if seg.is_empty() || seg == "." {
            continue;
        }
        if seg == ".." {
            if parts.is_empty() {
                return Err(format!("Path traversal escapes workspace: {rel_str}"));
            }
            if exempt_floor.is_some_and(|floor| parts.len() <= floor) {
                return Err(format!("Path traversal climbs out of exempt directory: {rel_str}"));
            }
            parts.pop();
            low_parts.pop();
            continue;
        }
        parts.push(seg.to_string());
        low_parts.push(seg.to_ascii_lowercase());
        // Check symlink before a subsequent `..` can pop this segment (prevents `docs/tdq/sym/../x` bypass).
        check_parts_not_symlink(workspace_root, &parts, rel_str)?;
        if is_exempt_boundary(&low_parts) {
            let d = parts.len();
            exempt_floor = Some(exempt_floor.map_or(d, |cur| cur.min(d)));
        }
    }
    if parts.is_empty() {
        return Err(format!("Normalized path is empty: {rel_str}"));
    }
    Ok(parts.join("/"))
}

/// Resolve workspace-relative path strictly, keeping intra-workspace `..` while blocking escapes and symlinks.
pub fn resolve_scope_rel_strict(raw_rel: &str, workspace_root: Option<&Path>) -> Result<String, String> {
    let trimmed = raw_rel.trim();
    if trimmed.is_empty() || trimmed.contains('\0') {
        return Err("Empty or NUL scope path".to_string());
    }
    let bytes = trimmed.as_bytes();
    let is_abs = trimmed.starts_with('/') || trimmed.starts_with('\\') || (bytes.len() >= 2 && bytes[1] == b':');
    if !is_abs {
        return walk_rel_segments_strict(trimmed, workspace_root);
    }
    let raw_fwd = if trimmed.starts_with(r"\\?\") { normalize_windows_verbatim_str(trimmed) } else { trimmed.replace('\\', "/") };
    if let Some(root) = workspace_root {
        if let Some(lex_rel) = strip_lexical_workspace_prefix(&raw_fwd, root) {
            return walk_rel_segments_strict(lex_rel, workspace_root);
        }
        let has_dotdot = raw_fwd.split('/').any(|s| s == "..");
        if !has_dotdot {
            if let Some(rel) = resolve_rel_within_workspace(trimmed, root) {
                if !rel.is_empty() {
                    return walk_rel_segments_strict(&rel, workspace_root);
                }
            }
        }
    }
    Err(format!("Absolute path outside workspace: {trimmed}"))
}

fn check_prefix_symlinks(workspace_root: Option<&Path>, norm_rel: &str) -> Result<(), String> {
    let Some(root) = workspace_root else {
        return Ok(());
    };
    let mut cur = root.to_path_buf();
    for seg in norm_rel.split('/').filter(|s| !s.is_empty()) {
        cur.push(seg);
        if let Ok(meta) = fs::symlink_metadata(&cur) {
            if meta.file_type().is_symlink() {
                return Err(format!("Symlink component blocked: {norm_rel}"));
            }
        }
    }
    Ok(())
}

fn strip_rust_comments(src: &str) -> String {
    let mut out = String::with_capacity(src.len());
    let b = src.as_bytes();
    let (mut i, mut in_str) = (0usize, false);
    while i < b.len() {
        if !in_str && i + 1 < b.len() && b[i] == b'/' && b[i + 1] == b'/' {
            while i < b.len() && b[i] != b'\n' { i += 1; }
        } else if !in_str && i + 1 < b.len() && b[i] == b'/' && b[i + 1] == b'*' {
            i += 2;
            while i + 1 < b.len() && !(b[i] == b'*' && b[i + 1] == b'/') { i += 1; }
            i = (i + 2).min(b.len());
            out.push(' ');
        } else {
            let ch = src[i..].chars().next().unwrap();
            if ch == '"' && (i == 0 || b[i - 1] != b'\\') { in_str = !in_str; }
            out.push(ch);
            i += ch.len_utf8();
        }
    }
    out
}

fn has_ungated_pub_exports(stripped: &str) -> bool {
    stripped.lines().map(str::trim_start).any(|ln| {
        ln.starts_with("pub fn ")
            || ln.starts_with("pub async fn ")
            || ln.starts_with("pub struct ")
            || ln.starts_with("pub enum ")
            || ln.starts_with("pub mod ")
    })
}

fn is_verified_rust_module_tests_rs(workspace_root: Option<&Path>, norm_rel: &str) -> bool {
    let Some(root) = workspace_root else { return false };
    let target = root.join(norm_rel);
    if target.is_file() {
        let Ok(raw) = fs::read_to_string(&target) else { return false };
        let stripped_t = strip_rust_comments(&raw);
        let compact_t: String = stripped_t.split_whitespace().collect::<Vec<_>>().join(" ");
        if compact_t.starts_with("#![cfg(test)]") { return true; }
        if has_ungated_pub_exports(&stripped_t) { return false; }
    }
    let Some(mod_rs) = target.parent().map(|p| p.join("mod.rs")) else { return false };
    let Ok(mod_raw) = fs::read_to_string(&mod_rs) else { return false };
    let compact: String = strip_rust_comments(&mod_raw).split_whitespace().collect::<Vec<_>>().join(" ");
    if compact.contains("pub mod tests;") { return false; }
    let gated = compact.matches("#[cfg(test)] mod tests;").count();
    gated > 0 && gated == compact.matches("mod tests;").count()
}

/// Validate log or JSONL payload text against code-syntax, NUL, and malformed JSONL rules.
pub fn validate_log_or_jsonl_text(text: &str, is_jsonl: bool) -> Result<(), String> {
    if text.as_bytes().contains(&0) {
        return Err("NUL byte rejected in log/jsonl".to_string());
    }
    if is_jsonl {
        for (idx, line) in text.lines().enumerate() {
            let s = line.trim();
            if s.is_empty() { continue; }
            if s.starts_with("#!") { return Err("Shebang rejected in jsonl".to_string()); }
            let val: Value = serde_json::from_str(s).map_err(|e| format!("Invalid JSONL line {}: {e}", idx + 1))?;
            if !val.is_object() { return Err(format!("JSONL line {} must be a JSON object", idx + 1)); }
        }
        return Ok(());
    }
    for line in text.lines() {
        let low = line.trim_start().to_ascii_lowercase();
        if low.starts_with("#!") || low.starts_with("import ") || low.starts_with("from ")
            || low.starts_with("def ") || low.starts_with("fn ") || low.starts_with("pub fn ")
            || low.starts_with("<script")
        {
            return Err("Code syntax rejected in log file".to_string());
        }
    }
    Ok(())
}

fn validate_log_or_jsonl_payload(path: &Path, is_jsonl: bool) -> Result<(), String> {
    let Ok(bytes) = fs::read(path) else { return Ok(()) };
    if bytes.contains(&0) {
        return Err("NUL byte rejected in log/jsonl".to_string());
    }
    let Ok(text) = std::str::from_utf8(&bytes) else {
        return Err("Invalid UTF-8 in log/jsonl".to_string());
    };
    validate_log_or_jsonl_text(text, is_jsonl)
}

fn classify_tier2a_log_or_artifact(workspace_root: Option<&Path>, norm_rel: &str) -> Option<ScopeTierDecision> {
    let low = norm_rel.to_ascii_lowercase();
    let in_logs = low == "docs/tdq/logs" || low.starts_with("docs/tdq/logs/");
    let in_art = low.starts_with("docs/tdq/artifacts/");
    if !in_logs && !in_art { return None; }
    let ext = Path::new(&low).extension().and_then(|s| s.to_str()).unwrap_or("");
    let script_ext = matches!(ext, "sh" | "bash" | "zsh" | "py" | "rs" | "js" | "ts" | "ps1" | "bat" | "cmd");
    if in_art && !matches!(ext, "log" | "jsonl") && !script_ext { return None; }
    if !matches!(ext, "log" | "jsonl") {
        return Some(ScopeTierDecision::DenyBlock { reason: format!("Disallowed extension under logs/artifacts: {norm_rel}") });
    }
    if let Some(p) = workspace_root.map(|r| r.join(norm_rel)).filter(|p| p.is_file()) {
        if let Err(err) = validate_log_or_jsonl_payload(&p, ext == "jsonl") {
            return Some(ScopeTierDecision::DenyBlock { reason: err });
        }
    }
    let subrule = if in_logs { "2a_clean_log" } else { "2a_clean_artifact_jsonl" };
    Some(ScopeTierDecision::WarningOnly {
        subrule: subrule.to_string(),
        rule_id: "TDQ-T2-LOG".to_string(),
        message: format!("Clean log/artifact recorded under scope_audit_warnings: {norm_rel}"),
    })
}

fn is_rust_module_tests_rel(low: &str) -> bool {
    low.starts_with("hooks/rust/") && low.contains("/src/") && low.ends_with("/tests.rs")
}

fn classify_tier2b_test(workspace_root: Option<&Path>, norm_rel: &str) -> Option<ScopeTierDecision> {
    let low = norm_rel.to_ascii_lowercase();
    let py_test = low.starts_with("tests/") && low.ends_with(".py") && !low.contains("/__pycache__/") && !low.ends_with(".pyc");
    let segs: Vec<&str> = low.split('/').collect();
    let rust_integ = segs.len() >= 5 && segs[0] == "hooks" && segs[1] == "rust" && segs[3] == "tests" && low.ends_with(".rs");
    if py_test || rust_integ {
        return Some(ScopeTierDecision::WarningOnly {
            subrule: "2b_verified_test".to_string(),
            rule_id: "TDQ-T2-TEST".to_string(),
            message: format!("Verified test path outside Cham: {norm_rel}"),
        });
    }
    if is_rust_module_tests_rel(&low) {
        if is_verified_rust_module_tests_rs(workspace_root, norm_rel) {
            return Some(ScopeTierDecision::WarningOnly {
                subrule: "2b_verified_rust_tests_rs".to_string(),
                rule_id: "TDQ-T2-TEST".to_string(),
                message: format!("Verified #[cfg(test)] tests.rs outside Cham: {norm_rel}"),
            });
        }
        return Some(ScopeTierDecision::DenyBlock {
            reason: format!("Un-gated */tests.rs missing #[cfg(test)] mod tests;: {norm_rel}"),
        });
    }
    None
}

fn is_tier2c_ssot_path(norm_low: &str) -> bool {
    norm_low.starts_with("docs/architecture/")
        || norm_low == "scripts/defaults/token-budget.json"
        || norm_low == "plugins/tdq-workflow-agy/scripts/defaults/token-budget.json"
}

fn matches_scope_list(patterns: &[String], norm_rel: &str) -> bool {
    patterns.iter().any(|pat| scope_pattern_matches(pat, norm_rel))
}

fn classify_tier3_hub(
    norm_rel: &str,
    phase: &str,
    allowed_patterns: &[String],
    hub_scope_targets: &[String],
    is_pre_tool_use: bool,
) -> ScopeTierDecision {
    if matches_scope_list(allowed_patterns, norm_rel) {
        if is_pre_tool_use && phase != "implement" && phase != "qc" {
            return ScopeTierDecision::DenyBlock {
                reason: format!("Hub edits disallowed during phase '{phase}': {norm_rel}"),
            };
        }
        return ScopeTierDecision::AllowDeclared;
    }
    let folded = fold_scope_case(norm_rel);
    if phase != "report" && hub_scope_targets.iter().any(|t| fold_scope_case(t) == folded) {
        return ScopeTierDecision::AllowDeclared;
    }
    ScopeTierDecision::HubBackupRequired {
        reason: format!(
            "Undeclared CORE_HUB_FILES touch `{norm_rel}` — run `tdq state lech hub-backup --file {norm_rel} --reason \"...\"`"
        ),
    }
}

#[allow(clippy::too_many_arguments)]
fn classify_non_hub_scope_path(
    norm: &str,
    workspace_root: Option<&Path>,
    phase: &str,
    allowed_patterns: &[String],
    lech_targets: &[String],
    qc_round_targets: &[String],
    is_pre_tool_use: bool,
    ssot_verified: bool,
) -> ScopeTierDecision {
    if let Some(d) = classify_tier2a_log_or_artifact(workspace_root, norm) {
        return d;
    }
    if is_tier1_exempt_doc(norm) {
        return ScopeTierDecision::AllowExempt;
    }
    let low = norm.to_ascii_lowercase();
    if is_tier2c_ssot_path(&low) && is_pre_tool_use && (phase != "implement" || !matches_scope_list(allowed_patterns, norm)) {
        return ScopeTierDecision::DenyBlock { reason: format!("SSOT-derived output `{norm}` must be generated by CLI, not edited manually") };
    }
    if matches_scope_list(allowed_patterns, norm) || matches_scope_list(lech_targets, norm) {
        return ScopeTierDecision::AllowDeclared;
    }
    if matches_scope_list(qc_round_targets, norm) {
        return ScopeTierDecision::WarningOnly { subrule: "2d_qc_round_cham".to_string(), rule_id: "TDQ-T2-QC".to_string(), message: format!("Bounded non-Hub QC round fix recorded: {norm}") };
    }
    if let Some(d) = classify_tier2b_test(workspace_root, norm) {
        return d;
    }
    if is_tier2c_ssot_path(&low) && ssot_verified {
        return ScopeTierDecision::WarningOnly { subrule: "2c_ssot_verified".to_string(), rule_id: "TDQ-T2-SSOT".to_string(), message: format!("Verified SSOT-derived output recorded: {norm}") };
    }
    if is_tier2c_ssot_path(&low) {
        return ScopeTierDecision::DenyBlock { reason: format!("Unverified SSOT-derived drift: {norm}") };
    }
    ScopeTierDecision::DenyBlock { reason: format!("Undeclared path outside Cham:/tier2: {norm}") }
}

/// Classify `raw_rel` through Resolve+Fold -> Tier 0 -> Tier 3 -> Tier 2a -> Tier 1 -> Tier 2c PreToolUse -> Declared -> Tier 2d/2b/2c -> Tier 4.
#[allow(clippy::too_many_arguments)]
pub fn classify_scope_path(
    raw_rel: &str,
    workspace_root: Option<&Path>,
    phase: &str,
    allowed_patterns: &[String],
    lech_targets: &[String],
    hub_scope_targets: &[String],
    qc_round_targets: &[String],
    is_pre_tool_use: bool,
    ssot_verified: bool,
    git_mode: Option<&str>,
) -> ScopeTierDecision {
    let norm = match resolve_scope_rel_strict(raw_rel, workspace_root) {
        Ok(n) => n,
        Err(reason) => return ScopeTierDecision::DenyBlock { reason },
    };
    if git_mode == Some("120000") {
        return ScopeTierDecision::DenyBlock { reason: format!("Git symlink mode 120000 blocked: {norm}") };
    }
    if let Err(reason) = check_prefix_symlinks(workspace_root, &norm) {
        return ScopeTierDecision::DenyBlock { reason };
    }
    if crate::cli::team_cmd::is_secret_blocked_path(&norm) {
        return ScopeTierDecision::DenyBlock { reason: format!("Secret path blocked: {norm}") };
    }
    if is_protected_scope_path(&norm) || is_scope_warnings_rel(&norm) {
        return ScopeTierDecision::DenyBlock { reason: format!("Protected TDQ internal path blocked: {norm}") };
    }
    if is_core_hub_file(&norm) {
        return classify_tier3_hub(&norm, phase, allowed_patterns, hub_scope_targets, is_pre_tool_use);
    }
    classify_non_hub_scope_path(
        &norm, workspace_root, phase, allowed_patterns, lech_targets, qc_round_targets, is_pre_tool_use, ssot_verified,
    )
}

/// Extract paths from `Chạm:`/`Sinh ra:`, preserving slashless workspace root files (`is_file()`).
pub fn extract_paths_from_scope_line(raw: &str, workspace_root: Option<&Path>) -> Vec<String> {
    let mut out = extract_paths_from_text(raw);
    if let Some(root) = workspace_root {
        for tok_raw in extract_backtick_tokens(raw) {
            let tok = tok_raw.trim().trim_matches(',');
            if tok.is_empty() || tok.contains('/') || tok.contains('\\') || tok.contains(' ') {
                continue;
            }
            if tok.contains('.') && !tok.starts_with('-') && root.join(tok).is_file() && !out.iter().any(|x| x == tok) {
                out.push(tok.to_string());
            }
        }
    }
    out
}

/// Extract bounded (`<= 10`/round) non-Hub files declared under `## QC vòng N`, plus Hub escalation warnings.
pub fn extract_plan_qc_round_files(plan_text: &str, workspace_root: Option<&Path>) -> (Vec<String>, Vec<String>) {
    let (mut allowed, mut hub_warnings) = (Vec::new(), Vec::new());
    let (mut in_fence, mut in_qc_round, mut round_count) = (false, false, 0usize);
    for ln in plan_text.lines() {
        let t = ln.trim();
        if t.starts_with("```") || t.starts_with("~~~") { in_fence = !in_fence; continue; }
        if in_fence { continue; }
        if t.starts_with("## ") {
            in_qc_round = is_qc_round_heading(t);
            round_count = 0;
            continue;
        }
        if !in_qc_round { continue; }
        let body = t.strip_prefix("- ").or_else(|| t.strip_prefix("* ")).unwrap_or(t).trim_start();
        let clean = body.replace("**", "");
        let Some((lbl, rest)) = clean.split_once(':') else { continue };
        if !matches!(lbl.trim().to_ascii_lowercase().as_str(), "chạm" | "files" | "sinh ra" | "deliverables") {
            continue;
        }
        for p in extract_paths_from_scope_line(rest, workspace_root) {
            for exp in expand_brace_globs(&p, 64) {
                let norm = normalize_scope_path(&exp, false);
                if norm.is_empty() || crate::cli::team_cmd::is_secret_blocked_path(&norm) || is_protected_scope_path(&norm) {
                    continue;
                }
                if is_core_hub_file(&norm) {
                    if !hub_warnings.contains(&norm) { hub_warnings.push(norm); }
                } else if round_count < 10 && !allowed.contains(&norm) {
                    allowed.push(norm);
                    round_count += 1;
                }
            }
        }
    }
    (allowed, hub_warnings)
}

/// Extract ordered `(task_id, mark)` pairs from non-fenced task checkboxes (`T*`/`QC*`), excluding `Q<N>`.
pub fn parse_plan_tick_marks(plan_text: &str) -> Vec<(String, char)> {
    static ID_RE: OnceLock<Regex> = OnceLock::new();
    static Q_RE: OnceLock<Regex> = OnceLock::new();
    let id_re = ID_RE.get_or_init(|| Regex::new(r"^(?:[-*]\s*\[[ ~x>]\]\s*)?\*\*([A-Za-z][A-Za-z0-9.]*)\*\*").unwrap());
    let q_re = Q_RE.get_or_init(|| Regex::new(r"^Q\d+$").unwrap());
    let (mut out, mut in_fence) = (Vec::new(), false);
    for ln in plan_text.lines() {
        let t = ln.trim();
        if t.starts_with("```") || t.starts_with("~~~") { in_fence = !in_fence; continue; }
        if in_fence { continue; }
        let Some(mark) = parse_task_checkbox(ln) else { continue };
        let Some(cap) = id_re.captures(t) else { continue };
        let id = cap[1].to_string();
        if !q_re.is_match(&id) { out.push((id, mark)); }
    }
    out
}

/// Compare `before_text` and `after_text` task checkboxes and build `[TDQ:PROGRESS]` pulse when changed.
pub fn format_plan_tick_progress_note(before_text: &str, after_text: &str, doc_lang: &str) -> Option<String> {
    let before = parse_plan_tick_marks(before_text);
    let after = parse_plan_tick_marks(after_text);
    if after.is_empty() || before == after { return None; }
    let bmap: BTreeMap<&str, char> = before.iter().map(|(id, m)| (id.as_str(), *m)).collect();
    let done = after.iter().filter(|(_, m)| *m == 'x').count();
    let total = after.len();
    let rem = total.saturating_sub(done);
    let newly_done: Vec<&str> = after.iter().filter(|(id, m)| *m == 'x' && bmap.get(id.as_str()) != Some(&'x')).map(|(id, _)| id.as_str()).collect();
    let started: Vec<&str> = after.iter().filter(|(id, m)| matches!(*m, '~' | '>') && bmap.get(id.as_str()) != Some(m)).map(|(id, _)| id.as_str()).collect();
    let added: Vec<&str> = after.iter().filter(|(id, _)| !bmap.contains_key(id.as_str())).map(|(id, _)| id.as_str()).collect();
    let mut parts = Vec::new();
    if doc_lang.eq_ignore_ascii_case("en") {
        parts.push(format!("[TDQ:PROGRESS] Plan: {done}/{total} done"));
        if !newly_done.is_empty() { parts.push(format!("finished {}", newly_done.join(", "))); }
        if !started.is_empty() { parts.push(format!("started {}", started.join(", "))); }
        if !added.is_empty() { parts.push(format!("added {} tasks ({})", added.len(), added.join(", "))); }
        parts.push(format!("{rem} remaining (share naturally in chat without raw tags)."));
    } else {
        parts.push(format!("[TDQ:PROGRESS] Tiến độ plan: đã xong {done}/{total} task"));
        if !newly_done.is_empty() { parts.push(format!("vừa xong {}", newly_done.join(", "))); }
        if !started.is_empty() { parts.push(format!("đang làm {}", started.join(", "))); }
        if !added.is_empty() { parts.push(format!("đợt này phân/mở thêm {} task ({})", added.len(), added.join(", "))); }
        parts.push(format!("còn lại {rem} task (kể tự nhiên trong chat, không chép nhãn máy)."));
    }
    Some(parts.join(", "))
}

/// Return true when rel_target is exempt, matches allowed patterns, or matches `lech(scope)`.
pub fn check_path_in_allowed_scope(
    rel_target: &str,
    allowed_patterns: &[String],
    lech_targets: &[String],
) -> bool {
    let norm_t = normalize_scope_path(rel_target, false);
    if norm_t.is_empty() || norm_t.starts_with('/') || norm_t == ".." || norm_t.starts_with("../") {
        return false;
    }
    if is_exempt_scope_path(&norm_t) {
        return true;
    }
    allowed_patterns
        .iter()
        .chain(lech_targets.iter())
        .any(|pat| scope_pattern_matches(pat, &norm_t))
}

fn step_fence(marker: Option<&'static str>, line: &str) -> (Option<&'static str>, bool) {
    let t = line.trim_start();
    let tok = if t.starts_with("```") {
        Some("```")
    } else if t.starts_with("~~~") {
        Some("~~~")
    } else {
        None
    };
    match (tok, marker) {
        (None, Some(_)) => (marker, true),
        (None, None) => (None, false),
        (Some(tk), None) => (Some(tk), true),
        (Some(tk), Some(m)) if tk == m => (None, true),
        (Some(_), Some(_)) => (marker, true),
    }
}

fn is_cham_or_sinh_ra_label(clean_lower: &str) -> Option<&'static str> {
    if clean_lower.starts_with("sinh ra:") {
        return Some("sinh_ra");
    }
    for pfx in ["chạm", "cham"] {
        if let Some(after) = clean_lower.strip_prefix(pfx) {
            let rest = after.trim_start();
            if rest.starts_with(':') {
                return Some("cham");
            }
            if let Some(sub) = rest.strip_prefix('/') {
                let sub_t = sub.trim_start();
                if let Some(after_sr) = sub_t.strip_prefix("sinh ra") {
                    if after_sr.trim_start().starts_with(':') {
                        return Some("cham");
                    }
                }
            }
        }
    }
    None
}

fn extract_backtick_tokens(text: &str) -> Vec<String> {
    let mut out = Vec::new();
    let mut rest = text;
    while let Some(s) = rest.find('`') {
        let after = &rest[s + 1..];
        let Some(e) = after.find('`') else { break };
        out.push(after[..e].to_string());
        rest = &after[e + 1..];
    }
    out
}

/// Extract relative path tokens (backtick-first, regex fallback) from Plan/Spec text.
pub fn extract_paths_from_text(text: &str) -> Vec<String> {
    static TOKEN_RE: OnceLock<Regex> = OnceLock::new();
    let mut found = Vec::new();
    for tok in extract_backtick_tokens(text) {
        let c = tok.trim().replace('\\', "/");
        if (c.contains('/') || SDD2_ROOT_FILES.contains(&c.as_str())) && !found.contains(&c) {
            found.push(c);
        }
    }
    if found.is_empty() {
        let re = TOKEN_RE.get_or_init(|| {
            Regex::new(r#"(?:^|[\s,'"(])([A-Za-z0-9_./{}*-]+(?:/[A-Za-z0-9_./{}*-]*|\.[A-Za-z0-9]+))"#).unwrap()
        });
        for cap in re.captures_iter(text) {
            let c = cap[1].trim().replace('\\', "/");
            if (c.contains('/') || SDD2_ROOT_FILES.contains(&c.as_str())) && !found.contains(&c) {
                found.push(c);
            }
        }
    }
    found
}

fn extract_req_m_ids_ledger(body: &str) -> Vec<String> {
    static OOS_RE: OnceLock<Regex> = OnceLock::new();
    static M_RE: OnceLock<Regex> = OnceLock::new();
    static NON_1C_RE: OnceLock<Regex> = OnceLock::new();
    let oos = OOS_RE.get_or_init(|| {
        Regex::new(r"(?i)·\s*(?:\*\*)?(?:ngoài\s+phạm\s+vi|ngoai\s+pham\s+vi|out\s+of\s+scope|giữ\s+nguyên)\b").unwrap()
    });
    let m_re = M_RE.get_or_init(|| Regex::new(r"(?i)\b(M\d+)\b").unwrap());
    let non_1c = NON_1C_RE.get_or_init(|| Regex::new(r"§\s*[2-9][A-Za-z]?\s*[#:]\s*$").unwrap());
    let req_part = oos.splitn(body, 2).next().unwrap_or(body);
    let mut ids = Vec::new();
    for m in m_re.find_iter(req_part) {
        if non_1c.is_match(&req_part[..m.start()]) {
            continue;
        }
        let mid = m.as_str().to_ascii_uppercase();
        if !ids.contains(&mid) {
            ids.push(mid);
        }
    }
    ids
}

fn extract_dod_cmd(tail: &str) -> Option<String> {
    for sep in [" — ", "Test:", "test:"] {
        if let Some((_, after)) = tail.rsplit_once(sep) {
            let cmds = extract_backtick_tokens(after);
            if let Some(last) = cmds.last().map(|s| s.trim()).filter(|s| !s.is_empty()) {
                return Some(last.to_string());
            }
        }
    }
    if tail.trim_end().ends_with('`') {
        let cmds = extract_backtick_tokens(tail);
        if let Some(last) = cmds.last().map(|s| s.trim()).filter(|s| !s.is_empty()) {
            return Some(last.to_string());
        }
    }
    None
}

fn extract_task_test_cmd(header_rest: &str, body_lines: &[String]) -> String {
    static TEST_RE: OnceLock<Regex> = OnceLock::new();
    let re = TEST_RE.get_or_init(|| Regex::new(r"(?s)\bTest\s*:\s*(.*)$").unwrap());
    for ln in std::iter::once(header_rest).chain(body_lines.iter().map(String::as_str)) {
        if let Some(cap) = re.captures(ln) {
            if let Some(cmd) = extract_backtick_tokens(&cap[1]).into_iter().next() {
                let t = cmd.trim();
                if !t.is_empty() {
                    return t.to_string();
                }
            }
        }
    }
    String::new()
}

fn expanded_indent(line: &str) -> usize {
    let mut cols = 0usize;
    for ch in line.chars() {
        match ch {
            ' ' => cols += 1,
            '\t' => cols += 4 - (cols % 4),
            _ => break,
        }
    }
    cols
}

fn push_unique_items(dst: &mut Vec<String>, items: Vec<String>) {
    for item in items {
        if !dst.contains(&item) {
            dst.push(item);
        }
    }
}

fn feed_task_block_line(
    ln: &str,
    files: &mut Vec<String>,
    m_ids: &mut Vec<String>,
    fallback_cmd: &mut Option<String>,
    sec_kind: &mut Option<&'static str>,
    sec_indent: &mut usize,
    workspace_root: Option<&Path>,
) {
    let stripped = ln.trim();
    if stripped.is_empty() {
        *sec_kind = None;
        return;
    }
    let indent = expanded_indent(ln);
    if let Some(body) = stripped.strip_prefix("- ").or_else(|| stripped.strip_prefix("* ")) {
        let body_t = body.trim();
        let clean_low = body_t.replace("**", "").trim().to_lowercase();
        *sec_indent = indent;
        let after_colon = body_t.split_once(':').map(|(_, r)| r).unwrap_or("");
        if let Some(kind) = is_cham_or_sinh_ra_label(&clean_low) {
            *sec_kind = Some(kind);
            push_unique_items(files, extract_paths_from_scope_line(after_colon, workspace_root));
        } else if clean_low.starts_with("req:") {
            *sec_kind = Some("req");
            push_unique_items(m_ids, extract_req_m_ids_ledger(after_colon));
        } else if clean_low.starts_with("dự phòng:") || clean_low.starts_with("du phong:") || clean_low.starts_with("fallback:") {
            *sec_kind = Some("fallback");
            if let Some(cmd) = extract_backtick_tokens(after_colon).into_iter().next() {
                let c = cmd.trim();
                if !c.is_empty() && fallback_cmd.is_none() {
                    *fallback_cmd = Some(c.to_string());
                }
            }
        } else {
            *sec_kind = None;
        }
    } else if matches!(*sec_kind, Some("cham" | "sinh_ra")) && indent > *sec_indent {
        push_unique_items(files, extract_paths_from_scope_line(stripped, workspace_root));
    } else {
        *sec_kind = None;
    }
}

fn parse_task_block(task_id: &str, header_rest: &str, body_lines: &[String], workspace_root: Option<&Path>) -> ParsedPlanTask {
    let (mut files, mut m_ids, mut fallback_cmd) = (Vec::new(), Vec::new(), None);
    let (mut sec_kind, mut sec_indent) = (None, 0usize);
    for ln in body_lines {
        feed_task_block_line(ln, &mut files, &mut m_ids, &mut fallback_cmd, &mut sec_kind, &mut sec_indent, workspace_root);
    }
    ParsedPlanTask {
        id: task_id.to_string(),
        files,
        m_ids,
        test_cmd: extract_task_test_cmd(header_rest, body_lines),
        fallback_cmd,
    }
}

fn parse_task_line(line: &str) -> Option<(usize, String, String)> {
    parse_task_checkbox(line)?;
    let start = line.find("**")?;
    let after = &line[start + 2..];
    let end = after.find("**")?;
    Some((
        expanded_indent(line),
        after[..end].to_string(),
        after[end + 2..].trim_start().to_string(),
    ))
}

fn parse_dod_q_line(line: &str) -> Option<(String, String)> {
    parse_dod_q_checkbox(line)?;
    let box_end = line.find(']')?;
    let after_box = line[box_end + 1..].trim_start();
    if let Some(inner) = after_box.strip_prefix("**") {
        let end = inner.find("**")?;
        return Some((inner[..end].to_ascii_uppercase(), inner[end + 2..].to_string()));
    }
    let digits_len = after_box[1..].bytes().take_while(u8::is_ascii_digit).count();
    let end = 1 + digits_len;
    Some((after_box[..end].to_ascii_uppercase(), after_box[end..].to_string()))
}

fn is_dod_heading(line: &str) -> bool {
    let Some(rest) = line.trim().strip_prefix("## ") else {
        return false;
    };
    let low = rest.trim_start().to_lowercase();
    for kw in ["definition of done", "dod", "định nghĩa xong"] {
        if let Some(after) = low.strip_prefix(kw) {
            return after.chars().next().is_none_or(|c| !c.is_alphanumeric() && c != '_');
        }
    }
    false
}

fn collect_task_body(
    lines: &[&str],
    start_idx: usize,
    t_indent: usize,
    mut fence: Option<&'static str>,
) -> (Vec<String>, usize, Option<&'static str>) {
    let mut body = Vec::new();
    let mut j = start_idx + 1;
    while j < lines.len() {
        let nxt = lines[j];
        let (nf, nskip) = step_fence(fence, nxt);
        fence = nf;
        if nskip {
            j += 1;
            continue;
        }
        if nxt.trim_start().starts_with("## ") || parse_task_line(nxt).is_some() {
            break;
        }
        if !nxt.trim().is_empty() && expanded_indent(nxt) <= t_indent {
            break;
        }
        body.push(nxt.to_string());
        j += 1;
    }
    (body, j, fence)
}

/// Extract parsed Plan tasks and `(Qid, cmd)` DoD entries, skipping `## QC vòng N` blocks.
pub fn iter_plan_tasks_and_dod(plan_text: &str) -> (Vec<ParsedPlanTask>, Vec<(String, String)>) {
    iter_plan_tasks_and_dod_with_root(plan_text, None)
}

/// Extract parsed Plan tasks and `(Qid, cmd)` DoD entries using `workspace_root` for root filename detection.
pub fn iter_plan_tasks_and_dod_with_root(
    plan_text: &str,
    workspace_root: Option<&Path>,
) -> (Vec<ParsedPlanTask>, Vec<(String, String)>) {
    let lines: Vec<&str> = plan_text.lines().collect();
    let (mut fence, mut in_dod, mut in_qc_round) = (None, false, false);
    let (mut tasks, mut dod_items, mut i) = (Vec::new(), Vec::new(), 0usize);
    while i < lines.len() {
        let line = lines[i];
        let (nf, skip) = step_fence(fence, line);
        fence = nf;
        if skip {
            i += 1;
            continue;
        }
        if line.trim_start().starts_with("## ") {
            in_dod = is_dod_heading(line);
            in_qc_round = is_qc_round_heading(line.trim_start());
            i += 1;
            continue;
        }
        if in_qc_round {
            i += 1;
            continue;
        }
        if in_dod {
            if let Some((qid, tail)) = parse_dod_q_line(line) {
                if let Some(cmd) = extract_dod_cmd(&tail) {
                    dod_items.push((qid, cmd));
                }
            }
            i += 1;
            continue;
        }
        if let Some((t_indent, tid, header_rest)) = parse_task_line(line) {
            let (body, next_i, nf2) = collect_task_body(&lines, i, t_indent, fence);
            fence = nf2;
            tasks.push(parse_task_block(&tid, &header_rest, &body, workspace_root));
            i = next_i;
        } else {
            i += 1;
        }
    }
    (tasks, dod_items)
}

struct MBucket {
    mid: String,
    owners: Vec<String>,
    files: Vec<String>,
    cmds: Vec<String>,
    fallback_cmds: Vec<String>,
}

fn push_task_into_bucket(m_buckets: &mut Vec<MBucket>, parsed: &ParsedPlanTask, mid: &str) {
    let pos = match m_buckets.iter().position(|b| b.mid == mid) {
        Some(idx) => idx,
        None => {
            m_buckets.push(MBucket {
                mid: mid.to_string(),
                owners: Vec::new(),
                files: Vec::new(),
                cmds: Vec::new(),
                fallback_cmds: Vec::new(),
            });
            m_buckets.len() - 1
        }
    };
    let b = &mut m_buckets[pos];
    if !b.owners.contains(&parsed.id) {
        b.owners.push(parsed.id.clone());
    }
    for p in &parsed.files {
        if !b.files.contains(p) {
            b.files.push(p.clone());
        }
    }
    if !parsed.test_cmd.is_empty() && !b.cmds.contains(&parsed.test_cmd) {
        b.cmds.push(parsed.test_cmd.clone());
    }
    if let Some(fc) = parsed.fallback_cmd.as_deref().map(str::trim).filter(|s| !s.is_empty()) {
        if !b.fallback_cmds.iter().any(|x| x == fc) {
            b.fallback_cmds.push(fc.to_string());
        }
    }
}

fn extract_related_test_paths(cmd: &str, allowed_files: &[String]) -> Vec<String> {
    let mut out = Vec::new();
    for raw in extract_paths_from_text(cmd) {
        let keep_slash = raw.trim_end().ends_with('/');
        let norm = normalize_scope_path(&raw, keep_slash);
        let norm_file = normalize_scope_path(&norm, false);
        if is_test_rel_path(&norm)
            && !allowed_files.iter().any(|a| normalize_scope_path(a, false) == norm_file)
            && !out.contains(&norm)
        {
            out.push(norm);
        }
    }
    out
}

/// Deterministically extract `allowed_files` union and `M<k>`/`Q<n>` ledger entries from Plan.
pub fn extract_plan_ledger_spec(plan_text: &str) -> (Vec<String>, Vec<SpecLedgerEntry>) {
    extract_plan_ledger_spec_with_root(plan_text, None)
}

/// Extract `allowed_files` and ledger entries from Plan, detecting root files against `workspace_root`.
pub fn extract_plan_ledger_spec_with_root(
    plan_text: &str,
    workspace_root: Option<&Path>,
) -> (Vec<String>, Vec<SpecLedgerEntry>) {
    let (tasks, dod_items) = iter_plan_tasks_and_dod_with_root(plan_text, workspace_root);
    let mut all_allowed: Vec<String> = Vec::new();
    let mut m_buckets: Vec<MBucket> = Vec::new();
    for parsed in &tasks {
        for p in &parsed.files {
            if !all_allowed.contains(p) {
                all_allowed.push(p.clone());
            }
        }
        for mid in &parsed.m_ids {
            push_task_into_bucket(&mut m_buckets, parsed, mid);
        }
    }
    let mut entries: Vec<SpecLedgerEntry> = m_buckets
        .into_iter()
        .filter(|b| !b.cmds.is_empty())
        .map(|b| {
            let cmd = b.cmds.join(" && ");
            let touches_hub = b.files.iter().any(|p| is_core_hub_file(p));
            let related_tests = extract_related_test_paths(&cmd, &b.files);
            let fallback_cmd = (!b.fallback_cmds.is_empty()).then(|| b.fallback_cmds.join(" && "));
            let fallback_cmd_sha256 = fallback_cmd.as_deref().map(sha256_hex_str);
            SpecLedgerEntry {
                id: b.mid, kind: "M".to_string(), owner_task: b.owners.join(", "),
                allowed_files: b.files, cmd_sha256: sha256_hex_str(&cmd), test_cmd: cmd,
                receipt: None, touches_hub, related_tests, fallback_cmd, fallback_cmd_sha256, fallback_receipt: None,
            }
        })
        .collect();
    for (qid, qcmd) in dod_items {
        entries.push(SpecLedgerEntry {
            id: qid, kind: "Q".to_string(), owner_task: "DoD".to_string(),
            allowed_files: Vec::new(), cmd_sha256: sha256_hex_str(&qcmd), test_cmd: qcmd,
            receipt: None, touches_hub: false, related_tests: Vec::new(),
            fallback_cmd: None, fallback_cmd_sha256: None, fallback_receipt: None,
        });
    }
    (all_allowed, entries)
}

fn entry_core_value(e: &SpecLedgerEntry) -> Value {
    let mut m = serde_json::Map::new();
    m.insert("allowed_files".to_string(), serde_json::json!(e.allowed_files));
    m.insert("cmd_sha256".to_string(), Value::String(e.cmd_sha256.clone()));
    if let Some(fc) = &e.fallback_cmd {
        m.insert("fallback_cmd".to_string(), Value::String(fc.clone()));
    }
    if let Some(fsha) = &e.fallback_cmd_sha256 {
        m.insert("fallback_cmd_sha256".to_string(), Value::String(fsha.clone()));
    }
    m.insert("id".to_string(), Value::String(e.id.clone()));
    m.insert("kind".to_string(), Value::String(e.kind.clone()));
    m.insert("owner_task".to_string(), Value::String(e.owner_task.clone()));
    m.insert("receipt".to_string(), Value::Null);
    if !e.related_tests.is_empty() {
        m.insert("related_tests".to_string(), serde_json::json!(e.related_tests));
    }
    m.insert("test_cmd".to_string(), Value::String(e.test_cmd.clone()));
    Value::Object(m)
}

/// Compute canonical SHA-256 over structural ledger fields (receipts nulled, parity with Python).
pub fn compute_spec_ledger_core_sha256(ledger: &SpecLedger) -> String {
    let mut map: BTreeMap<&str, Value> = BTreeMap::new();
    map.insert("allowed_files", serde_json::json!(ledger.allowed_files));
    let entries_val: Vec<Value> = ledger.entries.iter().map(entry_core_value).collect();
    map.insert("entries", Value::Array(entries_val));
    map.insert("plan_sha256", serde_json::json!(ledger.plan_sha256));
    map.insert("schema_version", serde_json::json!(ledger.schema_version));
    map.insert("slug", serde_json::json!(ledger.slug));
    let raw = serde_json::to_string(&map).unwrap_or_default();
    sha256_hex_str(&raw)
}

/// Atomically serialize and write a SpecLedger JSON file.
pub fn write_spec_ledger_atomic(path: &Path, ledger: &SpecLedger) -> Result<(), String> {
    let mut raw = serde_json::to_string_pretty(ledger).map_err(|e| e.to_string())?;
    raw.push('\n');
    atomic_write_file(path, raw.as_bytes()).map_err(|e| e.to_string())
}

/// Read SpecLedger from `docs/tdq/.tdq-runtime/spec-ledger-<slug>.json` if present & valid.
pub fn read_spec_ledger(workspace_root: &Path, slug: &str) -> Option<SpecLedger> {
    let raw = fs::read_to_string(spec_ledger_path(workspace_root, slug)).ok()?;
    serde_json::from_str(&raw).ok()
}

/// Mint authoritative `docs/tdq/.tdq-runtime/spec-ledger-<slug>.json` on `approve plan`.
pub fn mint_spec_ledger(
    workspace_root: &Path,
    slug: &str,
    plan_rel: &str,
    plan_sha256: &str,
) -> Result<(PathBuf, String), String> {
    let p = Path::new(plan_rel);
    let plan_path = if p.is_absolute() { p.to_path_buf() } else { workspace_root.join(p) };
    let plan_text = fs::read_to_string(&plan_path).map_err(|e| format!("cannot read plan: {e}"))?;
    let (allowed_files, entries) = extract_plan_ledger_spec_with_root(&plan_text, Some(workspace_root));
    let ledger = SpecLedger {
        schema_version: 1,
        slug: slug.to_string(),
        plan_sha256: plan_sha256.to_string(),
        allowed_files,
        entries,
    };
    let out_path = spec_ledger_path(workspace_root, slug);
    write_spec_ledger_atomic(&out_path, &ledger)?;
    let core_sha = compute_spec_ledger_core_sha256(&ledger);
    Ok((out_path, core_sha))
}

/// Strip Windows extended verbatim prefixes (`\\?\UNC\` -> `//`, `\\?\` -> ``) and normalize slashes.
pub fn normalize_windows_verbatim_str(raw: &str) -> String {
    let fwd = raw.replace('\\', "/");
    if let Some(rest) = fwd.strip_prefix("//?/") {
        if rest.len() >= 4 && rest[..4].eq_ignore_ascii_case("unc/") {
            return format!("//{}", &rest[4..]);
        }
        return rest.to_string();
    }
    fwd
}

/// Canonicalize `path` or its nearest existing ancestor without following dangling symlinks.
pub fn canonical_or_ancestor(path: &Path) -> Option<String> {
    let mut tail: Vec<std::ffi::OsString> = Vec::new();
    for anc in path.ancestors() {
        if fs::symlink_metadata(anc).is_ok() {
            let canon = fs::canonicalize(anc).ok()?;
            let mut full = canon;
            for seg in tail.into_iter().rev() {
                full.push(seg);
            }
            let s = full.to_string_lossy();
            return Some(normalize_windows_verbatim_str(&s));
        }
        if matches!(anc.components().next_back(), Some(std::path::Component::CurDir)) {
            continue;
        }
        let name = anc.file_name()?;
        if name == ".." {
            return None;
        }
        tail.push(name.to_os_string());
    }
    None
}

/// Resolve `raw_target` relative to `workspace_root` using `canonical_or_ancestor` (None if escaping).
pub fn resolve_rel_within_workspace(raw_target: &str, workspace_root: &Path) -> Option<String> {
    let trimmed = raw_target.trim();
    if trimmed.is_empty() || trimmed.contains('\0') {
        return None;
    }
    let cleaned = if trimmed.starts_with(r"\\?\") {
        if cfg!(windows) { trimmed.to_string() } else { normalize_windows_verbatim_str(trimmed) }
    } else {
        trimmed.replace('\\', "/")
    };
    let abs = if Path::new(&cleaned).is_absolute() { PathBuf::from(&cleaned) } else { workspace_root.join(&cleaned) };
    let norm_root = canonical_or_ancestor(workspace_root)?;
    let trim_root = norm_root.trim_end_matches('/');
    let norm_abs = canonical_or_ancestor(&abs)?;
    if cfg!(any(target_os = "macos", target_os = "windows")) {
        let low_r = format!("{}/", trim_root.to_ascii_lowercase());
        if norm_abs.to_ascii_lowercase().starts_with(&low_r) {
            return Some(norm_abs[low_r.len()..].to_string());
        }
    } else if let Some(rest) = norm_abs.strip_prefix(&format!("{}/", trim_root)) {
        return Some(rest.to_string());
    }
    None
}

fn resolve_rel_file_within_cwd(workspace_root: &Path, rel: &str) -> Option<PathBuf> {
    let p = Path::new(rel);
    let cand = if p.is_absolute() { p.to_path_buf() } else { workspace_root.join(p) };
    let rc = fs::canonicalize(workspace_root).ok()?;
    let rp = fs::canonicalize(&cand).ok()?;
    if rp == rc || !rp.starts_with(&rc) {
        return None;
    }
    cand.is_file().then_some(cand)
}

fn resolve_plan_within_cwd(workspace_root: &Path, state: &TdqState) -> Option<PathBuf> {
    let rel = state.plan_file.as_deref().map(str::trim).filter(|s| !s.is_empty())?;
    resolve_rel_file_within_cwd(workspace_root, rel)
}

fn verify_ledger_core_hash(state: &TdqState, slug: &str, ledger: &SpecLedger) -> Result<(), String> {
    let require_core = is_sdd2_slug(Some(slug))
        && !state.work_kind.as_deref().is_some_and(|w| w.eq_ignore_ascii_case("investigate"))
        && !state.lane.as_deref().is_some_and(|l| l.eq_ignore_ascii_case("quick"));
    let exp_core = state
        .plan_descriptor
        .as_ref()
        .and_then(|d| d.get("spec_ledger_sha256"))
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty());
    if require_core && exp_core.is_none() {
        return Err("Missing plan_descriptor.spec_ledger_sha256 for >= SDD2_MOC build plan; re-approve plan.".to_string());
    }
    if let Some(ec) = exp_core {
        if compute_spec_ledger_core_sha256(ledger) != ec {
            return Err("Spec ledger core hash mismatch with plan_descriptor.spec_ledger_sha256.".to_string());
        }
    }
    Ok(())
}

/// Verify ledger binding to approved `state.json` and `plan_file` on disk.
pub fn verify_ledger_against_state_and_plan(
    workspace_root: &Path,
    state: &TdqState,
    ledger: &SpecLedger,
) -> Result<(), String> {
    if state.plan_approved != Some(true) {
        return Err("Plan is not approved (plan_approved != true).".to_string());
    }
    let slug = state.active_request.as_deref().map(str::trim).unwrap_or("");
    if slug.is_empty() || ledger.slug != slug {
        return Err(format!("Spec ledger slug mismatch (expected '{}', got '{}').", slug, ledger.slug));
    }
    let st_sha = state.plan_sha256.as_deref().map(str::trim).unwrap_or("");
    if st_sha.is_empty() || ledger.plan_sha256 != st_sha {
        return Err("Spec ledger plan_sha256 mismatch with state.json.".to_string());
    }
    let plan_path = resolve_plan_within_cwd(workspace_root, state)
        .ok_or_else(|| "Approved plan_file is missing or outside workspace.".to_string())?;
    let plan_text = fs::read_to_string(&plan_path).map_err(|e| e.to_string())?;
    if !plan_text_matches_stored_sha(&plan_text, st_sha, state.plan_descriptor.as_ref()) {
        return Err("Approved plan_file drifted from canonical plan_sha256; re-approve plan.".to_string());
    }
    verify_ledger_core_hash(state, slug, ledger)?;
    let (_allowed, exp_entries) = extract_plan_ledger_spec_with_root(&plan_text, Some(workspace_root));
    let any_bound_rel = ledger.entries.iter().any(|e| !e.related_tests.is_empty());
    for entry in &ledger.entries {
        if entry.test_cmd.is_empty() || sha256_hex_str(&entry.test_cmd) != entry.cmd_sha256 {
            return Err(format!("Tampered cmd_sha256 for ledger entry {}.", entry.id));
        }
        if let Some(fc) = &entry.fallback_cmd {
            if entry.fallback_cmd_sha256.as_deref() != Some(sha256_hex_str(fc).as_str()) {
                return Err(format!("Tampered fallback_cmd_sha256 for ledger entry {}.", entry.id));
            }
        }
        let exp = exp_entries.iter().find(|e| e.id == entry.id);
        if exp.is_none_or(|e| {
            e.test_cmd != entry.test_cmd
                || e.cmd_sha256 != entry.cmd_sha256
                || e.fallback_cmd != entry.fallback_cmd
                || e.fallback_cmd_sha256 != entry.fallback_cmd_sha256
                || ((any_bound_rel || !entry.related_tests.is_empty()) && e.related_tests != entry.related_tests)
        }) {
            return Err(format!("Ledger entry {} test_cmd does not match approved plan_file.", entry.id));
        }
    }
    Ok(())
}

/// Resolve declared `Chạm:`/`Sinh ra:` patterns from active ledger or plan_file (if any).
pub fn read_plan_allowed_files_for_guard(workspace_root: &Path, state: &TdqState) -> Result<Option<Vec<String>>, String> {
    let Some(slug) = state.active_request.as_deref().map(str::trim).filter(|s| !s.is_empty()) else {
        return Ok(None);
    };
    let lpath = spec_ledger_path(workspace_root, slug);
    if lpath.is_file() {
        let raw = fs::read_to_string(&lpath).map_err(|e| format!("Corrupt spec-ledger at {}: {e}", lpath.display()))?;
        let ledger: SpecLedger = serde_json::from_str(&raw)
            .map_err(|e| format!("Corrupt spec-ledger at {}: {e}", lpath.display()))?;
        let mut combined = ledger.allowed_files;
        if state.phase.as_deref() == Some("qc") {
            if let Some(plan_path) = resolve_plan_within_cwd(workspace_root, state) {
                if let Ok(plan_text) = fs::read_to_string(&plan_path) {
                    for p in extract_plan_qc_round_files(&plan_text, Some(workspace_root)).0 {
                        if !combined.contains(&p) {
                            combined.push(p);
                        }
                    }
                }
            }
        }
        return Ok(Some(combined));
    }
    if !is_sdd2_slug(Some(slug)) {
        return Ok(None);
    }
    let plan_path = if state.plan_file.as_deref().map(str::trim).is_some_and(|s| !s.is_empty()) {
        resolve_plan_within_cwd(workspace_root, state)
    } else {
        resolve_rel_file_within_cwd(workspace_root, &format!("docs/tdq/plan/{}.md", slug))
    };
    if let Some(path) = plan_path {
        let plan_text = fs::read_to_string(&path).map_err(|e| e.to_string())?;
        return Ok(Some(extract_plan_ledger_spec_with_root(&plan_text, Some(workspace_root)).0));
    }
    Ok(None)
}

/// Return true when `raw_ref` is empty, null, a flag, or a self-HEAD alias (`HEAD`, `@`, `HEAD~0`, `@{0}`, `HEAD@{0}`, `HEAD^{}`).
pub fn is_disallowed_self_head_ref(raw_ref: &str) -> bool {
    static SELF_HEAD_RE: OnceLock<Regex> = OnceLock::new();
    let trimmed = raw_ref.trim();
    if trimmed.is_empty() || trimmed.eq_ignore_ascii_case("null") || trimmed.starts_with('-') {
        return true;
    }
    let re = SELF_HEAD_RE.get_or_init(|| {
        Regex::new(r"(?i)^(?:HEAD|@)(?:(?:~|\^)0+|\{0\}|@\{0\}|\^\{\})?$").expect("self head regex")
    });
    re.is_match(trimmed)
}

/// Run `git -C <cwd> <args>` returning exit code and non-empty stripped stdout lines.
pub fn git_cmd_lines(cwd: &Path, args: &[&str]) -> (i32, Vec<String>) {
    let mut cmd = Command::new("git");
    cmd.arg("-C").arg(cwd).args(args);
    let Ok(out) = crate::anti_hang::run_command_with_timeout_pgid(
        cmd,
        Duration::from_secs(15),
        Duration::from_millis(crate::anti_hang::DEFAULT_KILL_GRACE_MS),
    ) else {
        return (1, Vec::new());
    };
    if out.timed_out {
        return (crate::anti_hang::EXIT_STDIN_TIMEOUT, Vec::new());
    }
    let lines = String::from_utf8_lossy(&out.stdout)
        .lines()
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .map(str::to_string)
        .collect();
    (out.exit_code, lines)
}

/// Read current `git rev-parse HEAD` commit SHA or empty string outside git.
pub fn read_git_head(cwd: &Path) -> String {
    let (rc, lines) = git_cmd_lines(cwd, &["rev-parse", "HEAD"]);
    if rc == 0 { lines.into_iter().next().unwrap_or_default() } else { String::new() }
}

/// Return true when `raw_ref` is a concrete non-HEAD commit ref resolvable in git repo `cwd`.
pub fn is_valid_git_commit_ref(cwd: &Path, raw_ref: &str) -> bool {
    let trimmed = raw_ref.trim();
    if is_disallowed_self_head_ref(trimmed) {
        return false;
    }
    let spec = format!("{}^{{commit}}", trimmed);
    let (rc, lines) = git_cmd_lines(cwd, &["rev-parse", "--verify", "--quiet", &spec]);
    rc == 0 && !lines.is_empty()
}

/// Collect changed paths across `<base_ref>...<head_ref>` and optional working tree.
pub fn collect_git_changed_paths(
    cwd: &Path,
    base_ref: &str,
    head_ref: &str,
    include_working_tree: bool,
) -> Vec<String> {
    let mut changed = Vec::new();
    let trimmed_base = base_ref.trim();
    if !trimmed_base.is_empty() {
        let (rc_v, _) = git_cmd_lines(cwd, &["rev-parse", "--verify", "--quiet", trimmed_base]);
        if rc_v == 0 {
            let three = format!("{}...{}", trimmed_base, head_ref);
            let (rc_d, lines) = git_cmd_lines(cwd, &["diff", "--name-only", &three]);
            let diff_lines = if rc_d == 0 {
                lines
            } else {
                git_cmd_lines(cwd, &["diff", "--name-only", &format!("{}..{}", trimmed_base, head_ref)]).1
            };
            push_unique_items(&mut changed, diff_lines);
        }
    }
    if include_working_tree {
        for args in [
            vec!["diff", "--name-only"],
            vec!["diff", "--cached", "--name-only"],
            vec!["diff", "--name-only", "HEAD"],
            vec!["ls-files", "--others", "--exclude-standard"],
        ] {
            let (rc, lines) = git_cmd_lines(cwd, &args);
            if rc == 0 {
                push_unique_items(&mut changed, lines);
            }
        }
    }
    changed
}

fn collect_git_symlink_modes(cwd: &Path, head_ref: &str) -> HashMap<String, String> {
    let mut modes = HashMap::new();
    for args in [vec!["ls-files", "-s"], vec!["ls-tree", "-r", head_ref]] {
        let (rc, lines) = git_cmd_lines(cwd, &args);
        if rc != 0 { continue; }
        for ln in lines {
            let mut it = ln.split_whitespace();
            let Some(mode) = it.next() else { continue };
            if mode == "120000" {
                if let Some(tab_p) = ln.split('\t').nth(1) {
                    let norm = normalize_scope_path(&unquote_git_path(tab_p), false);
                    if !norm.is_empty() { modes.insert(norm, "120000".to_string()); }
                }
            }
        }
    }
    modes
}

fn is_tdq_cli_managed_rel(norm_rel: &str) -> bool {
    let low = norm_rel.trim_end_matches('/').to_ascii_lowercase();
    is_scope_warnings_rel(&low)
        || matches!(low.as_str(), "docs/tdq/state.json" | "docs/tdq/state.md" | "docs/tdq/mcp-policy.json" | "docs/tdq/.tdq-runtime" | "docs/tdq/memory")
        || low.starts_with("docs/tdq/.tdq-runtime/")
        || low.starts_with("docs/tdq/memory/")
}

fn record_git_diff_decision(
    cwd: &Path,
    raw_t: &str,
    phase: &str,
    req_id: &str,
    ts: &str,
    decision: ScopeTierDecision,
    rep: &mut GitDiffScopeReport,
) {
    let norm = resolve_scope_rel_strict(raw_t, Some(cwd)).unwrap_or_else(|_| raw_t.to_string());
    match decision {
        ScopeTierDecision::AllowDeclared | ScopeTierDecision::AllowExempt => {}
        ScopeTierDecision::WarningOnly { subrule, rule_id, message } => {
            rep.warnings.push(ScopeWarningRecord {
                ts: ts.to_string(), phase: phase.to_string(), req_id: req_id.to_string(),
                tier: "tier2_warning".to_string(), subrule, path: norm, rule_id, blocking: false, message,
            });
        }
        ScopeTierDecision::HubBackupRequired { .. } => {
            if !rep.hub_backup_required.contains(&norm) { rep.hub_backup_required.push(norm.clone()); }
            if !rep.blocking.contains(&norm) { rep.blocking.push(norm); }
        }
        ScopeTierDecision::DenyBlock { reason } => {
            if reason.starts_with("Protected TDQ internal path blocked:") && is_tdq_cli_managed_rel(&norm)
                && (!is_scope_warnings_rel(&norm) || !cwd.join(&norm).is_file() || validate_log_or_jsonl_payload(&cwd.join(&norm), true).is_ok())
            {
                return;
            }
            if is_tier2c_ssot_path(&norm.to_ascii_lowercase()) { rep.has_unverified_ssot = true; }
            if !rep.blocking.contains(&norm) { rep.blocking.push(norm); }
        }
    }
}

/// Evaluate changed git/working-tree paths via 4-tier 2-lane classification for gates.
#[allow(clippy::too_many_arguments)]
pub fn evaluate_git_diff_scope(
    cwd: &Path,
    base_ref: &str,
    head_ref: &str,
    include_working_tree: bool,
    phase: &str,
    req_id: &str,
    allowed_patterns: &[String],
    lech_targets: &[String],
    hub_scope_targets: &[String],
    qc_round_targets: &[String],
    ssot_verified: bool,
) -> GitDiffScopeReport {
    let paths = collect_git_changed_paths(cwd, base_ref, head_ref, include_working_tree);
    let modes = collect_git_symlink_modes(cwd, head_ref);
    let ts = now_iso_utc();
    let mut rep = GitDiffScopeReport::default();
    for rel in paths {
        let raw_t = rel.trim().replace('\\', "/");
        if raw_t.is_empty() || raw_t.starts_with(".tdq-worktrees/") || raw_t.starts_with(".tdq-runtime/") || raw_t.starts_with("target/") || raw_t.starts_with("__pycache__/") {
            continue;
        }
        let gmode = modes.get(&normalize_scope_path(&raw_t, false)).map(String::as_str);
        let dec = classify_scope_path(&raw_t, Some(cwd), phase, allowed_patterns, lech_targets, hub_scope_targets, qc_round_targets, false, ssot_verified, gmode);
        record_git_diff_decision(cwd, &raw_t, phase, req_id, &ts, dec, &mut rep);
    }
    rep
}

/// Return undeclared blocking product files changed in git diff / working tree.
pub fn check_git_diff_scope(
    cwd: &Path,
    base_ref: &str,
    head_ref: &str,
    include_working_tree: bool,
    allowed_patterns: &[String],
    lech_targets: &[String],
) -> Vec<String> {
    evaluate_git_diff_scope(cwd, base_ref, head_ref, include_working_tree, "implement", "", allowed_patterns, lech_targets, &[], &[], false).blocking
}

fn hub_pattern_matches(pat_folded: &str, path_folded: &str) -> bool {
    if let Some(prefix) = pat_folded.strip_suffix("/**") {
        let p = prefix.trim_end_matches('/');
        return path_folded == p || path_folded.starts_with(&format!("{p}/"));
    }
    if let Some((dir_prefix, tail)) = pat_folded.rsplit_once('/') {
        if let Some(stem) = tail.strip_suffix('*') {
            let need = format!("{dir_prefix}/{stem}");
            return path_folded.strip_prefix(&need).is_some_and(|rest| !rest.is_empty() && !rest.contains('/'));
        }
        return path_folded == pat_folded;
    }
    path_folded == pat_folded
}

/// Return true when `rel_path` matches any canonical path or glob in `CORE_HUB_FILES` (excluding Rust module `*/tests.rs`).
pub fn is_core_hub_file(rel_path: &str) -> bool {
    let norm = normalize_scope_path(rel_path, false);
    if norm.is_empty() || is_exempt_scope_path(&norm) {
        return false;
    }
    let folded = fold_scope_case(&norm);
    if is_rust_module_tests_rel(&norm.to_ascii_lowercase()) {
        return false;
    }
    let mirror = folded.strip_prefix("plugins/tdq-workflow-agy/");
    for hub in CORE_HUB_FILES {
        let h = fold_scope_case(hub);
        if hub_pattern_matches(&h, &folded) {
            return true;
        }
        if let Some(m_rel) = mirror {
            if m_rel.starts_with("scripts/") && hub_pattern_matches(&h, m_rel) {
                return true;
            }
        }
    }
    false
}

/// Return true when `rel_path` resides in a test directory or follows a test file naming convention.
pub fn is_test_rel_path(rel_path: &str) -> bool {
    let is_dir = rel_path.trim_end().ends_with('/');
    let norm = normalize_scope_path(rel_path, false);
    let low = norm.to_ascii_lowercase();
    if low.is_empty() || low.ends_with(".pyc") || low.contains("__pycache__/") {
        return false;
    }
    let fname = low.rsplit('/').next().unwrap_or(&low);
    (is_dir
        && (matches!(low.as_str(), "tests" | "test" | "__tests__")
            || low.ends_with("/tests")
            || low.ends_with("/test")
            || low.ends_with("/__tests__")))
        || low.starts_with("tests/")
        || low.starts_with("test/")
        || low.contains("/tests/")
        || low.contains("/test/")
        || low.contains("/__tests__/")
        || fname.starts_with("test_")
        || fname.contains("_test.")
        || fname.contains(".test.")
        || fname.contains(".spec.")
}

fn strip_test_filename_core(fname: &str) -> String {
    let stem = fname.rsplit_once('.').map(|(s, _)| s).unwrap_or(fname);
    let no_pfx = stem.strip_prefix("test_").unwrap_or(stem);
    for sfx in ["_test", ".test", ".spec"] {
        if let Some(stripped) = no_pfx.strip_suffix(sfx) {
            return stripped.to_string();
        }
    }
    no_pfx.to_string()
}

fn allowed_pattern_stems(allowed_files: &[String]) -> Vec<String> {
    let mut out = Vec::new();
    for pat in allowed_files {
        for exp in expand_brace_globs(pat, 256) {
            let np = normalize_scope_path(&exp, false);
            if np.is_empty() || is_bare_wildcard_scope_pattern(&np) {
                continue;
            }
            let base = np.rsplit('/').next().unwrap_or(&np).trim_matches('*');
            let stem = base.rsplit_once('.').map(|(s, _)| s).unwrap_or(base).trim_matches('*').to_ascii_lowercase();
            if stem.is_empty() || stem == "." || stem == ".." {
                continue;
            }
            if !out.contains(&stem) {
                out.push(stem.clone());
            }
            if let Some(rest) = stem.strip_prefix("tdq_").filter(|r| r.len() >= 3) {
                let s = rest.to_string();
                if !out.contains(&s) { out.push(s); }
            }
            if let Some(rest) = stem.strip_suffix("_cmd").filter(|r| r.len() >= 3) {
                let s = rest.to_string();
                if !out.contains(&s) { out.push(s); }
            }
        }
    }
    out
}

/// Return true when test file `rel_path` relates to any stem in `allowed_files`.
pub fn is_related_test_file(rel_path: &str, allowed_files: &[String]) -> bool {
    if !is_test_rel_path(rel_path) {
        return false;
    }
    let norm = normalize_scope_path(rel_path, false).to_ascii_lowercase();
    let fname = norm.rsplit('/').next().unwrap_or(&norm);
    let core = strip_test_filename_core(fname);
    let segs: Vec<&str> = core.split(['_', '-', '.']).filter(|s| !s.is_empty()).collect();
    for cand in allowed_pattern_stems(allowed_files) {
        if core == cand {
            return true;
        }
        if cand.len() >= 3
            && (core.starts_with(&format!("{cand}_"))
                || core.ends_with(&format!("_{cand}"))
                || core.contains(&format!("_{cand}_"))
                || segs.contains(&cand.as_str())
                || norm.contains(&format!("/{cand}/")))
        {
            return true;
        }
    }
    false
}

fn path_in_cone(rel_path: &str, allowed_files: &[String], related_tests: &[String]) -> bool {
    let norm = normalize_scope_path(rel_path, false);
    is_core_hub_file(&norm)
        || allowed_files.iter().any(|pat| scope_pattern_matches(pat, &norm))
        || related_tests.iter().any(|pat| scope_pattern_matches(pat, &norm))
        || is_related_test_file(&norm, allowed_files)
}

#[derive(Debug, Clone)]
pub struct WorktreeStatusEntry {
    pub line: String,
    pub paths: Vec<String>,
    pub untracked: bool,
}

#[derive(Debug, Clone)]
pub struct WorktreeDiffSnapshot {
    pub git_head: String,
    pub has_head: bool,
    pub status_entries: Vec<WorktreeStatusEntry>,
    pub untracked: Vec<String>,
    pub all_changed_paths: Vec<String>,
    pub has_dirty_hub: bool,
    pub global_diff_sha256: String,
}

fn is_excluded_diff_rel(rel: &str) -> bool {
    resolve_scope_rel_strict(rel, None).is_ok_and(|resolved| is_tier1_exempt_doc(&resolved))
}

fn unquote_git_path(raw: &str) -> String {
    let s = raw.trim();
    if s.len() >= 2 && s.starts_with('"') && s.ends_with('"') {
        s[1..s.len() - 1].replace("\\\\", "\\").replace("\\\"", "\"")
    } else {
        s.to_string()
    }
}

fn git_cmd_bytes(cwd: &Path, args: &[&str]) -> Option<Vec<u8>> {
    let mut cmd = Command::new("git");
    cmd.args(args).current_dir(cwd);
    let out = crate::anti_hang::run_command_with_timeout_pgid(
        cmd,
        Duration::from_secs(10),
        Duration::from_millis(crate::anti_hang::DEFAULT_KILL_GRACE_MS),
    )
    .ok()?;
    (!out.timed_out && out.exit_code == 0).then_some(out.stdout)
}

fn parse_porcelain_snapshot(raw: &[u8]) -> (Vec<WorktreeStatusEntry>, Vec<String>, Vec<String>) {
    let text = String::from_utf8_lossy(raw);
    let (mut entries, mut untracked, mut changed) = (Vec::new(), Vec::new(), Vec::new());
    for line in text.lines() {
        if line.len() < 4 {
            continue;
        }
        let (xy, body) = (&line[..2], &line[3..]);
        let paths: Vec<String> = if xy.starts_with(['R', 'C']) {
            if let Some((old_p, new_p)) = body.split_once(" -> ") {
                vec![unquote_git_path(old_p).replace('\\', "/"), unquote_git_path(new_p).replace('\\', "/")]
            } else {
                vec![unquote_git_path(body).replace('\\', "/")]
            }
        } else {
            vec![unquote_git_path(body).replace('\\', "/")]
        };
        if paths.iter().all(|p| is_excluded_diff_rel(p)) {
            continue;
        }
        for p in &paths {
            if !changed.contains(p) {
                changed.push(p.clone());
            }
        }
        let is_untracked = xy == "??";
        if is_untracked {
            untracked.push(paths[0].clone());
        }
        entries.push(WorktreeStatusEntry { line: line.to_string(), paths, untracked: is_untracked });
    }
    entries.sort_by(|a, b| a.line.cmp(&b.line));
    untracked.sort();
    untracked.dedup();
    changed.sort();
    (entries, untracked, changed)
}

fn hash_untracked_file(cwd: &Path, rel: &str, hasher: &mut Sha256) {
    hasher.update(rel.as_bytes());
    hasher.update(b"\0");
    let full = cwd.join(rel);
    if fs::symlink_metadata(&full).is_ok_and(|m| m.file_type().is_symlink()) {
        hasher.update(b"SYMLINK\0");
        return;
    }
    if let Ok(bytes) = fs::read(&full) {
        hasher.update(bytes.len().to_string().as_bytes());
        hasher.update(b"\0");
        hasher.update(&bytes);
        hasher.update(b"\0");
    } else {
        hasher.update(b"UNREADABLE\0");
    }
}

fn hash_diff_parts(cwd: &Path, status_lines: &[String], diff_bytes: &[u8], untracked: &[String]) -> String {
    let mut hasher = Sha256::new();
    hasher.update(b"STATUS\0");
    hasher.update(status_lines.join("\n").as_bytes());
    hasher.update(b"\0DIFF\0");
    hasher.update(diff_bytes);
    hasher.update(b"\0UNTRACKED\0");
    for rel in untracked {
        hash_untracked_file(cwd, rel, &mut hasher);
    }
    format!("{:x}", hasher.finalize())
}

fn compute_diff_bytes_for_paths(cwd: &Path, has_head: bool, tracked_paths: Option<&[String]>) -> Option<Vec<u8>> {
    let ex1 = ":(exclude)docs/tdq/";
    let ex2 = ":(exclude)docs/workinglog/";
    if has_head {
        return match tracked_paths {
            None => git_cmd_bytes(cwd, &["-c", "core.quotePath=false", "diff", "HEAD", "--", ".", ex1, ex2]),
            Some([]) => Some(Vec::new()),
            Some(paths) => {
                let mut args: Vec<&str> = vec!["-c", "core.quotePath=false", "diff", "HEAD", "--"];
                args.extend(paths.iter().map(String::as_str));
                git_cmd_bytes(cwd, &args)
            }
        };
    }
    let (mut staged_args, mut unstaged_args) = (
        vec!["-c", "core.quotePath=false", "diff", "--cached", "--"],
        vec!["-c", "core.quotePath=false", "diff", "--"],
    );
    match tracked_paths {
        None => {
            staged_args.extend([".", ex1, ex2]);
            unstaged_args.extend([".", ex1, ex2]);
        }
        Some([]) => return Some(vec![0u8]),
        Some(paths) => {
            staged_args.extend(paths.iter().map(String::as_str));
            unstaged_args.extend(paths.iter().map(String::as_str));
        }
    }
    let mut combined = git_cmd_bytes(cwd, &staged_args)?;
    combined.push(0);
    combined.extend_from_slice(&git_cmd_bytes(cwd, &unstaged_args)?);
    Some(combined)
}

/// Capture `(git_head, global_diff_sha256, status_entries)` once per verify invocation (fail-closed in `.git`).
pub fn capture_worktree_diff_snapshot(cwd: &Path) -> Option<WorktreeDiffSnapshot> {
    if !cwd.join(".git").exists() {
        return None;
    }
    let status_raw = git_cmd_bytes(cwd, &["-c", "core.quotePath=false", "status", "--porcelain", "-uall"])?;
    let (status_entries, untracked, all_changed_paths) = parse_porcelain_snapshot(&status_raw);
    let git_head = read_git_head(cwd);
    let has_head = !git_head.is_empty();
    let diff_bytes = compute_diff_bytes_for_paths(cwd, has_head, None)?;
    let status_lines: Vec<String> = status_entries.iter().map(|e| e.line.clone()).collect();
    let global_diff_sha256 = hash_diff_parts(cwd, &status_lines, &diff_bytes, &untracked);
    let has_dirty_hub = all_changed_paths.iter().any(|p| is_core_hub_file(p));
    Some(WorktreeDiffSnapshot {
        git_head, has_head, status_entries, untracked, all_changed_paths, has_dirty_hub, global_diff_sha256,
    })
}

/// Compute deterministic `M<k>` cone SHA-256 over `entry_allowed_files` + related tests + hubs.
pub fn compute_cone_diff_sha256(
    cwd: &Path,
    entry_allowed_files: &[String],
    snapshot: Option<&WorktreeDiffSnapshot>,
) -> Option<String> {
    compute_cone_diff_sha256_for_entry(cwd, entry_allowed_files, &[], snapshot)
}

/// Compute deterministic `M<k>` cone SHA-256 including explicit `related_tests` patterns.
pub fn compute_cone_diff_sha256_for_entry(
    cwd: &Path,
    entry_allowed_files: &[String],
    related_tests: &[String],
    snapshot: Option<&WorktreeDiffSnapshot>,
) -> Option<String> {
    let owned_snap;
    let snap = match snapshot {
        Some(s) => s,
        None => {
            owned_snap = capture_worktree_diff_snapshot(cwd)?;
            &owned_snap
        }
    };
    if entry_allowed_files.is_empty() || snap.has_dirty_hub {
        return Some(snap.global_diff_sha256.clone());
    }
    let matched: Vec<&WorktreeStatusEntry> = snap
        .status_entries
        .iter()
        .filter(|e| e.paths.iter().any(|p| path_in_cone(p, entry_allowed_files, related_tests)))
        .collect();
    if matched.is_empty() {
        return Some(hash_diff_parts(cwd, &[], &[], &[]));
    }
    if matched.len() == snap.status_entries.len() {
        return Some(snap.global_diff_sha256.clone());
    }
    let cone_lines: Vec<String> = matched.iter().map(|e| e.line.clone()).collect();
    let (cone_untracked, cone_tracked) = collect_cone_status_paths(&matched);
    let diff_bytes = compute_diff_bytes_for_paths(cwd, snap.has_head, Some(&cone_tracked))?;
    Some(hash_diff_parts(cwd, &cone_lines, &diff_bytes, &cone_untracked))
}

fn collect_cone_status_paths(matched: &[&WorktreeStatusEntry]) -> (Vec<String>, Vec<String>) {
    let mut cone_untracked = Vec::new();
    let mut cone_tracked = Vec::new();
    for e in matched {
        if e.untracked {
            cone_untracked.push(e.paths[0].clone());
            continue;
        }
        for p in &e.paths {
            if !is_excluded_diff_rel(p) && !cone_tracked.contains(p) {
                cone_tracked.push(p.clone());
            }
        }
    }
    cone_untracked.sort();
    cone_untracked.dedup();
    cone_tracked.sort();
    (cone_untracked, cone_tracked)
}

/// Compute `M<k>` cone SHA-256 given explicit `all_changed_paths` override (or fallback to git snapshot).
pub fn compute_cone_diff_sha256_with_changed(
    cwd: &Path,
    entry_allowed_files: &[String],
    related_tests: &[String],
    all_changed_paths: &[String],
) -> Option<String> {
    let snap = capture_worktree_diff_snapshot(cwd)?;
    if all_changed_paths.iter().any(|p| is_core_hub_file(p)) {
        return Some(snap.global_diff_sha256);
    }
    compute_cone_diff_sha256_for_entry(cwd, entry_allowed_files, related_tests, Some(&snap))
}

/// Result of offloading `> 32 KB` verify output into the lossless CCR store.
#[derive(Debug, Clone)]
pub struct VerifyCcrOffload {
    pub id: String,
    pub sha256: String,
    pub bytes: usize,
    pub lines: usize,
    pub summary: String,
}

/// Resolve verify CCR directory (`TDQ_CCR_DIR` override or `docs/tdq/.tdq-runtime/ccr`).
pub fn resolve_verify_ccr_store_dir(workspace_root: &Path) -> PathBuf {
    if let Ok(raw) = std::env::var("TDQ_CCR_DIR") {
        let trimmed = raw.trim();
        if !trimmed.is_empty() {
            return PathBuf::from(trimmed);
        }
    }
    runtime_dir_path(workspace_root).join("ccr")
}

fn format_verify_ccr_summary(
    rid: &str,
    raw_bytes: &[u8],
    lines: usize,
    store_rel_or_abs: &str,
) -> String {
    let text = String::from_utf8_lossy(raw_bytes);
    let redacted = mask_home_paths(&redact_ccr_secrets(&text));
    let all_lines: Vec<&str> = redacted.lines().collect();
    let mut out = vec![format!(
        "CCR Summary: source=verify kind=text bytes={} lines={}",
        raw_bytes.len(),
        lines
    )];
    let preview_cap = 10usize;
    if all_lines.len() <= preview_cap * 2 {
        out.extend(all_lines.iter().map(|l| format!("  {}", &l[..l.floor_char_boundary(180)])));
    } else {
        out.extend(all_lines[..preview_cap].iter().map(|l| format!("  {}", &l[..l.floor_char_boundary(180)])));
        out.push(format!("  ... ({} lines omitted) ...", all_lines.len() - preview_cap * 2));
        out.extend(all_lines[all_lines.len() - preview_cap..].iter().map(|l| format!("  {}", &l[..l.floor_char_boundary(180)])));
    }
    out.push(format!(
        "CCR_ID={} sha256={} — retrieve: py -3 scripts/tdq_ccr.py --store-dir \"{}\" retrieve {}",
        rid, rid, store_rel_or_abs, rid
    ));
    let joined = out.join("\n");
    if joined.len() > 3500 {
        joined[..joined.floor_char_boundary(3500)].to_string()
    } else {
        joined
    }
}

/// Offload verify output `> 32 KB` to lossless CCR store and return compact redacted summary pointer.
pub fn offload_verify_output_to_ccr(
    workspace_root: &Path,
    entry_id: &str,
    raw_bytes: &[u8],
) -> Option<VerifyCcrOffload> {
    if raw_bytes.len() <= CCR_BYTE_LIMIT {
        return None;
    }
    let sha256 = sha256_hex_bytes(raw_bytes);
    let rid = sha256[..12].to_string();
    let lines = if raw_bytes.is_empty() {
        0
    } else {
        let c = raw_bytes.split(|&b| b == b'\n').count();
        if raw_bytes.ends_with(b"\n") { c.saturating_sub(1) } else { c }
    };
    let store = resolve_verify_ccr_store_dir(workspace_root);
    fs::create_dir_all(&store).ok()?;
    let raw_path = store.join(format!("{}.raw", rid));
    let meta_path = store.join(format!("{}.meta.json", rid));
    let kind = if raw_bytes.iter().take(8192).any(|&b| b == 0) { "binary" } else { "text" };
    let meta = serde_json::json!({
        "id": rid, "sha256": sha256, "bytes": raw_bytes.len(), "lines": lines,
        "kind": kind, "source_path": format!("verify:{}", entry_id), "created_at": now_iso_utc(),
    });
    atomic_write_file(&raw_path, raw_bytes).ok()?;
    atomic_write_file(&meta_path, (serde_json::to_string_pretty(&meta).unwrap_or_default() + "\n").as_bytes()).ok()?;
    let store_hint = if std::env::var("TDQ_CCR_DIR").ok().is_some_and(|v| !v.trim().is_empty()) {
        store.to_string_lossy().into_owned()
    } else {
        "docs/tdq/.tdq-runtime/ccr".to_string()
    };
    let summary = format_verify_ccr_summary(&rid, raw_bytes, lines, &store_hint);
    Some(VerifyCcrOffload { id: rid, sha256, bytes: raw_bytes.len(), lines, summary })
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

    #[test]
    fn test_sdd2_scope_matching_gc_and_ledger_parity() {
        assert!(is_sdd2_slug(Some("2026-12-14-0000-demo")));
        assert!(!is_sdd2_slug(Some("2026-12-13-2031-tdq-sdd-2-0")));
        assert!(scope_pattern_matches(
            "hooks/rust/tdq-dispatch/src/cli/{state_cmd,verify_cmd}.rs",
            "./hooks\\rust\\tdq-dispatch\\src\\cli\\verify_cmd.rs"
        ));
        assert!(scope_pattern_matches(
            "skills/tdq/SKILL.md",
            "plugins/tdq-workflow-agy/skills/tdq/SKILL.md"
        ));
        assert!(!scope_pattern_matches("scripts/tdq_state.py", "scripts/other.py"));

        let tmp = std::env::temp_dir().join(format!("tdq_ledger_gc_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        let rt = runtime_dir_path(&tmp);
        fs::create_dir_all(&rt).unwrap();
        fs::create_dir_all(tmp.join("docs/tdq")).unwrap();
        fs::write(
            tmp.join("docs/tdq/state.json"),
            r#"{"active_request":"2026-12-14-0100-active"}"#,
        )
        .unwrap();
        let active_ledger = rt.join("spec-ledger-2026-12-14-0100-active.json");
        let stale_other = rt.join("spec-ledger-2026-12-14-0001-old.json");
        fs::write(&active_ledger, "{}").unwrap();
        fs::write(&stale_other, "{}").unwrap();
        assert_eq!(clean_old_runtime_files(&tmp, Duration::ZERO), 1);
        assert!(active_ledger.exists(), "active spec-ledger must survive GC");
        assert!(!stale_other.exists(), "inactive spec-ledger can be GCed");
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_canonical_plan_sha_catches_top_of_file_edits_unc_and_lock_errors() {
        let base = "# Title\nIntro line\n\n## 1. Tasks\n- [ ] **T1** work\n";
        let top_edited = "# Edited Title\nIntro line\n\n## 1. Tasks\n- [ ] **T1** work\n";
        let top_task_injected = "# Title\n- [ ] **T0** sneaky\n\n## 1. Tasks\n- [ ] **T1** work\n";
        let checkbox_ticked = "# Title\nIntro line\n\n## 1. Tasks\n- [x] **T1** work\n";
        assert_ne!(canonical_plan_sha256_str(base), canonical_plan_sha256_str(top_edited));
        assert_ne!(canonical_plan_sha256_str(base), canonical_plan_sha256_str(top_task_injected));
        assert_eq!(canonical_plan_sha256_str(base), canonical_plan_sha256_str(checkbox_ticked));

        assert_eq!(
            normalize_windows_verbatim_str(r"\\?\UNC\server\share\repo\src\a.rs"),
            "//server/share/repo/src/a.rs"
        );
        assert_eq!(
            normalize_windows_verbatim_str(r"\\?\unc\SRV\Share\File.txt"),
            "//SRV/Share/File.txt"
        );
        assert_eq!(
            normalize_windows_verbatim_str(r"\\?\C:\Users\tdq\repo"),
            "C:/Users/tdq/repo"
        );

        let tmp = std::env::temp_dir().join(format!("tdq_storage_lock_err_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs/tdq")).unwrap();
        let streak_path = tmp.join("docs/tdq/stop_streak.json");
        fs::write(&streak_path, r#"{"sha":"s1","count":5}"#).unwrap();
        let _held = acquire_sidecar_lock(&streak_path, Duration::from_millis(200)).unwrap();
        assert_eq!(record_stop_streak(&tmp, "s2"), 0);
        assert_eq!(fs::read_to_string(&streak_path).unwrap(), r#"{"sha":"s1","count":5}"#);
        reset_stop_streak(&tmp);
        assert_eq!(fs::read_to_string(&streak_path).unwrap(), r#"{"sha":"s1","count":5}"#);
        drop(_held);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_cone_diff_sha256_hub_isolation_and_related_tests() {
        let tmp = std::env::temp_dir().join(format!("tdq_cone_hash_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("src")).unwrap();
        fs::create_dir_all(tmp.join("tests")).unwrap();
        fs::write(tmp.join("Cargo.toml"), "[package]\nname = \"x\"\n").unwrap();
        fs::write(tmp.join("src/a.rs"), "pub fn a() {}\n").unwrap();
        fs::write(tmp.join("src/b.rs"), "pub fn b() {}\n").unwrap();
        fs::write(tmp.join("tests/test_a.py"), "assert True\n").unwrap();

        let git = |args: &[&str]| {
            let st = Command::new("git").args(args).current_dir(&tmp).status().unwrap();
            assert!(st.success(), "git {:?} failed", args);
        };
        git(&["init", "-b", "main"]);
        git(&["config", "user.email", "t@example.com"]);
        git(&["config", "user.name", "Test"]);
        git(&["add", "-A"]);
        git(&["commit", "-m", "init"]);

        assert!(is_core_hub_file("Cargo.toml"));
        assert!(is_core_hub_file("hooks/rust/tdq-dispatch/src/storage.rs"));
        assert!(is_core_hub_file("plugins/tdq-workflow-agy/hooks.json"));
        assert!(!is_core_hub_file("src/a.rs"));
        assert!(!is_core_hub_file("docs/tdq/hooks.json"));
        assert!(is_related_test_file("tests/test_a.py", &["src/a.rs".into()]));
        assert!(!is_related_test_file("tests/test_b.py", &["src/a.rs".into()]));

        let snap0 = capture_worktree_diff_snapshot(&tmp).unwrap();
        let clean_a = compute_cone_diff_sha256(&tmp, &["src/a.rs".into()], Some(&snap0)).unwrap();
        assert_eq!(clean_a, snap0.global_diff_sha256);

        // Editing src/b.rs does not invalidate src/a.rs cone.
        fs::write(tmp.join("src/b.rs"), "pub fn b() { let _ = 1; }\n").unwrap();
        let snap1 = capture_worktree_diff_snapshot(&tmp).unwrap();
        assert_eq!(compute_cone_diff_sha256(&tmp, &["src/a.rs".into()], Some(&snap1)).unwrap(), clean_a);
        assert_ne!(compute_cone_diff_sha256(&tmp, &["src/b.rs".into()], Some(&snap1)).unwrap(), clean_a);

        // Editing related test tests/test_a.py invalidates src/a.rs cone.
        fs::write(tmp.join("tests/test_a.py"), "assert 1 == 1\n").unwrap();
        let snap2 = capture_worktree_diff_snapshot(&tmp).unwrap();
        assert_ne!(compute_cone_diff_sha256(&tmp, &["src/a.rs".into()], Some(&snap2)).unwrap(), clean_a);

        // Editing hub Cargo.toml switches ALL cones to full dirty diff.
        fs::write(tmp.join("Cargo.toml"), "[package]\nname = \"y\"\n").unwrap();
        let snap3 = capture_worktree_diff_snapshot(&tmp).unwrap();
        assert!(snap3.has_dirty_hub);
        assert_eq!(compute_cone_diff_sha256(&tmp, &["src/a.rs".into()], Some(&snap3)).unwrap(), snap3.global_diff_sha256);
        assert_eq!(compute_cone_diff_sha256(&tmp, &["src/b.rs".into()], Some(&snap3)).unwrap(), snap3.global_diff_sha256);

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_qc2_related_tests_dir_slash_ledger_binding_and_cone_with_changed() {
        let plan = "- [x] **T1.1** Alpha — Test: `pytest tests/sub/`\n  - Req: M1\n  - Chạm: `src/a.rs`\n";
        let (_allowed, mut entries) = extract_plan_ledger_spec(plan);
        assert_eq!(entries[0].related_tests, vec!["tests/sub/".to_string()]);
        let ledger_a = SpecLedger {
            schema_version: 1,
            slug: "2026-12-15-0330-qc2".into(),
            plan_sha256: "p".into(),
            allowed_files: vec!["src/a.rs".into()],
            entries: entries.clone(),
        };
        entries[0].related_tests = vec!["tests/other/".into()];
        let ledger_b = SpecLedger { entries, ..ledger_a.clone() };
        assert_ne!(
            compute_spec_ledger_core_sha256(&ledger_a),
            compute_spec_ledger_core_sha256(&ledger_b),
        );

        let tmp = std::env::temp_dir().join(format!("tdq_qc2_cone_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("tests/sub")).unwrap();
        fs::create_dir_all(tmp.join("src")).unwrap();
        fs::write(tmp.join("src/a.rs"), "pub fn a() {}\n").unwrap();
        fs::write(tmp.join("tests/sub/custom.py"), "assert True\n").unwrap();
        for args in [
            vec!["init", "-b", "main"],
            vec!["config", "user.email", "t@example.com"],
            vec!["config", "user.name", "Test"],
            vec!["add", "-A"],
            vec!["commit", "-m", "init"],
        ] {
            assert!(Command::new("git").args(&args).current_dir(&tmp).status().unwrap().success());
        }
        let h0 = compute_cone_diff_sha256_with_changed(&tmp, &["src/a.rs".into()], &["tests/sub/".into()], &[]).unwrap();
        fs::write(tmp.join("tests/sub/custom.py"), "assert 1 == 1\n").unwrap();
        let h1 = compute_cone_diff_sha256_with_changed(&tmp, &["src/a.rs".into()], &["tests/sub/".into()], &["tests/sub/custom.py".into()]).unwrap();
        assert_ne!(h0, h1);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_2lane_39_hubs_anti_spoofing_and_fallback_ledger_seal() {
        for hub in [
            "hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs",
            "hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd/mod.rs",
            "hooks/rust/tdq-dispatch/src/events/pre_tool_use/mod.rs",
            "hooks/rust/tdq-dispatch/src/events/stop_streak.rs",
            "scripts/tdq_meta_gate.py",
            "plugins/tdq-workflow-agy/scripts/tdq_meta_gate.py",
            "tools/patches/agy_launchers.py",
            "bin/tdq-dispatch-linux-x86_64",
            "plugins/tdq-workflow-agy/bin/tdq-dispatch.exe",
            "hooks/rust/tdq-dispatch/prebuilt/bin-versions.json",
        ] {
            assert!(is_core_hub_file(hub), "expected hub: {hub}");
        }
        let tmp = std::env::temp_dir().join(format!("tdq_2lane_rust_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("src")).unwrap();
        fs::create_dir_all(tmp.join("docs/tdq/logs")).unwrap();
        fs::create_dir_all(tmp.join("docs/tdq/artifacts/req1")).unwrap();
        fs::create_dir_all(tmp.join("hooks/rust/tdq-dispatch/src/cli/fake_mod")).unwrap();
        fs::write(tmp.join("src/a.py"), "x = 1\n").unwrap();
        fs::write(tmp.join("install.py"), "print(1)\n").unwrap();
        fs::write(tmp.join("docs/tdq/logs/RUN.LOG"), "ok\n").unwrap();
        fs::write(tmp.join("docs/tdq/logs/EVIL.SH"), "#!/bin/sh\nid\n").unwrap();
        fs::write(tmp.join("hooks/rust/tdq-dispatch/src/cli/fake_mod/mod.rs"), "// #[cfg(test)]\nmod tests;\n").unwrap();
        fs::write(tmp.join("hooks/rust/tdq-dispatch/src/cli/fake_mod/tests.rs"), "pub fn bad() {}\n").unwrap();

        let dotdot = classify_scope_path(
            "./src/../src/a.py", Some(&tmp), "implement", &["src/a.py".into()], &[], &[], &[], false, false, None,
        );
        assert_eq!(dotdot, ScopeTierDecision::AllowDeclared);
        let esc = classify_scope_path(
            "docs/tdq/../../src/a.py", Some(&tmp), "implement", &["src/a.py".into()], &[], &[], &[], false, false, None,
        );
        assert!(matches!(esc, ScopeTierDecision::DenyBlock { .. }));
        let warn_log = classify_scope_path(
            "docs/tdq/logs/RUN.LOG", Some(&tmp), "qc", &[], &[], &[], &[], false, false, None,
        );
        assert!(matches!(warn_log, ScopeTierDecision::WarningOnly { .. }));
        let evil_sh = classify_scope_path(
            "docs/tdq/logs/EVIL.SH", Some(&tmp), "qc", &[], &[], &[], &[], false, false, None,
        );
        assert!(matches!(evil_sh, ScopeTierDecision::DenyBlock { .. }));
        let bad_mod_rs = classify_scope_path(
            "hooks/rust/tdq-dispatch/src/cli/fake_mod/tests.rs", Some(&tmp), "qc", &[], &[], &[], &[], false, false, None,
        );
        assert!(matches!(bad_mod_rs, ScopeTierDecision::DenyBlock { .. }));

        let root_paths = extract_paths_from_scope_line("`src/a.py`, `install.py`", Some(&tmp));
        assert!(root_paths.contains(&"install.py".to_string()));

        let plan = "- [~] **T1.1** Work — Test: `pytest tests/a.py`\n  - Req: M1\n  - Chạm: `src/a.py`\n  - Dự phòng: `pytest tests/fallback.py`\n";
        let (_a, mut entries) = extract_plan_ledger_spec(plan);
        assert_eq!(entries[0].fallback_cmd.as_deref(), Some("pytest tests/fallback.py"));
        let sha_before = entries[0].fallback_cmd_sha256.clone().unwrap();
        let ledger1 = SpecLedger { schema_version: 1, slug: "2026-12-15-9999-test".into(), plan_sha256: "p".into(), allowed_files: vec![], entries: entries.clone() };
        entries[0].fallback_cmd = Some("pytest tests/tampered.py".into());
        let ledger2 = SpecLedger { entries, ..ledger1.clone() };
        assert_ne!(compute_spec_ledger_core_sha256(&ledger1), compute_spec_ledger_core_sha256(&ledger2));
        assert_eq!(sha_before.len(), 64);

        let before = "* [x] **T1.1** A\n- [ ] **T1.2** B\n";
        let after = "* [x] **T1.1** A\n* [~] **T1.2** B\n* [ ] **T1.3** C\n";
        assert_eq!(parse_task_checkbox("* [x] **T1.1** Done"), Some('x'));
        let note = format_plan_tick_progress_note(before, after, "vi").unwrap();
        assert!(note.contains("1/3") && note.contains("T1.2"), "got {note}");
        assert!(format_plan_tick_progress_note(after, after, "vi").is_none());

        #[cfg(unix)]
        {
            let _ = std::os::unix::fs::symlink(tmp.join("src"), tmp.join("docs/tdq/sym"));
            let sym_dotdot = classify_scope_path(
                "docs/tdq/sym/../x", Some(&tmp), "implement", &[], &[], &[], &[], false, false, None,
            );
            assert!(matches!(sym_dotdot, ScopeTierDecision::DenyBlock { .. }), "got {sym_dotdot:?}");
        }
        assert!(matches!(
            classify_scope_path(".git/config", Some(&tmp), "implement", &[], &[], &[], &[], true, false, None),
            ScopeTierDecision::DenyBlock { .. }
        ));
        assert!(matches!(
            classify_scope_path("docs/tdq/memory/.env", Some(&tmp), "implement", &[], &[], &[], &[], false, false, None),
            ScopeTierDecision::DenyBlock { ref reason } if reason.starts_with("Secret path blocked:")
        ));
        assert!(validate_log_or_jsonl_text("import os\n", false).is_err());
        assert!(validate_log_or_jsonl_text("{bad\n", true).is_err());
        assert!(validate_log_or_jsonl_text("{\"ok\":1}\n", true).is_ok());

        let _ = fs::remove_dir_all(&tmp);
    }
}
