//! Rust CLI implementation for `tdq lint` (`doc_lint.py`) enforcing R1-R19.

use crate::cli::passthrough::script_for_group;
use crate::cli::DELEGATE_EXIT;
use crate::storage::now_iso_utc;
use regex::Regex;
use sha2::{Digest, Sha256};
use std::collections::{BTreeSet, HashMap, HashSet};
use std::env;
use std::fs;
use std::path::{Component, Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::OnceLock;

const EXIT_SYNTAX: i32 = 2;
const MAX_LINES_ANY: usize = 500;
const MAX_SENTENCE_WORDS: usize = 40;
const TOKEN_CAP: u64 = 3500;
const R11_MOC: &str = "2026-08-19";
const R14_MOC: &str = "2026-10-03-0732";
const R15_MOC: &str = "2026-11-20";
const R16_MOC: &str = "2026-11-21-1819";
const R18_MOC: &str = "2026-11-30-1607";
const R19_MOC: &str = "2026-12-01-1546";
const OPT_V242_MOC: &str = "2026-12-08-2113";
#[allow(dead_code)]
pub(crate) const SDD2_MOC: &str = "2026-12-14-0000";
#[allow(dead_code)]
pub(crate) const R20_JARVIS_MOC: &str = "2026-12-12";
const SOFTWARE_R20_DOMAINS: &[&str] = &["code-build", "devops", "ai-ml", "hardware-iot"];
const NON_CODE_STAT_DOMAINS: &[&str] = &[
    "data-analytics", "finance-quant", "ai-ml", "deep-research", "security",
];
const R14_EXEMPT_STAT_DOMAINS: &[&str] = &[
    "data-analytics", "finance-quant", "designer", "deep-research",
];
const PRODUCT_UI_R19_DOMAINS: &[&str] = &["code-build", "designer", "hardware-iot", "ai-ml"];
const R10_DOMAIN_2B_KEYS: &[&str] = &[
    "pipeline", "dataset", "strategy", "ui states", "components", "outline", "data model",
];
const R18_STAT_CALL_NAMES: &[&str] = &[
    "p_value", "p_adj", "sharpe_ratio", "sortino_ratio", "max_drawdown", "cagr", "var_95", "ci_95",
];
const R19_PLACEHOLDER_REASONS: &[&str] = &[
    "", "-", "\u{2014}", "\u{2013}", "...", "\u{2026}", "tbd", "todo", "n/a", "none",
];
const R19_EMPTY_7_MARKERS: &[&str] = &[
    "",
    "-",
    "\u{2014}",
    "\u{2013}",
    "không",
    "không có",
    "không có câu hỏi còn mở",
    "không còn câu hỏi mở",
    "rỗng",
    "none",
    "n/a",
    "empty",
    "no open questions",
];
const CLI_DOC_SCENARIO_MAX_LINES: usize = 40;
const CONTRACT_SCAN: usize = 8;

const CONTRACT_FIELDS: &[&str] = &["Để", "Ra", "Kiểm", "Không dùng cho"];
const CLOSED_REASONS: &[&str] = &[
    "khác lĩnh vực",
    "spec §3 đã chọn cách khác tốt hơn",
    "thiếu quyền/công cụ",
    "user đã cấm",
    "different domain",
    "duplicate capability",
    "too heavy",
    "not installed",
];
const NEEDS_TEMPLATE: &[&str] = &["tdq-spec", "tdq-plan", "tdq-qc-report"];
const VAGUE_R4: &[&str] = &[
    "nếu cần",
    "tùy ý",
    "tuỳ ý",
    "nên cân nhắc",
    "linh hoạt",
    "tự quyết",
];
const STEP_HEADINGS: &[&str] = &["các bước", "steps"];
const STRICT_HEADINGS: &[&str] = &["các bước", "steps", "phần ", "luật", "giao thức"];
const EXT_CODE: &[&str] = &[
    ".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".c", ".cpp", ".cs", ".rb", ".php",
    ".java", ".sh", ".sql", ".html", ".css", ".svelte", ".vue", ".kt", ".swift",
];
const EXT_CONFIG: &[&str] = &[".json", ".yaml", ".yml", ".toml", ".ini", ".cfg"];
const BANNED_PLACEHOLDERS: &[&str] = &[
    "tbd",
    "todo",
    "handle edge cases",
    "appropriate validation",
    "xử lý các edge case",
    "thêm validation phù hợp",
    "cập nhật các file liên quan",
    "viết test cho các hàm trên",
    "tối ưu nếu cần",
];
const R18_VAGUE_PHRASES: &[&str] = &[
    "còn vài lỗi",
    "được cải thiện tốt hơn",
    "nhiều vấn đề liên quan",
    "đã xử lý xong các lỗi",
    "cải thiện hiệu năng chung",
    "fixed some issues",
    "improved various things",
    "several related issues",
];

fn re_slot(slot: &'static OnceLock<Regex>, pattern: &str) -> &'static Regex {
    slot.get_or_init(|| Regex::new(pattern).expect("valid static regex"))
}

fn log_msg(message: &str) {
    if env::var("TDQ_LOG").as_deref() != Ok("0") {
        let stamp = now_iso_utc();
        let clean = stamp.strip_suffix('Z').unwrap_or(&stamp);
        eprintln!("[{}] doc_lint: {}", clean, message);
    }
}

fn is_word_char(ch: char) -> bool {
    ch.is_alphanumeric() || ch == '_'
}

fn prev_char(s: &str, idx: usize) -> Option<char> {
    s[..idx].chars().next_back()
}

fn next_char(s: &str, idx: usize) -> Option<char> {
    s[idx..].chars().next()
}

fn find_with_bounds<'a, F>(re: &Regex, text: &'a str, pred: F) -> Option<regex::Match<'a>>
where
    F: Fn(&str, usize, usize) -> bool,
{
    let mut pos = 0usize;
    while pos <= text.len() {
        let m = re.find_at(text, pos)?;
        if pred(text, m.start(), m.end()) {
            return Some(m);
        }
        let step = next_char(text, m.start()).map_or(1, char::len_utf8);
        pos = m.start() + step;
    }
    None
}

fn lexical_abs_path(raw: &Path) -> PathBuf {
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
            other => out.push(other.as_os_str()),
        }
    }
    out
}

fn parent_dir_name(p: &Path) -> String {
    p.parent()
        .and_then(|d| d.file_name())
        .and_then(|n| n.to_str())
        .unwrap_or("")
        .to_string()
}

fn file_name_str(p: &Path) -> String {
    p.file_name()
        .and_then(|n| n.to_str())
        .unwrap_or("")
        .to_string()
}

fn skill_line_limit(skill: &str) -> Option<usize> {
    match skill {
        "tdq-intake" => Some(148),
        "tdq-spec" => Some(100),
        "tdq-plan" => Some(132),
        "tdq-build" => Some(174),
        "tdq-status" => Some(60),
        "tdq-setup" => Some(132),
        "tdq-conventions" => Some(209),
        "tdq-check-status" => Some(80),
        "tdq-lean" => Some(80),
        "tdq-browser-research" => Some(60),
        "tdq-browser-test" => Some(85),
        "tdq-deep" => Some(100),
        "tdq-qc-report" => Some(100),
        _ => None,
    }
}

fn re_heading() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"^(#+)\s+(.*)$")
}

fn re_step() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"^(\d+)\.\s+\S")
}

fn re_fence() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"^\s*```")
}

fn re_allow() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"<!--\s*doc-lint:\s*allow\s+(R\d+)[^>]*-->")
}

fn re_inline_code() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"`[^`]*`")
}

fn re_html_comment() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"(?s)<!--.*?-->")
}

fn re_bullet() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"^\s*[-*]\s+\S")
}

struct Doc {
    path: String,
    lines: Vec<String>,
    in_fence: Vec<bool>,
}

impl Doc {
    fn from_text(path: String, content: &str) -> Self {
        let lines: Vec<String> = content.lines().map(str::to_string).collect();
        let mut in_fence = Vec::with_capacity(lines.len());
        let mut fenced = false;
        let fence_re = re_fence();
        for line in &lines {
            if fence_re.is_match(line) {
                fenced = !fenced;
                in_fence.push(true);
            } else {
                in_fence.push(fenced);
            }
        }
        Self {
            path,
            lines,
            in_fence,
        }
    }

    fn load(path: &str) -> Result<Self, String> {
        let text = fs::read_to_string(path).map_err(|e| format!("cannot read {}: {}", path, e))?;
        Ok(Self::from_text(path.to_string(), &text))
    }

    fn allowed(&self, index: usize, rule: &str) -> bool {
        if index == 0 {
            return false;
        }
        re_allow()
            .captures(&self.lines[index - 1])
            .is_some_and(|cap| cap.get(1).is_some_and(|m| m.as_str() == rule))
    }

    fn sections(&self) -> Vec<(String, usize, usize)> {
        let mut heads = Vec::new();
        let hd_re = re_heading();
        for (i, line) in self.lines.iter().enumerate() {
            if self.in_fence[i] {
                continue;
            }
            if let Some(cap) = hd_re.captures(line) {
                let level = cap[1].len();
                let title = cap[2].trim().to_lowercase();
                heads.push((level, title, i));
            }
        }
        let mut out = Vec::with_capacity(heads.len());
        for (pos, (level, title, start)) in heads.iter().enumerate() {
            let mut end = self.lines.len();
            for (next_lvl, _, next_start) in heads.iter().skip(pos + 1) {
                if next_lvl <= level {
                    end = *next_start;
                    break;
                }
            }
            out.push((title.clone(), *start, end));
        }
        out
    }
}

fn report(out: &mut Vec<String>, doc: &Doc, index: usize, rule: &str, msg: &str) {
    if !doc.allowed(index, rule) {
        out.push(format!("{}:{}: [{}] {}", doc.path, index + 1, rule, msg));
    }
}

fn split_sentences_r5(text: &str) -> Vec<&str> {
    let mut parts = Vec::new();
    let mut start = 0usize;
    let chars: Vec<(usize, char)> = text.char_indices().collect();
    let mut i = 0usize;
    while i < chars.len() {
        let (idx, ch) = chars[i];
        if (ch == '·' || ch == ';')
            || (matches!(ch, '.' | '!' | '?' | '…')
                && chars.get(i + 1).is_some_and(|(_, n)| n.is_whitespace()))
        {
            if ch == '·' || ch == ';' {
                let mut left = idx;
                while left > start
                    && text[start..left]
                        .chars()
                        .next_back()
                        .is_some_and(char::is_whitespace)
                {
                    let c = text[start..left].chars().next_back().unwrap();
                    left -= c.len_utf8();
                }
                parts.push(&text[start..left]);
                i += 1;
                while i < chars.len() && chars[i].1.is_whitespace() {
                    i += 1;
                }
                start = chars.get(i).map_or(text.len(), |(p, _)| *p);
                continue;
            }
            let end_punct = idx + ch.len_utf8();
            parts.push(&text[start..end_punct]);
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

fn rule_r1(doc: &Doc, out: &mut Vec<String>) {
    let step_re = re_step();
    for (title, start, end) in doc.sections() {
        if !STEP_HEADINGS.iter().any(|k| title.contains(k)) {
            continue;
        }
        let mut expected = 1usize;
        for i in start..end {
            if doc.in_fence[i] {
                continue;
            }
            let Some(cap) = step_re.captures(&doc.lines[i]) else {
                continue;
            };
            let Ok(got) = cap[1].parse::<usize>() else {
                continue;
            };
            if got != expected {
                let msg = format!("step numbered {}, expected {}", got, expected);
                report(out, doc, i, "R1", &msg);
                expected = got;
            }
            expected += 1;
        }
    }
}

fn rule_r2(doc: &Doc, out: &mut Vec<String>) {
    let inline_re = re_inline_code();
    for (i, line) in doc.lines.iter().enumerate() {
        if doc.in_fence[i] {
            continue;
        }
        let stripped = inline_re.replace_all(line, "");
        if !stripped.contains("python3")
            && !stripped.contains("py -3")
            && !stripped.contains("tdq_state.py")
        {
            continue;
        }
        if line.trim_start().starts_with('|') {
            continue;
        }
        report(
            out,
            doc,
            i,
            "R2",
            "command outside a ``` block / inline code / table → cannot be copied",
        );
    }
}

fn rule_r3(doc: &Doc, out: &mut Vec<String>) {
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

fn rule_r4(doc: &Doc, out: &mut Vec<String>) {
    let mut strict = HashSet::new();
    for (title, start, end) in doc.sections() {
        if STRICT_HEADINGS.iter().any(|k| title.contains(k)) {
            for idx in start..end {
                strict.insert(idx);
            }
        }
    }
    for (i, line) in doc.lines.iter().enumerate() {
        if !strict.contains(&i) || doc.in_fence[i] {
            continue;
        }
        let low = line.to_lowercase();
        let Some(hit) = VAGUE_R4.iter().find(|w| low.contains(**w)) else {
            continue;
        };
        let end_win = (i + 4).min(doc.lines.len());
        if doc.lines[i..end_win]
            .iter()
            .any(|x| x.trim_start().starts_with('|') || x.contains('→'))
        {
            continue;
        }
        let msg = format!("vague word \"{}\" — state the concrete condition", hit);
        report(out, doc, i, "R4", &msg);
    }
}

fn flush_r5(doc: &Doc, buf: &mut Vec<String>, start: &mut Option<usize>, out: &mut Vec<String>) {
    if let Some(st) = *start {
        if !buf.is_empty() {
            let joined = buf.join(" ");
            for sentence in split_sentences_r5(&joined) {
                let words = sentence.split_whitespace().count();
                if words > MAX_SENTENCE_WORDS {
                    let msg = format!(
                        "sentence of {} words (> {}) — split it",
                        words, MAX_SENTENCE_WORDS
                    );
                    report(out, doc, st, "R5", &msg);
                }
            }
        }
    }
    buf.clear();
    *start = None;
}

fn rule_r5(doc: &Doc, out: &mut Vec<String>) {
    let (mut buf, mut start) = (Vec::new(), None);
    let (allow_re, bullet_re, step_re) = (re_allow(), re_bullet(), re_step());
    let (cmt_re, inline_re) = (re_html_comment(), re_inline_code());
    for (i, line) in doc.lines.iter().enumerate() {
        let text = line.trim();
        if doc.in_fence[i]
            || text.is_empty()
            || text.starts_with('|')
            || text.starts_with('#')
            || text.starts_with("```")
            || allow_re.is_match(line)
        {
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
        let cleaned = inline_re.replace_all(&no_cmt, "");
        buf.push(cleaned.into_owned());
    }
    flush_r5(doc, &mut buf, &mut start, out);
}

fn rule_r6(doc: &Doc, out: &mut Vec<String>) {
    let count = doc.lines.len();
    if count > MAX_LINES_ANY {
        out.push(format!(
            "{}:1: [R6] {} lines > {}",
            doc.path, count, MAX_LINES_ANY
        ));
    }
    let p = Path::new(&doc.path);
    if file_name_str(p) != "SKILL.md" {
        return;
    }
    let skill = parent_dir_name(p);
    if let Some(limit) = skill_line_limit(&skill) {
        if count > limit {
            out.push(format!(
                "{}:1: [R6] {}: {} lines > the cap of {}",
                doc.path, skill, count, limit
            ));
        }
    }
}

fn rule_r7(doc: &Doc, out: &mut Vec<String>) {
    static RE: OnceLock<Regex> = OnceLock::new();
    let tmpl_re = re_slot(&RE, r"references/[^)\s]*template[^)\s]*\.md");
    let p = Path::new(&doc.path);
    if file_name_str(p) != "SKILL.md" {
        return;
    }
    let skill = parent_dir_name(p);
    if !NEEDS_TEMPLATE.contains(&skill.as_str()) {
        return;
    }
    if !tmpl_re.is_match(&doc.lines.join("\n")) {
        out.push(format!(
            "{}:1: [R7] missing a link to references/*template*.md",
            doc.path
        ));
    }
}

fn spec3b_rows(doc: &Doc) -> Option<Vec<(usize, Vec<String>)>> {
    let sec = doc
        .sections()
        .into_iter()
        .find(|(t, _, _)| t.replace(' ', "").starts_with("3b"));
    let (_, start, end) = sec?;
    let mut rows = Vec::new();
    for i in start..end {
        let line = doc.lines[i].trim();
        if doc.in_fence[i] || !line.starts_with('|') {
            continue;
        }
        let cells: Vec<String> = line
            .trim_matches('|')
            .split('|')
            .map(|c| c.trim().to_string())
            .collect();
        let vhdr = cells[2].replace('*', "").trim().to_lowercase();
        if cells.len() < 4
            || cells[0].chars().all(|c| matches!(c, '-' | ':' | ' '))
            || matches!(vhdr.as_str(), "phán quyết" | "verdict")
        {
            continue;
        }
        rows.push((i, cells));
    }
    Some(rows)
}

fn r8_compact_upper(decision: &str) -> String {
    decision
        .chars()
        .filter(|c| !c.is_whitespace())
        .collect::<String>()
        .to_uppercase()
}

fn r8_is_brief_summary(decision: &str, cells: &[String]) -> bool {
    static RE_BRIEF: OnceLock<Regex> = OnceLock::new();
    let row_text = cells.join(" ");
    if !re_slot(&RE_BRIEF, r"(?i)\bbrief\b").is_match(&row_text) {
        return false;
    }
    matches!(
        r8_compact_upper(decision).as_str(),
        "NỀN/KHÔNG" | "KHÔNG/NỀN" | "BACKGROUND/NO" | "NO/BACKGROUND" | "KHÔNG" | "NO"
    )
}

fn check_r8_row(doc: &Doc, idx: usize, cells: &[String], summary_used: &mut bool, out: &mut Vec<String>) {
    let decision = cells[2].replace('*', "");
    let dec = decision.trim();
    let mut bad_verdict = || {
        let msg = format!(
            "verdict \"{}\" — only DÙNG / KHÔNG / NỀN / USE / NO / BACKGROUND are accepted",
            dec
        );
        report(out, doc, idx, "R8", &msg);
    };
    if matches!(
        r8_compact_upper(dec).as_str(),
        "NỀN/KHÔNG" | "KHÔNG/NỀN" | "BACKGROUND/NO" | "NO/BACKGROUND"
    ) {
        if r8_is_brief_summary(dec, cells) && !*summary_used {
            *summary_used = true;
        } else {
            bad_verdict();
        }
        return;
    }
    if !matches!(dec, "DÙNG" | "KHÔNG" | "NỀN" | "USE" | "NO" | "BACKGROUND") {
        bad_verdict();
        return;
    }
    if matches!(dec, "KHÔNG" | "NO") {
        let reason = cells[3].trim().trim_matches('`').to_lowercase();
        if !CLOSED_REASONS.iter().any(|r| reason.starts_with(r)) {
            if r8_is_brief_summary(dec, cells) && !*summary_used {
                *summary_used = true;
            } else {
                report(out, doc, idx, "R8", "the rejection reason is not one of the 4 closed reasons");
            }
        }
    }
}

fn rule_r8(doc: &Doc, out: &mut Vec<String>) {
    if parent_dir_name(&lexical_abs_path(Path::new(&doc.path))) != "spec" {
        return;
    }
    let allow_re = re_allow();
    if doc.lines.iter().any(|l| {
        allow_re
            .captures(l)
            .is_some_and(|c| c.get(1).is_some_and(|m| m.as_str() == "R8"))
    }) {
        return;
    }
    let Some(rows) = spec3b_rows(doc) else {
        out.push(format!(
            "{}:1: [R8] spec missing the section `## 3b. Năng lực & công cụ`",
            doc.path
        ));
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

fn rule_r9(doc: &Doc, out: &mut Vec<String>) {
    let abs = lexical_abs_path(Path::new(&doc.path));
    let name = file_name_str(&abs);
    let mark = format!("{}references{}rules{}", std::path::MAIN_SEPARATOR, std::path::MAIN_SEPARATOR, std::path::MAIN_SEPARATOR);
    if !matches!(name.as_str(), "soul.md" | "clean-code.md")
        && !abs.to_string_lossy().contains(&mark)
    {
        return;
    }
    let mut have = HashSet::new();
    let hd_re = re_heading();
    for (i, line) in doc.lines.iter().enumerate() {
        if doc.in_fence[i] {
            continue;
        }
        if let Some(cap) = hd_re.captures(line) {
            if cap[1].len() == 2 {
                have.insert(cap[2].trim().to_lowercase());
            }
        }
    }
    for (en, vi) in [
        ("when it applies", "khi nào áp dụng"),
        ("what to do", "làm gì"),
        ("self-check", "tự kiểm"),
    ] {
        if !have.contains(en) && !have.contains(vi) {
            out.push(format!(
                "{}:1: [R9] rule file missing the section `## {}` — the 3-section shape is mandatory (soul principle 3)",
                doc.path, en
            ));
        }
    }
}

fn lane_of_spec(doc: &Doc) -> Option<String> {
    static RE: OnceLock<Regex> = OnceLock::new();
    let lane_re = re_slot(&RE, r"(?i)Lane:\s*(full|quick)");
    for line in doc.lines.iter().take(15) {
        if let Some(cap) = lane_re.captures(line) {
            return Some(cap[1].to_lowercase());
        }
    }
    None
}

fn doc_domain(lines: &[String], in_fence: Option<&[bool]>) -> Option<String> {
    static RE: OnceLock<Regex> = OnceLock::new();
    let dom_re = re_slot(
        &RE,
        r"(?i)(?:^|[\s·|*])Domain\*{0,2}\s*:\s*\*{0,2}`?([A-Za-z0-9][A-Za-z0-9_:-]*)`?",
    );
    let fence_re = re_fence();
    let mut fenced = false;
    for (i, line) in lines.iter().take(15).enumerate() {
        let is_f = if let Some(flags) = in_fence {
            flags.get(i).copied().unwrap_or(false)
        } else if fence_re.is_match(line) {
            fenced = !fenced;
            true
        } else {
            fenced
        };
        if is_f {
            continue;
        }
        if let Some(cap) = dom_re.captures(line) {
            let val = cap[1].trim().to_lowercase();
            return Some(if val == "research-rca" { "deep-research".to_string() } else { val });
        }
    }
    None
}

fn is_investigate_doc(lines: &[String], in_fence: Option<&[bool]>) -> bool {
    static RE: OnceLock<Regex> = OnceLock::new();
    let wk_re = re_slot(
        &RE,
        r"(?i)\bWork\s+kind\*{0,2}\s*:\s*\*{0,2}`?(build|investigate)\b",
    );
    let fence_re = re_fence();
    let mut fenced = false;
    for (i, line) in lines.iter().take(15).enumerate() {
        let is_f = if let Some(flags) = in_fence {
            flags.get(i).copied().unwrap_or(false)
        } else if fence_re.is_match(line) {
            fenced = !fenced;
            true
        } else {
            fenced
        };
        if is_f {
            continue;
        }
        if let Some(cap) = wk_re.captures(line) {
            return cap[1].eq_ignore_ascii_case("investigate");
        }
    }
    false
}

fn r10_non_software_2b_ok(doc: &Doc, start_idx: usize, title: &str) -> bool {
    if !(title.starts_with("2b.") || title.starts_with("2b ")) {
        return false;
    }
    if R10_DOMAIN_2B_KEYS.iter().any(|k| title.contains(k)) {
        return true;
    }
    let hd_re = re_heading();
    for i in (start_idx + 1)..doc.lines.len() {
        if doc.in_fence[i] {
            continue;
        }
        if hd_re.is_match(&doc.lines[i]) {
            break;
        }
        let s = doc.lines[i].trim();
        if s.starts_with('|') {
            let low = s.to_lowercase();
            if R10_DOMAIN_2B_KEYS.iter().any(|k| low.contains(k)) {
                return true;
            }
        }
    }
    false
}

fn rule_r10(doc: &Doc, out: &mut Vec<String>) {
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
    let dom = doc_domain(&doc.lines, Some(&doc.in_fence));
    let non_sw = dom.as_deref().is_some_and(|d| !SOFTWARE_R20_DOMAINS.contains(&d));
    let hd_re = re_heading();
    for (i, line) in doc.lines.iter().enumerate() {
        if doc.in_fence[i] { continue; }
        if let Some(cap) = hd_re.captures(line) {
            let h = cap[2].trim().to_lowercase();
            if h.starts_with("2b. ranh giới module")
                || h.starts_with("2b. module boundaries")
                || (non_sw && r10_non_software_2b_ok(doc, i, &h))
            {
                return;
            }
        }
    }
    out.push(format!(
        "{}:1: [R10] lane-full spec is missing the section `## 2b. Ranh giới module` — the plan has no cut line to split tasks",
        doc.path
    ));
}

fn slug_before_r11(path: &str) -> bool {
    static RE: OnceLock<Regex> = OnceLock::new();
    let date_re = re_slot(&RE, r"^\d{4}-\d{2}-\d{2}$");
    let ten = file_name_str(Path::new(path));
    if ten.len() >= 10 && ten.is_char_boundary(10) && date_re.is_match(&ten[..10]) {
        return &ten[..10] < R11_MOC;
    }
    false
}

fn rule_r11(doc: &Doc, out: &mut Vec<String>) {
    static RE_TEST_PATH: OnceLock<Regex> = OnceLock::new();
    static RE_K_FLAG: OnceLock<Regex> = OnceLock::new();
    if parent_dir_name(&lexical_abs_path(Path::new(&doc.path))) != "spec" {
        return;
    }
    if slug_before_r11(&doc.path) {
        return;
    }
    let tp_re = re_slot(&RE_TEST_PATH, r"tests?/[\w./-]*test_[\w.-]+\.py");
    let kf_re = re_slot(&RE_K_FLAG, r"-k\s+\S");
    for (i, line) in doc.lines.iter().enumerate() {
        if doc.in_fence[i] || doc.allowed(i, "R11") {
            continue;
        }
        if tp_re.is_match(line) {
            report(
                out,
                doc,
                i,
                "R11",
                "the spec carries a test file path — move it to the plan, a spec holds PASS conditions only",
            );
            continue;
        }
        let hit_k = find_with_bounds(kf_re, line, |s, start, _| {
            !prev_char(s, start).is_some_and(|c| is_word_char(c) || c == '-')
        });
        if hit_k.is_some() {
            report(
                out,
                doc,
                i,
                "R11",
                "the spec carries the test selection flag `-k` — move it to the plan, a spec holds PASS conditions only",
            );
        }
    }
}

fn has_vi_diacritic(s: &str) -> bool {
    const VI_DAU: &str =
        "àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ";
    s.chars()
        .any(|c| VI_DAU.contains(c.to_lowercase().next().unwrap_or(c)))
}

fn r12_prose_kind(line: &str) -> Option<bool> {
    static RE_INLINE: OnceLock<Regex> = OnceLock::new();
    static RE_TU: OnceLock<Regex> = OnceLock::new();
    static RE_NUM_LIST: OnceLock<Regex> = OnceLock::new();
    let inline_re = re_slot(&RE_INLINE, r"`[^`]*`|https?://\S+|\[[^\]]*\]\([^)]*\)");
    let tu_re = re_slot(
        &RE_TU,
        r"[A-Za-z\u{00C0}-\u{1EF9}][A-Za-z\u{00C0}-\u{1EF9}'\u{2019}-]*",
    );
    let num_re = re_slot(&RE_NUM_LIST, r"^\d+\.\s");
    let text = inline_re.replace_all(line, " ");
    let stripped = text.trim();
    if stripped.starts_with('|')
        || stripped.starts_with('>')
        || stripped.starts_with('#')
        || stripped.starts_with('-')
        || stripped.starts_with('*')
        || stripped.starts_with("<!--")
        || num_re.is_match(stripped)
    {
        return None;
    }
    if tu_re.find_iter(&text).count() < 6 {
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
            if let Ok(raw) = fs::read_to_string(&state) {
                if let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) {
                    if let Some(lang) = val.get("doc_lang").and_then(|v| v.as_str()) {
                        let t = lang.trim().to_lowercase();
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

fn rule_r12(doc: &Doc, out: &mut Vec<String>) {
    if doc_lang_for(&doc.path) != "vi" {
        return;
    }
    let mut dau: Option<usize> = None;
    let mut dai = 0usize;
    for i in 0..=doc.lines.len() {
        let co_dau = if i >= doc.lines.len() || doc.in_fence[i] {
            None
        } else {
            r12_prose_kind(&doc.lines[i])
        };
        if co_dau == Some(false) {
            if dau.is_none() {
                dau = Some(i);
            }
            dai += 1;
            continue;
        }
        if let Some(d) = dau {
            if dai >= 3 && !doc.allowed(d, "R12") {
                out.push(format!(
                    "{}:{}: [R12] paragraph with no Vietnamese diacritic ({} lines) — a file produced for the user must be written in Vietnamese",
                    doc.path,
                    d + 1,
                    dai
                ));
            }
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
    let bundled = goc
        .join("scripts")
        .join("defaults")
        .join("token-budget.json");
    if bundled.is_file() {
        return Some(bundled);
    }
    None
}

fn collect_skill_ref_files(goc: &Path) -> Vec<String> {
    let skills = goc.join("skills");
    let Ok(entries) = fs::read_dir(&skills) else {
        return Vec::new();
    };
    let mut out = Vec::new();
    for entry in entries.flatten() {
        let refs_dir = entry.path().join("references");
        if refs_dir.is_dir() {
            let mut stack = vec![refs_dir];
            while let Some(dir) = stack.pop() {
                let Ok(rd) = fs::read_dir(&dir) else { continue };
                for sub in rd.flatten() {
                    let p = sub.path();
                    if p.is_dir() {
                        stack.push(p);
                    } else if p.is_file() && p.extension().and_then(|e| e.to_str()) == Some("md") {
                        if let Ok(rel) = p.strip_prefix(goc) {
                            out.push(rel.to_string_lossy().replace('\\', "/"));
                        }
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
    let first = paths
        .iter()
        .map(|p| lexical_abs_path(Path::new(p)).to_string_lossy().into_owned())
        .find(|abs| abs.contains(&moc))?;
    let idx = first.find(&moc)?;
    Some(if idx == 0 {
        fallback_root.to_path_buf()
    } else {
        PathBuf::from(&first[..idx])
    })
}

fn check_token_budget_r13(paths: &[String], fallback_root: &Path) -> Vec<String> {
    let Some(goc) = resolve_r13_goc(paths, fallback_root) else {
        return Vec::new();
    };
    let Some(lock_path) = resolve_token_lock_path(&goc) else {
        return Vec::new();
    };
    let lock_map: serde_json::Map<String, serde_json::Value> = fs::read_to_string(&lock_path)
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

fn r14_num_bounds_ok(s: &str, start: usize, end: usize) -> bool {
    if prev_char(s, start).is_some_and(|c| is_word_char(c) || matches!(c, '.' | ',' | '§')) {
        return false;
    }
    for ch in s[end..].chars() {
        if ch.is_ascii_digit() {
            return false;
        }
        if !is_word_char(ch) && ch != '.' && ch != ',' {
            break;
        }
    }
    true
}

fn r14_unit_ok(s: &str, unit_end: usize) -> bool {
    !next_char(s, unit_end).is_some_and(is_word_char)
}

fn r14_match_cmp(cell: &str) -> bool {
    static RE_CMP: OnceLock<Regex> = OnceLock::new();
    let cmp_re = re_slot(
        &RE_CMP,
        r"(?i)(?:≤|≥|<=|>=|<|>|tối đa|tối thiểu|không quá|ít nhất)\s*~?\s*(\d+(?:[.,]\d+)*)",
    );
    for cap in cmp_re.captures_iter(cell) {
        let (full, num) = (cap.get(0).unwrap(), cap.get(1).unwrap());
        let pfx = full.as_str();
        if pfx.starts_with('>') && !pfx.starts_with(">=") {
            if prev_char(cell, full.start()).is_some_and(|c| c == '-' || c == '=') {
                continue;
            }
        } else if pfx.chars().next().is_some_and(is_word_char)
            && prev_char(cell, full.start()).is_some_and(is_word_char)
        {
            continue;
        }
        if r14_num_bounds_ok(cell, num.start(), num.end())
            && !matches!(num.as_str(), "0" | "1")
        {
            return true;
        }
    }
    false
}

fn r14_mask_stat_ratios(cell: &str) -> String {
    static RE_PVAL: OnceLock<Regex> = OnceLock::new();
    static RE_RATIO: OnceLock<Regex> = OnceLock::new();
    let pval_re = re_slot(&RE_PVAL, r"(?i)\bp(?:[-_]?val(?:ue)?|[-_]?adj)?\s*(?:<=|≤|<)\s*0?\.\d+\b");
    let ratio_re = re_slot(&RE_RATIO, r"(?:(?:>=|≥|<=|≤|<|>)\s*)?(?:4\.5|3\.0)\s*:\s*1\b");
    let step1 = pval_re.replace_all(cell, " ");
    ratio_re.replace_all(&step1, " ").into_owned()
}

fn slug_at_least_sdd2(file_path: &str) -> bool {
    static RE_SLUG: OnceLock<Regex> = OnceLock::new();
    let norm = file_path.replace('\\', "/");
    let ten = norm.rsplit('/').next().unwrap_or(&norm);
    re_slot(&RE_SLUG, r"^\d{4}-\d{2}-\d{2}-\d{4}").is_match(ten)
        && ten.is_char_boundary(15)
        && &ten[..15] >= SDD2_MOC
}

fn r14_has_metric_threshold(cell: &str, allow_stat_exempt: bool) -> bool {
    static RE_PREP: OnceLock<Regex> = OnceLock::new();
    static RE_UNIT: OnceLock<Regex> = OnceLock::new();
    let masked;
    let target = if allow_stat_exempt {
        masked = r14_mask_stat_ratios(cell);
        masked.as_str()
    } else {
        cell
    };
    let prep_re = re_slot(
        &RE_PREP,
        r"(?i:trên|dưới)\s*~?\s*(\d+(?:[.,]\d+)*)\s*(MB|mb|GB|gb|KB|kb|B|(?i:bytes?|%|ms|giây|phút|min|hours?|giờ|s|sec|tok|tokens?|ký\s*tự|chars?|dòng|lines?))",
    );
    for cap in prep_re.captures_iter(target) {
        let (full, num, unit) = (cap.get(0).unwrap(), cap.get(1).unwrap(), cap.get(2).unwrap());
        if !prev_char(target, full.start()).is_some_and(is_word_char)
            && r14_num_bounds_ok(target, num.start(), num.end())
            && r14_unit_ok(target, unit.end())
            && !matches!(num.as_str(), "0" | "1")
        {
            return true;
        }
    }
    let unit_re = re_slot(
        &RE_UNIT,
        r"(\d+(?:[.,]\d+)*)\s*(MB|mb|GB|gb|KB|kb|B|(?i:bytes?|%|ms|giây|phút|min|hours?|giờ|s|sec|tok|tokens?|ký\s*tự|chars?|dòng|lines?))",
    );
    unit_re.captures_iter(target).any(|cap| {
        let (num, unit) = (cap.get(1).unwrap(), cap.get(2).unwrap());
        r14_num_bounds_ok(target, num.start(), num.end())
            && r14_unit_ok(target, unit.end())
            && !matches!(num.as_str(), "0" | "1")
    })
}

fn r14_has_threshold(cell: &str, allow_stat_exempt: bool) -> bool {
    static RE_PREP: OnceLock<Regex> = OnceLock::new();
    static RE_UNIT: OnceLock<Regex> = OnceLock::new();
    let masked;
    let target = if allow_stat_exempt {
        masked = r14_mask_stat_ratios(cell);
        masked.as_str()
    } else {
        cell
    };
    if r14_match_cmp(target) {
        return true;
    }
    let prep_re = re_slot(
        &RE_PREP,
        r"(?i)(?:trên|dưới)\s*~?\s*(\d+(?:[.,]\d+)*)\s*(MB|GB|KB|%|ms|giây|phút|token|ký tự|dòng|s)",
    );
    for cap in prep_re.captures_iter(target) {
        let (full, num, unit) = (cap.get(0).unwrap(), cap.get(1).unwrap(), cap.get(2).unwrap());
        if !prev_char(target, full.start()).is_some_and(is_word_char)
            && r14_num_bounds_ok(target, num.start(), num.end())
            && r14_unit_ok(target, unit.end())
            && !matches!(num.as_str(), "0" | "1")
        {
            return true;
        }
    }
    let unit_re = re_slot(
        &RE_UNIT,
        r"(\d+(?:[.,]\d+)*)\s*(MB|GB|KB|%|ms|giây|phút|token|ký tự|dòng|s)",
    );
    unit_re.captures_iter(target).any(|cap| {
        let (num, unit) = (cap.get(1).unwrap(), cap.get(2).unwrap());
        r14_num_bounds_ok(target, num.start(), num.end())
            && r14_unit_ok(target, unit.end())
            && !matches!(num.as_str(), "0" | "1")
    })
}

fn r14_split_row(line: &str) -> Vec<String> {
    let mut body = line.trim();
    if let Some(stripped) = body.strip_prefix('|') {
        body = stripped;
    }
    if body.ends_with('|') && !body.ends_with("\\|") {
        body = &body[..body.len() - 1];
    }
    let mut cells = Vec::new();
    let mut cur = String::new();
    let mut prev_bs = false;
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
    header.iter().position(|cell| {
        let low = cell.to_lowercase();
        aliases.iter().any(|a| low.contains(a))
    })
}

fn r14_header_cols(line: &str) -> (usize, Option<usize>, Option<usize>) {
    let header = r14_split_row(line);
    let c_pass = r14_find_col(&header, &["điều kiện pass", "pass condition", "pass criteria"]);
    let c_do = r14_find_col(
        &header,
        &["đo trước", "measured before", "prior measurement", "measurement"],
    );
    let c_du = r14_find_col(&header, &["dự phòng nếu trượt", "fallback"]);
    (c_pass.unwrap_or(2), c_do, c_du)
}

fn check_r14_row(
    cells: &[String],
    cols: (usize, Option<usize>, Option<usize>),
    allow_stat_exempt: bool,
    is_sdd2: bool,
) -> Option<String> {
    static RE_Q: OnceLock<Regex> = OnceLock::new();
    static RE_INV: OnceLock<Regex> = OnceLock::new();
    let q_re = re_slot(&RE_Q, r"^Q\d+$");
    let (c_pass, c_do, c_du) = cols;
    if cells.is_empty() || !q_re.is_match(&cells[0]) || c_pass >= cells.len() {
        return None;
    }
    let item_text = cells.get(1).map(String::as_str).unwrap_or("");
    let row_blob = format!("{} {} {}", cells[0], item_text, cells[c_pass]);
    let is_inv = re_slot(&RE_INV, r"\[INV\]|\bINV(?:-\d+|\d+)?\b").is_match(&row_blob);
    let has_thresh = if is_sdd2 || is_inv {
        r14_has_metric_threshold(&cells[c_pass], allow_stat_exempt)
    } else {
        r14_has_threshold(&cells[c_pass], allow_stat_exempt)
    };
    if !has_thresh {
        return None;
    }
    let (Some(i_do), Some(i_du)) = (c_do, c_du) else {
        return Some(format!(
            "{} states a numeric threshold but the §6 table lacks the `Đo trước` / `Dự phòng nếu trượt` columns",
            cells[0]
        ));
    };
    let v_do = cells.get(i_do).map(String::as_str).unwrap_or("");
    let v_du = cells.get(i_du).map(String::as_str).unwrap_or("");
    if matches!(v_do, "" | "—" | "-" | "–") || matches!(v_du, "" | "—" | "-" | "–") {
        return Some(format!(
            "{} states a numeric threshold but `Đo trước` or `Dự phòng nếu trượt` is empty",
            cells[0]
        ));
    }
    if !v_do.chars().any(|c| c.is_ascii_digit()) {
        return Some(format!(
            "{}: `Đo trước` holds no number — a measurement or a sourced estimate is required",
            cells[0]
        ));
    }
    None
}

fn r14_section6_lines(lines: &[String]) -> Vec<(usize, &str)> {
    static RE_H2: OnceLock<Regex> = OnceLock::new();
    static RE_H2_6: OnceLock<Regex> = OnceLock::new();
    let (fence_re, h2_re, h2_6_re) = (
        re_fence(),
        re_slot(&RE_H2, r"^##\s"),
        re_slot(&RE_H2_6, r"^##\s+6\."),
    );
    let (mut trong_6, mut fenced, mut out) = (false, false, Vec::new());
    for (i, line) in lines.iter().enumerate() {
        if fence_re.is_match(line) {
            fenced = !fenced;
        } else if !fenced && h2_re.is_match(line) {
            trong_6 = h2_6_re.is_match(line);
        } else if !fenced && trong_6 {
            out.push((i + 1, line.as_str()));
        }
    }
    out
}

fn r14_loi(lines: &[String], file_name: &str) -> Vec<(usize, String)> {
    static RE_SLUG: OnceLock<Regex> = OnceLock::new();
    static RE_SEP: OnceLock<Regex> = OnceLock::new();
    let ten = file_name_str(Path::new(file_name));
    if !re_slot(&RE_SLUG, r"^\d{4}-\d{2}-\d{2}-\d{4}").is_match(&ten)
        || (ten.len() >= 15 && &ten[..15] < R14_MOC)
        || is_investigate_doc(lines, None)
    {
        return Vec::new();
    }
    let sep_re = re_slot(&RE_SEP, r"^\s*\|?\s*:?-{3,}");
    let allow_stat_exempt = doc_domain(lines, None)
        .as_deref()
        .is_some_and(|d| R14_EXEMPT_STAT_DOMAINS.contains(&d));
    let is_sdd2 = slug_at_least_sdd2(&ten);
    let mut cols = (2usize, None, None);
    let mut loi = Vec::new();
    for (line_no, line) in r14_section6_lines(lines) {
        let stripped = line.trim();
        if !stripped.starts_with('|') {
            if stripped.is_empty() {
                cols = (2, None, None);
            }
            continue;
        }
        let nxt = lines.get(line_no).map(String::as_str).unwrap_or("");
        if sep_re.is_match(nxt) {
            cols = r14_header_cols(line);
            continue;
        }
        if let Some(msg) = check_r14_row(&r14_split_row(line), cols, allow_stat_exempt, is_sdd2) {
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

fn rule_r14(doc: &Doc, out: &mut Vec<String>) {
    if parent_dir_name(&lexical_abs_path(Path::new(&doc.path))) != "spec" {
        return;
    }
    let loi = r14_loi(&doc.lines, &doc.path);
    log_msg(&format!(
        "R14 {} → {} finding(s)",
        file_name_str(Path::new(&doc.path)),
        loi.len()
    ));
    for (so_dong, msg) in loi {
        report(out, doc, so_dong - 1, "R14", &msg);
    }
}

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

fn is_product_source_path(rel: &str) -> bool {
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

fn re_r15_task() -> &'static Regex {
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
        if doc.in_fence[i] {
            continue;
        }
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
        let has_logic = indented
            .iter()
            .any(|l| logic_kw.iter().any(|kw| l.to_lowercase().contains(kw)));
        if has_code && !has_logic {
            report(
                out,
                doc,
                task_idx,
                "R15",
                "task can thiệp mã nguồn nhưng thiếu khối đặc tả kỹ thuật/pseudo-code (Rule R15: Self-Contained Task Block)",
            );
        }
    }
}

struct PlanTask<'a> {
    idx: usize,
    id: String,
    head: &'a str,
    body: Vec<(usize, &'a str)>,
    end: usize,
}

fn extract_plan_tasks(doc: &Doc) -> Vec<PlanTask<'_>> {
    let task_re = re_r15_task();
    let mut tasks = Vec::new();
    let mut curr: Option<PlanTask<'_>> = None;
    for (i, line) in doc.lines.iter().enumerate() {
        if doc.in_fence[i] {
            if let Some(ref mut c) = curr {
                c.end = i;
            }
            continue;
        }
        if let Some(cap) = task_re.captures(line) {
            if let Some(c) = curr.take() {
                tasks.push(c);
            }
            curr = Some(PlanTask {
                idx: i,
                id: cap[1].to_string(),
                head: line,
                body: Vec::new(),
                end: i,
            });
        } else if let Some(ref mut c) = curr {
            if line.starts_with(' ') || line.starts_with('\t') {
                c.body.push((i, line));
                if !line.trim().is_empty() {
                    c.end = i;
                }
            } else if !line.trim().is_empty() {
                tasks.push(curr.take().unwrap());
            }
        }
    }
    if let Some(c) = curr {
        tasks.push(c);
    }
    tasks
}

fn line_indent(line: &str) -> usize {
    let trimmed = line.trim_start_matches([' ', '\t']);
    let prefix = &line[..line.len() - trimmed.len()];
    prefix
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
        let no_bullet = trimmed
            .strip_prefix("- ")
            .or_else(|| trimmed.strip_prefix("* "))
            .unwrap_or(trimmed)
            .trim();
        is_cham_label(no_bullet)
    })
}

fn cham_paths(body: &[(usize, &str)]) -> Vec<String> {
    static RE_LIST: OnceLock<Regex> = OnceLock::new();
    let list_re = re_slot(&RE_LIST, r"^\s*[-*]\s*");
    let path_re = re_r15_path();
    let (mut in_cham, mut cham_indent) = (false, 0usize);
    let mut paths = Vec::new();
    for &(_, line) in body {
        if line.trim().is_empty() {
            continue;
        }
        let indent = line_indent(line);
        let clean = list_re
            .replace(line, "")
            .replace("**", "")
            .trim()
            .to_lowercase();
        if is_cham_label(&clean) {
            in_cham = true;
            cham_indent = indent;
            if let Some((_, tail)) = line.split_once(':') {
                for m in path_re.find_iter(tail) {
                    let s = m.as_str().to_string();
                    if !paths.contains(&s) {
                        paths.push(s);
                    }
                }
            }
            continue;
        }
        if !in_cham {
            continue;
        }
        if indent <= cham_indent {
            in_cham = false;
            continue;
        }
        for m in path_re.find_iter(line) {
            let s = m.as_str().to_string();
            if !paths.contains(&s) {
                paths.push(s);
            }
        }
    }
    paths
}

fn find_banned_placeholder(line: &str) -> Option<String> {
    static RE_PH: OnceLock<Vec<(&'static str, Regex)>> = OnceLock::new();
    static RE_ELLIPSIS: OnceLock<Regex> = OnceLock::new();
    static RE_FIELD: OnceLock<Regex> = OnceLock::new();
    let ph_list = RE_PH.get_or_init(|| {
        BANNED_PLACEHOLDERS
            .iter()
            .map(|&p| {
                let rx = Regex::new(&format!("(?i){}", regex::escape(p))).expect("phrase regex");
                (p, rx)
            })
            .collect()
    });
    let outside = re_inline_code().replace_all(line, " ");
    for (phrase, rx) in ph_list {
        let hit = find_with_bounds(rx, &outside, |s, st, en| {
            !prev_char(s, st).is_some_and(is_word_char) && !next_char(s, en).is_some_and(is_word_char)
        });
        if hit.is_some() {
            return Some((*phrase).to_string());
        }
    }
    let ell_re = re_slot(&RE_ELLIPSIS, r"^\s*(?:\d+\.|[-*])\s+.*\.\.\.\s*$");
    if ell_re.is_match(&outside) {
        return Some("...".to_string());
    }
    let fld_re = re_slot(&RE_FIELD, r"^\s*[-*]\s*[^:]+:\s*`([^`]*)`\s*$");
    if let Some(cap) = fld_re.captures(line) {
        let val = cap[1].trim();
        let low = val.to_lowercase();
        if val == "..." || BANNED_PLACEHOLDERS.contains(&low.as_str()) {
            return Some(low);
        }
    }
    None
}

fn match_anti2(text: &str) -> Option<&'static str> {
    static RE_TRUE: OnceLock<Regex> = OnceLock::new();
    static RE_EQ: OnceLock<Regex> = OnceLock::new();
    static RE_LEN: OnceLock<Regex> = OnceLock::new();
    static RE_LEN_GT: OnceLock<Regex> = OnceLock::new();
    static RE_BOOL: OnceLock<Regex> = OnceLock::new();
    static RE_EXISTS: OnceLock<Regex> = OnceLock::new();
    static RE_TP: OnceLock<Regex> = OnceLock::new();
    static RE_CONTENT: OnceLock<Regex> = OnceLock::new();
    let content_re = re_slot(
        &RE_CONTENT,
        r#"(?i)(?:['")\]]\s+in\s+[A-Za-z_]|open\(|read_text|\.read\(|json\.load|get-content|select-string|-match|\bgrep\b|\brg\b|\bdiff\b|returncode|lastexitcode|\bexit\s+\d|==|!=|&&|\|\|)"#,
    );
    let true_re = re_slot(&RE_TRUE, r"\bassert\s*\(?\s*True\s*\)?");
    if find_with_bounds(true_re, text, |s, _, en| {
        next_char(s, en).is_none_or(|c| c.is_whitespace() || matches!(c, ',' | ';' | ')' | '"' | '\'' | '`'))
    })
    .is_some()
    {
        return Some("assert True");
    }
    let eq_re = re_slot(&RE_EQ, r"\bassert\s*\(?\s*(\d+)\s*==\s*(\d+)\s*\)?");
    for cap in eq_re.captures_iter(text) {
        if cap[1] == cap[2] {
            return Some("assert 1 == 1");
        }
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
        if re_slot(&RE_EXISTS, r"\bos\.path\.exists\s*\(").is_match(text) {
            return Some("bare os.path.exists");
        }
        if re_slot(&RE_TP, r"(?i)\bTest-Path\b").is_match(text) {
            return Some("bare Test-Path");
        }
    }
    None
}

fn slug_at_least_v242(path: &str) -> bool {
    static RE_SLUG: OnceLock<Regex> = OnceLock::new();
    let ten = file_name_str(Path::new(path));
    re_slot(&RE_SLUG, r"^\d{4}-\d{2}-\d{2}-\d{4}").is_match(&ten)
        && ten.is_char_boundary(15)
        && &ten[..15] >= OPT_V242_MOC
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
        if cur.len() >= 2 && cur.starts_with('(') && cur.ends_with(')') {
            cur = cur[1..cur.len() - 1].trim();
        }
        cur = unwrap_outer_backticks(cur);
    }
    let env_re = re_slot(&RE_ENV, r#"^(?:[A-Za-z_][A-Za-z0-9_]*=(?:'[^']*'|"[^"]*"|\S*)\s+)+"#);
    let owned = env_re.replace(cur, "").trim().to_string();
    let s = owned.as_str();
    if s.is_empty() {
        return Some("empty command");
    }
    if s == ":" || s.starts_with(": ") {
        return Some(":");
    }
    if re_slot(&RE_TRUE, r"^(?:/usr/bin/|/bin/)?true$").is_match(s) {
        return Some("true");
    }
    if re_slot(&RE_EXIT0, r"(?i)^exit\s+0$").is_match(s) {
        return Some("exit 0");
    }
    if re_slot(&RE_ECHO, r"(?i)^(?:echo|printf)(?:\s|$)").is_match(s) {
        return Some("bare echo");
    }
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
        if esc {
            esc = false;
        } else if ch == '\\' && quote != Some('\'') {
            esc = true;
        } else if let Some(q) = quote {
            if ch == q {
                quote = None;
            }
        } else if ch == '\'' || ch == '"' {
            quote = Some(ch);
        } else if ch == ';' || ch == '|' || (ch == '&' && bytes.get(i + 1) == Some(&b'&')) {
            let seg = cmd[start..i].trim();
            if !seg.is_empty() {
                parts.push(seg);
            }
            let step = if (ch == '&' || ch == '|') && bytes.get(i + 1) == Some(&(ch as u8)) { 2 } else { 1 };
            i += step;
            start = i;
            continue;
        }
        i += clen;
    }
    let tail = cmd[start..].trim();
    if !tail.is_empty() {
        parts.push(tail);
    }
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

fn check_test_header_clause(doc: &Doc, task: &PlanTask<'_>, out: &mut Vec<String>) {
    static RE_TEST_CLAUSE: OnceLock<Regex> = OnceLock::new();
    let Some(cap) = re_slot(&RE_TEST_CLAUSE, r"\bTest:\s*(.+)$").captures(task.head) else {
        return;
    };
    if let Some(hit) = match_anti2(&cap[1]) {
        let msg = format!("ANTI-2 blind assertion/check ({}) in Test clause", hit);
        report(out, doc, task.idx, "R15", &msg);
    } else if slug_at_least_v242(&doc.path) {
        if let Some(dummy) = dummy_test_clause(&cap[1]) {
            let msg = format!(
                "trivial dummy Test command ({}) — replace with a real test runner or assertion",
                dummy
            );
            report(out, doc, task.idx, "R15", &msg);
        }
    }
}

fn check_anti2_task(doc: &Doc, task: &PlanTask<'_>, out: &mut Vec<String>) {
    static RE_LIST: OnceLock<Regex> = OnceLock::new();
    check_test_header_clause(doc, task, out);
    let list_re = re_slot(&RE_LIST, r"^\s*[-*]\s*");
    let oracle_pfx = [
        "tiêu chí:",
        "assert:",
        "test oracle:",
        "kiểm:",
        "ca hiểm:",
        "ca góc hiểm",
    ];
    let (mut in_oracle, mut oracle_indent) = (false, 0usize);
    for &(idx, line) in &task.body {
        if line.trim().is_empty() {
            continue;
        }
        let indent = line_indent(line);
        let clean = list_re
            .replace(line, "")
            .replace("**", "")
            .trim()
            .to_lowercase();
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
                let msg = format!("ANTI-2 blind assertion/check ({}) in test oracle", hit);
                report(out, doc, idx, "R15", &msg);
            }
        }
    }
}

fn check_r15_compact(doc: &Doc, task: &PlanTask<'_>, body_norm: &str, out: &mut Vec<String>) {
    static RE_LOGIC: OnceLock<Regex> = OnceLock::new();
    let logic_re = re_slot(&RE_LOGIC, r"(?im)^\s*[-*]\s*(?:\*\*)?logic\b");
    let mut miss = Vec::new();
    if !has_cham_marker(body_norm) && !body_norm.contains("sinh ra:") { miss.push("Chạm/Sinh ra"); }
    if !["vị trí neo:", "vi tri neo:", "neo & công cụ:", "quy luật:", "quy luat:"].iter().any(|k| body_norm.contains(k)) { miss.push("Vị trí neo/Quy luật"); }
    if !["trước → sau:", "trước -> sau:", "truoc -> sau:"].iter().any(|k| body_norm.contains(k)) { miss.push("Trước → Sau"); }
    if !logic_re.is_match(body_norm) { miss.push("Logic"); }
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
    let has_config = paths.iter().any(|p| {
        let low = p.to_lowercase();
        !is_diagnostic_artifact_path(p) && EXT_CONFIG.iter().any(|ext| low.ends_with(ext))
    });
    let body_norm = task
        .body
        .iter()
        .map(|(_, l)| l.replace("**", "").to_lowercase())
        .collect::<Vec<_>>()
        .join("\n");
    let full_norm = format!("{}\n{}", task.head.replace("**", "").to_lowercase(), body_norm);
    let sweep_re = re_slot(&RE_SWEEP, r"(?i)(?:uniform\s+mechanical\s+sweep|[\(\[]\s*sweep\s*[\)\]]|(?:loại|type|nhãn|nhan_loai)\s*:\s*[^.\n]*\bsweep\b)");
    let sync_re = re_slot(&RE_SYNC, r"(?i)(?:dong-bo-chu-ky|đồng\s+bộ\s+chữ\s+ký)");
    let is_sweep = sweep_re.is_match(&full_norm);
    let is_sync = sync_re.is_match(&full_norm);
    if is_sweep && paths.len() > 6 {
        report(out, doc, task.idx, "R15", &format!("Uniform Mechanical Sweep touches {} files (> 6)", paths.len()));
    }
    if is_sync && paths.len() > 5 {
        report(out, doc, task.idx, "R15", &format!("dong-bo-chu-ky touches {} files (> 5)", paths.len()));
    }
    check_r15_fields(doc, task, has_code, has_config, is_sweep || is_sync || is_quick, &body_norm, out);
    let contract_re = re_slot(&RE_CONTRACT, r"(?i)\b(?:giao tiếp|consumes|produces)\s*:");
    (has_code || has_config) && contract_re.is_match(&body_norm)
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
            if title.contains("phân bổ model") || title.contains("model & effort") {
                h_idx = Some(i);
            }
        } else if h_idx.is_some() {
            sec_lines.push(line.to_lowercase());
        }
    }
    let Some(idx) = h_idx else {
        report(out, doc, 0, "R15", "plan missing required '## Phân bổ Model & Effort' section");
        return;
    };
    let body = sec_lines.join("\n");
    let missing: Vec<&str> = ["implement", "qc", "report"].into_iter().filter(|p| !body.contains(p)).collect();
    if !missing.is_empty() {
        report(out, doc, idx, "R15", &format!("'## Phân bổ Model & Effort' missing phase allocation(s): {}", missing.join(", ")));
    }
}

fn extract_owner_task_ids(cell: &str) -> Vec<String> {
    static RE_TID: OnceLock<Regex> = OnceLock::new();
    let tid_re = re_slot(&RE_TID, r"(?:T|QC)\d+(?:\.\d+[A-Za-z]?|[A-Za-z])?");
    let mut ids = Vec::new();
    for m in tid_re.find_iter(cell) {
        let (st, en) = (m.start(), m.end());
        if prev_char(cell, st).is_some_and(|c| c.is_alphanumeric() || c == '_') {
            continue;
        }
        if next_char(cell, en).is_some_and(|c| c.is_alphanumeric() || matches!(c, '_' | '/')) {
            continue;
        }
        if cell[en..].starts_with('.')
            && cell[en + 1..].chars().next().is_some_and(|c| c.is_alphabetic())
        {
            continue;
        }
        ids.push(m.as_str().to_string());
    }
    ids
}

fn ownership_map_slice(doc: &Doc) -> Option<(usize, Vec<(usize, &str)>)> {
    let hd_re = re_heading();
    let mut found: Option<(usize, Option<usize>)> = None;
    for (i, line) in doc.lines.iter().enumerate() {
        if doc.in_fence[i] { continue; }
        let s = line.trim();
        let low = s.to_lowercase();
        if let Some(cap) = hd_re.captures(s) {
            if low.contains("sở hữu hợp đồng") || low.contains("ownership map") {
                found = Some((i, Some(cap[1].len())));
                break;
            }
        }
    }
    if found.is_none() {
        for (i, line) in doc.lines.iter().enumerate() {
            if doc.in_fence[i] { continue; }
            let s = line.trim();
            let low = s.to_lowercase();
            if (s.starts_with('|') || s.starts_with("**"))
                && (low.contains("sở hữu hợp đồng") || low.contains("ownership map"))
            {
                found = Some((i, None));
                break;
            }
        }
    }
    let (start_idx, h_level) = found?;
    let mut end_idx = doc.lines.len();
    for i in (start_idx + 1)..doc.lines.len() {
        if doc.in_fence[i] { continue; }
        if let Some(cap) = hd_re.captures(doc.lines[i].trim()) {
            if h_level.is_none_or(|hl| cap[1].len() <= hl) {
                end_idx = i;
                break;
            }
        }
    }
    let rows = (start_idx..end_idx)
        .filter(|&i| !doc.in_fence[i] && doc.lines[i].trim().starts_with('|'))
        .map(|i| (i, doc.lines[i].as_str()))
        .collect();
    Some((start_idx, rows))
}

fn clean_own_cell(raw: &str) -> String {
    raw.trim_matches(|c: char| matches!(c, '`' | '*' | ' ' | '-' | '\u{2014}' | '\u{2013}')).trim().to_string()
}

fn check_ownership_map_v242(doc: &Doc, tasks: &[PlanTask<'_>], out: &mut Vec<String>) {
    static RE_SEP: OnceLock<Regex> = OnceLock::new();
    let Some((anchor_idx, raw_rows)) = ownership_map_slice(doc) else { return; };
    let sep_re = re_slot(&RE_SEP, r"^\s*\|?\s*:?-{3,}");
    let sep_idx = raw_rows.iter().position(|(_, l)| sep_re.is_match(l));
    let start = sep_idx.map_or(0, |p| p + 1);
    let mut data_rows: Vec<(usize, Vec<String>)> = raw_rows[start..]
        .iter()
        .map(|&(idx, l)| (idx, r14_split_row(l)))
        .collect();
    if sep_idx.is_none() && !data_rows.is_empty() {
        let hdr = data_rows[0].1.join(" ").to_lowercase();
        if ["hợp đồng", "contract", "sở hữu", "owner"].iter().any(|k| hdr.contains(k)) {
            data_rows.remove(0);
        }
    }
    if data_rows.is_empty() {
        report(out, doc, anchor_idx, "R15", "Ownership Map section has no table data rows");
        return;
    }
    let actual_ids: HashSet<&str> = tasks.iter().map(|t| t.id.as_str()).collect();
    let is_empty_val = |v: &str| matches!(v.to_lowercase().as_str(), "" | "tbd" | "todo" | "n/a" | "...");
    for (row_idx, cells) in data_rows {
        let c0 = cells.first().map(|s| clean_own_cell(s)).unwrap_or_default();
        let c1 = cells.get(1).map(|s| clean_own_cell(s)).unwrap_or_default();
        if is_empty_val(&c0) || is_empty_val(&c1) {
            report(out, doc, row_idx, "R15", "Ownership Map row has empty contract or owner cell");
            continue;
        }
        let owner_ids = extract_owner_task_ids(&cells[1]);
        if owner_ids.is_empty() {
            report(out, doc, row_idx, "R15", "Ownership Map row is missing an owner task ID");
            continue;
        }
        for tid in owner_ids {
            if !actual_ids.contains(tid.as_str()) {
                let msg = format!("Ownership Map references unknown owner task `{}` not in plan", tid);
                report(out, doc, row_idx, "R15", &msg);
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
            if let Some(ph) = find_banned_placeholder(line) {
                report(out, doc, i, "R15", &format!("banned placeholder \"{}\" in Definition of Done", ph));
            }
            if let Some(hit) = match_anti2(line) {
                report(out, doc, i, "R15", &format!("ANTI-2 blind assertion/check ({}) in Definition of Done", hit));
            }
        }
        let s = line.trim();
        if (hd_re.is_match(s) || s.starts_with('|') || s.starts_with("**"))
            && (s.to_lowercase().contains("sở hữu hợp đồng") || s.to_lowercase().contains("ownership map"))
        {
            has_own = true;
        }
    }
    if contract_tasks >= 2 {
        if !has_own {
            report(out, doc, 0, "R15", "plan has >= 2 contract code tasks without an Ownership Map section");
        } else if slug_at_least_v242(&doc.path) {
            check_ownership_map_v242(doc, tasks, out);
        }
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
    let is_quick = doc.lines.iter().take(15).enumerate().any(|(i, l)| {
        !doc.in_fence[i] && l.trim_start().starts_with("# QUICK")
    }) || lane_of_spec(doc).as_deref() == Some("quick");
    let tasks = extract_plan_tasks(doc);
    let mut contract_tasks = 0usize;
    for task in &tasks {
        if check_task_v2(doc, task, is_quick, &mut out) {
            contract_tasks += 1;
        }
    }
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
    if errs.is_empty() {
        Ok(())
    } else {
        Err(errs)
    }
}

fn rule_r15(doc: &Doc, out: &mut Vec<String>) {
    out.extend(r15_loi(doc, true));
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

fn r16_line_allowed(lines: &[String], idx: usize) -> bool {
    let allow_re = re_allow();
    let target = if idx == 0 { lines.first() } else { lines.get(idx - 1) };
    target.is_some_and(|l| {
        allow_re
            .captures(l)
            .is_some_and(|c| c.get(1).is_some_and(|m| m.as_str() == "R16"))
    })
}

fn r16_has_line_ref(text: &str, is_sdd2: bool) -> bool {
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
    let word_count = plain_body.split_whitespace().count();
    if word_count == 0 {
        loi.push((line_no, "summary callout `> **Tóm tắt dễ hiểu:**` is empty".to_string()));
        return;
    }
    if word_count > 120 {
        loi.push((line_no, format!("summary callout has {} words (> 120) — keep Layer 1 concise", word_count)));
    }
    for sentence in split_sentences_r5(&plain_body) {
        let s_count = sentence.split_whitespace().count();
        if s_count > 35 {
            loi.push((line_no, format!("summary callout sentence has {} words (> 35) — split it", s_count)));
        }
    }
    let max_bt: usize = if is_sdd2 { 3 } else { 6 };
    let bt_pairs = re_inline_code().find_iter(&clean_body).count();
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
    let fence_re = re_fence();
    let (mut opening, mut fenced) = (Vec::new(), false);
    for (idx, line) in lines.iter().enumerate() {
        if fence_re.is_match(line) {
            fenced = !fenced;
            opening.push((idx, line.as_str(), true));
        } else if !fenced && l2_re.is_match(line) {
            break;
        } else {
            opening.push((idx, line.as_str(), fenced));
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

fn r16_loi(lines: &[String], file_path: &str) -> Vec<(usize, String)> {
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

fn rule_r16(doc: &Doc, out: &mut Vec<String>) {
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

fn cli_doc_scope(path: &str) -> Option<(&'static str, PathBuf)> {
    let norm = lexical_abs_path(Path::new(path)).to_string_lossy().replace('\\', "/");
    for kind in ["scenarios", "bugs"] {
        let marker = format!("/docs/tdq/{}/", kind);
        if let Some(pos) = norm.find(&marker) {
            let root = if pos == 0 {
                PathBuf::from(std::path::MAIN_SEPARATOR_STR)
            } else {
                PathBuf::from(&norm[..pos])
            };
            return Some((kind, root));
        }
    }
    None
}

fn resolve_cli_script(script_name: &str, repo_root: &Path) -> Option<PathBuf> {
    if script_name.contains("..") || script_name.contains('/') || script_name.contains('\\') {
        return None;
    }
    let scripts_dir = repo_root.join("scripts");
    if scripts_dir.is_dir() {
        let cand = scripts_dir.join(script_name);
        return cand.is_file().then_some(cand);
    }
    let plugin_cand = repo_root.join("plugins").join("tdq-workflow-agy").join("scripts").join(script_name);
    if plugin_cand.is_file() {
        return Some(plugin_cand);
    }
    env::current_dir().ok().and_then(|cwd| {
        let c1 = cwd.join("plugins").join("tdq-workflow-agy").join("scripts").join(script_name);
        if c1.is_file() { return Some(c1); }
        let c2 = cwd.join("scripts").join(script_name);
        c2.is_file().then_some(c2)
    })
}

fn shell_split_tokens(raw: &str) -> Vec<String> {
    let mut out = Vec::new();
    let mut cur = String::new();
    let mut quote: Option<char> = None;
    let mut esc = false;
    for ch in raw.chars() {
        if esc {
            cur.push(ch);
            esc = false;
            continue;
        }
        match quote {
            Some(q) if ch == q => quote = None,
            Some(_) => {
                if ch == '\\' && quote == Some('"') { esc = true; } else { cur.push(ch); }
            }
            None => match ch {
                '\'' | '"' => quote = Some(ch),
                '\\' => esc = true,
                c if c.is_whitespace() => {
                    if !cur.is_empty() { out.push(std::mem::take(&mut cur)); }
                }
                c => cur.push(c),
            },
        }
    }
    if !cur.is_empty() { out.push(cur); }
    out
}

fn tokenize_cli_tail(raw_tail: &str) -> (Option<String>, Vec<String>) {
    static RE_SPLIT: OnceLock<Regex> = OnceLock::new();
    static RE_FLAG: OnceLock<Regex> = OnceLock::new();
    static RE_SUB: OnceLock<Regex> = OnceLock::new();
    let cmd_part = re_slot(&RE_SPLIT, r"\s*(?:&&|\|\||[;|#])\s*")
        .split(raw_tail)
        .next()
        .unwrap_or("");
    let flag_re = re_slot(&RE_FLAG, r"^(--[A-Za-z0-9][A-Za-z0-9-]*)(?:=.*)?$");
    let sub_re = re_slot(&RE_SUB, r"^[A-Za-z0-9][A-Za-z0-9_-]*$");
    let mut subcommand = None;
    let mut flags = Vec::new();
    for tok in shell_split_tokens(cmd_part) {
        if tok.contains("scripts/") && tok.ends_with(".py") {
            break;
        }
        if let Some(cap) = flag_re.captures(&tok) {
            flags.push(cap[1].to_string());
        } else if subcommand.is_none() && flags.is_empty() && sub_re.is_match(&tok) {
            subcommand = Some(tok);
        }
    }
    (subcommand, flags)
}

fn parse_py_flags_static(source: &str) -> (HashSet<String>, bool) {
    static RE_ADD_ARG: OnceLock<Regex> = OnceLock::new();
    static RE_STR_FLAG: OnceLock<Regex> = OnceLock::new();
    static RE_QFLAG: OnceLock<Regex> = OnceLock::new();
    let supports_help = source.contains("argparse") || source.contains("ArgumentParser") || source.contains("--help");
    let has_argparse = source.contains("argparse");
    let add_re = re_slot(&RE_ADD_ARG, r"\badd_argument\(([^)]*)\)");
    let qflag_re = re_slot(&RE_QFLAG, r#"['"](--[A-Za-z0-9][A-Za-z0-9-]*)['"]"#);
    let mut ap_flags = HashSet::new();
    for cap in add_re.captures_iter(source) {
        let body = &cap[1];
        let mut local = Vec::new();
        for fcap in qflag_re.captures_iter(body) {
            local.push(fcap[1].to_string());
        }
        if body.contains("BooleanOptionalAction") {
            for f in local.clone() {
                local.push(format!("--no-{}", &f[2..]));
            }
        }
        ap_flags.extend(local);
    }
    if !ap_flags.is_empty() {
        ap_flags.insert("--help".to_string());
        return (ap_flags, has_argparse);
    }
    let str_re = re_slot(&RE_STR_FLAG, r"--[A-Za-z0-9][A-Za-z0-9-]*");
    let mut str_flags: HashSet<String> = str_re
        .find_iter(source)
        .map(|m| m.as_str().to_string())
        .collect();
    if supports_help {
        str_flags.insert("--help".to_string());
    }
    (str_flags, has_argparse)
}

fn probe_help_flags(script_path: &Path, subcommand: Option<&str>) -> HashSet<String> {
    static RE_FLAG: OnceLock<Regex> = OnceLock::new();
    let flag_re = re_slot(&RE_FLAG, r"--[A-Za-z0-9][A-Za-z0-9-]*");
    let cands: &[(&str, &[&str])] = if cfg!(windows) {
        &[("py", &["-3", "-B"]), ("python", &["-B"])]
    } else {
        &[("python3", &["-B"]), ("python", &["-B"])]
    };
    for (prog, prefix) in cands {
        let mut cmd = Command::new(prog);
        cmd.args(*prefix).arg(script_path);
        if let Some(sub) = subcommand {
            cmd.arg(sub);
        }
        cmd.arg("--help").env("TDQ_LOG", "0").stdin(Stdio::null());
        if let Ok(out) = cmd.output() {
            let text = format!(
                "{}\n{}",
                String::from_utf8_lossy(&out.stdout),
                String::from_utf8_lossy(&out.stderr)
            );
            return flag_re.find_iter(&text).map(|m| m.as_str().to_string()).collect();
        }
    }
    HashSet::new()
}

fn valid_script_flags(script_path: &Path, subcommand: Option<&str>, cache: &mut HashMap<String, (HashSet<String>, bool)>) -> (HashSet<String>, bool) {
    let key = format!("{}::{}", script_path.to_string_lossy(), subcommand.unwrap_or(""));
    if let Some(cached) = cache.get(&key) {
        return cached.clone();
    }
    let Ok(source) = fs::read_to_string(script_path) else {
        return (HashSet::new(), false);
    };
    let res = parse_py_flags_static(&source);
    cache.insert(key, res.clone());
    res
}

fn tdq_group_extra_flags(group: &str) -> &'static [&'static str] {
    match group {
        "lint" | "doc-lint" => &["--pair", "--help", "--version"],
        "state" | "state-get" | "state-next" => &["--cwd", "--json", "--expect-version", "--help", "--version"],
        "mcp" | "mcp-policy" => &["--cwd", "--json", "--schema-json", "--profile", "--help", "--version"],
        "budget" | "token-budget" => &["--kiem", "--goc", "--help", "--version"],
        "domains" | "domains-route" => &["--prompt", "--explicit", "--json", "--persona", "--cwd", "--role", "--help", "--version"],
        "i18n-check" => &["--kind", "--json", "--help", "--version"],
        _ => &["--cwd", "--json", "--expect-version", "--help", "--version"],
    }
}

fn validate_tdq_cli_segment(
    doc: &Doc,
    idx: usize,
    seg: &str,
    repo_root: &Path,
    cache: &mut HashMap<String, (HashSet<String>, bool)>,
    out: &mut Vec<String>,
) {
    static RE_TDQ: OnceLock<Regex> = OnceLock::new();
    let tdq_re = re_slot(&RE_TDQ, r#"(?:^|[\s`"'(|\$])tdq\s+([A-Za-z][A-Za-z0-9_-]*)\b(.*)$"#);
    let Some(cap) = tdq_re.captures(seg) else {
        return;
    };
    let group = &cap[1];
    if group.eq_ignore_ascii_case("help") {
        return;
    }
    let Some(script_name) = script_for_group(group) else {
        return;
    };
    let (subcmd, flags) = tokenize_cli_tail(&cap[2]);
    let mut valid: HashSet<String> = tdq_group_extra_flags(group).iter().map(|s| (*s).to_string()).collect();
    let Some(script_path) = resolve_cli_script(script_name, repo_root) else {
        report(out, doc, idx, "R16", &format!("referenced script `scripts/{}` does not exist", script_name));
        return;
    };
    let (sflags, has_ap) = valid_script_flags(&script_path, subcmd.as_deref(), cache);
    valid.extend(sflags);
    let mut probed = false;
    for flag in &flags {
        if valid.contains(flag) { continue; }
        if has_ap && !probed {
            valid.extend(probe_help_flags(&script_path, subcmd.as_deref()));
            probed = true;
        }
        if !valid.contains(flag) {
            report(out, doc, idx, "R16", &format!("unknown CLI flag `{}` for `tdq {}`", flag, group));
        }
    }
}

fn validate_cli_flags(doc: &Doc, repo_root: &Path, out: &mut Vec<String>) {
    static RE_SCRIPT: OnceLock<Regex> = OnceLock::new();
    let script_re = re_slot(&RE_SCRIPT, r#"(?:^|[\s`"'(|])(?:\./)?scripts/([A-Za-z0-9_.-]+\.py)\b(.*)$"#);
    let inline_re = re_inline_code();
    let mut cache = HashMap::new();
    for (idx, line) in doc.lines.iter().enumerate() {
        let segments: Vec<String> = if doc.in_fence[idx] {
            vec![line.clone()]
        } else {
            let mut segs: Vec<String> = inline_re
                .find_iter(line)
                .map(|m| {
                    let s = m.as_str();
                    s[1..s.len() - 1].to_string()
                })
                .collect();
            segs.push(inline_re.replace_all(line, " ").into_owned());
            segs
        };
        for seg in segments {
            if let Some(cap) = script_re.captures(&seg) {
                let script_name = &cap[1];
                let (subcmd, flags) = tokenize_cli_tail(&cap[2]);
                let Some(script_path) = resolve_cli_script(script_name, repo_root) else {
                    report(out, doc, idx, "R16", &format!("referenced script `scripts/{}` does not exist", script_name));
                    continue;
                };
                let (mut valid, has_ap) = valid_script_flags(&script_path, subcmd.as_deref(), &mut cache);
                let mut probed = false;
                for flag in flags {
                    if valid.contains(&flag) { continue; }
                    if has_ap && !probed {
                        valid.extend(probe_help_flags(&script_path, subcmd.as_deref()));
                        probed = true;
                    }
                    if !valid.contains(&flag) {
                        report(out, doc, idx, "R16", &format!("unknown CLI flag `{}` for `scripts/{}`", flag, script_name));
                    }
                }
            } else {
                validate_tdq_cli_segment(doc, idx, &seg, repo_root, &mut cache, out);
            }
        }
    }
}

fn rule_cli_docs(doc: &Doc, out: &mut Vec<String>) {
    let Some((kind, repo_root)) = cli_doc_scope(&doc.path) else {
        return;
    };
    if doc.lines.iter().all(|l| l.trim().is_empty()) {
        return;
    }
    if kind == "scenarios" && !r16_line_allowed(&doc.lines, 0) {
        let base = file_name_str(Path::new(&doc.path)).to_lowercase();
        let low = doc.lines.join("\n").to_lowercase();
        let has_markers = low.contains("goal") || low.contains("act") || low.contains("assert");
        if (base != "readme.md" && base != "index.md" || has_markers)
            && doc.lines.len() > CLI_DOC_SCENARIO_MAX_LINES
        {
            out.push(format!(
                "{}:1: [R16] scenario has {} lines (> {}) — keep E2E scenarios concise",
                doc.path,
                doc.lines.len(),
                CLI_DOC_SCENARIO_MAX_LINES
            ));
        }
    }
    validate_cli_flags(doc, &repo_root, out);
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
    for clause in re_slot(&RE_SP, r";\s*|[.!?](?:\s+|$)").split(line) {
        if !aq_re.is_match(clause) || neg_re.is_match(clause) || pneg_re.is_match(clause) {
            continue;
        }
        return true;
    }
    false
}

fn rule_r17(doc: &Doc, out: &mut Vec<String>) {
    static RE_LEG: OnceLock<Regex> = OnceLock::new();
    static RE_PRES: OnceLock<Regex> = OnceLock::new();
    static RE_CHAT: OnceLock<Regex> = OnceLock::new();
    let Some((kind, skill_name)) = r17_scope(&doc.path) else {
        return;
    };
    let sname = skill_name.as_deref().unwrap_or("");
    let leg_re = re_slot(&RE_LEG, r"\bAskUserQuestion\b");
    let mut findings = Vec::new();
    for (idx, line) in doc.lines.iter().enumerate() {
        if doc.in_fence[idx] {
            continue;
        }
        if leg_re.is_match(line) {
            report(&mut findings, doc, idx, "R17", "legacy `AskUserQuestion` is banned — use plain chat turn only");
        } else if r17_has_positive_ask_question(line) {
            report(&mut findings, doc, idx, "R17", "`ask_question` UI is disabled — use plain chat turn (never instruct calling `ask_question`)");
        }
    }
    let allowed_first = doc.lines.first().is_some_and(|l| {
        re_allow().captures(l).is_some_and(|c| c.get(1).is_some_and(|m| m.as_str() == "R17"))
    });
    if kind == "skill" && matches!(sname, "tdq-spec" | "tdq-plan" | "tdq-qc-report") && !allowed_first {
        let prose = doc.lines.iter().enumerate().filter(|(i, _)| !doc.in_fence[*i]).map(|(_, l)| l.as_str()).collect::<Vec<_>>().join("\n");
        let pres = re_slot(&RE_PRES, r"(?i)\b(?:present|post|show|print|output)\b[^\n]{0,80}\b(?:summary|links?|clickable)\b").is_match(&prose);
        let chat = re_slot(&RE_CHAT, r"(?i)\b(?:plain\s+chat(?:\s+turn)?|in\s+chat|chat\s+turn|chat\s+reply|reply\s+in\s+chat|user(?:'s)?\s+reply)\b").is_match(&prose);
        if !(pres && chat) {
            findings.push(format!(
                "{}:1: [R17] {}/SKILL.md must instruct presenting summary/clickable links in a plain chat turn for approval",
                doc.path, sname
            ));
        }
    }
    log_msg(&format!("R17 {} → {} finding(s)", file_name_str(Path::new(&doc.path)), findings.len()));
    out.extend(findings);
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

fn r18_fenced_and_clean(lines: &[String]) -> (Vec<bool>, Vec<String>) {
    let (fence_re, cmt_re) = (re_fence(), re_html_comment());
    let (mut fenced_flags, mut clean_lines) = (Vec::with_capacity(lines.len()), Vec::with_capacity(lines.len()));
    let (mut fenced, mut in_cmt) = (false, false);
    for line in lines {
        if fence_re.is_match(line) {
            fenced = !fenced;
            fenced_flags.push(true);
            clean_lines.push(String::new());
            continue;
        }
        fenced_flags.push(fenced);
        if fenced {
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
            r"(?i)^(?:#{2,3}\s+(?:[34]\.(?:\s|$)|(?:\d+\.\s+)?(?:đã\s+test\s+gì|what\s+was\s+tested|chi\s+tiết\s+kỹ\s+thuật|technical\s+details|thời\s+gian|timing|phương\s+pháp\s+kiểm\s+chứng|verification\s+method|kết\s+quả\s+kiểm\s+chứng|verification\s+result|phát\s+hiện\s+chi\s+tiết|detailed\s+findings)\b)|\*\*(?:đã\s+test\s+gì|what\s+was\s+tested|phương\s+pháp\s+kiểm\s+chứng|verification\s+method|kết\s+quả\s+kiểm\s+chứng|verification\s+result|phát\s+hiện\s+chi\s+tiết|detailed\s+findings)\b)",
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
                continue;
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
        r"\d+(?:[.,]\d+)?\s*(?:[a-z]+\s+)?(?:MB|GB|KB|B|(?i:ms|s|sec|giây|phút|min|hours?|giờ|%|bytes?|tok(?:ens?)?|lines?|dòng|ký\s+tự|chars?|lỗi|bugs?|errors?|tests?|files?|tệp|tasks?|rows?|hàng|cases?|ca|lần|rps|qps|fps|mbps))",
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
    for sentence in split_r18_sentences(&plain) {
        if r18_has_concrete_metric(sentence) {
            continue;
        }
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

fn split_r18_sentences(text: &str) -> Vec<&str> {
    let mut out = Vec::new();
    let mut start = 0usize;
    let chars: Vec<(usize, char)> = text.char_indices().collect();
    let mut i = 0usize;
    while i < chars.len() {
        let (idx, ch) = chars[i];
        if matches!(ch, '.' | '!' | '?' | '…') && chars.get(i + 1).is_some_and(|(_, n)| n.is_whitespace()) {
            out.push(&text[start..idx + ch.len_utf8()]);
            i += 1;
            while i < chars.len() && chars[i].1.is_whitespace() { i += 1; }
            start = chars.get(i).map_or(text.len(), |(p, _)| *p);
            continue;
        }
        i += 1;
    }
    if start <= text.len() { out.push(&text[start..]); }
    out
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
    let meta_re = re_slot(&RE_META, r"(?i)^(?:[-*]\s+)?(?:\*\*)?(?:ngày|date|soul|lane|work\s+kind|domain|persona|secondary\s+lenses|dataset|confidence|mode\s+thực\s+thi|execution\s+mode|trạng\s+thái(?:\s+plan|\s+spec)?|status|req|request|mã\s+yêu\s+cầu|nhánh|branch|gói\s+cài\s+đặt(?:\s+cục\s+bộ)?|tệp\s+liên\s+quan|related\s+files)(?:\*\*)?\s*:");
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

fn r18_loi(lines: &[String], file_path: &str) -> Vec<(usize, String)> {
    static RE_MD: OnceLock<Regex> = OnceLock::new();
    let Some(kind) = r18_doc_kind(file_path, lines) else { return Vec::new(); };
    let (fenced, clean) = r18_fenced_and_clean(lines);
    let (stop, mut indices) = r18_zone1_indices(&clean, &fenced, kind, false);
    let callout = r18_extract_callout(&clean, &fenced, stop);
    if kind == "spec" && slug_at_least_sdd2(file_path) {
        let has_clean_callout = callout
            .as_ref()
            .is_some_and(|(_, b, _)| !b.replace('`', "").trim().is_empty());
        if has_clean_callout {
            indices = r18_zone1_indices(&clean, &fenced, kind, true).1;
        }
    }
    let mut loi = Vec::new();
    if let Some((st, ref body, _)) = callout {
        r18_check_callout_vague(lines, st, body, &mut loi);
    }
    let (mut total_words, mut total_bt, mut first_idx) = (0usize, 0usize, None);
    let allow_stat = is_investigate_doc(lines, Some(&fenced))
        || doc_domain(lines, Some(&fenced)).as_deref().is_some_and(|d| NON_CODE_STAT_DOMAINS.contains(&d));
    let callout_used = callout.as_ref().map(|c| c.2.clone()).unwrap_or_default();
    if let Some((st, ref body, _)) = callout {
        if !r18_line_allowed(lines, st) {
            first_idx = Some(st);
            let c_san = re_slot(&RE_MD, r"!?\[([^\]]*)\]\([^)]*\)").replace_all(body, "$1").trim().to_string();
            total_words += c_san.replace('`', "").split_whitespace().count();
            total_bt += re_inline_code().find_iter(&c_san).count();
            r18_check_raw_tech(&c_san, st + 1, &mut loi, allow_stat);
        }
    }
    for (st, block) in r18_group_zone1_items(lines, &clean, &callout_used, &indices) {
        if first_idx.is_none() { first_idx = Some(st); }
        let words = block.replace('`', "").split_whitespace().count();
        total_words += words;
        total_bt += re_inline_code().find_iter(&block).count();
        if words > 60 {
            loi.push((st + 1, format!("Zone-1 item has {} words (> 60) — split wall-of-text into shorter points", words)));
        }
        r18_check_raw_tech(&block, st + 1, &mut loi, allow_stat);
    }
    if let Some(fi) = first_idx {
        if total_words >= 20 && total_bt * 100 > 3 * total_words && !r18_line_allowed(lines, fi) {
            let rate = (total_bt as f64) * 100.0 / (total_words as f64);
            loi.push((fi + 1, format!("Zone-1 backtick density {}/{}w ({:.1}/100w > 3/100w) — reduce inline code in Zone 1", total_bt, total_words, rate)));
        }
    }
    loi
}

fn rule_r18(doc: &Doc, out: &mut Vec<String>) {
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

fn r19_has_skip(line: &str) -> bool {
    static RE_SKIP: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE_SKIP, r"<!--\s*spec-skip-r19([^>]*)-->")
        .captures_iter(line)
        .any(|cap| {
            cap.get(1)
                .and_then(|m| m.as_str().chars().next())
                .is_none_or(|c| !(c.is_ascii_alphanumeric() || matches!(c, '_' | '-')))
        })
}

fn r19_strip_inline_code(line: &str) -> std::borrow::Cow<'_, str> {
    static RE_BT: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE_BT, r"``(?:[^`]|`[^`])*``|`[^`]*`").replace_all(line, " ")
}

fn r19_has_allow(line: &str) -> bool {
    static RE_ALLOW: OnceLock<Regex> = OnceLock::new();
    if r19_has_skip(line) {
        return true;
    }
    re_slot(&RE_ALLOW, r"<!--\s*(?:doc-lint:\s*)?allow\s+R19([^>]*)-->")
        .captures_iter(line)
        .any(|cap| {
            cap.get(1)
                .and_then(|m| m.as_str().chars().next())
                .is_none_or(|c| !c.is_ascii_digit())
        })
}

fn r19_bare_is_spec(lines: &[String]) -> bool {
    for line in lines.iter().take(10) {
        let s = line.trim_start();
        if let Some(rest) = s.strip_prefix("# ") {
            return rest.trim().to_uppercase().starts_with("SPEC");
        }
    }
    false
}

fn r19_in_scope(file_path: &str, lines: &[String]) -> bool {
    static RE_SLUG: OnceLock<Regex> = OnceLock::new();
    static RE_SCOPE: OnceLock<Regex> = OnceLock::new();
    let norm = file_path.replace('\\', "/");
    let ten = norm.rsplit('/').next().unwrap_or(&norm);
    if !ten.ends_with(".md")
        || !re_slot(&RE_SLUG, r"^\d{4}-\d{2}-\d{2}-\d{4}").is_match(ten)
        || (ten.len() >= 15 && &ten[..15] < R19_MOC)
    {
        return false;
    }
    let Some((parent_dir, _)) = norm.rsplit_once('/') else {
        return r19_bare_is_spec(lines);
    };
    if norm.contains("docs/tdq/") {
        return re_slot(&RE_SCOPE, r"(?:^|/)docs/tdq/spec/[^/]+$").is_match(&norm);
    }
    parent_dir.rsplit('/').next() == Some("spec")
}

fn r19_has_file_waiver(lines: &[String], fenced: &[bool]) -> bool {
    static RE_1B: OnceLock<Regex> = OnceLock::new();
    static RE_7: OnceLock<Regex> = OnceLock::new();
    let h2_1b = re_slot(&RE_1B, r"(?i)^##\s+1b(?:\.|\s|$)");
    let h2_7 = re_slot(&RE_7, r"^##\s+7(?:\.|\s|$)");
    let hd_re = re_heading();
    let mut before_h2 = true;
    for (idx, line) in lines.iter().enumerate() {
        if fenced[idx] {
            continue;
        }
        let clean = r19_strip_inline_code(line);
        if r19_has_skip(&clean) {
            return true;
        }
        if hd_re.captures(line).is_some_and(|c| c[1].len() == 2) {
            before_h2 = false;
        }
        if before_h2 && r19_has_allow(&clean) {
            let nxt = lines.get(idx + 1).map(|s| s.trim()).unwrap_or("");
            if idx == 0 || !(h2_1b.is_match(nxt) || h2_7.is_match(nxt)) {
                return true;
            }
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
        if fenced[idx] {
            continue;
        }
        let Some(cap) = hd_re.captures(line) else {
            continue;
        };
        let level = cap[1].len();
        if let Some(st) = start {
            if level <= 2 {
                return Some((st, idx));
            }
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
            c if c == quote => {
                out.push('\\');
                out.push(c);
            }
            c if c.is_control() => out.push_str(&format!("\\x{:02x}", c as u32)),
            c => out.push(c),
        }
    }
    out.push(quote);
    out
}

fn r19_validate_1b_row(
    label: &str,
    row_idx: usize,
    cells: &[String],
    lines: &[String],
    fenced: &[bool],
    loi: &mut Vec<(usize, String)>,
) {
    static RE_ANGLE: OnceLock<Regex> = OnceLock::new();
    if r19_line_allowed(lines, fenced, row_idx) {
        return;
    }
    let st_owned = cells.get(1).map(|s| s.replace('*', "")).unwrap_or_default();
    let status = st_owned.trim_matches(|c: char| c == '`' || c == ' ').trim();
    if !matches!(status.to_lowercase().as_str(), "c\u{00f3}" | "b\u{1ecf}" | "yes" | "skip") {
        loi.push((
            row_idx + 1,
            format!("\u{00a7}1b row `{}` has status {} \u{2014} expected C\u{00d3}/B\u{1ece} or YES/SKIP", label, py_repr(status)),
        ));
    }
    let reason = cells.get(2).map(String::as_str).unwrap_or("").trim();
    let clean = reason.trim_matches(|c: char| matches!(c, '`' | '*' | ' ')).trim();
    if R19_PLACEHOLDER_REASONS.contains(&clean.to_lowercase().as_str())
        || re_slot(&RE_ANGLE, r"^<[^>]+>$").is_match(clean)
    {
        loi.push((
            row_idx + 1,
            format!("\u{00a7}1b row `{}` is missing a concrete reason in column 3", label),
        ));
    }
}

fn r19_allows_domain_grounding(lines: &[String], fenced: &[bool]) -> bool {
    if is_investigate_doc(lines, Some(fenced)) {
        return true;
    }
    doc_domain(lines, Some(fenced))
        .as_deref()
        .is_some_and(|d| !PRODUCT_UI_R19_DOMAINS.contains(&d))
}

fn r19_requires_ux_audit(lines: &[String], file_path: &str) -> bool {
    if file_path.is_empty() || !slug_at_least_sdd2(file_path) || is_investigate_doc(lines, None) {
        return false;
    }
    if doc_domain(lines, None)
        .as_deref()
        .is_some_and(|d| !SOFTWARE_R20_DOMAINS.contains(&d))
    {
        return false;
    }
    parse_spec_1c_slices(lines)
        .and_then(|s| s.archetype)
        .is_some_and(|a| matches!(a, "A2" | "A4"))
}

fn r19_check_1b_missing(
    sec_start: usize,
    lines: &[String],
    file_path: &str,
    counts: (bool, bool, bool, bool, usize),
    loi: &mut Vec<(usize, String)>,
) {
    let (allow_grounding, seen_res, seen_int, seen_ux, grounding_count) = counts;
    if !allow_grounding || grounding_count < 2 {
        if !seen_res {
            loi.push((sec_start + 1, "\u{00a7}1b roadmap table missing `Research` row".to_string()));
        }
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
    if r19_line_allowed(lines, fenced, sec_start) {
        return;
    }
    let allow_grounding = r19_allows_domain_grounding(lines, fenced);
    let (res_re, int_re) = (re_slot(&RE_RES, r"(?i)^research(?:\s+web)?$"), re_slot(&RE_INT, r"(?i)^interview$"));
    let ux_re = re_slot(&RE_UX, r"(?i)^pre[-\s]?spec[-\s]?ux[-\s]?audit$");
    let grd_re = re_slot(&RE_GRD, r"(?i)^(?:dataset\s+audit|source\s+triangulation|threat\s+(?:scope|model)|baseline\s+run)$");
    let (mut seen_res, mut seen_int, mut seen_ux, mut grounding_count) = (false, false, false, 0usize);
    for idx in (sec_start + 1)..sec_end {
        let stripped = clean_lines[idx].trim();
        if fenced[idx] || !stripped.starts_with('|') { continue; }
        let cells = r14_split_row(stripped);
        if cells.is_empty() || cells[0].chars().all(|c| matches!(c, '-' | ':' | ' ')) { continue; }
        let col0_owned = cells[0].replace('*', "");
        let col0 = col0_owned.trim_matches(|c: char| c == '`' || c == ' ').trim();
        if res_re.is_match(col0) {
            seen_res = true;
            r19_validate_1b_row("Research", idx, &cells, lines, fenced, loi);
        } else if int_re.is_match(col0) {
            seen_int = true;
            r19_validate_1b_row("Interview", idx, &cells, lines, fenced, loi);
            r19_crosscheck_brief_interview(idx, &cells, lines, file_path, loi);
        } else if ux_re.is_match(col0) {
            seen_ux = true;
            r19_validate_1b_row("PRE-SPEC-UX-AUDIT", idx, &cells, lines, fenced, loi);
        } else if allow_grounding && grd_re.is_match(col0) {
            grounding_count += 1;
            r19_validate_1b_row(col0, idx, &cells, lines, fenced, loi);
        }
    }
    r19_check_1b_missing(sec_start, lines, file_path, (allow_grounding, seen_res, seen_int, seen_ux, grounding_count), loi);
}

fn r19_is_empty_7_line(clean_line: &str) -> bool {
    static RE_DIV: OnceLock<Regex> = OnceLock::new();
    static RE_BUL: OnceLock<Regex> = OnceLock::new();
    let s = clean_line.trim();
    if s.is_empty() || re_slot(&RE_DIV, r"^[-*_]{3,}$").is_match(s) {
        return true;
    }
    if s.starts_with('(') && s.ends_with(')') && !s.contains('?') {
        return true;
    }
    let no_bul = re_slot(&RE_BUL, r"^\s*[-*]\s+").replace(s, "");
    let marker = no_bul
        .trim_matches(|c| matches!(c, '`' | '*' | '_' | ' '))
        .trim_end_matches('.')
        .trim()
        .to_lowercase();
    R19_EMPTY_7_MARKERS.contains(&marker.as_str())
}

fn r19_check_7(lines: &[String], clean_lines: &[String], fenced: &[bool], loi: &mut Vec<(usize, String)>) {
    static RE_7: OnceLock<Regex> = OnceLock::new();
    let Some((sec_start, sec_end)) = r19_find_h2_section(clean_lines, fenced, re_slot(&RE_7, r"^##\s+7(?:\.|\s|$)")) else {
        loi.push((1, "spec missing required `\u{00a7}7` (`## 7.`) open-questions section".to_string()));
        return;
    };
    if r19_line_allowed(lines, fenced, sec_start) {
        return;
    }
    for (idx, clean_line) in clean_lines.iter().enumerate().take(sec_end).skip(sec_start + 1) {
        if r19_line_allowed(lines, fenced, idx) {
            continue;
        }
        if !r19_is_empty_7_line(clean_line) {
            loi.push((
                idx + 1,
                "\u{00a7}7 must have no unresolved open questions \u{2014} resolve in interview before approving spec".to_string(),
            ));
        }
    }
}

fn r19_loi(lines: &[String], file_path: &str) -> Vec<(usize, String)> {
    if !r19_in_scope(file_path, lines) {
        return Vec::new();
    }
    let (fenced, clean_lines) = r18_fenced_and_clean(lines);
    if r19_has_file_waiver(lines, &fenced) {
        return Vec::new();
    }
    let mut loi = Vec::new();
    r19_check_1b(lines, &clean_lines, &fenced, &mut loi, file_path);
    r19_check_7(lines, &clean_lines, &fenced, &mut loi);
    loi
}

fn rule_r19(doc: &Doc, out: &mut Vec<String>) {
    static RE_SCOPE: OnceLock<Regex> = OnceLock::new();
    let abs_norm = lexical_abs_path(Path::new(&doc.path)).to_string_lossy().replace('\\', "/");
    if !re_slot(&RE_SCOPE, r"(?:^|/)docs/tdq/spec/[^/]+$").is_match(&abs_norm) {
        return;
    }
    let loi = r19_loi(&doc.lines, &doc.path);
    log_msg(&format!("R19 {} -> {} finding(s)", file_name_str(Path::new(&doc.path)), loi.len()));
    for (so_dong, msg) in loi {
        report(out, doc, so_dong - 1, "R19", &msg);
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum R20Status {
    Included,
    Deferred,
    NotApplicable,
    Unknown,
}

struct R20Slice {
    idx: usize,
    id: String,
    title: String,
    raw_status: String,
    status: R20Status,
    reason: String,
    oracle: String,
    ref_col: String,
}

struct Spec1cSummary {
    sec_start: usize,
    sec_end: usize,
    archetype: Option<&'static str>,
    slices: Vec<R20Slice>,
}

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
        let low_code = code.to_lowercase();
        let prefix_ok = s == low_code
            || s.strip_prefix(&low_code)
                .is_some_and(|rest| rest.starts_with(|c: char| c.is_whitespace() || matches!(c, ':' | '(' | '-')));
        if prefix_ok || aliases.contains(&s.as_str()) {
            return Some(code);
        }
    }
    None
}

fn r20_status_kind(raw: &str) -> R20Status {
    let cleaned = raw.replace('*', "");
    let low = cleaned.trim_matches(|c: char| c == '`' || c == ' ').trim().to_lowercase();
    if matches!(
        low.as_str(),
        "bắt buộc" | "có" | "đã đủ" | "included" | "mvp" | "yes"
    ) {
        R20Status::Included
    } else if matches!(
        low.as_str(),
        "trì hoãn" | "hoãn" | "deferred" | "no-go" | "không cần" | "p1" | "p2"
    ) {
        R20Status::Deferred
    } else if matches!(low.as_str(), "không áp dụng" | "n/a" | "not applicable") {
        R20Status::NotApplicable
    } else {
        R20Status::Unknown
    }
}

fn r20_1c_col_map(cells: &[String]) -> (Option<usize>, Option<usize>) {
    let lows: Vec<String> = cells.iter().map(|c| c.trim().to_lowercase()).collect();
    let oracle_idx = lows.iter().position(|c| c.contains("oracle"));
    let ref_idx = lows
        .iter()
        .position(|c| c.contains("đối chiếu") || c.contains("doi chieu") || c.contains("ref") || c.contains("§2"));
    (oracle_idx, ref_idx)
}

fn r20_build_slice(idx: usize, cells: &[String], oracle_idx: Option<usize>, ref_idx: Option<usize>) -> R20Slice {
    let sid = cells[0].replace('*', "").trim_matches(|c: char| c == '`' || c == ' ').trim().to_uppercase();
    let title = cells.get(1).map(|s| s.trim().to_string()).unwrap_or_default();
    let raw_st = cells.get(2).map(|s| s.replace('*', "")).unwrap_or_default().trim_matches(|c: char| c == '`' || c == ' ').trim().to_string();
    let reason = cells.get(3).map(|s| s.trim().to_string()).unwrap_or_default();
    let oracle = if let Some(oi) = oracle_idx {
        cells.get(oi).map(|s| s.trim().to_string()).unwrap_or_default()
    } else if cells.len() >= 6 {
        cells[4].trim().to_string()
    } else {
        String::new()
    };
    let ref_col = if let Some(ri) = ref_idx {
        cells.get(ri).map(|s| s.trim().to_string()).unwrap_or_default()
    } else if cells.len() >= 6 {
        cells[5].trim().to_string()
    } else if oracle_idx.is_none() && cells.len() >= 5 {
        cells[4].trim().to_string()
    } else {
        String::new()
    };
    let status = r20_status_kind(&raw_st);
    R20Slice { idx, id: sid, title, raw_status: raw_st, status, reason, oracle, ref_col }
}

fn parse_spec_1c_slices(lines: &[String]) -> Option<Spec1cSummary> {
    static RE_1C: OnceLock<Regex> = OnceLock::new();
    static RE_ARCH: OnceLock<Regex> = OnceLock::new();
    static RE_SEP: OnceLock<Regex> = OnceLock::new();
    let (fenced, clean_lines) = r18_fenced_and_clean(lines);
    let (sec_start, sec_end) = r19_find_h2_section(&clean_lines, &fenced, re_slot(&RE_1C, r"(?i)^##\s+1c(?:\.|\s|$)"))?;
    let arch_re = re_slot(&RE_ARCH, r"(?i)^(?:[-*]\s+)?(?:\*\*)?archetype(?:\*\*)?\s*:\s*(.+)$");
    let sep_re = re_slot(&RE_SEP, r"^\s*\|?\s*:?-{3,}");
    let (mut archetype, mut oracle_idx, mut ref_idx, mut slices) = (None, None, None, Vec::new());
    for idx in (sec_start + 1)..sec_end {
        if fenced[idx] { continue; }
        let stripped = clean_lines[idx].trim();
        if stripped.is_empty() { continue; }
        if archetype.is_none() {
            if let Some(cap) = arch_re.captures(stripped) {
                archetype = r20_normalize_archetype(&cap[1]);
                continue;
            }
        }
        if !stripped.starts_with('|') { continue; }
        let cells = r14_split_row(stripped);
        if cells.is_empty() || cells[0].chars().all(|c| matches!(c, '-' | ':' | ' ')) { continue; }
        let nxt = clean_lines.get(idx + 1).map(String::as_str).unwrap_or("");
        let h0 = cells[0].trim_matches(|c: char| matches!(c, '`' | '*' | ' ')).to_lowercase();
        if sep_re.is_match(nxt) || matches!(h0.as_str(), "id" | "#" | "mã") {
            (oracle_idx, ref_idx) = r20_1c_col_map(&cells);
            continue;
        }
        slices.push(r20_build_slice(idx, &cells, oracle_idx, ref_idx));
    }
    Some(Spec1cSummary { sec_start, sec_end, archetype, slices })
}

pub(crate) fn spec_1c_included_hints(lines: &[String]) -> Vec<(String, String, String)> {
    static RE_MID: OnceLock<Regex> = OnceLock::new();
    let mid_re = re_slot(&RE_MID, r"^M\d+$");
    let Some(summary) = parse_spec_1c_slices(lines) else {
        return Vec::new();
    };
    summary.slices.into_iter()
        .filter(|s| s.status == R20Status::Included && mid_re.is_match(&s.id))
        .map(|s| (s.id, s.title, s.ref_col))
        .collect()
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
    if is_investigate_doc(lines, Some(fenced)) { return false; }
    if doc_domain(lines, Some(fenced)).as_deref().is_some_and(|d| !SOFTWARE_R20_DOMAINS.contains(&d)) { return false; }
    let has_1c = r19_find_h2_section(clean_lines, fenced, re_slot(&RE_1C, r"(?i)^##\s+1c(?:\.|\s|$)")).is_some();
    let slug_ok = ten.len() >= 10 && ten.as_bytes()[..4].iter().all(u8::is_ascii_digit)
        && ten.as_bytes()[4] == b'-' && &ten[..10] >= R20_JARVIS_MOC;
    slug_ok || has_1c
}

fn r20_has_file_waiver(lines: &[String], fenced: &[bool]) -> bool {
    static RE_WAIVE: OnceLock<Regex> = OnceLock::new();
    let waive_re = re_slot(&RE_WAIVE, r"(?i)<!--\s*(?:(?:doc-lint:\s*)?allow\s+R20|spec-skip-r20)\s*:\s*([^>]+?)-->");
    for (idx, line) in lines.iter().enumerate() {
        if fenced[idx] { continue; }
        let clean = r19_strip_inline_code(line);
        if waive_re.captures(&clean).is_some_and(|c| c[1].trim().len() >= 8) {
            return true;
        }
    }
    false
}

fn r20_has_allow_a5(lines: &[String], fenced: &[bool]) -> bool {
    static RE_A5: OnceLock<Regex> = OnceLock::new();
    let a5_re = re_slot(&RE_A5, r"(?i)<!--\s*r20-allow-a5\s*:\s*([^>]+?)-->");
    for (idx, line) in lines.iter().enumerate() {
        if fenced[idx] { continue; }
        let clean = r19_strip_inline_code(line);
        if a5_re.captures(&clean).is_some_and(|c| c[1].trim().len() >= 5) {
            return true;
        }
    }
    false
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
        for (idx, line) in clean_lines.iter().enumerate() {
            if fenced[idx] || (idx >= sec1c.0 && idx < sec1c.1) || sec7.is_some_and(|(s, e)| idx >= s && idx < e) {
                continue;
            }
            if rx.is_match(line) {
                found.push(label);
                break;
            }
        }
    }
    found
}

fn r20_check_rows(summary: &Spec1cSummary, loi: &mut Vec<(usize, String)>) {
    static RE_MID: OnceLock<Regex> = OnceLock::new();
    static RE_ANGLE: OnceLock<Regex> = OnceLock::new();
    let mid_re = re_slot(&RE_MID, r"^M\d+$");
    let angle_re = re_slot(&RE_ANGLE, r"^<[^>]+>$");
    let mut seen = HashSet::new();
    for row in &summary.slices {
        let ln = row.idx + 1;
        if !mid_re.is_match(&row.id) || !seen.insert(row.id.as_str()) {
            loi.push((ln, format!("R20-1: invalid or duplicate `§1c` ID `{}` (expected unique `M<k>`)", row.id)));
        }
        if row.title.is_empty() {
            loi.push((ln, format!("R20-1: `§1c` row `{}` is missing slice description", row.id)));
        }
        if row.status == R20Status::Unknown {
            loi.push((ln, format!("R20-1: `§1c` row `{}` has invalid status {} (expected INCLUDED/CÓ, DEFERRED/TRÌ HOÃN, or N/A/KHÔNG ÁP DỤNG)", row.id, py_repr(&row.raw_status))));
        }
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

fn r20_check_counts_and_safety(summary: &Spec1cSummary, lines: &[String], clean_lines: &[String], fenced: &[bool], loi: &mut Vec<(usize, String)>) {
    static RE_7: OnceLock<Regex> = OnceLock::new();
    let ln = summary.sec_start + 1;
    let Some(arch) = summary.archetype else {
        loi.push((ln, "R20-1: `§1c` missing valid `Archetype:` (`A1`..`A5`)".to_string()));
        return;
    };
    let total = summary.slices.len();
    if total == 0 || (arch != "A5" && total < 3) {
        loi.push((ln, format!("R20-2: `§1c` for Archetype {} requires >= 3 `M<k>` rows (found {})", arch, total)));
    }
    let inc_rows: Vec<&R20Slice> = summary.slices.iter().filter(|s| s.status == R20Status::Included).collect();
    let na_count = summary.slices.iter().filter(|s| s.status == R20Status::NotApplicable).count();
    if total > 0 && (na_count == total || inc_rows.is_empty()) {
        loi.push((ln, "R20-3: `§1c` cannot mark 100% N/A or have 0 INCLUDED/CÓ rows".to_string()));
    } else if arch != "A5" && total > 0 && na_count * 100 > total * 40 {
        loi.push((ln, format!("R20-4: `§1c` N/A ratio {}/{} exceeds 40% cap for Archetype {}", na_count, total, arch)));
    }
    if arch == "A5" && !r20_has_allow_a5(lines, fenced) {
        let sec7 = r19_find_h2_section(clean_lines, fenced, re_slot(&RE_7, r"^##\s+7(?:\.|\s|$)"));
        let sigs = r20_detect_surface_signals(clean_lines, fenced, (summary.sec_start, summary.sec_end), sec7);
        if sigs.len() >= 2 {
            loi.push((ln, format!("R20-5: spec shows {} surface signals ({}) — cannot claim `A5` internal-refactor without `<!-- r20-allow-a5: <reason> -->`", sigs.len(), sigs.join(", "))));
        }
    }
    if let Some(safety_rx) = r20_safety_regex(arch).filter(|_| !inc_rows.is_empty()) {
        if !inc_rows.iter().any(|r| safety_rx.is_match(&format!("{} {}", r.title, r.reason))) {
            loi.push((ln, format!("R20-6: Archetype {} requires >= 1 INCLUDED/CÓ row covering core safety/recovery dimension", arch)));
        }
    }
}

fn r20_check_sdd2_ears_oracle(summary: &Spec1cSummary, file_path: &str, loi: &mut Vec<(usize, String)>) {
    static RE_EARS: OnceLock<Regex> = OnceLock::new();
    static RE_ORACLE: OnceLock<Regex> = OnceLock::new();
    let Some(arch) = summary.archetype else { return; };
    if !slug_at_least_sdd2(file_path) || !matches!(arch, "A2" | "A4") {
        return;
    }
    let inc_rows: Vec<&R20Slice> = summary.slices.iter().filter(|s| s.status == R20Status::Included).collect();
    if inc_rows.is_empty() {
        return;
    }
    let ears_re = re_slot(&RE_EARS, r"(?i)(?:\b(?:if|while)\b|\bnếu(?:\s+lỗi)?\b|\bkhi\s+đang\b)");
    let oracle_re = re_slot(&RE_ORACLE, r"(?i)\b(?:example[-_\s]?gwt|property|metric)\b");
    let ok = inc_rows.iter().any(|r| {
        ears_re.is_match(&format!("{} {}", r.title, r.reason))
            && oracle_re.is_match(&format!("{} {}", r.oracle, r.reason))
    });
    if !ok {
        loi.push((
            summary.sec_start + 1,
            format!(
                "R20-7: Archetype {} (>= {}) requires >= 1 INCLUDED row with IF/NẾU or WHILE/KHI ĐANG EARS clause and Oracle tag (Example-GWT/Property/Metric)",
                arch, SDD2_MOC
            ),
        ));
    }
}

fn r20_loi(lines: &[String], file_path: &str) -> Vec<(usize, String)> {
    let (fenced, clean_lines) = r18_fenced_and_clean(lines);
    if !r20_in_scope(file_path, lines, &clean_lines, &fenced) || r20_has_file_waiver(lines, &fenced) {
        return Vec::new();
    }
    let Some(summary) = parse_spec_1c_slices(lines) else {
        return vec![(1, "R20-1: build spec is missing required `## 1c.` MVP completeness section".to_string())];
    };
    let mut loi = Vec::new();
    r20_check_rows(&summary, &mut loi);
    r20_check_counts_and_safety(&summary, lines, &clean_lines, &fenced, &mut loi);
    r20_check_sdd2_ears_oracle(&summary, file_path, &mut loi);
    loi
}

fn rule_r20(doc: &Doc, out: &mut Vec<String>) {
    static RE_SCOPE: OnceLock<Regex> = OnceLock::new();
    let abs_norm = lexical_abs_path(Path::new(&doc.path)).to_string_lossy().replace('\\', "/");
    if !re_slot(&RE_SCOPE, r"(?:^|/)docs/tdq/spec/[^/]+$").is_match(&abs_norm) {
        return;
    }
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
    let oos_re = re_slot(&RE_OOS, r"(?i)·\s*(?:\*\*)?(?:ngoài\s+phạm\s+vi|ngoai\s+pham\s+vi|out\s+of\s+scope|giữ\s+nguyên)\b");
    let req_part = oos_re.split(req_body).next().unwrap_or(req_body);
    let exp_re = re_slot(&RE_EXP, r"(?i)§\s*1c\s*[#:]\s*(M\d+)\b");
    let bare_re = re_slot(&RE_BARE, r"(?i)\b(M\d+)\b");
    let opfx_re = re_slot(&RE_OPFX, r"§\s*[2-9][A-Za-z]?\s*[#:]\s*$");
    let explicit: Vec<String> = exp_re.captures_iter(req_part).map(|c| c[1].to_uppercase()).collect();
    let mut all_ids = explicit.clone();
    for cap in bare_re.captures_iter(req_part) {
        let m = cap.get(1).unwrap();
        if opfx_re.is_match(&req_part[..m.start()]) {
            continue;
        }
        let mid = m.as_str().to_uppercase();
        if !all_ids.contains(&mid) {
            all_ids.push(mid);
        }
    }
    (explicit, all_ids)
}

fn check_spec_1c_traceability(spec_lines: &[String], plan_doc: &Doc, plan_path: &str) -> Vec<String> {
    static RE_MID: OnceLock<Regex> = OnceLock::new();
    static RE_REQ: OnceLock<Regex> = OnceLock::new();
    if is_investigate_doc(spec_lines, None) { return Vec::new(); }
    let Some(summary) = parse_spec_1c_slices(spec_lines) else { return Vec::new(); };
    let mid_re = re_slot(&RE_MID, r"^M\d+$");
    let included: Vec<(&str, &str)> = summary.slices.iter()
        .filter(|s| s.status == R20Status::Included && mid_re.is_match(&s.id))
        .map(|s| (s.id.as_str(), s.title.as_str())).collect();
    if included.is_empty() { return Vec::new(); }
    let all_ids: HashSet<&str> = summary.slices.iter().filter(|s| mid_re.is_match(&s.id)).map(|s| s.id.as_str()).collect();
    let bad_status: HashMap<&str, &str> = summary.slices.iter()
        .filter(|s| matches!(s.status, R20Status::Deferred | R20Status::NotApplicable))
        .map(|s| (s.id.as_str(), s.raw_status.as_str())).collect();
    let req_re = re_slot(&RE_REQ, r"(?i)^\s*[-*]\s*(?:\*\*)?req(?:\*\*)?\s*:\s*(.+)$");
    let (mut mapped, mut errs) = (HashSet::new(), Vec::new());
    for task in extract_plan_tasks(plan_doc) {
        for (ln_idx, ln) in task.body {
            let Some(cap) = req_re.captures(ln) else { continue; };
            let (exp_ids, req_ids) = extract_req_m_ids(&cap[1]);
            for mid in &exp_ids {
                if !all_ids.contains(mid.as_str()) {
                    errs.push(format!("{}:{}: [R20] task {} `Req:` references unknown Spec `§1c` slice `{}`", plan_path, ln_idx + 1, task.id, mid));
                }
            }
            for mid in req_ids {
                if let Some(st) = bad_status.get(mid.as_str()) {
                    errs.push(format!("{}:{}: [R20] task {} `Req:` references {} Spec `§1c` slice `{}`", plan_path, ln_idx + 1, task.id, st, mid));
                }
                mapped.insert(mid);
            }
        }
    }
    for (mid, title) in included {
        if !mapped.contains(mid) {
            errs.push(format!("{}:1: [R20] Spec `§1c` INCLUDED slice `{}` ({}) is unmapped in Plan task `Req:` lines", plan_path, mid, title));
        }
    }
    errs
}

fn is_output_path(path: &Path) -> bool {
    let abs = lexical_abs_path(path).to_string_lossy().into_owned();
    let s = std::path::MAIN_SEPARATOR;
    let marks = [
        format!("{}docs{}tdq{}", s, s, s),
        format!("{}docs{}workinglog{}", s, s, s),
        format!("{}graphify-out{}", s, s),
    ];
    marks.iter().any(|m| abs.contains(m))
}

pub const R21_MOC: &str = "2026-12-13-0000";

/// Parse verified `<!-- interview-skip: <prd|deterministic|followup> — <reason >= 20 chars> -->` tag.
pub fn parse_interview_skip(text: &str) -> Option<(String, String)> {
    static RE_SKIP: OnceLock<Regex> = OnceLock::new();
    static RE_PH: OnceLock<Regex> = OnceLock::new();
    let cap = re_slot(&RE_SKIP, r"(?i)<!--\s*interview-skip:\s*(prd|deterministic|followup)\s*(?:—|–|-)\s*(.+?)\s*-->").captures(text)?;
    let kind = cap.get(1)?.as_str().trim().to_ascii_lowercase();
    let reason = cap.get(2)?.as_str().trim().to_string();
    let ph_re = re_slot(&RE_PH, r"(?i)^(?:tbd|todo|\.\.\.|n/a|-|—|<[^>]+>|\(trống\)|\(rỗng\))$"); // i18n-allow
    if reason.chars().count() < 20 || ph_re.is_match(&reason) {
        return None;
    }
    Some((kind, reason))
}

fn r21_extract_section<'a>(lines: &'a [String], h_re: &Regex) -> Option<Vec<&'a str>> {
    let mut start: Option<(usize, usize)> = None;
    for (idx, line) in lines.iter().enumerate() {
        let s = line.trim();
        if h_re.is_match(s) {
            let lvl = s.bytes().take_while(|&b| b == b'#').count();
            start = Some((idx + 1, lvl));
            break;
        }
    }
    let (s_idx, s_lvl) = start?;
    let mut body = Vec::new();
    for line in lines.iter().skip(s_idx) {
        let s = line.trim();
        if s.starts_with('#') {
            let lvl = s.bytes().take_while(|&b| b == b'#').count();
            if lvl <= s_lvl {
                break;
            }
        }
        body.push(line.as_str());
    }
    Some(body)
}

fn r21_concrete_items(section: Option<Vec<&str>>) -> Vec<String> {
    static RE_BUL: OnceLock<Regex> = OnceLock::new();
    static RE_PH: OnceLock<Regex> = OnceLock::new();
    let Some(lines) = section else { return Vec::new() };
    let bul = re_slot(&RE_BUL, r"^\s*(?:[-*]|\d+\.)\s*");
    let ph = re_slot(&RE_PH, r"(?i)^(?:tbd|todo|\.\.\.|n/a|-|—|<[^>]+>|\(trống\)|\(rỗng\))$"); // i18n-allow
    let mut out = Vec::new();
    let (mut in_fence, mut fence_ch, mut fence_len) = (false, '`', 0usize);
    for raw in lines {
        let trimmed = raw.trim();
        if !in_fence {
            if let Some(ch) = trimmed.chars().next().filter(|&c| c == '`' || c == '~') {
                let flen = trimmed.chars().take_while(|&c| c == ch).count();
                if flen >= 3 {
                    in_fence = true;
                    fence_ch = ch;
                    fence_len = flen;
                    continue;
                }
            }
        } else {
            let flen = trimmed.chars().take_while(|&c| c == fence_ch).count();
            if flen >= fence_len && trimmed.chars().skip(flen).all(char::is_whitespace) {
                in_fence = false;
            }
            continue;
        }
        let s = bul.replace(raw, "").trim().to_string();
        if s.is_empty() || s.starts_with("<!--") || s.starts_with('#') || s.starts_with("|---") {
            continue;
        }
        let clean = s.trim_matches(|c: char| matches!(c, '`' | '*' | '_' | ' ')).trim().to_string();
        if clean.chars().count() < 10 || ph.is_match(&clean) {
            continue;
        }
        out.push(clean);
    }
    out
}

fn r21_is_substantive_qa(line: &str) -> bool {
    static RE_META: OnceLock<Regex> = OnceLock::new();
    static RE_SUB: OnceLock<Regex> = OnceLock::new();
    static RE_QA_MARK: OnceLock<Regex> = OnceLock::new();
    if line.chars().count() < 20 {
        return false;
    }
    let qa_mark = re_slot(
        &RE_QA_MARK,
        r"(?i)(?:\?|->|→|\bQ\d+\b|\bA\d*\s*(?:\([^)]*\))?\s*:|\b(?:user|hỏi|đáp|trả\s+lời|chốt|chọn|quyết\s+định|answer|decided|confirmed|rejected|loại\s+bỏ)\b)", // i18n-allow
    );
    if !qa_mark.is_match(line) {
        return false;
    }
    let meta = re_slot(
        &RE_META,
        r"(?i)\b(?:muc_qc|mức\s+qc|swarm|opt-in|output\s+format|định\s+dạng\s+đầu\s+ra|lane\s+chọn|workflow|mode\s+thực\s+thi|execution\s+mode|branch|commit)\b", // i18n-allow
    );
    let sub = re_slot(
        &RE_SUB,
        r"(?i)\b(?:api|auth|rủi\s+ro|risk|edge|lỗi|error|fallback|rollback|schema|contract|gate|hook|lint|cache|scale|latency|security|bảo\s+mật|phạm\s+vi|scope|widget|markdown|ui|ux|version|build|binary|cài\s+đặt|chặn|miễn\s+trừ|giả\s+định|đánh\s+đổi|trade-?off|kiến\s+trúc)\b", // i18n-allow
    );
    !(meta.is_match(line) && !sub.is_match(line))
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
        let Some(cap) = re_slot(&RE_SLUG, r"(?:^|/)docs/tdq/brief/(\d{4}-\d{2}-\d{2}-\d{4})-[^/]+\.md$").captures(&norm) else {
            return Vec::new();
        };
        if cap.get(1).map(|m| m.as_str()).unwrap_or("") < R21_MOC {
            return Vec::new();
        }
        if lines.first().is_some_and(|l| re_allow().captures(l).is_some_and(|c| c.get(1).is_some_and(|m| m.as_str() == "R21"))) {
            return Vec::new();
        }
    }
    let text = lines.join("\n");
    let skip = parse_interview_skip(&text);
    let mut loi = Vec::new();
    if r21_concrete_items(r21_extract_section(lines, re_slot(&RE_ORIG, r"(?i)^#{2,3}\s+(?:nguyên\s+văn|original\s+request)\b"))).is_empty() { // i18n-allow
        loi.push((1, "brief missing concrete `## Nguyên văn` section".to_string())); // i18n-allow
    }
    if r21_concrete_items(r21_extract_section(lines, re_slot(&RE_SCOPE, r"(?i)^#{2,3}\s+(?:b3\b|phạm\s+vi\s+đã\s+chốt|hiểu\s+bài|hiểu\s*&\s*kiến\s+thức|settled\s+scope)"))).is_empty() { // i18n-allow
        loi.push((1, "brief missing concrete `### B3` or `### Phạm vi đã chốt` section".to_string())); // i18n-allow
    }
    let risks = r21_concrete_items(r21_extract_section(lines, re_slot(&RE_RISK, r"(?i)^#{2,3}\s+(?:giả\s+định\s*&\s*bẫy|assumptions?\s*&\s*traps?|pre-mortem)"))); // i18n-allow
    let min_risks = if skip.is_some() { 2 } else { 1 };
    if risks.len() < min_risks {
        loi.push((1, format!("brief requires `### Giả định & Bẫy` with >= {} concrete entry/entries", min_risks))); // i18n-allow
    }
    if skip.is_none() {
        let qa = r21_concrete_items(r21_extract_section(lines, re_slot(&RE_QA, r"(?i)^#{2,3}\s+(?:hỏi\s+đáp|q&a)\b"))); // i18n-allow
        if !qa.iter().any(|ln| r21_is_substantive_qa(ln)) {
            loi.push((1, "brief `## Hỏi đáp` must record >= 1 substantive Q&A decision (or a verified `<!-- interview-skip: ... -->` tag)".to_string())); // i18n-allow
        }
    }
    loi
}

pub fn check_brief_r21_file(path: &Path, enforce_always: bool) -> Vec<String> {
    let Ok(raw) = fs::read_to_string(path) else {
        return vec![format!("brief unreadable: {}", path.display())];
    };
    let lines: Vec<String> = raw.lines().map(str::to_string).collect();
    let pstr = path.to_string_lossy();
    check_brief_r21_lines(&lines, &pstr, enforce_always)
        .into_iter()
        .map(|(ln, msg)| format!("{}:{}: [R21] {}", pstr, ln, msg))
        .collect()
}

fn rule_r21(doc: &Doc, out: &mut Vec<String>) {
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
    spec_lines
        .iter()
        .take(15)
        .find_map(|ln| {
            let raw = brief_re.captures(ln)?.get(1)?.as_str().trim_matches(|c: char| matches!(c, '`' | '*' | '_'));
            let cand = spec_dir.join(raw);
            if cand.is_file() {
                return Some(cand);
            }
            if let Some(root) = proj_root {
                let alt = root.join(raw);
                if alt.is_file() {
                    return Some(alt);
                }
            }
            Some(cand)
        })
        .unwrap_or_else(|| spec_dir.join("..").join("brief").join(file_name_str(Path::new(file_path))))
}

fn r19_crosscheck_brief_interview(row_idx: usize, cells: &[String], spec_lines: &[String], file_path: &str, loi: &mut Vec<(usize, String)>) {
    static RE_SPEC_SLUG: OnceLock<Regex> = OnceLock::new();
    if file_path.is_empty() || cells.len() < 2 {
        return;
    }
    let norm = lexical_abs_path(Path::new(file_path)).to_string_lossy().replace('\\', "/");
    let Some(cap) = re_slot(&RE_SPEC_SLUG, r"(?:^|/)docs/tdq/spec/(\d{4}-\d{2}-\d{2}-\d{4})-[^/]+\.md$").captures(&norm) else {
        return;
    };
    if cap.get(1).map(|m| m.as_str()).unwrap_or("") < R21_MOC {
        return;
    }
    let status = cells[1].trim_matches(|c: char| matches!(c, '`' | '*' | ' ')).to_uppercase();
    if status != "CÓ" && status != "YES" { // i18n-allow
        return;
    }
    let brief_path = resolve_spec_brief_path(spec_lines, file_path);
    if !brief_path.is_file() {
        loi.push((row_idx + 1, format!("§1b claims `Interview | CÓ` but linked Brief not found: {}", brief_path.display()))); // i18n-allow
        return;
    }
    let Ok(raw) = fs::read_to_string(&brief_path) else {
        loi.push((row_idx + 1, format!("§1b claims `Interview | CÓ` but linked Brief unreadable: {}", brief_path.display()))); // i18n-allow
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

fn lint_doc(doc: &Doc) -> Vec<String> {
    let mut out = Vec::new();
    if is_output_path(Path::new(&doc.path)) {
        rule_r8(doc, &mut out);
        rule_r10(doc, &mut out);
        rule_r11(doc, &mut out);
        rule_r12(doc, &mut out);
        rule_r14(doc, &mut out);
        rule_r15(doc, &mut out);
        rule_r16(doc, &mut out);
        rule_r18(doc, &mut out);
        rule_r19(doc, &mut out);
        rule_r20(doc, &mut out);
        rule_r21(doc, &mut out);
        rule_cli_docs(doc, &mut out);
    } else {
        rule_r1(doc, &mut out);
        rule_r2(doc, &mut out);
        rule_r3(doc, &mut out);
        rule_r4(doc, &mut out);
        rule_r5(doc, &mut out);
        rule_r6(doc, &mut out);
        rule_r7(doc, &mut out);
        rule_r8(doc, &mut out);
        rule_r9(doc, &mut out);
        rule_r10(doc, &mut out);
        rule_r11(doc, &mut out);
        rule_r15(doc, &mut out);
        rule_cli_docs(doc, &mut out);
        rule_r17(doc, &mut out);
    }
    out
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
    let cf_re = re_slot(&RE_CF, r"(?:^|[|])\s*(?:[-*]\s*)?(Để|Ra|Kiểm|Không dùng cho)\s*:");
    let masked = mask_inline_code_keep_len(text);
    let hits: Vec<(usize, usize, &'static str)> = cf_re
        .captures_iter(&masked)
        .filter_map(|cap| {
            let full = cap.get(0)?;
            let key = CONTRACT_FIELDS.iter().copied().find(|&k| k == &cap[1])?;
            Some((full.start(), full.end(), key))
        })
        .collect();
    for (pos, &(_, val_start, key)) in hits.iter().enumerate() {
        let mut val_end = text.len();
        if let Some(&(next_start, _, _)) = hits.get(pos + 1) {
            val_end = val_end.min(next_start);
        }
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
    let split_re = re_slot(&RE_SPLIT, r"(?:\s*[—–]\s*|\s+)(Để|Ra|Kiểm|Không dùng cho)\s*:");
    let (head_raw, tail) = if let Some(cap) = split_re.captures(rest) {
        let full = cap.get(0).unwrap();
        let key = cap.get(1).unwrap();
        (rest[..full.start()].trim(), rest[key.start()..].trim())
    } else {
        (rest.trim(), "")
    };
    let head = head_raw.strip_suffix("(mcp)").map_or(head_raw, str::trim);
    (head.trim_matches(|c| c == '`' || c == '*').to_string(), tail)
}

fn plan_contracts(lines: &[String]) -> HashMap<String, (usize, HashSet<&'static str>)> {
    let mut blocks = HashMap::new();
    for (i, line) in lines.iter().enumerate() {
        let stripped = line.trim();
        let Some(rest) = stripped.strip_prefix("- Dùng:") else { continue };
        let (clean_name, inline_tail) = parse_dung_header(rest.trim());
        let mut fields = HashSet::new();
        if !inline_tail.is_empty() {
            extract_contract_fields(inline_tail, &mut fields);
        }
        let end = (i + 1 + CONTRACT_SCAN).min(lines.len());
        for body_line in &lines[i + 1..end] {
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
        problems.push(format!(
            "{}:1: [R8] plan missing the section `## Cụm song song` — mandatory in every plan; \"một cụm vì <lý do>\" is still valid",
            plan_path
        ));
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
    let spec_str = spec_path.to_string_lossy();
    let plan_str = plan_path.to_string_lossy();
    let spec = Doc::load(&spec_str).map_err(|e| vec![format!("--pair: cannot read the file ({})", e)])?;
    let plan_doc = Doc::load(&plan_str).map_err(|e| vec![format!("--pair: cannot read the file ({})", e)])?;
    let rows = spec3b_rows(&spec).filter(|r| !r.is_empty());
    let has_1c_inc = !spec_1c_included_hints(&spec.lines).is_empty();
    if rows.is_none() && !has_1c_inc {
        return Err(vec![format!("{}:1: [R8] the spec has no §3b table to pair against", spec_str)]);
    }
    let problems = check_pair_contracts(&spec, &plan_doc, &plan_str, rows.as_deref().unwrap_or(&[]));
    if problems.is_empty() {
        Ok(())
    } else {
        Err(problems)
    }
}

fn run_pair(spec_path: &str, plan_path: &str) -> i32 {
    log_msg(&format!(
        "pairing {} ↔ {}",
        file_name_str(Path::new(spec_path)),
        file_name_str(Path::new(plan_path))
    ));
    let Ok(spec) = Doc::load(spec_path).map_err(|e| eprintln!("--pair: cannot read the file ({})", e)) else {
        return 1;
    };
    let Ok(plan_doc) = Doc::load(plan_path).map_err(|e| eprintln!("--pair: cannot read the file ({})", e)) else {
        return 1;
    };
    let rows = spec3b_rows(&spec).filter(|r| !r.is_empty());
    let has_1c_inc = !spec_1c_included_hints(&spec.lines).is_empty();
    if rows.is_none() && !has_1c_inc {
        println!("{}:1: [R8] the spec has no §3b table to pair against", spec_path);
        return 1;
    }
    let problems = check_pair_contracts(&spec, &plan_doc, plan_path, rows.as_deref().unwrap_or(&[]));
    for p in &problems {
        println!("{}", p);
    }
    if problems.is_empty() { 0 } else { 1 }
}

fn collect_md_paths(raw_args: &[String]) -> Vec<String> {
    let mut out = BTreeSet::new();
    for raw in raw_args {
        let p = Path::new(raw);
        if p.is_dir() {
            let mut stack = vec![p.to_path_buf()];
            while let Some(dir) = stack.pop() {
                let Ok(rd) = fs::read_dir(&dir) else { continue };
                let mut entries: Vec<PathBuf> = rd.flatten().map(|e| e.path()).collect();
                entries.sort();
                for ent in entries {
                    if ent.is_dir() {
                        stack.push(ent);
                    } else if ent.file_name().and_then(|n| n.to_str()).is_some_and(|n| n.ends_with(".md")) {
                        out.insert(ent.to_string_lossy().into_owned());
                    }
                }
            }
        } else if raw.ends_with(".md") {
            out.insert(raw.clone());
        }
    }
    out.into_iter().collect()
}

/// Lint markdown files in memory, returning `(exit_code, diagnostics)`.
pub fn lint_files_in_memory(files: &[PathBuf], root: &Path) -> (i32, Vec<String>) {
    let mut paths: Vec<String> = files.iter().map(|p| p.to_string_lossy().into_owned()).collect();
    paths.sort();
    paths.dedup();
    let mut problems = Vec::new();
    for path in &paths {
        match Doc::load(path) {
            Ok(doc) => problems.extend(lint_doc(&doc)),
            Err(err) => problems.push(format!("⚠️ {}", err)),
        }
    }
    problems.extend(check_token_budget_r13(&paths, root));
    let code = if problems.is_empty() { 0 } else { 1 };
    (code, problems)
}

fn lint_collected_paths(paths: &[String], default_root: &Path) -> i32 {
    let names = paths.iter().map(|p| file_name_str(Path::new(p))).collect::<Vec<_>>().join(", ");
    log_msg(&format!("lint {} file: {}", paths.len(), names));
    let mut problems = Vec::new();
    for path in paths {
        let Ok(doc) = Doc::load(path).map_err(|err| eprintln!("⚠️ {}", err)) else {
            return 1;
        };
        let loi = lint_doc(&doc);
        if !loi.is_empty() {
            log_msg(&format!("{} → {} violation(s)", file_name_str(Path::new(path)), loi.len()));
        }
        problems.extend(loi);
    }
    problems.extend(check_token_budget_r13(paths, default_root));
    for line in &problems {
        println!("{}", line);
    }
    let rc = if problems.is_empty() { 0 } else { 1 };
    log_msg(&format!("done — {} violation(s) total, exit {}", problems.len(), rc));
    rc
}

fn help_text() -> &'static str {
    "Usage: doc_lint.py <file.md or directory> | --pair <spec.md> <plan.md>\n\n\
Options:\n  \
  --pair <spec.md> <plan.md>  Check capability contracts and R15 across a spec/plan pair\n  \
  -h, --help                  Show this help message and exit"
}

/// Dispatch `tdq lint ...` CLI subcommands with full R1-R19 parity.
pub fn run_doc_lint_cmd(args: &[String], default_root: &Path) -> i32 {
    if args.iter().any(|a| matches!(a.as_str(), "-h" | "--help")) {
        println!("{}", help_text());
        return 0;
    }
    if args.first().map(String::as_str) == Some("--pair") {
        if args.len() != 3 {
            eprintln!("Usage: doc_lint.py --pair <spec.md> <plan.md>");
            return EXIT_SYNTAX;
        }
        return run_pair(&args[1], &args[2]);
    }
    if args.is_empty() {
        eprintln!("Usage: doc_lint.py <file.md or directory> | --pair <spec> <plan>");
        return EXIT_SYNTAX;
    }
    if args.iter().any(|a| a.starts_with('-') && !Path::new(a).exists()) {
        return DELEGATE_EXIT;
    }
    let missing: Vec<&String> = args.iter().filter(|p| !Path::new(p).exists()).collect();
    if !missing.is_empty() {
        for p in missing {
            eprintln!("⚠️ not found: {}", p);
        }
        return EXIT_SYNTAX;
    }
    let paths = collect_md_paths(args);
    lint_collected_paths(&paths, default_root)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_in_memory_r1_r5_r8_r14_r18() {
        let tmp = env::temp_dir().join(format!("tdq_doc_lint_unit_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs").join("tdq").join("spec")).unwrap();
        fs::create_dir_all(tmp.join("docs").join("tdq").join("reports")).unwrap();

        let bad_md = tmp.join("bad.md");
        let long_s = format!("# T\n\n## Steps\n1. One\n3. Three\n\n{}end.\n", "word ".repeat(42));
        fs::write(&bad_md, long_s).unwrap();
        let (rc, diags) = lint_files_in_memory(&[bad_md], &tmp);
        assert_eq!(rc, 1);
        assert!(diags.iter().any(|d| d.contains("[R1]")));
        assert!(diags.iter().any(|d| d.contains("[R5]")));

        let bad_rep = tmp.join("docs").join("tdq").join("reports").join("2026-11-30-1607-demo.md");
        fs::write(&bad_rep, "# R\n\n> **Tóm tắt dễ hiểu:** Hệ thống cũ còn vài lỗi.\n\n- Sửa `scripts/doc_lint.py`.\n").unwrap();
        let (rc2, d2) = lint_files_in_memory(&[bad_rep], &tmp);
        assert_eq!(rc2, 1);
        assert!(d2.iter().any(|d| d.contains("[R18]")));

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_tdq_cli_flag_validation_in_bugs_doc() {
        let tmp = env::temp_dir().join(format!("tdq_doc_lint_cli_unit_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("scripts")).unwrap();
        fs::create_dir_all(tmp.join("docs").join("tdq").join("bugs")).unwrap();
        fs::write(tmp.join("scripts").join("tdq_state.py"), "import argparse\nap = argparse.ArgumentParser()\nap.add_argument('--json', action='store_true')\n").unwrap();
        fs::write(tmp.join("scripts").join("tdq_bench.py"), "import argparse\nap = argparse.ArgumentParser()\n").unwrap();
        let bug = tmp.join("docs").join("tdq").join("bugs").join("BUG.md");
        fs::write(&bug, "# Bugs\n\n- Ok: `tdq state get --json`\n- BenchOk: `tdq bench simulate --help`\n- Bad: `tdq state get --nonexistent-flag`\n").unwrap();
        let (rc, diags) = lint_files_in_memory(&[bug], &tmp);
        assert_eq!(rc, 1);
        assert_eq!(diags.len(), 1);
        assert!(diags[0].contains("--nonexistent-flag"));
        let _ = fs::remove_dir_all(&tmp);
    }

    fn build_r19_fixture(sec_1b: Option<&str>, sec_7: Option<&str>) -> String {
        let mut lines = vec![
            "# SPEC — R19 Parity Fixture".to_string(),
            "Ngày: 2026-12-01 · Bản: 1.0 · Lane: full".to_string(),
            "Work kind: build".to_string(),
            "> **Tóm tắt dễ hiểu:** Ngắn gọn rõ ràng, không dùng đường dẫn hay tham số dòng lệnh.".to_string(),
            "## 1. Mục tiêu & phạm vi".to_string(),
            "- Kiểm tra cấu trúc đặc tả mới.".to_string(),
        ];
        if let Some(s1b) = sec_1b {
            lines.push(s1b.to_string());
        }
        lines.extend([
            "## 2b. Ranh giới module".to_string(),
            "| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào |".to_string(),
            "|---|---|---|---|".to_string(),
            "| lint | `doc_lint_cmd.rs` | none | 5 |".to_string(),
            "## 2c. Luồng hoạt động & Sơ đồ kiến trúc".to_string(),
            "Tài liệu tách riêng nội dung tổng quan và chi tiết kỹ thuật.".to_string(),
            "## 3b. Năng lực & công cụ".to_string(),
            "| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |".to_string(),
            "|---|---|---|---|".to_string(),
            "| `tdq-spec` | plugin | NỀN | workflow |".to_string(),
            "## 3d. Mental Model cho Fresher Dev".to_string(),
            "- Cổng soát trước khi lập kế hoạch.".to_string(),
            "## 6. QC & Definition of Done".to_string(),
            "| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |".to_string(),
            "|---|---|---|---|---|".to_string(),
            "| Q1 | R19 | exit 0 | 0 | fix |".to_string(),
        ]);
        if let Some(s7) = sec_7 {
            lines.push(s7.to_string());
        }
        lines.join("\n") + "\n"
    }

    #[test]
    fn test_r19_scope_moc_exemptions_and_findings() {
        assert_eq!(R19_MOC, "2026-12-01-1546");
        let ok_1b = "## 1b. Lộ trình\n| Bước/phase | Chạy? | Vì sao |\n|---|---|---|\n| Research web | CÓ | Checked repo |\n| Interview | BỎ | Clear scope |";
        let bad_txt = build_r19_fixture(None, Some("## 7. Câu hỏi còn mở\n- Should we support X?"));
        let bad_lines: Vec<String> = bad_txt.lines().map(str::to_string).collect();

        // Pre-MOC & non-spec documents exempt
        assert!(r19_loi(&bad_lines, "docs/tdq/spec/2026-12-01-1545-old.md").is_empty());
        assert!(r19_loi(&bad_lines, "docs/tdq/plan/2026-12-01-1546-demo.md").is_empty());
        assert!(r19_loi(&bad_lines, "docs/tdq/artifacts/x/spec/2026-12-01-1546-demo.md").is_empty());

        // Missing §1b + unresolved §7 detected with exact line & messages
        let errs = r19_loi(&bad_lines, "docs/tdq/spec/2026-12-01-1546-demo.md");
        assert_eq!(errs.len(), 2);
        assert!(errs[0].1.contains("§1b"));
        assert!(errs[1].1.contains("§7 must have no unresolved open questions"));

        // Invalid status uses Python single-quote repr, placeholder reason flagged
        let bad_rows = "## 1b. Lộ trình\n| Bước | Chạy? | Vì sao |\n|---|---|---|\n| Research | CÓ/BỎ | <lý do> |\n| Interview | MAYBE | TBD |";
        let bad_row_txt = build_r19_fixture(Some(bad_rows), Some("## 7. Câu hỏi còn mở\n(Không có — done.)"));
        let row_lines: Vec<String> = bad_row_txt.lines().map(str::to_string).collect();
        let row_errs = r19_loi(&row_lines, "2026-12-01-1546-bare.md");
        assert!(row_errs.iter().any(|(_, m)| m.contains("'CÓ/BỎ'")));
        assert!(row_errs.iter().any(|(_, m)| m.contains("'MAYBE'")));
        assert!(row_errs.iter().filter(|(_, m)| m.contains("missing a concrete reason")).count() == 2);

        // Escape hatches: file-level spec-skip-r19 & allow R19, line-above allow R19, invalid suffixes rejected
        let skip_lines: Vec<String> = format!("<!-- spec-skip-r19 -->\n{}", bad_txt).lines().map(str::to_string).collect();
        assert!(r19_loi(&skip_lines, "docs/tdq/spec/2026-12-01-1546-demo.md").is_empty());
        let bad_skip: Vec<String> = format!("<!-- spec-skip-r19-extra -->\n{}", bad_txt).lines().map(str::to_string).collect();
        assert!(!r19_loi(&bad_skip, "docs/tdq/spec/2026-12-01-1546-demo.md").is_empty());
        let bad_allow: Vec<String> = format!("<!-- doc-lint: allow R190 -->\n{}", bad_txt).lines().map(str::to_string).collect();
        assert!(!r19_loi(&bad_allow, "docs/tdq/spec/2026-12-01-1546-demo.md").is_empty());

        // In-memory lint_files_in_memory integration with clean spec
        let tmp = env::temp_dir().join(format!("tdq_doc_lint_r19_unit_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs").join("tdq").join("spec")).unwrap();
        let ok_spec = tmp.join("docs").join("tdq").join("spec").join("2026-12-01-1546-ok.md");
        let ok_txt = build_r19_fixture(Some(ok_1b), Some("## 7. Câu hỏi còn mở\n- Không có."));
        fs::write(&ok_spec, ok_txt).unwrap();
        let (rc, diags) = lint_files_in_memory(&[ok_spec], &tmp);
        assert_eq!(rc, 0, "unexpected diags: {:?}", diags);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_p1_r19_backtick_zero_space_r11_fence_and_r16_plain_summary() {
        assert_eq!(OPT_V242_MOC, "2026-12-08-2113");
        assert!(r19_has_skip("<!--spec-skip-r19-->"));
        assert!(!r19_has_skip("<!--spec-skip-r19-extra-->"));
        let bad_txt = build_r19_fixture(None, Some("## 7. Open\n- Unresolved?"));
        let inline_bt = bad_txt.replace(
            "- Kiểm tra cấu trúc đặc tả mới.",
            "- Mentions `<!-- spec-skip-r19 -->` and `` `<!-- doc-lint: allow R19 -->` ``.",
        );
        let bt_lines: Vec<String> = inline_bt.lines().map(str::to_string).collect();
        assert_eq!(r19_loi(&bt_lines, "docs/tdq/spec/2026-12-08-2113-bt.md").len(), 2);
        let zspace: Vec<String> = format!("<!--spec-skip-r19-->\n{}", bad_txt).lines().map(str::to_string).collect();
        assert!(r19_loi(&zspace, "docs/tdq/spec/2026-12-08-2113-zs.md").is_empty());

        let r11_doc = Doc::from_text(
            "docs/tdq/spec/2026-12-08-2113-r11.md".into(),
            "```\npython3 -m pytest tests/test_foo.py -k bar\n```\n<!-- doc-lint: allow R4 -->\n- Run `tests/test_bad.py`.\n<!-- doc-lint: allow R11 -->\n- Waived `tests/test_waived.py`.\n",
        );
        let mut r11_out = Vec::new();
        rule_r11(&r11_doc, &mut r11_out);
        assert_eq!(r11_out.len(), 1);
        assert!(r11_out[0].contains(":5: [R11]"));

        let r16_lines: Vec<String> = "# SPEC\n\n> **Plain summary:** Clear summary with plain English words.\n\n## 1. Goal\n"
            .lines().map(str::to_string).collect();
        assert!(r16_loi(&r16_lines, "docs/tdq/spec/2026-12-08-2113-en.md").is_empty());
    }

    #[test]
    fn test_p1_en_i18n_needs_template_and_help() {
        let tmp = env::temp_dir().join(format!("tdq_doc_lint_en_unit_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs").join("tdq").join("spec")).unwrap();
        fs::create_dir_all(tmp.join("skills").join("tdq-qc-report")).unwrap();
        fs::create_dir_all(tmp.join("skills").join("tdq-build")).unwrap();
        let en_spec = tmp.join("docs").join("tdq").join("spec").join("2026-12-08-2113-en.md");
        fs::write(&en_spec, concat!(
            "# SPEC — English\n\nDate: 2026-12-08 · Lane: full · Work kind: build\n\n",
            "> **Plain summary:** Short English summary describing the architectural plan clearly.\n\n",
            "## 1b. Roadmap\n| Step | Run? | Why |\n|---|---|---|\n",
            "| Research | YES | Checked code |\n| Interview | SKIP | Scope locked |\n\n",
            "## 2b. Module Boundaries\n| Mod | Files | Deps | Out |\n|---|---|---|---|\n| core | `a.rs` | none | 1 |\n\n",
            "## 3b. Capabilities\n| Skill | Source | Verdict | Reason |\n|---|---|---|---|\n",
            "| `dataviz` | user | USE | charts |\n| `bg` | plugin | BACKGROUND | active |\n",
            "| `x` | user | NO | different domain |\n| `y` | user | NO | not installed |\n",
            "| Rest | Brief | BACKGROUND/NO | see Brief capability table |\n\n",
            "## 6. QC\n| # | Check | Pass condition | Measured before | Fallback |\n|---|---|---|---|---|\n",
            "| Q1 | Speed | <= 10 ms | 20 ms | cache |\n\n## 7. Open Questions\nNo open questions.\n",
        )).unwrap();
        let (rc, diags) = lint_files_in_memory(&[en_spec], &tmp);
        assert_eq!(rc, 0, "unexpected diags: {:?}", diags);

        let qc_skill = tmp.join("skills").join("tdq-qc-report").join("SKILL.md");
        fs::write(&qc_skill, "---\nname: tdq-qc-report\n---\n\n# QC\n\n## Steps\n1. Present summary in plain chat.\n\nDone when: ok.\nNext step: stop.\n").unwrap();
        let (rc_qc, d_qc) = lint_files_in_memory(&[qc_skill], &tmp);
        assert_eq!(rc_qc, 1);
        assert!(d_qc.iter().any(|d| d.contains("[R7]")));
        assert_eq!(run_doc_lint_cmd(&["--help".into()], &tmp), 0);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_p1_r14_r15_pair_exports_and_v242_plan_oracle_ownership() {
        let tmp = env::temp_dir().join(format!("tdq_doc_lint_p14_unit_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs").join("tdq").join("spec")).unwrap();
        fs::create_dir_all(tmp.join("docs").join("tdq").join("plan")).unwrap();
        let r14 = r14_check_text("## 6. QC\n| # | Item | Điều kiện PASS |\n|---|---|---|\n| Q1 | Size | <= 50 MB |\n", "2026-12-08-2113-s.md");
        assert_eq!(r14.len(), 1);

        let bad_plan = tmp.join("docs").join("tdq").join("plan").join("2026-12-08-2113-bad.md");
        fs::write(&bad_plan, concat!(
            "# PLAN\n\nNgày: 2026-12-08 · Lane: full\n\n## Phân bổ Model & Effort\n| Pha |\n|---|\n| implement / qc / report |\n\n",
            "## Ownership Map\n| Contract | Owner | Users |\n|---|---|---|\n",
            "| `c1` | `src/a.py` (`T1.1`) | `T1.2` |\n| `c2` | `src/b.py` (`T9.9`) | `T1.1` |\n\n",
            "- [ ] **T1.1** One — Test: `true`\n  - Req: `§1` · Ngoài phạm vi: `GIỮ NGUYÊN` x\n  - Chạm: `src/a.py`\n  - Giao tiếp: Produces: `c1`\n",
            "  - Neo & Công cụ: `Edit` `src/a.py`\n  - Trước → Sau: a -> b\n  - Tiêu chí chấp nhận (EARS): KHI run, HỆ THỐNG PHẢI ok\n  - Logic: do a\n  - Ca góc hiểm & Assert: `assert x == 1`\n",
            "- [ ] **T1.2** Two — Test: `echo ok && exit 0`\n  - Req: `§2` · Ngoài phạm vi: `GIỮ NGUYÊN` x\n  - Chạm: `src/b.py`\n  - Giao tiếp: Consumes: `c1` | Produces: `c2`\n",
            "  - Neo & Công cụ: `Edit` `src/b.py`\n  - Trước → Sau: a -> b\n  - Tiêu chí chấp nhận (EARS): KHI run, HỆ THỐNG PHẢI ok\n  - Logic: do b\n  - Ca góc hiểm & Assert: `assert y == 1`\n",
        )).unwrap();
        let errs = r15_check_plan_file(&bad_plan).unwrap_err();
        assert!(errs.iter().any(|e| e.contains("trivial dummy Test command (true)")));
        assert!(errs.iter().any(|e| e.contains("trivial dummy Test command (bare echo)")));
        assert!(errs.iter().any(|e| e.contains("phantom") || e.contains("unknown owner task `T9.9`")));

        let pre_plan = tmp.join("docs").join("tdq").join("plan").join("2026-12-08-1231-pre.md");
        fs::write(&pre_plan, fs::read_to_string(&bad_plan).unwrap()).unwrap();
        assert!(r15_check_plan_file(&pre_plan).is_ok());

        let spec_p = tmp.join("docs").join("tdq").join("spec").join("2026-12-08-2113-s.md");
        fs::write(&spec_p, "# SPEC\n## 3b. Năng lực\n| S | N | Verdict | R |\n|---|---|---|---|\n| `x` | u | BACKGROUND | active |\n").unwrap();
        let ok_plan = tmp.join("docs").join("tdq").join("plan").join("2026-12-08-2113-ok.md");
        fs::write(&ok_plan, concat!(
            "# PLAN\n\nNgày: 2026-12-08 · Lane: full\n\n## Phân bổ Model & Effort\n| Pha |\n|---|\n| implement / qc / report |\n\n",
            "## Cụm song song\nMột cụm.\n\n## Ownership Map\n| Contract | Owner | Users |\n|---|---|---|\n",
            "| `c1` | `src/a.py` (`T1.1`) | `T1.2` |\n| `c2` | `src/b.py` (`T1.2`) | `T1.1` |\n\n",
            "- [ ] **T1.1** One — Test: `pytest -q && echo PASS`\n  - Req: `§1` · Ngoài phạm vi: `GIỮ NGUYÊN` x\n  - Chạm: `src/a.py`\n  - Giao tiếp: Produces: `c1`\n",
            "  - Neo & Công cụ: `Edit` `src/a.py`\n  - Trước → Sau: a -> b\n  - Tiêu chí chấp nhận (EARS): KHI run, HỆ THỐNG PHẢI ok\n  - Logic: do a\n  - Ca góc hiểm & Assert: `assert x == 1`\n",
            "- [ ] **T1.2** Two — Test: `cargo test --locked doc_lint -q`\n  - Req: `§2` · Ngoài phạm vi: `GIỮ NGUYÊN` x\n  - Chạm: `src/b.py`\n  - Giao tiếp: Consumes: `c1` | Produces: `c2`\n",
            "  - Neo & Công cụ: `Edit` `src/b.py`\n  - Trước → Sau: a -> b\n  - Tiêu chí chấp nhận (EARS): KHI run, HỆ THỐNG PHẢI ok\n  - Logic: do b\n  - Ca góc hiểm & Assert: `assert y == 1`\n",
        )).unwrap();
        assert!(lint_pair_paths(&spec_p, &ok_plan).is_ok());
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_r20_multidomain_and_1c_traceability() {
        assert_eq!(R20_JARVIS_MOC, "2026-12-12");
        assert!(tdq_group_extra_flags("domains").contains(&"--persona"));
        assert!(tdq_group_extra_flags("domains").contains(&"--cwd"));
        assert!(tdq_group_extra_flags("domains").contains(&"--role"));

        let r16_ok = "# R\nDomain: security · Persona: AppSec · Lane: full · Work kind: investigate · Date: 2026-12-12 · Tag: v1\n> **Plain summary:** Found CVSS:9.8 and CWE:89 across N:5000 split 1:10 safely.\n## 3. Timing\nDone.\n";
        let r16_lines: Vec<String> = r16_ok.lines().map(str::to_string).collect();
        assert!(r16_loi(&r16_lines, "docs/tdq/reports/2026-12-12-0000-ok.md").is_empty());

        let r18_ok = "# R\nDomain: finance-quant\nDataset: bars.parquet\nConfidence: High\n> **Plain summary:** Strategy achieved sharpe_ratio(1.85) and p_value(0.02) on sample.\n**Phương pháp kiểm chứng:**\n- Ran `scripts/bt.py` with `--strict`.\n";
        let r18_lines: Vec<String> = r18_ok.lines().map(str::to_string).collect();
        assert!(r18_loi(&r18_lines, "docs/tdq/reports/2026-12-12-0000-q.md").is_empty());

        let a2_ok = "# SPEC\nDate: 2026-12-12 · Domain: hardware-iot · Lane: full\nWork kind: build\n## 1c. MVP\nArchetype: A2\n| ID | Slice | Status | Reason |\n|---|---|---|---|\n| M1 | Control | INCLUDED | Single lease |\n| M2 | Watchdog & E-Stop | CÓ | Safe-zero latch |\n| M3 | Telemetry | DEFERRED | Backlog P2 |\n";
        let a2_lines: Vec<String> = a2_ok.lines().map(str::to_string).collect();
        assert!(r20_loi(&a2_lines, "docs/tdq/spec/2026-12-12-0000-a2.md").is_empty());

        let a5_spoof = "# SPEC\nDate: 2026-12-12 · Lane: full\nWork kind: build\n## 1. Goal\n- Build React modal and /api/checkout webhook.\n## 1c. MVP\nArchetype: A5\n| ID | Slice | Status | Reason |\n|---|---|---|---|\n| M1 | Cleanup | INCLUDED | Refactor helper |\n";
        let spoof_lines: Vec<String> = a5_spoof.lines().map(str::to_string).collect();
        assert!(r20_loi(&spoof_lines, "docs/tdq/spec/2026-12-12-0000-a5.md").iter().any(|(_, m)| m.contains("R20-5")));

        let waive_lines: Vec<String> = "<!-- doc-lint: allow R20: legacy opt-out -->\n# SPEC\nDate: 2026-12-12\nWork kind: build\n".lines().map(str::to_string).collect();
        assert!(r20_loi(&waive_lines, "docs/tdq/spec/2026-12-12-0000-w.md").is_empty());
    }

    #[test]
    fn test_r21_red_team_allow_waiver_fence_and_meta_blocking() {
        let allow_stub: Vec<String> = "<!-- doc-lint: allow R21: bypass attempt -->\n# Brief\n## Nguyên văn\nShort.\n" // i18n-allow
            .lines().map(str::to_string).collect();
        let p = "docs/tdq/brief/2026-12-13-1900-bypass.md";
        assert!(check_brief_r21_lines(&allow_stub, p, false).is_empty());
        assert!(!check_brief_r21_lines(&allow_stub, p, true).is_empty());

        let fence_qa: Vec<String> = concat!(
            "# Brief\n## Nguyên văn\nUpgrade plain chat interview gate cleanly.\n", // i18n-allow
            "### Phạm vi đã chốt\n- Block ask_question UI globally via Rust hook.\n", // i18n-allow
            "### Giả định & Bẫy\n- Risk one: legacy slugs must stay green.\n", // i18n-allow
            "## Hỏi đáp\n```text\n- Q1: Fake fenced question? -> Fake answer\n```\n", // i18n-allow
        ).lines().map(str::to_string).collect();
        assert!(!check_brief_r21_lines(&fence_qa, p, true).is_empty());

        let narrative_qa: Vec<String> = concat!(
            "# Brief\n## Nguyên văn\nUpgrade plain chat interview gate cleanly.\n", // i18n-allow
            "### Phạm vi đã chốt\n- Block ask_question UI globally via Rust hook.\n", // i18n-allow
            "### Giả định & Bẫy\n- Risk one: legacy slugs must stay green.\n", // i18n-allow
            "## Hỏi đáp\n- Plain narrative paragraph describing background details only.\n", // i18n-allow
        ).lines().map(str::to_string).collect();
        assert!(!check_brief_r21_lines(&narrative_qa, p, true).is_empty());

        let meta_spec_qa: Vec<String> = concat!(
            "# Brief\n## Nguyên văn\nUpgrade plain chat interview gate cleanly.\n", // i18n-allow
            "### Phạm vi đã chốt\n- Block ask_question UI globally via Rust hook.\n", // i18n-allow
            "### Giả định & Bẫy\n- Risk one: legacy slugs must stay green.\n", // i18n-allow
            "## Hỏi đáp\n- Q1: Which workflow mode and swarm branch for this spec? -> main\n", // i18n-allow
        ).lines().map(str::to_string).collect();
        assert!(!check_brief_r21_lines(&meta_spec_qa, p, true).is_empty());
    }

    #[test]
    fn test_sdd2_m7_r14_r15_r16_r18_rules() {
        assert_eq!(SDD2_MOC, "2026-12-14-0000");
        assert!(match_anti2("assert bool(x)").is_some());
        assert!(match_anti2("assert len(items) > -1").is_some());
        assert!(is_product_source_path("scripts/deploy.sh"));
        assert!(is_product_source_path("db/schema.sql"));
        assert!(is_product_source_path("web/App.svelte"));
        assert!(is_product_source_path("mobile/Main.kt"));
        assert!(!is_product_source_path("docs/tdq/reports/2026-12-14-0000-r.html"));

        let sdd2_spec = "docs/tdq/spec/2026-12-14-0100-demo.md";
        assert!(!r16_has_line_ref("Listening on port :8080 cleanly", true));
        assert!(r16_has_line_ref("See src/app.py:42 cleanly", true));
        let r16_dense: Vec<String> = "# Spec\n> **Plain summary:** `a` `b` `c` `d` across twenty words total here now.\n".lines().map(str::to_string).collect();
        assert!(!r16_loi(&r16_dense, sdd2_spec).is_empty());

        let r18_vague: Vec<String> = "# Spec\n> **Tóm tắt dễ hiểu:** Đợt 2 còn vài lỗi cần xử lý thêm.\n## 1. Mục tiêu\nChạm `scripts/a.py`.\n".lines().map(str::to_string).collect(); // i18n-allow
        let r18_msgs = r18_loi(&r18_vague, sdd2_spec);
        assert!(r18_msgs.iter().any(|(_, m)| m.contains("vague boilerplate phrase")), "r18_msgs={:?}", r18_msgs);
        assert!(!r18_msgs.iter().any(|(_, m)| m.contains("backtick") || m.contains("line")));

        let r14_ok: Vec<String> = "## 6. Nghiệm thu\n| ID | Hạng mục | Tiêu chí đạt | Đo trước | Dự phòng nếu trượt |\n|---|---|---|---|---|\n| Q1 | [INV] Đủ hàng | >= 2 bảng liên kết | | |\n".lines().map(str::to_string).collect(); // i18n-allow
        assert!(r14_loi(&r14_ok, sdd2_spec).is_empty());
        let r14_bad: Vec<String> = "## 6. Nghiệm thu\n| ID | Hạng mục | Tiêu chí đạt | Đo trước | Dự phòng nếu trượt |\n|---|---|---|---|---|\n| Q1 | Độ trễ | <= 250 ms | | |\n".lines().map(str::to_string).collect(); // i18n-allow
        assert!(!r14_loi(&r14_bad, sdd2_spec).is_empty());
    }

    #[test]
    fn test_sdd2_m7_r19_r20_and_compact_contract() {
        let sdd2_spec = "docs/tdq/spec/2026-12-14-0100-demo.md";
        let miss_ux: Vec<String> = "# Spec\nDomain: code-build\nWork kind: build\n## 1b. Pre-Spec\n| Bước | Chạy? | Vì sao |\n|---|---|---|\n| Research web | BỎ | Known |\n| Interview | BỎ | Clear |\n## 1c. MVP\nArchetype: A2\n".lines().map(str::to_string).collect(); // i18n-allow
        assert!(r19_loi(&miss_ux, sdd2_spec).iter().any(|(_, m)| m.contains("PRE-SPEC-UX-AUDIT")));

        let bad_1c: Vec<String> = "# Spec\nDomain: code-build\nWork kind: build\n## 1c. MVP\nArchetype: A2\n| ID | Slice | Status | Tiêu chí EARS | Oracle | Ref |\n|---|---|---|---|---|---|\n| M1 | Control | INCLUDED | Luôn giữ log sạch | Tự kiểm | §2#1 |\n| M2 | Watchdog safety | INCLUDED | Luôn bật watchdog | Tự kiểm | §2#2 |\n| M3 | Telemetry | DEFERRED | Backlog P2 | Deferred | - |\n".lines().map(str::to_string).collect(); // i18n-allow
        let r20_errs = r20_loi(&bad_1c, sdd2_spec);
        assert!(r20_errs.iter().any(|(_, m)| m.contains("R20-7")), "r20_errs={:?}", r20_errs);

        let good_1c: Vec<String> = "# Spec\nDomain: code-build\nWork kind: build\n## 1c. MVP\nArchetype: A2\n| ID | Slice | Status | Tiêu chí EARS | Oracle | Ref |\n|---|---|---|---|---|---|\n| M1 | Control loop | INCLUDED | KHI lệnh tới -> PHẢI xử lý | Property: monotonic | §2#1 |\n| M2 | Watchdog & E-Stop | INCLUDED | NẾU LỖI timeout -> PHẢI về safe-zero | Example-GWT: timeout forces safe-zero | §2#2 |\n| M3 | Telemetry | DEFERRED | Backlog P2 | Deferred | - |\n".lines().map(str::to_string).collect(); // i18n-allow
        assert_eq!(r20_loi(&good_1c, sdd2_spec), Vec::new());

        let compact_plan: Vec<String> = concat!(
            "### 1. Task\n",
            "- Dùng: tdq-code — Để: implement rule | Ra: clean code | Kiểm: cargo test\n",
            "  Không dùng cho: out-of-scope refactor\n",
            "- Dùng: tdq-plan — Để: plan\n",
        ).lines().map(str::to_string).collect();
        let contracts = plan_contracts(&compact_plan);
        assert_eq!(contracts.len(), 2);
        let (_, code_fields) = contracts.get("tdq-code").expect("tdq-code contract");
        assert_eq!(code_fields.len(), 4);
        let (_, plan_fields) = contracts.get("tdq-plan").expect("tdq-plan contract");
        assert_eq!(plan_fields.len(), 1);
    }
}
