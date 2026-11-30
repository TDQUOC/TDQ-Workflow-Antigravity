//! Rust CLI implementation for `tdq lint` (`doc_lint.py`).

use crate::cli::DELEGATE_EXIT;
use std::path::{Path, PathBuf};

/// Lint markdown files in memory, returning `(exit_code, diagnostics)`.
pub fn lint_files_in_memory(_files: &[PathBuf], _root: &Path) -> (i32, Vec<String>) {
    (DELEGATE_EXIT, Vec::new())
}

/// Dispatch `tdq lint ...` CLI subcommands, returning `20` to delegate until implemented.
pub fn run_doc_lint_cmd(_args: &[String], _default_root: &Path) -> i32 {
    DELEGATE_EXIT
}
