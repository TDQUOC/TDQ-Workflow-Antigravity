//! Multi-call Rust CLI subcommands (`tdq-dispatch cli <subcmd>` and unified `tdq <group> ...`).
//! Return exit code `20` to signal the Python shim (`tdq_rust_cli.py`) or `tdq` passthrough to run Python.

pub mod archify_status;
pub mod ccr_hash;
pub mod config_cmd;
pub mod doc_cmd;
pub mod doc_lint_cmd;
pub mod finish_cmd;
pub mod memory_cmd;
pub mod passthrough;
pub mod plan_cmd;
pub mod scanners;
pub mod skill_cmd;
pub mod spec_cmd;
pub mod state_cmd;
pub mod team_cmd;
pub mod timing_cmd;
pub mod verify_cmd;
pub mod worktree_registry;

use crate::storage::now_iso_utc;
use std::env;
use std::path::{Path, PathBuf};

/// Exit code meaning "unsupported or fallback required — let Python run".
pub const DELEGATE_EXIT: i32 = 20;

/// Emit an ISO-8601 stderr diagnostic line unless `TDQ_LOG=0`.
pub fn cli_log(subcmd: &str, msg: &str) {
    if std::env::var("TDQ_LOG").as_deref() != Ok("0") {
        let ts = now_iso_utc();
        let ts = ts.strip_suffix('Z').unwrap_or(&ts);
        eprintln!("[{}] tdq-dispatch cli {}: {}", ts, subcmd, msg);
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

fn frontdoor_help_text() -> String {
    format!(
        "{}\n\n\
Usage: tdq <group> [args...]\n\n\
Groups (Rust-first + transparent Python/Node passthrough for Group C):\n\
  state       Read/write workflow state, approvals, deviations\n\
  finish      End-of-turn lint, worklog, timing, phase, archify, URLs\n\
  lint        Markdown rules R1-R19 (--pair, skills)\n\
  mcp         User-level MCP trust policy (~/.tdq/mcp-policy.json)\n\
  budget      Skill reference token budget & lock\n\
  skill       Scan 4 Antigravity roots (--match, --loc)\n\
  doc | url   Tailscale/LAN doc server & preview URLs\n\
  archify     Verify/status (render/sync-master passthrough)\n\
  plan        Plan scaffold --verify-plan / --check-wave\n\
  spec        Sync living behavioral specs (tdq spec sync --from <spec>)\n\
  verify      Execute spec-ledger Test/DoD commands & record receipts\n\
  timing      Phase wall-clock & transcript telemetry\n\
  team        Multi-agent waves, worktrees, blackboard, evidence\n\
  domains     Route domain packs (UTF-8 Vietnamese)\n\
  memory      Working memory (show, remember, forget, compact)\n\
  config      Plugin config, lease, readiness, lsp checks\n\
  ccr         Lossless large-payload store\n\
  Group C     test, setup, vision-diff, simulate, bench, graphify (transparent Python/Node)\n\n\
Env:\n\
  TDQ_RUST_CLI=0   Bypass Rust CLI handlers and delegate directly to Python.\n\
  TDQ_LOG=0        Mute ISO-8601 stderr diagnostics.",
        crate::full_version()
    )
}

fn rust_cli_disabled() -> bool {
    env::var("TDQ_RUST_CLI").as_deref() == Ok("0")
        || env::var("TDQ_HOOK_ENGINE")
            .map(|v| v.eq_ignore_ascii_case("python"))
            .unwrap_or(false)
}

fn resolve_verify_cwd(args: &[String], fallback: &Path) -> PathBuf {
    let mut i = 0usize;
    while i < args.len() {
        if args[i] == "--cwd" {
            if let Some(v) = args.get(i + 1) {
                return resolve_cli_cwd(Some(v), fallback);
            }
        } else if let Some(v) = args[i].strip_prefix("--cwd=") {
            return resolve_cli_cwd(Some(v), fallback);
        }
        i += 1;
    }
    fallback.to_path_buf()
}

fn dispatch_verify_with_p0(rest: &[String], workspace_root: &Path) -> i32 {
    let rc = verify_cmd::run_verify_cmd(rest, workspace_root);
    let cwd = resolve_verify_cwd(rest, workspace_root);
    if cwd.join("docs/tdq/state.json").is_file() {
        if rc == 1 {
            let _ = state_cmd::record_p0_failure(&cwd, workspace_root, "tdq verify failed");
        } else if rc == 0 {
            state_cmd::clear_p0_consecutive_failures(&cwd, workspace_root);
        }
    }
    rc
}

fn dispatch_native_group(group: &str, rest: &[String], workspace_root: &Path) -> i32 {
    match group {
        "state" => state_cmd::run_state_cmd(rest, workspace_root),
        "state-get" => state_cmd::run_state_get(rest, workspace_root),
        "state-next" => state_cmd::run_state_next(rest, workspace_root),
        "memory" => memory_cmd::run_memory_cmd(rest, workspace_root),
        "finish" => finish_cmd::run_finish_cmd(rest, workspace_root),
        "lint" | "doc-lint" => doc_lint_cmd::run_doc_lint_cmd(rest, workspace_root),
        "mcp" | "mcp-policy" => scanners::run_mcp_cmd(rest, workspace_root),
        "budget" | "token-budget" => scanners::run_budget_cmd(rest, workspace_root),
        "domains" | "domains-route" => scanners::run_domains_route(rest, workspace_root),
        "i18n-check" => scanners::run_i18n_check(rest, workspace_root),
        "ccr" => ccr_hash::run_ccr(rest, workspace_root),
        "archify-hash" => ccr_hash::run_archify_hash(rest, workspace_root),
        "archify" => archify_status::verify_archify_docs(workspace_root, rest),
        "skill" => skill_cmd::run_skill_cmd(rest, workspace_root),
        "doc" => doc_cmd::run_doc_cmd(rest, workspace_root),
        "timing" => timing_cmd::run_timing_cmd(rest, workspace_root),
        "plan" => plan_cmd::run_plan_cmd(rest, workspace_root),
        "config" => config_cmd::run_config_cmd(rest, workspace_root),
        "lease" => crate::lock::run_lease_cmd(rest, workspace_root),
        "readiness" => config_cmd::run_readiness_cmd(rest, workspace_root),
        "lsp" => config_cmd::run_lsp_cmd(rest, workspace_root),
        "team" => team_cmd::run_team_cmd(rest, workspace_root),
        "spec" => spec_cmd::run_spec_cmd(rest, workspace_root),
        "verify" => dispatch_verify_with_p0(rest, workspace_root),
        _ => DELEGATE_EXIT,
    }
}

fn passthrough_fallback(group: &str, owned_rest: &[String], raw_first: &str, workspace_root: &Path, err_fmt: &str) -> i32 {
    if group == "spec" {
        return passthrough::run_passthrough_group_c("tdq_spec_sync.py", owned_rest, workspace_root);
    }
    if group == "verify" {
        return passthrough::run_passthrough_group_c("tdq_verify.py", owned_rest, workspace_root);
    }
    if let Some(script) = passthrough::script_for_group(group) {
        return passthrough::run_passthrough_group_c(script, owned_rest, workspace_root);
    }
    eprintln!("{}", err_fmt.replace("{}", raw_first));
    2
}

/// Dispatch unified front-door `tdq <group> [args...]` with transparent Group C/20 passthrough.
pub fn dispatch_frontdoor(args: &[String], workspace_root: &Path) -> i32 {
    let Some(first) = args.first().map(String::as_str) else {
        println!("{}", frontdoor_help_text());
        return 0;
    };
    if matches!(first, "--version" | "-V") {
        println!("{}", crate::full_version());
        return 0;
    }
    if matches!(first, "--help" | "-h" | "help") {
        println!("{}", frontdoor_help_text());
        return 0;
    }
    let lowered = first.trim().to_ascii_lowercase();
    let (group, owned_rest): (String, Vec<String>) = if lowered == "url" {
        let mut v = Vec::with_capacity(args.len());
        v.push("url".to_string());
        v.extend(args[1..].iter().cloned());
        ("doc".to_string(), v)
    } else {
        (lowered, args[1..].to_vec())
    };
    if rust_cli_disabled() {
        return passthrough_fallback(&group, &owned_rest, first, workspace_root, "tdq error: unknown command group '{}'");
    }
    let rc = dispatch_native_group(&group, &owned_rest, workspace_root);
    if rc != DELEGATE_EXIT {
        return rc;
    }
    if group == "doc"
        && owned_rest.first().map(String::as_str) == Some("url")
        && passthrough::resolve_script_path("tdq_doc_server.py", workspace_root).is_none()
    {
        let mut fallback_args = owned_rest.clone();
        fallback_args.push("--no-start".to_string());
        return doc_cmd::run_doc_cmd(&fallback_args, workspace_root);
    }
    passthrough_fallback(&group, &owned_rest, first, workspace_root, "tdq error: unknown command group '{}'. Run `tdq --help`.")
}

/// Dispatch `tdq-dispatch cli [--expect-version <v>] <subcmd> [args...]`, returning exit code (`20` = fallback).
pub fn dispatch_cli(args: &[String], workspace_root: &Path) -> i32 {
    if rust_cli_disabled() {
        cli_log("dispatch", "disabled by TDQ_RUST_CLI=0 -> delegate");
        return DELEGATE_EXIT;
    }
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
    let rc = dispatch_native_group(subcmd, rest, workspace_root);
    if rc == DELEGATE_EXIT {
        cli_log(subcmd, "delegating -> exit 20");
    }
    rc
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

    #[test]
    fn test_frontdoor_help_version_and_unknown() {
        let tmp = std::env::temp_dir();
        let help = frontdoor_help_text();
        assert!(help.contains("bench"), "help missing bench: {}", help);
        assert!(help.contains("R1-R19"), "help missing R1-R19: {}", help);
        assert_eq!(dispatch_frontdoor(&[], &tmp), 0);
        assert_eq!(dispatch_frontdoor(&["--version".to_string()], &tmp), 0);
        assert_eq!(dispatch_frontdoor(&["--help".to_string()], &tmp), 0);
        assert_eq!(dispatch_frontdoor(&["nonexistent-group".to_string()], &tmp), 2);
    }
}
