//! Core markdown skill/doc rules (R1..R7, R9, R11, R12, R13, R17).

use super::{
    file_name_str, find_with_bounds, is_word_char, lexical_abs_path, log_msg, parent_dir_name,
    prev_char, re_allow, re_bullet, re_heading, re_html_comment, re_inline_code, re_slot, re_step,
    report, skill_line_limit, Doc, MAX_LINES_ANY, MAX_SENTENCE_WORDS, NEEDS_TEMPLATE, R11_MOC,
    STEP_HEADINGS, STRICT_HEADINGS, TOKEN_CAP, VAGUE_R4,
};
use regex::Regex;
use sha2::{Digest, Sha256};
use std::collections::HashSet;
use std::env;
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;

fn split_sentences_r5(text: &str) -> Vec<&str> {
    let mut parts = Vec::new();
    let mut start = 0usize;
    let chars: Vec<(usize, char)> = text.char_indices().collect();
    let mut i = 0usize;
    while i < chars.len() {
        let (idx, ch) = chars[i];
        let is_sep = (ch == '·' || ch == ';')
            || (matches!(ch, '.' | '!' | '?' | '…') && chars.get(i + 1).is_some_and(|(_, n)| n.is_whitespace()));
        if is_sep {
            let mut left = if ch == '·' || ch == ';' { idx } else { idx + ch.len_utf8() };
            if ch == '·' || ch == ';' {
                while left > start && text[start..left].chars().next_back().is_some_and(char::is_whitespace) {
                    left -= text[start..left].chars().next_back().unwrap().len_utf8();
                }
            }
            parts.push(&text[start..left]);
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
        parts.push(&text[start..]);
    }
    parts
}

pub(super) fn rule_r1(doc: &Doc, out: &mut Vec<String>) {
    let step_re = re_step();
    for (title, start, end) in doc.sections() {
        if !STEP_HEADINGS.iter().any(|k| title.contains(k)) {
            continue;
        }
        let mut expected = 1usize;
        for i in start..end {
            if doc.in_fence[i] { continue; }
            let Some(cap) = step_re.captures(&doc.lines[i]) else { continue; };
            let Ok(got) = cap[1].parse::<usize>() else { continue; };
            if got != expected {
                report(out, doc, i, "R1", &format!("step numbered {}, expected {}", got, expected));
                expected = got;
            }
            expected += 1;
        }
    }
}

pub(super) fn rule_r2(doc: &Doc, out: &mut Vec<String>) {
    let inline_re = re_inline_code();
    for (i, line) in doc.lines.iter().enumerate() {
        if doc.in_fence[i] || line.trim_start().starts_with('|') {
            continue;
        }
        let stripped = inline_re.replace_all(line, "");
        if stripped.contains("python3") || stripped.contains("py -3") || stripped.contains("tdq_state.py") {
            report(
                out,
                doc,
                i,
                "R2",
                "command outside a ``` block / inline code / table → cannot be copied",
            );
        }
    }
}

pub(super) fn rule_r3(doc: &Doc, out: &mut Vec<String>) {
    if file_name_str(Path::new(&doc.path)) != "SKILL.md" {
        return;
    }
    let text = doc.lines.join("\n");
    for (en, vi) in [("Done when:", "Xong khi:"), ("Next step:", "Bước kế tiếp:")] {
        if !text.contains(en) && !text.contains(vi) {
            out.push(format!("{}:1: [R3] missing the marker `{}`", doc.path, en));
        }
    }
}

pub(super) fn rule_r4(doc: &Doc, out: &mut Vec<String>) {
    let mut strict = HashSet::new();
    for (title, start, end) in doc.sections() {
        if STRICT_HEADINGS.iter().any(|k| title.contains(k)) {
            strict.extend(start..end);
        }
    }
    for (i, line) in doc.lines.iter().enumerate() {
        if !strict.contains(&i) || doc.in_fence[i] {
            continue;
        }
        let low = line.to_lowercase();
        let Some(hit) = VAGUE_R4.iter().find(|w| low.contains(**w)) else { continue; };
        let end_win = (i + 4).min(doc.lines.len());
        if doc.lines[i..end_win].iter().any(|x| x.trim_start().starts_with('|') || x.contains('→')) {
            continue;
        }
        report(out, doc, i, "R4", &format!("vague word \"{}\" — state the concrete condition", hit));
    }
}

fn flush_r5(doc: &Doc, buf: &mut Vec<String>, start: &mut Option<usize>, out: &mut Vec<String>) {
    if let Some(st) = *start {
        if !buf.is_empty() {
            let joined = buf.join(" ");
            for sentence in split_sentences_r5(&joined) {
                let words = sentence.split_whitespace().count();
                if words > MAX_SENTENCE_WORDS {
                    report(out, doc, st, "R5", &format!("sentence of {} words (> {}) — split it", words, MAX_SENTENCE_WORDS));
                }
            }
        }
    }
    buf.clear();
    *start = None;
}

pub(super) fn rule_r5(doc: &Doc, out: &mut Vec<String>) {
    let (mut buf, mut start) = (Vec::new(), None);
    let (allow_re, bullet_re, step_re) = (re_allow(), re_bullet(), re_step());
    let (cmt_re, inline_re) = (re_html_comment(), re_inline_code());
    for (i, line) in doc.lines.iter().enumerate() {
        let text = line.trim();
        if doc.in_fence[i] || text.is_empty() || text.starts_with('|') || text.starts_with('#') || text.starts_with("```") || allow_re.is_match(line) {
            flush_r5(doc, &mut buf, &mut start, out);
            continue;
        }
        if bullet_re.is_match(line) || step_re.is_match(line) {
            flush_r5(doc, &mut buf, &mut start, out);
        }
        if start.is_none() {
            start = Some(i);
        }
        let no_cmt = cmt_re.replace_all(text, "");
        buf.push(inline_re.replace_all(&no_cmt, "").into_owned());
    }
    flush_r5(doc, &mut buf, &mut start, out);
}

pub(super) fn rule_r6(doc: &Doc, out: &mut Vec<String>) {
    let count = doc.lines.len();
    if count > MAX_LINES_ANY {
        out.push(format!("{}:1: [R6] {} lines > {}", doc.path, count, MAX_LINES_ANY));
    }
    let p = Path::new(&doc.path);
    if file_name_str(p) != "SKILL.md" {
        return;
    }
    let skill = parent_dir_name(p);
    if let Some(limit) = skill_line_limit(&skill) {
        if count > limit {
            out.push(format!("{}:1: [R6] {}: {} lines > the cap of {}", doc.path, skill, count, limit));
        }
    }
}

pub(super) fn rule_r7(doc: &Doc, out: &mut Vec<String>) {
    static RE: OnceLock<Regex> = OnceLock::new();
    let tmpl_re = re_slot(&RE, r"references/[^)\s]*template[^)\s]*\.md");
    let p = Path::new(&doc.path);
    if file_name_str(p) != "SKILL.md" {
        return;
    }
    if NEEDS_TEMPLATE.contains(&parent_dir_name(p).as_str()) && !tmpl_re.is_match(&doc.lines.join("\n")) {
        out.push(format!("{}:1: [R7] missing a link to references/*template*.md", doc.path));
    }
}

pub(super) fn rule_r9(doc: &Doc, out: &mut Vec<String>) {
    let abs = lexical_abs_path(Path::new(&doc.path));
    let name = file_name_str(&abs);
    let mark = format!("{}references{}rules{}", std::path::MAIN_SEPARATOR, std::path::MAIN_SEPARATOR, std::path::MAIN_SEPARATOR);
    if !matches!(name.as_str(), "soul.md" | "clean-code.md") && !abs.to_string_lossy().contains(&mark) {
        return;
    }
    let mut have = HashSet::new();
    let hd_re = re_heading();
    for (i, line) in doc.lines.iter().enumerate() {
        if !doc.in_fence[i] {
            if let Some(cap) = hd_re.captures(line).filter(|c| c[1].len() == 2) {
                have.insert(cap[2].trim().to_lowercase());
            }
        }
    }
    for (en, vi) in [("when it applies", "khi nào áp dụng"), ("what to do", "làm gì"), ("self-check", "tự kiểm")] {
        if !have.contains(en) && !have.contains(vi) {
            out.push(format!("{}:1: [R9] rule file missing the section `## {}` — the 3-section shape is mandatory (soul principle 3)", doc.path, en));
        }
    }
}

fn slug_before_r11(path: &str) -> bool {
    static RE: OnceLock<Regex> = OnceLock::new();
    let date_re = re_slot(&RE, r"^\d{4}-\d{2}-\d{2}$");
    let ten = file_name_str(Path::new(path));
    ten.len() >= 10 && ten.is_char_boundary(10) && date_re.is_match(&ten[..10]) && &ten[..10] < R11_MOC
}

pub(super) fn rule_r11(doc: &Doc, out: &mut Vec<String>) {
    static RE_TEST_PATH: OnceLock<Regex> = OnceLock::new();
    static RE_K_FLAG: OnceLock<Regex> = OnceLock::new();
    if parent_dir_name(&lexical_abs_path(Path::new(&doc.path))) != "spec" || slug_before_r11(&doc.path) {
        return;
    }
    let tp_re = re_slot(&RE_TEST_PATH, r"tests?/[\w./-]*test_[\w.-]+\.py");
    let kf_re = re_slot(&RE_K_FLAG, r"-k\s+\S");
    for (i, line) in doc.lines.iter().enumerate() {
        if doc.in_fence[i] || doc.allowed(i, "R11") { continue; }
        if tp_re.is_match(line) {
            report(out, doc, i, "R11", "the spec carries a test file path — move it to the plan, a spec holds PASS conditions only");
            continue;
        }
        if find_with_bounds(kf_re, line, |s, start, _| !prev_char(s, start).is_some_and(|c| is_word_char(c) || c == '-')).is_some() {
            report(out, doc, i, "R11", "the spec carries the test selection flag `-k` — move it to the plan, a spec holds PASS conditions only");
        }
    }
}

fn has_vi_diacritic(s: &str) -> bool {
    const VI_DAU: &str = "àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ";
    s.chars().any(|c| VI_DAU.contains(c.to_lowercase().next().unwrap_or(c)))
}

fn r12_prose_kind(line: &str) -> Option<bool> {
    static RE_INLINE: OnceLock<Regex> = OnceLock::new();
    static RE_TU: OnceLock<Regex> = OnceLock::new();
    static RE_NUM_LIST: OnceLock<Regex> = OnceLock::new();
    let inline_re = re_slot(&RE_INLINE, r"`[^`]*`|https?://\S+|\[[^\]]*\]\([^)]*\)");
    let tu_re = re_slot(&RE_TU, r"[A-Za-z\u{00C0}-\u{1EF9}][A-Za-z\u{00C0}-\u{1EF9}'\u{2019}-]*");
    let text = inline_re.replace_all(line, " ");
    let stripped = text.trim();
    if matches!(stripped.chars().next(), Some('|' | '>' | '#' | '-' | '*'))
        || stripped.starts_with("<!--")
        || re_slot(&RE_NUM_LIST, r"^\d+\.\s").is_match(stripped)
        || tu_re.find_iter(&text).count() < 6
    {
        return None;
    }
    Some(has_vi_diacritic(&text))
}

fn doc_lang_for(path: &str) -> String {
    let mut cur = match env::var("TDQ_PROJECT_DIR") {
        Ok(v) if !v.trim().is_empty() => lexical_abs_path(Path::new(v.trim())),
        _ => {
            let abs = lexical_abs_path(Path::new(path));
            abs.parent().map(Path::to_path_buf).unwrap_or(abs)
        }
    };
    loop {
        let state = cur.join("docs").join("tdq").join("state.json");
        if state.is_file() {
            let lang = fs::read_to_string(&state)
                .ok()
                .and_then(|raw| serde_json::from_str::<serde_json::Value>(&raw).ok())
                .and_then(|val| val.get("doc_lang").and_then(|v| v.as_str()).map(str::to_string))
                .map(|s| s.trim().to_lowercase())
                .filter(|s| !s.is_empty());
            return lang.unwrap_or_else(|| "vi".to_string());
        }
        if !cur.pop() {
            return "vi".to_string();
        }
    }
}

pub(super) fn rule_r12(doc: &Doc, out: &mut Vec<String>) {
    if doc_lang_for(&doc.path) != "vi" {
        return;
    }
    let (mut dau, mut dai) = (None::<usize>, 0usize);
    for i in 0..=doc.lines.len() {
        let co_dau = if i >= doc.lines.len() || doc.in_fence[i] { None } else { r12_prose_kind(&doc.lines[i]) };
        if co_dau == Some(false) {
            dau.get_or_insert(i);
            dai += 1;
            continue;
        }
        if let Some(d) = dau.filter(|&d| dai >= 3 && !doc.allowed(d, "R12")) {
            out.push(format!("{}:{}: [R12] paragraph with no Vietnamese diacritic ({} lines) — a file produced for the user must be written in Vietnamese", doc.path, d + 1, dai));
        }
        dau = None;
        dai = 0;
    }
}

fn resolve_token_lock_path(goc: &Path) -> Option<PathBuf> {
    let direct = goc.join("docs").join("tdq").join("token-budget.json");
    if direct.is_file() {
        return Some(direct);
    }
    let bundled = goc.join("scripts").join("defaults").join("token-budget.json");
    bundled.is_file().then_some(bundled)
}

fn collect_skill_ref_files(goc: &Path) -> Vec<String> {
    let Ok(entries) = fs::read_dir(goc.join("skills")) else { return Vec::new(); };
    let mut out = Vec::new();
    for entry in entries.flatten() {
        let refs_dir = entry.path().join("references");
        if !refs_dir.is_dir() { continue; }
        let mut stack = vec![refs_dir];
        while let Some(dir) = stack.pop() {
            let Ok(rd) = fs::read_dir(&dir) else { continue };
            for p in rd.flatten().map(|s| s.path()) {
                if p.is_dir() { stack.push(p); }
                else if p.is_file() && p.extension().and_then(|e| e.to_str()) == Some("md") {
                    if let Ok(rel) = p.strip_prefix(goc) {
                        out.push(rel.to_string_lossy().replace('\\', "/"));
                    }
                }
            }
        }
    }
    out.sort();
    out
}

fn resolve_r13_goc(paths: &[String], fallback_root: &Path) -> Option<PathBuf> {
    let sep = std::path::MAIN_SEPARATOR;
    let moc = format!("{}skills{}", sep, sep);
    let first = paths.iter().map(|p| lexical_abs_path(Path::new(p)).to_string_lossy().into_owned()).find(|abs| abs.contains(&moc))?;
    let idx = first.find(&moc)?;
    Some(if idx == 0 { fallback_root.to_path_buf() } else { PathBuf::from(&first[..idx]) })
}

pub(super) fn check_token_budget_r13(paths: &[String], fallback_root: &Path) -> Vec<String> {
    let Some(goc) = resolve_r13_goc(paths, fallback_root) else { return Vec::new(); };
    let Some(lock_path) = resolve_token_lock_path(&goc) else { return Vec::new(); };
    let lock_map = fs::read_to_string(&lock_path)
        .ok()
        .and_then(|s| serde_json::from_str::<serde_json::Value>(&s).ok())
        .and_then(|v| v.as_object().cloned())
        .unwrap_or_default();
    let sep_s = std::path::MAIN_SEPARATOR.to_string();
    let lock_rel = Path::new("docs").join("tdq").join("token-budget.json");
    let lock_disp = lock_rel.to_string_lossy();
    let mut findings = Vec::new();
    for rel in collect_skill_ref_files(&goc) {
        let Some(rec) = lock_map.get(&rel).and_then(|v| v.as_object()) else {
            findings.push(format!("{}:1: [R13] {}: no record in the token lock — run `token_budget.py`", lock_disp, rel));
            continue;
        };
        let Ok(raw) = fs::read_to_string(goc.join(rel.replace('/', &sep_s))) else { continue };
        let digest = format!("{:x}", Sha256::digest(raw.replace("\r\n", "\n").as_bytes()));
        if rec.get("sha256").and_then(|v| v.as_str()) != Some(digest.as_str()) {
            findings.push(format!("{}:1: [R13] {}: the token measurement is stale (sha256 differs) — run `token_budget.py`", lock_disp, rel));
        } else if let Some(tokens) = rec.get("token").and_then(|v| v.as_u64()).filter(|&t| t > TOKEN_CAP) {
            findings.push(format!("{}:1: [R13] {}: {} tokens > the cap of {} — move the CONDITIONAL part to a sibling file, do not squeeze the law", lock_disp, rel, tokens, TOKEN_CAP));
        }
    }
    findings
}

fn r17_scope(path: &str) -> Option<(&'static str, Option<String>)> {
    static RE_SK: OnceLock<Regex> = OnceLock::new();
    static RE_RF: OnceLock<Regex> = OnceLock::new();
    static RE_RL: OnceLock<Regex> = OnceLock::new();
    let norm = lexical_abs_path(Path::new(path)).to_string_lossy().replace('\\', "/");
    if let Some(cap) = re_slot(&RE_SK, r"(?:^|/)skills/([^/]+)/SKILL\.md$").captures(&norm) {
        return Some(("skill", Some(cap[1].to_string())));
    }
    if let Some(cap) = re_slot(&RE_RF, r"(?:^|/)skills/([^/]+)/(?:.+/)?references/.+\.md$").captures(&norm) {
        return Some(("reference", Some(cap[1].to_string())));
    }
    if re_slot(&RE_RL, r"(?:^|/)rules/[^/]+\.md$").is_match(&norm) && !norm.contains("/references/rules/") {
        return Some(("rule", None));
    }
    None
}

fn r17_has_positive_ask_question(line: &str) -> bool {
    static RE_AQ: OnceLock<Regex> = OnceLock::new();
    static RE_SP: OnceLock<Regex> = OnceLock::new();
    static RE_NEG: OnceLock<Regex> = OnceLock::new();
    static RE_PNEG: OnceLock<Regex> = OnceLock::new();
    let aq_re = re_slot(&RE_AQ, r"\bask_question\b");
    if !aq_re.is_match(line) {
        return false;
    }
    let neg_re = re_slot(&RE_NEG, r"(?i)(?:\b(?:never|do\s+not|don't|cannot|can't|ban(?:ned)?|forbid(?:s|den)?|prohibit(?:s|ed)?|avoid|without|zero|0|no|disabl(?:e|es|ed)|den(?:y|ies|ied)|block(?:s|ed)?)\b|instead\s+of|rather\s+than)[^;\n]{0,55}\bask_question\b");
    let pneg_re = re_slot(&RE_PNEG, r"(?i)\bask_question\b[^;\n]{0,45}\b(?:disabled|banned|blocked|denied|forbidden|hard-blocked|hard-denied)\b");
    re_slot(&RE_SP, r";\s*|[.!?](?:\s+|$)")
        .split(line)
        .any(|c| aq_re.is_match(c) && !neg_re.is_match(c) && !pneg_re.is_match(c))
}

pub(super) fn rule_r17(doc: &Doc, out: &mut Vec<String>) {
    static RE_LEG: OnceLock<Regex> = OnceLock::new();
    static RE_PRES: OnceLock<Regex> = OnceLock::new();
    static RE_CHAT: OnceLock<Regex> = OnceLock::new();
    let Some((kind, skill_name)) = r17_scope(&doc.path) else { return; };
    let sname = skill_name.as_deref().unwrap_or("");
    let leg_re = re_slot(&RE_LEG, r"\bAskUserQuestion\b");
    let mut findings = Vec::new();
    for (idx, line) in doc.lines.iter().enumerate() {
        if doc.in_fence[idx] { continue; }
        if leg_re.is_match(line) {
            report(&mut findings, doc, idx, "R17", "legacy `AskUserQuestion` is banned — use plain chat turn only");
        } else if r17_has_positive_ask_question(line) {
            report(&mut findings, doc, idx, "R17", "`ask_question` UI is disabled — use plain chat turn (never instruct calling `ask_question`)");
        }
    }
    let allowed_first = doc.lines.first().is_some_and(|l| re_allow().captures(l).is_some_and(|c| c.get(1).is_some_and(|m| m.as_str() == "R17")));
    if kind == "skill" && matches!(sname, "tdq-spec" | "tdq-plan" | "tdq-qc-report") && !allowed_first {
        let prose = doc.lines.iter().enumerate().filter(|(i, _)| !doc.in_fence[*i]).map(|(_, l)| l.as_str()).collect::<Vec<_>>().join("\n");
        let pres = re_slot(&RE_PRES, r"(?i)\b(?:present|post|show|print|output)\b[^\n]{0,80}\b(?:summary|links?|clickable)\b").is_match(&prose);
        let chat = re_slot(&RE_CHAT, r"(?i)\b(?:plain\s+chat(?:\s+turn)?|in\s+chat|chat\s+turn|chat\s+reply|reply\s+in\s+chat|user(?:'s)?\s+reply)\b").is_match(&prose);
        if !(pres && chat) {
            findings.push(format!("{}:1: [R17] {}/SKILL.md must instruct presenting summary/clickable links in a plain chat turn for approval", doc.path, sname));
        }
    }
    log_msg(&format!("R17 {} → {} finding(s)", file_name_str(Path::new(&doc.path)), findings.len()));
    out.extend(findings);
}
