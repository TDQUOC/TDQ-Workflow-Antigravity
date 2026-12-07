//! Atomic `docs/tdq/worktrees.json` ledger helpers for `tdq team`.

use crate::lock::{acquire_sidecar_lock, atomic_write_file};
use crate::storage::now_iso_utc;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::env;
use std::fs;
use std::path::{Path, PathBuf};
use std::time::Duration;

pub const SCHEMA_VERSION: u32 = 1;
pub const TRANG_THAI_MO: &str = "mo";
pub const TRANG_THAI_DONG: &str = "dong";
pub const TRAN_TONG_MB: f64 = 500.0;
pub const TRAN_TUOI_NGAY: i64 = 7;

const LOCK_TIMEOUT: Duration = Duration::from_millis(2000);

/// Single row in `docs/tdq/worktrees.json` (fields kept in sorted order for Python parity).
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct WorktreeRow {
    #[serde(default)]
    pub dong_luc: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub duong_dan: Option<String>,
    #[serde(default)]
    pub ma_task: String,
    #[serde(default)]
    pub nhanh: String,
    #[serde(default)]
    pub slug: String,
    #[serde(default)]
    pub tao_luc: String,
    #[serde(default)]
    pub trang_thai: String,
}

/// Top-level `docs/tdq/worktrees.json` ledger document.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct WorktreeLedger {
    #[serde(default)]
    pub dong: Vec<WorktreeRow>,
    #[serde(default = "default_schema_version")]
    pub schema_version: u32,
}

/// Blocked worktree record passed to `suggestion_block`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct BlockingItem {
    pub ma_task: String,
    pub duong_dan: String,
    pub nhanh: String,
    pub ly_do: String,
    pub chi_tiet: Option<String>,
}

fn default_schema_version() -> u32 {
    SCHEMA_VERSION
}

impl Default for WorktreeLedger {
    fn default() -> Self {
        Self {
            dong: Vec::new(),
            schema_version: SCHEMA_VERSION,
        }
    }
}

/// Return naive ISO-8601 timestamp (`YYYY-MM-DDTHH:MM:SS`) compatible with Python `datetime.fromisoformat`.
pub fn now_iso_naive() -> String {
    now_iso_utc().trim_end_matches('Z').to_string()
}

fn log_wt(msg: &str) {
    if env::var("TDQ_LOG").as_deref() != Ok("0") {
        eprintln!("[{}] worktree-so: {}", now_iso_naive(), msg);
    }
}

/// Return the canonical worktree ledger path for `workspace_root`.
pub fn registry_path(workspace_root: &Path) -> PathBuf {
    workspace_root.join("docs").join("tdq").join("worktrees.json")
}

/// Return the canonical generated Markdown ledger path for `workspace_root`.
pub fn markdown_path(workspace_root: &Path) -> PathBuf {
    workspace_root.join("docs").join("tdq").join("worktrees.md")
}

fn parse_ledger_str(raw: &str) -> Result<WorktreeLedger, String> {
    let val: Value = serde_json::from_str(raw).map_err(|e| e.to_string())?;
    let Some(obj) = val.as_object() else {
        return Err("ledger root is not a JSON object".to_string());
    };
    if !obj.get("dong").is_some_and(Value::is_array) {
        return Err("ledger missing 'dong' array".to_string());
    }
    serde_json::from_value::<WorktreeLedger>(val).map_err(|e| e.to_string())
}

/// Read ledger fail-open: missing or invalid JSON yields an empty ledger without modifying disk.
pub fn read_fail_open(workspace_root: &Path) -> WorktreeLedger {
    let path = registry_path(workspace_root);
    if !path.exists() {
        return WorktreeLedger::default();
    }
    let Ok(raw) = fs::read_to_string(&path) else {
        log_wt("unreadable ledger, treating it as empty and leaving it alone");
        return WorktreeLedger::default();
    };
    match parse_ledger_str(&raw) {
        Ok(ledger) => ledger,
        Err(err) => {
            log_wt(&format!(
                "unreadable ledger, treating it as empty and leaving it alone: {}",
                err
            ));
            WorktreeLedger::default()
        }
    }
}

/// Read ledger strictly before writes: corrupt JSON returns an error to avoid dropping rows.
pub fn read_checked(workspace_root: &Path) -> Result<WorktreeLedger, String> {
    let path = registry_path(workspace_root);
    if !path.exists() {
        return Ok(WorktreeLedger::default());
    }
    let raw = fs::read_to_string(&path).map_err(|e| {
        format!(
            "The ledger {} cannot be read ({}). Fix or delete it by hand — writing over it would drop every row it still holds.",
            path.display(),
            e
        )
    })?;
    parse_ledger_str(&raw).map_err(|e| {
        format!(
            "The ledger {} cannot be read ({}). Fix or delete it by hand — writing over it would drop every row it still holds.",
            path.display(),
            e
        )
    })
}

fn write_ledger_unlocked(path: &Path, ledger: &WorktreeLedger) -> Result<(), String> {
    let mut json = serde_json::to_string_pretty(ledger).map_err(|e| e.to_string())?;
    json.push('\n');
    atomic_write_file(path, json.as_bytes()).map_err(|e| e.to_string())
}

/// Write `ledger` to `docs/tdq/worktrees.json` under sidecar lock atomically.
pub fn write_ledger(workspace_root: &Path, ledger: &WorktreeLedger) -> Result<(), String> {
    let path = registry_path(workspace_root);
    let _guard = acquire_sidecar_lock(&path, LOCK_TIMEOUT)?;
    write_ledger_unlocked(&path, ledger)
}

/// Verify the ledger is readable/writable before creating a worktree.
pub fn check_writable(workspace_root: &Path) -> Result<(), String> {
    read_checked(workspace_root).map(|_| ())
}

/// Open a new row for `(slug, ma_task)` under sidecar lock; rejects duplicate open rows.
pub fn open_row(
    workspace_root: &Path,
    slug: &str,
    ma_task: &str,
    nhanh: &str,
    duong_dan: &str,
    tao_luc: Option<&str>,
) -> Result<WorktreeRow, String> {
    let path = registry_path(workspace_root);
    let _guard = acquire_sidecar_lock(&path, LOCK_TIMEOUT)?;
    let mut ledger = read_checked(workspace_root)?;
    if let Some(existing) = ledger
        .dong
        .iter()
        .find(|r| r.slug == slug && r.ma_task == ma_task && r.trang_thai == TRANG_THAI_MO)
    {
        return Err(format!(
            "{}/{} already has an open row in the ledger ({}). Close it before opening another.",
            slug,
            ma_task,
            existing.duong_dan.as_deref().unwrap_or("")
        ));
    }
    let row = WorktreeRow {
        dong_luc: None,
        duong_dan: Some(duong_dan.to_string()),
        ma_task: ma_task.to_string(),
        nhanh: nhanh.to_string(),
        slug: slug.to_string(),
        tao_luc: tao_luc
            .map(str::to_string)
            .unwrap_or_else(now_iso_naive),
        trang_thai: TRANG_THAI_MO.to_string(),
    };
    ledger.dong.push(row.clone());
    write_ledger_unlocked(&path, &ledger)?;
    log_wt(&format!("open {}/{} → {}", slug, ma_task, duong_dan));
    Ok(row)
}

/// Insert or update an open row matching `(row.slug, row.ma_task)` under sidecar lock.
pub fn upsert_row(workspace_root: &Path, row: WorktreeRow) -> Result<WorktreeRow, String> {
    let path = registry_path(workspace_root);
    let _guard = acquire_sidecar_lock(&path, LOCK_TIMEOUT)?;
    let mut ledger = read_checked(workspace_root)?;
    if let Some(existing) = ledger.dong.iter_mut().find(|r| {
        r.slug == row.slug && r.ma_task == row.ma_task && r.trang_thai == TRANG_THAI_MO
    }) {
        *existing = row.clone();
    } else {
        ledger.dong.push(row.clone());
    }
    write_ledger_unlocked(&path, &ledger)?;
    Ok(row)
}

/// Close the open row for `(slug, ma_task)` under sidecar lock, returning it if found.
pub fn close_row(
    workspace_root: &Path,
    slug: &str,
    ma_task: &str,
    ly_do: &str,
) -> Result<Option<WorktreeRow>, String> {
    let path = registry_path(workspace_root);
    let _guard = acquire_sidecar_lock(&path, LOCK_TIMEOUT)?;
    let mut ledger = read_checked(workspace_root)?;
    let mut closed = None;
    for row in &mut ledger.dong {
        if row.slug == slug && row.ma_task == ma_task && row.trang_thai == TRANG_THAI_MO {
            row.trang_thai = TRANG_THAI_DONG.to_string();
            row.dong_luc = Some(now_iso_naive());
            closed = Some(row.clone());
            break;
        }
    }
    if closed.is_some() {
        write_ledger_unlocked(&path, &ledger)?;
        log_wt(&format!("close {}/{} ({})", slug, ma_task, ly_do));
    }
    Ok(closed)
}

/// Remove rows matching `slug` (and optional `ma_task`) under sidecar lock.
pub fn remove_rows(
    workspace_root: &Path,
    slug: &str,
    ma_task: Option<&str>,
) -> Result<usize, String> {
    let path = registry_path(workspace_root);
    let _guard = acquire_sidecar_lock(&path, LOCK_TIMEOUT)?;
    let mut ledger = read_checked(workspace_root)?;
    let before = ledger.dong.len();
    ledger.dong.retain(|r| {
        !(r.slug == slug && ma_task.is_none_or(|m| r.ma_task == m))
    });
    let removed = before - ledger.dong.len();
    if removed > 0 {
        write_ledger_unlocked(&path, &ledger)?;
    }
    Ok(removed)
}

/// Prune closed rows (or open rows whose directory no longer exists) under sidecar lock.
pub fn prune_closed(workspace_root: &Path) -> Result<usize, String> {
    let path = registry_path(workspace_root);
    let _guard = acquire_sidecar_lock(&path, LOCK_TIMEOUT)?;
    let mut ledger = read_checked(workspace_root)?;
    let before = ledger.dong.len();
    ledger.dong.retain(|r| {
        r.trang_thai == TRANG_THAI_MO
            && r.duong_dan.as_deref().is_some_and(|p| Path::new(p).is_dir())
    });
    let removed = before - ledger.dong.len();
    if removed > 0 {
        write_ledger_unlocked(&path, &ledger)?;
    }
    Ok(removed)
}

/// Return all open rows, optionally filtered by `slug`.
pub fn open_rows(workspace_root: &Path, slug: Option<&str>) -> Vec<WorktreeRow> {
    read_fail_open(workspace_root)
        .dong
        .into_iter()
        .filter(|r| r.trang_thai == TRANG_THAI_MO && slug.is_none_or(|s| r.slug == s))
        .collect()
}

/// Render `docs/tdq/worktrees.md` identically to `tdq_worktree_registry.py::render_md`.
pub fn render_md(ledger: &WorktreeLedger) -> String {
    let mut rows = ledger.dong.clone();
    rows.sort_by(|a, b| {
        (b.tao_luc.as_str(), b.slug.as_str(), b.ma_task.as_str())
            .cmp(&(a.tao_luc.as_str(), a.slug.as_str(), a.ma_task.as_str()))
    });
    let open_count = rows.iter().filter(|r| r.trang_thai == TRANG_THAI_MO).count();
    let mut out = vec![
        "# TDQ WORKTREE LEDGER (generated — do not hand-edit)".to_string(),
        String::new(),
        "Source: `docs/tdq/worktrees.json` · written only by `scripts/tdq_worktree_registry.py`.".to_string(),
        "Clean up with `python3 scripts/tdq_team.py sweep --clean`.".to_string(),
        String::new(),
        format!("Open: **{}** · rows in total: **{}**", open_count, rows.len()),
        String::new(),
        "| State | Request | Task | Branch | Path | Opened | Closed |".to_string(),
        "|---|---|---|---|---|---|---|".to_string(),
    ];
    for r in &rows {
        let path_str = r.duong_dan.as_deref().unwrap_or("?");
        let closed_str = r.dong_luc.as_deref().filter(|s| !s.is_empty()).unwrap_or("—");
        out.push(format!(
            "| {} | {} | {} | `{}` | `{}` | {} | {} |",
            r.trang_thai, r.slug, r.ma_task, r.nhanh, path_str, r.tao_luc, closed_str
        ));
    }
    if rows.is_empty() {
        out.push("| — | — | — | — | — | — | — |".to_string());
    }
    out.push(String::new());
    out.join("\n")
}

/// Write `docs/tdq/worktrees.md` atomically from current ledger state.
pub fn write_md(workspace_root: &Path) -> Result<PathBuf, String> {
    let md_path = markdown_path(workspace_root);
    let content = render_md(&read_fail_open(workspace_root));
    atomic_write_file(&md_path, content.as_bytes()).map_err(|e| e.to_string())?;
    Ok(md_path)
}

type RuleSpec = (&'static str, &'static [(&'static str, &'static str)]);

const BLOCKING_RULES: &[(&str, RuleSpec)] = &[
    ("ban", ("the worktree still holds uncommitted changes", &[
        ("commit them onto the task branch", "git -C {duong_dan} add -A && git -C {duong_dan} commit -m \"wip {ma_task}\""),
        ("throw the changes away", "git -C {duong_dan} restore -SW . && git -C {duong_dan} clean -fd"),
        ("keep it for now and look at it yourself", "git -C {duong_dan} status"),
    ])),
    ("bo-qua", ("ignored files here do not regenerate, and cleaning up would delete them", &[
        ("clean non-secret ignored caches safely (blocks .env/keys automatically)", "python3 scripts/tdq_team.py sweep --clean --force-clean"),
        ("look at the list first — these are files git hides", "git -C {duong_dan} status --porcelain --ignored=matching"),
        ("move what matters somewhere safe, then sweep again", "mv {duong_dan}/<file> <a folder you keep> && python3 scripts/tdq_team.py sweep --clean"),
        ("delete them manually — fallback if non-secret files still block", "git -C {duong_dan} clean -fdx && python3 scripts/tdq_team.py sweep --clean"),
    ])),
    ("rebase-hong", ("the branch does not rebase onto the integration branch", &[
        ("rebase it by hand inside the worktree and settle the conflict", "git -C {duong_dan} rebase tdq/<slug>/tich-hop"),
        ("see which files are in the way", "python3 scripts/tdq_team.py resolve {ma_task}"),
    ])),
    ("test-code", ("the task's own test is red, so the branch may not merge", &[
        ("fix the code in the worktree, then verify again", "python3 scripts/tdq_team.py check {ma_task}"),
    ])),
    ("test-plan", ("the plan names no runnable command in the task's `Test:` line", &[
        ("write the check as a command in backticks in the plan, then verify again", "python3 scripts/tdq_team.py check {ma_task}"),
    ])),
    ("xung-dot", ("the branch conflicts with the integration branch", &[
        ("resolve it inside the worktree, then probe again", "python3 scripts/tdq_team.py check {ma_task}"),
        ("drop the task branch and redo the task", "git worktree remove --force {duong_dan} && git branch -D {nhanh}"),
    ])),
    ("chua-merge", ("the branch is not in the integration branch yet", &[
        ("merge it in — this also cleans up when it lands", "python3 scripts/tdq_team.py merge {ma_task}"),
    ])),
    ("git-tu-choi", ("git refused to remove this worktree — its own words are in brackets", &[
        ("fix what git named there, then sweep again", "python3 scripts/tdq_team.py sweep --clean"),
        ("see what still holds the directory", "git worktree list --porcelain && ls -la {duong_dan}"),
    ])),
    ("khoa", ("git has this worktree locked", &[
        ("unlock it, then sweep again", "git worktree unlock {duong_dan} && python3 scripts/tdq_team.py soat"),
    ])),
];

fn blocking_rule(ly_do: &str) -> Option<RuleSpec> {
    BLOCKING_RULES.iter().find(|(k, _)| *k == ly_do).map(|(_, v)| *v)
}

/// Format the suggestion block for worktrees that cannot be cleaned up yet.
pub fn suggestion_block(items: &[BlockingItem]) -> Result<String, String> {
    if items.is_empty() {
        return Ok(String::new());
    }
    let mut lines = vec![format!("NOT CLEANED UP YET: {} worktree(s)", items.len())];
    for item in items {
        let Some((mo_ta, options)) = blocking_rule(&item.ly_do) else {
            return Err(format!("Unknown blocking reason {:?}.", item.ly_do));
        };
        let detail = item
            .chi_tiet
            .as_deref()
            .filter(|s| !s.is_empty())
            .map(|d| format!(" ({})", d))
            .unwrap_or_default();
        lines.push(format!("  {}  {}", item.ma_task, item.duong_dan));
        lines.push(format!("        reason: {}{}", mo_ta, detail));
        for (opt_desc, tmpl) in options {
            let cmd = tmpl
                .replace("{duong_dan}", &item.duong_dan)
                .replace("{ma_task}", &item.ma_task)
                .replace("{nhanh}", &item.nhanh);
            lines.push(format!("        → {}: {}", opt_desc, cmd));
        }
    }
    Ok(lines.join("\n"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_ledger_open_close_upsert_remove_and_prune() {
        let tmp = env::temp_dir().join(format!("tdq_wt_reg_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(&tmp).unwrap();

        assert!(check_writable(&tmp).is_ok());
        assert!(open_rows(&tmp, None).is_empty());

        let wt1 = tmp.join("wt1");
        fs::create_dir_all(&wt1).unwrap();
        let r1 = open_row(
            &tmp,
            "slug-a",
            "T1.1",
            "tdq/slug-a/t1.1",
            wt1.to_str().unwrap(),
            Some("2026-11-30T10:00:00"),
        )
        .unwrap();
        assert_eq!(r1.trang_thai, TRANG_THAI_MO);
        assert!(open_row(&tmp, "slug-a", "T1.1", "b", "p", None).is_err());

        let mut updated = r1.clone();
        updated.nhanh = "tdq/slug-a/t1.1-v2".to_string();
        upsert_row(&tmp, updated).unwrap();
        assert_eq!(open_rows(&tmp, Some("slug-a"))[0].nhanh, "tdq/slug-a/t1.1-v2");

        let closed = close_row(&tmp, "slug-a", "T1.1", "merged").unwrap();
        assert!(closed.is_some());
        assert!(open_rows(&tmp, None).is_empty());

        let md = write_md(&tmp).unwrap();
        assert!(fs::read_to_string(md).unwrap().contains("T1.1"));

        assert_eq!(prune_closed(&tmp).unwrap(), 1);
        open_row(&tmp, "slug-b", "T2.1", "tdq/slug-b/t2.1", "missing", None).unwrap();
        assert_eq!(remove_rows(&tmp, "slug-b", Some("T2.1")).unwrap(), 1);

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_corrupt_ledger_fail_open_vs_checked() {
        let tmp = env::temp_dir().join(format!("tdq_wt_corrupt_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        let reg = registry_path(&tmp);
        fs::create_dir_all(reg.parent().unwrap()).unwrap();
        fs::write(&reg, "{ broken").unwrap();

        assert!(read_fail_open(&tmp).dong.is_empty());
        assert!(read_checked(&tmp).is_err());
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_bo_qua_suggestion_prefers_force_clean_before_manual_clean() {
        let block = suggestion_block(&[BlockingItem {
            ma_task: "T1.1".to_string(),
            duong_dan: "/tmp/wt/t1.1".to_string(),
            nhanh: "tdq/s/t1.1".to_string(),
            ly_do: "bo-qua".to_string(),
            chi_tiet: Some(".env".to_string()),
        }])
        .unwrap();
        let fc_idx = block
            .find("python3 scripts/tdq_team.py sweep --clean --force-clean")
            .expect("missing --force-clean suggestion");
        let manual_idx = block
            .find("git -C /tmp/wt/t1.1 clean -fdx")
            .expect("missing manual clean fallback");
        assert!(fc_idx < manual_idx);
    }
}
