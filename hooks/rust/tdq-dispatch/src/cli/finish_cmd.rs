//! Rust CLI implementation for unified end-of-turn `tdq finish` (`tdq_finish.py`).

use crate::cli::{
    archify_status, doc_cmd, doc_lint_cmd, passthrough, resolve_cli_cwd, scanners, state_cmd,
    timing_cmd, DELEGATE_EXIT,
};
use crate::lock::atomic_write_file;
use crate::storage::now_iso_utc;
use regex::Regex;
use serde_json::{json, Map, Value};
use std::collections::HashSet;
use std::env;
#[cfg(windows)]
use std::ffi::c_void;
use std::fs::{self, File, OpenOptions};
use std::io::{self, Write};
use std::path::{Component, Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Mutex, OnceLock};
use std::thread;
use std::time::{Duration, Instant};

#[cfg(windows)]
use std::os::windows::io::AsRawHandle;
#[cfg(windows)]
use std::os::windows::process::CommandExt;

#[cfg(unix)]
use std::os::unix::io::AsRawFd;

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

const EXIT_SYNTAX: i32 = 2;
const MAX_SHORT_OUT: usize = 200;
const GRAPHIFY_TIMEOUT: Duration = Duration::from_secs(300);
const CODE_EXTS: &[&str] = &[
    "py", "js", "ts", "tsx", "jsx", "go", "rs", "java", "rb", "php", "c", "h", "cpp", "swift",
    "kt", "lua", "sh",
];
const WATCHED_RULES: &[&str] = &[
    "skills/",
    "agents/",
    "rules/",
    "CLAUDE.md",
    "GEMINI.md",
    "AGENTS.md",
];
const DOC_URL_EXTS: &[&str] = &["html", "htm", "md"];
const ROOT_DOC_FILES: &[&str] = &["README.md", "CHANGELOG.md"];

static STDIO_LOCK: Mutex<()> = Mutex::new(());
static TEMP_SEQ: AtomicU64 = AtomicU64::new(0);

#[derive(Debug, Clone)]
struct LocalStamp {
    year: i32,
    month: u32,
    day: u32,
    hour: u32,
    minute: u32,
    second: u32,
}

impl LocalStamp {
    fn iso_seconds(&self) -> String {
        format!(
            "{:04}-{:02}-{:02}T{:02}:{:02}:{:02}",
            self.year, self.month, self.day, self.hour, self.minute, self.second
        )
    }

    fn ymd(&self) -> String {
        format!("{:04}-{:02}-{:02}", self.year, self.month, self.day)
    }

    fn hm(&self) -> String {
        format!("{:02}:{:02}", self.hour, self.minute)
    }
}

#[cfg(windows)]
fn local_timestamp() -> LocalStamp {
    #[repr(C)]
    struct SystemTime {
        w_year: u16,
        w_month: u16,
        w_day_of_week: u16,
        w_day: u16,
        w_hour: u16,
        w_minute: u16,
        w_second: u16,
        w_milliseconds: u16,
    }
    extern "system" {
        fn GetLocalTime(lp_system_time: *mut SystemTime);
    }
    let mut st = SystemTime {
        w_year: 0,
        w_month: 0,
        w_day_of_week: 0,
        w_day: 0,
        w_hour: 0,
        w_minute: 0,
        w_second: 0,
        w_milliseconds: 0,
    };
    unsafe { GetLocalTime(&mut st) };
    LocalStamp {
        year: i32::from(st.w_year),
        month: u32::from(st.w_month),
        day: u32::from(st.w_day),
        hour: u32::from(st.w_hour),
        minute: u32::from(st.w_minute),
        second: u32::from(st.w_second),
    }
}

#[cfg(unix)]
fn local_timestamp() -> LocalStamp {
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
        fn time(t: *mut i64) -> i64;
        fn localtime_r(timep: *const i64, result: *mut Tm) -> *mut Tm;
    }
    let mut t: i64 = 0;
    unsafe { time(&mut t) };
    let mut tm = Tm {
        tm_sec: 0,
        tm_min: 0,
        tm_hour: 0,
        tm_mday: 1,
        tm_mon: 0,
        tm_year: 70,
        tm_wday: 0,
        tm_yday: 0,
        tm_isdst: 0,
        _pad: [0; 4],
    };
    let ptr = unsafe { localtime_r(&t, &mut tm) };
    if ptr.is_null() {
        return utc_fallback_timestamp();
    }
    LocalStamp {
        year: tm.tm_year + 1900,
        month: (tm.tm_mon + 1).max(1) as u32,
        day: tm.tm_mday.max(1) as u32,
        hour: tm.tm_hour.clamp(0, 23) as u32,
        minute: tm.tm_min.clamp(0, 59) as u32,
        second: tm.tm_sec.clamp(0, 59) as u32,
    }
}

#[cfg(not(any(windows, unix)))]
fn local_timestamp() -> LocalStamp {
    utc_fallback_timestamp()
}

#[allow(dead_code)]
fn utc_fallback_timestamp() -> LocalStamp {
    let iso = now_iso_utc();
    LocalStamp {
        year: iso[0..4].parse().unwrap_or(1970),
        month: iso[5..7].parse().unwrap_or(1),
        day: iso[8..10].parse().unwrap_or(1),
        hour: iso[11..13].parse().unwrap_or(0),
        minute: iso[14..16].parse().unwrap_or(0),
        second: iso[17..19].parse().unwrap_or(0),
    }
}

fn log_enabled() -> bool {
    env::var("TDQ_LOG").as_deref() != Ok("0")
}

fn finish_log(msg: &str) {
    if log_enabled() {
        eprintln!("[{}] {}", local_timestamp().iso_seconds(), msg);
    }
}

fn truncate_chars(text: &str, max_chars: usize) -> String {
    text.chars().take(max_chars).collect()
}

#[derive(Debug, Default)]
struct FinishArgs {
    phase: Option<String>,
    summary: Option<String>,
    files: Option<Vec<String>>,
    dry_run: bool,
    verbose: bool,
    skip_lint: bool,
    pre_qc: bool,
    want_json: bool,
    print_urls: bool,
    no_start: bool,
    cwd: Option<String>,
}

fn help_text() -> &'static str {
    "usage: tdq finish [-h] [--phase PHASE] [--log SUMMARY]\n\
     \x20                 [--files [FILES ...]] [--dry-run] [--verbose] [--skip-lint]\n\
     \x20                 [--pre-qc] [--json] [--urls] [--no-urls] [--no-start]\n\n\
     End-of-turn bookkeeping: token lock -> lint -> working log -> timing -> phase -> archify -> graphify."
}

fn take_opt_val(args: &[String], idx: &mut usize, flag: &str) -> Result<Option<String>, i32> {
    let cur = &args[*idx];
    if cur == flag {
        let Some(val) = args.get(*idx + 1) else {
            eprintln!("error: argument {} requires a value", flag);
            return Err(EXIT_SYNTAX);
        };
        *idx += 2;
        return Ok(Some(val.clone()));
    }
    let prefix = format!("{}=", flag);
    if let Some(rest) = cur.strip_prefix(&prefix) {
        *idx += 1;
        return Ok(Some(rest.to_string()));
    }
    Ok(None)
}

fn take_finish_files(args: &[String], i: &mut usize, files: &mut Option<Vec<String>>) -> bool {
    let cur = args[*i].as_str();
    if cur == "--files" {
        *i += 1;
        let list = files.get_or_insert_with(Vec::new);
        while *i < args.len() && !args[*i].starts_with('-') {
            list.push(args[*i].clone());
            *i += 1;
        }
        return true;
    }
    if let Some(rest) = cur.strip_prefix("--files=") {
        let list = files.get_or_insert_with(Vec::new);
        if !rest.is_empty() {
            list.push(rest.to_string());
        }
        *i += 1;
        return true;
    }
    false
}

fn parse_finish_args(args: &[String]) -> Result<Option<FinishArgs>, i32> {
    let mut parsed = FinishArgs::default();
    let mut i = 0usize;
    while i < args.len() {
        let cur = args[i].as_str();
        if cur == "-h" || cur == "--help" { return Ok(None); }
        if cur == "--dry-run" { parsed.dry_run = true; i += 1; }
        else if cur == "--verbose" || cur == "-v" { parsed.verbose = true; i += 1; }
        else if cur == "--skip-lint" { parsed.skip_lint = true; i += 1; }
        else if cur == "--pre-qc" { parsed.pre_qc = true; i += 1; }
        else if cur == "--json" { parsed.want_json = true; i += 1; }
        else if cur == "--urls" || cur == "--print-urls" { parsed.print_urls = true; i += 1; }
        else if cur == "--no-urls" { parsed.print_urls = false; i += 1; }
        else if cur == "--no-start" { parsed.no_start = true; i += 1; }
        else if take_finish_files(args, &mut i, &mut parsed.files) {}
        else if let Some(v) = take_opt_val(args, &mut i, "--phase")? { parsed.phase = Some(v); }
        else if let Some(v) = take_opt_val(args, &mut i, "--log")? { parsed.summary = Some(v); }
        else if let Some(v) = take_opt_val(args, &mut i, "--cwd")? { parsed.cwd = Some(v); }
        else if let Some(v) = take_opt_val(args, &mut i, "--project")? { parsed.cwd = Some(v); }
        else {
            eprintln!("error: unrecognized arguments: {}", cur);
            return Err(EXIT_SYNTAX);
        }
    }
    Ok(Some(parsed))
}

fn lexical_abs(base: &Path, raw: &str) -> PathBuf {
    let joined = {
        let p = Path::new(raw);
        if p.is_absolute() {
            p.to_path_buf()
        } else {
            base.join(p)
        }
    };
    let mut out = PathBuf::new();
    for comp in joined.components() {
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

fn resolve_project_root(cwd_opt: Option<&str>, default_root: &Path) -> PathBuf {
    let raw = resolve_cli_cwd(cwd_opt, default_root);
    if raw.is_absolute() {
        return raw;
    }
    let cwd = env::current_dir().unwrap_or_else(|_| PathBuf::from("."));
    lexical_abs(&cwd, &raw.to_string_lossy())
}

fn changed_files_from_git(project: &Path) -> Vec<PathBuf> {
    let mut cmd = Command::new("git");
    cmd.args(["-c", "core.quotepath=false", "status", "--porcelain", "-z"])
        .current_dir(project)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    #[cfg(windows)]
    cmd.creation_flags(CREATE_NO_WINDOW);
    let Ok(out) = cmd.output() else {
        return Vec::new();
    };
    if !out.status.success() {
        return Vec::new();
    }
    let entries: Vec<&[u8]> = out.stdout.split(|&b| b == 0).collect();
    let mut files = Vec::new();
    let mut i = 0usize;
    while i < entries.len() {
        let rec = entries[i];
        i += 1;
        if rec.len() < 4 {
            continue;
        }
        let status_x = rec[0];
        if (status_x == b'R' || status_x == b'C') && i < entries.len() {
            i += 1;
        }
        let raw = String::from_utf8_lossy(&rec[3..]).into_owned();
        if !raw.is_empty() {
            files.push(lexical_abs(project, &raw));
        }
    }
    files
}

struct TempCaptureFile {
    path: PathBuf,
    file: File,
}

impl TempCaptureFile {
    fn create(tag: &str) -> io::Result<Self> {
        let seq = TEMP_SEQ.fetch_add(1, Ordering::Relaxed);
        let path = env::temp_dir().join(format!(
            ".tdq_finish_cap_{}_{}_{}.tmp",
            std::process::id(),
            tag,
            seq
        ));
        let file = OpenOptions::new()
            .read(true)
            .write(true)
            .create(true)
            .truncate(true)
            .open(&path)?;
        Ok(Self { path, file })
    }
}

impl Drop for TempCaptureFile {
    fn drop(&mut self) {
        let _ = fs::remove_file(&self.path);
    }
}

#[cfg(windows)]
const STD_OUTPUT_HANDLE: u32 = (-11i32) as u32;
#[cfg(windows)]
const STD_ERROR_HANDLE: u32 = (-12i32) as u32;

#[cfg(windows)]
extern "system" {
    fn GetStdHandle(n_std_handle: u32) -> *mut c_void;
    fn SetStdHandle(n_std_handle: u32, h_handle: *mut c_void) -> i32;
}

#[cfg(windows)]
struct WinRestore {
    orig_out: *mut c_void,
    orig_err: *mut c_void,
}

#[cfg(windows)]
impl Drop for WinRestore {
    fn drop(&mut self) {
        let _ = io::stdout().flush();
        let _ = io::stderr().flush();
        unsafe {
            if !self.orig_out.is_null() {
                SetStdHandle(STD_OUTPUT_HANDLE, self.orig_out);
            }
            if !self.orig_err.is_null() {
                SetStdHandle(STD_ERROR_HANDLE, self.orig_err);
            }
        }
    }
}

#[cfg(windows)]
fn capture_stdio<F: FnOnce() -> i32>(f: F) -> (i32, String, String) {
    let _lock = STDIO_LOCK.lock().unwrap_or_else(|e| e.into_inner());
    let (Ok(out_cap), Ok(err_cap)) = (
        TempCaptureFile::create("out"),
        TempCaptureFile::create("err"),
    ) else {
        return (f(), String::new(), String::new());
    };
    let _ = io::stdout().flush();
    let _ = io::stderr().flush();
    let invalid = (-1isize) as *mut c_void;
    let orig_out = unsafe { GetStdHandle(STD_OUTPUT_HANDLE) };
    let orig_err = unsafe { GetStdHandle(STD_ERROR_HANDLE) };
    if orig_out.is_null() || orig_out == invalid || orig_err.is_null() || orig_err == invalid {
        return (f(), String::new(), String::new());
    }
    let guard = WinRestore { orig_out, orig_err };
    unsafe {
        SetStdHandle(STD_OUTPUT_HANDLE, out_cap.file.as_raw_handle());
        SetStdHandle(STD_ERROR_HANDLE, err_cap.file.as_raw_handle());
    }
    let rc = f();
    drop(guard);
    let out_s = fs::read_to_string(&out_cap.path).unwrap_or_default();
    let err_s = fs::read_to_string(&err_cap.path).unwrap_or_default();
    (rc, out_s, err_s)
}

#[cfg(unix)]
extern "C" {
    fn dup(oldfd: i32) -> i32;
    fn dup2(oldfd: i32, newfd: i32) -> i32;
    fn close(fd: i32) -> i32;
}

#[cfg(unix)]
struct UnixRestore {
    saved_out: i32,
    saved_err: i32,
}

#[cfg(unix)]
impl Drop for UnixRestore {
    fn drop(&mut self) {
        let _ = io::stdout().flush();
        let _ = io::stderr().flush();
        unsafe {
            if self.saved_out >= 0 {
                dup2(self.saved_out, 1);
                close(self.saved_out);
            }
            if self.saved_err >= 0 {
                dup2(self.saved_err, 2);
                close(self.saved_err);
            }
        }
    }
}

#[cfg(unix)]
fn capture_stdio<F: FnOnce() -> i32>(f: F) -> (i32, String, String) {
    let _lock = STDIO_LOCK.lock().unwrap_or_else(|e| e.into_inner());
    let (Ok(out_cap), Ok(err_cap)) = (
        TempCaptureFile::create("out"),
        TempCaptureFile::create("err"),
    ) else {
        return (f(), String::new(), String::new());
    };
    let _ = io::stdout().flush();
    let _ = io::stderr().flush();
    let (saved_out, saved_err) = unsafe { (dup(1), dup(2)) };
    if saved_out < 0 || saved_err < 0 {
        unsafe {
            if saved_out >= 0 {
                close(saved_out);
            }
            if saved_err >= 0 {
                close(saved_err);
            }
        }
        return (f(), String::new(), String::new());
    }
    let guard = UnixRestore { saved_out, saved_err };
    unsafe {
        dup2(out_cap.file.as_raw_fd(), 1);
        dup2(err_cap.file.as_raw_fd(), 2);
    }
    let rc = f();
    drop(guard);
    let out_s = fs::read_to_string(&out_cap.path).unwrap_or_default();
    let err_s = fs::read_to_string(&err_cap.path).unwrap_or_default();
    (rc, out_s, err_s)
}

#[cfg(not(any(windows, unix)))]
fn capture_stdio<F: FnOnce() -> i32>(f: F) -> (i32, String, String) {
    (f(), String::new(), String::new())
}

#[derive(Debug, Clone)]
struct Step {
    name: &'static str,
    status: &'static str,
    detail: String,
}

impl Step {
    fn new(name: &'static str, status: &'static str, detail: impl Into<String>) -> Self {
        Self {
            name,
            status,
            detail: detail.into(),
        }
    }

    fn line(&self) -> String {
        if self.detail.is_empty() {
            format!("{} {}", self.name, self.status)
        } else {
            format!("{} {} ({})", self.name, self.status, self.detail)
        }
    }
}

fn first_nonempty_line(primary: &str, secondary: &str, fallback: &str) -> String {
    for src in [primary, secondary] {
        if let Some(line) = src.lines().map(str::trim).find(|l| !l.is_empty()) {
            return truncate_chars(line, 120);
        }
    }
    truncate_chars(fallback, 120)
}

fn step_khoa_token(project: &Path, files: &[PathBuf]) -> Step {
    let touches_rule = files.iter().any(|p| {
        let norm = p.to_string_lossy().replace('\\', "/");
        norm.ends_with(".md") && WATCHED_RULES.iter().any(|w| norm == *w || norm.contains(w))
    });
    if !touches_rule {
        return Step::new("khoa-token", "skip", "no rule file changed");
    }
    // Check whether lock regeneration is supported in-process (returns DELEGATE_EXIT).
    let regen_rc = scanners::run_budget_cmd(&[], project);
    let lock_path = project.join("docs").join("tdq").join("token-budget.json");
    if !lock_path.is_file() {
        return Step::new("khoa-token", "skip", "no token counter on this machine");
    }
    let root_s = project.to_string_lossy().into_owned();
    let (rc, out, err) = capture_stdio(|| {
        scanners::run_budget_cmd(&["--kiem".into(), "--goc".into(), root_s.clone()], project)
    });
    if rc == 0 {
        let count = fs::read_to_string(&lock_path)
            .ok()
            .and_then(|s| serde_json::from_str::<Value>(&s).ok())
            .and_then(|v| v.as_object().map(|m| m.len()))
            .unwrap_or(0);
        return Step::new("khoa-token", "ok", format!("{} file", count));
    }
    let combined = format!("{}\n{}", out, err);
    if combined.contains("cap of ") {
        return Step::new(
            "khoa-token",
            "fail",
            first_nonempty_line(&out, &err, "token budget exceeded"),
        );
    }
    if regen_rc == DELEGATE_EXIT {
        return Step::new("khoa-token", "skip", "no token counter on this machine");
    }
    Step::new(
        "khoa-token",
        "fail",
        first_nonempty_line(&out, &err, "token budget check failed"),
    )
}

fn step_lint(project: &Path, files: &[PathBuf], skip: bool) -> Step {
    if skip {
        return Step::new("lint", "skip", "--skip-lint");
    }
    let docs: Vec<PathBuf> = files
        .iter()
        .filter(|p| p.to_string_lossy().ends_with(".md") && p.exists())
        .cloned()
        .collect();
    if docs.is_empty() {
        return Step::new("lint", "skip", "no .md file");
    }
    let (rc, problems) = doc_lint_cmd::lint_files_in_memory(&docs, project);
    if rc == 0 {
        return Step::new("lint", "ok", format!("{} file", docs.len()));
    }
    let first = problems
        .first()
        .map(String::as_str)
        .unwrap_or("unknown error");
    Step::new("lint", "fail", truncate_chars(first, 120))
}

fn step_worklog(project: &Path, summary: Option<&str>, stamp: &LocalStamp) -> Step {
    let Some(text) = summary.map(str::trim).filter(|s| !s.is_empty()) else {
        return Step::new("worklog", "skip", "no --log");
    };
    let ymd = stamp.ymd();
    let hm = stamp.hm();
    let log_path = project
        .join("docs")
        .join("workinglog")
        .join(format!("{}.md", ymd));
    if let Some(parent) = log_path.parent() {
        if let Err(exc) = fs::create_dir_all(parent) {
            return Step::new("worklog", "fail", truncate_chars(&exc.to_string(), 120));
        }
    }
    let is_new = !log_path.exists();
    let mut fh = match OpenOptions::new().create(true).append(true).open(&log_path) {
        Ok(f) => f,
        Err(exc) => return Step::new("worklog", "fail", truncate_chars(&exc.to_string(), 120)),
    };
    let mut chunk = String::new();
    if is_new {
        chunk.push_str(&format!("# Working log {}\n", ymd));
    }
    chunk.push_str(&format!("\n## {}\n\n{}\n", hm, text));
    if let Err(exc) = fh.write_all(chunk.as_bytes()).and_then(|()| fh.flush()) {
        return Step::new("worklog", "fail", truncate_chars(&exc.to_string(), 120));
    }
    Step::new("worklog", "ok", format!("{} {}", ymd, hm))
}

fn step_timing(project: &Path, phase: Option<&str>) -> Step {
    if phase != Some("idle") {
        return Step::new("timing", "skip", "books close only on idle");
    }
    let root_s = project.to_string_lossy().into_owned();
    let (rc, out, err) = capture_stdio(|| {
        timing_cmd::run_timing_cmd(&["close".into(), "--project".into(), root_s.clone()], project)
    });
    if rc != 0 {
        return Step::new(
            "timing",
            "fail",
            first_nonempty_line(&err, &out, &format!("exit {}", rc)),
        );
    }
    Step::new("timing", "ok", "timing.jsonl written")
}

fn step_phase(project: &Path, phase: Option<&str>) -> Step {
    let Some(ph) = phase.filter(|s| !s.is_empty()) else {
        return Step::new("phase", "skip", "no --phase");
    };
    let root_s = project.to_string_lossy().into_owned();
    let arg_pair = format!("phase={}", ph);
    let (rc, out, err) = capture_stdio(|| {
        state_cmd::run_state_cmd(
            &["--cwd".into(), root_s.clone(), "set".into(), arg_pair.clone()],
            project,
        )
    });
    if rc != 0 {
        return Step::new(
            "phase",
            "fail",
            first_nonempty_line(&err, &out, &format!("exit {}", rc)),
        );
    }
    Step::new("phase", "ok", ph)
}

fn write_archify_status_file(project: &Path, status_val: &str, reasons: &[String]) {
    let status_path = project.join("docs").join("architecture").join("status.json");
    let payload = json!({
        "schema_version": 1,
        "status": status_val,
        "reasons": reasons,
        "checked_at": now_iso_utc(),
    });
    if let Ok(mut txt) = serde_json::to_string_pretty(&payload) {
        txt.push('\n');
        let _ = atomic_write_file(&status_path, txt.as_bytes());
    }
}

fn step_archify_from_obj(project: &Path, obj: &Map<String, Value>, phase: Option<&str>) -> Step {
    let status_val = obj.get("status").and_then(Value::as_str).unwrap_or("invalid");
    let reasons: Vec<String> = obj
        .get("reasons")
        .and_then(Value::as_array)
        .map(|arr| arr.iter().filter_map(Value::as_str).map(String::from).collect())
        .unwrap_or_default();
    if status_val == "absent" || status_val == "skip" {
        return Step::new("archify", "skip", "no manifest");
    }
    write_archify_status_file(project, status_val, &reasons);
    let reason_txt = reasons.first().map(String::as_str);
    match status_val {
        "current" => Step::new("archify", "ok", "current"),
        "invalid" => Step::new("archify", "fail", truncate_chars(reason_txt.unwrap_or("manifest invalid"), 120)),
        "stale" => {
            let prefix = match phase {
                Some(p @ ("report" | "idle")) => format!("refresh needed before {} (sync-master + verify or disclose fallback)", p),
                _ => "refresh needed".to_string(),
            };
            Step::new("archify", "stale", truncate_chars(&format!("{}: {}", prefix, reason_txt.unwrap_or("source or revision changed")), 120))
        }
        other => Step::new("archify", "fail", truncate_chars(&format!("unknown status: {}", other), 120)),
    }
}

fn is_diagnostic_artifact_path(project: &Path, raw: &Path) -> bool {
    let check_rel = |p: &Path, base: &Path| -> bool {
        let Ok(rel) = p.strip_prefix(base) else { return false };
        let s = rel.to_string_lossy().replace('\\', "/");
        let s = s.trim_start_matches("./");
        s.starts_with("docs/tdq/artifacts/")
            || s == "docs/tdq/artifacts"
            || s.starts_with("docs/tdq/bench/")
            || s == "docs/tdq/bench"
    };
    let raw_norm = raw.to_string_lossy().replace('\\', "/");
    let raw_trim = raw_norm.trim_start_matches("./");
    if raw_trim.starts_with("docs/tdq/artifacts/")
        || raw_trim == "docs/tdq/artifacts"
        || raw_trim.starts_with("docs/tdq/bench/")
        || raw_trim == "docs/tdq/bench"
    {
        return true;
    }
    let abs_root = fs::canonicalize(project).unwrap_or_else(|_| project.to_path_buf());
    let joined = if raw.is_absolute() { raw.to_path_buf() } else { project.join(raw) };
    let abs_cand = fs::canonicalize(&joined).unwrap_or_else(|_| lexical_abs(project, &joined.to_string_lossy()));
    check_rel(&abs_cand, &abs_root) || check_rel(&joined, project)
}

fn memory_harvest_enabled(project: &Path) -> bool {
    if std::env::var("TDQ_MEMORY_ENABLED").as_deref() == Ok("0") {
        return false;
    }
    let mut enabled = true;
    let mut auto_harvest = true;
    for rel in ["plugins/tdq-workflow-agy/tdq-config.json", "tdq-config.json"] {
        let Ok(raw) = fs::read_to_string(project.join(rel)) else { continue };
        let Ok(v) = serde_json::from_str::<Value>(&raw) else { continue };
        if let Some(mem) = v.get("memory").and_then(|x| x.as_object()) {
            if let Some(b) = mem.get("enabled").and_then(|x| x.as_bool()) {
                enabled = b;
            }
            if let Some(b) = mem.get("auto_harvest_on_finish").and_then(|x| x.as_bool()) {
                auto_harvest = b;
            }
        }
    }
    enabled && auto_harvest
}

fn spawn_memory_harvest(script_path: &Path, project: &Path, slug: &str) -> Option<usize> {
    let script_dir = script_path.parent()?;
    let snippet = concat!(
        "import json, sys; sys.path.insert(0, sys.argv[1]); ",
        "import tdq_memory; ",
        "print(json.dumps(tdq_memory.harvest_settled_request(sys.argv[2], sys.argv[3])))"
    );
    let runners: &[(&str, &[&str])] = if cfg!(windows) {
        &[("py", &["-3", "-B", "-X", "utf8"]), ("python", &["-B", "-X", "utf8"])]
    } else {
        &[("python3", &["-B", "-X", "utf8"]), ("python", &["-B", "-X", "utf8"])]
    };
    for (prog, base_args) in runners {
        let mut cmd = Command::new(prog);
        #[cfg(windows)]
        cmd.creation_flags(CREATE_NO_WINDOW);
        cmd.args(*base_args)
            .arg("-c")
            .arg(snippet)
            .arg(script_dir)
            .arg(project)
            .arg(slug)
            .current_dir(project);
        let Ok(out) = cmd.output() else { continue };
        if out.status.success() {
            let parsed: Value = serde_json::from_slice(&out.stdout).ok()?;
            return parsed.get("harvested").and_then(|v| v.as_u64()).map(|n| n as usize);
        }
        return None;
    }
    None
}

fn step_memory(project: &Path, phase: Option<&str>) -> Step {
    if !matches!(phase, Some("report" | "idle")) {
        return Step::new("memory", "skip", format!("phase={}", phase.unwrap_or("none")));
    }
    if !memory_harvest_enabled(project) {
        return Step::new("memory", "skip", "disabled");
    }
    let slug = fs::read_to_string(project.join("docs/tdq/state.json"))
        .ok()
        .and_then(|raw| serde_json::from_str::<Value>(&raw).ok())
        .and_then(|v| v.get("active_request").and_then(|x| x.as_str()).map(|s| s.trim().to_string()))
        .unwrap_or_default();
    if slug.is_empty() && !project.join("docs/kien-truc.md").is_file() {
        return Step::new("memory", "skip", "no settled request");
    }
    let Some(script_path) = passthrough::resolve_script_path("tdq_memory.py", project) else {
        return Step::new("memory", "skip", "unavailable");
    };
    match spawn_memory_harvest(&script_path, project, &slug) {
        Some(n) if n > 0 => Step::new("memory", "ok", format!("harvested {} item(s)", n)),
        Some(_) => Step::new("memory", "skip", "no settled items"),
        None => Step::new("memory", "skip", "harvest error"),
    }
}

fn has_code_or_master_file(project: &Path, files: &[PathBuf]) -> bool {
    let abs_root = fs::canonicalize(project).unwrap_or_else(|_| project.to_path_buf());
    for raw in files {
        if is_diagnostic_artifact_path(project, raw) {
            continue;
        }
        if raw.extension().and_then(|e| e.to_str()).is_some_and(|e| CODE_EXTS.contains(&e.to_ascii_lowercase().as_str())) {
            return true;
        }
        let abs_f = fs::canonicalize(raw).unwrap_or_else(|_| raw.to_path_buf());
        let rel = abs_f
            .strip_prefix(&abs_root)
            .unwrap_or(raw.as_path())
            .to_string_lossy()
            .replace('\\', "/");
        if rel.starts_with("docs/architecture/") || rel.contains("/docs/architecture/") {
            return true;
        }
        let fname = raw.file_name().and_then(|n| n.to_str()).unwrap_or("");
        if rel == "docs/tdq/models/master.model.json" || matches!(fname, "master.model.json" | "master.candidate.json") {
            return true;
        }
    }
    false
}

fn step_archify(project: &Path, phase: Option<&str>, files: &[PathBuf]) -> Step {
    if let Some(ph @ ("spec" | "plan")) = phase {
        if !has_code_or_master_file(project, files) {
            return Step::new("archify", "skip", format!("phase {} without code/master changes", ph));
        }
    }
    if !project.join("docs").join("architecture").join("manifest.json").is_file() {
        return Step::new("archify", "skip", "no manifest");
    }
    let root_s = project.to_string_lossy().into_owned();
    let (rc, out, err) = capture_stdio(|| {
        archify_status::verify_archify_docs(project, &["status".into(), "--project".into(), root_s.clone(), "--json".into()])
    });
    if rc == DELEGATE_EXIT {
        return Step::new("archify", "fail", "archify status delegated (exit 20)");
    }
    let parsed = serde_json::from_str::<Value>(out.trim()).ok();
    if let Some(obj) = parsed.as_ref().and_then(Value::as_object) {
        return step_archify_from_obj(project, obj, phase);
    }
    let status_val = if rc == 0 { "current" } else { "stale" };
    let reasons = if rc == 0 { Vec::new() } else { vec![first_nonempty_line(&err, &out, "source or revision changed")] };
    write_archify_status_file(project, status_val, &reasons);
    if rc == 0 { Step::new("archify", "ok", "current") } else { Step::new("archify", "stale", "refresh needed: source or revision changed") }
}

fn which_graphify() -> Option<PathBuf> {
    let path_var = env::var_os("PATH")?;
    let exts: Vec<String> = if cfg!(windows) {
        env::var("PATHEXT")
            .unwrap_or_else(|_| ".COM;.EXE;.BAT;.CMD".to_string())
            .split(';')
            .filter(|s| !s.is_empty())
            .map(|s| s.to_ascii_lowercase())
            .collect()
    } else {
        Vec::new()
    };
    for dir in env::split_paths(&path_var) {
        let direct = dir.join("graphify");
        if direct.is_file() {
            return Some(direct);
        }
        for ext in &exts {
            let cand = dir.join(format!("graphify{}", ext));
            if cand.is_file() {
                return Some(cand);
            }
        }
    }
    None
}

fn collect_graphify_output(mut child: std::process::Child) -> Step {
    let start = Instant::now();
    loop {
        match child.try_wait() {
            Ok(Some(_)) => break,
            Ok(None) if start.elapsed() >= GRAPHIFY_TIMEOUT => {
                let _ = child.kill();
                let _ = child.wait();
                return Step::new("graphify", "fail", "over 300s");
            }
            Ok(None) => thread::sleep(Duration::from_millis(25)),
            Err(exc) => return Step::new("graphify", "fail", truncate_chars(&exc.to_string(), 120)),
        }
    }
    let out = match child.wait_with_output() {
        Ok(o) => o,
        Err(exc) => return Step::new("graphify", "fail", truncate_chars(&exc.to_string(), 120)),
    };
    if out.status.success() {
        return Step::new("graphify", "ok", "");
    }
    let combined = format!("{}\n{}", String::from_utf8_lossy(&out.stdout), String::from_utf8_lossy(&out.stderr));
    let last = combined.lines().rev().map(str::trim).find(|l| !l.is_empty()).unwrap_or("unknown error");
    Step::new("graphify", "fail", truncate_chars(last, 120))
}

fn step_graphify(project: &Path, files: &[PathBuf]) -> Step {
    let has_code = files.iter().any(|p| {
        !is_diagnostic_artifact_path(project, p)
            && p.extension()
                .and_then(|e| e.to_str())
                .is_some_and(|ext| CODE_EXTS.contains(&ext.to_ascii_lowercase().as_str()))
    });
    if !has_code {
        return Step::new("graphify", "skip", "no code file changed");
    }
    let Some(bin) = which_graphify() else {
        return Step::new("graphify", "skip", "graphify not installed");
    };
    let mut cmd = Command::new(bin);
    cmd.args(["extract", ".", "--code-only"]).current_dir(project).stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped());
    #[cfg(windows)]
    cmd.creation_flags(CREATE_NO_WINDOW);
    match cmd.spawn() {
        Ok(child) => collect_graphify_output(child),
        Err(exc) => Step::new("graphify", "fail", truncate_chars(&exc.to_string(), 120)),
    }
}

fn is_allowed_doc_path(root: &Path, candidate: &Path) -> Option<PathBuf> {
    if fs::symlink_metadata(candidate)
        .ok()
        .is_some_and(|m| m.file_type().is_symlink())
        || !candidate.is_file()
    {
        return None;
    }
    let ext = candidate
        .extension()
        .and_then(|e| e.to_str())
        .map(str::to_ascii_lowercase)?;
    if !DOC_URL_EXTS.contains(&ext.as_str()) {
        return None;
    }
    let resolved_root = fs::canonicalize(root).unwrap_or_else(|_| root.to_path_buf());
    let resolved = fs::canonicalize(candidate).ok()?;
    let rel = resolved.strip_prefix(&resolved_root).ok()?;
    let parts: Vec<String> = rel
        .components()
        .filter_map(|c| match c {
            Component::Normal(s) => Some(s.to_string_lossy().into_owned()),
            _ => None,
        })
        .collect();
    let in_docs = parts.len() > 1 && parts[0] == "docs";
    let in_root = parts.len() == 1 && ROOT_DOC_FILES.contains(&parts[0].as_str());
    (in_docs || in_root).then_some(resolved)
}

fn binding_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| {
        Regex::new(r"(?s)<!--\s*tdq-archify-binding:start\s*-->.*?<!--\s*manifest:\s*([^\s>]+)\s*-->.*?<!--\s*tdq-archify-binding:end\s*-->")
            .expect("valid binding regex")
    })
}

fn bound_archify_html(root: &Path, md_path: &Path) -> Option<PathBuf> {
    let text = fs::read_to_string(md_path).ok()?;
    let cap = binding_re().captures(&text)?;
    let md_parent = md_path.parent()?;
    let man_cand = md_parent.join(&cap[1]);
    let resolved_root = fs::canonicalize(root).unwrap_or_else(|_| root.to_path_buf());
    let man_path = fs::canonicalize(man_cand).ok()?;
    if man_path.strip_prefix(&resolved_root).is_err() {
        return None;
    }
    let raw = fs::read_to_string(&man_path).ok()?;
    let data: Value = serde_json::from_str(&raw).ok()?;
    let art_rel = data.get("artifact_path").and_then(Value::as_str)?.trim();
    if art_rel.is_empty() {
        return None;
    }
    let art_path = {
        let p = Path::new(art_rel);
        if p.is_absolute() {
            p.to_path_buf()
        } else {
            root.join(p)
        }
    };
    let resolved = is_allowed_doc_path(root, &art_path)?;
    let ext = resolved
        .extension()
        .and_then(|e| e.to_str())
        .map(str::to_ascii_lowercase)?;
    matches!(ext.as_str(), "html" | "htm").then_some(resolved)
}

fn collect_doc_url_targets(project: &Path, files: &[PathBuf]) -> Vec<PathBuf> {
    let (mut doc_files, mut seen) = (Vec::new(), HashSet::new());
    for raw in files {
        if let Some(resolved) = is_allowed_doc_path(project, raw) {
            if seen.insert(resolved.clone()) {
                doc_files.push(resolved);
            }
        }
    }
    let md_snapshot: Vec<PathBuf> = doc_files
        .iter()
        .filter(|p| p.extension().and_then(|e| e.to_str()).is_some_and(|e| e.eq_ignore_ascii_case("md")))
        .cloned()
        .collect();
    for md_doc in md_snapshot {
        if let Some(bound) = bound_archify_html(project, &md_doc) {
            if seen.insert(bound.clone()) {
                doc_files.push(bound);
            }
        }
    }
    doc_files
}

fn doc_no_start_env() -> bool {
    env::var("TDQ_DOC_NO_START")
        .ok()
        .map(|v| matches!(v.trim().to_ascii_lowercase().as_str(), "1" | "true" | "yes" | "on"))
        .unwrap_or(false)
}

fn spawn_doc_url_script(project: &Path, doc_files: &[PathBuf]) -> Option<(i32, String, String)> {
    let script_path = passthrough::resolve_script_path("tdq_doc_server.py", project)?;
    let candidates: &[(&str, &[&str])] = if cfg!(windows) {
        &[("py", &["-3", "-B", "-X", "utf8"]), ("python", &["-B", "-X", "utf8"])]
    } else {
        &[("python3", &["-B", "-X", "utf8"]), ("python", &["-B", "-X", "utf8"])]
    };
    for (prog, prefix) in candidates {
        let mut cmd = Command::new(prog);
        cmd.args(*prefix)
            .arg(&script_path)
            .args(["url", "--json", "--root"])
            .arg(project)
            .args(doc_files)
            .current_dir(project)
            .env("TDQ_RUST_CLI", "0")
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        #[cfg(windows)]
        cmd.creation_flags(CREATE_NO_WINDOW);
        match cmd.output() {
            Ok(o) => {
                return Some((
                    o.status.code().unwrap_or(1),
                    String::from_utf8_lossy(&o.stdout).into_owned(),
                    String::from_utf8_lossy(&o.stderr).into_owned(),
                ));
            }
            Err(e) if e.kind() == io::ErrorKind::NotFound => continue,
            Err(e) => return Some((1, String::new(), e.to_string())),
        }
    }
    Some((1, String::new(), "python not found".to_string()))
}

fn resolve_doc_urls_json(project: &Path, doc_files: &[PathBuf], should_ensure: bool) -> (i32, String, String) {
    let mut cmd_args = vec!["url".into()];
    if !should_ensure {
        cmd_args.push("--no-start".into());
    }
    cmd_args.extend(["--json".into(), "--root".into(), project.to_string_lossy().into_owned()]);
    cmd_args.extend(doc_files.iter().map(|p| p.to_string_lossy().into_owned()));
    let (rc, out, err) = capture_stdio(|| doc_cmd::run_doc_cmd(&cmd_args, project));
    if rc == DELEGATE_EXIT && should_ensure {
        if let Some(res) = spawn_doc_url_script(project, doc_files) {
            return res;
        }
        let mut fallback_args = vec!["url".into(), "--no-start".into(), "--json".into(), "--root".into(), project.to_string_lossy().into_owned()];
        fallback_args.extend(doc_files.iter().map(|p| p.to_string_lossy().into_owned()));
        return capture_stdio(|| doc_cmd::run_doc_cmd(&fallback_args, project));
    }
    (rc, out, err)
}

fn emit_doc_urls(project: &Path, files: &[PathBuf], print_stdout: bool, no_start: bool) {
    if !print_stdout && !log_enabled() {
        return;
    }
    let doc_files = collect_doc_url_targets(project, files);
    if doc_files.is_empty() {
        return;
    }
    let should_ensure = print_stdout && !no_start && !doc_no_start_env();
    let (rc, out, err) = resolve_doc_urls_json(project, &doc_files, should_ensure);
    if rc != 0 {
        finish_log(&format!("doc-urls error: {}", first_nonempty_line(&err, &out, &format!("exit {}", rc))));
        return;
    }
    let Some(urls) = serde_json::from_str::<Value>(out.trim()).ok().and_then(|v| v.get("urls").and_then(Value::as_array).cloned()).filter(|u| !u.is_empty()) else {
        return;
    };
    for item in &urls {
        let pair = item.get("markdown_pair").and_then(Value::as_str).unwrap_or("");
        if !pair.is_empty() {
            finish_log(&format!("url → {} ({})", pair, item.get("source").and_then(Value::as_str).unwrap_or("")));
        }
    }
    if print_stdout {
        println!("URLs:");
        for item in &urls {
            if let Some(pair) = item.get("markdown_pair").and_then(Value::as_str) { println!("  - {}", pair); }
        }
    }
}

fn summarize(steps: &[Step]) -> String {
    let mark = if steps.iter().any(|s| s.status == "fail") {
        "✗"
    } else {
        "✓"
    };
    let body: String = steps
        .iter()
        .map(|s| format!("{}={}", s.name, s.status))
        .collect::<Vec<_>>()
        .join(" · ");
    let line = format!("{} tdq_finish: {}", mark, body);
    if line.chars().count() <= MAX_SHORT_OUT {
        line
    } else {
        format!("{}…", truncate_chars(&line, MAX_SHORT_OUT - 1))
    }
}

fn execute_finish_pipeline(
    project: &Path,
    files: &[PathBuf],
    parsed: &FinishArgs,
    summary_opt: Option<&str>,
    phase_opt: Option<&str>,
) -> i32 {
    finish_log(&format!("start · project={} · {} file(s) changed", project.display(), files.len()));
    let stamp = local_timestamp();
    let steps = vec![
        step_khoa_token(project, files),
        step_lint(project, files, parsed.skip_lint),
        step_worklog(project, summary_opt, &stamp),
        step_timing(project, phase_opt),
        step_phase(project, phase_opt),
        step_memory(project, phase_opt),
        step_archify(project, phase_opt, files),
        step_graphify(project, files),
    ];
    for s in &steps {
        let detail = if s.detail.is_empty() { String::new() } else { format!(" ({})", s.detail) };
        finish_log(&format!("{} → {}{}", s.name, s.status, detail));
    }
    let failed: Vec<&Step> = steps.iter().filter(|s| s.status == "fail").collect();
    let stale: Vec<&Step> = steps.iter().filter(|s| s.status == "stale").collect();
    println!("{}", summarize(&steps));
    if parsed.verbose || !failed.is_empty() || !stale.is_empty() {
        let to_print: Vec<&Step> = if parsed.verbose { steps.iter().collect() } else { failed.iter().chain(stale.iter()).copied().collect() };
        for s in to_print { println!("  - {}", s.line()); }
    }
    emit_doc_urls(project, files, parsed.print_urls, parsed.no_start);
    finish_log(&format!("done · {} step(s) failed", failed.len()));
    if failed.is_empty() { 0 } else { 1 }
}

fn clean_pyc_tree(dir: &Path, files_removed: &mut usize, dirs_removed: &mut usize) {
    let Ok(entries) = fs::read_dir(dir) else {
        return;
    };
    for entry in entries.flatten() {
        let p = entry.path();
        let Ok(meta) = fs::symlink_metadata(&p) else {
            continue;
        };
        if meta.file_type().is_symlink() {
            continue;
        }
        if meta.is_dir() {
            if p.file_name().and_then(|n| n.to_str()) == Some("__pycache__") {
                clean_pyc_tree(&p, files_removed, dirs_removed);
                if fs::remove_dir_all(&p).is_ok() {
                    *dirs_removed += 1;
                }
            } else {
                clean_pyc_tree(&p, files_removed, dirs_removed);
            }
        } else if meta.is_file()
            && p.extension()
                .and_then(|e| e.to_str())
                .is_some_and(|e| matches!(e.to_ascii_lowercase().as_str(), "pyc" | "pyo"))
            && fs::remove_file(&p).is_ok()
        {
            *files_removed += 1;
        }
    }
}

fn pre_qc_clean_pyc(project: &Path) -> (usize, usize) {
    let (mut files_removed, mut dirs_removed) = (0usize, 0usize);
    for rel in ["scripts", "tools", "tests", "plugins/tdq-workflow-agy"] {
        let dir = project.join(rel);
        if dir.is_dir() {
            clean_pyc_tree(&dir, &mut files_removed, &mut dirs_removed);
        }
    }
    (files_removed, dirs_removed)
}

fn pre_qc_check_token_budget(project: &Path, errors: &mut Vec<String>) -> bool {
    let skills_dir = project.join("skills");
    if !skills_dir.is_dir() {
        return true;
    }
    let has_md = collect_md_in_dir(&skills_dir);
    if has_md.is_empty() {
        return true;
    }
    let root_s = project.to_string_lossy().into_owned();
    let (rc, out, err) = capture_stdio(|| {
        scanners::run_budget_cmd(&["--kiem".into(), "--goc".into(), root_s], project)
    });
    if rc != 0 {
        for ln in out.lines().chain(err.lines()).map(str::trim).filter(|l| !l.is_empty()) {
            errors.push(format!("token-budget: {}", ln));
        }
        return false;
    }
    let primary = project.join("docs/tdq/token-budget.json");
    if let Ok(base) = fs::read_to_string(&primary) {
        let base_lf = base.replace("\r\n", "\n");
        for mirror_rel in ["scripts/defaults/token-budget.json", "plugins/tdq-workflow-agy/scripts/defaults/token-budget.json"] {
            let mp = project.join(mirror_rel);
            if mp.is_file() {
                let m_lf = fs::read_to_string(&mp).unwrap_or_default().replace("\r\n", "\n");
                if m_lf != base_lf {
                    errors.push(format!("token-budget mirror mismatch: {} differs from docs/tdq/token-budget.json", mirror_rel));
                }
            }
        }
    }
    errors.is_empty()
}

fn collect_md_in_dir(dir: &Path) -> Vec<PathBuf> {
    let mut out = Vec::new();
    let Ok(entries) = fs::read_dir(dir) else {
        return out;
    };
    for entry in entries.flatten() {
        let p = entry.path();
        if p.is_dir() {
            out.extend(collect_md_in_dir(&p));
        } else if p.is_file() && p.extension().and_then(|e| e.to_str()) == Some("md") {
            out.push(p);
        }
    }
    out.sort();
    out
}

fn pre_qc_check_r5_r17(project: &Path, errors: &mut Vec<String>) -> bool {
    let mut md_files = Vec::new();
    for rel in ["skills", "rules", "plugins/tdq-workflow-agy/rules"] {
        let d = project.join(rel);
        if d.is_dir() {
            md_files.extend(collect_md_in_dir(&d));
        }
    }
    if md_files.is_empty() {
        return true;
    }
    let (_, diags) = doc_lint_cmd::lint_files_in_memory(&md_files, project);
    let mut ok = true;
    for d in diags {
        if d.contains("[R5]") || d.contains("[R17]") {
            errors.push(d);
            ok = false;
        }
    }
    ok
}

fn pre_qc_check_i18n(project: &Path, errors: &mut Vec<String>) -> bool {
    let targets: Vec<String> = ["skills", "rules", "plugins/tdq-workflow-agy/rules"]
        .iter()
        .map(|r| project.join(r))
        .filter(|p| p.is_dir())
        .map(|p| p.to_string_lossy().into_owned())
        .collect();
    if targets.is_empty() {
        return true;
    }
    let (rc, out, err) = capture_stdio(|| scanners::run_i18n_check(&targets, project));
    if rc == 0 {
        return true;
    }
    if rc == DELEGATE_EXIT {
        if let Some(script) = passthrough::resolve_script_path("i18n_check.py", project) {
            if let Ok(o) = Command::new("python3").arg("-B").arg(script).args(&targets).output() {
                if o.status.success() {
                    return true;
                }
                for ln in String::from_utf8_lossy(&o.stdout).lines().filter(|l| !l.trim().is_empty()) {
                    errors.push(format!("i18n: {}", ln));
                }
                return false;
            }
        }
    }
    for ln in out.lines().chain(err.lines()).map(str::trim).filter(|l| !l.is_empty()) {
        if !ln.contains("Vietnamese line(s) in") {
            errors.push(format!("i18n: {}", ln));
        }
    }
    false
}

fn check_crlf_dir(dir: &Path, errors: &mut Vec<String>) {
    let Ok(entries) = fs::read_dir(dir) else {
        return;
    };
    for entry in entries.flatten() {
        let p = entry.path();
        let name = p.file_name().and_then(|n| n.to_str()).unwrap_or("");
        if p.is_dir() {
            if !matches!(name, "__pycache__" | ".git" | ".tdq-worktrees") {
                check_crlf_dir(&p, errors);
            }
            continue;
        }
        let ext = p.extension().and_then(|e| e.to_str()).unwrap_or("");
        if matches!(ext, "md" | "py" | "json" | "txt" | "sh")
            && fs::read(&p).is_ok_and(|b| b.windows(2).any(|w| w == b"\r\n"))
        {
            errors.push(format!("crlf: {}", p.display()));
        }
    }
}

fn pre_qc_check_crlf(project: &Path, errors: &mut Vec<String>) -> bool {
    let before = errors.len();
    for rel in ["skills", "rules", "plugins/tdq-workflow-agy/rules", "scripts"] {
        let d = project.join(rel);
        if d.is_dir() {
            check_crlf_dir(&d, errors);
        }
    }
    errors.len() == before
}

fn execute_pre_qc(project: &Path, want_json: bool) -> i32 {
    let (cleaned_pyc, cleaned_dirs) = pre_qc_clean_pyc(project);
    let mut errors = Vec::new();
    let budget_ok = pre_qc_check_token_budget(project, &mut errors);
    let lint_ok = pre_qc_check_r5_r17(project, &mut errors);
    let i18n_ok = pre_qc_check_i18n(project, &mut errors);
    let crlf_ok = pre_qc_check_crlf(project, &mut errors);
    let ok = errors.is_empty();
    if want_json {
        println!(
            "{}",
            json!({
                "ok": ok,
                "cleaned_pyc": cleaned_pyc,
                "cleaned_pycache_dirs": cleaned_dirs,
                "checks": {
                    "pyc": true,
                    "token_budget": budget_ok,
                    "r5_r17": lint_ok,
                    "i18n": i18n_ok,
                    "crlf": crlf_ok
                },
                "errors": errors,
            })
        );
    } else {
        let mark = if ok { "✓" } else { "✗" };
        println!(
            "{} pre-qc: pyc_cleaned={} budget={} r5_r17={} i18n={} crlf={}",
            mark,
            cleaned_pyc,
            if budget_ok { "ok" } else { "fail" },
            if lint_ok { "ok" } else { "fail" },
            if i18n_ok { "ok" } else { "fail" },
            if crlf_ok { "ok" } else { "fail" },
        );
        for err in &errors {
            println!("  - {}", err);
        }
    }
    finish_log(&format!("pre-qc · ok={} · pyc={} · errors={}", ok, cleaned_pyc, errors.len()));
    if ok { 0 } else { 1 }
}

/// Execute `tdq finish ...` end-of-turn bookkeeping purely in-process in Rust.
pub fn run_finish_cmd(args: &[String], default_root: &Path) -> i32 {
    let parsed = match parse_finish_args(args) {
        Ok(Some(p)) => p,
        Ok(None) => { println!("{}", help_text()); return 0; }
        Err(rc) => return rc,
    };
    let project = resolve_project_root(parsed.cwd.as_deref(), default_root);
    if parsed.pre_qc {
        return execute_pre_qc(&project, parsed.want_json);
    }
    let files: Vec<PathBuf> = match &parsed.files {
        Some(raw_list) => raw_list.iter().map(|f| lexical_abs(&project, f)).collect(),
        None => changed_files_from_git(&project),
    };
    let summary_opt = parsed.summary.as_deref().map(str::trim).filter(|s| !s.is_empty()).map(str::to_string);
    let phase_opt = parsed.phase.as_deref().map(str::trim).filter(|s| !s.is_empty()).map(str::to_string);
    if parsed.dry_run {
        let docs = files.iter().filter(|f| f.to_string_lossy().ends_with(".md")).count();
        println!(
            "dry-run: lint {} .md file(s) · worklog {} · phase {} · archify mark-stale if manifest · graphify if code changed",
            docs, if summary_opt.is_some() { "yes" } else { "no" }, phase_opt.as_deref().unwrap_or("unchanged")
        );
        return 0;
    }
    execute_finish_pipeline(&project, &files, &parsed, summary_opt.as_deref(), phase_opt.as_deref())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn mk_tmp(tag: &str) -> PathBuf {
        let p = env::temp_dir().join(format!("tdq_finish_unit_{}_{}", tag, std::process::id()));
        let _ = fs::remove_dir_all(&p);
        fs::create_dir_all(p.join("docs").join("tdq")).unwrap();
        p
    }

    fn init_state(root: &Path) {
        let rc = state_cmd::run_state_cmd(
            &[
                "--cwd".into(),
                root.to_string_lossy().into_owned(),
                "init".into(),
                "2026-12-01-0100-demo".into(),
                "full".into(),
            ],
            root,
        );
        assert_eq!(rc, 0);
    }

    #[test]
    fn test_dry_run_leaves_disk_untouched() {
        let tmp = mk_tmp("dry_run");
        init_state(&tmp);
        let rc = run_finish_cmd(
            &[
                "--dry-run".into(),
                "--phase".into(),
                "qc".into(),
                "--log".into(),
                "dry summary".into(),
                "--files".into(),
            ],
            &tmp,
        );
        assert_eq!(rc, 0);
        assert!(!tmp.join("docs").join("workinglog").exists());
        let st: Value = serde_json::from_str(
            &fs::read_to_string(tmp.join("docs").join("tdq").join("state.json")).unwrap(),
        )
        .unwrap();
        assert_ne!(st["phase"].as_str(), Some("qc"));
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_lint_failure_does_not_block_worklog_or_phase() {
        let tmp = mk_tmp("fail_no_block");
        init_state(&tmp);
        // P0 M2 gates build->qc without plan_approved; investigate legitimately enters qc directly.
        assert_eq!(
            state_cmd::run_state_cmd(
                &["--cwd".into(), tmp.to_string_lossy().into_owned(), "set".into(), "work_kind=investigate".into()],
                &tmp,
            ),
            0
        );
        let bad_md = tmp.join("docs").join("bad.md");
        fs::write(
            &bad_md,
            "# Bad\n\nRun python3 scripts/tdq_state.py next here.\n",
        )
        .unwrap();
        let rc = run_finish_cmd(
            &[
                "--files".into(),
                bad_md.to_string_lossy().into_owned(),
                "--log".into(),
                "kept going".into(),
                "--phase".into(),
                "qc".into(),
            ],
            &tmp,
        );
        assert_eq!(rc, 1);
        let st: Value = serde_json::from_str(
            &fs::read_to_string(tmp.join("docs").join("tdq").join("state.json")).unwrap(),
        )
        .unwrap();
        assert_eq!(st["phase"].as_str(), Some("qc"));
        let wl_dir = tmp.join("docs").join("workinglog");
        assert!(wl_dir.is_dir());
        let entries: Vec<_> = fs::read_dir(&wl_dir).unwrap().flatten().collect();
        assert_eq!(entries.len(), 1);
        let wl_text = fs::read_to_string(entries[0].path()).unwrap();
        assert!(wl_text.contains("kept going"));
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_summarize_cap_and_parse_args() {
        let long_steps = vec![
            Step::new("khoa-token", "skip", ""),
            Step::new("lint", "ok", "1 file"),
            Step::new("worklog", "ok", ""),
            Step::new("timing", "skip", ""),
            Step::new("phase", "ok", "qc"),
            Step::new("archify", "skip", ""),
            Step::new("graphify", "skip", ""),
        ];
        let s = summarize(&long_steps);
        assert!(s.chars().count() <= MAX_SHORT_OUT);
        assert!(s.starts_with("✓ tdq_finish: "));

        let parsed = parse_finish_args(&[
            "--files".into(),
            "a.md".into(),
            "b.py".into(),
            "--log".into(),
            "note".into(),
            "--urls".into(),
            "--no-urls".into(),
        ])
        .unwrap()
        .unwrap();
        assert_eq!(parsed.files.unwrap(), vec!["a.md", "b.py"]);
        assert_eq!(parsed.summary.as_deref(), Some("note"));
        assert!(!parsed.print_urls);
    }

    #[test]
    fn test_phase_aware_archify_skip_and_skip_lint() {
        let tmp = mk_tmp("phase_aware");
        init_state(&tmp);
        fs::create_dir_all(tmp.join("docs").join("architecture")).unwrap();
        fs::create_dir_all(tmp.join("src")).unwrap();
        let code = tmp.join("src").join("app.py");
        fs::write(&code, "def f():\n    return 1\n").unwrap();
        fs::write(tmp.join("docs").join("architecture").join("master.candidate.json"), "{}\n").unwrap();
        fs::write(tmp.join("docs").join("architecture").join("index.html"), "<html></html>\n").unwrap();
        let bad_md = tmp.join("docs").join("bad.md");
        fs::write(&bad_md, "# Bad\n\nRun python3 scripts/tdq_state.py next now.\n").unwrap();
        fs::write(
            tmp.join("docs").join("architecture").join("manifest.json"),
            serde_json::json!({
                "schema_version": 1,
                "evidence_kind": "working-tree",
                "document_path": "docs/bad.md",
                "document_digest": "0".repeat(64),
                "candidate_path": "docs/architecture/master.candidate.json",
                "candidate_digest": "0".repeat(64),
                "artifact_path": "docs/architecture/index.html",
                "artifact_digest": "0".repeat(64),
                "source_files": {"src/app.py": "d".repeat(64)}
            })
            .to_string(),
        )
        .unwrap();

        let skip_plan = step_archify(&tmp, Some("plan"), std::slice::from_ref(&bad_md));
        assert_eq!(skip_plan.status, "skip");
        let skip_spec = step_archify(&tmp, Some("spec"), std::slice::from_ref(&bad_md));
        assert_eq!(skip_spec.status, "skip");
        let stale_code = step_archify(&tmp, Some("plan"), std::slice::from_ref(&code));
        assert_eq!(stale_code.status, "stale");
        let stale_report = step_archify(&tmp, Some("report"), std::slice::from_ref(&bad_md));
        assert_eq!(stale_report.status, "stale");

        let rc = run_finish_cmd(
            &[
                "--files".into(),
                bad_md.to_string_lossy().into_owned(),
                "--phase".into(),
                "spec".into(),
                "--skip-lint".into(),
                "--no-start".into(),
            ],
            &tmp,
        );
        assert_eq!(rc, 0);
        let _ = fs::remove_dir_all(&tmp);
    }
}
