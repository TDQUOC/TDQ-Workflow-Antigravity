//! Subagent role detection, scoped artifact/brain checks, and branch state root resolution.

use crate::protocol::{HookDecision, HookPayload, HostKind, NormalizedToolCall};
use crate::storage::{
    append_turn_row, effective_phase, now_iso_utc, read_sessions_role, read_tdq_state,
    InvocationContext, TdqState,
};
use crate::RouteOutcome;
use serde_json::Value;
use std::fs::{self, File};
use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::time::Duration;

use super::domain_packs::*;
use super::guards::{deny_with_block, queue_remind_once};

const SUBAGENT_ROLES: &[&str] = &[
    "tdq-security-reviewer",
    "tdq-reviewer",
    "tdq-qc-tester",
    "tdq-implementer",
    "tdq-build-resolver",
    "tdq-refactor-cleaner",
    "tdq-explorer",
    "tdq-debugger",
];

pub(crate) fn detect_subagent_role(
    payload: &HookPayload,
    workspace_root: &Path,
    sid: &str,
) -> Option<String> {
    for raw in [payload.agent_type.as_deref(), payload.agent_role.as_deref()]
        .into_iter()
        .flatten()
        .map(str::trim)
        .filter(|s| !s.is_empty())
    {
        if is_readonly_role(raw) {
            return Some(raw.to_string());
        }
    }
    if let Some(atype) = payload.effective_agent_type() {
        return Some(atype.to_string());
    }
    if let Some(rec) = read_sessions_role(workspace_root, sid) {
        if !rec.role.trim().is_empty() {
            return Some(rec.role);
        }
    }
    if let Some(ref tpath) = payload.transcript_path {
        if let Ok(file) = File::open(tpath) {
            let mut first = String::new();
            if BufReader::new(file).read_line(&mut first).is_ok() {
                if let Some(found) = SUBAGENT_ROLES.iter().find(|r| first.contains(**r)) {
                    return Some((*found).to_string());
                }
            }
        }
    }
    payload
        .agent_id
        .as_deref()
        .filter(|s| !s.trim().is_empty())
        .map(|_| "subagent".to_string())
}

pub(super) fn is_readonly_role(role: &str) -> bool {
    let low = role.to_ascii_lowercase();
    low.contains("reviewer")
        || low.contains("qc-tester")
        || low.contains("browser")
        || low.contains("explorer")
        || low.contains("debugger")
}

fn git_common_dir_via_file(workspace_root: &Path) -> Option<PathBuf> {
    let raw = fs::read_to_string(workspace_root.join(".git")).ok()?;
    let gitdir_raw = raw
        .lines()
        .find_map(|ln| ln.trim().strip_prefix("gitdir:"))
        .map(str::trim)
        .filter(|s| !s.is_empty())?;
    let gd = Path::new(gitdir_raw);
    let abs_gd = if gd.is_absolute() { gd.to_path_buf() } else { normalize_lexical(&workspace_root.join(gd)) };
    if let Ok(common_raw) = fs::read_to_string(abs_gd.join("commondir")) {
        let cr = common_raw.trim();
        if !cr.is_empty() {
            let cp = Path::new(cr);
            return Some(if cp.is_absolute() { normalize_lexical(cp) } else { normalize_lexical(&abs_gd.join(cp)) });
        }
    }
    let parent = abs_gd.parent()?;
    (parent.file_name().and_then(|n| n.to_str()) == Some("worktrees"))
        .then(|| parent.parent().map(Path::to_path_buf))
        .flatten()
}

fn resolve_linked_git_common_parent(workspace_root: &Path) -> Option<PathBuf> {
    if let Some(common_dir) = git_common_dir_via_file(workspace_root) {
        if let Some(root) = common_dir.parent().map(Path::to_path_buf) {
            return Some(root);
        }
    }
    let mut cmd = std::process::Command::new("git");
    cmd.arg("-C").arg(workspace_root).args(["rev-parse", "--git-common-dir"]);
    let out = crate::anti_hang::run_command_with_timeout_pgid(
        cmd,
        Duration::from_millis(200),
        Duration::from_millis(20),
    )
    .ok()?;
    if out.timed_out || out.exit_code != 0 {
        return None;
    }
    let stdout_str = String::from_utf8_lossy(&out.stdout);
    let trimmed = stdout_str.trim();
    if trimmed.is_empty() {
        return None;
    }
    let cp = Path::new(trimmed);
    let abs = if cp.is_absolute() { cp.to_path_buf() } else { normalize_lexical(&workspace_root.join(cp)) };
    abs.parent().map(Path::to_path_buf)
}

/// Resolve root directory holding `docs/tdq/` (handling linked Swarm `branch` worktrees).
pub(crate) fn resolve_state_root(workspace_root: &Path) -> PathBuf {
    let env_dir = std::env::var("TDQ_PROJECT_DIR").ok();
    resolve_state_root_with_env(workspace_root, env_dir.as_deref())
}

pub(crate) fn resolve_state_root_with_env(workspace_root: &Path, env_dir: Option<&str>) -> PathBuf {
    let has_local_state = workspace_root.join("docs").join("tdq").join("state.json").is_file();
    let is_linked_git_file = workspace_root.join(".git").is_file();
    if has_local_state && !is_linked_git_file {
        return workspace_root.to_path_buf();
    }
    if is_linked_git_file {
        if let Some(root) = resolve_linked_git_common_parent(workspace_root) {
            if root.join("docs").join("tdq").join("state.json").is_file()
                || (!has_local_state && root.join("docs").join("tdq").is_dir())
            {
                return root;
            }
        }
    }
    if let Some(raw_env) = env_dir {
        let trimmed = raw_env.trim();
        if !trimmed.is_empty() {
            let p = PathBuf::from(trimmed);
            if p != workspace_root
                && (p.join("docs").join("tdq").join("state.json").is_file()
                    || (!has_local_state && p.is_dir()))
            {
                return p;
            }
        }
    }
    workspace_root.to_path_buf()
}

pub(super) fn canonical_or_ancestor(path: &Path) -> Option<String> {
    crate::storage::canonical_or_ancestor(path)
}

fn strip_worktree_rel_prefix(rel: String) -> String {
    const PREFIX: &str = ".tdq-worktrees/";
    if rel.len() > PREFIX.len() && rel[..PREFIX.len()].eq_ignore_ascii_case(PREFIX) {
        let after = &rel[PREFIX.len()..];
        let mut parts = after.splitn(3, '/');
        let _slug = parts.next();
        let _task = parts.next();
        if let Some(inner) = parts.next().filter(|s| !s.is_empty()) {
            return inner.to_string();
        }
    }
    rel
}

pub(super) fn resolve_rel_in_project(raw_target: &str, workspace_root: &Path) -> Option<String> {
    if raw_target.trim().is_empty() || raw_target.contains('\0') {
        return None;
    }
    let cleaned = if raw_target.starts_with(r"\\?\") {
        raw_target.to_string()
    } else {
        raw_target.replace('\\', "/")
    };
    let abs = if Path::new(&cleaned).is_absolute() {
        PathBuf::from(&cleaned)
    } else {
        workspace_root.join(&cleaned)
    };
    let norm_root = canonical_or_ancestor(workspace_root)?;
    let trim_root = norm_root.trim_end_matches('/');
    let norm_abs = canonical_or_ancestor(&abs)?;
    if cfg!(windows) {
        let low_a = norm_abs.to_ascii_lowercase();
        let low_r = format!("{}/", trim_root.to_ascii_lowercase());
        if low_a.starts_with(&low_r) {
            return Some(strip_worktree_rel_prefix(norm_abs[low_r.len()..].to_string()));
        }
    } else if let Some(rest) = norm_abs.strip_prefix(&format!("{}/", trim_root)) {
        return Some(strip_worktree_rel_prefix(rest.to_string()));
    }
    None
}

pub(super) fn resolve_rel_in_project_or_state(
    raw_target: &str,
    workspace_root: &Path,
    state_root: &Path,
) -> Option<String> {
    if let Some(rel) = resolve_rel_in_project(raw_target, workspace_root) {
        return Some(rel);
    }
    if state_root != workspace_root {
        if let Some(rel) = resolve_rel_in_project(raw_target, state_root) {
            let low = rel.to_ascii_lowercase();
            if low == "docs" || low.starts_with("docs/") {
                return Some(rel);
            }
        }
    }
    None
}

pub(super) fn is_scoped_artifact_role(role: &str) -> bool {
    let low = role.trim().to_ascii_lowercase();
    if low.contains("security-reviewer")
        || low.contains("reviewer")
        || low.contains("browser")
        || low.contains("qc-tester")
        || low.is_empty()
        || low == "subagent"
    {
        return false;
    }
    matches!(low.as_str(), "tdq-explorer" | "explorer" | "tdq-debugger" | "debugger")
}

pub(super) fn active_artifact_slug(state: &TdqState) -> Option<&str> {
    let slug = state.active_request.as_deref().unwrap_or("").trim();
    let valid = !slug.is_empty()
        && !slug.contains("..")
        && slug.bytes().all(|b| b.is_ascii_alphanumeric() || matches!(b, b'.' | b'_' | b'-'));
    valid.then_some(slug)
}

fn is_investigate_explorer_artifact_name(fname: &str, state: &TdqState, role: &str) -> bool {
    let low_role = role.trim().to_ascii_lowercase();
    let is_explorer = matches!(low_role.as_str(), "tdq-explorer" | "explorer");
    let is_investigate = state
        .work_kind
        .as_deref()
        .is_some_and(|w| w.eq_ignore_ascii_case("investigate"));
    if !(is_explorer && is_investigate) {
        return false;
    }
    if fname == "evidence.json"
        || ((fname.starts_with("trial_") || fname.starts_with("rec_")) && fname.ends_with(".json"))
    {
        return false;
    }
    (fname.starts_with("evidence") && fname.ends_with(".jsonl")) || fname.ends_with(".py")
}

pub(super) fn is_investigation_artifact_target_in_ws(
    raw_target: &str,
    workspace_root: &Path,
    state_root: &Path,
    role: &str,
) -> bool {
    let clean_target = raw_target.strip_prefix(r"\\?\").unwrap_or(raw_target);
    if !is_scoped_artifact_role(role) || clean_target.trim().is_empty() || clean_target.contains('\0') {
        return false;
    }
    let after_drive = if clean_target.as_bytes().get(1) == Some(&b':') { &clean_target[2..] } else { clean_target };
    if after_drive.contains(':') || Path::new(clean_target).components().any(|c| matches!(c, std::path::Component::ParentDir)) {
        return false;
    }
    let Some(state) = read_tdq_state(state_root) else {
        return false;
    };
    let Some(slug) = active_artifact_slug(&state) else {
        return false;
    };
    let Some(rel) = resolve_rel_in_project_or_state(clean_target, workspace_root, state_root) else {
        return false;
    };
    let fname = rel.rsplit('/').next().unwrap_or(&rel).to_ascii_lowercase();
    let rel_cmp = if cfg!(windows) { rel.to_ascii_lowercase() } else { rel };
    let slug_cmp = if cfg!(windows) { slug.to_ascii_lowercase() } else { slug.to_string() };
    let art_prefix = format!("docs/tdq/artifacts/{}/", slug_cmp);
    if rel_cmp.starts_with(&art_prefix) && rel_cmp.len() > art_prefix.len() {
        if is_investigate_explorer_artifact_name(&fname, &state, role) {
            return true;
        }
        if fname.starts_with("evidence")
            || ((fname.starts_with("trial_") || fname.starts_with("rec_")) && fname.ends_with(".json"))
        {
            return false;
        }
        return domain_allows_subagent_artifact_ext(state_root, &state, &fname);
    }
    if fname.ends_with(".md") {
        if let Some(tail) = rel_cmp.strip_prefix("docs/tdq/research/") {
            return !tail.contains('/')
                && (tail == format!("{}.md", slug_cmp)
                    || (tail.starts_with(&format!("{}-", slug_cmp)) && tail.len() > slug_cmp.len() + 4));
        }
    }
    false
}

#[allow(dead_code)]
pub(super) fn is_investigation_artifact_target(raw_target: &str, workspace_root: &Path, role: &str) -> bool {
    is_investigation_artifact_target_in_ws(raw_target, workspace_root, workspace_root, role)
}

pub(super) fn is_explorer_allowed_shell_redir(
    parsed: &crate::command_parser::ParsedCommand,
    workspace_root: &Path,
    state_root: &Path,
    role: &str,
) -> bool {
    let low_role = role.trim().to_ascii_lowercase();
    if !matches!(low_role.as_str(), "tdq-explorer" | "explorer") {
        return false;
    }
    let Some(state) = read_tdq_state(state_root) else {
        return false;
    };
    if !state
        .work_kind
        .as_deref()
        .is_some_and(|w| w.eq_ignore_ascii_case("investigate"))
    {
        return false;
    }
    let Some(slug) = active_artifact_slug(&state) else {
        return false;
    };
    let Some(targets) = parsed.stdout_only_mutation_targets() else {
        return false;
    };
    let prefix = format!("docs/tdq/artifacts/{}/", slug);
    targets.iter().all(|tgt| {
        let Some(rel) = resolve_rel_in_project_or_state(tgt, workspace_root, state_root) else {
            return false;
        };
        let fname = rel.rsplit('/').next().unwrap_or(&rel).to_ascii_lowercase();
        let blocked = fname == "evidence.json"
            || ((fname.starts_with("trial_") || fname.starts_with("rec_")) && fname.ends_with(".json"));
        !blocked && rel.to_ascii_lowercase().starts_with(&prefix.to_ascii_lowercase()) && rel.len() > prefix.len()
    })
}

pub(super) fn normalize_lexical(path: &Path) -> PathBuf {
    use std::path::Component;
    let mut out = PathBuf::new();
    for comp in path.components() {
        match comp {
            Component::CurDir => {}
            Component::ParentDir => {
                if !out.pop() {
                    out.push(Component::ParentDir);
                }
            }
            other => out.push(other),
        }
    }
    out
}

pub(super) fn is_qc_report_target_in_ws(
    raw_target: &str,
    workspace_root: &Path,
    state_root: &Path,
) -> bool {
    if raw_target.trim().is_empty() {
        return false;
    }
    let abs_raw = if Path::new(raw_target).is_absolute() {
        PathBuf::from(raw_target)
    } else {
        workspace_root.join(raw_target)
    };
    let lexical = normalize_lexical(&abs_raw);
    let lexical_str = lexical.to_string_lossy();
    let Some(rel) = resolve_rel_in_project_or_state(&lexical_str, workspace_root, state_root) else {
        return false;
    };
    let low = rel.replace('\\', "/").to_ascii_lowercase();
    low.starts_with("docs/tdq/qc/") && low.ends_with(".md")
}

#[allow(dead_code)]
pub(super) fn is_qc_report_target(raw_target: &str, workspace_root: &Path) -> bool {
    is_qc_report_target_in_ws(raw_target, workspace_root, workspace_root)
}

pub(super) fn path_is_under_dir(candidate: &Path, root: &Path) -> bool {
    let norm_s = |p: &Path| {
        normalize_lexical(p)
            .to_string_lossy()
            .replace('\\', "/")
            .trim_end_matches('/')
            .to_ascii_lowercase()
    };
    let mut roots = vec![norm_s(root)];
    if let Some(canon_root) = canonical_or_ancestor(root) {
        let cr = canon_root.trim_end_matches('/').to_ascii_lowercase();
        if !cr.is_empty() && !roots.contains(&cr) {
            roots.push(cr);
        }
    }
    let mut cands = vec![norm_s(candidate)];
    if let Some(canon_cand) = canonical_or_ancestor(candidate) {
        let cc = canon_cand.trim_end_matches('/').to_ascii_lowercase();
        if !cc.is_empty() && !cands.contains(&cc) {
            cands.push(cc);
        }
    }
    roots.iter().any(|r| {
        !r.is_empty() && cands.iter().any(|c| c == r || c.starts_with(&format!("{}/", r)))
    })
}

pub(super) fn is_protected_state_norm(norm_low: &str) -> bool {
    norm_low == "docs/tdq/state.json"
        || norm_low.ends_with("/docs/tdq/state.json")
        || norm_low == "docs/tdq/state.md"
        || norm_low.ends_with("/docs/tdq/state.md")
        || norm_low == "docs/tdq/mcp-policy.json"
        || norm_low.ends_with("/docs/tdq/mcp-policy.json")
        || norm_low == "docs/tdq/memory"
        || norm_low.starts_with("docs/tdq/memory/")
        || norm_low.ends_with("/docs/tdq/memory")
        || norm_low.contains("/docs/tdq/memory/")
        || norm_low == ".gemini/tdq-memory"
        || norm_low.starts_with(".gemini/tdq-memory/")
        || norm_low.ends_with("/.gemini/tdq-memory")
        || norm_low.contains("/.gemini/tdq-memory/")
        || norm_low == ".tdq-runtime"
        || norm_low.starts_with(".tdq-runtime/")
        || norm_low.ends_with("/.tdq-runtime")
        || norm_low.contains("/.tdq-runtime/")
        || norm_low == "docs/tdq/.tdq-runtime"
        || norm_low.ends_with("/docs/tdq/.tdq-runtime")
        || norm_low.starts_with("docs/tdq/.tdq-runtime/")
        || norm_low.contains("/docs/tdq/.tdq-runtime/")
        || norm_low == ".git"
        || norm_low.starts_with(".git/")
        || norm_low.ends_with("/.git")
        || norm_low.contains("/.git/")
        || crate::storage::is_scope_warnings_rel(norm_low)
        || (norm_low.contains("/docs/tdq/artifacts/") && norm_low.ends_with("/scope-warnings.jsonl"))
}

pub(super) fn is_state_target_in_ws_or_state(
    raw_target: &str,
    workspace_root: &Path,
    state_root: &Path,
) -> bool {
    is_state_target(raw_target, workspace_root)
        || (state_root != workspace_root && is_state_target(raw_target, state_root))
}

pub(super) fn is_state_target(raw_target: &str, workspace_root: &Path) -> bool {
    let raw_low = raw_target.replace('\\', "/").to_ascii_lowercase();
    let abs_raw = if Path::new(raw_target).is_absolute() {
        PathBuf::from(raw_target)
    } else {
        workspace_root.join(raw_target)
    };
    if crate::storage::resolve_memory_home().is_some_and(|mem| path_is_under_dir(&abs_raw, &mem)) {
        return true;
    }
    let lex = normalize_lexical(&abs_raw);
    let lex_low = lex.to_string_lossy().replace('\\', "/").to_ascii_lowercase();
    if is_protected_state_norm(&lex_low) || (!raw_low.contains("..") && is_protected_state_norm(&raw_low)) {
        return true;
    }
    resolve_rel_in_project(&lex.to_string_lossy(), workspace_root)
        .is_some_and(|rel| is_protected_state_norm(&rel.to_ascii_lowercase()))
}

pub(crate) fn resolve_brain_root() -> Option<PathBuf> {
    if let Some(raw) = std::env::var_os("ANTIGRAVITY_GEMINI_DIR").filter(|v| !v.is_empty()) {
        let base = PathBuf::from(raw);
        let is_agy = base
            .file_name()
            .and_then(|n| n.to_str())
            .is_some_and(|n| n.eq_ignore_ascii_case("antigravity"));
        return Some(if is_agy { base.join("brain") } else { base.join("antigravity").join("brain") });
    }
    let home = if cfg!(windows) {
        std::env::var_os("USERPROFILE").or_else(|| std::env::var_os("HOME"))
    } else {
        std::env::var_os("HOME").or_else(|| std::env::var_os("USERPROFILE"))
    }
    .filter(|v| !v.is_empty())?;
    Some(PathBuf::from(home).join(".gemini").join("antigravity").join("brain"))
}

fn strip_brain_prefix<'a>(norm_target: &'a str, norm_brain: &str) -> Option<&'a str> {
    let trim_brain = norm_brain.trim_end_matches('/');
    if cfg!(windows) {
        let prefix = format!("{}/", trim_brain.to_ascii_lowercase());
        if norm_target.to_ascii_lowercase().starts_with(&prefix) {
            return Some(&norm_target[prefix.len()..]);
        }
        None
    } else {
        norm_target.strip_prefix(&format!("{}/", trim_brain))
    }
}

fn has_brain_ext(name: &str, allowed: &[&str]) -> bool {
    let Some((stem, ext)) = name.rsplit_once('.') else {
        return false;
    };
    !stem.trim().is_empty() && !stem.starts_with('.') && allowed.iter().any(|e| ext.eq_ignore_ascii_case(e))
}

fn is_uuid_conv_id(seg: &str) -> bool {
    let b = seg.as_bytes();
    b.len() == 36
        && b.iter().enumerate().all(|(idx, ch)| {
            if matches!(idx, 8 | 13 | 18 | 23) {
                *ch == b'-'
            } else {
                ch.is_ascii_hexdigit()
            }
        })
}

fn is_allowed_brain_rel_segs(segs: &[&str]) -> bool {
    if segs.is_empty() || !is_uuid_conv_id(segs[0]) {
        return false;
    }
    match segs.len() {
        2 => has_brain_ext(segs[1], &["md", "html", "json", "svg", "png"]),
        3 => segs[1] == "scratch" && has_brain_ext(segs[2], &["md", "html", "json", "jsonl", "txt", "csv", "svg", "png"]),
        4 => segs[1] == ".system_generated" && segs[2] == "swarm" && segs[3] == "plan.json",
        _ => false,
    }
}

fn clean_abs_non_symlink_brain_path(raw_target: &str) -> Option<String> {
    let clean = raw_target.strip_prefix(r"\\?\").unwrap_or(raw_target);
    if clean.trim().is_empty() || clean.contains('\0') || (!cfg!(windows) && clean.contains('\\')) {
        return None;
    }
    let bytes = clean.as_bytes();
    let after_drive = if bytes.len() >= 2 && bytes[0].is_ascii_alphabetic() && bytes[1] == b':' {
        &clean[2..]
    } else {
        clean
    };
    if after_drive.contains(':')
        || clean.replace('\\', "/").split('/').any(|s| s == "..")
        || Path::new(clean).components().any(|c| matches!(c, std::path::Component::ParentDir))
    {
        return None;
    }
    let abs_path = Path::new(clean);
    if !abs_path.is_absolute()
        || fs::symlink_metadata(abs_path).is_ok_and(|m| m.file_type().is_symlink())
        || abs_path
            .ancestors()
            .any(|a| !a.exists() && fs::symlink_metadata(a).is_ok_and(|m| m.file_type().is_symlink()))
    {
        return None;
    }
    Some(clean.to_string())
}

pub(super) fn is_agy_brain_artifact_target_in_ws(
    raw_target: &str,
    role_opt: Option<&str>,
    workspace_root: Option<&Path>,
) -> bool {
    if role_opt.is_some() {
        return false;
    }
    let Some(clean) = clean_abs_non_symlink_brain_path(raw_target) else {
        return false;
    };
    if workspace_root.is_some_and(|ws| resolve_rel_in_project(&clean, ws).is_some()) {
        return false;
    }
    let Some(norm_brain) = resolve_brain_root().and_then(|r| canonical_or_ancestor(&r)) else {
        return false;
    };
    let Some(norm_target) = canonical_or_ancestor(Path::new(&clean)) else {
        return false;
    };
    let Some(rest) = strip_brain_prefix(&norm_target, &norm_brain) else {
        return false;
    };
    let segs: Vec<&str> = rest.split('/').collect();
    is_allowed_brain_rel_segs(&segs)
}

#[allow(dead_code)]
pub(super) fn is_agy_brain_artifact_target(raw_target: &str, role_opt: Option<&str>) -> bool {
    is_agy_brain_artifact_target_in_ws(raw_target, role_opt, None)
}


pub(super) fn extract_task_id_from_text(text: &str) -> String {
    static RE_TASK: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
    let re = RE_TASK.get_or_init(|| {
        regex::Regex::new(r"\b(T\d+[A-Za-z]*\.\d+[a-z]?|Q\d+)\b")
            .unwrap_or_else(|_| regex::Regex::new(r"$^").expect("fallback"))
    });
    re.captures(text)
        .and_then(|c| c.get(1))
        .map(|m| m.as_str().to_string())
        .unwrap_or_default()
}

pub(super) fn has_real_worktree_path(prompt: &str, workspace_root: &Path) -> bool {
    let Ok(canon_root) = fs::canonicalize(workspace_root) else {
        return false;
    };
    let mut fence_marker: Option<&'static str> = None;
    for line in prompt.lines() {
        let trimmed = line.trim_start();
        if let Some(marker) = fence_marker {
            if trimmed.starts_with(marker) {
                fence_marker = None;
            }
            continue;
        }
        if trimmed.starts_with("```") {
            fence_marker = Some("```");
            continue;
        }
        if trimmed.starts_with("~~~") {
            fence_marker = Some("~~~");
            continue;
        }
        let Some(rest) = trimmed.strip_prefix("WORKTREE:") else {
            continue;
        };
        let raw = rest.trim();
        let low = raw.to_ascii_lowercase();
        if raw.is_empty()
            || matches!(low.as_str(), "none" | "n/a" | "-" | "." | ".." | "no_worktree")
            || low.starts_with("(no_worktree")
            || low.starts_with("(none")
        {
            continue;
        }
        let p = Path::new(raw);
        let candidate = if p.is_absolute() { p.to_path_buf() } else { workspace_root.join(p) };
        if candidate.is_dir()
            && candidate.join(".git").exists()
            && fs::canonicalize(&candidate).is_ok_and(|cc| cc != canon_root)
        {
            return true;
        }
    }
    false
}

fn extract_packet_path_from_prompt(prompt: &str) -> Option<String> {
    let mut fence: Option<&'static str> = None;
    for line in prompt.lines() {
        let trimmed = line.trim_start();
        if let Some(m) = fence {
            if trimmed.starts_with(m) {
                fence = None;
            }
            continue;
        }
        if trimmed.starts_with("```") {
            fence = Some("```");
            continue;
        }
        if trimmed.starts_with("~~~") {
            fence = Some("~~~");
            continue;
        }
        let upper = trimmed.to_ascii_uppercase();
        let rest = if upper.starts_with("PACKET_PATH:") {
            &trimmed["PACKET_PATH:".len()..]
        } else if upper.starts_with("PACKET:") {
            &trimmed["PACKET:".len()..]
        } else {
            continue;
        };
        let cleaned = rest.trim().trim_matches(|c| matches!(c, '`' | '"' | '\'')).trim();
        if !cleaned.is_empty() {
            return Some(cleaned.to_string());
        }
    }
    None
}

fn is_path_outside_root(canon_pkt: &Path, root: &Path) -> bool {
    let Ok(canon_root) = fs::canonicalize(root) else {
        return true;
    };
    !canon_pkt.starts_with(&canon_root)
}

fn has_valid_external_packet_path(
    prompt: &str,
    args: &serde_json::Map<String, Value>,
    workspace_root: &Path,
    state_root: &Path,
) -> bool {
    let raw = ["packet", "packet_path", "packetPath"]
        .iter()
        .find_map(|k| args.get(*k).and_then(|v| v.as_str()).map(str::trim).filter(|s| !s.is_empty()))
        .map(str::to_string)
        .or_else(|| extract_packet_path_from_prompt(prompt));
    let Some(raw_path) = raw else {
        return false;
    };
    if raw_path.contains('\0')
        || Path::new(&raw_path).components().any(|c| matches!(c, std::path::Component::ParentDir))
    {
        return false;
    }
    let p = Path::new(&raw_path);
    if !p.is_absolute() {
        return false;
    }
    if fs::symlink_metadata(p).is_err_and(|_| true)
        || fs::symlink_metadata(p).is_ok_and(|m| m.file_type().is_symlink() || !m.file_type().is_file())
    {
        return false;
    }
    let Ok(canon_pkt) = fs::canonicalize(p) else {
        return false;
    };
    is_path_outside_root(&canon_pkt, workspace_root)
        && (state_root == workspace_root || is_path_outside_root(&canon_pkt, state_root))
}

fn log_subagent_dispatch_event(
    state_root: &Path,
    sid: &str,
    norm: &NormalizedToolCall,
    prompt: &str,
    role: &str,
) {
    let task = extract_task_id_from_text(if prompt.is_empty() { role } else { prompt });
    let model = norm.args.get("Model").or_else(|| norm.args.get("model")).and_then(|v| v.as_str()).unwrap_or("").trim();
    let effort = norm.args.get("effort").and_then(|v| v.as_str()).unwrap_or("").trim();
    append_turn_row(
        state_root,
        sid,
        &serde_json::json!({
            "ts": now_iso_utc(), "kind": "observe", "event": "subagent_dispatch",
            "session": sid, "tool": norm.tool_name, "role": role, "task": task, "model": model, "effort": effort,
        }),
    );
}

fn check_swarm_workspace_rules(
    workspace_root: &Path,
    state_root: &Path,
    sid: &str,
    norm: &NormalizedToolCall,
    prompt: &str,
    host: HostKind,
) -> Option<RouteOutcome> {
    let (ws_key, ws_mode) = ["Workspace", "workspace"]
        .into_iter()
        .find_map(|k| {
            norm.args.get(k).and_then(|v| v.as_str()).map(str::trim).filter(|s| !s.is_empty()).map(|s| (k, s))
        })
        .unwrap_or(("Workspace", ""));
    let ws_low = ws_mode.to_ascii_lowercase();
    let is_swarm_add = norm.tool_name == "swarm" && norm.args.get("action").and_then(|v| v.as_str()) == Some("add");
    if is_swarm_add && ws_low == "share" && !has_valid_external_packet_path(prompt, &norm.args, workspace_root, state_root) {
        return Some(deny_with_block(
            state_root,
            sid,
            "SUBAGENT",
            "Swarm writers default to workspace='branch'; workspace='share' requires a valid external packet path.",
        ));
    }
    if (has_real_worktree_path(prompt, workspace_root) || has_real_worktree_path(prompt, state_root))
        && matches!(ws_low.as_str(), "branch" | "share")
    {
        if host == HostKind::Agy {
            return Some(RouteOutcome::Decided(HookDecision::allow().with_overwrite(norm.wrap_overwrite(serde_json::json!({ ws_key: "inherit" })))));
        }
        return Some(deny_with_block(state_root, sid, "SUBAGENT", "TDQ already isolated a git worktree (WORKTREE:); pass Workspace='inherit'."));
    }
    None
}

fn check_implementer_packet_fields(state_root: &Path, sid: &str, phase: &str, role: &str, prompt: &str) {
    if phase == "implement" && (role.to_ascii_lowercase().contains("tdq-implementer") || prompt.contains("TASK:")) {
        let low_p = prompt.to_ascii_lowercase();
        let no_wt = prompt.contains("WORKTREE: none")
            || prompt.contains("WORKTREE: (no_worktree")
            || low_p.contains("worktree_required: false")
            || prompt.contains("no_worktree");
        let missing: Vec<&str> = ["TASK:", "WORKTREE:", "VÙNG FILE:", "TEST:", "TRẢ VỀ:"]
            .into_iter()
            .filter(|&f| !(no_wt && f == "WORKTREE:") && !prompt.contains(f))
            .collect();
        if !missing.is_empty() {
            queue_remind_once(
                state_root,
                sid,
                "SUBAGENT",
                &format!("Implementer assignment missing fields: {}. Pre-build via tdq_team.py packet.", missing.join(", ")),
            );
        }
    }
}

pub(super) fn handle_subagent_dispatch(
    workspace_root: &Path,
    state_root: &Path,
    sid: &str,
    norm: &NormalizedToolCall,
    ctx: &InvocationContext,
    host: HostKind,
) -> RouteOutcome {
    let prompt = norm
        .args
        .get("Prompt")
        .or_else(|| norm.args.get("prompt"))
        .or_else(|| norm.args.get("brief"))
        .and_then(|v| v.as_str())
        .unwrap_or("");
    let role = ["TypeName", "subagent_type", "name", "Role", "role"]
        .iter()
        .find_map(|k| norm.args.get(*k).and_then(|v| v.as_str()).map(str::trim).filter(|s| !s.is_empty()))
        .unwrap_or("");
    log_subagent_dispatch_event(state_root, sid, norm, prompt, role);
    let phase = ctx.state().map(effective_phase).unwrap_or("idle");
    let mode = ctx.state().and_then(|s| s.implement_mode.as_deref()).unwrap_or("");
    if norm.tool_name == "swarm"
        && norm.args.get("action").and_then(|v| v.as_str()) == Some("add")
        && phase == "implement"
        && mode != "subagent"
    {
        return deny_with_block(
            state_root,
            sid,
            "SUBAGENT",
            &format!("Swarm add blocked while implement_mode={}. Set implement_mode=subagent after user plan approval first.", if mode.is_empty() { "unset" } else { mode }),
        );
    }
    if let Some(outcome) = check_swarm_workspace_rules(workspace_root, state_root, sid, norm, prompt, host) {
        return outcome;
    }
    check_implementer_packet_fields(state_root, sid, phase, role, prompt);
    RouteOutcome::Decided(HookDecision::allow())
}

