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

/// Hybrid Stop entrypoint: routes subagents to Python SubagentStop; allows terminal/idle leader.
pub fn handle_stop_streak(payload: &HookPayload, workspace_root: &Path) -> RouteOutcome {
    let sid = payload.canonical_session_id();
    if is_terminal_stop(payload) {
        mark_turn_closed(workspace_root, &sid);
        return RouteOutcome::Decided(HookDecision::allow());
    }
    if crate::events::pre_tool_use::detect_subagent_role(payload, workspace_root, &sid).is_some()
        || workspace_root.to_string_lossy().contains(".tdq-worktrees")
    {
        return RouteOutcome::DelegatePython;
    }
    let state = read_tdq_state(workspace_root);
    let active_req = state.as_ref().and_then(|s| s.active_request.as_deref()).map(str::trim).unwrap_or("");
    let phase = state.as_ref().map(effective_phase).unwrap_or("idle");
    if active_req.is_empty() || phase == "idle" {
        mark_turn_closed(workspace_root, &sid);
        return RouteOutcome::Decided(HookDecision::allow());
    }
    if payload.continuation_active == Some(true) {
        let decision = evaluate_open_plan_stop_with_sid(workspace_root, Some(&sid));
        if decision.decision == crate::protocol::DecisionKind::Allow {
            mark_turn_closed(workspace_root, &sid);
        }
        return RouteOutcome::Decided(decision);
    }
    if matches!(phase, "report" | "qc") {
        return RouteOutcome::DelegatePython;
    }
    let rows = read_turn_rows(workspace_root, &sid);
    if let Some(outcome) = detect_unlogged_edit_block(&rows, workspace_root, state.as_ref(), payload) {
        return outcome;
    }
    let has_turn_start = rows.iter().any(|r| r.get("kind").and_then(|v| v.as_str()) == Some("turn_start"))
        || has_main_turn_start(workspace_root, &sid);
    if !has_turn_start && !rows.iter().any(|r| r.get("kind").and_then(|v| v.as_str()) == Some("remind")) {
        let decision = evaluate_open_plan_stop_with_sid(workspace_root, Some(&sid));
        if decision.decision == crate::protocol::DecisionKind::Allow {
            mark_turn_closed(workspace_root, &sid);
        }
        return RouteOutcome::Decided(decision);
    }
    RouteOutcome::DelegatePython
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

fn has_nonempty_extra_value(val: &serde_json::Value) -> bool {
    match val {
        serde_json::Value::String(s) => !s.trim().is_empty(),
        serde_json::Value::Array(a) => !a.is_empty(),
        serde_json::Value::Object(o) => !o.is_empty(),
        serde_json::Value::Number(_) => true,
        serde_json::Value::Bool(b) => *b,
        serde_json::Value::Null => false,
    }
}

fn has_interactive_stop_turn(payload: &HookPayload) -> bool {
    if payload.continuation_active == Some(true)
        || payload.extra.get("internal").and_then(|v| v.as_bool()) == Some(true)
    {
        return false;
    }
    if payload.effective_prompt().is_some()
        || payload.notification_message.as_deref().is_some_and(|s| !s.trim().is_empty())
    {
        return true;
    }
    const MARKER_KEYS: &[&str] = &[
        "last_assistant_message", "lastAssistantMessage", "assistant_message",
        "assistantMessage", "assistant_response", "assistantResponse",
        "response", "message_id", "messageId",
    ];
    MARKER_KEYS
        .iter()
        .any(|k| payload.extra.get(*k).is_some_and(has_nonempty_extra_value))
}

fn record_analyze_chat_turn(workspace_root: &Path, sid: &str, req: &str) {
    let mut meta = crate::storage::read_turn_meta(workspace_root, sid).unwrap_or_default();
    if meta.analyze_request_slug.as_deref() != Some(req) {
        meta.analyze_request_slug = Some(req.to_string());
        meta.analyze_chat_turns = 0;
        meta.analyze_chat_wait_sec = 0.0;
    }
    meta.analyze_chat_turns = meta.analyze_chat_turns.saturating_add(1);
    meta.last_analyze_stop_ts = Some(crate::storage::now_iso_utc());
    let _ = crate::storage::write_turn_meta(workspace_root, sid, &meta);
}

fn handle_stop_deep_only(payload: &HookPayload, workspace_root: &Path) -> RouteOutcome {
    if is_terminal_stop(payload) {
        return RouteOutcome::Decided(HookDecision::empty_json());
    }
    let sid = payload.canonical_session_id();
    if crate::events::pre_tool_use::detect_subagent_role(payload, workspace_root, &sid).is_some() {
        return RouteOutcome::Decided(HookDecision::empty_json());
    }
    let Some(state) = read_tdq_state(workspace_root) else {
        return RouteOutcome::Decided(HookDecision::empty_json());
    };
    let req = state.active_request.as_deref().map(str::trim).unwrap_or("");
    let phase = effective_phase(&state);
    if !req.is_empty() && phase == "analyze" {
        if has_interactive_stop_turn(payload) {
            record_analyze_chat_turn(workspace_root, &sid, req);
        }
        return RouteOutcome::Decided(HookDecision::empty_json());
    }
    if req.is_empty() || phase == "idle" || !matches!(phase, "implement" | "qc") || is_deep_paused(&state) {
        return RouteOutcome::Decided(HookDecision::empty_json());
    }
    let tick = read_plan_tick_state(workspace_root, &state);
    let open_count = if phase == "qc" {
        tick.total.saturating_sub(tick.done_count) + tick.dod_total.saturating_sub(tick.dod_done_count)
    } else {
        tick.total.saturating_sub(tick.done_count)
    };
    let has_in_flight = tick.dispatched_count > 0;
    if !tick.exists || open_count == 0 || has_in_flight {
        return RouteOutcome::Decided(HookDecision::empty_json());
    }
    let streak = record_stop_streak(workspace_root, &tick.sha);
    if streak > 2 {
        return RouteOutcome::Decided(HookDecision::empty_json());
    }
    let next_step = match next_open_task_hint(workspace_root, &state) {
        Some(t) => format!(" Next: {}.", t),
        None => String::new(),
    };
    let msg = format!(
        "[TDQ:UNFINISHED] {} open task(s) remain in active Deep plan.{} Finish and tick [x]; small drift -> `lech add`; true blocker -> `tdq_state.py pause --loai (mat-truy-cap|pha-huy|dau-vao-user|tran-qc)`.",
        open_count, next_step
    );
    RouteOutcome::Decided(HookDecision::continue_run(msg))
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
        real_extra.insert("last_assistant_message".to_string(), serde_json::json!("Summary + table"));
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
}
