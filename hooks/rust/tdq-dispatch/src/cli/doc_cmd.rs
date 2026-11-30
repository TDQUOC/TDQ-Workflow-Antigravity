//! Rust CLI implementation for `tdq doc url|status|stop|ensure` (`tdq_doc_server.py`).

use crate::cli::DELEGATE_EXIT;
use std::path::Path;

/// Execute `tdq doc ...`, returning `20` to delegate `serve` or unimplemented commands.
pub fn run_doc_cmd(_args: &[String], _default_root: &Path) -> i32 {
    DELEGATE_EXIT
}
