//! Rust CLI implementation for `tdq team` (`tdq_team.py`).

use crate::cli::DELEGATE_EXIT;
use std::path::Path;

/// Execute `tdq team ...`, returning `20` to delegate until implemented.
pub fn run_team_cmd(_args: &[String], _default_root: &Path) -> i32 {
    DELEGATE_EXIT
}
