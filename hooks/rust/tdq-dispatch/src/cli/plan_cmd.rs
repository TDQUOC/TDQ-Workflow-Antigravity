//! Rust CLI implementation for `tdq plan` (`tdq_plan_scaffold.py`).

use crate::cli::DELEGATE_EXIT;
use std::path::Path;

/// Execute `tdq plan ...`, returning `20` to delegate until implemented.
pub fn run_plan_cmd(_args: &[String], _default_root: &Path) -> i32 {
    DELEGATE_EXIT
}
