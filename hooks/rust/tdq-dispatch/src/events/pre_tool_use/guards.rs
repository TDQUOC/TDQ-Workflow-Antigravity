//! P0/P1/v1/v2 PreToolUse tool guards (edit, command, read, search, MCP).

use crate::command_parser::{
    is_rtk_candidate_command, is_search_or_dump_command, CommandSafetyViolation, GitPolicyEvent,
    GitPolicyViolation, ParsedCommand,
};
use crate::events::post_tool_use::{extract_concept_label, lazy_resolve_pending_ui};
use crate::protocol::{GuidanceRepo, HookDecision, HookPayload, HostKind, NormalizedToolCall};
use crate::storage::{
    already_reminded, append_jsonl_record, append_read_ledger_row, append_turn_row, cong_dang_cho,
    count_code_edits_for_sha, effective_phase, is_search_window_unlocked, khoa_hien_tai,
    lsp_circuit_breaker_reason, maybe_bump_burden, now_iso_utc, queue_pending_reminder,
    read_plan_tick_state, read_read_ledger_rows, read_turn_meta, reset_burden_checkpoint,
    search_ledger_path, today_log_rel_for_state, unix_timestamp_f64, InvocationContext,
    ReadLedgerRow, TdqState,
};
use crate::RouteOutcome;
use serde_json::Value;
use std::fs;
use std::path::{Path, PathBuf};
use std::time::UNIX_EPOCH;

use super::domain_packs::*;
use super::mcp_policy::*;
use super::plan_grants::*;
use super::rtk::*;
use super::swarm_scope::*;
use super::tdq_log_enabled;
use super::v2_policy;

pub(super) fn deny_with_block(
    state_root: &Path,
    sid: &str,
    code: &str,
    detail: &str,
) -> RouteOutcome {
    let card = GuidanceRepo::format_4part_card(code, detail);
    let clean_code = code.strip_prefix("TDQ:").unwrap_or(code).to_ascii_uppercase();
    let row = serde_json::json!({
        "ts": now_iso_utc(), "kind": "block", "event": "block",
        "session": sid, "code": clean_code, "reason_key": detail, "source_event": "PreToolUse",
    });
    append_turn_row(state_root, sid, &row);
    RouteOutcome::Decided(HookDecision::deny(card))
}

pub(super) fn queue_remind_once(state_root: &Path, sid: &str, code: &str, detail: &str) {
    if already_reminded(state_root, sid, code) {
        return;
    }
    if queue_pending_reminder(state_root, sid, code, detail) {
        let row = serde_json::json!({
            "ts": now_iso_utc(), "kind": "remind", "event": "remind",
            "session": sid, "code": code.strip_prefix("TDQ:").unwrap_or(code), "source_event": "PreToolUse",
        });
        append_turn_row(state_root, sid, &row);
    }
}

pub(crate) fn read_json_object(path: &Path) -> Result<Option<Value>, ()> {
    if !path.is_file() {
        return Ok(None);
    }
    let Ok(raw) = fs::read_to_string(path) else {
        return Err(());
    };
    let Ok(val) = serde_json::from_str::<Value>(&raw) else {
        return Err(());
    };
    if val.is_object() {
        Ok(Some(val))
    } else {
        Err(())
    }
}

pub(super) fn read_p0_config_val(workspace_root: &Path) -> Option<Value> {
    let cfg_path = workspace_root.join("docs").join("tdq").join("config.json");
    if let Ok(Some(val)) = read_json_object(&cfg_path) {
        if let Some(p0) = val.get("p0") {
            return Some(p0.clone());
        }
    }
    v2_policy::read_plugin_config_json(workspace_root)
        .and_then(|val| val.get("p0").cloned())
}

pub(crate) fn read_p0_bool(workspace_root: &Path, key: &str, default_val: bool) -> bool {
    if key == "mcp_quarantine_enabled" {
        if let Ok(raw) = std::env::var("TDQ_MCP_QUARANTINE_ENABLED") {
            if let Some(flag) = parse_bool_flag(&raw) {
                return flag;
            }
        }
    }
    read_p0_config_val(workspace_root)
        .and_then(|p| p.get(key).and_then(|v| v.as_bool()))
        .unwrap_or(default_val)
}

pub(super) fn read_p0_mcp_mode(workspace_root: &Path) -> String {
    read_p0_config_val(workspace_root)
        .and_then(|p| p.get("mcp_mode").and_then(|v| v.as_str()).map(|s| s.trim().to_ascii_lowercase()))
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| "balanced".to_string())
}

fn split_p0_unlock_tokens(seg: &str) -> Option<Vec<String>> {
    let mut tokens = Vec::new();
    let mut cur = String::new();
    let mut quote: Option<char> = None;
    let mut in_tok = false;
    for ch in seg.chars() {
        match quote {
            Some(q) if ch == q => quote = None,
            Some(_) => cur.push(ch),
            None if ch == '\'' || ch == '"' => {
                quote = Some(ch);
                in_tok = true;
            }
            None if ch.is_whitespace() => {
                if in_tok {
                    tokens.push(std::mem::take(&mut cur));
                    in_tok = false;
                }
            }
            None => {
                cur.push(ch);
                in_tok = true;
            }
        }
    }
    if quote.is_some() {
        return None;
    }
    if in_tok {
        tokens.push(cur);
    }
    if tokens.is_empty() { None } else { Some(tokens) }
}

fn has_valid_p0_subcmd(script_name: &str, args: &[String]) -> bool {
    let mut pos: Option<String> = None;
    let mut skip_next = false;
    for arg in args {
        if skip_next {
            skip_next = false;
            continue;
        }
        if arg == "--cwd" || arg == "--project" {
            skip_next = true;
            continue;
        }
        if arg.starts_with('-') {
            continue;
        }
        pos = Some(arg.to_ascii_lowercase());
        break;
    }
    matches!(
        (script_name, pos.as_deref()),
        ("tdq_state.py", Some("reset-breaker")) | ("mcp_policy.py", Some("approve" | "reset"))
    )
}

fn is_p0_python_unlock_target(tokens: &[String]) -> bool {
    let base = tokens[0].rsplit(['/', '\\']).next().unwrap_or("").to_ascii_lowercase();
    let runner = base.strip_suffix(".exe").unwrap_or(&base);
    if !matches!(runner, "py" | "python" | "python3") && !runner.starts_with("python3.") {
        return false;
    }
    let mut idx = 1usize;
    while idx < tokens.len() {
        let tok = tokens[idx].as_str();
        if matches!(tok, "-3" | "-2" | "-B" | "-E" | "-I" | "-O" | "-OO" | "-S" | "-s" | "-u" | "-v" | "-q")
            || (tok.starts_with("-X") && tok.len() > 2)
        {
            idx += 1;
        } else if tok == "-X" && idx + 1 < tokens.len() {
            idx += 2;
        } else {
            break;
        }
    }
    if idx >= tokens.len() {
        return false;
    }
    let script_name = tokens[idx].rsplit(['/', '\\']).next().unwrap_or("").to_ascii_lowercase();
    if script_name != "tdq_state.py" && script_name != "mcp_policy.py" {
        return false;
    }
    has_valid_p0_subcmd(&script_name, &tokens[idx + 1..])
}

pub(super) fn is_p0_unlock_command(cmd: &str) -> bool {
    let trimmed = cmd.trim();
    if trimmed.is_empty()
        || trimmed.contains('|')
        || trimmed.contains('`')
        || trimmed.contains("$(")
        || trimmed.contains('\n')
        || trimmed.contains('\r')
        || trimmed.contains('<')
        || trimmed.contains('>')
        || trimmed.contains('#')
    {
        return false;
    }
    let mut has_unlock = false;
    for seg in trimmed
        .split("&&")
        .flat_map(|s| s.split(';'))
        .map(str::trim)
        .filter(|s| !s.is_empty())
    {
        if seg.contains('&') {
            return false;
        }
        let Some(tokens) = split_p0_unlock_tokens(seg) else {
            return false;
        };
        let head = tokens[0].rsplit(['/', '\\']).next().unwrap_or("").to_ascii_lowercase();
        if head == "cd" && (tokens.len() == 2 || (tokens.len() == 3 && tokens[1].eq_ignore_ascii_case("/d"))) {
            continue;
        }
        if !is_p0_python_unlock_target(&tokens) {
            return false;
        }
        has_unlock = true;
    }
    has_unlock
}

fn json_finite_nonneg(val: Option<&Value>) -> Option<f64> {
    let v = val?;
    if v.is_boolean() {
        return None;
    }
    v.as_f64().filter(|n| n.is_finite() && *n >= 0.0)
}

fn extract_budget_caps_from_val(cfg: &Value) -> (Option<f64>, Option<f64>) {
    let caps = if let Some(p0) = cfg.get("p0") {
        p0.get("budget_caps").and_then(|v| v.as_object())
    } else {
        cfg.get("budget_caps").and_then(|v| v.as_object())
    };
    let Some(caps_obj) = caps else {
        return (None, None);
    };
    let token_cap = json_finite_nonneg(caps_obj.get("hard_stop_tokens")).filter(|n| *n > 0.0);
    let usd_cap = json_finite_nonneg(caps_obj.get("hard_stop_usd")).filter(|n| *n > 0.0);
    (token_cap, usd_cap)
}

pub(super) fn load_budget_caps_rust(workspace_root: &Path) -> (Option<f64>, Option<f64>) {
    let cfg_path = workspace_root.join("docs").join("tdq").join("config.json");
    if let Ok(Some(cfg)) = read_json_object(&cfg_path) {
        let caps = extract_budget_caps_from_val(&cfg);
        if caps.0.is_some() || caps.1.is_some() {
            return caps;
        }
    }
    if let Some(cfg) = v2_policy::read_plugin_config_json(workspace_root) {
        return extract_budget_caps_from_val(&cfg);
    }
    (None, None)
}

fn telemetry_row_matches_slug(
    row: &serde_json::Map<String, Value>,
    active_slug: Option<&str>,
) -> bool {
    let row_slug = row
        .get("slug")
        .or_else(|| row.get("request_slug"))
        .or_else(|| row.get("request"))
        .and_then(|v| v.as_str())
        .map(str::trim)
        .filter(|s| !s.is_empty());
    match (active_slug.map(str::trim).filter(|s| !s.is_empty()), row_slug) {
        (Some(active), Some(rs)) => rs == active,
        (Some(_), None) => true,
        (None, Some(_)) => false,
        (None, None) => true,
    }
}

pub(super) fn sum_telemetry_usage_rust(telemetry_path: &Path, active_slug: Option<&str>) -> (f64, f64) {
    let Ok(raw) = fs::read_to_string(telemetry_path) else {
        return (0.0, 0.0);
    };
    let (mut total_tokens, mut total_usd) = (0.0_f64, 0.0_f64);
    for line in raw.lines().map(str::trim).filter(|l| !l.is_empty()) {
        let Ok(Value::Object(row)) = serde_json::from_str::<Value>(line) else {
            continue;
        };
        if !telemetry_row_matches_slug(&row, active_slug) {
            continue;
        }
        let row_toks = json_finite_nonneg(row.get("tokens"))
            .or_else(|| json_finite_nonneg(row.get("total_tokens")))
            .unwrap_or_else(|| {
                json_finite_nonneg(row.get("input_tokens")).unwrap_or(0.0)
                    + json_finite_nonneg(row.get("output_tokens")).unwrap_or(0.0)
            });
        let row_usd = json_finite_nonneg(row.get("cost_usd"))
            .or_else(|| json_finite_nonneg(row.get("usd")))
            .unwrap_or(0.0);
        total_tokens += row_toks;
        total_usd += row_usd;
    }
    (total_tokens, total_usd)
}

pub(super) fn is_budget_hard_stop_reached(workspace_root: &Path, active_slug: Option<&str>) -> bool {
    let (token_cap, usd_cap) = load_budget_caps_rust(workspace_root);
    if token_cap.is_none() && usd_cap.is_none() {
        return false;
    }
    let tel_path = workspace_root.join("docs").join("tdq").join(".tdq-agent-telemetry.jsonl");
    let (total_tokens, raw_usd) = sum_telemetry_usage_rust(&tel_path, active_slug);
    let total_usd = (raw_usd * 1_000_000_000.0).round() / 1_000_000_000.0;
    let mut max_ratio = 0.0_f64;
    if let Some(tc) = token_cap {
        max_ratio = max_ratio.max(total_tokens / tc);
    }
    if let Some(uc) = usd_cap {
        max_ratio = max_ratio.max(total_usd / uc);
    }
    ((max_ratio * 1_000_000_000.0).round() / 1_000_000_000.0) >= 1.0
}

/// Evaluate P0 Circuit Breaker & Budget hard_stop state from `docs/tdq/state.json` and telemetry.
pub(crate) fn check_p0_runtime_guard(workspace_root: &Path, sid: &str) -> Option<RouteOutcome> {
    let spath = workspace_root.join("docs").join("tdq").join("state.json");
    let state_val = read_json_object(&spath).ok().flatten();
    let active_slug = state_val
        .as_ref()
        .and_then(|v| v.get("active_request"))
        .and_then(|v| v.as_str());
    let p0_rt = state_val
        .as_ref()
        .and_then(|v| v.get("p0_runtime"))
        .and_then(|v| v.as_object());
    let breaker_open = p0_rt
        .and_then(|rt| rt.get("breaker"))
        .and_then(|b| b.get("open"))
        .and_then(|v| v.as_bool())
        .unwrap_or(false);
    if read_p0_bool(workspace_root, "breaker_enabled", true) && breaker_open {
        return Some(deny_with_block(
            workspace_root,
            sid,
            "READONLY",
            "P0 circuit breaker is OPEN after consecutive failures. Run: py -3 scripts/tdq_state.py reset-breaker",
        ));
    }
    let hard_stopped = p0_rt
        .and_then(|rt| rt.get("budget"))
        .and_then(|b| b.get("hard_stopped"))
        .and_then(|v| v.as_bool())
        .unwrap_or(false);
    if hard_stopped || is_budget_hard_stop_reached(workspace_root, active_slug) {
        return Some(deny_with_block(
            workspace_root,
            sid,
            "READONLY",
            "P0 budget hard_stop reached. Raise cap in docs/tdq/config.json or run: py -3 scripts/tdq_state.py reset-breaker",
        ));
    }
    None
}


pub(super) fn collect_required_git_grants(violations: &[GitPolicyViolation]) -> Vec<&'static str> {
    let mut keys = Vec::new();
    for v in violations {
        if let Some(k) = v.required_grant() {
            if !keys.contains(&k) {
                keys.push(k);
            }
        }
    }
    keys
}

pub(super) fn verify_turn_git_grants(workspace_root: &Path, sid: &str, needed: &[&str]) -> Option<RouteOutcome> {
    let Some(meta) = read_turn_meta(workspace_root, sid) else {
        return Some(deny_with_block(
            workspace_root,
            sid,
            "GIT",
            &format!("git `{}` requires explicit user approval in this turn before running.", needed[0]),
        ));
    };
    if meta.turn_closed {
        return Some(deny_with_block(
            workspace_root,
            sid,
            "GIT",
            &format!("Turn is closed; ask the user again in a new turn to approve git `{}`.", needed[0]),
        ));
    }
    if let Some(missing) = needed.iter().find(|k| !meta.git_grants.iter().any(|g| g == *k)) {
        return Some(deny_with_block(
            workspace_root,
            sid,
            "GIT",
            &format!("git `{}` requires explicit user approval in this turn before running.", missing),
        ));
    }
    if tdq_log_enabled() {
        eprintln!("[{}] tdq-dispatch: git_grant allowed sid={} grants={:?}", now_iso_utc(), sid, needed);
    }
    append_turn_row(
        workspace_root,
        sid,
        &serde_json::json!({ "ts": now_iso_utc(), "kind": "observe", "event": "git_grant_used", "session": sid, "grants": needed }),
    );
    None
}

pub(super) fn check_git_command_gate_with_violations(
    workspace_root: &Path,
    sid: &str,
    role_opt: Option<&str>,
    violations: &[GitPolicyViolation],
) -> Option<RouteOutcome> {
    if violations.is_empty() {
        return None;
    }
    if violations.contains(&GitPolicyViolation::ForcePushForbidden) {
        return Some(deny_with_block(
            workspace_root,
            sid,
            "GIT",
            "Force-push (--force/-f/--force-with-lease/+refspec) is strictly forbidden.",
        ));
    }
    if violations.contains(&GitPolicyViolation::CoAuthoredTrailer) {
        return Some(deny_with_block(
            workspace_root,
            sid,
            "GIT",
            "AI co-author trailers are banned in commits.",
        ));
    }
    let needed = collect_required_git_grants(violations);
    if needed.is_empty() {
        return None;
    }
    if role_opt.is_some() {
        return Some(deny_with_block(
            workspace_root,
            sid,
            "GIT",
            "Subagents cannot execute protected git commands even with user turn grant.",
        ));
    }
    verify_turn_git_grants(workspace_root, sid, &needed)
}

#[cfg(test)]
#[allow(dead_code)]
fn check_git_command_gate(
    workspace_root: &Path,
    sid: &str,
    role_opt: Option<&str>,
    cmd: &str,
) -> Option<RouteOutcome> {
    let parsed = ParsedCommand::parse(cmd);
    let violations = parsed.collect_git_policy_violations();
    check_git_command_gate_with_violations(workspace_root, sid, role_opt, &violations)
}

fn check_active_tick_streak(state_root: &Path, sid: &str, sha: &str) -> Result<Option<String>, RouteOutcome> {
    let streak = count_code_edits_for_sha(state_root, sid, sha);
    if streak >= 8 {
        return Err(deny_with_block(
            state_root,
            sid,
            "TICK",
            &format!("{} consecutive edits without plan update.", streak),
        ));
    }
    if (4..8).contains(&streak) {
        queue_remind_once(
            state_root,
            sid,
            "TICK",
            &format!("{}/8 source edits without plan tick.", streak),
        );
    }
    Ok(Some(sha.to_string()))
}

fn is_external_worktree(workspace_root: &Path, state_root: &Path) -> bool {
    match (canonical_or_ancestor(workspace_root), canonical_or_ancestor(state_root)) {
        (Some(ws), Some(st)) => {
            if cfg!(windows) { !ws.eq_ignore_ascii_case(&st) } else { ws != st }
        }
        _ => workspace_root != state_root,
    }
}

fn read_active_plan_text(state_root: &Path, state: &TdqState) -> Option<String> {
    let rel = match state.plan_file.as_deref() {
        Some(p) if !p.trim().is_empty() => p.trim().to_string(),
        _ => format!("docs/tdq/plan/{}.md", state.active_request.as_deref()?.trim()),
    };
    let p = Path::new(&rel);
    let cand = if p.is_absolute() { p.to_path_buf() } else { state_root.join(p) };
    let rc = fs::canonicalize(state_root).ok()?;
    let rp = fs::canonicalize(&cand).ok()?;
    if rp == rc || !rp.starts_with(&rc) || !rp.is_file() {
        return None;
    }
    fs::read_to_string(&rp).ok()
}

fn parse_task_id_from_checkbox_line(line: &str) -> Option<(char, String)> {
    let mark = crate::storage::parse_task_checkbox(line)?;
    let start = line.find("**")?;
    let after = &line[start + 2..];
    let end = after.find("**")?;
    Some((mark, after[..end].to_string()))
}

fn collect_active_task_marks(plan_text: &str) -> std::collections::HashMap<String, char> {
    let mut marks = std::collections::HashMap::new();
    let (mut fence, mut skip_section) = (None::<&'static str>, false);
    for line in plan_text.lines() {
        let t = line.trim_start();
        let tok = if t.starts_with("```") { Some("```") } else if t.starts_with("~~~") { Some("~~~") } else { None };
        match (tok, fence) {
            (Some(m), None) => { fence = Some(m); continue; }
            (Some(m), Some(cur)) if m == cur => { fence = None; continue; }
            (_, Some(_)) => continue,
            (None, None) => {}
        }
        if t.starts_with("## ") {
            let low = t[3..].trim_start().to_lowercase();
            skip_section = crate::storage::is_qc_round_heading(t)
                || low.starts_with("definition of done")
                || low.starts_with("dod");
            continue;
        }
        if !skip_section {
            if let Some((mark, id)) = parse_task_id_from_checkbox_line(line) {
                if matches!(mark, '~' | '>') {
                    marks.insert(id, mark);
                }
            }
        }
    }
    marks
}

/// Extract `(task_id, files)` pairs from `Chạm:`/`Sinh ra:` for each active `[~]` task.
pub(super) fn per_worker_allowed_files(plan_text: &str) -> Vec<(String, Vec<String>)> {
    let marks = collect_active_task_marks(plan_text);
    crate::storage::iter_plan_tasks_and_dod(plan_text)
        .0
        .into_iter()
        .filter(|t| marks.get(&t.id).copied() == Some('~'))
        .map(|t| (t.id, t.files))
        .collect()
}

fn per_active_task_allowed_files(plan_text: &str) -> Vec<(String, Vec<String>)> {
    let marks = collect_active_task_marks(plan_text);
    crate::storage::iter_plan_tasks_and_dod(plan_text)
        .0
        .into_iter()
        .filter(|t| matches!(marks.get(&t.id).copied(), Some('~' | '>')))
        .map(|t| (t.id, t.files))
        .collect()
}

fn scope_patterns_overlap(p1: &str, p2: &str) -> bool {
    let exp1 = crate::storage::expand_brace_globs(p1, 256);
    let exp2 = crate::storage::expand_brace_globs(p2, 256);
    for e1 in &exp1 {
        let c1 = crate::storage::normalize_scope_path(e1, false);
        for e2 in &exp2 {
            let c2 = crate::storage::normalize_scope_path(e2, false);
            if (!c1.is_empty() && crate::storage::scope_pattern_matches(e2, &c1))
                || (!c2.is_empty() && crate::storage::scope_pattern_matches(e1, &c2))
            {
                return true;
            }
        }
    }
    false
}

/// Return true when every `[~]` worker declares non-empty, pairwise-disjoint `Chạm:`/`Sinh ra:` scopes.
pub(super) fn are_worker_scopes_disjoint(workers: &[(String, Vec<String>)]) -> bool {
    if workers.len() <= 1 {
        return true;
    }
    if workers.iter().any(|(_, files)| files.is_empty()) {
        return false;
    }
    for i in 0..workers.len() {
        for j in (i + 1)..workers.len() {
            if workers[i].1.iter().any(|a| workers[j].1.iter().any(|b| scope_patterns_overlap(a, b))) {
                return false;
            }
        }
    }
    true
}

fn has_disjoint_doing_scopes(state_root: &Path, state: &TdqState) -> bool {
    let Some(plan_text) = read_active_plan_text(state_root, state) else {
        return false;
    };
    let doing = per_worker_allowed_files(&plan_text);
    !doing.is_empty() && are_worker_scopes_disjoint(&doing)
}

fn read_linked_git_branch(workspace_root: &Path) -> Option<String> {
    let raw = fs::read_to_string(workspace_root.join(".git")).ok()?;
    let gd_raw = raw.lines().find_map(|ln| ln.trim().strip_prefix("gitdir:"))?.trim();
    if gd_raw.is_empty() {
        return None;
    }
    let gd = Path::new(gd_raw);
    let abs_gd = if gd.is_absolute() { gd.to_path_buf() } else { workspace_root.join(gd) };
    let head = fs::read_to_string(abs_gd.join("HEAD")).ok()?;
    head.trim().strip_prefix("ref: refs/heads/").map(|s| s.trim().to_string())
}

fn match_plan_task_id(candidate: &str, plan_tasks: &[crate::storage::ParsedPlanTask]) -> Option<String> {
    let trim = candidate.trim();
    if let Some(t) = plan_tasks.iter().find(|t| t.id.eq_ignore_ascii_case(trim)) {
        return Some(t.id.clone());
    }
    let extracted = extract_task_id_from_text(trim);
    if !extracted.is_empty() {
        if let Some(t) = plan_tasks.iter().find(|t| t.id.eq_ignore_ascii_case(&extracted)) {
            return Some(t.id.clone());
        }
    }
    None
}

fn resolve_worker_task_id(
    workspace_root: &Path,
    state_root: &Path,
    sid: &str,
    plan_tasks: &[crate::storage::ParsedPlanTask],
    strict_sdd2: bool,
) -> Option<String> {
    if let Some(rec) = crate::storage::read_sessions_role(state_root, sid) {
        if !rec.task.trim().is_empty() {
            return Some(rec.task.trim().to_string());
        }
    }
    if let Some(ws_canon) = canonical_or_ancestor(workspace_root) {
        for row in crate::cli::worktree_registry::read_fail_open(state_root).dong {
            if row.trang_thai == crate::cli::worktree_registry::TRANG_THAI_MO {
                if let Some(p) = row.duong_dan.as_deref() {
                    if canonical_or_ancestor(Path::new(p)).as_deref() == Some(ws_canon.as_str())
                        && !row.ma_task.trim().is_empty()
                    {
                        return Some(row.ma_task.trim().to_string());
                    }
                }
            }
        }
    }
    if strict_sdd2 {
        return None;
    }
    if let Some(br) = read_linked_git_branch(workspace_root) {
        let tail = br.rsplit('/').next().unwrap_or(&br);
        if let Some(id) = match_plan_task_id(tail, plan_tasks).or_else(|| match_plan_task_id(&br, plan_tasks)) {
            return Some(id);
        }
    }
    if let Some(name) = workspace_root.file_name().and_then(|n| n.to_str()) {
        if let Some(id) = match_plan_task_id(name, plan_tasks) {
            return Some(id);
        }
    }
    None
}

pub(super) fn check_tick_gates(
    workspace_root: &Path,
    state_root: &Path,
    sid: &str,
    state: &TdqState,
    rel_target: &str,
    in_docs: bool,
) -> Result<Option<String>, RouteOutcome> {
    let low = rel_target.to_ascii_lowercase();
    let in_tests = low == "tests" || low.starts_with("tests/");
    let in_wt = low.contains(".tdq-worktrees/");
    if in_docs || in_tests || in_wt || !matches!(effective_phase(state), "implement" | "qc") {
        return Ok(None);
    }
    let tick = read_plan_tick_state(state_root, state);
    if tick.exists && tick.total > 0 && !tick.has_doing() && !tick.all_done() {
        return Err(deny_with_block(
            state_root,
            sid,
            "TICK",
            "No active [~] task in plan before editing code.",
        ));
    }
    let ext_wt = is_external_worktree(workspace_root, state_root);
    if tick.exists && tick.doing_count > 1 {
        if ext_wt && has_disjoint_doing_scopes(state_root, state) {
            return Ok(None);
        }
        return Err(deny_with_block(
            state_root,
            sid,
            "TICK",
            "Multiple [~] tasks open; close old task before editing.",
        ));
    }
    if tick.exists && tick.doing_count == 1 {
        return if ext_wt { Ok(None) } else { check_active_tick_streak(state_root, sid, &tick.sha) };
    }
    Ok(None)
}

pub(super) fn record_edit_observations(
    workspace_root: &Path,
    sid: &str,
    state: &TdqState,
    rel_target: &str,
    in_docs: bool,
    code_edit_sha: Option<String>,
) {
    append_turn_row(
        workspace_root,
        sid,
        &serde_json::json!({
            "ts": now_iso_utc(), "kind": "observe", "event": "edit", "session": sid, "path": rel_target,
        }),
    );
    let today_log = today_log_rel_for_state(Some(state));
    if rel_target == today_log {
        append_turn_row(
            workspace_root,
            sid,
            &serde_json::json!({
                "ts": now_iso_utc(), "kind": "observe", "event": "log_written", "session": sid, "path": rel_target,
            }),
        );
    } else if !in_docs && !workspace_root.join(&today_log).is_file() {
        queue_remind_once(
            workspace_root,
            sid,
            "LOG",
            &format!("Changed {} without {}", rel_target, today_log),
        );
    }
    if let Some(sha) = code_edit_sha {
        append_turn_row(
            workspace_root,
            sid,
            &serde_json::json!({
                "ts": now_iso_utc(), "kind": "observe", "event": "code_edit", "session": sid, "path": rel_target, "plan_sha": sha,
            }),
        );
    }
}


pub(super) fn handle_search_tool_fast(
    workspace_root: &Path,
    sid: &str,
    norm: &NormalizedToolCall,
    ctx: &InvocationContext,
) -> RouteOutcome {
    maybe_bump_burden(workspace_root, sid, 2);
    if let Some(target) = norm.target_path() {
        let low = target.replace('\\', "/").to_ascii_lowercase();
        if low == "docs" || low.starts_with("docs/") || low.contains("/docs/") {
            return RouteOutcome::Decided(HookDecision::allow());
        }
    }
    let khoa = khoa_hien_tai(ctx.state(), sid);
    if is_search_window_unlocked(workspace_root, &khoa, sid) {
        let _ = append_jsonl_record(
            &search_ledger_path(workspace_root),
            &serde_json::json!({
                "ts": unix_timestamp_f64(), "khoa": khoa, "loai": "tim", "cho_phep": true, "tinh_cua_so": true, "doan_mo": false,
            }),
        );
        return RouteOutcome::Decided(HookDecision::allow());
    }
    RouteOutcome::DelegatePython
}

fn extract_read_range(args: &serde_json::Map<String, Value>) -> (i64, i64) {
    let dau = args.get("offset").or_else(|| args.get("StartLine")).and_then(|v| v.as_i64()).unwrap_or(0);
    let mut limit = args.get("limit").and_then(|v| v.as_i64()).unwrap_or(0);
    if limit == 0 && dau > 0 {
        if let Some(el) = args.get("EndLine").and_then(|v| v.as_i64()) {
            if el >= dau {
                limit = (el - dau) + 1;
            }
        }
    }
    if dau == 0 && limit == 0 {
        (0, 0)
    } else {
        (dau, if limit > 0 { dau + limit } else { 0 })
    }
}

fn read_overlap_ratio(dau: i64, cuoi: i64, r_dau: i64, r_cuoi: i64) -> f64 {
    let len = cuoi - dau;
    if len <= 0 {
        return 0.0;
    }
    let inter = (cuoi.min(r_cuoi) - dau.max(r_dau)).max(0);
    inter as f64 / len as f64
}

pub(super) fn evaluate_start_lsp_gate(workspace_root: &Path, sid: &str, norm: &NormalizedToolCall) -> RouteOutcome {
    let lang = norm.args.get("language_id").and_then(|v| v.as_str()).unwrap_or("").trim();
    let goc = norm.args.get("root_dir").and_then(|v| v.as_str()).unwrap_or("").trim();
    if lang.is_empty() {
        let root = if goc.is_empty() { workspace_root.to_path_buf() } else { PathBuf::from(goc) };
        if let Some(det) = detect_unique_language_o1(&root) {
            let mut patch = serde_json::json!({ "language_id": det });
            if goc.is_empty() {
                patch["root_dir"] = Value::String(workspace_root.to_string_lossy().into_owned());
            }
            return RouteOutcome::Decided(HookDecision::allow().with_overwrite(norm.wrap_overwrite(patch)));
        }
        return deny_with_block(workspace_root, sid, "LSP", "start_lsp requires explicit language_id (e.g. python, rust, typescript).");
    }
    let mod_path = workspace_root.join("docs").join("tdq").join(".tdq-lsp-module.json");
    let Ok(Some(table)) = read_json_object(&mod_path) else {
        return RouteOutcome::Decided(HookDecision::allow());
    };
    if goc.is_empty() {
        return RouteOutcome::Decided(HookDecision::allow());
    }
    let is_inside = resolve_rel_in_project(goc, workspace_root).is_some()
        || canonical_or_ancestor(Path::new(goc)) == canonical_or_ancestor(workspace_root);
    if !is_inside {
        return RouteOutcome::Decided(HookDecision::allow());
    }
    let Some(mods) = table.get("module").and_then(|v| v.as_object()) else {
        return RouteOutcome::Decided(HookDecision::allow());
    };
    if mods.is_empty() {
        return RouteOutcome::Decided(HookDecision::allow());
    }
    let goc_canon = canonical_or_ancestor(Path::new(goc)).unwrap_or_else(|| goc.replace('\\', "/"));
    let same_family = |a: &str, b: &str| -> bool {
        a == b || (matches!(a, "typescript" | "javascript") && matches!(b, "typescript" | "javascript"))
    };
    let matched = mods.values().any(|entry| {
        let m_goc = entry.get("goc").and_then(|v| v.as_str()).unwrap_or(".");
        let m_lang = entry.get("lang").and_then(|v| v.as_str()).unwrap_or("");
        let abs_m = workspace_root.join(m_goc);
        let m_canon = canonical_or_ancestor(&abs_m).unwrap_or_else(|| m_goc.replace('\\', "/"));
        let path_eq = if cfg!(windows) { m_canon.eq_ignore_ascii_case(&goc_canon) } else { m_canon == goc_canon };
        path_eq && same_family(m_lang, lang)
    });
    if matched {
        RouteOutcome::Decided(HookDecision::allow())
    } else {
        deny_with_block(workspace_root, sid, "LSP", &format!("No LSP module of this project matches ({}, {}); check docs/tdq/.tdq-lsp-module.json or run tdq_lsp.py kich-ban.", goc, lang))
    }
}

pub(super) fn evaluate_blast_radius_gate(
    workspace_root: &Path,
    sid: &str,
    norm: &NormalizedToolCall,
    ctx: &InvocationContext,
) -> Option<String> {
    let files = norm.args.get("changed_files").and_then(|v| v.as_array());
    let Some(arr) = files.filter(|a| !a.is_empty()) else {
        return Some("blast_radius requires a non-empty list of changed_files (1-3 files).".to_string());
    };
    if arr.len() > 3 {
        return Some(format!("blast_radius requested on {} files > 3. Narrow to <=3 files or use find_references.", arr.len()));
    }
    let scope = norm.args.get("scope").and_then(|v| v.as_str()).unwrap_or("exported");
    if scope != "exported" {
        return Some(format!("blast_radius with scope='{}' is denied (only scope='exported' is permitted).", scope));
    }
    if norm.args.get("include_transitive").and_then(|v| v.as_bool()) == Some(true) {
        return Some("blast_radius with include_transitive=true is denied; use graphify affected.".to_string());
    }
    let khoa = khoa_hien_tai(ctx.state(), sid);
    if let Some(reason) = lsp_circuit_breaker_reason(workspace_root, &khoa, sid) {
        return Some(format!("Circuit breaker is OPEN for blast_radius ({}); use find_references or graphify.", reason));
    }
    None
}

fn handle_edit_tool_role(
    workspace_root: &Path,
    state_root: &Path,
    raw_target: &str,
    sid: &str,
    role: &str,
) -> Option<RouteOutcome> {
    let qc_ok = role.to_ascii_lowercase().contains("qc-tester")
        && is_qc_report_target_in_ws(raw_target, workspace_root, state_root);
    let scoped_ok =
        !qc_ok && is_investigation_artifact_target_in_ws(raw_target, workspace_root, state_root, role);
    if qc_ok || scoped_ok {
        let obs_rel = resolve_rel_in_project_or_state(raw_target, workspace_root, state_root)
            .unwrap_or_else(|| raw_target.replace('\\', "/"));
        append_turn_row(
            state_root,
            sid,
            &serde_json::json!({
                "ts": now_iso_utc(), "kind": "observe", "event": "edit", "session": sid, "path": obs_rel,
            }),
        );
        if scoped_ok {
            reset_burden_checkpoint(state_root, sid);
        }
        return Some(RouteOutcome::Decided(HookDecision::allow()));
    }
    if is_readonly_role(role) {
        return Some(deny_with_block(
            state_root,
            sid,
            "READONLY",
            &format!(
                "Read-only role `{}` cannot edit (artifacts/<slug>/ for explorer|debugger; docs/tdq/qc/*.md for qc-tester).",
                role
            ),
        ));
    }
    None
}

fn observe_untracked_edit_and_allow(state_root: &Path, sid: &str, rel_target: &str) -> RouteOutcome {
    append_turn_row(
        state_root,
        sid,
        &serde_json::json!({
            "ts": now_iso_utc(), "kind": "observe", "event": "edit", "session": sid, "path": rel_target,
        }),
    );
    RouteOutcome::Decided(HookDecision::allow())
}

fn maybe_plan_tick_progress_decision(
    workspace_root: &Path,
    state_root: &Path,
    state: &TdqState,
    norm: &NormalizedToolCall,
    rel_target: &str,
) -> HookDecision {
    if !matches!(effective_phase(state), "implement" | "qc")
        || !same_state_doc_target(state_root, rel_target, state.plan_file.as_deref())
    {
        return HookDecision::allow();
    }
    let plan_path = resolve_disk_plan_path(workspace_root, state_root, rel_target);
    let Ok(disk_text) = fs::read_to_string(&plan_path) else {
        return HookDecision::allow();
    };
    let Some(Some(proposed)) = simulate_proposed_doc_text(norm, &plan_path) else {
        return HookDecision::allow();
    };
    let lang = state.doc_lang.as_deref().unwrap_or("vi");
    match crate::storage::format_plan_tick_progress_note(&disk_text, &proposed, lang) {
        Some(note) => HookDecision::allow_inject(note),
        None => HookDecision::allow(),
    }
}

#[allow(clippy::too_many_arguments)]
fn handle_edit_tool_state_gates(
    payload: &HookPayload,
    workspace_root: &Path,
    state_root: &Path,
    norm: &NormalizedToolCall,
    sid: &str,
    role_opt: Option<&str>,
    host: HostKind,
    ctx: &InvocationContext,
    rel_target: &str,
) -> RouteOutcome {
    let low_rel = rel_target.to_ascii_lowercase();
    let in_docs = low_rel == "docs" || low_rel.starts_with("docs/");
    let Some(state) = ctx.state() else {
        return observe_untracked_edit_and_allow(state_root, sid, rel_target);
    };
    if state.active_request.as_deref().unwrap_or("").trim().is_empty() {
        return RouteOutcome::Decided(HookDecision::allow());
    }
    if !in_docs && role_opt.is_none() {
        let _ = lazy_resolve_pending_ui(payload, state_root, host, sid);
        if let Some(deny) = check_p1_zero_downgrade_guard(state_root, sid, state) {
            return deny;
        }
    }
    if role_opt.is_some() || (!in_docs && state.implement_mode.as_deref() == Some("subagent")) {
        return RouteOutcome::DelegatePython;
    }
    if !in_docs {
        if let Some(gate) = cong_dang_cho(state) {
            return deny_with_block(state_root, sid, "APPROVE", &format!("{} approval pending before editing source.", gate));
        }
    }
    match check_tick_gates(workspace_root, state_root, sid, state, rel_target, in_docs) {
        Err(deny_outcome) => deny_outcome,
        Ok(code_sha) => {
            record_edit_observations(state_root, sid, state, rel_target, in_docs, code_sha);
            let phase = effective_phase(state);
            if matches!(phase, "implement" | "qc") {
                crate::storage::reset_stop_streak(state_root);
            }
            RouteOutcome::Decided(maybe_plan_tick_progress_decision(workspace_root, state_root, state, norm, rel_target))
        }
    }
}

#[allow(clippy::too_many_arguments)]
pub(super) fn handle_edit_tool_with_state(
    payload: &HookPayload,
    workspace_root: &Path,
    state_root: &Path,
    norm: &NormalizedToolCall,
    sid: &str,
    role_opt: Option<&str>,
    host: HostKind,
    ctx: &InvocationContext,
) -> RouteOutcome {
    let Some(raw_target) = norm.target_path() else {
        return RouteOutcome::Decided(HookDecision::allow());
    };
    if let Some(outcome) = role_opt.and_then(|role| handle_edit_tool_role(workspace_root, state_root, raw_target, sid, role)) {
        return outcome;
    }
    if is_state_target_in_ws_or_state(raw_target, workspace_root, state_root) {
        return deny_with_block(
            state_root,
            sid,
            "STATE",
            "Direct edit of TDQ state is prohibited; use tdq_state.py.",
        );
    }
    if is_agy_brain_artifact_target_in_ws(raw_target, role_opt, Some(workspace_root)) {
        return RouteOutcome::Decided(HookDecision::allow());
    }
    let Some(rel_target) = resolve_rel_in_project_or_state(raw_target, workspace_root, state_root) else {
        return RouteOutcome::DelegatePython;
    };
    let in_docs = rel_target.eq_ignore_ascii_case("docs") || rel_target.to_ascii_lowercase().starts_with("docs/");
    if !in_docs {
        if let Some(deny) = check_p0_runtime_guard(state_root, sid) {
            return deny;
        }
    }
    handle_edit_tool_state_gates(payload, workspace_root, state_root, norm, sid, role_opt, host, ctx, &rel_target)
}

#[allow(dead_code)]
pub(super) fn handle_edit_tool(
    payload: &HookPayload,
    workspace_root: &Path,
    norm: &NormalizedToolCall,
    sid: &str,
    role_opt: Option<&str>,
    host: HostKind,
    ctx: &InvocationContext,
) -> RouteOutcome {
    handle_edit_tool_with_state(payload, workspace_root, ctx.workspace_root(), norm, sid, role_opt, host, ctx)
}

pub(super) fn record_shell_burden(state_root: &Path, sid: &str, cmd: &str, parsed: &ParsedCommand) {
    if cmd.contains("tdq_team")
        && cmd.contains("evidence")
        && (cmd.contains(" add") || cmd.contains(" merge"))
    {
        reset_burden_checkpoint(state_root, sid);
    } else if parsed.is_graphify_shell_query().is_some() {
        maybe_bump_burden(state_root, sid, 2);
    } else if !parsed.is_shell_mutator() {
        maybe_bump_burden(state_root, sid, 1);
    }
}

fn check_command_safety_and_git(
    state_root: &Path,
    sid: &str,
    parsed: &ParsedCommand,
    git_violations: &[GitPolicyViolation],
    role_opt: Option<&str>,
) -> Option<RouteOutcome> {
    if let Some(outcome) = check_git_command_gate_with_violations(state_root, sid, role_opt, git_violations) {
        return Some(outcome);
    }
    if let Some(violation) = parsed.inspect_command_safety(git_violations) {
        let outcome = match violation {
            CommandSafetyViolation::RemoteScriptExecution => Some(deny_with_block(
                state_root, sid, "VUNG", "Piping remote downloads to shell is forbidden.",
            )),
            CommandSafetyViolation::ExecutionPolicyBypass => Some(deny_with_block(
                state_root, sid, "VUNG", "PowerShell ExecutionPolicy bypass is blocked.",
            )),
            CommandSafetyViolation::GitPushForbidden
            | CommandSafetyViolation::GitDestructiveReset
            | CommandSafetyViolation::CoAuthoredTrailer => None,
        };
        if let Some(deny) = outcome {
            return Some(deny);
        }
    }
    parsed.has_banned_ai_branch().map(|bad_branch| {
        deny_with_block(state_root, sid, "GIT", &format!("AI-prefixed branch `{}` is banned.", bad_branch))
    })
}

fn check_command_phase_gates(
    workspace_root: &Path,
    state_root: &Path,
    sid: &str,
    parsed: &ParsedCommand,
    role_opt: Option<&str>,
    ctx: &InvocationContext,
) -> Option<RouteOutcome> {
    let state = ctx.state()?;
    if state.active_request.as_deref().unwrap_or("").trim().is_empty() {
        return None;
    }
    if role_opt.is_some()
        && !matches!(effective_phase(state), "implement" | "qc")
        && parsed.mutates_outside_docs()
    {
        return Some(deny_with_block(
            state_root, sid, "TEAM", "A sub-agent may not mutate the project through Bash/PowerShell before implement.",
        ));
    }
    let step3b_exempt = parsed.is_pure_intake_branch_create()
        && matches!(effective_phase(state), "analyze" | "idle");
    if role_opt.is_none() && !step3b_exempt && parsed.mutates_outside_docs_any_in_ws(workspace_root) {
        if let Some(gate) = cong_dang_cho(state) {
            return Some(deny_with_block(
                state_root, sid, "APPROVE", &format!("{} has no recorded approval for shell write.", gate),
            ));
        }
    }
    None
}

fn check_command_readonly_or_state(
    workspace_root: &Path,
    state_root: &Path,
    sid: &str,
    parsed: &ParsedCommand,
    raw_cmd: &str,
    role_opt: Option<&str>,
) -> Option<RouteOutcome> {
    if let Some(role) = role_opt.filter(|r| is_readonly_role(r)) {
        if parsed.is_shell_mutator()
            && !is_explorer_allowed_shell_redir(parsed, workspace_root, state_root, role)
        {
            return Some(deny_with_block(
                state_root, sid, "READONLY", &format!("Read-only subagent `{}` cannot mutate via shell.", role),
            ));
        }
    }
    if parsed.mutates_tdq_state() || super::v2_policy::mutates_protected_tdq_via_shell(raw_cmd) {
        return Some(deny_with_block(
            state_root, sid, "STATE", "Do not mutate TDQ state via shell; use tdq_state.py.",
        ));
    }
    None
}

fn extract_command_text(payload: &HookPayload, norm: &NormalizedToolCall) -> Option<String> {
    if let Some(cmd) = payload.get_command() {
        return Some(cmd);
    }
    let arr = norm.args.get("command").and_then(Value::as_array)?;
    let parts: Vec<&str> = arr.iter().filter_map(Value::as_str).collect();
    if parts.is_empty() {
        return None;
    }
    if parts.len() >= 3 && matches!(parts[1], "-c" | "-lc" | "/c" | "-Command") {
        return Some(parts[2..].join(" "));
    }
    Some(parts.join(" "))
}

pub(super) fn handle_command_tool_with_state(
    payload: &HookPayload,
    workspace_root: &Path,
    state_root: &Path,
    sid: &str,
    role_opt: Option<&str>,
    host: HostKind,
    ctx: &InvocationContext,
) -> RouteOutcome {
    let Some(cmd) = extract_command_text(payload, &payload.normalize_tool_call()) else {
        return RouteOutcome::Decided(HookDecision::allow());
    };
    let parsed = ParsedCommand::parse(&cmd);
    if role_opt.is_none() && host == HostKind::Agy {
        let _ = lazy_resolve_pending_ui(payload, state_root, host, sid);
    }
    if let Some(deny) = check_command_readonly_or_state(workspace_root, state_root, sid, &parsed, &cmd, role_opt) {
        return deny;
    }
    let git_violations = parsed.collect_git_policy_violations();
    if let Some(outcome) = check_command_safety_and_git(state_root, sid, &parsed, &git_violations, role_opt) {
        return outcome;
    }
    if !is_p0_unlock_command(&cmd) {
        if let Some(deny) = check_p0_runtime_guard(state_root, sid) {
            return deny;
        }
    }
    if let Some(outcome) = check_command_phase_gates(workspace_root, state_root, sid, &parsed, role_opt, ctx) {
        return outcome;
    }
    record_shell_burden(state_root, sid, &cmd, &parsed);
    if is_search_or_dump_command(&parsed.cleaned) {
        return RouteOutcome::DelegatePython;
    }
    if is_rtk_candidate_command(&parsed.cleaned) {
        if let Some(rewritten) = try_rtk_rewrite_with_state(&cmd, role_opt, &parsed, workspace_root, state_root) {
            return RouteOutcome::Decided(HookDecision::allow().with_overwrite(serde_json::json!({ "CommandLine": rewritten })));
        }
    }
    RouteOutcome::Decided(HookDecision::allow())
}

#[allow(dead_code)]
pub(super) fn handle_command_tool(
    payload: &HookPayload,
    workspace_root: &Path,
    sid: &str,
    role_opt: Option<&str>,
    host: HostKind,
    ctx: &InvocationContext,
) -> RouteOutcome {
    handle_command_tool_with_state(payload, workspace_root, ctx.workspace_root(), sid, role_opt, host, ctx)
}

pub(super) fn handle_read_tool(norm: &NormalizedToolCall, workspace_root: &Path, sid: &str) -> RouteOutcome {
    maybe_bump_burden(workspace_root, sid, 3);
    let Some(raw_target) = norm.target_path() else {
        return RouteOutcome::Decided(HookDecision::allow());
    };
    let p = Path::new(raw_target);
    let full = if p.is_absolute() { p.to_path_buf() } else { workspace_root.join(p) };
    let Ok(meta) = fs::metadata(&full) else {
        return RouteOutcome::Decided(HookDecision::allow());
    };
    let size = meta.len();
    let mtime = meta.modified().ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map(|d| d.as_secs() as i64).unwrap_or(0);
    let duong = raw_target.replace('\\', "/");
    let (dau, cuoi) = extract_read_range(&norm.args);
    let rows = read_read_ledger_rows(workspace_root, sid);
    let fname = p.file_name().and_then(|n| n.to_str()).unwrap_or(&duong);
    let already_whole = rows.iter().any(|r| r.path == duong && r.dau == 0 && r.cuoi == 0 && r.da_nhac);
    let mut remind_msg: Option<String> = None;
    if dau == 0 && cuoi == 0 {
        let prev_whole = rows.iter().rev().find(|r| r.path == duong && r.dau == 0 && r.cuoi == 0);
        if prev_whole.is_some_and(|r| size >= 2048 && r.byte == size && r.mtime == mtime) && !already_whole {
            remind_msg = Some(format!("{} ({} KB) already in context unchanged; use offset/limit or avoid re-read.", fname, size / 1024));
        } else if !already_whole && size > 32768 {
            let ext_ok = Path::new(&duong).extension().and_then(|e| e.to_str()).is_some_and(|e| matches!(e.to_ascii_lowercase().as_str(), "json" | "jsonl" | "csv" | "log" | "yaml" | "yml"));
            if ext_ok {
                remind_msg = Some(format!("Large data file '{}' ({} KB); summarize lossless via `py -3 scripts/tdq_ccr.py summarize \"{}\"`.", fname, size / 1024, duong));
            }
        }
    } else {
        let lap_count = rows.iter().filter(|r| {
            r.path == duong && r.mtime == mtime && ((r.dau == 0 && r.cuoi == 0) || read_overlap_ratio(dau, cuoi, r.dau, r.cuoi) >= 0.7)
        }).count();
        if lap_count >= 2 {
            remind_msg = Some(format!("Lines {}-{} in '{}' overlap {} earlier reads (>= 70%). Stop re-reading.", dau, cuoi, fname, lap_count));
        }
    }
    let should_emit = remind_msg.is_some();
    append_read_ledger_row(workspace_root, &ReadLedgerRow { ts: unix_timestamp_f64(), session: sid.to_string(), path: duong, dau, cuoi, byte: size, mtime, da_nhac: should_emit });
    if let Some(msg) = remind_msg {
        if queue_pending_reminder(workspace_root, sid, "DOC", &msg) {
            append_turn_row(workspace_root, sid, &serde_json::json!({ "ts": now_iso_utc(), "kind": "remind", "event": "remind", "session": sid, "code": "DOC", "source_event": "PreToolUse", "force": true }));
        }
    }
    RouteOutcome::Decided(HookDecision::allow())
}

pub(super) fn detect_unique_language_o1(dir: &Path) -> Option<&'static str> {
    let mut langs: Vec<&'static str> = Vec::new();
    if dir.join("Cargo.toml").is_file() {
        langs.push("rust");
    }
    if ["pyproject.toml", "requirements.txt", "Pipfile", "setup.py"]
        .iter()
        .any(|f| dir.join(f).is_file())
    {
        langs.push("python");
    }
    if ["tsconfig.json", "package.json", "jsconfig.json"]
        .iter()
        .any(|f| dir.join(f).is_file())
    {
        langs.push("typescript");
    }
    if dir.join("go.mod").is_file() {
        langs.push("go");
    }
    if langs.len() == 1 {
        Some(langs[0])
    } else {
        None
    }
}

pub(super) fn handle_mcp_tool(workspace_root: &Path, norm: &NormalizedToolCall, sid: &str, ctx: &InvocationContext) -> RouteOutcome {
    let op = norm
        .tool_name
        .rsplit_once("__")
        .map(|(_, r)| r)
        .unwrap_or(&norm.tool_name);
    let op = op.rsplit_once('.').map(|(_, r)| r).unwrap_or(op);
    if op == "blast_radius" {
        if let Some(err) = evaluate_blast_radius_gate(workspace_root, sid, norm, ctx) {
            return deny_with_block(workspace_root, sid, "LSP", &err);
        }
    }
    if op == "start_lsp" {
        return evaluate_start_lsp_gate(workspace_root, sid, norm);
    }
    if let Some(deny) = evaluate_non_lsp_mcp_rust(workspace_root, norm, sid) {
        return deny;
    }
    if matches!(
        op,
        "tavily_extract" | "tavily_crawl" | "tavily_map" | "navigate_page" | "take_snapshot" | "click" | "fill" | "evaluate_script"
    ) || norm.server_name.as_deref().unwrap_or("").contains("chrome-devtools")
    {
        maybe_bump_burden(workspace_root, sid, 3);
    } else if matches!(op, "tavily_search" | "tavily_research") {
        maybe_bump_burden(workspace_root, sid, 2);
    }
    if let Some(label) = extract_concept_label(norm, None) {
        maybe_bump_burden(workspace_root, sid, 2);
        let khoa = khoa_hien_tai(ctx.state(), sid);
        let _ = append_jsonl_record(
            &search_ledger_path(workspace_root),
            &serde_json::json!({
                "ts": unix_timestamp_f64(), "khoa": khoa, "loai": "khai_niem", "cong_cu": label, "su_kien": "PreToolUse",
            }),
        );
        append_turn_row(
            workspace_root,
            sid,
            &serde_json::json!({
                "ts": now_iso_utc(), "kind": "observe", "event": "search_grace", "type": "search_grace", "state": "reset", "session": sid, "tool": norm.tool_name,
            }),
        );
    }
    RouteOutcome::Decided(HookDecision::allow())
}


pub(super) fn check_edit_role_scope_with_state(
    workspace_root: &Path,
    state_root: &Path,
    sid: &str,
    raw_target: &str,
    role: &str,
    active_req: &str,
) -> Option<RouteOutcome> {
    let low_role = role.to_ascii_lowercase();
    if low_role.contains("qc-tester") {
        let ok = is_qc_report_target_in_ws(raw_target, workspace_root, state_root);
        return Some(RouteOutcome::Decided(if ok {
            HookDecision::allow()
        } else {
            HookDecision::deny(format!(
                "[TDQ:SCOPED-WRITE] Role `{}` may only write inside docs/tdq/qc/*.md.",
                role
            ))
        }));
    }
    if is_scoped_artifact_role(role) {
        let ok = is_investigation_artifact_target_in_ws(raw_target, workspace_root, state_root, role);
        if ok {
            reset_burden_checkpoint(state_root, sid);
        }
        return Some(RouteOutcome::Decided(if ok {
            HookDecision::allow()
        } else if active_req.is_empty() {
            HookDecision::deny(format!(
                "[TDQ:SCOPED-WRITE] Role `{}` cannot write files without an active TDQ request.",
                role
            ))
        } else {
            HookDecision::deny(format!(
                "[TDQ:SCOPED-WRITE] Role `{}` may only write inside docs/tdq/artifacts/{}/ or docs/tdq/research/{}*.md.",
                role, active_req, active_req
            ))
        }));
    }
    if is_readonly_role(role) {
        return Some(RouteOutcome::Decided(HookDecision::deny(format!(
            "[TDQ:SCOPED-WRITE] Read-only role `{}` cannot edit files.",
            role
        ))));
    }
    None
}

#[allow(dead_code)]
pub(super) fn check_edit_role_scope(
    workspace_root: &Path,
    raw_target: &str,
    role: &str,
    active_req: &str,
) -> Option<RouteOutcome> {
    check_edit_role_scope_with_state(workspace_root, workspace_root, "default", raw_target, role, active_req)
}

pub(super) fn check_code_edit_gates(
    workspace_root: &Path,
    sid: &str,
    state: &TdqState,
    phase: &str,
) -> Option<RouteOutcome> {
    if let Some(deny) = check_p0_runtime_guard(workspace_root, sid) {
        return Some(deny);
    }
    if let Some(deny) = check_p1_zero_downgrade_guard(workspace_root, sid, state) {
        return Some(deny);
    }
    let gate_opt = crate::storage::cong_dang_cho_with_cwd(state, Some(workspace_root));
    if matches!(phase, "analyze" | "spec" | "plan" | "mode") || gate_opt.is_some() {
        let gate = gate_opt.unwrap_or(phase);
        return Some(deny_with_block(
            workspace_root,
            sid,
            "APPROVE",
            &format!("{} approval pending (or drifted) before editing code in phase {}.", gate, phase),
        ));
    }
    None
}

pub(super) fn same_state_doc_target(workspace_root: &Path, rel_target: &str, reg_rel: Option<&str>) -> bool {
    if Path::new(rel_target).is_absolute() {
        return false;
    }
    let Some(reg) = reg_rel.map(str::trim).filter(|s| !s.is_empty()) else {
        return false;
    };
    let norm_reg = resolve_rel_in_project(reg, workspace_root)
        .unwrap_or_else(|| reg.replace('\\', "/").trim_start_matches("./").to_string());
    if cfg!(windows) || cfg!(target_os = "macos") {
        rel_target.eq_ignore_ascii_case(&norm_reg)
    } else {
        rel_target == norm_reg
    }
}

pub(super) fn apply_edit_pairs(disk_text: &str, items: &[Value], old_key: &str, new_key: &str) -> Option<String> {
    let mut updated = disk_text.to_string();
    for item in items {
        let tgt = item.get(old_key).and_then(Value::as_str)?;
        let repl = item.get(new_key).and_then(Value::as_str)?;
        if tgt.is_empty() || !updated.contains(tgt) {
            return None;
        }
        updated = updated.replace(tgt, repl);
    }
    Some(updated)
}

pub(super) fn extract_apply_patch_paths(patch_text: &str) -> Result<Vec<String>, &'static str> {
    if patch_text.trim().is_empty() {
        return Err("Malformed apply_patch: empty patch payload (fail-closed).");
    }
    const PREFIXES: &[&str] = &[
        "*** Update File:",
        "*** Add File:",
        "*** Delete File:",
        "*** Move to:",
    ];
    let mut out = Vec::new();
    for line in patch_text.lines() {
        let trimmed = line.trim();
        for pfx in PREFIXES {
            if let Some(rest) = trimmed.strip_prefix(pfx) {
                let target = rest.trim();
                if target.is_empty() || target.contains('\0') {
                    return Err("Malformed apply_patch target path (fail-closed).");
                }
                let norm = target.replace('\\', "/");
                if norm == ".." || norm.starts_with("../") || norm.contains("/../") || norm.ends_with("/..") {
                    return Err("apply_patch path traversal denied (fail-closed).");
                }
                if !out.contains(&norm) {
                    out.push(norm);
                }
            }
        }
    }
    if out.is_empty() {
        return Err("apply_patch payload has no recognizable file operation headers (fail-closed).");
    }
    Ok(out)
}

fn extract_apply_patch_text(payload: &HookPayload, norm: &NormalizedToolCall) -> Option<String> {
    for key in ["input", "patch", "patch_text", "patchText", "raw_patch", "content"] {
        if let Some(s) = norm.args.get(key).and_then(Value::as_str) {
            return Some(s.to_string());
        }
    }
    payload.tool_input.as_ref().and_then(Value::as_str).map(str::to_string)
}

fn simulate_apply_patch_hunks(disk_text: &str, patch_text: &str, path: &Path) -> Option<String> {
    let fname = path.file_name().and_then(|s| s.to_str()).unwrap_or("");
    let mut in_target = false;
    let mut hunks: Vec<(Vec<String>, Vec<String>)> = Vec::new();
    let (mut cur_old, mut cur_new, mut in_hunk) = (Vec::new(), Vec::new(), false);
    for line in patch_text.lines() {
        if let Some(rest) = line.trim().strip_prefix("*** Update File:") {
            if in_target { break; }
            let t = rest.trim().replace('\\', "/");
            in_target = t == path.to_string_lossy().replace('\\', "/") || (!fname.is_empty() && t.ends_with(&format!("/{}", fname)) || t == fname);
            continue;
        }
        if in_target && line.trim_start().starts_with("*** ") {
            break;
        }
        if !in_target { continue; }
        if line.starts_with("@@") {
            if in_hunk && (!cur_old.is_empty() || !cur_new.is_empty()) {
                hunks.push((std::mem::take(&mut cur_old), std::mem::take(&mut cur_new)));
            }
            in_hunk = true;
            continue;
        }
        if !in_hunk { continue; }
        if let Some(r) = line.strip_prefix('-') { cur_old.push(r.to_string()); }
        else if let Some(r) = line.strip_prefix('+') { cur_new.push(r.to_string()); }
        else if let Some(r) = line.strip_prefix(' ') { cur_old.push(r.to_string()); cur_new.push(r.to_string()); }
    }
    if in_hunk && (!cur_old.is_empty() || !cur_new.is_empty()) { hunks.push((cur_old, cur_new)); }
    if hunks.is_empty() { return None; }
    let mut updated = disk_text.to_string();
    for (old_lns, new_lns) in hunks {
        let old_blk = old_lns.join("\n");
        let new_blk = new_lns.join("\n");
        if old_blk.is_empty() || !updated.contains(&old_blk) { return None; }
        updated = updated.replacen(&old_blk, &new_blk, 1);
    }
    Some(updated)
}

#[allow(clippy::too_many_arguments)]
pub(super) fn handle_apply_patch_with_state(
    payload: &HookPayload,
    workspace_root: &Path,
    state_root: &Path,
    norm: &NormalizedToolCall,
    sid: &str,
    role_opt: Option<&str>,
    host: HostKind,
    ctx: &InvocationContext,
    v2_mode: bool,
) -> RouteOutcome {
    let Some(raw_patch) = extract_apply_patch_text(payload, norm) else {
        return deny_with_block(state_root, sid, "SCOPE", "Malformed apply_patch: missing patch payload (fail-closed).");
    };
    let paths = match extract_apply_patch_paths(&raw_patch) {
        Ok(p) => p,
        Err(msg) => return deny_with_block(state_root, sid, "SCOPE", msg),
    };
    let mut combined = HookDecision::allow();
    for rel in paths {
        let mut synthetic = norm.clone();
        for stale_k in [
            "Path",
            "TargetFile",
            "target_file",
            "path",
            "AbsolutePath",
            "notebook_path",
            "Edits",
            "ReplacementChunks",
            "edits",
        ] {
            synthetic.args.remove(stale_k);
        }
        synthetic.args.insert("file_path".to_string(), Value::String(rel));
        synthetic.args.insert("input".to_string(), Value::String(raw_patch.clone()));
        let step_out = if v2_mode {
            handle_edit_guard_v2_with_state(workspace_root, state_root, &synthetic, sid, role_opt, ctx)
        } else {
            handle_edit_tool_with_state(payload, workspace_root, state_root, &synthetic, sid, role_opt, host, ctx)
        };
        match step_out {
            RouteOutcome::Decided(d) if d.decision != crate::protocol::DecisionKind::Allow => {
                return RouteOutcome::Decided(d);
            }
            RouteOutcome::Decided(d) => {
                if d.inject_steps.is_some() {
                    combined = d;
                }
            }
            RouteOutcome::DelegatePython => return RouteOutcome::DelegatePython,
        }
    }
    RouteOutcome::Decided(combined)
}

pub(super) fn simulate_proposed_doc_text(norm: &NormalizedToolCall, path: &Path) -> Option<Option<String>> {
    if norm.tool_name == "apply_patch" {
        if let Some(patch_str) = norm.args.get("input").and_then(Value::as_str) {
            let disk_text = fs::read_to_string(path).ok()?;
            return Some(simulate_apply_patch_hunks(&disk_text, patch_str, path));
        }
    }
    for key in ["Content", "CodeContent", "content", "code_content"] {
        if let Some(s) = norm.args.get(key).and_then(Value::as_str) {
            return Some(Some(s.to_string()));
        }
    }
    let disk_text = fs::read_to_string(path).ok()?;
    if let Some(arr) = norm.args.get("Edits").and_then(Value::as_array) {
        return Some(apply_edit_pairs(&disk_text, arr, "Target", "Replacement"));
    }
    if let Some(arr) = norm.args.get("edits").and_then(Value::as_array) {
        return Some(apply_edit_pairs(&disk_text, arr, "old_string", "new_string"));
    }
    if let Some(arr) = norm.args.get("ReplacementChunks").and_then(Value::as_array) {
        return Some(apply_edit_pairs(&disk_text, arr, "TargetContent", "ReplacementContent"));
    }
    for (old_k, new_k) in [
        ("Target", "Replacement"),
        ("old_string", "new_string"),
        ("TargetContent", "ReplacementContent"),
    ] {
        if let (Some(old), Some(new)) = (
            norm.args.get(old_k).and_then(Value::as_str),
            norm.args.get(new_k).and_then(Value::as_str),
        ) {
            if old.is_empty() || !disk_text.contains(old) {
                return Some(None);
            }
            let replace_all = old_k == "Target"
                || norm.args.get("replace_all").and_then(Value::as_bool) == Some(true)
                || norm.args.get("AllowMultiple").and_then(Value::as_bool) == Some(true);
            let out = if replace_all {
                disk_text.replace(old, new)
            } else {
                disk_text.replacen(old, new, 1)
            };
            return Some(Some(out));
        }
    }
    None
}

fn resolve_disk_plan_path(workspace_root: &Path, state_root: &Path, rel_target: &str) -> PathBuf {
    let ws_plan = workspace_root.join(rel_target);
    if ws_plan.is_file() { ws_plan } else { state_root.join(rel_target) }
}

pub(super) fn check_approved_plan_edit(
    workspace_root: &Path,
    state_root: &Path,
    sid: &str,
    state: &TdqState,
    norm: &NormalizedToolCall,
    rel_target: &str,
) -> Option<RouteOutcome> {
    let plan_path = resolve_disk_plan_path(workspace_root, state_root, rel_target);
    let disk_text = fs::read_to_string(&plan_path).unwrap_or_default();
    let base_sha = state.plan_sha256.as_deref().filter(|s| !s.trim().is_empty())
        .map(str::to_string).unwrap_or_else(|| crate::storage::canonical_plan_sha256_str(&disk_text));
    match simulate_proposed_doc_text(norm, &plan_path) {
        Some(Some(proposed)) if !crate::storage::plan_text_matches_stored_sha(&proposed, &base_sha, state.plan_descriptor.as_ref()) => Some(deny_with_block(
            state_root, sid, "APPROVE",
            "Approved plan_file structural content is locked (plan_approved=true); only task/DoD checkboxes and `## QC vòng N` sections may be updated.",
        )),
        Some(None) => Some(deny_with_block(
            state_root, sid, "APPROVE",
            "Cannot verify approved plan_file edit preserves canonical plan hash; check Target matches plan text.",
        )),
        None if !disk_text.is_empty() && !crate::storage::plan_text_matches_stored_sha(&disk_text, &base_sha, state.plan_descriptor.as_ref()) => Some(deny_with_block(
            state_root, sid, "APPROVE",
            "Approved plan_file already drifted from canonical plan_sha256; re-approve plan before further edits.",
        )),
        _ => None,
    }
}

pub(super) fn check_approved_doc_mutation_guard(
    workspace_root: &Path,
    state_root: &Path,
    sid: &str,
    state: &TdqState,
    norm: &NormalizedToolCall,
    rel_target: &str,
) -> Option<RouteOutcome> {
    if state.spec_approved == Some(true)
        && same_state_doc_target(state_root, rel_target, state.spec_file.as_deref())
    {
        return Some(deny_with_block(
            state_root,
            sid,
            "APPROVE",
            "Approved spec_file is locked against silent edits (spec_approved=true). Record deviations with `tdq state lech add` or re-approve spec.",
        ));
    }
    if state.plan_approved == Some(true)
        && same_state_doc_target(state_root, rel_target, state.plan_file.as_deref())
    {
        return check_approved_plan_edit(workspace_root, state_root, sid, state, norm, rel_target);
    }
    None
}

fn resolve_external_worker_allowed_files(
    workspace_root: &Path,
    state_root: &Path,
    sid: &str,
    state: &TdqState,
) -> Result<Option<Vec<String>>, String> {
    let Some(plan_text) = read_active_plan_text(state_root, state) else {
        return crate::storage::read_plan_allowed_files_for_guard(state_root, state);
    };
    let doing = per_worker_allowed_files(&plan_text);
    let active = per_active_task_allowed_files(&plan_text);
    let all_tasks = crate::storage::iter_plan_tasks_and_dod(&plan_text).0;
    let slug = state.active_request.as_deref().map(str::trim).unwrap_or("");
    let strict_sdd2 = crate::storage::is_sdd2_slug(Some(slug))
        || crate::storage::spec_ledger_path(state_root, slug).is_file();
    if let Some(tid) = resolve_worker_task_id(workspace_root, state_root, sid, &all_tasks, strict_sdd2) {
        if let Some((_, files)) = active.iter().find(|(id, _)| id.eq_ignore_ascii_case(&tid)) {
            if !files.is_empty() || active.len() > 1 || strict_sdd2 {
                return Ok(Some(files.clone()));
            }
            return crate::storage::read_plan_allowed_files_for_guard(state_root, state);
        }
        return Ok(Some(Vec::new()));
    }
    if doing.len() > 1 || strict_sdd2 {
        return Ok(Some(Vec::new()));
    }
    if let Some((_, files)) = doing.first() {
        if !files.is_empty() {
            return Ok(Some(files.clone()));
        }
    }
    crate::storage::read_plan_allowed_files_for_guard(state_root, state)
}

fn check_tier2a_proposed_payload(root: &Path, norm_rel: &str, subrule: &str, norm: &NormalizedToolCall) -> Result<(), String> {
    if !matches!(subrule, "2a_clean_log" | "2a_clean_artifact_jsonl") {
        return Ok(());
    }
    match simulate_proposed_doc_text(norm, &root.join(norm_rel)) {
        Some(Some(proposed)) => crate::storage::validate_log_or_jsonl_text(&proposed, norm_rel.to_ascii_lowercase().ends_with(".jsonl")),
        Some(None) => Err("Tier 2a log/jsonl edit rejected: Target does not match existing file content.".to_string()),
        None => Err("Tier 2a log/jsonl write/edit rejected: payload cannot be inspected before writing.".to_string()),
    }
}

fn is_abs_scope_target(raw: &str) -> bool {
    let t = raw.trim();
    let b = t.as_bytes();
    Path::new(t).is_absolute()
        || t.starts_with('/')
        || t.starts_with('\\')
        || (b.len() >= 2 && b[0].is_ascii_alphabetic() && b[1] == b':')
}

fn raw_check_root<'a>(ext_wt: bool, workspace_root: &'a Path, state_root: &'a Path, raw: &str, rel_target: &str) -> &'a Path {
    if !ext_wt {
        return state_root;
    }
    let in_docs = rel_target.eq_ignore_ascii_case("docs") || rel_target.to_ascii_lowercase().starts_with("docs/");
    if in_docs
        && is_abs_scope_target(raw)
        && crate::storage::resolve_scope_rel_strict(raw, Some(workspace_root)).is_err()
        && crate::storage::resolve_scope_rel_strict(raw, Some(state_root)).is_ok()
    {
        return state_root;
    }
    workspace_root
}

fn eval_cham_candidate(
    root: &Path,
    state_root: &Path,
    sid: &str,
    phase: &str,
    cand: &str,
    norm_rel: &str,
    allowed: &[String],
    lech: &[String],
    hubs: &[String],
    norm: &NormalizedToolCall,
) -> Option<RouteOutcome> {
    match crate::storage::classify_scope_path(cand, Some(root), phase, allowed, lech, hubs, &[], true, false, None) {
        crate::storage::ScopeTierDecision::AllowDeclared | crate::storage::ScopeTierDecision::AllowExempt => None,
        crate::storage::ScopeTierDecision::WarningOnly { subrule, .. } => check_tier2a_proposed_payload(root, norm_rel, &subrule, norm).err().map(|e| deny_with_block(state_root, sid, "SCOPE", &e)),
        crate::storage::ScopeTierDecision::HubBackupRequired { reason } => Some(deny_with_block(state_root, sid, "SCOPE", &reason)),
        crate::storage::ScopeTierDecision::DenyBlock { reason } => {
            let msg = if reason.starts_with("Undeclared path outside Cham:/tier2:") {
                format!("File '{}' is outside declared Chạm:/Sinh ra: scope. Declare first: tdq state lech add --kind scope --target {} --ly-do \"<reason>\"", norm_rel, norm_rel)
            } else { reason };
            Some(deny_with_block(state_root, sid, "SCOPE", &msg))
        }
    }
}

pub(super) fn check_cham_scope_guard(
    workspace_root: &Path,
    state_root: &Path,
    sid: &str,
    state: &TdqState,
    phase: &str,
    rel_target: &str,
    norm: &NormalizedToolCall,
) -> Option<RouteOutcome> {
    if !matches!(phase, "implement" | "qc" | "report") || state.work_kind.as_deref().is_some_and(|w| w.eq_ignore_ascii_case("investigate")) {
        return None;
    }
    let ext_wt = is_external_worktree(workspace_root, state_root);
    let allowed = match if ext_wt {
        resolve_external_worker_allowed_files(workspace_root, state_root, sid, state)
    } else {
        crate::storage::read_plan_allowed_files_for_guard(state_root, state)
    } {
        Ok(Some(list)) => list,
        Ok(None) => return None,
        Err(err) => return Some(deny_with_block(state_root, sid, "SCOPE", &err)),
    };
    let (lech, hubs) = (crate::storage::extract_lech_scope_targets(&state.lech_spec), crate::storage::extract_lech_hub_scope_targets(&state.lech_spec));
    let root = norm.target_path().map_or(if ext_wt { workspace_root } else { state_root }, |raw| raw_check_root(ext_wt, workspace_root, state_root, raw, rel_target));
    let norm_rel = crate::storage::normalize_scope_path(rel_target, false);
    if let Some(deny) = eval_cham_candidate(root, state_root, sid, phase, rel_target, &norm_rel, &allowed, &lech, &hubs, norm) {
        return Some(deny);
    }
    if let Some(raw) = norm.target_path().filter(|r| *r != rel_target) {
        let raw_root = raw_check_root(ext_wt, workspace_root, state_root, raw, rel_target);
        return eval_cham_candidate(raw_root, state_root, sid, phase, raw, &norm_rel, &allowed, &lech, &hubs, norm);
    }
    None
}

pub(super) fn apply_doc_code_and_tick_gates(
    workspace_root: &Path,
    state_root: &Path,
    norm: &NormalizedToolCall,
    sid: &str,
    state: &TdqState,
    rel_target: &str,
    allow_brain: bool,
) -> RouteOutcome {
    if allow_brain {
        return RouteOutcome::Decided(HookDecision::allow());
    }
    if let Some(deny) = check_approved_doc_mutation_guard(workspace_root, state_root, sid, state, norm, rel_target) {
        return deny;
    }
    let phase = effective_phase(state);
    let in_docs = rel_target.eq_ignore_ascii_case("docs") || rel_target.to_ascii_lowercase().starts_with("docs/");
    if !in_docs {
        if let Some(deny) = check_code_edit_gates(state_root, sid, state, phase) {
            return deny;
        }
    }
    if let Some(deny) = check_cham_scope_guard(workspace_root, state_root, sid, state, phase, rel_target, norm) {
        return deny;
    }
    let code_sha = match check_tick_gates(workspace_root, state_root, sid, state, rel_target, in_docs) {
        Err(deny_outcome) => return deny_outcome,
        Ok(sha) => sha,
    };
    record_edit_observations(state_root, sid, state, rel_target, in_docs, code_sha);
    if matches!(phase, "implement" | "qc") {
        crate::storage::reset_stop_streak(state_root);
    }
    RouteOutcome::Decided(maybe_plan_tick_progress_decision(workspace_root, state_root, state, norm, rel_target))
}

pub(super) fn handle_edit_guard_v2_with_state(
    workspace_root: &Path,
    state_root: &Path,
    norm: &NormalizedToolCall,
    sid: &str,
    role_opt: Option<&str>,
    ctx: &InvocationContext,
) -> RouteOutcome {
    let Some(raw_target) = norm.target_path() else {
        return RouteOutcome::Decided(HookDecision::allow());
    };
    if is_state_target_in_ws_or_state(raw_target, workspace_root, state_root) {
        return deny_with_block(state_root, sid, "STATE", "Direct edit of protected TDQ state/policy/runtime file is prohibited; use tdq_state.py.");
    }
    let active_req = ctx.state().and_then(|s| s.active_request.as_deref()).map(str::trim).unwrap_or("");
    if let Some(outcome) = role_opt.and_then(|r| check_edit_role_scope_with_state(workspace_root, state_root, sid, raw_target, r, active_req)) {
        return outcome;
    }
    let Some(state) = ctx.state() else {
        return RouteOutcome::Decided(HookDecision::allow());
    };
    if active_req.is_empty() || effective_phase(state) == "idle" {
        return RouteOutcome::Decided(HookDecision::allow());
    }
    if is_agy_brain_artifact_target_in_ws(raw_target, role_opt, Some(workspace_root)) {
        return RouteOutcome::Decided(HookDecision::allow());
    }
    let Some(rel_target) = resolve_rel_in_project_or_state(raw_target, workspace_root, state_root) else {
        if let Some(deny) = check_code_edit_gates(state_root, sid, state, effective_phase(state)) {
            return deny;
        }
        return deny_with_block(state_root, sid, "SCOPE", "Target path escapes workspace or follows a symlink outside the project root.");
    };
    apply_doc_code_and_tick_gates(workspace_root, state_root, norm, sid, state, &rel_target, false)
}

#[allow(dead_code)]
pub(super) fn handle_edit_guard_v2(
    workspace_root: &Path,
    norm: &NormalizedToolCall,
    sid: &str,
    role_opt: Option<&str>,
    ctx: &InvocationContext,
) -> RouteOutcome {
    handle_edit_guard_v2_with_state(workspace_root, ctx.workspace_root(), norm, sid, role_opt, ctx)
}

fn check_shell_git_tier1_denies(
    state_root: &Path,
    sid: &str,
    cmd: &str,
    parsed: &ParsedCommand,
    git_violations: &[GitPolicyViolation],
) -> Option<RouteOutcome> {
    if git_violations.contains(&GitPolicyViolation::CoAuthoredTrailer)
        || v2_policy::has_pr_co_authored_trailer(cmd)
    {
        return Some(deny_with_block(
            state_root, sid, "GIT", "AI Co-Authored-By trailers are forbidden in commits and PRs.",
        ));
    }
    if git_violations.contains(&GitPolicyViolation::ForcePushForbidden)
        && v2_policy::has_hard_force_push(cmd)
    {
        return Some(deny_with_block(
            state_root, sid, "GIT", "Force-push (--force/-f/+refspec) is strictly forbidden; use --force-with-lease if needed.",
        ));
    }
    if let Some(bad_branch) = parsed.has_banned_ai_branch() {
        return Some(deny_with_block(
            state_root, sid, "GIT", &format!("AI-prefixed branch `{}` is banned.", bad_branch),
        ));
    }
    if v2_policy::has_protected_branch_delete(cmd) {
        return Some(deny_with_block(
            state_root, sid, "GIT", "Deleting protected branch (main/master) is strictly forbidden.",
        ));
    }
    None
}

pub(super) fn check_shell_tier1_denies_with_state(
    workspace_root: &Path,
    state_root: &Path,
    sid: &str,
    cmd: &str,
    parsed: &ParsedCommand,
    git_violations: &[GitPolicyViolation],
    role_opt: Option<&str>,
) -> Option<RouteOutcome> {
    if let Some(role) = role_opt.filter(|r| is_readonly_role(r)) {
        if parsed.is_shell_mutator()
            && !is_explorer_allowed_shell_redir(parsed, workspace_root, state_root, role)
        {
            return Some(deny_with_block(
                state_root, sid, "READONLY", &format!("Read-only subagent `{}` cannot mutate via shell.", role),
            ));
        }
    }
    if parsed.mutates_tdq_state() || v2_policy::mutates_protected_tdq_via_shell(cmd) {
        return Some(deny_with_block(
            state_root, sid, "STATE", "Do not mutate TDQ state/runtime/policy files via shell; use tdq_state.py.",
        ));
    }
    if let Some(deny) = check_shell_git_tier1_denies(state_root, sid, cmd, parsed, git_violations) {
        return Some(deny);
    }
    match parsed.inspect_command_safety(git_violations) {
        Some(CommandSafetyViolation::RemoteScriptExecution) => Some(deny_with_block(
            state_root, sid, "VUNG", "Piping remote downloads (curl|sh, wget|sh) to shell is forbidden.",
        )),
        Some(CommandSafetyViolation::ExecutionPolicyBypass) => Some(deny_with_block(
            state_root, sid, "VUNG", "PowerShell ExecutionPolicy bypass is blocked.",
        )),
        _ => None,
    }
}

#[allow(dead_code)]
pub(super) fn check_shell_tier1_denies(
    workspace_root: &Path,
    sid: &str,
    cmd: &str,
    parsed: &ParsedCommand,
    git_violations: &[GitPolicyViolation],
    role_opt: Option<&str>,
) -> Option<RouteOutcome> {
    check_shell_tier1_denies_with_state(
        workspace_root, workspace_root, sid, cmd, parsed, git_violations, role_opt,
    )
}

#[allow(clippy::too_many_arguments)]
pub(super) fn check_plan_preapproved_git_with_scope(
    workspace_root: &Path,
    sid: &str,
    raw_cmd: &str,
    events: &[GitPolicyEvent],
    git_violations: &[GitPolicyViolation],
    ctx: &InvocationContext,
    worktree_only: bool,
) -> bool {
    if crate::command_parser::has_preapprove_shell_bypass(raw_cmd) || events.is_empty() {
        return false;
    }
    let bad_viol = git_violations.iter().any(|v| {
        matches!(v, GitPolicyViolation::ForcePushForbidden | GitPolicyViolation::CoAuthoredTrailer)
            || (worktree_only
                && !matches!(
                    v,
                    GitPolicyViolation::CleanForceNeedsApproval | GitPolicyViolation::ResetHardNeedsApproval
                ))
    });
    if bad_viol {
        return false;
    }
    let Some(grants) = resolve_active_plan_grants(workspace_root, ctx) else {
        return false;
    };
    let ok = events.iter().all(|ev| {
        if worktree_only {
            match ev.violation {
                GitPolicyViolation::CleanForceNeedsApproval => {
                    grants.has_op("git:worktree-clean")
                        && is_worktree_target_allowed(workspace_root, &grants.active_request, ev.target_dir.as_deref(), ev.loop_glob.as_deref())
                }
                GitPolicyViolation::ResetHardNeedsApproval => {
                    grants.has_op("git:worktree-reset")
                        && is_worktree_target_allowed(workspace_root, &grants.active_request, ev.target_dir.as_deref(), ev.loop_glob.as_deref())
                }
                _ => false,
            }
        } else {
            event_satisfied_by_grants(workspace_root, &grants, ev)
        }
    });
    if !ok {
        return false;
    }
    emit_plan_preapprove_audit(workspace_root, sid, "GIT", &grants, &format!("git_events={}", events.len()));
    true
}

#[allow(dead_code)]
pub(super) fn check_plan_preapproved_git(
    workspace_root: &Path,
    sid: &str,
    raw_cmd: &str,
    events: &[GitPolicyEvent],
    git_violations: &[GitPolicyViolation],
    ctx: &InvocationContext,
) -> bool {
    check_plan_preapproved_git_with_scope(workspace_root, sid, raw_cmd, events, git_violations, ctx, false)
}

fn needs_git_tier2_confirmation(git_violations: &[GitPolicyViolation]) -> bool {
    git_violations.iter().any(|v| {
        matches!(
            v,
            GitPolicyViolation::PushNeedsApproval
                | GitPolicyViolation::ForcePushForbidden
                | GitPolicyViolation::ResetHardNeedsApproval
                | GitPolicyViolation::CleanForceNeedsApproval
        )
    })
}

#[allow(clippy::too_many_arguments)]
pub(super) fn check_shell_tier2_git(
    workspace_root: &Path,
    sid: &str,
    raw_cmd: &str,
    events: &[GitPolicyEvent],
    git_violations: &[GitPolicyViolation],
    role_opt: Option<&str>,
    profile: v2_policy::EnforcementProfile,
    ctx: &InvocationContext,
) -> Option<RouteOutcome> {
    if !needs_git_tier2_confirmation(git_violations) {
        return None;
    }
    if let Some(role) = role_opt {
        if !is_readonly_role(role)
            && check_plan_preapproved_git_with_scope(workspace_root, sid, raw_cmd, events, git_violations, ctx, true)
        {
            return None;
        }
        return Some(deny_with_block(
            workspace_root, sid, "GIT", "Subagents cannot execute protected git push/reset/clean commands.",
        ));
    }
    if check_plan_preapproved_git_with_scope(workspace_root, sid, raw_cmd, events, git_violations, ctx, false) {
        return None;
    }
    Some(match profile {
        v2_policy::EnforcementProfile::Guided => RouteOutcome::Decided(HookDecision::force_ask(
            "[TDQ:GIT]", "Confirm protected git operation (git push / reset --hard / clean -f).",
        )),
        v2_policy::EnforcementProfile::Strict => deny_with_block(
            workspace_root, sid, "GIT", "Protected git operation (push/reset --hard/clean -f) is denied in strict profile.",
        ),
    })
}

pub(super) fn check_shell_outside_docs_phase(
    workspace_root: &Path,
    sid: &str,
    ctx: &InvocationContext,
) -> Option<RouteOutcome> {
    let state = ctx.state()?;
    let active_req = state.active_request.as_deref().map(str::trim).unwrap_or("");
    let phase = effective_phase(state);
    if active_req.is_empty() || phase == "idle" {
        return None;
    }
    if let Some(deny) = check_p1_zero_downgrade_guard(workspace_root, sid, state) {
        return Some(deny);
    }
    if matches!(phase, "analyze" | "spec" | "plan" | "mode") || cong_dang_cho(state).is_some() {
        let gate = cong_dang_cho(state).unwrap_or(phase);
        return Some(deny_with_block(
            workspace_root,
            sid,
            "APPROVE",
            &format!("{} approval pending before mutating code in phase {}.", gate, phase),
        ));
    }
    None
}

pub(super) fn handle_shell_guard_v2_with_state(
    payload: &HookPayload,
    workspace_root: &Path,
    state_root: &Path,
    sid: &str,
    role_opt: Option<&str>,
    ctx: &InvocationContext,
    opts: v2_policy::PreToolUseOptions,
) -> RouteOutcome {
    let Some(cmd) = extract_command_text(payload, &payload.normalize_tool_call()) else {
        return RouteOutcome::Decided(HookDecision::allow());
    };
    let profile = v2_policy::EnforcementProfile::resolve_with_ctx(opts.profile, ctx);
    let parsed = ParsedCommand::parse(&cmd);
    let (git_violations, git_events) = collect_merged_git_violations(&parsed);
    if let Some(outcome) =
        check_shell_tier1_denies_with_state(workspace_root, state_root, sid, &cmd, &parsed, &git_violations, role_opt)
    {
        return outcome;
    }
    if let Some(outcome) =
        check_shell_tier2_git(state_root, sid, &cmd, &git_events, &git_violations, role_opt, profile, ctx)
    {
        return outcome;
    }
    if !is_p0_unlock_command(&cmd) {
        if let Some(deny) = check_p0_runtime_guard(state_root, sid) {
            return deny;
        }
    }
    if parsed.mutates_outside_docs_any_in_ws(workspace_root) {
        if let Some(outcome) = check_shell_outside_docs_phase(state_root, sid, ctx) {
            return outcome;
        }
    }
    record_shell_burden(state_root, sid, &cmd, &parsed);
    if is_rtk_candidate_command(&parsed.cleaned) {
        if let Some(rewritten) = try_rtk_rewrite_with_state(&cmd, role_opt, &parsed, workspace_root, state_root) {
            return RouteOutcome::Decided(
                HookDecision::allow().with_overwrite(serde_json::json!({ "CommandLine": rewritten })),
            );
        }
    }
    RouteOutcome::Decided(HookDecision::allow())
}

#[allow(dead_code)]
pub(super) fn handle_shell_guard_v2(
    payload: &HookPayload,
    workspace_root: &Path,
    sid: &str,
    role_opt: Option<&str>,
    ctx: &InvocationContext,
    opts: v2_policy::PreToolUseOptions,
) -> RouteOutcome {
    handle_shell_guard_v2_with_state(payload, workspace_root, ctx.workspace_root(), sid, role_opt, ctx, opts)
}

pub(super) fn evaluate_blast_radius_v2(
    workspace_root: &Path,
    sid: &str,
    norm: &NormalizedToolCall,
    ctx: &InvocationContext,
) -> RouteOutcome {
    let files = norm.args.get("changed_files").and_then(|v| v.as_array());
    let Some(arr) = files.filter(|a| !a.is_empty()) else {
        return deny_with_block(
            workspace_root,
            sid,
            "LSP",
            "blast_radius requires a non-empty list of changed_files (1-3 files).",
        );
    };
    let khoa = khoa_hien_tai(ctx.state(), sid);
    if let Some(reason) = lsp_circuit_breaker_reason(workspace_root, &khoa, sid) {
        return deny_with_block(
            workspace_root,
            sid,
            "LSP",
            &format!("Circuit breaker is OPEN for blast_radius ({}); use find_references or graphify.", reason),
        );
    }
    let mut patch = serde_json::Map::new();
    if arr.len() > 3 {
        patch.insert("changed_files".to_string(), Value::Array(arr[..3].to_vec()));
    }
    if norm.args.get("scope").and_then(|v| v.as_str()).is_some_and(|s| s != "exported") {
        patch.insert("scope".to_string(), Value::String("exported".to_string()));
    }
    if norm.args.get("include_transitive").and_then(|v| v.as_bool()) == Some(true) {
        patch.insert("include_transitive".to_string(), Value::Bool(false));
    }
    if !patch.is_empty() {
        return RouteOutcome::Decided(
            HookDecision::allow().with_overwrite(norm.wrap_overwrite(Value::Object(patch))),
        );
    }
    RouteOutcome::Decided(HookDecision::allow())
}

pub(super) fn resolve_mcp_v2_decision(
    key: &str,
    srv_arg: &str,
    tier: v2_policy::McpV2Tier,
    profile: v2_policy::EnforcementProfile,
) -> HookDecision {
    match (tier, profile) {
        (v2_policy::McpV2Tier::Read, _) => HookDecision::allow(),
        (v2_policy::McpV2Tier::Destructive, v2_policy::EnforcementProfile::Guided) => HookDecision::ask(
            "[TDQ:MCP-POLICY]",
            format!(
                "Untrusted destructive MCP tool '{}'. Confirm to execute or trust server: py -3 scripts/mcp_policy.py approve --server {}",
                key, srv_arg
            ),
        ),
        (v2_policy::McpV2Tier::Destructive, v2_policy::EnforcementProfile::Strict) => HookDecision::deny(format!(
            "[TDQ:MCP-POLICY] Untrusted destructive MCP tool '{}' blocked in strict mode. Trust server: py -3 scripts/mcp_policy.py approve --server {}",
            key, srv_arg
        )),
        (v2_policy::McpV2Tier::Write, v2_policy::EnforcementProfile::Guided) => HookDecision::allow(),
        (v2_policy::McpV2Tier::Write, v2_policy::EnforcementProfile::Strict) => HookDecision::ask(
            "[TDQ:MCP-POLICY]",
            format!(
                "Untrusted write MCP tool '{}' requires confirmation in strict mode. Trust server: py -3 scripts/mcp_policy.py approve --server {}",
                key, srv_arg
            ),
        ),
    }
}

pub(super) struct McpTarget<'a> {
    server: &'a str,
    short: &'a str,
    tool: &'a str,
    raw_tool: &'a str,
}

pub(super) fn check_plan_preapproved_mcp(
    workspace_root: &Path,
    sid: &str,
    ctx: &InvocationContext,
    target: &McpTarget<'_>,
    tier: v2_policy::McpV2Tier,
    profile: v2_policy::EnforcementProfile,
) -> bool {
    let needs_grant = matches!(
        (tier, profile),
        (v2_policy::McpV2Tier::Destructive, _)
            | (v2_policy::McpV2Tier::Write, v2_policy::EnforcementProfile::Strict)
    );
    if !needs_grant {
        return false;
    }
    let Some(grants) = resolve_active_plan_grants(workspace_root, ctx) else {
        return false;
    };
    if !grants.allows_mcp(target.server, target.short, target.tool, target.raw_tool) {
        return false;
    }
    let detail = if target.server.is_empty() {
        target.tool.to_string()
    } else {
        format!("{}::{}", target.server, target.short)
    };
    emit_plan_preapprove_audit(workspace_root, sid, "MCP-POLICY", &grants, &detail);
    true
}

pub(super) fn handle_mcp_guard_v2(
    workspace_root: &Path,
    norm: &NormalizedToolCall,
    sid: &str,
    ctx: &InvocationContext,
    opts: v2_policy::PreToolUseOptions,
) -> RouteOutcome {
    let baseline = embedded_mcp_baseline();
    let (server, tool_name) = extract_mcp_server_and_tool(norm, &baseline);
    let op = tool_name.rsplit_once("__").map(|(_, r)| r).unwrap_or(&tool_name);
    let op = op.rsplit_once('.').map(|(_, r)| r).unwrap_or(op);
    if op == "start_lsp" {
        return evaluate_start_lsp_gate(workspace_root, sid, norm);
    }
    if op == "blast_radius" {
        return evaluate_blast_radius_v2(workspace_root, sid, norm, ctx);
    }
    if !v2_policy::is_mcp_quarantine_enabled_with_ctx(ctx) {
        return RouteOutcome::Decided(HookDecision::allow());
    }
    let proj_policy = v2_policy::load_project_mcp_policy(workspace_root);
    let key = if server.is_empty() { tool_name.clone() } else { format!("{}::{}", server, tool_name) };
    let srv_arg = if server.is_empty() { "_" } else { server.as_str() };
    if proj_policy.is_denied(&server, &tool_name, &norm.tool_name) {
        return deny_with_block(
            workspace_root,
            sid,
            "MCP-POLICY",
            &format!("MCP tool '{}' denied by docs/tdq/mcp-policy.json.", key),
        );
    }
    let user_policy = v2_policy::load_user_mcp_policy();
    if v2_policy::is_v2_baseline_trusted(&server)
        || user_policy.is_server_trusted(&server)
        || user_policy.is_tool_approved(&server, &tool_name, &norm.tool_name)
    {
        return RouteOutcome::Decided(HookDecision::allow());
    }
    let short = strip_tool_prefix_lower(&server.to_ascii_lowercase(), &tool_name.to_ascii_lowercase());
    let tier = v2_policy::classify_mcp_v2_tier(&short);
    let profile = v2_policy::EnforcementProfile::resolve_with_ctx(opts.profile, ctx);
    let mcp_target = McpTarget { server: &server, short: &short, tool: &tool_name, raw_tool: &norm.tool_name };
    if check_plan_preapproved_mcp(workspace_root, sid, ctx, &mcp_target, tier, profile) {
        return RouteOutcome::Decided(HookDecision::allow());
    }
    RouteOutcome::Decided(resolve_mcp_v2_decision(&key, srv_arg, tier, profile))
}

#[cfg(test)]
mod guards_worktree_tests {
    use super::*;
    use crate::protocol::DecisionKind;
    use serde_json::json;

    #[test]
    fn test_per_worker_allowed_files_and_disjoint_check() {
        let plan = "## P1\n\
            - [~] **T1.1** W1 — Test: `echo ok`\n  - Chạm: `src/a.rs`\n  - Sinh ra: `src/a_gen.rs`\n\
            - [~] **T1.2** W2 — Test: `echo ok`\n  - Chạm: `src/b.rs`\n\
            - [ ] **T1.3** W3 — Test: `echo ok`\n  - Chạm: `src/c.rs`\n";
        let pw = per_worker_allowed_files(plan);
        assert_eq!(pw.len(), 2);
        assert_eq!(pw[0].0, "T1.1");
        assert_eq!(pw[0].1, vec!["src/a.rs", "src/a_gen.rs"]);
        assert_eq!(pw[1].0, "T1.2");
        assert_eq!(pw[1].1, vec!["src/b.rs"]);
        assert!(are_worker_scopes_disjoint(&pw));

        let overlap = "## P1\n\
            - [~] **T1.1** W1 — Test: `echo ok`\n  - Chạm: `skills/demo/SKILL.md`\n\
            - [~] **T1.2** W2 — Test: `echo ok`\n  - Chạm: `plugins/tdq-workflow-agy/skills/demo/SKILL.md`\n";
        assert!(!are_worker_scopes_disjoint(&per_worker_allowed_files(overlap)));

        let missing_cham = "## P1\n\
            - [~] **T1.1** W1 — Test: `echo ok`\n  - Chạm: `src/a.rs`\n\
            - [~] **T1.2** W2 — Test: `echo ok`\n";
        assert!(!are_worker_scopes_disjoint(&per_worker_allowed_files(missing_cham)));
    }

    #[test]
    fn test_external_worktree_passes_workspace_root_allows_disjoint_and_blocks_cross_file() {
        let tmp = std::env::temp_dir().join(format!("tdq_guard_wt_disjoint_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        let state_root = tmp.join("repo");
        let wt1 = tmp.join("ext/subagent-w1");
        let wt2 = tmp.join("ext/subagent-w2");
        fs::create_dir_all(state_root.join("docs/tdq/spec")).unwrap();
        fs::create_dir_all(state_root.join("docs/tdq/plan")).unwrap();
        fs::create_dir_all(state_root.join("docs/tdq/.tdq-runtime")).unwrap();
        fs::create_dir_all(state_root.join(".git/worktrees/w1")).unwrap();
        fs::create_dir_all(state_root.join(".git/worktrees/w2")).unwrap();
        fs::create_dir_all(wt1.join("src")).unwrap();
        fs::create_dir_all(wt2.join("src")).unwrap();
        let slug = "2026-12-15-0330-wt";
        fs::write(state_root.join(format!("docs/tdq/spec/{slug}.md")), "# Spec\n").unwrap();
        let plan_rel = format!("docs/tdq/plan/{slug}.md");
        fs::write(
            state_root.join(&plan_rel),
            "## P1\n\
             - [~] **T1.1** W1 — Test: `echo ok`\n  - Chạm: `src/a.rs`\n\
             - [~] **T1.2** W2 — Test: `echo ok`\n  - Chạm: `src/b.rs`\n\
             - [ ] **T1.3** W3 — Test: `echo ok`\n  - Chạm: `src/c.rs`\n",
        )
        .unwrap();
        fs::write(
            state_root.join("docs/tdq/state.json"),
            format!(
                r#"{{"schema_version":6,"active_request":"{slug}","lane":"full","phase":"implement","work_kind":"build","spec_approved":true,"plan_approved":true,"spec_file":"docs/tdq/spec/{slug}.md","plan_file":"{plan_rel}"}}"#
            ),
        )
        .unwrap();
        fs::write(wt1.join(".git"), format!("gitdir: {}\n", state_root.join(".git/worktrees/w1").display())).unwrap();
        fs::write(state_root.join(".git/worktrees/w1/commondir"), "../..\n").unwrap();
        fs::write(wt2.join(".git"), format!("gitdir: {}\n", state_root.join(".git/worktrees/w2").display())).unwrap();
        fs::write(state_root.join(".git/worktrees/w2/commondir"), "../..\n").unwrap();
        crate::storage::register_sessions_role(&state_root, "sid-w1", "tdq-implementer", "T1.1");
        crate::storage::register_sessions_role(&state_root, "sid-w2", "tdq-implementer", "T1.2");

        let ctx = InvocationContext::new(&state_root);
        let edit = |ws: &Path, sid: &str, p: PathBuf| {
            let norm = crate::protocol::HookPayload {
                tool_name: Some("edit_file".to_string()),
                tool_input: Some(json!({ "Path": p.to_string_lossy() })),
                ..Default::default()
            }
            .normalize_tool_call();
            handle_edit_guard_v2_with_state(ws, &state_root, &norm, sid, Some("tdq-implementer"), &ctx)
        };

        assert!(matches!(edit(&wt1, "sid-w1", wt1.join("src/a.rs")), RouteOutcome::Decided(ref d) if d.decision == DecisionKind::Allow));
        assert!(matches!(edit(&wt2, "sid-w2", wt2.join("src/b.rs")), RouteOutcome::Decided(ref d) if d.decision == DecisionKind::Allow));
        // Cross-worker edit & pending task edit MUST deny
        assert!(matches!(edit(&wt1, "sid-w1", wt1.join("src/b.rs")), RouteOutcome::Decided(ref d) if d.decision == DecisionKind::Deny));
        assert!(matches!(edit(&wt1, "sid-w1", wt1.join("src/c.rs")), RouteOutcome::Decided(ref d) if d.decision == DecisionKind::Deny));
        // Main workspace (workspace_root == state_root) STILL blocks Multiple [~]
        assert!(matches!(edit(&state_root, "sid-main", state_root.join("src/a.rs")), RouteOutcome::Decided(ref d) if d.decision == DecisionKind::Deny && d.reason.as_deref().unwrap_or("").contains("Multiple [~]")));
        let _ = fs::remove_dir_all(&tmp);
    }
}

