//! Anti-hang primitives: bounded stdin/TTY reads (L1), timeout + PGID/Job kills (L2-L3), and OTel JSONL telemetry.

use crate::storage::{append_jsonl_record, now_iso_utc, runtime_dir_path};
use serde::Serialize;
use std::env;
use std::fmt;
use std::io::{self, IsTerminal, Read};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::mpsc::{self, Receiver, RecvTimeoutError};
use std::thread;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

#[cfg(unix)]
use std::os::unix::process::CommandExt;
#[cfg(windows)]
use std::os::windows::io::AsRawHandle;
#[cfg(windows)]
use std::os::windows::process::CommandExt;

pub const MAX_STDIN_BYTES: usize = 4 * 1024 * 1024;
pub const DEFAULT_STDIN_TIMEOUT_MS: u64 = 500;
pub const EXIT_STDIN_TIMEOUT: i32 = 124;
pub const DEFAULT_KILL_GRACE_MS: u64 = 300;
#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

/// Errors returned when bounded stdin reading fails closed.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum StdinReadError {
    Terminal,
    Timeout,
    TooLarge,
    Io(String),
}

impl fmt::Display for StdinReadError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Terminal => write!(f, "stdin is an interactive terminal"),
            Self::Timeout => write!(f, "timed out reading stdin"),
            Self::TooLarge => write!(f, "stdin exceeded maximum byte cap"),
            Self::Io(e) => write!(f, "stdin I/O error: {}", e),
        }
    }
}

/// Result of bounded stdin reading including whether fail-open fallback triggered.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StdinOutcome {
    pub bytes: Vec<u8>,
    pub fell_back_empty: bool,
}

/// Return true unless `TDQ_LOG=0` disables stderr diagnostics.
pub fn log_enabled() -> bool {
    env::var("TDQ_LOG").as_deref() != Ok("0")
}

/// Resolve positive bounded timeout from optional `_MS` / `_SEC` env var names.
pub fn resolve_timeout_from_env(
    ms_var: Option<&str>,
    sec_var: Option<&str>,
    default_dur: Duration,
) -> Duration {
    if let Some(key) = ms_var {
        if let Some(ms) = env::var(key).ok().and_then(|v| v.trim().parse::<u64>().ok()).filter(|&n| n > 0) {
            return Duration::from_millis(ms);
        }
    }
    if let Some(key) = sec_var {
        if let Some(sec) = env::var(key).ok().and_then(|v| v.trim().parse::<u64>().ok()).filter(|&n| n > 0) {
            return Duration::from_secs(sec);
        }
    }
    default_dur
}

/// Emit an ISO-8601 stderr diagnostic line unless `TDQ_LOG=0`.
pub fn warn_log(component: &str, msg: &str) {
    if log_enabled() {
        eprintln!("[{}] tdq-dispatch {}: {}", now_iso_utc(), component, msg);
    }
}

fn spawn_bounded_reader<R: Read + Send + 'static>(
    mut reader: R,
    cap: usize,
) -> Receiver<Result<Vec<u8>, String>> {
    let (tx, rx) = mpsc::sync_channel(1);
    thread::spawn(move || {
        let mut buf = Vec::new();
        let mut chunk = [0u8; 8192];
        loop {
            match reader.read(&mut chunk) {
                Ok(0) => {
                    let _ = tx.send(Ok(buf));
                    return;
                }
                Ok(n) => {
                    let remain = cap.saturating_add(1).saturating_sub(buf.len());
                    buf.extend_from_slice(&chunk[..n.min(remain)]);
                    if buf.len() > cap {
                        let _ = tx.send(Ok(buf));
                        return;
                    }
                }
                Err(e) => {
                    let _ = tx.send(Err(e.to_string()));
                    return;
                }
            }
        }
    });
    rx
}

fn fail_open_or_err(
    fail_open_empty: bool,
    err: StdinReadError,
    label: &str,
) -> Result<StdinOutcome, StdinReadError> {
    warn_log(label, &format!("{} (fail_open={})", err, fail_open_empty));
    if fail_open_empty {
        Ok(StdinOutcome {
            bytes: b"{}".to_vec(),
            fell_back_empty: true,
        })
    } else {
        Err(err)
    }
}

/// Read at most `max_bytes` (clamped <= 4 MB) within `timeout_ms` from `reader`.
pub fn read_bounded_from_reader<R: Read + Send + 'static>(
    reader: R,
    max_bytes: usize,
    timeout_ms: u64,
    fail_open_empty: bool,
    label: &str,
) -> Result<StdinOutcome, StdinReadError> {
    let cap = max_bytes.min(MAX_STDIN_BYTES);
    let rx = spawn_bounded_reader(reader, cap);
    let deadline = Duration::from_millis(timeout_ms.max(1));
    match rx.recv_timeout(deadline) {
        Ok(Ok(buf)) if buf.len() > cap => {
            fail_open_or_err(fail_open_empty, StdinReadError::TooLarge, label)
        }
        Ok(Ok(buf)) => Ok(StdinOutcome {
            bytes: buf,
            fell_back_empty: false,
        }),
        Ok(Err(msg)) => fail_open_or_err(fail_open_empty, StdinReadError::Io(msg), label),
        Err(RecvTimeoutError::Timeout | RecvTimeoutError::Disconnected) => {
            fail_open_or_err(fail_open_empty, StdinReadError::Timeout, label)
        }
    }
}

/// Read stdin bounded by TTY check, byte cap (<= 4 MB), and deadline (`recv_timeout`).
pub fn read_stdin_outcome(
    max_bytes: usize,
    timeout_ms: u64,
    fail_open_empty: bool,
) -> Result<StdinOutcome, StdinReadError> {
    if io::stdin().is_terminal() {
        return fail_open_or_err(fail_open_empty, StdinReadError::Terminal, "stdin");
    }
    read_bounded_from_reader(io::stdin(), max_bytes, timeout_ms, fail_open_empty, "stdin")
}

/// Read stdin bounded by TTY check, `<= 4 MB` cap, and `timeout_ms` deadline.
pub fn read_stdin_bounded(
    max_bytes: usize,
    timeout_ms: u64,
    fail_open_empty: bool,
) -> Result<Vec<u8>, StdinReadError> {
    read_stdin_outcome(max_bytes, timeout_ms, fail_open_empty).map(|o| o.bytes)
}

/// Outcome returned by `run_command_with_timeout_pgid` and passthrough runner.
#[derive(Debug, Clone)]
pub struct CommandOutput {
    pub exit_code: i32,
    pub stdout: Vec<u8>,
    pub stderr: Vec<u8>,
    pub timed_out: bool,
    pub pgid_killed: bool,
    pub duration_ms: f64,
}

impl CommandOutput {
    /// Combine stdout followed by stderr into a single byte vector.
    pub fn combined_output(&self) -> Vec<u8> {
        let mut out = Vec::with_capacity(self.stdout.len() + self.stderr.len());
        out.extend_from_slice(&self.stdout);
        out.extend_from_slice(&self.stderr);
        out
    }
}

#[cfg(unix)]
extern "C" {
    fn kill(pid: i32, sig: i32) -> i32;
    fn killpg(pgrp: i32, sig: i32) -> i32;
}

#[cfg(unix)]
fn unix_errno() -> i32 {
    io::Error::last_os_error().raw_os_error().unwrap_or(0)
}

#[cfg(unix)]
fn unix_pid_or_pgid_alive(pid: i32, use_pgid: bool) -> bool {
    if pid <= 1 {
        return false;
    }
    let rc = unsafe { if use_pgid { killpg(pid, 0) } else { kill(pid, 0) } };
    rc == 0 || unix_errno() == 1 // EPERM means alive
}

#[cfg(unix)]
fn send_signal_tree(pid: i32, sig: i32) -> bool {
    if pid <= 1 || pid == std::process::id() as i32 {
        return false;
    }
    let pg_rc = unsafe { killpg(pid, sig) };
    let p_rc = unsafe { kill(pid, sig) };
    pg_rc == 0 || p_rc == 0
}

#[cfg(windows)]
mod win_job {
    use std::ffi::c_void;
    use std::mem::{size_of, zeroed};

    const JOB_OBJECT_EXTENDED_LIMIT_INFO: i32 = 9;
    const JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE: u32 = 0x2000;

    #[repr(C)]
    struct BasicLimitInfo {
        per_process_user_time: i64,
        per_job_user_time: i64,
        limit_flags: u32,
        min_ws: usize,
        max_ws: usize,
        active_limit: u32,
        affinity: usize,
        priority: u32,
        scheduling: u32,
    }

    #[repr(C)]
    struct IoCounters {
        vals: [u64; 6],
    }

    #[repr(C)]
    struct ExtendedLimitInfo {
        basic: BasicLimitInfo,
        io: IoCounters,
        proc_mem: usize,
        job_mem: usize,
        peak_proc_mem: usize,
        peak_job_mem: usize,
    }

    #[link(name = "kernel32")]
    extern "system" {
        fn CreateJobObjectW(attrs: *const c_void, name: *const u16) -> *mut c_void;
        fn SetInformationJobObject(h: *mut c_void, cls: i32, info: *const c_void, len: u32) -> i32;
        fn AssignProcessToJobObject(h: *mut c_void, proc_h: *mut c_void) -> i32;
        fn TerminateJobObject(h: *mut c_void, code: u32) -> i32;
        fn CloseHandle(h: *mut c_void) -> i32;
    }

    pub struct JobGuard(*mut c_void);

    impl JobGuard {
        pub fn assign(proc_handle: *mut c_void) -> Option<Self> {
            unsafe {
                let job = CreateJobObjectW(std::ptr::null(), std::ptr::null());
                if job.is_null() {
                    return None;
                }
                let mut info: ExtendedLimitInfo = zeroed();
                info.basic.limit_flags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
                let ok_set = SetInformationJobObject(
                    job,
                    JOB_OBJECT_EXTENDED_LIMIT_INFO,
                    (&info as *const ExtendedLimitInfo).cast(),
                    size_of::<ExtendedLimitInfo>() as u32,
                );
                let ok_assign = if ok_set != 0 {
                    AssignProcessToJobObject(job, proc_handle)
                } else {
                    0
                };
                if ok_assign == 0 {
                    CloseHandle(job);
                    return None;
                }
                Some(Self(job))
            }
        }

        pub fn terminate(&self) {
            unsafe {
                TerminateJobObject(self.0, 124);
            }
        }
    }

    impl Drop for JobGuard {
        fn drop(&mut self) {
            unsafe {
                CloseHandle(self.0);
            }
        }
    }
}

fn spawn_pipe_collector<R: Read + Send + 'static>(pipe: Option<R>) -> Receiver<Vec<u8>> {
    let (tx, rx) = mpsc::sync_channel(1);
    thread::spawn(move || {
        let mut buf = Vec::new();
        if let Some(mut r) = pipe {
            let _ = r.read_to_end(&mut buf);
        }
        let _ = tx.send(buf);
    });
    rx
}

fn collect_pipe(rx: Receiver<Vec<u8>>, timed_out: bool) -> Vec<u8> {
    let wait = if timed_out {
        Duration::from_millis(200)
    } else {
        Duration::from_millis(2000)
    };
    rx.recv_timeout(wait).unwrap_or_default()
}

fn next_run_token() -> String {
    static COUNTER: AtomicU64 = AtomicU64::new(1);
    let seq = COUNTER.fetch_add(1, Ordering::Relaxed);
    let nanos = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_nanos();
    format!("tdq-rs-{}-{}-{}", std::process::id(), seq, nanos)
}

#[cfg(unix)]
fn sweep_run_token_survivors(token: &str) {
    if token.is_empty() {
        return;
    }
    let needle = format!("TDQ_RUN_TOKEN={}", token);
    let my_pid = std::process::id() as i32;
    let Ok(out) = Command::new("ps")
        .args(["eww", "-axo", "pid,command"])
        .stdin(Stdio::null())
        .output()
    else {
        return;
    };
    let text = String::from_utf8_lossy(&out.stdout);
    for line in text.lines() {
        if !line.contains(&needle) {
            continue;
        }
        let Some(pid_s) = line.split_whitespace().next() else { continue };
        let Ok(pid) = pid_s.parse::<i32>() else { continue };
        if pid > 1 && pid != my_pid {
            let _ = send_signal_tree(pid, 9);
        }
    }
}

fn configure_child_isolation(cmd: &mut Command, capture: bool, run_token: Option<&str>) {
    cmd.stdin(Stdio::null());
    if capture {
        cmd.stdout(Stdio::piped()).stderr(Stdio::piped());
    } else {
        cmd.stdout(Stdio::inherit()).stderr(Stdio::inherit());
    }
    if let Some(tok) = run_token {
        cmd.env("TDQ_RUN_TOKEN", tok);
    }
    #[cfg(unix)]
    cmd.process_group(0);
    #[cfg(target_os = "linux")]
    unsafe {
        cmd.pre_exec(|| {
            extern "C" {
                fn prctl(option: i32, a2: usize, a3: usize, a4: usize, a5: usize) -> i32;
            }
            let _ = prctl(36, 1, 0, 0, 0); // PR_SET_CHILD_SUBREAPER
            Ok(())
        });
    }
    #[cfg(windows)]
    cmd.creation_flags(CREATE_NO_WINDOW);
}

#[cfg(unix)]
fn kill_child_tree(child: &mut Child, kill_grace: Duration) {
    let pid = child.id() as i32;
    let _ = send_signal_tree(pid, 15); // SIGTERM
    let grace_end = Instant::now() + kill_grace;
    let mut leader_reaped = false;
    while Instant::now() < grace_end {
        if !leader_reaped && matches!(child.try_wait(), Ok(Some(_))) {
            leader_reaped = true;
        }
        if leader_reaped && !unix_pid_or_pgid_alive(pid, true) {
            return;
        }
        thread::sleep(Duration::from_millis(10));
    }
    let _ = send_signal_tree(pid, 9); // SIGKILL
    let _ = child.kill();
    if !leader_reaped {
        let _ = child.wait();
    }
}

#[cfg(windows)]
fn kill_child_tree(child: &mut Child, job: Option<&win_job::JobGuard>, _grace: Duration) {
    if let Some(j) = job {
        j.terminate();
    }
    let _ = child.kill();
    let _ = child.wait();
}

fn wait_child_bounded(
    child: &mut Child,
    timeout: Duration,
    kill_grace: Duration,
    #[cfg(windows)] job: Option<&win_job::JobGuard>,
) -> Result<(i32, bool, bool), String> {
    let deadline = Instant::now() + timeout;
    loop {
        match child.try_wait() {
            Ok(Some(status)) => return Ok((status.code().unwrap_or(1), false, false)),
            Ok(None) if Instant::now() >= deadline => {
                #[cfg(unix)]
                kill_child_tree(child, kill_grace);
                #[cfg(windows)]
                kill_child_tree(child, job, kill_grace);
                return Ok((EXIT_STDIN_TIMEOUT, true, true));
            }
            Ok(None) => thread::sleep(Duration::from_millis(10)),
            Err(e) => return Err(format!("wait failed: {}", e)),
        }
    }
}

fn run_command_inner(
    mut cmd: Command,
    timeout: Duration,
    kill_grace: Duration,
    capture: bool,
) -> Result<CommandOutput, String> {
    let started = Instant::now();
    let is_ps = cmd.get_program().to_string_lossy().eq_ignore_ascii_case("ps");
    let run_token = (!is_ps).then(next_run_token);
    configure_child_isolation(&mut cmd, capture, run_token.as_deref());
    let mut child = cmd.spawn().map_err(|e| format!("spawn failed: {}", e))?;
    #[cfg(windows)]
    let job = win_job::JobGuard::assign(child.as_raw_handle().cast());
    let (out_rx, err_rx) = if capture {
        (
            Some(spawn_pipe_collector(child.stdout.take())),
            Some(spawn_pipe_collector(child.stderr.take())),
        )
    } else {
        (None, None)
    };
    #[cfg(unix)]
    let (exit_code, timed_out, pgid_killed) = wait_child_bounded(&mut child, timeout, kill_grace)?;
    #[cfg(unix)]
    if timed_out {
        if let Some(tok) = run_token.as_deref() {
            sweep_run_token_survivors(tok);
        }
    }
    #[cfg(windows)]
    let (exit_code, timed_out, pgid_killed) =
        wait_child_bounded(&mut child, timeout, kill_grace, job.as_ref())?;
    let stdout = out_rx.map(|rx| collect_pipe(rx, timed_out)).unwrap_or_default();
    let stderr = err_rx.map(|rx| collect_pipe(rx, timed_out)).unwrap_or_default();
    Ok(CommandOutput {
        exit_code,
        stdout,
        stderr,
        timed_out,
        pgid_killed,
        duration_ms: started.elapsed().as_secs_f64() * 1000.0,
    })
}

/// Run `cmd` with `Stdio::null()` stdin, isolated PGID/WinJob, bounded timeout, and tree kill.
pub fn run_command_with_timeout_pgid(
    cmd: Command,
    timeout: Duration,
    kill_grace: Duration,
) -> Result<CommandOutput, String> {
    run_command_inner(cmd, timeout, kill_grace, true)
}

/// Run `cmd` with inherited stdout/stderr, `Stdio::null()` stdin, bounded timeout, and tree kill.
pub fn run_command_inherited_with_timeout_pgid(
    cmd: Command,
    timeout: Duration,
    kill_grace: Duration,
) -> Result<CommandOutput, String> {
    run_command_inner(cmd, timeout, kill_grace, false)
}

/// Terminate an external process and its process group / tree safely.
pub fn terminate_process_tree(pid: u32, kill_grace: Duration) -> bool {
    if pid <= 1 || pid == std::process::id() {
        return false;
    }
    #[cfg(unix)]
    {
        let p = pid as i32;
        if !send_signal_tree(p, 15) {
            return false;
        }
        let end = Instant::now() + kill_grace;
        while Instant::now() < end {
            if !unix_pid_or_pgid_alive(p, true) && !unix_pid_or_pgid_alive(p, false) {
                return true;
            }
            thread::sleep(Duration::from_millis(10));
        }
        let _ = send_signal_tree(p, 9);
        true
    }
    #[cfg(windows)]
    {
        let _ = kill_grace;
        let mut c = Command::new("taskkill");
        c.args(["/PID", &pid.to_string(), "/T", "/F"]);
        run_command_with_timeout_pgid(c, Duration::from_secs(3), Duration::from_millis(200))
            .is_ok_and(|out| out.exit_code == 0)
    }
}

/// OTel-JSONL span record emitted outside the `PreToolUse` hotpath.
#[derive(Debug, Clone, Serialize)]
pub struct OtelSpanRecord {
    pub ts: String,
    pub span: String,
    pub duration_ms: f64,
    pub timeout_ms: u64,
    pub timed_out: bool,
    pub pgid_killed: bool,
    pub exit_code: i32,
}

/// Canonical OTel-JSONL span log path under `docs/tdq/.tdq-runtime/`.
pub fn otel_telemetry_path(workspace_root: &Path) -> PathBuf {
    runtime_dir_path(workspace_root).join("otel-spans.jsonl")
}

/// Append one OTel-JSONL span record to `path` safely (fail-open with `TDQ_LOG` guard).
pub fn record_otel_span_to(path: &Path, span: &OtelSpanRecord) {
    let Ok(val) = serde_json::to_value(span) else {
        return;
    };
    if let Err(err) = append_jsonl_record(path, &val) {
        warn_log("otel", &format!("failed writing span {}: {}", span.span, err));
    }
}

/// Append one OTel-JSONL span record when `docs/tdq` exists (never call on `PreToolUse` hotpath).
pub fn record_otel_span(workspace_root: &Path, span: &OtelSpanRecord) {
    if !workspace_root.join("docs").join("tdq").is_dir() {
        return;
    }
    record_otel_span_to(&otel_telemetry_path(workspace_root), span);
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;

    #[test]
    fn test_read_bounded_enforces_cap_and_timeout() {
        // 1. Valid payload within cap
        let ok = read_bounded_from_reader(std::io::Cursor::new(b"hello"), 1024, 200, false, "test")
            .unwrap();
        assert_eq!(ok.bytes, b"hello");
        assert!(!ok.fell_back_empty);

        // 2. Exceeds cap -> fail-closed
        let big = vec![b'a'; 64];
        let err = read_bounded_from_reader(std::io::Cursor::new(big), 32, 200, false, "test");
        assert_eq!(err, Err(StdinReadError::TooLarge));

        // 3. Blocking reader -> timeout fail-closed vs fail-open {}
        struct NeverReady;
        impl Read for NeverReady {
            fn read(&mut self, _buf: &mut [u8]) -> io::Result<usize> {
                thread::sleep(Duration::from_secs(5));
                Ok(0)
            }
        }
        let t0 = Instant::now();
        let closed = read_bounded_from_reader(NeverReady, 1024, 40, false, "test");
        assert_eq!(closed, Err(StdinReadError::Timeout));
        assert!(t0.elapsed() < Duration::from_millis(500));

        let open = read_bounded_from_reader(NeverReady, 1024, 40, true, "test").unwrap();
        assert_eq!(open.bytes, b"{}");
        assert!(open.fell_back_empty);
    }

    #[test]
    fn test_run_command_with_timeout_pgid_kills_tree_and_records_otel() {
        let mut cmd = if cfg!(windows) {
            let mut c = Command::new("cmd");
            c.args(["/C", "ping -n 6 127.0.0.1 >nul"]);
            c
        } else {
            let mut c = Command::new("sh");
            c.args(["-c", "sleep 5 & wait"]);
            c
        };
        cmd.env("TDQ_ANTI_HANG_TEST", "1");
        let out = run_command_with_timeout_pgid(
            cmd,
            Duration::from_millis(80),
            Duration::from_millis(80),
        )
        .unwrap();
        assert!(out.timed_out);
        assert!(out.pgid_killed);
        assert_eq!(out.exit_code, EXIT_STDIN_TIMEOUT);

        let tmp = env::temp_dir().join(format!("tdq_otel_test_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs").join("tdq")).unwrap();
        let span = OtelSpanRecord {
            ts: now_iso_utc(),
            span: "verify".to_string(),
            duration_ms: out.duration_ms,
            timeout_ms: 80,
            timed_out: out.timed_out,
            pgid_killed: out.pgid_killed,
            exit_code: out.exit_code,
        };
        record_otel_span(&tmp, &span);
        let raw = fs::read_to_string(otel_telemetry_path(&tmp)).unwrap();
        assert!(raw.contains("\"timeout_ms\":80"));
        assert!(raw.contains("\"timed_out\":true"));
        assert!(raw.contains("\"pgid_killed\":true"));
        let _ = fs::remove_dir_all(&tmp);
    }
}
