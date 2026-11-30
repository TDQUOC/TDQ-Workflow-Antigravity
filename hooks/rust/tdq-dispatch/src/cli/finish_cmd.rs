//! Rust CLI implementation for unified end-of-turn `tdq finish` (`tdq_finish.py`).

use crate::cli::DELEGATE_EXIT;
use std::path::Path;

/// Execute `tdq finish ...`, returning `20` to delegate until in-process pipeline lands.
pub fn run_finish_cmd(_args: &[String], _default_root: &Path) -> i32 {
    DELEGATE_EXIT
}
