//! Rust CLI implementation for `tdq archify verify|status` (`tdq_archify.py`).

use crate::cli::DELEGATE_EXIT;
use std::path::Path;

/// Execute `tdq archify verify|status`, delegating HTML render/sync-master with exit `20`.
pub fn verify_archify_docs(_default_root: &Path, _args: &[String]) -> i32 {
    DELEGATE_EXIT
}
