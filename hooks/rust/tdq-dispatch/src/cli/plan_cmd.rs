//! Rust CLI implementation for `tdq plan` (`tdq_plan_scaffold.py`).

use crate::cli::cli_log;
use crate::cli::config_cmd::load_team_config;
use crate::cli::doc_lint_cmd::{lint_pair_paths, r15_check_plan_file, spec_1c_included_hints};
use crate::cli::team_cmd::{
    extract_task_mutated_symbols_from_lines, parse_py_nodes_and_assigns, symbol_tcas_collision,
};
use crate::cli::verify_cmd::{
    split_safe_and_subcommands, split_shell_words, strip_env_and_uv_prefix, strip_python_interp_flags,
};
use crate::storage::{extract_plan_ledger_spec, SDD2_MOC};
use regex::Regex;
use serde_json::Value;
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};
use std::env;
use std::fs;
use std::path::{Component, Path, PathBuf};
use std::sync::OnceLock;

const OPT_V242_MOC: &str = "2026-12-08-2113";
const SUMMARY_MAX_SYMS: usize = 8;
const SUMMARY_MAX_SIG_LEN: usize = 100;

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
fn h2_3b_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"(?i)^##\s+3\s*b\b")
}
fn own_task_id_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"(?:T|QC)\d+(?:\.\d+[A-Za-z]?|[A-Za-z])?")
}
fn produces_ci_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"(?i)\bproduces\s*:")
}
fn consumes_ci_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_cache(&RE, r"(?i)\bconsumes\s*:")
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

fn is_test_path(path: &str) -> bool {
    let norm = format!("/{}", norm_rel(path).to_ascii_lowercase());
    let base = norm.rsplit('/').next().unwrap_or("");
    let suffixes = ["_test.py", ".test.ts", ".spec.ts", ".test.js", ".spec.js", "_test.rs"];
    norm.contains("/tests/")
        || norm.contains("/test/")
        || base.starts_with("test_")
        || suffixes.iter().any(|s| base.ends_with(s))
}

fn slug_at_least_v242(path: &Path) -> bool {
    static RE_SLUG: OnceLock<Regex> = OnceLock::new();
    let ten = path.file_name().and_then(|s| s.to_str()).unwrap_or("");
    re_cache(&RE_SLUG, r"^\d{4}-\d{2}-\d{2}-\d{4}").is_match(ten)
        && ten.is_char_boundary(15)
        && &ten[..15] >= OPT_V242_MOC
}

fn read_doc_lang(root: &Path) -> String {
    let mut cur = match env::var("TDQ_PROJECT_DIR") {
        Ok(v) if !v.trim().is_empty() => lexical_abs(Path::new(v.trim())),
        _ => lexical_abs(root),
    };
    loop {
        let state = cur.join("docs").join("tdq").join("state.json");
        if state.is_file() {
            if let Ok(raw) = fs::read_to_string(&state) {
                if let Ok(val) = serde_json::from_str::<Value>(&raw) {
                    if let Some(lang) = val.get("doc_lang").and_then(Value::as_str) {
                        let t = lang.trim().to_ascii_lowercase();
                        if !t.is_empty() {
                            return t;
                        }
                    }
                }
            }
            return "vi".to_string();
        }
        if !cur.pop() {
            return "vi".to_string();
        }
    }
}

fn extract_plan_spec_link(plan_lines: &[String]) -> Option<String> {
    static RE_SPEC: OnceLock<Regex> = OnceLock::new();
    let spec_re = re_cache(&RE_SPEC, r"Spec:\s*([^\s·]+)");
    for line in plan_lines.iter().take(15) {
        if let Some(cap) = spec_re.captures(line) {
            let clean = cap[1].trim_matches('`').trim();
            if !clean.is_empty() {
                return Some(clean.to_string());
            }
        }
    }
    None
}

fn resolve_plan_spec_link_path(raw_link: &str, abs_plan: &Path, root: &Path) -> Option<PathBuf> {
    let plan_dir = abs_plan.parent().unwrap_or(root);
    let rel_plan = lexical_abs(&plan_dir.join(raw_link));
    if rel_plan.is_file() {
        return Some(rel_plan);
    }
    let rel_root = resolve_path(raw_link, root);
    if rel_root.is_file() {
        return Some(rel_root);
    }
    None
}

pub(crate) fn resolve_plan_spec_path(
    plan_lines: &[String],
    abs_plan: &Path,
    root: &Path,
    spec_path: Option<&str>,
) -> Option<PathBuf> {
    if let Some(s) = spec_path {
        return Some(resolve_path(s, root));
    }
    let raw_link = extract_plan_spec_link(plan_lines)?;
    resolve_plan_spec_link_path(&raw_link, abs_plan, root)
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
    trang_thai: String,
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
                trang_thai: mt[2].to_string(),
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
    start: usize,
    end: usize,
    sig: String,
}

fn clean_sig_text(raw: &str) -> String {
    let text = raw.split_whitespace().collect::<Vec<_>>().join(" ");
    text.strip_suffix('{').map(|s| s.trim_end().to_string()).unwrap_or(text)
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

fn match_non_py_decl(line: &str, ext: &str, inside_container: bool) -> Option<(String, String, bool)> {
    if ext == ".rs" {
        if let Some(c) = rs_impl_re().captures(line) {
            return Some((c[1].to_string(), clean_sig_text(line), true));
        }
        if let Some(c) = rs_decl_re().captures(line) {
            let is_cont = matches!(&c[1], "struct" | "enum" | "trait");
            return Some((c[2].to_string(), clean_sig_text(line), is_cont));
        }
        return None;
    }
    if let Some(c) = js_decl_re().captures(line) {
        return Some((c[2].to_string(), clean_sig_text(line), matches!(&c[1], "class" | "interface")));
    }
    if let Some(c) = js_arrow_re().captures(line) {
        return Some((c[1].to_string(), clean_sig_text(line), false));
    }
    if inside_container {
        if let Some(c) = non_py_method_re().captures(line) {
            if !CTRL_KEYWORDS.contains(&&c[1]) {
                return Some((c[1].to_string(), clean_sig_text(line), false));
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
        let Some((name, sig, is_cont)) = match_non_py_decl(line, ext, !cont_name.is_empty()) else {
            continue;
        };
        let end_line = find_block_end(lines, idx);
        let qual = if !cont_name.is_empty() && !is_cont {
            format!("{}.{}", cont_name, name)
        } else {
            name.clone()
        };
        syms.push(SymInfo { name: name.clone(), qual, start: lineno, end: end_line, sig });
        if is_cont && end_line > lineno {
            cont_name = name;
            cont_end = end_line;
        }
    }
    syms
}

fn extract_py_symbols_and_assigns(lines: &[String]) -> (Vec<SymInfo>, HashSet<String>) {
    let refs: Vec<&str> = lines.iter().map(String::as_str).collect();
    let (nodes, assigns) = parse_py_nodes_and_assigns(&refs);
    let syms = nodes
        .into_iter()
        .map(|n| SymInfo { name: n.name, qual: n.qual, start: n.start, end: n.end, sig: n.sig })
        .collect();
    (syms, assigns)
}

fn extract_symbols_for_file(abs_p: &Path) -> (Vec<SymInfo>, bool) {
    if !abs_p.is_file() {
        return (Vec::new(), false);
    }
    let ext = file_ext_lower(&abs_p.to_string_lossy());
    let raw = fs::read_to_string(abs_p).unwrap_or_default();
    let lines: Vec<String> = raw.lines().map(String::from).collect();
    if ext == ".py" {
        return (extract_py_symbols_and_assigns(&lines).0, false);
    }
    if NON_PY_EXTS.contains(&ext.as_str()) {
        return (extract_non_py_symbols(&lines, &ext), true);
    }
    (Vec::new(), false)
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

#[derive(Clone, Debug)]
struct ContractEntry {
    file: String,
    symbol: String,
    sig: String,
}

#[derive(Clone, Debug)]
struct UseSkillEntry {
    skill: String,
    where_text: String,
    is_mcp: bool,
}

fn parse_sig_token(token: &str, has_file_ctx: bool) -> Option<(String, String)> {
    let clean = token.trim();
    if clean.is_empty() || clean.starts_with('-') || clean.starts_with('§') || is_file_like(clean) {
        return None;
    }
    if let Some(c) = sig_call_re().captures(clean) {
        let sym = &c[1];
        return if sym == "O" {
            None
        } else {
            Some((sym.rsplit('.').next().unwrap_or(sym).to_string(), clean.to_string()))
        };
    }
    if let Some(c) = type_decl_re().captures(clean) {
        return Some((c[1].to_string(), clean.to_string()));
    }
    if let Some((lhs, _)) = clean.split_once('=') {
        let lhs_t = lhs.trim();
        if ident_re().is_match(lhs_t) {
            return Some((lhs_t.to_string(), clean.to_string()));
        }
    }
    if has_file_ctx && !TOOL_TOKENS.contains(&clean) && ident_re().is_match(clean) {
        return Some((clean.rsplit('.').next().unwrap_or(clean).to_string(), clean.to_string()));
    }
    None
}

fn push_contract(
    file: String,
    symbol: String,
    sig: String,
    seen: &mut HashSet<(String, String, String)>,
    out: &mut Vec<ContractEntry>,
) {
    let key = (file.clone(), symbol.clone(), sig.clone());
    if seen.insert(key) {
        out.push(ContractEntry { file, symbol, sig });
    }
}

fn parse_fence_contracts(
    fence_lines: &[String],
    current_file: &str,
    seen: &mut HashSet<(String, String, String)>,
    out: &mut Vec<ContractEntry>,
) {
    let norm_f = norm_rel(current_file);
    let ext = if current_file.is_empty() {
        ".py".to_string()
    } else {
        file_ext_lower(current_file)
    };
    let syms = if ext == ".py" {
        extract_py_symbols_and_assigns(fence_lines).0
    } else if NON_PY_EXTS.contains(&ext.as_str()) {
        extract_non_py_symbols(fence_lines, &ext)
    } else {
        Vec::new()
    };
    for s in syms {
        push_contract(norm_f.clone(), s.name, s.sig, seen, out);
    }
}

fn parse_3c_table_row(
    line: &str,
    seen: &mut HashSet<(String, String, String)>,
    out: &mut Vec<ContractEntry>,
) {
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
            if let Some((sym, sig)) = parse_sig_token(bt, !row_file.is_empty()) {
                push_contract(row_file.clone(), sym, sig, seen, out);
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
    seen: &mut HashSet<(String, String, String)>,
    out: &mut Vec<ContractEntry>,
) {
    let s = line.trim();
    if s.starts_with('|') {
        parse_3c_table_row(line, seen, out);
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
        if let Some((sym, sig)) = parse_sig_token(bt, !cur_file.is_empty()) {
            push_contract(cur_file.clone(), sym, sig, seen, out);
        }
    }
}

fn parse_spec_contracts(spec_path: &Path) -> Vec<ContractEntry> {
    let Ok(raw) = fs::read_to_string(spec_path) else {
        return Vec::new();
    };
    let lines: Vec<String> = raw.lines().map(String::from).collect();
    let section = extract_3c_lines(&lines);
    let (mut out, mut seen) = (Vec::new(), HashSet::new());
    let (mut cur_file, mut file_indent, mut fence) = (String::new(), -1isize, None);
    let mut buf: Vec<String> = Vec::new();
    for line in &section {
        let (nf, toggled) = update_fence(fence, line);
        fence = nf;
        if toggled && fence.is_some() {
            buf.clear();
        } else if toggled && fence.is_none() {
            parse_fence_contracts(&buf, &cur_file, &mut seen, &mut out);
        } else if fence.is_some() {
            buf.push(line.clone());
        } else {
            process_3c_line(line, &mut cur_file, &mut file_indent, &mut seen, &mut out);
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
    let Some(abs_spec) = resolve_plan_spec_path(plan_lines, abs_plan, root, spec_path) else {
        return Ok(HashMap::new());
    };
    if !abs_spec.is_file() {
        return Err(format!("Spec file not found: {}", spec_path.unwrap_or("")));
    }
    let mut by_file: HashMap<String, HashSet<String>> = HashMap::new();
    for c in parse_spec_contracts(&abs_spec) {
        if !c.file.is_empty() {
            by_file.entry(norm_rel(&c.file)).or_default().insert(c.symbol);
        }
    }
    Ok(by_file)
}

fn parse_3b_table_row(line: &str) -> Option<UseSkillEntry> {
    let cells: Vec<&str> = line.trim().trim_matches('|').split('|').map(str::trim).collect();
    if cells.len() < 4 || cells[0].chars().all(|c| matches!(c, '-' | ':' | ' ')) {
        return None;
    }
    let vhdr = cells[2].replace('*', "").trim().to_ascii_lowercase();
    if matches!(vhdr.as_str(), "phán quyết" | "verdict") {
        return None;
    }
    let verdict = cells[2].replace('*', "").trim().to_ascii_uppercase();
    if !matches!(verdict.as_str(), "DÙNG" | "USE") {
        return None;
    }
    let skill = cells[0].replace('*', "").trim().trim_matches('`').to_string();
    if skill.is_empty() {
        return None;
    }
    let where_text = cells[3].split_whitespace().collect::<Vec<_>>().join(" ");
    let is_mcp = cells[1].to_ascii_lowercase().contains("mcp")
        || cells[0].to_ascii_lowercase().contains("(mcp)");
    Some(UseSkillEntry { skill, where_text, is_mcp })
}

fn parse_spec_3b_use_rows(spec_path: &Path) -> Vec<UseSkillEntry> {
    let Ok(raw) = fs::read_to_string(spec_path) else {
        return Vec::new();
    };
    let (mut collecting, mut fence) = (false, None::<&'static str>);
    let (mut rows, mut seen) = (Vec::new(), HashSet::new());
    for line in raw.lines() {
        let (nf, toggled) = update_fence(fence, line);
        fence = nf;
        if toggled || fence.is_some() {
            continue;
        }
        let s = line.trim();
        if !collecting {
            collecting = h2_3b_re().is_match(s);
            continue;
        }
        if h2_heading_re().is_match(s) {
            break;
        }
        if s.starts_with('|') {
            if let Some(entry) = parse_3b_table_row(s) {
                if seen.insert(entry.skill.clone()) {
                    rows.push(entry);
                }
            }
        }
    }
    rows
}

struct TargetInspect {
    path: String,
    mode: &'static str,
    confidence: &'static str,
    symbols: Vec<SymInfo>,
    contracts: Vec<ContractEntry>,
}

struct RefInspect {
    path: String,
    confidence: &'static str,
    sigs: Vec<String>,
}

fn match_contracts_for_file(rel_path: &str, contracts: &[ContractEntry]) -> Vec<ContractEntry> {
    let norm = norm_rel(rel_path);
    let base = Path::new(&norm).file_name().and_then(|s| s.to_str()).unwrap_or("");
    let exact: Vec<ContractEntry> = contracts.iter().filter(|c| norm_rel(&c.file) == norm).cloned().collect();
    if !exact.is_empty() {
        return exact;
    }
    let by_base: Vec<ContractEntry> = contracts
        .iter()
        .filter(|c| !c.file.is_empty() && Path::new(&norm_rel(&c.file)).file_name().and_then(|s| s.to_str()) == Some(base))
        .cloned()
        .collect();
    if !by_base.is_empty() {
        return by_base;
    }
    contracts.iter().filter(|c| c.file.is_empty()).cloned().collect()
}

fn all_targets_existing_or_test(files: &[String], root: &Path) -> bool {
    files.is_empty() || files.iter().all(|f| resolve_path(f, root).is_file() || is_test_path(f))
}

fn load_contracts_or_fail(
    spec_path: Option<&str>,
    root: &Path,
    target_files: &[String],
    allow_empty_3c: bool,
) -> Result<(Vec<ContractEntry>, Vec<UseSkillEntry>), String> {
    let Some(sp) = spec_path else {
        return Ok((Vec::new(), Vec::new()));
    };
    let abs_spec = resolve_path(sp, root);
    if !abs_spec.is_file() {
        return Err(format!("Spec file not found for --from-spec (§3c): {}", sp));
    }
    let contracts = parse_spec_contracts(&abs_spec);
    let use_skills = parse_spec_3b_use_rows(&abs_spec);
    if contracts.is_empty() {
        let post_cutoff = slug_at_least_v242(&abs_spec);
        if allow_empty_3c || (post_cutoff && all_targets_existing_or_test(target_files, root)) {
            cli_log("plan", &format!("WARN: Spec §3c has 0 parsed AST/interface contracts in {}; continuing", sp));
        } else if post_cutoff {
            return Err(format!(
                "Spec §3c has no interface/signature contracts for missing Greenfield file(s) in --from-spec: {} (pass --allow-empty-3c to override)",
                sp
            ));
        } else {
            return Err(format!("Spec §3c has no interface/signature contracts in --from-spec: {}", sp));
        }
    }
    Ok((contracts, use_skills))
}

fn inspect_target_file(
    rel: &str,
    root: &Path,
    spec_path: Option<&str>,
    contracts: &[ContractEntry],
) -> Result<TargetInspect, String> {
    let abs_p = resolve_path(rel, root);
    let ext = file_ext_lower(rel);
    if abs_p.is_file() {
        let (syms, low_conf) = extract_symbols_for_file(&abs_p);
        return Ok(TargetInspect {
            path: norm_rel(rel),
            mode: "Edit",
            confidence: if low_conf { "LOW" } else { "HIGH" },
            symbols: syms,
            contracts: Vec::new(),
        });
    }
    if spec_path.is_none() {
        if is_test_path(rel) {
            return Ok(TargetInspect { path: norm_rel(rel), mode: "Write", confidence: "HIGH", symbols: Vec::new(), contracts: Vec::new() });
        }
        return Err(format!("Greenfield file `{}` not found on disk; pass --from-spec with §3c contracts.", rel));
    }
    let matched = match_contracts_for_file(rel, contracts);
    let conf = if NON_PY_EXTS.contains(&ext.as_str()) { "LOW" } else { "HIGH" };
    Ok(TargetInspect { path: norm_rel(rel), mode: "Write", confidence: conf, symbols: Vec::new(), contracts: matched })
}

fn inspect_ref_file(rel: &str, root: &Path, contracts: &[ContractEntry]) -> RefInspect {
    let abs_r = resolve_path(rel, root);
    if abs_r.is_file() {
        let (syms, low_conf) = extract_symbols_for_file(&abs_r);
        let sigs = syms.into_iter().take(3).map(|s| s.sig).collect();
        return RefInspect { path: norm_rel(rel), confidence: if low_conf { "LOW" } else { "HIGH" }, sigs };
    }
    let sigs = match_contracts_for_file(rel, contracts).into_iter().take(3).map(|c| c.sig).collect();
    RefInspect { path: norm_rel(rel), confidence: "HIGH", sigs }
}

fn truncate_sig(sig: &str, max_len: usize) -> String {
    let clean = sig.split_whitespace().collect::<Vec<_>>().join(" ");
    if clean.chars().count() <= max_len {
        return clean;
    }
    let prefix: String = clean.chars().take(max_len.saturating_sub(3)).collect();
    format!("{}...", prefix.trim_end())
}

fn select_summary_symbols(syms: &[SymInfo]) -> Vec<&SymInfo> {
    if syms.len() <= SUMMARY_MAX_SYMS {
        return syms.iter().collect();
    }
    let mut picked: Vec<usize> = syms.iter().enumerate().filter(|(_, s)| !s.name.starts_with('_')).map(|(i, _)| i).collect();
    picked.extend(syms.iter().enumerate().filter(|(_, s)| s.name.starts_with('_')).map(|(i, _)| i));
    picked.truncate(SUMMARY_MAX_SYMS);
    picked.sort_unstable();
    picked.into_iter().map(|i| &syms[i]).collect()
}

fn format_file_anchors(
    files: &[String],
    refs: &[String],
    spec_path: Option<&str>,
    root: &Path,
    summary: bool,
    allow_empty_3c: bool,
) -> Result<String, String> {
    if files.is_empty() && refs.is_empty() {
        return Err("Pass --files or --refs when not using --emit-cards.".to_string());
    }
    let (contracts, _) = load_contracts_or_fail(spec_path, root, files, allow_empty_3c)?;
    let mut out = Vec::new();
    for rel in files {
        let info = inspect_target_file(rel, root, spec_path, &contracts)?;
        out.push(format!("## `{}` (ANCHOR_CONFIDENCE: {})", info.path, info.confidence));
        let syms = if summary { select_summary_symbols(&info.symbols) } else { info.symbols.iter().collect() };
        for s in &syms {
            let sig = if summary { truncate_sig(&s.sig, SUMMARY_MAX_SIG_LEN) } else { s.sig.clone() };
            out.push(format!("- `{}` L{}-{}: `{}`", s.qual, s.start, s.end, sig));
        }
        if summary && info.symbols.len() > syms.len() {
            out.push(format!("- ... (+{} more; total={})", info.symbols.len() - syms.len(), info.symbols.len()));
        }
        let c_cap = if summary { info.contracts.len().min(SUMMARY_MAX_SYMS) } else { info.contracts.len() };
        for c in &info.contracts[..c_cap] {
            let sig = if summary { truncate_sig(&c.sig, SUMMARY_MAX_SIG_LEN) } else { c.sig.clone() };
            out.push(format!("- [§3c] `{}`: `{}`", c.symbol, sig));
        }
        if summary && info.contracts.len() > c_cap {
            out.push(format!("- ... (+{} more §3c contracts)", info.contracts.len() - c_cap));
        }
    }
    for rel in refs {
        let r = inspect_ref_file(rel, root, &contracts);
        out.push(format!("## REF `{}` (ANCHOR_CONFIDENCE: {})", r.path, r.confidence));
        for sig in &r.sigs {
            let s = if summary { truncate_sig(sig, SUMMARY_MAX_SIG_LEN) } else { sig.clone() };
            out.push(format!("- `{}`", s));
        }
    }
    cli_log("plan", &format!("files_anchors -> files={} refs={}", files.len(), refs.len()));
    Ok(format!("{}\n", out.join("\n")))
}

fn default_python_cmd() -> &'static str {
    if cfg!(windows) { "py -3" } else { "python3" }
}

fn extract_dep_text(task: &Task, doc_lang: &str) -> String {
    let default_none = if doc_lang.starts_with("vi") { "Không" } else { "None" };
    for line in task.text.iter().skip(1) {
        if line.trim().starts_with("Cần:") {
            let val = line.split_once(':').map(|x| x.1.trim()).unwrap_or("");
            return if val.is_empty() { default_none.to_string() } else { val.to_string() };
        }
    }
    default_none.to_string()
}

fn format_anchor_summary(inspected: &[TargetInspect]) -> (String, String) {
    let (mut parts, mut details) = (Vec::new(), Vec::new());
    for item in inspected {
        if !item.symbols.is_empty() {
            let top: Vec<String> = item.symbols.iter().take(3).map(|s| format!("`{}` (L{}-{})", s.name, s.start, s.end)).collect();
            parts.push(format!("`{}` on `{}` ({})", item.mode, item.path, top.join(", ")));
            details.push(format!("`{}`: `{}`", item.path, item.symbols[0].sig));
        } else if !item.contracts.is_empty() {
            let sigs: Vec<String> = item.contracts.iter().take(3).map(|c| format!("`{}`", c.sig)).collect();
            parts.push(format!("`{}` new `{}` (§3c: {})", item.mode, item.path, sigs.join(", ")));
        } else {
            parts.push(format!("`{}` `{}`", item.mode, item.path));
        }
    }
    let anchor = if parts.is_empty() { "`Edit` <target>".to_string() } else { parts.join("; ") };
    let det = details.into_iter().take(2).collect::<Vec<_>>().join("; ");
    (anchor, det)
}

fn skills_for_task<'a>(task: &Task, idx: usize, use_skills: &'a [UseSkillEntry], all_tasks: &[Task]) -> Vec<&'a UseSkillEntry> {
    if use_skills.is_empty() {
        return Vec::new();
    }
    let mut matched = Vec::new();
    for sk in use_skills {
        let w = sk.where_text.to_ascii_lowercase();
        let hits_this = w.contains(&task.ma.to_ascii_lowercase())
            || task.vung_file.iter().any(|f| {
                let n = norm_rel(f).to_ascii_lowercase();
                let b = Path::new(&n).file_name().and_then(|s| s.to_str()).unwrap_or("");
                w.contains(&n) || (!b.is_empty() && w.contains(b))
            });
        let hits_any = all_tasks.iter().any(|t| {
            w.contains(&t.ma.to_ascii_lowercase())
                || t.vung_file.iter().any(|f| {
                    let n = norm_rel(f).to_ascii_lowercase();
                    let b = Path::new(&n).file_name().and_then(|s| s.to_str()).unwrap_or("");
                    w.contains(&n) || (!b.is_empty() && w.contains(b))
                })
        });
        if hits_this || (!hits_any && idx == 0) {
            matched.push(sk);
        }
    }
    matched
}

fn append_skill_stubs(lines: &mut Vec<String>, task_skills: &[&UseSkillEntry], summary: bool) {
    for sk in task_skills {
        let m_sfx = if sk.is_mcp { " (mcp)" } else { "" };
        let w = if sk.where_text.is_empty() {
            "<purpose from §3b>".to_string()
        } else {
            truncate_sig(&sk.where_text, 90)
        };
        if summary {
            lines.push(format!("  - Dùng: `{}`{} — {}", sk.skill, m_sfx, w));
        } else {
            lines.extend([
                format!("  - Dùng: `{}`{}", sk.skill, m_sfx),
                format!("    - Để: {}", w),
                "    - Ra: <artifact output>".to_string(),
                "    - Kiểm: <verification command>".to_string(),
                "    - Không dùng cho: <out-of-scope boundary>".to_string(),
            ]);
        }
    }
}

fn append_card_body(
    lines: &mut Vec<String>,
    doc_lang: &str,
    anchor_line: &str,
    detail_line: &str,
    conf: &str,
    summary: bool,
) {
    let is_vi = doc_lang.starts_with("vi");
    let iface = if is_vi { "Giao tiếp" } else { "Interface" };
    lines.push(format!("  - {}: Consumes: <input type/contract> | Produces: <output signature>", iface));
    lines.push(format!("  - Neo & Công cụ: {} · ANCHOR_CONFIDENCE: {}", anchor_line, conf));
    if summary {
        return;
    }
    if !detail_line.is_empty() {
        lines.push(format!("    - {}", detail_line));
    }
    if is_vi {
        lines.extend([
            "  - Trước → Sau: <current behavior> -> <target behavior>".to_string(),
            "  - Tiêu chí chấp nhận (EARS): WHEN <condition>, SYSTEM MUST <measurable outcome>".to_string(),
            "  - Logic cốt lõi:".to_string(),
            "    1. <step one>".to_string(),
            "    2. <step two>".to_string(),
            "  - Ca góc hiểm & Assert:".to_string(),
            "    - Ca hiểm: <edge case and defensive guard>".to_string(),
            "    - Tiêu chí: `<concrete assertion or command>`".to_string(),
        ]);
    } else {
        lines.extend([
            "  - Before -> After: <current behavior> -> <target behavior>".to_string(),
            "  - Acceptance (EARS): WHEN <condition>, SYSTEM MUST <measurable outcome>".to_string(),
            "  - Logic:".to_string(),
            "    1. <step one>".to_string(),
            "    2. <step two>".to_string(),
            "  - Edge cases & Assert:".to_string(),
            "    - Edge case: <edge case and defensive guard>".to_string(),
            "    - Assert: `<concrete assertion or command>`".to_string(),
        ]);
    }
}

fn merge_unique_paths(first: &[String], second: &[String]) -> Vec<String> {
    let mut out = Vec::new();
    for item in first.iter().chain(second.iter()) {
        let norm = norm_rel(item);
        if !norm.is_empty() && !out.contains(&norm) {
            out.push(norm);
        }
    }
    out
}

struct CardRenderCtx<'a> {
    root: &'a Path,
    spec_path: Option<&'a str>,
    contracts: &'a [ContractEntry],
    doc_lang: &'a str,
    summary: bool,
    property_ids: &'a HashSet<String>,
    emit_pbt: bool,
}

fn is_property_oracle(oracle: &str, reason: &str, title: &str) -> bool {
    static RE_PROP: OnceLock<Regex> = OnceLock::new();
    static RE_INLINE: OnceLock<Regex> = OnceLock::new();
    let o_low = oracle.trim().to_ascii_lowercase();
    if !o_low.is_empty() {
        let placeholder = o_low.contains('/')
            && o_low.contains("example-gwt")
            && o_low.contains("property")
            && o_low.contains("metric");
        if !placeholder && re_cache(&RE_PROP, r"\bproperty\b").is_match(&o_low) {
            return true;
        }
    }
    let hay = format!("{} {}", reason, title);
    re_cache(&RE_INLINE, r"(?i)\boracle\s*:\s*property\b").is_match(&hay)
}

fn load_spec_1c_property_ids(spec_path: Option<&str>, root: &Path) -> HashSet<String> {
    static RE_1C: OnceLock<Regex> = OnceLock::new();
    static RE_SEP: OnceLock<Regex> = OnceLock::new();
    static RE_MID: OnceLock<Regex> = OnceLock::new();
    let Some(sp) = spec_path else { return HashSet::new(); };
    let Ok(raw) = fs::read_to_string(resolve_path(sp, root)) else { return HashSet::new(); };
    let lines: Vec<String> = raw.lines().map(String::from).collect();
    let (mut in_1c, mut fence, mut oracle_idx, mut out) = (false, None::<&'static str>, None::<usize>, HashSet::new());
    for (idx, line) in lines.iter().enumerate() {
        let (nf, toggled) = update_fence(fence, line);
        fence = nf;
        if toggled || fence.is_some() { continue; }
        let s = line.trim();
        if !in_1c { in_1c = re_cache(&RE_1C, r"(?i)^##\s+1c(?:\.|\s|$)").is_match(s); continue; }
        if h2_heading_re().is_match(s) { break; }
        if !s.starts_with('|') { continue; }
        let cells: Vec<&str> = s.trim_matches('|').split('|').map(str::trim).collect();
        if cells.is_empty() || cells[0].chars().all(|c| matches!(c, '-' | ':' | ' ')) { continue; }
        let nxt = lines.get(idx + 1).map(String::as_str).unwrap_or("");
        let h0 = cells[0].trim_matches(|c: char| matches!(c, '`' | '*' | ' ')).to_ascii_lowercase();
        if re_cache(&RE_SEP, r"^\s*\|?\s*:?-{3,}").is_match(nxt) || matches!(h0.as_str(), "id" | "#" | "mã") {
            oracle_idx = cells.iter().position(|c| c.to_ascii_lowercase().contains("oracle"));
            continue;
        }
        let sid = cells[0].replace('*', "").trim_matches(|c: char| matches!(c, '`' | ' ')).to_ascii_uppercase();
        let st = cells.get(2).map(|v| v.replace('*', "")).unwrap_or_default().trim_matches(|c: char| matches!(c, '`' | ' ')).to_ascii_lowercase();
        if !re_cache(&RE_MID, r"^M\d+$").is_match(&sid) || !matches!(st.as_str(), "bắt buộc" | "có" | "đã đủ" | "included" | "mvp" | "yes") {
            continue;
        }
        let oracle = oracle_idx.and_then(|oi| cells.get(oi).copied()).or_else(|| (cells.len() >= 6).then_some(cells[4])).unwrap_or("");
        if is_property_oracle(oracle, cells.get(3).copied().unwrap_or(""), cells.get(1).copied().unwrap_or("")) {
            out.insert(sid);
        }
    }
    out
}

fn matching_property_ids(task: &Task, req_line: &str, property_ids: &HashSet<String>) -> Vec<String> {
    static RE_REQ_LINE: OnceLock<Regex> = OnceLock::new();
    static RE_MID: OnceLock<Regex> = OnceLock::new();
    if property_ids.is_empty() { return Vec::new(); }
    let req_re = re_cache(&RE_REQ_LINE, r"(?i)^\s*(?:[-*]\s*)?(?:\*\*)?req(?:\*\*)?\s*:");
    let mid_re = re_cache(&RE_MID, r"(?i)\b(M\d+)\b");
    let mut found = Vec::new();
    for src in std::iter::once(req_line).chain(task.text.iter().skip(1).map(String::as_str).filter(|l| req_re.is_match(l))) {
        for cap in mid_re.captures_iter(src) {
            let mid = cap[1].to_ascii_uppercase();
            if property_ids.contains(&mid) && !found.contains(&mid) {
                found.push(mid);
            }
        }
    }
    found
}

fn pbt_framework_for_ext(ext: &str) -> Option<(&'static str, &'static str)> {
    match ext {
        ".py" => Some(("Hypothesis", "python")),
        ".rs" => Some(("proptest", "rust")),
        ".ts" | ".tsx" | ".mts" | ".cts" => Some(("fast-check", "ts")),
        ".js" | ".jsx" | ".mjs" | ".cjs" => Some(("fast-check", "js")),
        _ => None,
    }
}

fn select_pbt_targets(targets: &[String]) -> Vec<(&'static str, &'static str, String)> {
    let mut chosen: HashMap<&'static str, (&'static str, &'static str, String)> = HashMap::new();
    let mut order: Vec<&'static str> = Vec::new();
    for raw in targets {
        let norm = norm_rel(raw);
        let Some((fw, lang)) = pbt_framework_for_ext(&file_ext_lower(&norm)) else { continue; };
        if let Some(prev) = chosen.get(fw) {
            if is_test_path(&prev.2) && !is_test_path(&norm) {
                chosen.insert(fw, (fw, lang, norm));
            }
        } else {
            chosen.insert(fw, (fw, lang, norm));
            order.push(fw);
        }
    }
    order.into_iter().filter_map(|fw| chosen.remove(fw)).collect()
}

fn sanitize_prop_ident(rel_path: &str) -> String {
    let stem = Path::new(rel_path).file_stem().and_then(|s| s.to_str()).unwrap_or("").to_ascii_lowercase();
    let mut out = String::new();
    let mut prev_us = false;
    for ch in stem.chars() {
        if ch.is_ascii_alphanumeric() || ch == '_' {
            out.push(ch);
            prev_us = ch == '_';
        } else if !prev_us {
            out.push('_');
            prev_us = true;
        }
    }
    let trimmed = out.trim_matches('_');
    if trimmed.is_empty() { "target".to_string() } else { trimmed.to_string() }
}

fn pbt_stub_lines(fw: &str, lang: &str, norm_path: &str, tag: &str, summary: bool) -> Vec<String> {
    let id = sanitize_prop_ident(norm_path);
    if fw == "Hypothesis" {
        let head = format!("  - PBT (Hypothesis){}: `@given(...)` + `@settings(max_examples=100)` on `{}`", tag, norm_path);
        if summary { return vec![head]; }
        return vec![
            head, "    ```python".into(), "    from hypothesis import given, settings, strategies as st".into(),
            String::new(), "    @given(x=st.integers())".into(), "    @settings(max_examples=100)".into(),
            format!("    def test_prop_{}(x: int) -> None:", id),
            format!("        assert prop_{}(x) == prop_{}(x)", id, id), "    ```".into(),
        ];
    }
    if fw == "proptest" {
        let head = format!("  - PBT (proptest){}: `proptest! {{ #[test] fn prop_{}(...) }}` on `{}`", tag, id, norm_path);
        if summary { return vec![head]; }
        return vec![
            head, "    ```rust".into(), "    proptest! {".into(), "        #[test]".into(),
            format!("        fn prop_{}(x in any::<i64>()) {{", id),
            format!("            prop_assert_eq!(prop_{}(x), prop_{}(x));", id, id),
            "        }".into(), "    }".into(), "    ```".into(),
        ];
    }
    let head = format!("  - PBT (fast-check){}: `fc.assert(fc.property(...), {{ numRuns: 100 }})` on `{}`", tag, norm_path);
    if summary { return vec![head]; }
    vec![
        head, format!("    ```{}", lang), "    import fc from \"fast-check\";".into(), String::new(),
        "    fc.assert(".into(), format!("      fc.property(fc.integer(), (x) => prop_{}(x) === prop_{}(x)),", id, id),
        "      { numRuns: 100 }".into(), "    );".into(), "    ```".into(),
    ]
}

fn append_pbt_stubs(lines: &mut Vec<String>, targets: &[String], matched_prop: &[String], emit_pbt: bool, summary: bool) {
    if !emit_pbt && matched_prop.is_empty() { return; }
    let selected = select_pbt_targets(targets);
    if selected.is_empty() { return; }
    let tag = if matched_prop.is_empty() {
        String::new()
    } else {
        format!(" ({})", matched_prop.iter().map(|p| format!("§1c#{}", p)).collect::<Vec<_>>().join(", "))
    };
    for (fw, lang, norm_path) in selected {
        lines.extend(pbt_stub_lines(fw, lang, &norm_path, &tag, summary));
    }
}

fn load_spec_1c_hints(spec_path: Option<&str>, root: &Path) -> Vec<(String, String, String)> {
    let Some(sp) = spec_path else { return Vec::new(); };
    let abs_spec = resolve_path(sp, root);
    let Ok(raw) = fs::read_to_string(&abs_spec) else { return Vec::new(); };
    let lines: Vec<String> = raw.lines().map(String::from).collect();
    spec_1c_included_hints(&lines)
}

fn prefill_1c_req(
    task_idx: usize,
    total_tasks: usize,
    targets: &[String],
    hints: &[(String, String, String)],
) -> String {
    if hints.is_empty() {
        return "  - Req: <spec §req>".to_string();
    }
    let mut needles = Vec::new();
    for p in targets {
        let norm_p = norm_rel(p).to_lowercase();
        let base = norm_p.rsplit('/').next().unwrap_or(&norm_p).to_string();
        if base.len() >= 3 && base != norm_p {
            needles.push(base);
        }
        needles.push(norm_p);
    }
    let mut chosen: Vec<&str> = hints
        .iter()
        .filter(|(_, title, ref_col)| {
            let hay = format!("{} {}", ref_col, title).to_lowercase();
            needles.iter().any(|n| hay.contains(n.as_str()))
        })
        .map(|(id, _, _)| id.as_str())
        .collect();
    if chosen.is_empty() {
        if total_tasks <= 1 {
            chosen = hints.iter().map(|(id, _, _)| id.as_str()).collect();
        } else {
            if let Some((id, _, _)) = hints.get(task_idx) {
                chosen.push(id.as_str());
            }
            if task_idx + 1 == total_tasks && hints.len() > total_tasks {
                chosen.extend(hints[total_tasks..].iter().map(|(id, _, _)| id.as_str()));
            }
            if chosen.is_empty() {
                chosen.push(hints[task_idx % hints.len()].0.as_str());
            }
        }
    }
    let joined = chosen.iter().map(|id| format!("§1c#{}", id)).collect::<Vec<_>>().join(", ");
    format!("  - Req: {}", joined)
}

fn render_task_card(
    task: &Task,
    ref_list: &[String],
    ctx: &CardRenderCtx<'_>,
    task_skills: &[&UseSkillEntry],
    req_line: &str,
) -> Result<String, String> {
    if task.vung_file.is_empty() {
        return Err(format!("Task {} has no target files (Chạm:) and no --files provided.", task.ma));
    }
    let mut inspected = Vec::with_capacity(task.vung_file.len());
    for p in &task.vung_file {
        inspected.push(inspect_target_file(p, ctx.root, ctx.spec_path, ctx.contracts)?);
    }
    if ctx.spec_path.is_none() && inspected.iter().all(|i| i.mode == "Write") {
        return Err(format!("Greenfield file `{}` requires --from-spec with §3c contracts.", task.vung_file[0]));
    }
    let ref_info: Vec<RefInspect> = ref_list.iter().map(|r| inspect_ref_file(r, ctx.root, ctx.contracts)).collect();
    let conf = if inspected.iter().any(|x| x.confidence == "LOW") || ref_info.iter().any(|x| x.confidence == "LOW") { "LOW" } else { "HIGH" };
    let (anchor_line, detail_line) = format_anchor_summary(&inspected);
    let header_rest = task.text.first().cloned().unwrap_or_else(|| format!("(e10m) Scaffold {} — Test: `{} -m unittest -v`", task.ma, default_python_cmd()));
    let cham_str = task.vung_file.iter().map(|p| format!("`{}`", norm_rel(p))).collect::<Vec<_>>().join(", ");
    let oos = if ctx.doc_lang.starts_with("vi") { "Ngoài phạm vi" } else { "Out of scope" };
    let mut lines = vec![
        format!("- [{}] **{}** {}", task.trang_thai, task.ma, header_rest),
        req_line.to_string(),
        format!("  - {}: <keep existing behavior unchanged>", oos),
        format!("  - Chạm: {}", cham_str),
    ];
    if !ref_info.is_empty() {
        let r_str = ref_info.iter().map(|r| r.sigs.first().map_or_else(|| format!("`{}`", r.path), |s| format!("`{}` (`{}`)", r.path, s))).collect::<Vec<_>>().join(", ");
        lines.push(format!("  - Tham chiếu: {}", r_str));
    }
    lines.push(format!("  - Cần: {}", extract_dep_text(task, ctx.doc_lang)));
    append_card_body(&mut lines, ctx.doc_lang, &anchor_line, &detail_line, conf, ctx.summary);
    append_skill_stubs(&mut lines, task_skills, ctx.summary);
    let matched_prop = matching_property_ids(task, req_line, ctx.property_ids);
    append_pbt_stubs(&mut lines, &task.vung_file, &matched_prop, ctx.emit_pbt, ctx.summary);
    Ok(lines.join("\n"))
}

fn spec_target_files_for_cards(abs_spec: &Path) -> Vec<String> {
    let mut out = Vec::new();
    for c in parse_spec_contracts(abs_spec) {
        let nf = norm_rel(&c.file);
        if !nf.is_empty() && !nf.contains(['*', '?']) && !out.contains(&nf) {
            out.push(nf);
        }
    }
    let Ok(raw) = fs::read_to_string(abs_spec) else {
        return out;
    };
    let lines: Vec<String> = raw.lines().map(String::from).collect();
    for (_id, title, ref_col) in spec_1c_included_hints(&lines) {
        for cand in extract_paths(&format!("{} {}", title, ref_col), true) {
            let nf = norm_rel(&cand);
            let ext = file_ext_lower(&nf);
            if !nf.contains(['*', '?']) && is_code_ext(&ext) && !out.contains(&nf) {
                out.push(nf);
            }
        }
    }
    if out.is_empty() {
        for pat in extract_spec_2b_patterns(&lines) {
            let nf = norm_rel(&pat);
            if !nf.contains(['*', '?']) && is_file_like(&nf) && !DOC_EXTS.contains(&file_ext_lower(&nf).as_str()) && !out.contains(&nf) {
                out.push(nf);
            }
        }
    }
    out
}

fn synthetic_tasks_for_files(files: &[String]) -> Vec<Task> {
    files.iter().enumerate().map(|(i, f)| {
        let nf = norm_rel(f);
        Task {
            ma: format!("T1.{}", i + 1),
            trang_thai: " ".to_string(),
            phase: "P1".to_string(),
            text: vec![format!("(e10m) Implement {} — Test: `{} -m unittest -v`", nf, default_python_cmd())],
            vung_file: vec![nf],
            tham_chieu: Vec::new(),
            sinh_ra: Vec::new(),
            has_cham: true,
            tham_chieu_syms: HashMap::new(),
        }
    }).collect()
}

fn collect_cards_tasks(
    plan_path: Option<&str>,
    files: &[String],
    root: &Path,
    spec_path: Option<&str>,
) -> Result<Vec<Task>, String> {
    if let Some(pp) = plan_path {
        let abs_plan = resolve_path(pp, root);
        if !abs_plan.is_file() {
            return Err(format!("Plan file not found: {}", pp));
        }
        let raw = fs::read_to_string(&abs_plan).map_err(|e| format!("Plan read error: {}", e))?;
        let lines: Vec<String> = raw.lines().map(String::from).collect();
        let mut tasks = doc_plan(&lines);
        if !tasks.is_empty() {
            if !files.is_empty() {
                if tasks.len() == 1 {
                    tasks[0].vung_file = merge_unique_paths(&tasks[0].vung_file, files);
                } else {
                    for t in &mut tasks {
                        if t.vung_file.is_empty() {
                            t.vung_file = files.to_vec();
                        }
                    }
                }
            }
            return Ok(tasks);
        }
        if files.is_empty() {
            return Err(format!("Plan contains no tasks: {}", pp));
        }
    }
    if !files.is_empty() {
        return Ok(synthetic_tasks_for_files(files));
    }
    if let Some(sp) = spec_path {
        let abs_spec = resolve_path(sp, root);
        if !abs_spec.is_file() {
            return Err(format!("Spec file not found for --from-spec (§3c): {}", sp));
        }
        let inferred = spec_target_files_for_cards(&abs_spec);
        if !inferred.is_empty() {
            return Ok(synthetic_tasks_for_files(&inferred));
        }
    }
    Err("Provide a plan path, --files, or --from-spec with target files to emit cards.".to_string())
}

struct EmitCardsOpts<'a> {
    plan_path: Option<&'a str>,
    refs: &'a [String],
    spec_path: Option<&'a str>,
    files: &'a [String],
    root: &'a Path,
    summary: bool,
    allow_empty_3c: bool,
    emit_pbt: bool,
}

fn emit_cards(opts: &EmitCardsOpts<'_>) -> Result<String, String> {
    let tasks = collect_cards_tasks(opts.plan_path, opts.files, opts.root, opts.spec_path)?;
    let target_files: Vec<String> = tasks.iter().flat_map(|t| t.vung_file.iter().cloned()).collect();
    let (contracts, use_skills) = load_contracts_or_fail(opts.spec_path, opts.root, &target_files, opts.allow_empty_3c)?;
    let hints_1c = load_spec_1c_hints(opts.spec_path, opts.root);
    let property_ids = load_spec_1c_property_ids(opts.spec_path, opts.root);
    let doc_lang = read_doc_lang(opts.root);
    let ctx = CardRenderCtx {
        root: opts.root, spec_path: opts.spec_path, contracts: &contracts,
        doc_lang: &doc_lang, summary: opts.summary,
        property_ids: &property_ids, emit_pbt: opts.emit_pbt,
    };
    let mut cards = Vec::with_capacity(tasks.len());
    for (idx, t) in tasks.iter().enumerate() {
        let merged_refs = merge_unique_paths(&t.tham_chieu, opts.refs);
        let sks = skills_for_task(t, idx, &use_skills, &tasks);
        let req_line = prefill_1c_req(idx, tasks.len(), &t.vung_file, &hints_1c);
        cards.push(render_task_card(t, &merged_refs, &ctx, &sks, &req_line)?);
    }
    cli_log("plan", &format!("emit_cards -> {} card(s), contracts={}", cards.len(), contracts.len()));
    Ok(format!("{}\n", cards.join("\n\n")))
}

fn emit_pbt_only(
    plan_path: Option<&str>,
    spec_path: Option<&str>,
    files: &[String],
    root: &Path,
    summary: bool,
) -> Result<String, String> {
    if let Some(sp) = spec_path {
        if !resolve_path(sp, root).is_file() {
            return Err(format!("Spec file not found for --from-spec: {}", sp));
        }
    }
    let tasks = collect_cards_tasks(plan_path, files, root, spec_path)?;
    let hints_1c = load_spec_1c_hints(spec_path, root);
    let property_ids = load_spec_1c_property_ids(spec_path, root);
    let mut out = Vec::new();
    for (idx, t) in tasks.iter().enumerate() {
        let req_line = prefill_1c_req(idx, tasks.len(), &t.vung_file, &hints_1c);
        let matched = matching_property_ids(t, &req_line, &property_ids);
        append_pbt_stubs(&mut out, &t.vung_file, &matched, true, summary);
    }
    cli_log("plan", &format!("emit_pbt -> {} task(s)", tasks.len()));
    Ok(if out.is_empty() { String::new() } else { format!("{}\n", out.join("\n")) })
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

fn unwrap_outer_backticks(text: &str) -> &str {
    let s = text.trim();
    if s.len() >= 2 && s.starts_with('`') && s.ends_with('`') && !s[1..s.len() - 1].contains('`') {
        s[1..s.len() - 1].trim()
    } else {
        s
    }
}

fn split_shell_segments(cmd: &str) -> Vec<&str> {
    let (mut parts, mut start, mut quote, mut esc, mut i) = (Vec::new(), 0usize, None::<char>, false, 0usize);
    let bytes = cmd.as_bytes();
    while i < bytes.len() {
        let ch = cmd[i..].chars().next().unwrap();
        let clen = ch.len_utf8();
        if esc { esc = false; } else if ch == '\\' && quote != Some('\'') { esc = true; }
        else if let Some(q) = quote { if ch == q { quote = None; } }
        else if matches!(ch, '\'' | '"') { quote = Some(ch); }
        else if ch == ';' || ch == '|' || (ch == '&' && bytes.get(i + 1) == Some(&b'&')) {
            let seg = cmd[start..i].trim();
            if !seg.is_empty() { parts.push(seg); }
            i += if matches!(ch, '&' | '|') && bytes.get(i + 1) == Some(&(ch as u8)) { 2 } else { 1 };
            start = i;
            continue;
        }
        i += clen;
    }
    let tail = cmd[start..].trim();
    if !tail.is_empty() { parts.push(tail); }
    parts
}

fn classify_trivial_segment(seg: &str) -> Option<&'static str> {
    static RE_ENV: OnceLock<Regex> = OnceLock::new();
    static RE_TRUE: OnceLock<Regex> = OnceLock::new();
    static RE_EXIT0: OnceLock<Regex> = OnceLock::new();
    static RE_ECHO: OnceLock<Regex> = OnceLock::new();
    static RE_PY_SQ: OnceLock<Regex> = OnceLock::new();
    static RE_PY_DQ: OnceLock<Regex> = OnceLock::new();
    let mut cur = unwrap_outer_backticks(seg);
    for _ in 0..2 {
        if cur.len() >= 2 && cur.starts_with('(') && cur.ends_with(')') { cur = cur[1..cur.len() - 1].trim(); }
        cur = unwrap_outer_backticks(cur);
    }
    let env_re = re_cache(&RE_ENV, r#"^(?:[A-Za-z_][A-Za-z0-9_]*=(?:'[^']*'|"[^"]*"|\S*)\s+)+"#);
    let owned = env_re.replace(cur, "").trim().to_string();
    let s = owned.as_str();
    if s.is_empty() { return Some("empty command"); }
    if s == ":" || s.starts_with(": ") { return Some(":"); }
    if re_cache(&RE_TRUE, r"^(?:/usr/bin/|/bin/)?true$").is_match(s) { return Some("true"); }
    if re_cache(&RE_EXIT0, r"(?i)^exit\s+0$").is_match(s) { return Some("exit 0"); }
    if re_cache(&RE_ECHO, r"(?i)^(?:echo|printf)(?:\s|$)").is_match(s) { return Some("bare echo"); }
    if re_cache(&RE_PY_SQ, r"^(?:python3?|py\s+-3)\s+-c\s+'\s*(?:pass|exit\(0\))?\s*'$").is_match(s)
        || re_cache(&RE_PY_DQ, r#"^(?:python3?|py\s+-3)\s+-c\s+"\s*(?:pass|exit\(0\))?\s*"$"#).is_match(s)
    {
        return Some("no-op python");
    }
    None
}

fn dummy_test_clause(raw_clause: &str) -> Option<&'static str> {
    static RE_SH_SQ: OnceLock<Regex> = OnceLock::new();
    static RE_SH_DQ: OnceLock<Regex> = OnceLock::new();
    let mut cmd = unwrap_outer_backticks(raw_clause).to_string();
    if let Some(cap) = re_cache(&RE_SH_SQ, r"(?s)^(?:(?:ba|z)?sh)\s+-c\s+'(.*)'$").captures(&cmd) {
        cmd = cap[1].trim().to_string();
    } else if let Some(cap) = re_cache(&RE_SH_DQ, r#"(?s)^(?:(?:ba|z)?sh)\s+-c\s+"(.*)"$"#).captures(&cmd) {
        cmd = cap[1].trim().to_string();
    }
    let parts = split_shell_segments(&cmd);
    if parts.is_empty() {
        return Some("empty command");
    }
    let mut first = None;
    for part in parts {
        let lbl = classify_trivial_segment(part)?;
        if first.is_none() {
            first = Some(lbl);
        }
    }
    first
}

fn verify_dummy_test_header(task: &Task, head_ln: usize, head_line: &str, errs: &mut Vec<String>) {
    static RE_TEST_CLAUSE: OnceLock<Regex> = OnceLock::new();
    let Some(cap) = re_cache(&RE_TEST_CLAUSE, r"\bTest:\s*(.+)$").captures(head_line) else {
        return;
    };
    if let Some(dummy) = dummy_test_clause(&cap[1]) {
        errs.push(format!(
            "L{} [{}]: trivial dummy Test command ({}) — replace with a real test runner or assertion",
            head_ln, task.ma, dummy
        ));
    }
}

fn extract_owner_task_ids(cell: &str) -> Vec<String> {
    let mut ids = Vec::new();
    for m in own_task_id_re().find_iter(cell) {
        let (st, en) = (m.start(), m.end());
        if cell[..st].chars().next_back().is_some_and(|c| c.is_alphanumeric() || c == '_') {
            continue;
        }
        if cell[en..].chars().next().is_some_and(|c| c.is_alphanumeric() || matches!(c, '_' | '/')) {
            continue;
        }
        if cell[en..].starts_with('.') && cell[en + 1..].chars().next().is_some_and(|c| c.is_alphabetic()) {
            continue;
        }
        ids.push(m.as_str().to_string());
    }
    ids
}

fn ownership_map_rows(plan_lines: &[String]) -> Option<(usize, Vec<(usize, &str)>)> {
    static RE_HD: OnceLock<Regex> = OnceLock::new();
    let hd_re = re_cache(&RE_HD, r"^(#{1,6})\s+");
    let (mut found, mut fence) = (None::<(usize, Option<usize>)>, None::<&'static str>);
    for (i, raw) in plan_lines.iter().enumerate() {
        let (nf, toggled) = update_fence(fence, raw);
        fence = nf;
        if toggled || fence.is_some() { continue; }
        let s = raw.trim();
        let low = s.to_lowercase();
        let h_cap = hd_re.captures(s);
        if (h_cap.is_some() || s.starts_with('|') || s.starts_with("**"))
            && (low.contains("sở hữu hợp đồng") || low.contains("ownership map"))
        {
            found = Some((i, h_cap.map(|c| c[1].len())));
            break;
        }
    }
    let (start_idx, h_level) = found?;
    let (mut end_idx, mut f2) = (plan_lines.len(), None::<&'static str>);
    for (i, raw) in plan_lines.iter().enumerate().skip(start_idx + 1) {
        let (nf, toggled) = update_fence(f2, raw);
        f2 = nf;
        if toggled || f2.is_some() { continue; }
        if let Some(cap) = hd_re.captures(raw.trim()) {
            if h_level.is_none_or(|hl| cap[1].len() <= hl) { end_idx = i; break; }
        }
    }
    let rows = (start_idx..end_idx).filter(|&i| plan_lines[i].trim().starts_with('|')).map(|i| (i + 1, plan_lines[i].as_str())).collect();
    Some((start_idx + 1, rows))
}

fn verify_ownership_map_v242(plan_lines: &[String], tasks: &[Task], errs: &mut Vec<String>) {
    static RE_SEP: OnceLock<Regex> = OnceLock::new();
    let Some((anchor_ln, raw_rows)) = ownership_map_rows(plan_lines) else { return; };
    let sep_re = re_cache(&RE_SEP, r"^\s*\|?\s*:?-{3,}");
    let sep_idx = raw_rows.iter().position(|(_, l)| sep_re.is_match(l));
    let mut data_rows: Vec<(usize, Vec<String>)> = raw_rows[sep_idx.map_or(0, |p| p + 1)..]
        .iter()
        .map(|&(ln, l)| (ln, l.trim().trim_matches('|').split('|').map(|c| c.trim().to_string()).collect()))
        .collect();
    if sep_idx.is_none() && !data_rows.is_empty() {
        let hdr = data_rows[0].1.join(" ").to_lowercase();
        if ["hợp đồng", "contract", "sở hữu", "owner"].iter().any(|k| hdr.contains(k)) {
            data_rows.remove(0);
        }
    }
    if data_rows.is_empty() {
        errs.push(format!("L{}: Ownership Map section has no table data rows", anchor_ln));
        return;
    }
    let actual_ids: HashSet<&str> = tasks.iter().map(|t| t.ma.as_str()).collect();
    let trim_own = |s: &str| s.trim_matches(|c: char| matches!(c, '`' | '*' | ' ' | '-' | '\u{2014}' | '\u{2013}')).trim().to_lowercase();
    for (ln_no, cells) in data_rows {
        let c0 = cells.first().map(|s| trim_own(s)).unwrap_or_default();
        let c1 = cells.get(1).map(|s| trim_own(s)).unwrap_or_default();
        if matches!(c0.as_str(), "" | "tbd" | "todo" | "n/a" | "...") || matches!(c1.as_str(), "" | "tbd" | "todo" | "n/a" | "...") {
            errs.push(format!("L{}: Ownership Map row has empty contract or owner cell", ln_no));
            continue;
        }
        let owner_ids = extract_owner_task_ids(&cells[1]);
        if owner_ids.is_empty() {
            errs.push(format!("L{}: Ownership Map row is missing an owner task ID", ln_no));
            continue;
        }
        for tid in owner_ids {
            if !actual_ids.contains(tid.as_str()) {
                errs.push(format!("L{}: Ownership Map references unknown owner task `{}` not in plan", ln_no, tid));
            }
        }
    }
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
    let is_v242 = slug_at_least_v242(&abs_plan);
    for t in &tasks {
        let up_files: HashSet<String> = ancestors.get(&t.ma).into_iter().flatten().filter_map(|a| created_map.get(a)).flatten().cloned().collect();
        let tl = line_map.get(&t.ma).map(Vec::as_slice).unwrap_or(&fallback);
        verify_single_task(t, tl, &up_files, &root, &spec_syms, &mut errs);
        if is_v242 {
            verify_dummy_test_header(t, tl[0].0, &tl[0].1, &mut errs);
        }
    }
    if is_v242 {
        verify_ownership_map_v242(&plan_lines, &tasks, &mut errs);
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

fn slice_until_pipe_outside_bt(text: &str) -> &str {
    let mut in_bt = false;
    for (idx, ch) in text.char_indices() {
        if ch == '`' {
            in_bt = !in_bt;
        } else if ch == '|' && !in_bt {
            return &text[..idx];
        }
    }
    text
}

fn parse_giao_tiep_line(
    body: &str,
    produces: &mut BTreeMap<String, (usize, String)>,
    produces_syms: &mut BTreeSet<String>,
    consumes_sigs: &mut BTreeMap<String, (usize, String)>,
    consumes_syms: &mut BTreeSet<String>,
) {
    if let Some(m) = produces_ci_re().find(body) {
        let mut part = slice_until_pipe_outside_bt(&body[m.end()..]);
        if let Some(other) = consumes_ci_re().find(part) {
            part = &part[..other.start()];
        }
        extract_contract_part(part, produces, produces_syms);
    }
    if let Some(m) = consumes_ci_re().find(body) {
        let mut part = slice_until_pipe_outside_bt(&body[m.end()..]);
        if let Some(other) = produces_ci_re().find(part) {
            part = &part[..other.start()];
        }
        extract_contract_part(part, consumes_sigs, consumes_syms);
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
        } else if low.starts_with("giao tiếp:") || low.starts_with("giao tiep:") || low.starts_with("interface:") {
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

fn dfs_dep_cycle(
    node: &str,
    deps: &HashMap<String, HashSet<String>>,
    color: &mut HashMap<String, u8>,
    stack: &mut Vec<String>,
    seen_msgs: &mut HashSet<String>,
    errs: &mut Vec<String>,
) {
    color.insert(node.to_string(), 1);
    stack.push(node.to_string());
    let mut nexts: Vec<&str> = deps.get(node).into_iter().flatten().map(String::as_str).collect();
    nexts.sort_unstable();
    for nxt in nexts {
        match color.get(nxt).copied().unwrap_or(0) {
            1 => {
                let pos = stack.iter().position(|s| s == nxt).unwrap_or(0);
                let mut chain: Vec<&str> = stack[pos..].iter().map(String::as_str).collect();
                chain.push(nxt);
                let msg = format!("Dependency cycle detected in Cần: {}", chain.join(" -> "));
                if seen_msgs.insert(msg.clone()) {
                    errs.push(msg);
                }
            }
            0 => dfs_dep_cycle(nxt, deps, color, stack, seen_msgs, errs),
            _ => {}
        }
    }
    stack.pop();
    color.insert(node.to_string(), 2);
}

fn detect_dep_cycles(tasks: &[Task], deps: &HashMap<String, HashSet<String>>) -> Vec<String> {
    let mut errs = Vec::new();
    for t in tasks {
        for dong in &t.text {
            let trimmed = dong.trim();
            if trimmed.starts_with("Cần:") {
                let part = trimmed.split_once(':').map(|x| x.1).unwrap_or("");
                if task_ref_re().find_iter(part).any(|m| m.as_str() == t.ma) {
                    errs.push(format!("Dependency cycle detected in Cần: {} -> {}", t.ma, t.ma));
                    break;
                }
            }
        }
    }
    let (mut color, mut stack, mut seen_msgs) = (HashMap::new(), Vec::new(), HashSet::new());
    for t in tasks {
        if color.get(&t.ma).copied().unwrap_or(0) == 0 {
            dfs_dep_cycle(&t.ma, deps, &mut color, &mut stack, &mut seen_msgs, &mut errs);
        }
    }
    errs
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
    let cycle_errs = detect_dep_cycles(&tasks, &deps);
    if !cycle_errs.is_empty() {
        cli_log("plan", &format!("check_wave -> tasks={} errors={} (cycle)", tasks.len(), cycle_errs.len()));
        return (1, cycle_errs);
    }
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

fn is_h2_2b_heading(line: &str) -> bool {
    let Some(rest) = line.trim().strip_prefix("## ") else {
        return false;
    };
    let low = rest.trim_start().to_lowercase();
    let Some(after) = low.strip_prefix("2b") else {
        return false;
    };
    after.is_empty() || after.starts_with('.') || after.starts_with(char::is_whitespace)
}

fn step_2b_fence(marker: Option<&'static str>, line: &str) -> (Option<&'static str>, bool) {
    let t = line.trim_start();
    let tok = if t.starts_with("```") { Some("```") } else if t.starts_with("~~~") { Some("~~~") } else { None };
    match (tok, marker) {
        (None, Some(_)) => (marker, true),
        (None, None) => (None, false),
        (Some(tk), None) => (Some(tk), true),
        (Some(tk), Some(m)) if tk == m => (None, true),
        (Some(_), Some(_)) => (marker, true),
    }
}

fn collect_sec2b_body_lines(spec_lines: &[String]) -> Vec<&str> {
    let (mut fence, mut in_2b) = (None, false);
    let mut raw_lines = Vec::new();
    for ln in spec_lines {
        let (nf, skip) = step_2b_fence(fence, ln);
        fence = nf;
        if skip {
            continue;
        }
        if ln.trim_start().starts_with("## ") {
            if is_h2_2b_heading(ln) {
                in_2b = true;
                continue;
            }
            if in_2b {
                break;
            }
        } else if in_2b {
            raw_lines.push(ln.as_str());
        }
    }
    raw_lines
}

fn extract_spec_2b_patterns(spec_lines: &[String]) -> Vec<String> {
    let mut pats = Vec::new();
    for ln in collect_sec2b_body_lines(spec_lines) {
        let s = ln.trim();
        if s.starts_with('|') {
            let cells: Vec<&str> = s.trim_matches('|').split('|').map(str::trim).collect();
            if cells.len() >= 2 && !cells[0].trim_start_matches(':').starts_with("--") {
                let hdr = cells[0].to_lowercase();
                if !matches!(hdr.as_str(), "module" | "mô-đun") {
                    pats.extend(crate::storage::extract_paths_from_text(cells[1]));
                }
            }
        } else if let Some(rest) = s.strip_prefix("- ").or_else(|| s.strip_prefix("* ")) {
            pats.extend(crate::storage::extract_paths_from_text(rest));
        }
    }
    let mut expanded = Vec::new();
    for pat in pats {
        for item in crate::storage::expand_brace_globs(&pat, 256) {
            if !expanded.contains(&item) {
                expanded.push(item);
            }
        }
    }
    expanded
}

/// Verify Spec `§2b` module boundaries cover all non-exempt Plan `Chạm:`/`Sinh ra:` targets.
pub(crate) fn check_spec_2b_covers_plan_cham(spec_path: &Path, plan_path: &Path) -> Result<(), Vec<String>> {
    let spec_raw = fs::read_to_string(spec_path).map_err(|e| vec![format!("cannot read spec: {e}")])?;
    let plan_raw = fs::read_to_string(plan_path).map_err(|e| vec![format!("cannot read plan: {e}")])?;
    let spec_lines: Vec<String> = spec_raw.lines().map(String::from).collect();
    let sec2b = extract_spec_2b_patterns(&spec_lines);
    let (tasks, _) = crate::storage::iter_plan_tasks_and_dod(&plan_raw);
    let mut errs = Vec::new();
    for t in tasks {
        for raw_p in t.files {
            for exp in crate::storage::expand_brace_globs(&raw_p, 256) {
                let norm = crate::storage::normalize_scope_path(&exp, true);
                if norm.is_empty() || crate::storage::is_exempt_scope_path(&norm) {
                    continue;
                }
                if !sec2b.iter().any(|p2b| crate::storage::scope_pattern_matches(p2b, &norm)) {
                    errs.push(format!(
                        "§2b ⊇ Chạm: Plan task {} target '{}' is outside Spec §2b module boundaries.",
                        t.id, exp
                    ));
                }
            }
        }
    }
    if errs.is_empty() { Ok(()) } else { Err(errs) }
}

fn push_unique_errs(dst: &mut Vec<String>, src: impl IntoIterator<Item = String>) {
    for msg in src {
        if !dst.contains(&msg) {
            dst.push(msg);
        }
    }
}

fn path_at_least_sdd2(path: &Path) -> bool {
    static RE_SLUG: OnceLock<Regex> = OnceLock::new();
    let ten = path.file_name().and_then(|s| s.to_str()).unwrap_or("");
    re_cache(&RE_SLUG, r"^\d{4}-\d{2}-\d{2}-\d{4}").is_match(ten)
        && ten.is_char_boundary(15)
        && &ten[..15] >= SDD2_MOC
}

fn header_declares_investigate(lines: &[String]) -> bool {
    static RE_INV: OnceLock<Regex> = OnceLock::new();
    static RE_KIND: OnceLock<Regex> = OnceLock::new();
    let inv_re = re_cache(&RE_INV, r"(?i)^#\s+(?:KHẢO\s+SÁT|INVESTIGATE)\b");
    let kind_re = re_cache(&RE_KIND, r"(?i)^(?:Loại|Work\s+kind)\s*:\s*investigate\b");
    lines.iter().take(15).any(|l| {
        let t = l.trim();
        inv_re.is_match(t) || kind_re.is_match(t)
    })
}

fn header_declares_quick(lines: &[String]) -> bool {
    static RE_Q: OnceLock<Regex> = OnceLock::new();
    static RE_LANE: OnceLock<Regex> = OnceLock::new();
    let q_re = re_cache(&RE_Q, r"(?i)^#\s+QUICK\b");
    let lane_re = re_cache(&RE_LANE, r"(?i)^Lane\s*:\s*quick\b");
    lines.iter().take(15).any(|l| {
        let t = l.trim();
        q_re.is_match(t) || lane_re.is_match(t)
    })
}

fn read_state_field(root: &Path, key: &str) -> Option<String> {
    let raw = fs::read_to_string(root.join("docs").join("tdq").join("state.json")).ok()?;
    let val: Value = serde_json::from_str(&raw).ok()?;
    val.get(key).and_then(Value::as_str).map(|s| s.trim().to_ascii_lowercase())
}

fn spec_has_2b_section(spec_path: &Path) -> bool {
    let Ok(raw) = fs::read_to_string(spec_path) else {
        return false;
    };
    let mut fence = None::<&'static str>;
    for ln in raw.lines() {
        let (nf, skip) = step_2b_fence(fence, ln);
        fence = nf;
        if !skip && is_h2_2b_heading(ln) {
            return true;
        }
    }
    false
}

/// Extract `(label, cmd)` entries for dry-checking `Test:` and `Dự phòng:` commands while keeping 1-arg `extract_plan_ledger_spec`.
pub(crate) fn extract_plan_dry_check_entries(plan_text: &str) -> Vec<(String, String)> {
    let (_allowed, entries) = extract_plan_ledger_spec(plan_text);
    let mut out = Vec::new();
    for e in entries {
        if !e.test_cmd.trim().is_empty() {
            out.push((format!("{} Test", e.id), e.test_cmd));
        }
        if let Some(fc) = e.fallback_cmd.as_deref().map(str::trim).filter(|s| !s.is_empty()) {
            out.push((format!("{} Dự phòng", e.id), fc.to_string())); // i18n-allow
        }
    }
    out
}

fn collect_plan_created_files(plan_lines: &[String]) -> HashSet<String> {
    let tasks = doc_plan(plan_lines);
    let line_map = map_task_lines(plan_lines);
    let mut created = HashSet::new();
    for t in &tasks {
        let tl = line_map.get(&t.ma).map(Vec::as_slice).unwrap_or(&[]);
        for f in &t.sinh_ra {
            created.insert(norm_rel(f));
        }
        for f in &t.vung_file {
            if is_new_file_in_task(tl, f) {
                created.insert(norm_rel(f));
            }
        }
    }
    created
}

fn dry_path_exists(root: &Path, created: &HashSet<String>, raw_tok: &str) -> bool {
    let base = raw_tok.trim_matches(|c| matches!(c, '"' | '\'')).split("::").next().unwrap_or("");
    let norm = norm_rel(base);
    if norm.is_empty() { return false; }
    let full = resolve_path(&norm, root);
    if full.is_file() || full.is_dir() || created.contains(&norm) {
        return true;
    }
    let dir_pfx = if norm.ends_with('/') { norm } else { format!("{norm}/") };
    created.iter().any(|c| c.starts_with(&dir_pfx))
}

fn dry_check_uv_run(tokens: &[String]) -> Result<(), String> {
    let mut i = 0usize;
    while i < tokens.len() && tokens[i].contains('=') && !tokens[i].starts_with('-') { i += 1; }
    if tokens.get(i).is_some_and(|t| t == "env") {
        i += 1;
        while i < tokens.len() && tokens[i].contains('=') && !tokens[i].starts_with('-') { i += 1; }
    }
    if !(tokens.get(i).is_some_and(|t| t == "uv") && tokens.get(i + 1).is_some_and(|t| t == "run")) {
        return Ok(());
    }
    i += 2;
    while i < tokens.len() && tokens[i].starts_with('-') {
        if matches!(tokens[i].as_str(), "--with" | "--python" | "-p" | "--directory") {
            if i + 1 >= tokens.len() || tokens[i + 1].trim().is_empty() {
                return Err(format!("uv run flag {} missing value", tokens[i]));
            }
            i += 2;
        } else {
            i += 1;
        }
    }
    if i >= tokens.len() { Err("uv run has no target command".to_string()) } else { Ok(()) }
}

fn dry_check_tdq_meta_gate(args: &[String], root: &Path, created: &HashSet<String>) -> Option<String> {
    let (mut has_sel, mut saw_files, mut files) = (false, false, Vec::new());
    let mut i = 0usize;
    while i < args.len() {
        let a = args[i].as_str();
        if matches!(a, "--all" | "--changed" | "--staged" | "-h" | "--help") {
            has_sel = true;
        } else if a == "--files" {
            saw_files = true;
            let mut j = i + 1;
            while j < args.len() && !args[j].starts_with('-') { files.push(args[j].as_str()); j += 1; }
            i = j;
            continue;
        } else if let Some(rest) = a.strip_prefix("--files=") {
            saw_files = true;
            files.extend(rest.split(',').map(str::trim).filter(|s| !s.is_empty()));
        }
        i += 1;
    }
    if saw_files && files.is_empty() {
        return Some("tdq_meta_gate.py --files requires >= 1 non-empty file path".to_string());
    }
    if !has_sel && files.is_empty() {
        return Some("tdq_meta_gate.py requires --files <non-empty>, --changed, --staged, or --all".to_string());
    }
    for f in files {
        if !dry_path_exists(root, created, f) {
            return Some(format!("tdq_meta_gate.py target not found on disk or Sinh ra: {f}"));
        }
    }
    None
}

fn dry_check_i18n(args: &[String], root: &Path, created: &HashSet<String>) -> Option<String> {
    let mut paths = Vec::new();
    let mut i = 0usize;
    while i < args.len() {
        let a = args[i].as_str();
        if a == "--kind" {
            if i + 1 >= args.len() { return Some("i18n_check.py --kind missing value".to_string()); }
            i += 2;
            continue;
        }
        if !a.starts_with('-') { paths.push(a); }
        i += 1;
    }
    if paths.is_empty() {
        return Some("i18n_check.py requires >= 1 positional <path> argument".to_string());
    }
    for p in paths {
        if !dry_path_exists(root, created, p) {
            return Some(format!("i18n_check.py path not found on disk or Sinh ra: {p}"));
        }
    }
    None
}

fn dry_check_pytest_args(args: &[String], root: &Path, created: &HashSet<String>) -> Option<String> {
    let mut i = 0usize;
    while i < args.len() {
        let a = args[i].as_str();
        if matches!(a, "-k" | "-m" | "-o" | "-c" | "--rootdir" | "--junitxml" | "--tb" | "--maxfail" | "--confcutdir" | "-W") {
            i += 2;
            continue;
        }
        if !a.starts_with('-') {
            let base = a.split("::").next().unwrap_or("");
            if (base.ends_with(".py") || base.contains('/')) && !dry_path_exists(root, created, a) {
                return Some(format!("pytest target path not found on disk or Sinh ra: {a}"));
            }
        }
        i += 1;
    }
    None
}

fn dry_check_python_target(rest: &[String], root: &Path, created: &HashSet<String>) -> Option<String> {
    let tail = match strip_python_interp_flags(rest) { Ok(t) => t, Err(e) => return Some(e) };
    let Some(first) = tail.first().map(String::as_str) else {
        return Some("python invocation has no script, -m, or -c target".to_string());
    };
    if first == "-c" {
        return if tail.get(1).is_some_and(|s| !s.trim().is_empty()) { None } else { Some("python -c missing inline code".to_string()) };
    }
    if first == "-m" {
        let Some(m) = tail.get(1).map(String::as_str) else { return Some("python -m missing module name".to_string()); };
        if m == "pytest" { return dry_check_pytest_args(&tail[2..], root, created); }
        return None;
    }
    if !dry_path_exists(root, created, first) {
        return Some(format!("python script not found on disk or Sinh ra: {first}"));
    }
    let norm = norm_rel(first);
    match norm.rsplit('/').next().unwrap_or("") {
        "tdq_meta_gate.py" => dry_check_tdq_meta_gate(&tail[1..], root, created),
        "i18n_check.py" => dry_check_i18n(&tail[1..], root, created),
        _ => None,
    }
}

fn dry_check_cargo_or_script(pname: &str, rest: &[String], root: &Path, created: &HashSet<String>) -> Option<String> {
    if pname == "cargo" {
        let Some(sub) = rest.first() else { return Some("cargo missing subcommand".to_string()); };
        if sub.starts_with('-') { return Some(format!("cargo unexpected flag before subcommand: {sub}")); }
        for (idx, tok) in rest.iter().enumerate() {
            let mf = if tok == "--manifest-path" { rest.get(idx + 1).map(String::as_str) } else { tok.strip_prefix("--manifest-path=") };
            if let Some(p) = mf {
                if !dry_path_exists(root, created, p) { return Some(format!("cargo manifest not found: {p}")); }
            }
        }
        return None;
    }
    if matches!(pname, "sh" | "bash" | "zsh" | "node") {
        let first = rest.first().map(String::as_str).unwrap_or("");
        if !first.is_empty() && !first.starts_with('-') && !dry_path_exists(root, created, first) {
            return Some(format!("{pname} script not found on disk or Sinh ra: {first}"));
        }
    }
    None
}

fn dry_check_subcommand(sub: &str, root: &Path, created: &HashSet<String>) -> Option<String> {
    let words = split_shell_words(sub);
    if let Err(e) = dry_check_uv_run(&words) { return Some(e); }
    let toks = strip_env_and_uv_prefix(&words);
    let Some(raw) = toks.first() else { return Some("empty subcommand".to_string()); };
    let prog = raw.replace('\\', "/");
    let pname = prog.rsplit('/').next().unwrap_or(&prog).to_ascii_lowercase();
    let rest = &toks[1..];
    if pname == "py" {
        let adj = if rest.first().is_some_and(|s| s == "-3") { &rest[1..] } else { rest };
        return dry_check_python_target(adj, root, created);
    }
    if pname == "python" || pname.starts_with("python3") || pname == "python.exe" {
        return dry_check_python_target(rest, root, created);
    }
    if matches!(pname.as_str(), "pytest" | "py.test") {
        return dry_check_pytest_args(rest, root, created);
    }
    dry_check_cargo_or_script(&pname, rest, root, created)
}

fn row_violates_r14_cold_smoke(line: &str) -> bool {
    static RE_COLD: OnceLock<Regex> = OnceLock::new();
    static RE_SLA: OnceLock<Regex> = OnceLock::new();
    let cold_re = re_cache(&RE_COLD, r"(?i)(?:cold[-_ ]?spawn|cold[-_ ]?start|no[-_ ]?cache|uncached|\bsmoke\b|tdq_lsp|tdq_graphify|lsp check|khởi chạy|không cache)"); // i18n-allow
    if !cold_re.is_match(line) { return false; }
    let sla_re = re_cache(&RE_SLA, r"(?i)(?:<=|<)\s*(\d+(?:[.,]\d+)?)\s*(ms|s|sec|seconds?|giây)\b"); // i18n-allow
    for cap in sla_re.captures_iter(line) {
        let Ok(v) = cap[1].replace(',', ".").parse::<f64>() else { continue };
        let ms = if cap[2].to_ascii_lowercase() == "ms" { v } else { v * 1000.0 };
        if v > 0.0 && ms < 500.0 { return true; }
    }
    false
}

fn check_r14_cold_smoke_floor(abs_spec: Option<&Path>, plan_lines: &[String], errs: &mut Vec<String>) {
    if let Some(sp) = abs_spec.filter(|p| p.is_file()) {
        if let Ok(raw) = fs::read_to_string(sp) {
            let (mut in_6, mut fence) = (false, None::<&'static str>);
            for (idx, ln) in raw.lines().enumerate() {
                let (nf, skip) = step_2b_fence(fence, ln);
                fence = nf;
                if skip { continue; }
                let t = ln.trim();
                if t.starts_with("## ") {
                    in_6 = t[3..].trim_start().starts_with("6");
                    continue;
                }
                if in_6 && t.starts_with('|') && row_violates_r14_cold_smoke(t) {
                    errs.push(format!("{} L{}: [R14] cold-smoke SLA (< 0.5s / < 500ms) violates Python/CLI floor.", sp.display(), idx + 1));
                }
            }
        }
    }
    for (idx, ln) in plan_lines.iter().enumerate() {
        let t = ln.trim();
        if (t.starts_with("- [") && t.contains(" Q")) && row_violates_r14_cold_smoke(t) {
            errs.push(format!("L{}: [R14] plan Q-check cold-smoke SLA (< 0.5s / < 500ms) violates Python/CLI floor.", idx + 1));
        }
    }
}

fn check_plan_dry_commands(raw: &str, plan_lines: &[String], abs_spec: Option<&Path>, root: &Path, errs: &mut Vec<String>) {
    let created = collect_plan_created_files(plan_lines);
    for (lbl, cmd) in extract_plan_dry_check_entries(raw) {
        for sub in split_safe_and_subcommands(&cmd) {
            if let Some(msg) = dry_check_subcommand(&sub, root, &created) {
                errs.push(format!("[{}] dry-check `{}` failed: {}", lbl, sub, msg));
            }
        }
    }
    check_r14_cold_smoke_floor(abs_spec, plan_lines, errs);
}

fn check_all_spec_and_2b(
    plan_path: &str,
    plan_lines: &[String],
    abs_plan: &Path,
    root: &Path,
    spec_path: Option<&str>,
    is_investigate: bool,
    is_quick: bool,
    errs: &mut Vec<String>,
) -> (bool, Option<PathBuf>) {
    let plan_spec_link = extract_plan_spec_link(plan_lines);
    if let Some(ref raw_link) = plan_spec_link {
        if resolve_plan_spec_link_path(raw_link, abs_plan, root).is_none() {
            push_unique_errs(errs, [format!("Plan Spec: link target not found: {}", raw_link)]);
        }
    }
    let resolved = resolve_plan_spec_path(plan_lines, abs_plan, root, spec_path);
    let is_sdd2 = path_at_least_sdd2(abs_plan) || resolved.as_deref().is_some_and(path_at_least_sdd2);
    if is_sdd2 && !is_quick && plan_spec_link.is_none() {
        push_unique_errs(errs, [format!("Plan {} (>= SDD2_MOC) is missing a `Spec:` link in its header.", plan_path)]);
    }
    match resolved {
        None => push_unique_errs(errs, ["--check-all requires --from-spec <spec> (or a Spec: link in plan) for lint --pair.".to_string()]),
        Some(ref abs_spec) if !abs_spec.is_file() => {
            push_unique_errs(errs, [format!("Spec file not found: {}", spec_path.unwrap_or_else(|| abs_spec.to_str().unwrap_or("")))]);
        }
        Some(ref abs_spec) => {
            if let Err(p_errs) = lint_pair_paths(abs_spec, abs_plan) {
                push_unique_errs(errs, p_errs);
            }
            if !is_investigate && (is_sdd2 || spec_has_2b_section(abs_spec)) {
                if let Err(e2b) = check_spec_2b_covers_plan_cham(abs_spec, abs_plan) {
                    push_unique_errs(errs, e2b);
                }
            }
        }
    }
    (is_sdd2, resolved)
}

pub(crate) fn check_all(plan_path: &str, root_dir: Option<&str>, spec_path: Option<&str>, default_root: &Path) -> (i32, Vec<String>) {
    let root = resolve_root_dir(Some(plan_path), spec_path, root_dir, default_root);
    let abs_plan = resolve_path(plan_path, &root);
    if !abs_plan.is_file() {
        return (1, vec![format!("Plan file not found: {}", plan_path)]);
    }
    let Ok(raw) = fs::read_to_string(&abs_plan) else {
        return (1, vec![format!("Plan file not found: {}", plan_path)]);
    };
    let plan_lines: Vec<String> = raw.lines().map(String::from).collect();
    let (v_rc, v_errs) = verify_plan(plan_path, root_dir, spec_path, default_root);
    let (w_rc, w_errs) = check_wave(plan_path, root_dir, default_root);
    let mut errs = Vec::new();
    push_unique_errs(&mut errs, v_errs);
    push_unique_errs(&mut errs, w_errs);
    if let Err(op_errs) = parse_protected_ops_section(&raw) {
        push_unique_errs(&mut errs, op_errs);
    }
    if let Err(r15_errs) = r15_check_plan_file(&abs_plan) {
        push_unique_errs(&mut errs, r15_errs);
    }
    let is_inv = header_declares_investigate(&plan_lines) || read_state_field(&root, "work_kind").as_deref() == Some("investigate");
    let is_quick = header_declares_quick(&plan_lines) || read_state_field(&root, "lane").as_deref() == Some("quick");
    let (is_sdd2, abs_spec) = check_all_spec_and_2b(plan_path, &plan_lines, &abs_plan, &root, spec_path, is_inv, is_quick, &mut errs);
    if is_sdd2 && !is_inv && !is_quick && extract_plan_ledger_spec(&raw).1.is_empty() {
        push_unique_errs(&mut errs, [format!("Plan {} (>= SDD2_MOC) has 0 verification entries (`Req: M<k>` + `Test:` or DoD `Q<n>`).", plan_path)]);
    }
    if is_sdd2 && !is_inv {
        let mut dry_errs = Vec::new();
        check_plan_dry_commands(&raw, &plan_lines, abs_spec.as_deref(), &root, &mut dry_errs);
        push_unique_errs(&mut errs, dry_errs);
    }
    cli_log("plan", &format!("check_all -> errors={}", errs.len()));
    (if errs.is_empty() && v_rc == 0 && w_rc == 0 { 0 } else { 1 }, errs)
}

// ------------------------------------------------------------------ CLI entrypoint

#[derive(Default)]
struct PlanCliOpts {
    verify_mode: bool,
    wave_mode: bool,
    check_all_mode: bool,
    emit_mode: bool,
    emit_pbt: bool,
    summary: bool,
    allow_empty_3c: bool,
    flag_plan: Option<String>,
    plan_flag: Option<String>,
    plan_pos: Option<String>,
    from_spec: Option<String>,
    root_dir: Option<String>,
    files: Vec<String>,
    refs: Vec<String>,
}

fn plan_help_text() -> &'static str {
    "usage: tdq_plan_scaffold.py [-h] [--plan PLAN] [--files FILES [FILES ...]]\n\
     \x20                            [--refs REFS [REFS ...]] [--from-spec FROM_SPEC]\n\
     \x20                            [--root ROOT_DIR] [--emit-cards [EMIT_CARDS]]\n\
     \x20                            [--verify-plan [VERIFY_PLAN]] [--check-wave [CHECK_WAVE]]\n\
     \x20                            [--check-all [CHECK_ALL]] [--summary] [--allow-empty-3c]\n\
     \x20                            [plan_pos]\n\n\
     Static AST/spec scaffolder, card emitter, plan verifier, and wave checker.\n\n\
     options:\n\
     \x20 -h, --help            show this help message and exit\n\
     \x20 --plan PLAN           path to plan markdown\n\
     \x20 --files FILES [...]   target source files\n\
     \x20 --refs REFS [...]     reference source files\n\
     \x20 --from-spec SPEC      path to approved spec markdown (§3c)\n\
     \x20 --root, --root-dir    project root dir\n\
     \x20 --emit-cards [PLAN]   emit Per-Task Mini-Spec cards\n\
     \x20 --emit-pbt            emit property-based test scaffolding stubs\n\
     \x20 --verify-plan [PLAN]  verify symbols and asserts in plan\n\
     \x20 --check-wave [PLAN]   verify CONTRACT-DELTA across waves\n\
     \x20 --check-all [PLAN]    run --verify-plan, --check-wave, and lint --pair\n\
     \x20 --summary             emit compact symbol/signature summary\n\
     \x20 --allow-empty-3c      allow empty §3c with soft warning"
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
    cur.strip_prefix(&format!("{}=", flag)).map(|v| { *i += 1; Some(v.to_string()) })
}

fn take_req_val(args: &[String], i: &mut usize, flag: &str) -> Result<Option<String>, i32> {
    let Some(cur) = args.get(*i) else { return Ok(None); };
    if cur == flag {
        let Some(val) = args.get(*i + 1) else {
            eprintln!("error: argument {} requires a value", flag);
            return Err(2);
        };
        *i += 2;
        return Ok(Some(val.clone()));
    }
    if let Some(val) = cur.strip_prefix(&format!("{}=", flag)) {
        *i += 1;
        return Ok(Some(val.to_string()));
    }
    Ok(None)
}

fn push_split_items(raw: &str, out: &mut Vec<String>) {
    for part in raw.split(',') {
        let clean = part.trim().to_string();
        if !clean.is_empty() && !out.contains(&clean) {
            out.push(clean);
        }
    }
}

fn take_list_arg(args: &[String], i: &mut usize, flag: &str, out: &mut Vec<String>) -> Result<bool, i32> {
    let Some(cur) = args.get(*i) else { return Ok(false); };
    if cur == flag {
        *i += 1;
        let start_len = out.len();
        while let Some(nxt) = args.get(*i) {
            if nxt.starts_with('-') {
                break;
            }
            push_split_items(nxt, out);
            *i += 1;
        }
        if out.len() == start_len {
            eprintln!("error: argument {} requires at least one argument", flag);
            return Err(2);
        }
        return Ok(true);
    }
    if let Some(rest) = cur.strip_prefix(&format!("{}=", flag)) {
        push_split_items(rest, out);
        *i += 1;
        return Ok(true);
    }
    Ok(false)
}

fn parse_plan_cli(args: &[String]) -> Result<Option<PlanCliOpts>, i32> {
    let mut opts = PlanCliOpts::default();
    let mut i = 0usize;
    while i < args.len() {
        let a = args[i].as_str();
        if a == "-h" || a == "--help" {
            return Ok(None);
        }
        if a == "--summary" { opts.summary = true; i += 1; }
        else if a == "--allow-empty-3c" { opts.allow_empty_3c = true; i += 1; }
        else if a == "--emit-pbt" { opts.emit_pbt = true; i += 1; }
        else if let Some(v) = take_opt_val(args, &mut i, "--check-all") {
            opts.check_all_mode = true;
            if opts.flag_plan.is_none() { opts.flag_plan = v; }
        } else if let Some(v) = take_opt_val(args, &mut i, "--verify-plan") {
            opts.verify_mode = true;
            if opts.flag_plan.is_none() { opts.flag_plan = v; }
        } else if let Some(v) = take_opt_val(args, &mut i, "--check-wave") {
            opts.wave_mode = true;
            if opts.flag_plan.is_none() { opts.flag_plan = v; }
        } else if let Some(v) = take_opt_val(args, &mut i, "--emit-cards") {
            opts.emit_mode = true;
            if opts.flag_plan.is_none() { opts.flag_plan = v; }
        } else if take_list_arg(args, &mut i, "--files", &mut opts.files)?
            || take_list_arg(args, &mut i, "--refs", &mut opts.refs)?
        {} else if let Some(v) = take_req_val(args, &mut i, "--plan")? { opts.plan_flag = Some(v); }
        else if let Some(v) = take_req_val(args, &mut i, "--from-spec")? { opts.from_spec = Some(v); }
        else if let Some(v) = take_req_val(args, &mut i, "--root")? { opts.root_dir = Some(v); }
        else if let Some(v) = take_req_val(args, &mut i, "--root-dir")? { opts.root_dir = Some(v); }
        else if a.starts_with('-') || opts.plan_pos.is_some() {
            eprintln!("error: unrecognized arguments: {}", a);
            return Err(2);
        } else {
            opts.plan_pos = Some(a.to_string());
            i += 1;
        }
    }
    Ok(Some(opts))
}

fn run_check_mode(mode: &str, opts: PlanCliOpts, default_root: &Path) -> i32 {
    let Some(plan_path) = opts.flag_plan.or(opts.plan_flag).or(opts.plan_pos) else {
        eprintln!("Usage error: --{} requires a plan file path.", mode);
        return 2;
    };
    let (rc, errs, ok_msg) = match mode {
        "check-all" => {
            let (rc, errs) = check_all(&plan_path, opts.root_dir.as_deref(), opts.from_spec.as_deref(), default_root);
            (rc, errs, format!("OK: check-all passed for `{}`.", plan_path))
        }
        "verify-plan" => {
            let (rc, errs) = verify_plan(&plan_path, opts.root_dir.as_deref(), opts.from_spec.as_deref(), default_root);
            (rc, errs, format!("OK: verified `{}` with 0 errors.", plan_path))
        }
        _ => {
            let (rc, errs) = check_wave(&plan_path, opts.root_dir.as_deref(), default_root);
            (rc, errs, format!("OK: wave check passed for `{}`.", plan_path))
        }
    };
    for msg in errs {
        eprintln!("{}", msg);
    }
    if rc == 0 {
        println!("{}", ok_msg);
    }
    rc
}

/// Execute `tdq plan` commands natively in Rust (`--check-all`, `--verify-plan`, `--check-wave`, `--emit-cards`, `--files`, `--refs`).
pub fn run_plan_cmd(args: &[String], default_root: &Path) -> i32 {
    let opts = match parse_plan_cli(args) {
        Ok(Some(o)) => o,
        Ok(None) => { println!("{}", plan_help_text()); return 0; }
        Err(rc) => return rc,
    };
    if opts.check_all_mode { return run_check_mode("check-all", opts, default_root); }
    if opts.verify_mode { return run_check_mode("verify-plan", opts, default_root); }
    if opts.wave_mode { return run_check_mode("check-wave", opts, default_root); }
    let root = resolve_root_dir(
        opts.flag_plan.as_deref().or(opts.plan_flag.as_deref()).or(opts.plan_pos.as_deref()),
        opts.from_spec.as_deref(),
        opts.root_dir.as_deref(),
        default_root,
    );
    if opts.emit_mode {
        let plan = opts.flag_plan.or(opts.plan_flag).or(opts.plan_pos);
        let eopts = EmitCardsOpts {
            plan_path: plan.as_deref(), refs: &opts.refs, spec_path: opts.from_spec.as_deref(),
            files: &opts.files, root: &root, summary: opts.summary,
            allow_empty_3c: opts.allow_empty_3c, emit_pbt: opts.emit_pbt,
        };
        return match emit_cards(&eopts) {
            Ok(out) => { print!("{}", out); 0 }
            Err(e) => { eprintln!("Error: {}", e); 1 }
        };
    }
    if opts.emit_pbt {
        let plan = opts.plan_flag.or(opts.plan_pos);
        return match emit_pbt_only(
            plan.as_deref(), opts.from_spec.as_deref(), &opts.files, &root, opts.summary,
        ) {
            Ok(out) => { print!("{}", out); 0 }
            Err(e) => { eprintln!("Error: {}", e); 1 }
        };
    }
    if !opts.files.is_empty() || !opts.refs.is_empty() {
        return match format_file_anchors(&opts.files, &opts.refs, opts.from_spec.as_deref(), &root, opts.summary, opts.allow_empty_3c) {
            Ok(out) => { print!("{}", out); 0 }
            Err(e) => { eprintln!("Error: {}", e); 1 }
        };
    }
    eprintln!("usage: tdq_plan_scaffold.py [-h] [--files ...] [--emit-cards ...] [--verify-plan ...] [--check-wave ...] [--check-all ...]");
    2
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::cli::team_cmd::scan_py_triple_quote;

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
        assert_eq!(run_plan_cmd(&["--emit-cards".into(), good.to_string_lossy().into()], &tmp), 0);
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

    #[test]
    fn test_p14_emit_cards_cycle_interface_and_v242_gates() {
        let tmp = env::temp_dir().join(format!("tdq_plan_p14_unit_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        write_f(&tmp, "src/a.py", "def fn_a(x: int) -> int:\n    return x\n");
        write_f(&tmp, "src/b.py", "def fn_b(y: str) -> str:\n    return y\n");
        write_f(&tmp, "docs/tdq/state.json", "{\"doc_lang\": \"en\"}\n");
        let spec = write_f(
            &tmp,
            "docs/tdq/spec/2026-12-08-2113-demo.md",
            "# SPEC\n## 3b. Capabilities\n| Skill | Source | Verdict | Where used |\n|---|---|---|---|\n| `tdq-deep` | plugin | USE | Use in `src/a.py` |\n## 3c. Algo\n1. Prose only.\n## 4. Req\n",
        );
        let cards = emit_cards(&EmitCardsOpts {
            plan_path: None,
            refs: &[],
            spec_path: Some(&spec.to_string_lossy()),
            files: &["src/a.py".into(), "src/b.py".into()],
            root: &tmp,
            summary: false,
            allow_empty_3c: false,
            emit_pbt: false,
        })
        .expect("emit cards succeeds post-cutoff on existing files");
        assert!(cards.contains("**T1.1**") && cards.contains("**T1.2**"));
        assert!(cards.contains("- Interface:") && cards.contains("Cần: None"));
        assert!(cards.contains("- Dùng: `tdq-deep`"));

        let cyc = write_f(
            &tmp,
            "docs/tdq/plan/2026-12-08-2113-cyc.md",
            "# PLAN\n## P1 — c\n- [ ] **T1.1** A — Test: `pytest -q`\n  - Chạm: `src/a.py`\n  - Cần: T1.2\n- [ ] **T1.2** B — Test: `pytest -q`\n  - Chạm: `src/b.py`\n  - Cần: T1.1\n",
        );
        let (rc_c, errs_c) = check_wave(&cyc.to_string_lossy(), None, &tmp);
        assert_eq!(rc_c, 1);
        assert!(errs_c.iter().any(|e| e.contains("cycle") && e.contains("T1.1 -> T1.2 -> T1.1")));

        let post = write_f(
            &tmp,
            "docs/tdq/plan/2026-12-08-2113-post.md",
            "# PLAN\n## Ownership Map\n| Contract | Owner | Consumers |\n|---|---|---|\n| `fn_a` | `T9.9` | - |\n## P1 — c\n- [ ] **T1.1** A — Test: `true`\n  - Chạm: `src/a.py`\n",
        );
        let (rc_v, errs_v) = verify_plan(&post.to_string_lossy(), None, None, &tmp);
        assert_eq!(rc_v, 1);
        let joined = errs_v.join("\n");
        assert!(joined.contains("trivial dummy Test command") && joined.contains("T9.9"));
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_pbt_scaffolding_oracle_property_for_py_rs_ts() {
        let tmp = env::temp_dir().join(format!("tdq_plan_pbt_unit_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        write_f(&tmp, "src/a.py", "def f(x: int) -> int:\n    return x\n");
        write_f(&tmp, "src/b.rs", "pub fn g(x: i64) -> i64 {\n    x\n}\n");
        write_f(&tmp, "src/c.ts", "export function h(x: number): number {\n  return x;\n}\n");
        let spec = write_f(
            &tmp,
            "docs/tdq/spec/2026-12-15-0100-pbt.md",
            "# SPEC\n## 1c. MVP\n| ID | Item | Status | Criteria | Oracle | Ref |\n|---|---|---|---|---|---|\n| M1 | Py (`src/a.py`) | INCLUDED | KHI f -> PHAI ok | Property | §2#1 |\n| M2 | Rs (`src/b.rs`) | INCLUDED | KHI g -> PHAI ok | Property | §2#2 |\n| M3 | Ts (`src/c.ts`) | INCLUDED | KHI h -> PHAI ok | Property | §2#3 |\n## 3c. Contracts\n| `src/a.py` | `f(x: int) -> int` |\n",
        );
        let cards = emit_cards(&EmitCardsOpts {
            plan_path: None, refs: &[], spec_path: Some(&spec.to_string_lossy()),
            files: &["src/a.py".into(), "src/b.rs".into(), "src/c.ts".into()],
            root: &tmp, summary: false, allow_empty_3c: false, emit_pbt: false,
        }).unwrap();
        assert!(cards.contains("Hypothesis") && cards.contains("@settings(max_examples=100)"));
        assert!(cards.contains("proptest!") && cards.contains("fn prop_b"));
        assert!(cards.contains("fast-check") && cards.contains("numRuns: 100"));
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_check_all_enforces_four_approve_gates_and_emit_cards_from_spec() {
        let tmp = env::temp_dir().join(format!("tdq_plan_4gates_unit_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        write_f(&tmp, "src/a.py", "def compute(val: int) -> int:\n    return val + 1\n");
        write_f(&tmp, "src/b.py", "def other() -> int:\n    return 2\n");
        let spec = write_f(
            &tmp,
            "docs/tdq/spec/2026-12-15-0900-demo.md",
            "# SPEC\n## 1c. MVP\n| ID | Item | Status | Criteria | Ref |\n|---|---|---|---|---|\n| M1 | Compute (`src/a.py`) | INCLUDED | KHI run -> PHAI ok | §2#1 |\n## 2b. Scope\n| Module | Paths |\n|---|---|\n| core | `src/a.py` |\n## 3b. Capabilities\n| Skill | Source | Verdict | Where used |\n|---|---|---|---|\n| `tdq-deep` | plugin | USE | In `src/a.py` |\n## 3c. Contracts\n| `src/a.py` | `compute(val: int) -> int` |\n",
        );
        // 1) --emit-cards --from-spec works natively WITHOUT --files and prefills §1c#M1
        let cards = emit_cards(&EmitCardsOpts {
            plan_path: None,
            refs: &[],
            spec_path: Some(&spec.to_string_lossy()),
            files: &[],
            root: &tmp,
            summary: false,
            allow_empty_3c: false,
            emit_pbt: false,
        })
        .expect("emit-cards --from-spec works without --files");
        assert!(cards.contains("§1c#M1") && cards.contains("src/a.py"));

        // 2) Broken plan hitting all 4 approve-plan gates
        let bad_plan = write_f(
            &tmp,
            "docs/tdq/plan/2026-12-15-0900-demo.md",
            "# PLAN\n## P1 — Build\n- [ ] **T1.1** (e5m) Bad — Test: `pytest -q`\n  - Chạm: `src/b.py`\n  - Ca góc hiểm & Assert:\n    - Tiêu chí: `assert 1 == 1`\n## Protected Operations\n- `mcp:*` — Wildcard\n- `mcp:<server>::tool` — Placeholder\n- `git:push-force` — Tier 1\n",
        );
        let (rc_bad, errs_bad) = check_all(&bad_plan.to_string_lossy(), None, Some(&spec.to_string_lossy()), &tmp);
        assert_eq!(rc_bad, 1);
        let joined = errs_bad.join("\n");
        assert!(joined.contains("[R15]"), "missing R15 gate: {}", joined);
        assert!(joined.contains("§2b"), "missing §2b scope gate: {}", joined);
        assert!(joined.contains("mcp:*") && joined.contains("<server>") && joined.contains("push-force"), "missing protected ops syntax gate: {}", joined);
        assert!(joined.contains("0 verification entries") && joined.contains("missing a `Spec:` link"), "missing 0-ledger/Spec link gate: {}", joined);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_dry_check_blocks_empty_files_missing_script_and_r14_floor() {
        let tmp = env::temp_dir().join(format!("tdq_plan_dry_unit_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        write_f(&tmp, "src/a.py", "def compute(v): return v\n");
        write_f(&tmp, "scripts/tdq_meta_gate.py", "print(1)\n");
        write_f(&tmp, "scripts/i18n_check.py", "print(1)\n");
        let spec_ok = write_f(&tmp, "docs/tdq/spec/2026-12-15-2105-dry.md", "# SPEC\n## 6. Metrics\n| Q1 | Rust PreToolUse hook | `<= 15 ms` | `2 ms` | Optimize |\n");
        let created: HashSet<String> = ["scripts/new_qc.py".to_string()].into();
        assert!(dry_check_subcommand("python3 -B scripts/tdq_meta_gate.py --files", &tmp, &created).is_some());
        assert!(dry_check_subcommand("python3 -B -X utf8 scripts/i18n_check.py --json", &tmp, &created).is_some());
        assert!(dry_check_subcommand("python3 -B scripts/missing.py", &tmp, &created).is_some());
        assert!(dry_check_subcommand("python3 -B scripts/new_qc.py", &tmp, &created).is_none());
        let mut errs = Vec::new();
        check_r14_cold_smoke_floor(Some(&spec_ok), &[], &mut errs);
        assert!(errs.is_empty(), "Rust 15ms hook must not trigger R14 cold-smoke error: {:?}", errs);
        let spec_bad = write_f(&tmp, "docs/tdq/spec/2026-12-15-2106-bad.md", "# SPEC\n## 6. Metrics\n| Q1 | Cold-spawn `tdq_lsp` smoke | `<= 0.4s` | `600ms` | Relax |\n");
        check_r14_cold_smoke_floor(Some(&spec_bad), &[], &mut errs);
        assert_eq!(errs.len(), 1);
        let _ = fs::remove_dir_all(&tmp);
    }
}
