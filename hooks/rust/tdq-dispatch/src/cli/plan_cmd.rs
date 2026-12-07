//! Rust CLI implementation for `tdq plan --verify-plan` and `--check-wave` (`tdq_plan_scaffold.py`).

use crate::cli::config_cmd::load_team_config;
use crate::cli::team_cmd::{extract_task_mutated_symbols_from_lines, symbol_tcas_collision};
use crate::cli::{cli_log, DELEGATE_EXIT};
use regex::Regex;
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};
use std::env;
use std::fs;
use std::path::{Component, Path, PathBuf};
use std::sync::OnceLock;

const ROOT_FILES: &[&str] = &[
    "CLAUDE.md",
    "AGENTS.md",
    "Cargo.toml",
    "pyproject.toml",
    "package.json",
    "pyrightconfig.json",
    "tdq-config.json",
];
const NON_PY_EXTS: &[&str] = &[".rs", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts"];
const DOC_EXTS: &[&str] = &[".md", ".json", ".yaml", ".yml", ".toml", ".html", ".txt"];
const TOOL_TOKENS: &[&str] = &["Edit", "Write", "Read", "MultiEdit", "Bash", "Grep", "Glob"];
const BUILTIN_TYPES: &[&str] = &[
    "str", "int", "float", "bool", "dict", "list", "set", "tuple", "bytes", "None", "Any",
    "Optional", "List", "Dict", "Set", "Tuple", "Sequence",
];
const CTRL_KEYWORDS: &[&str] = &["if", "for", "while", "switch", "catch", "match", "return", "else"];
const NONE_VALUES: &[&str] = &["", "none", "n/a", "na", "-", "empty", "không"];

fn re_cache(slot: &'static OnceLock<Regex>, pat: &str) -> &'static Regex {
    slot.get_or_init(|| Regex::new(pat).expect("valid static regex"))
}

fn task_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"^(\s*)-\s*\[( |~|x|>)\]\s*\*\*([A-Za-z][A-Za-z0-9.]*)\*\*\s*(.*)$")
}
fn phase_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"^##\s*(P\d+)\b")
}
fn fence_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"^\s*(```|~~~)")
}
fn backtick_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"`([^`]+)`")
}
fn path_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+)")
}
fn ref_with_syms_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"`([A-Za-z0-9_./-]+\.[A-Za-z0-9]+)`\s*\(([^)]+)\)")
}
fn task_ref_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"\b(?:T\d+[A-Za-z]*\.\d+[a-z]?|T\d+[A-Za-z]*|QC\d+(?:\.\d+)?)\b")
}
fn sig_call_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"^(?:(?:async\s+)?def\s+|(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+|(?:export\s+(?:default\s+)?)?(?:async\s+)?function\*?\s+)?([A-Za-z_$][A-Za-z0-9_.$]*)\s*\(([^)]*)\)")
}
fn type_decl_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"^(?:class|struct|enum|trait|interface|type)\s+([A-Za-z_$][A-Za-z0-9_$]*)")
}
fn ident_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"^[A-Za-z_$][A-Za-z0-9_.$]*$")
}
fn line_only_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"^L?\d+(?:-L?\d+)?$")
}
fn rs_decl_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r#"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?(?:extern\s+"[^"]*"\s+)?(fn|struct|enum|trait|type|mod)\s+([A-Za-z_][A-Za-z0-9_]*)"#)
}
fn rs_impl_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"^\s*(?:unsafe\s+)?impl(?:<[^>]+>)?\s+(?:[A-Za-z_][A-Za-z0-9_:<>]*\s+for\s+)?([A-Za-z_][A-Za-z0-9_]*)")
}
fn js_decl_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"^\s*(?:export\s+(?:default\s+)?)?(?:declare\s+)?(?:abstract\s+)?(?:async\s+)?(function\*?|class|interface|type|enum)\s+([A-Za-z_$][A-Za-z0-9_$]*)")
}
fn js_arrow_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*(?::[^=]+)?=\s*(?:async\s+)?(?:\([^)]*\)\s*(?::[^=]+)?=>|[A-Za-z_$][A-Za-z0-9_$]*\s*=>|function\b)")
}
fn non_py_method_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"^\s+(?:public|private|protected|static|async|readonly|\*|\s)*([A-Za-z_$][A-Za-z0-9_$]*)\s*\([^)]*\)\s*(?::\s*[^\{;]+)?\{")
}
fn write_kw_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"(?i)(`Write`|\bWrite\b|tạo mới|new file|\[NEW\]|sinh mới)")
}
fn edit_kw_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"(?i)(`Edit`|\bEdit\b)")
}
fn remove_kw_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"(?i)\b(removes?|drops?|deletes?|deprecates?|renames?)\b")
}
fn protected_ops_heading_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"(?i)^##\s+(?:quyền\s+lệnh\s+bảo\s+vệ|protected\s+operations)\b")
}
fn h2_heading_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"^##\s+")
}
fn tier1_forbidden_op_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"(?:^|[^a-z0-9])(?:force|co-author|co_author|delete-main|delete-branch|curl)(?:$|[^a-z0-9])")
}
fn html_comment_inline_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"<!--.*?-->")
}
fn protected_op_delim_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"\s*—\s*|\s*–\s*|\s+-\s+|:\s+")
}
fn mcp_op_key_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"^mcp:([a-z0-9][a-z0-9._-]*)(?:::([a-z0-9][a-z0-9._-]*))?$")
}

// ------------------------------------------------------------------ path & root helpers

fn norm_rel(p: &str) -> String {
    let mut s = p.replace('\\', "/");
    while let Some(rest) = s.strip_prefix("./") {
        s = rest.to_string();
    }
    s
}

fn file_ext_lower(p: &str) -> String {
    Path::new(p)
        .extension()
        .and_then(|s| s.to_str())
        .map(|s| format!(".{}", s.to_ascii_lowercase()))
        .unwrap_or_default()
}

fn is_code_ext(ext: &str) -> bool {
    ext == ".py" || NON_PY_EXTS.contains(&ext)
}

fn is_file_like(token: &str) -> bool {
    let clean = token.split(':').next().unwrap_or("");
    if ROOT_FILES.contains(&clean) {
        return true;
    }
    if let Some((_, tail)) = clean.rsplit_once('/') {
        return tail.contains('.');
    }
    let ext = file_ext_lower(clean);
    is_code_ext(&ext) || DOC_EXTS.contains(&ext.as_str())
}

fn lexical_abs(raw: &Path) -> PathBuf {
    let base = if raw.is_absolute() {
        raw.to_path_buf()
    } else {
        env::current_dir()
            .unwrap_or_else(|_| PathBuf::from("."))
            .join(raw)
    };
    let mut out = PathBuf::new();
    for comp in base.components() {
        match comp {
            Component::CurDir => {}
            Component::ParentDir => {
                out.pop();
            }
            other => out.push(other),
        }
    }
    out
}

fn find_root_from_anchor(anchor: &str) -> Option<PathBuf> {
    let abs_a = lexical_abs(Path::new(anchor));
    let norm_a = abs_a.to_string_lossy().replace('\\', "/");
    if let Some(idx) = norm_a.find("/docs/tdq/") {
        if idx > 0 {
            return Some(PathBuf::from(&norm_a[..idx]));
        }
    }
    let mut cur = abs_a.parent()?.to_path_buf();
    loop {
        if cur.join(".git").exists() || cur.join("docs").join("tdq").is_dir() {
            return Some(cur);
        }
        if !cur.pop() {
            return None;
        }
    }
}

fn resolve_root_dir(
    plan_path: Option<&str>,
    spec_path: Option<&str>,
    root_dir: Option<&str>,
    default_root: &Path,
) -> PathBuf {
    if let Some(r) = root_dir {
        return lexical_abs(Path::new(r));
    }
    for anchor in [plan_path, spec_path].into_iter().flatten() {
        if let Some(found) = find_root_from_anchor(anchor) {
            return found;
        }
    }
    if let Ok(env_dir) = env::var("TDQ_PROJECT_DIR") {
        let t = env_dir.trim();
        if !t.is_empty() {
            return lexical_abs(Path::new(t));
        }
    }
    lexical_abs(default_root)
}

fn resolve_path(path_str: &str, root_dir: &Path) -> PathBuf {
    let p = Path::new(path_str);
    if p.is_absolute() {
        return p.to_path_buf();
    }
    let cand = root_dir.join(p);
    if cand.exists() {
        return cand;
    }
    let cwd_cand = lexical_abs(p);
    if cwd_cand.exists() {
        cwd_cand
    } else {
        cand
    }
}

// ------------------------------------------------------------------ plan parsing

#[derive(Clone, Debug)]
struct Task {
    ma: String,
    phase: String,
    text: Vec<String>,
    vung_file: Vec<String>,
    tham_chieu: Vec<String>,
    sinh_ra: Vec<String>,
    has_cham: bool,
    tham_chieu_syms: HashMap<String, Vec<String>>,
}

fn line_indent(line: &str) -> usize {
    let prefix_len = line.len() - line.trim_start_matches([' ', '\t']).len();
    let mut cols = 0usize;
    for ch in line[..prefix_len].chars() {
        cols += if ch == '\t' { 4 } else { 1 };
    }
    cols
}

fn classify_section(body: &str) -> &'static str {
    let low = body.trim().trim_start_matches('*').to_lowercase();
    if low.starts_with("chạm:") || low.starts_with("cham:") {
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

fn is_bare_boundary_prev(ch: char) -> bool {
    !(matches!(ch, ':' | '/' | '@' | '_' | '.' | '-' | '`') || ch.is_alphanumeric())
}

fn is_bare_boundary_next(ch: char) -> bool {
    !(matches!(ch, '_' | '.' | '/' | '-' | '`') || ch.is_alphanumeric())
}

fn extract_paths(text: &str, allow_bare: bool) -> Vec<String> {
    let mut candidates = Vec::new();
    if allow_bare {
        let bytes = text.as_bytes();
        let mut i = 0usize;
        while i < bytes.len() {
            if bytes[i] == b'`' {
                if let Some(end) = text[i + 1..].find('`') {
                    let inner = &text[i + 1..i + 1 + end];
                    if let Some(m) = path_re().find(inner) {
                        if m.start() == 0 && m.end() == inner.len() {
                            candidates.push(inner.to_string());
                        }
                    }
                    i += end + 2;
                    continue;
                }
            }
            if let Some(m) = path_re().find_at(text, i) {
                if m.start() == i {
                    let prev_ok = text[..m.start()].chars().next_back().is_none_or(is_bare_boundary_prev);
                    let next_ok = text[m.end()..].chars().next().is_none_or(is_bare_boundary_next);
                    if prev_ok && next_ok {
                        candidates.push(m.as_str().to_string());
                        i = m.end();
                        continue;
                    }
                }
            }
            i += text[i..].chars().next().map_or(1, char::len_utf8);
        }
    } else {
        for cap in backtick_re().captures_iter(text) {
            let inner = &cap[1];
            if let Some(m) = path_re().find(inner) {
                if m.start() == 0 && m.end() == inner.len() {
                    candidates.push(inner.to_string());
                }
            }
        }
    }
    let mut out = Vec::new();
    for duong in candidates {
        if (duong.contains('/') || ROOT_FILES.contains(&duong.as_str())) && !out.contains(&duong) {
            out.push(duong);
        }
    }
    out
}

fn update_fence(fence_marker: Option<&'static str>, line: &str) -> (Option<&'static str>, bool) {
    let Some(cap) = fence_re().captures(line) else {
        return (fence_marker, false);
    };
    let marker = if &cap[1] == "```" { "```" } else { "~~~" };
    match fence_marker {
        None => (Some(marker), true),
        Some(prev) if prev == marker => (None, true),
        Some(_) => (fence_marker, true),
    }
}

fn record_section_items(task: &mut Task, sec: &str, line_text: &str) {
    match sec {
        "cham" => {
            for p in extract_paths(line_text, true) {
                if !task.vung_file.contains(&p) {
                    task.vung_file.push(p);
                }
            }
        }
        "tham_chieu" => {
            for p in extract_paths(line_text, true) {
                if !task.tham_chieu.contains(&p) {
                    task.tham_chieu.push(p);
                }
            }
            for cap in ref_with_syms_re().captures_iter(line_text) {
                let duong = cap[1].to_string();
                if !duong.contains('/') && !ROOT_FILES.contains(&duong.as_str()) {
                    continue;
                }
                let bucket = task.tham_chieu_syms.entry(duong).or_default();
                for raw in cap[2].split(',') {
                    let sym = raw.trim().trim_matches('`').trim_end_matches("()").to_string();
                    if !sym.is_empty() && !bucket.contains(&sym) {
                        bucket.push(sym);
                    }
                }
            }
        }
        "sinh_ra" => {
            for p in extract_paths(line_text, true) {
                if !task.sinh_ra.contains(&p) {
                    task.sinh_ra.push(p);
                }
            }
        }
        _ => {}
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
        record_section_items(task, s, body);
    } else {
        let has_sub = sec_indent.is_some_and(|si| indent >= si);
        let cur_sec = if has_sub { sec.unwrap_or("header") } else { "header" };
        if let Some(last) = task.text.last_mut() {
            if last.trim_end().is_empty() {
                *last = stripped.to_string();
            } else {
                *last = format!("{} {}", last.trim_end(), stripped);
            }
        }
        if matches!(cur_sec, "cham" | "tham_chieu" | "sinh_ra") {
            record_section_items(task, cur_sec, stripped);
        }
    }
    true
}

fn finalize_tasks_cham(tasks: &mut [Task]) {
    for t in tasks {
        if !t.has_cham && !t.text.is_empty() {
            for p in extract_paths(&t.text[0], false) {
                if !t.vung_file.contains(&p) {
                    t.vung_file.push(p);
                }
            }
        }
    }
}

fn doc_plan(lines: &[String]) -> Vec<Task> {
    let mut tasks: Vec<Task> = Vec::new();
    let (mut phase, mut cur_idx) = ("P0".to_string(), None::<usize>);
    let (mut sec, mut sec_indent, mut task_indent, mut fence) = (None, None, 0usize, None);
    for line in lines {
        let (nf, toggled) = update_fence(fence, line);
        fence = nf;
        if toggled || fence.is_some() {
            continue;
        }
        if let Some(mp) = phase_re().captures(line) {
            phase = mp[1].to_string();
            cur_idx = None;
            continue;
        }
        if let Some(mt) = task_re().captures(line) {
            task_indent = line_indent(line);
            (sec, sec_indent) = (None, None);
            tasks.push(Task {
                ma: mt[3].to_string(),
                phase: phase.clone(),
                text: vec![mt[4].to_string()],
                vung_file: Vec::new(),
                tham_chieu: Vec::new(),
                sinh_ra: Vec::new(),
                has_cham: false,
                tham_chieu_syms: HashMap::new(),
            });
            cur_idx = Some(tasks.len() - 1);
            continue;
        }
        if let Some(idx) = cur_idx {
            if !feed_task_line(&mut tasks[idx], line, &mut sec, &mut sec_indent, task_indent) {
                cur_idx = None;
            }
        }
    }
    finalize_tasks_cham(&mut tasks);
    tasks
}

fn map_task_lines(lines: &[String]) -> HashMap<String, Vec<(usize, String, &'static str)>> {
    let mut out: HashMap<String, Vec<(usize, String, &'static str)>> = HashMap::new();
    let (mut fence, mut cur_id, mut t_indent, mut sec) = (None, None::<String>, 0usize, "header");
    for (idx, line) in lines.iter().enumerate() {
        let lineno = idx + 1;
        let (nf, toggled) = update_fence(fence, line);
        fence = nf;
        if toggled || fence.is_some() {
            continue;
        }
        if phase_re().is_match(line) {
            cur_id = None;
            continue;
        }
        if let Some(mt) = task_re().captures(line) {
            t_indent = line_indent(line);
            sec = "header";
            let id = mt[3].to_string();
            out.insert(id.clone(), vec![(lineno, line.clone(), "header")]);
            cur_id = Some(id);
            continue;
        }
        let Some(ref id) = cur_id else {
            continue;
        };
        if line.trim().is_empty() {
            continue;
        }
        if line_indent(line) <= t_indent {
            cur_id = None;
            continue;
        }
        let stripped = line.trim();
        if let Some(body) = stripped.strip_prefix("- ") {
            sec = classify_section(body);
        }
        if let Some(vec) = out.get_mut(id) {
            vec.push((lineno, line.clone(), sec));
        }
    }
    out
}

fn doc_phu_thuoc(tasks: &[Task]) -> HashMap<String, HashSet<String>> {
    let valid: HashSet<&str> = tasks.iter().map(|t| t.ma.as_str()).collect();
    let mut out = HashMap::new();
    for t in tasks {
        let mut deps = HashSet::new();
        for dong in &t.text {
            let trimmed = dong.trim();
            if !trimmed.starts_with("Cần:") {
                continue;
            }
            let part = trimmed.split_once(':').map(|x| x.1).unwrap_or("");
            for m in task_ref_re().find_iter(part) {
                let r = m.as_str();
                if r != t.ma && valid.contains(r) {
                    deps.insert(r.to_string());
                }
            }
        }
        out.insert(t.ma.clone(), deps);
    }
    out
}

fn ancestor_map(deps: &HashMap<String, HashSet<String>>) -> HashMap<String, HashSet<String>> {
    let mut out = HashMap::new();
    for ma in deps.keys() {
        let mut seen = HashSet::new();
        let mut stack: Vec<String> = deps.get(ma).into_iter().flatten().cloned().collect();
        while let Some(cur) = stack.pop() {
            if seen.insert(cur.clone()) {
                if let Some(parents) = deps.get(&cur) {
                    stack.extend(parents.iter().cloned());
                }
            }
        }
        out.insert(ma.clone(), seen);
    }
    out
}

// ------------------------------------------------------------------ symbol extraction

#[derive(Clone, Debug)]
struct SymInfo {
    name: String,
    qual: String,
}

fn strip_line_for_braces(line: &str) -> String {
    let chars: Vec<char> = line.chars().collect();
    let mut in_quote: Option<char> = None;
    let mut out = String::new();
    let mut i = 0usize;
    while i < chars.len() {
        let ch = chars[i];
        if let Some(q) = in_quote {
            if ch == '\\' && i + 1 < chars.len() {
                i += 2;
                continue;
            }
            if ch == q {
                in_quote = None;
            }
            i += 1;
            continue;
        }
        if ch == '/' && i + 1 < chars.len() && chars[i + 1] == '/' {
            break;
        }
        if matches!(ch, '\'' | '"' | '`') {
            in_quote = Some(ch);
        } else {
            out.push(ch);
        }
        i += 1;
    }
    out
}

fn find_block_end(lines: &[String], start_idx: usize) -> usize {
    let (mut depth, mut opened) = (0isize, false);
    for (idx, line) in lines.iter().enumerate().skip(start_idx) {
        let clean = strip_line_for_braces(line);
        let opens = clean.matches('{').count() as isize;
        let closes = clean.matches('}').count() as isize;
        opened = opened || opens > 0;
        depth += opens - closes;
        if opened && depth <= 0 {
            return idx + 1;
        }
        if !opened && clean.contains(';') {
            return idx + 1;
        }
    }
    start_idx + 1
}

fn match_non_py_decl(line: &str, ext: &str, inside_container: bool) -> Option<(String, bool)> {
    if ext == ".rs" {
        if let Some(c) = rs_impl_re().captures(line) {
            return Some((c[1].to_string(), true));
        }
        if let Some(c) = rs_decl_re().captures(line) {
            let is_cont = matches!(&c[1], "struct" | "enum" | "trait");
            return Some((c[2].to_string(), is_cont));
        }
        return None;
    }
    if let Some(c) = js_decl_re().captures(line) {
        return Some((c[2].to_string(), matches!(&c[1], "class" | "interface")));
    }
    if let Some(c) = js_arrow_re().captures(line) {
        return Some((c[1].to_string(), false));
    }
    if inside_container {
        if let Some(c) = non_py_method_re().captures(line) {
            if !CTRL_KEYWORDS.contains(&&c[1]) {
                return Some((c[1].to_string(), false));
            }
        }
    }
    None
}

fn extract_non_py_symbols(lines: &[String], ext: &str) -> Vec<SymInfo> {
    let (mut syms, mut cont_name, mut cont_end) = (Vec::new(), String::new(), 0usize);
    for (idx, line) in lines.iter().enumerate() {
        let lineno = idx + 1;
        if !cont_name.is_empty() && lineno > cont_end {
            cont_name.clear();
            cont_end = 0;
        }
        let Some((name, is_cont)) = match_non_py_decl(line, ext, !cont_name.is_empty()) else {
            continue;
        };
        let end_line = find_block_end(lines, idx);
        let qual = if !cont_name.is_empty() && !is_cont {
            format!("{}.{}", cont_name, name)
        } else {
            name.clone()
        };
        syms.push(SymInfo { name: name.clone(), qual });
        if is_cont && end_line > lineno {
            cont_name = name;
            cont_end = end_line;
        }
    }
    syms
}

fn py_decl_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"^(?:async\s+def|def|class)\s+([A-Za-z_][A-Za-z0-9_]*)\b(.*)$")
}

fn py_assign_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"^([A-Za-z_][A-Za-z0-9_]*)\s*(?::[^=]+)?=")
}

fn scan_py_triple_quote(line: &str, in_triple: &mut Option<&'static str>) -> bool {
    let mut i = 0usize;
    let bytes = line.as_bytes();
    while i < bytes.len() {
        if let Some(tq) = *in_triple {
            if bytes[i..].starts_with(tq.as_bytes()) {
                *in_triple = None;
                i += 3;
                continue;
            }
            if bytes[i] == b'\\' && i + 1 < bytes.len() {
                i += 2;
                continue;
            }
            i += 1;
            continue;
        }
        if bytes[i] == b'#' {
            break;
        }
        if bytes[i..].starts_with(b"\"\"\"") {
            *in_triple = Some("\"\"\"");
            i += 3;
            continue;
        }
        if bytes[i..].starts_with(b"'''") {
            *in_triple = Some("'''");
            i += 3;
            continue;
        }
        if matches!(bytes[i], b'\'' | b'"') {
            let q = bytes[i];
            i += 1;
            while i < bytes.len() {
                if bytes[i] == b'\\' && i + 1 < bytes.len() {
                    i += 2;
                } else if bytes[i] == q {
                    i += 1;
                    break;
                } else {
                    i += 1;
                }
            }
            continue;
        }
        i += 1;
    }
    in_triple.is_some()
}

fn py_header_valid(lines: &[String], start_idx: usize) -> bool {
    let mut depth = 0isize;
    for line in &lines[start_idx..] {
        for ch in line.chars() {
            match ch {
                '(' | '[' | '{' => depth += 1,
                ')' | ']' | '}' => {
                    depth -= 1;
                    if depth < 0 {
                        return false;
                    }
                }
                '#' if depth == 0 => break,
                _ => {}
            }
        }
        if depth == 0 {
            let code_part = line.split('#').next().unwrap_or("").trim_end();
            return code_part.ends_with(':');
        }
    }
    false
}

fn extract_py_symbols_and_assigns(lines: &[String]) -> (Vec<SymInfo>, HashSet<String>) {
    let (mut syms, mut assigns) = (Vec::new(), HashSet::new());
    let mut scopes: Vec<(usize, String, bool)> = Vec::new();
    let mut in_triple: Option<&'static str> = None;
    for (idx, line) in lines.iter().enumerate() {
        let was_triple = in_triple.is_some();
        let still_triple = scan_py_triple_quote(line, &mut in_triple);
        if was_triple || still_triple {
            continue;
        }
        let trimmed = line.trim();
        if trimmed.is_empty() || trimmed.starts_with('#') || trimmed.starts_with('@') {
            continue;
        }
        let indent = line_indent(line);
        while scopes.last().is_some_and(|(si, _, _)| indent <= *si) {
            scopes.pop();
        }
        if let Some(cap) = py_decl_re().captures(trimmed) {
            if !py_header_valid(lines, idx) {
                return (Vec::new(), HashSet::new());
            }
            let name = cap[1].to_string();
            let is_cls = trimmed.starts_with("class ");
            let in_fn = scopes.iter().any(|(_, _, c)| !*c);
            if !in_fn {
                let prefix: Vec<&str> = scopes.iter().map(|(_, n, _)| n.as_str()).collect();
                let qual = if prefix.is_empty() {
                    name.clone()
                } else {
                    format!("{}.{}", prefix.join("."), name)
                };
                syms.push(SymInfo { name: name.clone(), qual });
            }
            scopes.push((indent, name, is_cls));
            continue;
        }
        if indent == 0 && scopes.is_empty() {
            if let Some(cap) = py_assign_re().captures(trimmed) {
                assigns.insert(cap[1].to_string());
            }
        }
    }
    (syms, assigns)
}

fn known_symbols_for_file(
    rel_path: &str,
    root: &Path,
    spec_syms: &HashMap<String, HashSet<String>>,
) -> Option<HashSet<String>> {
    let norm = norm_rel(rel_path);
    let abs_p = resolve_path(rel_path, root);
    if abs_p.is_file() {
        let ext = file_ext_lower(&abs_p.to_string_lossy());
        let raw = fs::read_to_string(&abs_p).unwrap_or_default();
        let lines: Vec<String> = raw.lines().map(String::from).collect();
        let mut known = HashSet::new();
        if ext == ".py" {
            let (syms, assigns) = extract_py_symbols_and_assigns(&lines);
            for s in syms {
                known.insert(s.name);
                known.insert(s.qual);
            }
            known.extend(assigns);
        } else if NON_PY_EXTS.contains(&ext.as_str()) {
            for s in extract_non_py_symbols(&lines, &ext) {
                known.insert(s.name);
                known.insert(s.qual);
            }
        }
        if let Some(extra) = spec_syms.get(&norm) {
            known.extend(extra.iter().cloned());
        }
        return Some(known);
    }
    spec_syms.get(&norm).cloned()
}

// ------------------------------------------------------------------ spec §3c parser

fn parse_sig_token(token: &str, has_file_ctx: bool) -> Option<String> {
    let clean = token.trim();
    if clean.is_empty() || clean.starts_with('-') || clean.starts_with('§') || is_file_like(clean) {
        return None;
    }
    if let Some(c) = sig_call_re().captures(clean) {
        let sym = &c[1];
        return if sym == "O" {
            None
        } else {
            Some(sym.rsplit('.').next().unwrap_or(sym).to_string())
        };
    }
    if let Some(c) = type_decl_re().captures(clean) {
        return Some(c[1].to_string());
    }
    if let Some((lhs, _)) = clean.split_once('=') {
        let lhs_t = lhs.trim();
        if ident_re().is_match(lhs_t) {
            return Some(lhs_t.to_string());
        }
    }
    if has_file_ctx && !TOOL_TOKENS.contains(&clean) && ident_re().is_match(clean) {
        return Some(clean.rsplit('.').next().unwrap_or(clean).to_string());
    }
    None
}

fn parse_fence_contracts(fence_lines: &[String], current_file: &str, out: &mut HashMap<String, HashSet<String>>) {
    let norm_f = norm_rel(current_file);
    if norm_f.is_empty() {
        return;
    }
    let ext = if current_file.is_empty() {
        ".py".to_string()
    } else {
        file_ext_lower(current_file)
    };
    let bucket = out.entry(norm_f).or_default();
    if ext == ".py" {
        let (syms, _) = extract_py_symbols_and_assigns(fence_lines);
        for s in syms {
            bucket.insert(s.name);
        }
    } else if NON_PY_EXTS.contains(&ext.as_str()) {
        for s in extract_non_py_symbols(fence_lines, &ext) {
            bucket.insert(s.name);
        }
    }
}

fn parse_3c_table_row(line: &str, out: &mut HashMap<String, HashSet<String>>) {
    let trimmed = line.trim().trim_matches('|');
    let cells: Vec<&str> = trimmed.split('|').map(str::trim).collect();
    if cells.len() < 2 || cells.iter().filter(|c| !c.is_empty()).all(|c| c.chars().all(|ch| ch == '-' || ch == ':')) {
        return;
    }
    let mut row_file = path_re()
        .find(cells[0])
        .map(|m| m.as_str())
        .filter(|p| is_file_like(p))
        .map(norm_rel)
        .unwrap_or_default();
    for cell in cells {
        for cap in backtick_re().captures_iter(cell) {
            let bt = &cap[1];
            if is_file_like(bt) {
                if row_file.is_empty() {
                    row_file = norm_rel(bt);
                }
                continue;
            }
            if let Some(sym) = parse_sig_token(bt, !row_file.is_empty()) {
                if !row_file.is_empty() {
                    out.entry(row_file.clone()).or_default().insert(sym);
                }
            }
        }
    }
}

fn extract_3c_lines(lines: &[String]) -> Vec<String> {
    let heading_3c = Regex::new(r"(?i)^##\s+3c\b").expect("valid");
    let heading_any = Regex::new(r"^##\s+").expect("valid");
    let (mut collecting, mut section) = (false, Vec::new());
    for line in lines {
        let s = line.trim();
        if heading_3c.is_match(s) {
            collecting = true;
            continue;
        }
        if collecting && heading_any.is_match(s) {
            break;
        }
        if collecting {
            section.push(line.clone());
        }
    }
    section
}

fn process_3c_line(
    line: &str,
    cur_file: &mut String,
    file_indent: &mut isize,
    out: &mut HashMap<String, HashSet<String>>,
) {
    let s = line.trim();
    if s.starts_with('|') {
        parse_3c_table_row(line, out);
        return;
    }
    let indent = line_indent(line) as isize;
    if s.starts_with('#') {
        *file_indent = -1;
    } else if indent <= *file_indent {
        cur_file.clear();
        *file_indent = -1;
    }
    for cap in backtick_re().captures_iter(line) {
        let bt = &cap[1];
        if is_file_like(bt) {
            *cur_file = norm_rel(bt);
            *file_indent = if s.starts_with('#') { -1 } else { indent };
            continue;
        }
        if let Some(sym) = parse_sig_token(bt, !cur_file.is_empty()) {
            if !cur_file.is_empty() {
                out.entry(cur_file.clone()).or_default().insert(sym);
            }
        }
    }
}

fn parse_spec_contracts(spec_path: &Path) -> HashMap<String, HashSet<String>> {
    let Ok(raw) = fs::read_to_string(spec_path) else {
        return HashMap::new();
    };
    let lines: Vec<String> = raw.lines().map(String::from).collect();
    let section = extract_3c_lines(&lines);
    let mut out: HashMap<String, HashSet<String>> = HashMap::new();
    let (mut cur_file, mut file_indent, mut fence) = (String::new(), -1isize, None);
    let mut buf: Vec<String> = Vec::new();
    for line in &section {
        let (nf, toggled) = update_fence(fence, line);
        fence = nf;
        if toggled && fence.is_some() {
            buf.clear();
        } else if toggled && fence.is_none() {
            parse_fence_contracts(&buf, &cur_file, &mut out);
        } else if fence.is_some() {
            buf.push(line.clone());
        } else {
            process_3c_line(line, &mut cur_file, &mut file_indent, &mut out);
        }
    }
    out
}

fn load_plan_spec_syms(
    plan_lines: &[String],
    abs_plan: &Path,
    root: &Path,
    spec_path: Option<&str>,
) -> Result<HashMap<String, HashSet<String>>, String> {
    let spec_re = Regex::new(r"Spec:\s*([^\s·]+)").expect("valid");
    let mut target: Option<PathBuf> = spec_path.map(|s| resolve_path(s, root));
    if target.is_none() {
        let plan_dir = abs_plan.parent().unwrap_or(root);
        for line in plan_lines.iter().take(15) {
            if let Some(cap) = spec_re.captures(line) {
                let cand = lexical_abs(&plan_dir.join(&cap[1]));
                if cand.is_file() {
                    target = Some(cand);
                    break;
                }
            }
        }
    }
    let Some(abs_spec) = target else {
        return Ok(HashMap::new());
    };
    if !abs_spec.is_file() {
        return Err(format!("Spec file not found: {}", spec_path.unwrap_or("")));
    }
    Ok(parse_spec_contracts(&abs_spec))
}

// ------------------------------------------------------------------ Python assert AST & ANTI-2

#[derive(Clone, Debug, PartialEq)]
enum PyTok {
    Ident(String),
    Num(i64, bool), // value, is_float
    Str(String),
    Bool(bool),
    NoneLit,
    LParen,
    RParen,
    LBracket,
    RBracket,
    LBrace,
    RBrace,
    Comma,
    Colon,
    Dot,
    Assign,
    Eq,
    NotEq,
    Lt,
    LtE,
    Gt,
    GtE,
    Plus,
    Minus,
    Star,
    Slash,
    DoubleSlash,
    Percent,
    Pow,
    Amp,
    Pipe,
    Caret,
    Tilde,
    LShift,
    RShift,
    And,
    Or,
    Not,
    Is,
    In,
    If,
    Else,
}

fn tokenize_py_ident_or_kw(chars: &[char], i: &mut usize) -> PyTok {
    let start = *i;
    while *i < chars.len() && (chars[*i].is_alphanumeric() || chars[*i] == '_') {
        *i += 1;
    }
    let word: String = chars[start..*i].iter().collect();
    match word.as_str() {
        "True" => PyTok::Bool(true),
        "False" => PyTok::Bool(false),
        "None" => PyTok::NoneLit,
        "and" => PyTok::And,
        "or" => PyTok::Or,
        "not" => PyTok::Not,
        "is" => PyTok::Is,
        "in" => PyTok::In,
        "if" => PyTok::If,
        "else" => PyTok::Else,
        _ => PyTok::Ident(word),
    }
}

fn tokenize_py_string(chars: &[char], i: &mut usize) -> Result<PyTok, String> {
    let q = chars[*i];
    let triple = *i + 2 < chars.len() && chars[*i + 1] == q && chars[*i + 2] == q;
    *i += if triple { 3 } else { 1 };
    let mut val = String::new();
    while *i < chars.len() {
        if triple && *i + 2 < chars.len() && chars[*i] == q && chars[*i + 1] == q && chars[*i + 2] == q {
            *i += 3;
            return Ok(PyTok::Str(val));
        }
        if !triple && chars[*i] == q {
            *i += 1;
            return Ok(PyTok::Str(val));
        }
        if chars[*i] == '\\' && *i + 1 < chars.len() {
            val.push(chars[*i + 1]);
            *i += 2;
        } else {
            val.push(chars[*i]);
            *i += 1;
        }
    }
    Err("unterminated string literal".to_string())
}

fn tokenize_py_number(chars: &[char], i: &mut usize) -> PyTok {
    let start = *i;
    let mut is_float = false;
    while *i < chars.len() && (chars[*i].is_ascii_alphanumeric() || matches!(chars[*i], '.' | '_')) {
        if chars[*i] == '.' {
            is_float = true;
        }
        *i += 1;
    }
    let raw: String = chars[start..*i].iter().filter(|&&c| c != '_').collect();
    let num = raw.parse::<i64>().unwrap_or(1);
    PyTok::Num(num, is_float)
}

fn tokenize_py_op(chars: &[char], i: &mut usize) -> Result<PyTok, String> {
    let ch = chars[*i];
    let nxt = chars.get(*i + 1).copied();
    let tok = match (ch, nxt) {
        ('=', Some('=')) => { *i += 2; PyTok::Eq }
        ('!', Some('=')) => { *i += 2; PyTok::NotEq }
        ('<', Some('=')) => { *i += 2; PyTok::LtE }
        ('>', Some('=')) => { *i += 2; PyTok::GtE }
        ('<', Some('<')) => { *i += 2; PyTok::LShift }
        ('>', Some('>')) => { *i += 2; PyTok::RShift }
        ('*', Some('*')) => { *i += 2; PyTok::Pow }
        ('/', Some('/')) => { *i += 2; PyTok::DoubleSlash }
        ('(', _) => { *i += 1; PyTok::LParen }
        (')', _) => { *i += 1; PyTok::RParen }
        ('[', _) => { *i += 1; PyTok::LBracket }
        (']', _) => { *i += 1; PyTok::RBracket }
        ('{', _) => { *i += 1; PyTok::LBrace }
        ('}', _) => { *i += 1; PyTok::RBrace }
        (',', _) => { *i += 1; PyTok::Comma }
        (':', _) => { *i += 1; PyTok::Colon }
        ('.', _) => { *i += 1; PyTok::Dot }
        ('=', _) => { *i += 1; PyTok::Assign }
        ('<', _) => { *i += 1; PyTok::Lt }
        ('>', _) => { *i += 1; PyTok::Gt }
        ('+', _) => { *i += 1; PyTok::Plus }
        ('-', _) => { *i += 1; PyTok::Minus }
        ('*', _) => { *i += 1; PyTok::Star }
        ('/', _) => { *i += 1; PyTok::Slash }
        ('%', _) => { *i += 1; PyTok::Percent }
        ('&', _) => { *i += 1; PyTok::Amp }
        ('|', _) => { *i += 1; PyTok::Pipe }
        ('^', _) => { *i += 1; PyTok::Caret }
        ('~', _) => { *i += 1; PyTok::Tilde }
        _ => return Err(format!("unexpected character '{}'", ch)),
    };
    Ok(tok)
}

fn tokenize_py_expr(src: &str) -> Result<Vec<PyTok>, String> {
    let chars: Vec<char> = src.chars().collect();
    let (mut toks, mut i) = (Vec::new(), 0usize);
    while i < chars.len() {
        let ch = chars[i];
        if ch.is_whitespace() {
            i += 1;
            continue;
        }
        if ch == '#' {
            break;
        }
        if matches!(ch, 'r' | 'R' | 'f' | 'F' | 'b' | 'B' | 'u' | 'U')
            && chars.get(i + 1).is_some_and(|&c| c == '\'' || c == '"')
        {
            i += 1;
            toks.push(tokenize_py_string(&chars, &mut i)?);
        } else if ch == '\'' || ch == '"' {
            toks.push(tokenize_py_string(&chars, &mut i)?);
        } else if ch.is_ascii_digit() {
            toks.push(tokenize_py_number(&chars, &mut i));
        } else if ch.is_alphabetic() || ch == '_' {
            toks.push(tokenize_py_ident_or_kw(&chars, &mut i));
        } else {
            toks.push(tokenize_py_op(&chars, &mut i)?);
        }
    }
    Ok(toks)
}

#[derive(Clone, Debug, PartialEq)]
enum PyConst {
    Bool(bool),
    Int(i64),
    Float,
    Str(String),
    NoneVal,
}

#[derive(Clone, Copy, Debug, PartialEq)]
enum CmpOp {
    Eq,
    NotEq,
    Lt,
    LtE,
    Gt,
    GtE,
    Is,
    IsNot,
    In,
    NotIn,
}

#[derive(Clone, Debug, PartialEq)]
enum PyExpr {
    Const(PyConst),
    Name(String),
    List(Vec<PyExpr>),
    Tuple(Vec<PyExpr>),
    Set(Vec<PyExpr>),
    Dict(Vec<(PyExpr, PyExpr)>),
    Attr(Box<PyExpr>, String),
    Subscript(Box<PyExpr>, Box<PyExpr>),
    Call(Box<PyExpr>, Vec<PyExpr>),
    Unary(String, Box<PyExpr>),
    Binary(String, Box<PyExpr>, Box<PyExpr>),
    Compare(Box<PyExpr>, Vec<(CmpOp, PyExpr)>),
    BoolOp(bool, Vec<PyExpr>), // true = Or, false = And
    IfExp(Box<PyExpr>, Box<PyExpr>, Box<PyExpr>),
}

struct PyParser {
    toks: Vec<PyTok>,
    pos: usize,
}

impl PyParser {
    fn peek(&self) -> Option<&PyTok> {
        self.toks.get(self.pos)
    }

    fn eat(&mut self, expected: &PyTok) -> bool {
        if self.peek() == Some(expected) {
            self.pos += 1;
            true
        } else {
            false
        }
    }

    fn parse_expr(&mut self) -> Result<PyExpr, String> {
        let body = self.parse_or()?;
        if self.eat(&PyTok::If) {
            let cond = self.parse_or()?;
            if !self.eat(&PyTok::Else) {
                return Err("expected 'else'".to_string());
            }
            let orelse = self.parse_expr()?;
            return Ok(PyExpr::IfExp(Box::new(cond), Box::new(body), Box::new(orelse)));
        }
        Ok(body)
    }

    fn parse_or(&mut self) -> Result<PyExpr, String> {
        let first = self.parse_and()?;
        let mut vals = vec![first];
        while self.eat(&PyTok::Or) {
            vals.push(self.parse_and()?);
        }
        Ok(if vals.len() == 1 { vals.remove(0) } else { PyExpr::BoolOp(true, vals) })
    }

    fn parse_and(&mut self) -> Result<PyExpr, String> {
        let first = self.parse_not()?;
        let mut vals = vec![first];
        while self.eat(&PyTok::And) {
            vals.push(self.parse_not()?);
        }
        Ok(if vals.len() == 1 { vals.remove(0) } else { PyExpr::BoolOp(false, vals) })
    }

    fn parse_not(&mut self) -> Result<PyExpr, String> {
        if self.eat(&PyTok::Not) {
            return Ok(PyExpr::Unary("not".to_string(), Box::new(self.parse_not()?)));
        }
        self.parse_compare()
    }

    fn try_cmp_op(&mut self) -> Option<CmpOp> {
        let op = match self.peek()? {
            PyTok::Eq => CmpOp::Eq,
            PyTok::NotEq => CmpOp::NotEq,
            PyTok::Lt => CmpOp::Lt,
            PyTok::LtE => CmpOp::LtE,
            PyTok::Gt => CmpOp::Gt,
            PyTok::GtE => CmpOp::GtE,
            PyTok::In => CmpOp::In,
            PyTok::Is => {
                self.pos += 1;
                return Some(if self.eat(&PyTok::Not) { CmpOp::IsNot } else { CmpOp::Is });
            }
            PyTok::Not if self.toks.get(self.pos + 1) == Some(&PyTok::In) => {
                self.pos += 2;
                return Some(CmpOp::NotIn);
            }
            _ => return None,
        };
        self.pos += 1;
        Some(op)
    }

    fn parse_compare(&mut self) -> Result<PyExpr, String> {
        let left = self.parse_bitor()?;
        let mut pairs = Vec::new();
        while let Some(op) = self.try_cmp_op() {
            pairs.push((op, self.parse_bitor()?));
        }
        Ok(if pairs.is_empty() { left } else { PyExpr::Compare(Box::new(left), pairs) })
    }

    fn parse_bitor(&mut self) -> Result<PyExpr, String> {
        let mut left = self.parse_bitxor()?;
        while self.eat(&PyTok::Pipe) {
            left = PyExpr::Binary("|".into(), Box::new(left), Box::new(self.parse_bitxor()?));
        }
        Ok(left)
    }

    fn parse_bitxor(&mut self) -> Result<PyExpr, String> {
        let mut left = self.parse_bitand()?;
        while self.eat(&PyTok::Caret) {
            left = PyExpr::Binary("^".into(), Box::new(left), Box::new(self.parse_bitand()?));
        }
        Ok(left)
    }

    fn parse_bitand(&mut self) -> Result<PyExpr, String> {
        let mut left = self.parse_shift()?;
        while self.eat(&PyTok::Amp) {
            left = PyExpr::Binary("&".into(), Box::new(left), Box::new(self.parse_shift()?));
        }
        Ok(left)
    }

    fn parse_shift(&mut self) -> Result<PyExpr, String> {
        let mut left = self.parse_arith()?;
        loop {
            let op = match self.peek() {
                Some(PyTok::LShift) => "<<",
                Some(PyTok::RShift) => ">>",
                _ => break,
            };
            self.pos += 1;
            left = PyExpr::Binary(op.into(), Box::new(left), Box::new(self.parse_arith()?));
        }
        Ok(left)
    }

    fn parse_arith(&mut self) -> Result<PyExpr, String> {
        let mut left = self.parse_term()?;
        loop {
            let op = match self.peek() {
                Some(PyTok::Plus) => "+",
                Some(PyTok::Minus) => "-",
                _ => break,
            };
            self.pos += 1;
            left = PyExpr::Binary(op.into(), Box::new(left), Box::new(self.parse_term()?));
        }
        Ok(left)
    }

    fn parse_term(&mut self) -> Result<PyExpr, String> {
        let mut left = self.parse_unary()?;
        loop {
            let op = match self.peek() {
                Some(PyTok::Star) => "*",
                Some(PyTok::Slash) => "/",
                Some(PyTok::DoubleSlash) => "//",
                Some(PyTok::Percent) => "%",
                _ => break,
            };
            self.pos += 1;
            left = PyExpr::Binary(op.into(), Box::new(left), Box::new(self.parse_unary()?));
        }
        Ok(left)
    }

    fn parse_unary(&mut self) -> Result<PyExpr, String> {
        let op = match self.peek() {
            Some(PyTok::Plus) => "+",
            Some(PyTok::Minus) => "-",
            Some(PyTok::Tilde) => "~",
            _ => return self.parse_power(),
        };
        self.pos += 1;
        Ok(PyExpr::Unary(op.into(), Box::new(self.parse_unary()?)))
    }

    fn parse_power(&mut self) -> Result<PyExpr, String> {
        let left = self.parse_postfix()?;
        if self.eat(&PyTok::Pow) {
            return Ok(PyExpr::Binary("**".into(), Box::new(left), Box::new(self.parse_unary()?)));
        }
        Ok(left)
    }

    fn parse_call_args(&mut self) -> Result<Vec<PyExpr>, String> {
        let mut args = Vec::new();
        while !self.eat(&PyTok::RParen) {
            let _ = self.eat(&PyTok::Star) || self.eat(&PyTok::Pow);
            let expr = self.parse_expr()?;
            if matches!(expr, PyExpr::Name(_)) && self.eat(&PyTok::Assign) {
                args.push(self.parse_expr()?);
            } else {
                args.push(expr);
            }
            if !self.eat(&PyTok::Comma) {
                if !self.eat(&PyTok::RParen) {
                    return Err("expected ')' or ',' in call".to_string());
                }
                break;
            }
        }
        Ok(args)
    }

    fn parse_postfix(&mut self) -> Result<PyExpr, String> {
        let mut expr = self.parse_atom()?;
        loop {
            if self.eat(&PyTok::Dot) {
                let Some(PyTok::Ident(name)) = self.toks.get(self.pos).cloned() else {
                    return Err("expected attribute name".to_string());
                };
                self.pos += 1;
                expr = PyExpr::Attr(Box::new(expr), name);
            } else if self.eat(&PyTok::LParen) {
                let args = self.parse_call_args()?;
                expr = PyExpr::Call(Box::new(expr), args);
            } else if self.eat(&PyTok::LBracket) {
                let idx = if self.eat(&PyTok::Colon) {
                    PyExpr::Const(PyConst::NoneVal)
                } else {
                    let e = self.parse_expr()?;
                    if self.eat(&PyTok::Colon) {
                        if !matches!(self.peek(), Some(PyTok::RBracket) | Some(PyTok::Colon)) {
                            let _ = self.parse_expr()?;
                        }
                        if self.eat(&PyTok::Colon) && self.peek() != Some(&PyTok::RBracket) {
                            let _ = self.parse_expr()?;
                        }
                    }
                    e
                };
                if !self.eat(&PyTok::RBracket) {
                    return Err("expected ']'".to_string());
                }
                expr = PyExpr::Subscript(Box::new(expr), Box::new(idx));
            } else {
                break;
            }
        }
        Ok(expr)
    }

    fn parse_seq_items(&mut self, end_tok: &PyTok) -> Result<(Vec<PyExpr>, bool), String> {
        let (mut items, mut trailing_comma) = (Vec::new(), false);
        while self.peek() != Some(end_tok) {
            items.push(self.parse_expr()?);
            if self.eat(&PyTok::Comma) {
                trailing_comma = true;
            } else {
                trailing_comma = false;
                break;
            }
        }
        if !self.eat(end_tok) {
            return Err("unclosed container".to_string());
        }
        Ok((items, trailing_comma))
    }

    fn parse_brace(&mut self) -> Result<PyExpr, String> {
        if self.eat(&PyTok::RBrace) {
            return Ok(PyExpr::Dict(Vec::new()));
        }
        let first = self.parse_expr()?;
        if self.eat(&PyTok::Colon) {
            let v0 = self.parse_expr()?;
            let mut pairs = vec![(first, v0)];
            while self.eat(&PyTok::Comma) && self.peek() != Some(&PyTok::RBrace) {
                let k = self.parse_expr()?;
                if !self.eat(&PyTok::Colon) {
                    return Err("expected ':' in dict".to_string());
                }
                pairs.push((k, self.parse_expr()?));
            }
            if !self.eat(&PyTok::RBrace) {
                return Err("expected '}'".to_string());
            }
            return Ok(PyExpr::Dict(pairs));
        }
        let mut items = vec![first];
        while self.eat(&PyTok::Comma) && self.peek() != Some(&PyTok::RBrace) {
            items.push(self.parse_expr()?);
        }
        if !self.eat(&PyTok::RBrace) {
            return Err("expected '}'".to_string());
        }
        Ok(PyExpr::Set(items))
    }

    fn parse_atom(&mut self) -> Result<PyExpr, String> {
        let Some(tok) = self.toks.get(self.pos).cloned() else {
            return Err("unexpected EOF".to_string());
        };
        self.pos += 1;
        match tok {
            PyTok::Bool(b) => Ok(PyExpr::Const(PyConst::Bool(b))),
            PyTok::Num(n, is_f) => Ok(PyExpr::Const(if is_f { PyConst::Float } else { PyConst::Int(n) })),
            PyTok::Str(s) => Ok(PyExpr::Const(PyConst::Str(s))),
            PyTok::NoneLit => Ok(PyExpr::Const(PyConst::NoneVal)),
            PyTok::Ident(n) => Ok(PyExpr::Name(n)),
            PyTok::LBracket => Ok(PyExpr::List(self.parse_seq_items(&PyTok::RBracket)?.0)),
            PyTok::LBrace => self.parse_brace(),
            PyTok::LParen => {
                let (mut items, comma) = self.parse_seq_items(&PyTok::RParen)?;
                if items.len() == 1 && !comma {
                    Ok(items.remove(0))
                } else {
                    Ok(PyExpr::Tuple(items))
                }
            }
            _ => Err("invalid syntax".to_string()),
        }
    }
}

fn is_const_expr(expr: &PyExpr) -> bool {
    match expr {
        PyExpr::Const(_) => true,
        PyExpr::List(els) | PyExpr::Tuple(els) | PyExpr::Set(els) => els.iter().all(is_const_expr),
        PyExpr::Dict(pairs) => pairs.iter().all(|(k, v)| is_const_expr(k) && is_const_expr(v)),
        _ => false,
    }
}

fn is_len_call(expr: &PyExpr) -> bool {
    matches!(expr, PyExpr::Call(f, _) if matches!(f.as_ref(), PyExpr::Name(n) if n == "len"))
}

fn is_const_zero(expr: &PyExpr) -> bool {
    matches!(expr, PyExpr::Const(PyConst::Int(0)))
}

fn compare_anti2_reason(left: &PyExpr, pairs: &[(CmpOp, PyExpr)]) -> Option<&'static str> {
    if is_const_expr(left) && pairs.iter().all(|(_, c)| is_const_expr(c)) {
        return Some("constant-only comparison");
    }
    if pairs.len() == 1 {
        let (op, right) = (&pairs[0].0, &pairs[0].1);
        if (is_len_call(left) && *op == CmpOp::GtE && is_const_zero(right))
            || (is_len_call(right) && *op == CmpOp::LtE && is_const_zero(left))
        {
            return Some("len(...) >= 0 always true");
        }
        if matches!(op, CmpOp::Eq | CmpOp::Is | CmpOp::GtE | CmpOp::LtE) && left == right {
            return Some("reflexive self-comparison");
        }
    }
    None
}

fn anti2_reason(expr: &PyExpr) -> Option<&'static str> {
    match expr {
        PyExpr::Const(PyConst::Bool(true)) => Some("constant truthy literal"),
        PyExpr::Const(PyConst::Int(n)) if *n != 0 => Some("constant truthy literal"),
        PyExpr::Const(PyConst::Float) => Some("constant truthy literal"),
        PyExpr::Const(PyConst::Str(s)) if !s.is_empty() => Some("constant truthy literal"),
        PyExpr::List(els) | PyExpr::Tuple(els) | PyExpr::Set(els) if !els.is_empty() && is_const_expr(expr) => {
            Some("constant non-empty container")
        }
        PyExpr::Compare(left, pairs) => compare_anti2_reason(left, pairs),
        PyExpr::BoolOp(true, vals) => vals.iter().any(|v| anti2_reason(v).is_some()).then_some("boolean OR tautology"),
        PyExpr::BoolOp(false, vals) => vals.iter().all(|v| anti2_reason(v).is_some()).then_some("boolean AND tautology"),
        _ => None,
    }
}

fn check_assert_snippet(snip: &str, lineno: usize, task_id: &str, errs: &mut Vec<String>) {
    let body = snip.trim().strip_prefix("assert ").unwrap_or("").trim();
    let toks = match tokenize_py_expr(body) {
        Ok(t) if !t.is_empty() => t,
        Ok(_) => {
            errs.push(format!("L{} [{}]: invalid Python assert syntax (empty): {}", lineno, task_id, snip));
            return;
        }
        Err(msg) => {
            errs.push(format!("L{} [{}]: invalid Python assert syntax ({}): {}", lineno, task_id, msg, snip));
            return;
        }
    };
    let mut parser = PyParser { toks, pos: 0 };
    let test = match parser.parse_expr() {
        Ok(e) => e,
        Err(msg) => {
            errs.push(format!("L{} [{}]: invalid Python assert syntax ({}): {}", lineno, task_id, msg, snip));
            return;
        }
    };
    if parser.eat(&PyTok::Comma) {
        if let Err(msg) = parser.parse_expr() {
            errs.push(format!("L{} [{}]: invalid Python assert syntax ({}): {}", lineno, task_id, msg, snip));
            return;
        }
    }
    if parser.pos != parser.toks.len() {
        errs.push(format!("L{} [{}]: invalid Python assert syntax (trailing tokens): {}", lineno, task_id, snip));
        return;
    }
    if let Some(reason) = anti2_reason(&test) {
        errs.push(format!("L{} [{}]: ANTI-2 blind assertion ({}): {}", lineno, task_id, reason, snip));
    }
}

fn verify_task_asserts(task_id: &str, t_lines: &[(usize, String, &'static str)], errs: &mut Vec<String>) {
    let mut in_assert_block = false;
    for (lineno, line, _) in t_lines {
        let low = line.trim().to_lowercase();
        if low.starts_with("- ca góc hiểm") || low.starts_with("ca góc hiểm") {
            in_assert_block = true;
        } else if line.trim().starts_with("- ")
            && !low.starts_with("- ca hiểm")
            && !low.starts_with("- tiêu chí")
            && !low.starts_with("- assert")
            && !low.starts_with("- `assert ")
        {
            in_assert_block = false;
        }
        let is_check = low.starts_with("- tiêu chí:")
            || low.starts_with("tiêu chí:")
            || low.starts_with("- assert:")
            || low.starts_with("assert:")
            || low.starts_with("- assert ")
            || low.starts_with("assert ")
            || (in_assert_block && low.starts_with("- `assert "));
        if !is_check {
            continue;
        }
        let mut snippets: Vec<String> = backtick_re()
            .captures_iter(line)
            .map(|c| c[1].trim().to_string())
            .filter(|s| s.starts_with("assert "))
            .collect();
        if snippets.is_empty() {
            let stripped = line.trim().trim_start_matches('-').trim();
            if stripped.starts_with("assert ") {
                snippets.push(stripped.to_string());
            } else if let Some((_, after)) = stripped.split_once(':') {
                let a = after.trim();
                if a.starts_with("assert ") {
                    snippets.push(a.to_string());
                }
            }
        }
        for snip in snippets {
            check_assert_snippet(&snip, *lineno, task_id, errs);
        }
    }
}

// ------------------------------------------------------------------ verify_plan

fn is_new_file_in_task(t_lines: &[(usize, String, &'static str)], rel_path: &str) -> bool {
    let norm = norm_rel(rel_path);
    let base = Path::new(&norm).file_name().and_then(|s| s.to_str()).unwrap_or("");
    let mut has_unscoped_write = false;
    for (_, line, sec) in t_lines {
        if *sec == "sinh_ra" && extract_paths(line, true).iter().any(|p| norm_rel(p) == norm) {
            return true;
        }
        for clause in line.split(';') {
            if !write_kw_re().is_match(clause) {
                continue;
            }
            if clause.contains(&norm) || (!base.is_empty() && clause.contains(base)) {
                return true;
            }
            if extract_paths(clause, true).is_empty() {
                has_unscoped_write = true;
            }
        }
    }
    let joined: String = t_lines.iter().map(|(_, l, _)| l.as_str()).collect::<Vec<_>>().join("\n");
    has_unscoped_write && !edit_kw_re().is_match(&joined)
}

fn strip_anchor_sym(token: &str) -> Option<String> {
    let mut clean = token.trim().trim_matches('`').to_string();
    if let Some(stripped) = clean.strip_suffix("()") {
        clean = stripped.to_string();
    }
    if clean.contains(':') && !clean.starts_with("http") {
        if let Some((head, tail)) = clean.split_once(':') {
            if line_only_re().is_match(tail) {
                clean = head.to_string();
            }
        }
    }
    if clean.is_empty()
        || TOOL_TOKENS.contains(&clean.as_str())
        || clean.starts_with('-')
        || line_only_re().is_match(&clean)
        || is_file_like(&clean)
        || !ident_re().is_match(&clean)
    {
        None
    } else {
        Some(clean)
    }
}

fn check_anchor_line_bounds(
    token: &str,
    active_file: Option<&str>,
    root: &Path,
    lineno: usize,
    task_id: &str,
    errs: &mut Vec<String>,
) {
    let Some(af) = active_file else {
        return;
    };
    let abs_p = resolve_path(af, root);
    let line_cap_re = Regex::new(r"^L?(\d+)(?:-L?(\d+))?$").expect("valid");
    let Some(cap) = line_cap_re.captures(token.trim()) else {
        return;
    };
    if !abs_p.is_file() {
        return;
    }
    let start_ln: usize = cap[1].parse().unwrap_or(0);
    let total = fs::read_to_string(&abs_p).map(|s| s.lines().count()).unwrap_or(0);
    if total > 0 && start_ln > total {
        errs.push(format!("L{} [{}]: anchor line L{} exceeds {} ({} lines)", lineno, task_id, start_ln, af, total));
    }
}

fn check_neo_symbol(
    sym: &str,
    active_file: Option<&str>,
    task: &Task,
    lineno: usize,
    root: &Path,
    spec_syms: &HashMap<String, HashSet<String>>,
    errs: &mut Vec<String>,
) {
    let candidates: Vec<String> = match active_file {
        Some(af) => vec![af.to_string()],
        None => task.vung_file.clone(),
    };
    let code_files: Vec<String> = candidates
        .into_iter()
        .filter(|f| is_code_ext(&file_ext_lower(f)))
        .collect();
    if code_files.is_empty() {
        return;
    }
    let available: Vec<HashSet<String>> = code_files
        .iter()
        .filter_map(|f| known_symbols_for_file(f, root, spec_syms))
        .collect();
    if available.is_empty() {
        return;
    }
    let tail = sym.rsplit('.').next().unwrap_or(sym);
    if !available.iter().any(|ks| ks.contains(sym) || ks.contains(tail)) {
        errs.push(format!("L{} [{}]: missing symbol `{}` in `{}`", lineno, task.ma, sym, code_files.join(", ")));
    }
}

fn verify_neo_lines(
    task: &Task,
    t_lines: &[(usize, String, &'static str)],
    root: &Path,
    spec_syms: &HashMap<String, HashSet<String>>,
    errs: &mut Vec<String>,
) {
    for (lineno, line, sec) in t_lines {
        if *sec != "neo" {
            continue;
        }
        let mut active_file: Option<String> = None;
        for cap in backtick_re().captures_iter(line) {
            let bt = &cap[1];
            let base_bt = bt.split(':').next().unwrap_or("");
            if is_file_like(base_bt) {
                let nf = norm_rel(base_bt);
                active_file = Some(nf.clone());
                if let Some((_, tail)) = bt.split_once(':') {
                    check_anchor_line_bounds(tail, Some(&nf), root, *lineno, &task.ma, errs);
                }
                continue;
            }
            if line_only_re().is_match(bt.trim()) {
                check_anchor_line_bounds(bt, active_file.as_deref(), root, *lineno, &task.ma, errs);
                continue;
            }
            if let Some(sym) = strip_anchor_sym(bt) {
                check_neo_symbol(&sym, active_file.as_deref(), task, *lineno, root, spec_syms, errs);
            }
        }
    }
}

fn verify_single_task(
    task: &Task,
    t_lines: &[(usize, String, &'static str)],
    up_files: &HashSet<String>,
    root: &Path,
    spec_syms: &HashMap<String, HashSet<String>>,
    errs: &mut Vec<String>,
) {
    let head_ln = t_lines.first().map(|x| x.0).unwrap_or(1);
    let mut created_paths = up_files.clone();
    for f in &task.sinh_ra {
        created_paths.insert(norm_rel(f));
    }
    for rel in &task.vung_file {
        let is_created = created_paths.contains(&norm_rel(rel)) || is_new_file_in_task(t_lines, rel);
        if !is_created && !resolve_path(rel, root).is_file() {
            errs.push(format!("L{} [{}]: Chạm file not found on disk: {}", head_ln, task.ma, rel));
        }
    }
    for ref_rel in &task.tham_chieu {
        let Some(known) = known_symbols_for_file(ref_rel, root, spec_syms) else {
            if !up_files.contains(&norm_rel(ref_rel)) {
                errs.push(format!("L{} [{}]: reference file not found: {}", head_ln, task.ma, ref_rel));
            }
            continue;
        };
        if let Some(syms) = task.tham_chieu_syms.get(ref_rel) {
            for sym in syms {
                let tail = sym.rsplit('.').next().unwrap_or(sym.as_str());
                if !known.contains(sym.as_str()) && !known.contains(tail) {
                    errs.push(format!("L{} [{}]: missing symbol `{}` in reference `{}`", head_ln, task.ma, sym, ref_rel));
                }
            }
        }
    }
    verify_neo_lines(task, t_lines, root, spec_syms, errs);
    verify_task_asserts(&task.ma, t_lines, errs);
}

// ------------------------------------------------------------------ protected ops parser

const ALLOWED_GIT_PROTECTED_OPS: &[&str] = &[
    "git:worktree-clean",
    "git:worktree-reset",
    "git:repo-clean",
    "git:repo-reset",
    "git:push",
];

/// Validate a normalized protected-operation key against the closed Git/MCP allowlist.
pub(crate) fn is_valid_protected_op_key(key: &str) -> bool {
    if key.is_empty() || key.chars().any(char::is_whitespace) || key.contains(['*', '?', '/', '\\']) {
        return false;
    }
    if tier1_forbidden_op_re().is_match(key) {
        return false;
    }
    if ALLOWED_GIT_PROTECTED_OPS.contains(&key) {
        return true;
    }
    let Some(cap) = mcp_op_key_re().captures(key) else {
        return false;
    };
    let server = &cap[1];
    let tool = cap.get(2).map(|m| m.as_str());
    !matches!(server, "all" | "any") && !matches!(tool, Some("all" | "any"))
}

fn strip_html_comments_line(raw_line: &str, in_comment: &mut bool) -> String {
    let mut line = raw_line;
    if *in_comment {
        let Some((_before, after)) = line.split_once("-->") else {
            return String::new();
        };
        line = after;
        *in_comment = false;
    }
    let cleaned = html_comment_inline_re().replace_all(line, "");
    if let Some((before, _after)) = cleaned.split_once("<!--") {
        *in_comment = true;
        return before.to_string();
    }
    cleaned.into_owned()
}

fn is_empty_ops_indicator(trimmed: &str) -> bool {
    let low = trimmed.to_lowercase();
    let check = low
        .strip_prefix("- ")
        .or_else(|| low.strip_prefix("* "))
        .map(str::trim)
        .unwrap_or(low.as_str());
    matches!(check, "không có" | "(không có)" | "none" | "(none)")
}

fn parse_protected_op_item(lineno: usize, trimmed: &str) -> Result<(String, String), String> {
    let body = trimmed
        .strip_prefix("- ")
        .or_else(|| trimmed.strip_prefix("* "))
        .ok_or_else(|| format!("L{}: protected operation item must start with `- ` or `* `", lineno))?
        .trim();
    let Some(m) = protected_op_delim_re().find(body) else {
        return Err(format!("L{}: protected operation item missing ` — ` or `: ` delimiter", lineno));
    };
    let raw_key = body[..m.start()].trim();
    let unwrapped = raw_key
        .strip_prefix('`')
        .and_then(|s| s.strip_suffix('`'))
        .map(str::trim)
        .unwrap_or(raw_key);
    let key = unwrapped.to_lowercase();
    let reason = body[m.end()..].trim();
    if reason.chars().count() < 3 {
        return Err(format!("L{}: protected operation `{}` requires a reason (>= 3 chars)", lineno, key));
    }
    if !is_valid_protected_op_key(&key) {
        return Err(format!("L{}: disallowed or unknown protected operation key `{}`", lineno, key));
    }
    Ok((key, reason.to_string()))
}

fn compute_ops_sha256(entries: &[(String, String)]) -> (Vec<String>, String) {
    let mut seen = HashSet::new();
    let mut keys = Vec::new();
    let mut lines = Vec::new();
    for (key, reason) in entries {
        if seen.insert(key.clone()) {
            let norm_reason = reason.split_whitespace().collect::<Vec<_>>().join(" ");
            lines.push(format!("{} | {}", key, norm_reason));
            keys.push(key.clone());
        }
    }
    let digest = format!("{:x}", Sha256::digest(lines.join("\n").as_bytes()));
    (keys, digest)
}

/// Parse and validate `## Quyền lệnh bảo vệ` / `## Protected Operations` in a Plan document.
pub(crate) fn parse_protected_ops_section(text: &str) -> Result<(Vec<String>, Option<String>), Vec<String>> {
    let (mut in_sec, mut fence, mut in_comment) = (false, None::<&'static str>, false);
    let (mut entries, mut errs) = (Vec::new(), Vec::new());
    for (idx, raw_line) in text.trim_start_matches('\u{feff}').lines().enumerate() {
        let (nf, toggled) = update_fence(fence, raw_line);
        fence = nf;
        if toggled || fence.is_some() {
            continue;
        }
        let cleaned = strip_html_comments_line(raw_line, &mut in_comment);
        let trimmed = cleaned.trim();
        if !in_sec {
            in_sec = protected_ops_heading_re().is_match(trimmed);
            continue;
        }
        if h2_heading_re().is_match(trimmed) {
            break;
        }
        if trimmed.is_empty() || is_empty_ops_indicator(trimmed) {
            continue;
        }
        match parse_protected_op_item(idx + 1, trimmed) {
            Ok(pair) => entries.push(pair),
            Err(err) => errs.push(err),
        }
    }
    if !errs.is_empty() {
        return Err(errs);
    }
    if entries.is_empty() {
        return Ok((Vec::new(), None));
    }
    let (keys, sha) = compute_ops_sha256(&entries);
    Ok((keys, Some(sha)))
}

fn verify_plan(plan_path: &str, root_dir: Option<&str>, spec_path: Option<&str>, default_root: &Path) -> (i32, Vec<String>) {
    let root = resolve_root_dir(Some(plan_path), spec_path, root_dir, default_root);
    let abs_plan = resolve_path(plan_path, &root);
    if !abs_plan.is_file() {
        return (1, vec![format!("Plan file not found: {}", plan_path)]);
    }
    let Ok(raw) = fs::read_to_string(&abs_plan) else {
        return (1, vec![format!("Plan file not found: {}", plan_path)]);
    };
    let plan_lines: Vec<String> = raw.lines().map(String::from).collect();
    let spec_syms = match load_plan_spec_syms(&plan_lines, &abs_plan, &root, spec_path) {
        Ok(m) => m,
        Err(e) => return (1, vec![e]),
    };
    let tasks = doc_plan(&plan_lines);
    if tasks.is_empty() {
        return (1, vec![format!("Plan contains no tasks: {}", plan_path)]);
    }
    let line_map = map_task_lines(&plan_lines);
    let mut created_map: HashMap<String, HashSet<String>> = HashMap::new();
    for t in &tasks {
        let tl = line_map.get(&t.ma).map(Vec::as_slice).unwrap_or(&[]);
        let mut fs_set: HashSet<String> = t.vung_file.iter().filter(|f| is_new_file_in_task(tl, f)).map(|f| norm_rel(f)).collect();
        fs_set.extend(t.sinh_ra.iter().map(|f| norm_rel(f)));
        created_map.insert(t.ma.clone(), fs_set);
    }
    let ancestors = ancestor_map(&doc_phu_thuoc(&tasks));
    let mut errs = Vec::new();
    let fallback = [(1usize, String::new(), "header")];
    for t in &tasks {
        let mut up_files = HashSet::new();
        if let Some(ancs) = ancestors.get(&t.ma) {
            for anc in ancs {
                if let Some(fs) = created_map.get(anc) {
                    up_files.extend(fs.iter().cloned());
                }
            }
        }
        let tl = line_map.get(&t.ma).map(Vec::as_slice).unwrap_or(&fallback);
        verify_single_task(t, tl, &up_files, &root, &spec_syms, &mut errs);
    }
    if let Err(op_errs) = parse_protected_ops_section(&raw) {
        errs.extend(op_errs);
    }
    cli_log("plan", &format!("verify_plan -> tasks={} errors={}", tasks.len(), errs.len()));
    (if errs.is_empty() { 0 } else { 1 }, errs)
}

// ------------------------------------------------------------------ wave checker

fn dot_som_nhat<'a>(
    task: &'a Task,
    min_dot: usize,
    by_dot: &mut HashMap<usize, Vec<&'a Task>>,
    root: &Path,
    mutated_syms: &HashMap<&str, Option<HashSet<String>>>,
    tcas_mode: &str,
) -> usize {
    let syms_t = mutated_syms.get(task.ma.as_str()).and_then(Option::as_ref);
    let mut dot = min_dot;
    loop {
        let collides = by_dot.get(&dot).is_some_and(|peers| {
            peers.iter().any(|o| {
                let syms_o = mutated_syms.get(o.ma.as_str()).and_then(Option::as_ref);
                symbol_tcas_collision(&o.vung_file, &task.vung_file, syms_o, syms_t, root, tcas_mode)
                    .is_some()
            })
        });
        if !collides {
            break;
        }
        dot += 1;
    }
    by_dot.entry(dot).or_default().push(task);
    dot
}

fn chia_dot_by_phase(
    tasks: &[Task],
    root: &Path,
    mutated_syms: &HashMap<&str, Option<HashSet<String>>>,
    tcas_mode: &str,
) -> HashMap<String, usize> {
    let mut out = HashMap::new();
    let mut phases: Vec<String> = tasks.iter().map(|t| t.phase.clone()).collect();
    phases.sort_by_key(|p| {
        let num: usize = p.trim_start_matches(|c: char| !c.is_ascii_digit()).parse().unwrap_or(0);
        (num, p.clone())
    });
    phases.dedup();
    let mut nen = 0usize;
    for ph in phases {
        let mut by_dot: HashMap<usize, Vec<&Task>> = HashMap::new();
        for t in tasks.iter().filter(|t| t.phase == ph) {
            let rel = dot_som_nhat(t, 1, &mut by_dot, root, mutated_syms, tcas_mode);
            out.insert(t.ma.clone(), nen + rel);
        }
        nen += by_dot.keys().copied().max().unwrap_or(0);
    }
    out
}

fn chia_dot_with_mode(
    tasks: &[Task],
    deps: &HashMap<String, HashSet<String>>,
    root: &Path,
    tcas_mode: &str,
) -> HashMap<String, usize> {
    let mutated_syms: HashMap<&str, Option<HashSet<String>>> = tasks
        .iter()
        .map(|t| (t.ma.as_str(), extract_task_mutated_symbols_from_lines(&t.text)))
        .collect();
    if !deps.values().any(|s| !s.is_empty()) {
        return chia_dot_by_phase(tasks, root, &mutated_syms, tcas_mode);
    }
    let mut out = HashMap::new();
    let mut remaining: Vec<&Task> = tasks.iter().collect();
    let mut by_dot: HashMap<usize, Vec<&Task>> = HashMap::new();
    while !remaining.is_empty() {
        let ready: Vec<&Task> = remaining
            .iter()
            .copied()
            .filter(|t| deps.get(&t.ma).is_none_or(|ds| ds.iter().all(|c| out.contains_key(c))))
            .collect();
        let batch = if ready.is_empty() { remaining.clone() } else { ready };
        for t in batch {
            let nen = deps
                .get(&t.ma)
                .into_iter()
                .flatten()
                .filter_map(|c| out.get(c).copied())
                .max()
                .unwrap_or(0)
                + 1;
            let d = dot_som_nhat(t, nen, &mut by_dot, root, &mutated_syms, tcas_mode);
            out.insert(t.ma.clone(), d);
            remaining.retain(|x| x.ma != t.ma);
        }
    }
    out
}

#[derive(Clone, Debug)]
struct DeltaItem {
    is_remove: bool,
    paths: Vec<String>,
    names: BTreeSet<String>,
}

#[derive(Clone, Debug)]
struct WaveContracts {
    deltas: Vec<DeltaItem>,
    produces: BTreeMap<String, (usize, String)>,
    produces_syms: BTreeSet<String>,
    consumes_sigs: BTreeMap<String, (usize, String)>,
    consumes_syms: BTreeSet<String>,
}

fn split_params_count(raw_args: &str) -> usize {
    raw_args
        .split(',')
        .map(str::trim)
        .filter(|p| !p.is_empty() && *p != "self" && *p != "cls")
        .count()
}

fn extract_sigs_from_text(text: &str) -> BTreeMap<String, (usize, String)> {
    let mut sigs = BTreeMap::new();
    for cap in backtick_re().captures_iter(text) {
        let bt = cap[1].trim();
        if let Some(m) = sig_call_re().captures(bt) {
            let sym = &m[1];
            if !BUILTIN_TYPES.contains(&sym) {
                let tail = sym.rsplit('.').next().unwrap_or(sym).to_string();
                sigs.insert(tail, (split_params_count(&m[2]), bt.to_string()));
            }
        }
    }
    if sigs.is_empty() {
        let raw_call = Regex::new(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*)\)").expect("valid");
        for m in raw_call.captures_iter(text) {
            let sym = &m[1];
            if !BUILTIN_TYPES.contains(&sym) {
                sigs.insert(sym.to_string(), (split_params_count(&m[2]), m[0].to_string()));
            }
        }
    }
    sigs
}

fn extract_contract_part(
    part: &str,
    sigs: &mut BTreeMap<String, (usize, String)>,
    syms: &mut BTreeSet<String>,
) {
    let ext = extract_sigs_from_text(part);
    syms.extend(ext.keys().cloned());
    sigs.extend(ext);
    for cap in backtick_re().captures_iter(part) {
        let clean = cap[1].trim().trim_end_matches("()");
        if ident_re().is_match(clean)
            && !BUILTIN_TYPES.contains(&clean)
            && !NONE_VALUES.contains(&clean.to_lowercase().as_str())
        {
            syms.insert(clean.rsplit('.').next().unwrap_or(clean).to_string());
        }
    }
}

fn parse_giao_tiep_line(
    body: &str,
    produces: &mut BTreeMap<String, (usize, String)>,
    produces_syms: &mut BTreeSet<String>,
    consumes_sigs: &mut BTreeMap<String, (usize, String)>,
    consumes_syms: &mut BTreeSet<String>,
) {
    if let Some((_, prod_rest)) = body.split_once("Produces:") {
        let prod_part = prod_rest.split('|').next().unwrap_or("");
        extract_contract_part(prod_part, produces, produces_syms);
    }
    if let Some((_, cons_rest)) = body.split_once("Consumes:") {
        let cons_part = cons_rest.split('|').next().unwrap_or("");
        extract_contract_part(cons_part, consumes_sigs, consumes_syms);
    }
}

fn parse_task_wave_contracts(task: &Task) -> WaveContracts {
    let (mut deltas, mut produces, mut produces_syms) = (Vec::new(), BTreeMap::new(), BTreeSet::new());
    let (mut consumes_sigs, mut consumes_syms) = (BTreeMap::new(), BTreeSet::new());
    for line in task.text.iter().skip(1) {
        let low = line.trim().to_lowercase();
        if low.starts_with("contract-delta:") {
            let val = line.split_once(':').map(|x| x.1.trim()).unwrap_or("");
            if NONE_VALUES.contains(&val.to_lowercase().as_str()) {
                continue;
            }
            let is_remove = remove_kw_re().is_match(val);
            let sigs = extract_sigs_from_text(val);
            let mut names: BTreeSet<String> = sigs.keys().cloned().collect();
            for cap in backtick_re().captures_iter(val) {
                let bt = cap[1].trim();
                if ident_re().is_match(bt) {
                    names.insert(bt.to_string());
                }
            }
            if !is_remove {
                produces.extend(sigs);
                produces_syms.extend(names.iter().cloned());
            }
            deltas.push(DeltaItem { is_remove, paths: extract_paths(val, false), names });
        } else if low.starts_with("giao tiếp:") {
            let body = line.split_once(':').map(|x| x.1).unwrap_or("");
            parse_giao_tiep_line(body, &mut produces, &mut produces_syms, &mut consumes_sigs, &mut consumes_syms);
        }
    }
    for syms in task.tham_chieu_syms.values() {
        for s in syms {
            consumes_syms.insert(s.rsplit('.').next().unwrap_or(s.as_str()).to_string());
        }
    }
    WaveContracts { deltas, produces, produces_syms, consumes_sigs, consumes_syms }
}

fn check_parallel_deltas(
    t1: &Task,
    c1: &WaveContracts,
    w1: usize,
    rest: &[Task],
    info: &HashMap<String, WaveContracts>,
    waves: &HashMap<String, usize>,
    errs: &mut Vec<String>,
) {
    let n1: BTreeSet<&str> = c1.deltas.iter().flat_map(|d| d.names.iter().map(String::as_str)).collect();
    let p1: BTreeSet<&str> = c1.deltas.iter().flat_map(|d| d.paths.iter().map(String::as_str)).collect();
    let prod1: BTreeSet<&str> = n1.iter().copied().chain(c1.produces_syms.iter().map(String::as_str)).collect();
    if prod1.is_empty() && p1.is_empty() {
        return;
    }
    for t2 in rest {
        let Some(c2) = info.get(&t2.ma) else { continue; };
        if waves.get(&t2.ma).copied().unwrap_or(1) != w1 {
            continue;
        }
        let n2: BTreeSet<&str> = c2.deltas.iter().flat_map(|d| d.names.iter().map(String::as_str)).collect();
        let p2: BTreeSet<&str> = c2.deltas.iter().flat_map(|d| d.paths.iter().map(String::as_str)).collect();
        let mut delta_overlap: Vec<&str> = n1.intersection(&n2).copied().chain(p1.intersection(&p2).copied()).collect();
        delta_overlap.sort();
        delta_overlap.dedup();
        if !delta_overlap.is_empty() {
            errs.push(format!("Wave {}: parallel CONTRACT-DELTA conflict between {} and {} on {}", w1, t1.ma, t2.ma, delta_overlap.join(", ")));
        }
        let prod2: BTreeSet<&str> = n2.iter().copied().chain(c2.produces_syms.iter().map(String::as_str)).collect();
        let dset: BTreeSet<&str> = delta_overlap.iter().copied().collect();
        let mut prod_overlap: Vec<&str> = prod1.intersection(&prod2).copied().filter(|s| !dset.contains(s)).collect();
        prod_overlap.sort();
        prod_overlap.dedup();
        if !prod_overlap.is_empty() {
            errs.push(format!("Wave {}: parallel Produces conflict between {} and {} on {}", w1, t1.ma, t2.ma, prod_overlap.join(", ")));
        }
    }
}

struct TaskWaveCtx<'a> {
    id: &'a str,
    contracts: &'a WaveContracts,
    wave: usize,
}

fn check_producer_consumer_pair(
    cons: &TaskWaveCtx<'_>,
    prod: &TaskWaveCtx<'_>,
    anc: &HashSet<String>,
    errs: &mut Vec<String>,
) {
    for d in &prod.contracts.deltas {
        if d.is_remove && cons.wave >= prod.wave {
            let dead: Vec<&str> = d.names.intersection(&cons.contracts.consumes_syms).map(String::as_str).collect();
            if !dead.is_empty() {
                errs.push(format!("Wave {}: {} uses {} removed by {} CONTRACT-DELTA", cons.wave, cons.id, dead.join(", "), prod.id));
            }
        }
    }
    for sym in prod.contracts.produces.keys() {
        if cons.contracts.consumes_syms.contains(sym) && (cons.wave <= prod.wave || !anc.contains(prod.id)) {
            errs.push(format!(
                "Wave {}: {} consumes `{}` produced by {} (wave {}) without upstream Cần: {}",
                cons.wave, cons.id, sym, prod.id, prod.wave, prod.id
            ));
        }
        if let (Some((pa, psig)), Some((ca, csig))) = (prod.contracts.produces.get(sym), cons.contracts.consumes_sigs.get(sym)) {
            if pa != ca {
                errs.push(format!("Signature mismatch for `{}`: {} produces `{}` while {} consumes `{}`", sym, prod.id, psig, cons.id, csig));
            }
        }
    }
}

fn check_wave(plan_path: &str, root_dir: Option<&str>, default_root: &Path) -> (i32, Vec<String>) {
    let root = resolve_root_dir(Some(plan_path), None, root_dir, default_root);
    let abs_plan = resolve_path(plan_path, &root);
    if !abs_plan.is_file() {
        return (1, vec![format!("Plan file not found: {}", plan_path)]);
    }
    let Ok(raw) = fs::read_to_string(&abs_plan) else {
        return (1, vec![format!("Plan file not found: {}", plan_path)]);
    };
    let lines: Vec<String> = raw.lines().map(String::from).collect();
    let tasks = doc_plan(&lines);
    if tasks.is_empty() {
        return (1, vec![format!("Plan contains no tasks: {}", plan_path)]);
    }
    let deps = doc_phu_thuoc(&tasks);
    let team_cfg = load_team_config(&root, &root);
    let waves = chia_dot_with_mode(&tasks, &deps, &root, &team_cfg.tcas_mode);
    let ancestors = ancestor_map(&deps);
    let info: HashMap<String, WaveContracts> = tasks.iter().map(|t| (t.ma.clone(), parse_task_wave_contracts(t))).collect();
    let mut errs = Vec::new();
    let empty_anc = HashSet::new();
    for (idx, t1) in tasks.iter().enumerate() {
        let c1 = &info[&t1.ma];
        let w1 = waves.get(&t1.ma).copied().unwrap_or(1);
        check_parallel_deltas(t1, c1, w1, &tasks[idx + 1..], &info, &waves, &mut errs);
        let cons_ctx = TaskWaveCtx { id: &t1.ma, contracts: c1, wave: w1 };
        let anc = ancestors.get(&t1.ma).unwrap_or(&empty_anc);
        for prod in &tasks {
            if prod.ma != t1.ma {
                let prod_ctx = TaskWaveCtx { id: &prod.ma, contracts: &info[&prod.ma], wave: waves.get(&prod.ma).copied().unwrap_or(1) };
                check_producer_consumer_pair(&cons_ctx, &prod_ctx, anc, &mut errs);
            }
        }
    }
    cli_log("plan", &format!("check_wave -> tasks={} errors={}", tasks.len(), errs.len()));
    (if errs.is_empty() { 0 } else { 1 }, errs)
}

// ------------------------------------------------------------------ CLI entrypoint

#[derive(Default)]
struct PlanCliOpts {
    verify_mode: bool,
    wave_mode: bool,
    flag_plan: Option<String>,
    plan_flag: Option<String>,
    plan_pos: Option<String>,
    from_spec: Option<String>,
    root_dir: Option<String>,
}

fn take_opt_val(args: &[String], i: &mut usize, flag: &str) -> Option<Option<String>> {
    let cur = args.get(*i)?;
    if cur == flag {
        *i += 1;
        if let Some(nxt) = args.get(*i) {
            if !nxt.starts_with('-') {
                *i += 1;
                return Some(Some(nxt.clone()));
            }
        }
        return Some(None);
    }
    if let Some(val) = cur.strip_prefix(&format!("{}=", flag)) {
        *i += 1;
        return Some(Some(val.to_string()));
    }
    None
}

fn take_req_val(args: &[String], i: &mut usize, flag: &str) -> Option<String> {
    let cur = args.get(*i)?;
    if cur == flag {
        let val = args.get(*i + 1)?.clone();
        *i += 2;
        return Some(val);
    }
    if let Some(val) = cur.strip_prefix(&format!("{}=", flag)) {
        *i += 1;
        return Some(val.to_string());
    }
    None
}

fn parse_plan_cli(args: &[String]) -> Option<PlanCliOpts> {
    if args.is_empty() {
        return None;
    }
    let mut opts = PlanCliOpts::default();
    let mut i = 0usize;
    while i < args.len() {
        let a = args[i].as_str();
        if matches!(a, "-h" | "--help" | "--emit-cards" | "--files" | "--refs")
            || a.starts_with("--emit-cards=")
        {
            return None;
        }
        if let Some(v) = take_opt_val(args, &mut i, "--verify-plan") {
            opts.verify_mode = true;
            if v.is_some() {
                opts.flag_plan = v;
            }
        } else if let Some(v) = take_opt_val(args, &mut i, "--check-wave") {
            opts.wave_mode = true;
            if v.is_some() && !opts.verify_mode {
                opts.flag_plan = v;
            }
        } else if let Some(v) = take_req_val(args, &mut i, "--plan") {
            opts.plan_flag = Some(v);
        } else if let Some(v) = take_req_val(args, &mut i, "--from-spec") {
            opts.from_spec = Some(v);
        } else if let Some(v) = take_req_val(args, &mut i, "--root").or_else(|| take_req_val(args, &mut i, "--root-dir")) {
            opts.root_dir = Some(v);
        } else if a.starts_with('-') {
            return None;
        } else if opts.plan_pos.is_none() {
            opts.plan_pos = Some(a.to_string());
            i += 1;
        } else {
            return None;
        }
    }
    if !opts.verify_mode && !opts.wave_mode {
        return None;
    }
    Some(opts)
}

/// Execute `tdq plan --verify-plan|--check-wave`, returning `20` for `--emit-cards`/`--files`/`--refs`.
pub fn run_plan_cmd(args: &[String], default_root: &Path) -> i32 {
    let Some(opts) = parse_plan_cli(args) else {
        return DELEGATE_EXIT;
    };
    let is_verify = opts.verify_mode;
    let plan = opts.flag_plan.or(opts.plan_flag).or(opts.plan_pos);
    let Some(plan_path) = plan else {
        let flag = if is_verify { "--verify-plan" } else { "--check-wave" };
        eprintln!("Usage error: {} requires a plan file path.", flag);
        return 2;
    };
    let (rc, errs) = if is_verify {
        verify_plan(&plan_path, opts.root_dir.as_deref(), opts.from_spec.as_deref(), default_root)
    } else {
        check_wave(&plan_path, opts.root_dir.as_deref(), default_root)
    };
    for msg in errs {
        eprintln!("{}", msg);
    }
    if rc == 0 {
        if is_verify {
            println!("OK: verified `{}` with 0 errors.", plan_path);
        } else {
            println!("OK: wave check passed for `{}`.", plan_path);
        }
    }
    rc
}

#[cfg(test)]
mod tests {
    use super::*;

    fn write_f(root: &Path, rel: &str, text: &str) -> PathBuf {
        let p = root.join(rel);
        fs::create_dir_all(p.parent().unwrap()).unwrap();
        fs::write(&p, text).unwrap();
        p
    }

    #[test]
    fn test_verify_plan_and_check_wave_parity() {
        let tmp = env::temp_dir().join(format!("tdq_plan_cmd_test_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        write_f(&tmp, "src/mod_a.py", "MAX_N = 10\n\ndef fn_a(x: int) -> int:\n    return x + 1\n");
        let good = write_f(
            &tmp,
            "docs/tdq/plan/good.md",
            "# PLAN\n## P1 — core\n- [ ] **T1.1** Work — Test: `pytest`\n  - Chạm: `src/mod_a.py`, `tests/test_a.py`\n  - Neo & Công cụ: `Edit` on `src/mod_a.py` at `fn_a()` (`L3-4`), `MAX_N`; `Write` for `tests/test_a.py`\n  - Ca góc hiểm & Assert:\n    - Tiêu chí: `assert fn_a(1) == 2 and len(items) > 0`\n",
        );
        assert_eq!(run_plan_cmd(&["--verify-plan".into(), good.to_string_lossy().into()], &tmp), 0);

        let bad_anti2 = write_f(
            &tmp,
            "docs/tdq/plan/bad_assert.md",
            "# PLAN\n## P1 — core\n- [ ] **T1.1** Work — Test: `pytest`\n  - Chạm: `src/mod_a.py`\n  - Ca góc hiểm & Assert:\n    - Tiêu chí: `assert len(res) >= 0`\n",
        );
        assert_eq!(run_plan_cmd(&["--verify-plan".into(), bad_anti2.to_string_lossy().into()], &tmp), 1);

        let bad_wave = write_f(
            &tmp,
            "docs/tdq/plan/bad_wave.md",
            "# PLAN\n## P1 — core\n- [ ] **T1.1** P — Test: `pytest`\n  - Chạm: `src/a.py`\n  - Giao tiếp: Consumes: `None` | Produces: `make_tok(id: str)`\n- [ ] **T1.2** C — Test: `pytest`\n  - Chạm: `src/b.py`\n  - Tham chiếu: `src/a.py` (`make_tok`)\n",
        );
        assert_eq!(run_plan_cmd(&["--check-wave".into(), bad_wave.to_string_lossy().into()], &tmp), 1);
        assert_eq!(run_plan_cmd(&["--emit-cards".into(), good.to_string_lossy().into()], &tmp), DELEGATE_EXIT);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_scan_py_triple_quote_and_verify_plan_utf8_no_panic() {
        let mut in_triple: Option<&'static str> = None;
        assert!(scan_py_triple_quote("def demo(): \"\"\"Hướng dẫn", &mut in_triple)); // i18n-allow
        assert_eq!(in_triple, Some("\"\"\""));
        assert!(!scan_py_triple_quote("điều kiện hệ thống\\\" giữ nguyên\"\"\"", &mut in_triple)); // i18n-allow
        assert_eq!(in_triple, None);

        let mut in_single: Option<&'static str> = None;
        assert!(scan_py_triple_quote("x = \"đã\" + '''tiện ích", &mut in_single)); // i18n-allow
        assert!(!scan_py_triple_quote("của hệ thống'''", &mut in_single)); // i18n-allow
        assert_eq!(in_single, None);

        let tmp = env::temp_dir().join(format!("tdq_plan_utf8_test_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        write_f(
            &tmp,
            "src/utf8_mod.py",
            "\"\"\"Mô-đun xử lý dữ liệu hệ thống.\"\"\"\n\ndef fn_utf8(x: int) -> int:\n    \"\"\"Hướng dẫn điều kiện thực hiện.\"\"\"\n    note = '''cấu hình đặc biệt'''\n    return x + 1\n", // i18n-allow
        );
        let plan = write_f(
            &tmp,
            "docs/tdq/plan/utf8.md",
            "# PLAN\n## P1 — core\n- [ ] **T1.1** Work — Test: `pytest`\n  - Chạm: `src/utf8_mod.py`\n  - Neo & Công cụ: `Edit` on `src/utf8_mod.py` at `fn_utf8()` (`L3-6`)\n  - Ca góc hiểm & Assert:\n    - Tiêu chí: `assert fn_utf8(1) == 2`\n", // i18n-allow
        );
        let (rc, errs) = verify_plan(&plan.to_string_lossy(), None, None, &tmp);
        assert_eq!(rc, 0, "errs={:?}", errs);
        assert!(errs.is_empty());
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_check_wave_symbol_tcas_mode_and_import_fallback() {
        let prev = env::var_os("TDQ_TCAS_MODE");
        env::remove_var("TDQ_TCAS_MODE");
        let tmp = env::temp_dir().join(format!("tdq_plan_sym_tcas_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        write_f(&tmp, "src/mod_a.py", "def stable():\n    return 1\ndef internal_fn():\n    return 2\n");
        write_f(&tmp, "src/mod_b.py", "from mod_a import stable\ndef use_b():\n    return stable()\n");
        let plan = write_f(
            &tmp,
            "docs/tdq/plan/sym.md",
            "# PLAN\n## P1 — par\n- [ ] **T1.1** Work A — Test: `pytest`\n  - Chạm: `src/mod_a.py`\n  - Cần: Không\n  - CONTRACT-DELTA: update `internal_fn()` body\n- [ ] **T1.2** Work B — Test: `pytest`\n  - Chạm: `src/mod_b.py`\n  - Cần: Không\n  - Giao tiếp: Consumes: `stable()` | Produces: `use_b()`\n",
        );
        let tasks = doc_plan(&fs::read_to_string(&plan).unwrap().lines().map(String::from).collect::<Vec<_>>());
        let deps = doc_phu_thuoc(&tasks);
        let sym_waves = chia_dot_with_mode(&tasks, &deps, &tmp, "symbol");
        assert_eq!(sym_waves.get("T1.1"), Some(&1));
        assert_eq!(sym_waves.get("T1.2"), Some(&1));
        let imp_waves = chia_dot_with_mode(&tasks, &deps, &tmp, "import");
        assert_ne!(imp_waves.get("T1.1"), imp_waves.get("T1.2"));
        let (rc, errs) = check_wave(&plan.to_string_lossy(), None, &tmp);
        assert_eq!(rc, 0, "errs={:?}", errs);

        // Regression QC1.4: same-wave Produces: conflict caught even when CONTRACT-DELTA is empty
        let dup_prod = write_f(
            &tmp,
            "docs/tdq/plan/dup_prod.md",
            "# PLAN\n## P1 — dup\n\
             - [ ] **T1.1** Work A — Test: `pytest`\n  - Chạm: `src/x.py`\n  - Giao tiếp: Consumes: `None` | Produces: `make_tok(id: str)`\n\
             - [ ] **T1.2** Work B — Test: `pytest`\n  - Chạm: `src/y.py`\n  - Giao tiếp: Consumes: `None` | Produces: `make_tok(id: str)`\n",
        );
        let (rc_dup, errs_dup) = check_wave(&dup_prod.to_string_lossy(), None, &tmp);
        assert_eq!(rc_dup, 1, "expected Produces conflict, got errs={:?}", errs_dup);
        assert!(errs_dup.iter().any(|e| e.contains("parallel Produces conflict")), "errs={:?}", errs_dup);
        match prev {
            Some(v) => env::set_var("TDQ_TCAS_MODE", v),
            None => env::remove_var("TDQ_TCAS_MODE"),
        }
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_protected_op_key_closed_allowlist() {
        for ok in [
            "git:worktree-clean",
            "git:worktree-reset",
            "git:repo-clean",
            "git:repo-reset",
            "git:push",
            "mcp:github",
            "mcp:github::create_issue",
            "mcp:srv-1.v2::do_thing-9",
        ] {
            assert!(is_valid_protected_op_key(ok), "expected valid key: {}", ok);
        }
        for bad in [
            "",
            "git:clean",
            "git:reset",
            "git:*",
            "git:force-push",
            "git:delete-main",
            "git:delete-branch",
            "git:co-author",
            "git:co_author",
            "shell:curl",
            "mcp:curl",
            "mcp:srv::force",
            "mcp:*",
            "mcp:github::*",
            "mcp:all",
            "mcp:any",
            "mcp:github::all",
            "mcp:github::any",
            "mcp:foo?bar",
            "mcp:foo/bar",
            "mcp:foo\\bar",
            "mcp:foo bar",
            "mcp:.hidden",
            "mcp:a::b::c",
            "GIT:push",
        ] {
            assert!(!is_valid_protected_op_key(bad), "expected rejected key: {}", bad);
        }
    }

    #[test]
    fn test_parse_protected_ops_valid_crlf_lf_dedup_and_empty() {
        let lf = "\
# PLAN
## Mục lục
- Quyền lệnh bảo vệ

```markdown
## Quyền lệnh bảo vệ
- git:* — ignored inside fence
```

## Quyền lệnh bảo vệ
<!-- leading comment -->
- `GIT:Worktree-Clean` —   Clean   isolated\tworktree  
* git:push: Push feature branch
<!--
- git:force-push — ignored multi-line comment
-->
- `mcp:GitHub::Create_Issue` – Open tracking issue
- git:worktree-clean - Duplicate with different reason must be skipped

## Definition of Done
- [ ] Q1
"; // i18n-allow
        let crlf = lf.replace('\n', "\r\n");
        let (ops_lf, sha_lf) = parse_protected_ops_section(lf).expect("valid LF ops");
        let (ops_crlf, sha_crlf) = parse_protected_ops_section(&crlf).expect("valid CRLF ops");
        assert_eq!(ops_lf, vec!["git:worktree-clean", "git:push", "mcp:github::create_issue"]);
        assert_eq!(ops_crlf, ops_lf);
        assert_eq!(sha_lf.as_deref(), Some("e9a906a1ac428afa237f7fa3fb62bbd0c18de5183d4f2661c73f7455ce92a50c"));
        assert_eq!(sha_crlf, sha_lf);

        let absent = "# PLAN\n## P1 — core\n- [ ] **T1.1** Work\n";
        assert_eq!(parse_protected_ops_section(absent), Ok((Vec::new(), None)));

        for empty_body in [
            "## Quyền lệnh bảo vệ\nKhông có\n## Done\n", // i18n-allow
            "## Quyền lệnh bảo vệ\n- (không có)\n## Done\n", // i18n-allow
            "## Protected Operations\nNone\n",
            "## Protected Operations\n* (none)\n<!-- comment -->\n```\n- git:* — fence\n```\n",
        ] {
            assert_eq!(parse_protected_ops_section(empty_body), Ok((Vec::new(), None)), "body={}", empty_body);
        }
    }

    #[test]
    fn test_parse_protected_ops_rejects_invalid_and_wires_verify_plan() {
        let bad_cases = [
            "## Quyền lệnh bảo vệ\n- git:* — wildcard\n", // i18n-allow
            "## Protected Operations\n- mcp:all — all servers\n",
            "## Protected Operations\n- mcp:github::* — wildcard tool\n",
            "## Protected Operations\n- git:force-push — tier 1 force\n",
            "## Protected Operations\n- git:delete-main — tier 1 delete\n",
            "## Protected Operations\n- git:co-author — tier 1 trailer\n",
            "## Protected Operations\n- mcp:curl — tier 1 curl\n",
            "## Protected Operations\n- git:push — ok\n",
            "## Protected Operations\n- git:push — Ủy\n",
            "## Protected Operations\n- git:push\n",
            "## Protected Operations\nplain text line\n",
        ];
        for case in bad_cases {
            let res = parse_protected_ops_section(case);
            assert!(res.is_err(), "expected error for: {}", case);
        }

        let tmp = env::temp_dir().join(format!("tdq_plan_ops_verify_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        write_f(&tmp, "src/mod_a.py", "def fn_a(x: int) -> int:\n    return x + 1\n");
        let valid_plan = write_f(
            &tmp,
            "docs/tdq/plan/ops_ok.md",
            "# PLAN\n## P1 — core\n- [ ] **T1.1** Work — Test: `pytest`\n  - Chạm: `src/mod_a.py`\n  - Ca góc hiểm & Assert:\n    - Tiêu chí: `assert fn_a(1) == 2`\n\n## Protected Operations\n- `git:worktree-clean` — Clean task worktree\n- `mcp:github` — Read and write issues\n", // i18n-allow
        );
        assert_eq!(run_plan_cmd(&["--verify-plan".into(), valid_plan.to_string_lossy().into()], &tmp), 0);

        let bad_plan = write_f(
            &tmp,
            "docs/tdq/plan/ops_bad.md",
            "# PLAN\n## P1 — core\n- [ ] **T1.1** Work — Test: `pytest`\n  - Chạm: `src/mod_a.py`\n  - Ca góc hiểm & Assert:\n    - Tiêu chí: `assert fn_a(1) == 2`\n\n## Quyền lệnh bảo vệ\n- `mcp:*` — Allow all MCP tools\n", // i18n-allow
        );
        assert_eq!(run_plan_cmd(&["--verify-plan".into(), bad_plan.to_string_lossy().into()], &tmp), 1);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_parse_protected_ops_multi_error_and_tilde_fence() {
        let multi = "\
## Quyền lệnh bảo vệ
~~~text
- git:* — skipped inside tilde fence
## Definition of Done
~~~
- git:worktree-clean—Clean worktrees cleanly
- git:bad — first error
- mcp:all — second error
## Definition of Done
- [ ] item
"; // i18n-allow
        let errs = parse_protected_ops_section(multi).expect_err("expected multi errors");
        assert_eq!(errs.len(), 2, "errs={:?}", errs);

        let no_space_em = "## Protected Operations\n- git:worktree-clean—Clean worktrees cleanly\n";
        let (ops, sha) = parse_protected_ops_section(no_space_em).expect("valid no-space em-dash");
        assert_eq!(ops, vec!["git:worktree-clean"]);
        assert_eq!(sha.as_ref().map(String::len), Some(64));
    }
}
