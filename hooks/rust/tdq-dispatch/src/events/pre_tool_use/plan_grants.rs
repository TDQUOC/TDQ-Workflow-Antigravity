//! Active plan-level protected operation grants.

use crate::command_parser::{GitPolicyEvent, GitPolicyViolation, ParsedCommand};
use crate::storage::{
    append_turn_row, effective_phase, now_iso_utc, InvocationContext, TdqState,
};
use serde_json::Value;
use std::fs;
use std::path::{Path, PathBuf};

use super::tdq_log_enabled;

pub(crate) struct ActivePlanGrants {
    pub active_request: String,
    pub phase: String,
    pub ops: Vec<String>,
}

impl ActivePlanGrants {
    /// Return true if `op` is present in the verified `pre_approved_ops` list.
    pub fn has_op(&self, op: &str) -> bool {
        self.ops.iter().any(|g| g == op)
    }

    /// Return true if an MCP call matches `mcp:<server>` or `mcp:<server>::<tool>` (no wildcards).
    pub fn allows_mcp(&self, server: &str, short: &str, tool_name: &str, raw_tool_name: &str) -> bool {
        let srv = server.trim().to_ascii_lowercase();
        if srv.is_empty() || srv == "_" {
            return false;
        }
        let srv_grant = format!("mcp:{}", srv);
        if self.has_op(&srv_grant) {
            return true;
        }
        [short, tool_name, raw_tool_name]
            .into_iter()
            .map(|t| t.trim().to_ascii_lowercase())
            .filter(|t| !t.is_empty())
            .any(|t| self.has_op(&format!("{}::{}", srv_grant, t)))
    }
}

pub(super) fn norm_canon_path(path: &Path) -> String {
    let raw = path.to_string_lossy();
    let stripped = if let Some(unc) = raw.strip_prefix(r"\\?\UNC\") {
        format!("//{}", unc)
    } else {
        raw.strip_prefix(r"\\?\").unwrap_or(&raw).to_string()
    };
    let fwd = stripped.replace('\\', "/");
    let trimmed = if fwd == "/" { fwd } else { fwd.trim_end_matches('/').to_string() };
    if cfg!(windows) {
        trimmed.to_ascii_lowercase()
    } else {
        trimmed
    }
}

pub(super) fn path_within_canon(child: &Path, base: &Path, allow_equal: bool) -> bool {
    let c = norm_canon_path(child);
    let b = norm_canon_path(base);
    if c.is_empty() || b.is_empty() {
        return false;
    }
    if c == b {
        return allow_equal;
    }
    let prefix = if b == "/" { "/".to_string() } else { format!("{}/", b) };
    c.starts_with(&prefix)
}

pub(super) fn select_approved_descriptor(state: &TdqState) -> Option<&Value> {
    if state.lane.as_deref().map(str::trim) == Some("quick") {
        (state.quick_approved == Some(true))
            .then_some(state.quick_descriptor.as_ref())
            .flatten()
    } else {
        (state.plan_approved == Some(true))
            .then_some(state.plan_descriptor.as_ref())
            .flatten()
    }
}

pub(super) fn extract_descriptor_ops(desc: &Value, active_req: &str) -> Option<(Vec<String>, String)> {
    if desc.get("request")?.as_str()? != active_req
        || desc.get("assurance")?.as_str()? != "cli-verified"
        || desc.get("pre_approved_scope")?.as_str()? != "implement|qc"
    {
        return None;
    }
    let raw_ops = desc.get("pre_approved_ops")?.as_array()?;
    if raw_ops.is_empty() {
        return None;
    }
    let mut ops = Vec::with_capacity(raw_ops.len());
    for item in raw_ops {
        let s = item.as_str()?;
        if s.is_empty()
            || s != s.to_ascii_lowercase()
            || !crate::cli::plan_cmd::is_valid_protected_op_key(s)
        {
            return None;
        }
        ops.push(s.to_string());
    }
    let sha = desc.get("ops_section_sha256")?.as_str()?;
    if sha.is_empty() || sha.chars().any(char::is_whitespace) {
        return None;
    }
    Some((ops, sha.to_string()))
}

pub(super) fn resolve_plan_path_in_workspace(
    workspace_root: &Path,
    state: &TdqState,
    desc: &Value,
    active_req: &str,
) -> Option<PathBuf> {
    let quick_rel;
    let rel = match state
        .plan_file
        .as_deref()
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .or_else(|| {
            desc.get("file")
                .and_then(|v| v.as_str())
                .map(str::trim)
                .filter(|s| !s.is_empty())
        }) {
        Some(r) => r,
        None if state.lane.as_deref().map(str::trim) == Some("quick")
            && is_valid_single_slug(active_req) =>
        {
            quick_rel = format!("docs/tdq/plan/{}.md", active_req);
            quick_rel.as_str()
        }
        None => return None,
    };
    if rel.contains('\0') {
        return None;
    }
    let p = Path::new(rel);
    if p.components().any(|c| matches!(c, std::path::Component::ParentDir)) {
        return None;
    }
    let joined = if p.is_absolute() { p.to_path_buf() } else { workspace_root.join(p) };
    let canon_root = fs::canonicalize(workspace_root).ok()?;
    let canon_plan = fs::canonicalize(&joined).ok()?;
    if !canon_plan.is_file() || !path_within_canon(&canon_plan, &canon_root, false) {
        return None;
    }
    Some(canon_plan)
}

/// Resolve Plan pre-approval grants fail-closed across state, descriptor, and disk Plan hash.
pub(crate) fn resolve_active_plan_grants(
    workspace_root: &Path,
    ctx: &InvocationContext,
) -> Option<ActivePlanGrants> {
    let state = ctx.state()?;
    let active_req = state
        .active_request
        .as_deref()
        .map(str::trim)
        .filter(|s| !s.is_empty())?;
    let phase = effective_phase(state);
    if !matches!(phase, "implement" | "qc") {
        return None;
    }
    let desc = select_approved_descriptor(state)?;
    let (ops, expected_sha) = extract_descriptor_ops(desc, active_req)?;
    let plan_path = resolve_plan_path_in_workspace(workspace_root, state, desc, active_req)?;
    let text = fs::read_to_string(&plan_path).ok()?;
    let (disk_ops, disk_sha_opt) =
        crate::cli::plan_cmd::parse_protected_ops_section(&text).ok()?;
    let disk_sha = disk_sha_opt?;
    if !disk_sha.eq_ignore_ascii_case(&expected_sha) {
        return None;
    }
    if !ops.iter().all(|g| disk_ops.iter().any(|d| d == g)) {
        return None;
    }
    Some(ActivePlanGrants {
        active_request: active_req.to_string(),
        phase: phase.to_string(),
        ops,
    })
}

pub(super) fn is_valid_single_slug(slug: &str) -> bool {
    !slug.is_empty()
        && !slug.contains("..")
        && !slug.contains(['/', '\\', '\0', '$', '`', '*', '?', '~', '{', '}'])
        && Path::new(slug).components().count() == 1
        && matches!(
            Path::new(slug).components().next(),
            Some(std::path::Component::Normal(_))
        )
}

pub(super) fn has_forbidden_path_chars(raw: &str, allow_glob: bool) -> bool {
    let trimmed = raw.trim();
    if trimmed.is_empty()
        || trimmed.starts_with("__ambiguous_")
        || trimmed.starts_with("//")
        || (trimmed.starts_with(r"\\") && !trimmed.starts_with(r"\\?\"))
        || trimmed.contains("..")
        || trimmed.bytes().any(|b| {
            matches!(
                b,
                b'\0' | b'$' | b'`' | b'~' | b'{' | b'}' | b';' | b'|' | b'&' | b'<' | b'>' | b'\n' | b'\r'
            )
        })
    {
        return true;
    }
    if !allow_glob && trimmed.bytes().any(|b| matches!(b, b'*' | b'?' | b'[' | b']')) {
        return true;
    }
    let no_verb = trimmed.strip_prefix(r"\\?\").unwrap_or(trimmed);
    let after_drive = if no_verb.len() >= 2
        && no_verb.as_bytes()[0].is_ascii_alphabetic()
        && no_verb.as_bytes()[1] == b':'
    {
        &no_verb[2..]
    } else {
        no_verb
    };
    after_drive.contains(':')
}

pub(super) fn resolve_against_ws(workspace_root: &Path, raw: &str) -> PathBuf {
    let p = Path::new(raw.trim());
    let joined = if p.is_absolute() { p.to_path_buf() } else { workspace_root.join(p) };
    let mut clean = PathBuf::new();
    for comp in joined.components() {
        if !matches!(comp, std::path::Component::CurDir) {
            clean.push(comp);
        }
    }
    clean
}

pub(super) fn glob_matches_name(pat: &str, name: &str) -> bool {
    let (p, n): (Vec<char>, Vec<char>) = if cfg!(windows) {
        (pat.to_ascii_lowercase().chars().collect(), name.to_ascii_lowercase().chars().collect())
    } else {
        (pat.chars().collect(), name.chars().collect())
    };
    let (mut pi, mut ni, mut star, mut match_ni) = (0usize, 0usize, None, 0usize);
    while ni < n.len() {
        if pi < p.len() && (p[pi] == '?' || p[pi] == n[ni]) {
            pi += 1;
            ni += 1;
        } else if pi < p.len() && p[pi] == '*' {
            star = Some(pi);
            match_ni = ni;
            pi += 1;
        } else if let Some(sp) = star {
            pi = sp + 1;
            match_ni += 1;
            ni = match_ni;
        } else {
            return false;
        }
    }
    while pi < p.len() && p[pi] == '*' {
        pi += 1;
    }
    pi == p.len()
}

pub(super) fn trim_trailing_seps(s: &str) -> &str {
    s.trim_end_matches(|c| c == '/' || (cfg!(windows) && c == '\\'))
}

pub(super) fn split_glob_parent_and_leaf(raw_glob: &str) -> Option<(String, String)> {
    let trimmed = trim_trailing_seps(raw_glob.trim());
    if trimmed.is_empty() || has_forbidden_path_chars(trimmed, true) {
        return None;
    }
    let pos = trimmed.rfind(|c| c == '/' || (cfg!(windows) && c == '\\'))?;
    let parent = trim_trailing_seps(&trimmed[..pos]);
    let leaf = &trimmed[pos + 1..];
    if parent.is_empty()
        || leaf.is_empty()
        || matches!(leaf, "." | "..")
        || has_forbidden_path_chars(parent, false)
    {
        return None;
    }
    Some((parent.to_string(), leaf.to_string()))
}

pub(super) fn canonical_worktree_bases(workspace_root: &Path, active_req: &str) -> Option<Vec<PathBuf>> {
    if !is_valid_single_slug(active_req) {
        return None;
    }
    let canon_ws = fs::canonicalize(workspace_root).ok()?;
    let wt_root = workspace_root.join(".tdq-worktrees");
    let canon_wt_root = fs::canonicalize(&wt_root).ok()?;
    if !canon_wt_root.is_dir() || !path_within_canon(&canon_wt_root, &canon_ws, false) {
        return None;
    }
    let mut bases = Vec::new();
    for name in [active_req, "_pool"] {
        let candidate = wt_root.join(name);
        if fs::symlink_metadata(&candidate).is_ok() {
            if let Ok(canon_base) = fs::canonicalize(&candidate) {
                if canon_base.is_dir() && path_within_canon(&canon_base, &canon_wt_root, false) {
                    bases.push(canon_base);
                }
            }
        }
    }
    (!bases.is_empty()).then_some(bases)
}

pub(super) fn is_loop_glob_within_bases(workspace_root: &Path, raw_glob: &str, bases: &[PathBuf]) -> bool {
    let Some((parent_str, leaf)) = split_glob_parent_and_leaf(raw_glob) else {
        return false;
    };
    let abs_parent = resolve_against_ws(workspace_root, &parent_str);
    let Ok(canon_parent) = fs::canonicalize(&abs_parent) else {
        return false;
    };
    if !canon_parent.is_dir() {
        return false;
    }
    let Some(matched_base) = bases.iter().find(|b| path_within_canon(&canon_parent, b, true)) else {
        return false;
    };
    let Ok(entries) = fs::read_dir(&canon_parent) else {
        return false;
    };
    let check_all = leaf.contains(['[', ']']);
    for entry_res in entries {
        let Ok(entry) = entry_res else {
            return false;
        };
        let name_str = entry.file_name().to_string_lossy().into_owned();
        if check_all || glob_matches_name(&leaf, &name_str) {
            let Ok(canon_entry) = fs::canonicalize(entry.path()) else {
                return false;
            };
            if !path_within_canon(&canon_entry, matched_base, false) {
                return false;
            }
        }
    }
    true
}

pub(super) fn canonical_existing_real_dir(path: &Path) -> Option<PathBuf> {
    let meta = fs::symlink_metadata(path).ok()?;
    if meta.file_type().is_symlink() || !meta.is_dir() {
        return None;
    }
    fs::canonicalize(path).ok()
}

pub(super) fn is_worktree_target_allowed(
    workspace_root: &Path,
    active_req: &str,
    target_dir: Option<&str>,
    loop_glob: Option<&str>,
) -> bool {
    if target_dir.is_none() && loop_glob.is_none() {
        return false;
    }
    let Some(bases) = canonical_worktree_bases(workspace_root, active_req) else {
        return false;
    };
    if let Some(raw_target) = target_dir {
        if has_forbidden_path_chars(raw_target, false) {
            return false;
        }
        let abs = resolve_against_ws(workspace_root, raw_target);
        let Some(canon_target) = canonical_existing_real_dir(&abs) else {
            return false;
        };
        if !bases.iter().any(|b| path_within_canon(&canon_target, b, false)) {
            return false;
        }
    }
    if let Some(raw_glob) = loop_glob {
        if !is_loop_glob_within_bases(workspace_root, raw_glob, &bases) {
            return false;
        }
    }
    true
}

pub(super) fn is_repo_target_allowed(
    workspace_root: &Path,
    target_dir: Option<&str>,
    loop_glob: Option<&str>,
) -> bool {
    let Ok(canon_ws) = fs::canonicalize(workspace_root) else {
        return false;
    };
    if let Some(raw_target) = target_dir {
        if has_forbidden_path_chars(raw_target, false) {
            return false;
        }
        let abs = resolve_against_ws(workspace_root, raw_target);
        let Some(canon_target) = canonical_existing_real_dir(&abs) else {
            return false;
        };
        if !path_within_canon(&canon_target, &canon_ws, true) {
            return false;
        }
    }
    if let Some(raw_glob) = loop_glob {
        if !is_loop_glob_within_bases(workspace_root, raw_glob, &[canon_ws]) {
            return false;
        }
    }
    true
}

pub(super) fn emit_plan_preapprove_audit(
    workspace_root: &Path,
    sid: &str,
    gate: &str,
    grants: &ActivePlanGrants,
    detail: &str,
) {
    if tdq_log_enabled() {
        eprintln!(
            "[{}] tdq-dispatch: plan_preapprove_used gate={} sid={} request={} phase={} detail={}",
            now_iso_utc(),
            gate,
            sid,
            grants.active_request,
            grants.phase,
            detail
        );
    }
    append_turn_row(
        workspace_root,
        sid,
        &serde_json::json!({
            "ts": now_iso_utc(),
            "kind": "observe",
            "event": "plan_preapprove_used",
            "session": sid,
            "gate": gate,
            "request": grants.active_request,
            "phase": grants.phase,
            "detail": detail,
        }),
    );
}

pub(super) fn event_satisfied_by_grants(
    workspace_root: &Path,
    grants: &ActivePlanGrants,
    ev: &GitPolicyEvent,
) -> bool {
    let td = ev.target_dir.as_deref();
    let lg = ev.loop_glob.as_deref();
    match ev.violation {
        GitPolicyViolation::ForcePushForbidden | GitPolicyViolation::CoAuthoredTrailer => false,
        GitPolicyViolation::PushNeedsApproval => grants.has_op("git:push"),
        GitPolicyViolation::CleanForceNeedsApproval => {
            (grants.has_op("git:repo-clean") && is_repo_target_allowed(workspace_root, td, lg))
                || (grants.has_op("git:worktree-clean")
                    && is_worktree_target_allowed(workspace_root, &grants.active_request, td, lg))
        }
        GitPolicyViolation::ResetHardNeedsApproval => {
            (grants.has_op("git:repo-reset") && is_repo_target_allowed(workspace_root, td, lg))
                || (grants.has_op("git:worktree-reset")
                    && is_worktree_target_allowed(workspace_root, &grants.active_request, td, lg))
        }
    }
}

pub(super) fn collect_merged_git_violations(
    parsed: &ParsedCommand,
) -> (Vec<GitPolicyViolation>, Vec<GitPolicyEvent>) {
    let mut violations = parsed.collect_git_policy_violations();
    let events = parsed.collect_git_policy_events();
    for ev in &events {
        if !violations.contains(&ev.violation) {
            violations.push(ev.violation);
        }
    }
    (violations, events)
}

