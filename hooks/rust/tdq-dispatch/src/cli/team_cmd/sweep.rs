//! Submodule of `cli::team_cmd`.

use super::*;

pub(super) fn dir_size_bytes(path: &Path) -> u64 {
    let Ok(rd) = fs::read_dir(path) else {
        return 0;
    };
    let mut total = 0u64;
    for entry in rd.flatten() {
        let Ok(meta) = fs::symlink_metadata(entry.path()) else {
            continue;
        };
        if meta.file_type().is_symlink() {
            continue;
        }
        if meta.is_dir() {
            total = total.saturating_add(dir_size_bytes(&entry.path()));
        } else if meta.is_file() {
            total = total.saturating_add(meta.len());
        }
    }
    total
}

pub(super) fn age_days(tao_luc: &str) -> i64 {
    let Some(created) = parse_iso_utc_epoch(tao_luc) else {
        return 0;
    };
    let now = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_secs();
    if now <= created { 0 } else { ((now - created) / 86_400) as i64 }
}

#[allow(clippy::too_many_arguments)]
pub(super) fn clean_one_sweep_row(
    project: &Path,
    row: &worktree_registry::WorktreeRow,
    duong: &Path,
    tich_hop: &str,
    goc_canon: &Path,
    force_clean: bool,
    bytes: u64,
    suggestions: &mut Vec<BlockingItem>,
    total_bytes: &mut u64,
) -> Result<(), String> {
    let pooled = is_pooled_path(project, duong);
    if let Some(chan) = try_clean_worktree_with(
        project, &row.slug, &row.ma_task, &row.nhanh, duong, tich_hop, goc_canon, force_clean,
    )? {
        if pooled {
            mark_pool_slot_status(project, duong, "quarantined", &row.slug, &row.ma_task, &row.nhanh)?;
        }
        suggestions.push(chan);
        return Ok(());
    }
    println!("  cleaned: {}", row.ma_task);
    *total_bytes -= bytes;
    if pooled {
        remove_pool_slot_by_path(project, duong)?;
    }
    Ok(())
}

#[allow(clippy::too_many_arguments)]
pub(super) fn sweep_row(
    project: &Path,
    row: &worktree_registry::WorktreeRow,
    goc_canon: &Path,
    do_clean: bool,
    force_clean: bool,
    warnings: &mut Vec<String>,
    suggestions: &mut Vec<BlockingItem>,
    total_bytes: &mut u64,
) -> Result<(), String> {
    let duong_s = row.duong_dan.as_deref().unwrap_or("");
    let duong = Path::new(duong_s);
    let tich_hop = integration_branch(project, &row.slug)?;
    let bytes = dir_size_bytes(duong);
    *total_bytes += bytes;
    let tuoi = age_days(&row.tao_luc);
    let sach = is_wt_clean(duong);
    let merged = is_merged_into(project, &row.nhanh, &tich_hop);
    println!(
        "| {} | {} | {} | {} | {:.1} | {} | {} |",
        row.ma_task, row.slug, duong_s, tuoi, (bytes as f64) / (1024.0 * 1024.0),
        if sach { "yes" } else { "no" }, if merged { "yes" } else { "no" }
    );
    if tuoi > TRAN_TUOI_NGAY {
        warnings.push(format!("WARNING: {} is {} days old (threshold {} days) — clean it up.", row.ma_task, tuoi, TRAN_TUOI_NGAY));
    }
    if do_clean {
        clean_one_sweep_row(project, row, duong, &tich_hop, goc_canon, force_clean, bytes, suggestions, total_bytes)?;
    } else if let Some(chan) = blocking_full_reason(project, &row.ma_task, &row.nhanh, duong, &tich_hop) {
        suggestions.push(chan);
    }
    Ok(())
}

pub(super) fn untracked_unmerged_reason(
    project: &Path,
    goc_canon: &Path,
    ma_task: &str,
    nhanh: &str,
    duong: &Path,
) -> Option<BlockingItem> {
    let pooled = is_pooled_path(project, duong);
    let canon_d = canon_or_abs(duong);
    let slug_part = canon_d
        .strip_prefix(goc_canon)
        .ok()
        .and_then(|rel| rel.components().next())
        .and_then(|c| c.as_os_str().to_str())
        .filter(|s| *s != "_pool")
        .unwrap_or("");
    let cand = if !slug_part.is_empty() {
        integration_branch(project, slug_part).unwrap_or_default()
    } else {
        String::new()
    };
    let tich_hop = if !cand.is_empty() && branch_exists(project, &cand) {
        cand
    } else {
        current_branch(project)
    };
    if !nhanh.is_empty() && branch_exists(project, nhanh) {
        if !tich_hop.is_empty() && nhanh != tich_hop && !is_merged_into(project, nhanh, &tich_hop) {
            return Some(make_blocking(ma_task, nhanh, duong, "chua-merge", None));
        }
        return None;
    }
    if !pooled && !tich_hop.is_empty() && branch_exists(project, &tich_hop) {
        let head_sha = run_git_raw(duong, &["rev-parse", "HEAD"], false)
            .ok()
            .filter(|o| o.code == 0)
            .map(|o| o.stdout.trim().to_string())
            .unwrap_or_default();
        let merged = !head_sha.is_empty()
            && run_git_raw(project, &["merge-base", "--is-ancestor", &head_sha, &tich_hop], false)
                .is_ok_and(|o| o.code == 0);
        if !merged {
            let label = if nhanh.is_empty() { "HEAD" } else { nhanh };
            return Some(make_blocking(ma_task, label, duong, "chua-merge", None));
        }
    }
    None
}

pub(super) fn clean_untracked_worktree(
    project: &Path,
    w: &GitWtEntry,
    goc_canon: &Path,
    force_clean: bool,
    suggestions: &mut Vec<BlockingItem>,
) -> Result<(), String> {
    let p = Path::new(&w.duong_dan);
    let name = p.file_name().and_then(|s| s.to_str()).unwrap_or("");
    let pooled = is_pooled_path(project, p);
    let dir_block = if force_clean {
        force_clean_dir_reason(project, name, &w.nhanh, p, goc_canon)
    } else {
        blocking_dir_reason(project, name, &w.nhanh, p)
    };
    if let Some(chan) = dir_block {
        if pooled {
            mark_pool_slot_status(project, p, "quarantined", "", "", &w.nhanh)?;
        }
        suggestions.push(chan);
        return Ok(());
    }
    if let Some(chan) = untracked_unmerged_reason(project, goc_canon, name, &w.nhanh, p) {
        if pooled {
            mark_pool_slot_status(project, p, "quarantined", "", "", &w.nhanh)?;
        }
        suggestions.push(chan);
        return Ok(());
    }
    let err_opt = if force_clean {
        run_git_raw(p, &["clean", "-fdx"], true).err().or_else(|| remove_wt_dir(project, p))
    } else {
        remove_wt_dir(project, p)
    };
    if let Some(err) = err_opt {
        if pooled {
            mark_pool_slot_status(project, p, "quarantined", "", "", &w.nhanh)?;
        }
        suggestions.push(refusal_reason(project, name, &w.nhanh, p, err));
        return Ok(());
    }
    if pooled {
        remove_pool_slot_by_path(project, p)?;
    }
    println!("  cleaned: {}", w.duong_dan);
    Ok(())
}

fn push_unique_canon_dir(roots: &mut Vec<PathBuf>, cand: &Path) {
    if !cand.is_dir() {
        return;
    }
    let canon = canon_or_abs(cand);
    if !roots.contains(&canon) {
        roots.push(canon);
    }
}

fn worktree_container_ancestor(wt_path: &Path) -> Option<PathBuf> {
    let norm = wt_path.to_string_lossy().replace('\\', "/");
    for marker in ["/.tdq-worktrees/", "/.worktrees/", "/.claude/worktrees/"] {
        if let Some(pos) = norm.find(marker) {
            return Some(PathBuf::from(&norm[..pos + marker.len() - 1]));
        }
    }
    wt_path.parent().and_then(|p| p.parent()).map(Path::to_path_buf)
}

fn discover_all_worktree_roots(project: &Path, con_lai: &[worktree_registry::WorktreeRow]) -> Result<(Vec<PathBuf>, Vec<PathBuf>), String> {
    let primary = canon_or_abs(&worktree_root_dir(project)?);
    let mut wt_roots = vec![primary.clone()];
    let mut extra_repos = Vec::new();
    let proj_canon = canon_or_abs(project);
    for cand in [project.join(".tdq-worktrees"), project.join(".worktrees"), project.join(".claude").join("worktrees")] {
        push_unique_canon_dir(&mut wt_roots, &cand);
    }
    if let Some(parent) = project.parent() {
        if let Some(repo_name) = project.file_name().and_then(|s| s.to_str()) {
            push_unique_canon_dir(&mut wt_roots, &parent.join(".tdq-worktrees").join(repo_name));
        }
        push_unique_canon_dir(&mut wt_roots, &parent.join(".tdq-worktrees"));
    }
    for row in con_lai {
        if let Some(anc) = row.duong_dan.as_deref().and_then(|p| worktree_container_ancestor(Path::new(p))) {
            push_unique_canon_dir(&mut wt_roots, &anc);
        }
    }
    if let Ok(git_wts) = list_git_worktrees(project) {
        for w in git_wts.into_iter().skip(1) {
            let norm = w.duong_dan.replace('\\', "/");
            if ["/.tdq-worktrees/", "/.worktrees/", "/.claude/worktrees/"].iter().any(|m| norm.contains(m)) {
                if let Some(anc) = worktree_container_ancestor(Path::new(&w.duong_dan)) {
                    push_unique_canon_dir(&mut wt_roots, &anc);
                }
            }
        }
    }
    if let Ok(raw) = env::var("TDQ_ALL_WORKTREE_ROOTS") {
        for part in env::split_paths(&raw) {
            if part.join(".git").exists() && canon_or_abs(&part) != proj_canon {
                push_unique_canon_dir(&mut extra_repos, &part);
            } else {
                push_unique_canon_dir(&mut wt_roots, &part);
            }
        }
    }
    Ok((wt_roots, extra_repos))
}

fn find_matching_root<'a>(roots: &'a [PathBuf], duong: &Path) -> Option<&'a PathBuf> {
    roots.iter().find(|r| is_in_sweep_scope(r, duong))
}

fn sweep_untracked_multi(
    project: &Path,
    roots: &[PathBuf],
    known: &HashSet<PathBuf>,
    do_clean: bool,
    force_clean: bool,
    suggestions: &mut Vec<BlockingItem>,
) -> Result<(), String> {
    let all = list_git_worktrees(project)?;
    let (mut ngoai, mut la) = (Vec::new(), Vec::new());
    for w in all.into_iter().skip(1) {
        let p = Path::new(&w.duong_dan);
        if let Some(root_hit) = find_matching_root(roots, p) {
            if !known.contains(&canon_or_abs(p)) {
                la.push((w, root_hit.clone()));
            }
        } else {
            ngoai.push(w.duong_dan);
        }
    }
    if !la.is_empty() {
        println!("\nIn scope, no ledger row:");
        for (w, root_hit) in la {
            println!("  {}", w.duong_dan);
            if do_clean {
                clean_untracked_worktree(project, &w, &root_hit, force_clean, suggestions)?;
            }
        }
        if do_clean {
            run_git_raw(project, &["worktree", "prune"], true)?;
        }
    }
    if !ngoai.is_empty() {
        println!("\nOut of scope (listed only, never removed — they live outside {}):", roots[0].display());
        for p in ngoai {
            println!("  {}", p);
        }
    }
    Ok(())
}

pub(super) fn collect_open_rows_for_sweep(project: &Path) -> Result<Vec<worktree_registry::WorktreeRow>, String> {
    let mut con_lai = Vec::new();
    let mut da_dong = 0usize;
    for row in open_rows(project, None) {
        if row.duong_dan.as_deref().is_some_and(|p| Path::new(p).is_dir()) {
            con_lai.push(row);
        } else {
            let reason = if row.duong_dan.is_some() { "bien-mat" } else { "thieu-duong-dan" };
            close_row(project, &row.slug, &row.ma_task, reason)?;
            da_dong += 1;
            println!("closed row {}: {}", row.ma_task, reason);
        }
    }
    if da_dong > 0 {
        run_git_raw(project, &["worktree", "prune"], true)?;
    }
    Ok(con_lai)
}

fn sweep_one_repo(
    project: &Path,
    do_clean: bool,
    force_clean: bool,
    all_roots: bool,
) -> Result<i32, String> {
    if !is_git_repo(project) {
        return Err("This directory is not a git repo.".to_string());
    }
    let con_lai = collect_open_rows_for_sweep(project)?;
    let (roots, extra_repos) = if all_roots {
        discover_all_worktree_roots(project, &con_lai)?
    } else {
        (vec![canon_or_abs(&worktree_root_dir(project)?)], Vec::new())
    };
    if all_roots {
        let joined = roots.iter().map(|p| p.display().to_string()).collect::<Vec<_>>().join(", ");
        println!("Roots scanned ({}): {}", roots.len(), joined);
    }
    let mut blocked = sweep_repo_body(project, &roots, &con_lai, do_clean, force_clean)?;
    for extra in extra_repos {
        println!("\n=== Root repo: {} ===", extra.display());
        if sweep_one_repo(&extra, do_clean, force_clean, true)? != 0 {
            blocked = true;
        }
    }
    Ok(if blocked { 1 } else { 0 })
}

fn sweep_repo_body(
    project: &Path,
    roots: &[PathBuf],
    con_lai: &[worktree_registry::WorktreeRow],
    do_clean: bool,
    force_clean: bool,
) -> Result<bool, String> {
    println!("| Task | Request | Path | Age (days) | Size (MB) | Clean? | Merged? |");
    println!("|---|---|---|---|---|---|---|");
    let (mut warnings, mut suggestions, mut total_bytes) = (Vec::new(), Vec::new(), 0u64);
    for row in con_lai {
        let scope_root = row.duong_dan.as_deref()
            .and_then(|p| find_matching_root(roots, Path::new(p)))
            .unwrap_or(&roots[0]);
        sweep_row(project, row, scope_root, do_clean, force_clean, &mut warnings, &mut suggestions, &mut total_bytes)?;
    }
    if con_lai.is_empty() {
        println!("(the ledger holds no open worktree)");
    }
    let known: HashSet<PathBuf> = con_lai.iter().filter_map(|r| r.duong_dan.as_deref()).map(|p| canon_or_abs(Path::new(p))).collect();
    sweep_untracked_multi(project, roots, &known, do_clean, force_clean, &mut suggestions)?;
    if do_clean {
        reconcile_pool_after_clean(project)?;
    }
    let total_mb = (total_bytes as f64) / (1024.0 * 1024.0);
    if total_mb > TRAN_TONG_MB {
        warnings.push(format!("WARNING: worktrees take {:.0} MB (threshold {:.0} MB) — clean them up.", total_mb, TRAN_TONG_MB));
    }
    write_md(project)?;
    log_team(&format!("sweep → {} open · {:.1} MB · {} kept back", con_lai.len(), total_mb, suggestions.len()));
    for w in warnings { println!("{}", w); }
    print_suggestions(&suggestions)?;
    Ok(suggestions.iter().any(|s| s.ly_do == "ban" || s.ly_do == "bo-qua"))
}

pub(super) fn cmd_sweep_with(project: &Path, do_clean: bool, force_clean: bool, all_roots: bool) -> Result<i32, String> {
    if force_clean && !do_clean {
        return Err("--force-clean requires --clean.".to_string());
    }
    sweep_one_repo(project, do_clean, force_clean, all_roots)
}

#[allow(dead_code)]
pub(super) fn cmd_sweep(project: &Path, do_clean: bool, force_clean: bool) -> Result<i32, String> {
    cmd_sweep_with(project, do_clean, force_clean, false)
}

