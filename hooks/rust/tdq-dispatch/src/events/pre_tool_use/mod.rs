//! PreToolUse Hybrid Hot-path handler in pure Rust.
//! Enforces hard gates (`READONLY`, `STATE`, `GIT`, `VUNG`, `APPROVE`, `TICK`) and non-blocking `ASK`,
//! handles `start_lsp` overwrite and concept ledger writes, and delegates Cold-path edge cases.

use crate::events::post_tool_use::effective_pending_gate;
use crate::protocol::{HookDecision, HookPayload, HostKind, NormalizedToolCall};
use crate::storage::{
    already_reminded, append_turn_row, effective_phase, maybe_bump_burden, now_iso_utc,
    read_turn_meta, write_turn_meta, InvocationContext, PendingUiCall,
};
use crate::RouteOutcome;
use serde_json::Value;
use std::path::Path;

mod domain_packs;
mod guards;
mod mcp_policy;
mod plan_grants;
mod rtk;
mod swarm_scope;
pub mod v2_policy;

#[allow(unused_imports)]
pub(crate) use domain_packs::{
    check_p1_zero_downgrade_guard, merge_domain_pack_dir, merge_domain_pack_obj,
    read_p1_flag_from_json, EMBEDDED_DOMAIN_PACKS,
};
#[allow(unused_imports)]
pub(crate) use guards::{check_p0_runtime_guard, read_json_object, read_p0_bool};
#[allow(unused_imports)]
pub(crate) use mcp_policy::{
    evaluate_mcp_policy_decision, evaluate_non_lsp_mcp_rust, EMBEDDED_MCP_POLICY_JSON,
};
#[allow(unused_imports)]
pub(crate) use plan_grants::{resolve_active_plan_grants, ActivePlanGrants};
pub(crate) use swarm_scope::{detect_subagent_role, resolve_brain_root, resolve_state_root};

use guards::{
    handle_apply_patch_with_state, handle_command_tool_with_state, handle_edit_guard_v2_with_state,
    handle_edit_tool_with_state, handle_mcp_guard_v2, handle_mcp_tool, handle_read_tool,
    handle_search_tool_fast, handle_shell_guard_v2_with_state,
};
use swarm_scope::handle_subagent_dispatch;

pub(super) fn tdq_log_enabled() -> bool {
    std::env::var("TDQ_LOG").as_deref() != Ok("0")
}


fn has_active_pause(pause: Option<&Value>) -> bool {
    match pause {
        Some(Value::Object(map)) => !map.is_empty(),
        Some(Value::String(s)) => !s.trim().is_empty(),
        Some(Value::Bool(b)) => *b,
        Some(Value::Null) | None => false,
        Some(_) => true,
    }
}

fn log_ask_gate(phase: &str, host: HostKind, action: &str) {
    if tdq_log_enabled() {
        let host_lbl = match host {
            HostKind::Agy => "agy",
            HostKind::Claude => "claude",
            HostKind::Codex => "codex",
        };
        eprintln!("[{}] ask_gate: phase={} host={} action={}", now_iso_utc(), phase, host_lbl, action);
    }
}

fn emit_ask_soft_remind(workspace_root: &Path, host: HostKind, sid: &str) -> RouteOutcome {
    let line1 = "An unmet spec threshold is no reason to ask: apply the §6 fallback, `lech add`, carry on.";
    let line2 = "Ask only for mat-truy-cap · pha-huy · dau-vao-user · tran-qc, after `pause --loai`.";
    let _ = host;
    let row = serde_json::json!({
        "ts": now_iso_utc(),
        "kind": "remind",
        "event": "remind",
        "session": sid,
        "code": "ASK",
        "source_event": "PreToolUse",
    });
    append_turn_row(workspace_root, sid, &row);
    RouteOutcome::Decided(HookDecision::allow_inject(format!("[TDQ:ASK] {}\n{}", line1, line2)))
}

fn build_pending_ui_call_record(
    payload: &HookPayload,
    norm: &NormalizedToolCall,
    ctx: &InvocationContext,
    questions: Vec<Value>,
    step_idx: Option<i64>,
) -> PendingUiCall {
    let call_id = payload
        .tool_call
        .as_ref()
        .and_then(|c| c.id.clone())
        .or_else(|| payload.extra.get("toolCallId").and_then(|v| v.as_str()).map(str::to_string))
        .unwrap_or_default();
    let gate = ctx.state().and_then(effective_pending_gate).map(str::to_string);
    PendingUiCall {
        step_idx,
        tool_call_id: call_id,
        tool_name: norm.tool_name.clone(),
        questions,
        pending_gate: gate,
        captured_at: now_iso_utc(),
        transcript_path: payload.transcript_path.clone(),
    }
}

fn stash_pending_ui_call(
    payload: &HookPayload,
    norm: &NormalizedToolCall,
    ctx: &InvocationContext,
    sid: &str,
    role_opt: Option<&str>,
) {
    let is_sub = role_opt.is_some()
        || payload.extra.get("is_subagent").and_then(|v| v.as_bool()) == Some(true);
    if is_sub {
        return;
    }
    let questions = norm
        .args
        .get("questions")
        .and_then(|v| v.as_array())
        .cloned()
        .unwrap_or_default();
    let step_idx = payload.step_idx();
    if questions.is_empty() && step_idx.is_none() {
        return;
    }
    let state_root = ctx.workspace_root();
    let mut meta = read_turn_meta(state_root, sid).unwrap_or_default();
    if meta.turn_closed {
        if tdq_log_enabled() {
            eprintln!("[{}] tdq-dispatch: ui stash skipped sid={} reason=turn_closed", now_iso_utc(), sid);
        }
        return;
    }
    let rec = build_pending_ui_call_record(payload, norm, ctx, questions, step_idx);
    let gate_lbl = rec.pending_gate.clone();
    meta.pending_ui_call = Some(rec);
    let _ = write_turn_meta(state_root, sid, &meta);
    if tdq_log_enabled() {
        eprintln!(
            "[{}] tdq-dispatch: ui ticket_stashed sid={} step_idx={:?} gate={:?}",
            now_iso_utc(), sid, step_idx, gate_lbl
        );
    }
}

fn flush_analyze_chat_wait(
    workspace_root: &Path,
    sid: &str,
    role_opt: Option<&str>,
    ctx: &InvocationContext,
) {
    if role_opt.is_some() {
        return;
    }
    let Some(state) = ctx.state() else {
        return;
    };
    let req = state.active_request.as_deref().map(str::trim).unwrap_or("");
    if req.is_empty() || effective_phase(state) != "analyze" {
        return;
    }
    let Some(mut meta) = read_turn_meta(workspace_root, sid) else {
        return;
    };
    let Some(stop_ts) = meta.last_analyze_stop_ts.take() else {
        return;
    };
    if meta.analyze_request_slug.as_deref() == Some(req) {
        if let (Some(stop_ep), Some(now_ep)) = (
            crate::storage::parse_iso_utc_epoch(&stop_ts),
            crate::storage::parse_iso_utc_epoch(&now_iso_utc()),
        ) {
            let delta = now_ep.saturating_sub(stop_ep) as f64;
            meta.analyze_chat_wait_sec += delta;
        }
    }
    let _ = write_turn_meta(workspace_root, sid, &meta);
}

fn handle_ask_tool(
    payload: &HookPayload,
    norm: &NormalizedToolCall,
    ctx: &InvocationContext,
    host: HostKind,
    sid: &str,
    role_opt: Option<&str>,
) -> RouteOutcome {
    let iv_cfg = crate::cli::config_cmd::load_interview_config(ctx.workspace_root(), ctx.workspace_root());
    if iv_cfg.disable_ask_question_ui {
        let phase = ctx.state().map(effective_phase).unwrap_or("idle");
        log_ask_gate(phase, host, "deny_ui_disabled");
        return RouteOutcome::Decided(HookDecision::deny(
            "[TDQ:CHAT-INTERVIEW] `ask_question` UI is disabled (interview.disable_ask_question_ui=true). Ask directly in warm plain chat using Pure Visual Markdown Tables with a brief natural rationale (no telegraphic cell limits, no meta Qs, no [TDQ:*] tags) and stop to wait for the user's reply.",
        ));
    }
    if host == HostKind::Agy {
        stash_pending_ui_call(payload, norm, ctx, sid, role_opt);
    }
    let Some(state) = ctx.state() else {
        return RouteOutcome::Decided(HookDecision::allow());
    };
    let active = state.active_request.as_deref().map(str::trim).is_some_and(|s| !s.is_empty());
    let phase = effective_phase(state);
    if !active || !matches!(phase, "implement" | "qc") || has_active_pause(state.implement_pause.as_ref()) {
        log_ask_gate(phase, host, "allow_silent");
        return RouteOutcome::Decided(HookDecision::allow());
    }
    if already_reminded(ctx.workspace_root(), sid, "ASK") {
        return RouteOutcome::Decided(HookDecision::allow());
    }
    log_ask_gate(phase, host, "remind_ask");
    emit_ask_soft_remind(ctx.workspace_root(), host, sid)
}

/// AGY-Native v2.0.0 enforcement profile, user MCP trust policy, and Tier 1/2 helpers.

#[allow(clippy::too_many_arguments)]
fn dispatch_v2_by_tool_name(
    payload: &HookPayload,
    workspace_root: &Path,
    state_root: &Path,
    norm: &NormalizedToolCall,
    sid: &str,
    role_opt: Option<&str>,
    host: HostKind,
    ctx: &InvocationContext,
    opts: v2_policy::PreToolUseOptions,
) -> RouteOutcome {
    let tname = norm.tool_name.as_str();
    if tname == "apply_patch" {
        return handle_apply_patch_with_state(payload, workspace_root, state_root, norm, sid, role_opt, host, ctx, true);
    }
    if matches!(
        tname,
        "edit_file"
            | "write_to_file"
            | "write_file"
            | "replace_file_content"
            | "multi_replace_file_content"
            | "notebook_edit"
            | "Edit"
            | "Write"
            | "MultiEdit"
            | "NotebookEdit"
    ) {
        return handle_edit_guard_v2_with_state(workspace_root, state_root, norm, sid, role_opt, ctx);
    }
    if matches!(tname, "run_command" | "Bash" | "PowerShell" | "shell" | "exec_command") {
        return handle_shell_guard_v2_with_state(payload, workspace_root, state_root, sid, role_opt, ctx, opts);
    }
    if norm.is_mcp_wrapper || tname.starts_with("mcp_") || tname.starts_with("lsp.") {
        return handle_mcp_guard_v2(state_root, norm, sid, ctx, opts);
    }
    RouteOutcome::Decided(HookDecision::allow())
}

fn resolve_analyze_probes(
    workspace_root: &Path,
    phase: &str,
    req: &str,
    meta: &crate::storage::TurnMeta,
) -> (Option<String>, Option<String>, bool) {
    if phase != "analyze" {
        return (None, None, false);
    }
    let probes_opt = crate::storage::read_runtime_probes_summary(workspace_root);
    let probes_sig = Some(format!("{}|{}", req, probes_opt.as_deref().unwrap_or("no-probes")));
    let probes_changed = meta.consult_probes_sig != probes_sig;
    (probes_opt, probes_sig, probes_changed)
}

fn format_two_hat_latch_msg(
    hat: &str,
    lens: &str,
    phase: &str,
    probes_changed: bool,
    probes_opt: Option<&str>,
) -> String {
    if phase == "analyze" && probes_changed {
        match probes_opt {
            Some(p) => format!("[TDQ:{} | lens={}] · plain-chat · probes={} · MUST read interview.md & product-discovery.md", hat, lens, p),
            None => format!("[TDQ:{} | lens={}] · plain-chat · MUST read interview.md & product-discovery.md", hat, lens),
        }
    } else {
        format!("[TDQ:{} | lens={}]", hat, lens)
    }
}

/// Attach a one-time Two-Hat & analyze domain-probes reminder when lens/probes shift.
fn maybe_attach_two_hat_latch(
    workspace_root: &Path,
    sid: &str,
    role_opt: Option<&str>,
    ctx: &InvocationContext,
    outcome: RouteOutcome,
) -> RouteOutcome {
    let RouteOutcome::Decided(mut dec) = outcome else { return outcome; };
    let can_attach = role_opt.is_none()
        && dec.decision == crate::protocol::DecisionKind::Allow
        && dec.overwrite.is_none();
    let Some(state) = ctx.state().filter(|_| can_attach) else { return RouteOutcome::Decided(dec); };
    let req = state.active_request.as_deref().map(str::trim).unwrap_or("");
    let phase = effective_phase(state);
    if req.is_empty() || phase == "idle" {
        return RouteOutcome::Decided(dec);
    }
    let (hat, lens, sig) = (
        crate::storage::compute_hat(state),
        crate::storage::format_active_lens(state),
        crate::storage::active_lens_sig(state),
    );
    let mut meta = read_turn_meta(workspace_root, sid).unwrap_or_default();
    let hat_changed = meta.active_hat_req.as_deref() != Some(req)
        || meta.active_hat_key.as_deref() != Some(hat)
        || meta.active_lens_sig.as_deref() != Some(sig.as_str());
    let (probes_opt, probes_sig, probes_changed) = resolve_analyze_probes(workspace_root, phase, req, &meta);
    if !hat_changed && !probes_changed {
        return RouteOutcome::Decided(dec);
    }
    meta.active_hat_req = Some(req.to_string());
    meta.active_hat_key = Some(hat.to_string());
    meta.active_lens_sig = Some(sig);
    if let Some(psig) = probes_sig { meta.consult_probes_sig = Some(psig); }
    let _ = write_turn_meta(workspace_root, sid, &meta);
    let msg = format_two_hat_latch_msg(hat, &lens, phase, probes_changed, probes_opt.as_deref());
    let reminder = HookDecision::allow_inject(msg);
    if let Some(steps) = reminder.inject_steps {
        dec.inject_steps.get_or_insert_with(Vec::new).extend(steps);
    }
    dec.omit_permission_decision |= reminder.omit_permission_decision;
    RouteOutcome::Decided(dec)
}

#[allow(clippy::too_many_arguments)]
fn dispatch_v2_guarded(
    payload: &HookPayload,
    workspace_root: &Path,
    state_root: &Path,
    norm: &NormalizedToolCall,
    sid: &str,
    role_opt: Option<&str>,
    host: HostKind,
    ctx: &InvocationContext,
    opts: v2_policy::PreToolUseOptions,
) -> RouteOutcome {
    if opts.edit_guard {
        if norm.tool_name == "apply_patch" {
            return handle_apply_patch_with_state(payload, workspace_root, state_root, norm, sid, role_opt, host, ctx, true);
        }
        return handle_edit_guard_v2_with_state(workspace_root, state_root, norm, sid, role_opt, ctx);
    }
    if opts.shell_guard {
        return handle_shell_guard_v2_with_state(payload, workspace_root, state_root, sid, role_opt, ctx, opts);
    }
    if opts.mcp_guard {
        return handle_mcp_guard_v2(state_root, norm, sid, ctx, opts);
    }
    dispatch_v2_by_tool_name(payload, workspace_root, state_root, norm, sid, role_opt, host, ctx, opts)
}

/// Handle Antigravity PreToolUse event with v2 selective guard options.
pub fn handle_pre_tool_use_with_options(
    payload: &HookPayload,
    workspace_root: &Path,
    host: HostKind,
    opts: v2_policy::PreToolUseOptions,
) -> RouteOutcome {
    if !opts.any_v2_mode() {
        return handle_pre_tool_use_for_host(payload, workspace_root, host);
    }
    let state_root = resolve_state_root(workspace_root);
    let sid = payload.canonical_session_id();
    let norm = payload.normalize_tool_call();
    let tname = norm.tool_name.as_str();
    let ctx = InvocationContext::new(&state_root);
    let role_opt = detect_subagent_role(payload, &state_root, &sid);
    flush_analyze_chat_wait(&state_root, &sid, role_opt.as_deref(), &ctx);
    if !norm.is_mcp_wrapper
        && matches!(tname, "ask_question" | "ask_user_question" | "AskUserQuestion" | "request_user_input")
    {
        return handle_ask_tool(payload, &norm, &ctx, host, &sid, role_opt.as_deref());
    }
    if !norm.is_mcp_wrapper
        && matches!(tname, "invoke_subagent" | "swarm" | "define_subagent" | "Task" | "Agent" | "spawn_agent")
    {
        return handle_subagent_dispatch(workspace_root, &state_root, &sid, &norm, &ctx, host);
    }
    let outcome = dispatch_v2_guarded(
        payload,
        workspace_root,
        &state_root,
        &norm,
        &sid,
        role_opt.as_deref(),
        host,
        &ctx,
        opts,
    );
    maybe_attach_two_hat_latch(&state_root, &sid, role_opt.as_deref(), &ctx, outcome)
}

#[allow(clippy::too_many_arguments)]
fn route_host_regular_tool(
    payload: &HookPayload,
    workspace_root: &Path,
    state_root: &Path,
    norm: &NormalizedToolCall,
    sid: &str,
    role_opt: Option<&str>,
    host: HostKind,
    ctx: &InvocationContext,
) -> RouteOutcome {
    let tname = norm.tool_name.as_str();
    if tname == "apply_patch" {
        return handle_apply_patch_with_state(payload, workspace_root, state_root, norm, sid, role_opt, host, ctx, false);
    }
    if matches!(
        tname,
        "edit_file"
            | "write_to_file"
            | "write_file"
            | "replace_file_content"
            | "multi_replace_file_content"
            | "notebook_edit"
            | "Edit"
            | "Write"
            | "MultiEdit"
            | "NotebookEdit"
    ) {
        return handle_edit_tool_with_state(payload, workspace_root, state_root, norm, sid, role_opt, host, ctx);
    }
    if matches!(tname, "run_command" | "Bash" | "PowerShell" | "shell" | "exec_command") {
        return handle_command_tool_with_state(payload, workspace_root, state_root, sid, role_opt, host, ctx);
    }
    if matches!(tname, "read_file" | "view_file" | "Read") {
        return handle_read_tool(norm, state_root, sid);
    }
    if matches!(tname, "grep_search" | "search_directory" | "Grep" | "Glob" | "find_by_name") {
        return handle_search_tool_fast(state_root, sid, norm, ctx);
    }
    if tname == "search_web" {
        maybe_bump_burden(state_root, sid, 2);
        return RouteOutcome::Decided(HookDecision::allow());
    }
    if matches!(tname, "read_url_content" | "view_content_chunk") || tname.starts_with("browser_") {
        maybe_bump_burden(state_root, sid, 3);
        return RouteOutcome::Decided(HookDecision::allow());
    }
    if norm.is_mcp_wrapper || tname.starts_with("mcp_") || tname.starts_with("lsp.") {
        return handle_mcp_tool(state_root, norm, sid, ctx);
    }
    RouteOutcome::Decided(HookDecision::allow())
}

/// Handle Antigravity PreToolUse event with host-aware protocol handling.
pub fn handle_pre_tool_use_for_host(
    payload: &HookPayload,
    workspace_root: &Path,
    host: HostKind,
) -> RouteOutcome {
    let state_root = resolve_state_root(workspace_root);
    let sid = payload.canonical_session_id();
    let norm = payload.normalize_tool_call();
    let tname = norm.tool_name.as_str();
    let ctx = InvocationContext::new(&state_root);
    let role_opt = detect_subagent_role(payload, &state_root, &sid);
    flush_analyze_chat_wait(&state_root, &sid, role_opt.as_deref(), &ctx);

    if !norm.is_mcp_wrapper
        && matches!(
            tname,
            "ask_question" | "ask_user_question" | "AskUserQuestion" | "request_user_input"
        )
    {
        return handle_ask_tool(payload, &norm, &ctx, host, &sid, role_opt.as_deref());
    }
    if !norm.is_mcp_wrapper
        && matches!(
            tname,
            "invoke_subagent" | "swarm" | "define_subagent" | "Task" | "Agent" | "spawn_agent"
        )
    {
        return handle_subagent_dispatch(workspace_root, &state_root, &sid, &norm, &ctx, host);
    }
    let outcome = route_host_regular_tool(
        payload,
        workspace_root,
        &state_root,
        &norm,
        &sid,
        role_opt.as_deref(),
        host,
        &ctx,
    );
    maybe_attach_two_hat_latch(&state_root, &sid, role_opt.as_deref(), &ctx, outcome)
}

/// Handle Antigravity PreToolUse event across Hot-path Rust and Cold-path Python.
pub fn handle_pre_tool_use(payload: &HookPayload, workspace_root: &Path) -> RouteOutcome {
    handle_pre_tool_use_for_host(payload, workspace_root, HostKind::Agy)
}


#[cfg(test)]
mod tests;
