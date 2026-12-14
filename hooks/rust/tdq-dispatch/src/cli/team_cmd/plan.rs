//! Submodule of `cli::team_cmd`.

use super::*;

// ---------------------------------------------------------------------------
// Plan parsing & assignment projection
// ---------------------------------------------------------------------------

#[derive(Debug, Clone)]
pub(super) struct Task {
    pub(super) ma: String,
    pub(super) trang_thai: char,
    pub(super) phase: String,
    pub(super) text: Vec<String>,
    pub(super) sections: Vec<&'static str>,
    pub(super) vung_file: Vec<String>,
    pub(super) tham_chieu: Vec<String>,
    pub(super) sinh_ra: Vec<String>,
    pub(super) nhan_loai: String,
    pub(super) can_mcp: bool,
    pub(super) worktree_required: bool,
    pub(super) has_cham: bool,
    pub(super) tham_chieu_syms: HashMap<String, Vec<String>>,
}

impl Task {
    pub(super) fn new(ma: String, trang_thai: char, phase: String, head: String) -> Self {
        Self {
            ma,
            trang_thai,
            phase,
            text: vec![head],
            sections: vec!["header"],
            vung_file: Vec::new(),
            tham_chieu: Vec::new(),
            sinh_ra: Vec::new(),
            nhan_loai: String::new(),
            can_mcp: false,
            worktree_required: true,
            has_cham: false,
            tham_chieu_syms: HashMap::new(),
        }
    }

    pub(super) fn xong(&self) -> bool {
        self.trang_thai == 'x'
    }

    pub(super) fn da_giao(&self) -> bool {
        self.trang_thai == '>'
    }
}

pub(super) fn line_indent(line: &str) -> usize {
    let prefix_len = line.len() - line.trim_start_matches([' ', '\t']).len();
    line[..prefix_len]
        .chars()
        .map(|c| if c == '\t' { 4 } else { 1 })
        .sum()
}

pub(super) fn classify_section(body: &str) -> &'static str {
    let low = body.trim().replace("**", "").to_lowercase();
    if crate::cli::doc_lint_cmd::is_cham_label(&low) {
        "cham"
    } else if low.starts_with("tham chiếu:") || low.starts_with("tham chieu:") {
        "tham_chieu"
    } else if low.starts_with("sinh ra:") {
        "sinh_ra"
    } else if low.starts_with("vị trí neo:") || low.starts_with("neo & công cụ:") {
        "neo"
    } else if low.starts_with("contract-delta:") {
        "contract_delta"
    } else if low.starts_with("tiến độ:")
        || low.starts_with("tiến độ inline:")
        || low.starts_with("tiến độ hoàn tất:")
        || low.starts_with("progress:")
        || low.starts_with("progress inline:")
        || low.starts_with("status:")
    {
        "progress"
    } else {
        "other"
    }
}

pub(super) fn is_bare_prev_ok(ch: char) -> bool {
    !(matches!(ch, ':' | '/' | '@' | '_' | '.' | '-' | '`') || ch.is_alphanumeric())
}

pub(super) fn is_bare_next_ok(ch: char) -> bool {
    !(matches!(ch, '_' | '.' | '/' | '-' | '`') || ch.is_alphanumeric())
}

pub(super) fn extract_paths(text: &str, allow_bare: bool) -> Vec<String> {
    let mut cands = Vec::new();
    if allow_bare {
        collect_bare_and_backtick_paths(text, &mut cands);
    } else {
        for cap in backtick_re().captures_iter(text) {
            let inner = &cap[1];
            if let Some(m) = path_re().find(inner) {
                if m.start() == 0 && m.end() == inner.len() {
                    cands.push(inner.to_string());
                }
            }
        }
    }
    let mut out = Vec::new();
    for p in cands {
        if (p.contains('/') || ROOT_FILES.contains(&p.as_str())) && !out.contains(&p) {
            out.push(p);
        }
    }
    out
}

pub(super) fn collect_bare_and_backtick_paths(text: &str, cands: &mut Vec<String>) {
    let bytes = text.as_bytes();
    let mut i = 0usize;
    while i < bytes.len() {
        if bytes[i] == b'`' {
            if let Some(end) = text[i + 1..].find('`') {
                let inner = &text[i + 1..i + 1 + end];
                if let Some(m) = path_re().find(inner) {
                    if m.start() == 0 && m.end() == inner.len() {
                        cands.push(inner.to_string());
                    }
                }
                i += end + 2;
                continue;
            }
        }
        if let Some(m) = path_re().find_at(text, i) {
            if m.start() == i
                && text[..m.start()].chars().next_back().is_none_or(is_bare_prev_ok)
                && text[m.end()..].chars().next().is_none_or(is_bare_next_ok)
            {
                cands.push(m.as_str().to_string());
                i = m.end();
                continue;
            }
        }
        i += text[i..].chars().next().map_or(1, char::len_utf8);
    }
}

pub(super) fn record_section_items(task: &mut Task, sec: &str, line_text: &str) {
    match sec {
        "cham" => push_unique(&mut task.vung_file, extract_paths(line_text, true)),
        "sinh_ra" => push_unique(&mut task.sinh_ra, extract_paths(line_text, true)),
        "tham_chieu" => {
            push_unique(&mut task.tham_chieu, extract_paths(line_text, true));
            for cap in ref_with_syms_re().captures_iter(line_text) {
                let duong = cap[1].to_string();
                if duong.contains('/') || ROOT_FILES.contains(&duong.as_str()) {
                    let bucket = task.tham_chieu_syms.entry(duong).or_default();
                    for raw in cap[2].split(',') {
                        let sym = raw.trim().trim_matches('`').trim_end_matches("()").to_string();
                        if !sym.is_empty() && !bucket.contains(&sym) {
                            bucket.push(sym);
                        }
                    }
                }
            }
        }
        _ => {}
    }
}

pub(super) fn push_unique(target: &mut Vec<String>, items: Vec<String>) {
    for p in items {
        if !target.contains(&p) {
            target.push(p);
        }
    }
}

pub(super) fn update_fence(fence: Option<&'static str>, line: &str) -> (Option<&'static str>, bool) {
    let Some(cap) = fence_re().captures(line) else {
        return (fence, false);
    };
    let marker = if &cap[1] == "```" { "```" } else { "~~~" };
    match fence {
        None => (Some(marker), true),
        Some(prev) if prev == marker => (None, true),
        Some(_) => (fence, true),
    }
}

pub(super) fn feed_task_line(
    task: &mut Task,
    line: &str,
    sec: &mut Option<&'static str>,
    sec_indent: &mut Option<usize>,
    task_indent: usize,
) -> bool {
    let stripped = line.trim();
    if stripped.is_empty() {
        return true;
    }
    let indent = line_indent(line);
    if indent <= task_indent {
        return false;
    }
    if let Some(body) = stripped.strip_prefix("- ") {
        if sec_indent.is_none_or(|si| indent <= si) {
            *sec_indent = Some(indent);
            let cls = classify_section(body);
            *sec = Some(cls);
            if cls == "cham" {
                task.has_cham = true;
            }
        }
        let s = sec.unwrap_or("other");
        task.text.push(body.to_string());
        task.sections.push(s);
        record_section_items(task, s, body);
    } else {
        let cur_sec = if sec_indent.is_some_and(|si| indent >= si) {
            sec.unwrap_or("header")
        } else {
            "header"
        };
        if let Some(last) = task.text.last_mut() {
            let trimmed = last.trim_end();
            *last = if trimmed.is_empty() {
                stripped.to_string()
            } else {
                format!("{} {}", trimmed, stripped)
            };
        }
        if matches!(cur_sec, "cham" | "tham_chieu" | "sinh_ra") {
            record_section_items(task, cur_sec, stripped);
        }
    }
    true
}

pub(super) fn is_artifact_only_paths(paths: &[String]) -> bool {
    if paths.is_empty() {
        return false;
    }
    paths.iter().all(|raw| {
        let norm = raw.replace('\\', "/").trim().to_string();
        if norm.is_empty() || norm.starts_with('/') || norm.contains('\0') || norm.contains(':') {
            return false;
        }
        if norm.split('/').any(|s| s == "..") {
            return false;
        }
        let art_ok = norm.starts_with("docs/tdq/artifacts/") && norm.len() > "docs/tdq/artifacts/".len();
        let res_ok = norm.starts_with("docs/tdq/research/") && norm.len() > "docs/tdq/research/".len();
        art_ok || res_ok
    })
}

pub(super) fn detect_nhan_loai(task: &Task) -> String {
    let mut sources = Vec::new();
    if let Some(head) = task.text.first() {
        sources.push(head.to_lowercase());
    }
    for dong in task.text.iter().skip(1) {
        let low = dong.trim().to_lowercase();
        if ["loại:", "nhãn:", "nhan:", "nhan_loai:", "type:", "label:"]
            .iter()
            .any(|p| low.starts_with(p))
        {
            sources.push(low);
        }
    }
    let joined = sources.join(" ");
    if joined.contains("dong-bo-chu-ky") {
        "dong-bo-chu-ky".to_string()
    } else if joined.contains("uniform mechanical sweep") || sweep_label_re().is_match(&joined) {
        "sweep".to_string()
    } else {
        String::new()
    }
}

pub(super) fn finalize_tasks(tasks: &mut [Task]) {
    for t in tasks {
        if !t.has_cham && !t.text.is_empty() {
            let head_paths = extract_paths(&t.text[0], false);
            push_unique(&mut t.vung_file, head_paths);
        }
        let mut explicit_no_wt = false;
        for dong in &t.text {
            if dong.starts_with("Dùng:") && dong.trim_end().ends_with("(mcp)") {
                t.can_mcp = true;
            }
            let low = dong.trim().to_lowercase();
            if (low.starts_with("worktree:") && low.contains("no_worktree"))
                || low.contains("`no_worktree`")
            {
                explicit_no_wt = true;
            }
        }
        t.nhan_loai = detect_nhan_loai(t);
        let mut all_targets = t.vung_file.clone();
        all_targets.extend(t.sinh_ra.iter().cloned());
        if explicit_no_wt || (!all_targets.is_empty() && is_artifact_only_paths(&all_targets)) {
            t.worktree_required = false;
        }
    }
}

pub(super) fn is_ignored_qc_round_task(in_qc_round: bool, tid: &str, existing: &[Task]) -> bool {
    in_qc_round
        && (!tid.to_ascii_lowercase().starts_with("qc")
            || existing.iter().any(|t| t.ma.eq_ignore_ascii_case(tid)))
}

pub(super) fn doc_plan(plan_path: &Path) -> Result<Vec<Task>, String> {
    let raw = fs::read_to_string(plan_path).map_err(|e| e.to_string())?;
    let mut tasks = Vec::new();
    let (mut phase, mut cur_idx) = ("P0".to_string(), None::<usize>);
    let (mut sec, mut sec_indent, mut task_indent, mut fence) = (None, None, 0usize, None);
    let (mut in_qc_round, mut skip_qc_task) = (false, false);
    for line in raw.lines() {
        let (nf, toggled) = update_fence(fence, line);
        fence = nf;
        if toggled || fence.is_some() {
            continue;
        }
        if line.trim_start().starts_with("## ") {
            in_qc_round = crate::storage::is_qc_round_heading(line.trim_start());
            skip_qc_task = false;
        }
        if let Some(mp) = phase_re().captures(line) {
            phase = mp[1].to_string();
            cur_idx = None;
            continue;
        }
        if let Some(mt) = task_re().captures(line) {
            task_indent = line_indent(line);
            (sec, sec_indent) = (None, None);
            if is_ignored_qc_round_task(in_qc_round, &mt[3], &tasks) {
                cur_idx = None;
                skip_qc_task = true;
                continue;
            }
            skip_qc_task = false;
            let mark = mt[2].chars().next().unwrap_or(' ');
            tasks.push(Task::new(mt[3].to_string(), mark, phase.clone(), mt[4].to_string()));
            cur_idx = Some(tasks.len() - 1);
            continue;
        }
        if skip_qc_task {
            continue;
        }
        if let Some(idx) = cur_idx {
            if !feed_task_line(&mut tasks[idx], line, &mut sec, &mut sec_indent, task_indent) {
                cur_idx = None;
            }
        }
    }
    finalize_tasks(&mut tasks);
    Ok(tasks)
}

pub(super) fn doc_phu_thuoc(tasks: &[Task]) -> HashMap<String, HashSet<String>> {
    let co_that: HashSet<&str> = tasks.iter().map(|t| t.ma.as_str()).collect();
    let mut out = HashMap::new();
    for t in tasks {
        let mut can = HashSet::new();
        for dong in &t.text {
            if !dong.trim().starts_with("Cần:") {
                continue;
            }
            if let Some((_, phan)) = dong.split_once(':') {
                for m in task_ref_re().find_iter(phan) {
                    let r = m.as_str();
                    if r != t.ma && co_that.contains(r) {
                        can.insert(r.to_string());
                    }
                }
            }
        }
        out.insert(t.ma.clone(), can);
    }
    out
}

pub(super) fn phut_uoc_luong(task: &Task) -> u64 {
    for dong in &task.text {
        if let Some(cap) = estimate_re().captures(dong) {
            if let Ok(v) = cap[1].parse::<u64>() {
                return v;
            }
        }
    }
    1
}

pub(super) fn lay_lenh_test(task: &Task) -> Option<String> {
    for dong in &task.text {
        if let Some(m) = test_re().captures(dong) {
            if let Some(cmd) = backtick_re().captures(&m[1]) {
                return Some(cmd[1].trim().to_string());
            }
        }
    }
    None
}

pub(super) fn chieu_phan_cong(tasks: &[Task]) -> (Vec<BTreeMap<String, Value>>, &'static str) {
    let phu_thuoc = doc_phu_thuoc(tasks);
    let mode = if phu_thuoc.values().any(|s| !s.is_empty()) {
        "explicit"
    } else {
        "legacy-conservative"
    };
    let mut chieu = Vec::with_capacity(tasks.len());
    for t in tasks {
        let mut cac_dong = Vec::new();
        for (idx, dong) in t.text.iter().enumerate().skip(1) {
            let d_strip = dong.trim();
            let sec = t.sections.get(idx).copied().unwrap_or("");
            if matches!(sec, "progress" | "neo" | "tham_chieu" | "contract_delta") {
                continue;
            }
            let low = d_strip.to_lowercase();
            if IGNORED_PROJ_PREFIXES.iter().any(|p| low.starts_with(p)) {
                continue;
            }
            cac_dong.push(Value::String(d_strip.to_string()));
        }
        let mut vung = t.vung_file.clone();
        vung.sort();
        let mut deps: Vec<String> = phu_thuoc.get(&t.ma).into_iter().flatten().cloned().collect();
        deps.sort();
        let mut item = BTreeMap::new();
        item.insert("can_mcp".to_string(), json!(t.can_mcp));
        item.insert("deps".to_string(), json!(deps));
        item.insert("dong_hop_dong".to_string(), Value::Array(cac_dong));
        item.insert("ma".to_string(), json!(t.ma));
        item.insert("mo_ta".to_string(), json!(t.text.first().map(|s| s.trim()).unwrap_or("")));
        item.insert("phase".to_string(), json!(t.phase));
        item.insert("test".to_string(), match lay_lenh_test(t) {
            Some(c) => Value::String(c),
            None => Value::Null,
        });
        if mode == "legacy-conservative" {
            item.insert("trang_thai".to_string(), json!(t.trang_thai.to_string()));
        }
        item.insert("uoc_luong".to_string(), json!(phut_uoc_luong(t)));
        item.insert("vung_file".to_string(), json!(vung));
        chieu.push(item);
    }
    (chieu, mode)
}

pub(super) fn tinh_sha_projection(tasks: &[Task]) -> (String, &'static str) {
    let (chieu, mode) = chieu_phan_cong(tasks);
    let chuan = serde_json::to_string(&chieu).unwrap_or_default();
    let sha = format!("{:x}", Sha256::digest(chuan.as_bytes()));
    (sha, mode)
}

pub(super) fn sha_file(path: &Path) -> Result<String, String> {
    let bytes = fs::read(path).map_err(|e| e.to_string())?;
    Ok(format!("{:x}", Sha256::digest(&bytes)))
}

pub(super) fn kiem_tra_stale(plan_path: &Path, ban_do: &Value) -> (bool, String) {
    let Some(obj) = ban_do.as_object() else {
        return (true, "Assignment map is not a valid object".to_string());
    };
    let proj_ver = obj.get("projection_version");
    if let Some(v) = proj_ver.filter(|v| !v.is_null()) {
        if v.as_str() != Some("v1") {
            let vs = v.as_str().map(str::to_string).unwrap_or_else(|| v.to_string());
            return (true, format!("Unknown projection version '{}'", vs));
        }
    }
    if !plan_path.is_file() {
        return (true, format!("Plan file not found: {}", plan_path.display()));
    }
    let Ok(current_tasks) = doc_plan(plan_path) else {
        return (true, "The plan holds no readable task".to_string());
    };
    if current_tasks.is_empty() {
        return (true, "The plan holds no readable task".to_string());
    }
    if proj_ver.and_then(Value::as_str) == Some("v1") {
        let stored_mode = obj.get("projection_mode").and_then(Value::as_str).unwrap_or("legacy-conservative");
        if stored_mode == "explicit" {
            let (cur_sha, cur_mode) = tinh_sha_projection(&current_tasks);
            if cur_mode != "explicit" {
                return (true, "Plan dependencies were removed (mode changed to legacy-conservative)".to_string());
            }
            if obj.get("plan_assignment_sha").and_then(Value::as_str) != Some(cur_sha.as_str()) {
                return (true, "Plan structure or task assignment dependencies changed".to_string());
            }
            return (false, String::new());
        }
        let cur_file_sha = sha_file(plan_path).unwrap_or_default();
        if obj.get("plan_sha").and_then(Value::as_str) != Some(cur_file_sha.as_str()) {
            return (true, "Plan file content changed (legacy-conservative whole-file SHA)".to_string());
        }
        return (false, String::new());
    }
    let cur_file_sha = sha_file(plan_path).unwrap_or_default();
    if obj.get("plan_sha").and_then(Value::as_str) != Some(cur_file_sha.as_str()) {
        return (true, "The plan changed after assignment (legacy map without projection version)".to_string());
    }
    (false, String::new())
}

