//! Spec and Brief validation rules (R8, R10, R14, R19, R20, R21) and §1c traceability.

use super::{
    doc_domain, fence_step, file_name_str, is_investigate_doc, is_word_char, lexical_abs_path,
    log_msg, next_char, parent_dir_name, prev_char, re_allow, re_heading, re_slot, report,
    slug_at_least_sdd2,
    plan_rules::extract_plan_tasks,
    vi_prose::{r18_fenced_and_clean, vi_split_words},
    Doc, CLOSED_REASONS, PRODUCT_UI_R19_DOMAINS, R10_DOMAIN_2B_KEYS, R14_EXEMPT_STAT_DOMAINS,
    R14_MOC, R19_EMPTY_7_MARKERS, R19_MOC, R19_PLACEHOLDER_REASONS, R20_JARVIS_MOC, SDD2_MOC,
    SOFTWARE_R20_DOMAINS,
};
use regex::Regex;
use std::collections::{HashMap, HashSet};
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;

pub const R21_MOC: &str = "2026-12-13-0000";

pub(super) fn spec3b_rows(doc: &Doc) -> Option<Vec<(usize, Vec<String>)>> {
    let (_, start, end) = doc.sections().into_iter().find(|(t, _, _)| t.replace(' ', "").starts_with("3b"))?;
    let mut rows = Vec::new();
    for i in start..end {
        let line = doc.lines[i].trim();
        if doc.in_fence[i] || !line.starts_with('|') { continue; }
        let cells: Vec<String> = line.trim_matches('|').split('|').map(|c| c.trim().to_string()).collect();
        let vhdr = cells.get(2).map(|c| c.replace('*', "").trim().to_lowercase()).unwrap_or_default();
        if cells.len() < 4 || cells[0].chars().all(|c| matches!(c, '-' | ':' | ' ')) || matches!(vhdr.as_str(), "phán quyết" | "verdict") {
            continue;
        }
        rows.push((i, cells));
    }
    Some(rows)
}

fn r8_compact_upper(decision: &str) -> String {
    decision.chars().filter(|c| !c.is_whitespace()).collect::<String>().to_uppercase()
}

fn r8_is_brief_summary(decision: &str, cells: &[String]) -> bool {
    static RE_BRIEF: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE_BRIEF, r"(?i)\bbrief\b").is_match(&cells.join(" "))
        && matches!(r8_compact_upper(decision).as_str(), "NỀN/KHÔNG" | "KHÔNG/NỀN" | "BACKGROUND/NO" | "NO/BACKGROUND" | "KHÔNG" | "NO")
}

fn check_r8_row(doc: &Doc, idx: usize, cells: &[String], summary_used: &mut bool, out: &mut Vec<String>) {
    let dec_owned = cells[2].replace('*', "");
    let dec = dec_owned.trim();
    let mut bad = || report(out, doc, idx, "R8", &format!("verdict \"{}\" — only DÙNG / KHÔNG / NỀN / USE / NO / BACKGROUND are accepted", dec));
    if matches!(r8_compact_upper(dec).as_str(), "NỀN/KHÔNG" | "KHÔNG/NỀN" | "BACKGROUND/NO" | "NO/BACKGROUND") {
        if r8_is_brief_summary(dec, cells) && !*summary_used { *summary_used = true; } else { bad(); }
        return;
    }
    if !matches!(dec, "DÙNG" | "KHÔNG" | "NỀN" | "USE" | "NO" | "BACKGROUND") { bad(); return; }
    if matches!(dec, "KHÔNG" | "NO") {
        let reason = cells[3].trim().trim_matches('`').to_lowercase();
        if !CLOSED_REASONS.iter().any(|r| reason.starts_with(r)) {
            if r8_is_brief_summary(dec, cells) && !*summary_used { *summary_used = true; }
            else { report(out, doc, idx, "R8", "the rejection reason is not one of the 4 closed reasons"); }
        }
    }
}

pub(super) fn rule_r8(doc: &Doc, out: &mut Vec<String>) {
    if parent_dir_name(&lexical_abs_path(Path::new(&doc.path))) != "spec" { return; }
    let allow_re = re_allow();
    if doc.lines.iter().any(|l| allow_re.captures(l).is_some_and(|c| c.get(1).is_some_and(|m| m.as_str() == "R8"))) {
        return;
    }
    let Some(rows) = spec3b_rows(doc) else {
        out.push(format!("{}:1: [R8] spec missing the section `## 3b. Năng lực & công cụ`", doc.path));
        return;
    };
    if rows.is_empty() {
        out.push(format!("{}:1: [R8] the §3b table holds no data row", doc.path));
        return;
    }
    let mut summary_used = false;
    for (i, cells) in rows {
        check_r8_row(doc, i, &cells, &mut summary_used, out);
    }
}

pub(super) fn lane_of_spec(doc: &Doc) -> Option<String> {
    static RE: OnceLock<Regex> = OnceLock::new();
    let lane_re = re_slot(&RE, r"(?i)Lane:\s*(full|quick)");
    doc.lines.iter().take(15).find_map(|l| lane_re.captures(l).map(|c| c[1].to_lowercase()))
}

fn r10_non_software_2b_ok(doc: &Doc, start_idx: usize, title: &str) -> bool {
    if !(title.starts_with("2b.") || title.starts_with("2b ")) { return false; }
    if R10_DOMAIN_2B_KEYS.iter().any(|k| title.contains(k)) { return true; }
    let hd_re = re_heading();
    for i in (start_idx + 1)..doc.lines.len() {
        if doc.in_fence[i] { continue; }
        if hd_re.is_match(&doc.lines[i]) { break; }
        let s = doc.lines[i].trim();
        if s.starts_with('|') && R10_DOMAIN_2B_KEYS.iter().any(|k| s.to_lowercase().contains(k)) {
            return true;
        }
    }
    false
}

pub(super) fn rule_r10(doc: &Doc, out: &mut Vec<String>) {
    if parent_dir_name(&lexical_abs_path(Path::new(&doc.path))) != "spec"
        || lane_of_spec(doc).as_deref() != Some("full")
        || is_investigate_doc(&doc.lines, Some(&doc.in_fence))
    {
        return;
    }
    let allow_re = re_allow();
    if doc.lines.iter().any(|l| allow_re.captures(l).is_some_and(|c| c.get(1).is_some_and(|m| m.as_str() == "R10"))) {
        return;
    }
    let non_sw = doc_domain(&doc.lines, Some(&doc.in_fence)).as_deref().is_some_and(|d| !SOFTWARE_R20_DOMAINS.contains(&d));
    let hd_re = re_heading();
    for (i, line) in doc.lines.iter().enumerate() {
        if doc.in_fence[i] { continue; }
        if let Some(cap) = hd_re.captures(line) {
            let h = cap[2].trim().to_lowercase();
            if h.starts_with("2b. ranh giới module") || h.starts_with("2b. module boundaries") || (non_sw && r10_non_software_2b_ok(doc, i, &h)) {
                return;
            }
        }
    }
    out.push(format!("{}:1: [R10] lane-full spec is missing the section `## 2b. Ranh giới module` — the plan has no cut line to split tasks", doc.path));
}

fn r14_num_bounds_ok(s: &str, start: usize, end: usize) -> bool {
    if prev_char(s, start).is_some_and(|c| is_word_char(c) || matches!(c, '.' | ',' | '§')) {
        return false;
    }
    for ch in s[end..].chars() {
        if ch.is_ascii_digit() { return false; }
        if !is_word_char(ch) && ch != '.' && ch != ',' { break; }
    }
    true
}

fn r14_match_cmp(cell: &str) -> bool {
    static RE_CMP: OnceLock<Regex> = OnceLock::new();
    let cmp_re = re_slot(&RE_CMP, r"(?i)(?:≤|≥|<=|>=|<|>|tối đa|tối thiểu|không quá|ít nhất)\s*~?\s*(\d+(?:[.,]\d+)*)");
    for cap in cmp_re.captures_iter(cell) {
        let (full, num) = (cap.get(0).unwrap(), cap.get(1).unwrap());
        let pfx = full.as_str();
        if pfx.starts_with('>') && !pfx.starts_with(">=") && prev_char(cell, full.start()).is_some_and(|c| c == '-' || c == '=') {
            continue;
        }
        if pfx.chars().next().is_some_and(is_word_char) && prev_char(cell, full.start()).is_some_and(is_word_char) {
            continue;
        }
        if r14_num_bounds_ok(cell, num.start(), num.end()) && !matches!(num.as_str(), "0" | "1") {
            return true;
        }
    }
    false
}

fn r14_mask_stat_ratios(cell: &str) -> String {
    static RE_PVAL: OnceLock<Regex> = OnceLock::new();
    static RE_RATIO: OnceLock<Regex> = OnceLock::new();
    let s1 = re_slot(&RE_PVAL, r"(?i)\bp(?:[-_]?val(?:ue)?|[-_]?adj)?\s*(?:<=|≤|<)\s*0?\.\d+\b").replace_all(cell, " ");
    re_slot(&RE_RATIO, r"(?:(?:>=|≥|<=|≤|<|>)\s*)?(?:4\.5|3\.0)\s*:\s*1\b").replace_all(&s1, " ").into_owned()
}

fn r14_match_prep_or_unit(target: &str, prep_re: &Regex, unit_re: &Regex) -> bool {
    let prep_hit = prep_re.captures_iter(target).any(|cap| {
        let (full, num, unit) = (cap.get(0).unwrap(), cap.get(1).unwrap(), cap.get(2).unwrap());
        !prev_char(target, full.start()).is_some_and(is_word_char)
            && r14_num_bounds_ok(target, num.start(), num.end())
            && !next_char(target, unit.end()).is_some_and(is_word_char)
            && !matches!(num.as_str(), "0" | "1")
    });
    prep_hit
        || unit_re.captures_iter(target).any(|cap| {
            let (num, unit) = (cap.get(1).unwrap(), cap.get(2).unwrap());
            r14_num_bounds_ok(target, num.start(), num.end())
                && !next_char(target, unit.end()).is_some_and(is_word_char)
                && !matches!(num.as_str(), "0" | "1")
        })
}

fn r14_has_metric_threshold(cell: &str, allow_stat_exempt: bool) -> bool {
    static RE_PREP: OnceLock<Regex> = OnceLock::new();
    static RE_UNIT: OnceLock<Regex> = OnceLock::new();
    let masked;
    let target = if allow_stat_exempt { masked = r14_mask_stat_ratios(cell); masked.as_str() } else { cell };
    let prep_re = re_slot(&RE_PREP, r"(?i:trên|dưới)\s*~?\s*(\d+(?:[.,]\d+)*)\s*(MB|mb|GB|gb|KB|kb|B|(?i:bytes?|%|ms|giây|phút|min|hours?|giờ|s|sec|qps|rps|fps|mbps|tok|tokens?|ký\s*tự|chars?|dòng|lines?))");
    let unit_re = re_slot(&RE_UNIT, r"(\d+(?:[.,]\d+)*)\s*(MB|mb|GB|gb|KB|kb|B|(?i:bytes?|%|ms|giây|phút|min|hours?|giờ|s|sec|qps|rps|fps|mbps|tok|tokens?|ký\s*tự|chars?|dòng|lines?))");
    r14_match_prep_or_unit(target, prep_re, unit_re)
}

fn r14_has_threshold(cell: &str, allow_stat_exempt: bool) -> bool {
    static RE_PREP: OnceLock<Regex> = OnceLock::new();
    static RE_UNIT: OnceLock<Regex> = OnceLock::new();
    let masked;
    let target = if allow_stat_exempt { masked = r14_mask_stat_ratios(cell); masked.as_str() } else { cell };
    if r14_match_cmp(target) {
        return true;
    }
    let prep_re = re_slot(&RE_PREP, r"(?i)(?:trên|dưới)\s*~?\s*(\d+(?:[.,]\d+)*)\s*(MB|GB|KB|%|ms|giây|phút|token|ký tự|dòng|s|(?i:qps|rps|fps|mbps))");
    let unit_re = re_slot(&RE_UNIT, r"(\d+(?:[.,]\d+)*)\s*(MB|GB|KB|%|ms|giây|phút|token|ký tự|dòng|s|(?i:qps|rps|fps|mbps))");
    r14_match_prep_or_unit(target, prep_re, unit_re)
}

pub(super) fn r14_split_row(line: &str) -> Vec<String> {
    let mut body = line.trim();
    if let Some(stripped) = body.strip_prefix('|') { body = stripped; }
    if body.ends_with('|') && !body.ends_with("\\|") { body = &body[..body.len() - 1]; }
    let (mut cells, mut cur, mut prev_bs) = (Vec::new(), String::new(), false);
    for ch in body.chars() {
        if ch == '|' && !prev_bs {
            cells.push(cur.trim().to_string());
            cur.clear();
        } else {
            cur.push(ch);
        }
        prev_bs = ch == '\\' && !prev_bs;
    }
    cells.push(cur.trim().to_string());
    cells
}

fn r14_find_col(header: &[String], aliases: &[&str]) -> Option<usize> {
    header.iter().position(|cell| aliases.iter().any(|a| cell.to_lowercase().contains(a)))
}

fn r14_header_cols(line: &str) -> (usize, Option<usize>, Option<usize>) {
    let header = r14_split_row(line);
    let c_pass = r14_find_col(&header, &["điều kiện pass", "pass condition", "pass criteria"]);
    let c_do = r14_find_col(&header, &["đo trước", "measured before", "prior measurement", "measurement"]);
    let c_du = r14_find_col(&header, &["dự phòng nếu trượt", "fallback"]);
    (c_pass.unwrap_or(2), c_do, c_du)
}

/// Reject bogus R14 baseline tokens (`"0"`, `"1"`, bare `"p95"`, `"TBD 1"`, `"v2"`) while accepting real measurements.
fn r14_has_valid_measurement(do_text: &str) -> bool {
    static RE_BARE_01: OnceLock<Regex> = OnceLock::new();
    static RE_WEAK: OnceLock<Regex> = OnceLock::new();
    let probe = do_text.trim().trim_matches(|c| matches!(c, '`' | '*' | '_' | ' ')).trim();
    if re_slot(&RE_BARE_01, r"^[~≈=<>]*\s*[01]\s*\??$").is_match(probe) {
        return false;
    }
    let weak_re = re_slot(
        &RE_WEAK,
        r"(?i)(?:\b(?:tbd|todo|chưa\s+đo|chưa\s+rõ|pending|unknown)\b(?:\s*(?:#|v|lần)?\s*\d+(?:\.\d+)*)?|\bp(?:50|90|95|99)\b|\b[QMR]\d+\b|^v\d+(?:\.\d+)*$)",
    );
    weak_re.replace_all(probe, " ").chars().any(|c| c.is_ascii_digit())
}

fn check_r14_row(cells: &[String], cols: (usize, Option<usize>, Option<usize>), allow_stat_exempt: bool, is_sdd2: bool) -> Option<String> {
    static RE_Q: OnceLock<Regex> = OnceLock::new();
    static RE_INV: OnceLock<Regex> = OnceLock::new();
    static RE_BAD_FB: OnceLock<Regex> = OnceLock::new();
    let (c_pass, c_do, c_du) = cols;
    if cells.is_empty() || !re_slot(&RE_Q, r"^Q\d+$").is_match(&cells[0]) || c_pass >= cells.len() {
        return None;
    }
    let row_blob = format!("{} {} {}", cells[0], cells.get(1).map(String::as_str).unwrap_or(""), cells[c_pass]);
    let is_inv = re_slot(&RE_INV, r"\[INV\]|\bINV(?:-\d+|\d+)?\b").is_match(&row_blob);
    let has_thresh = if is_sdd2 || is_inv { r14_has_metric_threshold(&cells[c_pass], allow_stat_exempt) } else { r14_has_threshold(&cells[c_pass], allow_stat_exempt) };
    if !has_thresh { return None; }
    let (Some(i_do), Some(i_du)) = (c_do, c_du) else {
        return Some(format!("{} states a numeric threshold but the §6 table lacks the `Đo trước` / `Dự phòng nếu trượt` columns", cells[0]));
    };
    let (v_do, v_du) = (cells.get(i_do).map(String::as_str).unwrap_or(""), cells.get(i_du).map(String::as_str).unwrap_or(""));
    let clean_du = v_du.trim_matches(|c| matches!(c, '`' | '*' | '_' | ' '));
    let bad_fb = re_slot(&RE_BAD_FB, r"(?i)^(?:tbd|todo|n/a|none|unknown|chưa\s+có|chưa\s+rõ|\.\.\.|\?+|-|—|–|<[^>]+>)$").is_match(clean_du);
    if matches!(v_do, "" | "—" | "-" | "–") || matches!(v_du, "" | "—" | "-" | "–") || bad_fb {
        return Some(format!("{} states a numeric threshold but `Đo trước` or `Dự phòng nếu trượt` is empty", cells[0]));
    }
    (!r14_has_valid_measurement(v_do)).then(|| format!("{}: `Đo trước` holds no number — a measurement or a sourced estimate is required", cells[0]))
}

fn r14_section6_lines(lines: &[String]) -> Vec<(usize, &str)> {
    static RE_H2: OnceLock<Regex> = OnceLock::new();
    static RE_H2_6: OnceLock<Regex> = OnceLock::new();
    let (h2_re, h2_6_re) = (re_slot(&RE_H2, r"^##\s"), re_slot(&RE_H2_6, r"^##\s+6(?:\.|\s|$)"));
    let (mut trong_6, mut active_fence, mut out) = (false, None, Vec::new());
    for (i, line) in lines.iter().enumerate() {
        let in_blk;
        (active_fence, in_blk) = fence_step(line, active_fence);
        if in_blk { continue; }
        if h2_re.is_match(line) { trong_6 = h2_6_re.is_match(line); }
        else if trong_6 { out.push((i + 1, line.as_str())); }
    }
    out
}

pub(super) fn r14_loi(lines: &[String], file_name: &str) -> Vec<(usize, String)> {
    static RE_SLUG: OnceLock<Regex> = OnceLock::new();
    static RE_SEP: OnceLock<Regex> = OnceLock::new();
    let ten = file_name_str(Path::new(file_name));
    if !re_slot(&RE_SLUG, r"^\d{4}-\d{2}-\d{2}-\d{4}").is_match(&ten) || (ten.len() >= 15 && &ten[..15] < R14_MOC) || is_investigate_doc(lines, None) {
        return Vec::new();
    }
    let sep_re = re_slot(&RE_SEP, r"^\s*\|?\s*:?-{3,}");
    let allow_stat = doc_domain(lines, None).as_deref().is_some_and(|d| R14_EXEMPT_STAT_DOMAINS.contains(&d));
    let is_sdd2 = slug_at_least_sdd2(&ten);
    let (mut cols, mut loi) = ((2usize, None, None), Vec::new());
    for (line_no, line) in r14_section6_lines(lines) {
        let stripped = line.trim();
        if !stripped.starts_with('|') {
            if stripped.is_empty() { cols = (2, None, None); }
            continue;
        }
        if sep_re.is_match(lines.get(line_no).map(String::as_str).unwrap_or("")) {
            cols = r14_header_cols(line);
            continue;
        }
        if let Some(msg) = check_r14_row(&r14_split_row(line), cols, allow_stat, is_sdd2) {
            loi.push((line_no, msg));
        }
    }
    loi
}

/// Check R14 numeric thresholds on in-memory spec text (`[(1-based line, message)]`).
#[allow(dead_code)]
pub(crate) fn r14_check_text(text: &str, file_name: &str) -> Vec<(usize, String)> {
    let lines: Vec<String> = text.lines().map(str::to_string).collect();
    r14_loi(&lines, file_name)
}

pub(super) fn rule_r14(doc: &Doc, out: &mut Vec<String>) {
    if parent_dir_name(&lexical_abs_path(Path::new(&doc.path))) != "spec" { return; }
    let loi = r14_loi(&doc.lines, &doc.path);
    log_msg(&format!("R14 {} → {} finding(s)", file_name_str(Path::new(&doc.path)), loi.len()));
    for (so_dong, msg) in loi {
        report(out, doc, so_dong - 1, "R14", &msg);
    }
}

pub(super) fn r19_has_skip(line: &str) -> bool {
    static RE_SKIP: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE_SKIP, r"<!--\s*spec-skip-r19([^>]*)-->").captures_iter(line).any(|cap| {
        cap.get(1).and_then(|m| m.as_str().chars().next()).is_none_or(|c| !(c.is_ascii_alphanumeric() || matches!(c, '_' | '-')))
    })
}

fn r19_strip_inline_code(line: &str) -> std::borrow::Cow<'_, str> {
    static RE_BT: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE_BT, r"``(?:[^`]|`[^`])*``|`[^`]*`").replace_all(line, " ")
}

fn r19_has_allow(line: &str) -> bool {
    static RE_ALLOW: OnceLock<Regex> = OnceLock::new();
    if r19_has_skip(line) { return true; }
    re_slot(&RE_ALLOW, r"<!--\s*(?:doc-lint:\s*)?allow\s+R19([^>]*)-->").captures_iter(line).any(|cap| {
        cap.get(1).and_then(|m| m.as_str().chars().next()).is_none_or(|c| !c.is_ascii_digit())
    })
}

fn r19_bare_is_spec(lines: &[String]) -> bool {
    lines.iter().take(10).find_map(|l| l.trim_start().strip_prefix("# ").map(|r| r.trim().to_uppercase().starts_with("SPEC"))).unwrap_or(false)
}

fn r19_in_scope(file_path: &str, lines: &[String]) -> bool {
    static RE_SLUG: OnceLock<Regex> = OnceLock::new();
    static RE_SCOPE: OnceLock<Regex> = OnceLock::new();
    let norm = file_path.replace('\\', "/");
    let ten = norm.rsplit('/').next().unwrap_or(&norm);
    if !ten.ends_with(".md") || !re_slot(&RE_SLUG, r"^\d{4}-\d{2}-\d{2}-\d{4}").is_match(ten) || (ten.len() >= 15 && &ten[..15] < R19_MOC) {
        return false;
    }
    let Some((parent_dir, _)) = norm.rsplit_once('/') else { return r19_bare_is_spec(lines); };
    if norm.contains("docs/tdq/") { return re_slot(&RE_SCOPE, r"(?:^|/)docs/tdq/spec/[^/]+$").is_match(&norm); }
    parent_dir.rsplit('/').next() == Some("spec")
}

fn r19_has_file_waiver(lines: &[String], fenced: &[bool]) -> bool {
    static RE_1B: OnceLock<Regex> = OnceLock::new();
    static RE_7: OnceLock<Regex> = OnceLock::new();
    let (h2_1b, h2_7, hd_re) = (re_slot(&RE_1B, r"(?i)^##\s+1b(?:\.|\s|$)"), re_slot(&RE_7, r"^##\s+7(?:\.|\s|$)"), re_heading());
    let mut before_h2 = true;
    for (idx, line) in lines.iter().enumerate() {
        if fenced[idx] { continue; }
        let clean = r19_strip_inline_code(line);
        if r19_has_skip(&clean) { return true; }
        if hd_re.captures(line).is_some_and(|c| c[1].len() == 2) { before_h2 = false; }
        if before_h2 && r19_has_allow(&clean) {
            let nxt = lines.get(idx + 1).map(|s| s.trim()).unwrap_or("");
            if idx == 0 || !(h2_1b.is_match(nxt) || h2_7.is_match(nxt)) { return true; }
        }
    }
    false
}

fn r19_line_allowed(lines: &[String], fenced: &[bool], idx: usize) -> bool {
    idx > 0 && !fenced[idx - 1] && r19_has_allow(&r19_strip_inline_code(&lines[idx - 1]))
}

fn r19_find_h2_section(clean_lines: &[String], fenced: &[bool], h2_re: &Regex) -> Option<(usize, usize)> {
    let hd_re = re_heading();
    let mut start = None;
    for (idx, line) in clean_lines.iter().enumerate() {
        if fenced[idx] { continue; }
        let Some(cap) = hd_re.captures(line) else { continue; };
        let level = cap[1].len();
        if let Some(st) = start {
            if level <= 2 { return Some((st, idx)); }
        } else if level == 2 && h2_re.is_match(line.trim()) {
            start = Some(idx);
        }
    }
    start.map(|s| (s, clean_lines.len()))
}

fn py_repr(s: &str) -> String {
    let quote = if s.contains('\'') && !s.contains('"') { '"' } else { '\'' };
    let mut out = String::with_capacity(s.len() + 2);
    out.push(quote);
    for ch in s.chars() {
        match ch {
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if c == quote => { out.push('\\'); out.push(c); }
            c if c.is_control() => out.push_str(&format!("\\x{:02x}", c as u32)),
            c => out.push(c),
        }
    }
    out.push(quote);
    out
}

fn r19_validate_1b_row(label: &str, row_idx: usize, cells: &[String], lines: &[String], fenced: &[bool], loi: &mut Vec<(usize, String)>) {
    static RE_ANGLE: OnceLock<Regex> = OnceLock::new();
    if r19_line_allowed(lines, fenced, row_idx) { return; }
    let st_owned = cells.get(1).map(|s| s.replace('*', "")).unwrap_or_default();
    let status = st_owned.trim_matches(|c: char| c == '`' || c == ' ').trim();
    if !matches!(status.to_lowercase().as_str(), "c\u{00f3}" | "b\u{1ecf}" | "yes" | "skip") {
        loi.push((row_idx + 1, format!("\u{00a7}1b row `{}` has status {} \u{2014} expected C\u{00d3}/B\u{1ece} or YES/SKIP", label, py_repr(status))));
    }
    let clean = cells.get(2).map(String::as_str).unwrap_or("").trim().trim_matches(|c: char| matches!(c, '`' | '*' | ' ')).trim();
    if R19_PLACEHOLDER_REASONS.contains(&clean.to_lowercase().as_str()) || re_slot(&RE_ANGLE, r"^<[^>]+>$").is_match(clean) {
        loi.push((row_idx + 1, format!("\u{00a7}1b row `{}` is missing a concrete reason in column 3", label)));
    }
}

fn r19_allows_domain_grounding(lines: &[String], fenced: &[bool]) -> bool {
    is_investigate_doc(lines, Some(fenced))
        || doc_domain(lines, Some(fenced)).as_deref().is_some_and(|d| !PRODUCT_UI_R19_DOMAINS.contains(&d))
}

fn r19_requires_ux_audit(lines: &[String], file_path: &str) -> bool {
    static RE_L3: OnceLock<Regex> = OnceLock::new();
    static RE_7: OnceLock<Regex> = OnceLock::new();
    if file_path.is_empty() || !slug_at_least_sdd2(file_path) || is_investigate_doc(lines, None) {
        return false;
    }
    if doc_domain(lines, None).as_deref().is_some_and(|d| !SOFTWARE_R20_DOMAINS.contains(&d)) {
        return false;
    }
    let Some(summary) = parse_spec_1c_slices(lines) else { return false; };
    let Some(arch) = summary.archetype else { return false; };
    if matches!(arch, "A2" | "A4") { return true; }
    if !matches!(arch, "A1" | "A3") { return false; }
    let (fenced, clean_lines) = r18_fenced_and_clean(lines);
    let sec7 = r19_find_h2_section(&clean_lines, &fenced, re_slot(&RE_7, r"^##\s+7(?:\.|\s|$)"));
    let sigs = r20_detect_surface_signals(&clean_lines, &fenced, (summary.sec_start, summary.sec_end), sec7);
    let l3_re = re_slot(&RE_L3, r"(?i)(?:\bL3\b|\bmuc_qc\s*[=:]\s*ultra\b|\bmulti-?surface\b)");
    let is_l3 = (0..clean_lines.len().min(45)).any(|i| !fenced[i] && l3_re.is_match(&clean_lines[i]));
    sigs.len() >= 2 || sigs.contains(&"UI") || is_l3
}

fn r19_check_1b_missing(sec_start: usize, lines: &[String], file_path: &str, counts: (bool, bool, bool, bool, usize), loi: &mut Vec<(usize, String)>) {
    let (allow_grounding, seen_res, seen_int, seen_ux, grounding_count) = counts;
    if !allow_grounding || grounding_count < 2 {
        if !seen_res { loi.push((sec_start + 1, "\u{00a7}1b roadmap table missing `Research` row".to_string())); }
        if !seen_int && (!allow_grounding || grounding_count == 0) {
            loi.push((sec_start + 1, "\u{00a7}1b roadmap table missing `Interview` row".to_string()));
        }
    }
    if r19_requires_ux_audit(lines, file_path) && !seen_ux {
        loi.push((sec_start + 1, "\u{00a7}1b roadmap table missing `PRE-SPEC-UX-AUDIT` row".to_string()));
    }
}

fn r19_check_1b(lines: &[String], clean_lines: &[String], fenced: &[bool], loi: &mut Vec<(usize, String)>, file_path: &str) {
    static RE_1B: OnceLock<Regex> = OnceLock::new();
    static RE_RES: OnceLock<Regex> = OnceLock::new();
    static RE_INT: OnceLock<Regex> = OnceLock::new();
    static RE_UX: OnceLock<Regex> = OnceLock::new();
    static RE_GRD: OnceLock<Regex> = OnceLock::new();
    let Some((sec_start, sec_end)) = r19_find_h2_section(clean_lines, fenced, re_slot(&RE_1B, r"(?i)^##\s+1b(?:\.|\s|$)")) else {
        loi.push((1, "spec missing required `\u{00a7}1b` (`## 1b.`) roadmap section".to_string()));
        return;
    };
    if r19_line_allowed(lines, fenced, sec_start) { return; }
    let allow_grounding = r19_allows_domain_grounding(lines, fenced);
    let (res_re, int_re) = (re_slot(&RE_RES, r"(?i)^research(?:\s+web)?$"), re_slot(&RE_INT, r"(?i)^interview$"));
    let (ux_re, grd_re) = (re_slot(&RE_UX, r"(?i)^pre[-\s]?spec[-\s]?ux[-\s]?audit$"), re_slot(&RE_GRD, r"(?i)^(?:dataset\s+audit|source\s+triangulation|threat\s+(?:scope|model)|baseline\s+run)$"));
    let (mut seen_res, mut seen_int, mut seen_ux, mut grounding_count) = (false, false, false, 0usize);
    for idx in (sec_start + 1)..sec_end {
        let stripped = clean_lines[idx].trim();
        if fenced[idx] || !stripped.starts_with('|') { continue; }
        let cells = r14_split_row(stripped);
        if cells.is_empty() || cells[0].chars().all(|c| matches!(c, '-' | ':' | ' ')) { continue; }
        let col0_owned = cells[0].replace('*', "");
        let col0 = col0_owned.trim_matches(|c: char| c == '`' || c == ' ').trim();
        if res_re.is_match(col0) { seen_res = true; r19_validate_1b_row("Research", idx, &cells, lines, fenced, loi); }
        else if int_re.is_match(col0) { seen_int = true; r19_validate_1b_row("Interview", idx, &cells, lines, fenced, loi); r19_crosscheck_brief_interview(idx, &cells, lines, file_path, loi); }
        else if ux_re.is_match(col0) { seen_ux = true; r19_validate_1b_row("PRE-SPEC-UX-AUDIT", idx, &cells, lines, fenced, loi); }
        else if allow_grounding && grd_re.is_match(col0) { grounding_count += 1; r19_validate_1b_row(col0, idx, &cells, lines, fenced, loi); }
    }
    r19_check_1b_missing(sec_start, lines, file_path, (allow_grounding, seen_res, seen_int, seen_ux, grounding_count), loi);
}

fn r19_is_empty_7_line(clean_line: &str) -> bool {
    static RE_DIV: OnceLock<Regex> = OnceLock::new();
    static RE_BUL: OnceLock<Regex> = OnceLock::new();
    static RE_PAREN: OnceLock<Regex> = OnceLock::new();
    let s = clean_line.trim();
    if s.is_empty() || re_slot(&RE_DIV, r"^[-*_]{3,}$").is_match(s) { return true; }
    if s.starts_with('(') && s.ends_with(')') && !s.contains('?') {
        let inner = s[1..s.len() - 1].trim().trim_matches(|c| matches!(c, '`' | '*' | '_' | ' ')).trim_end_matches('.').trim();
        return re_slot(&RE_PAREN, r"^(?i)(?:rỗng|rong|trống|trong|không\s+có|khong\s+co|không\s+còn|khong\s+con|none|empty|n/a|đã\s+chốt|da\s+chot|settled|finalized|no\s+open|no\s+remaining)(?:$|[\s\u{2014}\u{2013}\-:,.])").is_match(inner);
    }
    let no_bul = re_slot(&RE_BUL, r"^\s*[-*]\s+").replace(s, "");
    let marker = no_bul.trim_matches(|c| matches!(c, '`' | '*' | '_' | ' ')).trim_end_matches('.').trim().to_lowercase();
    R19_EMPTY_7_MARKERS.contains(&marker.as_str())
}

fn r19_check_7(lines: &[String], clean_lines: &[String], fenced: &[bool], loi: &mut Vec<(usize, String)>) {
    static RE_7: OnceLock<Regex> = OnceLock::new();
    let Some((sec_start, sec_end)) = r19_find_h2_section(clean_lines, fenced, re_slot(&RE_7, r"^##\s+7(?:\.|\s|$)")) else {
        loi.push((1, "spec missing required `\u{00a7}7` (`## 7.`) open-questions section".to_string()));
        return;
    };
    if r19_line_allowed(lines, fenced, sec_start) { return; }
    for (idx, clean_line) in clean_lines.iter().enumerate().take(sec_end).skip(sec_start + 1) {
        if !r19_line_allowed(lines, fenced, idx) && !r19_is_empty_7_line(clean_line) {
            loi.push((idx + 1, "\u{00a7}7 must have no unresolved open questions \u{2014} resolve in interview before approving spec".to_string()));
        }
    }
}

pub(super) fn r19_loi(lines: &[String], file_path: &str) -> Vec<(usize, String)> {
    if !r19_in_scope(file_path, lines) { return Vec::new(); }
    let (fenced, clean_lines) = r18_fenced_and_clean(lines);
    if r19_has_file_waiver(lines, &fenced) { return Vec::new(); }
    let mut loi = Vec::new();
    r19_check_1b(lines, &clean_lines, &fenced, &mut loi, file_path);
    r19_check_7(lines, &clean_lines, &fenced, &mut loi);
    loi
}

pub(super) fn rule_r19(doc: &Doc, out: &mut Vec<String>) {
    static RE_SCOPE: OnceLock<Regex> = OnceLock::new();
    let abs_norm = lexical_abs_path(Path::new(&doc.path)).to_string_lossy().replace('\\', "/");
    if !re_slot(&RE_SCOPE, r"(?:^|/)docs/tdq/spec/[^/]+$").is_match(&abs_norm) { return; }
    let loi = r19_loi(&doc.lines, &doc.path);
    log_msg(&format!("R19 {} -> {} finding(s)", file_name_str(Path::new(&doc.path)), loi.len()));
    for (so_dong, msg) in loi {
        report(out, doc, so_dong - 1, "R19", &msg);
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum R20Status { Included, Deferred, NotApplicable, Unknown }

struct R20Slice {
    idx: usize, id: String, title: String, raw_status: String, status: R20Status, reason: String, oracle: String, ref_col: String,
}

struct Spec1cSummary { sec_start: usize, sec_end: usize, archetype: Option<&'static str>, slices: Vec<R20Slice> }

fn r20_normalize_archetype(raw: &str) -> Option<&'static str> {
    let cleaned = raw.replace('*', "");
    let s = cleaned.trim_matches(|c: char| c == '`' || c == ' ').trim().to_lowercase();
    let table: &[(&str, &[&str])] = &[
        ("A1", &["stateful-crudl", "crudl", "crudl+"]),
        ("A2", &["realtime-control", "rt-fsm", "realtime"]),
        ("A3", &["pipeline-cli", "pipe-cli"]),
        ("A4", &["transactional-auth", "txn-sec"]),
        ("A5", &["internal-refactor", "int-maint"]),
    ];
    for &(code, aliases) in table {
        let low = code.to_lowercase();
        let prefix_ok = s == low || s.strip_prefix(&low).is_some_and(|r| r.starts_with(|c: char| c.is_whitespace() || matches!(c, ':' | '(' | '-')));
        if prefix_ok || aliases.contains(&s.as_str()) { return Some(code); }
    }
    None
}

fn r20_status_kind(raw: &str) -> R20Status {
    let cleaned = raw.replace('*', "");
    let low = cleaned.trim_matches(|c: char| c == '`' || c == ' ').trim().to_lowercase();
    if matches!(low.as_str(), "bắt buộc" | "có" | "đã đủ" | "included" | "mvp" | "yes") { R20Status::Included }
    else if matches!(low.as_str(), "trì hoãn" | "hoãn" | "deferred" | "no-go" | "không cần" | "p1" | "p2") { R20Status::Deferred }
    else if matches!(low.as_str(), "không áp dụng" | "n/a" | "not applicable") { R20Status::NotApplicable }
    else { R20Status::Unknown }
}

fn r20_1c_col_map(cells: &[String]) -> (Option<usize>, Option<usize>) {
    let lows: Vec<String> = cells.iter().map(|c| c.trim().to_lowercase()).collect();
    let oracle_idx = lows.iter().position(|c| c.contains("oracle"));
    let ref_idx = lows.iter().position(|c| c.contains("đối chiếu") || c.contains("doi chieu") || c.contains("ref") || c.contains("§2"));
    (oracle_idx, ref_idx)
}

fn r20_build_slice(idx: usize, cells: &[String], oracle_idx: Option<usize>, ref_idx: Option<usize>) -> R20Slice {
    let sid = cells[0].replace('*', "").trim_matches(|c: char| c == '`' || c == ' ').trim().to_uppercase();
    let title = cells.get(1).map(|s| s.trim().to_string()).unwrap_or_default();
    let raw_st = cells.get(2).map(|s| s.replace('*', "")).unwrap_or_default().trim_matches(|c: char| c == '`' || c == ' ').trim().to_string();
    let reason = cells.get(3).map(|s| s.trim().to_string()).unwrap_or_default();
    let oracle = oracle_idx.map_or_else(|| if cells.len() >= 6 { cells[4].trim().to_string() } else { String::new() }, |oi| cells.get(oi).map(|s| s.trim().to_string()).unwrap_or_default());
    let ref_col = ref_idx.map_or_else(|| if cells.len() >= 6 { cells[5].trim().to_string() } else if oracle_idx.is_none() && cells.len() >= 5 { cells[4].trim().to_string() } else { String::new() }, |ri| cells.get(ri).map(|s| s.trim().to_string()).unwrap_or_default());
    R20Slice { idx, id: sid, title, raw_status: raw_st.clone(), status: r20_status_kind(&raw_st), reason, oracle, ref_col }
}

fn parse_spec_1c_slices(lines: &[String]) -> Option<Spec1cSummary> {
    static RE_1C: OnceLock<Regex> = OnceLock::new();
    static RE_ARCH: OnceLock<Regex> = OnceLock::new();
    static RE_SEP: OnceLock<Regex> = OnceLock::new();
    let (fenced, clean_lines) = r18_fenced_and_clean(lines);
    let (sec_start, sec_end) = r19_find_h2_section(&clean_lines, &fenced, re_slot(&RE_1C, r"(?i)^##\s+1c(?:\.|\s|$)"))?;
    let (arch_re, sep_re) = (re_slot(&RE_ARCH, r"(?i)^(?:[-*]\s+)?(?:\*\*)?archetype(?:\*\*)?\s*:\s*(.+)$"), re_slot(&RE_SEP, r"^\s*\|?\s*:?-{3,}"));
    let (mut archetype, mut oracle_idx, mut ref_idx, mut slices) = (None, None, None, Vec::new());
    for idx in (sec_start + 1)..sec_end {
        if fenced[idx] { continue; }
        let stripped = clean_lines[idx].trim();
        if stripped.is_empty() { continue; }
        if archetype.is_none() {
            if let Some(cap) = arch_re.captures(stripped) { archetype = r20_normalize_archetype(&cap[1]); continue; }
        }
        if !stripped.starts_with('|') { continue; }
        let cells = r14_split_row(stripped);
        if cells.is_empty() || cells[0].chars().all(|c| matches!(c, '-' | ':' | ' ')) { continue; }
        let nxt = clean_lines.get(idx + 1).map(String::as_str).unwrap_or("");
        let h0 = cells[0].trim_matches(|c: char| matches!(c, '`' | '*' | ' ')).to_lowercase();
        if sep_re.is_match(nxt) || matches!(h0.as_str(), "id" | "#" | "mã") { (oracle_idx, ref_idx) = r20_1c_col_map(&cells); continue; }
        slices.push(r20_build_slice(idx, &cells, oracle_idx, ref_idx));
    }
    Some(Spec1cSummary { sec_start, sec_end, archetype, slices })
}

pub(crate) fn spec_1c_included_hints(lines: &[String]) -> Vec<(String, String, String)> {
    static RE_MID: OnceLock<Regex> = OnceLock::new();
    let mid_re = re_slot(&RE_MID, r"^M\d+$");
    parse_spec_1c_slices(lines).map_or_else(Vec::new, |s| {
        s.slices.into_iter().filter(|x| x.status == R20Status::Included && mid_re.is_match(&x.id)).map(|x| (x.id, x.title, x.ref_col)).collect()
    })
}

fn r20_in_scope(file_path: &str, lines: &[String], clean_lines: &[String], fenced: &[bool]) -> bool {
    static RE_SLUG: OnceLock<Regex> = OnceLock::new();
    static RE_1C: OnceLock<Regex> = OnceLock::new();
    let norm = file_path.replace('\\', "/");
    let ten = norm.rsplit('/').next().unwrap_or(&norm);
    if !ten.ends_with(".md") { return false; }
    match norm.rsplit_once('/') {
        None => if !r19_bare_is_spec(lines) { return false; },
        Some(_) if norm.contains("docs/tdq/") => if !re_slot(&RE_SLUG, r"(?:^|/)docs/tdq/spec/[^/]+$").is_match(&norm) { return false; },
        Some((p, _)) => if p.rsplit('/').next() != Some("spec") { return false; },
    }
    let has_1c = r19_find_h2_section(clean_lines, fenced, re_slot(&RE_1C, r"(?i)^##\s+1c(?:\.|\s|$)")).is_some();
    if is_investigate_doc(lines, Some(fenced)) { return has_1c; }
    if doc_domain(lines, Some(fenced)).as_deref().is_some_and(|d| !SOFTWARE_R20_DOMAINS.contains(&d)) { return false; }
    let slug_ok = ten.len() >= 10 && ten.as_bytes()[..4].iter().all(u8::is_ascii_digit) && ten.as_bytes()[4] == b'-' && &ten[..10] >= R20_JARVIS_MOC;
    slug_ok || has_1c
}

fn r20_has_file_waiver(lines: &[String], fenced: &[bool]) -> bool {
    static RE_WAIVE: OnceLock<Regex> = OnceLock::new();
    let waive_re = re_slot(&RE_WAIVE, r"(?i)<!--\s*(?:(?:doc-lint:\s*)?allow\s+R20|spec-skip-r20)\s*:\s*([^>]+?)-->");
    lines.iter().enumerate().any(|(i, l)| !fenced[i] && waive_re.captures(&r19_strip_inline_code(l)).is_some_and(|c| c[1].trim().len() >= 8))
}

fn r20_has_allow_a5(lines: &[String], fenced: &[bool]) -> bool {
    static RE_A5: OnceLock<Regex> = OnceLock::new();
    let a5_re = re_slot(&RE_A5, r"(?i)<!--\s*r20-allow-a5\s*:\s*([^>]+?)-->");
    lines.iter().enumerate().any(|(i, l)| !fenced[i] && a5_re.captures(&r19_strip_inline_code(l)).is_some_and(|c| c[1].trim().len() >= 5))
}

fn r20_detect_surface_signals(clean_lines: &[String], fenced: &[bool], sec1c: (usize, usize), sec7: Option<(usize, usize)>) -> Vec<&'static str> {
    static RE_UI: OnceLock<Regex> = OnceLock::new();
    static RE_API: OnceLock<Regex> = OnceLock::new();
    static RE_AUTH: OnceLock<Regex> = OnceLock::new();
    static RE_RT: OnceLock<Regex> = OnceLock::new();
    let checks: [(&str, &Regex); 4] = [
        ("UI", re_slot(&RE_UI, r"(?i)(?:\b(?:ui|ux|frontend|screen|modal|button|form|dashboard|toast|joystick|canvas|viewport|dialog|sidebar)\b|\.(?:tsx|jsx|vue|svelte|html)\b|giao\s+diện|màn\s+hình|nút\s+bấm|biểu\s+mẫu|(?:^|[\s`'(])(?:src/)?(?:app|pages|components|views|ui|frontend|web)/)")),
        ("API", re_slot(&RE_API, r"(?i)(?:(?:^|[\s`'(])/api/|\b(?:endpoint|rest\s+api|graphql|websocket|ws://|wss://|webhook|http\s+route|grpc)\b|cổng\s+api|điểm\s+cuối)")),
        ("AUTH", re_slot(&RE_AUTH, r"(?i)(?:\b(?:auth|authentication|authorization|login|signup|oauth|jwt|rbac|permission|stripe|billing|checkout|payment|subscription|invoice|audit\s+log)\b|đăng\s+nhập|phân\s+quyền|thanh\s+toán|gói\s+pro|hóa\s+đơn)")),
        ("REALTIME", re_slot(&RE_RT, r"(?i)(?:\b(?:webrtc|realtime|real-time|telemetry|heartbeat|watchdog|e-?stop|emergency\s+stop|dead-?man|streaming|mediarecorder|joystick|actuator|motor|robot)\b|điều\s+khiển\s+robot|thời\s+gian\s+thực|mất\s+kết\s+nối|dừng\s+khẩn\s+cấp)")),
    ];
    let mut found = Vec::new();
    for (label, rx) in checks {
        if clean_lines.iter().enumerate().any(|(i, l)| !fenced[i] && !(i >= sec1c.0 && i < sec1c.1) && !sec7.is_some_and(|(s, e)| i >= s && i < e) && rx.is_match(l)) {
            found.push(label);
        }
    }
    found
}

fn r20_check_rows(summary: &Spec1cSummary, loi: &mut Vec<(usize, String)>) {
    static RE_MID: OnceLock<Regex> = OnceLock::new();
    static RE_ANGLE: OnceLock<Regex> = OnceLock::new();
    let (mid_re, angle_re, mut seen) = (re_slot(&RE_MID, r"^M\d+$"), re_slot(&RE_ANGLE, r"^<[^>]+>$"), HashSet::new());
    for row in &summary.slices {
        let ln = row.idx + 1;
        if !mid_re.is_match(&row.id) || !seen.insert(row.id.as_str()) { loi.push((ln, format!("R20-1: invalid or duplicate `§1c` ID `{}` (expected unique `M<k>`)", row.id))); }
        if row.title.is_empty() { loi.push((ln, format!("R20-1: `§1c` row `{}` is missing slice description", row.id))); }
        if row.status == R20Status::Unknown { loi.push((ln, format!("R20-1: `§1c` row `{}` has invalid status {} (expected INCLUDED/CÓ, DEFERRED/TRÌ HOÃN, or N/A/KHÔNG ÁP DỤNG)", row.id, py_repr(&row.raw_status)))); }
        let clean = row.reason.trim_matches(|c: char| matches!(c, '`' | '*' | ' ')).trim().to_lowercase();
        let banned_na = matches!(clean.as_str(), "skip" | "not needed" | "không cần" | "không dùng" | "không có");
        if R19_PLACEHOLDER_REASONS.contains(&clean.as_str()) || (row.status == R20Status::NotApplicable && banned_na) || angle_re.is_match(&clean) {
            loi.push((ln, format!("R20-4: `§1c` row `{}` needs a concrete reason in column 4", row.id)));
        }
    }
}

fn r20_safety_regex(arch: &str) -> Option<&'static Regex> {
    static RE_A1: OnceLock<Regex> = OnceLock::new();
    static RE_A2: OnceLock<Regex> = OnceLock::new();
    static RE_A3: OnceLock<Regex> = OnceLock::new();
    static RE_A4: OnceLock<Regex> = OnceLock::new();
    match arch {
        "A1" => Some(re_slot(&RE_A1, r"(?i)(?:manage|list|edit|update|delete|cascade|recover|recovery|restore|empty|error|quota|playback|retention|lifecycle|crud|quản\s+lý|danh\s+sách|chỉnh\s+sửa|cập\s+nhật|xóa|xoá|khôi\s+phục|trạng\s+thái|hạn\s+mức|lưu\s+trữ)")),
        "A2" => Some(re_slot(&RE_A2, r"(?i)(?:watchdog|heartbeat|e-?stop|emergency\s*stop|safe[-_\s]?zero|zero[-_\s]?torque|dead[-_\s]?man|deadman|lease|disconnect|reconnect|fail[-_\s]?safe|clamp|safety|recover|recovery|wal|an\s+toàn|về\s+0|dừng\s+khẩn|mất\s+kết\s+nối|kết\s+nối\s+lại|nhịp\s+tim|khôi\s+phục)")),
        "A3" => Some(re_slot(&RE_A3, r"(?i)(?:idempoten|retry|backoff|eval|dry[-_\s]?run|budget|timeout|cost|exit\s*code|rollback|checkpoint|dedup|leakage|conservation|guardrail|tái\s+lập|thử\s+lại|đánh\s+giá|chạy\s+thử|ngân\s+sách|chi\s+phí|mã\s+thoát|hoàn\s+tác)")),
        "A4" => Some(re_slot(&RE_A4, r"(?i)(?:webhook|idempoten|auth|rbac|permission|tenant|audit|signature|signed|hmac|state\s*machine|rollback|reconcil|ledger|lock|rate[-_\s]?limit|2fa|3ds|xác\s+thực|phân\s+quyền|kiểm\s+toán|nhật\s+ký|chữ\s+ký|thanh\s+toán|đối\s+soát|chống\s+trùng)")),
        _ => None,
    }
}

fn r20_has_3c_table(clean_lines: &[String], fenced: &[bool]) -> bool {
    static RE_3C: OnceLock<Regex> = OnceLock::new();
    static RE_SEP: OnceLock<Regex> = OnceLock::new();
    let Some((s3, e3)) = r19_find_h2_section(clean_lines, fenced, re_slot(&RE_3C, r"(?i)^##\s+3c(?:\.|\s|$)")) else {
        return false;
    };
    let sep_re = re_slot(&RE_SEP, r"^\s*\|?\s*:?-{3,}");
    let mut saw_sep = false;
    for idx in (s3 + 1)..e3 {
        if fenced[idx] { continue; }
        let s = clean_lines[idx].trim();
        if !s.starts_with('|') { continue; }
        if sep_re.is_match(s) { saw_sep = true; continue; }
        if saw_sep && r14_split_row(s).iter().any(|c| !c.trim_matches(|ch: char| matches!(ch, '`' | '*' | '-' | ':' | ' ')).is_empty()) {
            return true;
        }
    }
    false
}

fn r20_row_has_ears(text: &str) -> bool {
    static RE_COND: OnceLock<Regex> = OnceLock::new();
    static RE_MODAL: OnceLock<Regex> = OnceLock::new();
    static RE_UBIQ: OnceLock<Regex> = OnceLock::new();
    static RE_GUARD: OnceLock<Regex> = OnceLock::new();
    let cond = re_slot(&RE_COND, r"(?i)(?:\b(?:when|while|if|where)\b|\bkhi(?:\s+đang)?\b|\bnếu(?:\s+lỗi)?\b|\bnơi\b)");
    let modal = re_slot(&RE_MODAL, r"(?i)(?:->|→|\b(?:phải|shall|must)\b)");
    if cond.is_match(text) && modal.is_match(text) {
        return true;
    }
    let ubiq = re_slot(&RE_UBIQ, r"(?i)\b(?:luôn|always)\b");
    let guard = re_slot(&RE_GUARD, r"(?:\d|<=|>=|<|>|≤|≥)");
    ubiq.is_match(text) && (modal.is_match(text) || guard.is_match(text))
}

fn r20_check_investigate_1c(summary: &Spec1cSummary, loi: &mut Vec<(usize, String)>) {
    let total = summary.slices.len();
    let inc = summary.slices.iter().filter(|s| s.status == R20Status::Included).count();
    let na = summary.slices.iter().filter(|s| s.status == R20Status::NotApplicable).count();
    if total == 0 || na == total || inc == 0 {
        loi.push((summary.sec_start + 1, "R20-3: investigate `§1c` cannot be empty, 100% N/A, or have 0 INCLUDED/CÓ rows".to_string()));
    }
}

fn r20_check_a5_spoof(summary: &Spec1cSummary, lines: &[String], clean_lines: &[String], fenced: &[bool], loi: &mut Vec<(usize, String)>) {
    static RE_7: OnceLock<Regex> = OnceLock::new();
    if summary.archetype != Some("A5") || r20_has_allow_a5(lines, fenced) { return; }
    let sec7 = r19_find_h2_section(clean_lines, fenced, re_slot(&RE_7, r"^##\s+7(?:\.|\s|$)"));
    let sigs = r20_detect_surface_signals(clean_lines, fenced, (summary.sec_start, summary.sec_end), sec7);
    if sigs.len() >= 2 {
        loi.push((summary.sec_start + 1, format!("R20-5: spec shows {} surface signals ({}) — cannot claim `A5` internal-refactor without `<!-- r20-allow-a5: <reason> -->`", sigs.len(), sigs.join(", "))));
    }
}

fn r20_check_counts_and_safety(summary: &Spec1cSummary, lines: &[String], clean_lines: &[String], fenced: &[bool], file_path: &str, loi: &mut Vec<(usize, String)>) {
    if is_investigate_doc(lines, Some(fenced)) { r20_check_investigate_1c(summary, loi); return; }
    let ln = summary.sec_start + 1;
    let Some(arch) = summary.archetype else { loi.push((ln, "R20-1: `§1c` missing valid `Archetype:` (`A1`..`A5`)".to_string())); return; };
    let total = summary.slices.len();
    if total == 0 || (arch != "A5" && total < 3) { loi.push((ln, format!("R20-2: `§1c` for Archetype {} requires >= 3 `M<k>` rows (found {})", arch, total))); }
    let inc_rows: Vec<&R20Slice> = summary.slices.iter().filter(|s| s.status == R20Status::Included).collect();
    let na_count = summary.slices.iter().filter(|s| s.status == R20Status::NotApplicable).count();
    if total > 0 && (na_count == total || inc_rows.is_empty()) { loi.push((ln, "R20-3: `§1c` cannot mark 100% N/A or have 0 INCLUDED/CÓ rows".to_string())); }
    else if arch != "A5" && total > 0 && na_count * 100 > total * 40 { loi.push((ln, format!("R20-4: `§1c` N/A ratio {}/{} exceeds 40% cap for Archetype {}", na_count, total, arch))); }
    r20_check_a5_spoof(summary, lines, clean_lines, fenced, loi);
    if let Some(safety_rx) = r20_safety_regex(arch).filter(|_| !inc_rows.is_empty()) {
        if !inc_rows.iter().any(|r| safety_rx.is_match(&format!("{} {}", r.title, r.reason))) {
            loi.push((ln, format!("R20-6: Archetype {} requires >= 1 INCLUDED/CÓ row covering core safety/recovery dimension", arch)));
        }
    }
    if slug_at_least_sdd2(file_path) && matches!(arch, "A1" | "A2" | "A3" | "A4") && !r20_has_3c_table(clean_lines, fenced) {
        loi.push((ln, format!("R20-6: Archetype {} (>= {}) requires `§3c` state/guard contract table (>= 1 row)", arch, SDD2_MOC)));
    }
}

fn r20_check_sdd2_ears_oracle(summary: &Spec1cSummary, lines: &[String], file_path: &str, loi: &mut Vec<(usize, String)>) {
    static RE_EARS: OnceLock<Regex> = OnceLock::new();
    static RE_ORACLE: OnceLock<Regex> = OnceLock::new();
    if is_investigate_doc(lines, None) || !slug_at_least_sdd2(file_path) { return; }
    let Some(arch) = summary.archetype.filter(|a| matches!(*a, "A1" | "A2" | "A3" | "A4" | "A5")) else { return; };
    let inc_rows: Vec<&R20Slice> = summary.slices.iter().filter(|s| s.status == R20Status::Included).collect();
    if inc_rows.is_empty() { return; }
    let guard_re = re_slot(&RE_EARS, r"(?i)(?:\b(?:if|while)\b|\bnếu(?:\s+lỗi)?\b|\bkhi\s+đang\b)");
    let oracle_re = re_slot(&RE_ORACLE, r"(?i)\b(?:example[-_\s]?gwt|property|metric)\b");
    let all_ok = inc_rows.iter().all(|r| r20_row_has_ears(&format!("{} {}", r.title, r.reason)) && oracle_re.is_match(&format!("{} {}", r.oracle, r.reason)));
    let need_guard = matches!(arch, "A1" | "A2" | "A3" | "A4");
    let has_guard = !need_guard || inc_rows.iter().any(|r| guard_re.is_match(&format!("{} {}", r.title, r.reason)));
    if !(all_ok && has_guard) {
        let extra = if need_guard { " and >= 1 IF/NẾU or WHILE/KHI ĐANG row" } else { "" };
        loi.push((summary.sec_start + 1, format!("R20-7: Archetype {} (>= {}) requires ALL INCLUDED rows to have EARS + Oracle tag (Example-GWT/Property/Metric){}", arch, SDD2_MOC, extra)));
    }
}

pub(super) fn r20_loi(lines: &[String], file_path: &str) -> Vec<(usize, String)> {
    let (fenced, clean_lines) = r18_fenced_and_clean(lines);
    if !r20_in_scope(file_path, lines, &clean_lines, &fenced) || r20_has_file_waiver(lines, &fenced) {
        return Vec::new();
    }
    let Some(summary) = parse_spec_1c_slices(lines) else {
        return vec![(1, "R20-1: build spec is missing required `## 1c.` MVP completeness section".to_string())];
    };
    let mut loi = Vec::new();
    r20_check_rows(&summary, &mut loi);
    r20_check_counts_and_safety(&summary, lines, &clean_lines, &fenced, file_path, &mut loi);
    r20_check_sdd2_ears_oracle(&summary, lines, file_path, &mut loi);
    loi
}

pub(super) fn rule_r20(doc: &Doc, out: &mut Vec<String>) {
    static RE_SCOPE: OnceLock<Regex> = OnceLock::new();
    let abs_norm = lexical_abs_path(Path::new(&doc.path)).to_string_lossy().replace('\\', "/");
    if !re_slot(&RE_SCOPE, r"(?:^|/)docs/tdq/spec/[^/]+$").is_match(&abs_norm) { return; }
    let loi = r20_loi(&doc.lines, &doc.path);
    log_msg(&format!("R20 {} -> {} finding(s)", file_name_str(Path::new(&doc.path)), loi.len()));
    for (so_dong, msg) in loi {
        report(out, doc, so_dong - 1, "R20", &msg);
    }
}

fn extract_req_m_ids(req_body: &str) -> (Vec<String>, Vec<String>) {
    static RE_OOS: OnceLock<Regex> = OnceLock::new();
    static RE_EXP: OnceLock<Regex> = OnceLock::new();
    static RE_BARE: OnceLock<Regex> = OnceLock::new();
    static RE_OPFX: OnceLock<Regex> = OnceLock::new();
    let req_part = re_slot(&RE_OOS, r"(?i)·\s*(?:\*\*)?(?:ngoài\s+phạm\s+vi|ngoai\s+pham\s+vi|out\s+of\s+scope|giữ\s+nguyên)\b").split(req_body).next().unwrap_or(req_body);
    let explicit: Vec<String> = re_slot(&RE_EXP, r"(?i)§\s*1c\s*[#:]\s*(M\d+)\b").captures_iter(req_part).map(|c| c[1].to_uppercase()).collect();
    let (opfx_re, mut all_ids) = (re_slot(&RE_OPFX, r"§\s*[2-9][A-Za-z]?\s*[#:]\s*$"), explicit.clone());
    for cap in re_slot(&RE_BARE, r"(?i)\b(M\d+)\b").captures_iter(req_part) {
        let m = cap.get(1).unwrap();
        if opfx_re.is_match(&req_part[..m.start()]) { continue; }
        let mid = m.as_str().to_uppercase();
        if !all_ids.contains(&mid) { all_ids.push(mid); }
    }
    (explicit, all_ids)
}

pub(super) fn check_spec_1c_traceability(spec_lines: &[String], plan_doc: &Doc, plan_path: &str) -> Vec<String> {
    static RE_MID: OnceLock<Regex> = OnceLock::new();
    static RE_REQ: OnceLock<Regex> = OnceLock::new();
    if is_investigate_doc(spec_lines, None) { return Vec::new(); }
    let Some(summary) = parse_spec_1c_slices(spec_lines) else { return Vec::new(); };
    let mid_re = re_slot(&RE_MID, r"^M\d+$");
    let included: Vec<(&str, &str)> = summary.slices.iter().filter(|s| s.status == R20Status::Included && mid_re.is_match(&s.id)).map(|s| (s.id.as_str(), s.title.as_str())).collect();
    if included.is_empty() { return Vec::new(); }
    let all_ids: HashSet<&str> = summary.slices.iter().filter(|s| mid_re.is_match(&s.id)).map(|s| s.id.as_str()).collect();
    let bad_st: HashMap<&str, &str> = summary.slices.iter().filter(|s| matches!(s.status, R20Status::Deferred | R20Status::NotApplicable)).map(|s| (s.id.as_str(), s.raw_status.as_str())).collect();
    let req_re = re_slot(&RE_REQ, r"(?i)^\s*[-*]\s*(?:\*\*)?req(?:\*\*)?\s*:\s*(.+)$");
    let (mut mapped, mut errs) = (HashSet::new(), Vec::new());
    for task in extract_plan_tasks(plan_doc) {
        for (ln_idx, ln) in task.body {
            let Some(cap) = req_re.captures(ln) else { continue; };
            let (exp_ids, req_ids) = extract_req_m_ids(&cap[1]);
            for mid in &exp_ids {
                if !all_ids.contains(mid.as_str()) { errs.push(format!("{}:{}: [R20] task {} `Req:` references unknown Spec `§1c` slice `{}`", plan_path, ln_idx + 1, task.id, mid)); }
            }
            for mid in req_ids {
                if let Some(st) = bad_st.get(mid.as_str()) { errs.push(format!("{}:{}: [R20] task {} `Req:` references {} Spec `§1c` slice `{}`", plan_path, ln_idx + 1, task.id, st, mid)); }
                mapped.insert(mid);
            }
        }
    }
    for (mid, title) in included {
        if !mapped.contains(mid) { errs.push(format!("{}:1: [R20] Spec `§1c` INCLUDED slice `{}` ({}) is unmapped in Plan task `Req:` lines", plan_path, mid, title)); }
    }
    errs
}

/// Parse verified `<!-- interview-skip: <prd|deterministic|followup> — <reason >= 20 chars> -->` tag.
pub fn parse_interview_skip(text: &str) -> Option<(String, String)> {
    static RE_SKIP: OnceLock<Regex> = OnceLock::new();
    static RE_PH: OnceLock<Regex> = OnceLock::new();
    let cap = re_slot(&RE_SKIP, r"(?i)<!--\s*interview-skip:\s*(prd|deterministic|followup)\s*(?:—|–|-)\s*(.+?)\s*-->").captures(text)?;
    let kind = cap.get(1)?.as_str().trim().to_ascii_lowercase();
    let reason = cap.get(2)?.as_str().trim().to_string();
    let ph_re = re_slot(&RE_PH, r"(?i)^(?:tbd|todo|\.\.\.|n/a|-|—|<[^>]+>|\(trống\)|\(rỗng\))$"); // i18n-allow
    if reason.chars().count() < 20 || ph_re.is_match(&reason) { return None; }
    let words: Vec<String> = vi_split_words(&reason).into_iter().map(|w| w.to_lowercase()).collect();
    let uniq_words: HashSet<&str> = words.iter().map(String::as_str).collect();
    let uniq_chars: HashSet<char> = reason.to_lowercase().chars().filter(|c| !c.is_whitespace()).collect();
    if words.len() < 4 || uniq_words.len() < 3 || uniq_chars.len() < 6 { return None; }
    let filler = words.iter().filter(|w| matches!(w.as_str(), "tbd" | "todo" | "n/a" | "na" | "none" | "skip" | "done" | "ok" | "yes" | "no" | "test" | "dummy" | "xxx" | "placeholder" | "abc")).count();
    (filler * 2 <= words.len()).then_some((kind, reason))
}

fn r21_extract_section<'a>(lines: &'a [String], h_re: &Regex) -> Option<Vec<&'a str>> {
    let (mut start, mut active_fence) = (None::<(usize, usize)>, None);
    for (idx, line) in lines.iter().enumerate() {
        let in_blk;
        (active_fence, in_blk) = fence_step(line, active_fence);
        if in_blk { continue; }
        let s = line.trim();
        if h_re.is_match(s) {
            start = Some((idx + 1, s.bytes().take_while(|&b| b == b'#').count()));
            break;
        }
    }
    let (s_idx, s_lvl) = start?;
    let (mut body, mut body_fence) = (Vec::new(), None);
    for line in lines.iter().skip(s_idx) {
        let in_blk;
        (body_fence, in_blk) = fence_step(line, body_fence);
        if !in_blk {
            let s = line.trim();
            if s.starts_with('#') && s.bytes().take_while(|&b| b == b'#').count() <= s_lvl { break; }
        }
        body.push(line.as_str());
    }
    Some(body)
}

fn r21_concrete_items(section: Option<Vec<&str>>) -> Vec<String> {
    static RE_BUL: OnceLock<Regex> = OnceLock::new();
    static RE_PH: OnceLock<Regex> = OnceLock::new();
    static RE_TSEP: OnceLock<Regex> = OnceLock::new();
    static RE_HDR_SEP: OnceLock<Regex> = OnceLock::new();
    let Some(lines) = section else { return Vec::new() };
    let (bul, ph) = (re_slot(&RE_BUL, r"^\s*(?:[-*]|\d+\.)\s*"), re_slot(&RE_PH, r"(?i)^(?:tbd|todo|\.\.\.|n/a|-|—|<[^>]+>|\(trống\)|\(rỗng\))$")); // i18n-allow
    let (tsep_re, hdr_sep_re) = (re_slot(&RE_TSEP, r"^\|?[\s:|-]+$"), re_slot(&RE_HDR_SEP, r"^\|?\s*:?-{3,}"));
    let (mut out, mut active_fence) = (Vec::new(), None);
    for (idx, raw) in lines.iter().enumerate() {
        let in_blk;
        (active_fence, in_blk) = fence_step(raw, active_fence);
        if in_blk { continue; }
        let trimmed = raw.trim();
        if trimmed.starts_with('|') && (tsep_re.is_match(trimmed) || lines.get(idx + 1).is_some_and(|n| hdr_sep_re.is_match(n.trim()))) {
            continue;
        }
        let s = bul.replace(raw, "").trim().to_string();
        if s.is_empty() || s.starts_with("<!--") || s.starts_with('#') { continue; }
        let clean = s.trim_matches(|c: char| matches!(c, '`' | '*' | '_' | ' ' | '|')).trim().to_string();
        if clean.chars().count() >= 10 && !ph.is_match(&clean) { out.push(clean); }
    }
    out
}

fn r21_is_substantive_qa(line: &str) -> bool {
    static RE_META: OnceLock<Regex> = OnceLock::new();
    static RE_SUB: OnceLock<Regex> = OnceLock::new();
    static RE_QA_MARK: OnceLock<Regex> = OnceLock::new();
    static RE_LBL: OnceLock<Regex> = OnceLock::new();
    if line.trim().chars().count() < 32 { return false; }
    let qa_mark = re_slot(&RE_QA_MARK, r"(?i)(?:\?|->|→|\bQ\d+\b|\bA\d*\s*(?:\([^)]*\))?\s*:|\b(?:user|hỏi|đáp|trả\s+lời|chốt|chọn|quyết\s+định|answer|decided|confirmed|rejected|loại\s+bỏ)\b)"); // i18n-allow
    if !qa_mark.is_match(line) { return false; }
    let stripped = re_slot(&RE_LBL, r"(?i)\b[qa]\d*\b").replace_all(line, " ");
    let words: Vec<String> = vi_split_words(&stripped).into_iter().map(|w| w.to_lowercase()).collect();
    let semantic = words.iter().filter(|w| !matches!(w.as_str(), "user" | "agent" | "ok" | "yes" | "no" | "đúng" | "dung" | "có" | "co" | "done" | "agree" | "agreed" | "confirmed")).count();
    if words.len() < 6 || semantic < 5 { return false; }
    let meta = re_slot(&RE_META, r"(?i)\b(?:muc_qc|mức\s+qc|swarm|opt-in|output\s+format|định\s+dạng\s+đầu\s+ra|lane\s+chọn|workflow|mode\s+thực\s+thi|execution\s+mode|branch|commit)\b"); // i18n-allow
    let sub = re_slot(&RE_SUB, r"(?i)\b(?:api|auth|rủi\s+ro|risk|edge|lỗi|error|fallback|rollback|schema|contract|gate|hook|lint|cache|scale|latency|security|bảo\s+mật|phạm\s+vi|scope|widget|markdown|ui|ux|version|build|binary|cài\s+đặt|chặn|miễn\s+trừ|giả\s+định|đánh\s+đổi|trade-?off|kiến\s+trúc)\b"); // i18n-allow
    !(meta.is_match(line) && !sub.is_match(line))
}

fn r21_allows_legacy_waiver(lines: &[String], slug: &str) -> bool {
    static RE_WAIVE: OnceLock<Regex> = OnceLock::new();
    static RE_PH: OnceLock<Regex> = OnceLock::new();
    if slug >= SDD2_MOC { return false; }
    let Some(first) = lines.first() else { return false; };
    let Some(cap) = re_slot(&RE_WAIVE, r"<!--\s*doc-lint:\s*allow\s+R21\s*:\s*([^>]+?)\s*-->").captures(first) else { return false; };
    let reason = cap[1].trim();
    reason.chars().count() >= 8 && !re_slot(&RE_PH, r"(?i)^(?:tbd|todo|\.\.\.|n/a|-|—|<[^>]+>|\(trống\)|\(rỗng\))$").is_match(reason)
}

/// Validate Brief file content against R21 (callable from `doc_lint` and `state_cmd`).
pub fn check_brief_r21_lines(lines: &[String], path: &str, enforce_always: bool) -> Vec<(usize, String)> {
    static RE_SLUG: OnceLock<Regex> = OnceLock::new();
    static RE_ORIG: OnceLock<Regex> = OnceLock::new();
    static RE_SCOPE: OnceLock<Regex> = OnceLock::new();
    static RE_RISK: OnceLock<Regex> = OnceLock::new();
    static RE_QA: OnceLock<Regex> = OnceLock::new();
    let norm = lexical_abs_path(Path::new(path)).to_string_lossy().replace('\\', "/");
    if !enforce_always {
        let Some(cap) = re_slot(&RE_SLUG, r"(?:^|/)docs/tdq/brief/(\d{4}-\d{2}-\d{2}-\d{4})-[^/]+\.md$").captures(&norm) else { return Vec::new(); };
        let slug = cap.get(1).map(|m| m.as_str()).unwrap_or("");
        if slug < R21_MOC || r21_allows_legacy_waiver(lines, slug) { return Vec::new(); }
    }
    let skip = parse_interview_skip(&lines.join("\n"));
    let mut loi = Vec::new();
    if r21_concrete_items(r21_extract_section(lines, re_slot(&RE_ORIG, r"(?i)^#{2,3}\s+(?:nguyên\s+văn|original\s+request)\b"))).is_empty() { // i18n-allow
        loi.push((1, "brief missing concrete `## Nguyên văn` section".to_string())); // i18n-allow
    }
    if r21_concrete_items(r21_extract_section(lines, re_slot(&RE_SCOPE, r"(?i)^#{2,3}\s+(?:b3\b|phạm\s+vi\s+đã\s+chốt|hiểu\s+bài|hiểu\s*&\s*kiến\s+thức|settled\s+scope)"))).is_empty() { // i18n-allow
        loi.push((1, "brief missing concrete `### B3` or `### Phạm vi đã chốt` section".to_string())); // i18n-allow
    }
    let risks = r21_concrete_items(r21_extract_section(lines, re_slot(&RE_RISK, r"(?i)^#{2,3}\s+(?:giả\s+định\s*&\s*bẫy|assumptions?\s*&\s*traps?|pre-mortem)"))); // i18n-allow
    let min_risks = if skip.is_some() { 2 } else { 1 };
    if risks.len() < min_risks { loi.push((1, format!("brief requires `### Giả định & Bẫy` with >= {} concrete entry/entries", min_risks))); } // i18n-allow
    if skip.is_none() && !r21_concrete_items(r21_extract_section(lines, re_slot(&RE_QA, r"(?i)^#{2,3}\s+(?:hỏi\s+đáp|q&a)\b"))).iter().any(|ln| r21_is_substantive_qa(ln)) { // i18n-allow
        loi.push((1, "brief `## Hỏi đáp` must record >= 1 substantive Q&A decision (or a verified `<!-- interview-skip: ... -->` tag)".to_string())); // i18n-allow
    }
    loi
}

pub fn check_brief_r21_file(path: &Path, enforce_always: bool) -> Vec<String> {
    let Ok(raw) = fs::read_to_string(path) else {
        return vec![format!("brief unreadable: {}", path.display())];
    };
    let lines: Vec<String> = raw.lines().map(str::to_string).collect();
    let pstr = path.to_string_lossy();
    check_brief_r21_lines(&lines, &pstr, enforce_always).into_iter().map(|(ln, msg)| format!("{}:{}: [R21] {}", pstr, ln, msg)).collect()
}

pub(super) fn rule_r21(doc: &Doc, out: &mut Vec<String>) {
    static RE_BRIEF: OnceLock<Regex> = OnceLock::new();
    let findings = check_brief_r21_lines(&doc.lines, &doc.path, false);
    let norm = lexical_abs_path(Path::new(&doc.path)).to_string_lossy().replace('\\', "/");
    if !findings.is_empty() || re_slot(&RE_BRIEF, r"(?:^|/)docs/tdq/brief/\d{4}-\d{2}-\d{2}-\d{4}-[^/]+\.md$").is_match(&norm) {
        log_msg(&format!("R21 {} -> {} finding(s)", file_name_str(Path::new(&doc.path)), findings.len()));
    }
    for (ln, msg) in findings {
        out.push(format!("{}:{}: [R21] {}", doc.path, ln, msg));
    }
}

fn resolve_spec_brief_path(spec_lines: &[String], file_path: &str) -> PathBuf {
    static RE_BRIEF_HDR: OnceLock<Regex> = OnceLock::new();
    let spec_abs = lexical_abs_path(Path::new(file_path));
    let spec_dir = spec_abs.parent().unwrap_or_else(|| Path::new("."));
    let proj_root = spec_dir.parent().and_then(Path::parent).and_then(Path::parent);
    let brief_re = re_slot(&RE_BRIEF_HDR, r"Brief:\s*([^\s·|]+)");
    spec_lines.iter().take(15).find_map(|ln| {
        let raw = brief_re.captures(ln)?.get(1)?.as_str().trim_matches(|c: char| matches!(c, '`' | '*' | '_'));
        let cand = spec_dir.join(raw);
        if cand.is_file() { return Some(cand); }
        if let Some(alt) = proj_root.map(|r| r.join(raw)).filter(|p| p.is_file()) { return Some(alt); }
        Some(cand)
    }).unwrap_or_else(|| spec_dir.join("..").join("brief").join(file_name_str(Path::new(file_path))))
}

fn r19_crosscheck_brief_interview(row_idx: usize, cells: &[String], spec_lines: &[String], file_path: &str, loi: &mut Vec<(usize, String)>) {
    static RE_SPEC_SLUG: OnceLock<Regex> = OnceLock::new();
    if file_path.is_empty() || cells.len() < 2 { return; }
    let norm = lexical_abs_path(Path::new(file_path)).to_string_lossy().replace('\\', "/");
    let Some(cap) = re_slot(&RE_SPEC_SLUG, r"(?:^|/)docs/tdq/spec/(\d{4}-\d{2}-\d{2}-\d{4})-[^/]+\.md$").captures(&norm) else { return; };
    if cap.get(1).map(|m| m.as_str()).unwrap_or("") < R21_MOC { return; }
    let status = cells[1].trim_matches(|c: char| matches!(c, '`' | '*' | ' ')).to_uppercase();
    if status != "CÓ" && status != "YES" { return; } // i18n-allow
    let brief_path = resolve_spec_brief_path(spec_lines, file_path);
    let Ok(raw) = fs::read_to_string(&brief_path) else {
        let kind = if !brief_path.is_file() { "not found" } else { "unreadable" };
        loi.push((row_idx + 1, format!("§1b claims `Interview | CÓ` but linked Brief {}: {}", kind, brief_path.display()))); // i18n-allow
        return;
    };
    if parse_interview_skip(&raw).is_some() {
        loi.push((row_idx + 1, "§1b claims `Interview | CÓ` but linked Brief carries `interview-skip`".to_string())); // i18n-allow
        return;
    }
    let blines: Vec<String> = raw.lines().map(str::to_string).collect();
    if !check_brief_r21_lines(&blines, &brief_path.to_string_lossy(), true).is_empty() {
        loi.push((row_idx + 1, "§1b claims `Interview | CÓ` but linked Brief fails R21 substantive Q&A checks".to_string())); // i18n-allow
    }
}
