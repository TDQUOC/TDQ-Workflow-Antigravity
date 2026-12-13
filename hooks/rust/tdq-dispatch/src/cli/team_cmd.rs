//! Rust CLI implementation for `tdq team` (`tdq_team.py`).

use crate::cli::config_cmd::load_team_config;
use crate::cli::worktree_registry::{
    self, check_writable, close_row, now_iso_naive, open_row, open_rows, write_md, BlockingItem,
    TRAN_TONG_MB, TRAN_TUOI_NGAY,
};
use crate::cli::resolve_cli_cwd;
use crate::lock::{acquire_sidecar_lock, atomic_write_file};
use crate::storage::parse_iso_utc_epoch;
use regex::Regex;
use serde_json::{json, Map, Value};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, HashMap, HashSet};
use std::env;
use std::fs::{self, OpenOptions};
use std::io::{self, Read, Write};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::OnceLock;
use std::thread;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

#[cfg(windows)]
use std::os::windows::process::CommandExt;

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x08000000;

const CHECK_CACHE_TTL_SEC: u64 = 3600;
const TEAM_LOCK_TIMEOUT: Duration = Duration::from_secs(5);
const MAX_PACKET_INLINE_FILES: usize = 2;
const MAX_PACKET_SPAN_LINES: usize = 120;
const PACKET_BOUNDARY_LINES: usize = 3;
const HANDOFF_MAX_NOTES: usize = 1500;
const FORBIDDEN_PREFIXES: &[&str] = &["claude", "antigravity", "gemini", "codex"];
const ROOT_FILES: &[&str] = &[
    "CLAUDE.md",
    "AGENTS.md",
    "Cargo.toml",
    "pyproject.toml",
    "package.json",
    "pyrightconfig.json",
    "tdq-config.json",
];
const RAC_SINH_LAI: &[&str] = &[
    "__pycache__",
    ".pytest_cache",
    ".DS_Store",
    ".venv",
    "node_modules",
    ".mypy_cache",
    ".ruff_cache",
];
const IGNORED_PROJ_PREFIXES: &[&str] = &[
    "tiến độ:",
    "tiến độ inline:",
    "tiến độ hoàn tất:",
    "progress:",
    "progress inline:",
    "status:",
    "vị trí neo:",
    "neo & công cụ:",
    "tham chiếu:",
    "contract-delta:",
];
const MINI_SPEC_OTHER_KEYS: &[&str] = &[
    "chạm:",
    "chạm / sinh ra:",
    "chạm/sinh ra:",
    "cham:",
    "cham / sinh ra:",
    "cham/sinh ra:",
    "cần:",
    "dùng:",
    "tham chiếu:",
    "giao tiếp:",
    "neo & công cụ:",
    "trước → sau:",
    "sinh ra:",
    "tiến độ inline:",
];

// ---------------------------------------------------------------------------
// Regex & logging helpers
// ---------------------------------------------------------------------------

fn re_slot(slot: &'static OnceLock<Regex>, pat: &str) -> &'static Regex {
    slot.get_or_init(|| Regex::new(pat).expect("valid static regex"))
}

fn task_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"^(\s*)-\s*\[( |~|x|>)\]\s*\*\*([A-Za-z][A-Za-z0-9.]*)\*\*\s*(.*)$")
}
fn phase_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"^##\s*(P\d+)\b")
}
fn fence_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"^\s*(```|~~~)")
}
fn backtick_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"`([^`]+)`")
}
fn path_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+)")
}
fn ref_with_syms_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"`([A-Za-z0-9_./-]+\.[A-Za-z0-9]+)`\s*\(([^)]+)\)")
}
fn task_ref_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"\b(?:T\d+[A-Za-z]*\.\d+[a-z]?|T\d+[A-Za-z]*|QC\d+(?:\.\d+)?)\b")
}
fn estimate_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"\be(\d+)m\b")
}
fn test_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"(?s)Test\s*:\s*(.*)$")
}
fn sweep_label_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"(?:[\(\[]\s*sweep\s*[\)\]]|(?:loại|type|nhãn|nhan_loai)\s*:\s*[^.\n]*\bsweep\b)")
}
fn line_hint_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"(?:\bL|:)(\d+)(?:-L?(\d+))?\b")
}
fn backtick_ident_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"`([A-Za-z_][A-Za-z0-9_.]*(?:\(\))?)`")
}
fn conflict_hdr_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"(?m)^(?:changed in both|added in both)$")
}
fn conflict_path_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"(?m)^\s+(?:base|our|their)\s+\d+\s+[0-9a-f]+\s+(.+)$")
}
fn conflict_fallback_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"(?m)^CONFLICT \(.+?\): (.+)$")
}
fn non_py_decl_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(
        &RE,
        concat!(
            r"^\s*(?:",
            r"(?:export\s+(?:default\s+)?)?(?:async\s+)?(?:function\*?|class|interface|type|const)\s+([A-Za-z_][A-Za-z0-9_-]*)",
            r"|(?:pub(?:\([^)]*\))?\s+)?(?:async\s+|unsafe\s+)?(?:fn|struct|enum|trait|mod|impl(?:\s*<[^>]*>)?)\s+([A-Za-z_][A-Za-z0-9_]*)",
            r")"
        ),
    )
}

fn log_team(msg: &str) {
    if env::var("TDQ_LOG").as_deref() != Ok("0") {
        eprintln!("[{}] {}", worktree_registry::now_iso_naive(), msg);
    }
}

fn canonical_subcmd(raw: &str) -> Option<&'static str> {
    match raw {
        "phan-cong" | "assign" => Some("assign"),
        "kiem-ke" | "audit" => Some("audit"),
        "cum" | "wave" => Some("wave"),
        "mo" | "open" => Some("open"),
        "kiem" | "check" => Some("check"),
        "hop" | "merge" => Some("merge"),
        "soat" | "sweep" => Some("sweep"),
        "don" | "clean" => Some("clean"),
        "resolve" => Some("resolve"),
        "packet" => Some("packet"),
        "validate-handoff" => Some("validate-handoff"),
        "blackboard" => Some("blackboard"),
        "evidence" => Some("evidence"),
        _ => None,
    }
}

fn is_forbidden_name(raw: &str) -> bool {
    let trimmed = raw.trim();
    let stripped = trimmed
        .strip_prefix("refs/heads/")
        .or_else(|| trimmed.strip_prefix("REFS/HEADS/"))
        .unwrap_or(trimmed);
    let low = stripped.to_ascii_lowercase();
    FORBIDDEN_PREFIXES.iter().any(|p| low.starts_with(p))
}

fn reject_forbidden_name(raw: &str) -> Result<(), String> {
    if is_forbidden_name(raw) {
        return Err(format!(
            "Forbidden branch/worktree prefix '{}': names starting with claude, antigravity, gemini, or codex are banned.",
            raw
        ));
    }
    Ok(())
}

// ---------------------------------------------------------------------------
// Plan parsing & assignment projection
// ---------------------------------------------------------------------------

#[derive(Debug, Clone)]
struct Task {
    ma: String,
    trang_thai: char,
    phase: String,
    text: Vec<String>,
    sections: Vec<&'static str>,
    vung_file: Vec<String>,
    tham_chieu: Vec<String>,
    sinh_ra: Vec<String>,
    nhan_loai: String,
    can_mcp: bool,
    worktree_required: bool,
    has_cham: bool,
    tham_chieu_syms: HashMap<String, Vec<String>>,
}

impl Task {
    fn new(ma: String, trang_thai: char, phase: String, head: String) -> Self {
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

    fn xong(&self) -> bool {
        self.trang_thai == 'x'
    }

    fn da_giao(&self) -> bool {
        self.trang_thai == '>'
    }
}

fn line_indent(line: &str) -> usize {
    let prefix_len = line.len() - line.trim_start_matches([' ', '\t']).len();
    line[..prefix_len]
        .chars()
        .map(|c| if c == '\t' { 4 } else { 1 })
        .sum()
}

fn classify_section(body: &str) -> &'static str {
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

fn is_bare_prev_ok(ch: char) -> bool {
    !(matches!(ch, ':' | '/' | '@' | '_' | '.' | '-' | '`') || ch.is_alphanumeric())
}

fn is_bare_next_ok(ch: char) -> bool {
    !(matches!(ch, '_' | '.' | '/' | '-' | '`') || ch.is_alphanumeric())
}

fn extract_paths(text: &str, allow_bare: bool) -> Vec<String> {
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

fn collect_bare_and_backtick_paths(text: &str, cands: &mut Vec<String>) {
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

fn record_section_items(task: &mut Task, sec: &str, line_text: &str) {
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

fn push_unique(target: &mut Vec<String>, items: Vec<String>) {
    for p in items {
        if !target.contains(&p) {
            target.push(p);
        }
    }
}

fn update_fence(fence: Option<&'static str>, line: &str) -> (Option<&'static str>, bool) {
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

fn feed_task_line(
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

fn is_artifact_only_paths(paths: &[String]) -> bool {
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

fn detect_nhan_loai(task: &Task) -> String {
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

fn finalize_tasks(tasks: &mut [Task]) {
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

fn is_ignored_qc_round_task(in_qc_round: bool, tid: &str, existing: &[Task]) -> bool {
    in_qc_round
        && (!tid.to_ascii_lowercase().starts_with("qc")
            || existing.iter().any(|t| t.ma.eq_ignore_ascii_case(tid)))
}

fn doc_plan(plan_path: &Path) -> Result<Vec<Task>, String> {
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

fn doc_phu_thuoc(tasks: &[Task]) -> HashMap<String, HashSet<String>> {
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

fn phut_uoc_luong(task: &Task) -> u64 {
    for dong in &task.text {
        if let Some(cap) = estimate_re().captures(dong) {
            if let Ok(v) = cap[1].parse::<u64>() {
                return v;
            }
        }
    }
    1
}

fn lay_lenh_test(task: &Task) -> Option<String> {
    for dong in &task.text {
        if let Some(m) = test_re().captures(dong) {
            if let Some(cmd) = backtick_re().captures(&m[1]) {
                return Some(cmd[1].trim().to_string());
            }
        }
    }
    None
}

fn chieu_phan_cong(tasks: &[Task]) -> (Vec<BTreeMap<String, Value>>, &'static str) {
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

fn tinh_sha_projection(tasks: &[Task]) -> (String, &'static str) {
    let (chieu, mode) = chieu_phan_cong(tasks);
    let chuan = serde_json::to_string(&chieu).unwrap_or_default();
    let sha = format!("{:x}", Sha256::digest(chuan.as_bytes()));
    (sha, mode)
}

fn sha_file(path: &Path) -> Result<String, String> {
    let bytes = fs::read(path).map_err(|e| e.to_string())?;
    Ok(format!("{:x}", Sha256::digest(&bytes)))
}

fn kiem_tra_stale(plan_path: &Path, ban_do: &Value) -> (bool, String) {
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

// ---------------------------------------------------------------------------
// Scheduling, TCAS collision, & wave assignment
// ---------------------------------------------------------------------------

fn ly_do_giu_desc(code: &str) -> Option<&'static str> {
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

fn quyet_dinh_task_with(task: &Task, tasks: &[Task], any_deps: bool, allow_doc_only: bool) -> (&'static str, &'static str) {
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

#[allow(dead_code)]
fn quyet_dinh_task(task: &Task, tasks: &[Task], any_deps: bool) -> (&'static str, &'static str) {
    quyet_dinh_task_with(task, tasks, any_deps, true)
}

fn collect_contract_idents(text: &str, out: &mut HashSet<String>) {
    static CALL_RE: OnceLock<Regex> = OnceLock::new();
    let call_re = re_slot(&CALL_RE, r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(");
    for m in call_re.captures_iter(text) {
        if let Some(sym) = m.get(1) {
            out.insert(sym.as_str().to_string());
        }
    }
    for cap in backtick_re().captures_iter(text) {
        let tok = cap[1].trim();
        let before_paren = tok.split('(').next().unwrap_or(tok).trim();
        let head = before_paren.split_whitespace().last().unwrap_or("");
        if !head.is_empty()
            && !head.contains('/')
            && !head.contains('\\')
            && head.chars().all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '.')
        {
            if let Some(leaf) = head.rsplit('.').next().filter(|s| !s.is_empty()) {
                out.insert(leaf.to_string());
            }
        }
    }
}

pub(crate) fn extract_task_mutated_symbols_from_lines(lines: &[String]) -> Option<HashSet<String>> {
    let mut has_decl = false;
    let mut out = HashSet::new();
    for line in lines.iter().skip(1) {
        let trim = line.trim().trim_start_matches('-').trim();
        let low = trim.to_ascii_lowercase();
        if low.starts_with("contract-delta:") {
            has_decl = true;
            let body = trim.split_once(':').map(|x| x.1.trim()).unwrap_or("");
            if !matches!(body.to_ascii_lowercase().as_str(), "" | "none" | "n/a" | "na" | "-" | "empty" | "không") {
                collect_contract_idents(body, &mut out);
            }
        } else if (low.starts_with("giao tiếp:") || low.starts_with("giao tiep:")) && low.contains("produces:") {
            if let Some(p_idx) = low.find("produces:") {
                let prod_slice = trim[p_idx + "produces:".len()..].split('|').next().unwrap_or("");
                has_decl = true;
                collect_contract_idents(prod_slice, &mut out);
            }
        }
    }
    if has_decl { Some(out) } else { None }
}

pub(crate) fn extract_py_imported_symbols_for_modules(file_path: &Path, mod_names: &HashSet<String>) -> HashSet<String> {
    let mut syms = HashSet::new();
    if mod_names.is_empty() || !file_path.is_file() || file_path.extension().and_then(|e| e.to_str()) != Some("py") {
        return syms;
    }
    let Ok(raw) = fs::read_to_string(file_path) else {
        return syms;
    };
    let mut aliases: Vec<String> = Vec::new();
    for line in raw.lines() {
        let code = line.split('#').next().unwrap_or("").trim();
        if let Some(rest) = code.strip_prefix("from ") {
            if let Some((mod_part, imp_part)) = rest.split_once(" import ") {
                let mod_name = mod_part.trim();
                let top = mod_name.split('.').next().unwrap_or("");
                if mod_names.contains(mod_name) || mod_names.contains(top) {
                    for item in imp_part.trim_matches(&['(', ')'][..]).split(',') {
                        let clean = item.split(" as ").next().unwrap_or("").trim();
                        if !clean.is_empty() {
                            syms.insert(clean.to_string());
                        }
                    }
                }
            }
        } else if let Some(rest) = code.strip_prefix("import ") {
            for item in rest.split(',') {
                let mut parts = item.trim().split(" as ");
                let mod_name = parts.next().unwrap_or("").trim();
                let alias = parts.next().map(str::trim).filter(|s| !s.is_empty()).unwrap_or(mod_name);
                let top = mod_name.split('.').next().unwrap_or("");
                if !mod_name.is_empty() && (mod_names.contains(mod_name) || mod_names.contains(top)) {
                    aliases.push(alias.to_string());
                }
            }
        }
    }
    for alias in aliases {
        let pat = format!(r"\b{}\.([A-Za-z_][A-Za-z0-9_]*)\b", regex::escape(&alias));
        if let Ok(re) = Regex::new(&pat) {
            for cap in re.captures_iter(&raw) {
                if let Some(attr) = cap.get(1) {
                    syms.insert(attr.as_str().to_string());
                }
            }
        }
    }
    syms
}

fn fmt_py_sorted_list<'a>(items: impl Iterator<Item = &'a str>) -> String {
    let mut sorted: Vec<&str> = items.collect();
    sorted.sort_unstable();
    sorted.dedup();
    let quoted: Vec<String> = sorted.into_iter().map(|s| format!("'{}'", s)).collect();
    format!("[{}]", quoted.join(", "))
}

fn check_symbol_import_hit(
    importer_files: &[String],
    peer_mod_names: &HashSet<String>,
    peer_syms: Option<&HashSet<String>>,
    project_root: &Path,
) -> Option<String> {
    if peer_mod_names.is_empty() {
        return None;
    }
    for f in importer_files {
        let imp = extract_py_imported_symbols_for_modules(&project_root.join(f), peer_mod_names);
        if imp.is_empty() {
            continue;
        }
        if imp.contains("*") {
            return Some(format!("TCAS symbol collision: {} wildcard-imports peer module", f));
        }
        match peer_syms {
            None => {
                let list = fmt_py_sorted_list(imp.iter().map(String::as_str));
                return Some(format!("TCAS AST collision: {} imports {}", f, list));
            }
            Some(syms) => {
                let overlap: Vec<&str> = imp.intersection(syms).map(String::as_str).collect();
                if !overlap.is_empty() {
                    let list = fmt_py_sorted_list(overlap.into_iter());
                    return Some(format!("TCAS symbol collision: {} imports mutated symbol {}", f, list));
                }
            }
        }
    }
    None
}

pub(crate) fn symbol_tcas_collision(
    a_files: &[String],
    b_files: &[String],
    syms_a: Option<&HashSet<String>>,
    syms_b: Option<&HashSet<String>>,
    project_root: &Path,
    tcas_mode: &str,
) -> Option<String> {
    if tcas_mode.eq_ignore_ascii_case("import") {
        return detect_tcas_collision(a_files, b_files, project_root);
    }
    let a_set: HashSet<&str> = a_files.iter().map(String::as_str).collect();
    let direct: Vec<&str> = b_files.iter().map(String::as_str).filter(|f| a_set.contains(f)).collect();
    if !direct.is_empty() {
        return Some(format!("Direct file collision: {:?}", direct));
    }
    let mod_a: HashSet<String> = a_files.iter().flat_map(|f| file_to_module_names(f)).collect();
    let mod_b: HashSet<String> = b_files.iter().flat_map(|f| file_to_module_names(f)).collect();
    if let Some(hit) = check_symbol_import_hit(b_files, &mod_a, syms_a, project_root) {
        return Some(hit);
    }
    check_symbol_import_hit(a_files, &mod_b, syms_b, project_root)
}

fn detect_tcas_collision_tasks(a: &Task, b: &Task, project_root: &Path, tcas_mode: &str) -> Option<String> {
    let syms_a = extract_task_mutated_symbols_from_lines(&a.text);
    let syms_b = extract_task_mutated_symbols_from_lines(&b.text);
    symbol_tcas_collision(&a.vung_file, &b.vung_file, syms_a.as_ref(), syms_b.as_ref(), project_root, tcas_mode)
}

fn file_to_module_names(rel_path: &str) -> HashSet<String> {
    let p = rel_path.replace('\\', "/");
    let Some(no_ext) = p.strip_suffix(".py") else {
        return HashSet::new();
    };
    let parts: Vec<&str> = no_ext.split('/').collect();
    let mut names = HashSet::new();
    if let Some(last) = parts.last() {
        names.insert((*last).to_string());
    }
    for i in 0..parts.len() {
        names.insert(parts[i..].join("."));
    }
    names
}

fn extract_py_imports(file_path: &Path) -> HashSet<String> {
    if !file_path.is_file() || file_path.extension().and_then(|e| e.to_str()) != Some("py") {
        return HashSet::new();
    }
    let Ok(raw) = fs::read_to_string(file_path) else {
        return HashSet::new();
    };
    let mut imports = HashSet::new();
    for line in raw.lines() {
        let code = line.split('#').next().unwrap_or("").trim();
        if let Some(rest) = code.strip_prefix("import ") {
            for item in rest.split(',') {
                let mod_name = item.split_whitespace().next().unwrap_or("");
                if let Some(top) = mod_name.split('.').next().filter(|s| !s.is_empty()) {
                    imports.insert(top.to_string());
                    imports.insert(mod_name.to_string());
                }
            }
        } else if let Some(rest) = code.strip_prefix("from ") {
            if let Some(mod_name) = rest.split_whitespace().next().filter(|s| !s.is_empty() && !s.starts_with('.')) {
                if let Some(top) = mod_name.split('.').next() {
                    imports.insert(top.to_string());
                    imports.insert(mod_name.to_string());
                }
            }
        }
    }
    imports
}

fn detect_tcas_collision(a_files: &[String], b_files: &[String], project_root: &Path) -> Option<String> {
    let a_set: HashSet<&str> = a_files.iter().map(String::as_str).collect();
    let direct: Vec<&str> = b_files.iter().map(String::as_str).filter(|f| a_set.contains(f)).collect();
    if !direct.is_empty() {
        return Some(format!("Direct file collision: {:?}", direct));
    }
    let mod_a: HashSet<String> = a_files.iter().flat_map(|f| file_to_module_names(f)).collect();
    let mod_b: HashSet<String> = b_files.iter().flat_map(|f| file_to_module_names(f)).collect();
    for fb in b_files {
        let imp = extract_py_imports(&project_root.join(fb));
        if imp.intersection(&mod_a).next().is_some() {
            return Some(format!("TCAS AST collision: {}", fb));
        }
    }
    for fa in a_files {
        let imp = extract_py_imports(&project_root.join(fa));
        if imp.intersection(&mod_b).next().is_some() {
            return Some(format!("TCAS AST collision: {}", fa));
        }
    }
    None
}

fn dot_som_nhat<'a>(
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

fn phase_sort_key(name: &str) -> (u64, &str) {
    let digits: String = name.chars().filter(char::is_ascii_digit).collect();
    let num = digits.parse::<u64>().unwrap_or(0);
    (num, name)
}

fn chia_dot(tasks: &[Task], project_root: &Path, tcas_mode: &str) -> HashMap<String, usize> {
    let phu_thuoc = doc_phu_thuoc(tasks);
    let declared = phu_thuoc.values().filter(|s| !s.is_empty()).count();
    if declared == 0 {
        log_team("chia-dot → no task declares a dependency line, falling back to phase-name order");
        return chia_dot_theo_phase(tasks, project_root, tcas_mode);
    }
    log_team(&format!("chia-dot → {}/{} task(s) declare dependencies, ordering by graph", declared, tasks.len()));
    chia_dot_theo_phu_thuoc(tasks, &phu_thuoc, project_root, tcas_mode)
}

fn chia_dot_theo_phase(tasks: &[Task], project_root: &Path, tcas_mode: &str) -> HashMap<String, usize> {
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

fn chia_dot_theo_phu_thuoc(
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

fn b_level(tasks: &[Task], phu_thuoc: &HashMap<String, HashSet<String>>) -> HashMap<String, u64> {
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

fn b_level_rec<'a>(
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

fn read_state_fail_open(project: &Path) -> Value {
    let path = project.join("docs").join("tdq").join("state.json");
    fs::read_to_string(path)
        .ok()
        .and_then(|s| serde_json::from_str::<Value>(&s).ok())
        .filter(Value::is_object)
        .unwrap_or_else(|| json!({}))
}

fn duong_ban_do(project: &Path, slug: &str) -> PathBuf {
    project.join("docs").join("tdq").join("team").join(format!("{}.json", slug))
}

fn load_context(project: &Path, need_map: bool) -> Result<(String, PathBuf, Option<Value>), String> {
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

fn load_context_map(project: &Path) -> Result<(String, PathBuf, Value), String> {
    let (slug, plan, opt) = load_context(project, true)?;
    let map = opt.ok_or_else(|| "No assignment map yet. Run: python3 scripts/tdq_team.py assign".to_string())?;
    Ok((slug, plan, map))
}

fn relpath_display(target: &Path, base: &Path) -> String {
    if let Ok(rel) = target.strip_prefix(base) {
        return rel.to_string_lossy().into_owned();
    }
    target.to_string_lossy().into_owned()
}

// ---------------------------------------------------------------------------
// Subcommands: assign, audit, wave
// ---------------------------------------------------------------------------

fn file_nong(tasks: &[Task]) -> Vec<(String, Vec<String>)> {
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

fn cmd_assign(project: &Path) -> Result<i32, String> {
    let (slug, plan, _) = load_context(project, false)?;
    let tasks = doc_plan(&plan)?;
    if tasks.is_empty() {
        return Err(format!("The plan holds no readable task: {}", plan.display()));
    }
    let team_cfg = load_team_config(project, project);
    let any_deps = doc_phu_thuoc(&tasks).values().any(|s| !s.is_empty());
    let dot = chia_dot(&tasks, project, &team_cfg.tcas_mode);
    let (proj_sha, proj_mode) = tinh_sha_projection(&tasks);
    let mut task_map = Map::new();
    let mut giao_count = 0usize;
    for t in &tasks {
        let (qd, ly_do) = quyet_dinh_task_with(t, &tasks, any_deps, team_cfg.allow_doc_only_file_luat);
        if qd == "giao" {
            giao_count += 1;
        }
        let mut rec = Map::new();
        rec.insert("quyet_dinh".to_string(), json!(qd));
        rec.insert("ly_do".to_string(), json!(ly_do));
        rec.insert("vung_file".to_string(), json!(t.vung_file));
        rec.insert("dot".to_string(), json!(dot.get(&t.ma).copied().unwrap_or(1)));
        if !t.worktree_required {
            rec.insert("worktree_required".to_string(), json!(false));
        }
        task_map.insert(t.ma.clone(), Value::Object(rec));
    }
    let max_dot = dot.values().copied().max().unwrap_or(1);
    let ban_do = json!({
        "slug": slug,
        "plan_file": relpath_display(&plan, project),
        "plan_sha": sha_file(&plan)?,
        "projection_version": "v1",
        "projection_mode": proj_mode,
        "plan_assignment_sha": proj_sha,
        "tasks": Value::Object(task_map.clone()),
    });
    let map_path = duong_ban_do(project, &slug);
    let _guard = acquire_sidecar_lock(&map_path, Duration::from_millis(2000))?;
    let body = format!("{}\n", serde_json::to_string_pretty(&ban_do).map_err(|e| e.to_string())?);
    atomic_write_file(&map_path, body.as_bytes()).map_err(|e| e.to_string())?;
    print_assign_summary(project, &map_path, &tasks, &task_map, giao_count, max_dot);
    Ok(0)
}

fn print_assign_summary(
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

fn audit_task_record(ma: &str, rec: &Map<String, Value>, problems: &mut Vec<String>) {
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

fn cmd_audit(project: &Path) -> Result<i32, String> {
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

fn build_prereqs(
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

fn wave_hold_reason(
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

struct WavePlanResult {
    locked: HashMap<String, String>,
    phat: Vec<(String, Vec<String>)>,
    hoan: Vec<(String, String)>,
    cho_slot: Vec<String>,
    cap: usize,
    in_flight: usize,
}

fn task_vung_from_map(tasks_obj: &Map<String, Value>, ma: &str) -> Vec<String> {
    tasks_obj
        .get(ma)
        .and_then(|v| v.get("vung_file"))
        .and_then(Value::as_array)
        .map(|arr| arr.iter().filter_map(Value::as_str).map(str::to_string).collect())
        .unwrap_or_default()
}

fn tcas_peer_reason(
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

struct WaveCtx<'a> {
    project: &'a Path,
    tasks: &'a HashMap<String, &'a Task>,
    prereqs: &'a HashMap<String, HashSet<String>>,
    task_syms: &'a HashMap<String, Option<HashSet<String>>>,
    tcas_mode: &'a str,
}

#[allow(clippy::type_complexity)]
fn collect_wave_candidates(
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

fn pack_wave_slots(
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

fn classify_unlaunched_candidates(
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

fn compute_wave_result(project: &Path) -> Result<Option<WavePlanResult>, String> {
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

fn print_wave_report(res: &WavePlanResult) {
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

fn cmd_wave(project: &Path) -> Result<i32, String> {
    match compute_wave_result(project)? {
        None => {
            log_team("cum → NO assignable task left");
            println!("DONE: no task left to hand to a sub-agent.");
        }
        Some(res) => print_wave_report(&res),
    }
    Ok(0)
}

// ---------------------------------------------------------------------------
// Git & worktree helpers
// ---------------------------------------------------------------------------

struct GitOut {
    code: i32,
    stdout: String,
    stderr: String,
}

fn run_git_raw(cwd: &Path, args: &[&str], check: bool) -> Result<GitOut, String> {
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

fn is_git_repo(project: &Path) -> bool {
    run_git_raw(project, &["rev-parse", "--git-dir"], false).is_ok_and(|o| o.code == 0)
}

fn branch_name_for_task(slug: &str, ma_task: &str) -> Result<String, String> {
    let name = format!("tdq/{}/{}", slug, ma_task.to_lowercase());
    reject_forbidden_name(&name)?;
    Ok(name)
}

fn current_branch(project: &Path) -> String {
    run_git_raw(project, &["rev-parse", "--abbrev-ref", "HEAD"], false)
        .map(|o| if o.code == 0 { o.stdout.trim().to_string() } else { String::new() })
        .unwrap_or_default()
}

fn integration_branch(project: &Path, slug: &str) -> Result<String, String> {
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

fn worktree_root_dir(project: &Path) -> Result<PathBuf, String> {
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

fn worktree_dir_for(project: &Path, slug: &str, name: &str) -> Result<PathBuf, String> {
    Ok(worktree_root_dir(project)?.join(slug).join(name))
}

fn active_worktree_dir(project: &Path, slug: &str, ma: &str) -> Result<PathBuf, String> {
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

fn pool_root_dir(project: &Path) -> Result<PathBuf, String> {
    Ok(worktree_root_dir(project)?.join("_pool"))
}

fn is_pooled_path(project: &Path, duong: &Path) -> bool {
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

fn branch_exists(project: &Path, branch: &str) -> bool {
    if is_forbidden_name(branch) {
        return false;
    }
    run_git_raw(project, &["rev-parse", "--verify", "--quiet", branch], false)
        .is_ok_and(|o| o.code == 0)
}

fn ensure_integration_wt(project: &Path, slug: &str) -> Result<(String, PathBuf), String> {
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
struct GitWtEntry {
    duong_dan: String,
    nhanh: String,
    khoa: bool,
}

fn list_git_worktrees(project: &Path) -> Result<Vec<GitWtEntry>, String> {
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

fn canon_or_abs(p: &Path) -> PathBuf {
    fs::canonicalize(p).unwrap_or_else(|_| p.to_path_buf())
}

fn is_wt_locked(project: &Path, duong: &Path) -> bool {
    let target = canon_or_abs(duong);
    list_git_worktrees(project)
        .map(|list| list.into_iter().any(|w| w.khoa && canon_or_abs(Path::new(&w.duong_dan)) == target))
        .unwrap_or(false)
}

fn dirty_files_sample(duong: &Path) -> Vec<String> {
    let Ok(out) = run_git_raw(duong, &["status", "--porcelain"], false) else {
        return Vec::new();
    };
    out.stdout
        .lines()
        .take(5)
        .filter_map(|l| l.get(3..).map(|s| s.trim().to_string()))
        .collect()
}

fn parse_porcelain_z(stdout: &str) -> Vec<(&str, &str)> {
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

fn notable_ignored_files(duong: &Path) -> Vec<String> {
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

fn is_wt_clean(duong: &Path) -> bool {
    let Ok(out) = run_git_raw(duong, &["status", "--porcelain"], false) else {
        return false;
    };
    out.code == 0 && out.stdout.trim().is_empty() && notable_ignored_files(duong).is_empty()
}

fn tracked_changes(project: &Path) -> String {
    let Ok(out) = run_git_raw(project, &["status", "--porcelain"], false) else {
        return String::new();
    };
    out.stdout
        .lines()
        .filter(|l| !l.starts_with("??"))
        .collect::<Vec<_>>()
        .join("\n")
}

fn is_merged_into(project: &Path, nhanh: &str, tich_hop: &str) -> bool {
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

fn is_in_sweep_scope(goc_canon: &Path, duong: &Path) -> bool {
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

fn make_blocking(ma_task: &str, nhanh: &str, duong: &Path, ly_do: &str, chi_tiet: Option<String>) -> BlockingItem {
    BlockingItem {
        ma_task: ma_task.to_string(),
        duong_dan: duong.to_string_lossy().into_owned(),
        nhanh: nhanh.to_string(),
        ly_do: ly_do.to_string(),
        chi_tiet,
    }
}

fn tracked_dirty_sample(stdout: &str) -> Vec<String> {
    stdout
        .lines()
        .filter(|l| !l.is_empty() && !l.starts_with("?? "))
        .take(5)
        .filter_map(|l| l.get(3..).or(Some(l)).map(|s| s.trim().to_string()))
        .collect()
}

fn scan_secret_dir(duong: &Path, rel_dir: &str, found: &mut Vec<String>) {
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

fn secret_blocked_files(duong: &Path) -> Result<Vec<String>, String> {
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

fn force_clean_dir_reason(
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

fn blocking_dir_reason(project: &Path, ma_task: &str, nhanh: &str, duong: &Path) -> Option<BlockingItem> {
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

fn blocking_full_reason_with(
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

fn blocking_full_reason(
    project: &Path, ma_task: &str, nhanh: &str, duong: &Path, tich_hop: &str,
) -> Option<BlockingItem> {
    blocking_full_reason_with(project, ma_task, nhanh, duong, tich_hop, Path::new(""), false)
}

fn remove_wt_dir(project: &Path, duong: &Path) -> Option<String> {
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

fn refusal_reason(project: &Path, ma_task: &str, nhanh: &str, duong: &Path, err: String) -> BlockingItem {
    BlockingItem {
        ma_task: ma_task.to_string(),
        duong_dan: duong.to_string_lossy().into_owned(),
        nhanh: nhanh.to_string(),
        ly_do: if is_wt_locked(project, duong) { "khoa" } else { "git-tu-choi" }.to_string(),
        chi_tiet: Some(err),
    }
}

#[allow(clippy::too_many_arguments)]
fn try_clean_worktree_with(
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

fn try_clean_worktree(
    project: &Path, slug: &str, ma_task: &str, nhanh: &str, duong: &Path, tich_hop: &str,
) -> Result<Option<BlockingItem>, String> {
    try_clean_worktree_with(project, slug, ma_task, nhanh, duong, tich_hop, Path::new(""), false)
}

fn print_suggestions(items: &[BlockingItem]) -> Result<(), String> {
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
fn create_ntfs_junctions(project: &Path, wt_dir: &Path) -> Vec<String> {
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
fn create_ntfs_junctions(_project: &Path, _wt_dir: &Path) -> Vec<String> {
    Vec::new()
}

#[derive(Clone, Debug, serde::Serialize, serde::Deserialize)]
struct PoolSlot {
    slot_id: String,
    path: String,
    status: String,
    slug: String,
    ma_task: String,
    nhanh: String,
    updated_at: String,
}

#[derive(Clone, Debug, serde::Serialize, serde::Deserialize)]
struct WorktreePool {
    schema_version: u64,
    slots: Vec<PoolSlot>,
}

fn pool_json_path(project: &Path) -> PathBuf {
    project.join(".tdq-runtime").join("worktree-pool.json")
}

fn read_pool_unlocked(path: &Path) -> Result<WorktreePool, String> {
    if !path.exists() {
        return Ok(WorktreePool { schema_version: 1, slots: Vec::new() });
    }
    let raw = fs::read_to_string(path)
        .map_err(|e| format!("Worktree pool file is unreadable ({}): {}", path.display(), e))?;
    serde_json::from_str::<WorktreePool>(&raw)
        .map_err(|e| format!("Worktree pool file is unreadable ({}): {}", path.display(), e))
}

fn write_pool_unlocked(path: &Path, pool: &WorktreePool) -> Result<(), String> {
    let mut s = serde_json::to_string_pretty(pool).map_err(|e| e.to_string())?;
    s.push('\n');
    atomic_write_file(path, s.as_bytes()).map_err(|e| e.to_string())
}

fn mark_pool_slot_status(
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

fn remove_pool_slot_by_path(project: &Path, duong: &Path) -> Result<(), String> {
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

fn next_pool_slot_target(pool_root: &Path, slots: &[PoolSlot]) -> (String, PathBuf) {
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

fn try_reuse_free_slot_locked(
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

fn acquire_pool_worktree(project: &Path, slug: &str, ma: &str, nhanh: &str) -> Result<PathBuf, String> {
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

fn print_open_summary(project: &Path, task_arg: &str, nhanh: &str, duong: &Path, rec: &Value, tich_hop: &str) {
    let duong_s = duong.to_string_lossy();
    let junctions = create_ntfs_junctions(project, duong);
    log_team(&format!("mo {} → branch {} · worktree {}", task_arg, nhanh, duong_s));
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

fn cmd_open_with(project: &Path, task_arg: &str, force_reuse: bool) -> Result<i32, String> {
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
fn cmd_open(project: &Path, task_arg: &str) -> Result<i32, String> {
    cmd_open_with(project, task_arg, false)
}

fn resolve_branch_arg(slug: &str, ban_do: &Value, arg: &str) -> Result<String, String> {
    reject_forbidden_name(arg)?;
    if ban_do.get("tasks").and_then(Value::as_object).is_some_and(|m| m.contains_key(arg)) {
        branch_name_for_task(slug, arg)
    } else {
        Ok(arg.to_string())
    }
}

fn extract_conflict_files(raw: &str) -> Vec<String> {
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

fn probe_conflict(project: &Path, tich_hop: &str, nhanh: &str) -> Result<(bool, Vec<String>), String> {
    let base = run_git_raw(project, &["merge-base", tich_hop, nhanh], true)?.stdout.trim().to_string();
    let proc = run_git_raw(project, &["merge-tree", &base, tich_hop, nhanh], false)?;
    let conflict = proc.code != 0 || proc.stdout.contains("<<<<<<<") || proc.stdout.contains("CONFLICT");
    let files = if conflict { extract_conflict_files(&proc.stdout) } else { Vec::new() };
    Ok((conflict, files))
}

fn normalize_test_cmd(cmd: &str) -> String {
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

fn sha256_hex(text: &str) -> String {
    let digest = Sha256::digest(text.as_bytes());
    let mut out = String::with_capacity(digest.len() * 2);
    for b in digest {
        out.push_str(&format!("{:02x}", b));
    }
    out
}

fn check_cache_path(project: &Path, slug: &str) -> PathBuf {
    project.join(".tdq-runtime").join("team-check-cache").join(format!("{}.json", slug))
}

fn git_rev_parse(project: &Path, rev: &str) -> Option<String> {
    if is_forbidden_name(rev) {
        return None;
    }
    run_git_raw(project, &["rev-parse", "--verify", "--quiet", rev], false)
        .ok()
        .filter(|o| o.code == 0)
        .map(|o| o.stdout.trim().to_string())
        .filter(|s| !s.is_empty())
}

fn task_raw_test_cmd(project: &Path, ma: &str) -> Option<String> {
    let (_, plan_path, _) = load_context(project, false).ok()?;
    let tasks = doc_plan(&plan_path).ok()?;
    let task = tasks.into_iter().find(|t| t.ma.eq_ignore_ascii_case(ma))?;
    lay_lenh_test(&task).map(|s| s.trim().to_string())
}

fn now_epoch_secs() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0)
}

fn read_check_cache_entries(path: &Path) -> Result<Map<String, Value>, ()> {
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

fn update_check_cache_entry(project: &Path, slug: &str, ma: &str, entry: Option<Value>) {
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

fn can_hit_check_cache(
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

fn run_task_test(project: &Path, slug: &str, ma: &str, nhanh: &str) -> Result<(Option<&'static str>, Option<String>), String> {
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
    let out = exec_shell_cmd(&cmd_str, &duong)?;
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

fn exec_shell_cmd(cmd_str: &str, cwd: &Path) -> Result<std::process::Output, String> {
    #[cfg(windows)]
    let mut cmd = {
        let mut c = Command::new("cmd");
        c.arg("/S")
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
    cmd.current_dir(cwd).output().map_err(|e| format!("failed to run test command: {}", e))
}

fn record_check_cache_on_pass(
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

fn cmd_check(project: &Path, task_arg: &str) -> Result<i32, String> {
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

fn rebase_onto_integration(project: &Path, slug: &str, ma: &str, nhanh: &str, tich_hop: &str) -> Result<Option<String>, String> {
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

fn cmd_merge_with(project: &Path, task_arg: &str, force_reuse: bool) -> Result<i32, String> {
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
fn cmd_merge(project: &Path, task_arg: &str) -> Result<i32, String> {
    cmd_merge_with(project, task_arg, false)
}

fn intersect_task_files_with_ledger(task_files: Vec<String>, ledger_allowed: &[String]) -> Vec<String> {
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

fn resolve_merge_allowed_files(project: &Path, slug: &str, task_arg: &str, state: &crate::storage::TdqState) -> Vec<String> {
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

fn check_merge_scope_gate(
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

fn check_merge_gates(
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

fn release_pooled_worktree(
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
fn finish_merge(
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

fn cmd_resolve(project: &Path, task_arg: &str) -> Result<i32, String> {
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

fn dir_size_bytes(path: &Path) -> u64 {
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

fn age_days(tao_luc: &str) -> i64 {
    let Some(created) = parse_iso_utc_epoch(tao_luc) else {
        return 0;
    };
    let now = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_secs();
    if now <= created { 0 } else { ((now - created) / 86_400) as i64 }
}

#[allow(clippy::too_many_arguments)]
fn clean_one_sweep_row(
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
fn sweep_row(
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

fn untracked_unmerged_reason(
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

fn clean_untracked_worktree(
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

fn sweep_untracked_worktrees(
    project: &Path,
    goc_canon: &Path,
    known: &HashSet<PathBuf>,
    do_clean: bool,
    force_clean: bool,
    suggestions: &mut Vec<BlockingItem>,
) -> Result<(), String> {
    let all = list_git_worktrees(project)?;
    let (mut ngoai, mut la) = (Vec::new(), Vec::new());
    for w in all.into_iter().skip(1) {
        let p = Path::new(&w.duong_dan);
        if !is_in_sweep_scope(goc_canon, p) {
            ngoai.push(w.duong_dan);
        } else if !known.contains(&canon_or_abs(p)) {
            la.push(w);
        }
    }
    if !la.is_empty() {
        println!("\nIn scope, no ledger row:");
        for w in la {
            println!("  {}", w.duong_dan);
            if do_clean {
                clean_untracked_worktree(project, &w, goc_canon, force_clean, suggestions)?;
            }
        }
        if do_clean {
            run_git_raw(project, &["worktree", "prune"], true)?;
        }
    }
    if !ngoai.is_empty() {
        println!("\nOut of scope (listed only, never removed — they live outside {}):", goc_canon.display());
        for p in ngoai {
            println!("  {}", p);
        }
    }
    Ok(())
}

fn collect_open_rows_for_sweep(project: &Path) -> Result<Vec<worktree_registry::WorktreeRow>, String> {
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

fn cmd_sweep(project: &Path, do_clean: bool, force_clean: bool) -> Result<i32, String> {
    if force_clean && !do_clean {
        return Err("--force-clean requires --clean.".to_string());
    }
    if !is_git_repo(project) {
        return Err("This directory is not a git repo.".to_string());
    }
    let goc_canon = canon_or_abs(&worktree_root_dir(project)?);
    let con_lai = collect_open_rows_for_sweep(project)?;
    println!("| Task | Request | Path | Age (days) | Size (MB) | Clean? | Merged? |");
    println!("|---|---|---|---|---|---|---|");
    let (mut warnings, mut suggestions, mut total_bytes) = (Vec::new(), Vec::new(), 0u64);
    for row in &con_lai {
        sweep_row(project, row, &goc_canon, do_clean, force_clean, &mut warnings, &mut suggestions, &mut total_bytes)?;
    }
    if con_lai.is_empty() {
        println!("(the ledger holds no open worktree)");
    }
    let known: HashSet<PathBuf> = con_lai.iter().filter_map(|r| r.duong_dan.as_deref()).map(|p| canon_or_abs(Path::new(p))).collect();
    sweep_untracked_worktrees(project, &goc_canon, &known, do_clean, force_clean, &mut suggestions)?;
    if do_clean {
        reconcile_pool_after_clean(project)?;
    }
    let total_mb = (total_bytes as f64) / (1024.0 * 1024.0);
    if total_mb > TRAN_TONG_MB {
        warnings.push(format!("WARNING: worktrees take {:.0} MB (threshold {:.0} MB) — clean them up.", total_mb, TRAN_TONG_MB));
    }
    write_md(project)?;
    log_team(&format!("sweep → {} open · {:.1} MB · {} kept back", con_lai.len(), total_mb, suggestions.len()));
    for w in warnings {
        println!("{}", w);
    }
    print_suggestions(&suggestions)?;
    Ok(if suggestions.iter().any(|s| s.ly_do == "ban" || s.ly_do == "bo-qua") { 1 } else { 0 })
}

fn reconcile_pool_after_clean(project: &Path) -> Result<(), String> {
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

fn clean_idle_pool_slots(project: &Path, slug: &str, removed: &mut usize, kept: &mut Vec<BlockingItem>) -> Result<(), String> {
    let Ok(pool_dir) = pool_root_dir(project) else {
        return Ok(());
    };
    let pool_canon = canon_or_abs(&pool_dir);
    let open_paths: HashSet<PathBuf> = open_rows(project, None)
        .into_iter()
        .filter_map(|r| r.duong_dan.map(|p| canon_or_abs(Path::new(&p))))
        .collect();
    let Ok(all_wt) = list_git_worktrees(project) else {
        return Ok(());
    };
    for w in all_wt {
        let p = Path::new(&w.duong_dan);
        let rp = canon_or_abs(p);
        if rp == pool_canon || !rp.starts_with(&pool_canon) || open_paths.contains(&rp) {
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

fn cmd_clean(project: &Path, task_opt: Option<&str>) -> Result<i32, String> {
    if let Some(t) = task_opt {
        reject_forbidden_name(t)?;
    }
    let (slug, _, _) = load_context(project, false)?;
    if !is_git_repo(project) {
        return Err("This directory is not a git repo.".to_string());
    }
    if let Some(task) = task_opt {
        let duong = active_worktree_dir(project, &slug, task)?;
        let nhanh = branch_name_for_task(&slug, task)?;
        let tich_hop = integration_branch(project, &slug)?;
        if !duong.is_dir() {
            close_row(project, &slug, task, "bien-mat")?;
            remove_pool_slot_by_path(project, &duong)?;
            write_md(project)?;
            println!("Worktree for {} already cleaned.", task);
            log_team(&format!("clean {} → already cleaned", task));
            return Ok(0);
        }
        let chan = try_clean_worktree(project, &slug, task, &nhanh, &duong, &tich_hop)?;
        write_md(project)?;
        if let Some(item) = chan {
            print_suggestions(&[item])?;
            return Ok(1);
        }
        remove_pool_slot_by_path(project, &duong)?;
        println!("Removed worktree of {}, pruned.", task);
        return Ok(0);
    }
    clean_all_slug_worktrees(project, &slug)
}

fn clean_all_slug_worktrees(project: &Path, slug: &str) -> Result<i32, String> {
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
    log_team(&format!("clean → removed {} worktree(s), kept {}", removed, kept.len()));
    println!("Removed {} worktree(s) of {}, pruned.", removed, slug);
    print_suggestions(&kept)?;
    Ok(0)
}

// ---------------------------------------------------------------------------
// Packet, Mini-Spec, Symbol-Spans, Escalation
// ---------------------------------------------------------------------------

#[derive(Debug, Clone)]
pub(crate) struct CodeNode {
    pub name: String,
    pub qual: String,
    pub start: usize,
    pub end: usize,
    pub sig: String,
    pub top: bool,
    pub is_cls: bool,
}

type PyScopeEntry = (usize, String, bool, Option<usize>);

#[derive(Default)]
struct PyScanState {
    nodes: Vec<CodeNode>,
    assigns: HashSet<String>,
    stack: Vec<PyScopeEntry>,
    in_triple: Option<&'static str>,
    deco_line: Option<(usize, usize)>,
    deco_depth: isize,
    expr_depth: isize,
    expr_quote: Option<char>,
    expr_esc: bool,
    last_code: usize,
    skip_until: usize,
}

fn py_decl_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"^(?:async\s+def|def|class)\s+([A-Za-z_][A-Za-z0-9_]*)\b")
}

fn py_assign_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"^([A-Za-z_][A-Za-z0-9_]*)\s*(?::[^=]+)?=(.*)$")
}

pub(crate) fn scan_py_triple_quote(line: &str, in_triple: &mut Option<&'static str>) -> bool {
    let (mut i, bytes) = (0usize, line.as_bytes());
    while i < bytes.len() {
        if let Some(tq) = *in_triple {
            if bytes[i..].starts_with(tq.as_bytes()) {
                *in_triple = None;
                i += 3;
            } else if bytes[i] == b'\\' && i + 1 < bytes.len() {
                i += 2;
            } else {
                i += 1;
            }
            continue;
        }
        if bytes[i] == b'#' { break; }
        if bytes[i..].starts_with(b"\"\"\"") { *in_triple = Some("\"\"\""); i += 3; continue; }
        if bytes[i..].starts_with(b"'''") { *in_triple = Some("'''"); i += 3; continue; }
        if matches!(bytes[i], b'\'' | b'"') {
            let q = bytes[i];
            i += 1;
            while i < bytes.len() {
                if bytes[i] == b'\\' && i + 1 < bytes.len() { i += 2; }
                else if bytes[i] == q { i += 1; break; }
                else { i += 1; }
            }
            continue;
        }
        i += 1;
    }
    in_triple.is_some()
}

fn scan_py_bracket_delta(line: &str, quote: &mut Option<char>, esc: &mut bool) -> isize {
    let mut delta = 0isize;
    for ch in line.chars() {
        if *esc { *esc = false; continue; }
        if ch == '\\' && quote.is_some() { *esc = true; continue; }
        if let Some(q) = *quote { if ch == q { *quote = None; } continue; }
        if matches!(ch, '\'' | '"') { *quote = Some(ch); continue; }
        if ch == '#' { break; }
        if matches!(ch, '(' | '[' | '{') { delta += 1; }
        else if matches!(ch, ')' | ']' | '}') { delta -= 1; }
    }
    if !line.trim_end().ends_with('\\') { *quote = None; *esc = false; }
    delta
}

fn parse_py_header(lines: &[&str], start_idx: usize) -> Option<(String, usize, bool)> {
    let (mut parts, mut depth, mut quote, mut esc) = (Vec::new(), 0isize, None::<char>, false);
    for (off, line) in lines[start_idx..].iter().enumerate() {
        let mut code_end = line.len();
        for (bidx, ch) in line.char_indices() {
            if esc { esc = false; continue; }
            if ch == '\\' && quote.is_some() { esc = true; continue; }
            if let Some(q) = quote { if ch == q { quote = None; } continue; }
            if matches!(ch, '\'' | '"') { quote = Some(ch); continue; }
            if ch == '#' { code_end = bidx; break; }
            match ch {
                '(' | '[' | '{' => depth += 1,
                ')' | ']' | '}' => { depth -= 1; if depth < 0 { return None; } }
                ':' if depth == 0 => {
                    parts.push(line[..=bidx].trim().to_string());
                    let tail = line[bidx + 1..].trim();
                    let inline_body = !tail.is_empty() && !tail.starts_with('#');
                    let sig = parts.join(" ").split_whitespace().collect::<Vec<_>>().join(" ");
                    return Some((sig.replace("( ", "(").replace(" )", ")"), start_idx + off, inline_body));
                }
                _ => {}
            }
        }
        parts.push(line[..code_end].trim().to_string());
    }
    None
}

fn extract_py_assign_name(trimmed: &str) -> Option<String> {
    const KW: &[&str] = &["return", "assert", "raise", "if", "elif", "while", "for", "with", "import", "from", "yield", "del", "global", "nonlocal"];
    let cap = py_assign_re().captures(trimmed)?;
    let name = &cap[1];
    if cap[2].starts_with('=') || KW.contains(&name) {
        return None;
    }
    Some(name.to_string())
}

fn close_py_stack(stack: &mut Vec<PyScopeEntry>, nodes: &mut [CodeNode], indent_limit: usize, end_line: usize) {
    while stack.last().is_some_and(|(ind, _, _, _)| *ind >= indent_limit) {
        if let Some((_, _, _, Some(n_idx))) = stack.pop() {
            nodes[n_idx].end = end_line.max(nodes[n_idx].start);
        }
    }
}

fn handle_py_decl_line(lines: &[&str], idx: usize, raw: &str, trimmed: &str, st: &mut PyScanState) -> Result<bool, ()> {
    let Some(cap) = py_decl_re().captures(trimmed) else { return Ok(false); };
    let Some((sig, hdr_end, inline_body)) = parse_py_header(lines, idx) else { return Err(()); };
    let (indent, is_cls, name) = (line_indent(raw), trimmed.starts_with("class "), cap[1].to_string());
    close_py_stack(&mut st.stack, &mut st.nodes, indent, st.last_code.max(1));
    let start = st.deco_line.filter(|(di, _)| *di == indent).map_or(idx + 1, |(_, l)| l);
    st.deco_line = None;
    st.deco_depth = 0;
    let qual = st.stack.last().map(|(_, q, _, _)| format!("{}.{}", q, name)).unwrap_or_else(|| name.clone());
    let in_fn = st.stack.iter().any(|(_, _, c, _)| !*c);
    let node_opt = if in_fn {
        None
    } else {
        let n_idx = st.nodes.len();
        st.nodes.push(CodeNode { name, qual: qual.clone(), start, end: hdr_end + 1, sig, top: st.stack.is_empty(), is_cls });
        Some(n_idx)
    };
    if !inline_body {
        st.stack.push((indent, qual, is_cls, node_opt));
    }
    st.last_code = hdr_end + 1;
    st.skip_until = hdr_end + 1;
    Ok(true)
}

pub(crate) fn parse_py_nodes_and_assigns(lines: &[&str]) -> (Vec<CodeNode>, HashSet<String>) {
    let mut st = PyScanState { last_code: 1, ..Default::default() };
    for (idx, raw) in lines.iter().enumerate() {
        let lineno = idx + 1;
        let was_triple = st.in_triple.is_some();
        let still_triple = scan_py_triple_quote(raw, &mut st.in_triple);
        if was_triple || still_triple {
            if lineno > st.skip_until { st.last_code = lineno; }
            continue;
        }
        if lineno <= st.skip_until { continue; }
        let trimmed = raw.trim();
        if trimmed.is_empty() || trimmed.starts_with('#') { continue; }
        let indent = line_indent(raw);
        if st.deco_depth > 0 {
            st.deco_depth = (st.deco_depth + scan_py_bracket_delta(trimmed, &mut st.expr_quote, &mut st.expr_esc)).max(0);
            st.last_code = lineno;
            continue;
        }
        if st.expr_depth == 0 && trimmed.starts_with('@') {
            close_py_stack(&mut st.stack, &mut st.nodes, indent, st.last_code);
            if st.deco_line.is_none_or(|(di, _)| di != indent) { st.deco_line = Some((indent, lineno)); }
            st.deco_depth = scan_py_bracket_delta(trimmed, &mut st.expr_quote, &mut st.expr_esc).max(0);
            st.last_code = lineno;
            continue;
        }
        if st.expr_depth == 0 {
            match handle_py_decl_line(lines, idx, raw, trimmed, &mut st) {
                Ok(true) => continue,
                Err(()) => return (Vec::new(), HashSet::new()),
                Ok(false) => {}
            }
        }
        st.deco_line = None;
        if st.expr_depth == 0 { close_py_stack(&mut st.stack, &mut st.nodes, indent, st.last_code); }
        if indent == 0 && st.stack.is_empty() && st.expr_depth == 0 {
            if let Some(aname) = extract_py_assign_name(trimmed) { st.assigns.insert(aname); }
        }
        st.expr_depth = (st.expr_depth + scan_py_bracket_delta(trimmed, &mut st.expr_quote, &mut st.expr_esc)).max(0);
        st.last_code = lineno;
    }
    close_py_stack(&mut st.stack, &mut st.nodes, 0, st.last_code);
    (st.nodes, st.assigns)
}

pub(crate) fn parse_py_nodes(lines: &[&str]) -> Vec<CodeNode> {
    parse_py_nodes_and_assigns(lines).0
}

fn find_brace_end(lines: &[&str], start_idx: usize) -> usize {
    let (mut depth, mut seen) = (0i32, false);
    let limit = lines.len().min(start_idx + MAX_PACKET_SPAN_LINES + 5);
    for (idx, text) in lines.iter().enumerate().take(limit).skip(start_idx) {
        let opens = text.matches('{').count() as i32;
        let closes = text.matches('}').count() as i32;
        if opens > 0 { seen = true; }
        depth += opens - closes;
        if seen && depth <= 0 { return idx + 1; }
        if !seen && (idx > start_idx || text.contains(';')) && idx - start_idx >= 3 {
            return idx + 1;
        }
    }
    lines.len().min(start_idx + 1)
}

fn parse_non_py_nodes(lines: &[&str]) -> Vec<CodeNode> {
    let mut nodes = Vec::new();
    for (idx, raw) in lines.iter().enumerate() {
        let Some(cap) = non_py_decl_re().captures(raw) else { continue };
        let Some(name) = cap.get(1).or_else(|| cap.get(2)).map(|m| m.as_str().to_string()) else { continue };
        let start = idx + 1;
        let end = find_brace_end(lines, idx).max(start);
        let sig = raw.split_whitespace().collect::<Vec<_>>().join(" ");
        let top = !raw.starts_with([' ', '\t']);
        nodes.push(CodeNode { name: name.clone(), qual: name, start, end, sig, top, is_cls: false });
    }
    nodes
}

fn select_spans(nodes: &[CodeNode], total: usize, cands: &[String], hints: &[(usize, usize)]) -> Vec<(Option<String>, usize, usize)> {
    let mut matched: Vec<&CodeNode> = nodes
        .iter()
        .filter(|n| cands.contains(&n.name) || cands.contains(&n.qual))
        .collect();
    if matched.is_empty() && !hints.is_empty() {
        let hits: Vec<&CodeNode> = nodes
            .iter()
            .filter(|n| hints.iter().any(|&(hs, he)| !(n.end < hs || n.start > he)))
            .collect();
        let non_cls: Vec<&CodeNode> = hits.iter().copied().filter(|n| !n.is_cls).collect();
        matched = if non_cls.is_empty() { hits } else { non_cls };
    }
    if matched.is_empty() {
        matched = nodes.iter().filter(|n| n.top).take(3).collect();
    }
    let mut spans = Vec::new();
    let mut seen = HashSet::new();
    for n in matched {
        if seen.insert((n.start, n.end)) {
            spans.push((Some(n.qual.clone()), n.start, n.end));
        }
    }
    if spans.is_empty() { vec![(None, 1, total.max(1))] } else { spans }
}

fn build_span_entry(
    rel_norm: &str,
    lines: &[&str],
    total: usize,
    sym: Option<String>,
    start: usize,
    end: usize,
    force_rx: bool,
) -> Value {
    if force_rx || end.saturating_sub(start) + 1 > MAX_PACKET_SPAN_LINES {
        return json!({
            "path": rel_norm, "symbol": sym, "start_line": start, "end_line": end,
            "mode": "read-exact", "directive": format!("READ-EXACT: {}:{}-{}", rel_norm, start, end),
        });
    }
    let ctx_start = start.saturating_sub(PACKET_BOUNDARY_LINES).max(1);
    let ctx_end = (end + PACKET_BOUNDARY_LINES).min(total);
    let snippet: Vec<String> = (ctx_start..=ctx_end)
        .filter_map(|ln| lines.get(ln - 1).map(|txt| format!("{:4}: {}", ln, txt)))
        .collect();
    json!({
        "path": rel_norm, "symbol": sym, "start_line": start, "end_line": end,
        "ctx_start": ctx_start, "ctx_end": ctx_end, "mode": "inline", "content": snippet.join("\n"),
    })
}

fn render_target_spans(project: &Path, task: &Task) -> Vec<Value> {
    let mut cands = Vec::new();
    let mut hints = Vec::new();
    for line in &task.text {
        for cap in backtick_ident_re().captures_iter(line) {
            let clean = cap[1].trim_end_matches("()");
            if !clean.is_empty() && !cands.contains(&clean.to_string()) { cands.push(clean.to_string()); }
            if let Some((_, tail)) = clean.rsplit_once('.') {
                if !tail.is_empty() && !cands.contains(&tail.to_string()) { cands.push(tail.to_string()); }
            }
        }
        for cap in line_hint_re().captures_iter(line) {
            if let Ok(s) = cap[1].parse::<usize>() {
                let e = cap.get(2).and_then(|m| m.as_str().parse::<usize>().ok()).unwrap_or(s);
                hints.push((s, e));
            }
        }
    }
    let mut entries = Vec::new();
    for (idx, rel_path) in task.vung_file.iter().enumerate() {
        let rel_norm = rel_path.replace('\\', "/");
        let abs = if Path::new(rel_path).is_absolute() { PathBuf::from(rel_path) } else { project.join(rel_path) };
        let Ok(raw) = fs::read(&abs) else {
            entries.push(json!({"path": rel_norm, "symbol": Value::Null, "start_line": 0, "end_line": 0, "mode": "new-file", "content": ""}));
            continue;
        };
        let txt = String::from_utf8_lossy(&raw);
        let lines: Vec<&str> = txt.lines().collect();
        let total = lines.len().max(1);
        let spans = if abs.extension().and_then(|e| e.to_str()) == Some("py") {
            select_spans(&parse_py_nodes(&lines), total, &cands, &hints)
        } else if matches!(abs.extension().and_then(|e| e.to_str()), Some("ts" | "tsx" | "js" | "jsx" | "rs" | "ps1")) {
            select_spans(&parse_non_py_nodes(&lines), total, &cands, &hints)
        } else {
            vec![(None, 1, total)]
        };
        for (sym, s, e) in spans {
            entries.push(build_span_entry(&rel_norm, &lines, total, sym, s, e, idx >= MAX_PACKET_INLINE_FILES));
        }
    }
    entries
}

fn extract_ref_signatures(project: &Path, task: &Task) -> Vec<Value> {
    let mut results = Vec::new();
    for rel_path in &task.tham_chieu {
        let rel_norm = rel_path.replace('\\', "/");
        let abs = if Path::new(rel_path).is_absolute() { PathBuf::from(rel_path) } else { project.join(rel_path) };
        let wanted: HashSet<&str> = task.tham_chieu_syms.get(rel_path).into_iter().flatten().map(String::as_str).collect();
        let Ok(raw) = fs::read(&abs) else {
            results.push(json!({"path": rel_norm, "signatures": ["(file not found)"]}));
            continue;
        };
        let txt = String::from_utf8_lossy(&raw);
        let lines: Vec<&str> = txt.lines().collect();
        let nodes = if abs.extension().and_then(|e| e.to_str()) == Some("py") {
            parse_py_nodes(&lines)
        } else {
            parse_non_py_nodes(&lines)
        };
        let mut sigs: Vec<String> = if !wanted.is_empty() {
            nodes
                .iter()
                .filter(|n| wanted.contains(n.name.as_str()) || wanted.contains(n.qual.as_str()) || wanted.iter().any(|w| n.qual.ends_with(&format!(".{}", w))))
                .map(|n| n.sig.clone())
                .take(5)
                .collect()
        } else {
            Vec::new()
        };
        if sigs.is_empty() {
            sigs = nodes.iter().filter(|n| n.top).map(|n| n.sig.clone()).take(5).collect();
        }
        if sigs.is_empty() { sigs.push("(no signature found)".to_string()); }
        results.push(json!({"path": rel_norm, "signatures": sigs}));
    }
    results
}

fn read_kien_truc_invariants(project: &Path, task: &Task) -> Vec<String> {
    let path = project.join("docs").join("kien-truc.md");
    let Ok(raw) = fs::read(&path) else { return Vec::new(); };
    let txt = String::from_utf8_lossy(&raw);
    let (mut in_sec, mut sec_b, mut all_b, mut cur) = (false, Vec::<String>::new(), Vec::<String>::new(), false);
    for raw_line in txt.lines() {
        let st = raw_line.trim();
        if st.starts_with("## ") {
            let low = st.to_lowercase();
            in_sec = low.starts_with("## luật gọi") || low.starts_with("## invariants");
            cur = false;
        } else if let Some(b) = st.strip_prefix("- ") {
            all_b.push(b.trim().to_string());
            if in_sec { sec_b.push(b.trim().to_string()); }
            cur = true;
        } else if cur && !st.is_empty() && raw_line.starts_with([' ', '\t']) {
            if let Some(last) = all_b.last_mut() { *last = format!("{} {}", last, st); }
            if in_sec { if let Some(last) = sec_b.last_mut() { *last = format!("{} {}", last, st); } }
        } else {
            cur = false;
        }
    }
    let bullets = if sec_b.is_empty() { all_b } else { sec_b };
    let mut tokens = HashSet::new();
    for rel in task.vung_file.iter().chain(&task.sinh_ra).chain(&task.tham_chieu) {
        let norm = rel.replace('\\', "/");
        if let Some((first, _)) = norm.split_once('/') { tokens.insert(format!("{}/", first)); }
        if let Some(last) = norm.rsplit('/').next() { tokens.insert(last.to_string()); }
    }
    let mut scored: Vec<(isize, usize, String)> = bullets
        .into_iter()
        .enumerate()
        .map(|(i, b)| (-(tokens.iter().filter(|t| !t.is_empty() && b.contains(t.as_str())).count() as isize), i, b))
        .collect();
    scored.sort_by_key(|a| (a.0, a.1));
    scored.into_iter().take(3).map(|x| x.2).collect()
}

fn split_req_giu_nguyen(req_part: &str) -> (String, String) {
    let low = req_part.to_lowercase();
    for sep in ["ngoài phạm vi:", "giữ nguyên:"] {
        if let Some(byte_idx) = low.find(sep) {
            if let Some((left, right)) = req_part.split_at_checked(byte_idx) {
                let tail = right.split_once(':').map(|x| x.1.trim()).unwrap_or("");
                return (left.trim_end_matches([' ', '·']).trim().to_string(), tail.to_string());
            }
        }
    }
    (req_part.to_string(), String::new())
}

fn extract_mini_spec(task: &Task) -> Value {
    let (mut req, mut giu, mut ears, mut ca_goc) = (String::new(), String::new(), String::new(), String::new());
    let (mut logic_lines, mut in_logic) = (Vec::new(), false);
    for line in task.text.iter().skip(1) {
        let raw_s = line.trim();
        let body = raw_s.strip_prefix("- ").map(str::trim).unwrap_or(raw_s);
        let low = body.to_lowercase();
        if low.starts_with("req:") {
            in_logic = false;
            let (r, g) = split_req_giu_nguyen(body[4..].trim());
            req = r;
            if !g.is_empty() { giu = g; }
        } else if low.starts_with("ngoài phạm vi:") || low.starts_with("giữ nguyên:") {
            in_logic = false;
            giu = body.split_once(':').map(|x| x.1.trim()).unwrap_or("").to_string();
        } else if low.starts_with("tiêu chí chấp nhận") || low.starts_with("ears:") {
            in_logic = false;
            ears = body.split_once(':').map(|x| x.1.trim()).unwrap_or("").to_string();
        } else if low.starts_with("logic cốt lõi:") {
            in_logic = true;
            let val = body.split_once(':').map(|x| x.1.trim()).unwrap_or("");
            if !val.is_empty() { logic_lines.push(val.to_string()); }
        } else if low.starts_with("ca góc hiểm") {
            in_logic = false;
            ca_goc = body.split_once(':').map(|x| x.1.trim()).unwrap_or("").to_string();
        } else if raw_s.starts_with("- ") || MINI_SPEC_OTHER_KEYS.iter().any(|k| low.starts_with(k)) {
            in_logic = false;
        } else if in_logic && !body.is_empty() {
            logic_lines.push(body.to_string());
        }
    }
    let vung = if task.vung_file.is_empty() { "(none declared)".to_string() } else { task.vung_file.join(", ") };
    let ranh_gioi = [giu.as_str(), &format!("Chỉ sửa {}", vung)].into_iter().filter(|s| !s.is_empty()).collect::<Vec<_>>().join("; ");
    let cmd = lay_lenh_test(task).unwrap_or_else(|| "(none declared)".to_string());
    let tu_kiem = [ca_goc.as_str(), &format!("Test: {}", cmd)].into_iter().filter(|s| !s.is_empty()).collect::<Vec<_>>().join("; ");
    json!({"req": req, "giu_nguyen": giu, "ears": ears, "logic": logic_lines.join(" "), "ca_goc": ca_goc, "ranh_gioi": ranh_gioi, "tu_kiem": tu_kiem})
}

fn suggest_escalation(project: &Path, slug: &str, task_id: &str) -> Value {
    let board = blackboard_read_val(project, slug);
    let failures: Vec<&Value> = board
        .get("entries")
        .and_then(Value::as_array)
        .into_iter()
        .flatten()
        .filter(|e| {
            e.get("task_id").and_then(Value::as_str).is_some_and(|t| t.eq_ignore_ascii_case(task_id))
                && matches!(e.get("status").and_then(Value::as_str).map(str::to_lowercase).as_deref(), Some("failed" | "blocked"))
        })
        .collect();
    let cfg_path = project.join("docs").join("tdq").join("config.json");
    let cfg: Value = fs::read_to_string(cfg_path).ok().and_then(|s| serde_json::from_str(&s).ok()).unwrap_or_else(|| json!({}));
    let threshold = cfg.pointer("/agents/auto_escalate_retries").and_then(Value::as_u64).filter(|&v| v > 0).unwrap_or(2) as usize;
    if failures.len() < threshold {
        return Value::Null;
    }
    let last_err = failures.last().and_then(|e| {
        e.get("error").and_then(Value::as_str).filter(|s| !s.is_empty())
            .or_else(|| e.get("summary").and_then(Value::as_str))
    }).unwrap_or("");
    let bump = failures.len() + 1 - threshold;
    let tier = (2 + bump).min(4);
    let model = match tier {
        2 => "gemini-4-hydrogen-xhigh",
        3 => "gemini-4-neon-xhigh",
        _ => "gemini-4-carbon-high",
    };
    json!({
        "task_id": task_id, "failures": failures.len(), "threshold": threshold,
        "recommended_agent": "tdq-implementer", "recommended_tier": tier,
        "recommended_model": model, "last_error": last_err,
    })
}

fn packet_wave_info(task: &Task, tasks: &[Task], ban_do: Option<&Value>) -> String {
    if let Some(tmap) = ban_do.and_then(|b| b.get("tasks")).and_then(Value::as_object) {
        if let Some(rec) = tmap.get(&task.ma) {
            let my_dot = rec.get("dot").and_then(Value::as_u64).unwrap_or(1);
            let max_dot = tmap.values().filter_map(|v| v.get("dot").and_then(Value::as_u64)).max().unwrap_or(1);
            let peers: Vec<&str> = tmap
                .iter()
                .filter(|(ma, v)| *ma != &task.ma && v.get("dot").and_then(Value::as_u64) == Some(my_dot) && v.get("quyet_dinh").and_then(Value::as_str) == Some("giao"))
                .map(|(ma, _)| ma.as_str())
                .take(4)
                .collect();
            let peer_txt = if peers.is_empty() { "sequential".to_string() } else { format!("parallel with {}", peers.join(", ")) };
            return format!("wave {}/{} · {}", my_dot, max_dot, peer_txt);
        }
    }
    let dots = chia_dot(tasks, Path::new("."), "symbol");
    let my_dot = dots.get(&task.ma).copied().unwrap_or(1);
    let max_dot = dots.values().copied().max().unwrap_or(1);
    let peers: Vec<&str> = tasks.iter().filter(|t| t.ma != task.ma && dots.get(&t.ma).copied() == Some(my_dot)).map(|t| t.ma.as_str()).take(4).collect();
    let peer_txt = if peers.is_empty() { "sequential".to_string() } else { format!("parallel with {}", peers.join(", ")) };
    format!("wave {}/{} · {}", my_dot, max_dot, peer_txt)
}

fn ms_str(v: &Value) -> &str {
    v.as_str().filter(|x| !x.is_empty()).unwrap_or("(none)")
}

fn format_packet_md(payload: &Value) -> String {
    let pf = &payload["prompt_fields"];
    let ms = &payload["mini_spec"];
    let mut lines = vec![
        format!("TASK: {}", pf["TASK"].as_str().unwrap_or("")),
        format!("CỤM: {}", pf["CỤM"].as_str().unwrap_or("")),
        format!("BASE: {}", pf["BASE"].as_str().unwrap_or("")),
        format!("WORKTREE: {}", pf["WORKTREE"].as_str().unwrap_or("")),
        format!("VÙNG FILE: {}", pf["VÙNG FILE"].as_str().unwrap_or("")),
        format!("TEST: {}", pf["TEST"].as_str().unwrap_or("")),
        format!("TRẢ VỀ: {}", pf["TRẢ VỀ"].as_str().unwrap_or("")),
        String::new(), "## Mini-Spec".to_string(),
        format!("- Req: {}", ms_str(&ms["req"])),
        format!("- GIỮ NGUYÊN: {}", ms_str(&ms["giu_nguyen"])),
        format!("- EARS: {}", ms_str(&ms["ears"])),
        format!("- Logic cốt lõi: {}", ms_str(&ms["logic"])),
        format!("- RANH GIỚI: {}", ms_str(&ms["ranh_gioi"])),
        format!("- TỰ KIỂM: {}", ms_str(&ms["tu_kiem"])),
        String::new(), "## Symbol-Spans".to_string(),
    ];
    append_packet_sections(&mut lines, payload);
    lines.join("\n")
}

fn append_packet_sections(lines: &mut Vec<String>, payload: &Value) {
    for sp in payload["symbol_spans"].as_array().into_iter().flatten() {
        match sp["mode"].as_str().unwrap_or("") {
            "read-exact" => lines.push(format!("- {}", sp["directive"].as_str().unwrap_or(""))),
            "new-file" => lines.push(format!("- [NEW FILE] `{}`", sp["path"].as_str().unwrap_or(""))),
            _ => {
                let p = sp["path"].as_str().unwrap_or("");
                let lbl = match sp["symbol"].as_str() {
                    Some(sym) => format!("`{}` :: `{}`", p, sym),
                    None => format!("`{}`", p),
                };
                lines.push(format!("### {} (L{}-L{}, ctx L{}-L{})", lbl, sp["start_line"], sp["end_line"], sp["ctx_start"], sp["ctx_end"]));
                lines.extend(["```".to_string(), sp["content"].as_str().unwrap_or("").to_string(), "```".to_string()]);
            }
        }
    }
    if let Some(refs) = payload["reference_signatures"].as_array().filter(|a| !a.is_empty()) {
        lines.extend([String::new(), "## Reference Signatures".to_string()]);
        for r in refs {
            let p = r["path"].as_str().unwrap_or("");
            for sig in r["signatures"].as_array().into_iter().flatten().filter_map(Value::as_str) {
                lines.push(format!("- `{}`: `{}`", p, sig));
            }
        }
    }
    if let Some(invs) = payload["invariants"].as_array().filter(|a| !a.is_empty()) {
        lines.extend([String::new(), "## Architecture Invariants (docs/kien-truc.md)".to_string()]);
        for inv in invs.iter().filter_map(Value::as_str) {
            lines.push(format!("- {}", inv));
        }
    }
    let fails = payload["blackboard_failures"].as_array().map(Vec::as_slice).unwrap_or(&[]);
    let esc = &payload["escalation_hint"];
    if !fails.is_empty() || !esc.is_null() {
        lines.extend([String::new(), "## Blackboard".to_string()]);
        for f in fails {
            let msg = f["error"].as_str().filter(|s| !s.is_empty()).or_else(|| f["summary"].as_str()).unwrap_or("");
            lines.push(format!("- [{}] {}: {}", f["timestamp"].as_str().unwrap_or(""), f["role"].as_str().unwrap_or(""), msg));
        }
        if !esc.is_null() {
            lines.push(format!("- ESCALATE: {}/{} fails -> use {} ({})", esc["failures"], esc["threshold"], esc["recommended_agent"].as_str().unwrap_or(""), esc["recommended_model"].as_str().unwrap_or("")));
        }
    }
}

fn cmd_packet(project: &Path, task_arg: &str, plan_opt: Option<&str>, format: &str) -> Result<i32, String> {
    let state = read_state_fail_open(project);
    let (slug, plan_path, ban_do) = if let Some(p_arg) = plan_opt {
        let p = if Path::new(p_arg).is_absolute() { PathBuf::from(p_arg) } else { project.join(p_arg) };
        if !p.is_file() { return Err(format!("Plan not found: {}", p.display())); }
        let plan_slug = p.file_stem().and_then(|s| s.to_str()).unwrap_or("default").to_string();
        let slug = match (state.get("plan_file").and_then(Value::as_str), state.get("active_request").and_then(Value::as_str)) {
            (Some(rs), Some(ar)) if !rs.is_empty() && !ar.is_empty() => {
                let abs_s = if Path::new(rs).is_absolute() { PathBuf::from(rs) } else { project.join(rs) };
                if canon_or_abs(&abs_s) == canon_or_abs(&p) { ar.to_string() } else { plan_slug }
            }
            _ => plan_slug,
        };
        let bd = fs::read_to_string(duong_ban_do(project, &slug)).ok().and_then(|s| serde_json::from_str(&s).ok());
        (slug, p, bd)
    } else {
        load_context(project, false)?
    };
    let tasks = doc_plan(&plan_path)?;
    if tasks.is_empty() { return Err(format!("The plan holds no readable task: {}", plan_path.display())); }
    let task = tasks.iter().find(|t| t.ma == task_arg).or_else(|| tasks.iter().find(|t| t.ma.eq_ignore_ascii_case(task_arg)))
        .ok_or_else(|| format!("Task {} not found in plan: {}", task_arg, plan_path.display()))?;
    let payload = build_packet_payload(project, &slug, task, &tasks, ban_do.as_ref())?;
    log_team(&format!("packet {} → files={} refs={} format={}", task.ma, task.vung_file.len(), task.tham_chieu.len(), format));
    if format == "json" {
        println!("{}", serde_json::to_string_pretty(&payload).map_err(|e| e.to_string())?);
    } else {
        println!("{}", format_packet_md(&payload));
    }
    Ok(0)
}

fn build_packet_payload(
    project: &Path,
    slug: &str,
    task: &Task,
    tasks: &[Task],
    ban_do: Option<&Value>,
) -> Result<Value, String> {
    let wt_dir = if task.worktree_required {
        active_worktree_dir(project, slug, &task.ma)?.to_string_lossy().into_owned()
    } else {
        "(no_worktree — root cwd, write ONLY artifact shards)".to_string()
    };
    let base_branch = integration_branch(project, slug)?;
    let files_str = if task.vung_file.is_empty() { "(none declared)".to_string() } else { task.vung_file.join(", ") };
    let board = blackboard_read_val(project, slug);
    let mut fails: Vec<Value> = board["entries"]
        .as_array()
        .into_iter()
        .flatten()
        .filter(|e| {
            e["task_id"].as_str().is_some_and(|t| t.eq_ignore_ascii_case(&task.ma))
                && matches!(e["status"].as_str().map(str::to_lowercase).as_deref(), Some("failed" | "blocked"))
        })
        .cloned()
        .collect();
    if fails.len() > 3 { fails = fails.split_off(fails.len() - 3); }
    Ok(json!({
        "task_id": task.ma, "worktree_required": task.worktree_required,
        "prompt_fields": {
            "TASK": format!("{} — {}", task.ma, task.text.first().map(String::as_str).unwrap_or("")),
            "CỤM": packet_wave_info(task, tasks, ban_do),
            "BASE": base_branch, "WORKTREE": wt_dir,
            "VÙNG FILE": format!("{} — DO NOT edit files outside this list", files_str),
            "TEST": lay_lenh_test(task).unwrap_or_else(|| "(none declared)".to_string()),
            "TRẢ VỀ": "exact 7-line format (TASK/STATUS/FILES/TEST/BRANCH/MERGE-READY/TICK-READY/NOTES, <= 1,500 chars)",
        },
        "mini_spec": extract_mini_spec(task),
        "blackboard_failures": fails,
        "escalation_hint": suggest_escalation(project, slug, &task.ma),
        "vung_file": task.vung_file, "tham_chieu": task.tham_chieu, "sinh_ra": task.sinh_ra,
        "symbol_spans": render_target_spans(project, task),
        "reference_signatures": extract_ref_signatures(project, task),
        "invariants": read_kien_truc_invariants(project, task),
    }))
}

// ---------------------------------------------------------------------------
// validate-handoff
// ---------------------------------------------------------------------------

fn parse_bool_flag(raw: &str) -> Option<bool> {
    match raw.trim().to_ascii_lowercase().as_str() {
        "yes" | "true" | "1" | "co" | "ready" => Some(true),
        "no" | "false" | "0" | "khong" | "none" => Some(false),
        _ => None,
    }
}

fn normalize_handoff_map(mut data: Map<String, Value>) -> Map<String, Value> {
    if !data.contains_key("files") {
        if let Some(mf) = data.remove("modified_files") { data.insert("files".to_string(), mf); }
    }
    if !data.contains_key("notes") {
        if let Some(sm) = data.remove("summary") { data.insert("notes".to_string(), sm); }
    }
    if !data.contains_key("test_result") {
        let cmd = data.remove("test_command").and_then(|v| v.as_str().map(str::to_string)).unwrap_or_default();
        let verdict = data.get("test_verdict").and_then(Value::as_str).unwrap_or("").trim().to_string();
        if !cmd.trim().is_empty() || !verdict.is_empty() {
            let joined = format!("{} -> {}", cmd.trim(), verdict).trim_matches([' ', '-', '>']).to_string();
            data.insert("test_result".to_string(), Value::String(joined));
        }
    }
    if let Some(st) = data.get("status").and_then(Value::as_str).map(|s| s.trim().to_lowercase()) {
        data.insert("status".to_string(), Value::String(st));
    }
    data
}

fn apply_handoff_kv(out: &mut Map<String, Value>, key: &str, val: &str) {
    let k = key.trim().to_ascii_uppercase().replace('_', "-");
    let v = val.trim();
    match k.as_str() {
        "TASK" | "TASK-ID" => { out.insert("task_id".to_string(), json!(v)); }
        "STATUS" => { out.insert("status".to_string(), json!(v.to_lowercase())); }
        "FILES" => {
            let items: Vec<&str> = v.split(',').map(str::trim).filter(|s| !s.is_empty()).collect();
            let arr = if items == ["(none)"] { Vec::new() } else { items.into_iter().map(|s| json!(s)).collect() };
            out.insert("files".to_string(), Value::Array(arr));
        }
        "TEST" | "TEST-RESULT" => { out.insert("test_result".to_string(), json!(v)); }
        "BRANCH" => {
            let mut segs = v.split('|').map(str::trim);
            if let Some(b) = segs.next() { out.insert("branch".to_string(), json!(b)); }
            for seg in segs {
                if let Some((sk, sv)) = seg.split_once(':') { apply_handoff_kv(out, sk, sv); }
            }
        }
        "MERGE-READY" => { out.insert("merge_ready".to_string(), parse_bool_flag(v).map(Value::Bool).unwrap_or_else(|| json!(v))); }
        "TICK-READY" => { out.insert("tick_ready".to_string(), parse_bool_flag(v).map(Value::Bool).unwrap_or_else(|| json!(v))); }
        "WORKTREE-REQUIRED" => { out.insert("worktree_required".to_string(), parse_bool_flag(v).map(Value::Bool).unwrap_or_else(|| json!(v))); }
        "NOTES" => { out.insert("notes".to_string(), json!(v)); }
        "BLOCKER" => { out.insert("blocker".to_string(), json!(v)); }
        "ROLE" | "MODEL" | "EFFORT" => { out.insert(k.to_lowercase(), json!(v)); }
        _ => {}
    }
}

fn parse_handoff_from_text(raw: &str) -> Map<String, Value> {
    if raw.trim().is_empty() { return Map::new(); }
    static JSON_FENCE_RE: OnceLock<Regex> = OnceLock::new();
    let fence_re = re_slot(&JSON_FENCE_RE, r"(?s)```(?:json)?\s*(\{.*?\})\s*```");
    let mut cands = Vec::new();
    if let Some(cap) = fence_re.captures(raw) { cands.push(cap[1].to_string()); }
    cands.push(raw.trim().to_string());
    for blob in cands {
        if blob.starts_with('{') {
            if let Ok(Value::Object(obj)) = serde_json::from_str::<Value>(&blob) {
                return normalize_handoff_map(obj);
            }
        }
    }
    let mut out = Map::new();
    let mut last_key = String::new();
    for line in raw.lines() {
        if let Some((k_raw, val)) = line.split_once(':') {
            let k = k_raw.trim().to_ascii_uppercase().replace('_', "-");
            if matches!(k.as_str(), "TASK" | "TASK-ID" | "STATUS" | "FILES" | "TEST" | "TEST-RESULT" | "BRANCH" | "MERGE-READY" | "TICK-READY" | "WORKTREE-REQUIRED" | "NOTES" | "BLOCKER" | "ROLE" | "MODEL" | "EFFORT") {
                last_key = k.clone();
                apply_handoff_kv(&mut out, &k, val);
                continue;
            }
        }
        if last_key == "NOTES" && !line.trim().is_empty() {
            let prev = out.get("notes").and_then(Value::as_str).unwrap_or("");
            let merged = format!("{}\n{}", prev, line.trim()).trim().to_string();
            out.insert("notes".to_string(), Value::String(merged));
        }
    }
    out
}

fn validate_handoff_map(payload: &Map<String, Value>) -> Vec<String> {
    let required = ["task_id", "status", "files", "test_result", "branch", "merge_ready", "tick_ready", "notes"];
    let allowed_props = ["task_id", "status", "files", "test_result", "branch", "merge_ready", "tick_ready", "notes", "test_verdict", "blocker", "role", "model", "effort", "elapsed_s", "worktree_required"];
    let mut errs: Vec<String> = required.iter().filter(|k| !payload.contains_key(**k)).map(|k| format!("missing required field: {}", k)).collect();
    for k in payload.keys() {
        if !allowed_props.contains(&k.as_str()) { errs.push(format!("unknown field: {}", k)); }
    }
    for (k, non_empty) in [("task_id", true), ("status", true), ("test_result", true), ("branch", false), ("notes", false), ("blocker", false), ("role", false), ("model", false), ("effort", false)] {
        if let Some(v) = payload.get(k) {
            let ok = v.as_str().is_some_and(|s| !non_empty || !s.trim().is_empty());
            if !ok { errs.push(if non_empty { format!("field '{}' must be a non-empty string", k) } else { format!("field '{}' must be a string", k) }); }
        }
    }
    if let Some(f) = payload.get("files") {
        if !f.as_array().is_some_and(|a| a.iter().all(Value::is_string)) { errs.push("field 'files' must be a list of strings".to_string()); }
    }
    for bk in ["merge_ready", "tick_ready", "worktree_required"] {
        if let Some(v) = payload.get(bk) { if !v.is_boolean() { errs.push(format!("field '{}' must be a boolean", bk)); } }
    }
    if let Some(ev) = payload.get("elapsed_s") {
        if !ev.as_f64().is_some_and(|n| n >= 0.0) { errs.push("field 'elapsed_s' must be a non-negative number".to_string()); }
    }
    if let Some(st) = payload.get("status").and_then(Value::as_str) {
        if !matches!(st, "done" | "completed" | "failed" | "blocked") { errs.push(format!("invalid status '{}'; allowed: blocked, completed, done, failed", st)); }
    }
    if let Some(n) = payload.get("notes").and_then(Value::as_str) { if n.chars().count() > HANDOFF_MAX_NOTES { errs.push(format!("notes length {} exceeds maxLength {}", n.chars().count(), HANDOFF_MAX_NOTES)); } }
    if let Some(b) = payload.get("blocker").and_then(Value::as_str) { if b.chars().count() > 500 { errs.push(format!("blocker length {} exceeds maxLength 500", b.chars().count())); } }
    errs
}

fn cmd_validate_handoff(file_opt: Option<&str>, text_opt: Option<&str>, json_out: bool) -> Result<i32, String> {
    let raw = if let Some(fp) = file_opt {
        if !Path::new(fp).is_file() { return Err(format!("Handoff file not found: {}", fp)); }
        String::from_utf8_lossy(&fs::read(fp).map_err(|e| format!("Cannot read handoff file {}: {}", fp, e))?).into_owned()
    } else if let Some(txt) = text_opt {
        txt.to_string()
    } else {
        let mut buf = String::new();
        let _ = io::stdin().read_to_string(&mut buf);
        buf
    };
    let payload = parse_handoff_from_text(&raw);
    let errs = validate_handoff_map(&payload);
    let ok = errs.is_empty();
    if json_out {
        println!("{}", serde_json::to_string_pretty(&json!({"ok": ok, "errors": errs, "payload": Value::Object(payload)})).map_err(|e| e.to_string())?);
    } else if ok {
        println!("VALID handoff for {} ({})", payload.get("task_id").and_then(Value::as_str).unwrap_or(""), payload.get("status").and_then(Value::as_str).unwrap_or(""));
    } else {
        for e in &errs { eprintln!("INVALID handoff: {}", e); }
    }
    Ok(if ok { 0 } else { 1 })
}

// ---------------------------------------------------------------------------
// Blackboard & Evidence
// ---------------------------------------------------------------------------

fn active_slug_or_default(project: &Path, slug: Option<&str>) -> String {
    if let Some(s) = slug.filter(|s| !s.is_empty()) {
        return s.to_string();
    }
    read_state_fail_open(project)
        .get("active_request")
        .and_then(Value::as_str)
        .filter(|s| !s.is_empty())
        .unwrap_or("default")
        .to_string()
}

fn blackboard_path(project: &Path, slug: &str) -> PathBuf {
    project.join(".tdq-runtime").join("blackboard").join(format!("{}.json", slug))
}

fn blackboard_read_val(project: &Path, slug: &str) -> Value {
    let path = blackboard_path(project, slug);
    if !path.is_file() {
        return json!({"slug": slug, "entries": [], "updated_at": ""});
    }
    match fs::read_to_string(&path).ok().and_then(|s| serde_json::from_str::<Value>(&s).ok()) {
        Some(v) if v.is_object() && v.get("entries").is_some_and(Value::is_array) => v,
        _ => {
            log_team(&format!("WARN invalid blackboard format in {}", path.display()));
            json!({"slug": slug, "entries": [], "updated_at": "", "corrupt": true})
        }
    }
}

fn cmd_blackboard(project: &Path, action: &str, flags: &HashMap<String, String>, json_out: bool) -> Result<i32, String> {
    let slug = active_slug_or_default(project, flags.get("slug").map(String::as_str));
    if action == "record" {
        let task = flags.get("task").filter(|s| !s.is_empty()).ok_or_else(|| "blackboard record requires --task and --status".to_string())?;
        let status = flags.get("status").filter(|s| !s.is_empty()).ok_or_else(|| "blackboard record requires --task and --status".to_string())?;
        let ts = worktree_registry::now_iso_naive();
        let entry = json!({
            "task_id": task, "role": flags.get("role").filter(|s| !s.is_empty()).map(String::as_str).unwrap_or("unknown"),
            "status": status,
            "summary": flags.get("summary").map(|s| s.chars().take(500).collect::<String>()).unwrap_or_default(),
            "error": flags.get("error").map(|s| s.chars().take(500).collect::<String>()).unwrap_or_default(),
            "root_cause": "", "files": [],
            "model": flags.get("model").cloned().unwrap_or_default(), "test_command": "", "timestamp": ts,
        });
        let path = blackboard_path(project, &slug);
        let _guard = acquire_sidecar_lock(&path, Duration::from_millis(5000))?;
        let mut board = blackboard_read_val(project, &slug);
        if let Some(obj) = board.as_object_mut() {
            obj.remove("corrupt");
            if let Some(a) = obj.entry("entries").or_insert_with(|| json!([])).as_array_mut() {
                a.push(entry.clone());
            }
            obj.insert("updated_at".to_string(), json!(ts));
        }
        let body = format!("{}\n", serde_json::to_string_pretty(&board).map_err(|e| e.to_string())?);
        atomic_write_file(&path, body.as_bytes()).map_err(|e| e.to_string())?;
        log_team(&format!("blackboard record slug={} task={} status={}", slug, task, status));
        println!("{}", serde_json::to_string_pretty(&entry).map_err(|e| e.to_string())?);
        return Ok(0);
    }
    if action == "clear" {
        let path = blackboard_path(project, &slug);
        if path.is_file() { let _ = fs::remove_file(&path); }
        println!("Cleared blackboard: {}", path.display());
        return Ok(0);
    }
    let mut board = blackboard_read_val(project, &slug);
    if let Some(t) = flags.get("task").filter(|s| !s.is_empty()) {
        if let Some(arr) = board.get_mut("entries").and_then(Value::as_array_mut) {
            arr.retain(|e| e.get("task_id").and_then(Value::as_str).is_some_and(|v| v.eq_ignore_ascii_case(t)));
        }
    }
    if json_out {
        println!("{}", serde_json::to_string_pretty(&board).map_err(|e| e.to_string())?);
    } else {
        let entries = board["entries"].as_array().map(Vec::as_slice).unwrap_or(&[]);
        println!("Blackboard {}: {} entry(ies)", slug, entries.len());
        for e in entries {
            let msg = e["error"].as_str().filter(|s| !s.is_empty()).or_else(|| e["summary"].as_str()).unwrap_or("");
            println!("- {} [{}] ({}): {}", e["task_id"].as_str().unwrap_or(""), e["status"].as_str().unwrap_or(""), e["role"].as_str().unwrap_or(""), msg);
        }
    }
    Ok(0)
}

fn evidence_dir(project: &Path, slug: &str) -> Result<PathBuf, String> {
    let clean = slug.trim();
    let ok = !clean.is_empty() && !clean.contains("..") && clean.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-'));
    if !ok { return Err(format!("Invalid request slug for evidence store: {:?}", slug)); }
    Ok(project.join("docs").join("tdq").join("artifacts").join(clean))
}

fn read_text_arg(inline: Option<&str>, file_opt: Option<&str>, label: &str) -> Result<String, String> {
    if let Some(fp) = file_opt.filter(|s| !s.is_empty()) {
        if !Path::new(fp).is_file() { return Err(format!("{} file not found: {}", label, fp)); }
        return Ok(String::from_utf8_lossy(&fs::read(fp).map_err(|e| e.to_string())?).trim().to_string());
    }
    Ok(inline.unwrap_or("").trim().to_string())
}

fn read_jsonl_rows(path: &Path) -> Result<Vec<Value>, String> {
    if !path.is_file() { return Ok(Vec::new()); }
    let txt = String::from_utf8_lossy(&fs::read(path).map_err(|e| e.to_string())?).into_owned();
    let mut rows = Vec::new();
    for line in txt.lines() {
        let s = line.trim();
        if !s.is_empty() { rows.push(serde_json::from_str::<Value>(s).map_err(|e| e.to_string())?); }
    }
    Ok(rows)
}

fn md_cell(v: &Value) -> String {
    v.as_str().unwrap_or("").replace('|', "\\|").replace(['\r', '\n'], " ").trim().to_string()
}

fn evidence_render_to(project: &Path, slug: &str, out_opt: Option<&str>, lock_first: bool) -> Result<PathBuf, String> {
    let ev_dir = evidence_dir(project, slug)?;
    let ev_path = ev_dir.join("evidence.jsonl");
    let md_path = out_opt.map(PathBuf::from).unwrap_or_else(|| ev_dir.join("evidence-log.md"));
    let rows = if lock_first {
        let _g = acquire_sidecar_lock(&ev_path, Duration::from_millis(5000))?;
        read_jsonl_rows(&ev_path)?
    } else {
        read_jsonl_rows(&ev_path)?
    };
    let mut ordered = rows;
    ordered.sort_by(|a, b| {
        (a["shard"].as_str().unwrap_or(""), a["id"].as_str().unwrap_or(""))
            .cmp(&(b["shard"].as_str().unwrap_or(""), b["id"].as_str().unwrap_or("")))
    });
    let mut lines = vec![
        format!("# Evidence Log — {}", slug), String::new(),
        "| # | ID | Shard | Claim | Source | Confidence |".to_string(),
        "|---|---|---|---|---|---|".to_string(),
    ];
    for (i, r) in ordered.iter().enumerate() {
        let sh = md_cell(&r["shard"]);
        lines.push(format!(
            "| {} | `{}` | `{}` | {} | `{}` | `{}` |",
            i + 1, r["id"].as_str().unwrap_or(""), if sh.is_empty() { "-" } else { &sh },
            md_cell(&r["claim"]), md_cell(&r["source"]), md_cell(&r["confidence"])
        ));
    }
    let body = format!("{}\n", lines.join("\n"));
    atomic_write_file(&md_path, body.as_bytes()).map_err(|e| e.to_string())?;
    log_team(&format!("evidence render slug={} rows={}", slug, ordered.len()));
    Ok(md_path)
}

fn evidence_add_action(project: &Path, slug: &str, flags: &HashMap<String, String>, json_out: bool) -> Result<i32, String> {
    let ev_dir = evidence_dir(project, slug)?;
    let claim = read_text_arg(flags.get("claim").map(String::as_str), flags.get("claim-file").map(String::as_str), "--claim-file")?;
    let excerpt = read_text_arg(flags.get("excerpt").map(String::as_str), flags.get("excerpt-file").map(String::as_str), "--excerpt-file")?;
    let source = flags.get("source").map(|s| s.trim()).unwrap_or("");
    if claim.is_empty() || source.is_empty() {
        return Err("evidence add requires non-empty claim (--claim/--claim-file) and --source".to_string());
    }
    let shard: String = flags.get("shard").map(|s| s.trim()).unwrap_or("").chars().map(|c| if c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-') { c } else { '_' }).collect();
    let target = ev_dir.join(if shard.is_empty() { "evidence.jsonl".to_string() } else { format!("{}.ev.jsonl", shard) });
    fs::create_dir_all(&ev_dir).map_err(|e| e.to_string())?;
    let digest = format!("{:x}", Sha256::digest(format!("{}|{}|{}", shard, source, claim).as_bytes()))[..12].to_string();
    let row = json!({
        "id": digest, "ts": worktree_registry::now_iso_naive(), "shard": shard,
        "role": flags.get("role").filter(|s| !s.is_empty()).map(String::as_str).unwrap_or("unknown"),
        "claim": claim, "source": source, "excerpt": excerpt,
        "confidence": flags.get("confidence").filter(|s| !s.is_empty()).map(String::as_str).unwrap_or("medium"),
        "status": flags.get("status").filter(|s| !s.is_empty()).map(String::as_str).unwrap_or("confirmed"),
    });
    {
        let _g = acquire_sidecar_lock(&target, Duration::from_millis(5000))?;
        let mut f = OpenOptions::new().create(true).append(true).open(&target).map_err(|e| e.to_string())?;
        writeln!(f, "{}", serde_json::to_string(&row).map_err(|e| e.to_string())?).map_err(|e| e.to_string())?;
        f.flush().map_err(|e| e.to_string())?;
    }
    log_team(&format!("evidence add slug={} shard={} id={}", slug, if shard.is_empty() { "main" } else { &shard }, digest));
    println!("{}", if json_out { serde_json::to_string(&row).unwrap_or_default() } else { format!("Evidence added: {}", digest) });
    Ok(0)
}

fn evidence_merge_action(project: &Path, slug: &str, json_out: bool) -> Result<i32, String> {
    let ev_dir = evidence_dir(project, slug)?;
    let ev_path = ev_dir.join("evidence.jsonl");
    fs::create_dir_all(&ev_dir).map_err(|e| e.to_string())?;
    let (merged, shard_cnt) = {
        let _g = acquire_sidecar_lock(&ev_path, Duration::from_millis(5000))?;
        let mut shards: Vec<PathBuf> = fs::read_dir(&ev_dir).map_err(|e| e.to_string())?.flatten().map(|e| e.path())
            .filter(|p| p.file_name().and_then(|s| s.to_str()).is_some_and(|n| n.ends_with(".ev.jsonl"))).collect();
        shards.sort();
        let mut seen = HashSet::new();
        let mut merged = Vec::new();
        for src in std::iter::once(ev_path.clone()).chain(shards.iter().cloned()) {
            for row in read_jsonl_rows(&src)? {
                let key = row.get("id").and_then(Value::as_str).map(str::to_string)
                    .unwrap_or_else(|| format!("{}|{}", row["claim"].as_str().unwrap_or(""), row["source"].as_str().unwrap_or("")));
                if seen.insert(key) { merged.push(row); }
            }
        }
        let body: String = merged.iter().map(|r| format!("{}\n", serde_json::to_string(r).unwrap_or_default())).collect();
        atomic_write_file(&ev_path, body.as_bytes()).map_err(|e| e.to_string())?;
        (merged, shards.len())
    };
    let md_path = evidence_render_to(project, slug, None, true)?;
    log_team(&format!("evidence merge slug={} count={} shards={}", slug, merged.len(), shard_cnt));
    println!("{}", if json_out {
        serde_json::to_string(&json!({"slug": slug, "count": merged.len(), "md_path": md_path})).unwrap_or_default()
    } else {
        format!("Evidence merged: {} row(s) -> {}", merged.len(), md_path.display())
    });
    Ok(0)
}

fn cmd_evidence(project: &Path, action: &str, flags: &HashMap<String, String>, json_out: bool) -> Result<i32, String> {
    let slug = active_slug_or_default(project, flags.get("slug").map(String::as_str));
    if action == "add" {
        return evidence_add_action(project, &slug, flags, json_out);
    }
    if action == "merge" {
        return evidence_merge_action(project, &slug, json_out);
    }
    let md_path = evidence_render_to(project, &slug, flags.get("out").map(String::as_str), true)?;
    println!("{}", if json_out {
        serde_json::to_string(&json!({"slug": slug, "md_path": md_path})).unwrap_or_default()
    } else {
        format!("Rendered: {}", md_path.display())
    });
    Ok(0)
}

// ---------------------------------------------------------------------------
// CLI parsing & entry point
// ---------------------------------------------------------------------------

fn print_help() {
    println!(
        "usage: tdq_team.py [-h] {{assign,audit,wave,open,check,merge,sweep,clean,resolve,packet,validate-handoff,blackboard,evidence}} ...\n\n\
        Team-mode orchestration: the leader assigns, sub-agents run in parallel.\n\n\
        positional arguments:\n  \
        {{assign,audit,wave,open,check,merge,sweep,clean,resolve,packet,validate-handoff,blackboard,evidence}}\n    \
        assign              read the whole plan, write the assignment map\n    \
        audit               audit the map: a kept task must cite 1 closed reason\n    \
        wave                print the next wave, minus the locked file areas\n    \
        open                create a branch + worktree for one task\n    \
        check               probe for conflicts with the integration branch, repo untouched\n    \
        merge               merge the task's branch into the integration branch\n    \
        sweep               sweep every worktree of every request: age, size, clean, merged\n    \
        clean               remove the request's worktrees and prune\n    \
        resolve             show every stuck file with both sides, changing nothing\n    \
        packet              build a self-contained task dispatch packet\n    \
        validate-handoff    validate a handoff JSON or 7-line digest against the handoff contract\n    \
        blackboard          read or record shared runtime diagnostics in .tdq-runtime/blackboard\n    \
        evidence            add, merge, or render investigation evidence shards under docs/tdq/artifacts/<slug>/\n\n\
        options:\n  -h, --help            show this help message and exit"
    );
}

struct ParsedCliArgs {
    pos: Vec<String>,
    vals: HashMap<String, String>,
    bools: HashSet<String>,
}

fn parse_flags_and_pos(args: &[String]) -> Result<ParsedCliArgs, String> {
    let mut pos = Vec::new();
    let mut vals = HashMap::new();
    let mut bools = HashSet::new();
    let mut i = 0usize;
    while i < args.len() {
        let a = &args[i];
        if matches!(
            a.as_str(),
            "--json" | "--clean" | "--don" | "--force-clean" | "--don-manh" | "--reuse" | "-h" | "--help"
        ) {
            bools.insert(a.clone());
            i += 1;
        } else if let Some(rest) = a.strip_prefix("--") {
            if let Some((k, v)) = rest.split_once('=') {
                vals.insert(k.to_string(), v.to_string());
                i += 1;
            } else {
                let v = args.get(i + 1).ok_or_else(|| format!("argument --{}: expected one argument", rest))?;
                vals.insert(rest.to_string(), v.clone());
                i += 2;
            }
        } else {
            pos.push(a.clone());
            i += 1;
        }
    }
    Ok(ParsedCliArgs { pos, vals, bools })
}

fn validate_allowed_flags(cmd: &str, vals: &HashMap<String, String>, bools: &HashSet<String>) -> Result<(), String> {
    let allowed_vals: &[&str] = match cmd {
        "packet" => &["plan", "format"],
        "validate-handoff" => &["file", "text"],
        "blackboard" => &["slug", "task", "status", "summary", "role", "model", "error"],
        "evidence" => &["slug", "shard", "claim", "claim-file", "source", "excerpt", "excerpt-file", "confidence", "role", "status", "out"],
        _ => &[],
    };
    let allowed_bools: &[&str] = match cmd {
        "sweep" => &["--clean", "--don", "--force-clean", "--don-manh"],
        "open" | "merge" | "clean" => &["--reuse"],
        "validate-handoff" | "blackboard" | "evidence" => &["--json"],
        _ => &[],
    };
    for k in vals.keys() {
        if !allowed_vals.contains(&k.as_str()) { return Err(format!("unrecognized arguments: --{}", k)); }
    }
    for b in bools {
        if !allowed_bools.contains(&b.as_str()) { return Err(format!("unrecognized arguments: {}", b)); }
    }
    Ok(())
}

fn dispatch_parsed_cmd(project: &Path, cmd: &str, pos: &[String], vals: &HashMap<String, String>, bools: &HashSet<String>) -> Result<i32, String> {
    match cmd {
        "assign" => cmd_assign(project),
        "audit" => cmd_audit(project),
        "wave" => cmd_wave(project),
        "open" => cmd_open_with(project, pos.first().ok_or("missing task")?.as_str(), bools.contains("--reuse")),
        "check" => cmd_check(project, pos.first().ok_or("missing task")?.as_str()),
        "merge" => cmd_merge_with(project, pos.first().ok_or("missing task")?.as_str(), bools.contains("--reuse")),
        "resolve" => cmd_resolve(project, pos.first().ok_or("missing task")?.as_str()),
        "clean" => cmd_clean(project, pos.first().map(String::as_str)),
        "sweep" => cmd_sweep(
            project,
            bools.contains("--clean") || bools.contains("--don"),
            bools.contains("--force-clean") || bools.contains("--don-manh"),
        ),
        "packet" => {
            let fmt = vals.get("format").map(String::as_str).unwrap_or("md");
            if !matches!(fmt, "md" | "json") { return Err(format!("invalid --format '{}'", fmt)); }
            cmd_packet(project, pos.first().ok_or("missing task")?.as_str(), vals.get("plan").map(String::as_str), fmt)
        }
        "validate-handoff" => cmd_validate_handoff(vals.get("file").map(String::as_str), vals.get("text").map(String::as_str), bools.contains("--json")),
        "blackboard" => {
            let action = pos.first().map(String::as_str).unwrap_or("read");
            if !matches!(action, "read" | "record" | "clear") { return Err(format!("invalid action '{}'", action)); }
            cmd_blackboard(project, action, vals, bools.contains("--json"))
        }
        "evidence" => {
            let action = pos.first().map(String::as_str).ok_or("missing evidence action")?;
            if !matches!(action, "add" | "merge" | "render") { return Err(format!("invalid action '{}'", action)); }
            cmd_evidence(project, action, vals, bools.contains("--json"))
        }
        _ => Err(format!("unknown command '{}'", cmd)),
    }
}

/// Execute `tdq team ...`.
pub fn run_team_cmd(args: &[String], default_root: &Path) -> i32 {
    let Some(first) = args.first().map(String::as_str) else {
        eprintln!("Missing sub-command. Available: assign · audit · wave · open · check · merge · sweep · clean · resolve · packet · validate-handoff · blackboard · evidence");
        return 2;
    };
    if first == "-h" || first == "--help" {
        print_help();
        return 0;
    }
    let Some(cmd) = canonical_subcmd(first) else {
        eprintln!("tdq_team.py: error: argument lenh: invalid choice: '{}'", first);
        return 2;
    };
    let rest = &args[1..];
    if rest.iter().any(|a| a == "-h" || a == "--help") {
        println!("usage: tdq_team.py {} [-h]", cmd);
        return 0;
    }
    let parsed = match parse_flags_and_pos(rest) {
        Ok(p) => p,
        Err(e) => { eprintln!("{}", e); return 2; }
    };
    if let Err(e) = validate_allowed_flags(cmd, &parsed.vals, &parsed.bools) {
        eprintln!("{}", e);
        return 2;
    }
    if matches!(cmd, "open" | "check" | "merge" | "resolve" | "packet" | "evidence") && parsed.pos.is_empty() {
        eprintln!("tdq_team.py {}: error: missing required positional argument", cmd);
        return 2;
    }
    let project = resolve_cli_cwd(None, default_root);
    log_team(&format!("{} · project={}", cmd, project.display()));
    match dispatch_parsed_cmd(&project, cmd, &parsed.pos, &parsed.vals, &parsed.bools) {
        Ok(rc) => rc,
        Err(e) => { eprintln!("{}", e); 1 }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_forbidden_branch_names_rejected_before_git() {
        assert!(reject_forbidden_name("gemini/bad").is_err());
        assert!(reject_forbidden_name("Gemini/feature").is_err());
        assert!(reject_forbidden_name("claude-test").is_err());
        assert!(reject_forbidden_name("antigravity_wt").is_err());
        assert!(reject_forbidden_name("codex/x").is_err());
        assert!(reject_forbidden_name("tdq/slug/t1.1").is_ok());
    }

    #[test]
    fn test_help_omits_vietnamese_aliases_and_unknown_exits_2() {
        let tmp = env::temp_dir();
        assert_eq!(run_team_cmd(&["--help".to_string()], &tmp), 0);
        assert_eq!(run_team_cmd(&[], &tmp), 2);
        assert_eq!(run_team_cmd(&["unknown-cmd".to_string()], &tmp), 2);
        assert_eq!(run_team_cmd(&["hop".to_string(), "--help".to_string()], &tmp), 0);
        assert_eq!(run_team_cmd(&["check".to_string(), "gemini/bad".to_string()], &tmp), 1);
    }

    #[test]
    fn test_p0_doc_only_filter_cap6_and_symbol_tcas() {
        assert!(is_doc_only_luat_path("skills/tdq-deep/SKILL.md"));
        assert!(is_doc_only_luat_path("plugins\\tdq-workflow-agy\\skills\\note.txt"));
        assert!(!is_doc_only_luat_path("hooks/notes.md"));
        assert!(!is_doc_only_luat_path("plugins/tdq-workflow-agy/hooks/notes.md"));
        assert!(!is_doc_only_luat_path("plugins/tdq-workflow-agy/hooks/a.txt"));
        assert!(!is_doc_only_luat_path("plugins/tdq-workflow-agy/rules/AGENTS.md"));
        assert!(!is_doc_only_luat_path("docs/../hooks/foo.md"));
        assert!(!is_doc_only_luat_path("../escape.md"));
        assert!(!is_doc_only_luat_path(" hooks/foo.md"));
        assert!(!is_doc_only_luat_path("AGENTS.md"));
        assert!(!is_doc_only_luat_path("agents.md"));
        assert!(!is_doc_only_luat_path("claude.md"));
        assert!(!is_doc_only_luat_path("hooks.json"));
        assert!(!is_doc_only_luat_path("rules/CLAUDE.md"));
        assert!(!is_doc_only_luat_path("skills/tdq-deep/script.py"));

        for bypass in [
            "plugins/tdq-workflow-agy/hooks/a.txt",
            "plugins/tdq-workflow-agy/hooks/evil.py",
            "plugins/tdq-workflow-agy/rules/AGENTS.md",
            "plugins/tdq-workflow-agy/skills/s.py",
            "docs/../hooks/foo.md",
            "docs/../AGENTS.md",
            "../escape.md",
            "Hooks/foo.md",
            "agents.md",
            "claude.md",
            "hooks.json",
            "./hooks/foo.md",
            "hooks\\foo.md",
            " hooks/foo.md",
            "skills\\s.py",
        ] {
            let mut bad_t = Task::new("T1.9".into(), ' ', "P1".into(), "bypass".into());
            bad_t.vung_file = vec![bypass.into()];
            assert_eq!(quyet_dinh_task_with(&bad_t, &[], false, true), ("tu_lam", "file-luat"), "bypass: {}", bypass);
        }

        let mut doc_task = Task::new("T1.1".into(), ' ', "P1".into(), "edit docs".into());
        doc_task.vung_file = vec!["skills/a.md".into(), "rules/b.txt".into()];
        assert_eq!(quyet_dinh_task_with(&doc_task, &[], false, true), ("giao", ""));
        assert_eq!(quyet_dinh_task_with(&doc_task, &[], false, false), ("tu_lam", "file-luat"));

        let mut mixed_task = doc_task.clone();
        mixed_task.vung_file.push("hooks/guard.md".into());
        assert_eq!(quyet_dinh_task_with(&mixed_task, &[], false, true), ("tu_lam", "file-luat"));

        let tmp = env::temp_dir().join(format!("tdq_team_p0_rs_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(&tmp).unwrap();
        fs::write(tmp.join("producer.py"), "def value():\n    return 1\ndef helper():\n    return 2\n").unwrap();
        fs::write(tmp.join("consumer.py"), "from producer import value\n\ndef read():\n    return value()\n").unwrap();
        let mut t_prod = Task::new("T1.1".into(), ' ', "P1".into(), "change helper".into());
        t_prod.vung_file = vec!["producer.py".into()];
        t_prod.text.push("  - CONTRACT-DELTA: `helper()` internal change".into());
        let mut t_cons = Task::new("T1.2".into(), ' ', "P1".into(), "read value".into());
        t_cons.vung_file = vec!["consumer.py".into()];

        assert!(detect_tcas_collision_tasks(&t_prod, &t_cons, &tmp, "symbol").is_none());
        assert!(detect_tcas_collision_tasks(&t_prod, &t_cons, &tmp, "import").is_some());

        t_prod.text.push("  - CONTRACT-DELTA: `value()` signature".into());
        assert!(detect_tcas_collision_tasks(&t_prod, &t_cons, &tmp, "symbol").is_some());

        let mut t_undeclared = Task::new("T1.3".into(), ' ', "P1".into(), "edit producer".into());
        t_undeclared.vung_file = vec!["producer.py".into()];
        assert!(detect_tcas_collision_tasks(&t_undeclared, &t_cons, &tmp, "symbol").is_some());

        t_undeclared.text.push("  - CONTRACT-DELTA: None".into());
        assert!(detect_tcas_collision_tasks(&t_undeclared, &t_cons, &tmp, "symbol").is_none());
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_cmd_wave_defaults_cap6_and_honors_env_override() {
        let prev = env::var_os("TDQ_MAX_PARALLEL_BRANCHES");
        env::remove_var("TDQ_MAX_PARALLEL_BRANCHES");
        let tmp = env::temp_dir().join(format!("tdq_wave_cap6_rs_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs/tdq/plan")).unwrap();
        let slug = "2026-12-04-wave-rs";
        let state_val = json!({
            "active_request": slug,
            "lane": "full",
            "phase": "implement",
            "plan_file": format!("docs/tdq/plan/{}.md", slug)
        });
        fs::write(tmp.join("docs/tdq/state.json"), state_val.to_string()).unwrap();
        let mut plan = String::from("# PLAN — wave cap6\n\n## P1 — par\n");
        for i in 1..=8 {
            plan.push_str(&format!(
                "- [ ] **T1.{}** (e5m) task {} — Test: `echo ok`\n  - Chạm: `src/f{}.py`\n",
                i, i, i
            ));
        }
        fs::write(tmp.join(format!("docs/tdq/plan/{}.md", slug)), plan).unwrap();
        assert_eq!(cmd_assign(&tmp).unwrap(), 0);
        assert_eq!(cmd_wave(&tmp).unwrap(), 0);
        let cfg_def = load_team_config(&tmp, &tmp);
        assert_eq!(cfg_def.max_parallel_branches, 6);
        env::set_var("TDQ_MAX_PARALLEL_BRANCHES", "4");
        let cfg_ov = load_team_config(&tmp, &tmp);
        assert_eq!(cfg_ov.max_parallel_branches, 4);

        // Regression QC1.4: cmd_wave must filter TCAS collisions against in-flight & ready peers
        let slug_tcas = "2026-12-04-wave-tcas-rs";
        fs::write(tmp.join("docs/tdq/state.json"), json!({
            "active_request": slug_tcas, "lane": "full", "phase": "implement",
            "plan_file": format!("docs/tdq/plan/{}.md", slug_tcas)
        }).to_string()).unwrap();
        fs::create_dir_all(tmp.join("src")).unwrap();
        fs::write(tmp.join("src/prod_a.py"), "def shared_sig():\n    return 1\n").unwrap();
        fs::write(tmp.join("src/cons_b.py"), "def f():\n    return 0\n").unwrap();
        fs::write(tmp.join("src/indep_c.py"), "def ok():\n    return 2\n").unwrap();
        let tcas_plan = "\
# PLAN — wave tcas\n\n## P1 — par\n\
- [>] **T1.1** (e5m) Inflight A — Test: `echo ok`\n  - Chạm: `src/prod_a.py`\n  - CONTRACT-DELTA: change `shared_sig()`\n\
- [ ] **T1.2** (e5m) Ready B — Test: `echo ok`\n  - Chạm: `src/cons_b.py`\n  - Cần: Không\n\
- [ ] **T1.3** (e5m) Independent C — Test: `echo ok`\n  - Chạm: `src/indep_c.py`\n  - Cần: Không\n";
        fs::write(tmp.join(format!("docs/tdq/plan/{}.md", slug_tcas)), tcas_plan).unwrap();
        assert_eq!(cmd_assign(&tmp).unwrap(), 0);
        // Simulate source import introduced before wave runs (same dot=1 in map)
        fs::write(tmp.join("src/cons_b.py"), "from src.prod_a import shared_sig\n\ndef f():\n    return shared_sig()\n").unwrap();
        let plan_res = compute_wave_result(&tmp).unwrap().unwrap();
        assert_eq!(plan_res.phat.iter().map(|(m, _)| m.as_str()).collect::<Vec<_>>(), vec!["T1.3"]);
        assert!(plan_res.hoan.iter().any(|(m, r)| m == "T1.2" && r.contains("TCAS collision with T1.1")));

        // Same-wave TCAS collision (T2.1 and T2.2 both ready, T2.2 reads shared_sig changed by T2.1)
        let slug_sw = "2026-12-04-wave-same-rs";
        fs::write(tmp.join("docs/tdq/state.json"), json!({
            "active_request": slug_sw, "lane": "full", "phase": "implement",
            "plan_file": format!("docs/tdq/plan/{}.md", slug_sw)
        }).to_string()).unwrap();
        fs::write(tmp.join("src/cons_b.py"), "def f():\n    return 0\n").unwrap();
        let sw_plan = "\
# PLAN — wave same\n\n## P1 — par\n\
- [ ] **T2.1** (e5m) Ready A — Test: `echo ok`\n  - Chạm: `src/prod_a.py`\n  - CONTRACT-DELTA: change `shared_sig()`\n\
- [ ] **T2.2** (e5m) Ready B — Test: `echo ok`\n  - Chạm: `src/cons_b.py`\n  - Cần: Không\n\
- [ ] **T2.3** (e5m) Ready C — Test: `echo ok`\n  - Chạm: `src/indep_c.py`\n  - Cần: Không\n";
        fs::write(tmp.join(format!("docs/tdq/plan/{}.md", slug_sw)), sw_plan).unwrap();
        assert_eq!(cmd_assign(&tmp).unwrap(), 0);
        fs::write(tmp.join("src/cons_b.py"), "from src.prod_a import shared_sig\n\ndef f():\n    return shared_sig()\n").unwrap();
        let sw_res = compute_wave_result(&tmp).unwrap().unwrap();
        let launched: Vec<&str> = sw_res.phat.iter().map(|(m, _)| m.as_str()).collect();
        assert_eq!(launched, vec!["T2.1", "T2.3"]);
        assert!(sw_res.hoan.iter().any(|(m, r)| m == "T2.2" && r.contains("TCAS collision with T2.1")));

        match prev {
            Some(v) => env::set_var("TDQ_MAX_PARALLEL_BRANCHES", v),
            None => env::remove_var("TDQ_MAX_PARALLEL_BRANCHES"),
        }
        let _ = fs::remove_dir_all(&tmp);
    }

    fn git_ok(dir: &Path, args: &[&str]) {
        let out = run_git_raw(dir, args, true).unwrap();
        assert_eq!(out.code, 0, "git {:?} failed: {}", args, out.stderr);
    }

    fn setup_pool_cache_repo(name: &str, slug: &str, tasks_md: &str, counter_path: &Path) -> PathBuf {
        let root = env::temp_dir().join(format!("{}_{}", name, std::process::id()));
        let _ = fs::remove_dir_all(&root);
        let repo = root.join("repo");
        fs::create_dir_all(repo.join("docs/tdq/plan")).unwrap();
        fs::create_dir_all(repo.join("docs/tdq/team")).unwrap();
        git_ok(&repo, &["init"]);
        git_ok(&repo, &["config", "user.name", "Test User"]);
        git_ok(&repo, &["config", "user.email", "test@example.com"]);
        git_ok(&repo, &["checkout", "-b", "dev"]);
        let _ = counter_path;
        fs::create_dir_all(repo.join("src")).unwrap();
        fs::write(
            repo.join("bump.py"),
            "import pathlib, sys\np = pathlib.Path(sys.argv[1])\np.write_text((p.read_text() if p.exists() else '') + 'hit\\n', encoding='utf-8')\n",
        )
        .unwrap();
        fs::write(repo.join(".gitignore"), ".env\n.tdq-worktrees/\n.tdq-runtime/\n").unwrap();
        fs::write(repo.join("README.md"), "init\n").unwrap();
        fs::write(repo.join("src/.keep"), "").unwrap();
        git_ok(&repo, &["add", "bump.py", ".gitignore", "README.md", "src/.keep"]);
        git_ok(&repo, &["commit", "-m", "init"]);

        let plan_rel = format!("docs/tdq/plan/{}.md", slug);
        fs::write(repo.join(&plan_rel), tasks_md).unwrap();
        let st = json!({
            "schema_version": 6,
            "active_request": slug,
            "lane": "full",
            "phase": "implement",
            "spec_approved": true,
            "plan_approved": true,
            "implement_mode": "subagent",
            "plan_file": plan_rel
        });
        fs::write(repo.join("docs/tdq/state.json"), st.to_string()).unwrap();
        assert_eq!(cmd_assign(&repo).unwrap(), 0);
        repo
    }

    #[test]
    fn test_p1_reuse_flag_parsing_and_allowed_commands() {
        let parsed = parse_flags_and_pos(&["T1.1".to_string(), "--reuse".to_string()]).unwrap();
        assert_eq!(parsed.pos, vec!["T1.1"]);
        assert!(parsed.bools.contains("--reuse"));
        assert!(validate_allowed_flags("open", &parsed.vals, &parsed.bools).is_ok());
        assert!(validate_allowed_flags("merge", &parsed.vals, &parsed.bools).is_ok());
        assert!(validate_allowed_flags("clean", &parsed.vals, &parsed.bools).is_ok());
        assert!(validate_allowed_flags("check", &parsed.vals, &parsed.bools).is_err());
    }

    #[test]
    fn test_p1_check_cache_hit_and_miss_conditions() {
        let base = env::temp_dir().join(format!("tdq_cache_rs_{}", std::process::id()));
        let _ = fs::remove_dir_all(&base);
        fs::create_dir_all(&base).unwrap();
        let counter = base.join("hits.log");
        let c_fwd = counter.to_string_lossy().replace('\\', "/");
        let slug = "2026-12-04-cache-rs";
        let plan = format!(
            "# PLAN — cache\n\n## P1 — par\n\
            - [ ] **T1.1** (e5m) task 1 — Test: `python3 bump.py {c}`\n  - Chạm: `src/f1.txt`\n\
            - [ ] **T1.2** (e5m) task 2 — Test: `python3 bump.py {c}`\n  - Chạm: `src/f2.txt`\n\
            - [ ] **T1.3** (e5m) task 3 — Test: `python3 bump.py {c}`\n  - Chạm: `src/f3.txt`\n\
            - [ ] **T1.4** (e5m) task 4 — Test: `python3 bump.py {c}`\n  - Chạm: `src/f4.txt`\n\
            - [ ] **T1.5** (e5m) task 5 — Test: `python3 bump.py {c}`\n  - Chạm: `src/f5.txt`\n\
            - [ ] **T1.6** (e5m) task 6 — Test: `python3 bump.py {c}`\n  - Chạm: `src/f6.txt`\n",
            c = c_fwd
        );
        let repo = setup_pool_cache_repo("tdq_cache_repo_rs", slug, &plan, &counter);

        // 1. Clean check + merge -> HIT skips duplicate Test:
        assert_eq!(cmd_open_with(&repo, "T1.1", false).unwrap(), 0);
        let wt1 = active_worktree_dir(&repo, slug, "T1.1").unwrap();
        fs::write(wt1.join("src/f1.txt"), "v1\n").unwrap();
        git_ok(&wt1, &["add", "src/f1.txt"]);
        git_ok(&wt1, &["commit", "-m", "t1.1"]);
        assert_eq!(cmd_check(&repo, "T1.1").unwrap(), 0);
        assert_eq!(fs::read_to_string(&counter).unwrap().lines().count(), 1);
        assert_eq!(cmd_merge_with(&repo, "T1.1", false).unwrap(), 0);
        assert_eq!(fs::read_to_string(&counter).unwrap().lines().count(), 1);

        // 2. Dirty check skips cache write; after committing, merge runs Test:
        assert_eq!(cmd_open_with(&repo, "T1.2", false).unwrap(), 0);
        let wt2 = active_worktree_dir(&repo, slug, "T1.2").unwrap();
        fs::write(wt2.join("src/f2.txt"), "v2\n").unwrap();
        git_ok(&wt2, &["add", "src/f2.txt"]);
        git_ok(&wt2, &["commit", "-m", "t1.2"]);
        fs::write(wt2.join("scratch.tmp"), "dirty\n").unwrap();
        assert_eq!(cmd_check(&repo, "T1.2").unwrap(), 0);
        let count_before = fs::read_to_string(&counter).unwrap().lines().count();
        fs::remove_file(wt2.join("scratch.tmp")).unwrap();
        assert_eq!(cmd_merge_with(&repo, "T1.2", false).unwrap(), 0);
        assert_eq!(fs::read_to_string(&counter).unwrap().lines().count(), count_before + 1);

        // 3. Rebase integration tip invalidation -> MISS
        assert_eq!(cmd_open_with(&repo, "T1.3", false).unwrap(), 0);
        assert_eq!(cmd_open_with(&repo, "T1.4", false).unwrap(), 0);
        let wt3 = active_worktree_dir(&repo, slug, "T1.3").unwrap();
        let wt4 = active_worktree_dir(&repo, slug, "T1.4").unwrap();
        fs::write(wt3.join("src/f3.txt"), "v3\n").unwrap();
        git_ok(&wt3, &["add", "src/f3.txt"]);
        git_ok(&wt3, &["commit", "-m", "t1.3"]);
        fs::write(wt4.join("src/f4.txt"), "v4\n").unwrap();
        git_ok(&wt4, &["add", "src/f4.txt"]);
        git_ok(&wt4, &["commit", "-m", "t1.4"]);
        assert_eq!(cmd_check(&repo, "T1.3").unwrap(), 0);
        assert_eq!(cmd_check(&repo, "T1.4").unwrap(), 0);
        assert_eq!(cmd_merge_with(&repo, "T1.3", false).unwrap(), 0); // cached hit
        let c_after_3 = fs::read_to_string(&counter).unwrap().lines().count();
        assert_eq!(cmd_merge_with(&repo, "T1.4", false).unwrap(), 0); // tip changed -> must rerun
        assert_eq!(fs::read_to_string(&counter).unwrap().lines().count(), c_after_3 + 1);

        // 4. Corrupt JSON fails closed -> reruns Test:
        assert_eq!(cmd_open_with(&repo, "T1.5", false).unwrap(), 0);
        let wt5 = active_worktree_dir(&repo, slug, "T1.5").unwrap();
        fs::write(wt5.join("src/f5.txt"), "v5\n").unwrap();
        git_ok(&wt5, &["add", "src/f5.txt"]);
        git_ok(&wt5, &["commit", "-m", "t1.5"]);
        assert_eq!(cmd_check(&repo, "T1.5").unwrap(), 0);
        let cache_file = repo.join(format!(".tdq-runtime/team-check-cache/{}.json", slug));
        assert!(cache_file.is_file());
        fs::write(&cache_file, "{bad json").unwrap();
        let c_before_5 = fs::read_to_string(&counter).unwrap().lines().count();
        assert_eq!(cmd_merge_with(&repo, "T1.5", false).unwrap(), 0);
        assert_eq!(fs::read_to_string(&counter).unwrap().lines().count(), c_before_5 + 1);

        // 5. Expired TTL fails closed -> reruns Test:
        assert_eq!(cmd_open_with(&repo, "T1.6", false).unwrap(), 0);
        let wt6 = active_worktree_dir(&repo, slug, "T1.6").unwrap();
        fs::write(wt6.join("src/f6.txt"), "v6\n").unwrap();
        git_ok(&wt6, &["add", "src/f6.txt"]);
        git_ok(&wt6, &["commit", "-m", "t1.6"]);
        assert_eq!(cmd_check(&repo, "T1.6").unwrap(), 0);
        let mut parsed: Value = serde_json::from_str(&fs::read_to_string(&cache_file).unwrap()).unwrap();
        parsed["entries"]["T1.6"]["verified_at"] = json!(1);
        fs::write(&cache_file, parsed.to_string()).unwrap();
        let c_before_6 = fs::read_to_string(&counter).unwrap().lines().count();
        assert_eq!(cmd_merge_with(&repo, "T1.6", false).unwrap(), 0);
        assert_eq!(fs::read_to_string(&counter).unwrap().lines().count(), c_before_6 + 1);

        let _ = fs::remove_dir_all(&base);
        let _ = fs::remove_dir_all(repo.parent().unwrap());
    }

    #[test]
    fn test_p1_worktree_pool_reuse_quarantine_and_clean() {
        let slug = "2026-12-04-pool-rs";
        let plan = "# PLAN — pool\n\n## P1 — par\n\
            - [ ] **T1.1** (e5m) task 1 — Test: `echo ok`\n  - Chạm: `src/f1.txt`\n\
            - [ ] **T1.2** (e5m) task 2 — Test: `echo ok`\n  - Chạm: `src/f2.txt`\n\
            - [ ] **T1.3** (e5m) task 3 — Test: `echo ok`\n  - Chạm: `src/f3.txt`\n";
        let dummy = env::temp_dir();
        let repo = setup_pool_cache_repo("tdq_pool_repo_rs", slug, plan, &dummy);

        assert_eq!(cmd_open_with(&repo, "T1.1", true).unwrap(), 0);
        let slot1 = active_worktree_dir(&repo, slug, "T1.1").unwrap();
        assert!(slot1.to_string_lossy().contains("_pool"));
        assert!(slot1.to_string_lossy().contains("slot-1"));
        fs::write(slot1.join("src/f1.txt"), "one\n").unwrap();
        git_ok(&slot1, &["add", "src/f1.txt"]);
        git_ok(&slot1, &["commit", "-m", "t1.1"]);
        assert_eq!(cmd_check(&repo, "T1.1").unwrap(), 0);
        assert_eq!(cmd_merge_with(&repo, "T1.1", true).unwrap(), 0);
        assert!(slot1.is_dir());

        // Reuse slot-1 for T1.2, then leave ignored .env -> must quarantine on merge --reuse
        assert_eq!(cmd_open_with(&repo, "T1.2", true).unwrap(), 0);
        assert_eq!(active_worktree_dir(&repo, slug, "T1.2").unwrap(), slot1);
        fs::write(slot1.join("src/f2.txt"), "two\n").unwrap();
        git_ok(&slot1, &["add", "src/f2.txt"]);
        git_ok(&slot1, &["commit", "-m", "t1.2"]);
        assert_eq!(cmd_check(&repo, "T1.2").unwrap(), 0);
        fs::write(slot1.join(".env"), "API_KEY=secret\n").unwrap();
        assert_eq!(cmd_merge_with(&repo, "T1.2", true).unwrap(), 0);
        assert!(slot1.join(".env").is_file(), ".env must never be wiped");

        // Opening T1.3 --reuse allocates slot-2 instead of reusing quarantined slot-1
        assert_eq!(cmd_open_with(&repo, "T1.3", true).unwrap(), 0);
        let slot2 = active_worktree_dir(&repo, slug, "T1.3").unwrap();
        assert_ne!(slot2, slot1);
        assert!(slot2.to_string_lossy().contains("slot-2"));

        // Schema check on docs/tdq/worktrees.json: exact 7 fields per row
        let wt_raw = fs::read_to_string(repo.join("docs/tdq/worktrees.json")).unwrap();
        let wt_json: Value = serde_json::from_str(&wt_raw).unwrap();
        for row in wt_json["dong"].as_array().unwrap() {
            let obj = row.as_object().unwrap();
            assert_eq!(obj.len(), 7, "worktrees.json row must remain 7 fields: {:?}", obj);
        }

        // Merging T1.3 with reuse=true returns slot-2 as free, then sweep --clean keeps slot-1 (.env) & removes slot-2
        fs::write(slot2.join("src/f3.txt"), "three\n").unwrap();
        git_ok(&slot2, &["add", "src/f3.txt"]);
        git_ok(&slot2, &["commit", "-m", "t1.3"]);
        assert_eq!(cmd_merge_with(&repo, "T1.3", true).unwrap(), 0);
        assert!(slot2.is_dir());
        assert_eq!(cmd_sweep(&repo, true, false).unwrap(), 1); // quarantined slot-1 blocks clean exit
        assert!(slot1.join(".env").is_file());
        assert!(!slot2.exists());
        fs::remove_file(slot1.join(".env")).unwrap();
        assert_eq!(cmd_sweep(&repo, true, false).unwrap(), 0);
        assert!(!slot1.exists());

        // Regression QC1.2: (a) sweep --clean marks blocked pooled slot quarantined in worktree-pool.json
        assert_eq!(cmd_open_with(&repo, "T1.1", true).unwrap(), 0);
        let qslot = active_worktree_dir(&repo, slug, "T1.1").unwrap();
        fs::write(qslot.join(".env"), "KEEP=1\n").unwrap();
        assert_eq!(cmd_sweep(&repo, true, false).unwrap(), 1);
        let qpool: Value = serde_json::from_str(&fs::read_to_string(repo.join(".tdq-runtime/worktree-pool.json")).unwrap()).unwrap();
        assert_eq!(qpool["slots"][0]["status"], "quarantined");
        fs::remove_file(qslot.join(".env")).unwrap();

        // Regression QC1.2: (b) free slot outside _pool must never be checked out/reset; instead quarantined
        let victim = repo.parent().unwrap().join("victim_wt");
        git_ok(&repo, &["branch", "victim-branch", "dev"]);
        git_ok(&repo, &["worktree", "add", &victim.to_string_lossy(), "victim-branch"]);
        let bad_pool = json!({
            "schema_version": 1,
            "slots": [{
                "slot_id": "slot-victim",
                "path": victim.to_string_lossy().to_string(),
                "status": "free",
                "slug": "",
                "ma_task": "",
                "nhanh": "",
                "updated_at": "2026-12-04T00:00:00"
            }]
        });
        fs::write(repo.join(".tdq-runtime/worktree-pool.json"), bad_pool.to_string()).unwrap();
        assert_eq!(cmd_open_with(&repo, "T1.2", true).unwrap(), 0);
        let v_branch = run_git_raw(&victim, &["rev-parse", "--abbrev-ref", "HEAD"], true).unwrap().stdout.trim().to_string();
        assert_eq!(v_branch, "victim-branch");
        let after_pool: Value = serde_json::from_str(&fs::read_to_string(repo.join(".tdq-runtime/worktree-pool.json")).unwrap()).unwrap();
        assert_eq!(after_pool["slots"][0]["status"], "quarantined");

        // Regression QC1.2: (c) corrupt worktree-pool.json fails closed & is never overwritten
        fs::write(repo.join(".tdq-runtime/worktree-pool.json"), "{corrupt-json").unwrap();
        assert!(cmd_open_with(&repo, "T1.3", true).is_err());
        assert_eq!(fs::read_to_string(repo.join(".tdq-runtime/worktree-pool.json")).unwrap(), "{corrupt-json");

        let _ = fs::remove_dir_all(repo.parent().unwrap());
    }

    #[test]
    fn test_is_secret_blocked_path_denylist_parity() {
        for blocked in [
            ".env",
            "config/.ENV",
            ".env.local",
            "sub/.env.production",
            "server.pem",
            "certs/KEY.PEM",
            "private.key",
            "bundle.p12",
            "cert.PFX",
            "my_secret.txt",
            "secrets/",
            "credentials.json",
            "api_credential.yaml",
            "id_rsa",
            "id_rsa.pub",
            ".ssh/id_ed25519",
            "id_ed25519_work",
        ] {
            assert!(is_secret_blocked_path(blocked), "expected secret block: {}", blocked);
        }
        for safe in [
            ".venv/",
            "target/",
            "node_modules/",
            "build/out.o",
            ".envrc",
            "src/main.rs",
            "\"target/\"",
            "",
        ] {
            assert!(!is_secret_blocked_path(safe), "unexpected secret block: {}", safe);
        }
    }

    #[test]
    fn test_sweep_force_clean_flag_validation_and_requires_clean() {
        for flag in ["--force-clean", "--don-manh"] {
            let parsed = parse_flags_and_pos(&[flag.to_string()]).unwrap();
            assert!(parsed.bools.contains(flag));
            assert!(validate_allowed_flags("sweep", &parsed.vals, &parsed.bools).is_ok());
            assert!(validate_allowed_flags("open", &parsed.vals, &parsed.bools).is_err());
        }
        let tmp = env::temp_dir().join(format!("tdq_fc_req_clean_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(&tmp).unwrap();
        let err = cmd_sweep(&tmp, false, true).unwrap_err();
        assert_eq!(err, "--force-clean requires --clean.");
        assert_eq!(run_team_cmd(&["sweep".into(), "--force-clean".into()], &tmp), 1);
        assert_eq!(run_team_cmd(&["soat".into(), "--don-manh".into()], &tmp), 1);
        let _ = fs::remove_dir_all(&tmp);
    }

    fn setup_force_clean_repo(name: &str, slug: &str, tasks_md: &str) -> PathBuf {
        let dummy = env::temp_dir();
        let repo = setup_pool_cache_repo(name, slug, tasks_md, &dummy);
        fs::write(repo.join(".gitignore"), ".env\n.env.*\n*.pem\n*.key\n.venv/\ntarget/\n.tdq-worktrees/\n.tdq-runtime/\n").unwrap();
        git_ok(&repo, &["add", ".gitignore"]);
        git_ok(&repo, &["commit", "-m", "ignore caches and secrets"]);
        repo
    }

    #[test]
    fn test_sweep_force_clean_removes_merged_caches_and_keeps_7_fields() {
        let slug = "2026-12-05-fc-clean";
        let plan = "# PLAN — fc clean\n\n## P1 — par\n\
            - [ ] **T1.1** (e5m) task 1 — Test: `echo ok`\n  - Chạm: `src/f1.txt`\n\
            - [ ] **T1.2** (e5m) task 2 — Test: `echo ok`\n  - Chạm: `src/f2.txt`\n";
        let repo = setup_force_clean_repo("tdq_fc_clean_rs", slug, plan);

        assert_eq!(cmd_open_with(&repo, "T1.1", false).unwrap(), 0);
        let wt1 = active_worktree_dir(&repo, slug, "T1.1").unwrap();
        fs::write(wt1.join("src/f1.txt"), "done\n").unwrap();
        git_ok(&wt1, &["add", "src/f1.txt"]);
        git_ok(&wt1, &["commit", "-m", "t1.1"]);
        let tich_hop = worktree_dir_for(&repo, slug, "tich-hop").unwrap();
        git_ok(&tich_hop, &["merge", "--no-ff", "-m", "merge t1.1", &format!("tdq/{}/t1.1", slug)]);

        fs::create_dir_all(wt1.join(".venv/lib")).unwrap();
        fs::write(wt1.join(".venv/lib/cacert.pem"), "bundled\n").unwrap();
        fs::create_dir_all(wt1.join("target/debug")).unwrap();
        fs::write(wt1.join("target/debug/app.bin"), "bin\n").unwrap();
        fs::write(wt1.join("scratch.tmp"), "untracked-ok\n").unwrap();

        // Without --force-clean, target/ blocks sweep --clean with exit 1
        assert_eq!(cmd_sweep(&repo, true, false).unwrap(), 1);
        assert!(wt1.is_dir());

        // With --force-clean, merged worktree with .venv/ + target/ is removed cleanly
        assert_eq!(cmd_sweep(&repo, true, true).unwrap(), 0);
        assert!(!wt1.exists());
        assert!(!tich_hop.exists());

        let wt_json: Value = serde_json::from_str(&fs::read_to_string(repo.join("docs/tdq/worktrees.json")).unwrap()).unwrap();
        let rows = wt_json["dong"].as_array().unwrap();
        assert_eq!(rows.len(), 1);
        assert_eq!(rows[0].as_object().unwrap().len(), 7);
        assert_eq!(rows[0]["trang_thai"], "dong");

        let _ = fs::remove_dir_all(repo.parent().unwrap());
    }

    #[test]
    fn test_sweep_force_clean_blocks_secrets_and_unmerged() {
        let slug = "2026-12-05-fc-sec";
        let plan = "# PLAN — fc sec\n\n## P1 — par\n\
            - [ ] **T1.1** (e5m) task 1 — Test: `echo ok`\n  - Chạm: `src/f1.txt`\n\
            - [ ] **T1.2** (e5m) task 2 — Test: `echo ok`\n  - Chạm: `src/f2.txt`\n";
        let repo = setup_force_clean_repo("tdq_fc_sec_rs", slug, plan);

        assert_eq!(cmd_open_with(&repo, "T1.1", true).unwrap(), 0);
        let wt1 = active_worktree_dir(&repo, slug, "T1.1").unwrap();
        fs::write(wt1.join("src/f1.txt"), "one\n").unwrap();
        git_ok(&wt1, &["add", "src/f1.txt"]);
        git_ok(&wt1, &["commit", "-m", "t1.1"]);
        let tich_hop = worktree_dir_for(&repo, slug, "tich-hop").unwrap();
        git_ok(&tich_hop, &["merge", "--no-ff", "-m", "merge t1.1", &format!("tdq/{}/t1.1", slug)]);
        fs::create_dir_all(wt1.join("nested")).unwrap();
        fs::write(wt1.join("nested/.env"), "TOKEN=keep\n").unwrap();
        fs::create_dir_all(wt1.join("untracked_keys")).unwrap();
        fs::write(wt1.join("untracked_keys/id_ed25519"), "ED25519_KEEP\n").unwrap();
        fs::write(wt1.join("cert.pem"), "CERT\n").unwrap();

        assert_eq!(cmd_open_with(&repo, "T1.2", false).unwrap(), 0);
        let wt2 = active_worktree_dir(&repo, slug, "T1.2").unwrap();
        fs::write(wt2.join("src/f2.txt"), "unmerged\n").unwrap();
        git_ok(&wt2, &["add", "src/f2.txt"]);
        git_ok(&wt2, &["commit", "-m", "t1.2"]);
        fs::create_dir_all(wt2.join("target")).unwrap();
        fs::write(wt2.join("target/keep.o"), "obj\n").unwrap();

        assert_eq!(cmd_sweep(&repo, true, true).unwrap(), 1);
        assert!(wt1.join("nested/.env").is_file());
        assert!(wt1.join("untracked_keys/id_ed25519").is_file());
        assert!(wt1.join("cert.pem").is_file());
        assert!(wt2.join("target/keep.o").is_file());
        let pool: Value = serde_json::from_str(&fs::read_to_string(repo.join(".tdq-runtime/worktree-pool.json")).unwrap()).unwrap();
        assert_eq!(pool["slots"][0]["status"], "quarantined");

        fs::remove_file(wt1.join("nested/.env")).unwrap();
        fs::remove_dir_all(wt1.join("untracked_keys")).unwrap();
        fs::remove_file(wt1.join("cert.pem")).unwrap();
        let parsed = parse_flags_and_pos(&["--don".into(), "--don-manh".into()]).unwrap();
        assert_eq!(dispatch_parsed_cmd(&repo, "sweep", &parsed.pos, &parsed.vals, &parsed.bools).unwrap(), 0);
        assert!(!wt1.exists());
        assert!(wt2.is_dir());

        let _ = fs::remove_dir_all(repo.parent().unwrap());
    }

    #[test]
    fn test_sweep_force_clean_blocks_tracked_dirty_and_locked() {
        let slug = "2026-12-05-fc-dirty-lock";
        let plan = "# PLAN — fc dirty lock\n\n## P1 — par\n\
            - [ ] **T1.1** (e5m) task 1 — Test: `echo ok`\n  - Chạm: `src/f1.txt`\n";
        let repo = setup_force_clean_repo("tdq_fc_dirty_lock_rs", slug, plan);

        assert_eq!(cmd_open_with(&repo, "T1.1", false).unwrap(), 0);
        let wt1 = active_worktree_dir(&repo, slug, "T1.1").unwrap();
        fs::write(wt1.join("README.md"), "tracked dirty\n").unwrap();
        assert_eq!(cmd_sweep(&repo, true, true).unwrap(), 1);
        assert!(wt1.is_dir());

        git_ok(&wt1, &["checkout", "--", "README.md"]);
        git_ok(&repo, &["worktree", "lock", &wt1.to_string_lossy()]);
        assert_eq!(cmd_sweep(&repo, true, true).unwrap(), 0);
        assert!(wt1.is_dir());

        git_ok(&repo, &["worktree", "unlock", &wt1.to_string_lossy()]);
        assert_eq!(cmd_sweep(&repo, true, true).unwrap(), 0);
        assert!(!wt1.exists());

        let _ = fs::remove_dir_all(repo.parent().unwrap());
    }

    #[test]
    fn test_sweep_force_clean_untracked_dir_caches_and_secret_block() {
        let slug = "2026-12-05-fc-untracked";
        let plan = "# PLAN — fc untracked\n\n## P1 — par\n\
            - [ ] **T1.1** (e5m) task 1 — Test: `echo ok`\n  - Chạm: `src/f1.txt`\n";
        let repo = setup_force_clean_repo("tdq_fc_untracked_rs", slug, plan);

        let extra_wt = worktree_dir_for(&repo, slug, "extra-untracked").unwrap();
        git_ok(&repo, &["branch", "tdq/extra-br", "dev"]);
        git_ok(&repo, &["worktree", "add", &extra_wt.to_string_lossy(), "tdq/extra-br"]);
        fs::create_dir_all(extra_wt.join("target")).unwrap();
        fs::write(extra_wt.join("target/cache.o"), "x\n").unwrap();
        fs::write(extra_wt.join("id_rsa"), "PRIVATE\n").unwrap();

        assert_eq!(cmd_sweep(&repo, true, true).unwrap(), 1);
        assert!(extra_wt.join("id_rsa").is_file());
        fs::remove_file(extra_wt.join("id_rsa")).unwrap();
        assert_eq!(cmd_sweep(&repo, true, true).unwrap(), 0);
        assert!(!extra_wt.exists());

        let _ = fs::remove_dir_all(repo.parent().unwrap());
    }

    #[test]
    fn test_sweep_force_clean_fails_closed_on_bad_git_and_out_of_scope() {
        let slug = "2026-12-05-fc-failclosed";
        let plan = "# PLAN — fc failclosed\n\n## P1 — par\n\
            - [ ] **T1.1** (e5m) task 1 — Test: `echo ok`\n  - Chạm: `src/f1.txt`\n";
        let repo = setup_force_clean_repo("tdq_fc_failclosed_rs", slug, plan);

        let outside = repo.parent().unwrap().join("outside_wt");
        git_ok(&repo, &["branch", "outside-br", "dev"]);
        git_ok(&repo, &["worktree", "add", &outside.to_string_lossy(), "outside-br"]);
        fs::create_dir_all(outside.join("target")).unwrap();
        fs::write(outside.join("target/keep.txt"), "keep\n").unwrap();
        open_row(&repo, slug, "T1.1", "outside-br", &outside.to_string_lossy(), None).unwrap();

        let _ = cmd_sweep(&repo, true, true).unwrap();
        assert!(outside.join("target/keep.txt").is_file(), "outside scope must never be cleaned");

        // Corrupt .git pointer inside an in-scope worktree -> git status fails closed -> kept & rc=1
        let in_scope = worktree_dir_for(&repo, slug, "bad-git").unwrap();
        fs::create_dir_all(&in_scope).unwrap();
        fs::write(in_scope.join(".git"), "gitdir: /nonexistent/path\n").unwrap();
        fs::write(in_scope.join("payload.txt"), "must stay\n").unwrap();
        open_row(&repo, slug, "T1.2", "tdq/s/t1.2", &in_scope.to_string_lossy(), None).unwrap();
        assert_eq!(cmd_sweep(&repo, true, true).unwrap(), 1);
        assert!(in_scope.join("payload.txt").is_file());

        let _ = fs::remove_dir_all(repo.parent().unwrap());
    }

    #[test]
    fn test_unified_parse_py_nodes_and_assigns_multiline_deco_doc() {
        let src = [
            "\"\"\"Doc",
            "def fake(): pass",
            "\"\"\"",
            "CONST = 10",
            "TYPED: str = 'ok'",
            "CMP = CONST == 10",
            "class Svc:",
            "    @dec(",
            "        x=1",
            "    )",
            "    async def run(self, a: int = 1) -> int:",
            "        def inner(): return a",
            "        return inner()",
        ];
        let (nodes, assigns) = parse_py_nodes_and_assigns(&src);
        assert_eq!(assigns, HashSet::from(["CONST".to_string(), "TYPED".to_string(), "CMP".to_string()]));
        let quals: Vec<&str> = nodes.iter().map(|n| n.qual.as_str()).collect();
        assert_eq!(quals, vec!["Svc", "Svc.run"]);
        assert_eq!((nodes[1].start, nodes[1].end), (8, 13));
        assert!(nodes[1].sig.starts_with("async def run(self, a: int = 1) -> int:"));
    }
}
