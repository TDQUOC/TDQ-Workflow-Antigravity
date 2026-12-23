//! StopStreak / Stop Hybrid Router in pure Rust (AGY-Native v2.0.0).
//! Closes turns and allows immediately when idle/terminal/no-request or non-deep lane.

use crate::protocol::{GuidanceRepo, HookDecision, HookPayload};
use crate::storage::{
    effective_phase, mark_turn_closed, queue_pending_reminder, read_plan_tick_state,
    read_tdq_state, read_turn_rows, record_stop_streak, today_log_rel_for_state, TdqState,
};
use crate::RouteOutcome;
use std::fs;
use std::path::Path;

const MAX_UNFINISHED_CHARS: usize = 300;
const MAX_CULPRIT_CHARS: usize = 60;

const TERMINAL_STOP_REASONS: &[&str] = &[
    "USER_CANCELED",
    "CANCELLED",
    "CANCELED",
    "ABORTED",
    "TIMEOUT",
    "ERROR",
    "INTERRUPTED",
];

fn is_terminal_stop(payload: &HookPayload) -> bool {
    let reason = payload.termination_reason.as_deref().unwrap_or("");
    TERMINAL_STOP_REASONS
        .iter()
        .any(|r| r.eq_ignore_ascii_case(reason))
}

/// Return true when an observed edit path belongs to exempt workflow/scratch/parent paths.
pub fn is_exempt_edit_path(raw: &str) -> bool {
    let norm = raw.trim().replace('\\', "/");
    let clean = norm.trim_start_matches("./");
    if clean.is_empty() || clean == ".." || clean.starts_with("../") {
        return true;
    }
    let low = clean.to_ascii_lowercase();
    if low.ends_with(".tmp") || low.ends_with(".lock") {
        return true;
    }
    const ROOT_PREFIXES: &[&str] = &[
        "docs/workinglog",
        "docs/.staging",
        "docs/tdq/",
        "graphify-out/",
    ];
    ROOT_PREFIXES.iter().any(|p| low.starts_with(p))
        || low.contains("/.staging")
        || low.starts_with(".tdq-runtime/")
        || low.contains("/.tdq-runtime/")
}

fn is_outside_workspace_abs(raw: &str, workspace_root: &Path) -> bool {
    let p = Path::new(raw.trim());
    if !p.is_absolute() {
        return false;
    }
    let norm_p = raw.trim().replace('\\', "/");
    let norm_ws = workspace_root.to_string_lossy().replace('\\', "/");
    if cfg!(windows) {
        let lp = norm_p.to_ascii_lowercase();
        let lw = format!("{}/", norm_ws.trim_end_matches('/').to_ascii_lowercase());
        !lp.starts_with(&lw) && lp != norm_ws.trim_end_matches('/').to_ascii_lowercase()
    } else {
        let rw = norm_ws.trim_end_matches('/');
        !norm_p.starts_with(&format!("{}/", rw)) && norm_p != rw
    }
}

fn extract_task_hint_line(line: &str) -> Option<(char, String)> {
    let trimmed = line.trim_start();
    let rest = trimmed.strip_prefix("- [")?;
    let bytes = rest.as_bytes();
    if bytes.len() < 4 || bytes[1] != b']' || bytes[2] != b' ' {
        return None;
    }
    let mark = bytes[0] as char;
    if mark != '~' && mark != ' ' {
        return None;
    }
    let after = rest[3..].trim_start();
    let bold_rest = after.strip_prefix("**")?;
    let end_bold = bold_rest.find("**")?;
    let task_code = bold_rest[..end_bold].trim();
    if task_code.is_empty() {
        return None;
    }
    let hint = match line.rsplit_once("— Test:") {
        Some((_, test_part)) if !test_part.trim().is_empty() => {
            let trunc: String = test_part.trim().chars().take(40).collect();
            format!("{} Test: {}", task_code, trunc)
        }
        _ => task_code.to_string(),
    };
    Some((mark, hint))
}

fn next_open_task_hint(workspace_root: &Path, state: &TdqState) -> Option<String> {
    let plan_rel = state.plan_file.as_deref()?.trim();
    if plan_rel.is_empty() {
        return None;
    }
    let full = if Path::new(plan_rel).is_absolute() {
        Path::new(plan_rel).to_path_buf()
    } else {
        workspace_root.join(plan_rel)
    };
    let content = fs::read_to_string(full).ok()?;
    let mut first_open: Option<String> = None;
    for line in content.lines() {
        if let Some((mark, hint)) = extract_task_hint_line(line) {
            if mark == '~' {
                return Some(hint);
            }
            if first_open.is_none() {
                first_open = Some(hint);
            }
        }
    }
    first_open
}

fn evaluate_open_plan_stop_with_sid(workspace_root: &Path, sid: Option<&str>) -> HookDecision {
    let Some(state) = read_tdq_state(workspace_root) else {
        return HookDecision::allow();
    };
    let paused = state
        .implement_pause
        .as_ref()
        .map(|v| !v.is_null() && v.as_str() != Some(""))
        .unwrap_or(false);
    if effective_phase(&state) != "implement" || paused {
        return HookDecision::allow();
    }
    let tick = read_plan_tick_state(workspace_root, &state);
    let open_count = tick.total.saturating_sub(tick.done_count);
    if !tick.exists || open_count == 0 || tick.dispatched_count > 0 {
        return HookDecision::allow();
    }
    let next_step = match next_open_task_hint(workspace_root, &state) {
        Some(t) => format!(" Next: {}; read plan and check tool/receipt before retry.", t),
        None => String::new(),
    };
    let dem = record_stop_streak(workspace_root, &tick.sha);
    if dem > 2 {
        if let Some(s) = sid {
            let stuck_msg = format!(
                "{} open task(s).{} Finish plan or declare a genuine blocker with `tdq_state.py pause --loai <kind> --ly-do \"<why>\"`.",
                open_count, next_step
            );
            let _ = queue_pending_reminder(workspace_root, s, "UNFINISHED", &stuck_msg);
        }
        return HookDecision::allow();
    }
    let full = format!(
        "[TDQ:UNFINISHED] {} open task(s). Keep working to the approved spec: mark [~], test, mark [x]. Small drift → `lech add`, continue; only true blockers → `tdq_state.py pause --loai <kind> --ly-do \"<why>\"`.{}",
        open_count, next_step
    );
    let capped: String = full.chars().take(MAX_UNFINISHED_CHARS).collect();
    let detail = capped.strip_prefix("[TDQ:UNFINISHED] ").unwrap_or(&capped);
    HookDecision::continue_run(GuidanceRepo::format_4part_card("UNFINISHED", detail))
}

/// Evaluate pure-Rust Stop plan streak (also used by unit checks).
pub fn evaluate_open_plan_stop(workspace_root: &Path) -> HookDecision {
    evaluate_open_plan_stop_with_sid(workspace_root, None)
}

fn detect_unlogged_edit_block(
    rows: &[serde_json::Value],
    workspace_root: &Path,
    state: Option<&TdqState>,
    payload: &HookPayload,
) -> Option<RouteOutcome> {
    let first_culprit = rows.iter().find_map(|r| {
        if r.get("kind").and_then(|v| v.as_str()) == Some("observe")
            && r.get("event").and_then(|v| v.as_str()) == Some("edit")
        {
            let p = r.get("path").and_then(|v| v.as_str()).unwrap_or("");
            if !p.is_empty() && !is_exempt_edit_path(p) && !is_outside_workspace_abs(p, workspace_root) {
                return Some(p.chars().take(MAX_CULPRIT_CHARS).collect::<String>());
            }
        }
        None
    })?;
    let has_log_written = rows.iter().any(|r| {
        r.get("kind").and_then(|v| v.as_str()) == Some("observe")
            && r.get("event").and_then(|v| v.as_str()) == Some("log_written")
    });
    if has_log_written {
        return None;
    }
    let log_rel = today_log_rel_for_state(state);
    if payload.continuation_active == Some(true) || workspace_root.join(&log_rel).is_file() {
        return Some(RouteOutcome::DelegatePython);
    }
    let detail = format!(
        "Repo changed ({}), {} not appended. Run `tdq_finish.py --files <file> --log \"<summary>\"`, no hand Edit. Then reprint the last chat block VERBATIM (question + options + the ➤ line), no summarising.",
        first_culprit, log_rel
    );
    Some(RouteOutcome::Decided(HookDecision::continue_run(
        GuidanceRepo::format_4part_card("LOG", &detail),
    )))
}

fn has_main_turn_start(workspace_root: &Path, sid: &str) -> bool {
    let path = workspace_root.join("docs").join("tdq").join(".tdq-turn.jsonl");
    let Ok(content) = fs::read_to_string(path) else {
        return false;
    };
    content.lines().any(|ln| {
        let Ok(v) = serde_json::from_str::<serde_json::Value>(ln.trim()) else {
            return false;
        };
        v.get("kind").and_then(|k| k.as_str()) == Some("turn_start")
            && (sid.is_empty() || v.get("session").and_then(|s| s.as_str()) == Some(sid))
    })
}

fn handle_stop_streak_with_root(
    payload: &HookPayload,
    workspace_root: &Path,
    state_root: &Path,
) -> RouteOutcome {
    let sid = payload.canonical_session_id();
    if is_terminal_stop(payload) {
        flush_stranded_analyze_wait(state_root, &sid);
        mark_turn_closed(state_root, &sid);
        return RouteOutcome::Decided(HookDecision::allow());
    }
    if crate::events::pre_tool_use::detect_subagent_role(payload, state_root, &sid).is_some()
        || workspace_root.to_string_lossy().contains(".tdq-worktrees")
    {
        return RouteOutcome::DelegatePython;
    }
    let state = read_tdq_state(state_root);
    let active_req = state
        .as_ref()
        .and_then(|s| s.active_request.as_deref())
        .map(str::trim)
        .unwrap_or("");
    let phase = state.as_ref().map(effective_phase).unwrap_or("idle");
    if !active_req.is_empty() && phase == "analyze" {
        if has_interactive_stop_turn(payload) {
            record_analyze_chat_turn(state_root, &sid, active_req);
        }
    } else {
        flush_stranded_analyze_wait(state_root, &sid);
    }
    if active_req.is_empty() || phase == "idle" {
        mark_turn_closed(state_root, &sid);
        return RouteOutcome::Decided(HookDecision::allow());
    }
    if payload.continuation_active == Some(true) {
        let decision = evaluate_open_plan_stop_with_sid(state_root, Some(&sid));
        if decision.decision == crate::protocol::DecisionKind::Allow {
            mark_turn_closed(state_root, &sid);
        }
        return RouteOutcome::Decided(decision);
    }
    if matches!(phase, "report" | "qc") {
        return RouteOutcome::DelegatePython;
    }
    stop_streak_non_cont_tail(payload, state_root, &sid, state.as_ref())
}

fn stop_streak_non_cont_tail(
    payload: &HookPayload,
    state_root: &Path,
    sid: &str,
    state: Option<&TdqState>,
) -> RouteOutcome {
    let rows = read_turn_rows(state_root, sid);
    if let Some(outcome) = detect_unlogged_edit_block(&rows, state_root, state, payload) {
        return outcome;
    }
    let has_turn_start = rows
        .iter()
        .any(|r| r.get("kind").and_then(|v| v.as_str()) == Some("turn_start"))
        || has_main_turn_start(state_root, sid);
    if !has_turn_start
        && !rows
            .iter()
            .any(|r| r.get("kind").and_then(|v| v.as_str()) == Some("remind"))
    {
        let decision = evaluate_open_plan_stop_with_sid(state_root, Some(sid));
        if decision.decision == crate::protocol::DecisionKind::Allow {
            mark_turn_closed(state_root, sid);
        }
        return RouteOutcome::Decided(decision);
    }
    RouteOutcome::DelegatePython
}

/// Hybrid Stop entrypoint: routes subagents to Python SubagentStop; allows terminal/idle leader.
pub fn handle_stop_streak(payload: &HookPayload, workspace_root: &Path) -> RouteOutcome {
    let state_root = crate::events::pre_tool_use::resolve_state_root(workspace_root);
    handle_stop_streak_with_root(payload, workspace_root, &state_root)
}

fn is_deep_paused(state: &TdqState) -> bool {
    match state.implement_pause.as_ref() {
        Some(serde_json::Value::Object(map)) => !map.is_empty(),
        Some(serde_json::Value::String(s)) => !s.trim().is_empty(),
        Some(serde_json::Value::Bool(b)) => *b,
        Some(serde_json::Value::Null) | None => false,
        Some(_) => true,
    }
}

fn extract_value_text(val: &serde_json::Value) -> Option<String> {
    match val {
        serde_json::Value::String(s) if !s.trim().is_empty() => Some(s.clone()),
        serde_json::Value::Array(arr) => {
            let parts: Vec<String> = arr.iter().filter_map(extract_value_text).collect();
            (!parts.is_empty()).then(|| parts.join("\n"))
        }
        serde_json::Value::Object(map) => {
            for k in [
                "response",
                "modified_response",
                "text",
                "content",
                "message",
                "markdown",
                "parts",
            ] {
                if let Some(t) = map.get(k).and_then(extract_value_text) {
                    return Some(t);
                }
            }
            map.get("result")
                .filter(|v| v.is_object())
                .and_then(extract_value_text)
        }
        _ => None,
    }
}

fn has_non_empty_tool_calls(v: &serde_json::Value) -> bool {
    v.get("tool_calls")
        .or_else(|| v.get("toolCalls"))
        .and_then(|c| c.as_array())
        .is_some_and(|arr| !arr.is_empty())
}

fn classify_transcript_line(v: &serde_json::Value) -> Option<Option<String>> {
    let etype = v.get("type").and_then(|t| t.as_str()).unwrap_or("");
    let role = v
        .get("role")
        .or_else(|| v.get("author"))
        .and_then(|r| r.as_str())
        .unwrap_or("");
    let source = v.get("source").and_then(|s| s.as_str()).unwrap_or("");
    if role.eq_ignore_ascii_case("user")
        || role.eq_ignore_ascii_case("human")
        || etype.eq_ignore_ascii_case("USER_INPUT")
        || etype.eq_ignore_ascii_case("TOOL_RESPONSE")
        || source.eq_ignore_ascii_case("USER_EXPLICIT")
        || source.eq_ignore_ascii_case("USER")
    {
        return Some(None);
    }
    if etype.eq_ignore_ascii_case("PLANNER_RESPONSE") {
        if !source.eq_ignore_ascii_case("MODEL") || has_non_empty_tool_calls(v) {
            return Some(None);
        }
        return Some(extract_value_text(v));
    }
    if role.eq_ignore_ascii_case("assistant") || role.eq_ignore_ascii_case("model") {
        if has_non_empty_tool_calls(v) {
            return Some(None);
        }
        if let Some(txt) = extract_value_text(v) {
            return Some(Some(txt));
        }
    }
    None
}

fn read_transcript_last_assistant_text(path_str: &str) -> Option<String> {
    use std::io::{Read, Seek, SeekFrom};
    let mut f = fs::File::open(path_str.trim()).ok()?;
    let len = f.metadata().ok()?.len();
    let start = len.saturating_sub(65_536);
    let _ = f.seek(SeekFrom::Start(start));
    let mut buf = Vec::new();
    let _ = f.read_to_end(&mut buf);
    let text = String::from_utf8_lossy(&buf);
    for line in text.lines().rev() {
        let Ok(v) = serde_json::from_str::<serde_json::Value>(line.trim()) else {
            continue;
        };
        if let Some(outcome) = classify_transcript_line(&v) {
            return outcome;
        }
    }
    None
}

fn strip_urls_for_question_check(text: &str) -> String {
    text.split_whitespace()
        .filter(|tok| {
            let low = tok.trim_start_matches(['(', '[', '<', '"', '\'']).to_ascii_lowercase();
            !(low.starts_with("http://") || low.starts_with("https://"))
        })
        .collect::<Vec<_>>()
        .join(" ")
}

fn has_markdown_table(text: &str) -> bool {
    let mut pipe_rows = 0usize;
    let mut has_sep = false;
    for line in text.lines() {
        let t = line.trim();
        if t.starts_with('|') && t.matches('|').count() >= 2 {
            pipe_rows += 1;
            let inner = t.trim_matches('|').trim();
            if !inner.is_empty() && inner.chars().all(|c| matches!(c, '-' | ':' | '|' | ' ')) {
                has_sep = true;
            }
        }
    }
    pipe_rows >= 2 || (pipe_rows >= 1 && has_sep)
}

fn text_is_discovery_turn(text: &str) -> bool {
    let trimmed = text.trim();
    if trimmed.is_empty() {
        return false;
    }
    if trimmed.contains('➤') || has_markdown_table(trimmed) {
        return true;
    }
    let low = trimmed.to_ascii_lowercase();
    if low.starts_with("b3 ") || low.contains("summary & table") || low.contains("bucket") {
        return true;
    }
    let no_urls = strip_urls_for_question_check(trimmed);
    no_urls.contains('?') || no_urls.contains('？')
}

fn has_interactive_stop_turn(payload: &HookPayload) -> bool {
    if payload.continuation_active == Some(true)
        || payload.extra.get("internal").and_then(|v| v.as_bool()) == Some(true)
        || payload
            .termination_reason
            .as_deref()
            .is_some_and(|r| r.to_ascii_uppercase().contains("TOOL_USE"))
    {
        return false;
    }
    const TEXT_KEYS: &[&str] = &[
        "last_assistant_message",
        "lastAssistantMessage",
        "assistant_message",
        "assistantMessage",
        "assistant_response",
        "assistantResponse",
        "response",
    ];
    for k in TEXT_KEYS {
        if let Some(txt) = payload.extra.get(*k).and_then(extract_value_text) {
            return text_is_discovery_turn(&txt);
        }
    }
    if let Some(msg) = payload.notification_message.as_deref().filter(|s| !s.trim().is_empty()) {
        return text_is_discovery_turn(msg);
    }
    payload
        .transcript_path
        .as_deref()
        .and_then(read_transcript_last_assistant_text)
        .is_some_and(|t| text_is_discovery_turn(&t))
}

fn flush_wait_into_meta(meta: &mut crate::storage::TurnMeta) -> bool {
    let Some(stop_ts) = meta.last_analyze_stop_ts.take() else {
        return false;
    };
    if let (Some(stop_ep), Some(now_ep)) = (
        crate::storage::parse_iso_utc_epoch(&stop_ts),
        crate::storage::parse_iso_utc_epoch(&crate::storage::now_iso_utc()),
    ) {
        let delta = now_ep.saturating_sub(stop_ep) as f64;
        meta.analyze_chat_wait_sec += delta;
    }
    true
}

/// Flush stranded `last_analyze_stop_ts` into `analyze_chat_wait_sec` outside `PreToolUse`.
pub(crate) fn flush_stranded_analyze_wait(state_root: &Path, sid: &str) {
    let Some(mut meta) = crate::storage::read_turn_meta(state_root, sid) else {
        return;
    };
    if flush_wait_into_meta(&mut meta) {
        let _ = crate::storage::write_turn_meta(state_root, sid, &meta);
    }
}

fn sanitize_slug_part(raw: &str) -> String {
    let out: String = raw
        .trim()
        .chars()
        .map(|c| if c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-') { c } else { '_' })
        .collect();
    if out.is_empty() { "empty".to_string() } else { out }
}

fn slug_archive_path(state_root: &Path, req: &str, sid: &str) -> std::path::PathBuf {
    state_root
        .join("docs")
        .join("tdq")
        .join(".tdq-runtime")
        .join(format!(
            "turn-meta-slug-{}--{}.json",
            sanitize_slug_part(req),
            sanitize_slug_part(sid)
        ))
}

fn archive_and_restore_slug_meta(
    state_root: &Path,
    sid: &str,
    req: &str,
    meta: &mut crate::storage::TurnMeta,
) {
    if let Some(old_req) = meta.analyze_request_slug.clone().filter(|s| !s.trim().is_empty()) {
        flush_wait_into_meta(meta);
        if meta.analyze_chat_turns > 0 || meta.analyze_chat_wait_sec > 0.0 {
            let arc = crate::storage::TurnMeta {
                analyze_request_slug: Some(old_req.clone()),
                analyze_chat_turns: meta.analyze_chat_turns,
                analyze_chat_wait_sec: meta.analyze_chat_wait_sec,
                ..Default::default()
            };
            let arc_path = slug_archive_path(state_root, &old_req, sid);
            if let Some(parent) = arc_path.parent() {
                let _ = fs::create_dir_all(parent);
            }
            if let Ok(json_str) = serde_json::to_string_pretty(&arc) {
                let _ = fs::write(&arc_path, json_str);
            }
        }
    }
    meta.analyze_chat_turns = 0;
    meta.analyze_chat_wait_sec = 0.0;
    meta.last_analyze_stop_ts = None;
    let cur_arc = slug_archive_path(state_root, req, sid);
    if let Ok(raw) = fs::read_to_string(&cur_arc) {
        if let Ok(prev) = serde_json::from_str::<crate::storage::TurnMeta>(&raw) {
            meta.analyze_chat_turns = prev.analyze_chat_turns;
            meta.analyze_chat_wait_sec = prev.analyze_chat_wait_sec;
            let _ = fs::remove_file(&cur_arc);
        }
    }
    meta.analyze_request_slug = Some(req.to_string());
}

fn record_analyze_chat_turn(state_root: &Path, sid: &str, req: &str) {
    let mut meta = crate::storage::read_turn_meta(state_root, sid).unwrap_or_default();
    if meta.analyze_request_slug.as_deref() != Some(req) {
        archive_and_restore_slug_meta(state_root, sid, req, &mut meta);
    } else {
        flush_wait_into_meta(&mut meta);
    }
    meta.analyze_chat_turns = meta.analyze_chat_turns.saturating_add(1);
    meta.last_analyze_stop_ts = Some(crate::storage::now_iso_utc());
    let _ = crate::storage::write_turn_meta(state_root, sid, &meta);
}

fn resolve_plan_path_for_state(state_root: &Path, state: &TdqState) -> Option<std::path::PathBuf> {
    let rel = state.plan_file.as_deref().map(str::trim).filter(|s| !s.is_empty());
    let p = match rel {
        Some(r) => std::path::PathBuf::from(r),
        None => {
            let req = state.active_request.as_deref().map(str::trim).filter(|s| !s.is_empty())?;
            std::path::PathBuf::from("docs/tdq/plan").join(format!("{}.md", req))
        }
    };
    Some(if p.is_absolute() { p } else { state_root.join(p) })
}

fn has_dispatched_dod_q(state_root: &Path, state: &TdqState) -> bool {
    let Some(plan_path) = resolve_plan_path_for_state(state_root, state) else {
        return false;
    };
    let Ok(content) = fs::read_to_string(plan_path) else {
        return false;
    };
    content
        .lines()
        .any(|ln| crate::storage::parse_dod_q_checkbox(ln) == Some('>'))
}

fn tool_calls_contain_swarm_wait(val: &serde_json::Value) -> bool {
    match val {
        serde_json::Value::String(s) => s.trim().eq_ignore_ascii_case("swarm_wait"),
        serde_json::Value::Array(arr) => arr.iter().any(tool_calls_contain_swarm_wait),
        serde_json::Value::Object(map) => ["name", "tool_name", "toolName", "tool"]
            .iter()
            .any(|k| map.get(*k).and_then(|v| v.as_str()).is_some_and(|s| s.trim() == "swarm_wait")),
        _ => false,
    }
}

fn transcript_tail_is_swarm_wait(path_str: &str) -> bool {
    use std::io::{Read, Seek, SeekFrom};
    let Ok(mut f) = fs::File::open(path_str.trim()) else {
        return false;
    };
    let Ok(meta) = f.metadata() else { return false };
    let _ = f.seek(SeekFrom::Start(meta.len().saturating_sub(8_192)));
    let mut buf = Vec::new();
    let _ = f.read_to_end(&mut buf);
    let tail = String::from_utf8_lossy(&buf);
    tail.lines()
        .rev()
        .find(|l| !l.trim().is_empty())
        .is_some_and(|last| last.contains("\"swarm_wait\"") || last.contains("swarm_wait"))
}

fn is_swarm_wait_stop(payload: &HookPayload) -> bool {
    const KEYS: &[&str] = &[
        "tool_name",
        "toolName",
        "last_tool",
        "lastTool",
        "last_tool_name",
        "lastToolName",
        "pending_tool",
        "pendingTool",
        "action",
        "tool_calls",
        "toolCalls",
    ];
    if KEYS.iter().any(|k| payload.extra.get(*k).is_some_and(tool_calls_contain_swarm_wait)) {
        return true;
    }
    payload
        .transcript_path
        .as_deref()
        .is_some_and(transcript_tail_is_swarm_wait)
}

fn swarm_plan_is_active(plan_path: &Path) -> bool {
    let Ok(raw) = fs::read_to_string(plan_path) else {
        return false;
    };
    let Ok(v) = serde_json::from_str::<serde_json::Value>(&raw) else {
        return !raw.trim().is_empty();
    };
    if v.get("status")
        .and_then(|s| s.as_str())
        .is_some_and(|s| matches!(s, "done" | "completed" | "closed"))
    {
        return false;
    }
    for key in ["members", "workers", "roster"] {
        if let Some(arr) = v.get(key).and_then(|x| x.as_array()) {
            if !arr.is_empty() {
                return arr.iter().any(|m| {
                    m.get("state")
                        .or_else(|| m.get("status"))
                        .and_then(|s| s.as_str())
                        != Some("killed")
                });
            }
        }
    }
    true
}

fn has_active_swarm_board(sid: &str) -> bool {
    if sid.is_empty() || sid == "default" {
        return false;
    }
    let Some(brain_root) = crate::events::pre_tool_use::resolve_brain_root() else {
        return false;
    };
    let plan_path = brain_root
        .join(sid)
        .join(".system_generated")
        .join("swarm")
        .join("plan.json");
    plan_path.is_file() && swarm_plan_is_active(&plan_path)
}

fn handle_stop_deep_only(payload: &HookPayload, workspace_root: &Path) -> RouteOutcome {
    let state_root = crate::events::pre_tool_use::resolve_state_root(workspace_root);
    let sid = payload.canonical_session_id();
    if is_terminal_stop(payload) {
        flush_stranded_analyze_wait(&state_root, &sid);
        return RouteOutcome::Decided(HookDecision::empty_json());
    }
    if crate::events::pre_tool_use::detect_subagent_role(payload, &state_root, &sid).is_some() {
        return RouteOutcome::Decided(HookDecision::empty_json());
    }
    let Some(state) = read_tdq_state(&state_root) else {
        flush_stranded_analyze_wait(&state_root, &sid);
        return RouteOutcome::Decided(HookDecision::empty_json());
    };
    let req = state.active_request.as_deref().map(str::trim).unwrap_or("");
    let phase = effective_phase(&state);
    if !req.is_empty() && phase == "analyze" {
        if has_interactive_stop_turn(payload) {
            record_analyze_chat_turn(&state_root, &sid, req);
        }
        return RouteOutcome::Decided(HookDecision::empty_json());
    }
    flush_stranded_analyze_wait(&state_root, &sid);
    if req.is_empty() || phase == "idle" || !matches!(phase, "implement" | "qc") || is_deep_paused(&state) {
        return RouteOutcome::Decided(HookDecision::empty_json());
    }
    evaluate_deep_only_open_plan(payload, &state_root, &state, &sid, phase)
}

fn evaluate_deep_only_open_plan(
    payload: &HookPayload,
    state_root: &Path,
    state: &TdqState,
    sid: &str,
    phase: &str,
) -> RouteOutcome {
    let tick = read_plan_tick_state(state_root, state);
    let open_count = if phase == "qc" {
        tick.total.saturating_sub(tick.done_count) + tick.dod_total.saturating_sub(tick.dod_done_count)
    } else {
        tick.total.saturating_sub(tick.done_count)
    };
    let has_in_flight = tick.dispatched_count > 0
        || has_dispatched_dod_q(state_root, state)
        || is_swarm_wait_stop(payload)
        || has_active_swarm_board(sid);
    if !tick.exists || open_count == 0 || has_in_flight {
        return RouteOutcome::Decided(HookDecision::empty_json());
    }
    let streak = record_stop_streak(state_root, &tick.sha);
    if streak > 2 {
        return RouteOutcome::Decided(HookDecision::empty_json());
    }
    let next_step = match next_open_task_hint(state_root, state) {
        Some(t) => format!(" Next: {}.", t),
        None => String::new(),
    };
    let msg = format!(
        "[TDQ:UNFINISHED] {} open task(s) remain in active Deep plan.{} Finish and tick [x]; small drift -> `lech add`; true blocker -> `tdq_state.py pause --loai (mat-truy-cap|pha-huy|dau-vao-user|tran-qc)`.",
        open_count, next_step
    );
    RouteOutcome::Decided(HookDecision::continue_run(msg))
}

/// Handle `Stop` with host awareness (`Claude`/`Codex` return deterministic Rust outcomes).
pub fn handle_stop_streak_for_host(
    payload: &HookPayload,
    workspace_root: &Path,
    host: crate::protocol::HostKind,
    deep_only: bool,
) -> RouteOutcome {
    let out = handle_stop_streak_v2(payload, workspace_root, deep_only);
    if host != crate::protocol::HostKind::Agy && matches!(out, RouteOutcome::DelegatePython) {
        return RouteOutcome::Decided(HookDecision::empty_json());
    }
    out
}

/// Handle `Stop` with AGY-Native v2 `--deep-only` O(1) mode (max 2 consecutive stops).
pub fn handle_stop_streak_v2(
    payload: &HookPayload,
    workspace_root: &Path,
    deep_only: bool,
) -> RouteOutcome {
    if deep_only {
        return handle_stop_deep_only(payload, workspace_root);
    }
    handle_stop_streak(payload, workspace_root)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::events::post_tool_use::handle_post_tool_use;
    use crate::protocol::DecisionKind;
    use serde_json::json;
    use std::fs;

    #[test]
    fn test_stop_deep_only_o1_and_max_one_streak() {
        let tmp = std::env::temp_dir().join(format!("tdq_stop_deep_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs/tdq/plan")).unwrap();
        let p = HookPayload::default();

        // Missing state.json -> {}
        assert_eq!(
            handle_stop_streak_v2(&p, &tmp, true),
            RouteOutcome::Decided(HookDecision::empty_json())
        );

        // Idle -> {}
        fs::write(
            tmp.join("docs/tdq/state.json"),
            r#"{"active_request":null,"phase":"idle"}"#,
        )
        .unwrap();
        assert_eq!(
            handle_stop_streak_v2(&p, &tmp, true),
            RouteOutcome::Decided(HookDecision::empty_json())
        );

        // Active Deep Path with open task -> streak 1 & 2 Continue, streak 3 Empty ({})
        fs::write(
            tmp.join("docs/tdq/state.json"),
            r#"{"active_request":"req-d","lane":"full","phase":"implement","plan_file":"docs/tdq/plan/req-d.md"}"#,
        )
        .unwrap();
        fs::write(
            tmp.join("docs/tdq/plan/req-d.md"),
            "- [~] **T1.1** active — Test: `cargo test`\n- [ ] **T1.2** todo\n",
        )
        .unwrap();
        for attempt in 1..=2 {
            match handle_stop_streak_v2(&p, &tmp, true) {
                RouteOutcome::Decided(d) => {
                    assert_eq!(d.decision, DecisionKind::Continue, "attempt {}", attempt);
                    let r = d.reason.as_deref().unwrap_or("");
                    assert!(r.contains("[TDQ:UNFINISHED]"), "{}", r);
                    assert!(r.contains("lech add"), "{}", r);
                    assert!(r.contains("pause --loai (mat-truy-cap|pha-huy|dau-vao-user|tran-qc)"), "{}", r);
                }
                RouteOutcome::DelegatePython => panic!("deep-only stop must stay in Rust O(1)"),
            }
        }
        // Third stop exceeds streak cap 2 -> {}
        assert_eq!(
            handle_stop_streak_v2(&p, &tmp, true),
            RouteOutcome::Decided(HookDecision::empty_json())
        );
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_post_tool_and_stop_hybrid_routes() {
        let tmp = std::env::temp_dir().join(format!("tdq_post_stop_test_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        let _ = fs::create_dir_all(tmp.join("docs").join("tdq").join("plan"));

        let post_payload = HookPayload {
            conversation_id: Some("sid-002".to_string()),
            tool_name: Some("read_file".to_string()),
            arguments: Some(json!({ "Path": "C:/demo/file.txt" })),
            ..Default::default()
        };
        let p_res = handle_post_tool_use(&post_payload, &tmp);
        assert_eq!(p_res.to_json_string(), "{}");
        assert!(
            !tmp.join("docs").join("tdq").join(".tdq-read.jsonl").is_file(),
            "PostToolUse(read_file) must not write obsolete .tdq-read.jsonl schema"
        );
        let lsp_post = HookPayload {
            conversation_id: Some("sid-002".to_string()),
            tool_name: Some("mcp__lsp__find_symbol".to_string()),
            arguments: Some(json!({ "query": "handle_pre_tool_use" })),
            ..Default::default()
        };
        assert_eq!(handle_post_tool_use(&lsp_post, &tmp).to_json_string(), "{}");
        assert!(tmp
            .join("docs")
            .join("tdq")
            .join(".tdq-search.jsonl")
            .is_file());

        let stop_idle = HookPayload {
            conversation_id: Some("sid-002".to_string()),
            ..Default::default()
        };
        assert!(
            matches!(handle_stop_streak(&stop_idle, &tmp), RouteOutcome::Decided(d) if d.decision == DecisionKind::Allow)
        );

        fs::write(
            tmp.join("docs").join("tdq").join("state.json"),
            r#"{"active_request":"req1","phase":"implement","lane":"full","plan_file":"docs/tdq/plan/req1.md"}"#,
        )
        .unwrap();
        fs::write(
            tmp.join("docs").join("tdq").join("plan").join("req1.md"),
            "- [>] **T1.1** delegated — Test: `x`\n- [ ] **T1.2** todo — Test: `x`\n",
        )
        .unwrap();
        assert!(matches!(
            handle_stop_streak(&stop_idle, &tmp),
            RouteOutcome::Decided(d) if d.decision == DecisionKind::Allow
        ));
        // Dispatched `[>]` task counts as active progress and does not UNFINISHED-block
        assert_eq!(evaluate_open_plan_stop(&tmp).decision, DecisionKind::Allow);

        // Active without `[>]`: streak 1, 2 -> Continue ("UNFINISHED"), streak 3 -> Allow
        fs::write(
            tmp.join("docs").join("tdq").join("plan").join("req1.md"),
            "- [~] **T1.1** active — Test: `x`\n- [ ] **T1.2** todo — Test: `x`\n",
        )
        .unwrap();
        let active_res = handle_stop_streak(&stop_idle, &tmp);
        assert!(matches!(
            active_res,
            RouteOutcome::Decided(ref d) if d.decision == DecisionKind::Continue
        ));
        let stop_hook_active = HookPayload {
            conversation_id: Some("sid-002".to_string()),
            continuation_active: Some(true),
            ..Default::default()
        };
        // Streak 2 with continuationActive=True still enforces UNFINISHED (SH3 parity), streak 3 -> Allow + turn_closed
        assert!(matches!(
            handle_stop_streak(&stop_hook_active, &tmp),
            RouteOutcome::Decided(d) if d.decision == DecisionKind::Continue
        ));
        let open_meta = crate::storage::TurnMeta {
            last_user_sig: "ui:2".to_string(),
            turn_closed: false,
            ..Default::default()
        };
        assert!(crate::storage::write_turn_meta(&tmp, "sid-002", &open_meta).is_ok());
        assert!(matches!(
            handle_stop_streak(&stop_hook_active, &tmp),
            RouteOutcome::Decided(d) if d.decision == DecisionKind::Allow
        ));
        assert!(crate::storage::read_turn_meta(&tmp, "sid-002").unwrap().turn_closed);

        let sub_stop = HookPayload {
            conversation_id: Some("sub-001".to_string()),
            agent_type: Some("tdq-implementer".to_string()),
            ..Default::default()
        };
        assert!(matches!(
            handle_stop_streak(&sub_stop, &tmp),
            RouteOutcome::DelegatePython
        ));

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_ev008_parent_paths_exempt_and_stop_delegates_without_turn_start() {
        let tmp = std::env::temp_dir().join(format!("tdq_ev008_stop_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs").join("tdq")).unwrap();
        let today_log = crate::storage::today_log_rel_for_state(None);
        let log_path = tmp.join(&today_log);
        fs::create_dir_all(log_path.parent().unwrap()).unwrap();
        fs::write(&log_path, "## 02:00 — log written\n").unwrap();
        fs::write(
            tmp.join("docs").join("tdq").join("state.json"),
            r#"{"active_request":"req-ev8","phase":"spec","lane":"full"}"#,
        )
        .unwrap();

        assert!(is_exempt_edit_path("../outside/scratch.py"));
        assert!(is_exempt_edit_path("..\\..\\Users\\admin\\.gemini\\scratch.md"));
        assert!(!is_exempt_edit_path("hooks/rust/tdq-dispatch/src/main.rs"));

        let sid = "ev8-no-turn-start";
        crate::storage::append_turn_row(
            &tmp,
            sid,
            &serde_json::json!({
                "ts": "2026-11-29T02:00:00Z",
                "kind": "observe",
                "event": "edit",
                "session": sid,
                "path": "hooks/hooks.json"
            }),
        );
        let stop_payload = HookPayload {
            conversation_id: Some(sid.to_string()),
            ..Default::default()
        };
        assert!(matches!(
            handle_stop_streak(&stop_payload, &tmp),
            RouteOutcome::DelegatePython
        ));

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_stop_deep_only_exempts_subagents_and_in_flight_tasks() {
        let tmp = std::env::temp_dir().join(format!("tdq_stop_sub_exempt_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs").join("tdq").join("plan")).unwrap();
        fs::write(
            tmp.join("docs").join("tdq").join("state.json"),
            r#"{"active_request":"req-sub","phase":"implement","lane":"full","implement_mode":"subagent","plan_file":"docs/tdq/plan/req-sub.md"}"#,
        )
        .unwrap();
        fs::write(
            tmp.join("docs").join("tdq").join("plan").join("req-sub.md"),
            "- [ ] **T1.1** open task\n- [ ] **T1.2** second task\n",
        )
        .unwrap();

        let reviewer_stop = HookPayload {
            conversation_id: Some("rev-stop-1".to_string()),
            agent_type: Some("tdq-reviewer".to_string()),
            ..Default::default()
        };
        match handle_stop_streak_v2(&reviewer_stop, &tmp, true) {
            RouteOutcome::Decided(d) => assert_eq!(d.decision, DecisionKind::Empty),
            RouteOutcome::DelegatePython => panic!("unexpected delegation"),
        }

        // Parent turn on `[~]` (even implement_mode=subagent) must STILL be blocked; only `[>]` exempts
        fs::write(
            tmp.join("docs").join("tdq").join("plan").join("req-sub.md"),
            "- [~] **T1.1** running locally\n- [ ] **T1.2** second task\n",
        )
        .unwrap();
        let parent_stop = HookPayload {
            conversation_id: Some("parent-wait-1".to_string()),
            ..Default::default()
        };
        match handle_stop_streak_v2(&parent_stop, &tmp, true) {
            RouteOutcome::Decided(d) => assert_eq!(d.decision, DecisionKind::Continue),
            RouteOutcome::DelegatePython => panic!("unexpected delegation"),
        }

        // True `[>]` dispatched subagent allows pausing to await wakeup
        fs::write(
            tmp.join("docs").join("tdq").join("plan").join("req-sub.md"),
            "- [>] **T1.1** dispatched to subagent\n- [ ] **T1.2** second task\n",
        )
        .unwrap();
        match handle_stop_streak_v2(&parent_stop, &tmp, true) {
            RouteOutcome::Decided(d) => assert_eq!(d.decision, DecisionKind::Empty),
            RouteOutcome::DelegatePython => panic!("unexpected delegation"),
        }

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_stop_deep_only_continuation_and_qc_dod_checkboxes() {
        let tmp = std::env::temp_dir().join(format!("tdq_stop_cont_qc_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs").join("tdq").join("plan")).unwrap();
        fs::write(
            tmp.join("docs").join("tdq").join("state.json"),
            r#"{"active_request":"req-cq","phase":"implement","lane":"full","plan_file":"docs/tdq/plan/req-cq.md"}"#,
        )
        .unwrap();
        fs::write(
            tmp.join("docs").join("tdq").join("plan").join("req-cq.md"),
            "- [ ] **T1.1** open\n- [ ] Q1 dod\n",
        )
        .unwrap();

        // continuation_active=true is STILL guarded up to streak <= 2
        let cont_p = HookPayload {
            conversation_id: Some("cont-1".to_string()),
            continuation_active: Some(true),
            ..Default::default()
        };
        for _ in 0..2 {
            assert!(matches!(
                handle_stop_streak_v2(&cont_p, &tmp, true),
                RouteOutcome::Decided(ref d) if d.decision == DecisionKind::Continue
            ));
        }
        assert_eq!(
            handle_stop_streak_v2(&cont_p, &tmp, true),
            RouteOutcome::Decided(HookDecision::empty_json())
        );

        // Terminal stop still allows immediately
        let term_p = HookPayload {
            termination_reason: Some("USER_CANCELED".to_string()),
            continuation_active: Some(true),
            ..Default::default()
        };
        assert_eq!(
            handle_stop_streak_v2(&term_p, &tmp, true),
            RouteOutcome::Decided(HookDecision::empty_json())
        );

        // Open Q1 does NOT block implement when all T* done, DOES block qc until all Q* are [x]
        crate::storage::reset_stop_streak(&tmp);
        fs::write(
            tmp.join("docs").join("tdq").join("plan").join("req-cq.md"),
            "- [x] **T1.1** done\n- [ ] Q1 unbolded\n- [ ] **Q2** bolded\n",
        )
        .unwrap();
        assert_eq!(
            handle_stop_streak_v2(&HookPayload::default(), &tmp, true),
            RouteOutcome::Decided(HookDecision::empty_json())
        );

        fs::write(
            tmp.join("docs").join("tdq").join("state.json"),
            r#"{"active_request":"req-cq","phase":"qc","lane":"full","plan_file":"docs/tdq/plan/req-cq.md"}"#,
        )
        .unwrap();
        assert!(matches!(
            handle_stop_streak_v2(&HookPayload::default(), &tmp, true),
            RouteOutcome::Decided(ref d) if d.decision == DecisionKind::Continue
                && d.reason.as_deref().unwrap_or("").contains("2 open task(s)")
        ));

        fs::write(
            tmp.join("docs").join("tdq").join("plan").join("req-cq.md"),
            "- [x] **T1.1** done\n- [x] Q1 unbolded\n- [x] **Q2** bolded\n",
        )
        .unwrap();
        assert_eq!(
            handle_stop_streak_v2(&HookPayload::default(), &tmp, true),
            RouteOutcome::Decided(HookDecision::empty_json())
        );

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_stop_analyze_ignores_bare_envelope_counts_assistant_message() {
        let tmp = std::env::temp_dir().join(format!("tdq_stop_m2_env_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs").join("tdq")).unwrap();
        fs::write(
            tmp.join("docs").join("tdq").join("state.json"),
            r#"{"active_request":"2026-12-15-0100-m2","phase":"analyze","lane":"full"}"#,
        )
        .unwrap();

        let mut extra = std::collections::HashMap::new();
        extra.insert("step_idx".to_string(), serde_json::json!(3));
        let envelope_only = HookPayload {
            conversation_id: Some("m2-env".to_string()),
            cwd: Some(tmp.to_string_lossy().into_owned()),
            transcript_path: Some("/tmp/transcript.jsonl".to_string()),
            trajectory_id: Some("traj-1".to_string()),
            termination_reason: Some("STOP_REASON_TOOL_USE".to_string()),
            extra,
            ..Default::default()
        };
        assert_eq!(
            handle_stop_streak_v2(&envelope_only, &tmp, true),
            RouteOutcome::Decided(HookDecision::empty_json())
        );
        assert!(crate::storage::read_turn_meta(&tmp, "m2-env").is_none());

        let mut real_extra = std::collections::HashMap::new();
        real_extra.insert(
            "last_assistant_message".to_string(),
            serde_json::json!("| Option | Tradeoff |\n|---|---|\n| A | Fast |"),
        );
        let real_turn = HookPayload {
            conversation_id: Some("m2-real".to_string()),
            cwd: Some(tmp.to_string_lossy().into_owned()),
            extra: real_extra,
            ..Default::default()
        };
        assert_eq!(
            handle_stop_streak_v2(&real_turn, &tmp, true),
            RouteOutcome::Decided(HookDecision::empty_json())
        );
        let meta = crate::storage::read_turn_meta(&tmp, "m2-real").unwrap();
        assert_eq!(meta.analyze_chat_turns, 1);

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_analyze_turns_filter_multi_slug_and_flush_outside_pretool() {
        let tmp = std::env::temp_dir().join(format!("tdq_stop_analyze_v2_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs/tdq")).unwrap();
        fs::write(
            tmp.join("docs/tdq/state.json"),
            r#"{"active_request":"req-alpha","phase":"analyze","lane":"full"}"#,
        )
        .unwrap();

        // Plain status and URL `?` must NOT increment analyze_chat_turns
        for msg in [
            "Reading source files now.",
            "Checked https://example.com/docs?v=1&foo=bar and finished scan.",
        ] {
            let mut ex = std::collections::HashMap::new();
            ex.insert("last_assistant_message".to_string(), serde_json::json!(msg));
            let p = HookPayload {
                conversation_id: Some("shared-sid".to_string()),
                extra: ex,
                ..Default::default()
            };
            let _ = handle_stop_streak_v2(&p, &tmp, true);
        }
        assert!(crate::storage::read_turn_meta(&tmp, "shared-sid").is_none());

        // Real question in non-deep-only mode counts!
        let mut q_ex = std::collections::HashMap::new();
        q_ex.insert(
            "last_assistant_message".to_string(),
            serde_json::json!("Which option do you prefer?"),
        );
        let q_turn = HookPayload {
            conversation_id: Some("shared-sid".to_string()),
            extra: q_ex,
            ..Default::default()
        };
        assert!(matches!(
            handle_stop_streak(&q_turn, &tmp),
            RouteOutcome::Decided(_) | RouteOutcome::DelegatePython
        ));
        let mut m1 = crate::storage::read_turn_meta(&tmp, "shared-sid").unwrap();
        assert_eq!(m1.analyze_chat_turns, 1);
        assert_eq!(m1.analyze_request_slug.as_deref(), Some("req-alpha"));
        // Backdate last_analyze_stop_ts to test stranded flush on request switch
        m1.last_analyze_stop_ts = Some("2026-12-13T00:00:00Z".to_string());
        crate::storage::write_turn_meta(&tmp, "shared-sid", &m1).unwrap();

        // Switch request on SAME shared-sid -> req-alpha stats archived & preserved in sum_analyze_chat_stats
        fs::write(
            tmp.join("docs/tdq/state.json"),
            r#"{"active_request":"req-beta","phase":"analyze","lane":"full"}"#,
        )
        .unwrap();
        assert_eq!(
            handle_stop_streak_v2(&q_turn, &tmp, true),
            RouteOutcome::Decided(HookDecision::empty_json())
        );
        let (alpha_turns, alpha_wait) = crate::storage::sum_analyze_chat_stats(&tmp, "req-alpha");
        let (beta_turns, _) = crate::storage::sum_analyze_chat_stats(&tmp, "req-beta");
        assert_eq!(alpha_turns, 1);
        assert!(alpha_wait > 0.0);
        assert_eq!(beta_turns, 1);

        // Leave analyze -> Stop flushes req-beta's last_analyze_stop_ts outside PreToolUse
        let mut m2 = crate::storage::read_turn_meta(&tmp, "shared-sid").unwrap();
        m2.last_analyze_stop_ts = Some("2026-12-13T00:00:00Z".to_string());
        crate::storage::write_turn_meta(&tmp, "shared-sid", &m2).unwrap();
        fs::write(
            tmp.join("docs/tdq/state.json"),
            r#"{"active_request":"req-beta","phase":"spec","lane":"full"}"#,
        )
        .unwrap();
        assert_eq!(
            handle_stop_streak_v2(&HookPayload { conversation_id: Some("shared-sid".to_string()), ..Default::default() }, &tmp, true),
            RouteOutcome::Decided(HookDecision::empty_json())
        );
        let m2_after = crate::storage::read_turn_meta(&tmp, "shared-sid").unwrap();
        assert!(m2_after.last_analyze_stop_ts.is_none());
        assert!(m2_after.analyze_chat_wait_sec > 0.0);

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_stop_deep_only_swarm_wait_qc_dod_and_worktree_state_root() {
        let tmp = std::env::temp_dir().join(format!("tdq_stop_swarm_wait_{}", std::process::id()));
        let wt = std::env::temp_dir().join(format!("tdq_stop_swarm_wt_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        let _ = fs::remove_dir_all(&wt);
        fs::create_dir_all(tmp.join("docs/tdq/plan")).unwrap();
        fs::create_dir_all(&wt).unwrap();
        fs::write(
            tmp.join("docs/tdq/state.json"),
            r#"{"active_request":"req-qc","phase":"qc","lane":"full","plan_file":"docs/tdq/plan/req-qc.md"}"#,
        )
        .unwrap();
        // - [>] Q1 DoD waiting must exempt phase=qc
        fs::write(
            tmp.join("docs/tdq/plan/req-qc.md"),
            "- [x] **T1.1** done\n- [>] Q1 waiting qc\n",
        )
        .unwrap();
        assert_eq!(
            handle_stop_streak_v2(&HookPayload::default(), &tmp, true),
            RouteOutcome::Decided(HookDecision::empty_json())
        );

        // Open Q1 with tool_name=swarm_wait must NOT block
        fs::write(
            tmp.join("docs/tdq/plan/req-qc.md"),
            "- [x] **T1.1** done\n- [ ] Q1 open\n",
        )
        .unwrap();
        let mut sw_ex = std::collections::HashMap::new();
        sw_ex.insert("tool_name".to_string(), serde_json::json!("swarm_wait"));
        let sw_payload = HookPayload {
            extra: sw_ex,
            ..Default::default()
        };
        assert_eq!(
            handle_stop_streak_v2(&sw_payload, &tmp, true),
            RouteOutcome::Decided(HookDecision::empty_json())
        );

        // Linked git worktree resolves root state via .git file
        fs::create_dir_all(tmp.join(".git/worktrees/wt1")).unwrap();
        fs::write(
            wt.join(".git"),
            format!("gitdir: {}\n", tmp.join(".git/worktrees/wt1").display()),
        )
        .unwrap();
        fs::write(
            tmp.join(".git/worktrees/wt1/commondir"),
            "../..\n",
        )
        .unwrap();
        assert!(matches!(
            handle_stop_streak_v2(&HookPayload::default(), &wt, true),
            RouteOutcome::Decided(ref d) if d.decision == DecisionKind::Continue
        ));

        let _ = fs::remove_dir_all(&tmp);
        let _ = fs::remove_dir_all(&wt);
    }

    #[test]
    fn test_stop_planner_response_markdown_table_and_empty_tool_edge_cases() {
        let tmp = std::env::temp_dir().join(format!("tdq_stop_planner_resp_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs/tdq")).unwrap();
        fs::write(
            tmp.join("docs/tdq/state.json"),
            r#"{"active_request":"req-agy-stop","phase":"analyze","lane":"full"}"#,
        )
        .unwrap();

        // 1) Real Antigravity PLANNER_RESPONSE with source=="MODEL" and Markdown table in `response` -> turns == 1
        let t1 = tmp.join("transcript_ok.jsonl");
        fs::write(
            &t1,
            concat!(
                r#"{"type":"USER_INPUT","source":"USER_EXPLICIT","step_index":1,"content":"Compare A vs B"}"#,
                "\n",
                r#"{"type":"PLANNER_RESPONSE","source":"MODEL","step_index":2,"response":"| Option | Tradeoff |\n|---|---|\n| A | Fast |"}"#,
                "\n"
            ),
        )
        .unwrap();
        let p_ok = HookPayload {
            conversation_id: Some("agy-ok".to_string()),
            transcript_path: Some(t1.to_string_lossy().into_owned()),
            ..Default::default()
        };
        assert_eq!(
            handle_stop_streak_v2(&p_ok, &tmp, true),
            RouteOutcome::Decided(HookDecision::empty_json())
        );
        assert_eq!(crate::storage::read_turn_meta(&tmp, "agy-ok").unwrap().analyze_chat_turns, 1);

        // 2) Edge cases that MUST NOT falsely increment turns (all stay None / 0)
        let neg_cases = [
            (
                "agy-empty-pr",
                concat!(
                    r#"{"type":"PLANNER_RESPONSE","source":"MODEL","step_index":1,"response":"| Old | Table |\n|---|---|"}"#,
                    "\n",
                    r#"{"type":"PLANNER_RESPONSE","source":"MODEL","step_index":2}"#,
                    "\n"
                ),
            ),
            (
                "agy-tool-pr",
                concat!(
                    r#"{"type":"PLANNER_RESPONSE","source":"MODEL","step_index":1,"response":"| Old | Table |\n|---|---|"}"#,
                    "\n",
                    r#"{"type":"PLANNER_RESPONSE","source":"MODEL","step_index":2,"tool_calls":[{"name":"read_file"}],"response":"Checking?"}"#,
                    "\n"
                ),
            ),
            (
                "agy-thought-only",
                concat!(
                    r#"{"type":"PLANNER_RESPONSE","source":"MODEL","step_index":2,"thought":"Should I ask a question?"}"#,
                    "\n"
                ),
            ),
            (
                "agy-user-input-model-src",
                concat!(
                    r#"{"type":"USER_INPUT","source":"MODEL","step_index":3,"content":"push now?"}"#,
                    "\n"
                ),
            ),
            (
                "agy-non-model-pr",
                concat!(
                    r#"{"type":"PLANNER_RESPONSE","source":"USER","step_index":4,"response":"| A | B |\n|---|---|"}"#,
                    "\n"
                ),
            ),
        ];
        for (sid, body) in neg_cases {
            let tpath = tmp.join(format!("{}.jsonl", sid));
            fs::write(&tpath, body).unwrap();
            let p = HookPayload {
                conversation_id: Some(sid.to_string()),
                transcript_path: Some(tpath.to_string_lossy().into_owned()),
                ..Default::default()
            };
            assert_eq!(
                handle_stop_streak_v2(&p, &tmp, true),
                RouteOutcome::Decided(HookDecision::empty_json())
            );
            assert!(
                crate::storage::read_turn_meta(&tmp, sid).is_none(),
                "edge case {} must not increment analyze_chat_turns",
                sid
            );
        }

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_stop_streak_for_claude_and_codex_hosts_native_rust() {
        let tmp = std::env::temp_dir().join(format!("tdq_stop_hosts_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs/tdq/plan")).unwrap();
        fs::write(
            tmp.join("docs/tdq/state.json"),
            r#"{"active_request":"req-hc","lane":"full","phase":"implement","plan_file":"docs/tdq/plan/req-hc.md"}"#,
        )
        .unwrap();
        fs::write(
            tmp.join("docs/tdq/plan/req-hc.md"),
            "- [ ] **T1.1** (e5m) Do work — Test: `echo ok`\n",
        )
        .unwrap();
        let p = HookPayload { conversation_id: Some("hc-1".into()), ..Default::default() };
        for host in [crate::protocol::HostKind::Claude, crate::protocol::HostKind::Codex] {
            match handle_stop_streak_for_host(&p, &tmp, host, true) {
                RouteOutcome::Decided(dec) => {
                    let s = dec.to_json_for_host(host, "Stop");
                    let v: serde_json::Value = serde_json::from_str(&s).unwrap();
                    assert_eq!(v["decision"], "block", "{s}");
                    assert!(!v["reason"].as_str().unwrap_or("").trim().is_empty(), "{s}");
                }
                RouteOutcome::DelegatePython => panic!("{host:?} Stop must stay in Rust"),
            }
        }
        let sub_p = HookPayload {
            conversation_id: Some("hc-sub".into()),
            agent_type: Some("tdq-implementer".into()),
            ..Default::default()
        };
        assert_eq!(
            handle_stop_streak_for_host(&sub_p, &tmp, crate::protocol::HostKind::Codex, false),
            RouteOutcome::Decided(HookDecision::empty_json())
        );
        let _ = fs::remove_dir_all(&tmp);
    }
}
