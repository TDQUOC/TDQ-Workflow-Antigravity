//! Rust CLI implementation for `tdq lint` (`doc_lint.py`) enforcing R1-R21.

mod cli_docs;
mod core_rules;
mod plan_rules;
mod spec_rules;
mod vi_prose;

#[allow(dead_code)]
pub(crate) use plan_rules::{is_cham_label, lint_pair_paths, r15_check_plan_file};
#[allow(dead_code)]
pub(crate) use spec_rules::{r14_check_text, spec_1c_included_hints};
pub use spec_rules::{check_brief_r21_file, check_brief_r21_lines, parse_interview_skip, R21_MOC};

use crate::cli::DELEGATE_EXIT;
use crate::storage::now_iso_utc;
use regex::Regex;
use std::collections::BTreeSet;
use std::env;
use std::fs;
use std::path::{Component, Path, PathBuf};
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
        env::current_dir().unwrap_or_else(|_| PathBuf::from(".")).join(raw)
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
    p.parent().and_then(|d| d.file_name()).and_then(|n| n.to_str()).unwrap_or("").to_string()
}

fn file_name_str(p: &Path) -> String {
    p.file_name().and_then(|n| n.to_str()).unwrap_or("").to_string()
}

fn skill_line_limit(skill: &str) -> Option<usize> {
    match skill {
        "tdq-intake" => Some(148),
        "tdq-spec" | "tdq-deep" | "tdq-qc-report" => Some(100),
        "tdq-plan" | "tdq-setup" => Some(132),
        "tdq-build" => Some(174),
        "tdq-status" | "tdq-browser-research" => Some(60),
        "tdq-conventions" => Some(209),
        "tdq-check-status" | "tdq-lean" => Some(80),
        "tdq-browser-test" => Some(85),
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

fn fence_step(line: &str, active: Option<(char, usize)>) -> (Option<(char, usize)>, bool) {
    let trimmed = line.trim();
    if let Some((ch, flen)) = active {
        let got = trimmed.chars().take_while(|&c| c == ch).count();
        if got >= flen && trimmed.chars().skip(got).all(char::is_whitespace) {
            (None, true)
        } else {
            (Some((ch, flen)), true)
        }
    } else if let Some(ch) = trimmed.chars().next().filter(|&c| c == '`' || c == '~') {
        let flen = trimmed.chars().take_while(|&c| c == ch).count();
        if flen >= 3 { (Some((ch, flen)), true) } else { (None, false) }
    } else {
        (None, false)
    }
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
        let mut active = None;
        for line in &lines {
            let (next_a, cur) = fence_step(line, active);
            active = next_a;
            in_fence.push(cur);
        }
        Self { path, lines, in_fence }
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
                heads.push((cap[1].len(), cap[2].trim().to_lowercase(), i));
            }
        }
        let mut out = Vec::with_capacity(heads.len());
        for (pos, (level, title, start)) in heads.iter().enumerate() {
            let end = heads
                .iter()
                .skip(pos + 1)
                .find(|(next_lvl, _, _)| next_lvl <= level)
                .map_or(self.lines.len(), |(_, _, s)| *s);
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

fn doc_domain(lines: &[String], in_fence: Option<&[bool]>) -> Option<String> {
    static RE: OnceLock<Regex> = OnceLock::new();
    let dom_re = re_slot(&RE, r"(?i)(?:^|[\s·|*])Domain\*{0,2}\s*:\s*\*{0,2}`?([A-Za-z0-9][A-Za-z0-9_:-]*)`?");
    let mut active = None;
    for (i, line) in lines.iter().take(15).enumerate() {
        let is_f = in_fence.map_or_else(|| {
            let (na, cur) = fence_step(line, active);
            active = na;
            cur
        }, |f| f.get(i).copied().unwrap_or(false));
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
    let wk_re = re_slot(&RE, r"(?i)\bWork\s+kind\*{0,2}\s*:\s*\*{0,2}`?(build|investigate)\b");
    let mut active = None;
    for (i, line) in lines.iter().take(15).enumerate() {
        let is_f = in_fence.map_or_else(|| {
            let (na, cur) = fence_step(line, active);
            active = na;
            cur
        }, |f| f.get(i).copied().unwrap_or(false));
        if is_f {
            continue;
        }
        if let Some(cap) = wk_re.captures(line) {
            return cap[1].eq_ignore_ascii_case("investigate");
        }
    }
    false
}

fn slug_at_least_sdd2(file_path: &str) -> bool {
    static RE_SLUG: OnceLock<Regex> = OnceLock::new();
    let norm = file_path.replace('\\', "/");
    let ten = norm.rsplit('/').next().unwrap_or(&norm);
    re_slot(&RE_SLUG, r"^\d{4}-\d{2}-\d{2}-\d{4}").is_match(ten)
        && ten.is_char_boundary(15)
        && &ten[..15] >= SDD2_MOC
}

fn is_output_path(path: &Path) -> bool {
    let abs = lexical_abs_path(path).to_string_lossy().into_owned();
    let s = std::path::MAIN_SEPARATOR;
    [
        format!("{}docs{}tdq{}", s, s, s),
        format!("{}docs{}workinglog{}", s, s, s),
        format!("{}graphify-out{}", s, s),
    ]
    .iter()
    .any(|m| abs.contains(m))
}

fn lint_doc(doc: &Doc) -> Vec<String> {
    let mut out = Vec::new();
    if is_output_path(Path::new(&doc.path)) {
        spec_rules::rule_r8(doc, &mut out);
        spec_rules::rule_r10(doc, &mut out);
        core_rules::rule_r11(doc, &mut out);
        core_rules::rule_r12(doc, &mut out);
        spec_rules::rule_r14(doc, &mut out);
        plan_rules::rule_r15(doc, &mut out);
        vi_prose::rule_r16(doc, &mut out);
        vi_prose::rule_r18(doc, &mut out);
        spec_rules::rule_r19(doc, &mut out);
        spec_rules::rule_r20(doc, &mut out);
        spec_rules::rule_r21(doc, &mut out);
        cli_docs::rule_cli_docs(doc, &mut out);
    } else {
        core_rules::rule_r1(doc, &mut out);
        core_rules::rule_r2(doc, &mut out);
        core_rules::rule_r3(doc, &mut out);
        core_rules::rule_r4(doc, &mut out);
        core_rules::rule_r5(doc, &mut out);
        core_rules::rule_r6(doc, &mut out);
        core_rules::rule_r7(doc, &mut out);
        spec_rules::rule_r8(doc, &mut out);
        core_rules::rule_r9(doc, &mut out);
        spec_rules::rule_r10(doc, &mut out);
        core_rules::rule_r11(doc, &mut out);
        plan_rules::rule_r15(doc, &mut out);
        cli_docs::rule_cli_docs(doc, &mut out);
        core_rules::rule_r17(doc, &mut out);
    }
    out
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
    problems.extend(core_rules::check_token_budget_r13(&paths, root));
    let code = if problems.is_empty() { 0 } else { 1 };
    (code, problems)
}

fn lint_collected_paths(paths: &[String], default_root: &Path, show_warn: bool) -> i32 {
    let names = paths.iter().map(|p| file_name_str(Path::new(p))).collect::<Vec<_>>().join(", ");
    log_msg(&format!("lint {} file: {}", paths.len(), names));
    let mut problems = Vec::new();
    let mut warnings = Vec::new();
    for path in paths {
        let Ok(doc) = Doc::load(path).map_err(|err| eprintln!("⚠️ {}", err)) else {
            return 1;
        };
        let loi = lint_doc(&doc);
        if !loi.is_empty() {
            log_msg(&format!("{} → {} violation(s)", file_name_str(Path::new(path)), loi.len()));
        }
        problems.extend(loi);
        warnings.extend(vi_prose::r18_calque_warnings(&doc.lines, &doc.path));
    }
    problems.extend(core_rules::check_token_budget_r13(paths, default_root));
    for w in &warnings {
        log_msg(w);
    }
    for line in &problems {
        println!("{}", line);
    }
    if show_warn {
        for w in &warnings {
            println!("{}", w);
        }
    }
    let rc = if problems.is_empty() { 0 } else { 1 };
    log_msg(&format!("done — {} violation(s) total, exit {}", problems.len(), rc));
    rc
}

fn help_text() -> &'static str {
    "Usage: doc_lint.py [--warn] <file.md or directory> | --pair <spec.md> <plan.md>\n\n\
Options:\n  \
  --warn                      Print non-blocking Zone-1 style warnings to stdout (exit 0)\n  \
  --pair <spec.md> <plan.md>  Check capability contracts and R15 across a spec/plan pair\n  \
  -h, --help                  Show this help message and exit"
}

/// Dispatch `tdq lint ...` CLI subcommands with full R1-R21 parity.
pub fn run_doc_lint_cmd(args: &[String], default_root: &Path) -> i32 {
    if args.iter().any(|a| matches!(a.as_str(), "-h" | "--help")) {
        println!("{}", help_text());
        return 0;
    }
    let show_warn = args.iter().any(|a| a == "--warn");
    let rest: Vec<String> = args.iter().filter(|a| a.as_str() != "--warn").cloned().collect();
    if rest.first().map(String::as_str) == Some("--pair") {
        if rest.len() != 3 {
            eprintln!("Usage: doc_lint.py --pair <spec.md> <plan.md>");
            return EXIT_SYNTAX;
        }
        return plan_rules::run_pair(&rest[1], &rest[2]);
    }
    if rest.is_empty() {
        eprintln!("Usage: doc_lint.py [--warn] <file.md or directory> | --pair <spec> <plan>");
        return EXIT_SYNTAX;
    }
    if rest.iter().any(|a| a.starts_with('-') && !Path::new(a).exists()) {
        return DELEGATE_EXIT;
    }
    let missing: Vec<&String> = rest.iter().filter(|p| !Path::new(p).exists()).collect();
    if !missing.is_empty() {
        for p in missing {
            eprintln!("⚠️ not found: {}", p);
        }
        return EXIT_SYNTAX;
    }
    let paths = collect_md_paths(&rest);
    lint_collected_paths(&paths, default_root, show_warn)
}

#[cfg(test)]
mod tests {
    use super::*;
    use super::cli_docs::tdq_group_extra_flags;
    use super::core_rules::rule_r11;
    use super::plan_rules::{is_product_source_path, match_anti2, plan_contracts};
    use super::spec_rules::{r14_loi, r19_has_skip, r19_loi, r20_loi};
    use super::vi_prose::{r16_has_line_ref, r16_loi, r18_loi, vi_split_sentences, vi_split_words, vi_word_count};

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
            "| lint | `doc_lint_cmd/mod.rs` | none | 5 |".to_string(),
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
            "| Q1 | R19 | exit 0 | 0 ms | fix |".to_string(),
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

        assert!(r19_loi(&bad_lines, "docs/tdq/spec/2026-12-01-1545-old.md").is_empty());
        assert!(r19_loi(&bad_lines, "docs/tdq/plan/2026-12-01-1546-demo.md").is_empty());
        assert!(r19_loi(&bad_lines, "docs/tdq/artifacts/x/spec/2026-12-01-1546-demo.md").is_empty());

        let errs = r19_loi(&bad_lines, "docs/tdq/spec/2026-12-01-1546-demo.md");
        assert_eq!(errs.len(), 2);
        assert!(errs[0].1.contains("§1b"));
        assert!(errs[1].1.contains("§7 must have no unresolved open questions"));

        let bad_rows = "## 1b. Lộ trình\n| Bước | Chạy? | Vì sao |\n|---|---|---|\n| Research | CÓ/BỎ | <lý do> |\n| Interview | MAYBE | TBD |";
        let bad_row_txt = build_r19_fixture(Some(bad_rows), Some("## 7. Câu hỏi còn mở\n(Không có — done.)"));
        let row_lines: Vec<String> = bad_row_txt.lines().map(str::to_string).collect();
        let row_errs = r19_loi(&row_lines, "2026-12-01-1546-bare.md");
        assert!(row_errs.iter().any(|(_, m)| m.contains("'CÓ/BỎ'")));
        assert!(row_errs.iter().any(|(_, m)| m.contains("'MAYBE'")));
        assert_eq!(row_errs.iter().filter(|(_, m)| m.contains("missing a concrete reason")).count(), 2);

        let skip_lines: Vec<String> = format!("<!-- spec-skip-r19 -->\n{}", bad_txt).lines().map(str::to_string).collect();
        assert!(r19_loi(&skip_lines, "docs/tdq/spec/2026-12-01-1546-demo.md").is_empty());
        let bad_skip: Vec<String> = format!("<!-- spec-skip-r19-extra -->\n{}", bad_txt).lines().map(str::to_string).collect();
        assert!(!r19_loi(&bad_skip, "docs/tdq/spec/2026-12-01-1546-demo.md").is_empty());
        let bad_allow: Vec<String> = format!("<!-- doc-lint: allow R190 -->\n{}", bad_txt).lines().map(str::to_string).collect();
        assert!(!r19_loi(&bad_allow, "docs/tdq/spec/2026-12-01-1546-demo.md").is_empty());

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
        assert!(tdq_group_extra_flags("budget").contains(&"--phase1-jit"));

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

        let good_1c: Vec<String> = "# Spec\nDomain: code-build\nWork kind: build\n## 1c. MVP\nArchetype: A2\n| ID | Slice | Status | Tiêu chí EARS | Oracle | Ref |\n|---|---|---|---|---|---|\n| M1 | Control loop | INCLUDED | KHI lệnh tới -> PHẢI xử lý | Property: monotonic | §2#1 |\n| M2 | Watchdog & E-Stop | INCLUDED | NẾU LỖI timeout -> PHẢI về safe-zero | Example-GWT: timeout forces safe-zero | §2#2 |\n| M3 | Telemetry | DEFERRED | Backlog P2 | Deferred | - |\n## 3c. State Guards\n| State | Guard | Outcome | Safe |\n|---|---|---|---|\n| Bad | Check | Stop | Safe-zero |\n".lines().map(str::to_string).collect(); // i18n-allow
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

    #[test]
    fn test_t23_r14_r19_r20_r21_and_vi_prose_hardening() {
        let sdd2_spec = "docs/tdq/spec/2026-12-14-0100-t23.md";
        for bogus in ["0", "1", "p95", "TBD 1", "TBD", "v2"] {
            let r14_bogus: Vec<String> = format!(
                "## 6. Nghiệm thu\n| ID | Hạng mục | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |\n|---|---|---|---|---|\n| Q1 | Độ trễ | <= 10 ms | {} | rollback |\n",
                bogus
            ).lines().map(str::to_string).collect();
            assert!(!r14_loi(&r14_bogus, sdd2_spec).is_empty(), "bogus `{}` must fail R14", bogus);
        }
        for real in ["0 (greenfield)", "34.62 ms", "0 failure"] {
            let r14_real: Vec<String> = format!(
                "## 6. Nghiệm thu\n| ID | Hạng mục | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |\n|---|---|---|---|---|\n| Q1 | Độ trễ | <= 10 ms | {} | rollback |\n",
                real
            ).lines().map(str::to_string).collect();
            assert!(r14_loi(&r14_real, sdd2_spec).is_empty(), "real `{}` must pass R14", real);
        }

        let r19_paren_bad: Vec<String> = "## 1b. Pre-Spec\n| Bước | Chạy? | Vì sao |\n|---|---|---|\n| Research web | CÓ | Checked |\n| Interview | BỎ | Clear |\n## 7. Câu hỏi còn mở\n(Chờ chốt budget)\n".lines().map(str::to_string).collect(); // i18n-allow
        assert!(r19_loi(&r19_paren_bad, sdd2_spec).iter().any(|(_, m)| m.contains("§7")));
        let r19_paren_ok: Vec<String> = "## 1b. Pre-Spec\n| Bước | Chạy? | Vì sao |\n|---|---|---|\n| Research web | CÓ | Checked |\n| Interview | BỎ | Clear |\n## 7. Câu hỏi còn mở\n(RỖNG)\n(Đã chốt ở Brief)\n".lines().map(str::to_string).collect(); // i18n-allow
        assert!(r19_loi(&r19_paren_ok, sdd2_spec).is_empty());

        let r20_no_3c: Vec<String> = "# Spec\nDomain: code-build\nWork kind: build\n## 1c. MVP\nArchetype: A1\n| ID | Slice | Status | Tiêu chí EARS | Oracle | Ref |\n|---|---|---|---|---|---|\n| M1 | Flow A | INCLUDED | KHI click -> PHẢI lưu | Property: idempotent | §2#1 |\n| M2 | Form error | INCLUDED | NẾU LỖI mạng -> PHẢI báo | Example-GWT: toast | §2#2 |\n| M3 | Audit | DEFERRED | Backlog P2 | Deferred | - |\n".lines().map(str::to_string).collect(); // i18n-allow
        assert!(r20_loi(&r20_no_3c, sdd2_spec).iter().any(|(_, m)| m.contains("R20-6")));

        let r21_p = "docs/tdq/brief/2026-12-14-0100-t23.md";
        let allow_sdd2: Vec<String> = "<!-- doc-lint: allow R21: old waiver -->\n# Brief\n## Nguyên văn\nShort.\n".lines().map(str::to_string).collect(); // i18n-allow
        assert!(!check_brief_r21_lines(&allow_sdd2, r21_p, false).is_empty());
        assert!(parse_interview_skip("<!-- interview-skip: prd — aaaaaaaaaaaaaaaaaaaaa -->").is_none());

        assert_eq!(vi_split_words("Hệ thống — xử lý -> nhanh · đúng!"), vec!["Hệ", "thống", "xử", "lý", "nhanh", "đúng"]);
        assert_eq!(vi_word_count("Cải tiến 100% — ổn định"), 5);
        assert_eq!(vi_split_sentences("Ví dụ vd. chạy ngay.", false).len(), 1);
    }
}
