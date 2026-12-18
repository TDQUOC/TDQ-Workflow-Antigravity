//! Vietnamese/Unicode word splitting, sentence boundaries, R16, and R18 Zone-1 quality gates.

use super::{
    doc_domain, fence_step, find_with_bounds, is_investigate_doc, is_word_char, lexical_abs_path,
    log_msg, next_char, prev_char, re_allow, re_heading, re_html_comment, re_inline_code, re_slot,
    report, slug_at_least_sdd2, file_name_str, Doc, NON_CODE_STAT_DOMAINS, R16_MOC, R18_MOC,
    R18_STAT_CALL_NAMES, R18_VAGUE_PHRASES,
};
use crate::cli::doc_lint_cmd::plan_rules::re_r15_task;
use regex::Regex;
use std::collections::HashSet;
use std::path::Path;
use std::sync::OnceLock;

fn is_vi_word_strip_char(ch: char) -> bool {
    matches!(
        ch,
        '.' | ',' | ';' | ':' | '!' | '?' | '(' | ')' | '[' | ']' | '{' | '}' | '"' | '\'' | '`'
            | '~' | '*' | '/' | '\\' | '|' | '<' | '>' | '«' | '»' | '“' | '”' | '‘' | '’'
            | '…' | '=' | '+' | '^' | '\u{2014}' | '\u{2013}' | '\u{00b7}' | '-'
    )
}

/// Split Unicode/Vietnamese prose into lexical tokens, dropping standalone symbols and arrows.
pub(super) fn vi_split_words(text: &str) -> Vec<String> {
    let mut words = Vec::new();
    for seg in text.split(|c: char| c.is_whitespace() || matches!(c, '\u{2014}' | '\u{2013}' | '\u{00b7}')) {
        let tok = seg.trim_matches(is_vi_word_strip_char);
        if !tok.is_empty() && tok.chars().any(char::is_alphanumeric) {
            words.push(tok.to_string());
        }
    }
    words
}

pub(super) fn vi_word_count(text: &str) -> usize {
    vi_split_words(text).len()
}

/// Split sentences without breaking on common Vietnamese/English abbreviations (`vd.`, `e.g.`).
pub(super) fn vi_split_sentences(text: &str, split_semi_dot: bool) -> Vec<&str> {
    static RE_ABBREV: OnceLock<Regex> = OnceLock::new();
    let abbrev_re = re_slot(
        &RE_ABBREV,
        r"(?i)(?:^|[\s(])(?:vd|v\.d|tp|tr|e\.g|i\.e|vs|dr|mr|mrs|ms|no|st|fig|eq|ref)\.$",
    );
    let mut out = Vec::new();
    let mut start = 0usize;
    let chars: Vec<(usize, char)> = text.char_indices().collect();
    let mut i = 0usize;
    while i < chars.len() {
        let (idx, ch) = chars[i];
        if split_semi_dot && (ch == '\u{00b7}' || ch == ';') {
            out.push(&text[start..idx]);
            i += 1;
            while i < chars.len() && chars[i].1.is_whitespace() {
                i += 1;
            }
            start = chars.get(i).map_or(text.len(), |(p, _)| *p);
            continue;
        }
        if matches!(ch, '.' | '!' | '?' | '…') && chars.get(i + 1).is_some_and(|(_, n)| n.is_whitespace()) {
            let seg = &text[start..idx + ch.len_utf8()];
            if ch == '.' && abbrev_re.is_match(seg) {
                i += 1;
                continue;
            }
            out.push(seg);
            i += 1;
            while i < chars.len() && chars[i].1.is_whitespace() {
                i += 1;
            }
            start = chars.get(i).map_or(text.len(), |(p, _)| *p);
            continue;
        }
        i += 1;
    }
    if start <= text.len() {
        out.push(&text[start..]);
    }
    out
}

fn r16_in_scope(path: &str) -> bool {
    static RE_SCOPE: OnceLock<Regex> = OnceLock::new();
    static RE_SLUG: OnceLock<Regex> = OnceLock::new();
    let norm = path.replace('\\', "/");
    let ten = norm.rsplit('/').next().unwrap_or(&norm);
    let slug_re = re_slot(&RE_SLUG, r"^\d{4}-\d{2}-\d{2}-\d{4}");
    if !ten.ends_with(".md") || !slug_re.is_match(ten) || (ten.len() >= 15 && &ten[..15] < R16_MOC) {
        return false;
    }
    if !norm.contains('/') {
        return true;
    }
    let parent = norm.rsplit_once('/').map(|(d, _)| d).unwrap_or("");
    if norm.contains("docs/tdq/") {
        return re_slot(&RE_SCOPE, r"(?:^|/)docs/tdq/(?:spec|plan|reports)/[^/]+$").is_match(&norm);
    }
    let folder = parent.rsplit('/').next().unwrap_or(parent);
    matches!(folder, "spec" | "plan" | "reports")
}

pub(super) fn r16_line_allowed(lines: &[String], idx: usize) -> bool {
    let allow_re = re_allow();
    let target = if idx == 0 { lines.first() } else { lines.get(idx - 1) };
    target.is_some_and(|l| {
        allow_re
            .captures(l)
            .is_some_and(|c| c.get(1).is_some_and(|m| m.as_str() == "R16"))
    })
}

pub(super) fn r16_has_line_ref(text: &str, is_sdd2: bool) -> bool {
    static RE_EXT: OnceLock<Regex> = OnceLock::new();
    static RE_URL: OnceLock<Regex> = OnceLock::new();
    static RE_SLASH: OnceLock<Regex> = OnceLock::new();
    static RE_BARE: OnceLock<Regex> = OnceLock::new();
    let ext_re = re_slot(
        &RE_EXT,
        r"(?i)[\w./-]+\.(?:rs|py|ts|tsx|js|jsx|go|java|kt|sql|md|json|ya?ml|toml|sh|html|css|c|cpp|h|hpp|cs|swift|lua):\d+\b",
    );
    if ext_re.is_match(text) {
        return true;
    }
    if is_sdd2 {
        let no_urls = re_slot(&RE_URL, r"(?i)(?:https?|file)://\S+").replace_all(text, " ");
        let slash_re = re_slot(&RE_SLASH, r"[\w.-]+/[\w./-]+:\d+\b");
        return find_with_bounds(slash_re, &no_urls, |s, st, _| {
            !prev_char(s, st).is_some_and(|c| c == ':' || c == '/' || is_word_char(c))
        })
        .is_some();
    }
    let bare_re = re_slot(&RE_BARE, r":\d+\b");
    find_with_bounds(bare_re, text, |s, st, _| {
        prev_char(s, st).is_none_or(|c| c.is_whitespace() || matches!(c, '(' | '[' | '`' | '\'' | '"'))
    })
    .is_some()
}

fn r16_check_callout(lines: &[String], start_idx: usize, body: &str, loi: &mut Vec<(usize, String)>, is_sdd2: bool) {
    static RE_PATH: OnceLock<Regex> = OnceLock::new();
    if r16_line_allowed(lines, start_idx) {
        return;
    }
    let line_no = start_idx + 1;
    let clean_body = re_html_comment().replace_all(body, " ").trim().to_string();
    let plain_body = clean_body.replace('`', "");
    let word_count = vi_word_count(&plain_body);
    if word_count == 0 {
        loi.push((line_no, "summary callout `> **Tóm tắt dễ hiểu:**` is empty".to_string()));
        return;
    }
    if word_count > 120 {
        loi.push((line_no, format!("summary callout has {} words (> 120) — keep Layer 1 concise", word_count)));
    }
    for sentence in vi_split_sentences(&plain_body, true) {
        let s_count = vi_word_count(sentence);
        if s_count > 35 {
            loi.push((line_no, format!("summary callout sentence has {} words (> 35) — split it", s_count)));
        }
    }
    let max_bt: usize = if is_sdd2 { 3 } else { 6 };
    let bt_pairs = count_non_exempt_backticks(&clean_body);
    if bt_pairs * 100 > max_bt * word_count {
        let rate = (bt_pairs as f64) * 100.0 / (word_count as f64);
        loi.push((line_no, format!("summary callout backtick density {}/{}w ({:.1}/100w > {}/100w)", bt_pairs, word_count, rate, max_bt)));
    }
    let path_re = re_slot(&RE_PATH, r"[A-Za-z0-9_.-]+(?:[/\\][A-Za-z0-9_.-]+)+\.[A-Za-z][A-Za-z0-9]{0,7}");
    if find_with_bounds(path_re, &clean_body, |s, st, en| {
        !prev_char(s, st).is_some_and(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | ':' | '/' | '.' | '-'))
            && !next_char(s, en).is_some_and(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | '/' | '.' | '-'))
    }).is_some() {
        loi.push((line_no, "summary callout contains raw file path — move paths to Layer 2".to_string()));
    }
    if r16_has_line_ref(&clean_body, is_sdd2) {
        loi.push((line_no, "summary callout contains raw `:line` reference — move references to Layer 2".to_string()));
    }
}

fn r16_opening_lines(lines: &[String]) -> Vec<(usize, &str, bool)> {
    static RE_L2: OnceLock<Regex> = OnceLock::new();
    let l2_re = re_slot(&RE_L2, r"(?i)^##\s+(?:1(?:\.|\s|$)|mục\s+lục\b|table\s+of\s+contents\b|p1\b|phân\s+bổ\b|thời\s+gian\b)");
    let mut opening = Vec::new();
    let mut active_fence = None;
    for (idx, line) in lines.iter().enumerate() {
        let in_blk;
        (active_fence, in_blk) = fence_step(line, active_fence);
        if in_blk {
            opening.push((idx, line.as_str(), true));
        } else if l2_re.is_match(line) {
            break;
        } else {
            opening.push((idx, line.as_str(), false));
        }
    }
    opening
}

fn r16_extract_callout(opening: &[(usize, &str, bool)]) -> Option<(usize, String)> {
    static RE_CALL: OnceLock<Regex> = OnceLock::new();
    static RE_BOLD: OnceLock<Regex> = OnceLock::new();
    let call_re = re_slot(&RE_CALL, r"(?i)^\s*>\s*\*\*(?:Tóm tắt dễ hiểu|Plain summary):\*\*\s*(.*)$");
    let bold_re = re_slot(&RE_BOLD, r"^\*\*[^*]+:\*\*");
    for (pos, &(idx, line, is_f)) in opening.iter().enumerate() {
        if is_f { continue; }
        if let Some(cap) = call_re.captures(line) {
            let mut parts = vec![cap[1].trim().to_string()];
            for &(_, nxt, nxt_f) in opening.iter().skip(pos + 1) {
                if nxt_f || !nxt.trim_start().starts_with('>') { break; }
                let inner = nxt.trim_start()[1..].trim();
                if bold_re.is_match(inner) { break; }
                if !inner.is_empty() { parts.push(inner.to_string()); }
            }
            parts.retain(|p| !p.is_empty());
            return Some((idx, parts.join(" ")));
        }
    }
    None
}

pub(super) fn r16_loi(lines: &[String], file_path: &str) -> Vec<(usize, String)> {
    static RE_META_DOT: OnceLock<Regex> = OnceLock::new();
    if !r16_in_scope(file_path) {
        return Vec::new();
    }
    let opening = r16_opening_lines(lines);
    let mut loi = Vec::new();
    match r16_extract_callout(&opening) {
        None => {
            if !r16_line_allowed(lines, 0) {
                loi.push((1, "missing Layer-1 summary callout `> **Tóm tắt dễ hiểu:**`".to_string()));
            }
        }
        Some((st, body)) => r16_check_callout(lines, st, &body, &mut loi, slug_at_least_sdd2(file_path)),
    }
    let meta_dot_re = re_slot(
        &RE_META_DOT,
        r"(?i)^(?:\*\*)?(?:domain|persona|secondary\s+lenses|work\s+kind|lane|ngày|date|soul)(?:\*\*)?\s*:",
    );
    for &(idx, line, is_f) in &opening {
        if is_f { continue; }
        let s = line.trim();
        if s.is_empty() || s.starts_with('|') || s.starts_with('>') || s.starts_with("<!--") { continue; }
        let max_dots = if meta_dot_re.is_match(s) { 5 } else { 2 };
        let dots = line.matches('·').count();
        if dots > max_dots && !r16_line_allowed(lines, idx) {
            loi.push((idx + 1, format!("Layer-1 opening line packs {} middle-dots (`·`) — keep <= {}", dots, max_dots)));
        }
    }
    loi
}

pub(super) fn rule_r16(doc: &Doc, out: &mut Vec<String>) {
    static RE_SCOPE: OnceLock<Regex> = OnceLock::new();
    let abs_norm = lexical_abs_path(Path::new(&doc.path)).to_string_lossy().replace('\\', "/");
    if !re_slot(&RE_SCOPE, r"(?:^|/)docs/tdq/(?:spec|plan|reports)/[^/]+$").is_match(&abs_norm) {
        return;
    }
    let loi = r16_loi(&doc.lines, &doc.path);
    log_msg(&format!("R16 {} → {} finding(s)", file_name_str(Path::new(&doc.path)), loi.len()));
    for (so_dong, msg) in loi {
        report(out, doc, so_dong - 1, "R16", &msg);
    }
}

fn r18_has_allow(line: &str) -> bool {
    static RE_R18_ALLOW: OnceLock<Regex> = OnceLock::new();
    if re_allow().captures(line).is_some_and(|c| c.get(1).is_some_and(|m| m.as_str() == "R18")) {
        return true;
    }
    re_slot(&RE_R18_ALLOW, r"<!--\s*(?:doc-lint:\s*)?allow\s+(R\d+)[^>]*-->")
        .captures_iter(line)
        .any(|c| c.get(1).is_some_and(|m| m.as_str() == "R18"))
}

fn r18_line_allowed(lines: &[String], idx: usize) -> bool {
    if lines.is_empty() { return false; }
    if r18_has_allow(&lines[0]) { return true; }
    idx > 0 && r18_has_allow(&lines[idx - 1])
}

fn r18_doc_kind(file_path: &str, lines: &[String]) -> Option<&'static str> {
    static RE_SLUG: OnceLock<Regex> = OnceLock::new();
    static RE_SCOPE: OnceLock<Regex> = OnceLock::new();
    let norm = file_path.replace('\\', "/");
    let ten = norm.rsplit('/').next().unwrap_or(&norm);
    if !ten.ends_with(".md") || !re_slot(&RE_SLUG, r"^\d{4}-\d{2}-\d{2}-\d{4}").is_match(ten) || (ten.len() >= 15 && &ten[..15] < R18_MOC) {
        return None;
    }
    if !norm.contains('/') {
        for line in lines.iter().take(10) {
            let s = line.trim_start();
            if let Some(rest) = s.strip_prefix("# ") {
                let head = rest.trim().to_uppercase();
                if head.starts_with("SPEC") { return Some("spec"); }
                if head.starts_with("PLAN") || head.starts_with("QUICK") { return Some("plan"); }
                break;
            }
        }
        return Some("reports");
    }
    if norm.contains("docs/tdq/") {
        return re_slot(&RE_SCOPE, r"(?:^|/)docs/tdq/(spec|plan|reports)/[^/]+$")
            .captures(&norm)
            .and_then(|c| match &c[1] {
                "spec" => Some("spec"),
                "plan" => Some("plan"),
                "reports" => Some("reports"),
                _ => None,
            });
    }
    let parent = norm.rsplit_once('/').map(|(d, _)| d).unwrap_or("");
    match parent.rsplit('/').next().unwrap_or(parent) {
        "spec" => Some("spec"),
        "plan" => Some("plan"),
        "reports" => Some("reports"),
        _ => None,
    }
}

pub(super) fn r18_fenced_and_clean(lines: &[String]) -> (Vec<bool>, Vec<String>) {
    let cmt_re = re_html_comment();
    let (mut fenced_flags, mut clean_lines) = (Vec::with_capacity(lines.len()), Vec::with_capacity(lines.len()));
    let (mut active_fence, mut in_cmt) = (None, false);
    for line in lines {
        let in_blk;
        (active_fence, in_blk) = fence_step(line, active_fence);
        fenced_flags.push(in_blk);
        if in_blk {
            clean_lines.push(String::new());
            continue;
        }
        let mut text = line.as_str();
        if in_cmt {
            if let Some(end) = text.find("-->") {
                text = &text[end + 3..];
                in_cmt = false;
            } else {
                clean_lines.push(String::new());
                continue;
            }
        }
        let replaced = cmt_re.replace_all(text, " ");
        let owned = if let Some(st) = replaced.find("<!--") {
            in_cmt = true;
            replaced[..st].to_string()
        } else {
            replaced.into_owned()
        };
        clean_lines.push(owned);
    }
    (fenced_flags, clean_lines)
}

fn r18_zone1_indices(clean_lines: &[String], fenced: &[bool], kind: &str, allow_s1_zone2: bool) -> (usize, Vec<usize>) {
    static RE_L2_REP: OnceLock<Regex> = OnceLock::new();
    static RE_SPEC_H2: OnceLock<Regex> = OnceLock::new();
    static RE_SPEC_SDD2_H2: OnceLock<Regex> = OnceLock::new();
    static RE_PLAN_H2: OnceLock<Regex> = OnceLock::new();
    if kind == "reports" {
        let l2_re = re_slot(
            &RE_L2_REP,
            r"(?i)^(?:#{2,3}\s+(?:[34]\.(?:\s|$)|(?:\d+\.\s+)?(?:đã\s+test\s+gì|what\s+was\s+tested|chi\s+tiết(?:\s+kỹ\s+thuật)?|technical\s+details|thời\s+gian|timing|phương\s+pháp\s+kiểm\s+chứng|verification\s+method|kết\s+quả(?:\s+kiểm\s+chứng)?|verification\s+result|phát\s+hiện\s+chi\s+tiết|detailed\s+findings|phụ\s+lục|appendix)\b)|\*\*(?:đã\s+test\s+gì|what\s+was\s+tested|phương\s+pháp\s+kiểm\s+chứng|verification\s+method|kết\s+quả\s+kiểm\s+chứng|verification\s+result|phát\s+hiện\s+chi\s+tiết|detailed\s+findings)\b)",
        );
        let start = clean_lines.iter().enumerate().find(|(i, l)| !fenced[*i] && l.starts_with("# ")).map_or(0, |(i, _)| i + 1);
        let mut indices = Vec::new();
        let mut stop = clean_lines.len();
        for idx in start..clean_lines.len() {
            if fenced[idx] { continue; }
            if l2_re.is_match(clean_lines[idx].trim()) { stop = idx; break; }
            indices.push(idx);
        }
        return (stop, indices);
    }
    let h2_re = if kind == "spec" {
        if allow_s1_zone2 {
            re_slot(&RE_SPEC_SDD2_H2, r"(?i)^##\s+(?:2c(?:\.|\s|$)|3d(?:\.|\s|$))")
        } else {
            re_slot(&RE_SPEC_H2, r"(?i)^##\s+(?:1(?:\.|\s|$)|2c(?:\.|\s|$)|3d(?:\.|\s|$))")
        }
    } else {
        re_slot(&RE_PLAN_H2, r"(?i)^##\s+(?:thiết\s+kế\s+trước\s+vs\s+sau|trước\s+vs\s+sau|before\s+(?:vs\.?|&)\s+after)\b")
    };
    let hd_re = re_heading();
    let (mut stop, mut in_zone, mut indices) = (clean_lines.len(), false, Vec::new());
    for (idx, line) in clean_lines.iter().enumerate() {
        if fenced[idx] { continue; }
        if let Some(cap) = hd_re.captures(line) {
            if cap[1].len() == 2 {
                if stop == clean_lines.len() { stop = idx; }
                in_zone = h2_re.is_match(line);
            }
            continue;
        }
        if in_zone { indices.push(idx); }
    }
    (stop, indices)
}

fn r18_find_raw_func(text: &str, allow_stat_calls: bool) -> Option<&str> {
    static RE_FUNC: OnceLock<Regex> = OnceLock::new();
    let func_re = re_slot(&RE_FUNC, r"_?[a-z][a-z0-9]*(?:_[a-z0-9]+)+\([^)\n]*\)");
    let bt_spans: Vec<(usize, usize)> = if allow_stat_calls {
        re_inline_code().find_iter(text).map(|m| (m.start(), m.end())).collect()
    } else {
        Vec::new()
    };
    for m in func_re.find_iter(text) {
        if prev_char(text, m.start()).is_some_and(|c| c.is_ascii_alphanumeric() || c == '_') {
            continue;
        }
        if allow_stat_calls {
            let fname = m.as_str().split('(').next().unwrap_or("");
            let in_bt = bt_spans.iter().any(|&(bs, be)| bs <= m.start() && m.end() <= be);
            if R18_STAT_CALL_NAMES.contains(&fname) && !in_bt {
                continue;
            }
        }
        return Some(m.as_str());
    }
    None
}

fn r18_check_raw_tech(text: &str, line_no: usize, loi: &mut Vec<(usize, String)>, allow_stat_calls: bool) {
    static RE_PATH: OnceLock<Regex> = OnceLock::new();
    static RE_FLAG: OnceLock<Regex> = OnceLock::new();
    let path_re = re_slot(&RE_PATH, r"(?:(?:[A-Za-z0-9_.-]+[/\\])+[A-Za-z0-9_.-]*[A-Za-z0-9_-]\.[A-Za-z][A-Za-z0-9]{0,7}|[a-z_][a-z0-9_-]*(?:/[a-z0-9_.-]+)+/)");
    if let Some(m) = find_with_bounds(path_re, text, |s, st, en| {
        let pre_ok = !prev_char(s, st).is_some_and(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | ':' | '/' | '.' | '-'));
        let post_ok = !next_char(s, en).is_some_and(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | '/' | '-'))
            && !(s[en..].starts_with('.') && s[en + 1..].chars().next().is_some_and(|c| c.is_ascii_alphanumeric()));
        pre_ok && post_ok
    }) {
        loi.push((line_no, format!("Zone-1 prose contains raw file path `{}` — move paths to Zone 2", m.as_str())));
    }
    if let Some(raw_fn) = r18_find_raw_func(text, allow_stat_calls) {
        loi.push((line_no, format!("Zone-1 prose contains raw function call `{}` — describe behavior in plain prose", raw_fn)));
    }
    let flag_re = re_slot(&RE_FLAG, r"--[a-z][a-z0-9-]+");
    if let Some(m) = find_with_bounds(flag_re, text, |s, st, en| {
        !prev_char(s, st).is_some_and(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | '-'))
            && !next_char(s, en).is_some_and(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | '-'))
    }) {
        loi.push((line_no, format!("Zone-1 prose contains raw CLI flag `{}` — move CLI flags to Zone 2", m.as_str())));
    }
}

fn r18_has_concrete_metric(sentence: &str) -> bool {
    static RE_METRIC: OnceLock<Regex> = OnceLock::new();
    static RE_CHANGE: OnceLock<Regex> = OnceLock::new();
    static RE_CMP: OnceLock<Regex> = OnceLock::new();
    let metric_re = re_slot(
        &RE_METRIC,
        r"\d+(?:[.,]\d+)?\s*(?:[a-z]+\s+)?(?:MB|GB|KB|B|(?i:ms|s|sec|giây|phút|min|hours?|giờ|%|bytes?|tok(?:ens?)?|lines?|dòng|ký\s+tự|chars?|lỗi|bugs?|errors?|tests?|files?|tệp|pha|bằng\s+chứng|cổng|mục|lượt|bài|vòng|nhánh|luồng|nguồn|tầng|hạng\s+mục|tasks?|rows?|hàng|cases?|ca|lần|rps|qps|fps|mbps))",
    );
    let metric_hit = find_with_bounds(metric_re, sentence, |s, st, en| {
        !prev_char(s, st).is_some_and(|c| c.is_ascii_alphabetic() || c == '_' || c == '.')
            && !next_char(s, en).is_some_and(is_word_char)
    })
    .is_some();
    if metric_hit {
        return true;
    }
    let change_re = re_slot(
        &RE_CHANGE,
        r"(?i)\d+(?:[.,]\d+)?\s*(?:/|->|→|\bto\b|\bđến\b|\bxuống\b|\blên\b)\s*\d+",
    );
    let change_hit = find_with_bounds(change_re, sentence, |s, st, _| {
        !prev_char(s, st).is_some_and(|c| c.is_ascii_alphabetic() || c == '_' || c == '.')
    })
    .is_some();
    change_hit || re_slot(&RE_CMP, r"(?:<=|>=|≤|≥)\s*\d+").is_match(sentence)
}

fn r18_check_callout_vague(lines: &[String], start_idx: usize, raw_body: &str, loi: &mut Vec<(usize, String)>) {
    static RE_MD: OnceLock<Regex> = OnceLock::new();
    static RE_VAGUE: OnceLock<Vec<(&'static str, Regex)>> = OnceLock::new();
    if r18_line_allowed(lines, start_idx) { return; }
    let md_re = re_slot(&RE_MD, r"!?\[([^\]]*)\]\([^)]*\)");
    let plain = md_re.replace_all(raw_body, "$1").replace('`', "");
    let vague_list = RE_VAGUE.get_or_init(|| {
        R18_VAGUE_PHRASES.iter().map(|&p| (p, Regex::new(&format!("(?i){}", regex::escape(p))).expect("vague"))).collect()
    });
    let mut seen = HashSet::new();
    for sentence in vi_split_sentences(&plain, false) {
        if r18_has_concrete_metric(sentence) { continue; }
        for (phrase, rx) in vague_list {
            if !seen.contains(phrase) && find_with_bounds(rx, sentence, |s, st, en| {
                !prev_char(s, st).is_some_and(is_word_char) && !next_char(s, en).is_some_and(is_word_char)
            }).is_some() {
                seen.insert(*phrase);
                loi.push((start_idx + 1, format!("summary callout uses vague boilerplate phrase \"{}\" — state concrete changes or measured numbers", phrase)));
            }
        }
    }
}

fn r18_extract_callout(clean: &[String], fenced: &[bool], stop: usize) -> Option<(usize, String, HashSet<usize>)> {
    static RE_CALL: OnceLock<Regex> = OnceLock::new();
    static RE_BOLD: OnceLock<Regex> = OnceLock::new();
    let call_re = re_slot(&RE_CALL, r"(?i)^\s*>\s*\*\*(?:Tóm tắt dễ hiểu|Plain summary):\*\*\s*(.*)$");
    let bold_re = re_slot(&RE_BOLD, r"^\*\*[^*]+:\*\*");
    for idx in 0..stop {
        if fenced[idx] { continue; }
        if let Some(cap) = call_re.captures(&clean[idx]) {
            let mut parts = vec![cap[1].trim().to_string()];
            let mut used = HashSet::from([idx]);
            for nxt in idx + 1..stop {
                if fenced[nxt] || !clean[nxt].trim_start().starts_with('>') { break; }
                let inner = clean[nxt].trim_start()[1..].trim();
                if bold_re.is_match(inner) { break; }
                used.insert(nxt);
                if !inner.is_empty() { parts.push(inner.to_string()); }
            }
            parts.retain(|p| !p.is_empty());
            return Some((idx, parts.join(" "), used));
        }
    }
    None
}

fn r18_group_zone1_items(lines: &[String], clean: &[String], callout_used: &HashSet<usize>, indices: &[usize]) -> Vec<(usize, String)> {
    static RE_MD: OnceLock<Regex> = OnceLock::new();
    static RE_META: OnceLock<Regex> = OnceLock::new();
    static RE_RULE: OnceLock<Regex> = OnceLock::new();
    static RE_LPFX: OnceLock<Regex> = OnceLock::new();
    static RE_BSTART: OnceLock<Regex> = OnceLock::new();
    let md_re = re_slot(&RE_MD, r"!?\[([^\]]*)\]\([^)]*\)");
    let meta_re = re_slot(&RE_META, r"(?i)^(?:[-*]\s+)?(?:\*\*)?(?:ngày|date|soul|lane|work\s+kind|domain|persona|secondary\s+lenses|dataset|confidence|mode\s+thực\s+thi|execution\s+mode|trạng\s+thái(?:\s+plan|\s+spec)?|status|req|request|mã\s+yêu\s+cầu|nhánh|branch|gói\s+cài\s+đặt(?:\s+cục\s+bộ)?|tệp\s+liên\s+quan|related\s+files|đầu\s+ra|outputs?|tạo\s+tác|artifacts?|giới\s+hạn|limitations?|limits?|lệch\s+spec(?:\s+chờ\s+duyệt)?|spec\s+deviations?|git|archify\s+html)(?:\*\*)?\s*:");
    let (rule_re, lpfx_re, bstart_re) = (re_slot(&RE_RULE, r"^[-*_]{3,}$"), re_slot(&RE_LPFX, r"^(?:[-*]|\d+\.)\s+"), re_slot(&RE_BSTART, r"^\s*(?:[-*+]|\d+[.)])\s+"));
    let mut groups: Vec<(usize, String)> = Vec::new();
    let (mut cur_st, mut cur_parts, mut prev_idx): (Option<usize>, Vec<String>, Option<usize>) = (None, Vec::new(), None);
    for &idx in indices {
        let s = clean[idx].trim();
        let skip = callout_used.contains(&idx) || r18_line_allowed(lines, idx) || s.is_empty() || s.starts_with('|') || s.starts_with('>') || re_heading().is_match(s) || rule_re.is_match(s) || re_r15_task().is_match(s) || meta_re.is_match(s);
        let prose = if skip { String::new() } else { lpfx_re.replace(&md_re.replace_all(s, "$1"), "").trim().to_string() };
        if prose.is_empty() {
            if let Some(st) = cur_st.take() { groups.push((st, std::mem::take(&mut cur_parts).join(" "))); }
            prev_idx = None;
            continue;
        }
        if !cur_parts.is_empty() && prev_idx == Some(idx.wrapping_sub(1)) && !bstart_re.is_match(&clean[idx]) {
            cur_parts.push(prose);
        } else {
            if let Some(st) = cur_st.take() { groups.push((st, std::mem::take(&mut cur_parts).join(" "))); }
            cur_st = Some(idx);
            cur_parts = vec![prose];
        }
        prev_idx = Some(idx);
    }
    if let Some(st) = cur_st { groups.push((st, cur_parts.join(" "))); }
    groups
}

fn r18_check_zone1_items(
    lines: &[String],
    fenced: &[bool],
    clean: &[String],
    callout: Option<&(usize, String, HashSet<usize>)>,
    indices: &[usize],
    loi: &mut Vec<(usize, String)>,
) {
    static RE_MD: OnceLock<Regex> = OnceLock::new();
    let (mut total_words, mut total_bt, mut first_idx) = (0usize, 0usize, None);
    let allow_stat = is_investigate_doc(lines, Some(fenced))
        || doc_domain(lines, Some(fenced)).as_deref().is_some_and(|d| NON_CODE_STAT_DOMAINS.contains(&d));
    let callout_used = callout.map(|c| c.2.clone()).unwrap_or_default();
    if let Some((st, ref body, _)) = callout {
        if !r18_line_allowed(lines, *st) {
            first_idx = Some(*st);
            let c_san = re_slot(&RE_MD, r"!?\[([^\]]*)\]\([^)]*\)").replace_all(body, "$1").trim().to_string();
            total_words += vi_word_count(&c_san.replace('`', ""));
            total_bt += count_non_exempt_backticks(&c_san);
            r18_check_raw_tech(&c_san, *st + 1, loi, allow_stat);
        }
    }
    for (st, block) in r18_group_zone1_items(lines, clean, &callout_used, indices) {
        if first_idx.is_none() { first_idx = Some(st); }
        let words = vi_word_count(&block.replace('`', ""));
        total_words += words;
        total_bt += count_non_exempt_backticks(&block);
        if words > 60 {
            loi.push((st + 1, format!("Zone-1 item has {} words (> 60) — split wall-of-text into shorter points", words)));
        }
        r18_check_raw_tech(&block, st + 1, loi, allow_stat);
    }
    if let Some(fi) = first_idx.filter(|&i| total_words >= 20 && total_bt * 100 > 3 * total_words && !r18_line_allowed(lines, i)) {
        let rate = (total_bt as f64) * 100.0 / (total_words as f64);
        loi.push((fi + 1, format!("Zone-1 backtick density {}/{}w ({:.1}/100w > 3/100w) — reduce inline code in Zone 1", total_bt, total_words, rate)));
    }
}

const COMMON_TECH_NOUNS: &[&str] = &[
    "chrome", "chromium", "firefox", "safari", "git", "github", "gitlab", "rust", "cargo",
    "python", "pytest", "node", "nodejs", "npm", "bun", "typescript", "javascript", "go",
    "java", "kotlin", "swift", "sql", "sqlite", "postgres", "postgresql", "redis", "docker",
    "kubernetes", "linux", "macos", "windows", "ubuntu", "debian", "ssh", "tls", "ssl",
    "http", "https", "html", "css", "json", "jsonl", "yaml", "toml", "xml", "csv", "svg",
    "pdf", "png", "api", "rest", "graphql", "grpc", "mcp", "lsp", "cli", "gui", "sdk",
    "ide", "ui", "ux", "ci", "cd", "url", "uri", "dns", "lan", "wan", "vpn", "hook",
    "hooks", "keychain", "mock keychain", "tailscale", "archify", "mermaid", "markdown",
    "playwright", "devtools", "tavily", "graphify", "caveman", "rtk", "utf-8", "lf", "crlf",
    "sha256", "sha-256", "oauth", "passkey", "jwt", "cors", "wcag", "ears", "tdd", "bluf",
];

const CALQUE_WARNINGS: &[(&str, &str)] = &[
    ("cặp cờ kho khóa giả lập", "tùy chọn bỏ qua hỏi mật khẩu (mock keychain)"), // i18n-allow
    ("kho khóa giả lập", "tùy chọn mock keychain"), // i18n-allow
    ("bộ cô lập tiến trình", "môi trường chạy thử cô lập"), // i18n-allow
    ("kênh truyền lệnh ngầm", "kênh kết nối chạy ngầm"), // i18n-allow
    ("bản chạy gốc nhanh", "bản chạy Rust nhanh"), // i18n-allow
    ("móc kiểm tra", "hook kiểm tra tự động"), // i18n-allow
    ("lớp bọc tạm có quyền thực thi", "tệp chạy trung gian tạm"), // i18n-allow
    ("chuỗi khóa mặc định", "kho mật khẩu mặc định (keychain)"), // i18n-allow
];

fn is_common_tech_noun(token: &str) -> bool {
    let t = token.trim().trim_matches('`').trim();
    if t.is_empty() || t.starts_with('-') { return false; }
    if t.contains('/') || t.contains('\\') || t.contains('(') || t.contains(')')
        || t.contains("--") || t.contains(':') || t.contains('=')
    {
        return false;
    }
    let low = t.to_ascii_lowercase();
    COMMON_TECH_NOUNS.contains(&low.as_str())
}

fn count_non_exempt_backticks(text: &str) -> usize {
    re_inline_code()
        .find_iter(text)
        .filter(|m| !is_common_tech_noun(m.as_str()))
        .count()
}

pub(super) fn r18_calque_warnings(lines: &[String], file_path: &str) -> Vec<String> {
    let Some(kind) = r18_doc_kind(file_path, lines) else { return Vec::new(); };
    let (fenced, clean) = r18_fenced_and_clean(lines);
    let (stop, mut indices) = r18_zone1_indices(&clean, &fenced, kind, false);
    let callout = r18_extract_callout(&clean, &fenced, stop);
    if kind == "spec" && slug_at_least_sdd2(file_path)
        && callout.as_ref().is_some_and(|(_, b, _)| !b.replace('`', "").trim().is_empty())
    {
        indices = r18_zone1_indices(&clean, &fenced, kind, true).1;
    }
    let mut scan_idxs: Vec<usize> = callout.as_ref().map(|c| c.2.iter().copied().collect()).unwrap_or_default();
    for i in indices {
        if !scan_idxs.contains(&i) { scan_idxs.push(i); }
    }
    scan_idxs.sort_unstable();
    let mut out = Vec::new();
    for idx in scan_idxs {
        if fenced.get(idx).copied().unwrap_or(false) || r18_line_allowed(lines, idx) { continue; }
        let low = clean.get(idx).map(|s| s.to_lowercase()).unwrap_or_default();
        for &(phrase, suggestion) in CALQUE_WARNINGS {
            if low.contains(phrase) {
                out.push(format!("{}:{}: [WARN] Zone-1 literal calque \"{}\" — prefer natural phrasing: {}", file_path, idx + 1, phrase, suggestion));
            }
        }
    }
    out
}

pub(super) fn r18_loi(lines: &[String], file_path: &str) -> Vec<(usize, String)> {
    let Some(kind) = r18_doc_kind(file_path, lines) else { return Vec::new(); };
    let (fenced, clean) = r18_fenced_and_clean(lines);
    let (stop, mut indices) = r18_zone1_indices(&clean, &fenced, kind, false);
    let callout = r18_extract_callout(&clean, &fenced, stop);
    if kind == "spec" && slug_at_least_sdd2(file_path) {
        let has_clean = callout.as_ref().is_some_and(|(_, b, _)| !b.replace('`', "").trim().is_empty());
        if has_clean {
            indices = r18_zone1_indices(&clean, &fenced, kind, true).1;
        }
    }
    let mut loi = Vec::new();
    if let Some((st, ref body, _)) = callout {
        r18_check_callout_vague(lines, st, body, &mut loi);
    }
    r18_check_zone1_items(lines, &fenced, &clean, callout.as_ref(), &indices, &mut loi);
    loi
}

pub(super) fn rule_r18(doc: &Doc, out: &mut Vec<String>) {
    static RE_SCOPE: OnceLock<Regex> = OnceLock::new();
    let abs_norm = lexical_abs_path(Path::new(&doc.path)).to_string_lossy().replace('\\', "/");
    if !re_slot(&RE_SCOPE, r"(?:^|/)docs/tdq/(?:spec|plan|reports)/[^/]+$").is_match(&abs_norm) {
        return;
    }
    let loi = r18_loi(&doc.lines, &doc.path);
    log_msg(&format!("R18 {} → {} finding(s)", file_name_str(Path::new(&doc.path)), loi.len()));
    for (so_dong, msg) in loi {
        report(out, doc, so_dong - 1, "R18", &msg);
    }
}
