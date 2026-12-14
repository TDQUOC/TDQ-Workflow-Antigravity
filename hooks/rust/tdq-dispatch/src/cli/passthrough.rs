//! Transparent Group C passthrough and script path resolution for the unified `tdq` CLI.

use crate::anti_hang::{
    record_otel_span, resolve_timeout_from_env, run_command_inherited_with_timeout_pgid, warn_log,
    OtelSpanRecord, DEFAULT_KILL_GRACE_MS, EXIT_STDIN_TIMEOUT,
};
use crate::cli::cli_log;
use crate::storage::now_iso_utc;
use std::env;
use std::ffi::OsStr;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::Duration;

const DEFAULT_PASSTHROUGH_TIMEOUT_SECS: u64 = 600;

/// Map a `tdq <group>` name or legacy CLI alias to its backing Python script filename.
pub fn script_for_group(group: &str) -> Option<&'static str> {
    match group.trim().to_ascii_lowercase().as_str() {
        "state" | "state-get" | "state-next" => Some("tdq_state.py"),
        "finish" => Some("tdq_finish.py"),
        "lint" | "doc-lint" => Some("doc_lint.py"),
        "mcp" | "mcp-policy" => Some("mcp_policy.py"),
        "budget" | "token-budget" => Some("token_budget.py"),
        "domains" | "domains-route" => Some("tdq_domains.py"),
        "ccr" => Some("tdq_ccr.py"),
        "archify" | "archify-hash" => Some("tdq_archify.py"),
        "plan" => Some("tdq_plan_scaffold.py"),
        "skill" => Some("skill_inventory.py"),
        "doc" | "url" => Some("tdq_doc_server.py"),
        "timing" => Some("tdq_timing.py"),
        "config" => Some("tdq_config.py"),
        "memory" => Some("tdq_memory.py"),
        "lease" => Some("tdq_lease.py"),
        "readiness" => Some("tdq_readiness.py"),
        "lsp" => Some("tdq_lsp.py"),
        "team" => Some("tdq_team.py"),
        "test" => Some("tdq_test.py"),
        "setup" => Some("tdq_setup.py"),
        "vision-diff" => Some("tdq_vision_diff.py"),
        "simulate" => Some("tdq_simulate_verify.py"),
        "bench" => Some("tdq_bench.py"),
        "graphify" => Some("tdq_graphify.py"),
        "i18n-check" => Some("i18n_check.py"),
        "devtool-mcp" => Some("tdq_devtool_mcp.py"),
        _ => None,
    }
}

fn candidate_script_dirs(workspace_root: &Path) -> Vec<PathBuf> {
    let mut dirs = Vec::new();
    if let Ok(pr) = env::var("TDQ_PLUGIN_ROOT") {
        let t = pr.trim();
        if !t.is_empty() {
            dirs.push(PathBuf::from(t).join("scripts"));
        }
    }
    if let Ok(exe) = env::current_exe() {
        if let Some(bin_dir) = exe.parent() {
            if let Some(pkg_dir) = bin_dir.parent() {
                dirs.push(pkg_dir.join("scripts"));
            }
        }
    }
    dirs.push(workspace_root.join("plugins").join("tdq-workflow-agy").join("scripts"));
    dirs.push(workspace_root.join("scripts"));
    if let Some(home) = env::var_os("USERPROFILE").or_else(|| env::var_os("HOME")) {
        dirs.push(
            PathBuf::from(home)
                .join(".gemini")
                .join("config")
                .join("plugins")
                .join("tdq-workflow-agy")
                .join("scripts"),
        );
    }
    dirs
}

/// Locate `<script_name>` across TDQ_PLUGIN_ROOT, executable sibling `../scripts`, workspace, and user plugin.
pub fn resolve_script_path(script_name: &str, workspace_root: &Path) -> Option<PathBuf> {
    for dir in candidate_script_dirs(workspace_root) {
        let cand = dir.join(script_name);
        if cand.is_file() {
            return Some(cand);
        }
    }
    None
}

fn is_windows_apps_stub(path: &Path) -> bool {
    path.to_string_lossy()
        .to_ascii_lowercase()
        .contains("windowsapps")
}

/// Resolve Python executable on `path_var`, skipping Windows Store `WindowsApps` stubs.
pub fn resolve_non_stub_python_with(
    path_var: Option<&OsStr>,
    is_windows: bool,
) -> Option<(PathBuf, &'static [&'static str])> {
    let groups: &[(&[&str], &[&str])] = if is_windows {
        &[
            (&["py.exe", "py"], &["-3", "-B", "-X", "utf8"]),
            (&["python.exe", "python3.exe", "python", "python3"], &["-B", "-X", "utf8"]),
        ]
    } else {
        &[
            (&["python3"], &["-B", "-X", "utf8"]),
            (&["python"], &["-B", "-X", "utf8"]),
        ]
    };
    let pv = path_var?;
    for (names, prefix) in groups {
        for dir in env::split_paths(pv) {
            if is_windows && is_windows_apps_stub(&dir) {
                continue;
            }
            for name in *names {
                let cand = dir.join(name);
                if cand.is_file() && (!is_windows || !is_windows_apps_stub(&cand)) {
                    return Some((cand, *prefix));
                }
            }
        }
    }
    None
}

fn passthrough_timeout() -> Duration {
    resolve_timeout_from_env(
        Some("TDQ_PASSTHROUGH_TIMEOUT_MS"),
        Some("TDQ_PASSTHROUGH_TIMEOUT_SEC"),
        Duration::from_secs(DEFAULT_PASSTHROUGH_TIMEOUT_SECS),
    )
}

fn spawn_python_script(script_path: &Path, args: &[String], workspace_root: &Path) -> std::io::Result<i32> {
    let path_var = env::var_os("PATH");
    let (prog, prefix) = resolve_non_stub_python_with(path_var.as_deref(), cfg!(windows))
        .ok_or_else(|| std::io::Error::new(std::io::ErrorKind::NotFound, "real python not found (WindowsApps stub excluded)"))?;
    let mut cmd = Command::new(&prog);
    cmd.args(prefix).arg(script_path).args(args);
    cmd.current_dir(workspace_root);
    // Prevent recursive loop: `tdq -> python -> tdq-dispatch cli` when passing through.
    cmd.env("TDQ_RUST_CLI", "0");
    let timeout = passthrough_timeout();
    let timeout_ms = u64::try_from(timeout.as_millis()).unwrap_or(u64::MAX);
    let out = run_command_inherited_with_timeout_pgid(
        cmd,
        timeout,
        Duration::from_millis(DEFAULT_KILL_GRACE_MS),
    )
    .map_err(std::io::Error::other)?;
    record_otel_span(workspace_root, &OtelSpanRecord {
        ts: now_iso_utc(),
        span: format!("passthrough:{}", script_path.file_name().and_then(|s| s.to_str()).unwrap_or("py")),
        duration_ms: out.duration_ms,
        timeout_ms,
        timed_out: out.timed_out,
        pgid_killed: out.pgid_killed,
        exit_code: out.exit_code,
    });
    if out.timed_out {
        warn_log("passthrough", &format!("timed out running {} after {}ms", script_path.display(), timeout_ms));
        return Ok(EXIT_STDIN_TIMEOUT);
    }
    Ok(out.exit_code)
}

/// Execute backing Python script with inherited stdio and `TDQ_RUST_CLI=0`.
pub fn run_passthrough_group_c(script_name: &str, args: &[String], workspace_root: &Path) -> i32 {
    let Some(script_path) = resolve_script_path(script_name, workspace_root) else {
        eprintln!("tdq error: backing script not found: {}", script_name);
        return 127;
    };
    cli_log("passthrough", &format!("{} ({} arg(s))", script_name, args.len()));
    match spawn_python_script(&script_path, args, workspace_root) {
        Ok(code) => code,
        Err(e) => {
            eprintln!("tdq error: failed running {}: {}", script_path.display(), e);
            1
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_script_for_group_mappings() {
        assert_eq!(script_for_group("state"), Some("tdq_state.py"));
        assert_eq!(script_for_group("FINISH"), Some("tdq_finish.py"));
        assert_eq!(script_for_group("lint"), Some("doc_lint.py"));
        assert_eq!(script_for_group("test"), Some("tdq_test.py"));
        assert_eq!(script_for_group("bench"), Some("tdq_bench.py"));
        assert_eq!(script_for_group("BENCH"), Some("tdq_bench.py"));
        assert_eq!(script_for_group("vision-diff"), Some("tdq_vision_diff.py"));
        assert_eq!(script_for_group("unknown-cmd"), None);
    }

    #[test]
    fn test_resolve_script_path_in_workspace() {
        let tmp = env::temp_dir().join(format!("tdq_passthrough_res_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&tmp);
        let scripts = tmp.join("plugins").join("tdq-workflow-agy").join("scripts");
        std::fs::create_dir_all(&scripts).unwrap();
        let target = scripts.join("tdq_state.py");
        std::fs::write(&target, "# dummy\n").unwrap();
        let found = resolve_script_path("tdq_state.py", &tmp);
        assert_eq!(found.as_deref(), Some(target.as_path()));
        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_windowsapps_stub_filtered_for_passthrough_python() {
        let tmp = env::temp_dir().join(format!("tdq_winapps_test_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&tmp);
        let stub_dir = tmp.join("Microsoft").join("WindowsApps");
        let real_dir = tmp.join("Python312");
        std::fs::create_dir_all(&stub_dir).unwrap();
        std::fs::create_dir_all(&real_dir).unwrap();
        std::fs::write(stub_dir.join("python.exe"), b"").unwrap();
        std::fs::write(real_dir.join("python.exe"), b"").unwrap();

        let joined = env::join_paths([&stub_dir, &real_dir]).unwrap();
        let (picked, _) = resolve_non_stub_python_with(Some(joined.as_os_str()), true).unwrap();
        assert_eq!(picked, real_dir.join("python.exe"));

        let stub_only = env::join_paths([&stub_dir]).unwrap();
        assert!(resolve_non_stub_python_with(Some(stub_only.as_os_str()), true).is_none());
        let _ = std::fs::remove_dir_all(&tmp);
    }
}
