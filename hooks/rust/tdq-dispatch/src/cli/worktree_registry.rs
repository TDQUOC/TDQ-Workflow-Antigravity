//! Atomic `docs/tdq/worktrees.json` ledger helpers for `tdq team`.

use std::path::{Path, PathBuf};

/// Return the canonical worktree ledger path for `workspace_root`.
pub fn registry_path(workspace_root: &Path) -> PathBuf {
    workspace_root.join("docs").join("tdq").join("worktrees.json")
}
