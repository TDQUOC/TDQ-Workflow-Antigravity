//! Rust CLI implementation for unified end-of-turn `tdq finish` (`tdq_finish.py`).

use crate::cli::{
    archify_status, doc_cmd, doc_lint_cmd, memory_cmd, passthrough, resolve_cli_cwd, scanners,
    state_cmd, timing_cmd, DELEGATE_EXIT,
};
use crate::lock::{acquire_sidecar_lock, atomic_write_file};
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
    bo_qua_archify: Option<String>,
}

fn help_text() -> &'static str {
    "usage: tdq finish [-h] [--phase PHASE] [--log SUMMARY] [--bo-qua-archify REASON]\n\
     \x20                 [--files [FILES ...]] [--dry-run] [--verbose] [--skip-lint]\n\
     \x20                 [--pre-qc] [--json] [--urls] [--no-urls] [--no-start]\n\n\
     End-of-turn bookkeeping: token lock -> lint -> working log -> phase -> timing -> memory -> archify -> graphify."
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

fn take_bo_qua_archify(args: &[String], idx: &mut usize) -> Result<Option<String>, i32> {
    let cur = args[*idx].as_str();
    let val = if cur == "--bo-qua-archify" {
        let Some(next) = args.get(*idx + 1) else {
            eprintln!("error: --bo-qua-archify requires a non-empty reason");
            return Err(EXIT_SYNTAX);
        };
        if next == "--ly-do" {
            let Some(reason) = args.get(*idx + 2) else {
                eprintln!("error: --bo-qua-archify --ly-do requires a non-empty reason");
                return Err(EXIT_SYNTAX);
            };
            *idx += 3;
            reason.trim().to_string()
        } else {
            *idx += 2;
            next.trim().to_string()
        }
    } else if let Some(rest) = cur.strip_prefix("--bo-qua-archify=") {
        *idx += 1;
        rest.trim().to_string()
    } else {
        return Ok(None);
    };
    if val.is_empty() || val.starts_with("--") {
        eprintln!("error: --bo-qua-archify requires a non-empty reason");
        return Err(EXIT_SYNTAX);
    }
    Ok(Some(val))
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
        else if let Some(v) = take_bo_qua_archify(args, &mut i)? { parsed.bo_qua_archify = Some(v); }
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

fn run_cmd_bounded(cmd: Command, timeout: Duration) -> Result<crate::anti_hang::CommandOutput, String> {
    crate::anti_hang::run_command_with_timeout_pgid(
        cmd,
        timeout,
        Duration::from_millis(crate::anti_hang::DEFAULT_KILL_GRACE_MS),
    )
}

fn changed_files_from_git(project: &Path) -> Vec<PathBuf> {
    let mut cmd = Command::new("git");
    cmd.args(["-c", "core.quotepath=false", "status", "--porcelain", "-z"])
        .current_dir(project);
    #[cfg(windows)]
    cmd.creation_flags(CREATE_NO_WINDOW);
    let Ok(out) = run_cmd_bounded(cmd, Duration::from_secs(30)) else {
        return Vec::new();
    };
    if out.timed_out || out.exit_code != 0 {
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

fn collect_bg_task_status(project: &Path, bg_elapsed_secs: f64) -> Value {
    let canon = crate::storage::runtime_dir_path(project).join("doc-server.json");
    let legacy = project.join(".tdq-runtime").join("doc-server.json");
    let doc_running = fs::read_to_string(&canon)
        .or_else(|_| fs::read_to_string(&legacy))
        .ok()
        .and_then(|raw| serde_json::from_str::<Value>(&raw).ok())
        .and_then(|v| v.get("pid").and_then(Value::as_u64))
        .is_some();
    let wt_count = fs::read_dir(project.join(".tdq-worktrees"))
        .ok()
        .into_iter()
        .flatten()
        .flatten()
        .filter(|e| e.path().is_dir())
        .count();
    json!({
        "doc_server_running": doc_running,
        "active_worktrees": wt_count,
        "elapsed_seconds": (bg_elapsed_secs * 1000.0).round() / 1000.0,
        "recorded_at": now_iso_utc(),
    })
}

fn resolve_start_head_sha(project: &Path, state: &Value, slug: &str) -> String {
    let meta_path = crate::storage::runtime_dir_path(project).join(format!("timing-meta-{}.json", slug));
    if let Ok(raw) = fs::read_to_string(&meta_path) {
        if let Ok(v) = serde_json::from_str::<Value>(&raw) {
            if let Some(sha) = v.get("start_head_sha").and_then(Value::as_str).map(str::trim).filter(|s| !s.is_empty()) {
                return sha.to_string();
            }
        }
    }
    if let Some(base) = state.get("nhanh_goc").and_then(Value::as_str).map(str::trim).filter(|s| !s.is_empty() && !s.starts_with('-')) {
        let mut cmd = Command::new("git");
        cmd.args(["rev-parse", "--verify", &format!("{}^{{commit}}", base)]).current_dir(project);
        if let Ok(out) = run_cmd_bounded(cmd, Duration::from_secs(10)) {
            if !out.timed_out && out.exit_code == 0 {
                let s = String::from_utf8_lossy(&out.stdout).trim().to_string();
                if !s.is_empty() { return s; }
            }
        }
    }
    crate::storage::read_git_head(project)
}

fn enrich_md_to_code_with_start_sha(project: &Path, state: &Value, so_lieu: &mut Value) {
    let slug = so_lieu.get("slug").and_then(Value::as_str).unwrap_or("").to_string();
    let sha = if project.join(".git").exists() { resolve_start_head_sha(project, state, &slug) } else { String::new() };
    let Some(md) = so_lieu.get_mut("md_to_code").and_then(Value::as_object_mut) else { return };
    if !sha.is_empty() {
        md.insert("start_head_sha".to_string(), json!(sha));
    }
    let changed = md.get("changed_code_lines").and_then(Value::as_u64).unwrap_or(0);
    if changed == 0 && !sha.is_empty() && sha != crate::storage::read_git_head(project) {
        let mut cmd = Command::new("git");
        cmd.args(["-c", "core.quotePath=false", "diff", "--numstat", &sha, "HEAD"]).current_dir(project);
        if let Ok(out) = run_cmd_bounded(cmd, Duration::from_secs(10)) {
            if !out.timed_out && out.exit_code == 0 {
                let sum = sum_numstat_code_only(&String::from_utf8_lossy(&out.stdout));
                if sum > 0 {
                    let sp = md.get("spec_lines").and_then(Value::as_u64).unwrap_or(0);
                    let pl = md.get("plan_lines").and_then(Value::as_u64).unwrap_or(0);
                    let ratio = ((sp + pl) as f64 / sum as f64 * 100.0).round() / 100.0;
                    md.insert("changed_code_lines".to_string(), json!(sum));
                    md.insert("ratio".to_string(), json!(ratio));
                    md.insert("bloat_warning".to_string(), json!(ratio > 2.5));
                }
            }
        }
    }
}

fn sum_numstat_code_only(raw: &str) -> u64 {
    raw.lines()
        .filter_map(|line| {
            let mut p = line.splitn(3, '\t');
            let (a, d, path) = (p.next()?, p.next()?, p.next()?);
            let ext = Path::new(path.trim()).extension().and_then(|e| e.to_str()).unwrap_or("").to_ascii_lowercase();
            CODE_EXTS.contains(&ext.as_str()).then(|| a.parse::<u64>().unwrap_or(0) + d.parse::<u64>().unwrap_or(0))
        })
        .sum()
}

fn clamp_idle_leak_and_bg(so_lieu: &mut Value, phase: &str, bg_status: Value, bg_secs: f64) {
    if phase == "idle" {
        if let Some(arr) = so_lieu.get_mut("phases").and_then(Value::as_array_mut) {
            if arr.last().and_then(|r| r.get("phase")).and_then(Value::as_str) == Some("idle") {
                arr.pop();
                let sum_wall: f64 = arr.iter().filter_map(|r| r.get("treo_tuong_giay").and_then(Value::as_f64)).sum();
                so_lieu["treo_tuong_giay"] = json!((sum_wall * 1_000_000.0).round() / 1_000_000.0);
            }
        }
    }
    so_lieu["background_task_status"] = bg_status;
    if let Some(bg) = so_lieu.get_mut("metrics").and_then(|m| m.get_mut("background_job_seconds")).and_then(Value::as_object_mut) {
        if bg.get("seconds").is_none_or(Value::is_null) {
            bg.insert("seconds".to_string(), json!((bg_secs * 1000.0).round() / 1000.0));
            bg.insert("quality".to_string(), json!("measured"));
            bg.insert("reason".to_string(), json!("finish_bg_lifecycle_status"));
        }
    }
}

fn upsert_timing_jsonl_atomic(project: &Path, so_lieu: &Value) -> Result<(), String> {
    let path = project.join("docs").join("tdq").join("timing.jsonl");
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    }
    let _guard = acquire_sidecar_lock(&path, Duration::from_secs(5))?;
    let slug = so_lieu.get("slug").and_then(Value::as_str).unwrap_or("");
    let started_at = so_lieu.get("started_at");
    let encoded = serde_json::to_string(so_lieu).map_err(|e| e.to_string())?;
    let mut lines: Vec<String> = Vec::new();
    let mut replaced = false;
    if path.exists() {
        let raw = fs::read_to_string(&path).map_err(|e| e.to_string())?;
        for ln in raw.lines().map(str::trim).filter(|l| !l.is_empty()) {
            let same = serde_json::from_str::<Value>(ln).ok().is_some_and(|v| {
                v.get("slug").and_then(Value::as_str) == Some(slug) && v.get("started_at") == started_at
            });
            if same {
                if !replaced {
                    lines.push(encoded.clone());
                    replaced = true;
                }
            } else {
                lines.push(ln.to_string());
            }
        }
    }
    if !replaced {
        lines.push(encoded);
    }
    atomic_write_file(&path, format!("{}\n", lines.join("\n")).as_bytes()).map_err(|e| e.to_string())
}

fn pop_matching_timing_line(path: &Path, slug: &str, started_at: &Value) -> Result<(), String> {
    if !path.exists() {
        return Ok(());
    }
    let raw = fs::read_to_string(path).map_err(|e| e.to_string())?;
    let kept: Vec<&str> = raw
        .lines()
        .map(str::trim)
        .filter(|l| !l.is_empty())
        .filter(|ln| {
            serde_json::from_str::<Value>(ln).ok().is_none_or(|v| {
                !(v.get("slug").and_then(Value::as_str) == Some(slug) && v.get("started_at") == Some(started_at))
            })
        })
        .collect();
    let body = if kept.is_empty() { String::new() } else { format!("{}\n", kept.join("\n")) };
    atomic_write_file(path, body.as_bytes()).map_err(|e| e.to_string())
}

fn read_matching_timing_row(path: &Path, slug: &str, started_at: &Value) -> Result<Option<Value>, String> {
    let raw = fs::read_to_string(path).map_err(|e| e.to_string())?;
    let found = raw.lines().rev().map(str::trim).filter(|l| !l.is_empty()).find_map(|ln| {
        let v: Value = serde_json::from_str(ln).ok()?;
        (v.get("slug").and_then(Value::as_str) == Some(slug) && v.get("started_at") == Some(started_at)).then_some(v)
    });
    Ok(found)
}

fn step_timing(project: &Path, phase: Option<&str>, started_at_wall: Instant) -> Step {
    let Some(ph @ ("report" | "idle")) = phase else {
        return Step::new("timing", "skip", "books close only on report/idle");
    };
    let state_val = fs::read_to_string(project.join("docs/tdq/state.json"))
        .ok()
        .and_then(|r| serde_json::from_str::<Value>(&r).ok())
        .unwrap_or_else(|| json!({}));
    let slug = state_val.get("active_request").and_then(Value::as_str).map(str::trim).unwrap_or("");
    if slug.is_empty() {
        return Step::new("timing", "skip", "no active request");
    }
    let started_val = state_val.get("started_at").cloned().unwrap_or(Value::Null);
    let t_path = project.join("docs").join("tdq").join("timing.jsonl");
    if let Err(e) = pop_matching_timing_line(&t_path, slug, &started_val) {
        return Step::new("timing", "fail", truncate_chars(&e, 120));
    }
    let root_s = project.to_string_lossy().into_owned();
    let (rc, out, err) = capture_stdio(|| {
        timing_cmd::run_timing_cmd(&["close".into(), "--project".into(), root_s.clone()], project)
    });
    if rc != 0 {
        return Step::new("timing", "fail", first_nonempty_line(&err, &out, &format!("exit {}", rc)));
    }
    let mut so_lieu = match read_matching_timing_row(&t_path, slug, &started_val) {
        Ok(Some(v)) => v,
        Ok(None) => return Step::new("timing", "fail", "timing row missing after close"),
        Err(e) => return Step::new("timing", "fail", truncate_chars(&e, 120)),
    };
    let bg_secs = started_at_wall.elapsed().as_secs_f64();
    let bg_status = collect_bg_task_status(project, bg_secs);
    clamp_idle_leak_and_bg(&mut so_lieu, ph, bg_status, bg_secs);
    enrich_md_to_code_with_start_sha(project, &state_val, &mut so_lieu);
    match upsert_timing_jsonl_atomic(project, &so_lieu) {
        Ok(()) => Step::new("timing", "ok", "timing.jsonl written"),
        Err(e) => Step::new("timing", "fail", truncate_chars(&e, 120)),
    }
}

fn step_phase(project: &Path, phase: Option<&str>, bo_qua_archify: Option<&str>) -> Step {
    let Some(ph) = phase.filter(|s| !s.is_empty()) else {
        return Step::new("phase", "skip", "no --phase");
    };
    let root_s = project.to_string_lossy().into_owned();
    let mut cmd_args = vec!["--cwd".into(), root_s, "set".into(), format!("phase={}", ph)];
    if let Some(reason) = bo_qua_archify {
        if ph != "idle" {
            return Step::new("phase", "fail", "--bo-qua-archify on `finish` requires `--phase idle`.");
        }
        cmd_args.push("--bo-qua-archify".into());
        cmd_args.push(reason.to_string());
    }
    let (rc, out, err) = capture_stdio(|| state_cmd::run_state_cmd(&cmd_args, project));
    if rc != 0 {
        return Step::new("phase", "fail", first_nonempty_line(&err, &out, &format!("exit {}", rc)));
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
    let cfg = memory_cmd::load_memory_config(project);
    cfg.enabled && cfg.auto_harvest_on_finish
}

fn spawn_memory_harvest(script_path: &Path, project: &Path, slug: &str) -> Result<usize, String> {
    let script_dir = script_path.parent().ok_or_else(|| "missing script parent".to_string())?;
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
        let out = match run_cmd_bounded(cmd, Duration::from_secs(30)) {
            Ok(o) => o,
            Err(_) => continue,
        };
        if !out.timed_out && out.exit_code == 0 {
            let parsed: Value = serde_json::from_slice(&out.stdout).map_err(|e| e.to_string())?;
            return Ok(parsed.get("harvested").and_then(|v| v.as_u64()).unwrap_or(0) as usize);
        }
        return Err(first_nonempty_line(
            &String::from_utf8_lossy(&out.stderr),
            &String::from_utf8_lossy(&out.stdout),
            if out.timed_out { "harvest timeout" } else { "harvest failed" },
        ));
    }
    Err("python runner unavailable".to_string())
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
        Ok(n) if n > 0 => Step::new("memory", "ok", format!("harvested {} item(s)", n)),
        Ok(_) => Step::new("memory", "skip", "no settled items"),
        Err(err) => Step::new("memory", "fail", truncate_chars(&err, 120)),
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

fn check_report_manifest_archify(project: &Path) -> Option<Step> {
    let state_val: Value = fs::read_to_string(project.join("docs/tdq/state.json"))
        .ok()
        .and_then(|r| serde_json::from_str(&r).ok())
        .unwrap_or_else(|| json!({}));
    let slug = state_val.get("active_request").and_then(Value::as_str).map(str::trim).unwrap_or("");
    let man_rel = if !slug.is_empty() {
        format!("docs/tdq/reports/{}.manifest.json", slug)
    } else {
        let rep_dir = project.join("docs/tdq/reports");
        fs::read_dir(&rep_dir).ok()?.flatten()
            .map(|e| e.path())
            .find(|p| p.file_name().and_then(|n| n.to_str()).is_some_and(|n| n.ends_with(".manifest.json")))?
            .strip_prefix(project).ok()?.to_string_lossy().replace('\\', "/")
    };
    if !project.join(&man_rel).is_file() {
        return None;
    }
    let stem = man_rel.strip_suffix(".manifest.json").unwrap_or(&man_rel);
    let doc_rel = format!("{}.md", stem);
    let (status, reasons) = state_cmd::verify_archify_gate_result(project, &doc_rel, &man_rel);
    let detail = reasons.first().map(String::as_str).unwrap_or("report manifest check");
    Some(match status.as_str() {
        "current" => Step::new("archify", "ok", "current"),
        "stale" => Step::new("archify", "stale", truncate_chars(detail, 120)),
        _ => Step::new("archify", "fail", truncate_chars(detail, 120)),
    })
}

fn step_archify(project: &Path, phase: Option<&str>, files: &[PathBuf]) -> Step {
    if let Some(ph @ ("spec" | "plan")) = phase {
        if !has_code_or_master_file(project, files) {
            return Step::new("archify", "skip", format!("phase {} without code/master changes", ph));
        }
    }
    let report_step = if matches!(phase, Some("report" | "idle")) { check_report_manifest_archify(project) } else { None };
    if !project.join("docs").join("architecture").join("manifest.json").is_file() {
        return report_step.unwrap_or_else(|| Step::new("archify", "skip", "no manifest"));
    }
    let root_s = project.to_string_lossy().into_owned();
    let (rc, out, err) = capture_stdio(|| {
        archify_status::verify_archify_docs(project, &["status".into(), "--project".into(), root_s.clone(), "--json".into()])
    });
    if rc == DELEGATE_EXIT {
        return Step::new("archify", "fail", "archify status delegated (exit 20)");
    }
    let master_step = serde_json::from_str::<Value>(out.trim()).ok()
        .and_then(|v| v.as_object().map(|obj| step_archify_from_obj(project, obj, phase)))
        .unwrap_or_else(|| {
            let status_val = if rc == 0 { "current" } else { "stale" };
            let reasons = if rc == 0 { Vec::new() } else { vec![first_nonempty_line(&err, &out, "source or revision changed")] };
            write_archify_status_file(project, status_val, &reasons);
            if rc == 0 { Step::new("archify", "ok", "current") } else { Step::new("archify", "stale", "refresh needed: source or revision changed") }
        });
    match (master_step.status, report_step) {
        ("fail", _) => master_step,
        (_, Some(rep)) if rep.status == "fail" || (rep.status == "stale" && master_step.status != "fail") => rep,
        _ => master_step,
    }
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
    cmd.args(["extract", ".", "--code-only"]).current_dir(project);
    #[cfg(windows)]
    cmd.creation_flags(CREATE_NO_WINDOW);
    match run_cmd_bounded(cmd, GRAPHIFY_TIMEOUT) {
        Ok(out) if out.timed_out => Step::new("graphify", "fail", "over 300s"),
        Ok(out) if out.exit_code == 0 => Step::new("graphify", "ok", ""),
        Ok(out) => {
            let combined = format!("{}\n{}", String::from_utf8_lossy(&out.stdout), String::from_utf8_lossy(&out.stderr));
            let last = combined.lines().rev().map(str::trim).find(|l| !l.is_empty()).unwrap_or("unknown error");
            Step::new("graphify", "fail", truncate_chars(last, 120))
        }
        Err(exc) => Step::new("graphify", "fail", truncate_chars(&exc, 120)),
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
        match run_cmd_bounded(cmd, Duration::from_secs(15)) {
            Ok(o) => {
                return Some((
                    if o.timed_out { 1 } else { o.exit_code },
                    String::from_utf8_lossy(&o.stdout).into_owned(),
                    String::from_utf8_lossy(&o.stderr).into_owned(),
                ));
            }
            Err(_) => continue,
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
            if res.0 == 0 {
                return res;
            }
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

struct FinishSnapshot {
    entries: Vec<(PathBuf, Option<Vec<u8>>)>,
}

fn capture_finish_snapshot(project: &Path) -> FinishSnapshot {
    let paths = [
        project.join("docs/tdq/state.json"),
        project.join("docs/tdq/STATE.md"),
        project.join("docs/tdq/timing.jsonl"),
        project.join("docs/tdq/memory/project-memory.json"),
    ];
    let entries = paths
        .into_iter()
        .map(|p| {
            let bytes = fs::read(&p).ok();
            (p, bytes)
        })
        .collect();
    FinishSnapshot { entries }
}

fn restore_finish_snapshot(snap: &FinishSnapshot) {
    let state_guard = snap
        .entries
        .first()
        .and_then(|(p, _)| crate::lock::acquire_sidecar_lock(p, Duration::from_secs(5)).ok());
    for (p, bytes_opt) in &snap.entries {
        match bytes_opt {
            Some(bytes) => {
                let _ = atomic_write_file(p, bytes);
            }
            None => {
                if p.exists() {
                    let _ = fs::remove_file(p);
                }
            }
        }
    }
    drop(state_guard);
}

fn run_transactional_phase_timing_memory(
    project: &Path,
    phase_opt: Option<&str>,
    bo_qua_archify: Option<&str>,
    started: Instant,
) -> [Step; 3] {
    let snap = capture_finish_snapshot(project);
    let s_phase = step_phase(project, phase_opt, bo_qua_archify);
    if s_phase.status == "fail" {
        restore_finish_snapshot(&snap);
        return [
            s_phase,
            Step::new("timing", "skip", "rolled back: phase failed"),
            Step::new("memory", "skip", "rolled back: phase failed"),
        ];
    }
    let s_timing = step_timing(project, phase_opt, started);
    if s_timing.status == "fail" {
        restore_finish_snapshot(&snap);
        finish_log("atomic rollback restored state.json after timing failed");
        return [s_phase, s_timing, Step::new("memory", "skip", "rolled back: timing failed")];
    }
    let s_memory = step_memory(project, phase_opt);
    if s_memory.status == "fail" {
        restore_finish_snapshot(&snap);
        finish_log("atomic rollback restored state.json after memory failed");
    }
    [s_phase, s_timing, s_memory]
}

fn execute_finish_pipeline(
    project: &Path,
    files: &[PathBuf],
    parsed: &FinishArgs,
    summary_opt: Option<&str>,
    phase_opt: Option<&str>,
) -> i32 {
    let started = Instant::now();
    finish_log(&format!("start · project={} · {} file(s) changed", project.display(), files.len()));
    let stamp = local_timestamp();
    let s_token = step_khoa_token(project, files);
    let s_lint = step_lint(project, files, parsed.skip_lint);
    let s_worklog = step_worklog(project, summary_opt, &stamp);
    let [s_phase, s_timing, s_memory] = run_transactional_phase_timing_memory(
        project, phase_opt, parsed.bo_qua_archify.as_deref(), started,
    );
    let s_arch = if parsed.bo_qua_archify.is_some() && matches!(phase_opt, Some("report" | "idle")) {
        Step::new("archify", "skip", "waived via --bo-qua-archify")
    } else {
        step_archify(project, phase_opt, files)
    };
    let s_graph = step_graphify(project, files);
    let steps = vec![s_token, s_lint, s_worklog, s_phase, s_timing, s_memory, s_arch, s_graph];
    report_finish_steps(project, files, parsed, &steps)
}

fn report_finish_steps(project: &Path, files: &[PathBuf], parsed: &FinishArgs, steps: &[Step]) -> i32 {
    for s in steps {
        let detail = if s.detail.is_empty() { String::new() } else { format!(" ({})", s.detail) };
        finish_log(&format!("{} → {}{}", s.name, s.status, detail));
    }
    let failed: Vec<&Step> = steps.iter().filter(|s| s.status == "fail").collect();
    let stale: Vec<&Step> = steps.iter().filter(|s| s.status == "stale").collect();
    println!("{}", summarize(steps));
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
            let mut cmd = Command::new("python3");
            cmd.arg("-B").arg(script).args(&targets).current_dir(project);
            if let Ok(o) = run_cmd_bounded(cmd, Duration::from_secs(30)) {
                if !o.timed_out && o.exit_code == 0 {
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

    #[test]
    fn test_finish_atomic_rollback_and_timing_report_idle_bg_and_start_sha() {
        let tmp = mk_tmp("atomic_rb");
        let slug = "2026-10-15-1000-fin";
        assert_eq!(state_cmd::run_state_cmd(&["init".into(), slug.into(), "full".into(), "--kind".into(), "investigate".into()], &tmp), 0);
        fs::create_dir_all(tmp.join("docs/tdq/qc")).unwrap();
        fs::write(tmp.join(format!("docs/tdq/qc/{}.md", slug)), "# QC\nPASS\n").unwrap();
        let before_bytes = fs::read(tmp.join("docs/tdq/state.json")).unwrap();

        // 1. Fail on step_timing (make timing.jsonl a directory) after step_phase succeeded -> rolls back state.json!
        fs::create_dir_all(tmp.join("docs/tdq/timing.jsonl")).unwrap();
        let rc_fail_timing = run_finish_cmd(&["--phase".into(), "report".into(), "--skip-lint".into(), "--no-start".into(), "--files".into()], &tmp);
        assert_eq!(rc_fail_timing, 1);
        assert_eq!(fs::read(tmp.join("docs/tdq/state.json")).unwrap(), before_bytes, "state.json must roll back cleanly");
        fs::remove_dir(tmp.join("docs/tdq/timing.jsonl")).unwrap();

        // 2. Real finish --phase report closes timing with bg_task_status & non-null background_job_seconds
        let rc_rep = run_finish_cmd(&["--phase".into(), "report".into(), "--skip-lint".into(), "--no-start".into(), "--files".into()], &tmp);
        assert_eq!(rc_rep, 0);
        let lines_rep: Vec<Value> = fs::read_to_string(tmp.join("docs/tdq/timing.jsonl")).unwrap()
            .lines().filter(|l| !l.trim().is_empty()).map(|l| serde_json::from_str(l).unwrap()).collect();
        assert_eq!(lines_rep.len(), 1);
        assert_eq!(lines_rep[0]["current_phase"], json!("report"));
        assert!(lines_rep[0]["metrics"]["background_job_seconds"]["seconds"].is_number());
        assert!(lines_rep[0]["background_task_status"].is_object());

        // 3. Real finish --phase idle updates single timing row atomically & suppresses idle leak
        let rc_idle = run_finish_cmd(&["--phase".into(), "idle".into(), "--bo-qua-archify".into(), "unit waiver".into(), "--skip-lint".into(), "--no-start".into(), "--files".into()], &tmp);
        assert_eq!(rc_idle, 0);
        let lines_idle: Vec<Value> = fs::read_to_string(tmp.join("docs/tdq/timing.jsonl")).unwrap()
            .lines().filter(|l| !l.trim().is_empty()).map(|l| serde_json::from_str(l).unwrap()).collect();
        assert_eq!(lines_idle.len(), 1);
        assert_eq!(lines_idle[0]["current_phase"], json!("idle"));
        let phases = lines_idle[0]["phases"].as_array().unwrap();
        assert!(phases.iter().all(|p| p["phase"] != json!("idle")));

        // 4. Unified step_archify checks docs/tdq/reports/<slug>.manifest.json and docs/tdq/config.json disables memory harvest
        fs::write(tmp.join("docs/tdq/config.json"), r#"{"memory":{"enabled":false,"auto_harvest_on_finish":false}}"#).unwrap();
        assert!(!memory_harvest_enabled(&tmp));
        fs::create_dir_all(tmp.join("docs/tdq/reports")).unwrap();
        fs::write(tmp.join(format!("docs/tdq/reports/{}.md", slug)), "# Rep\n").unwrap();
        fs::write(tmp.join(format!("docs/tdq/reports/{}.manifest.json", slug)), r#"{"schema_version":1,"document_path":"docs/tdq/reports/2026-10-15-1000-fin.md","document_digest":"0000"}"#).unwrap();
        let st_rep = step_archify(&tmp, Some("report"), &[]);
        assert_ne!(st_rep.status, "skip");
        let _ = fs::remove_dir_all(&tmp);
    }
}
