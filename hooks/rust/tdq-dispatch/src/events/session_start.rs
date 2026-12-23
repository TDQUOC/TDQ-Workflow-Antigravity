//! SessionStart fast-path in pure Rust.
//! Emits identical `HEAD` (`RULE` + `render_next(compact=true)`) and `TDQ:GON` when the project
//! stamps/tools are ready on Antigravity; delegates any setup/update/recovery path to Python.

use crate::protocol::{HookDecision, HookPayload, HostKind};
use crate::storage::{
    already_reminded, append_turn_row, effective_phase, now_iso_utc,
    read_tdq_state, resolve_setup_state_dir_with, setup_pending_flag_exists, TdqState,
};
use crate::RouteOutcome;
use serde_json::Value;
use std::env;
use std::fs;
use std::path::{Path, PathBuf};
use std::time::UNIX_EPOCH;

const RULE_LINE: &str = "[TDQ] Rule: handle any [TDQ:<CODE>] directive FIRST silently (never echo raw [TDQ:*] tags or checkmarks into user chat); write state only via scripts/tdq_state.py.";
const HEAD_MAX_LINES: usize = 12;
const HEAD_MAX_CHARS: usize = 600;
const FULL_MAX_LINES: usize = 160;
const FULL_MAX_CHARS: usize = 8200;
const DISPLAY_PATH_CAP: usize = 32;

fn cap_lines_and_chars(text: &str, max_lines: usize, max_chars: usize) -> String {
    let lines: Vec<&str> = text.lines().take(max_lines).collect();
    let joined = lines.join("\n");
    if joined.chars().count() <= max_chars {
        return joined;
    }
    let keep = max_chars.saturating_sub(1);
    let byte_end = joined
        .char_indices()
        .nth(keep)
        .map(|(i, _)| i)
        .unwrap_or(joined.len());
    format!("{}\u{2026}", joined[..byte_end].trim_end())
}

fn on_path(exe_names: &[&str]) -> bool {
    let Some(path_os) = env::var_os("PATH") else {
        return false;
    };
    for dir in env::split_paths(&path_os) {
        let low = dir.to_string_lossy().to_ascii_lowercase();
        if cfg!(windows) && low.contains("windowsapps") {
            continue;
        }
        for name in exe_names {
            if dir.join(name).is_file() {
                return true;
            }
        }
    }
    false
}

fn resolve_home_dir() -> Option<PathBuf> {
    if cfg!(windows) {
        env::var_os("USERPROFILE")
            .filter(|v| !v.is_empty())
            .or_else(|| env::var_os("HOME").filter(|v| !v.is_empty()))
    } else {
        env::var_os("HOME")
            .filter(|v| !v.is_empty())
            .or_else(|| env::var_os("USERPROFILE").filter(|v| !v.is_empty()))
    }
    .map(PathBuf::from)
}

fn caveman_ready_or_muted(workspace_root: &Path, sid: &str) -> bool {
    if already_reminded(workspace_root, sid, "SETUP-CAVEMAN") {
        return true;
    }
    if env::var("TDQ_MUTE_CAVEMAN_PROMPT").as_deref() == Ok("1") {
        return true;
    }
    let cfg_path = env::var_os("TDQ_CAVEMAN_CONFIG")
        .filter(|v| !v.is_empty())
        .map(PathBuf::from)
        .or_else(|| resolve_home_dir().map(|h| h.join(".tdq").join("caveman.json")));
    let Some(path) = cfg_path else {
        return false;
    };
    fs::read_to_string(path)
        .ok()
        .and_then(|s| serde_json::from_str::<Value>(&s).ok())
        .is_some_and(|v| {
            v.get("enabled").and_then(|b| b.as_bool()) == Some(true)
                || v.get("prompt_muted").and_then(|b| b.as_bool()) == Some(true)
                || v.get("mute_prompt").and_then(|b| b.as_bool()) == Some(true)
        })
}

fn rtk_prefs_muted_at(home: Option<&Path>) -> bool {
    let Some(path) = home.map(|h| h.join(".gemini").join("config").join("tdq-rtk-prefs.json")) else {
        return false;
    };
    fs::read_to_string(path)
        .ok()
        .and_then(|s| serde_json::from_str::<Value>(&s).ok())
        .is_some_and(|v| {
            v.get("mute_prompt").and_then(|b| b.as_bool()) == Some(true)
                || v.get("prompt_muted").and_then(|b| b.as_bool()) == Some(true)
        })
}

fn rtk_ready_or_muted(workspace_root: &Path, sid: &str) -> bool {
    already_reminded(workspace_root, sid, "SETUP-RTK")
        || env::var("TDQ_MUTE_RTK_PROMPT").as_deref() == Ok("1")
        || rtk_prefs_muted_at(resolve_home_dir().as_deref())
}

fn update_notice_exists() -> bool {
    let home = env::var_os("HOME")
        .filter(|v| !v.is_empty())
        .or_else(|| env::var_os("USERPROFILE").filter(|v| !v.is_empty()))
        .map(PathBuf::from);
    let dir = resolve_setup_state_dir_with(
        env::var("TDQ_SETUP_STATE_DIR").ok().as_deref(),
        env::var("TDQ_KHONG_CHAM_MAY").ok().as_deref(),
        env::var("PLUGIN_DATA").ok().as_deref(),
        env::var("GEMINI_CONFIG_DIR").ok().as_deref(),
        home.as_deref(),
    );
    dir.is_some_and(|d| d.join("update-available.json").is_file() || d.join("update-notice.json").is_file())
}

fn is_real_git_project(workspace_root: &Path) -> bool {
    if !workspace_root.join(".git").exists() || workspace_root.parent().is_none() {
        return false;
    }
    let home = env::var_os("USERPROFILE").or_else(|| env::var_os("HOME")).map(PathBuf::from);
    if let Some(h) = home {
        if workspace_root == h {
            return false;
        }
    }
    true
}

fn stamp_ready(workspace_root: &Path) -> bool {
    let rel_path = workspace_root.join("docs").join("tdq").join(".tdq-phat-hanh.json");
    let Ok(rel_raw) = fs::read_to_string(&rel_path) else {
        return false;
    };
    let Ok(rel_val) = serde_json::from_str::<Value>(&rel_raw) else {
        return false;
    };
    if rel_val.get("phien_ban").and_then(|v| v.as_str()) != Some(env!("CARGO_PKG_VERSION")) {
        return false;
    }
    let stamp_path = workspace_root.join("docs").join("tdq").join(".tdq-san-sang.json");
    let Ok(stamp_meta) = fs::metadata(&stamp_path) else {
        return false;
    };
    let Ok(stamp_raw) = fs::read_to_string(&stamp_path) else {
        return false;
    };
    let Ok(stamp) = serde_json::from_str::<Value>(&stamp_raw) else {
        return false;
    };
    if stamp.get("dang_dung").and_then(|v| v.as_bool()) == Some(true) {
        return false;
    }
    let mod_path = workspace_root.join("docs").join("tdq").join(".tdq-lsp-module.json");
    if let (Ok(mm), Ok(sm)) = (fs::metadata(&mod_path).and_then(|m| m.modified()), stamp_meta.modified()) {
        if mm.duration_since(UNIX_EPOCH).unwrap_or_default() > sm.duration_since(UNIX_EPOCH).unwrap_or_default() {
            return false;
        }
    }
    let Some(tang) = stamp.get("tang").and_then(|v| v.as_object()) else {
        return false;
    };
    ["grep", "lsp", "graphify"]
        .iter()
        .all(|k| tang.get(*k).and_then(|t| t.get("san_sang")).and_then(|b| b.as_bool()) == Some(true))
}

fn resolve_plugin_root(workspace_root: &Path) -> Option<PathBuf> {
    let mut cands = Vec::new();
    for env_key in ["PLUGIN_ROOT", "CLAUDE_PLUGIN_ROOT", "CODEX_PLUGIN_ROOT", "TDQ_PLUGIN_ROOT"] {
        if let Some(pr) = env::var_os(env_key).filter(|v| !v.is_empty()) {
            cands.push(PathBuf::from(pr));
        }
    }
    if let Ok(exe) = env::current_exe() {
        if let Some(bundle) = exe.parent().and_then(|b| b.parent()) {
            cands.push(bundle.to_path_buf());
        }
    }
    cands.push(workspace_root.join("plugins").join("tdq-workflow-agy"));
    cands.push(workspace_root.join("claude-plugin"));
    cands.push(workspace_root.join("codex-plugin"));
    cands.push(workspace_root.to_path_buf());
    cands
        .into_iter()
        .find(|root| root.join("skills/tdq-deep/references/soul.md").is_file())
}

fn display_project_path(workspace_root: &Path) -> String {
    let full = workspace_root.to_string_lossy().into_owned();
    if full.chars().count() <= DISPLAY_PATH_CAP {
        return full;
    }
    let norm = full.replace('\\', "/");
    let segs: Vec<&str> = norm.trim_end_matches('/').split('/').filter(|s| !s.is_empty()).collect();
    let mut last_short = String::new();
    for take_n in [2usize, 1usize] {
        let start = segs.len().saturating_sub(take_n);
        let short = format!("\u{2026}/{}", segs[start..].join("/"));
        if short.chars().count() <= DISPLAY_PATH_CAP {
            return short;
        }
        last_short = short;
    }
    let total_chars = last_short.chars().count();
    let skip = total_chars.saturating_sub(DISPLAY_PATH_CAP.saturating_sub(1));
    let tail: String = last_short.chars().skip(skip).collect();
    format!("\u{2026}{}", tail)
}

fn phase_key_str(state: &TdqState) -> &str {
    let req = state.active_request.as_deref().map(str::trim).unwrap_or("");
    if req.is_empty() {
        return "no_state";
    }
    let eff = effective_phase(state);
    if state.lane.as_deref() == Some("quick") {
        if state.quick_approved == Some(true) && matches!(eff, "report" | "idle") {
            return eff;
        }
        if state.quick_approved != Some(true) && eff == "analyze" {
            return "quick_analyze";
        }
        return "quick";
    }
    eff
}

fn phase_action_and_cmd(state: &TdqState, pkey: &str) -> (&'static str, &'static str, &'static str) {
    let inv = state.work_kind.as_deref() == Some("investigate");
    if inv {
        return match pkey {
            "analyze" => ("Scope target areas, form hypotheses, ask only if ambiguous", "python3 scripts/tdq_state.py set phase=spec", "Scoping hypotheses settled, no ambiguous question left"),
            "spec" => ("Write investigation spec (Work kind: investigate, skip 2b & Archify preview), STOP for approval", "python3 scripts/tdq_state.py approve spec --by \"<the user's sentence verbatim>\"", "spec_approved = true"),
            "plan" => ("Write investigation plan (Tier 0 SAS or no_worktree shards, ask main|subagent), STOP", "python3 scripts/tdq_state.py approve plan --mode <main|subagent> --by \"<verbatim>\"", "plan_approved = true"),
            "implement" => ("Investigate via Shard+Merge, checkpoint on Weighted Burden, draft report", "python3 scripts/tdq_state.py set phase=qc", "All tasks [x], evidence merged, report draft ready"),
            "quick_analyze" => ("Record 2-3 hypotheses in brief and write mini-plan (<=60L, tol 65L)", "python3 scripts/tdq_state.py approve quick --by \"<the user's sentence verbatim>\"", "Hypotheses and mini-plan <=60L (tolerance 65L) ready"),
            "quick" => ("Mini-plan (<=60L, tol 65L) -> approve quick -> investigate & draft -> QC-I1..I4", "python3 scripts/tdq_state.py approve quick --by \"<the user's sentence verbatim>\"", "quick_approved, log, QC-I1..I4 PASS, phase=report"),
            _ => ("Wait for a new request from the user", "python3 scripts/tdq_state.py init <YYYY-MM-DD-HHMM-slug> <nhanh|chuyen-sau> [--lang <code>]", "A new request is open"), // i18n-allow
        };
    }
    match pkey {
        "no_state" => ("Ask the user to pick a lane, then open a new request", "python3 scripts/tdq_state.py init <YYYY-MM-DD-HHMM-slug> <nhanh|chuyen-sau> [--lang <code>]", "state.json has active_request and lane"), // i18n-allow
        "analyze" => ("Read the code, research, interview the user in plain chat (Pure Visual Markdown Tables + Grounded Recommendation) until nothing is vague", "python3 scripts/tdq_state.py set phase=spec", "Brief passes R21 and analyze_chat_turns >= 1 (or Verified Exemption matches brief)"),
        "spec" => ("Write the spec (with its roadmap section), register spec_file, present the summary and STOP for the user's approval", "python3 scripts/tdq_state.py approve spec --by \"<the user's sentence verbatim>\"", "spec_approved = true"),
        "plan" => ("Write the plan with a PROPOSED mode, register plan_file, present it and STOP for approval", "python3 scripts/tdq_state.py approve plan --by \"<verbatim>\"", "plan_approved = true"),
        "mode" => ("List the modes `modes --json` reports as offerable, ask the user to choose, STOP for the answer", "python3 scripts/tdq_state.py approve plan --mode <main|subagent|codex> --by \"<verbatim>\"", "implement_mode is not null"),
        "implement" if state.implement_mode.as_deref() == Some("subagent") => ("Assign the WHOLE plan first (step 0), then pipeline ready tasks up to cap (default 6 via team.max_parallel_branches) to sub-agents, merging finished branches and backfilling free slots immediately — the leader only does what cannot be split", "python3 scripts/tdq_state.py set phase=qc", "Every task in the plan is ticked [x] and no leftover worktree remains"),
        "implement" => ("Do the whole plan in one turn, mark [~] when a task starts, red\u{2192}green, flip to [x] as soon as it passes", "python3 scripts/tdq_state.py set phase=qc", "Every task in the plan is ticked [x]"),
        "quick_analyze" => ("Recon code, run a focused plain-chat discovery check (upgrade to full if >=2 substantive gaps), write Brief (R21), then present mini spec/plan", "python3 scripts/tdq_state.py approve quick --by \"<the user's sentence verbatim>\"", "Brief passes R21 with analyze_chat_turns >= 1 (or Verified Exemption) and mini spec/plan is ready for approval"),
        "quick" => ("Analyse \u{2192} a mini spec/plan merged into one file \u{2192} ask the QC level \u{2192} wait for approval \u{2192} write the working log FIRST \u{2192} implement \u{2192} QC at that level \u{2192} a fix round if it FAILs", "python3 scripts/tdq_state.py approve quick --by \"<the user's sentence verbatim>\"", "quick_approved = true, the log is written, phase is report"),
        _ => ("Wait for a new request from the user", "python3 scripts/tdq_state.py init <YYYY-MM-DD-HHMM-slug> <nhanh|chuyen-sau> [--lang <code>]", "A new request is open"), // i18n-allow
    }
}

fn render_compact_head(workspace_root: &Path, state: &TdqState) -> String {
    let pkey = phase_key_str(state);
    let proj = display_project_path(workspace_root);
    let head = match state.active_request.as_deref().map(str::trim).filter(|s| !s.is_empty()) {
        None => format!("[TDQ:NEXT] no request \u{00b7} phase idle \u{00b7} Project: {}", proj),
        Some(req) => {
            let lane = state.lane.as_deref().filter(|s| matches!(*s, "quick" | "full")).unwrap_or("?");
            let inv = if state.work_kind.as_deref() == Some("investigate") { " \u{00b7} kind:inv" } else { "" };
            format!("[TDQ:NEXT] {} \u{00b7} lane {} \u{00b7} phase {} \u{00b7} Project: {}{}", req, lane, pkey, proj, inv)
        }
    };
    let muc_gat = state.muc_gat.as_deref().filter(|m| matches!(*m, "lite" | "full" | "ultra" | "off")).unwrap_or("full");
    let muc_qc = state.muc_qc.as_deref().filter(|m| matches!(*m, "lite" | "full" | "ultra" | "off")).unwrap_or("full");
    let (action, cmd, done_when) = phase_action_and_cmd(state, pkey);
    let block = [
        RULE_LINE.to_string(),
        head,
        format!("Lean level: {}", muc_gat),
        format!("QC level: {}", muc_qc),
        format!("Next: {}", action),
        "Command:".to_string(),
        format!("  {}", cmd),
        "Full checklist: python3 scripts/tdq_state.py next".to_string(),
        format!("Done when: {}", done_when),
    ]
    .join("\n");
    cap_lines_and_chars(&block, HEAD_MAX_LINES, HEAD_MAX_CHARS)
}

fn filter_gon_law_body(plugin_root: &Path, muc_gat: &str) -> Option<String> {
    if muc_gat == "off" {
        return Some(String::new());
    }
    let path = plugin_root.join("skills/tdq-deep/references/soul.md");
    let raw = fs::read_to_string(path).ok()?;
    let start = raw.find("<!-- luat-gon:bat-dau -->")?;
    let rest = &raw[start + "<!-- luat-gon:bat-dau -->".len()..];
    let end = rest.find("<!-- luat-gon:ket-thuc -->")?;
    let body = rest[..end].trim();
    let skip_headers: &[&str] = match muc_gat {
        "lite" => &["### Intensity table", "### RIGHT / WRONG for this law", "### Extra at level ultra"],
        "full" => &["### RIGHT / WRONG for this law", "### Extra at level ultra"],
        "ultra" => &[],
        _ => &["### RIGHT / WRONG for this law", "### Extra at level ultra"],
    };
    let mut kept = Vec::new();
    let mut dropping = false;
    for line in body.lines() {
        if line.starts_with("### ") {
            dropping = skip_headers.contains(&line.trim());
        }
        if !dropping {
            kept.push(line);
        }
    }
    Some(kept.join("\n").trim().to_string())
}

fn rewrite_project_script_paths(text: &str, workspace_root: &Path, plugin_root: &Path) -> String {
    static RE_SCRIPT: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
    if !text.contains("python3 scripts/") || workspace_root.join("scripts/tdq_state.py").is_file() {
        return text.to_string();
    }
    let re = RE_SCRIPT.get_or_init(|| {
        regex::Regex::new(r"python3 scripts/([\w.-]+\.py)").expect("valid script regex")
    });
    let base = plugin_root.to_string_lossy().replace('\\', "/");
    let root_trim = base.trim_end_matches('/');
    re.replace_all(text, |caps: &regex::Captures| {
        let name = &caps[1];
        if workspace_root.join("scripts").join(name).is_file() {
            caps[0].to_string()
        } else {
            format!("python3 \"{}/scripts/{}\"", root_trim, name)
        }
    })
    .into_owned()
}

fn can_run_rust_session_start(
    payload: &HookPayload,
    workspace_root: &Path,
    _host: HostKind,
    sid: &str,
    host_blocked: bool,
) -> bool {
    if env::var("TDQ_SESSION_FORCE_PYTHON").as_deref() == Ok("1") {
        return false;
    }
    if host_blocked || !is_real_git_project(workspace_root) {
        return false;
    }
    let src = payload.extra.get("source").and_then(|v| v.as_str()).unwrap_or("");
    if matches!(src.trim().to_ascii_lowercase().as_str(), "compact" | "resume") {
        return false;
    }
    if !stamp_ready(workspace_root) || !caveman_ready_or_muted(workspace_root, sid) {
        return false;
    }
    if cfg!(windows) && !on_path(&["python3.exe", "python3.cmd", "python3.bat"]) {
        return false;
    }
    let graphify_ok = on_path(if cfg!(windows) { &["graphify.exe", "graphify.cmd", "graphify"] } else { &["graphify"] });
    let rtk_ok = on_path(if cfg!(windows) { &["rtk.exe", "rtk"] } else { &["rtk"] });
    let rg_ok = on_path(if cfg!(windows) { &["rg.exe", "rg"] } else { &["rg"] });
    if !graphify_ok || ((!rtk_ok || !rg_ok) && !rtk_ready_or_muted(workspace_root, sid)) {
        return false;
    }
    !workspace_root.join("docs/tdq/test-ledger.json").is_file()
}

fn build_session_law_text(
    workspace_root: &Path,
    sid: &str,
    state: &crate::storage::TdqState,
    pkey: &str,
    muc: &str,
    than: &str,
) -> (Option<&'static str>, String, usize) {
    let hat = crate::storage::compute_hat(state);
    let lens = crate::storage::format_active_lens(state);
    if hat == "CONSULT" {
        if already_reminded(workspace_root, sid, "TDQ:CONSULT") {
            return (None, String::new(), 0);
        }
        let wait = crate::storage::cong_dang_cho(state).unwrap_or("phase_gate");
        let msg = format!(
            "[TDQ:CONSULT] Two-Hat=CONSULT (phase={}, wait={}) \u{00b7} lens={} \u{2014} diagnose/spec strictly through active domain lens; do not edit code or bypass gates.",
            pkey, wait, lens
        );
        return (Some("TDQ:CONSULT"), msg, 1);
    }
    if than.is_empty() || already_reminded(workspace_root, sid, "TDQ:GON") {
        return (None, String::new(), 0);
    }
    if state.work_kind.as_deref() == Some("investigate") {
        let msg = format!(
            "[TDQ:GON] muc_gat={} \u{00b7} lens={} \u{00b7} investigate mode: cite file:line or URL+ts per claim.\nWrite ONLY inside assigned artifact shard; never edit source files.\nSynthesize via evidence shards.",
            muc, lens
        );
        return (Some("TDQ:GON"), msg, 1);
    }
    if pkey == "implement" {
        let msg = format!(
            "[TDQ:GON] The build-less-than-asked law (muc_gat={}, lens={}) \u{2014} climb this ladder before you create anything:\n{}",
            muc, lens, than
        );
        return (Some("TDQ:GON"), msg, than.lines().count());
    }
    let msg = format!(
        "[TDQ:GON] The build-less-than-asked law (muc_gat={}, lens={}) \u{2014} full ladder loads during phase implement (see skills/tdq-deep/references/soul.md).",
        muc, lens
    );
    (Some("TDQ:GON"), msg, 1)
}

/// Handle `SessionStart` cleanly in Rust when setup/readiness/tool checks are already green.
pub fn handle_session_start(
    payload: &HookPayload,
    workspace_root: &Path,
    host: HostKind,
) -> RouteOutcome {
    let blocked = setup_pending_flag_exists() || update_notice_exists();
    handle_session_start_with_flag(payload, workspace_root, host, blocked)
}

fn handle_session_start_with_flag(
    payload: &HookPayload,
    workspace_root: &Path,
    host: HostKind,
    host_blocked: bool,
) -> RouteOutcome {
    let sid = payload.canonical_session_id();
    let state_root = crate::events::pre_tool_use::resolve_state_root(workspace_root);
    crate::events::stop_streak::flush_stranded_analyze_wait(&state_root, &sid);
    if !can_run_rust_session_start(payload, &state_root, host, &sid, host_blocked) {
        return RouteOutcome::DelegatePython;
    }
    let Some(plugin_root) = resolve_plugin_root(workspace_root).or_else(|| resolve_plugin_root(&state_root)) else {
        return RouteOutcome::DelegatePython;
    };
    let state = read_tdq_state(&state_root).unwrap_or_default();
    let pkey = phase_key_str(&state);
    if matches!(pkey, "qc" | "report") {
        return RouteOutcome::DelegatePython;
    }
    let muc = state.muc_gat.as_deref().filter(|m| matches!(*m, "lite" | "full" | "ultra" | "off")).unwrap_or("full");
    let Some(than) = filter_gon_law_body(&plugin_root, muc) else {
        return RouteOutcome::DelegatePython;
    };
    let head = render_compact_head(&state_root, &state);
    let (remind_code, law_text, so_dong) =
        build_session_law_text(&state_root, &sid, &state, pkey, muc, &than);
    let combined = if law_text.is_empty() { head } else { format!("{}\n\n{}", head, law_text) };
    let rewritten = rewrite_project_script_paths(&combined, &state_root, &plugin_root);
    let final_out = cap_lines_and_chars(&rewritten, FULL_MAX_LINES, FULL_MAX_CHARS);
    if let Some(code) = remind_code {
        append_turn_row(
            &state_root,
            &sid,
            &serde_json::json!({
                "ts": now_iso_utc(), "kind": "remind", "event": "remind", "session": sid,
                "code": code, "source_event": "SessionStart", "muc_gat": muc, "so_dong": so_dong
            }),
        );
    }
    RouteOutcome::Decided(HookDecision::inject(final_out, None))
}

fn handle_session_start_silent_on_idle(payload: &HookPayload, workspace_root: &Path) -> RouteOutcome {
    let state_root = crate::events::pre_tool_use::resolve_state_root(workspace_root);
    let sid = payload.canonical_session_id();
    crate::events::stop_streak::flush_stranded_analyze_wait(&state_root, &sid);
    let Some(state) = read_tdq_state(&state_root) else {
        return RouteOutcome::Decided(HookDecision::empty_json());
    };
    let req = state
        .active_request
        .as_deref()
        .map(str::trim)
        .unwrap_or("");
    let phase = phase_key_str(&state);
    if req.is_empty() || phase == "idle" {
        return RouteOutcome::Decided(HookDecision::empty_json());
    }
    crate::storage::reset_stop_streak(&state_root);
    let lane = state
        .lane
        .as_deref()
        .filter(|s| matches!(*s, "quick" | "full"))
        .unwrap_or("full");
    let plan_part = state
        .plan_file
        .as_deref()
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .map(|p| format!(" \u{00b7} plan {}", p))
        .unwrap_or_default();
    let hat = crate::storage::compute_hat(&state);
    let lens = crate::storage::format_active_lens(&state);
    let extra = if matches!(phase, "analyze" | "quick_analyze") { " \u{00b7} channel:plain-chat" } else { "" };
    let line = format!(
        "[TDQ:NEXT] {} \u{00b7} lane {} \u{00b7} phase {}{} \u{00b7} hat:{} \u{00b7} lens:{}{}",
        req, lane, phase, plan_part, hat, lens, extra
    )
    .replace(['\r', '\n'], " ");
    RouteOutcome::Decided(HookDecision::inject(line, None))
}

/// Handle `SessionStart` with AGY-Native v2 `--silent-on-idle` O(1) fast path.
pub fn handle_session_start_v2(
    payload: &HookPayload,
    workspace_root: &Path,
    host: HostKind,
    silent_on_idle: bool,
) -> RouteOutcome {
    if silent_on_idle {
        return handle_session_start_silent_on_idle(payload, workspace_root);
    }
    handle_session_start(payload, workspace_root, host)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_session_start_silent_on_idle_v2() {
        let tmp = std::env::temp_dir().join(format!("tdq_ss_silent_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs/tdq")).unwrap();
        let p = HookPayload::default();

        // Missing state.json -> {} (0 bytes extra systemMessage)
        assert_eq!(
            handle_session_start_v2(&p, &tmp, HostKind::Agy, true),
            RouteOutcome::Decided(HookDecision::empty_json())
        );

        // Idle phase -> {}
        fs::write(
            tmp.join("docs/tdq/state.json"),
            r#"{"active_request":null,"phase":"idle"}"#,
        )
        .unwrap();
        assert_eq!(
            handle_session_start_v2(&p, &tmp, HostKind::Agy, true),
            RouteOutcome::Decided(HookDecision::empty_json())
        );

        // Active Deep Path -> concise 1-line resume context
        fs::write(
            tmp.join("docs/tdq/state.json"),
            r#"{"active_request":"req-v2","lane":"full","phase":"implement","plan_file":"docs/tdq/plan/req-v2.md"}"#,
        )
        .unwrap();
        match handle_session_start_v2(&p, &tmp, HostKind::Agy, true) {
            RouteOutcome::Decided(dec) => {
                let steps = dec.inject_steps.expect("injectSteps for active deep path");
                let msg = &steps[0].system_message.system_message;
                assert!(!msg.contains('\n'), "expected 1-line resume context: {}", msg);
                assert!(msg.contains("[TDQ:NEXT] req-v2"), "{}", msg);
                assert!(msg.contains("phase implement"), "{}", msg);
                assert!(msg.contains("docs/tdq/plan/req-v2.md"), "{}", msg);
            }
            RouteOutcome::DelegatePython => panic!("silent-on-idle must stay in Rust O(1)"),
        }
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_session_start_delegates_without_git_or_stamp() {
        let tmp = std::env::temp_dir().join(format!("tdq_ss_del_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(&tmp).unwrap();
        let p = HookPayload::default();
        assert_eq!(handle_session_start(&p, &tmp, HostKind::Agy), RouteOutcome::DelegatePython);
        fs::create_dir_all(tmp.join(".git")).unwrap();
        assert_eq!(handle_session_start(&p, &tmp, HostKind::Agy), RouteOutcome::DelegatePython);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_session_start_fast_path_emits_head_and_gon_when_ready() {
        let tmp = std::env::temp_dir().join(format!("tdq_ss_fast_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join(".git")).unwrap();
        fs::create_dir_all(tmp.join("docs/tdq")).unwrap();
        fs::create_dir_all(tmp.join("skills/tdq-deep/references")).unwrap();
        fs::create_dir_all(tmp.join("scripts")).unwrap();
        fs::write(tmp.join("scripts/tdq_state.py"), "# stub").unwrap();
        fs::write(
            tmp.join("skills/tdq-deep/references/soul.md"),
            "<!-- luat-gon:bat-dau -->\n1. Rule A\n### Intensity table\nx\n<!-- luat-gon:ket-thuc -->\n",
        )
        .unwrap();
        fs::write(
            tmp.join("docs/tdq/.tdq-phat-hanh.json"),
            format!(r#"{{"phien_ban":"{}"}}"#, env!("CARGO_PKG_VERSION")),
        )
        .unwrap();
        fs::write(
            tmp.join("docs/tdq/.tdq-san-sang.json"),
            r#"{"dang_dung":false,"tang":{"grep":{"san_sang":true},"lsp":{"san_sang":true},"graphify":{"san_sang":true}}}"#,
        )
        .unwrap();
        fs::write(
            tmp.join("docs/tdq/state.json"),
            r#"{"active_request":"req-fast","lane":"full","phase":"implement","spec_approved":true,"plan_approved":true,"implement_mode":"subagent","muc_gat":"full"}"#,
        )
        .unwrap();
        for code in ["SETUP-RTK", "SETUP-CAVEMAN"] {
            append_turn_row(
                &tmp,
                "ss-fast-1",
                &serde_json::json!({"ts": now_iso_utc(), "kind": "remind", "code": code, "session": "ss-fast-1"}),
            );
        }
        let p = HookPayload {
            conversation_id: Some("ss-fast-1".to_string()),
            ..Default::default()
        };
        let tools_ready = on_path(&["graphify.exe", "graphify.cmd", "graphify"])
            && (!cfg!(windows) || on_path(&["python3.exe", "python3.cmd", "python3.bat"]));
        if tools_ready {
            match handle_session_start_with_flag(&p, &tmp, HostKind::Agy, false) {
                RouteOutcome::Decided(dec) => {
                    let s = dec.to_json_string();
                    assert!(s.contains("[TDQ:NEXT] req-fast"), "{}", s);
                    assert!(s.contains("[TDQ:GON]"), "{}", s);
                }
                RouteOutcome::DelegatePython => panic!("expected fast-path inject"),
            }
            for host in [HostKind::Claude, HostKind::Codex] {
                match handle_session_start_with_flag(&p, &tmp, host, false) {
                    RouteOutcome::Decided(dec) => {
                        let out = dec.to_json_for_host(host, "SessionStart");
                        let v: serde_json::Value = serde_json::from_str(&out).unwrap();
                        assert_eq!(v["hookSpecificOutput"]["hookEventName"], "SessionStart", "{out}");
                        if host == HostKind::Codex {
                            assert_eq!(v["continue"], true, "{out}");
                        }
                    }
                    RouteOutcome::DelegatePython => panic!("{host:?} must run Rust SessionStart fast-path"),
                }
            }
            // compact source always delegates to Python for [TDQ:ANCHOR]
            let mut pc = p;
            pc.extra.insert("source".to_string(), serde_json::json!("compact"));
            assert_eq!(handle_session_start_with_flag(&pc, &tmp, HostKind::Agy, false), RouteOutcome::DelegatePython);
        }
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_silent_on_idle_keeps_unapproved_quick_request_visible() {
        let tmp = std::env::temp_dir().join(format!("tdq_ss_quick_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs/tdq")).unwrap();
        fs::write(
            tmp.join("docs/tdq/state.json"),
            r#"{"active_request":"req-quick-1","lane":"quick","phase":"idle","quick_approved":false}"#,
        )
        .unwrap();
        let p = HookPayload::default();
        match handle_session_start_v2(&p, &tmp, HostKind::Agy, true) {
            RouteOutcome::Decided(dec) => {
                let s = dec.to_json_string();
                assert!(s.contains("[TDQ:NEXT] req-quick-1"), "{}", s);
                assert!(s.contains("lane quick"), "{}", s);
            }
            RouteOutcome::DelegatePython => panic!("expected inject for open quick request"),
        }
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_session_start_silent_on_idle_resets_stop_streak_when_active() {
        let tmp = std::env::temp_dir().join(format!("tdq_ss_reset_streak_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs/tdq")).unwrap();
        let streak_path = tmp.join("docs/tdq/stop_streak.json");
        let p = HookPayload::default();

        // Idle -> silent {} and does NOT touch stop_streak
        fs::write(
            tmp.join("docs/tdq/state.json"),
            r#"{"active_request":null,"phase":"idle"}"#,
        )
        .unwrap();
        fs::write(&streak_path, r#"{"sha":"abc","count":2}"#).unwrap();
        assert_eq!(
            handle_session_start_v2(&p, &tmp, HostKind::Agy, true),
            RouteOutcome::Decided(HookDecision::empty_json())
        );
        assert!(fs::read_to_string(&streak_path).unwrap().contains("\"count\":2"));

        // Active non-idle request -> resets stop_streak to 0 and injects [TDQ:NEXT]
        fs::write(
            tmp.join("docs/tdq/state.json"),
            r#"{"active_request":"req-ss-1","lane":"full","phase":"implement"}"#,
        )
        .unwrap();
        match handle_session_start_v2(&p, &tmp, HostKind::Agy, true) {
            RouteOutcome::Decided(dec) => assert!(dec.to_json_string().contains("[TDQ:NEXT] req-ss-1")),
            RouteOutcome::DelegatePython => panic!("unexpected delegation"),
        }
        assert!(fs::read_to_string(&streak_path).unwrap().contains("\"count\":0"));

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_session_start_two_hat_and_silent_on_idle_lens() {
        let tmp = std::env::temp_dir().join(format!("tdq_ss_2hat_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs/tdq")).unwrap();
        let p = HookPayload::default();

        // Phase analyze -> CONSULT hat + security:appsec-auditor lens, strictly single-line
        let st_build = crate::storage::TdqState::default();
        let (act, _, _) = phase_action_and_cmd(&st_build, "analyze");
        assert!(act.contains("Pure Visual Markdown Tables"));
        assert!(!act.contains("Widget"));

        fs::write(
            tmp.join("docs/tdq/state.json"),
            r#"{"active_request":"req-2h","lane":"full","phase":"analyze","domain_id":"security","active_persona":"appsec-auditor"}"#,
        )
        .unwrap();
        let consult_out = match handle_session_start_v2(&p, &tmp, HostKind::Agy, true) {
            RouteOutcome::Decided(dec) => dec.to_json_string(),
            RouteOutcome::DelegatePython => panic!("unexpected delegation"),
        };
        assert!(consult_out.contains("hat:CONSULT"), "{consult_out}");
        assert!(
            consult_out.contains("lens:security:appsec-auditor"),
            "{consult_out}"
        );
        assert!(consult_out.contains("channel:plain-chat"), "{consult_out}");
        assert!(!consult_out.contains("\\n"), "must stay single-line: {consult_out}");

        // Quick analyze lane -> also carries channel:plain-chat
        fs::write(
            tmp.join("docs/tdq/state.json"),
            r#"{"active_request":"req-2h","lane":"quick","phase":"analyze","domain_id":"code-build"}"#,
        )
        .unwrap();
        let quick_out = match handle_session_start_v2(&p, &tmp, HostKind::Agy, true) {
            RouteOutcome::Decided(dec) => dec.to_json_string(),
            RouteOutcome::DelegatePython => panic!("unexpected delegation"),
        };
        assert!(quick_out.contains("phase quick_analyze"), "{quick_out}");
        assert!(quick_out.contains("channel:plain-chat"), "{quick_out}");

        // Approved implement phase -> GON hat + finance-quant:quant-researcher lens
        fs::write(
            tmp.join("docs/tdq/state.json"),
            r#"{"active_request":"req-2h","lane":"full","phase":"implement","spec_approved":true,"plan_approved":true,"domain_id":"finance-quant","active_persona":"quant-researcher"}"#,
        )
        .unwrap();
        let gon_out = match handle_session_start_v2(&p, &tmp, HostKind::Agy, true) {
            RouteOutcome::Decided(dec) => dec.to_json_string(),
            RouteOutcome::DelegatePython => panic!("unexpected delegation"),
        };
        assert!(gon_out.contains("hat:GON"), "{gon_out}");
        assert!(
            gon_out.contains("lens:finance-quant:quant-researcher"),
            "{gon_out}"
        );

        // Unapproved implement gate -> CONSULT hat
        fs::write(
            tmp.join("docs/tdq/state.json"),
            r#"{"active_request":"req-2h","lane":"full","phase":"implement","spec_approved":false,"domain_id":"code-build"}"#,
        )
        .unwrap();
        let wait_out = match handle_session_start_v2(&p, &tmp, HostKind::Agy, true) {
            RouteOutcome::Decided(dec) => dec.to_json_string(),
            RouteOutcome::DelegatePython => panic!("unexpected delegation"),
        };
        assert!(wait_out.contains("hat:CONSULT"), "{wait_out}");
        assert!(wait_out.contains("lens:code-build"), "{wait_out}");

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_caveman_prompt_muted_and_rtk_prefs_mute() {
        static ENV_LOCK: std::sync::Mutex<()> = std::sync::Mutex::new(());
        let _guard = ENV_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let tmp = std::env::temp_dir().join(format!("tdq_ss_mute_prefs_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs/tdq")).unwrap();
        let cav_cfg = tmp.join("caveman.json");
        let prev_cav = env::var_os("TDQ_CAVEMAN_CONFIG");
        let prev_rtk = env::var_os("TDQ_MUTE_RTK_PROMPT");
        env::set_var("TDQ_CAVEMAN_CONFIG", &cav_cfg);
        env::remove_var("TDQ_MUTE_RTK_PROMPT");

        // Unmuted by default
        assert!(!caveman_ready_or_muted(&tmp, "s-mute"));
        assert!(!rtk_ready_or_muted(&tmp, "s-mute"));

        // caveman_config.py writes `prompt_muted: true`
        fs::write(&cav_cfg, r#"{"enabled":false,"prompt_muted":true}"#).unwrap();
        assert!(caveman_ready_or_muted(&tmp, "s-mute"));

        // legacy `mute_prompt: true` still works
        fs::write(&cav_cfg, r#"{"enabled":false,"mute_prompt":true}"#).unwrap();
        assert!(caveman_ready_or_muted(&tmp, "s-mute"));

        // ~/.gemini/config/tdq-rtk-prefs.json (`mute_prompt: true`)
        let fake_home = tmp.join("fake-home");
        fs::create_dir_all(fake_home.join(".gemini/config")).unwrap();
        assert!(!rtk_prefs_muted_at(Some(&fake_home)));
        fs::write(fake_home.join(".gemini/config/tdq-rtk-prefs.json"), r#"{"mute_prompt":true}"#).unwrap();
        assert!(rtk_prefs_muted_at(Some(&fake_home)));

        // TDQ_MUTE_RTK_PROMPT=1
        env::set_var("TDQ_MUTE_RTK_PROMPT", "1");
        assert!(rtk_ready_or_muted(&tmp, "s-mute"));

        match prev_cav { Some(v) => env::set_var("TDQ_CAVEMAN_CONFIG", v), None => env::remove_var("TDQ_CAVEMAN_CONFIG") }
        match prev_rtk { Some(v) => env::set_var("TDQ_MUTE_RTK_PROMPT", v), None => env::remove_var("TDQ_MUTE_RTK_PROMPT") }
        let _ = fs::remove_dir_all(&tmp);
    }
}
