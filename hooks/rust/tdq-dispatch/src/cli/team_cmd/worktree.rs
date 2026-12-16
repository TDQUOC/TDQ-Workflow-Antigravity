//! Submodule of `cli::team_cmd`.

use super::*;

// ---------------------------------------------------------------------------
// Git & worktree helpers
// ---------------------------------------------------------------------------

pub(super) struct GitOut {
    pub(super) code: i32,
    pub(super) stdout: String,
    pub(super) stderr: String,
}

pub(super) fn run_git_raw(cwd: &Path, args: &[&str], check: bool) -> Result<GitOut, String> {
    let mut last = GitOut { code: -1, stdout: String::new(), stderr: String::new() };
    for attempt in 0..3 {
        let mut cmd = Command::new("git");
        cmd.arg("-c").arg("core.longpaths=true").arg("-C").arg(cwd).args(args);
        #[cfg(windows)]
        cmd.creation_flags(CREATE_NO_WINDOW);
        let out = cmd.output().map_err(|e| format!("git {} could not be run: {}", args.join(" "), e))?;
        let code = out.status.code().unwrap_or(1);
        let stdout = String::from_utf8_lossy(&out.stdout).into_owned();
        let stderr = String::from_utf8_lossy(&out.stderr).into_owned();
        if code == 0 || !check {
            return Ok(GitOut { code, stdout, stderr });
        }
        let is_wt_or_lock = args.first() == Some(&"worktree") || stderr.contains(".lock");
        last = GitOut { code, stdout, stderr };
        if attempt < 2 && is_wt_or_lock {
            thread::sleep(Duration::from_millis(150 * (attempt + 1) as u64));
            continue;
        }
        break;
    }
    let detail = if !last.stderr.trim().is_empty() { last.stderr.trim() } else { last.stdout.trim() };
    Err(format!("git {} failed ({}): {}", args.join(" "), last.code, detail))
}

pub(super) fn is_git_repo(project: &Path) -> bool {
    run_git_raw(project, &["rev-parse", "--git-dir"], false).is_ok_and(|o| o.code == 0)
}

pub(super) fn branch_name_for_task(slug: &str, ma_task: &str) -> Result<String, String> {
    let name = format!("tdq/{}/{}", slug, ma_task.to_lowercase());
    reject_forbidden_name(&name)?;
    Ok(name)
}

pub(super) fn current_branch(project: &Path) -> String {
    run_git_raw(project, &["rev-parse", "--abbrev-ref", "HEAD"], false)
        .map(|o| if o.code == 0 { o.stdout.trim().to_string() } else { String::new() })
        .unwrap_or_default()
}

pub(super) fn integration_branch(project: &Path, slug: &str) -> Result<String, String> {
    let state = read_state_fail_open(project);
    let nhanh = state
        .get("nhanh_request")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .map(str::to_string)
        .unwrap_or_else(|| format!("tdq/{}/tich-hop", slug));
    reject_forbidden_name(&nhanh)?;
    Ok(nhanh)
}

pub(super) fn worktree_root_dir(project: &Path) -> Result<PathBuf, String> {
    let goc = env::var("TDQ_WORKTREE_DIR")
        .ok()
        .filter(|s| !s.trim().is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| project.join(".tdq-worktrees"));
    fs::create_dir_all(&goc).map_err(|e| e.to_string())?;
    let gi = goc.join(".gitignore");
    if !gi.exists() {
        let _ = fs::write(&gi, "*\n");
    }
    Ok(goc)
}

pub(super) fn worktree_dir_for(project: &Path, slug: &str, name: &str) -> Result<PathBuf, String> {
    Ok(worktree_root_dir(project)?.join(slug).join(name))
}

pub(super) fn active_worktree_dir(project: &Path, slug: &str, ma: &str) -> Result<PathBuf, String> {
    for row in open_rows(project, Some(slug)) {
        if row.ma_task.eq_ignore_ascii_case(ma) {
            if let Some(p) = row.duong_dan.as_deref() {
                let pb = PathBuf::from(p);
                if pb.is_dir() {
                    return Ok(pb);
                }
            }
        }
    }
    worktree_dir_for(project, slug, &ma.to_lowercase())
}

pub(super) fn pool_root_dir(project: &Path) -> Result<PathBuf, String> {
    Ok(worktree_root_dir(project)?.join("_pool"))
}

pub(super) fn is_pooled_path(project: &Path, duong: &Path) -> bool {
    if fs::symlink_metadata(duong).is_ok_and(|m| m.file_type().is_symlink()) {
        return false;
    }
    let Ok(pool_dir) = pool_root_dir(project) else {
        return false;
    };
    let (Ok(rp), Ok(pp)) = (fs::canonicalize(duong), fs::canonicalize(&pool_dir)) else {
        return false;
    };
    rp != pp && rp.starts_with(&pp)
}

pub(super) fn branch_exists(project: &Path, branch: &str) -> bool {
    if is_forbidden_name(branch) {
        return false;
    }
    run_git_raw(project, &["rev-parse", "--verify", "--quiet", branch], false)
        .is_ok_and(|o| o.code == 0)
}

pub(super) fn ensure_integration_wt(project: &Path, slug: &str) -> Result<(String, PathBuf), String> {
    let nhanh = integration_branch(project, slug)?;
    if current_branch(project) == nhanh {
        return Ok((nhanh, project.to_path_buf()));
    }
    let duong = worktree_dir_for(project, slug, "tich-hop")?;
    if !branch_exists(project, &nhanh) {
        run_git_raw(project, &["branch", &nhanh, "HEAD"], true)?;
        log_team(&format!("created the integration branch {}", nhanh));
    }
    if !duong.is_dir() {
        if let Some(parent) = duong.parent() {
            fs::create_dir_all(parent).map_err(|e| e.to_string())?;
        }
        let duong_s = duong.to_string_lossy().into_owned();
        run_git_raw(project, &["worktree", "add", &duong_s, &nhanh], true)?;
        log_team(&format!("integration worktree → {}", duong_s));
    }
    Ok((nhanh, duong))
}

#[derive(Debug, Clone)]
pub(super) struct GitWtEntry {
    pub(super) duong_dan: String,
    pub(super) nhanh: String,
    pub(super) khoa: bool,
}

pub(super) fn list_git_worktrees(project: &Path) -> Result<Vec<GitWtEntry>, String> {
    let ra = run_git_raw(project, &["worktree", "list", "--porcelain"], true)?.stdout;
    let mut entries: Vec<GitWtEntry> = Vec::new();
    for line in ra.lines() {
        if let Some(p) = line.strip_prefix("worktree ") {
            entries.push(GitWtEntry { duong_dan: p.to_string(), nhanh: String::new(), khoa: false });
        } else if let Some(cur) = entries.last_mut() {
            if let Some(b) = line.strip_prefix("branch ") {
                cur.nhanh = b.replace("refs/heads/", "");
            } else if line == "locked" || line.starts_with("locked ") {
                cur.khoa = true;
            }
        }
    }
    Ok(entries)
}

pub(super) fn canon_or_abs(p: &Path) -> PathBuf {
    fs::canonicalize(p).unwrap_or_else(|_| p.to_path_buf())
}

pub(super) fn is_wt_locked(project: &Path, duong: &Path) -> bool {
    let target = canon_or_abs(duong);
    list_git_worktrees(project)
        .map(|list| list.into_iter().any(|w| w.khoa && canon_or_abs(Path::new(&w.duong_dan)) == target))
        .unwrap_or(false)
}

pub(super) fn dirty_files_sample(duong: &Path) -> Vec<String> {
    let Ok(out) = run_git_raw(duong, &["status", "--porcelain"], false) else {
        return Vec::new();
    };
    out.stdout
        .lines()
        .take(5)
        .filter_map(|l| l.get(3..).map(|s| s.trim().to_string()))
        .collect()
}

pub(super) fn parse_porcelain_z(stdout: &str) -> Vec<(&str, &str)> {
    let parts: Vec<&str> = stdout.split('\0').collect();
    let mut out = Vec::new();
    let mut i = 0;
    while i < parts.len() {
        let entry = parts[i];
        i += 1;
        if entry.len() >= 4 && entry.as_bytes()[2] == b' ' {
            let code = &entry[..2];
            out.push((code, &entry[3..]));
            if matches!(entry.as_bytes()[0], b'R' | b'C') && i < parts.len() {
                i += 1;
            }
        }
    }
    out
}

pub(super) fn notable_ignored_files(duong: &Path) -> Vec<String> {
    let Ok(out) = run_git_raw(
        duong,
        &["-c", "core.quotepath=false", "status", "--porcelain=v1", "-z", "--ignored=matching"],
        false,
    ) else {
        return Vec::new();
    };
    let mut ra = Vec::new();
    for (code, ten) in parse_porcelain_z(&out.stdout) {
        if code != "!!" {
            continue;
        }
        if !RAC_SINH_LAI.iter().any(|r| ten.contains(r)) {
            ra.push(ten.to_string());
            if ra.len() >= 5 {
                break;
            }
        }
    }
    ra
}

pub(super) fn is_wt_clean(duong: &Path) -> bool {
    let Ok(out) = run_git_raw(duong, &["status", "--porcelain"], false) else {
        return false;
    };
    out.code == 0 && out.stdout.trim().is_empty() && notable_ignored_files(duong).is_empty()
}

pub(super) fn tracked_changes(project: &Path) -> String {
    let Ok(out) = run_git_raw(project, &["status", "--porcelain"], false) else {
        return String::new();
    };
    out.stdout
        .lines()
        .filter(|l| !l.starts_with("??"))
        .collect::<Vec<_>>()
        .join("\n")
}

pub(super) fn is_merged_into(project: &Path, nhanh: &str, tich_hop: &str) -> bool {
    if !branch_exists(project, tich_hop) || is_forbidden_name(nhanh) {
        return false;
    }
    run_git_raw(project, &["merge-base", "--is-ancestor", nhanh, tich_hop], false)
        .is_ok_and(|o| o.code == 0)
}

/// Return `true` when `rel_path` matches the immutable `--force-clean` secret denylist.
pub(crate) fn is_secret_blocked_path(rel_path: &str) -> bool {
    let trimmed = rel_path.trim();
    let unquoted = trimmed.strip_prefix('"').and_then(|s| s.strip_suffix('"')).unwrap_or(trimmed);
    let normalized = unquoted.trim_end_matches(&['/', '\\'][..]);
    let base = normalized.rsplit(&['/', '\\'][..]).next().unwrap_or("");
    if base.is_empty() {
        return false;
    }
    let low = base.to_ascii_lowercase();
    low == ".env"
        || low.starts_with(".env.")
        || low.ends_with(".pem")
        || low.ends_with(".key")
        || low.ends_with(".p12")
        || low.ends_with(".pfx")
        || low.contains("secret")
        || low.contains("credential")
        || low.starts_with("id_rsa")
        || low.starts_with("id_ed25519")
}

pub(super) fn is_in_sweep_scope(goc_canon: &Path, duong: &Path) -> bool {
    let Ok(meta) = fs::symlink_metadata(duong) else {
        return false;
    };
    if meta.file_type().is_symlink() {
        return false;
    }
    let Ok(real) = fs::canonicalize(duong) else {
        return false;
    };
    real != goc_canon && real.starts_with(goc_canon)
}

pub(super) fn make_blocking(ma_task: &str, nhanh: &str, duong: &Path, ly_do: &str, chi_tiet: Option<String>) -> BlockingItem {
    BlockingItem {
        ma_task: ma_task.to_string(),
        duong_dan: duong.to_string_lossy().into_owned(),
        nhanh: nhanh.to_string(),
        ly_do: ly_do.to_string(),
        chi_tiet,
    }
}

pub(super) fn tracked_dirty_sample(stdout: &str) -> Vec<String> {
    stdout
        .lines()
        .filter(|l| !l.is_empty() && !l.starts_with("?? "))
        .take(5)
        .filter_map(|l| l.get(3..).or(Some(l)).map(|s| s.trim().to_string()))
        .collect()
}

pub(super) fn scan_secret_dir(duong: &Path, rel_dir: &str, found: &mut Vec<String>) {
    let clean = rel_dir.trim_end_matches(&['/', '\\'][..]);
    let base = clean.rsplit(&['/', '\\'][..]).next().unwrap_or("");
    if base.is_empty() || RAC_SINH_LAI.contains(&base) {
        return;
    }
    let full = duong.join(clean);
    let Ok(meta) = fs::symlink_metadata(&full) else {
        found.push(format!("{} (unreadable)", clean));
        return;
    };
    if meta.file_type().is_symlink() {
        return;
    }
    if !meta.is_dir() {
        found.push(format!("{} (unreadable)", clean));
        return;
    }
    let (Ok(canon_root), Ok(canon_dir)) = (fs::canonicalize(duong), fs::canonicalize(&full)) else {
        found.push(format!("{} (unreadable)", clean));
        return;
    };
    if !canon_dir.starts_with(&canon_root) {
        return;
    }
    let mut stack = vec![full];
    while found.len() < 5 {
        let Some(cur) = stack.pop() else { break; };
        let Ok(entries) = fs::read_dir(&cur) else {
            found.push(format!("{} (unreadable)", clean));
            return;
        };
        for entry in entries.flatten() {
            if !entry.file_type().is_ok_and(|ft| !ft.is_symlink()) { continue; }
            let path = entry.path();
            let fname = entry.file_name().to_string_lossy().into_owned();
            let rel_item = path.strip_prefix(duong).map(|p| p.to_string_lossy().replace('\\', "/")).unwrap_or_else(|_| fname.clone());
            if is_secret_blocked_path(&rel_item) {
                found.push(rel_item);
                if found.len() >= 5 { return; }
            } else if entry.file_type().is_ok_and(|ft| ft.is_dir())
                && !RAC_SINH_LAI.contains(&fname.as_str())
                && fs::canonicalize(&path).is_ok_and(|c| c.starts_with(&canon_root))
            {
                stack.push(path);
            }
        }
    }
}

pub(super) fn secret_blocked_files(duong: &Path) -> Result<Vec<String>, String> {
    let out = run_git_raw(
        duong,
        &["-c", "core.quotepath=false", "status", "--porcelain=v1", "-z", "--ignored=matching"],
        false,
    )?;
    if out.code != 0 {
        return Err(format!("git status --ignored failed ({})", out.code));
    }
    let mut found = Vec::new();
    for (code, path_str) in parse_porcelain_z(&out.stdout) {
        if !matches!(code, "??" | "!!") {
            continue;
        }
        if is_secret_blocked_path(path_str) {
            found.push(path_str.to_string());
        } else if path_str.ends_with('/') {
            scan_secret_dir(duong, path_str, &mut found);
        }
        if found.len() >= 5 {
            break;
        }
    }
    Ok(found)
}

pub(super) fn force_clean_dir_reason(
    project: &Path, ma_task: &str, nhanh: &str, duong: &Path, goc_canon: &Path,
) -> Option<BlockingItem> {
    if !is_in_sweep_scope(goc_canon, duong) {
        return Some(make_blocking(ma_task, nhanh, duong, "git-tu-choi", Some("outside worktree scope or symlink".into())));
    }
    if is_wt_locked(project, duong) {
        return Some(make_blocking(ma_task, nhanh, duong, "khoa", None));
    }
    let Ok(out) = run_git_raw(duong, &["status", "--porcelain"], false) else {
        return Some(make_blocking(ma_task, nhanh, duong, "ban", Some("git status failed".into())));
    };
    if out.code != 0 {
        return Some(make_blocking(ma_task, nhanh, duong, "ban", Some(format!("git status exited {}", out.code))));
    }
    let dirty = tracked_dirty_sample(&out.stdout);
    if !dirty.is_empty() {
        return Some(make_blocking(ma_task, nhanh, duong, "ban", Some(dirty.join(", "))));
    }
    match secret_blocked_files(duong) {
        Err(err) => Some(make_blocking(ma_task, nhanh, duong, "bo-qua", Some(err))),
        Ok(secrets) if !secrets.is_empty() => Some(make_blocking(ma_task, nhanh, duong, "bo-qua", Some(secrets.join(", ")))),
        Ok(_) => None,
    }
}

pub(super) fn blocking_dir_reason(project: &Path, ma_task: &str, nhanh: &str, duong: &Path) -> Option<BlockingItem> {
    if is_wt_locked(project, duong) {
        return Some(make_blocking(ma_task, nhanh, duong, "khoa", None));
    }
    let st = run_git_raw(duong, &["status", "--porcelain"], false);
    if st.as_ref().is_err() || st.as_ref().is_ok_and(|o| o.code != 0 || !o.stdout.trim().is_empty()) {
        return Some(make_blocking(ma_task, nhanh, duong, "ban", Some(dirty_files_sample(duong).join(", "))));
    }
    let ignored = notable_ignored_files(duong);
    if !ignored.is_empty() {
        return Some(make_blocking(ma_task, nhanh, duong, "bo-qua", Some(ignored.join(", "))));
    }
    None
}

pub(super) fn blocking_full_reason_with(
    project: &Path, ma_task: &str, nhanh: &str, duong: &Path, tich_hop: &str, goc_canon: &Path, force_clean: bool,
) -> Option<BlockingItem> {
    let dir_block = if force_clean {
        force_clean_dir_reason(project, ma_task, nhanh, duong, goc_canon)
    } else {
        blocking_dir_reason(project, ma_task, nhanh, duong)
    };
    if dir_block.is_some() {
        return dir_block;
    }
    if branch_exists(project, nhanh) && !is_merged_into(project, nhanh, tich_hop) {
        return Some(make_blocking(ma_task, nhanh, duong, "chua-merge", None));
    }
    None
}

pub(super) fn blocking_full_reason(
    project: &Path, ma_task: &str, nhanh: &str, duong: &Path, tich_hop: &str,
) -> Option<BlockingItem> {
    blocking_full_reason_with(project, ma_task, nhanh, duong, tich_hop, Path::new(""), false)
}

pub(super) fn remove_wt_dir(project: &Path, duong: &Path) -> Option<String> {
    let duong_s = duong.to_string_lossy().into_owned();
    let Ok(out) = run_git_raw(project, &["worktree", "remove", &duong_s], false) else {
        return Some("git refused".to_string());
    };
    if out.code == 0 {
        return None;
    }
    let text = if !out.stderr.trim().is_empty() { out.stderr } else { out.stdout };
    Some(text.trim().lines().last().unwrap_or("git refused").to_string())
}

pub(super) fn refusal_reason(project: &Path, ma_task: &str, nhanh: &str, duong: &Path, err: String) -> BlockingItem {
    BlockingItem {
        ma_task: ma_task.to_string(),
        duong_dan: duong.to_string_lossy().into_owned(),
        nhanh: nhanh.to_string(),
        ly_do: if is_wt_locked(project, duong) { "khoa" } else { "git-tu-choi" }.to_string(),
        chi_tiet: Some(err),
    }
}

#[allow(clippy::too_many_arguments)]
pub(super) fn try_clean_worktree_with(
    project: &Path, slug: &str, ma_task: &str, nhanh: &str, duong: &Path, tich_hop: &str, goc_canon: &Path, force_clean: bool,
) -> Result<Option<BlockingItem>, String> {
    if let Some(chan) = blocking_full_reason_with(project, ma_task, nhanh, duong, tich_hop, goc_canon, force_clean) {
        log_team(&format!("keep {} — {}", ma_task, chan.ly_do));
        return Ok(Some(chan));
    }
    let err_opt = if force_clean {
        run_git_raw(duong, &["clean", "-fdx"], true).err().or_else(|| remove_wt_dir(project, duong))
    } else {
        remove_wt_dir(project, duong)
    };
    if let Some(err) = err_opt {
        log_team(&format!("keep {} — git refused: {}", ma_task, err));
        return Ok(Some(refusal_reason(project, ma_task, nhanh, duong, err)));
    }
    run_git_raw(project, &["worktree", "prune"], true)?;
    if branch_exists(project, nhanh) && nhanh != tich_hop {
        let _ = run_git_raw(project, &["branch", "-D", nhanh], false);
    }
    close_row(project, slug, ma_task, if force_clean { "cleaned" } else { "merged" })?;
    log_team(&format!("cleaned {} → worktree {} + branch {} removed", ma_task, duong.display(), nhanh));
    Ok(None)
}

pub(super) fn try_clean_worktree(
    project: &Path, slug: &str, ma_task: &str, nhanh: &str, duong: &Path, tich_hop: &str,
) -> Result<Option<BlockingItem>, String> {
    try_clean_worktree_with(project, slug, ma_task, nhanh, duong, tich_hop, Path::new(""), false)
}

pub(super) fn print_suggestions(items: &[BlockingItem]) -> Result<(), String> {
    let block = worktree_registry::suggestion_block(items)?;
    if !block.is_empty() {
        println!("{}", block);
    }
    Ok(())
}

// ---------------------------------------------------------------------------
// Subcommands: open, check, merge, resolve, sweep, clean
// ---------------------------------------------------------------------------

#[cfg(windows)]
pub(super) fn create_ntfs_junctions(project: &Path, wt_dir: &Path) -> Vec<String> {
    let proj_abs = fs::canonicalize(project).unwrap_or_else(|_| project.to_path_buf());
    let wt_abs = fs::canonicalize(wt_dir).unwrap_or_else(|_| wt_dir.to_path_buf());
    let mut linked = Vec::new();
    for tgt in ["node_modules", ".venv"] {
        let src = proj_abs.join(tgt);
        let dst = wt_abs.join(tgt);
        if src.is_dir() && !dst.exists() {
            let mut cmd = Command::new("cmd.exe");
            cmd.args(["/c", "mklink", "/J"])
                .arg(&dst)
                .arg(&src)
                .creation_flags(CREATE_NO_WINDOW);
            if cmd.output().is_ok_and(|o| o.status.success()) {
                linked.push(tgt.to_string());
            }
        }
    }
    linked
}

#[cfg(not(windows))]
pub(super) fn create_ntfs_junctions(_project: &Path, _wt_dir: &Path) -> Vec<String> {
    Vec::new()
}

fn find_sccache_exe(path_override: Option<&std::ffi::OsStr>) -> Option<PathBuf> {
    let exe = if cfg!(windows) { "sccache.exe" } else { "sccache" };
    let path_var = path_override.map(|p| p.to_os_string()).or_else(|| env::var_os("PATH"))?;
    for dir in env::split_paths(&path_var) {
        let cand = dir.join(exe);
        if cand.is_file() {
            return Some(cand);
        }
    }
    None
}

fn push_abs_basedir(dirs: &mut Vec<PathBuf>, p: &Path) {
    let abs = if p.is_absolute() {
        p.to_path_buf()
    } else if let Ok(cwd) = env::current_dir() {
        cwd.join(p)
    } else {
        return;
    };
    if !dirs.contains(&abs) {
        dirs.push(abs.clone());
    }
    let canon = canon_or_abs(&abs);
    if !dirs.contains(&canon) {
        dirs.push(canon);
    }
}

pub(super) fn build_sccache_basedirs(project: &Path, worktree_dir: &Path, existing: Option<&str>) -> String {
    let mut dirs = Vec::new();
    push_abs_basedir(&mut dirs, project);
    push_abs_basedir(&mut dirs, worktree_dir);
    if let Some(raw) = existing {
        for p in env::split_paths(raw) {
            if p.is_absolute() && !dirs.contains(&p) {
                dirs.push(p);
            }
        }
    }
    env::join_paths(&dirs)
        .map(|os| os.to_string_lossy().into_owned())
        .unwrap_or_else(|_| {
            let sep = if cfg!(windows) { ";" } else { ":" };
            dirs.iter().map(|d| d.to_string_lossy().into_owned()).collect::<Vec<_>>().join(sep)
        })
}

pub(super) fn worktree_build_env_with(
    project: &Path,
    worktree_dir: &Path,
    path_override: Option<&std::ffi::OsStr>,
    existing_basedirs: Option<&str>,
    sandbox_no_sccache_dir: bool,
) -> (BTreeMap<String, String>, bool) {
    let mut out = BTreeMap::new();
    let per_slot_target = canon_or_abs(worktree_dir).join("target");
    out.insert("CARGO_TARGET_DIR".to_string(), per_slot_target.to_string_lossy().into_owned());
    let has_sccache = find_sccache_exe(path_override).is_some();
    if has_sccache && !sandbox_no_sccache_dir {
        out.insert("RUSTC_WRAPPER".to_string(), "sccache".to_string());
        out.insert("SCCACHE_NO_DAEMON".to_string(), "1".to_string());
        out.insert("SCCACHE_BASEDIRS".to_string(), build_sccache_basedirs(project, worktree_dir, existing_basedirs));
        return (out, true);
    }
    (out, false)
}

pub(super) fn apply_worktree_build_env(cmd: &mut Command, project: &Path, worktree_dir: &Path) {
    let sandbox_active = env::var("TDQ_VERIFY_SANDBOX")
        .ok()
        .or_else(|| env::var("TDQ_SANDBOX").ok())
        .is_some_and(|v| matches!(v.trim().to_ascii_lowercase().as_str(), "1" | "true" | "auto"));
    let scc_dir_empty = env::var_os("SCCACHE_DIR").is_none_or(|v| v.is_empty());
    let existing_bd = env::var("SCCACHE_BASEDIRS").ok();
    let (vars, scc_on) = worktree_build_env_with(
        project,
        worktree_dir,
        None,
        existing_bd.as_deref(),
        sandbox_active && scc_dir_empty,
    );
    for (k, v) in vars {
        cmd.env(k, v);
    }
    if !scc_on {
        cmd.env_remove("RUSTC_WRAPPER");
        log_team("sccache unavailable or sandboxed without SCCACHE_DIR; omitted RUSTC_WRAPPER");
    }
}

#[derive(Clone, Debug, serde::Serialize, serde::Deserialize)]
pub(super) struct PoolSlot {
    pub(super) slot_id: String,
    pub(super) path: String,
    pub(super) status: String,
    pub(super) slug: String,
    pub(super) ma_task: String,
    pub(super) nhanh: String,
    pub(super) updated_at: String,
}

#[derive(Clone, Debug, serde::Serialize, serde::Deserialize)]
pub(super) struct WorktreePool {
    pub(super) schema_version: u64,
    pub(super) slots: Vec<PoolSlot>,
}

pub(super) fn pool_json_path(project: &Path) -> PathBuf {
    project.join(".tdq-runtime").join("worktree-pool.json")
}

pub(super) fn read_pool_unlocked(path: &Path) -> Result<WorktreePool, String> {
    if !path.exists() {
        return Ok(WorktreePool { schema_version: 1, slots: Vec::new() });
    }
    let raw = fs::read_to_string(path)
        .map_err(|e| format!("Worktree pool file is unreadable ({}): {}", path.display(), e))?;
    serde_json::from_str::<WorktreePool>(&raw)
        .map_err(|e| format!("Worktree pool file is unreadable ({}): {}", path.display(), e))
}

pub(super) fn write_pool_unlocked(path: &Path, pool: &WorktreePool) -> Result<(), String> {
    let mut s = serde_json::to_string_pretty(pool).map_err(|e| e.to_string())?;
    s.push('\n');
    atomic_write_file(path, s.as_bytes()).map_err(|e| e.to_string())
}

pub(super) fn mark_pool_slot_status(
    project: &Path, duong: &Path, status: &str, slug: &str, ma_task: &str, nhanh: &str,
) -> Result<(), String> {
    let path = pool_json_path(project);
    if !path.is_file() {
        return Ok(());
    }
    let _g = acquire_sidecar_lock(&path, TEAM_LOCK_TIMEOUT)?;
    let mut pool = read_pool_unlocked(&path)?;
    let target = canon_or_abs(duong);
    if let Some(ex) = pool.slots.iter_mut().find(|s| canon_or_abs(Path::new(&s.path)) == target) {
        ex.status = status.to_string();
        ex.slug = slug.to_string();
        ex.ma_task = ma_task.to_string();
        ex.nhanh = nhanh.to_string();
        ex.updated_at = now_iso_naive();
        write_pool_unlocked(&path, &pool)?;
    }
    Ok(())
}

pub(super) fn remove_pool_slot_by_path(project: &Path, duong: &Path) -> Result<(), String> {
    let path = pool_json_path(project);
    if !path.is_file() {
        return Ok(());
    }
    let _g = acquire_sidecar_lock(&path, TEAM_LOCK_TIMEOUT)?;
    let mut pool = read_pool_unlocked(&path)?;
    let target = canon_or_abs(duong);
    let before = pool.slots.len();
    pool.slots.retain(|s| canon_or_abs(Path::new(&s.path)) != target);
    if pool.slots.len() != before {
        write_pool_unlocked(&path, &pool)?;
    }
    Ok(())
}

pub(super) fn next_pool_slot_target(pool_root: &Path, slots: &[PoolSlot]) -> (String, PathBuf) {
    let mut max_idx = 0usize;
    for s in slots {
        if let Some(n) = s.slot_id.strip_prefix("slot-").and_then(|v| v.parse::<usize>().ok()) {
            max_idx = max_idx.max(n);
        }
    }
    let mut idx = max_idx + 1;
    while fs::symlink_metadata(pool_root.join(format!("slot-{}", idx))).is_ok() {
        idx += 1;
    }
    let id = format!("slot-{}", idx);
    (id.clone(), pool_root.join(id))
}

pub(super) fn try_reuse_free_slot_locked(
    project: &Path, pool_path: &Path, pool: &mut WorktreePool, slug: &str, ma: &str, nhanh: &str,
) -> Result<Option<PathBuf>, String> {
    for idx in 0..pool.slots.len() {
        if pool.slots[idx].status != "free" {
            continue;
        }
        let sp = PathBuf::from(&pool.slots[idx].path);
        if !sp.is_dir() {
            continue;
        }
        let sid = pool.slots[idx].slot_id.clone();
        if !is_pooled_path(project, &sp) || blocking_dir_reason(project, &sid, "", &sp).is_some() {
            pool.slots[idx].status = "quarantined".into();
            pool.slots[idx].updated_at = now_iso_naive();
            write_pool_unlocked(pool_path, pool)?;
            continue;
        }
        run_git_raw(&sp, &["reset", "--hard"], true)?;
        run_git_raw(&sp, &["clean", "-fd"], true)?;
        run_git_raw(&sp, &["checkout", nhanh], true)?;
        pool.slots[idx] = PoolSlot {
            slot_id: sid, path: pool.slots[idx].path.clone(), status: "in_use".into(),
            slug: slug.into(), ma_task: ma.into(), nhanh: nhanh.into(), updated_at: now_iso_naive(),
        };
        write_pool_unlocked(pool_path, pool)?;
        return Ok(Some(sp));
    }
    Ok(None)
}

pub(super) fn acquire_pool_worktree(project: &Path, slug: &str, ma: &str, nhanh: &str) -> Result<PathBuf, String> {
    let pool_root = pool_root_dir(project)?;
    fs::create_dir_all(&pool_root).map_err(|e| e.to_string())?;
    let pool_path = pool_json_path(project);
    let _g = acquire_sidecar_lock(&pool_path, TEAM_LOCK_TIMEOUT)?;
    let mut pool = read_pool_unlocked(&pool_path)?;
    if let Some(reused) = try_reuse_free_slot_locked(project, &pool_path, &mut pool, slug, ma, nhanh)? {
        return Ok(reused);
    }
    let (slot_id, sp) = next_pool_slot_target(&pool_root, &pool.slots);
    let sp_str = sp.to_string_lossy().into_owned();
    run_git_raw(project, &["worktree", "add", &sp_str, nhanh], true)?;
    pool.slots.push(PoolSlot {
        slot_id, path: sp_str, status: "in_use".into(),
        slug: slug.into(), ma_task: ma.into(), nhanh: nhanh.into(), updated_at: now_iso_naive(),
    });
    write_pool_unlocked(&pool_path, &pool)?;
    Ok(sp)
}

pub(super) fn print_open_summary(project: &Path, task_arg: &str, nhanh: &str, duong: &Path, rec: &Value, tich_hop: &str) {
    let duong_s = duong.to_string_lossy();
    let junctions = create_ntfs_junctions(project, duong);
    let (build_vars, scc_on) = worktree_build_env_with(project, duong, None, None, false);
    let tgt = build_vars.get("CARGO_TARGET_DIR").map(String::as_str).unwrap_or("");
    log_team(&format!("mo {} → branch {} · worktree {} · target {} · sccache={}", task_arg, nhanh, duong_s, tgt, if scc_on { "on" } else { "off" }));
    println!("{}: branch {}", task_arg, nhanh);
    println!("  worktree: {}", duong_s);
    if !junctions.is_empty() {
        println!("  ntfs junctions: {}", junctions.join(", "));
        log_team(&format!("mo {} → ntfs junctions: {}", task_arg, junctions.join(", ")));
    }
    let area: Vec<&str> = rec.get("vung_file").and_then(Value::as_array).into_iter().flatten().filter_map(Value::as_str).collect();
    println!("  file area: {}", if area.is_empty() { "(not declared)".to_string() } else { area.join(" ") });
    println!("  base: {}", tich_hop);
}

pub(super) fn cmd_open_with(project: &Path, task_arg: &str, force_reuse: bool) -> Result<i32, String> {
    reject_forbidden_name(task_arg)?;
    let (slug, _plan, ban_do) = load_context_map(project)?;
    let tasks = ban_do.get("tasks").and_then(Value::as_object).ok_or_else(|| "Invalid map".to_string())?;
    let rec = tasks.get(task_arg).ok_or_else(|| format!("The map holds no task {}.", task_arg))?;
    if rec.get("quyet_dinh").and_then(Value::as_str) != Some("giao") {
        let reason = rec.get("ly_do").and_then(Value::as_str).unwrap_or("");
        return Err(format!("{} is marked tu_lam ({}) — no branch is opened. The leader does this task itself.", task_arg, reason));
    }
    if rec.get("worktree_required").and_then(Value::as_bool) == Some(false) {
        log_team(&format!("mo {} → no_worktree (artifact-only shard mode)", task_arg));
        println!("{}: no_worktree (artifact-only shard mode; no branch/worktree opened)", task_arg);
        return Ok(0);
    }
    if !is_git_repo(project) {
        return Err("This directory is not a git repo — no worktree can be opened.".to_string());
    }
    let (tich_hop, _) = ensure_integration_wt(project, &slug)?;
    let nhanh = branch_name_for_task(&slug, task_arg)?;
    let reuse = force_reuse || load_team_config(project, project).worktree_pool_default;
    let existing = active_worktree_dir(project, &slug, task_arg)?;
    if existing.is_dir() {
        return Err(format!("{} already has a worktree: {}", task_arg, existing.display()));
    }
    check_writable(project)?;
    if !branch_exists(project, &nhanh) {
        run_git_raw(project, &["branch", &nhanh, &tich_hop], true)?;
    }
    let duong = if reuse {
        acquire_pool_worktree(project, &slug, task_arg, &nhanh)?
    } else {
        let d = worktree_dir_for(project, &slug, &task_arg.to_lowercase())?;
        if let Some(parent) = d.parent() {
            fs::create_dir_all(parent).map_err(|e| e.to_string())?;
        }
        run_git_raw(project, &["worktree", "add", &d.to_string_lossy(), &nhanh], true)?;
        d
    };
    open_row(project, &slug, task_arg, &nhanh, &duong.to_string_lossy(), None)?;
    write_md(project)?;
    print_open_summary(project, task_arg, &nhanh, &duong, rec, &tich_hop);
    Ok(0)
}

#[allow(dead_code)]
pub(super) fn cmd_open(project: &Path, task_arg: &str) -> Result<i32, String> {
    cmd_open_with(project, task_arg, false)
}

pub(super) fn resolve_branch_arg(slug: &str, ban_do: &Value, arg: &str) -> Result<String, String> {
    reject_forbidden_name(arg)?;
    if ban_do.get("tasks").and_then(Value::as_object).is_some_and(|m| m.contains_key(arg)) {
        branch_name_for_task(slug, arg)
    } else {
        Ok(arg.to_string())
    }
}

pub(super) fn extract_conflict_files(raw: &str) -> Vec<String> {
    let mut files = HashSet::new();
    let mut parts = conflict_hdr_re().split(raw);
    let _ = parts.next();
    for part in parts {
        if part.contains("<<<<<<<") || part.contains("CONFLICT") {
            for cap in conflict_path_re().captures_iter(part) {
                files.insert(cap[1].trim().to_string());
            }
        }
    }
    if files.is_empty() {
        for cap in conflict_fallback_re().captures_iter(raw) {
            files.insert(cap[1].trim().to_string());
        }
    }
    let mut out: Vec<String> = files.into_iter().collect();
    out.sort();
    out
}

pub(super) fn probe_conflict(project: &Path, tich_hop: &str, nhanh: &str) -> Result<(bool, Vec<String>), String> {
    let base = run_git_raw(project, &["merge-base", tich_hop, nhanh], true)?.stdout.trim().to_string();
    let proc = run_git_raw(project, &["merge-tree", &base, tich_hop, nhanh], false)?;
    let conflict = proc.code != 0 || proc.stdout.contains("<<<<<<<") || proc.stdout.contains("CONFLICT");
    let files = if conflict { extract_conflict_files(&proc.stdout) } else { Vec::new() };
    Ok((conflict, files))
}

pub(super) fn normalize_test_cmd(cmd: &str) -> String {
    let (first, rest) = cmd.split_once(' ').unwrap_or((cmd, ""));
    let normalized = if first == "python3" && cfg!(windows) {
        let exe = "py -3";
        if rest.is_empty() { exe.to_string() } else { format!("{} {}", exe, rest) }
    } else {
        cmd.to_string()
    };
    if ["&&", "||", "|", ">", "<"].iter().any(|op| normalized.contains(op)) {
        log_team(&format!("WARN `Test:` uses shell operator: {}", normalized));
    }
    normalized
}

pub(super) fn sha256_hex(text: &str) -> String {
    let digest = Sha256::digest(text.as_bytes());
    let mut out = String::with_capacity(digest.len() * 2);
    for b in digest {
        out.push_str(&format!("{:02x}", b));
    }
    out
}

pub(super) fn check_cache_path(project: &Path, slug: &str) -> PathBuf {
    project.join(".tdq-runtime").join("team-check-cache").join(format!("{}.json", slug))
}

pub(super) fn git_rev_parse(project: &Path, rev: &str) -> Option<String> {
    if is_forbidden_name(rev) {
        return None;
    }
    run_git_raw(project, &["rev-parse", "--verify", "--quiet", rev], false)
        .ok()
        .filter(|o| o.code == 0)
        .map(|o| o.stdout.trim().to_string())
        .filter(|s| !s.is_empty())
}

pub(super) fn task_raw_test_cmd(project: &Path, ma: &str) -> Option<String> {
    let (_, plan_path, _) = load_context(project, false).ok()?;
    let tasks = doc_plan(&plan_path).ok()?;
    let task = tasks.into_iter().find(|t| t.ma.eq_ignore_ascii_case(ma))?;
    lay_lenh_test(&task).map(|s| s.trim().to_string())
}

pub(super) fn now_epoch_secs() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0)
}

pub(super) fn read_check_cache_entries(path: &Path) -> Result<Map<String, Value>, ()> {
    if !path.is_file() {
        return Ok(Map::new());
    }
    let raw = fs::read_to_string(path).map_err(|_| ())?;
    let val: Value = serde_json::from_str(&raw).map_err(|_| ())?;
    if val.get("schema_version").and_then(Value::as_u64) != Some(1) {
        return Err(());
    }
    val.get("entries").and_then(Value::as_object).cloned().ok_or(())
}

pub(super) fn update_check_cache_entry(project: &Path, slug: &str, ma: &str, entry: Option<Value>) {
    let path = check_cache_path(project, slug);
    let Ok(_g) = acquire_sidecar_lock(&path, TEAM_LOCK_TIMEOUT) else {
        return;
    };
    let mut entries = match read_check_cache_entries(&path) {
        Ok(m) => m,
        Err(()) if entry.is_some() => Map::new(),
        Err(()) => return,
    };
    let key = ma.to_uppercase();
    match entry {
        Some(v) => { entries.insert(key, v); }
        None => {
            if entries.remove(&key).is_none() && !path.is_file() {
                return;
            }
        }
    }
    let payload = json!({ "schema_version": 1, "entries": entries });
    if let Ok(mut s) = serde_json::to_string_pretty(&payload) {
        s.push('\n');
        let _ = atomic_write_file(&path, s.as_bytes());
    }
}

pub(super) fn can_hit_check_cache(
    project: &Path,
    slug: &str,
    ma: &str,
    nhanh: &str,
    tich_hop: &str,
    duong_wt: &Path,
) -> bool {
    let path = check_cache_path(project, slug);
    let Ok(_g) = acquire_sidecar_lock(&path, TEAM_LOCK_TIMEOUT) else {
        return false;
    };
    if duong_wt.is_dir() && !is_wt_clean(duong_wt) {
        return false;
    }
    let Ok(entries) = read_check_cache_entries(&path) else {
        return false;
    };
    let Some(e) = entries.get(&ma.to_uppercase()).and_then(Value::as_object) else {
        return false;
    };
    if e.get("passed").and_then(Value::as_bool) != Some(true)
        || e.get("branch").and_then(Value::as_str) != Some(nhanh)
    {
        return false;
    }
    let now = now_epoch_secs();
    let (Some(vt), Some(ttl)) = (e.get("verified_at").and_then(Value::as_u64), e.get("ttl_sec").and_then(Value::as_u64)) else {
        return false;
    };
    if now < vt || now - vt > ttl {
        return false;
    }
    let Some(raw_cmd) = task_raw_test_cmd(project, ma) else {
        return false;
    };
    let Some(head_sha) = git_rev_parse(project, nhanh) else { return false; };
    let Some(tip_sha) = git_rev_parse(project, tich_hop) else { return false; };
    e.get("test_cmd_sha").and_then(Value::as_str) == Some(sha256_hex(&raw_cmd).as_str())
        && e.get("task_head_sha").and_then(Value::as_str) == Some(head_sha.as_str())
        && e.get("integration_tip_sha").and_then(Value::as_str) == Some(tip_sha.as_str())
}

pub(super) fn run_task_test(project: &Path, slug: &str, ma: &str, nhanh: &str) -> Result<(Option<&'static str>, Option<String>), String> {
    let (_, plan_path, _) = load_context(project, false)?;
    let tasks = doc_plan(&plan_path)?;
    let Some(task) = tasks.into_iter().find(|t| t.ma.eq_ignore_ascii_case(ma)) else {
        return Ok((None, None));
    };
    let Some(raw_cmd) = lay_lenh_test(&task) else {
        log_team(&format!("check {} → PLAN error, no test command", nhanh));
        eprintln!("PLAN error at {}: the `Test:` line names no command to run.", task.ma);
        eprintln!("Fix: write the check as a command in backticks, then run `check` again.");
        return Ok((Some("plan"), None));
    };
    let cmd_str = normalize_test_cmd(&raw_cmd);
    let duong = active_worktree_dir(project, slug, ma)?;
    let out = exec_shell_cmd_for(&cmd_str, &duong, project)?;
    let code = out.status.code().unwrap_or(1);
    if code != 0 {
        let mut combined = String::from_utf8_lossy(&out.stdout).into_owned();
        combined.push_str(&String::from_utf8_lossy(&out.stderr));
        let tail: String = combined.trim().chars().rev().take(2000).collect::<String>().chars().rev().collect();
        log_team(&format!("check {} → CODE error, the test is red", nhanh));
        eprintln!("CODE error at {}: `{}` exited {} in {}.", task.ma, cmd_str, code, duong.display());
        eprintln!("{}", tail);
        return Ok((Some("code"), Some(cmd_str)));
    }
    Ok((None, Some(cmd_str)))
}

pub(super) fn exec_shell_cmd_for(cmd_str: &str, cwd: &Path, project: &Path) -> Result<std::process::Output, String> {
    #[cfg(windows)]
    let mut cmd = {
        let mut c = Command::new("cmd");
        c.arg("/D")
            .arg("/S")
            .arg("/C")
            .raw_arg(format!("\"{}\"", cmd_str))
            .creation_flags(CREATE_NO_WINDOW);
        c
    };
    #[cfg(not(windows))]
    let mut cmd = {
        let mut c = Command::new("sh");
        c.args(["-c", cmd_str]);
        c
    };
    apply_worktree_build_env(&mut cmd, project, cwd);
    cmd.current_dir(cwd).output().map_err(|e| format!("failed to run test command: {}", e))
}

#[allow(dead_code)]
pub(super) fn exec_shell_cmd(cmd_str: &str, cwd: &Path) -> Result<std::process::Output, String> {
    exec_shell_cmd_for(cmd_str, cwd, cwd)
}

pub(super) fn record_check_cache_on_pass(
    project: &Path, slug: &str, task_arg: &str, nhanh: &str, tich_hop: &str, ran_cmd: Option<&str>,
) -> Result<(), String> {
    let duong_wt = active_worktree_dir(project, slug, task_arg)?;
    if ran_cmd.is_some() && (!duong_wt.is_dir() || is_wt_clean(&duong_wt)) {
        if let (Some(raw_cmd), Some(head_sha), Some(tip_sha)) = (
            task_raw_test_cmd(project, task_arg),
            git_rev_parse(project, nhanh),
            git_rev_parse(project, tich_hop),
        ) {
            update_check_cache_entry(project, slug, task_arg, Some(json!({
                "branch": nhanh, "task_head_sha": head_sha, "integration_tip_sha": tip_sha,
                "test_cmd_sha": sha256_hex(&raw_cmd), "verified_at": now_epoch_secs(),
                "ttl_sec": CHECK_CACHE_TTL_SEC, "passed": true
            })));
            return Ok(());
        }
    }
    update_check_cache_entry(project, slug, task_arg, None);
    Ok(())
}

pub(super) fn cmd_check(project: &Path, task_arg: &str) -> Result<i32, String> {
    reject_forbidden_name(task_arg)?;
    let (slug, _plan, ban_do) = load_context_map(project)?;
    if !is_git_repo(project) {
        return Err("This directory is not a git repo.".to_string());
    }
    let tich_hop = integration_branch(project, &slug)?;
    let nhanh = resolve_branch_arg(&slug, &ban_do, task_arg)?;
    if !branch_exists(project, &nhanh) {
        return Err(format!("No branch {}. Open it first: python3 scripts/tdq_team.py open {}", nhanh, task_arg));
    }
    let (conflict, files) = probe_conflict(project, &tich_hop, &nhanh)?;
    log_team(&format!("check {} → {}", nhanh, if conflict { "CONFLICT" } else { "clean" }));
    if conflict {
        update_check_cache_entry(project, &slug, task_arg, None);
        println!("CONFLICT: {} does not merge cleanly into {}", nhanh, tich_hop);
        for f in files {
            println!("  {}", f);
        }
        println!("How to fix: resolve it inside the task's worktree, then run `kiem` again.");
        return Ok(1);
    }
    let (reason, ran_cmd) = run_task_test(project, &slug, task_arg, &nhanh)?;
    if reason.is_some() {
        update_check_cache_entry(project, &slug, task_arg, None);
        return Ok(1);
    }
    record_check_cache_on_pass(project, &slug, task_arg, &nhanh, &tich_hop, ran_cmd.as_deref())?;
    if let Some(cmd) = ran_cmd {
        println!("Test of {} passed: `{}`", task_arg, cmd);
    }
    println!("Clean: {} merges into {}.", nhanh, tich_hop);
    Ok(0)
}

pub(super) fn rebase_onto_integration(project: &Path, slug: &str, ma: &str, nhanh: &str, tich_hop: &str) -> Result<Option<String>, String> {
    let duong = active_worktree_dir(project, slug, ma)?;
    if !duong.is_dir() || is_merged_into(project, tich_hop, nhanh) {
        return Ok(None);
    }
    run_git_raw(project, &["config", "rerere.enabled", "true"], true)?;
    let proc = run_git_raw(&duong, &["rebase", tich_hop], false)?;
    if proc.code != 0 {
        let _ = run_git_raw(&duong, &["rebase", "--abort"], false);
        return Ok(Some(format!("{}{}", proc.stdout, proc.stderr)));
    }
    log_team(&format!("rebase {} → onto {}", nhanh, tich_hop));
    Ok(None)
}

pub(super) fn cmd_merge_with(project: &Path, task_arg: &str, force_reuse: bool) -> Result<i32, String> {
    reject_forbidden_name(task_arg)?;
    let (slug, _plan, ban_do) = load_context_map(project)?;
    if !is_git_repo(project) {
        return Err("This directory is not a git repo.".to_string());
    }
    let (tich_hop, duong_th) = ensure_integration_wt(project, &slug)?;
    let nhanh = resolve_branch_arg(&slug, &ban_do, task_arg)?;
    if !branch_exists(project, &nhanh) {
        return Err(format!("No branch {}.", nhanh));
    }
    if duong_th == project {
        let dirty = tracked_changes(project);
        if !dirty.is_empty() {
            return Err(format!(
                "Tracked files are modified, so {} cannot be merged into {} yet — `merge --no-ff` would sweep them into the merge commit. Commit or set them aside, then run merge again:\n{}",
                nhanh, tich_hop, dirty
            ));
        }
    }
    let duong_wt = active_worktree_dir(project, &slug, task_arg)?;
    if let Some(err) = rebase_onto_integration(project, &slug, task_arg, &nhanh, &tich_hop)? {
        log_team(&format!("merge {} → BLOCKED by a failed rebase", nhanh));
        eprintln!("BLOCKED: {} does not rebase onto {} — the rebase was aborted, the worktree is back where it was.", nhanh, tich_hop);
        eprintln!("{}", err.trim().chars().rev().take(2000).collect::<String>().chars().rev().collect::<String>());
        eprintln!("Run `python3 scripts/tdq_team.py check {}` once it is settled.", task_arg);
        print_suggestions(&[BlockingItem {
            ma_task: task_arg.to_string(), duong_dan: duong_wt.to_string_lossy().into_owned(),
            nhanh, ly_do: "rebase-hong".to_string(), chi_tiet: None,
        }])?;
        return Ok(1);
    }
    if let Some(rc) = check_merge_gates(project, &slug, task_arg, &nhanh, &tich_hop, &duong_wt)? {
        return Ok(rc);
    }
    let reuse = force_reuse || load_team_config(project, project).worktree_pool_default;
    finish_merge(project, &slug, task_arg, &nhanh, &tich_hop, &duong_th, &duong_wt, reuse)
}

#[allow(dead_code)]
pub(super) fn cmd_merge(project: &Path, task_arg: &str) -> Result<i32, String> {
    cmd_merge_with(project, task_arg, false)
}

pub(super) fn intersect_task_files_with_ledger(task_files: Vec<String>, ledger_allowed: &[String]) -> Vec<String> {
    let mut kept = Vec::new();
    for raw_f in task_files {
        for exp in crate::storage::expand_brace_globs(&raw_f, 256) {
            if ledger_allowed.iter().any(|lp| crate::storage::scope_pattern_matches(lp, &exp))
                && !kept.contains(&exp)
            {
                kept.push(exp);
            }
        }
    }
    kept
}

pub(super) fn resolve_merge_allowed_files(project: &Path, slug: &str, task_arg: &str, state: &crate::storage::TdqState) -> Vec<String> {
    let plan_rel = state
        .plan_file
        .clone()
        .unwrap_or_else(|| format!("docs/tdq/plan/{}.md", slug));
    let plan_path = if Path::new(&plan_rel).is_absolute() {
        PathBuf::from(&plan_rel)
    } else {
        project.join(&plan_rel)
    };
    let task_files: Vec<String> = if plan_path.is_file() {
        fs::read_to_string(&plan_path)
            .ok()
            .and_then(|raw| {
                crate::storage::iter_plan_tasks_and_dod(&raw)
                    .0
                    .into_iter()
                    .find(|t| t.id.eq_ignore_ascii_case(task_arg))
                    .map(|t| t.files)
            })
            .unwrap_or_default()
    } else {
        Vec::new()
    };
    let ledger_opt = crate::storage::read_spec_ledger(project, slug);
    match (task_files.is_empty(), ledger_opt) {
        (false, Some(ledger)) => intersect_task_files_with_ledger(task_files, &ledger.allowed_files),
        (false, None) => task_files,
        (true, Some(ledger)) => ledger.allowed_files,
        (true, None) => Vec::new(),
    }
}

pub(super) fn check_merge_scope_gate(
    project: &Path,
    slug: &str,
    task_arg: &str,
    nhanh: &str,
    tich_hop: &str,
    duong_wt: &Path,
) -> Result<Option<i32>, String> {
    let state = crate::storage::read_tdq_state(project).unwrap_or_default();
    if state.work_kind.as_deref().is_some_and(|w| w.eq_ignore_ascii_case("investigate")) {
        return Ok(None);
    }
    let lpath = crate::storage::spec_ledger_path(project, slug);
    if !(crate::storage::is_sdd2_slug(Some(slug)) || lpath.is_file()) {
        return Ok(None);
    }
    let allowed = resolve_merge_allowed_files(project, slug, task_arg, &state);
    let lech_targets = crate::storage::extract_lech_scope_targets(&state.lech_spec);
    let bad = crate::storage::check_git_diff_scope(project, tich_hop, nhanh, false, &allowed, &lech_targets);
    if bad.is_empty() {
        return Ok(None);
    }
    let preview = bad.iter().take(5).cloned().collect::<Vec<_>>().join(", ");
    log_team(&format!("merge {} → BLOCKED by out-of-scope file(s): {}", nhanh, bad.join(", ")));
    eprintln!("BLOCKED: {} modified undeclared file(s) outside Chạm:/Sinh ra:: {}.", nhanh, preview);
    eprintln!("Declare with: tdq state lech add --kind scope --target {} --ly-do \"<reason>\"", bad[0]);
    print_suggestions(&[BlockingItem {
        ma_task: task_arg.to_string(),
        duong_dan: duong_wt.to_string_lossy().into_owned(),
        nhanh: nhanh.to_string(),
        ly_do: "ngoai-pham-vi".to_string(),
        chi_tiet: None,
    }])?;
    Ok(Some(1))
}

pub(super) fn check_merge_gates(
    project: &Path,
    slug: &str,
    task_arg: &str,
    nhanh: &str,
    tich_hop: &str,
    duong_wt: &Path,
) -> Result<Option<i32>, String> {
    let (conflict, files) = probe_conflict(project, tich_hop, nhanh)?;
    if conflict {
        log_team(&format!("merge {} → BLOCKED by a conflict", nhanh));
        let detail = if files.is_empty() { "(file unknown)".to_string() } else { files.join(", ") };
        eprintln!("BLOCKED: {} conflicts with {} at {}.", nhanh, tich_hop, detail);
        eprintln!("Run `python3 scripts/tdq_team.py check {}` for the detail, merge only once it is resolved.", task_arg);
        print_suggestions(&[BlockingItem {
            ma_task: task_arg.to_string(), duong_dan: duong_wt.to_string_lossy().into_owned(),
            nhanh: nhanh.to_string(), ly_do: "xung-dot".to_string(), chi_tiet: None,
        }])?;
        return Ok(Some(1));
    }
    if let Some(code) = check_merge_scope_gate(project, slug, task_arg, nhanh, tich_hop, duong_wt)? {
        return Ok(Some(code));
    }
    if load_team_config(project, project).reuse_check_cache
        && can_hit_check_cache(project, slug, task_arg, nhanh, tich_hop, duong_wt)
    {
        log_team(&format!("merge {} → check-cache HIT (skipping duplicate Test:)", nhanh));
        println!("Check-cache HIT for {}: skipped duplicate Test:", task_arg);
        return Ok(None);
    }
    let (reason, _) = run_task_test(project, slug, task_arg, nhanh)?;
    if let Some(ly_do) = reason {
        log_team(&format!("merge {} → BLOCKED by a red test ({})", nhanh, ly_do));
        eprintln!("BLOCKED: {} is NOT merged — fix it in the worktree, then run `python3 scripts/tdq_team.py check {}` again.", nhanh, task_arg);
        print_suggestions(&[BlockingItem {
            ma_task: task_arg.to_string(), duong_dan: duong_wt.to_string_lossy().into_owned(),
            nhanh: nhanh.to_string(), ly_do: format!("test-{}", ly_do), chi_tiet: None,
        }])?;
        return Ok(Some(1));
    }
    Ok(None)
}

pub(super) fn release_pooled_worktree(
    project: &Path,
    slug: &str,
    task_arg: &str,
    nhanh: &str,
    tich_hop: &str,
    duong_wt: &Path,
    reuse: bool,
) -> Result<(), String> {
    if let Some(chan) = blocking_full_reason(project, task_arg, nhanh, duong_wt, tich_hop) {
        mark_pool_slot_status(project, duong_wt, "quarantined", slug, task_arg, nhanh)?;
        print_suggestions(&[chan])?;
        return Ok(());
    }
    if reuse {
        run_git_raw(duong_wt, &["checkout", "--detach", tich_hop], true)?;
        run_git_raw(duong_wt, &["reset", "--hard"], true)?;
        run_git_raw(duong_wt, &["clean", "-fd"], true)?;
        if branch_exists(project, nhanh) && nhanh != tich_hop {
            let _ = run_git_raw(project, &["branch", "-D", nhanh], false);
        }
        mark_pool_slot_status(project, duong_wt, "free", "", "", "")?;
        close_row(project, slug, task_arg, "pooled")?;
        write_md(project)?;
        println!("Returned worktree {} to pool (branch {} deleted).", duong_wt.display(), nhanh);
        return Ok(());
    }
    let chan = try_clean_worktree(project, slug, task_arg, nhanh, duong_wt, tich_hop)?;
    write_md(project)?;
    if let Some(item) = chan {
        print_suggestions(&[item])?;
    } else {
        remove_pool_slot_by_path(project, duong_wt)?;
        println!("Cleaned up: worktree removed, branch {} deleted.", nhanh);
    }
    Ok(())
}

#[allow(clippy::too_many_arguments)]
pub(super) fn finish_merge(
    project: &Path,
    slug: &str,
    task_arg: &str,
    nhanh: &str,
    tich_hop: &str,
    duong_th: &Path,
    duong_wt: &Path,
    reuse: bool,
) -> Result<i32, String> {
    run_git_raw(project, &["config", "rerere.enabled", "true"], true)?;
    let msg = format!("merge {} into {}", nhanh, tich_hop);
    run_git_raw(duong_th, &["merge", "--no-ff", "-m", &msg, nhanh], true)?;
    update_check_cache_entry(project, slug, task_arg, None);
    log_team(&format!("merge {} → into {}", nhanh, tich_hop));
    println!("Merged {} into {}.", nhanh, tich_hop);
    println!("Gathered on: {} ({})", tich_hop, duong_th.display());
    if !duong_wt.is_dir() {
        close_row(project, slug, task_arg, "bien-mat")?;
        remove_pool_slot_by_path(project, duong_wt)?;
        write_md(project)?;
        return Ok(0);
    }
    if is_pooled_path(project, duong_wt) {
        release_pooled_worktree(project, slug, task_arg, nhanh, tich_hop, duong_wt, reuse)?;
        return Ok(0);
    }
    let chan = try_clean_worktree(project, slug, task_arg, nhanh, duong_wt, tich_hop)?;
    write_md(project)?;
    if let Some(item) = chan {
        print_suggestions(&[item])?;
    } else {
        println!("Cleaned up: worktree removed, branch {} deleted.", nhanh);
    }
    Ok(0)
}

pub(super) fn cmd_resolve(project: &Path, task_arg: &str) -> Result<i32, String> {
    reject_forbidden_name(task_arg)?;
    let (slug, _plan, ban_do) = load_context_map(project)?;
    if !is_git_repo(project) {
        return Err("This directory is not a git repo.".to_string());
    }
    let tich_hop = integration_branch(project, &slug)?;
    let nhanh = resolve_branch_arg(&slug, &ban_do, task_arg)?;
    if !branch_exists(project, &nhanh) {
        return Err(format!("No branch {}. Open it first: python3 scripts/tdq_team.py open {}", nhanh, task_arg));
    }
    let (conflict, files) = probe_conflict(project, &tich_hop, &nhanh)?;
    let duong_wt = active_worktree_dir(project, &slug, task_arg)?;
    println!("Branch:      {}", nhanh);
    println!("Integration: {}", tich_hop);
    println!("Worktree:    {}", duong_wt.display());
    if !conflict {
        log_team(&format!("resolve {} → nothing stuck", nhanh));
        println!("Nothing is stuck: this branch merges cleanly.");
        return Ok(0);
    }
    log_team(&format!("resolve {} → {} file(s) stuck", nhanh, files.len()));
    for f in files {
        println!("\n=== {} ===", f);
        for (ref_name, label) in [(&tich_hop, "integration"), (&nhanh, "task branch")] {
            let spec = format!("{}:{}", ref_name, f);
            let res = run_git_raw(project, &["show", &spec], false)?;
            let content = if res.code == 0 { res.stdout } else { "(the file does not exist here)".to_string() };
            println!("--- {} ({}) ---", label, ref_name);
            println!("{}", content.trim_end().chars().take(4000).collect::<String>());
        }
    }
    println!("\nNothing was changed. Settle it in the worktree above, then run `python3 scripts/tdq_team.py check {}`.", task_arg);
    Ok(1)
}


pub(super) fn reconcile_pool_after_clean(project: &Path) -> Result<(), String> {
    let path = pool_json_path(project);
    if !path.is_file() {
        return Ok(());
    }
    let _g = acquire_sidecar_lock(&path, TEAM_LOCK_TIMEOUT)?;
    let mut pool = read_pool_unlocked(&path)?;
    let before = pool.slots.len();
    pool.slots.retain(|s| Path::new(&s.path).is_dir());
    if pool.slots.len() != before {
        write_pool_unlocked(&path, &pool)?;
    }
    Ok(())
}

pub(super) fn clean_idle_pool_slots(project: &Path, slug: &str, removed: &mut usize, kept: &mut Vec<BlockingItem>) -> Result<(), String> {
    let Ok(pool_dir) = pool_root_dir(project) else {
        return Ok(());
    };
    let pool_canon = canon_or_abs(&pool_dir);
    let open_paths: HashSet<PathBuf> = open_rows(project, None)
        .into_iter()
        .filter_map(|r| r.duong_dan.map(|p| canon_or_abs(Path::new(&p))))
        .collect();
    let pool_path = pool_json_path(project);
    let in_use_paths: HashSet<PathBuf> = if pool_path.is_file() {
        read_pool_unlocked(&pool_path)?
            .slots
            .into_iter()
            .filter(|s| s.status == "in_use")
            .map(|s| canon_or_abs(Path::new(&s.path)))
            .collect()
    } else {
        HashSet::new()
    };
    let Ok(all_wt) = list_git_worktrees(project) else {
        return Ok(());
    };
    for w in all_wt {
        let p = Path::new(&w.duong_dan);
        let rp = canon_or_abs(p);
        if rp == pool_canon || !rp.starts_with(&pool_canon) || open_paths.contains(&rp) || in_use_paths.contains(&rp) {
            continue;
        }
        let name = p.file_name().and_then(|s| s.to_str()).unwrap_or("");
        if let Some(chan) = blocking_dir_reason(project, name, &w.nhanh, p) {
            mark_pool_slot_status(project, p, "quarantined", slug, "", &w.nhanh)?;
            kept.push(chan);
        } else if let Some(err) = remove_wt_dir(project, p) {
            kept.push(refusal_reason(project, name, &w.nhanh, p, err));
        } else {
            *removed += 1;
        }
    }
    Ok(())
}

fn reclaim_pool_on_clean(project: &Path, slug: &str) -> Result<(), String> {
    let mut removed = 0usize;
    let mut kept = Vec::new();
    clean_idle_pool_slots(project, slug, &mut removed, &mut kept)?;
    run_git_raw(project, &["worktree", "prune"], true)?;
    reconcile_pool_after_clean(project)?;
    print_suggestions(&kept)?;
    Ok(())
}

#[allow(dead_code)]
pub(super) fn cmd_clean(project: &Path, task_opt: Option<&str>) -> Result<i32, String> {
    cmd_clean_with(project, task_opt, false)
}

pub(super) fn cmd_clean_with(project: &Path, task_opt: Option<&str>, reuse: bool) -> Result<i32, String> {
    if let Some(t) = task_opt {
        reject_forbidden_name(t)?;
    }
    let (slug, _, _) = load_context(project, false)?;
    if !is_git_repo(project) {
        return Err("This directory is not a git repo.".to_string());
    }
    let Some(task) = task_opt else {
        return clean_all_slug_worktrees(project, &slug);
    };
    let duong = active_worktree_dir(project, &slug, task)?;
    let nhanh = branch_name_for_task(&slug, task)?;
    let tich_hop = integration_branch(project, &slug)?;
    if !duong.is_dir() {
        close_row(project, &slug, task, "bien-mat")?;
        remove_pool_slot_by_path(project, &duong)?;
        if reuse {
            reclaim_pool_on_clean(project, &slug)?;
        }
        write_md(project)?;
        println!("Worktree for {} already cleaned.", task);
        log_team(&format!("clean {} → already cleaned", task));
        return Ok(0);
    }
    let chan = try_clean_worktree(project, &slug, task, &nhanh, &duong, &tich_hop)?;
    if is_pooled_path(project, &duong) {
        if chan.is_none() {
            remove_pool_slot_by_path(project, &duong)?;
        } else {
            mark_pool_slot_status(project, &duong, "quarantined", &slug, task, &nhanh)?;
        }
    }
    if reuse {
        reclaim_pool_on_clean(project, &slug)?;
    }
    write_md(project)?;
    if let Some(item) = chan {
        print_suggestions(&[item])?;
        return Ok(1);
    }
    println!("Removed worktree of {}, pruned.", task);
    Ok(0)
}

pub(super) fn clean_all_slug_worktrees(project: &Path, slug: &str) -> Result<i32, String> {
    let goc_that = canon_or_abs(&worktree_root_dir(project)?.join(slug));
    let mut removed = 0usize;
    let mut kept = Vec::new();
    for w in list_git_worktrees(project)? {
        let p = Path::new(&w.duong_dan);
        if canon_or_abs(p).starts_with(&goc_that) {
            let name = p.file_name().and_then(|s| s.to_str()).unwrap_or("");
            if let Some(chan) = blocking_dir_reason(project, name, "", p) {
                kept.push(chan);
            } else if let Some(err) = remove_wt_dir(project, p) {
                kept.push(refusal_reason(project, name, "", p, err));
            } else {
                removed += 1;
            }
        }
    }
    clean_idle_pool_slots(project, slug, &mut removed, &mut kept)?;
    run_git_raw(project, &["worktree", "prune"], true)?;
    reconcile_pool_after_clean(project)?;
    write_md(project)?;
    log_team(&format!("clean → removed {} worktree(s), kept {}", removed, kept.len()));
    println!("Removed {} worktree(s) of {}, pruned.", removed, slug);
    print_suggestions(&kept)?;
    Ok(0)
}

#[cfg(test)]
mod worktree_build_env_tests {
    use super::*;

    #[test]
    fn test_worktree_build_env_per_slot_target_and_sccache_fallback() {
        let tmp = env::temp_dir().join(format!("tdq_wt_env_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        let proj = tmp.join("repo");
        let wt1 = tmp.join("wt_slot_1");
        let wt2 = tmp.join("wt_slot_2");
        let fake_bin = tmp.join("fake_bin");
        let empty_bin = tmp.join("empty_bin");
        for d in [&proj, &wt1, &wt2, &fake_bin, &empty_bin] {
            fs::create_dir_all(d).unwrap();
        }
        let exe_name = if cfg!(windows) { "sccache.exe" } else { "sccache" };
        let fake_scc = fake_bin.join(exe_name);
        fs::write(&fake_scc, "#!/bin/sh\nexit 0\n").unwrap();
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            fs::set_permissions(&fake_scc, fs::Permissions::from_mode(0o755)).unwrap();
        }
        let path_with_scc = env::join_paths([&fake_bin]).unwrap();
        let path_without_scc = env::join_paths([&empty_bin]).unwrap();

        let (e1, on1) = worktree_build_env_with(&proj, &wt1, Some(&path_with_scc), None, false);
        let (e2, on2) = worktree_build_env_with(&proj, &wt2, Some(&path_with_scc), None, false);
        assert!(on1 && on2);
        assert_ne!(e1["CARGO_TARGET_DIR"], e2["CARGO_TARGET_DIR"]);
        assert_eq!(e1["CARGO_TARGET_DIR"], canon_or_abs(&wt1).join("target").to_string_lossy().as_ref());
        assert_eq!(e2["CARGO_TARGET_DIR"], canon_or_abs(&wt2).join("target").to_string_lossy().as_ref());
        assert_eq!(e1["RUSTC_WRAPPER"], "sccache");
        assert_eq!(e1["SCCACHE_NO_DAEMON"], "1");
        assert!(e1["SCCACHE_BASEDIRS"].contains(&canon_or_abs(&proj).to_string_lossy().into_owned()));
        assert!(e1["SCCACHE_BASEDIRS"].contains(&canon_or_abs(&wt1).to_string_lossy().into_owned()));

        let (e_off, on_off) = worktree_build_env_with(&proj, &wt1, Some(&path_without_scc), None, false);
        assert!(!on_off);
        assert!(!e_off.contains_key("RUSTC_WRAPPER"));
        assert!(!e_off.contains_key("SCCACHE_NO_DAEMON"));

        let (e_sb_nodir, on_sb) = worktree_build_env_with(&proj, &wt1, Some(&path_with_scc), None, true);
        assert!(!on_sb);
        assert!(!e_sb_nodir.contains_key("RUSTC_WRAPPER"));

        let _ = fs::remove_dir_all(&tmp);
    }
}

