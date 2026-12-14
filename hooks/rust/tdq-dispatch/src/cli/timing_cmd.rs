//! Rust CLI implementation for `tdq timing` (`tdq_timing.py` + `tdq_transcript.py`).

use crate::cli::{cli_log, DELEGATE_EXIT};
use crate::lock::{acquire_sidecar_lock, atomic_write_file};
use serde_json::{json, Map, Value};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};
use std::env;
use std::fs::{self, OpenOptions};
use std::io::{BufRead, BufReader, Read, Write};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

#[cfg(windows)]
use std::os::windows::process::CommandExt;

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x08000000;

const EXIT_SYNTAX: i32 = 2;
const MD_BLOAT_THRESHOLD: f64 = 2.5;
const MD_CODE_EXTS: &[&str] = &[
    ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts",
    ".go", ".rs", ".c", ".cc", ".cpp", ".h", ".hpp", ".cs", ".rb", ".php",
    ".java", ".sh", ".ps1", ".sql", ".html", ".css", ".scss", ".svelte",
    ".vue", ".kt", ".swift",
];
const MD_SKIP_PREFIXES: &[&str] = &[
    "docs/tdq/", "docs/workinglog/", "docs/architecture/",
    ".venv/", "target/", "node_modules/", ".tdq-worktrees/", ".tdq-runtime/",
];
const MAX_COMPACT_SOURCES: usize = 16;
const TIMING_REL: &str = "docs/tdq/timing.jsonl";
const TELEMETRY_REL: &str = "docs/tdq/.tdq-agent-telemetry.jsonl";
const METRIC_PAIRS: &[(&str, &str)] = &[
    ("api", "api_request_seconds"),
    ("tool", "tool_call_seconds"),
    ("job", "background_job_seconds"),
    ("observed", "observed_union_seconds"),
];
const METRIC_LABELS: &[&str] = &[
    "API request",
    "Tool wait",
    "Background job",
    "Observed union",
    "Unattributed",
];
const METRIC_KEYS: &[&str] = &[
    "api_request_seconds",
    "tool_call_seconds",
    "background_job_seconds",
    "observed_union_seconds",
    "unattributed_seconds",
];

#[derive(Debug, Clone, Default)]
struct TimingArgs {
    cmd: String,
    want_json: bool,
    now: Option<String>,
    transcript_dir: Option<String>,
    project: Option<String>,
    slug: Option<String>,
    host: String,
    session_ids: Vec<String>,
    transcript_cache: String,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash)]
enum Kind {
    Api,
    Tool,
    Job,
}

impl Kind {
    fn as_str(self) -> &'static str {
        match self {
            Self::Api => "api",
            Self::Tool => "tool",
            Self::Job => "job",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum MarkPhase {
    Start,
    End,
    Progress,
}

#[derive(Debug, Clone)]
struct Mark {
    kind: Kind,
    phase: MarkPhase,
    id: String,
    at_us: i128,
    event_id: Option<String>,
}

#[derive(Debug, Clone)]
struct Span {
    kind: Kind,
    start_us: i128,
    end_us: i128,
    id: String,
}

#[derive(Debug, Clone)]
struct SourceState {
    path: String,
    host: Option<String>,
    session_id: Option<String>,
    status: &'static str,
    reason: &'static str,
    counters: BTreeMap<String, u64>,
    hosts: BTreeSet<String>,
    projects: BTreeSet<String>,
    sessions: BTreeSet<String>,
    marks: Vec<Mark>,
    user_gates: Vec<(i128, i128)>,
    issues_api: BTreeSet<String>,
    issues_tool: BTreeSet<String>,
    issues_job: BTreeSet<String>,
    general: BTreeSet<String>,
    capabilities: BTreeSet<Kind>,
}

impl SourceState {
    fn new(path: &Path) -> Self {
        Self {
            path: path.to_string_lossy().into_owned(),
            host: None,
            session_id: None,
            status: "unavailable",
            reason: "unrecognized_schema",
            counters: BTreeMap::new(),
            hosts: BTreeSet::new(),
            projects: BTreeSet::new(),
            sessions: BTreeSet::new(),
            marks: Vec::new(),
            user_gates: Vec::new(),
            issues_api: BTreeSet::new(),
            issues_tool: BTreeSet::new(),
            issues_job: BTreeSet::new(),
            general: BTreeSet::new(),
            capabilities: BTreeSet::new(),
        }
    }

    fn issue(&mut self, reason: &str, kind: Option<Kind>) {
        *self.counters.entry(reason.to_string()).or_insert(0) += 1;
        match kind {
            Some(Kind::Api) => {
                self.issues_api.insert(reason.to_string());
            }
            Some(Kind::Tool) => {
                self.issues_tool.insert(reason.to_string());
            }
            Some(Kind::Job) => {
                self.issues_job.insert(reason.to_string());
            }
            None => {
                self.general.insert(reason.to_string());
            }
        }
    }

    fn issues_for(&self, kind: Kind) -> &BTreeSet<String> {
        match kind {
            Kind::Api => &self.issues_api,
            Kind::Tool => &self.issues_tool,
            Kind::Job => &self.issues_job,
        }
    }
}

static QUIET_TIMING: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

fn timing_log(msg: &str) {
    if QUIET_TIMING.load(std::sync::atomic::Ordering::Relaxed) {
        return;
    }
    if env::var("TDQ_LOG").as_deref() != Ok("0") {
        cli_log("timing", msg);
    }
}

fn parse_flag_val(
    args: &[String],
    idx: &mut usize,
    name: &str,
) -> Result<Option<String>, ()> {
    let arg = &args[*idx];
    if arg == name {
        if *idx + 1 >= args.len() {
            return Err(());
        }
        *idx += 1;
        return Ok(Some(args[*idx].clone()));
    }
    if let Some(rest) = arg.strip_prefix(&format!("{}=", name)) {
        return Ok(Some(rest.to_string()));
    }
    Ok(None)
}

fn apply_timing_flag(
    args: &[String],
    idx: &mut usize,
    parsed: &mut TimingArgs,
) -> Result<bool, ()> {
    let arg = args[*idx].as_str();
    match arg {
        "--json" => {
            parsed.want_json = true;
            return Ok(true);
        }
        "-h" | "--help" => return Err(()),
        _ => {}
    }
    for (flag, slot) in [
        ("--now", &mut parsed.now),
        ("--transcript-dir", &mut parsed.transcript_dir),
        ("--project", &mut parsed.project),
        ("--slug", &mut parsed.slug),
    ] {
        if let Some(v) = parse_flag_val(args, idx, flag)? {
            *slot = Some(v);
            return Ok(true);
        }
    }
    if let Some(v) = parse_flag_val(args, idx, "--host")? {
        if !matches!(v.as_str(), "auto" | "claude" | "codex" | "antigravity" | "agy") {
            return Err(());
        }
        parsed.host = v;
        return Ok(true);
    }
    if let Some(v) = parse_flag_val(args, idx, "--session-id")? {
        parsed.session_ids.push(v);
        return Ok(true);
    }
    if let Some(v) = parse_flag_val(args, idx, "--transcript-cache")? {
        if !matches!(v.as_str(), "off" | "auto" | "incremental") {
            return Err(());
        }
        parsed.transcript_cache = v;
        return Ok(true);
    }
    Ok(false)
}

fn parse_timing_args(args: &[String]) -> Option<TimingArgs> {
    let mut parsed = TimingArgs {
        host: "auto".to_string(),
        transcript_cache: "incremental".to_string(),
        ..TimingArgs::default()
    };
    let mut i = 0;
    while i < args.len() {
        if apply_timing_flag(args, &mut i, &mut parsed).ok()? {
            i += 1;
            continue;
        }
        let arg = &args[i];
        if arg.starts_with('-') || !parsed.cmd.is_empty() {
            return None;
        }
        if !matches!(arg.as_str(), "show" | "close" | "status" | "roles") {
            return None;
        }
        parsed.cmd = arg.clone();
        i += 1;
    }
    if parsed.cmd.is_empty() {
        None
    } else {
        Some(parsed)
    }
}

fn resolve_project_dir(explicit: Option<&str>, default_root: &Path) -> PathBuf {
    if let Some(p) = explicit.filter(|s| !s.trim().is_empty()) {
        return abs_expand(p, default_root);
    }
    if let Ok(env_dir) = env::var("TDQ_PROJECT_DIR") {
        let trimmed = env_dir.trim();
        if !trimmed.is_empty() {
            return abs_expand(trimmed, default_root);
        }
    }
    let mut cur = default_root.to_path_buf();
    loop {
        if cur.join("docs").join("tdq").join("state.json").is_file() || cur.join(".git").exists() {
            return cur;
        }
        let Some(parent) = cur.parent() else {
            break;
        };
        if parent == cur {
            break;
        }
        cur = parent.to_path_buf();
    }
    default_root.to_path_buf()
}

fn home_dir_path() -> Option<PathBuf> {
    if cfg!(windows) {
        env::var_os("USERPROFILE")
            .filter(|v| !v.is_empty())
            .or_else(|| env::var_os("HOME").filter(|v| !v.is_empty()))
            .map(PathBuf::from)
    } else {
        env::var_os("HOME")
            .filter(|v| !v.is_empty())
            .or_else(|| env::var_os("USERPROFILE").filter(|v| !v.is_empty()))
            .map(PathBuf::from)
    }
}

fn expand_tilde(raw: &str) -> String {
    if raw == "~" || raw.starts_with("~/") || raw.starts_with("~\\") {
        if let Some(h) = home_dir_path() {
            let tail = raw.strip_prefix('~').unwrap_or("");
            let trimmed = tail.trim_start_matches(['/', '\\']);
            return if trimmed.is_empty() {
                h.to_string_lossy().into_owned()
            } else {
                h.join(trimmed).to_string_lossy().into_owned()
            };
        }
    }
    raw.to_string()
}

fn is_windows_abs(p: &str) -> bool {
    let b = p.as_bytes();
    (b.len() >= 3 && b[0].is_ascii_alphabetic() && b[1] == b':' && (b[2] == b'/' || b[2] == b'\\'))
        || p.starts_with("\\\\")
}

fn abs_expand(raw: &str, base: &Path) -> PathBuf {
    let exp = expand_tilde(raw);
    let p = Path::new(&exp);
    if p.is_absolute() || is_windows_abs(&exp) {
        p.to_path_buf()
    } else {
        base.join(p)
    }
}

fn norm_win_path(raw: &str) -> String {
    let replaced = raw.replace('/', "\\");
    let (prefix, rest) = if let Some(s) = replaced.strip_prefix("\\\\") {
        let mut parts = s.splitn(3, '\\');
        let srv = parts.next().unwrap_or("");
        let shr = parts.next().unwrap_or("");
        let tail = parts.next().unwrap_or("");
        (format!("\\\\{}\\{}", srv, shr), tail.to_string())
    } else if replaced.len() >= 2 && replaced.as_bytes()[1] == b':' {
        (replaced[..2].to_string(), replaced[2..].to_string())
    } else {
        (String::new(), replaced)
    };
    let mut stack: Vec<&str> = Vec::new();
    for seg in rest.split('\\') {
        if seg.is_empty() || seg == "." {
            continue;
        }
        if seg == ".." {
            stack.pop();
        } else {
            stack.push(seg);
        }
    }
    if prefix.is_empty() {
        if stack.is_empty() { ".".to_string() } else { stack.join("\\") }
    } else if stack.is_empty() {
        format!("{}\\", prefix)
    } else {
        format!("{}\\{}", prefix, stack.join("\\"))
    }
}

fn norm_posix_path(raw: &str) -> String {
    let lead = if raw.starts_with("//") && !raw.starts_with("///") { "//" } else { "/" };
    let mut stack: Vec<&str> = Vec::new();
    for seg in raw.split('/') {
        if seg.is_empty() || seg == "." {
            continue;
        }
        if seg == ".." {
            stack.pop();
        } else {
            stack.push(seg);
        }
    }
    if stack.is_empty() {
        lead.to_string()
    } else {
        format!("{}{}", lead, stack.join("/"))
    }
}

fn absolute_project_str(project_dir: &Path) -> String {
    let raw = expand_tilde(&project_dir.to_string_lossy());
    if is_windows_abs(&raw) {
        norm_win_path(&raw)
    } else if raw.starts_with('/') {
        norm_posix_path(&raw)
    } else {
        let joined = env::current_dir().unwrap_or_else(|_| PathBuf::from(".")).join(&raw);
        let s = joined.to_string_lossy().into_owned();
        if is_windows_abs(&s) { norm_win_path(&s) } else { norm_posix_path(&s) }
    }
}

fn normalize_project(raw: &str) -> String {
    let exp = expand_tilde(raw);
    if is_windows_abs(&exp) {
        norm_win_path(&exp).to_ascii_lowercase()
    } else if exp.starts_with('/') {
        norm_posix_path(&exp)
    } else {
        absolute_project_str(Path::new(&exp))
    }
}

fn days_from_civil(y: i64, m: u32, d: u32) -> Option<i64> {
    if !(1..=12).contains(&m) || !(1..=31).contains(&d) {
        return None;
    }
    let y_adj = y - i64::from(m <= 2);
    let era = if y_adj >= 0 { y_adj } else { y_adj - 399 } / 400;
    let yoe = (y_adj - era * 400) as u64;
    let doy = (153 * u64::from(if m > 2 { m - 3 } else { m + 9 }) + 2) / 5 + u64::from(d) - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    Some(era * 146_097 + doe as i64 - 719_468)
}

fn parse_frac_us(frac: &str) -> Option<i128> {
    if frac.is_empty() || !frac.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    let mut digits = frac.as_bytes().to_vec();
    while digits.len() < 6 {
        digits.push(b'0');
    }
    let s = std::str::from_utf8(&digits[..6]).ok()?;
    s.parse::<i128>().ok()
}

fn parse_tz_suffix(tz: &str) -> Option<i128> {
    if tz == "Z" || tz == "z" {
        return Some(0);
    }
    let b = tz.as_bytes();
    if b.is_empty() || (b[0] != b'+' && b[0] != b'-') {
        return None;
    }
    let sign = if b[0] == b'+' { 1_i128 } else { -1_i128 };
    let rest = &tz[1..];
    let (hh, mm) = if let Some((h, m)) = rest.split_once(':') {
        (h.parse::<i128>().ok()?, m.parse::<i128>().ok()?)
    } else if rest.len() == 4 {
        (rest[..2].parse::<i128>().ok()?, rest[2..4].parse::<i128>().ok()?)
    } else if rest.len() == 2 {
        (rest.parse::<i128>().ok()?, 0)
    } else {
        return None;
    };
    if hh > 23 || mm > 59 {
        return None;
    }
    Some(sign * (hh * 3_600 + mm * 60))
}

fn split_time_and_tz(rest: &str) -> Option<(&str, &str)> {
    if let Some(pos) = rest.rfind(['Z', 'z', '+', '-']) {
        Some((&rest[..pos], &rest[pos..]))
    } else {
        None
    }
}

fn parse_iso_timestamp_us(raw: &str) -> Option<i128> {
    let s = raw.trim();
    if s.len() < 20 || !s.is_ascii() {
        return None;
    }
    let b = s.as_bytes();
    if b[4] != b'-' || b[7] != b'-' || (b[10] != b'T' && b[10] != b' ') {
        return None;
    }
    let y = s[0..4].parse::<i64>().ok()?;
    let m = s[5..7].parse::<u32>().ok()?;
    let d = s[8..10].parse::<u32>().ok()?;
    let days = days_from_civil(y, m, d)?;
    let (time_part, tz_part) = split_time_and_tz(&s[11..])?;
    let tz_secs = parse_tz_suffix(tz_part)?;
    let (hms, frac_us) = match time_part.split_once('.') {
        Some((h, f)) => (h, parse_frac_us(f)?),
        None => (time_part, 0),
    };
    if hms.len() != 8 || hms.as_bytes()[2] != b':' || hms.as_bytes()[5] != b':' {
        return None;
    }
    let hh = hms[0..2].parse::<i128>().ok()?;
    let mm = hms[3..5].parse::<i128>().ok()?;
    let ss = hms[6..8].parse::<i128>().ok()?;
    if hh > 23 || mm > 59 || ss > 59 {
        return None;
    }
    let base_s = (days as i128) * 86_400 + hh * 3_600 + mm * 60 + ss - tz_secs;
    Some(base_s * 1_000_000 + frac_us)
}

fn normalize_iso_display(raw: &str) -> String {
    let s = raw.trim();
    if let Some(stem) = s.strip_suffix('Z').or_else(|| s.strip_suffix('z')) {
        format!("{}+00:00", stem)
    } else {
        s.to_string()
    }
}

fn now_utc_iso_and_us() -> (String, i128) {
    let dur = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default();
    let us = dur.as_micros() as i128;
    let stamp = crate::storage::now_iso_utc();
    let iso = normalize_iso_display(&stamp);
    (iso, us)
}

fn dinh_dang(giay: Option<f64>) -> String {
    let Some(g) = giay else {
        return "—".to_string();
    };
    let sec = g.round_ties_even() as i64;
    if sec < 60 {
        return format!("{}s", sec);
    }
    let (phut, du) = (sec.div_euclid(60), sec.rem_euclid(60));
    if phut < 60 {
        let mins = if du < 30 { phut } else { phut + 1 };
        return format!("{} min", mins);
    }
    let (gio, rem_m) = (phut.div_euclid(60), phut.rem_euclid(60));
    if rem_m == 0 {
        format!("{}h", gio)
    } else {
        format!("{}h {:02}min", gio, rem_m)
    }
}

fn collect_phase_marks(history: &[Value], diagnostics: &mut Vec<String>) -> Vec<(String, i128)> {
    let mut marks: Vec<(String, i128)> = Vec::new();
    for item in history {
        let phase = item.get("phase").and_then(|v| v.as_str()).filter(|s| !s.is_empty());
        let at = item.get("at").and_then(|v| v.as_str()).and_then(parse_iso_timestamp_us);
        match (phase, at) {
            (Some(p), Some(t)) => {
                if let Some((prev_p, prev_t)) = marks.last() {
                    if t < *prev_t {
                        diagnostics.push("phase_out_of_order".to_string());
                        continue;
                    }
                    if prev_p == p && *prev_t == t {
                        diagnostics.push("duplicate_phase_mark".to_string());
                        continue;
                    }
                }
                marks.push((p.to_string(), t));
            }
            _ => diagnostics.push("invalid_phase_mark".to_string()),
        }
    }
    marks
}

fn cua_so_phase(
    state: &Value,
    ket_thuc_us: i128,
    diagnostics: &mut Vec<String>,
) -> Vec<(String, i128, i128)> {
    let Some(start) = state.get("started_at").and_then(|v| v.as_str()).and_then(parse_iso_timestamp_us) else {
        diagnostics.push("invalid_request_window".to_string());
        return Vec::new();
    };
    if ket_thuc_us < start {
        diagnostics.push("invalid_request_window".to_string());
        return Vec::new();
    }
    let Some(history) = state.get("phase_history").and_then(|v| v.as_array()) else {
        diagnostics.push("invalid_phase_history".to_string());
        return Vec::new();
    };
    let marks = collect_phase_marks(history, diagnostics);
    let mut windows = Vec::new();
    for i in 0..marks.len() {
        let (ref phase, at) = marks[i];
        let stop = if i + 1 < marks.len() { marks[i + 1].1 } else { ket_thuc_us };
        let left = start.max(at);
        let right = ket_thuc_us.min(stop);
        if left < right || (left == right && start <= at && at < ket_thuc_us) {
            windows.push((phase.clone(), left, right));
        }
    }
    windows
}

fn claude_transcript_dir(project_dir: &Path, home: &Path) -> PathBuf {
    let proj = absolute_project_str(project_dir);
    let slug: String = proj
        .chars()
        .map(|c| if c.is_ascii_alphanumeric() { c } else { '-' })
        .collect();
    home.join(".claude").join("projects").join(slug)
}

fn claude_directories(project_dir: &Path, home: &Path) -> Vec<PathBuf> {
    let expected = claude_transcript_dir(project_dir, home);
    if !is_windows_abs(&absolute_project_str(project_dir)) {
        return vec![expected];
    }
    let Some(parent) = expected.parent() else {
        return vec![expected];
    };
    if !parent.is_dir() {
        return vec![expected];
    }
    let target_name = expected.file_name().and_then(|n| n.to_str()).unwrap_or("");
    let matched: Vec<PathBuf> = fs::read_dir(parent)
        .ok()
        .into_iter()
        .flatten()
        .flatten()
        .map(|e| e.path())
        .filter(|p| {
            p.file_name()
                .and_then(|n| n.to_str())
                .map(|n| n.eq_ignore_ascii_case(target_name))
                .unwrap_or(false)
        })
        .collect();
    if matched.is_empty() { vec![expected] } else { matched }
}

fn entry_mtime_at_least(path: &Path, min_mtime: Option<f64>) -> bool {
    let Some(min_m) = min_mtime else {
        return true;
    };
    let Ok(meta) = fs::metadata(path) else {
        return true;
    };
    let Ok(mod_time) = meta.modified() else {
        return true;
    };
    let secs = mod_time.duration_since(UNIX_EPOCH).unwrap_or_default().as_secs_f64();
    secs >= min_m
}

fn walk_jsonl(root: &Path, min_mtime: Option<f64>) -> Vec<PathBuf> {
    if !root.exists() {
        return Vec::new();
    }
    let mut files = Vec::new();
    let mut stack = vec![root.to_path_buf()];
    while let Some(dir) = stack.pop() {
        let Ok(entries) = fs::read_dir(&dir) else {
            files.push(dir);
            continue;
        };
        let mut has_compact = false;
        let mut jsonl = Vec::new();
        for entry in entries.flatten() {
            let p = entry.path();
            let name = entry.file_name().to_string_lossy().into_owned();
            if name.ends_with(".jsonl") && p.is_file() {
                if name == "transcript.jsonl" {
                    has_compact = true;
                }
                jsonl.push((name, p));
            } else if name != "chunks" && p.is_dir() {
                stack.push(p);
            }
        }
        for (name, p) in jsonl {
            if has_compact && name == "transcript_full.jsonl" {
                continue;
            }
            if entry_mtime_at_least(&p, min_mtime) {
                files.push(p);
            }
        }
    }
    files
}

fn agy_jsonl_candidates(home: &Path, min_mtime: Option<f64>) -> Vec<PathBuf> {
    let base = home.join(".gemini").join("antigravity").join("brain");
    let Ok(entries) = fs::read_dir(&base) else {
        return Vec::new();
    };
    let mut found = Vec::new();
    for entry in entries.flatten() {
        let Ok(ft) = entry.file_type() else {
            continue;
        };
        if !ft.is_dir() {
            continue;
        }
        let logs_dir = entry.path().join(".system_generated").join("logs");
        for fname in ["transcript.jsonl", "transcript_full.jsonl"] {
            let fpath = logs_dir.join(fname);
            if let Ok(meta) = fs::metadata(&fpath) {
                let ok = min_mtime
                    .and_then(|m| {
                        meta.modified()
                            .ok()
                            .map(|t| t.duration_since(UNIX_EPOCH).unwrap_or_default().as_secs_f64() >= m)
                    })
                    .unwrap_or(true);
                if ok {
                    found.push(fpath);
                }
                break;
            }
        }
    }
    found
}

fn candidate_paths(
    project_dir: &Path,
    transcript_dir: Option<&str>,
    host: &str,
    min_mtime: Option<f64>,
) -> Vec<PathBuf> {
    let mut candidates = Vec::new();
    let mut roots = Vec::new();
    if let Some(tdir) = transcript_dir {
        let p = PathBuf::from(tdir);
        if !p.is_dir() {
            return vec![p];
        }
        roots.push(p);
    } else if let Some(home) = home_dir_path() {
        if matches!(host, "auto" | "claude") {
            roots.extend(claude_directories(project_dir, &home));
        }
        if matches!(host, "auto" | "codex") {
            roots.push(home.join(".codex").join("sessions"));
        }
        if matches!(host, "auto" | "antigravity") {
            candidates.extend(agy_jsonl_candidates(&home, min_mtime));
        }
    }
    for root in roots {
        candidates.extend(walk_jsonl(&root, min_mtime));
    }
    candidates.sort_by(|a, b| a.to_string_lossy().cmp(&b.to_string_lossy()));
    candidates.dedup();
    candidates
}

fn runtime_agy_sessions(project_dir: &Path) -> HashSet<String> {
    let rt_dir = PathBuf::from(absolute_project_str(project_dir))
        .join("docs")
        .join("tdq")
        .join(".tdq-runtime");
    let mut sids = HashSet::new();
    let patterns = [
        ("turn-meta-", ".json"),
        ("turns-", ".jsonl"),
        ("pending-reminders-", ".jsonl"),
        ("checkpoint-", ".json"),
    ];
    if let Ok(entries) = fs::read_dir(&rt_dir) {
        for entry in entries.flatten() {
            let name = entry.file_name().to_string_lossy().into_owned();
            for (pref, suf) in patterns {
                if let Some(mid) = name.strip_prefix(pref).and_then(|s| s.strip_suffix(suf)) {
                    if !mid.is_empty() {
                        sids.insert(mid.to_string());
                    }
                    break;
                }
            }
        }
    }
    if let Ok(raw) = fs::read_to_string(rt_dir.join("sessions.json")) {
        if let Ok(Value::Object(map)) = serde_json::from_str::<Value>(&raw) {
            for k in map.keys() {
                if !k.is_empty() {
                    sids.insert(k.clone());
                }
            }
        }
    }
    sids
}

fn pct_decode(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = Vec::with_capacity(b.len());
    let mut i = 0;
    while i < b.len() {
        if b[i] == b'%' && i + 2 < b.len() {
            if let Ok(v) = u8::from_str_radix(&s[i + 1..i + 3], 16) {
                out.push(v);
                i += 3;
                continue;
            }
        }
        out.push(b[i]);
        i += 1;
    }
    String::from_utf8_lossy(&out).into_owned()
}

fn normalize_project_uri(val: &str) -> String {
    let Some(rest) = val.strip_prefix("file://") else {
        return val.to_string();
    };
    let (netloc, raw_path) = match rest.find('/') {
        Some(pos) => (&rest[..pos], &rest[pos..]),
        None => (rest, ""),
    };
    let path = pct_decode(raw_path);
    if netloc.len() == 2 && netloc.as_bytes()[0].is_ascii_alphabetic() && netloc.as_bytes()[1] == b':' {
        return format!("{}{}", netloc, path);
    }
    if !netloc.is_empty() && !netloc.eq_ignore_ascii_case("localhost") {
        return format!("\\\\{}{}", netloc, path.replace('/', "\\"));
    }
    let pb = path.as_bytes();
    if pb.len() >= 4 && pb[0] == b'/' && pb[1].is_ascii_alphabetic() && pb[2] == b':' && (pb[3] == b'/' || pb[3] == b'\\') {
        return path[1..].to_string();
    }
    path
}

fn identity_value(source: &mut SourceState, value: Option<&Value>, is_project: bool) {
    let Some(val) = value else {
        return;
    };
    if val.is_null() {
        return;
    }
    let Some(s) = val.as_str().filter(|s| !s.is_empty()) else {
        source.issue("invalid_metadata", None);
        return;
    };
    if is_project {
        if !(is_windows_abs(s) || s.starts_with('/')) {
            source.issue("invalid_metadata", None);
        } else {
            source.projects.insert(normalize_project(s));
        }
    } else {
        source.sessions.insert(s.to_string());
    }
}

fn is_claude_type(t: &str) -> bool {
    matches!(t, "api-request" | "assistant" | "user" | "system" | "progress")
}

fn is_codex_type(t: &str) -> bool {
    matches!(t, "session_meta" | "response_item" | "event_msg" | "turn_context")
}

fn is_agy_type(t: &str) -> bool {
    matches!(
        t,
        "USER_INPUT"
            | "PLANNER_RESPONSE"
            | "SYSTEM"
            | "TOOL_RESPONSE"
            | "GENERIC"
            | "SYSTEM_MESSAGE"
            | "CHECKPOINT"
            | "ERROR_MESSAGE"
    )
}

fn is_untimed_type(t: &str) -> bool {
    matches!(
        t,
        "api-request-shape"
            | "api-request-blob"
            | "last-prompt"
            | "cost-state"
            | "file-history-snapshot"
            | "queue-operation"
            | "summary"
            | "custom-title"
            | "agent-name"
            | "agent-color"
            | "tag"
            | "saved_hook_context"
            | "pr-link"
            | "token_usage_record"
            | "compacted"
            | "world_state"
            | "GENERIC"
            | "SYSTEM_MESSAGE"
            | "CHECKPOINT"
            | "ERROR_MESSAGE"
    )
}

fn read_metadata(record: &Map<String, Value>, source: &mut SourceState) {
    let Some(etype) = record.get("type").and_then(|v| v.as_str()) else {
        return;
    };
    if is_claude_type(etype) {
        source.hosts.insert("claude".to_string());
        identity_value(source, record.get("cwd"), true);
        identity_value(source, record.get("sessionId"), false);
    } else if is_codex_type(etype) {
        source.hosts.insert("codex".to_string());
        let Some(payload) = record.get("payload").and_then(|v| v.as_object()) else {
            source.issue("invalid_records", None);
            return;
        };
        if matches!(etype, "session_meta" | "turn_context") {
            identity_value(source, payload.get("cwd"), true);
        }
        if etype == "session_meta" {
            let sid_val = payload.get("id").or_else(|| payload.get("session_id"));
            identity_value(source, sid_val, false);
        }
    } else if is_agy_type(etype) {
        source.hosts.insert("antigravity".to_string());
        let proj_val = record
            .get("workspace_root")
            .or_else(|| record.get("workspace"))
            .or_else(|| record.get("cwd"))
            .or_else(|| record.get("project"));
        if let Some(Value::String(s)) = proj_val {
            let norm = Value::String(normalize_project_uri(s));
            identity_value(source, Some(&norm), true);
        } else {
            identity_value(source, proj_val, true);
        }
        let sid_val = record
            .get("conversation_id")
            .or_else(|| record.get("conversationId"));
        identity_value(source, sid_val, false);
    } else if !is_untimed_type(etype) {
        source.issue("unknown_events", None);
    }
}

fn push_mark(
    source: &mut SourceState,
    ts_val: Option<&Value>,
    kind: Kind,
    phase: MarkPhase,
    id_val: Option<&Value>,
    event_id: Option<String>,
) {
    source.capabilities.insert(kind);
    let Some(identity) = id_val.and_then(|v| v.as_str()).filter(|s| !s.is_empty()) else {
        source.issue("missing_ids", Some(kind));
        return;
    };
    let Some(at_us) = ts_val.and_then(|v| v.as_str()).and_then(parse_iso_timestamp_us) else {
        source.issue("invalid_timestamps", Some(kind));
        return;
    };
    source.marks.push(Mark {
        kind,
        phase,
        id: identity.to_string(),
        at_us,
        event_id,
    });
}

fn event_id_from_val(val: Option<&Value>, source: &mut SourceState, kind: Kind) -> Option<Option<String>> {
    match val {
        None | Some(Value::Null) => Some(None),
        Some(Value::String(s)) => Some(Some(s.clone())),
        Some(Value::Number(n)) => Some(Some(n.to_string())),
        _ => {
            source.issue("invalid_records", Some(kind));
            None
        }
    }
}

fn read_claude_response(record: &Map<String, Value>, source: &mut SourceState) {
    let Some(msg) = record.get("message").and_then(|v| v.as_object()) else {
        return;
    };
    let Some(req_ref) = record.get("requestRef").and_then(|v| v.as_str()).filter(|s| !s.is_empty()) else {
        return;
    };
    let stop_reason = match msg.get("stop_reason") {
        None | Some(Value::Null) => None,
        Some(Value::String(s)) => Some(s.as_str()),
        Some(_) => {
            source.issue("invalid_records", Some(Kind::Api));
            return;
        }
    };
    let phase = if stop_reason.map(|s| !s.is_empty()).unwrap_or(false) {
        MarkPhase::End
    } else {
        MarkPhase::Progress
    };
    let Some(mut eid) = event_id_from_val(record.get("uuid"), source, Kind::Api) else {
        return;
    };
    if eid.is_none() {
        if let Some(idx_val) = record.get("apiBlockIndex") {
            let msg_id = msg.get("id").and_then(|v| v.as_str()).unwrap_or("None");
            let idx_str = match idx_val {
                Value::String(s) => s.clone(),
                Value::Number(n) => n.to_string(),
                _ => idx_val.to_string(),
            };
            eid = Some(format!("{}:{}", msg_id, idx_str));
        }
    }
    let req_val = Value::String(req_ref.to_string());
    push_mark(source, record.get("timestamp"), Kind::Api, phase, Some(&req_val), eid);
}

fn read_claude_record(record: &Map<String, Value>, source: &mut SourceState) {
    let Some(etype) = record.get("type").and_then(|v| v.as_str()) else {
        return;
    };
    if etype == "api-request" {
        push_mark(source, record.get("timestamp"), Kind::Api, MarkPhase::Start, record.get("id"), None);
        return;
    }
    if etype != "assistant" && etype != "user" {
        return;
    }
    source.capabilities.insert(Kind::Tool);
    if etype == "assistant" {
        read_claude_response(record, source);
    }
    let Some(msg) = record.get("message").and_then(|v| v.as_object()) else {
        source.issue("invalid_records", None);
        return;
    };
    let Some(content) = msg.get("content") else {
        return;
    };
    if content.is_string() {
        return;
    }
    let Some(blocks) = content.as_array() else {
        source.issue("invalid_records", None);
        return;
    };
    for block in blocks {
        let Some(bmap) = block.as_object() else {
            source.issue("invalid_records", None);
            continue;
        };
        match bmap.get("type").and_then(|v| v.as_str()) {
            Some("tool_use") => {
                push_mark(source, record.get("timestamp"), Kind::Tool, MarkPhase::Start, bmap.get("id"), None);
            }
            Some("tool_result") => {
                push_mark(source, record.get("timestamp"), Kind::Tool, MarkPhase::End, bmap.get("tool_use_id"), None);
            }
            _ => {}
        }
    }
}

fn read_codex_record(record: &Map<String, Value>, source: &mut SourceState) {
    let Some(payload) = record.get("payload").and_then(|v| v.as_object()) else {
        return;
    };
    let etype = record.get("type").and_then(|v| v.as_str()).unwrap_or("");
    if etype == "session_meta" {
        source.capabilities.insert(Kind::Tool);
    }
    if etype != "response_item" {
        return;
    }
    match payload.get("type").and_then(|v| v.as_str()) {
        Some("function_call" | "custom_tool_call") => {
            push_mark(source, record.get("timestamp"), Kind::Tool, MarkPhase::Start, payload.get("call_id"), None);
        }
        Some("function_call_output" | "custom_tool_call_output") => {
            push_mark(source, record.get("timestamp"), Kind::Tool, MarkPhase::End, payload.get("call_id"), None);
        }
        _ => {}
    }
}

fn extract_agy_generic_span(record: &Map<String, Value>) -> Option<(String, String, bool)> {
    let text = record
        .get("content")
        .and_then(|v| v.as_str())
        .or_else(|| record.get("text").and_then(|v| v.as_str()))
        .filter(|s| !s.is_empty())?;
    let (mut created_at, mut completed_at, mut idx) = (None, None, 0usize);
    let lines: Vec<&str> = text.lines().collect();
    for (i, raw) in lines.iter().enumerate() {
        let stripped = raw.trim();
        if stripped.is_empty() { idx = i + 1; continue; }
        let lower = stripped.to_ascii_lowercase();
        if let Some(val) = lower.strip_prefix("created at:") {
            created_at = Some(stripped[stripped.len() - val.len()..].trim().to_string());
            idx = i + 1;
        } else if let Some(val) = lower.strip_prefix("completed at:") {
            completed_at = Some(stripped[stripped.len() - val.len()..].trim().to_string());
            idx = i + 1;
        } else { idx = i; break; }
    }
    let body = lines[idx..].join("\n");
    let bt = body.trim_start();
    let is_ask = bt.starts_with(['A', 'a'])
        && bt[1..].find(':').is_some_and(|p| p > 0 && bt[1..1 + p].bytes().all(|b| b.is_ascii_digit()));
    match (created_at, completed_at) {
        (Some(c), Some(d)) if !c.is_empty() && !d.is_empty() => Some((c, d, is_ask)),
        _ => None,
    }
}

fn read_agy_planner(record: &Map<String, Value>, source: &mut SourceState, step_id: &str, at_val: Option<&Value>) {
    let end_val = record.get("completed_at").or_else(|| record.get("ended_at"));
    if end_val.is_some() {
        let id_v = Value::String(format!("api:{}", step_id));
        push_mark(source, at_val, Kind::Api, MarkPhase::Start, Some(&id_v), Some(step_id.to_string()));
        push_mark(source, end_val, Kind::Api, MarkPhase::End, Some(&id_v), Some(step_id.to_string()));
    } else {
        let id_v = Value::String(format!("step:{}", step_id));
        push_mark(source, at_val, Kind::Api, MarkPhase::End, Some(&id_v), Some(step_id.to_string()));
    }
    let Some(tcalls) = record.get("tool_calls").and_then(|v| v.as_array()) else {
        return;
    };
    for (idx, call) in tcalls.iter().enumerate() {
        let Some(cmap) = call.as_object() else { continue };
        if matches!(cmap.get("name").and_then(|v| v.as_str()), Some("ask_question" | "ask_user_question")) {
            continue;
        }
        source.capabilities.insert(Kind::Tool);
        let cid = cmap
            .get("id")
            .and_then(|v| v.as_str())
            .filter(|s| !s.is_empty())
            .map(str::to_string)
            .unwrap_or_else(|| format!("agy:{}:{}", step_id, idx));
        let cid_v = Value::String(cid);
        push_mark(source, at_val, Kind::Tool, MarkPhase::Start, Some(&cid_v), Some(step_id.to_string()));
        push_mark(source, at_val, Kind::Tool, MarkPhase::End, Some(&cid_v), Some(step_id.to_string()));
    }
}

fn read_agy_record(record: &Map<String, Value>, source: &mut SourceState) {
    let etype = record.get("type").and_then(|v| v.as_str()).unwrap_or("");
    if !is_agy_type(etype) {
        return;
    }
    let step_id = match record.get("step_index") {
        None | Some(Value::Null) => "0".to_string(),
        Some(Value::String(s)) => s.clone(),
        Some(Value::Number(n)) => n.to_string(),
        Some(other) => other.to_string(),
    };
    if etype == "GENERIC" {
        if let Some((start_s, end_s, is_ask)) = extract_agy_generic_span(record) {
            if is_ask {
                if let (Some(s_us), Some(e_us)) = (parse_iso_timestamp_us(&start_s), parse_iso_timestamp_us(&end_s)) {
                    if e_us >= s_us {
                        source.user_gates.push((s_us, e_us));
                    }
                }
                return;
            }
            source.capabilities.insert(Kind::Tool);
            let id_v = Value::String(format!("step:{}", step_id));
            let (s_v, e_v) = (Value::String(start_s), Value::String(end_s));
            push_mark(source, Some(&s_v), Kind::Tool, MarkPhase::Start, Some(&id_v), Some(step_id.clone()));
            push_mark(source, Some(&e_v), Kind::Tool, MarkPhase::End, Some(&id_v), Some(step_id));
        }
        return;
    }
    let at_val = record.get("created_at").or_else(|| record.get("timestamp"));
    if etype == "USER_INPUT" {
        source.capabilities.insert(Kind::Api);
        let id_v = Value::String(format!("step:{}", step_id));
        push_mark(source, at_val, Kind::Api, MarkPhase::Start, Some(&id_v), Some(step_id));
    } else if etype == "PLANNER_RESPONSE" {
        read_agy_planner(record, source, &step_id, at_val);
    }
}

fn selection_rejection(
    source: &SourceState,
    project: &str,
    host: &str,
    session_ids: &HashSet<String>,
) -> Option<&'static str> {
    let conflict = source.hosts.len() > 1
        || source.projects.len() > 1
        || source.sessions.len() > 1
        || source.counters.get("invalid_metadata").copied().unwrap_or(0) > 0;
    if conflict {
        return Some("conflicting_metadata");
    }
    if host != "auto" && source.hosts.iter().any(|h| h != host) {
        return Some("host_filtered");
    }
    if source.projects.iter().any(|p| p != project) {
        return Some("project_mismatch");
    }
    if !session_ids.is_empty() && source.sessions.iter().any(|s| !session_ids.contains(s)) {
        return Some("session_filtered");
    }
    None
}

fn agy_dir_session(path: &Path) -> Option<String> {
    let comps: Vec<String> = path
        .components()
        .map(|c| c.as_os_str().to_string_lossy().into_owned())
        .collect();
    let n = comps.len();
    if n >= 4 && comps[n - 2] == "logs" && comps[n - 3] == ".system_generated" {
        Some(comps[n - 4].clone())
    } else {
        None
    }
}

fn fallback_session(path: &Path, session_ids: &HashSet<String>) -> Option<String> {
    let stem = path.file_stem().and_then(|s| s.to_str()).unwrap_or("");
    let agy_sid = agy_dir_session(path);
    let matches: Vec<String> = session_ids
        .iter()
        .filter(|id| {
            stem == id.as_str()
                || stem.ends_with(&format!("-{}", id))
                || agy_sid.as_deref() == Some(id.as_str())
        })
        .cloned()
        .collect();
    if matches.len() == 1 { matches.into_iter().next() } else { None }
}

fn stream_source_lines(
    path: &Path,
    source: &mut SourceState,
    project: &str,
    host: &str,
    session_ids: &HashSet<String>,
) {
    let Ok(file) = fs::File::open(path) else {
        source.issue("unreadable_files", None);
        return;
    };
    for line_res in BufReader::new(file).lines() {
        let Ok(line) = line_res else {
            source.issue("unreadable_files", None);
            break;
        };
        let trimmed = line.trim_start_matches('\u{feff}').trim();
        if trimmed.is_empty() {
            continue;
        }
        let Ok(val) = serde_json::from_str::<Value>(trimmed) else {
            source.issue("malformed_lines", None);
            continue;
        };
        let Some(obj) = val.as_object() else {
            source.issue("non_object_lines", None);
            continue;
        };
        if obj.get("type").and_then(|v| v.as_str()).is_none() {
            source.issue("invalid_records", None);
            continue;
        }
        read_metadata(obj, source);
        if selection_rejection(source, project, host, session_ids).is_some() {
            break;
        }
        read_claude_record(obj, source);
        read_codex_record(obj, source);
        read_agy_record(obj, source);
    }
}

fn finalize_source_selection(
    mut source: SourceState,
    path: &Path,
    project: &str,
    host: &str,
    session_ids: &HashSet<String>,
    explicit: bool,
) -> SourceState {
    source.host = source.hosts.iter().next().cloned();
    let rejection = selection_rejection(&source, project, host, session_ids).or_else(|| {
        if source.hosts.is_empty() {
            Some(if source.counters.get("unreadable_files").copied().unwrap_or(0) > 0 { "unreadable_source" } else { "unrecognized_schema" })
        } else if source.projects.is_empty() || source.sessions.is_empty() {
            source.issue("missing_metadata", None);
            if !explicit && session_ids.is_empty() { Some("missing_metadata") } else { None }
        } else {
            None
        }
    });
    if let Some(reason) = rejection {
        source.reason = reason;
        source.status = if source.hosts.is_empty() { "unavailable" } else { "rejected" };
        return source;
    }
    let identity = source.sessions.iter().next().cloned().or_else(|| fallback_session(path, session_ids));
    if !session_ids.is_empty() && identity.as_ref().map(|id| !session_ids.contains(id)).unwrap_or(true) {
        source.reason = "session_filtered";
        source.status = if source.hosts.is_empty() { "unavailable" } else { "rejected" };
        return source;
    }
    let abs_path = env::current_dir().unwrap_or_else(|_| PathBuf::from(".")).join(path);
    source.session_id = Some(identity.unwrap_or_else(|| format!("file:{}", abs_path.to_string_lossy())));
    source.status = "accepted";
    source.reason = if source.general.contains("missing_metadata") { "metadata_partial" } else { "metadata_matched" };
    source
}

fn read_source_file(
    path: &Path,
    project: &str,
    host: &str,
    session_ids: &HashSet<String>,
    explicit: bool,
    runtime_sessions: &HashSet<String>,
) -> SourceState {
    let mut source = SourceState::new(path);
    stream_source_lines(path, &mut source, project, host, session_ids);
    if source.hosts.contains("antigravity") {
        if let Some(agy_sid) = agy_dir_session(path) {
            if source.sessions.is_empty() {
                source.sessions.insert(agy_sid.clone());
            }
            if source.projects.is_empty() && runtime_sessions.contains(&agy_sid) {
                source.projects.insert(project.to_string());
            }
        }
    }
    finalize_source_selection(source, path, project, host, session_ids, explicit)
}

#[derive(Default)]
struct MarkBucket {
    starts: BTreeSet<i128>,
    ends: BTreeSet<i128>,
    progress: BTreeSet<i128>,
    sources: BTreeSet<usize>,
    conflict: bool,
}

type MarkKey = (String, String, Kind, String);
type SeenKey = (String, String, Kind, String, &'static str, Option<String>);

fn record_mark_into_bucket(
    idx: usize,
    host: &str,
    sid: &str,
    mark: &Mark,
    src: &mut SourceState,
    buckets: &mut HashMap<MarkKey, MarkBucket>,
    seen: &mut HashMap<SeenKey, (u8, i128)>,
) {
    let key = (host.to_string(), sid.to_string(), mark.kind, mark.id.clone());
    let bucket = buckets.entry(key.clone()).or_default();
    bucket.sources.insert(idx);
    let streaming = mark.kind == Kind::Api && mark.phase != MarkPhase::Start;
    let phase_lbl = match (streaming, mark.phase) {
        (true, _) => "stream",
        (false, MarkPhase::Start) => "start",
        (false, MarkPhase::End) => "end",
        (false, MarkPhase::Progress) => "progress",
    };
    let ev_id = if streaming { Some(mark.event_id.clone().unwrap_or_else(|| mark.at_us.to_string())) } else { None };
    let skey = (key.0, key.1, key.2, key.3, phase_lbl, ev_id);
    let pcode = match mark.phase { MarkPhase::Start => 0, MarkPhase::End => 1, MarkPhase::Progress => 2 };
    if let Some(&prev) = seen.get(&skey) {
        if prev == (pcode, mark.at_us) {
            *src.counters.entry("duplicates".to_string()).or_insert(0) += 1;
        } else {
            bucket.conflict = true;
        }
        return;
    }
    seen.insert(skey, (pcode, mark.at_us));
    match mark.phase {
        MarkPhase::Start => { bucket.starts.insert(mark.at_us); }
        MarkPhase::End => { bucket.ends.insert(mark.at_us); }
        MarkPhase::Progress => { bucket.progress.insert(mark.at_us); }
    }
}

fn resolve_agy_api_marks(source: &SourceState) -> Vec<Mark> {
    if !source.hosts.contains("antigravity") {
        return source.marks.clone();
    }
    let starts: HashSet<&str> = source.marks.iter()
        .filter(|m| m.kind == Kind::Api && m.phase == MarkPhase::Start && m.id.starts_with("step:"))
        .map(|m| m.id.as_str()).collect();
    let ends: HashSet<&str> = source.marks.iter()
        .filter(|m| m.kind == Kind::Api && m.phase == MarkPhase::End && m.id.starts_with("step:"))
        .map(|m| m.id.as_str()).collect();
    let same_step: HashSet<&str> = starts.intersection(&ends).copied().collect();
    let (mut out, mut turn_seq, mut active_turn, mut turn_start) = (Vec::with_capacity(source.marks.len()), 0usize, None::<String>, None::<i128>);
    for mark in &source.marks {
        let mut next = mark.clone();
        if next.kind == Kind::Api {
            if next.id.starts_with("api:") {
                if next.phase == MarkPhase::End { (active_turn, turn_start) = (None, None); }
            } else if same_step.contains(next.id.as_str()) {
                if next.phase == MarkPhase::Start { (active_turn, turn_start) = (Some(next.id.clone()), Some(next.at_us)); }
            } else if next.phase == MarkPhase::Start {
                turn_seq += 1;
                let tid = format!("turn:{}", turn_seq);
                (active_turn, turn_start) = (Some(tid.clone()), Some(next.at_us));
                next.id = tid;
            } else {
                if turn_start.is_some_and(|ts| source.user_gates.iter().any(|&(gs, ge)| ts <= gs && next.at_us >= ge)) {
                    (active_turn, turn_start) = (None, None);
                }
                if let Some(ref tid) = active_turn { next.id = tid.clone(); }
            }
        }
        out.push(next);
    }
    out
}

fn pair_spans(sources: &mut [SourceState]) -> Vec<Span> {
    let mut buckets: HashMap<MarkKey, MarkBucket> = HashMap::new();
    let mut seen: HashMap<SeenKey, (u8, i128)> = HashMap::new();
    for (idx, src) in sources.iter_mut().enumerate() {
        if src.status != "accepted" {
            continue;
        }
        let host = src.host.clone().unwrap_or_default();
        let sid = src.session_id.clone().unwrap_or_default();
        let resolved = resolve_agy_api_marks(src);
        for mark in &resolved {
            record_mark_into_bucket(idx, &host, &sid, mark, src, &mut buckets, &mut seen);
        }
    }
    let mut spans = Vec::new();
    for ((_h, _s, kind, id), bucket) in buckets {
        let err_reason = if bucket.conflict || bucket.starts.len() > 1 || (kind != Kind::Api && bucket.ends.len() > 1) {
            Some("conflicts")
        } else if bucket.starts.is_empty() || bucket.ends.is_empty() {
            Some("missing_pairs")
        } else {
            let start_us = *bucket.starts.iter().next().unwrap();
            let end_us = *bucket.ends.iter().next_back().unwrap();
            if bucket.progress.iter().next_back().map(|&p| p > end_us).unwrap_or(false) {
                Some("missing_pairs")
            } else if end_us < start_us {
                Some("invalid_spans")
            } else {
                spans.push(Span { kind, start_us, end_us, id });
                None
            }
        };
        if let Some(reason) = err_reason {
            for idx in bucket.sources {
                sources[idx].issue(reason, Some(kind));
            }
        }
    }
    spans.sort_by(|a, b| (a.start_us, a.end_us, &a.id).cmp(&(b.start_us, b.end_us, &b.id)));
    spans
}

fn quality_for(sources: &[SourceState], kind: Kind) -> (String, String) {
    let accepted: Vec<&SourceState> = sources.iter().filter(|s| s.status == "accepted").collect();
    if !accepted.iter().any(|s| s.capabilities.contains(&kind)) {
        let reason = if accepted.is_empty() {
            "no_usable_source"
        } else {
            "schema_has_no_confirmed_lifecycle"
        };
        return ("unavailable".to_string(), reason.to_string());
    }
    let mut issues = BTreeSet::new();
    for src in &accepted {
        issues.extend(src.general.iter().cloned());
        issues.extend(src.issues_for(kind).iter().cloned());
        if !src.capabilities.contains(&kind) {
            issues.insert("unsupported_source_schema".to_string());
        }
    }
    if sources
        .iter()
        .any(|s| s.status == "unavailable" || matches!(s.reason, "missing_metadata" | "conflicting_metadata"))
    {
        issues.insert("unreadable_or_uncertain_source".to_string());
    }
    if issues.is_empty() {
        ("complete".to_string(), "selected_logs_complete".to_string())
    } else {
        let joined: Vec<String> = issues.into_iter().collect();
        ("partial".to_string(), joined.join(","))
    }
}

fn merge_intervals(mut ivs: Vec<(i128, i128)>) -> Vec<(i128, i128)> {
    ivs.sort();
    let mut merged: Vec<(i128, i128)> = Vec::new();
    for (s, e) in ivs {
        if let Some(last) = merged.last_mut() {
            if s <= last.1 {
                last.1 = last.1.max(e);
                continue;
            }
        }
        merged.push((s, e));
    }
    merged
}

fn clip_intervals(ivs: &[(i128, i128)], start_us: i128, end_us: i128) -> Vec<(i128, i128)> {
    ivs.iter()
        .filter(|&&(l, r)| r > start_us && l < end_us)
        .map(|&(l, r)| (l.max(start_us), r.min(end_us)))
        .collect()
}

fn phase_intersections(ivs: &[(i128, i128)], windows: &[(String, i128, i128)]) -> Vec<Vec<(i128, i128)>> {
    let mut parts = vec![Vec::new(); windows.len()];
    let (mut i, mut j) = (0usize, 0usize);
    while i < ivs.len() && j < windows.len() {
        let (s, e) = ivs[i];
        let (_, l, r) = windows[j];
        let ol = s.max(l);
        let or = e.min(r);
        if ol < or {
            parts[j].push((ol, or));
        }
        if e <= r {
            i += 1;
        } else {
            j += 1;
        }
    }
    parts
}

fn observation_quality(qualities: &HashMap<&'static str, (String, String)>) -> (String, String) {
    let supported: Vec<&(String, String)> = qualities
        .values()
        .filter(|(q, _)| q != "unavailable")
        .collect();
    if supported.is_empty() {
        return ("unavailable".to_string(), "no_usable_observations".to_string());
    }
    let partial: BTreeSet<&str> = supported
        .iter()
        .filter(|(q, _)| q == "partial")
        .map(|(_, r)| r.as_str())
        .collect();
    if partial.is_empty() {
        ("complete".to_string(), "union_of_supported_observations".to_string())
    } else {
        let joined: Vec<&str> = partial.into_iter().collect();
        ("partial".to_string(), joined.join(";"))
    }
}

fn compute_metric(ivs: &[(i128, i128)], quality: &(String, String), diagnostics: &[String]) -> Value {
    let mut level = quality.0.clone();
    let mut reason = quality.1.clone();
    if level == "unavailable" {
        return json!({"seconds": Value::Null, "quality": level, "reason": reason});
    }
    if !diagnostics.is_empty() {
        let uniq: BTreeSet<&str> = diagnostics.iter().map(String::as_str).collect();
        let joined: Vec<&str> = uniq.into_iter().collect();
        level = "partial".to_string();
        reason = format!("{};{}", reason, joined.join(","));
    }
    let total_us: i128 = ivs.iter().map(|(s, e)| e - s).sum();
    let mut seconds = Some((total_us as f64) / 1_000_000.0);
    if level == "partial" && ivs.is_empty() {
        seconds = None;
        reason.push_str(";no_confirmed_span_in_window");
    }
    json!({"seconds": seconds, "quality": level, "reason": reason})
}

fn compute_metrics_obj(
    intervals: &HashMap<&'static str, Vec<(i128, i128)>>,
    wall: Option<f64>,
    qualities: &HashMap<&'static str, (String, String)>,
    diagnostics: &[String],
) -> Map<String, Value> {
    let mut out = Map::new();
    let Some(w) = wall else {
        for &k in METRIC_KEYS {
            out.insert(
                k.to_string(),
                json!({"seconds": Value::Null, "quality": "unavailable", "reason": "invalid_request_window"}),
            );
        }
        return out;
    };
    let obs_q = observation_quality(qualities);
    for &(kind, name) in METRIC_PAIRS {
        let q = if kind == "observed" { &obs_q } else { &qualities[kind] };
        let ivs = intervals.get(kind).map(Vec::as_slice).unwrap_or(&[]);
        out.insert(name.to_string(), compute_metric(ivs, q, diagnostics));
    }
    let obs = &out["observed_union_seconds"];
    let obs_sec = obs.get("seconds").and_then(|v| v.as_f64());
    let obs_qual = obs.get("quality").and_then(|v| v.as_str()).unwrap_or("unavailable");
    let obs_reason = obs.get("reason").and_then(|v| v.as_str()).unwrap_or("");
    let unatt_sec = obs_sec.map(|s| (w - s).max(0.0));
    out.insert(
        "unattributed_seconds".to_string(),
        json!({
            "seconds": unatt_sec,
            "quality": obs_qual,
            "reason": format!("wall_minus_observed_union;{}", obs_reason),
        }),
    );
    out
}

struct TelemetryEntry {
    task_id: String,
    attempt: i64,
    first_pass: bool,
    explicit_retries: Option<i64>,
    elapsed_s: Option<f64>,
    model: String,
}

fn parse_telemetry_entries(raw: &str, slug: Option<&str>) -> (BTreeMap<String, Vec<TelemetryEntry>>, usize) {
    let mut grouped: BTreeMap<String, Vec<TelemetryEntry>> = BTreeMap::new();
    let mut count = 0usize;
    for line in raw.lines() {
        let trimmed = line.trim();
        if trimmed.is_empty() { continue; }
        let Ok(Value::Object(rec)) = serde_json::from_str::<Value>(trimmed) else { continue };
        if let Some(s) = slug.map(str::trim).filter(|x| !x.is_empty()) {
            let matches = rec
                .get("slug")
                .and_then(|v| v.as_str())
                .map(str::trim)
                .is_some_and(|rs| rs == s);
            if !matches {
                continue;
            }
        }
        count += 1;
        let role = rec.get("agent_role").or_else(|| rec.get("role")).and_then(|v| v.as_str()).map(str::trim).filter(|s| !s.is_empty()).unwrap_or("unknown").to_string();
        let task_id = rec.get("task_id").and_then(|v| v.as_str()).map(str::trim).unwrap_or("").to_string();
        let attempt = rec.get("attempt").and_then(|v| v.as_i64()).filter(|&a| a >= 1).unwrap_or(1);
        let status = rec.get("status").or_else(|| rec.get("outcome")).and_then(|v| v.as_str()).map(|s| s.trim().to_ascii_lowercase()).unwrap_or_default();
        let first_pass = if attempt > 1 { false } else if let Some(b) = rec.get("first_pass").and_then(|v| v.as_bool()) { b } else { matches!(status.as_str(), "done" | "completed" | "pass" | "ok") };
        grouped.entry(role).or_default().push(TelemetryEntry {
            task_id,
            attempt,
            first_pass,
            explicit_retries: rec.get("retries").and_then(|v| v.as_i64()).filter(|&r| r >= 0),
            elapsed_s: rec.get("elapsed_s").and_then(|v| v.as_f64()).filter(|&x| x >= 0.0),
            model: rec.get("model").and_then(|v| v.as_str()).map(str::trim).unwrap_or("").to_string(),
        });
    }
    (grouped, count)
}

fn count_role_retries(entries: &[TelemetryEntry]) -> i64 {
    let (mut retries, mut by_task, mut untagged) = (0i64, HashMap::<String, Vec<&TelemetryEntry>>::new(), Vec::new());
    for e in entries {
        if let Some(r) = e.explicit_retries { retries += r; } else if !e.task_id.is_empty() { by_task.entry(e.task_id.clone()).or_default().push(e); } else { untagged.push(e); }
    }
    for grp in by_task.values() {
        let max_att = grp.iter().map(|e| e.attempt).max().unwrap_or(1) - 1;
        let dup_fail = if grp.iter().any(|e| !e.first_pass) { grp.len() as i64 - 1 } else { 0 };
        retries += max_att.max(dup_fail);
    }
    if untagged.len() == 1 && untagged[0].attempt > 1 { retries + untagged[0].attempt - 1 } else { retries + untagged.iter().filter(|e| e.attempt > 1).count() as i64 }
}

fn role_summary(project_dir: &Path, slug: Option<&str>) -> Vec<Value> {
    let Ok(raw) = fs::read_to_string(project_dir.join(TELEMETRY_REL)) else { return Vec::new() };
    let (grouped, count) = parse_telemetry_entries(&raw, slug);
    if count == 0 { return Vec::new(); }
    let mut rows: Vec<(usize, String, Value)> = grouped.into_iter().map(|(role, entries)| {
        let runs = entries.len();
        let fp_count = entries.iter().filter(|e| e.first_pass).count();
        let elapsed: Vec<f64> = entries.iter().filter_map(|e| e.elapsed_s).collect();
        let avg_elapsed = if elapsed.is_empty() { Value::Null } else { json!(((elapsed.iter().sum::<f64>() / elapsed.len() as f64) * 100.0).round_ties_even() / 100.0) };
        let models: BTreeSet<String> = entries.iter().filter(|e| !e.model.is_empty()).map(|e| e.model.clone()).collect();
        let rate = ((fp_count as f64 / runs as f64) * 10_000.0).round_ties_even() / 10_000.0;
        let val = json!({ "role": role, "runs": runs, "first_pass_count": fp_count, "first_pass_rate": rate, "retries": count_role_retries(&entries), "avg_elapsed_s": avg_elapsed, "models": models.into_iter().collect::<Vec<_>>() });
        (runs, role, val)
    }).collect();
    rows.sort_by(|a, b| b.0.cmp(&a.0).then_with(|| a.1.cmp(&b.1)));
    timing_log(&format!("telemetry: summarized {} record(s) across {} role(s)", count, rows.len()));
    rows.into_iter().map(|(_, _, v)| v).collect()
}

fn role_telemetry_markdown(roles: &[Value]) -> Vec<String> {
    let mut lines = vec![String::new(), "## Agent Role Telemetry".to_string(), String::new()];
    if roles.is_empty() {
        lines.push("No agent role telemetry recorded yet.".to_string());
        return lines;
    }
    lines.push("| Role | Runs | First pass | Rate | Retries | Avg elapsed | Models |".to_string());
    lines.push("|---|---|---|---|---|---|---|".to_string());
    for row in roles {
        let rate_f = row.get("first_pass_rate").and_then(|v| v.as_f64()).unwrap_or(0.0) * 100.0;
        let avg = row
            .get("avg_elapsed_s")
            .and_then(|v| v.as_f64())
            .map(|a| format!("{:.1}s", a))
            .unwrap_or_else(|| "—".to_string());
        let models: Vec<&str> = row
            .get("models")
            .and_then(|v| v.as_array())
            .map(|arr| arr.iter().filter_map(|x| x.as_str()).collect())
            .unwrap_or_default();
        let models_s = if models.is_empty() { "—".to_string() } else { models.join(", ") };
        lines.push(format!(
            "| {} | {} | {} | {:.0}% | {} | {} | {} |",
            row["role"].as_str().unwrap_or(""),
            row["runs"].as_u64().unwrap_or(0),
            row["first_pass_count"].as_u64().unwrap_or(0),
            rate_f.round_ties_even(),
            row["retries"].as_i64().unwrap_or(0),
            avg,
            models_s
        ));
    }
    lines
}

fn compact_sources_fields(raw_sources: Vec<Value>) -> (Vec<Value>, Map<String, Value>, Option<usize>) {
    let mut accepted = Vec::new();
    let mut rejected_counts: BTreeMap<String, u64> = BTreeMap::new();
    for item in raw_sources {
        let is_acc = item.get("status").and_then(|v| v.as_str()) == Some("accepted");
        if is_acc {
            accepted.push(item);
        } else {
            let reason = item
                .get("reason")
                .or_else(|| item.get("status"))
                .and_then(|v| v.as_str())
                .unwrap_or("unknown");
            *rejected_counts.entry(reason.to_string()).or_insert(0) += 1;
        }
    }
    let mut rmap = Map::new();
    for (k, v) in rejected_counts {
        rmap.insert(k, Value::from(v));
    }
    if accepted.len() > MAX_COMPACT_SOURCES {
        let total = accepted.len();
        accepted.truncate(MAX_COMPACT_SOURCES);
        (accepted, rmap, Some(total))
    } else {
        (accepted, rmap, None)
    }
}

type KindIntervals = HashMap<&'static str, Vec<(i128, i128)>>;

struct TimingSnap {
    raw_intervals: KindIntervals,
    qualities: HashMap<&'static str, (String, String)>,
    compacted_sources: Vec<Value>,
    rejected_counts: Map<String, Value>,
    accepted_total: Option<usize>,
}

fn merge_raw_intervals(spans: Vec<Span>, user_gates: Vec<(i128, i128)>) -> KindIntervals {
    let mut raw: KindIntervals = HashMap::from([("api", vec![]), ("tool", vec![]), ("job", vec![])]);
    for sp in spans {
        raw.get_mut(sp.kind.as_str()).unwrap().push((sp.start_us, sp.end_us));
    }
    let mut intervals: KindIntervals = raw.into_iter().map(|(k, v)| (k, merge_intervals(v))).collect();
    let all_ivs: Vec<(i128, i128)> = intervals.values().flat_map(|v| v.iter().copied()).collect();
    intervals.insert("observed", merge_intervals(all_ivs));
    intervals.insert("user_gate", merge_intervals(user_gates));
    intervals
}

fn clip_kind_intervals(mut intervals: KindIntervals, start_us: Option<i128>, ket_thuc_us: i128) -> KindIntervals {
    if let Some(s) = start_us.filter(|&s| ket_thuc_us >= s) {
        for v in intervals.values_mut() {
            *v = clip_intervals(v, s, ket_thuc_us);
        }
    }
    intervals
}

fn agy_header_project(path: &Path) -> Option<String> {
    let file = fs::File::open(path).ok()?;
    let mut reader = BufReader::new(file.take(262_144));
    for _ in 0..8 {
        let mut line = String::new();
        if reader.read_line(&mut line).ok()? == 0 {
            break;
        }
        let trimmed = line.trim_start_matches('\u{feff}').trim();
        if trimmed.is_empty() {
            continue;
        }
        let Ok(Value::Object(obj)) = serde_json::from_str::<Value>(trimmed) else { continue };
        let proj_val = obj
            .get("workspace_root")
            .or_else(|| obj.get("workspace"))
            .or_else(|| obj.get("cwd"))
            .or_else(|| obj.get("project"));
        if let Some(raw) = proj_val.and_then(|v| v.as_str()).filter(|s| !s.is_empty()) {
            let norm = normalize_project_uri(raw);
            if is_windows_abs(&norm) || norm.starts_with('/') {
                return Some(normalize_project(&norm));
            }
        }
    }
    None
}

fn is_unrelated_agy_brain(
    path: &Path,
    proj_norm: &str,
    rt_sids: &HashSet<String>,
    selected: &HashSet<String>,
) -> bool {
    let Some(agy_sid) = agy_dir_session(path) else {
        return false;
    };
    if let Some(header_proj) = agy_header_project(path) {
        return header_proj != proj_norm;
    }
    !rt_sids.contains(&agy_sid) && !selected.contains(&agy_sid)
}

fn timing_snap_context(
    proj_norm: &str,
    norm_host: &str,
    selected: &HashSet<String>,
    parsed: &TimingArgs,
    state: &Value,
    rt_sids: &HashSet<String>,
    paths: &[PathBuf],
) -> Option<(Value, PathBuf)> {
    if !matches!(parsed.transcript_cache.as_str(), "auto" | "incremental") || paths.is_empty() {
        return None;
    }
    let mut sids: Vec<&str> = selected.iter().map(String::as_str).collect();
    sids.sort_unstable();
    let mut rt: Vec<&str> = rt_sids.iter().map(String::as_str).collect();
    rt.sort_unstable();
    let check_agy = parsed.transcript_dir.is_none();
    let mut files = Vec::new();
    for p in paths {
        if check_agy && is_unrelated_agy_brain(p, proj_norm, rt_sids, selected) {
            continue;
        }
        let meta = fs::metadata(p).ok()?;
        let mt = meta.modified().ok()?.duration_since(UNIX_EPOCH).unwrap_or_default().as_nanos();
        files.push(json!([p.to_string_lossy(), meta.len(), mt.to_string()]));
    }
    let key = json!({
        "project": proj_norm, "host": norm_host, "sessions": sids,
        "transcript_dir": parsed.transcript_dir, "started_at": state.get("started_at"),
        "runtime_sessions": rt, "files": files, "schema": 3,
    });
    let digest = format!("{:x}", Sha256::digest(serde_json::to_string(&key).unwrap_or_default().as_bytes()));
    let path = env::temp_dir().join("tdq-rust-cache").join(format!("timing-{}.json", &digest[..24]));
    Some((key, path))
}

fn parse_cached_intervals(raw_ivs: &Value) -> Option<KindIntervals> {
    let mut out = HashMap::new();
    for kind in ["api", "tool", "job", "user_gate", "observed"] {
        let arr = raw_ivs.get(kind)?.as_array()?;
        let mut pairs = Vec::with_capacity(arr.len());
        for item in arr {
            let pair = item.as_array()?;
            if pair.len() != 2 { return None; }
            pairs.push((i128::from(pair[0].as_i64()?), i128::from(pair[1].as_i64()?)));
        }
        out.insert(kind, pairs);
    }
    Some(out)
}

fn try_load_timing_snap(path: &Path, key: &Value) -> Option<TimingSnap> {
    let meta = fs::metadata(path).ok()?;
    let age = SystemTime::now().duration_since(meta.modified().ok()?).unwrap_or_default();
    if age > Duration::from_secs(7 * 86_400) || meta.len() > 64 * 1024 * 1024 {
        return None;
    }
    let doc: Value = serde_json::from_str(&fs::read_to_string(path).ok()?).ok()?;
    if doc.get("key") != Some(key) {
        return None;
    }
    let raw_intervals = parse_cached_intervals(doc.get("intervals")?)?;
    let mut qualities = HashMap::new();
    for kind in ["api", "tool", "job"] {
        let q = doc.get("qualities")?.get(kind)?.as_array()?;
        if q.len() != 2 { return None; }
        qualities.insert(kind, (q[0].as_str()?.to_string(), q[1].as_str()?.to_string()));
    }
    Some(TimingSnap {
        raw_intervals,
        qualities,
        compacted_sources: doc.get("compacted_sources")?.as_array()?.clone(),
        rejected_counts: doc.get("rejected_counts")?.as_object()?.clone(),
        accepted_total: doc.get("accepted_total").and_then(|v| v.as_u64()).map(|n| n as usize),
    })
}

fn try_write_timing_snap(path: &Path, key: &Value, snap: &TimingSnap, start_us: Option<i128>) {
    let Some(parent) = path.parent() else { return };
    if fs::create_dir_all(parent).is_err() {
        return;
    }
    let mut iv_map = Map::new();
    for (&k, vec) in &snap.raw_intervals {
        let pairs: Vec<Value> = vec
            .iter()
            .filter(|&&(_, b)| start_us.is_none_or(|s| b >= s))
            .map(|&(a, b)| json!([a as i64, b as i64]))
            .collect();
        iv_map.insert(k.to_string(), Value::Array(pairs));
    }
    let mut q_map = Map::new();
    for (&k, (a, b)) in &snap.qualities {
        q_map.insert(k.to_string(), json!([a, b]));
    }
    let doc = json!({
        "key": key,
        "intervals": iv_map,
        "qualities": q_map,
        "compacted_sources": snap.compacted_sources,
        "rejected_counts": snap.rejected_counts,
        "accepted_total": snap.accepted_total,
    });
    if let Ok(raw) = serde_json::to_string(&doc) {
        let _ = atomic_write_file(path, raw.as_bytes());
    }
}

fn public_sources_json(sources: &[SourceState]) -> Vec<Value> {
    sources
        .iter()
        .map(|s| {
            timing_log(&format!("{} {}: {}; counters={:?}", s.host.as_deref().unwrap_or("unknown"), s.status, s.reason, s.counters));
            json!({ "path": s.path, "host": s.host, "session_id": s.session_id, "status": s.status, "reason": s.reason, "counters": s.counters })
        })
        .collect()
}

fn build_timing_snap(
    paths: &[PathBuf],
    proj_norm: &str,
    norm_host: &str,
    selected: &HashSet<String>,
    explicit: bool,
    rt_sids: &HashSet<String>,
) -> TimingSnap {
    let mut sources: Vec<SourceState> = paths
        .iter()
        .map(|p| read_source_file(p, proj_norm, norm_host, selected, explicit, rt_sids))
        .collect();
    let spans = pair_spans(&mut sources);
    let gates: Vec<(i128, i128)> = sources
        .iter()
        .filter(|s| s.status == "accepted")
        .flat_map(|s| s.user_gates.iter().copied())
        .collect();
    let qualities: HashMap<&'static str, (String, String)> = [Kind::Api, Kind::Tool, Kind::Job]
        .into_iter()
        .map(|k| (k.as_str(), quality_for(&sources, k)))
        .collect();
    let (compacted_sources, rejected_counts, accepted_total) = compact_sources_fields(public_sources_json(&sources));
    TimingSnap { raw_intervals: merge_raw_intervals(spans, gates), qualities, compacted_sources, rejected_counts, accepted_total }
}

fn load_or_build_timing_snap(
    parsed: &TimingArgs,
    state: &Value,
    project_dir: &Path,
    start_us: Option<i128>,
) -> (TimingSnap, HashSet<String>) {
    let norm_host = if parsed.host == "agy" { "antigravity" } else { parsed.host.as_str() };
    let min_mtime = start_us.map(|us| (us as f64) / 1_000_000.0 - 60.0);
    let paths = candidate_paths(project_dir, parsed.transcript_dir.as_deref(), norm_host, min_mtime);
    let rt_sids = if matches!(norm_host, "auto" | "antigravity") { runtime_agy_sessions(project_dir) } else { HashSet::new() };
    let selected: HashSet<String> = parsed.session_ids.iter().cloned().collect();
    let proj_norm = normalize_project(&project_dir.to_string_lossy());
    let snap = if let Some((ref key, ref spath)) = timing_snap_context(&proj_norm, norm_host, &selected, parsed, state, &rt_sids, &paths) {
        if let Some(hit) = try_load_timing_snap(spath, key) {
            timing_log("snapshot cache hit");
            hit
        } else {
            let built = build_timing_snap(&paths, &proj_norm, norm_host, &selected, parsed.transcript_dir.is_some(), &rt_sids);
            try_write_timing_snap(spath, key, &built, start_us);
            built
        }
    } else {
        if paths.is_empty() { timing_log("no transcript source found; timing unavailable"); }
        build_timing_snap(&paths, &proj_norm, norm_host, &selected, parsed.transcript_dir.is_some(), &rt_sids)
    };
    (snap, selected)
}

fn tong_hop(
    state: &Value,
    ket_thuc_iso: &str,
    ket_thuc_us: i128,
    parsed: &TimingArgs,
    project_dir: &Path,
) -> Value {
    let slug = state["active_request"].as_str().unwrap_or("");
    let start_us = state.get("started_at").and_then(|v| v.as_str()).and_then(parse_iso_timestamp_us);
    let mut diagnostics = Vec::new();
    let windows = cua_so_phase(state, ket_thuc_us, &mut diagnostics);
    let (snap, selected) = load_or_build_timing_snap(parsed, state, project_dir, start_us);
    let intervals = clip_kind_intervals(snap.raw_intervals, start_us, ket_thuc_us);
    let wall = start_us.and_then(|s| if ket_thuc_us >= s { Some(((ket_thuc_us - s) as f64) / 1_000_000.0) } else { None });
    let user_gate_sec = wall.map(|_| {
        let us: i128 = intervals.get("user_gate").map(|v| v.iter().map(|(s, e)| e - s).sum()).unwrap_or(0);
        (us as f64) / 1_000_000.0
    });
    let phases = build_phase_totals(&windows, &intervals, &snap.qualities, &diagnostics);
    let top_metrics = compute_metrics_obj(&intervals, wall, &snap.qualities, &[]);
    let diag_list: Vec<String> = diagnostics.into_iter().collect::<BTreeSet<_>>().into_iter().collect();
    for d in &diag_list { timing_log(&format!("timing diagnostics: {}", d)); }
    let (chat_turns, chat_wait_sec) = crate::storage::sum_analyze_chat_stats(project_dir, slug);
    let md_to_code = collect_md_to_code(project_dir, state);
    let mut payload = json!({
        "schema_version": 2, "slug": slug, "lane": state.get("lane").cloned().unwrap_or(Value::Null),
        "started_at": state.get("started_at").cloned().unwrap_or(Value::Null), "closed_at": ket_thuc_iso,
        "treo_tuong_giay": wall, "model_giay": Value::Null, "user_gate_seconds": user_gate_sec,
        "analyze_chat_turns": chat_turns, "analyze_chat_wait_sec": chat_wait_sec,
        "phases": phases, "metrics": top_metrics,
        "sources": snap.compacted_sources, "rejected_counts": snap.rejected_counts,
        "attribution": if selected.is_empty() { "project_window" } else { "session" },
        "current_phase": windows.last().map(|w| Value::String(w.0.clone())).unwrap_or(Value::Null),
        "diagnostics": diag_list, "role_telemetry": role_summary(project_dir, Some(slug)),
        "md_to_code": md_to_code,
    });
    if let Some(tot) = snap.accepted_total { payload["accepted_total"] = json!(tot); }
    payload
}

pub(crate) fn compute_md_ratio(spec_lines: usize, plan_lines: usize, changed_code_lines: usize) -> Option<f64> {
    if changed_code_lines == 0 {
        return None;
    }
    let total_md = (spec_lines + plan_lines) as f64;
    Some(((total_md / (changed_code_lines as f64)) * 100.0).round_ties_even() / 100.0)
}

fn build_md_to_code_telemetry(spec_lines: usize, plan_lines: usize, changed_code_lines: usize) -> Value {
    let ratio = compute_md_ratio(spec_lines, plan_lines, changed_code_lines);
    let bloat = ratio.is_some_and(|r| r > MD_BLOAT_THRESHOLD);
    json!({
        "spec_lines": spec_lines,
        "plan_lines": plan_lines,
        "changed_code_lines": changed_code_lines,
        "ratio": ratio,
        "bloat_warning": bloat,
    })
}

fn is_code_rel_path(raw: &str) -> bool {
    let mut norm = raw.replace('\\', "/").trim().to_string();
    while let Some(rest) = norm.strip_prefix("./") {
        norm = rest.to_string();
    }
    if norm.is_empty() || MD_SKIP_PREFIXES.iter().any(|pfx| norm.starts_with(pfx)) {
        return false;
    }
    let ext = Path::new(&norm)
        .extension()
        .and_then(|s| s.to_str())
        .map(|s| format!(".{}", s.to_ascii_lowercase()))
        .unwrap_or_default();
    MD_CODE_EXTS.contains(&ext.as_str())
}

fn normalize_numstat_path(raw: &str) -> String {
    let cleaned = raw.trim();
    if !cleaned.contains(" => ") {
        return cleaned.to_string();
    }
    if let (Some(lbrace), Some(rbrace)) = (cleaned.find('{'), cleaned.find('}')) {
        if lbrace < rbrace {
            let inner = &cleaned[lbrace + 1..rbrace];
            if let Some((_, rhs)) = inner.split_once(" => ") {
                return format!("{}{}{}", &cleaned[..lbrace], rhs, &cleaned[rbrace + 1..]);
            }
        }
    }
    cleaned.split_once(" => ").map_or_else(|| cleaned.to_string(), |(_, rhs)| rhs.trim().to_string())
}

fn count_doc_lines(project_dir: &Path, raw_opt: Option<&str>, fallback_rel: Option<&str>) -> usize {
    let pick = raw_opt.map(str::trim).filter(|s| !s.is_empty()).or(fallback_rel);
    let Some(rel_or_abs) = pick else { return 0; };
    let Ok(root_res) = project_dir.canonicalize() else { return 0; };
    let cand = Path::new(rel_or_abs);
    let target = if cand.is_absolute() { cand.to_path_buf() } else { root_res.join(cand) };
    let Ok(resolved) = target.canonicalize() else { return 0; };
    if !resolved.starts_with(&root_res) || !resolved.is_file() {
        return 0;
    }
    fs::read(&resolved)
        .map(|bytes| String::from_utf8_lossy(&bytes).lines().count())
        .unwrap_or(0)
}

fn run_git_stdout(project_dir: &Path, args: &[&str]) -> Option<String> {
    let mut cmd = Command::new("git");
    cmd.args(args).current_dir(project_dir);
    #[cfg(windows)]
    cmd.creation_flags(CREATE_NO_WINDOW);
    let out = cmd.output().ok()?;
    if out.status.success() {
        Some(String::from_utf8_lossy(&out.stdout).into_owned())
    } else {
        None
    }
}

fn resolve_git_diff_base(project_dir: &Path, state: &Value) -> Option<String> {
    let head = run_git_stdout(project_dir, &["rev-parse", "--verify", "HEAD"])?.trim().to_string();
    let base_branch = state.get("nhanh_goc").and_then(|v| v.as_str()).map(str::trim).unwrap_or("");
    if !base_branch.is_empty() && !base_branch.starts_with('-') {
        if let Some(mb) = run_git_stdout(project_dir, &["merge-base", base_branch, "HEAD"]) {
            let mb_t = mb.trim();
            if !mb_t.is_empty() && mb_t != head {
                return Some(mb_t.to_string());
            }
        }
    }
    Some("HEAD".to_string())
}

fn parse_numstat_code_lines(raw: &str) -> (usize, HashSet<String>) {
    let (mut total, mut seen) = (0usize, HashSet::new());
    for line in raw.lines() {
        let mut parts = line.splitn(3, '\t');
        let (Some(a), Some(d), Some(p)) = (parts.next(), parts.next(), parts.next()) else { continue; };
        if a == "-" || d == "-" { continue; }
        let path = normalize_numstat_path(p);
        if !is_code_rel_path(&path) { continue; }
        if let (Ok(an), Ok(dn)) = (a.parse::<usize>(), d.parse::<usize>()) {
            total += an + dn;
            seen.insert(path.replace('\\', "/"));
        }
    }
    (total, seen)
}

fn changed_code_lines_git(project_dir: &Path, state: &Value) -> usize {
    if !project_dir.join(".git").exists() {
        return 0;
    }
    let diff_out = match resolve_git_diff_base(project_dir, state) {
        Some(base) => run_git_stdout(project_dir, &["-c", "core.quotePath=false", "diff", "--numstat", &base]),
        None => run_git_stdout(project_dir, &["-c", "core.quotePath=false", "diff", "--cached", "--numstat"]),
    };
    let (mut total, seen) = parse_numstat_code_lines(diff_out.as_deref().unwrap_or(""));
    let untracked = run_git_stdout(project_dir, &["-c", "core.quotePath=false", "ls-files", "--others", "--exclude-standard"]);
    let Ok(root_res) = project_dir.canonicalize() else { return total; };
    for raw in untracked.as_deref().unwrap_or("").lines() {
        let norm_rel = raw.trim().replace('\\', "/");
        if !is_code_rel_path(&norm_rel) || seen.contains(&norm_rel) { continue; }
        if let Ok(resolved) = root_res.join(&norm_rel).canonicalize() {
            if resolved.starts_with(&root_res) && resolved.is_file()
                && fs::metadata(&resolved).is_ok_and(|m| m.len() <= 2_000_000)
            {
                total += fs::read(&resolved).map(|b| String::from_utf8_lossy(&b).lines().count()).unwrap_or(0);
            }
        }
    }
    total
}

fn collect_md_to_code(project_dir: &Path, state: &Value) -> Value {
    let slug = state.get("active_request").and_then(|v| v.as_str()).unwrap_or("");
    let spec_fb = (!slug.is_empty()).then(|| format!("docs/tdq/spec/{}.md", slug));
    let plan_fb = (!slug.is_empty()).then(|| format!("docs/tdq/plan/{}.md", slug));
    let spec_lines = count_doc_lines(project_dir, state.get("spec_file").and_then(|v| v.as_str()), spec_fb.as_deref());
    let plan_lines = count_doc_lines(project_dir, state.get("plan_file").and_then(|v| v.as_str()), plan_fb.as_deref());
    let changed_code = changed_code_lines_git(project_dir, state);
    build_md_to_code_telemetry(spec_lines, plan_lines, changed_code)
}

fn build_phase_totals(
    windows: &[(String, i128, i128)],
    intervals: &KindIntervals,
    qualities: &HashMap<&'static str, (String, String)>,
    diagnostics: &[String],
) -> Vec<Value> {
    let mut inter_map: HashMap<&'static str, Vec<Vec<(i128, i128)>>> = HashMap::new();
    for &k in ["api", "tool", "job", "observed"].iter() {
        if let Some(v) = intervals.get(k) {
            inter_map.insert(k, phase_intersections(v, windows));
        }
    }
    let mut order: Vec<String> = Vec::new();
    let mut wall_map: HashMap<String, i128> = HashMap::new();
    let mut count_map: HashMap<String, usize> = HashMap::new();
    let mut iv_map: HashMap<String, KindIntervals> = HashMap::new();
    for (idx, (phase, s, e)) in windows.iter().enumerate() {
        if !wall_map.contains_key(phase) {
            order.push(phase.clone());
            iv_map.insert(
                phase.clone(),
                HashMap::from([("api", vec![]), ("tool", vec![]), ("job", vec![]), ("observed", vec![])]),
            );
        }
        *wall_map.entry(phase.clone()).or_insert(0) += e - s;
        *count_map.entry(phase.clone()).or_insert(0) += 1;
        let phase_ivs = iv_map.get_mut(phase).unwrap();
        for (&k, parts) in &inter_map {
            phase_ivs.get_mut(k).unwrap().extend_from_slice(&parts[idx]);
        }
    }
    order
        .into_iter()
        .map(|phase| {
            let wall_s = (wall_map[&phase] as f64) / 1_000_000.0;
            let metrics = compute_metrics_obj(&iv_map[&phase], Some(wall_s), qualities, diagnostics);
            json!({
                "phase": phase,
                "treo_tuong_giay": wall_s,
                "model_giay": Value::Null,
                "so_lan": count_map[&phase],
                "metrics": metrics,
            })
        })
        .collect()
}

fn metric_text(metric: &Value) -> String {
    let sec = metric.get("seconds").and_then(|v| v.as_f64());
    let qual = metric.get("quality").and_then(|v| v.as_str()).unwrap_or("unavailable");
    format!("{} [{}]", dinh_dang(sec), qual)
}

fn all_metrics_unavailable(rows: &[Value]) -> bool {
    rows.iter().all(|row| {
        METRIC_KEYS.iter().all(|&key| {
            row.get("metrics")
                .and_then(|m| m.get(key))
                .and_then(|k| k.get("quality"))
                .and_then(|q| q.as_str())
                == Some("unavailable")
        })
    })
}

fn metric_reason_lines(so_lieu: &Value, all_unavail: bool) -> Vec<String> {
    if !all_unavail {
        return METRIC_KEYS
            .iter()
            .map(|&k| format!("- {}: {}", k, so_lieu["metrics"][k]["reason"].as_str().unwrap_or("")))
            .collect();
    }
    let mut reasons: Vec<&str> = Vec::new();
    for &key in METRIC_KEYS {
        let r = so_lieu["metrics"][key]["reason"].as_str().unwrap_or("");
        if !r.is_empty() && !reasons.contains(&r) {
            reasons.push(r);
        }
    }
    let summary = if reasons.is_empty() { "unavailable".to_string() } else { reasons.join(", ") };
    vec![format!("Host metrics unavailable ({} hidden: {}): {}", METRIC_KEYS.len(), METRIC_KEYS.join(", "), summary)]
}

fn v2_table_lines(rows: &[Value], all_unavail: bool) -> Vec<String> {
    let mut cols = vec!["Phase", "Wall clock"];
    if !all_unavail {
        cols.extend_from_slice(METRIC_LABELS);
    }
    cols.push("Times entered");
    let mut lines = vec![format!("| {} |", cols.join(" | ")), format!("|{}", "---|".repeat(cols.len()))];
    for row in rows {
        let mut cells = vec![row["phase"].as_str().unwrap_or("").to_string(), dinh_dang(row["treo_tuong_giay"].as_f64())];
        if !all_unavail {
            for &key in METRIC_KEYS {
                cells.push(metric_text(&row["metrics"][key]));
            }
        }
        let entries = match &row["so_lan"] {
            Value::Number(n) => n.to_string(),
            Value::String(s) => s.clone(),
            _ => String::new(),
        };
        cells.push(entries);
        lines.push(format!("| {} |", cells.join(" | ")));
    }
    lines
}

fn bang_markdown(so_lieu: &Value) -> String {
    let slug = so_lieu["slug"].as_str().unwrap_or("");
    let lane = so_lieu["lane"].as_str().unwrap_or("—");
    let started = so_lieu["started_at"].as_str().unwrap_or("—");
    let mut lines = vec![format!("Request `{}` · lane {} · opened at {}", slug, lane, started), String::new()];
    let mut rows = so_lieu["phases"].as_array().cloned().unwrap_or_default();
    let mut total_row = so_lieu.clone();
    total_row["phase"] = json!("Total");
    total_row["so_lan"] = json!("");
    rows.push(total_row);
    let all_unavail = all_metrics_unavailable(&rows);
    if all_unavail {
        timing_log(&format!("timing: hid {} unavailable host metric columns for {}", METRIC_KEYS.len(), slug));
    }
    lines.extend(v2_table_lines(&rows, all_unavail));
    lines.push(String::new());
    lines.push("Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.".to_string());
    lines.push(format!("Transcript attribution: {}. Complete covers selected supported observations only.", so_lieu["attribution"].as_str().unwrap_or("project_window")));
    lines.extend(metric_reason_lines(so_lieu, all_unavail));
    if let Some(ug) = so_lieu.get("user_gate_seconds").and_then(|v| v.as_f64()).filter(|&g| g > 0.0) {
        lines.push(format!("User gate wait (`ask_question`): {}", dinh_dang(Some(ug))));
    }
    let ct = so_lieu.get("analyze_chat_turns").and_then(|v| v.as_u64()).unwrap_or(0);
    let cw = so_lieu.get("analyze_chat_wait_sec").and_then(|v| v.as_f64()).unwrap_or(0.0);
    if ct > 0 || cw > 0.0 {
        lines.push(format!("Chat interview wait: {} ({} turn(s))", dinh_dang(Some(cw)), ct));
    }
    if let Some(diags) = so_lieu["diagnostics"].as_array() {
        let strs: Vec<&str> = diags.iter().filter_map(|v| v.as_str()).collect();
        if !strs.is_empty() {
            lines.push(format!("Phase diagnostics: {}", strs.join(", ")));
        }
    }
    if let Some(md) = so_lieu.get("md_to_code").and_then(|v| v.as_object()) {
        if let Some(ratio) = md.get("ratio").and_then(|v| v.as_f64()) {
            let warn = if md.get("bloat_warning").and_then(|v| v.as_bool()).unwrap_or(false) || ratio > MD_BLOAT_THRESHOLD {
                " [BLOAT > 2.5x]"
            } else {
                ""
            };
            let sl = md.get("spec_lines").and_then(|v| v.as_u64()).unwrap_or(0);
            let pl = md.get("plan_lines").and_then(|v| v.as_u64()).unwrap_or(0);
            let cl = md.get("changed_code_lines").and_then(|v| v.as_u64()).unwrap_or(0);
            lines.push(format!("MD/Code ratio: {:.2}x (spec {}L + plan {}L / code {}L){}", ratio, sl, pl, cl, warn));
        }
    }
    lines.extend(role_telemetry_markdown(so_lieu["role_telemetry"].as_array().map(Vec::as_slice).unwrap_or(&[])));
    lines.join("\n")
}

fn dong_ho_ngan(so_lieu: &Value) -> String {
    let wall = dinh_dang(so_lieu["treo_tuong_giay"].as_f64());
    let current_name = so_lieu["current_phase"].as_str();
    let current_row = current_name.and_then(|c| {
        so_lieu["phases"]
            .as_array()
            .and_then(|arr| arr.iter().find(|r| r["phase"].as_str() == Some(c)))
    });
    let current = match (current_name, current_row) {
        (Some(c), Some(row)) => format!(
            "{} (all entries) wall {} · phase observed {}",
            c,
            dinh_dang(row["treo_tuong_giay"].as_f64()),
            metric_text(&row["metrics"]["observed_union_seconds"])
        ),
        _ => so_lieu["slug"].as_str().unwrap_or("").to_string(),
    };
    let metric_parts: Vec<String> = METRIC_LABELS
        .iter()
        .zip(METRIC_KEYS.iter())
        .map(|(&lbl, &key)| format!("{} {}", lbl, metric_text(&so_lieu["metrics"][key])))
        .collect();
    let diag_str = so_lieu["diagnostics"]
        .as_array()
        .map(|arr| arr.iter().filter_map(|v| v.as_str()).collect::<Vec<_>>())
        .filter(|v| !v.is_empty())
        .map(|v| format!(" · phase diagnostics: {}", v.join(",")))
        .unwrap_or_default();
    format!("⏱ {} · whole request {} · {}{}", current, wall, metric_parts.join(" · "), diag_str)
}

fn da_dong_so(path: &Path, slug: &str, started_at: &Value) -> bool {
    let Ok(raw) = fs::read_to_string(path) else {
        return false;
    };
    for line in raw.lines() {
        let trimmed = line.trim();
        if trimmed.is_empty() {
            continue;
        }
        if let Ok(Value::Object(map)) = serde_json::from_str::<Value>(trimmed) {
            if map.get("slug").and_then(|v| v.as_str()) == Some(slug) && map.get("started_at") == Some(started_at) {
                return true;
            }
        }
    }
    false
}

fn dong_so_checked(project_dir: &Path, so_lieu: &Value) -> Result<bool, String> {
    let path = project_dir.join(TIMING_REL);
    if let Some(parent) = path.parent() {
        let _ = fs::create_dir_all(parent);
    }
    let _guard = acquire_sidecar_lock(&path, Duration::from_secs(5))?;
    let slug = so_lieu["slug"].as_str().unwrap_or("");
    if da_dong_so(&path, slug, &so_lieu["started_at"]) {
        timing_log(&format!("request {} already in {} — not written again", slug, TIMING_REL));
        return Ok(false);
    }
    let mut line = serde_json::to_string(so_lieu).map_err(|e| e.to_string())?;
    line.push('\n');
    let mut file = OpenOptions::new().create(true).append(true).open(&path).map_err(|e| e.to_string())?;
    file.write_all(line.as_bytes()).map_err(|e| e.to_string())?;
    file.flush().map_err(|e| e.to_string())?;
    timing_log(&format!("closed the books on {} into {}", slug, TIMING_REL));
    Ok(true)
}

fn dong_so(project_dir: &Path, so_lieu: &Value) -> bool {
    match dong_so_checked(project_dir, so_lieu) {
        Ok(written) => written,
        Err(err) => {
            timing_log(&format!("failed closing timing books: {}", err));
            false
        }
    }
}

fn load_state_raw(project_dir: &Path) -> Option<Value> {
    let path = project_dir.join("docs").join("tdq").join("state.json");
    let raw = fs::read_to_string(&path).ok()?;
    let mut val: Value = serde_json::from_str(&raw).ok()?;
    if !val.is_object() {
        return None;
    }
    if val.get("phase").and_then(|v| v.as_str()) == Some("diagram") {
        val["phase"] = json!("spec");
    }
    Some(val)
}

/// Quietly close and record the active request's timing entry into `docs/tdq/timing.jsonl`.
pub fn close_request_quiet(cwd: &Path) {
    struct ResetQuiet(bool);
    impl Drop for ResetQuiet {
        fn drop(&mut self) {
            QUIET_TIMING.store(self.0, std::sync::atomic::Ordering::Relaxed);
        }
    }
    let prev = QUIET_TIMING.swap(true, std::sync::atomic::Ordering::Relaxed);
    let _guard = ResetQuiet(prev);
    let Some(state_val) = load_state_raw(cwd) else { return; };
    let active = state_val
        .get("active_request")
        .and_then(|v| v.as_str())
        .filter(|s| !s.is_empty());
    if active.is_none() {
        return;
    }
    let Some(parsed) = parse_timing_args(&["close".to_string()]) else { return; };
    let (ket_thuc_iso, ket_thuc_us) = now_utc_iso_and_us();
    let so_lieu = tong_hop(&state_val, &ket_thuc_iso, ket_thuc_us, &parsed, cwd);
    let res = dong_so_checked(cwd, &so_lieu);
    drop(_guard);
    if let Err(err) = res {
        if std::env::var("TDQ_LOG").as_deref() != Ok("0") {
            eprintln!("[{}] ⚠️ could not close the timing books of the old request: {}", ket_thuc_iso, err);
        }
    }
}

/// Execute `tdq timing ...`, mirroring `tdq_timing.py` natively.
pub fn run_timing_cmd(args: &[String], default_root: &Path) -> i32 {
    let Some(parsed) = parse_timing_args(args) else {
        return DELEGATE_EXIT;
    };
    let cwd = resolve_project_dir(parsed.project.as_deref(), default_root);
    let (ket_thuc_iso, ket_thuc_us) = match parsed.now.as_deref() {
        Some(raw) => match parse_iso_timestamp_us(raw) {
            Some(us) => (normalize_iso_display(raw), us),
            None => {
                eprintln!("--now must be an ISO timestamp with an explicit timezone");
                return EXIT_SYNTAX;
            }
        },
        None => now_utc_iso_and_us(),
    };
    if parsed.cmd == "roles" {
        let roles = role_summary(&cwd, parsed.slug.as_deref());
        if parsed.want_json {
            println!("{}", json!({"role_telemetry": roles}));
        } else {
            let md = role_telemetry_markdown(&roles).join("\n");
            println!("{}", md.trim_start());
        }
        return 0;
    }
    let state = load_state_raw(&cwd);
    let active = state
        .as_ref()
        .and_then(|s| s.get("active_request"))
        .and_then(|v| v.as_str())
        .filter(|s| !s.is_empty());
    if active.is_none() {
        println!("{}", if parsed.want_json { "null" } else { "No open request yet — nothing to time." });
        return 0;
    }
    let state_val = state.unwrap();
    let so_lieu = tong_hop(&state_val, &ket_thuc_iso, ket_thuc_us, &parsed, &cwd);
    if parsed.cmd == "close" {
        dong_so(&cwd, &so_lieu);
    }
    if parsed.want_json {
        println!("{}", so_lieu);
    } else if parsed.cmd == "status" {
        println!("{}", dong_ho_ngan(&so_lieu));
    } else {
        println!("{}", bang_markdown(&so_lieu));
    }
    0
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_dinh_dang_and_iso_parse() {
        assert_eq!(dinh_dang(None), "—");
        assert_eq!(dinh_dang(Some(42.0)), "42s");
        assert_eq!(dinh_dang(Some(1800.0)), "30 min");
        assert_eq!(dinh_dang(Some(3600.0)), "1h");
        assert_eq!(dinh_dang(Some(3720.0)), "1h 02min");
        assert!(parse_iso_timestamp_us("2026-10-27T00:00:00").is_none());
        let a = parse_iso_timestamp_us("2026-10-27T00:00:00.100000Z").unwrap();
        let b = parse_iso_timestamp_us("2026-10-27T00:00:00.800000+00:00").unwrap();
        assert_eq!((b - a) as f64 / 1_000_000.0, 0.7);
    }

    #[test]
    fn test_no_open_request_and_close_idempotent() {
        let tmp = env::temp_dir().join(format!("tdq_timing_rust_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs").join("tdq")).unwrap();
        assert_eq!(run_timing_cmd(&["show".into(), "--project".into(), tmp.to_string_lossy().into()], &tmp), 0);
        let st = json!({
            "active_request": "2026-11-30-1000-demo",
            "lane": "full",
            "started_at": "2026-11-30T10:00:00+00:00",
            "phase_history": [{"phase": "spec", "at": "2026-11-30T10:00:00+00:00"}],
        });
        fs::write(tmp.join("docs").join("tdq").join("state.json"), st.to_string()).unwrap();
        let rc = run_timing_cmd(
            &["close".into(), "--now".into(), "2026-11-30T10:10:00+00:00".into(), "--project".into(), tmp.to_string_lossy().into()],
            &tmp,
        );
        assert_eq!(rc, 0);
        assert_eq!(run_timing_cmd(&["close".into(), "--now".into(), "2026-11-30T10:15:00+00:00".into(), "--project".into(), tmp.to_string_lossy().into()], &tmp), 0);
        let lines: Vec<String> = fs::read_to_string(tmp.join("docs").join("tdq").join("timing.jsonl"))
            .unwrap()
            .lines()
            .map(String::from)
            .collect();
        assert_eq!(lines.len(), 1);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_timing_snapshot_cache_hit_and_invalidation() {
        let tmp = env::temp_dir().join(format!("tdq_timing_snap_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        let tdir = tmp.join("transcripts");
        fs::create_dir_all(&tdir).unwrap();
        let tr = tdir.join("s1.jsonl");
        let line1 = format!(
            "{{\"type\":\"assistant\",\"timestamp\":\"2026-11-30T10:01:00Z\",\"cwd\":\"{}\",\"sessionId\":\"s1\",\"message\":{{\"content\":[{{\"type\":\"tool_use\",\"id\":\"t1\",\"name\":\"Read\"}}]}}}}\n\
             {{\"type\":\"user\",\"timestamp\":\"2026-11-30T10:01:05Z\",\"cwd\":\"{}\",\"sessionId\":\"s1\",\"message\":{{\"content\":[{{\"type\":\"tool_result\",\"tool_use_id\":\"t1\"}}]}}}}\n",
            tmp.to_string_lossy().replace('\\', "\\\\"),
            tmp.to_string_lossy().replace('\\', "\\\\")
        );
        fs::write(&tr, &line1).unwrap();
        let st = json!({
            "active_request": "2026-11-30-1000-snap",
            "lane": "full",
            "started_at": "2026-11-30T10:00:00+00:00",
            "phase_history": [{"phase": "spec", "at": "2026-11-30T10:00:00+00:00"}],
        });
        let parsed = TimingArgs {
            cmd: "show".to_string(),
            want_json: true,
            transcript_dir: Some(tdir.to_string_lossy().into_owned()),
            transcript_cache: "incremental".to_string(),
            host: "claude".to_string(),
            ..Default::default()
        };
        let first = tong_hop(&st, "2026-11-30T10:05:00Z", parse_iso_timestamp_us("2026-11-30T10:05:00Z").unwrap(), &parsed, &tmp);
        let second = tong_hop(&st, "2026-11-30T10:05:00Z", parse_iso_timestamp_us("2026-11-30T10:05:00Z").unwrap(), &parsed, &tmp);
        assert_eq!(first["metrics"], second["metrics"]);
        assert_eq!(second["metrics"]["tool_call_seconds"]["seconds"], 5.0);

        let extra = format!(
            "{{\"type\":\"assistant\",\"timestamp\":\"2026-11-30T10:02:00Z\",\"cwd\":\"{}\",\"sessionId\":\"s1\",\"message\":{{\"content\":[{{\"type\":\"tool_use\",\"id\":\"t2\",\"name\":\"Read\"}}]}}}}\n\
             {{\"type\":\"user\",\"timestamp\":\"2026-11-30T10:02:10Z\",\"cwd\":\"{}\",\"sessionId\":\"s1\",\"message\":{{\"content\":[{{\"type\":\"tool_result\",\"tool_use_id\":\"t2\"}}]}}}}\n",
            tmp.to_string_lossy().replace('\\', "\\\\"),
            tmp.to_string_lossy().replace('\\', "\\\\")
        );
        fs::write(&tr, format!("{}{}", line1, extra)).unwrap();
        let third = tong_hop(&st, "2026-11-30T10:05:00Z", parse_iso_timestamp_us("2026-11-30T10:05:00Z").unwrap(), &parsed, &tmp);
        assert_eq!(third["metrics"]["tool_call_seconds"]["seconds"], 15.0);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_agy_turn_pairing_user_gate_slug_filter_and_foreign_snap() {
        let tmp = env::temp_dir().join(format!("tdq_timing_p15_rust_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        let proj = tmp.join("proj");
        let rt = proj.join("docs").join("tdq").join(".tdq-runtime");
        fs::create_dir_all(&rt).unwrap();
        fs::write(rt.join("turn-meta-conv-p15.json"), "{}").unwrap();
        let agy_log = tmp.join("brain_log.jsonl");
        let events = [
            json!({"type": "USER_INPUT", "step_index": 0, "created_at": "2026-11-30T10:00:00Z", "workspace_root": proj.to_string_lossy(), "conversation_id": "conv-p15"}),
            json!({"type": "PLANNER_RESPONSE", "step_index": 2, "created_at": "2026-11-30T10:00:03Z", "workspace_root": proj.to_string_lossy(), "conversation_id": "conv-p15"}),
            json!({"type": "GENERIC", "step_index": 3, "created_at": "2026-11-30T10:00:04Z", "content": "Created At: 2026-11-30T10:00:04Z\nCompleted At: 2026-11-30T10:00:24Z\nA1: Approve", "workspace_root": proj.to_string_lossy(), "conversation_id": "conv-p15"}),
        ];
        fs::write(&agy_log, events.iter().map(|e| format!("{}\n", e)).collect::<String>()).unwrap();
        let st = json!({
            "active_request": "2026-11-30-1000-p15",
            "lane": "full",
            "started_at": "2026-11-30T10:00:00+00:00",
            "phase_history": [{"phase": "implement", "at": "2026-11-30T10:00:00+00:00"}],
        });
        let parsed = TimingArgs {
            cmd: "show".to_string(),
            want_json: true,
            transcript_dir: Some(agy_log.to_string_lossy().into_owned()),
            transcript_cache: "off".to_string(),
            host: "antigravity".to_string(),
            ..Default::default()
        };
        let out = tong_hop(&st, "2026-11-30T10:00:30+00:00", parse_iso_timestamp_us("2026-11-30T10:00:30+00:00").unwrap(), &parsed, &proj);
        assert_eq!(out["metrics"]["api_request_seconds"]["seconds"], 3.0);
        assert_eq!(out["user_gate_seconds"], 20.0);

        let raw_tel = "{\"role\":\"r1\",\"status\":\"done\"}\n{\"slug\":\"2026-11-30-1000-p15\",\"role\":\"r2\",\"status\":\"done\"}\n";
        let (grouped, count) = parse_telemetry_entries(raw_tel, Some("2026-11-30-1000-p15"));
        assert_eq!(count, 1);
        assert!(grouped.contains_key("r2") && !grouped.contains_key("r1"));

        let foreign = tmp.join(".gemini").join("antigravity").join("brain").join("conv-other").join(".system_generated").join("logs").join("transcript.jsonl");
        fs::create_dir_all(foreign.parent().unwrap()).unwrap();
        fs::write(&foreign, "{\"type\":\"USER_INPUT\",\"workspace_root\":\"/other/project\"}\n").unwrap();
        assert!(is_unrelated_agy_brain(&foreign, &normalize_project(&proj.to_string_lossy()), &HashSet::new(), &HashSet::new()));
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_compute_md_ratio_and_show_bloat_formatting() {
        assert_eq!(compute_md_ratio(200, 200, 0), None);
        assert_eq!(compute_md_ratio(200, 200, 100), Some(4.0));
        assert_eq!(compute_md_ratio(100, 50, 100), Some(1.5));

        let bloat = build_md_to_code_telemetry(180, 120, 100);
        assert_eq!(bloat["ratio"], 3.0);
        assert_eq!(bloat["bloat_warning"], true);
        let payload = json!({
            "schema_version": 2, "slug": "demo", "lane": "full",
            "started_at": "2026-12-15T10:00:00Z", "treo_tuong_giay": 10.0,
            "phases": [], "metrics": {
                "api_request_seconds": {"seconds": null, "quality": "unavailable", "reason": "none"},
                "tool_call_seconds": {"seconds": null, "quality": "unavailable", "reason": "none"},
                "background_job_seconds": {"seconds": null, "quality": "unavailable", "reason": "none"},
                "observed_union_seconds": {"seconds": null, "quality": "unavailable", "reason": "none"},
                "unattributed_seconds": {"seconds": null, "quality": "unavailable", "reason": "none"},
            },
            "attribution": "project_window", "diagnostics": [], "role_telemetry": [],
            "md_to_code": bloat,
        });
        let md = bang_markdown(&payload);
        assert!(md.contains("MD/Code ratio: 3.00x (spec 180L + plan 120L / code 100L) [BLOAT > 2.5x]"));
    }
}
