//! Multi-call Rust CLI subcommands (`tdq-dispatch cli <subcmd> ...`).
//! Return exit code `20` to signal the Python shim (`tdq_rust_cli.py`) to delegate to pure Python.

pub mod ccr_hash;
pub mod scanners;
pub mod state_cmd;

use crate::storage::now_iso_utc;
use std::path::{Path, PathBuf};

/// Exit code meaning "unsupported or fallback required — let Python run".
pub const DELEGATE_EXIT: i32 = 20;

/// Emit an ISO-8601 stderr diagnostic line unless `TDQ_LOG=0`.
pub fn cli_log(subcmd: &str, msg: &str) {
    if std::env::var("TDQ_LOG").as_deref() != Ok("0") {
        eprintln!("[{}] tdq-dispatch cli {}: {}", now_iso_utc(), subcmd, msg);
    }
}

/// Resolve CLI working directory from `--cwd`, `TDQ_PROJECT_DIR`, or fallback root.
pub fn resolve_cli_cwd(cwd_opt: Option<&str>, fallback: &Path) -> PathBuf {
    if let Some(raw) = cwd_opt.map(str::trim).filter(|s| !s.is_empty()) {
        return PathBuf::from(raw);
    }
    if let Ok(env_dir) = std::env::var("TDQ_PROJECT_DIR") {
        let trimmed = env_dir.trim();
        if !trimmed.is_empty() {
            return PathBuf::from(trimmed);
        }
    }
    fallback.to_path_buf()
}

/// Dispatch `tdq-dispatch cli [--expect-version <v>] <subcmd> [args...]`, returning exit code (`20` = fallback).
pub fn dispatch_cli(args: &[String], workspace_root: &Path) -> i32 {
    let mut idx = 0usize;
    if let Some(first) = args.first().map(String::as_str) {
        if first == "--expect-version" {
            let Some(expected) = args.get(1).map(String::as_str) else {
                cli_log("dispatch", "missing --expect-version value -> delegate");
                return DELEGATE_EXIT;
            };
            if expected.trim() != env!("CARGO_PKG_VERSION") {
                cli_log("dispatch", "version mismatch -> delegate");
                return DELEGATE_EXIT;
            }
            idx = 2;
        } else if let Some(expected) = first.strip_prefix("--expect-version=") {
            if expected.trim() != env!("CARGO_PKG_VERSION") {
                cli_log("dispatch", "version mismatch -> delegate");
                return DELEGATE_EXIT;
            }
            idx = 1;
        }
    }
    let slice = &args[idx..];
    let Some(subcmd) = slice.first().map(String::as_str) else {
        cli_log("dispatch", "missing subcommand -> delegate");
        return DELEGATE_EXIT;
    };
    let rest = &slice[1..];
    match subcmd {
        "state-get" => state_cmd::run_state_get(rest, workspace_root),
        "state-next" => state_cmd::run_state_next(rest, workspace_root),
        "mcp-policy" => scanners::run_mcp_policy(rest, workspace_root),
        "domains-route" => scanners::run_domains_route(rest, workspace_root),
        "i18n-check" => scanners::run_i18n_check(rest, workspace_root),
        "token-budget" => scanners::run_token_budget(rest, workspace_root),
        "ccr" => ccr_hash::run_ccr(rest, workspace_root),
        "archify-hash" => ccr_hash::run_archify_hash(rest, workspace_root),
        _ => {
            cli_log(subcmd, "unknown subcommand -> delegate");
            DELEGATE_EXIT
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_unknown_cli_subcommand_returns_delegate_20() {
        let tmp = std::env::temp_dir();
        let code = dispatch_cli(&["unknown-subcmd".to_string()], &tmp);
        assert_eq!(code, DELEGATE_EXIT);
        assert_eq!(dispatch_cli(&[], &tmp), DELEGATE_EXIT);
    }

    #[test]
    fn test_expect_version_gate_returns_delegate_on_mismatch() {
        let tmp = std::env::temp_dir();
        let ver = env!("CARGO_PKG_VERSION").to_string();
        assert_eq!(
            dispatch_cli(&["--expect-version".to_string(), "0.111.0".to_string()], &tmp),
            DELEGATE_EXIT
        );
        assert_eq!(
            dispatch_cli(&["--expect-version=0.111.0".to_string(), "unknown-subcmd".to_string()], &tmp),
            DELEGATE_EXIT
        );
        assert_eq!(
            dispatch_cli(&["--expect-version".to_string(), ver, "unknown-subcmd".to_string()], &tmp),
            DELEGATE_EXIT
        );
    }
}
