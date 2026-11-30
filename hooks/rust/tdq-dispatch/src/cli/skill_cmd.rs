//! Rust CLI implementation for `tdq skill` (`skill_inventory.py`).

use crate::cli::DELEGATE_EXIT;
use std::path::Path;

/// Execute `tdq skill ...`, returning `20` to delegate until implemented.
pub fn run_skill_cmd(_args: &[String], _default_root: &Path) -> i32 {
    DELEGATE_EXIT
}
