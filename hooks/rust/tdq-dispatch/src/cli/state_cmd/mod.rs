//! Native `tdq state` CLI subcommands (`schema_version = 6`).
//! Split into cohesive submodules (`<= 50` LOC/prod fn).

mod approve;
pub mod gates;
pub mod lifecycle;
mod lsp_gate;
mod render;
mod schema;
mod time_utils;

use std::path::Path;

use crate::cli::{resolve_cli_cwd, DELEGATE_EXIT};
use approve::*;
use lifecycle::*;
use render::*;
use schema::*;

pub use approve::check_plan_parity_with_approve;
pub use gates::{
    archify_required, check_report_ledger_gate, compute_worktree_diff_sha256,
    verify_archify_gate_result,
};
pub use lifecycle::{clear_p0_consecutive_failures, record_p0_failure};
pub use render::{run_state_get, run_state_next};

fn extract_cwd_from_args(args: &[String]) -> Result<(Vec<String>, Option<String>), i32> {
    let mut out = Vec::with_capacity(args.len());
    let mut cwd_opt = None;
    let mut i = 0;
    while i < args.len() {
        if args[i] == "--cwd" {
            let val = args.get(i + 1).ok_or(DELEGATE_EXIT)?;
            cwd_opt = Some(val.clone());
            i += 2;
        } else if let Some(val) = args[i].strip_prefix("--cwd=") {
            cwd_opt = Some(val.to_string());
            i += 1;
        } else {
            out.push(args[i].clone());
            i += 1;
        }
    }
    Ok((out, cwd_opt))
}

/// Dispatch `tdq state <subcmd> ...`, implementing all `tdq_state.py` commands natively with `20` fallback on legacy/complex gates.
pub fn run_state_cmd(args: &[String], default_root: &Path) -> i32 {
    let Ok((clean_args, cwd_opt)) = extract_cwd_from_args(args) else {
        return DELEGATE_EXIT;
    };
    let root = resolve_cli_cwd(cwd_opt.as_deref(), default_root);
    let Some(first) = clean_args.first().map(String::as_str) else {
        return fail_syntax("Missing command.");
    };
    let cmd = match first {
        "tam-hoan" => "pause",
        "tiep-tuc" => "resume",
        "lech-spec" => "lech",
        other => other,
    };
    let rest = &clean_args[1..];
    match cmd {
        "--help" | "-h" => {
            println!("{}", USAGE);
            0
        }
        "get" => cmd_get(rest, &root),
        "next" => cmd_next(rest, &root, default_root),
        "modes" => cmd_modes(rest, &root),
        "phases-doc" => cmd_phases_doc(rest),
        "init" => cmd_init(rest, &root, default_root),
        "set" => cmd_set(rest, &root, default_root),
        "approve" => cmd_approve(rest, &root, default_root),
        "pause" | "resume" => cmd_pause_resume(cmd, rest, &root, default_root),
        "lech" => cmd_lech(rest, &root, default_root),
        "escalate-to-build" => cmd_escalate_to_build(rest, &root, default_root),
        "eval-enable" => cmd_eval_enable(rest, &root, default_root),
        "hotfix" => cmd_hotfix(rest, &root, default_root),
        "reset" => cmd_reset(rest, &root, default_root),
        "reset-breaker" => cmd_reset_breaker(rest, &root, default_root),
        "record-p0-failure" => cmd_record_p0_failure(rest, &root, default_root),
        "reopen-spec" => cmd_reopen_spec(rest, &root, default_root),
        "diagram" => fail_syntax(LOI_SO_DO_DA_GO),
        _ => fail_syntax(&format!("Invalid command: {}", cmd)),
    }
}

#[cfg(test)]
mod tests;

