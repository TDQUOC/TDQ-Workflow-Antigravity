//! Synchronous RTK rewrite and skip rules (< 0.5 ms pure-Rust fast path).

use crate::command_parser::{
    cmd_basename_no_exe, skip_command_wrappers, tokenize_command, ParsedCommand,
};
use serde_json::Value;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::Duration;

fn is_non_rtk_builtin(stem: &str) -> bool {
    matches!(
        stem,
        "echo" | "printf" | "cd" | "pwd" | "pushd" | "popd" | "true" | "false" | "exit"
            | "export" | "set" | "unset" | "alias" | "type" | "mkdir" | "rmdir" | "touch"
            | "cp" | "mv" | "rm" | "ln" | "chmod" | "chown" | "sleep" | "wait" | "test"
            | "write-output" | "set-location" | "get-location" | "new-item" | "remove-item"
            | "copy-item" | "move-item" | "out-null" | "select-object" | "format-table"
            | "sort-object" | "measure-object" | "ls" | "dir" | "cat" | "gc" | "gci"
            | "gl" | "sl" | "select-string" | "sls" | "get-content" | "get-childitem"
            | "where-object" | "foreach-object"
    )
}

fn git_subcommand_from_tokens(core: &[String]) -> Option<String> {
    if core.first().map(|t| cmd_basename_no_exe(t)).as_deref() != Some("git") {
        return None;
    }
    let mut skip_val = false;
    for tok in core.iter().skip(1) {
        if skip_val {
            skip_val = false;
            continue;
        }
        if !tok.starts_with('-') || tok == "--" {
            return Some(tok.to_ascii_lowercase());
        }
        if matches!(
            tok.as_str(),
            "-C" | "-c" | "--git-dir" | "--work-tree" | "--namespace" | "--super-prefix" | "--config-env"
        ) {
            skip_val = true;
        }
    }
    None
}

fn is_short_git_subcmd(trim_seg: &str) -> bool {
    let toks = tokenize_command(trim_seg);
    let core = skip_command_wrappers(&toks);
    let Some(sub) = git_subcommand_from_tokens(&core) else {
        return false;
    };
    matches!(
        sub.as_str(),
        "status" | "branch" | "switch" | "checkout" | "add" | "commit" | "merge"
            | "rebase" | "cherry-pick" | "tag" | "rev-parse" | "remote" | "config"
            | "ls-remote" | "stash" | "restore" | "reset" | "clean" | "push"
            | "pull" | "fetch" | "worktree" | "init"
    )
}

fn is_inline_py_rtk_skip(stem: &str, core: &[String]) -> bool {
    let is_py = matches!(stem, "py" | "python" | "python3") || stem.starts_with("python3.");
    is_py && core.iter().skip(1).any(|tok| tok == "-c")
}

fn has_json_or_structured_flag(core: &[String]) -> bool {
    for (idx, tok) in core.iter().enumerate() {
        let low = tok.to_ascii_lowercase();
        if low == "--json"
            || low.starts_with("--message-format")
            || low == "--format=json"
            || low == "--output-format=json"
        {
            return true;
        }
        if matches!(low.as_str(), "--format" | "--output-format")
            && core.get(idx + 1).is_some_and(|n| n.eq_ignore_ascii_case("json"))
        {
            return true;
        }
    }
    false
}

fn is_tdq_internal_invocation(stem: &str, core: &[String]) -> bool {
    if matches!(stem, "tdq" | "tdq-dispatch" | "doc_lint.py") || stem.starts_with("tdq_") {
        return true;
    }
    core.iter().skip(1).filter(|t| !t.starts_with('-')).any(|tok| {
        let base = tok.rsplit(['/', '\\']).next().unwrap_or(tok).to_ascii_lowercase();
        base == "doc_lint.py" || (base.starts_with("tdq_") && base.ends_with(".py"))
    })
}

fn is_test_runner_invocation(stem: &str, core: &[String]) -> bool {
    if matches!(stem, "pytest" | "py.test" | "vitest" | "jest" | "ava" | "mocha") {
        return true;
    }
    let first_non_flag = core
        .iter()
        .skip(1)
        .find(|t| !t.starts_with('-'))
        .map(|s| s.to_ascii_lowercase());
    match stem {
        "cargo" => matches!(first_non_flag.as_deref(), Some("test" | "nextest")),
        "go" | "npm" | "pnpm" | "yarn" | "bun" => {
            matches!(first_non_flag.as_deref(), Some("test" | "t"))
                || (first_non_flag.as_deref() == Some("run")
                    && core.iter().any(|t| t.to_ascii_lowercase().starts_with("test")))
        }
        "npx" => matches!(first_non_flag.as_deref(), Some("vitest" | "jest" | "mocha" | "playwright")),
        s if matches!(s, "py" | "python" | "python3") || s.starts_with("python3.") => core
            .windows(2)
            .any(|w| w[0] == "-m" && matches!(w[1].to_ascii_lowercase().as_str(), "pytest" | "unittest"))
            || core.iter().any(|t| matches!(t.to_ascii_lowercase().as_str(), "-mpytest" | "-munittest")),
        _ => false,
    }
}

fn segment_triggers_rtk_skip(trim_seg: &str, audit_role: bool) -> Option<bool> {
    let toks = tokenize_command(trim_seg);
    let core = skip_command_wrappers(&toks);
    let head = core.first()?;
    let low_head = head.to_ascii_lowercase();
    if low_head.contains(".venv") || low_head.contains("venv") || trim_seg.contains(".tdq-worktrees") {
        return Some(true);
    }
    let stem = cmd_basename_no_exe(head);
    if matches!(stem.as_str(), "rtk" | "grep" | "rg" | "egrep" | "fgrep")
        || is_tdq_internal_invocation(&stem, core)
        || has_json_or_structured_flag(core)
        || (stem == "node" && core.iter().skip(1).any(|t| t == "--test"))
    {
        return Some(true);
    }
    let git_sub = git_subcommand_from_tokens(core);
    if git_sub.as_deref() == Some("grep") {
        return Some(true);
    }
    if audit_role && (git_sub.as_deref() == Some("diff") || is_test_runner_invocation(&stem, core)) {
        return Some(true);
    }
    let is_builtin = is_non_rtk_builtin(&stem)
        || (stem == "git" && is_short_git_subcmd(trim_seg))
        || is_inline_py_rtk_skip(&stem, core);
    Some(!is_builtin).filter(|&non_b| non_b).map(|_| false)
}

pub(super) fn should_skip_rtk_rewrite(
    cmd: &str,
    role_opt: Option<&str>,
    parsed: &ParsedCommand,
) -> bool {
    if std::env::var("TDQ_RTK").as_deref() == Ok("0")
        || std::env::var("RTK_DISABLED").as_deref() == Ok("1")
        || cmd.trim().is_empty()
        || cmd.len() > 32768
    {
        return true;
    }
    let low_cmd = cmd.to_ascii_lowercase();
    if low_cmd.contains("$env:")
        || low_cmd.contains("[environment]::")
        || low_cmd.contains("set-variable")
        || cmd.contains("$(")
        || cmd.contains('`')
    {
        return true;
    }
    let audit_role = role_opt.is_some_and(|r| {
        let low = r.to_ascii_lowercase();
        low.contains("qc") || low.contains("reviewer") || low.contains("security")
    });
    let (mut non_empty, mut all_builtins) = (0usize, true);
    for seg in &parsed.segments {
        let trim_seg = seg.trim();
        if trim_seg.is_empty() {
            continue;
        }
        non_empty += 1;
        match segment_triggers_rtk_skip(trim_seg, audit_role) {
            Some(true) => return true,
            Some(false) => all_builtins = false,
            None => {}
        }
    }
    non_empty == 0 || all_builtins
}

fn is_disallowed_bin_path(path: &Path) -> bool {
    let low = path.to_string_lossy().to_ascii_lowercase();
    if low.contains("windowsapps") {
        return true;
    }
    if cfg!(windows) && (low.ends_with(".cmd") || low.ends_with(".bat") || low.ends_with(".com")) {
        return true;
    }
    false
}

fn is_executable_file(path: &Path) -> bool {
    let Ok(meta) = std::fs::metadata(path) else {
        return false;
    };
    if !meta.is_file() || is_disallowed_bin_path(path) {
        return false;
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        meta.permissions().mode() & 0o111 != 0
    }
    #[cfg(not(unix))]
    {
        true
    }
}

pub(super) fn locate_rtk_binary() -> Option<(PathBuf, bool)> {
    if let Ok(env_bin) = std::env::var("TDQ_RTK_BIN") {
        let trimmed = env_bin.trim();
        if !trimmed.is_empty() {
            let p = PathBuf::from(trimmed);
            return is_executable_file(&p).then_some((p, true));
        }
    }
    let exe_name = if cfg!(windows) { "rtk.exe" } else { "rtk" };
    let cwd = std::env::current_dir().ok();
    if let Some(path_os) = std::env::var_os("PATH") {
        for dir in std::env::split_paths(&path_os) {
            if dir.as_os_str().is_empty()
                || dir == Path::new(".")
                || cwd.as_deref() == Some(dir.as_path())
            {
                continue;
            }
            let cand = dir.join(exe_name);
            if is_executable_file(&cand) {
                return Some((cand, true));
            }
        }
    }
    let home = std::env::var_os("USERPROFILE")
        .or_else(|| std::env::var_os("HOME"))
        .map(PathBuf::from)?;
    let local_cand = home.join(".local").join("bin").join(exe_name);
    is_executable_file(&local_cand).then_some((local_cand, false))
}

pub(super) fn qualify_rtk_ps(rewritten: &str, bin: &Path, on_path: bool) -> String {
    if !cfg!(windows) || on_path {
        return rewritten.to_string();
    }
    let trimmed = rewritten.trim_start();
    if trimmed == "rtk" || trimmed.starts_with("rtk ") || trimmed.starts_with("rtk\t") {
        let quoted = bin.to_string_lossy().replace('\'', "''");
        return format!("& '{}'{}", quoted, &trimmed[3..]);
    }
    rewritten.to_string()
}

fn direct_python_pytest_rewrite(toks: &[&str]) -> Option<String> {
    let head = toks.first()?.to_ascii_lowercase();
    if !matches!(head.as_str(), "py" | "python" | "python3") && !head.starts_with("python3.") {
        return None;
    }
    let mut i = 1usize;
    while i < toks.len() {
        if toks[i] == "-m" && toks.get(i + 1).is_some_and(|s| s.eq_ignore_ascii_case("pytest")) {
            let tail = toks[i + 2..].join(" ");
            return Some(if tail.is_empty() { "rtk pytest".to_string() } else { format!("rtk pytest {}", tail) });
        }
        if toks[i].eq_ignore_ascii_case("-mpytest") {
            let tail = toks[i + 1..].join(" ");
            return Some(if tail.is_empty() { "rtk pytest".to_string() } else { format!("rtk pytest {}", tail) });
        }
        if matches!(toks[i], "-3" | "-2" | "-B" | "-u" | "-E" | "-s" | "-S") {
            i += 1;
            continue;
        }
        if matches!(toks[i], "-X" | "-W") {
            i += 2;
            continue;
        }
        return None;
    }
    None
}

fn direct_single_cmd_rewrite(trimmed: &str, toks: &[&str]) -> Option<String> {
    if let Some(py_rw) = direct_python_pytest_rewrite(toks) {
        return Some(py_rw);
    }
    let head = toks.first()?.to_ascii_lowercase();
    let sub = toks.get(1).map(|s| s.to_ascii_lowercase());
    let rest = toks[1..].join(" ");
    let owned: Vec<String> = toks.iter().map(|s| (*s).to_string()).collect();
    if let Some(sub) = git_subcommand_from_tokens(&owned) {
        return matches!(sub.as_str(), "diff" | "log" | "show").then(|| format!("rtk {}", trimmed));
    }
    match head.as_str() {
        "cargo" if matches!(sub.as_deref(), Some("test" | "clippy" | "check" | "build")) => Some(format!("rtk {}", trimmed)),
        "go" if sub.as_deref() == Some("test") => Some(format!("rtk {}", trimmed)),
        "npm" | "pnpm" if matches!(sub.as_deref(), Some("test" | "t")) => Some(format!("rtk {}", trimmed)),
        "pytest" | "ruff" | "vitest" | "jest" | "fd" => Some(format!("rtk {}", trimmed)),
        "eslint" => Some(if rest.is_empty() { "rtk lint".to_string() } else { format!("rtk lint {}", rest) }),
        _ => None,
    }
}

pub(super) fn try_direct_rtk_rewrite(cmd: &str, bin: &Path, on_path: bool) -> Option<String> {
    let trimmed = cmd.trim();
    if trimmed.is_empty()
        || trimmed.contains([';', '|', '&', '>', '<', '\n', '\r', '$', '`', '"', '\''])
    {
        return None;
    }
    let toks: Vec<&str> = trimmed.split_whitespace().collect();
    let rewritten = direct_single_cmd_rewrite(trimmed, &toks)?;
    Some(qualify_rtk_ps(&rewritten, bin, on_path))
}

fn rtk_probe_cache_disallows(workspace_root: &Path, state_root: &Path, bin: &Path) -> bool {
    let candidates = [
        state_root.join("docs/tdq/.tdq-runtime/rtk-probe.json"),
        workspace_root.join("docs/tdq/.tdq-runtime/rtk-probe.json"),
        state_root.join(".tdq-runtime/rtk-probe.json"),
        workspace_root.join(".tdq-runtime/rtk-probe.json"),
    ];
    let Some(val) = candidates
        .iter()
        .find_map(|p| std::fs::read_to_string(p).ok().and_then(|s| serde_json::from_str::<Value>(&s).ok()))
    else {
        return false;
    };
    if val.get("valid").and_then(|v| v.as_bool()) == Some(false) {
        let cached_path = val.get("path").and_then(|v| v.as_str()).unwrap_or("");
        return cached_path.is_empty() || Path::new(cached_path) == bin;
    }
    false
}

pub(super) fn try_rtk_rewrite_with_state(
    cmd: &str,
    role_opt: Option<&str>,
    parsed: &ParsedCommand,
    workspace_root: &Path,
    state_root: &Path,
) -> Option<String> {
    if should_skip_rtk_rewrite(cmd, role_opt, parsed) {
        return None;
    }
    let (bin, on_path) = locate_rtk_binary()?;
    if rtk_probe_cache_disallows(workspace_root, state_root, &bin) {
        return None;
    }
    if let Some(fast) = try_direct_rtk_rewrite(cmd, &bin, on_path) {
        return Some(fast);
    }
    let mut proc_cmd = Command::new(&bin);
    proc_cmd
        .args(["rewrite", "--", cmd])
        .current_dir(workspace_root)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::null());
    let out = crate::anti_hang::run_command_with_timeout_pgid(
        proc_cmd,
        Duration::from_millis(50),
        Duration::from_millis(10),
    )
    .ok()?;
    if out.timed_out || !matches!(out.exit_code, 0 | 3) {
        return None;
    }
    let stdout_str = String::from_utf8_lossy(&out.stdout);
    let rewritten = stdout_str.trim();
    if rewritten.is_empty() || rewritten == cmd.trim() {
        return None;
    }
    Some(qualify_rtk_ps(rewritten, &bin, on_path))
}

#[allow(dead_code)]
pub(super) fn try_rtk_rewrite(
    cmd: &str,
    role_opt: Option<&str>,
    parsed: &ParsedCommand,
    workspace_root: &Path,
) -> Option<String> {
    try_rtk_rewrite_with_state(cmd, role_opt, parsed, workspace_root, workspace_root)
}
