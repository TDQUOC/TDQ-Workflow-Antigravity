//! Plan R15 (Self-Contained Task Blocks, ANTI-2, Ownership Map) and spec↔plan `--pair` traceability.

use super::{
    file_name_str, find_with_bounds, is_word_char, lexical_abs_path, log_msg, next_char,
    parent_dir_name, prev_char, re_heading, re_inline_code, re_slot, report,
    spec_rules::{
        check_spec_1c_traceability, lane_of_spec, r14_split_row, spec3b_rows,
        spec_1c_included_hints,
    },
    Doc, BANNED_PLACEHOLDERS, CONTRACT_FIELDS, CONTRACT_SCAN, EXT_CODE, EXT_CONFIG,
    OPT_V242_MOC, R15_MOC,
};
use regex::Regex;
use std::collections::{HashMap, HashSet};
use std::path::Path;
use std::sync::OnceLock;

fn normalize_posix_rel(rel: &str) -> String {
    let raw = rel.trim().replace('\\', "/");
    let is_abs = raw.starts_with('/');
    let mut parts: Vec<&str> = Vec::new();
    for seg in raw.split('/') {
        match seg {
            "" | "." => {}
            ".." => {
                if !parts.is_empty() && parts.last() != Some(&"..") {
                    parts.pop();
                } else if !is_abs {
                    parts.push("..");
                }
            }
            s => parts.push(s),
        }
    }
    let mut out = if is_abs {
        format!("/{}", parts.join("/"))
    } else if parts.is_empty() {
        ".".to_string()
    } else {
        parts.join("/")
    };
    while let Some(stripped) = out.strip_prefix("./") {
        out = stripped.to_string();
    }
    out
}

fn is_diagnostic_artifact_path(rel: &str) -> bool {
    if rel.is_empty() {
        return false;
    }
    let low = normalize_posix_rel(rel).to_lowercase();
    if low.starts_with("docs/tdq/artifacts/") || low.starts_with("docs/tdq/bench/") {
        return true;
    }
    let bytes = low.as_bytes();
    let is_abs = low.starts_with('/') || (bytes.len() >= 2 && bytes[1] == b':');
    is_abs && (low.contains("/docs/tdq/artifacts/") || low.contains("/docs/tdq/bench/"))
}

fn is_tdq_workflow_path(rel: &str) -> bool {
    if rel.is_empty() {
        return false;
    }
    let low = normalize_posix_rel(rel).to_lowercase();
    if low.starts_with("docs/tdq/") {
        return true;
    }
    let bytes = low.as_bytes();
    let is_abs = low.starts_with('/') || (bytes.len() >= 2 && bytes[1] == b':');
    is_abs && low.contains("/docs/tdq/")
}

pub(super) fn is_product_source_path(rel: &str) -> bool {
    if rel.is_empty() || is_diagnostic_artifact_path(rel) || is_tdq_workflow_path(rel) {
        return false;
    }
    let low = normalize_posix_rel(rel).to_lowercase();
    EXT_CODE.iter().any(|ext| low.ends_with(ext))
}

fn re_r15_path() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"[A-Za-z0-9_./\\-]+\.[A-Za-z][A-Za-z0-9]*")
}

pub(super) fn re_r15_task() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"^-\s*\[[ ~x>]\]\s*\*\*((?:T|QC)\d+(?:[A-Za-z0-9.]*))\*\*")
}

fn plan_sau_moc(path: &str) -> bool {
    static RE: OnceLock<Regex> = OnceLock::new();
    let date_re = re_slot(&RE, r"^\d{4}-\d{2}-\d{2}");
    let name = file_name_str(Path::new(path));
    date_re.is_match(&name) && name.len() >= 10 && &name[..10] >= R15_MOC
}

fn legacy_r15(doc: &Doc, out: &mut Vec<String>) {
    let prefixes = ["- [ ] **T", "- [x] **T", "- [~] **T", "- [>] **T"];
    let path_re = re_r15_path();
    let logic_kw = ["đặc tả", "logic", "giải thuật", "thuật toán", "pseudo-code"];
    let mut tasks: Vec<(usize, Vec<&str>)> = Vec::new();
    let (mut curr_idx, mut curr_lines): (Option<usize>, Vec<&str>) = (None, Vec::new());
    for (i, line) in doc.lines.iter().enumerate() {
        if doc.in_fence[i] { continue; }
        if prefixes.iter().any(|p| line.starts_with(p)) {
            if let Some(idx) = curr_idx {
                tasks.push((idx, std::mem::take(&mut curr_lines)));
            }
            curr_idx = Some(i);
        } else if curr_idx.is_some() {
            if line.starts_with(' ') || line.starts_with('\t') {
                curr_lines.push(line);
            } else if !line.trim().is_empty() {
                tasks.push((curr_idx.take().unwrap(), std::mem::take(&mut curr_lines)));
            }
        }
    }
    if let Some(idx) = curr_idx {
        tasks.push((idx, curr_lines));
    }
    for (task_idx, indented) in tasks {
        let has_code = indented.iter().any(|l| {
            let clean = l.trim_start().trim_start_matches(['-', '*']).replace("**", "").trim().to_lowercase();
            (is_cham_label(&clean) || clean.contains("chạm:") || clean.contains("cham:"))
                && path_re.find_iter(l).any(|m| is_product_source_path(m.as_str()))
        });
        let has_logic = indented.iter().any(|l| logic_kw.iter().any(|kw| l.to_lowercase().contains(kw)));
        if has_code && !has_logic {
            report(out, doc, task_idx, "R15", "task can thiệp mã nguồn nhưng thiếu khối đặc tả kỹ thuật/pseudo-code (Rule R15: Self-Contained Task Block)");
        }
    }
}

pub(super) struct PlanTask<'a> {
    pub(super) idx: usize,
    pub(super) id: String,
    pub(super) head: &'a str,
    pub(super) body: Vec<(usize, &'a str)>,
    pub(super) end: usize,
}

pub(super) fn extract_plan_tasks(doc: &Doc) -> Vec<PlanTask<'_>> {
    let task_re = re_r15_task();
    let mut tasks = Vec::new();
    let mut curr: Option<PlanTask<'_>> = None;
    for (i, line) in doc.lines.iter().enumerate() {
        if doc.in_fence[i] {
            if let Some(ref mut c) = curr { c.end = i; }
            continue;
        }
        if let Some(cap) = task_re.captures(line) {
            if let Some(c) = curr.take() { tasks.push(c); }
            curr = Some(PlanTask { idx: i, id: cap[1].to_string(), head: line, body: Vec::new(), end: i });
        } else if let Some(ref mut c) = curr {
            if line.starts_with(' ') || line.starts_with('\t') {
                c.body.push((i, line));
                if !line.trim().is_empty() { c.end = i; }
            } else if !line.trim().is_empty() {
                tasks.push(curr.take().unwrap());
            }
        }
    }
    if let Some(c) = curr { tasks.push(c); }
    tasks
}

fn line_indent(line: &str) -> usize {
    let trimmed = line.trim_start_matches([' ', '\t']);
    line[..line.len() - trimmed.len()]
        .chars()
        .map(|c| if c == '\t' { 4 } else { 1 })
        .sum()
}

/// Return true when a lowered bullet label matches `chạm:` or `chạm / sinh ra:`.
pub(crate) fn is_cham_label(clean_lower: &str) -> bool {
    for prefix in ["chạm", "cham"] {
        if let Some(after) = clean_lower.strip_prefix(prefix) {
            let rest = after.trim_start();
            if rest.starts_with(':') {
                return true;
            }
            if let Some(after_slash) = rest.strip_prefix('/') {
                let sub = after_slash.trim_start();
                if let Some(after_sinh) = sub.strip_prefix("sinh ra") {
                    if after_sinh.trim_start().starts_with(':') {
                        return true;
                    }
                }
            }
        }
    }
    false
}

fn has_cham_marker(body_norm: &str) -> bool {
    if body_norm.contains("chạm:") || body_norm.contains("cham:") {
        return true;
    }
    body_norm.lines().any(|ln| {
        let trimmed = ln.trim_start();
        let no_bullet = trimmed.strip_prefix("- ").or_else(|| trimmed.strip_prefix("* ")).unwrap_or(trimmed).trim();
        is_cham_label(no_bullet)
    })
}

fn push_unique_paths(text: &str, path_re: &Regex, paths: &mut Vec<String>) {
    for m in path_re.find_iter(text) {
        let s = m.as_str().to_string();
        if !paths.contains(&s) {
            paths.push(s);
        }
    }
}

fn cham_paths(body: &[(usize, &str)]) -> Vec<String> {
    static RE_LIST: OnceLock<Regex> = OnceLock::new();
    let list_re = re_slot(&RE_LIST, r"^\s*[-*]\s*");
    let path_re = re_r15_path();
    let (mut in_cham, mut cham_indent, mut paths) = (false, 0usize, Vec::new());
    for &(_, line) in body {
        if line.trim().is_empty() { continue; }
        let indent = line_indent(line);
        let clean = list_re.replace(line, "").replace("**", "").trim().to_lowercase();
        if is_cham_label(&clean) {
            in_cham = true;
            cham_indent = indent;
            if let Some((_, tail)) = line.split_once(':') {
                push_unique_paths(tail, path_re, &mut paths);
            }
            continue;
        }
        if !in_cham || indent <= cham_indent {
            in_cham = false;
            continue;
        }
        push_unique_paths(line, path_re, &mut paths);
    }
    paths
}

fn find_banned_placeholder(line: &str) -> Option<String> {
    static RE_PH: OnceLock<Vec<(&'static str, Regex)>> = OnceLock::new();
    static RE_ELLIPSIS: OnceLock<Regex> = OnceLock::new();
    static RE_FIELD: OnceLock<Regex> = OnceLock::new();
    let ph_list = RE_PH.get_or_init(|| {
        BANNED_PLACEHOLDERS.iter().map(|&p| (p, Regex::new(&format!("(?i){}", regex::escape(p))).expect("phrase regex"))).collect()
    });
    let outside = re_inline_code().replace_all(line, " ");
    for (phrase, rx) in ph_list {
        if find_with_bounds(rx, &outside, |s, st, en| !prev_char(s, st).is_some_and(is_word_char) && !next_char(s, en).is_some_and(is_word_char)).is_some() {
            return Some((*phrase).to_string());
        }
    }
    if re_slot(&RE_ELLIPSIS, r"^\s*(?:\d+\.|[-*])\s+.*\.\.\.\s*$").is_match(&outside) {
        return Some("...".to_string());
    }
    if let Some(cap) = re_slot(&RE_FIELD, r"^\s*[-*]\s*[^:]+:\s*`([^`]*)`\s*$").captures(line) {
        let low = cap[1].trim().to_lowercase();
        if low == "..." || BANNED_PLACEHOLDERS.contains(&low.as_str()) {
            return Some(low);
        }
    }
    None
}

pub(super) fn match_anti2(text: &str) -> Option<&'static str> {
    static RE_TRUE: OnceLock<Regex> = OnceLock::new();
    static RE_EQ: OnceLock<Regex> = OnceLock::new();
    static RE_LEN: OnceLock<Regex> = OnceLock::new();
    static RE_LEN_GT: OnceLock<Regex> = OnceLock::new();
    static RE_BOOL: OnceLock<Regex> = OnceLock::new();
    static RE_EXISTS: OnceLock<Regex> = OnceLock::new();
    static RE_TP: OnceLock<Regex> = OnceLock::new();
    static RE_CONTENT: OnceLock<Regex> = OnceLock::new();
    let content_re = re_slot(&RE_CONTENT, r#"(?i)(?:['")\]]\s+in\s+[A-Za-z_]|open\(|read_text|\.read\(|json\.load|get-content|select-string|-match|\bgrep\b|\brg\b|\bdiff\b|returncode|lastexitcode|\bexit\s+\d|==|!=|&&|\|\|)"#);
    let true_re = re_slot(&RE_TRUE, r"\bassert\s*\(?\s*True\s*\)?");
    if find_with_bounds(true_re, text, |s, _, en| next_char(s, en).is_none_or(|c| c.is_whitespace() || matches!(c, ',' | ';' | ')' | '"' | '\'' | '`'))).is_some() {
        return Some("assert True");
    }
    if re_slot(&RE_EQ, r"\bassert\s*\(?\s*(\d+)\s*==\s*(\d+)\s*\)?").captures_iter(text).any(|c| c[1] == c[2]) {
        return Some("assert 1 == 1");
    }
    if re_slot(&RE_LEN, r"\bassert\s+len\([^)]*\)\s*>=\s*0\b").is_match(text) {
        return Some("assert len(...) >= 0");
    }
    if re_slot(&RE_LEN_GT, r"\blen\([^)]*\)\s*>\s*-1\b").is_match(text) {
        return Some("assert len(...) > -1");
    }
    if re_slot(&RE_BOOL, r"\bassert\s*\(?\s*bool\s*\(").is_match(text) {
        return Some("assert bool(");
    }
    if !content_re.is_match(text) {
        if re_slot(&RE_EXISTS, r"\bos\.path\.exists\s*\(").is_match(text) { return Some("bare os.path.exists"); }
        if re_slot(&RE_TP, r"(?i)\bTest-Path\b").is_match(text) { return Some("bare Test-Path"); }
    }
    None
}

fn slug_at_least_v242(path: &str) -> bool {
    static RE_SLUG: OnceLock<Regex> = OnceLock::new();
    let ten = file_name_str(Path::new(path));
    re_slot(&RE_SLUG, r"^\d{4}-\d{2}-\d{2}-\d{4}").is_match(&ten) && ten.is_char_boundary(15) && &ten[..15] >= OPT_V242_MOC
}

fn unwrap_outer_backticks(text: &str) -> &str {
    let s = text.trim();
    if s.len() >= 2 && s.starts_with('`') && s.ends_with('`') && !s[1..s.len() - 1].contains('`') {
        s[1..s.len() - 1].trim()
    } else {
        s
    }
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
    let env_re = re_slot(&RE_ENV, r#"^(?:[A-Za-z_][A-Za-z0-9_]*=(?:'[^']*'|"[^"]*"|\S*)\s+)+"#);
    let owned = env_re.replace(cur, "").trim().to_string();
    let s = owned.as_str();
    if s.is_empty() { return Some("empty command"); }
    if s == ":" || s.starts_with(": ") { return Some(":"); }
    if re_slot(&RE_TRUE, r"^(?:/usr/bin/|/bin/)?true$").is_match(s) { return Some("true"); }
    if re_slot(&RE_EXIT0, r"(?i)^exit\s+0$").is_match(s) { return Some("exit 0"); }
    if re_slot(&RE_ECHO, r"(?i)^(?:echo|printf)(?:\s|$)").is_match(s) { return Some("bare echo"); }
    if re_slot(&RE_PY_SQ, r"^(?:python3?|py\s+-3)\s+-c\s+'\s*(?:pass|exit\(0\))?\s*'$").is_match(s)
        || re_slot(&RE_PY_DQ, r#"^(?:python3?|py\s+-3)\s+-c\s+"\s*(?:pass|exit\(0\))?\s*"$"#).is_match(s)
    {
        return Some("no-op python");
    }
    None
}

fn split_shell_segments(cmd: &str) -> Vec<&str> {
    let (mut parts, mut start, mut quote, mut esc) = (Vec::new(), 0usize, None::<char>, false);
    let bytes = cmd.as_bytes();
    let mut i = 0usize;
    while i < bytes.len() {
        let ch = cmd[i..].chars().next().unwrap();
        let clen = ch.len_utf8();
        if esc { esc = false; }
        else if ch == '\\' && quote != Some('\'') { esc = true; }
        else if let Some(q) = quote { if ch == q { quote = None; } }
        else if ch == '\'' || ch == '"' { quote = Some(ch); }
        else if ch == ';' || ch == '|' || (ch == '&' && bytes.get(i + 1) == Some(&b'&')) {
            let seg = cmd[start..i].trim();
            if !seg.is_empty() { parts.push(seg); }
            i += if (ch == '&' || ch == '|') && bytes.get(i + 1) == Some(&(ch as u8)) { 2 } else { 1 };
            start = i;
            continue;
        }
        i += clen;
    }
    let tail = cmd[start..].trim();
    if !tail.is_empty() { parts.push(tail); }
    parts
}

fn dummy_test_clause(raw_clause: &str) -> Option<&'static str> {
    static RE_SH_SQ: OnceLock<Regex> = OnceLock::new();
    static RE_SH_DQ: OnceLock<Regex> = OnceLock::new();
    let mut cmd = unwrap_outer_backticks(raw_clause).to_string();
    if let Some(cap) = re_slot(&RE_SH_SQ, r"(?s)^(?:(?:ba|z)?sh)\s+-c\s+'(.*)'$").captures(&cmd) {
        cmd = cap[1].trim().to_string();
    } else if let Some(cap) = re_slot(&RE_SH_DQ, r#"(?s)^(?:(?:ba|z)?sh)\s+-c\s+"(.*)"$"#).captures(&cmd) {
        cmd = cap[1].trim().to_string();
    }
    let parts = split_shell_segments(&cmd);
    if parts.is_empty() { return Some("empty command"); }
    let mut first = None;
    for part in parts {
        let lbl = classify_trivial_segment(part)?;
        if first.is_none() { first = Some(lbl); }
    }
    first
}

fn check_test_header_clause(doc: &Doc, task: &PlanTask<'_>, out: &mut Vec<String>) {
    static RE_TEST_CLAUSE: OnceLock<Regex> = OnceLock::new();
    let Some(cap) = re_slot(&RE_TEST_CLAUSE, r"\bTest:\s*(.+)$").captures(task.head) else { return; };
    if let Some(hit) = match_anti2(&cap[1]) {
        report(out, doc, task.idx, "R15", &format!("ANTI-2 blind assertion/check ({}) in Test clause", hit));
    } else if slug_at_least_v242(&doc.path) {
        if let Some(dummy) = dummy_test_clause(&cap[1]) {
            report(out, doc, task.idx, "R15", &format!("trivial dummy Test command ({}) — replace with a real test runner or assertion", dummy));
        }
    }
}

fn check_anti2_task(doc: &Doc, task: &PlanTask<'_>, out: &mut Vec<String>) {
    static RE_LIST: OnceLock<Regex> = OnceLock::new();
    check_test_header_clause(doc, task, out);
    let list_re = re_slot(&RE_LIST, r"^\s*[-*]\s*");
    let oracle_pfx = ["tiêu chí:", "assert:", "test oracle:", "kiểm:", "ca hiểm:", "ca góc hiểm"];
    let (mut in_oracle, mut oracle_indent) = (false, 0usize);
    for &(idx, line) in &task.body {
        if line.trim().is_empty() { continue; }
        let indent = line_indent(line);
        let clean = list_re.replace(line, "").replace("**", "").trim().to_lowercase();
        let yield_line = if oracle_pfx.iter().any(|p| clean.starts_with(p)) {
            in_oracle = true;
            oracle_indent = indent;
            !(clean.starts_with("ca hiểm:") && (clean.contains("anti-2") || clean.contains("anti2")))
        } else if in_oracle && indent > oracle_indent {
            true
        } else {
            in_oracle = false;
            false
        };
        if yield_line {
            if let Some(hit) = match_anti2(line) {
                report(out, doc, idx, "R15", &format!("ANTI-2 blind assertion/check ({}) in test oracle", hit));
            }
        }
    }
}

fn check_r15_compact(doc: &Doc, task: &PlanTask<'_>, body_norm: &str, out: &mut Vec<String>) {
    static RE_LOGIC: OnceLock<Regex> = OnceLock::new();
    let mut miss = Vec::new();
    if !has_cham_marker(body_norm) && !body_norm.contains("sinh ra:") { miss.push("Chạm/Sinh ra"); }
    if !["vị trí neo:", "vi tri neo:", "neo & công cụ:", "quy luật:", "quy luat:"].iter().any(|k| body_norm.contains(k)) { miss.push("Vị trí neo/Quy luật"); }
    if !["trước → sau:", "trước -> sau:", "truoc -> sau:"].iter().any(|k| body_norm.contains(k)) { miss.push("Trước → Sau"); }
    if !re_slot(&RE_LOGIC, r"(?im)^\s*[-*]\s*(?:\*\*)?logic\b").is_match(body_norm) { miss.push("Logic"); }
    if !["tiêu chí:", "tiêu chí chấp nhận", "ca góc hiểm", "test oracle", "assert:"].iter().any(|k| body_norm.contains(k)) { miss.push("Tiêu chí"); }
    if !miss.is_empty() {
        report(out, doc, task.idx, "R15", &format!("R15-Compact task missing field(s): {}", miss.join(", ")));
    }
}

fn check_r15_full(doc: &Doc, task: &PlanTask<'_>, body_norm: &str, out: &mut Vec<String>) {
    static RE_LOGIC: OnceLock<Regex> = OnceLock::new();
    static RE_REQ: OnceLock<Regex> = OnceLock::new();
    static RE_EARS: OnceLock<Regex> = OnceLock::new();
    let mut miss = Vec::new();
    if !re_slot(&RE_REQ, r"(?i)(?:^|\s|[-*])(?:\*\*)?req(?:\*\*)?\s*:").is_match(body_norm) { miss.push("Req"); }
    if !["ngoài phạm vi:", "ngoai pham vi:", "giữ nguyên"].iter().any(|k| body_norm.contains(k)) { miss.push("Ngoài phạm vi/GIỮ NGUYÊN"); }
    if !has_cham_marker(body_norm) { miss.push("Chạm"); }
    if !["neo & công cụ:", "vị trí neo:", "vi tri neo:"].iter().any(|k| body_norm.contains(k)) { miss.push("Neo & Công cụ/Vị trí neo"); }
    if !["trước → sau:", "trước -> sau:", "truoc -> sau:"].iter().any(|k| body_norm.contains(k)) { miss.push("Trước → Sau"); }
    if !body_norm.contains("tiêu chí chấp nhận") && !re_slot(&RE_EARS, r"\bears\b").is_match(body_norm) { miss.push("Tiêu chí chấp nhận/EARS"); }
    if !re_slot(&RE_LOGIC, r"(?im)^\s*[-*]\s*(?:\*\*)?logic\b").is_match(body_norm) { miss.push("Logic"); }
    if !["ca góc hiểm", "tiêu chí:", "test oracle", "assert:"].iter().any(|k| body_norm.contains(k)) { miss.push("Ca góc hiểm/Assert/Tiêu chí"); }
    if !miss.is_empty() {
        report(out, doc, task.idx, "R15", &format!("R15-Full task missing Per-Task Mini-Spec field(s): {}", miss.join(", ")));
    }
    let line_count = task.end - task.idx + 1;
    if line_count > 35 {
        report(out, doc, task.idx, "R15", &format!("R15-Full task block has {} lines (> 35)", line_count));
    }
}

fn check_r15_fields(doc: &Doc, task: &PlanTask<'_>, has_code: bool, has_config: bool, is_compact: bool, body_norm: &str, out: &mut Vec<String>) {
    if has_code && (is_compact || task.id.to_ascii_uppercase().starts_with("QC")) {
        check_r15_compact(doc, task, body_norm, out);
    } else if has_code {
        check_r15_full(doc, task, body_norm, out);
    } else if has_config {
        let mut miss = Vec::new();
        if !["schema", "key", "khóa", "trường", "trước → sau", "trước -> sau", "logic", "đặc tả"].iter().any(|k| body_norm.contains(k)) {
            miss.push("schema/key");
        }
        if !["tiêu chí", "assert", "kiểm", "test oracle", "ca góc hiểm", "ears"].iter().any(|k| body_norm.contains(k)) {
            miss.push("verification");
        }
        if !miss.is_empty() {
            report(out, doc, task.idx, "R15", &format!("config task missing required detail(s): {}", miss.join(", ")));
        }
    }
}

fn check_task_v2(doc: &Doc, task: &PlanTask<'_>, is_quick: bool, out: &mut Vec<String>) -> bool {
    static RE_SWEEP: OnceLock<Regex> = OnceLock::new();
    static RE_SYNC: OnceLock<Regex> = OnceLock::new();
    static RE_CONTRACT: OnceLock<Regex> = OnceLock::new();
    if let Some(ph) = find_banned_placeholder(task.head) {
        report(out, doc, task.idx, "R15", &format!("banned placeholder \"{}\" — replace with concrete spec", ph));
    }
    for &(idx, line) in &task.body {
        if let Some(ph) = find_banned_placeholder(line) {
            report(out, doc, idx, "R15", &format!("banned placeholder \"{}\" — replace with concrete spec", ph));
        }
    }
    check_anti2_task(doc, task, out);
    let paths = cham_paths(&task.body);
    let has_code = paths.iter().any(|p| is_product_source_path(p));
    let has_config = paths.iter().any(|p| !is_diagnostic_artifact_path(p) && EXT_CONFIG.iter().any(|ext| p.to_lowercase().ends_with(ext)));
    let body_norm = task.body.iter().map(|(_, l)| l.replace("**", "").to_lowercase()).collect::<Vec<_>>().join("\n");
    let full_norm = format!("{}\n{}", task.head.replace("**", "").to_lowercase(), body_norm);
    let is_sweep = re_slot(&RE_SWEEP, r"(?i)(?:uniform\s+mechanical\s+sweep|[\(\[]\s*sweep\s*[\)\]]|(?:loại|type|nhãn|nhan_loai)\s*:\s*[^.\n]*\bsweep\b)").is_match(&full_norm);
    let is_sync = re_slot(&RE_SYNC, r"(?i)(?:dong-bo-chu-ky|đồng\s+bộ\s+chữ\s+ký)").is_match(&full_norm);
    if is_sweep && paths.len() > 6 { report(out, doc, task.idx, "R15", &format!("Uniform Mechanical Sweep touches {} files (> 6)", paths.len())); }
    if is_sync && paths.len() > 5 { report(out, doc, task.idx, "R15", &format!("dong-bo-chu-ky touches {} files (> 5)", paths.len())); }
    check_r15_fields(doc, task, has_code, has_config, is_sweep || is_sync || is_quick, &body_norm, out);
    (has_code || has_config) && re_slot(&RE_CONTRACT, r"(?i)\b(?:giao tiếp|consumes|produces)\s*:").is_match(&body_norm)
}

fn check_model_effort_r15(doc: &Doc, is_quick: bool, out: &mut Vec<String>) {
    static RE_DT4: OnceLock<Regex> = OnceLock::new();
    static RE_DT1: OnceLock<Regex> = OnceLock::new();
    let name = file_name_str(Path::new(&doc.path));
    let req_model = if re_slot(&RE_DT4, r"^\d{4}-\d{2}-\d{2}-\d{4}\b").is_match(&name) {
        name.len() >= 15 && &name[..15] >= "2026-11-20-1230"
    } else if re_slot(&RE_DT1, r"^\d{4}-\d{2}-\d{2}\b").is_match(&name) {
        name.len() >= 10 && &name[..10] >= "2026-11-21"
    } else {
        false
    };
    if is_quick || !req_model { return; }
    let hd_re = re_heading();
    let (mut h_idx, mut sec_lines) = (None, Vec::new());
    for (i, line) in doc.lines.iter().enumerate() {
        if doc.in_fence[i] { continue; }
        if let Some(cap) = hd_re.captures(line) {
            if h_idx.is_some() { break; }
            let title = cap[2].trim().to_lowercase();
            if title.contains("phân bổ model") || title.contains("model & effort") { h_idx = Some(i); }
        } else if h_idx.is_some() {
            sec_lines.push(line.to_lowercase());
        }
    }
    let Some(idx) = h_idx else { report(out, doc, 0, "R15", "plan missing required '## Phân bổ Model & Effort' section"); return; };
    let body = sec_lines.join("\n");
    let missing: Vec<&str> = ["implement", "qc", "report"].into_iter().filter(|p| !body.contains(p)).collect();
    if !missing.is_empty() {
        report(out, doc, idx, "R15", &format!("'## Phân bổ Model & Effort' missing phase allocation(s): {}", missing.join(", ")));
    }
}

fn extract_owner_task_ids(cell: &str) -> Vec<String> {
    static RE_TID: OnceLock<Regex> = OnceLock::new();
    let mut ids = Vec::new();
    for m in re_slot(&RE_TID, r"(?:T|QC)\d+(?:\.\d+[A-Za-z]?|[A-Za-z])?").find_iter(cell) {
        let (st, en) = (m.start(), m.end());
        if prev_char(cell, st).is_some_and(|c| c.is_alphanumeric() || c == '_')
            || next_char(cell, en).is_some_and(|c| c.is_alphanumeric() || matches!(c, '_' | '/'))
            || (cell[en..].starts_with('.') && cell[en + 1..].chars().next().is_some_and(|c| c.is_alphabetic()))
        {
            continue;
        }
        ids.push(m.as_str().to_string());
    }
    ids
}

fn ownership_map_slice(doc: &Doc) -> Option<(usize, Vec<(usize, &str)>)> {
    let hd_re = re_heading();
    let mut found = doc.lines.iter().enumerate().find_map(|(i, line)| {
        if doc.in_fence[i] { return None; }
        let cap = hd_re.captures(line.trim())?;
        let low = line.to_lowercase();
        (low.contains("sở hữu hợp đồng") || low.contains("ownership map")).then(|| (i, Some(cap[1].len())))
    });
    if found.is_none() {
        found = doc.lines.iter().enumerate().find_map(|(i, line)| {
            if doc.in_fence[i] { return None; }
            let s = line.trim();
            let low = s.to_lowercase();
            ((s.starts_with('|') || s.starts_with("**")) && (low.contains("sở hữu hợp đồng") || low.contains("ownership map"))).then_some((i, None))
        });
    }
    let (start_idx, h_level) = found?;
    let end_idx = ((start_idx + 1)..doc.lines.len())
        .find(|&i| !doc.in_fence[i] && hd_re.captures(doc.lines[i].trim()).is_some_and(|c| h_level.is_none_or(|hl| c[1].len() <= hl)))
        .unwrap_or(doc.lines.len());
    let rows = (start_idx..end_idx).filter(|&i| !doc.in_fence[i] && doc.lines[i].trim().starts_with('|')).map(|i| (i, doc.lines[i].as_str())).collect();
    Some((start_idx, rows))
}

fn clean_own_cell(raw: &str) -> String {
    raw.trim_matches(|c: char| matches!(c, '`' | '*' | ' ' | '-' | '\u{2014}' | '\u{2013}')).trim().to_string()
}

fn check_ownership_map_v242(doc: &Doc, tasks: &[PlanTask<'_>], out: &mut Vec<String>) {
    static RE_SEP: OnceLock<Regex> = OnceLock::new();
    let Some((anchor_idx, raw_rows)) = ownership_map_slice(doc) else { return; };
    let sep_idx = raw_rows.iter().position(|(_, l)| re_slot(&RE_SEP, r"^\s*\|?\s*:?-{3,}").is_match(l));
    let mut data_rows: Vec<(usize, Vec<String>)> = raw_rows[sep_idx.map_or(0, |p| p + 1)..].iter().map(|&(idx, l)| (idx, r14_split_row(l))).collect();
    if sep_idx.is_none() && data_rows.first().is_some_and(|r| ["hợp đồng", "contract", "sở hữu", "owner"].iter().any(|k| r.1.join(" ").to_lowercase().contains(k))) {
        data_rows.remove(0);
    }
    if data_rows.is_empty() { report(out, doc, anchor_idx, "R15", "Ownership Map section has no table data rows"); return; }
    let actual_ids: HashSet<&str> = tasks.iter().map(|t| t.id.as_str()).collect();
    let is_empty_val = |v: &str| matches!(v.to_lowercase().as_str(), "" | "tbd" | "todo" | "n/a" | "...");
    for (row_idx, cells) in data_rows {
        let c0 = cells.first().map(|s| clean_own_cell(s)).unwrap_or_default();
        let c1 = cells.get(1).map(|s| clean_own_cell(s)).unwrap_or_default();
        if is_empty_val(&c0) || is_empty_val(&c1) { report(out, doc, row_idx, "R15", "Ownership Map row has empty contract or owner cell"); continue; }
        let owner_ids = extract_owner_task_ids(&cells[1]);
        if owner_ids.is_empty() { report(out, doc, row_idx, "R15", "Ownership Map row is missing an owner task ID"); continue; }
        for tid in owner_ids {
            if !actual_ids.contains(tid.as_str()) {
                report(out, doc, row_idx, "R15", &format!("Ownership Map references unknown owner task `{}` not in plan", tid));
            }
        }
    }
}

fn check_dod_and_sections_r15(doc: &Doc, is_quick: bool, tasks: &[PlanTask<'_>], contract_tasks: usize, out: &mut Vec<String>) {
    static RE_BUL: OnceLock<Regex> = OnceLock::new();
    let (bul_re, hd_re) = (re_slot(&RE_BUL, r"^\s*[-*]\s+"), re_heading());
    let (mut in_dod, mut has_own) = (false, false);
    for (i, line) in doc.lines.iter().enumerate() {
        if doc.in_fence[i] { continue; }
        if let Some(cap) = hd_re.captures(line) {
            in_dod = cap[2].trim().to_lowercase().contains("definition of done");
        } else if in_dod && bul_re.is_match(line) {
            if let Some(ph) = find_banned_placeholder(line) { report(out, doc, i, "R15", &format!("banned placeholder \"{}\" in Definition of Done", ph)); }
            if let Some(hit) = match_anti2(line) { report(out, doc, i, "R15", &format!("ANTI-2 blind assertion/check ({}) in Definition of Done", hit)); }
        }
        let s = line.trim();
        if (hd_re.is_match(s) || s.starts_with('|') || s.starts_with("**")) && (s.to_lowercase().contains("sở hữu hợp đồng") || s.to_lowercase().contains("ownership map")) {
            has_own = true;
        }
    }
    if contract_tasks >= 2 {
        if !has_own { report(out, doc, 0, "R15", "plan has >= 2 contract code tasks without an Ownership Map section"); }
        else if slug_at_least_v242(&doc.path) { check_ownership_map_v242(doc, tasks, out); }
    }
    check_model_effort_r15(doc, is_quick, out);
}

fn r15_loi(doc: &Doc, check_dir: bool) -> Vec<String> {
    if check_dir && parent_dir_name(&lexical_abs_path(Path::new(&doc.path))) != "plan" {
        return Vec::new();
    }
    let mut out = Vec::new();
    if !plan_sau_moc(&doc.path) {
        legacy_r15(doc, &mut out);
        return out;
    }
    let is_quick = doc.lines.iter().take(15).enumerate().any(|(i, l)| !doc.in_fence[i] && l.trim_start().starts_with("# QUICK"))
        || lane_of_spec(doc).as_deref() == Some("quick");
    let tasks = extract_plan_tasks(doc);
    let contract_tasks = tasks.iter().filter(|t| check_task_v2(doc, t, is_quick, &mut out)).count();
    check_dod_and_sections_r15(doc, is_quick, &tasks, contract_tasks, &mut out);
    out
}

/// Run R15 pre-approval validation on a plan file from `R15_MOC` onward.
#[allow(dead_code)]
pub(crate) fn r15_check_plan_file(path: &Path) -> Result<(), Vec<String>> {
    let path_str = path.to_string_lossy();
    if !plan_sau_moc(&path_str) {
        return Ok(());
    }
    let doc = Doc::load(&path_str).map_err(|e| vec![e])?;
    let errs = r15_loi(&doc, false);
    if errs.is_empty() { Ok(()) } else { Err(errs) }
}

pub(super) fn rule_r15(doc: &Doc, out: &mut Vec<String>) {
    out.extend(r15_loi(doc, true));
}

fn mask_inline_code_keep_len(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    let mut last = 0usize;
    for m in re_inline_code().find_iter(text) {
        out.push_str(&text[last..m.start()]);
        out.extend(std::iter::repeat_n(' ', m.end() - m.start()));
        last = m.end();
    }
    out.push_str(&text[last..]);
    out
}

fn extract_contract_fields(text: &str, fields: &mut HashSet<&'static str>) {
    static RE_CF: OnceLock<Regex> = OnceLock::new();
    let masked = mask_inline_code_keep_len(text);
    let hits: Vec<(usize, usize, &'static str)> = re_slot(&RE_CF, r"(?:^|[|])\s*(?:[-*]\s*)?(Để|Ra|Kiểm|Không dùng cho)\s*:")
        .captures_iter(&masked)
        .filter_map(|cap| Some((cap.get(0)?.start(), cap.get(0)?.end(), *CONTRACT_FIELDS.iter().find(|&&k| k == &cap[1])?)))
        .collect();
    for (pos, &(_, val_start, key)) in hits.iter().enumerate() {
        let mut val_end = hits.get(pos + 1).map_or(text.len(), |&(ns, _, _)| ns);
        if let Some(rel_pipe) = masked[val_start..].find('|') {
            val_end = val_end.min(val_start + rel_pipe);
        }
        if val_start <= val_end && !text[val_start..val_end].trim().is_empty() {
            fields.insert(key);
        }
    }
}

fn parse_dung_header(rest: &str) -> (String, &str) {
    static RE_SPLIT: OnceLock<Regex> = OnceLock::new();
    let (head_raw, tail) = if let Some(cap) = re_slot(&RE_SPLIT, r"(?:\s*[—–]\s*|\s+)(Để|Ra|Kiểm|Không dùng cho)\s*:").captures(rest) {
        (rest[..cap.get(0).unwrap().start()].trim(), rest[cap.get(1).unwrap().start()..].trim())
    } else {
        (rest.trim(), "")
    };
    let head = head_raw.strip_suffix("(mcp)").map_or(head_raw, str::trim);
    (head.trim_matches(|c| c == '`' || c == '*').to_string(), tail)
}

pub(super) fn plan_contracts(lines: &[String]) -> HashMap<String, (usize, HashSet<&'static str>)> {
    let mut blocks = HashMap::new();
    for (i, line) in lines.iter().enumerate() {
        let Some(rest) = line.trim().strip_prefix("- Dùng:") else { continue };
        let (clean_name, inline_tail) = parse_dung_header(rest.trim());
        let mut fields = HashSet::new();
        if !inline_tail.is_empty() {
            extract_contract_fields(inline_tail, &mut fields);
        }
        for body_line in &lines[i + 1..(i + 1 + CONTRACT_SCAN).min(lines.len())] {
            let body = body_line.trim();
            if body.starts_with("- Dùng:") || re_heading().is_match(body) || re_r15_task().is_match(body) {
                break;
            }
            extract_contract_fields(body, &mut fields);
        }
        if !clean_name.is_empty() {
            blocks.entry(clean_name).or_insert((i, fields));
        }
    }
    blocks
}

fn check_pair_contracts(spec: &Doc, plan_doc: &Doc, plan_path: &str, rows: &[(usize, Vec<String>)]) -> Vec<String> {
    let blocks = plan_contracts(&plan_doc.lines);
    let mut problems = Vec::new();
    if !plan_doc.lines.iter().any(|l| l.trim().to_lowercase().starts_with("## cụm song song")) {
        problems.push(format!("{}:1: [R8] plan missing the section `## Cụm song song` — mandatory in every plan; \"một cụm vì <lý do>\" is still valid", plan_path));
    }
    for (_, cells) in rows {
        if !matches!(cells[2].replace('*', "").trim(), "DÙNG" | "USE") { continue; }
        let skill = cells[0].replace('*', "").trim().trim_matches('`').to_string();
        let Some((line_no, fields)) = blocks.get(&skill) else {
            problems.push(format!("{}:1: [R8] skill {} has no contract block in the plan", plan_path, skill));
            continue;
        };
        for &field in CONTRACT_FIELDS {
            if !fields.contains(field) {
                problems.push(format!("{}:{}: [R8] skill {} missing the field {}", plan_path, line_no + 1, skill, field));
            }
        }
    }
    problems.extend(r15_loi(plan_doc, false));
    problems.extend(check_spec_1c_traceability(&spec.lines, plan_doc, plan_path));
    problems
}

/// Lint a spec/plan pair for §3b capability contracts and R15 compliance in-crate.
#[allow(dead_code)]
pub(crate) fn lint_pair_paths(spec_path: &Path, plan_path: &Path) -> Result<(), Vec<String>> {
    let (spec_str, plan_str) = (spec_path.to_string_lossy(), plan_path.to_string_lossy());
    let spec = Doc::load(&spec_str).map_err(|e| vec![format!("--pair: cannot read the file ({})", e)])?;
    let plan_doc = Doc::load(&plan_str).map_err(|e| vec![format!("--pair: cannot read the file ({})", e)])?;
    let rows = spec3b_rows(&spec).filter(|r| !r.is_empty());
    if rows.is_none() && spec_1c_included_hints(&spec.lines).is_empty() {
        return Err(vec![format!("{}:1: [R8] the spec has no §3b table to pair against", spec_str)]);
    }
    let problems = check_pair_contracts(&spec, &plan_doc, &plan_str, rows.as_deref().unwrap_or(&[]));
    if problems.is_empty() { Ok(()) } else { Err(problems) }
}

pub(super) fn run_pair(spec_path: &str, plan_path: &str) -> i32 {
    log_msg(&format!("pairing {} ↔ {}", file_name_str(Path::new(spec_path)), file_name_str(Path::new(plan_path))));
    let Ok(spec) = Doc::load(spec_path).map_err(|e| eprintln!("--pair: cannot read the file ({})", e)) else { return 1; };
    let Ok(plan_doc) = Doc::load(plan_path).map_err(|e| eprintln!("--pair: cannot read the file ({})", e)) else { return 1; };
    let rows = spec3b_rows(&spec).filter(|r| !r.is_empty());
    if rows.is_none() && spec_1c_included_hints(&spec.lines).is_empty() {
        println!("{}:1: [R8] the spec has no §3b table to pair against", spec_path);
        return 1;
    }
    let problems = check_pair_contracts(&spec, &plan_doc, plan_path, rows.as_deref().unwrap_or(&[]));
    for p in &problems {
        println!("{}", p);
    }
    if problems.is_empty() { 0 } else { 1 }
}
