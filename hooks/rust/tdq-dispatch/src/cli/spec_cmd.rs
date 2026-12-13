//! Native `tdq spec sync --from <spec_path>` Living Behavioral Spec delta sync CLI.

use crate::cli::{cli_log, resolve_cli_cwd};
use crate::lock::atomic_write_file;
use crate::storage::now_iso_utc;
use regex::Regex;
use serde_json::{json, Value};
use std::fs;
use std::path::Path;
use std::sync::OnceLock;
use std::time::{SystemTime, UNIX_EPOCH};

const EXIT_SYNTAX: i32 = 2;

#[derive(Debug, Clone)]
struct SpecSyncOpts {
    from_path: String,
    cap: Option<String>,
    dry_run: bool,
    want_json: bool,
    no_adr: bool,
    cwd: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct DeltaRow {
    row_id: String,
    op: &'static str,
    requirement: String,
    oracle: String,
    invariant_scope: String,
}

#[derive(Debug, Clone, Default)]
struct LivingSpecDoc {
    updated: String,
    source_specs: Vec<String>,
    contracts: Vec<(String, String, String, String)>,
    decisions: Vec<String>,
    extra_sections: Vec<(String, Vec<String>)>,
}

struct SyncDeltaMeta {
    added: Vec<String>,
    modified: Vec<String>,
    removed: Vec<String>,
    deviations_synced: usize,
    changed: bool,
}

fn re_slot(slot: &'static OnceLock<Regex>, pat: &str) -> &'static Regex {
    slot.get_or_init(|| Regex::new(pat).expect("valid regex"))
}

fn usage_text() -> &'static str {
    "Usage: tdq spec sync --from <spec_path> [--cap <cap>] [--dry-run] [--json] [--no-adr] [--cwd <dir>]"
}

#[cfg(unix)]
fn local_ymd() -> Option<String> {
    #[repr(C)]
    struct Tm {
        tm_sec: i32,
        tm_min: i32,
        tm_hour: i32,
        tm_mday: i32,
        tm_mon: i32,
        tm_year: i32,
        tm_wday: i32,
        tm_yday: i32,
        tm_isdst: i32,
        _pad: [usize; 4],
    }
    extern "C" {
        fn localtime_r(timep: *const i64, result: *mut Tm) -> *mut Tm;
    }
    let epoch = SystemTime::now().duration_since(UNIX_EPOCH).ok()?.as_secs() as i64;
    let mut tm = Tm {
        tm_sec: 0, tm_min: 0, tm_hour: 0, tm_mday: 1, tm_mon: 0,
        tm_year: 70, tm_wday: 0, tm_yday: 0, tm_isdst: 0, _pad: [0; 4],
    };
    let ptr = unsafe { localtime_r(&epoch, &mut tm) };
    (!ptr.is_null()).then(|| format!("{:04}-{:02}-{:02}", tm.tm_year + 1900, tm.tm_mon + 1, tm.tm_mday))
}

#[cfg(windows)]
fn local_ymd() -> Option<String> {
    #[repr(C)]
    struct Tm {
        tm_sec: i32, tm_min: i32, tm_hour: i32, tm_mday: i32, tm_mon: i32,
        tm_year: i32, tm_wday: i32, tm_yday: i32, tm_isdst: i32,
    }
    extern "C" {
        fn _localtime64_s(result: *mut Tm, timep: *const i64) -> i32;
    }
    let epoch = SystemTime::now().duration_since(UNIX_EPOCH).ok()?.as_secs() as i64;
    let mut tm = Tm {
        tm_sec: 0, tm_min: 0, tm_hour: 0, tm_mday: 1, tm_mon: 0,
        tm_year: 70, tm_wday: 0, tm_yday: 0, tm_isdst: 0,
    };
    (unsafe { _localtime64_s(&mut tm, &epoch) } == 0)
        .then(|| format!("{:04}-{:02}-{:02}", tm.tm_year + 1900, tm.tm_mon + 1, tm.tm_mday))
}

#[cfg(not(any(unix, windows)))]
fn local_ymd() -> Option<String> {
    None
}

fn today_ymd() -> String {
    local_ymd().unwrap_or_else(|| now_iso_utc().chars().take(10).collect())
}

fn step_fence<'a>(fence: Option<&'a str>, line: &str) -> (Option<&'a str>, bool) {
    let trimmed = line.trim_start();
    let tok = if trimmed.starts_with("```") {
        Some("```")
    } else if trimmed.starts_with("~~~") {
        Some("~~~")
    } else {
        None
    };
    match (fence, tok) {
        (None, Some(t)) => (Some(t), true),
        (Some(prev), Some(t)) if prev == t => (None, true),
        (prev, _) => (prev, prev.is_some()),
    }
}

fn sanitize_cap(raw: &str) -> Option<String> {
    let trim_chars = |c: char| matches!(c, '`' | '*' | '_' | '"' | '\'' | '<' | '>') || c.is_whitespace();
    let cleaned = raw.trim_matches(trim_chars).to_ascii_lowercase();
    if cleaned.is_empty() || cleaned.contains("..") || cleaned.contains('/') || cleaned.contains('\\') {
        return None;
    }
    let bytes = cleaned.as_bytes();
    let ok = bytes[0].is_ascii_lowercase() || bytes[0].is_ascii_digit();
    let tail_ok = bytes.iter().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || matches!(b, b'_' | b'-'));
    (ok && tail_ok).then_some(cleaned)
}

fn split_md_table_row(line: &str) -> Vec<String> {
    let mut s = line.trim();
    if let Some(rest) = s.strip_prefix('|') {
        s = rest;
    }
    if s.ends_with('|') && !s.ends_with("\\|") {
        s = &s[..s.len() - 1];
    }
    let (mut cells, mut buf, mut in_bt, mut esc) = (Vec::new(), String::new(), false, false);
    for ch in s.chars() {
        if esc {
            buf.push(ch);
            esc = false;
        } else if ch == '\\' {
            buf.push(ch);
            esc = true;
        } else if ch == '`' {
            in_bt = !in_bt;
            buf.push(ch);
        } else if ch == '|' && !in_bt {
            cells.push(buf.trim().to_string());
            buf.clear();
        } else {
            buf.push(ch);
        }
    }
    cells.push(buf.trim().to_string());
    cells
}

fn clean_cell_text(raw: &str) -> String {
    let norm = raw.replace(['\r', '\n'], " ");
    let collapsed = norm.split_whitespace().collect::<Vec<_>>().join(" ");
    collapsed.replace("\\|", "|")
}

fn escape_table_cell(raw: &str) -> String {
    let norm = raw.replace(['\r', '\n'], " ");
    let txt = norm.split_whitespace().collect::<Vec<_>>().join(" ");
    let mut out = String::with_capacity(txt.len());
    let mut prev = '\0';
    for ch in txt.chars() {
        if ch == '|' && prev != '\\' {
            out.push_str("\\|");
        } else {
            out.push(ch);
        }
        prev = ch;
    }
    out
}

fn is_separator_row(cells: &[String]) -> bool {
    !cells.is_empty() && cells.iter().all(|c| !c.is_empty() && c.chars().all(|ch| matches!(ch, '-' | ':' | ' ')))
}

fn extract_oracle(text: &str) -> String {
    static RE: OnceLock<Regex> = OnceLock::new();
    let rx = re_slot(&RE, r"(?i)(?:Oracle\s*:\s*)?(Example[-_\s]?GWT|Property|Metric)\b");
    let Some(cap) = rx.captures(text) else {
        return "—".to_string();
    };
    let tok = &cap[1];
    let low = tok.to_ascii_lowercase().replace(['_', ' '], "-");
    if low.contains("example") {
        "Example-GWT".to_string()
    } else if low == "property" {
        "Property".to_string()
    } else if low == "metric" {
        "Metric".to_string()
    } else {
        tok.to_string()
    }
}

fn classify_delta_op(status_raw: &str, delta_mode: &str) -> Option<&'static str> {
    let up = status_raw.trim_matches(|c: char| matches!(c, '`' | '*' | '_') || c.is_whitespace()).to_uppercase();
    if up.contains("REMOVED") {
        return Some("removed");
    }
    if up.contains("MODIFIED") {
        return Some("modified");
    }
    if up.contains("ADDED") {
        return Some("added");
    }
    if delta_mode == "NEW" && (up.starts_with("INCLUDED") || matches!(up.as_str(), "CÓ" | "CO" | "YES")) {
        return Some("added");
    }
    None
}

fn parse_delta_marker(lines: &[String], cap_fallback: Option<&str>, living_exists: bool) -> Result<(&'static str, String), String> {
    static RE: OnceLock<Regex> = OnceLock::new();
    let rx = re_slot(&RE, r#"(?i)(?:^|[·|]\s*|^\s*[-*]\s*\*{0,2})delta\*{0,2}\s*:\s*\*{0,2}\s*[`*"']*(NEW|MODIFIES)\s+([^\s|`*"',;>]+)"#);
    let mut fence = None;
    for ln in lines {
        let (nf, in_f) = step_fence(fence, ln);
        fence = nf;
        if in_f {
            continue;
        }
        let Some(cap) = rx.captures(ln) else { continue };
        let raw_cap = &cap[2];
        if raw_cap.starts_with('<') {
            continue;
        }
        let mode = if cap[1].eq_ignore_ascii_case("NEW") { "NEW" } else { "MODIFIES" };
        let slug = sanitize_cap(raw_cap).ok_or_else(|| format!("Invalid capability name in Delta marker: {:?}", raw_cap))?;
        return Ok((mode, slug));
    }
    if let Some(fb) = cap_fallback {
        let slug = sanitize_cap(fb).ok_or_else(|| format!("Invalid --cap value: {:?}", fb))?;
        return Ok((if living_exists { "MODIFIES" } else { "NEW" }, slug));
    }
    Err("Missing `Delta: NEW|MODIFIES <cap>` marker in spec and --cap fallback not provided.".to_string())
}

fn extract_section_lines(lines: &[String], pat: &str) -> Vec<String> {
    let rx = Regex::new(pat).expect("valid section regex");
    let (mut out, mut fence, mut in_sec) = (Vec::new(), None, false);
    for ln in lines {
        let (nf, in_f) = step_fence(fence, ln);
        fence = nf;
        if !in_f && ln.starts_with("## ") {
            if in_sec {
                break;
            }
            if rx.is_match(ln) {
                in_sec = true;
                continue;
            }
        }
        if in_sec && !in_f {
            out.push(ln.clone());
        }
    }
    out
}

fn extract_1c_cols(cells: &[String], title: &str) -> (String, String, String) {
    if cells.len() >= 6 {
        let crit = clean_cell_text(&cells[3]);
        let o = clean_cell_text(&cells[4]);
        let ora = if o.is_empty() { extract_oracle(&crit) } else { o };
        let r = clean_cell_text(&cells[5]);
        let scope = if r.is_empty() { "—".to_string() } else { r };
        return (crit, ora, scope);
    }
    if cells.len() == 5 {
        let crit = clean_cell_text(&cells[3]);
        let r = clean_cell_text(&cells[4]);
        return (crit.clone(), extract_oracle(&crit), if r.is_empty() { "—".into() } else { r });
    }
    if cells.len() == 4 {
        let crit = clean_cell_text(&cells[3]);
        return (crit.clone(), extract_oracle(&crit), "—".to_string());
    }
    (title.to_string(), "—".to_string(), "—".to_string())
}

fn build_requirement_text(title: &str, criteria: &str) -> String {
    if criteria.is_empty() || criteria == "—" {
        return title.to_string();
    }
    if title.is_empty() || criteria.to_lowercase().contains(&title.to_lowercase()) {
        return criteria.to_string();
    }
    format!("**{}:** {}", title, criteria)
}

fn build_invariant_text(scope_ref: &str, slug: &str) -> String {
    if scope_ref.is_empty() || matches!(scope_ref, "—" | "-") {
        return format!("`{}`", slug);
    }
    if scope_ref.contains(slug) {
        scope_ref.to_string()
    } else {
        format!("{} (`{}`)", scope_ref, slug)
    }
}

fn parse_spec_1c_deltas(lines: &[String], delta_mode: &str, slug: &str) -> Vec<DeltaRow> {
    let sec = extract_section_lines(lines, r"(?i)^##\s+1c(?:\.|\s|$)");
    let mut rows = Vec::new();
    for ln in &sec {
        if !ln.trim_start().starts_with('|') {
            continue;
        }
        let cells = split_md_table_row(ln);
        if cells.len() < 3 || is_separator_row(&cells) {
            continue;
        }
        let rid = clean_cell_text(&cells[0]).trim_matches(|c: char| matches!(c, '`' | '*' | '_') || c.is_whitespace()).to_string();
        if rid.is_empty() || matches!(rid.to_lowercase().as_str(), "id" | "#" | "mã") {
            continue;
        }
        let Some(op) = classify_delta_op(&clean_cell_text(&cells[2]), delta_mode) else {
            continue;
        };
        let title = clean_cell_text(&cells[1]);
        let (criteria, oracle, scope_ref) = extract_1c_cols(&cells, &title);
        rows.push(DeltaRow {
            row_id: rid,
            op,
            requirement: build_requirement_text(&title, &criteria),
            oracle,
            invariant_scope: build_invariant_text(&scope_ref, slug),
        });
    }
    rows
}

fn strip_md_label(line: &str) -> String {
    static RE: OnceLock<Regex> = OnceLock::new();
    let rx = re_slot(&RE, r"^(?:[-*]|\d+\.)\s*");
    rx.replace(line.trim(), "").replace("**", "").trim().to_string()
}

fn is_placeholder_val(val: &str) -> bool {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"(?i)^(?:<[^>]+>|tbd|todo|\.\.\.|—|-)$").is_match(val.trim())
}

fn collect_outcome_continuation(sec: &[String], start_idx: usize, base_indent: usize) -> Vec<String> {
    let mut parts = Vec::new();
    for ln in &sec[start_idx + 1..] {
        if ln.trim().is_empty() {
            break;
        }
        let indent = ln.len() - ln.trim_start_matches([' ', '\t']).len();
        let clean = strip_md_label(ln);
        let low = clean.to_lowercase();
        if indent <= base_indent || low.starts_with("consequences:") || low.starts_with("drivers:") || low.starts_with("đã loại:") {
            break;
        }
        parts.push(clean);
    }
    parts
}

fn cap_240_chars(text: &str) -> String {
    if text.chars().count() <= 240 {
        text.to_string()
    } else {
        let head: String = text.chars().take(237).collect();
        format!("{}...", head)
    }
}

fn parse_spec_outcome(lines: &[String]) -> Option<String> {
    static RE_OUT: OnceLock<Regex> = OnceLock::new();
    static RE_CHOSEN: OnceLock<Regex> = OnceLock::new();
    let out_rx = re_slot(&RE_OUT, r"(?i)^(?:options\s*&\s*outcome(?:\s*\(madr-lite\))?|outcome(?:\s*\(madr-lite\))?|kết\s+quả\s+chọn)\s*:\s*(.*)$");
    let chosen_rx = re_slot(&RE_CHOSEN, r"(?i)^chọn(?:\s*\(madr-lite\))?\s*:\s*(.*)$");
    let sec = extract_section_lines(lines, r"(?i)^##\s+3(?:\.|\s|$)");
    let mut chosen_fallback: Option<String> = None;
    for (idx, ln) in sec.iter().enumerate() {
        let indent = ln.len() - ln.trim_start_matches([' ', '\t']).len();
        let clean = strip_md_label(ln);
        if let Some(cap) = out_rx.captures(&clean) {
            let head = cap[1].trim();
            let mut parts = if !head.is_empty() && !is_placeholder_val(head) { vec![head.to_string()] } else { Vec::new() };
            parts.extend(collect_outcome_continuation(&sec, idx, indent));
            let joined = parts.join(" ").split_whitespace().collect::<Vec<_>>().join(" ");
            if !joined.is_empty() && !is_placeholder_val(&joined) {
                return Some(cap_240_chars(&joined));
            }
        }
        if chosen_fallback.is_none() {
            if let Some(cap) = chosen_rx.captures(&clean) {
                let cand = cap[1].trim();
                if !cand.is_empty() && !is_placeholder_val(cand) {
                    chosen_fallback = Some(cap_240_chars(cand));
                }
            }
        }
    }
    chosen_fallback
}

fn format_lech_entry(item: &Value, slug: &str) -> Option<(String, String)> {
    let obj = item.as_object()?;
    if obj.get("trang_thai").and_then(Value::as_str) != Some("duyet") {
        return None;
    }
    let lid = obj.get("id").map(|v| v.to_string()).unwrap_or_default();
    let kind = obj.get("kind").and_then(Value::as_str).unwrap_or("metric").trim();
    let target = obj.get("target").or_else(|| obj.get("q")).and_then(Value::as_str).unwrap_or("").trim();
    let nguong = obj.get("nguong").and_then(Value::as_str).unwrap_or("").trim();
    let do_val = obj.get("do").and_then(Value::as_str).unwrap_or("").trim();
    let chon = obj.get("chon").and_then(Value::as_str).unwrap_or("").trim();
    let ly_do = obj.get("ly_do").and_then(Value::as_str).unwrap_or("").trim();
    let quyet_by = obj.get("quyet_by").and_then(Value::as_str).unwrap_or("").trim();
    let marker = format!("[lech #{} ·", lid);
    let line = format!(
        "- `{}` [lech #{} · {}] `{}`: {} -> {} | chosen: `{}` | reason: {} | approved: {}",
        slug, lid, kind, target, nguong, do_val, chon, ly_do, quyet_by
    );
    Some((marker, line))
}

fn read_approved_lech(cwd: &Path, slug: &str) -> Vec<(String, String)> {
    let st_path = cwd.join("docs").join("tdq").join("state.json");
    let Ok(raw) = fs::read_to_string(&st_path) else { return Vec::new() };
    let Ok(val) = serde_json::from_str::<Value>(&raw) else { return Vec::new() };
    let active = val.get("active_request").and_then(Value::as_str).unwrap_or("").trim();
    if !active.is_empty() && active != slug {
        return Vec::new();
    }
    val.get("lech_spec")
        .and_then(Value::as_array)
        .map(|arr| arr.iter().filter_map(|it| format_lech_entry(it, slug)).collect())
        .unwrap_or_default()
}

fn parse_source_specs_val(raw: &str) -> Vec<String> {
    let trimmed = raw.trim();
    let inner = trimmed.strip_prefix('[').and_then(|s| s.strip_suffix(']')).unwrap_or(trimmed);
    let mut out = Vec::new();
    for tok in inner.split(',') {
        let cleaned = tok.trim_matches(|c: char| matches!(c, '`' | '"' | '\'' | ' '));
        if !cleaned.is_empty() && !out.iter().any(|s| s == cleaned) {
            out.push(cleaned.to_string());
        }
    }
    out
}

fn maybe_append_contract_row(ln: &str, contracts: &mut Vec<(String, String, String, String)>, in_f: bool) {
    if in_f || !ln.trim_start().starts_with('|') {
        return;
    }
    let cells = split_md_table_row(ln);
    if cells.len() < 4 || is_separator_row(&cells) {
        return;
    }
    let rid = clean_cell_text(&cells[0]).trim_matches(|c: char| matches!(c, '`' | '*' | '_') || c.is_whitespace()).to_string();
    if rid.is_empty() || rid.eq_ignore_ascii_case("id") {
        return;
    }
    contracts.push((rid, clean_cell_text(&cells[1]), clean_cell_text(&cells[2]), clean_cell_text(&cells[3])));
}

fn parse_living_spec(path: &Path) -> Option<LivingSpecDoc> {
    let raw = fs::read_to_string(path).ok()?.replace("\r\n", "\n");
    let mut doc = LivingSpecDoc::default();
    let (mut sec_name, mut extra_buf, mut fence) = (None::<String>, Vec::<String>::new(), None);
    for ln in raw.lines() {
        let (nf, in_f) = step_fence(fence, ln);
        fence = nf;
        if !in_f && ln.starts_with("## ") {
            if let Some(prev) = sec_name.take() {
                if !matches!(prev.as_str(), "behavioral contracts" | "approved decisions") {
                    doc.extra_sections.push((prev, std::mem::take(&mut extra_buf)));
                }
            }
            extra_buf.clear();
            let heading = ln[3..].trim();
            let low = heading.to_lowercase();
            sec_name = Some(if low.starts_with("behavioral contracts") {
                "behavioral contracts".to_string()
            } else if low.starts_with("approved decisions") {
                "approved decisions".to_string()
            } else {
                heading.to_string()
            });
            continue;
        }
        match sec_name.as_deref() {
            None => parse_living_header_line(ln, in_f, &mut doc),
            Some("behavioral contracts") => maybe_append_contract_row(ln, &mut doc.contracts, in_f),
            Some("approved decisions") => {
                let t = ln.trim();
                if !t.is_empty() && t != "- None recorded yet." {
                    doc.decisions.push(ln.to_string());
                }
            }
            Some(_) => extra_buf.push(ln.to_string()),
        }
    }
    if let Some(prev) = sec_name {
        if !matches!(prev.as_str(), "behavioral contracts" | "approved decisions") {
            doc.extra_sections.push((prev, extra_buf));
        }
    }
    Some(doc)
}

fn parse_living_header_line(ln: &str, in_f: bool, doc: &mut LivingSpecDoc) {
    if in_f {
        return;
    }
    let low = ln.to_lowercase();
    if low.starts_with("updated:") {
        if let Some((_, v)) = ln.split_once(':') {
            doc.updated = v.trim().to_string();
        }
    } else if low.starts_with("source specs:") {
        if let Some((_, v)) = ln.split_once(':') {
            doc.source_specs = parse_source_specs_val(v);
        }
    }
}

fn merge_contract_rows(
    contracts: &mut Vec<(String, String, String, String)>,
    deltas: &[DeltaRow],
) -> (Vec<String>, Vec<String>, Vec<String>) {
    let (mut added, mut modified, mut removed) = (Vec::new(), Vec::new(), Vec::new());
    for d in deltas {
        let pos = contracts.iter().position(|r| r.0.eq_ignore_ascii_case(&d.row_id));
        let row = (d.row_id.clone(), d.requirement.clone(), d.oracle.clone(), d.invariant_scope.clone());
        match d.op {
            "removed" => if let Some(i) = pos { contracts.remove(i); removed.push(d.row_id.clone()); },
            "modified" => match pos {
                None => { contracts.push(row); modified.push(d.row_id.clone()); }
                Some(i) if contracts[i] != row => { contracts[i] = row; modified.push(d.row_id.clone()); }
                _ => {}
            },
            "added" => match pos {
                None => { contracts.push(row); added.push(d.row_id.clone()); }
                Some(i) if contracts[i] != row => { contracts[i] = row; modified.push(d.row_id.clone()); }
                _ => {}
            },
            _ => {}
        }
    }
    (added, modified, removed)
}

fn merge_decisions(decisions: &mut Vec<String>, slug: &str, outcome: Option<&str>, lech_entries: &[(String, String)]) -> usize {
    let mut count = 0;
    if let Some(out) = outcome {
        let prefix = format!("- `{}`:", slug);
        if !decisions.iter().any(|ln| ln.trim().starts_with(&prefix)) {
            decisions.push(format!("{} {}", prefix, out));
            count += 1;
        }
    }
    let slug_tag = format!("`{}`", slug);
    for (marker, line) in lech_entries {
        if !decisions.iter().any(|ln| ln.contains(&slug_tag) && ln.contains(marker)) {
            decisions.push(line.clone());
            count += 1;
        }
    }
    if count > 0 {
        decisions.retain(|ln| ln.trim() != "- None recorded yet.");
    }
    count
}

fn apply_delta_to_doc(
    existing: Option<&LivingSpecDoc>,
    deltas: &[DeltaRow],
    slug: &str,
    outcome: Option<&str>,
    lech_entries: &[(String, String)],
    today: &str,
) -> (LivingSpecDoc, SyncDeltaMeta) {
    let mut doc = existing.cloned().unwrap_or_default();
    let (added, modified, removed) = merge_contract_rows(&mut doc.contracts, deltas);
    let slug_added = !doc.source_specs.iter().any(|s| s == slug);
    if slug_added {
        doc.source_specs.push(slug.to_string());
    }
    let deviations_synced = merge_decisions(&mut doc.decisions, slug, outcome, lech_entries);
    let changed = !added.is_empty()
        || !modified.is_empty()
        || !removed.is_empty()
        || slug_added
        || deviations_synced > 0
        || existing.is_none();
    doc.updated = if changed || doc.updated.is_empty() { today.to_string() } else { doc.updated };
    let meta = SyncDeltaMeta { added, modified, removed, deviations_synced, changed };
    (doc, meta)
}

fn render_living_spec(cap: &str, doc: &LivingSpecDoc) -> String {
    let mut lines = vec![
        format!("# LIVING SPEC — {}", cap),
        String::new(),
        format!("Updated: {}", doc.updated),
        format!("Source Specs: [{}]", doc.source_specs.join(", ")),
        String::new(),
        "## Behavioral Contracts (EARS & Oracles)".to_string(),
        "| ID | Requirement (EARS) | Oracle | Invariant/Scope |".to_string(),
        "|---|---|---|---|".to_string(),
    ];
    for (rid, req, ora, inv) in &doc.contracts {
        lines.push(format!(
            "| {} | {} | {} | {} |",
            escape_table_cell(rid), escape_table_cell(req), escape_table_cell(ora), escape_table_cell(inv)
        ));
    }
    for (title, body) in &doc.extra_sections {
        lines.push(String::new());
        lines.push(format!("## {}", title));
        lines.extend(body.iter().cloned());
    }
    lines.push(String::new());
    lines.push("## Approved Decisions & Deviations".to_string());
    if doc.decisions.is_empty() {
        lines.push("- None recorded yet.".to_string());
    } else {
        lines.extend(doc.decisions.iter().cloned());
    }
    format!("{}\n", lines.join("\n"))
}

fn plan_adr_promotion(cwd: &Path, slug: &str, outcome: Option<&str>, no_adr: bool, today: &str) -> (Option<String>, Option<String>) {
    let Some(out) = outcome.filter(|_| !no_adr) else {
        return (None, None);
    };
    let adr_line = format!("- {} (candidate from {}): {}", today, slug, out);
    let kt_path = cwd.join("docs").join("kien-truc.md");
    if !kt_path.is_file() {
        return (Some(adr_line), None);
    }
    let raw = fs::read_to_string(&kt_path).unwrap_or_default().replace("\r\n", "\n");
    if raw.contains(&format!("(candidate from {})", slug)) || raw.contains(slug) {
        return (None, None);
    }
    let lines: Vec<String> = raw.lines().map(str::to_string).collect();
    let sec_idx = lines.iter().position(|ln| ln.trim().to_lowercase() == "## đã chốt");
    let Some(sidx) = sec_idx else {
        let mut out_lines = lines;
        if !out_lines.is_empty() { out_lines.push(String::new()); }
        out_lines.extend(["## Đã chốt".to_string(), String::new(), adr_line.clone()]);
        return (Some(adr_line), Some(format!("{}\n", out_lines.join("\n"))));
    };
    let mut insert_at = lines.iter().enumerate().skip(sidx + 1).find(|(_, l)| l.starts_with("## ")).map_or(lines.len(), |(i, _)| i);
    while insert_at > sidx + 1 && lines[insert_at - 1].trim().is_empty() {
        insert_at -= 1;
    }
    let mut out_lines = Vec::with_capacity(lines.len() + 1);
    out_lines.extend_from_slice(&lines[..insert_at]);
    out_lines.push(adr_line.clone());
    out_lines.extend_from_slice(&lines[insert_at..]);
    (Some(adr_line), Some(format!("{}\n", out_lines.join("\n"))))
}

fn mark_spec_merged(lines: &[String]) -> (String, bool) {
    static RE_STATUS: OnceLock<Regex> = OnceLock::new();
    let rx = re_slot(&RE_STATUS, r"(?i)(trạng\s+thái|status)(\*{0,2}\s*:\s*\*{0,2}\s*)([^·\n]+)");
    let mut out = lines.to_vec();
    let hdr_end = out.iter().position(|ln| ln.starts_with("## ")).unwrap_or(out.len());
    let mut fence = None;
    for line in out.iter_mut().take(hdr_end) {
        let (nf, in_f) = step_fence(fence, line);
        fence = nf;
        if in_f { continue; }
        if let Some(cap) = rx.captures(line) {
            let full = cap.get(0).unwrap();
            let val_trimmed = cap[3].trim_end();
            if val_trimmed.eq_ignore_ascii_case("MERGED") {
                return (format!("{}\n", out.join("\n")), false);
            }
            let trail_ws = &cap[3][val_trimmed.len()..];
            let sep = if cap[2].contains('*') { ":** " } else { ": " };
            *line = format!("{}{}{}MERGED{}{}", &line[..full.start()], &cap[1], sep, trail_ws, &line[full.end()..]);
            return (format!("{}\n", out.join("\n")), true);
        }
    }
    let label = if out.iter().take(hdr_end).any(|ln| ln.contains("Ngày:")) { "Trạng thái: MERGED" } else { "Status: MERGED" };
    for line in out.iter_mut().take(hdr_end) {
        if line.trim_start().to_lowercase().starts_with("lane:") {
            *line = format!("{} · {}", line.trim_end(), label);
            return (format!("{}\n", out.join("\n")), true);
        }
    }
    let ins_at = usize::from(out.first().is_some_and(|l| l.starts_with("# ")));
    out.insert(ins_at, label.to_string());
    (format!("{}\n", out.join("\n")), true)
}

fn parse_spec_args(args: &[String]) -> Result<SpecSyncOpts, i32> {
    let Some(sub) = args.first().map(String::as_str) else {
        println!("{}", usage_text());
        return Err(0);
    };
    if matches!(sub, "-h" | "--help") {
        println!("{}", usage_text());
        return Err(0);
    }
    if sub != "sync" {
        eprintln!("Unknown subcommand: {:?}. {}", sub, usage_text());
        return Err(EXIT_SYNTAX);
    }
    parse_sync_flags(&args[1..])
}

fn parse_sync_flags(tail: &[String]) -> Result<SpecSyncOpts, i32> {
    let (mut from_p, mut cap, mut dry, mut wjson, mut noadr, mut cwd) = (None, None, false, false, false, None);
    let mut i = 0;
    while i < tail.len() {
        let a = tail[i].as_str();
        if matches!(a, "-h" | "--help") { println!("{}", usage_text()); return Err(0); }
        match a {
            "--dry-run" => dry = true,
            "--json" => wjson = true,
            "--no-adr" => noadr = true,
            "--from" | "--cap" | "--cwd" => {
                let Some(val) = tail.get(i + 1) else { eprintln!("Missing value after {}.", a); return Err(EXIT_SYNTAX); };
                if a == "--from" { from_p = Some(val.clone()); } else if a == "--cap" { cap = Some(val.clone()); } else { cwd = Some(val.clone()); }
                i += 1;
            }
            _ if a.starts_with("--from=") => from_p = Some(a["--from=".len()..].to_string()),
            _ if a.starts_with("--cap=") => cap = Some(a["--cap=".len()..].to_string()),
            _ if a.starts_with("--cwd=") => cwd = Some(a["--cwd=".len()..].to_string()),
            _ => { eprintln!("Unknown argument: {}. {}", a, usage_text()); return Err(EXIT_SYNTAX); }
        }
        i += 1;
    }
    let Some(from_path) = from_p.filter(|s| !s.trim().is_empty()) else {
        eprintln!("Missing required --from <spec_path>. {}", usage_text());
        return Err(EXIT_SYNTAX);
    };
    Ok(SpecSyncOpts { from_path, cap, dry_run: dry, want_json: wjson, no_adr: noadr, cwd })
}

fn emit_sync_output(payload: &Value, want_json: bool) {
    if want_json {
        println!("{}", serde_json::to_string(payload).unwrap_or_default());
        return;
    }
    let cap = payload["capability"].as_str().unwrap_or("");
    let mode = payload["delta_mode"].as_str().unwrap_or("");
    let tgt = payload["target_living_spec"].as_str().unwrap_or("");
    let a = payload["added"].as_array().map_or(0, Vec::len);
    let m = payload["modified"].as_array().map_or(0, Vec::len);
    let r = payload["removed"].as_array().map_or(0, Vec::len);
    if payload["dry_run"].as_bool() == Some(true) {
        println!("dry-run spec sync {} ({}): +{} ~{} -{} -> {}", cap, mode, a, m, r, tgt);
    } else if payload["already_merged"].as_bool() == Some(true) {
        println!("ℹ️ spec sync {}: already up to date ({})", cap, tgt);
    } else {
        println!("✅ spec sync {} ({}): +{} ~{} -{} -> {}", cap, mode, a, m, r, tgt);
    }
}

fn persist_sync_outputs(
    dry_run: bool,
    target_path: &Path,
    living_text: Option<String>,
    kt_path: &Path,
    kt_text: Option<String>,
    spec_path: &Path,
    spec_text: Option<String>,
) -> Result<(), String> {
    if dry_run {
        return Ok(());
    }
    if let Some(txt) = living_text {
        atomic_write_file(target_path, txt.as_bytes()).map_err(|e| format!("Failed writing {}: {}", target_path.display(), e))?;
    }
    if let Some(txt) = kt_text {
        atomic_write_file(kt_path, txt.as_bytes()).map_err(|e| format!("Failed writing {}: {}", kt_path.display(), e))?;
    }
    if let Some(txt) = spec_text {
        atomic_write_file(spec_path, txt.as_bytes()).map_err(|e| format!("Failed writing {}: {}", spec_path.display(), e))?;
    }
    Ok(())
}

struct SyncPayloadCtx<'a> {
    cap: &'a str,
    delta_mode: &'a str,
    slug: &'a str,
    target_rel: &'a str,
    adr_cand: Option<&'a str>,
    adr_promoted: bool,
    spec_changed: bool,
}

fn build_sync_payload(opts: &SpecSyncOpts, ctx: &SyncPayloadCtx<'_>, meta: &SyncDeltaMeta) -> Value {
    let already = !meta.changed && !ctx.adr_promoted && !ctx.spec_changed;
    json!({
        "ok": true, "dry_run": opts.dry_run, "already_merged": already,
        "capability": ctx.cap, "delta_mode": ctx.delta_mode, "source_slug": ctx.slug,
        "target_living_spec": ctx.target_rel, "added": meta.added, "modified": meta.modified,
        "removed": meta.removed, "deviations_synced": meta.deviations_synced,
        "adr_candidate": ctx.adr_cand, "adr_promoted": !opts.dry_run && ctx.adr_promoted,
        "source_marked_merged": !opts.dry_run && ctx.spec_changed,
    })
}

fn execute_sync(opts: &SpecSyncOpts, default_root: &Path) -> i32 {
    let cwd = resolve_cli_cwd(opts.cwd.as_deref(), default_root);
    let raw_from = Path::new(&opts.from_path);
    let spec_path = if raw_from.is_absolute() { raw_from.to_path_buf() } else { cwd.join(raw_from) };
    let Ok(raw_spec) = fs::read_to_string(&spec_path) else {
        eprintln!("Spec file not found: {}", spec_path.display());
        return 1;
    };
    if let Some(ref raw_cap) = opts.cap {
        if sanitize_cap(raw_cap).is_none() { eprintln!("Invalid --cap value: {:?}", raw_cap); return 1; }
    }
    let lines: Vec<String> = raw_spec.replace("\r\n", "\n").lines().map(str::to_string).collect();
    let slug = spec_path.file_stem().and_then(|s| s.to_str()).unwrap_or("").to_string();
    let fb_exists = opts.cap.as_deref().and_then(sanitize_cap).is_some_and(|c| cwd.join(format!("docs/tdq/specs/{}.md", c)).is_file());
    let (delta_mode, cap) = match parse_delta_marker(&lines, opts.cap.as_deref(), fb_exists) {
        Ok(pair) => pair,
        Err(err) => { eprintln!("{}", err); return 1; }
    };
    let (target_rel, outcome, today) = (format!("docs/tdq/specs/{}.md", cap), parse_spec_outcome(&lines), today_ymd());
    let target_path = cwd.join(&target_rel);
    let (merged_doc, meta) = apply_delta_to_doc(
        parse_living_spec(&target_path).as_ref(), &parse_spec_1c_deltas(&lines, delta_mode, &slug),
        &slug, outcome.as_deref(), &read_approved_lech(&cwd, &slug), &today,
    );
    let (adr_cand, new_kt) = plan_adr_promotion(&cwd, &slug, outcome.as_deref(), opts.no_adr, &today);
    let (new_spec, spec_changed) = mark_spec_merged(&lines);
    let adr_promoted = new_kt.is_some();
    if let Err(err) = persist_sync_outputs(
        opts.dry_run, &target_path, meta.changed.then(|| render_living_spec(&cap, &merged_doc)),
        &cwd.join("docs/kien-truc.md"), new_kt, &spec_path, spec_changed.then_some(new_spec),
    ) { eprintln!("{}", err); return 1; }
    let ctx = SyncPayloadCtx { cap: &cap, delta_mode, slug: &slug, target_rel: &target_rel, adr_cand: adr_cand.as_deref(), adr_promoted, spec_changed };
    let payload = build_sync_payload(opts, &ctx, &meta);
    cli_log("spec", &format!("sync {} ({}) dry_run={} +{} ~{} -{}", cap, delta_mode, opts.dry_run, meta.added.len(), meta.modified.len(), meta.removed.len()));
    emit_sync_output(&payload, opts.want_json);
    0
}

/// Execute `tdq spec sync --from <spec_path> [--cap <cap>] [--dry-run] [--json] [--no-adr] [--cwd <dir>]`.
pub fn run_spec_cmd(args: &[String], default_root: &Path) -> i32 {
    match parse_spec_args(args) {
        Ok(opts) => execute_sync(&opts, default_root),
        Err(rc) => rc,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::path::PathBuf;

    fn mk_tmp(tag: &str) -> PathBuf {
        let p = std::env::temp_dir().join(format!("tdq_spec_cmd_t_{}_{}", tag, std::process::id()));
        let _ = fs::remove_dir_all(&p);
        fs::create_dir_all(p.join("docs/tdq/spec")).unwrap();
        p
    }

    #[test]
    fn test_spec_sync_new_modifies_idempotent_and_dry_run() {
        let tmp = mk_tmp("sync");
        fs::write(tmp.join("docs/kien-truc.md"), "# Arch\n\n## Đã chốt\n\n- 2026-12-01: base.\n").unwrap();
        let spec1 = tmp.join("docs/tdq/spec/2026-12-14-0100-auth.md");
        fs::write(&spec1, concat!(
            "# SPEC — Auth\nNgày: 2026-12-14\nLane: full · Work kind: build · Trạng thái: ĐÃ DUYỆT\n",
            "## 1c. Hoàn chỉnh MVP\n| ID | Slice | Status | Criteria | Ref |\n|---|---|---|---|---|\n",
            "| M1 | Login | INCLUDED | WHEN valid, SYSTEM SHALL issue token (Oracle: Example-GWT) | §2#1 |\n",
            "| M2 | Lockout | ADDED | IF 5 fails, SYSTEM SHALL lock account (Oracle: Metric) | §2#2 |\n",
            "## 3. Cách tiếp cận & lý do\n- **Delta:** `NEW auth`\n- **Outcome:** Use HMAC session tokens.\n",
        )).unwrap();
        assert_eq!(run_spec_cmd(&["sync".into(), "--from".into(), spec1.to_string_lossy().into(), "--dry-run".into(), "--json".into()], &tmp), 0);
        assert!(!tmp.join("docs/tdq/specs/auth.md").exists());
        assert_eq!(run_spec_cmd(&["sync".into(), "--from".into(), spec1.to_string_lossy().into(), "--json".into()], &tmp), 0);
        let living1 = fs::read_to_string(tmp.join("docs/tdq/specs/auth.md")).unwrap();
        assert!(living1.contains("| M1 |") && living1.contains("| M2 |"));
        assert!(fs::read_to_string(&spec1).unwrap().contains("Trạng thái: MERGED"));
        assert!(fs::read_to_string(tmp.join("docs/kien-truc.md")).unwrap().contains("(candidate from 2026-12-14-0100-auth)"));
        assert_eq!(run_spec_cmd(&["sync".into(), "--from".into(), spec1.to_string_lossy().into()], &tmp), 0);
        assert_eq!(fs::read_to_string(tmp.join("docs/tdq/specs/auth.md")).unwrap(), living1);
        let _ = fs::remove_dir_all(&tmp);
    }
}
