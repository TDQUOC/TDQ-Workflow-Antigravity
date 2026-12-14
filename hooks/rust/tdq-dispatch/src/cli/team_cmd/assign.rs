//! Submodule of `cli::team_cmd`.

use super::*;

// ---------------------------------------------------------------------------
// Scheduling, TCAS collision, & wave assignment
// ---------------------------------------------------------------------------

pub(super) fn ly_do_giu_desc(code: &str) -> Option<&'static str> {
    match code {
        "phu-thuoc" => Some("the task depends on another task that is not finished"),
        "vung-khoa" => Some("no separate file area is declared, so it cannot be split off"),
        "mcp" => Some("the task needs an MCP tool a sub-agent does not have"),
        "file-luat" => Some("it edits the very rule/hook file the leader runs on"),
        "hop-dong" => Some("the task defines a shared contract that later tasks read"),
        _ => None,
    }
}

pub(crate) fn canonicalize_luat_path(rel_path: &str) -> (String, bool) {
    let raw = rel_path.trim().replace('\\', "/").to_ascii_lowercase();
    let mut stack: Vec<&str> = Vec::new();
    for seg in raw.split('/') {
        if seg.is_empty() || seg == "." {
            continue;
        }
        if seg == ".." {
            if stack.pop().is_none() {
                return (String::new(), true);
            }
        } else {
            stack.push(seg);
        }
    }
    (stack.join("/"), false)
}

pub(crate) fn is_file_luat_path(rel_path: &str) -> bool {
    let (norm, escaped) = canonicalize_luat_path(rel_path);
    if escaped {
        return true;
    }
    if norm.is_empty() {
        return false;
    }
    let parts: Vec<&str> = norm.split('/').collect();
    let fname = *parts.last().unwrap_or(&"");
    if matches!(fname, "agents.md" | "claude.md" | "hooks.json") {
        return true;
    }
    if matches!(parts[0], "skills" | "hooks" | "agents" | "rules" | ".claude" | ".codex" | ".agents") {
        return true;
    }
    if parts.len() >= 3 && parts[0] == "plugins" && matches!(parts[2], "skills" | "hooks" | "agents" | "rules") {
        return true;
    }
    parts.contains(&"hooks")
}

pub(crate) fn is_doc_only_luat_path(rel_path: &str) -> bool {
    let (norm, escaped) = canonicalize_luat_path(rel_path);
    if escaped || norm.is_empty() {
        return false;
    }
    let parts: Vec<&str> = norm.split('/').collect();
    let fname = *parts.last().unwrap_or(&"");
    if parts.contains(&"hooks") || matches!(fname, "agents.md" | "claude.md" | "hooks.json") {
        return false;
    }
    fname.ends_with(".md") || fname.ends_with(".txt")
}

pub(super) fn quyet_dinh_task_with(task: &Task, tasks: &[Task], any_deps: bool, allow_doc_only: bool) -> (&'static str, &'static str) {
    if task.can_mcp {
        return ("tu_lam", "mcp");
    }
    if task.vung_file.is_empty() {
        return ("tu_lam", "vung-khoa");
    }
    if task.vung_file.iter().any(|d| is_file_luat_path(d)) {
        let all_docs = allow_doc_only && task.vung_file.iter().all(|d| is_doc_only_luat_path(d));
        if !all_docs {
            return ("tu_lam", "file-luat");
        }
    }
    if any_deps {
        return ("giao", "");
    }
    let chua_xong: HashSet<&str> = tasks.iter().filter(|t| !t.xong()).map(|t| t.ma.as_str()).collect();
    for dong in &task.text {
        for m in task_ref_re().find_iter(dong) {
            let r = m.as_str();
            if r != task.ma && chua_xong.contains(r) {
                return ("tu_lam", "phu-thuoc");
            }
        }
    }
    ("giao", "")
}

pub(super) fn is_swarm_assign(project: &Path, plan: &Path, swarm_flag: bool) -> bool {
    if swarm_flag {
        return true;
    }
    if env::var("TDQ_SWARM")
        .ok()
        .is_some_and(|v| matches!(v.trim().to_ascii_lowercase().as_str(), "1" | "true" | "yes" | "on"))
    {
        return true;
    }
    let st = read_state_fail_open(project);
    if st.get("implement_mode").and_then(Value::as_str).is_some_and(|m| m.eq_ignore_ascii_case("swarm"))
        || st.get("swarm").and_then(Value::as_bool) == Some(true)
    {
        return true;
    }
    static MODE_SWARM_RE: OnceLock<Regex> = OnceLock::new();
    let mode_re = re_slot(&MODE_SWARM_RE, r"(?i)^mode(?:\s+thực\s+thi)?\s*:\s*swarm\b");
    fs::read_to_string(plan)
        .ok()
        .is_some_and(|raw| raw.lines().take(15).any(|l| mode_re.is_match(l.trim())))
}

pub(super) fn quyet_dinh_task_for_assign(
    task: &Task,
    tasks: &[Task],
    any_deps: bool,
    allow_doc_only: bool,
    swarm_mode: bool,
) -> (&'static str, &'static str) {
    let dec = quyet_dinh_task_with(task, tasks, any_deps, allow_doc_only);
    if !swarm_mode || dec != ("tu_lam", "file-luat") {
        return dec;
    }
    if task.vung_file.iter().any(|d| canonicalize_luat_path(d).1) {
        return dec;
    }
    if !any_deps && has_unfinished_prose_ref(task, tasks) {
        return ("tu_lam", "phu-thuoc");
    }
    ("giao", "")
}

fn has_unfinished_prose_ref(task: &Task, tasks: &[Task]) -> bool {
    let chua_xong: HashSet<&str> = tasks.iter().filter(|t| !t.xong()).map(|t| t.ma.as_str()).collect();
    for dong in &task.text {
        for m in task_ref_re().find_iter(dong) {
            let r = m.as_str();
            if r != task.ma && chua_xong.contains(r) {
                return true;
            }
        }
    }
    false
}

#[allow(dead_code)]
pub(super) fn quyet_dinh_task(task: &Task, tasks: &[Task], any_deps: bool) -> (&'static str, &'static str) {
    quyet_dinh_task_with(task, tasks, any_deps, true)
}


pub(super) fn dot_som_nhat<'a>(
    task: &'a Task,
    min_wave: usize,
    tasks_by_wave: &mut HashMap<usize, Vec<&'a Task>>,
    project_root: &Path,
    tcas_mode: &str,
) -> usize {
    let mut dot = min_wave;
    loop {
        let collided = tasks_by_wave.get(&dot).and_then(|others| {
            others.iter().find_map(|other| {
                detect_tcas_collision_tasks(other, task, project_root, tcas_mode)
                    .map(|reason| (other.ma.as_str(), reason))
            })
        });
        if let Some((other_ma, reason)) = collided {
            log_team(&format!("tcas-collision → {} collisions with {} ({}) at wave {}", task.ma, other_ma, reason, dot));
            dot += 1;
        } else {
            break;
        }
    }
    tasks_by_wave.entry(dot).or_default().push(task);
    dot
}

pub(super) fn phase_sort_key(name: &str) -> (u64, &str) {
    let digits: String = name.chars().filter(char::is_ascii_digit).collect();
    let num = digits.parse::<u64>().unwrap_or(0);
    (num, name)
}

pub(super) fn chia_dot(tasks: &[Task], project_root: &Path, tcas_mode: &str) -> HashMap<String, usize> {
    let phu_thuoc = doc_phu_thuoc(tasks);
    let declared = phu_thuoc.values().filter(|s| !s.is_empty()).count();
    if declared == 0 {
        log_team("chia-dot → no task declares a dependency line, falling back to phase-name order");
        return chia_dot_theo_phase(tasks, project_root, tcas_mode);
    }
    log_team(&format!("chia-dot → {}/{} task(s) declare dependencies, ordering by graph", declared, tasks.len()));
    chia_dot_theo_phu_thuoc(tasks, &phu_thuoc, project_root, tcas_mode)
}

pub(super) fn chia_dot_theo_phase(tasks: &[Task], project_root: &Path, tcas_mode: &str) -> HashMap<String, usize> {
    let mut phases: Vec<&str> = tasks.iter().map(|t| t.phase.as_str()).collect();
    phases.sort_by_key(|p| phase_sort_key(p));
    phases.dedup();
    let mut out = HashMap::new();
    let mut nen = 0usize;
    for ph in phases {
        let mut by_wave = HashMap::new();
        for t in tasks.iter().filter(|t| t.phase == ph) {
            let rel = dot_som_nhat(t, 1, &mut by_wave, project_root, tcas_mode);
            out.insert(t.ma.clone(), nen + rel);
        }
        nen += by_wave.keys().copied().max().unwrap_or(0);
    }
    out
}

pub(super) fn chia_dot_theo_phu_thuoc(
    tasks: &[Task],
    phu_thuoc: &HashMap<String, HashSet<String>>,
    project_root: &Path,
    tcas_mode: &str,
) -> HashMap<String, usize> {
    let mut remaining: Vec<&Task> = tasks.iter().collect();
    let mut dot_map: HashMap<String, usize> = HashMap::new();
    let mut by_wave: HashMap<usize, Vec<&Task>> = HashMap::new();
    while !remaining.is_empty() {
        let mut ready: Vec<&Task> = remaining
            .iter()
            .copied()
            .filter(|t| phu_thuoc.get(&t.ma).into_iter().flatten().all(|d| dot_map.contains_key(d)))
            .collect();
        if ready.is_empty() {
            let mut names: Vec<&str> = remaining.iter().map(|t| t.ma.as_str()).collect();
            names.sort_unstable();
            log_team(&format!("chia-dot → cut the dependency cycle at {}", names.join(", ")));
            ready = remaining.clone();
        }
        let mut done_ids = HashSet::new();
        for t in ready {
            let nen = phu_thuoc
                .get(&t.ma)
                .into_iter()
                .flatten()
                .filter_map(|d| dot_map.get(d))
                .copied()
                .max()
                .unwrap_or(0)
                + 1;
            let wave = dot_som_nhat(t, nen, &mut by_wave, project_root, tcas_mode);
            dot_map.insert(t.ma.clone(), wave);
            done_ids.insert(t.ma.as_str());
        }
        remaining.retain(|t| !done_ids.contains(t.ma.as_str()));
    }
    dot_map
}

pub(super) fn b_level(tasks: &[Task], phu_thuoc: &HashMap<String, HashSet<String>>) -> HashMap<String, u64> {
    let mut sau: HashMap<&str, Vec<&str>> = tasks.iter().map(|t| (t.ma.as_str(), Vec::new())).collect();
    for t in tasks {
        for dep in phu_thuoc.get(&t.ma).into_iter().flatten() {
            if let Some(bucket) = sau.get_mut(dep.as_str()) {
                bucket.push(t.ma.as_str());
            }
        }
    }
    let phut: HashMap<&str, u64> = tasks.iter().map(|t| (t.ma.as_str(), phut_uoc_luong(t))).collect();
    let mut memo = HashMap::new();
    let mut visiting = HashSet::new();
    for t in tasks {
        b_level_rec(&t.ma, &sau, &phut, &mut memo, &mut visiting);
    }
    memo.into_iter().map(|(k, v)| (k.to_string(), v)).collect()
}

pub(super) fn b_level_rec<'a>(
    ma: &'a str,
    sau: &HashMap<&'a str, Vec<&'a str>>,
    phut: &HashMap<&'a str, u64>,
    memo: &mut HashMap<&'a str, u64>,
    visiting: &mut HashSet<&'a str>,
) -> u64 {
    if let Some(&v) = memo.get(ma) {
        return v;
    }
    if !visiting.insert(ma) {
        return 0;
    }
    let child_max = sau
        .get(ma)
        .map(|kids| kids.iter().map(|k| b_level_rec(k, sau, phut, memo, visiting)).max().unwrap_or(0))
        .unwrap_or(0);
    visiting.remove(ma);
    let val = phut.get(ma).copied().unwrap_or(1) + child_max;
    memo.insert(ma, val);
    val
}

// ---------------------------------------------------------------------------
// State, context, & map persistence
// ---------------------------------------------------------------------------

pub(super) fn read_state_fail_open(project: &Path) -> Value {
    let path = project.join("docs").join("tdq").join("state.json");
    fs::read_to_string(path)
        .ok()
        .and_then(|s| serde_json::from_str::<Value>(&s).ok())
        .filter(Value::is_object)
        .unwrap_or_else(|| json!({}))
}

pub(super) fn duong_ban_do(project: &Path, slug: &str) -> PathBuf {
    project.join("docs").join("tdq").join("team").join(format!("{}.json", slug))
}

pub(super) fn load_context(project: &Path, need_map: bool) -> Result<(String, PathBuf, Option<Value>), String> {
    let state = read_state_fail_open(project);
    let slug = state
        .get("active_request")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .ok_or_else(|| "No request is open — nothing to assign.".to_string())?
        .to_string();
    let default_rel = PathBuf::from("docs").join("tdq").join("plan").join(format!("{}.md", slug));
    let plan = match state.get("plan_file").and_then(Value::as_str).filter(|s| !s.trim().is_empty()) {
        Some(rel) => {
            let p = Path::new(rel);
            if p.is_absolute() { p.to_path_buf() } else { project.join(p) }
        }
        None => project.join(default_rel),
    };
    if !plan.is_file() {
        return Err(format!("Plan not found: {}", plan.display()));
    }
    let map_path = duong_ban_do(project, &slug);
    let mut ban_do = None;
    if map_path.is_file() {
        let raw = fs::read_to_string(&map_path).map_err(|e| {
            format!("The assignment map is broken ({}): {}. Run again: python3 scripts/tdq_team.py assign", map_path.display(), e)
        })?;
        let parsed: Value = serde_json::from_str(&raw).map_err(|e| {
            format!("The assignment map is broken ({}): {}. Run again: python3 scripts/tdq_team.py assign", map_path.display(), e)
        })?;
        ban_do = Some(parsed);
    } else if need_map {
        return Err("No assignment map yet. Run: python3 scripts/tdq_team.py assign".to_string());
    }
    if need_map {
        let map_val = ban_do.as_ref().ok_or_else(|| {
            "No assignment map yet. Run: python3 scripts/tdq_team.py assign".to_string()
        })?;
        let (stale, reason) = kiem_tra_stale(&plan, map_val);
        if stale {
            return Err(format!(
                "The plan changed after assignment — the map is stale ({}). Run again: python3 scripts/tdq_team.py assign",
                reason
            ));
        }
    }
    Ok((slug, plan, ban_do))
}

pub(super) fn load_context_map(project: &Path) -> Result<(String, PathBuf, Value), String> {
    let (slug, plan, opt) = load_context(project, true)?;
    let map = opt.ok_or_else(|| "No assignment map yet. Run: python3 scripts/tdq_team.py assign".to_string())?;
    Ok((slug, plan, map))
}

pub(super) fn relpath_display(target: &Path, base: &Path) -> String {
    if let Ok(rel) = target.strip_prefix(base) {
        return rel.to_string_lossy().into_owned();
    }
    target.to_string_lossy().into_owned()
}

// ---------------------------------------------------------------------------
// Subcommands: assign, audit, wave
// ---------------------------------------------------------------------------

pub(super) fn file_nong(tasks: &[Task]) -> Vec<(String, Vec<String>)> {
    let mut by_path: HashMap<String, Vec<String>> = HashMap::new();
    for t in tasks {
        for p in &t.vung_file {
            by_path.entry(p.replace('\\', "/")).or_default().push(t.ma.clone());
        }
    }
    let mut hot: Vec<(String, Vec<String>)> = by_path.into_iter().filter(|(_, v)| v.len() >= 2).collect();
    hot.sort_by(|a, b| b.1.len().cmp(&a.1.len()).then_with(|| a.0.cmp(&b.0)));
    hot
}

fn slug_from_plan_or_state(project: &Path, plan: &Path) -> String {
    let stem = plan.file_stem().and_then(|s| s.to_str()).unwrap_or("").trim().to_string();
    static DATE_RE: OnceLock<Regex> = OnceLock::new();
    if re_slot(&DATE_RE, r"^\d{4}-\d{2}-\d{2}").is_match(&stem) {
        return stem;
    }
    let state = read_state_fail_open(project);
    if let Some(active) = state.get("active_request").and_then(Value::as_str).map(str::trim).filter(|s| !s.is_empty()) {
        return active.to_string();
    }
    if !stem.is_empty() { stem } else { "default".to_string() }
}

pub(super) fn load_assign_context(project: &Path, plan_opt: Option<&str>) -> Result<(String, PathBuf), String> {
    let Some(raw_plan) = plan_opt.filter(|s| !s.trim().is_empty()) else {
        let (slug, plan, _) = load_context(project, false)?;
        return Ok((slug, plan));
    };
    let p = Path::new(raw_plan);
    let plan = if p.is_absolute() { p.to_path_buf() } else { project.join(p) };
    if !plan.is_file() {
        return Err(format!("Plan file not found: {}", plan.display()));
    }
    let slug = slug_from_plan_or_state(project, &plan);
    Ok((slug, plan))
}

fn build_assign_task_map(
    tasks: &[Task],
    dot: &HashMap<String, usize>,
    any_deps: bool,
    allow_doc_only: bool,
    swarm_mode: bool,
) -> (Map<String, Value>, usize) {
    let mut task_map = Map::new();
    let mut giao_count = 0usize;
    for t in tasks {
        let (qd, ly_do) = quyet_dinh_task_for_assign(t, tasks, any_deps, allow_doc_only, swarm_mode);
        if qd == "giao" {
            giao_count += 1;
        }
        let mut rec = Map::new();
        rec.insert("quyet_dinh".to_string(), json!(qd));
        rec.insert("ly_do".to_string(), json!(ly_do));
        rec.insert("vung_file".to_string(), json!(t.vung_file));
        rec.insert("dot".to_string(), json!(dot.get(&t.ma).copied().unwrap_or(1)));
        if swarm_mode && qd == "giao" {
            rec.insert("workspace".to_string(), json!("branch"));
        }
        if !t.worktree_required {
            rec.insert("worktree_required".to_string(), json!(false));
        }
        task_map.insert(t.ma.clone(), Value::Object(rec));
    }
    (task_map, giao_count)
}

pub(super) fn cmd_assign_with(project: &Path, plan_opt: Option<&str>, swarm_flag: bool) -> Result<i32, String> {
    let (slug, plan) = load_assign_context(project, plan_opt)?;
    let tasks = doc_plan(&plan)?;
    if tasks.is_empty() {
        return Err(format!("The plan holds no readable task: {}", plan.display()));
    }
    let team_cfg = load_team_config(project, project);
    let swarm_mode = is_swarm_assign(project, &plan, swarm_flag);
    let any_deps = doc_phu_thuoc(&tasks).values().any(|s| !s.is_empty());
    let dot = chia_dot(&tasks, project, &team_cfg.tcas_mode);
    let (proj_sha, proj_mode) = tinh_sha_projection(&tasks);
    let (task_map, giao_count) = build_assign_task_map(&tasks, &dot, any_deps, team_cfg.allow_doc_only_file_luat, swarm_mode);
    let max_dot = dot.values().copied().max().unwrap_or(1);
    let mut ban_do = Map::new();
    ban_do.insert("slug".into(), json!(slug));
    ban_do.insert("plan_file".into(), json!(relpath_display(&plan, project)));
    ban_do.insert("plan_sha".into(), json!(sha_file(&plan)?));
    ban_do.insert("projection_version".into(), json!("v1"));
    ban_do.insert("projection_mode".into(), json!(proj_mode));
    ban_do.insert("plan_assignment_sha".into(), json!(proj_sha));
    if swarm_mode {
        ban_do.insert("swarm".into(), json!(true));
        ban_do.insert("workspace_policy".into(), json!("branch"));
        ban_do.insert("max_parallel_branches".into(), json!(team_cfg.max_parallel_branches));
    }
    ban_do.insert("tasks".into(), Value::Object(task_map.clone()));
    let map_path = duong_ban_do(project, &slug);
    let _guard = acquire_sidecar_lock(&map_path, Duration::from_millis(2000))?;
    let body = format!("{}\n", serde_json::to_string_pretty(&Value::Object(ban_do)).map_err(|e| e.to_string())?);
    atomic_write_file(&map_path, body.as_bytes()).map_err(|e| e.to_string())?;
    print_assign_summary(project, &map_path, &tasks, &task_map, giao_count, max_dot);
    if swarm_mode {
        println!("Swarm mode: workspace=branch · max_parallel_branches={}", team_cfg.max_parallel_branches);
    }
    Ok(0)
}

#[allow(dead_code)]
pub(super) fn cmd_assign(project: &Path) -> Result<i32, String> {
    cmd_assign_with(project, None, false)
}

pub(super) fn print_assign_summary(
    project: &Path,
    map_path: &Path,
    tasks: &[Task],
    task_map: &Map<String, Value>,
    giao: usize,
    max_dot: usize,
) {
    log_team(&format!(
        "assign → {} task(s) · assigned {} · kept {} · {} wave(s)",
        tasks.len(),
        giao,
        tasks.len() - giao,
        max_dot
    ));
    println!("Map: {}", relpath_display(map_path, project));
    println!("Assigned to sub-agents: {}/{} task(s) · {} wave(s)", giao, tasks.len(), max_dot);
    for t in tasks {
        if let Some(rec) = task_map.get(&t.ma) {
            if rec.get("quyet_dinh").and_then(Value::as_str) == Some("tu_lam") {
                let reason = rec.get("ly_do").and_then(Value::as_str).unwrap_or("");
                let desc = ly_do_giu_desc(reason).unwrap_or("");
                println!("  KEPT {} — {}: {}", t.ma, reason, desc);
            }
        }
    }
    for (hot_path, ma_list) in file_nong(tasks) {
        log_team(&format!("assign → HOT FILE {} touched by {} task(s)", hot_path, ma_list.len()));
        println!("  HOT FILE {} — {} tasks touch it: {}", hot_path, ma_list.len(), ma_list.join(", "));
        println!("     Suggestion: pull the shared change into ONE task in an earlier wave, so the rest branch off a settled file.");
    }
}

pub(super) fn audit_task_record(ma: &str, rec: &Map<String, Value>, problems: &mut Vec<String>) {
    let qd = rec.get("quyet_dinh").and_then(Value::as_str);
    let missing: Vec<&str> = ["quyet_dinh", "ly_do", "vung_file", "dot"]
        .into_iter()
        .filter(|k| !rec.contains_key(*k))
        .collect();
    if qd == Some("giao") {
        let empty_area = rec.get("vung_file").and_then(Value::as_array).is_none_or(Vec::is_empty);
        if empty_area {
            problems.push(format!("Assigned: {} — recorded as handed to a sub-agent but the file area is EMPTY, the hook can block nobody", ma));
        }
        if !missing.is_empty() {
            problems.push(format!("Assigned: {} — the record is missing field(s) {}", ma, missing.join(", ")));
        }
        return;
    }
    if !missing.is_empty() {
        problems.push(format!("Kept: {} — the record is missing field(s) {}", ma, missing.join(", ")));
    }
    if qd != Some("tu_lam") {
        let qd_str = qd.unwrap_or("None");
        problems.push(format!("Kept: {} — decision \"{}\" is not valid (only giao / tu_lam)", ma, qd_str));
        return;
    }
    let reason = rec.get("ly_do").and_then(Value::as_str).unwrap_or("").trim();
    if reason.is_empty() {
        problems.push(format!("Kept: {} — kept by the leader with NO reason", ma));
    } else if ly_do_giu_desc(reason).is_none() {
        problems.push(format!(
            "Kept: {} — reason \"{}\" is not one of the 5 groups (file-luat, hop-dong, mcp, phu-thuoc, vung-khoa)",
            ma, reason
        ));
    }
}

pub(super) fn cmd_audit(project: &Path) -> Result<i32, String> {
    let (_slug, _plan, ban_do) = load_context_map(project)?;
    let tasks_obj = ban_do.get("tasks").and_then(Value::as_object).ok_or_else(|| "Invalid map".to_string())?;
    let mut problems = Vec::new();
    let mut giao = 0usize;
    for (ma, val) in tasks_obj {
        let Some(rec) = val.as_object() else {
            continue;
        };
        if rec.get("quyet_dinh").and_then(Value::as_str) == Some("giao") {
            giao += 1;
        }
        audit_task_record(ma, rec, &mut problems);
    }
    let total = tasks_obj.len();
    log_team(&format!("audit → {}/{} assigned · {} problem(s)", giao, total, problems.len()));
    if !problems.is_empty() {
        for p in &problems {
            eprintln!("{}", p);
        }
        eprintln!("Fix: python3 scripts/tdq_team.py assign (or hand-fix the map to use the 5 reason groups)");
        return Ok(1);
    }
    println!("Map clean: {}/{} task(s) assigned to sub-agents.", giao, total);
    Ok(0)
}

pub(super) fn build_prereqs(
    tasks: &HashMap<String, &Task>,
    phu_thuoc: &HashMap<String, HashSet<String>>,
    dot_map: &HashMap<String, usize>,
) -> HashMap<String, HashSet<String>> {
    if phu_thuoc.values().any(|s| !s.is_empty()) {
        return tasks.keys().map(|ma| (ma.clone(), phu_thuoc.get(ma).cloned().unwrap_or_default())).collect();
    }
    tasks
        .keys()
        .map(|ma| {
            let my_dot = dot_map.get(ma).copied().unwrap_or(0);
            let deps = tasks.keys().filter(|k| dot_map.get(*k).copied().unwrap_or(0) < my_dot).cloned().collect();
            (ma.clone(), deps)
        })
        .collect()
}

pub(super) fn wave_hold_reason(
    ma: &str,
    prereqs: &HashMap<String, HashSet<String>>,
    tasks: &HashMap<String, &Task>,
    locked: &HashMap<String, String>,
    vung_file: &[String],
) -> Option<String> {
    let mut missing: Vec<&str> = prereqs
        .get(ma)
        .into_iter()
        .flatten()
        .filter_map(|c| tasks.get(c).filter(|t| !t.xong()).map(|_| c.as_str()))
        .collect();
    missing.sort_unstable();
    if !missing.is_empty() {
        return Some(format!("waiting on unfinished task(s): {}", missing.join(", ")));
    }
    let mut hits: Vec<&str> = vung_file.iter().filter(|d| locked.contains_key(d.as_str())).map(String::as_str).collect();
    hits.sort_unstable();
    if !hits.is_empty() {
        return Some(format!("touches a locked area: {}", hits.join(", ")));
    }
    None
}

pub(super) struct WavePlanResult {
    pub(super) locked: HashMap<String, String>,
    pub(super) phat: Vec<(String, Vec<String>)>,
    pub(super) hoan: Vec<(String, String)>,
    pub(super) cho_slot: Vec<String>,
    pub(super) cap: usize,
    pub(super) in_flight: usize,
}

pub(super) fn task_vung_from_map(tasks_obj: &Map<String, Value>, ma: &str) -> Vec<String> {
    tasks_obj
        .get(ma)
        .and_then(|v| v.get("vung_file"))
        .and_then(Value::as_array)
        .map(|arr| arr.iter().filter_map(Value::as_str).map(str::to_string).collect())
        .unwrap_or_default()
}

pub(super) fn tcas_peer_reason(
    ma: &str,
    vung: &[String],
    peers: &[String],
    tasks: &HashMap<String, &Task>,
    project: &Path,
    task_syms: &HashMap<String, Option<HashSet<String>>>,
    tcas_mode: &str,
) -> Option<String> {
    let syms_b = task_syms.get(ma).and_then(|o| o.as_ref());
    for peer_ma in peers {
        let Some(peer) = tasks.get(peer_ma.as_str()) else { continue; };
        let syms_a = task_syms.get(peer_ma).and_then(|o| o.as_ref());
        if let Some(hit) = symbol_tcas_collision(&peer.vung_file, vung, syms_a, syms_b, project, tcas_mode) {
            return Some(format!("TCAS collision with {}: {}", peer_ma, hit));
        }
    }
    None
}

pub(super) struct WaveCtx<'a> {
    pub(super) project: &'a Path,
    pub(super) tasks: &'a HashMap<String, &'a Task>,
    pub(super) prereqs: &'a HashMap<String, HashSet<String>>,
    pub(super) task_syms: &'a HashMap<String, Option<HashSet<String>>>,
    pub(super) tcas_mode: &'a str,
}

#[allow(clippy::type_complexity)]
pub(super) fn collect_wave_candidates(
    ctx: &WaveCtx<'_>,
    sorted: &[String],
    tasks_obj: &Map<String, Value>,
    locked: &HashMap<String, String>,
    dang_bay: &[String],
) -> (Vec<(String, Vec<String>)>, Vec<(String, String)>) {
    let (mut ready, mut hoan) = (Vec::new(), Vec::new());
    for ma in sorted {
        let vung = task_vung_from_map(tasks_obj, ma);
        if let Some(r) = wave_hold_reason(ma, ctx.prereqs, ctx.tasks, locked, &vung) {
            hoan.push((ma.clone(), r));
        } else if let Some(r) = tcas_peer_reason(ma, &vung, dang_bay, ctx.tasks, ctx.project, ctx.task_syms, ctx.tcas_mode) {
            hoan.push((ma.clone(), r));
        } else {
            ready.push((ma.clone(), vung));
        }
    }
    (ready, hoan)
}

pub(super) fn pack_wave_slots(
    ctx: &WaveCtx<'_>,
    ready: &[(String, Vec<String>)],
    avail: usize,
) -> Vec<(String, Vec<String>)> {
    let mut phat: Vec<(String, Vec<String>)> = Vec::new();
    for (ma, vung) in ready {
        if avail == 0 || phat.len() >= avail {
            break;
        }
        let phat_ids: Vec<String> = phat.iter().map(|(id, _)| id.clone()).collect();
        if tcas_peer_reason(ma, vung, &phat_ids, ctx.tasks, ctx.project, ctx.task_syms, ctx.tcas_mode).is_none() {
            phat.push((ma.clone(), vung.clone()));
        }
    }
    phat
}

pub(super) fn classify_unlaunched_candidates(
    ctx: &WaveCtx<'_>,
    ready: &[(String, Vec<String>)],
    phat: &[(String, Vec<String>)],
    locked: &HashMap<String, String>,
    cap: usize,
    in_flight: usize,
) -> (Vec<(String, String)>, Vec<String>) {
    let phat_ids: Vec<String> = phat.iter().map(|(id, _)| id.clone()).collect();
    let phat_set: HashSet<&str> = phat_ids.iter().map(String::as_str).collect();
    let mut da_dat = locked.clone();
    for (ma, vung) in phat {
        for f in vung {
            da_dat.insert(f.clone(), ma.clone());
        }
    }
    let (mut extra_hoan, mut cho_slot) = (Vec::new(), Vec::new());
    for (ma, vung) in ready {
        if phat_set.contains(ma.as_str()) {
            continue;
        }
        if let Some(r) = wave_hold_reason(ma, ctx.prereqs, ctx.tasks, &da_dat, vung) {
            extra_hoan.push((ma.clone(), r));
        } else if let Some(r) = tcas_peer_reason(ma, vung, &phat_ids, ctx.tasks, ctx.project, ctx.task_syms, ctx.tcas_mode) {
            extra_hoan.push((ma.clone(), r));
        } else {
            log_team(&format!("cum → {} is ready but hits the {}-branch cap ({} in flight), waiting for a slot", ma, cap, in_flight));
            cho_slot.push(ma.clone());
        }
    }
    (extra_hoan, cho_slot)
}

pub(super) fn compute_wave_result(project: &Path) -> Result<Option<WavePlanResult>, String> {
    let (_slug, plan, ban_do) = load_context_map(project)?;
    let list = doc_plan(&plan)?;
    let tasks: HashMap<String, &Task> = list.iter().map(|t| (t.ma.clone(), t)).collect();
    let phu_thuoc = doc_phu_thuoc(&list);
    let critical = b_level(&list, &phu_thuoc);
    let tasks_obj = ban_do.get("tasks").and_then(Value::as_object).ok_or_else(|| "Invalid map".to_string())?;
    let dot_map: HashMap<String, usize> = tasks_obj.iter().map(|(k, v)| (k.clone(), v.get("dot").and_then(Value::as_u64).unwrap_or(0) as usize)).collect();
    let prereqs = build_prereqs(&tasks, &phu_thuoc, &dot_map);
    let dang_bay: Vec<String> = list.iter().filter(|t| t.da_giao()).map(|t| t.ma.clone()).collect();
    let mut locked = HashMap::new();
    for t in list.iter().filter(|t| t.da_giao()) {
        for f in &t.vung_file {
            locked.insert(f.clone(), t.ma.clone());
        }
    }
    let mut sorted: Vec<String> = tasks_obj.iter().filter(|(ma, rec)| rec.get("quyet_dinh").and_then(Value::as_str) == Some("giao") && tasks.get(*ma).is_some_and(|t| !t.xong() && !t.da_giao())).map(|(ma, _)| ma.clone()).collect();
    if sorted.is_empty() {
        return Ok(None);
    }
    sorted.sort_by(|a, b| critical.get(b).copied().unwrap_or(0).cmp(&critical.get(a).copied().unwrap_or(0)).then_with(|| a.cmp(b)));
    let task_syms: HashMap<String, Option<HashSet<String>>> = list.iter().map(|t| (t.ma.clone(), extract_task_mutated_symbols_from_lines(&t.text))).collect();
    let cfg = load_team_config(project, project);
    let cap = cfg.max_parallel_branches.max(1);
    let ctx = WaveCtx { project, tasks: &tasks, prereqs: &prereqs, task_syms: &task_syms, tcas_mode: &cfg.tcas_mode };
    let (ready, mut hoan) = collect_wave_candidates(&ctx, &sorted, tasks_obj, &locked, &dang_bay);
    let phat = pack_wave_slots(&ctx, &ready, cap.saturating_sub(dang_bay.len()));
    let (extra, mut cho_slot) = classify_unlaunched_candidates(&ctx, &ready, &phat, &locked, cap, dang_bay.len());
    hoan.extend(extra);
    cho_slot.sort();
    Ok(Some(WavePlanResult { locked, phat, hoan, cho_slot, cap, in_flight: dang_bay.len() }))
}

pub(super) fn print_wave_report(res: &WavePlanResult) {
    if !res.locked.is_empty() {
        let mut pairs: Vec<(&String, &String)> = res.locked.iter().collect();
        pairs.sort_by(|a, b| a.0.cmp(b.0));
        let formatted: Vec<String> = pairs.into_iter().map(|(f, m)| format!("{} ({})", f, m)).collect();
        println!("Locked areas: {}", formatted.join(", "));
    }
    println!("Ready: {} task(s)", res.phat.len());
    for (ma, vung) in &res.phat {
        println!("  {}  {}", ma, vung.join(" "));
    }
    for (ma, reason) in &res.hoan {
        println!("  HELD {} — {}", ma, reason);
    }
    if !res.cho_slot.is_empty() {
        println!(
            "  WAITING FOR A SLOT: {} task(s) (cap {} branches at once, {} in flight): {}",
            res.cho_slot.len(), res.cap, res.in_flight, res.cho_slot.join(", ")
        );
    }
    log_team(&format!("cum → launch {} · hold {} · waiting for a slot {}", res.phat.len(), res.hoan.len(), res.cho_slot.len()));
}

pub(super) fn cmd_wave(project: &Path) -> Result<i32, String> {
    match compute_wave_result(project)? {
        None => {
            log_team("cum → NO assignable task left");
            println!("DONE: no task left to hand to a sub-agent.");
        }
        Some(res) => print_wave_report(&res),
    }
    Ok(0)
}

