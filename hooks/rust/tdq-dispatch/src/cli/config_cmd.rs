//! Rust CLI implementations for `tdq config`, `tdq lease`, `tdq readiness`, and `tdq lsp`.

use crate::cli::DELEGATE_EXIT;
use std::path::Path;

/// Execute `tdq config ...`, returning `20` until implemented.
pub fn run_config_cmd(_args: &[String], _default_root: &Path) -> i32 {
    DELEGATE_EXIT
}

/// Execute `tdq lease ...`, returning `20` until implemented.
pub fn run_lease_cmd(_args: &[String], _default_root: &Path) -> i32 {
    DELEGATE_EXIT
}

/// Execute `tdq readiness ...`, returning `20` until implemented.
pub fn run_readiness_cmd(_args: &[String], _default_root: &Path) -> i32 {
    DELEGATE_EXIT
}

/// Execute `tdq lsp ...`, returning `20` until implemented.
pub fn run_lsp_cmd(_args: &[String], _default_root: &Path) -> i32 {
    DELEGATE_EXIT
}
