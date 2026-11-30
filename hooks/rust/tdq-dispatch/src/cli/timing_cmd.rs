//! Rust CLI implementation for `tdq timing` (`tdq_timing.py`).

use crate::cli::DELEGATE_EXIT;
use std::path::Path;

/// Execute `tdq timing ...`, returning `20` to delegate until implemented.
pub fn run_timing_cmd(_args: &[String], _default_root: &Path) -> i32 {
    DELEGATE_EXIT
}
