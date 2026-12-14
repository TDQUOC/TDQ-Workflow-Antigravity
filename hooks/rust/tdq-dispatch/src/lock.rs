//! Cross-platform sidecar file locking and atomic writes.
//! Uses OS advisory/byte-range locking (`std::fs::File::try_lock`) matching Python
//! `with_ntfs_lock` so lock anchor files left on disk never cause false timeouts.

#[cfg(unix)]
use crate::anti_hang::run_command_with_timeout_pgid;
use crate::anti_hang::warn_log;
use serde_json::Value;
use std::fs::{self, File, OpenOptions, TryLockError};
use std::path::{Path, PathBuf};
#[cfg(unix)]
use std::process::Command;
use std::thread;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

/// RAII Guard that releases the OS file lock when dropped.
pub struct SidecarLockGuard {
    _file: Option<File>,
}

impl Drop for SidecarLockGuard {
    fn drop(&mut self) {
        // Closing the handle releases the OS lock atomically; keep the anchor file
        // on disk to avoid create/unlink races with Python's msvcrt.locking().
        self._file.take();
    }
}

/// Build the canonical `<target_path>.lock` path without replacing existing extensions.
pub fn sidecar_lock_path(target_path: &Path) -> PathBuf {
    let mut os_str = target_path.as_os_str().to_os_string();
    os_str.push(".lock");
    PathBuf::from(os_str)
}

fn jittered_backoff_sleep(attempt: u32, remaining: Duration) {
    if remaining.is_zero() {
        return;
    }
    let exp = 5u64.saturating_mul(1u64 << attempt.min(3)); // 5, 10, 20, 40ms
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.subsec_nanos() as u64)
        .unwrap_or(0);
    let mix = nanos ^ (u64::from(std::process::id()) << 7) ^ u64::from(attempt.wrapping_mul(31));
    let jitter = mix % (exp / 2 + 1);
    let delay = Duration::from_millis((exp + jitter).min(60)).min(remaining);
    thread::sleep(delay);
}

fn open_lock_file_step(lock_path: &Path) -> Result<File, std::io::Error> {
    OpenOptions::new()
        .read(true)
        .write(true)
        .create(true)
        .truncate(false)
        .open(lock_path)
}

/// Acquire an exclusive OS sidecar lock at `<target_path>.lock` with bounded jittered backoff.
pub fn acquire_sidecar_lock(
    target_path: &Path,
    timeout: Duration,
) -> Result<SidecarLockGuard, String> {
    let lock_path = sidecar_lock_path(target_path);
    if let Some(parent) = lock_path.parent() {
        let _ = fs::create_dir_all(parent);
    }
    let start = Instant::now();
    let mut attempt = 0u32;
    loop {
        let elapsed = start.elapsed();
        let file = match open_lock_file_step(&lock_path) {
            Ok(f) => f,
            Err(e) if e.kind() == std::io::ErrorKind::PermissionDenied && elapsed < timeout => {
                jittered_backoff_sleep(attempt, timeout.saturating_sub(elapsed));
                attempt = attempt.saturating_add(1);
                continue;
            }
            Err(e) => return Err(format!("Failed to open sidecar lock {}: {}", lock_path.display(), e)),
        };
        match file.try_lock() {
            Ok(()) => return Ok(SidecarLockGuard { _file: Some(file) }),
            Err(TryLockError::WouldBlock) => {
                drop(file);
                let elapsed = start.elapsed();
                if elapsed >= timeout {
                    return Err(format!("Timed out acquiring sidecar lock for {} after {:?}", target_path.display(), timeout));
                }
                jittered_backoff_sleep(attempt, timeout.saturating_sub(elapsed));
                attempt = attempt.saturating_add(1);
            }
            Err(TryLockError::Error(e)) => {
                return Err(format!("Failed locking {}: {}", lock_path.display(), e));
            }
        }
    }
}

#[cfg(windows)]
fn replace_file_atomic(tmp_path: &Path, target_path: &Path) -> std::io::Result<()> {
    use std::os::windows::ffi::OsStrExt;
    #[link(name = "kernel32")]
    extern "system" {
        fn ReplaceFileW(
            replaced: *const u16,
            replacement: *const u16,
            backup: *const u16,
            flags: u32,
            exclude: *mut std::ffi::c_void,
            reserved: *mut std::ffi::c_void,
        ) -> i32;
    }
    if !target_path.exists() {
        return fs::rename(tmp_path, target_path);
    }
    let tgt_w: Vec<u16> = target_path.as_os_str().encode_wide().chain(Some(0)).collect();
    let tmp_w: Vec<u16> = tmp_path.as_os_str().encode_wide().chain(Some(0)).collect();
    let ok = unsafe {
        ReplaceFileW(
            tgt_w.as_ptr(),
            tmp_w.as_ptr(),
            std::ptr::null(),
            0x0000_0002, // REPLACEFILE_IGNORE_MERGE_ERRORS
            std::ptr::null_mut(),
            std::ptr::null_mut(),
        )
    };
    if ok != 0 {
        return Ok(());
    }
    let err = std::io::Error::last_os_error();
    if err.raw_os_error() == Some(2) {
        return fs::rename(tmp_path, target_path);
    }
    Err(err)
}

#[cfg(not(windows))]
fn replace_file_atomic(tmp_path: &Path, target_path: &Path) -> std::io::Result<()> {
    fs::rename(tmp_path, target_path)
}

/// Write data to target_path atomically using a temporary file in the same directory.
pub fn atomic_write_file(target_path: &Path, data: &[u8]) -> std::io::Result<()> {
    if let Some(parent) = target_path.parent() {
        fs::create_dir_all(parent)?;
    }
    let file_name = target_path
        .file_name()
        .and_then(|s| s.to_str())
        .unwrap_or("tmp");
    let tmp_path =
        target_path.with_file_name(format!(".tmp.{}.{}.dat", std::process::id(), file_name));
    fs::write(&tmp_path, data)?;
    let mut last_err = None;
    for attempt in 0..5u32 {
        match replace_file_atomic(&tmp_path, target_path) {
            Ok(()) => return Ok(()),
            Err(e) => {
                last_err = Some(e);
                jittered_backoff_sleep(attempt, Duration::from_millis(50));
            }
        }
    }
    let _ = fs::remove_file(&tmp_path);
    Err(last_err.unwrap_or_else(|| std::io::Error::other("rename failed")))
}

#[cfg(unix)]
extern "C" {
    fn kill(pid: i32, sig: i32) -> i32;
}

#[cfg(target_os = "linux")]
fn linux_proc_stat_start_ticks(pid: u32) -> Option<String> {
    let raw = fs::read_to_string(format!("/proc/{}/stat", pid)).ok()?;
    let rparen = raw.rfind(')')?;
    let fields: Vec<&str> = raw[rparen + 1..].split_whitespace().collect();
    let ticks = fields.get(19)?.trim();
    (!ticks.is_empty()).then(|| ticks.to_string())
}

/// Read OS process start time marker (`/proc/<pid>/stat` on Linux, `ps lstart` on macOS, `GetProcessTimes` on Windows).
pub fn process_start_marker(pid: u32) -> Option<String> {
    if pid <= 1 {
        return None;
    }
    #[cfg(target_os = "linux")]
    {
        if let Some(ticks) = linux_proc_stat_start_ticks(pid) {
            return Some(ticks);
        }
    }
    #[cfg(unix)]
    {
        let mut cmd = Command::new("ps");
        cmd.args(["-p", &pid.to_string(), "-o", "lstart="]);
        let out = run_command_with_timeout_pgid(
            cmd,
            Duration::from_millis(500),
            Duration::from_millis(100),
        )
        .ok()?;
        if out.exit_code != 0 || out.timed_out {
            return None;
        }
        let s = String::from_utf8_lossy(&out.stdout).trim().to_string();
        (!s.is_empty()).then_some(s)
    }
    #[cfg(windows)]
    {
        windows_process_start_marker(pid)
    }
}

/// Verify whether `pid` is still alive (and not recycled when `expected_start` is provided).
pub fn is_pid_alive(pid: u32, expected_start: Option<&str>) -> bool {
    if pid <= 1 {
        return false;
    }
    #[cfg(unix)]
    {
        let rc = unsafe { kill(pid as i32, 0) };
        let errno = std::io::Error::last_os_error().raw_os_error().unwrap_or(0);
        if rc != 0 && errno != 1 {
            return false;
        }
        if let Some(exp) = expected_start.map(str::trim).filter(|s| !s.is_empty()) {
            if let Some(actual) = process_start_marker(pid) {
                return actual == exp;
            }
        }
        true
    }
    #[cfg(windows)]
    {
        if !windows_pid_alive(pid) {
            return false;
        }
        if let Some(exp) = expected_start.map(str::trim).filter(|s| !s.is_empty()) {
            if let Some(actual) = windows_process_start_marker(pid) {
                return actual == exp;
            }
        }
        true
    }
}

#[cfg(windows)]
fn windows_process_start_marker(pid: u32) -> Option<String> {
    use std::ffi::c_void;
    #[repr(C)]
    struct FileTime { low: u32, high: u32 }
    #[link(name = "kernel32")]
    extern "system" {
        fn OpenProcess(access: u32, inherit: i32, pid: u32) -> *mut c_void;
        fn GetProcessTimes(h: *mut c_void, c: *mut FileTime, e: *mut FileTime, k: *mut FileTime, u: *mut FileTime) -> i32;
        fn CloseHandle(handle: *mut c_void) -> i32;
    }
    unsafe {
        let h = OpenProcess(0x1000, 0, pid); // PROCESS_QUERY_LIMITED_INFORMATION
        if h.is_null() {
            return None;
        }
        let (mut c, mut e, mut k, mut u) = (
            FileTime { low: 0, high: 0 }, FileTime { low: 0, high: 0 },
            FileTime { low: 0, high: 0 }, FileTime { low: 0, high: 0 },
        );
        let ok = GetProcessTimes(h, &mut c, &mut e, &mut k, &mut u) != 0;
        CloseHandle(h);
        if !ok {
            return None;
        }
        let ticks = (u64::from(c.high) << 32) | u64::from(c.low);
        (ticks > 0).then(|| ticks.to_string())
    }
}

#[cfg(windows)]
fn windows_pid_alive(pid: u32) -> bool {
    use std::ffi::c_void;
    #[link(name = "kernel32")]
    extern "system" {
        fn OpenProcess(access: u32, inherit: i32, pid: u32) -> *mut c_void;
        fn WaitForSingleObject(handle: *mut c_void, ms: u32) -> u32;
        fn CloseHandle(handle: *mut c_void) -> i32;
        fn GetLastError() -> u32;
    }
    unsafe {
        let h = OpenProcess(0x0010_0000, 0, pid); // SYNCHRONIZE
        if h.is_null() {
            return GetLastError() == 5; // ERROR_ACCESS_DENIED => process exists
        }
        let alive = WaitForSingleObject(h, 0) == 258; // WAIT_TIMEOUT
        CloseHandle(h);
        alive
    }
}

/// Return true when a lease JSON names a live local owner PID (with `ttl_sec > 0`).
pub fn lease_owner_pid_alive(val: &Value) -> bool {
    if val
        .get("ttl_sec")
        .and_then(|v| v.as_f64())
        .is_some_and(|t| t <= 0.0)
    {
        return false;
    }
    let Some(pid) = val
        .get("pid")
        .and_then(|v| v.as_u64())
        .and_then(|p| u32::try_from(p).ok())
    else {
        return false;
    };
    let expected_start = val
        .get("pid_start_time")
        .or_else(|| val.get("pid_start"))
        .or_else(|| val.get("proc_start"))
        .and_then(|v| v.as_str());
    is_pid_alive(pid, expected_start)
}

/// Return true when a lease JSON object has a finite `expires_at` strictly before `now_epoch`.
pub fn is_lease_expired(val: &Value, now_epoch: f64) -> bool {
    let Some(exp) = val.get("expires_at").and_then(|v| v.as_f64()) else {
        return false;
    };
    exp.is_finite() && now_epoch.is_finite() && exp < now_epoch
}

fn try_reclaim_lease_file(path: &Path, now_epoch: f64) -> bool {
    let Ok(_guard) = acquire_sidecar_lock(path, Duration::from_millis(200)) else {
        return false;
    };
    let Ok(raw) = fs::read_to_string(path) else {
        return false;
    };
    let Ok(val) = serde_json::from_str::<Value>(&raw) else {
        return false;
    };
    if !is_lease_expired(&val, now_epoch) {
        return false;
    }
    if lease_owner_pid_alive(&val) {
        warn_log("lock", &format!("skipping reclaim of {} (owner PID still alive)", path.display()));
        return false;
    }
    fs::remove_file(path).is_ok()
}

/// Reclaim expired `.json` lease files with dead owner PIDs under sidecar lock.
pub fn cleanup_expired_leases(leases_dir: &Path, now_epoch: f64) -> usize {
    let Ok(entries) = fs::read_dir(leases_dir) else {
        return 0;
    };
    let mut reclaimed = 0usize;
    for entry in entries.flatten() {
        let path = entry.path();
        if path.extension().and_then(|e| e.to_str()) != Some("json") || !path.is_file() {
            continue;
        }
        if try_reclaim_lease_file(&path, now_epoch) {
            reclaimed += 1;
        }
    }
    if reclaimed > 0 {
        warn_log("lock", &format!("reclaimed {} expired lease(s) in {}", reclaimed, leases_dir.display()));
    }
    reclaimed
}

fn sanitize_lease_key(raw: &str) -> Result<String, String> {
    let mut cleaned: String = raw
        .trim()
        .chars()
        .map(|c| if c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-') { c } else { '_' })
        .collect();
    while cleaned.contains("..") {
        cleaned = cleaned.replace("..", "_");
    }
    let trimmed = cleaned.trim_matches(['.', '_']);
    if trimmed.is_empty() || !trimmed.chars().any(|c| c.is_ascii_alphanumeric()) {
        return Err(format!("Invalid lease_id: {:?}", raw));
    }
    Ok(trimmed.chars().take(128).collect())
}

/// Acquire a lease under `leases_dir` after reclaiming expired dead-PID leases.
pub fn acquire_lease(
    leases_dir: &Path,
    lease_id: &str,
    owner: &str,
    ttl_sec: f64,
    now_epoch: f64,
) -> Result<Value, String> {
    if owner.trim().is_empty() || !ttl_sec.is_finite() || ttl_sec <= 0.0 || !now_epoch.is_finite() {
        return Err("Invalid owner, ttl_sec, or now_epoch".to_string());
    }
    let safe = sanitize_lease_key(lease_id)?;
    fs::create_dir_all(leases_dir).map_err(|e| e.to_string())?;
    let _ = cleanup_expired_leases(leases_dir, now_epoch);
    let path = leases_dir.join(format!("{}.json", safe));
    let _guard = acquire_sidecar_lock(&path, Duration::from_secs(2))?;
    if path.is_file() {
        return Err(format!("Lease already active: {}", lease_id));
    }
    let pid = std::process::id();
    let start_marker = process_start_marker(pid);
    let payload = serde_json::json!({
        "lease_id": lease_id, "owner": owner, "pid": pid,
        "pid_start": start_marker, "pid_start_time": start_marker,
        "acquired_at": now_epoch, "expires_at": now_epoch + ttl_sec, "ttl_sec": ttl_sec,
    });
    let bytes = format!("{}\n", serde_json::to_string_pretty(&payload).unwrap_or_default());
    atomic_write_file(&path, bytes.as_bytes()).map_err(|e| e.to_string())?;
    Ok(payload)
}

/// Renew an existing active lease owned by `owner` under sidecar lock.
pub fn renew_lease(
    leases_dir: &Path,
    lease_id: &str,
    owner: &str,
    ttl_sec: f64,
    now_epoch: f64,
) -> Result<Value, String> {
    if owner.trim().is_empty() || !ttl_sec.is_finite() || ttl_sec <= 0.0 || !now_epoch.is_finite() {
        return Err("Invalid owner, ttl_sec, or now_epoch".to_string());
    }
    let safe = sanitize_lease_key(lease_id)?;
    let path = leases_dir.join(format!("{}.json", safe));
    let _guard = acquire_sidecar_lock(&path, Duration::from_secs(2))?;
    let raw = fs::read_to_string(&path).map_err(|e| format!("Lease missing: {}", e))?;
    let mut map = serde_json::from_str::<serde_json::Map<String, Value>>(&raw)
        .map_err(|e| format!("Corrupt lease: {}", e))?;
    if map.get("owner").and_then(|v| v.as_str()) != Some(owner) {
        return Err("Lease owner mismatch".to_string());
    }
    let current = Value::Object(map.clone());
    if is_lease_expired(&current, now_epoch) && !lease_owner_pid_alive(&current) {
        return Err("Cannot renew expired lease".to_string());
    }
    let pid = std::process::id();
    map.insert("pid".to_string(), serde_json::json!(pid));
    if let Some(st) = process_start_marker(pid) {
        map.insert("pid_start".to_string(), Value::String(st.clone()));
        map.insert("pid_start_time".to_string(), Value::String(st));
    }
    map.insert("expires_at".to_string(), serde_json::json!(now_epoch + ttl_sec));
    map.insert("ttl_sec".to_string(), serde_json::json!(ttl_sec));
    let updated = Value::Object(map);
    let bytes = format!("{}\n", serde_json::to_string_pretty(&updated).unwrap_or_default());
    atomic_write_file(&path, bytes.as_bytes()).map_err(|e| e.to_string())?;
    Ok(updated)
}

fn emit_lease_log(msg: &str) {
    if std::env::var("TDQ_LOG").as_deref() != Ok("0") {
        eprintln!("[{}] tdq_lease: {}", crate::storage::now_iso_utc(), msg);
    }
}

fn now_epoch_f64() -> f64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs_f64())
        .unwrap_or(0.0)
}

fn list_lease_files_sorted(cwd: &Path) -> Vec<PathBuf> {
    let Ok(entries) = fs::read_dir(cwd.join("docs").join("tdq").join("leases")) else {
        return Vec::new();
    };
    let mut files: Vec<PathBuf> = entries
        .flatten()
        .map(|e| e.path())
        .filter(|p| {
            p.is_file()
                && p.extension().and_then(|e| e.to_str()) == Some("json")
                && !p.file_name().and_then(|n| n.to_str()).unwrap_or("").starts_with(".tmp.")
        })
        .collect();
    files.sort();
    files
}

fn inspect_lease_entry(path: &Path, now: f64) -> Value {
    let stem = path.file_stem().and_then(|s| s.to_str()).unwrap_or("");
    let Ok(raw) = fs::read_to_string(path) else {
        return serde_json::json!({"lease_id": stem, "corrupt": true, "expired": false});
    };
    let Ok(Value::Object(mut map)) = serde_json::from_str::<Value>(&raw) else {
        return serde_json::json!({"lease_id": stem, "corrupt": true, "expired": false});
    };
    let snap = Value::Object(map.clone());
    let expired = is_lease_expired(&snap, now);
    let pid_alive = snap
        .get("pid")
        .and_then(|v| v.as_u64())
        .and_then(|p| u32::try_from(p).ok())
        .map(|pid| {
            let exp_start = snap
                .get("pid_start_time")
                .or_else(|| snap.get("pid_start"))
                .and_then(|v| v.as_str());
            Value::Bool(is_pid_alive(pid, exp_start))
        })
        .unwrap_or(Value::Null);
    map.insert("expired".to_string(), Value::Bool(expired));
    map.insert("pid_alive".to_string(), pid_alive);
    Value::Object(map)
}

fn cli_lease_status(cwd: &Path, lease_id: Option<&str>) -> i32 {
    let now = now_epoch_f64();
    let files = match lease_id {
        Some(id) => match sanitize_lease_key(id) {
            Ok(safe) => {
                let p = cwd.join("docs").join("tdq").join("leases").join(format!("{}.json", safe));
                if p.is_file() { vec![p] } else { Vec::new() }
            }
            Err(e) => {
                eprintln!("{}", e);
                return 2;
            }
        },
        None => list_lease_files_sorted(cwd),
    };
    let entries: Vec<Value> = files.iter().map(|p| inspect_lease_entry(p, now)).collect();
    let count = entries.len();
    let out = serde_json::json!({"leases": entries, "count": count});
    println!("{}", serde_json::to_string_pretty(&out).unwrap_or_default());
    emit_lease_log(&format!("status checked cwd={} count={}", cwd.display(), count));
    0
}

fn cli_lease_reclaim(cwd: &Path) -> i32 {
    let mut reclaimed = Vec::new();
    let mut skipped_live = Vec::new();
    let now = now_epoch_f64();
    for path in list_lease_files_sorted(cwd) {
        let Ok(_guard) = acquire_sidecar_lock(&path, Duration::from_secs(5)) else { continue };
        let Ok(raw) = fs::read_to_string(&path) else { continue };
        let Ok(val) = serde_json::from_str::<Value>(&raw) else { continue };
        let id = val
            .get("lease_id")
            .and_then(|v| v.as_str())
            .filter(|s| !s.trim().is_empty())
            .map(str::to_string)
            .unwrap_or_else(|| path.file_stem().and_then(|s| s.to_str()).unwrap_or("").to_string());
        if !is_lease_expired(&val, now) {
            continue;
        }
        if lease_owner_pid_alive(&val) {
            skipped_live.push(id);
        } else if fs::remove_file(&path).is_ok() {
            emit_lease_log(&format!("reclaimed lease_id={}", id));
            reclaimed.push(id);
        }
    }
    let count = reclaimed.len();
    let out = if skipped_live.is_empty() {
        serde_json::json!({"reclaimed": reclaimed, "count": count})
    } else {
        serde_json::json!({"reclaimed": reclaimed, "skipped_live": skipped_live, "count": count})
    };
    println!("{}", serde_json::to_string_pretty(&out).unwrap_or_default());
    emit_lease_log(&format!(
        "reclaim completed cwd={} reclaimed={} skipped_live={}",
        cwd.display(), count, skipped_live.len()
    ));
    0
}

fn cli_lease_acquire(cwd: &Path, lease_id: &str, owner: &str, ttl: f64, pid: Option<u32>) -> i32 {
    if owner.trim().is_empty() || !ttl.is_finite() {
        eprintln!("invalid owner or ttl");
        return 2;
    }
    let safe = match sanitize_lease_key(lease_id) {
        Ok(s) => s,
        Err(e) => { eprintln!("{}", e); return 2; }
    };
    let path = cwd.join("docs").join("tdq").join("leases").join(format!("{}.json", safe));
    let _ = path.parent().map(fs::create_dir_all);
    let Ok(_guard) = acquire_sidecar_lock(&path, Duration::from_secs(5)) else { return 1 };
    let now = now_epoch_f64();
    let owner_pid = pid.unwrap_or_else(std::process::id);
    let iso = crate::storage::now_iso_utc();
    let exp_secs = (now + ttl).max(0.0).round() as u64;
    let exp_iso = crate::storage::epoch_secs_to_iso_utc(exp_secs);
    let payload = serde_json::json!({
        "lease_id": lease_id, "owner": owner, "pid": owner_pid,
        "started_at": iso, "pid_start_time": process_start_marker(owner_pid),
        "acquired_at": now, "expires_at": now + ttl, "expires_at_iso": exp_iso, "ttl_sec": ttl,
    });
    let Ok(mut file) = OpenOptions::new().write(true).create_new(true).open(&path) else {
        eprintln!("Lease already exists: {:?}", lease_id);
        return 1;
    };
    let raw = format!("{}\n", serde_json::to_string_pretty(&payload).unwrap_or_default());
    if std::io::Write::write_all(&mut file, raw.as_bytes()).is_err() {
        let _ = fs::remove_file(&path);
        return 1;
    }
    emit_lease_log(&format!("acquired lease_id={} owner={} ttl_sec={}", lease_id, owner, ttl));
    println!("{}", raw.trim_end());
    0
}

fn cli_lease_renew(cwd: &Path, lease_id: &str, owner: &str, ttl: f64, pid: Option<u32>) -> i32 {
    let Ok(safe) = sanitize_lease_key(lease_id) else { return 2 };
    let path = cwd.join("docs").join("tdq").join("leases").join(format!("{}.json", safe));
    let Ok(_guard) = acquire_sidecar_lock(&path, Duration::from_secs(5)) else { return 1 };
    let Ok(raw) = fs::read_to_string(&path) else { return 1 };
    let Ok(Value::Object(mut map)) = serde_json::from_str::<Value>(&raw) else { return 1 };
    if map.get("owner").and_then(|v| v.as_str()) != Some(owner) {
        return 1;
    }
    let now = now_epoch_f64();
    if is_lease_expired(&Value::Object(map.clone()), now) {
        return 1;
    }
    let owner_pid = pid.unwrap_or_else(std::process::id);
    map.insert("pid".to_string(), serde_json::json!(owner_pid));
    map.insert("pid_start_time".to_string(), serde_json::json!(process_start_marker(owner_pid)));
    let exp_secs = (now + ttl).max(0.0).round() as u64;
    map.insert("expires_at".to_string(), serde_json::json!(now + ttl));
    map.insert("expires_at_iso".to_string(), serde_json::json!(crate::storage::epoch_secs_to_iso_utc(exp_secs)));
    map.insert("ttl_sec".to_string(), serde_json::json!(ttl));
    let bytes = format!("{}\n", serde_json::to_string_pretty(&Value::Object(map)).unwrap_or_default());
    if atomic_write_file(&path, bytes.as_bytes()).is_err() {
        return 1;
    }
    emit_lease_log(&format!("renewed lease_id={} owner={} ttl_sec={}", lease_id, owner, ttl));
    println!("{}", bytes.trim_end());
    0
}

fn cli_lease_release(cwd: &Path, lease_id: &str, owner: Option<&str>, force_expired: bool) -> i32 {
    let Ok(safe) = sanitize_lease_key(lease_id) else { return 2 };
    let path = cwd.join("docs").join("tdq").join("leases").join(format!("{}.json", safe));
    let Ok(_guard) = acquire_sidecar_lock(&path, Duration::from_secs(5)) else { return 1 };
    let Ok(raw) = fs::read_to_string(&path) else {
        println!("{}", serde_json::json!({"released": false}));
        return 0;
    };
    let Ok(val) = serde_json::from_str::<Value>(&raw) else {
        println!("{}", serde_json::json!({"released": false}));
        return 0;
    };
    let owner_ok = owner.map(|o| val.get("owner").and_then(|v| v.as_str()) == Some(o)).unwrap_or(false);
    let exp_ok = force_expired && is_lease_expired(&val, now_epoch_f64()) && !lease_owner_pid_alive(&val);
    let removed = (owner_ok || exp_ok) && fs::remove_file(&path).is_ok();
    println!("{}", serde_json::json!({"released": removed}));
    0
}

struct LeaseCmdArgs {
    cmd: String,
    cwd: PathBuf,
    lease_id: Option<String>,
    owner: Option<String>,
    ttl: f64,
    pid: Option<u32>,
    force_exp: bool,
}

fn parse_lease_cmd_args(args: &[String], default_root: &Path) -> Option<LeaseCmdArgs> {
    let cmd = args.first().map(String::as_str)?;
    if !matches!(cmd, "status" | "reclaim" | "sweep" | "acquire" | "renew" | "release") {
        return None;
    }
    let mut out = LeaseCmdArgs {
        cmd: cmd.to_string(), cwd: default_root.to_path_buf(),
        lease_id: None, owner: None, ttl: 300.0, pid: None, force_exp: false,
    };
    let mut i = 1;
    while i < args.len() {
        let a = args[i].as_str();
        let has_next = i + 1 < args.len();
        if a == "--cwd" && has_next { i += 1; out.cwd = PathBuf::from(&args[i]); }
        else if let Some(v) = a.strip_prefix("--cwd=") { out.cwd = PathBuf::from(v); }
        else if a == "--lease-id" && has_next { i += 1; out.lease_id = Some(args[i].clone()); }
        else if let Some(v) = a.strip_prefix("--lease-id=") { out.lease_id = Some(v.to_string()); }
        else if a == "--owner" && has_next { i += 1; out.owner = Some(args[i].clone()); }
        else if matches!(a, "--ttl" | "--ttl-sec") && has_next { i += 1; out.ttl = args[i].parse().ok()?; }
        else if a == "--pid" && has_next { i += 1; out.pid = Some(args[i].parse().ok()?); }
        else if a == "--force-expired" { out.force_exp = true; }
        else { return None; }
        i += 1;
    }
    Some(out)
}

/// Execute `tdq lease ...` with live-PID-aware reclaim parity with `tdq_lease.py`.
pub fn run_lease_cmd(args: &[String], default_root: &Path) -> i32 {
    let Some(p) = parse_lease_cmd_args(args, default_root) else {
        return crate::cli::DELEGATE_EXIT;
    };
    match p.cmd.as_str() {
        "status" => cli_lease_status(&p.cwd, p.lease_id.as_deref()),
        "reclaim" | "sweep" => cli_lease_reclaim(&p.cwd),
        "acquire" => match (p.lease_id.as_deref(), p.owner.as_deref()) {
            (Some(id), Some(ow)) => cli_lease_acquire(&p.cwd, id, ow, p.ttl, p.pid),
            _ => 2,
        },
        "renew" => match (p.lease_id.as_deref(), p.owner.as_deref()) {
            (Some(id), Some(ow)) => cli_lease_renew(&p.cwd, id, ow, p.ttl, p.pid),
            _ => 2,
        },
        "release" => match p.lease_id.as_deref() {
            Some(id) => cli_lease_release(&p.cwd, id, p.owner.as_deref(), p.force_exp),
            None => 2,
        },
        _ => crate::cli::DELEGATE_EXIT,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_sidecar_lock_lifecycle() {
        let tmp_dir = std::env::temp_dir().join(format!("tdq_lock_test_{}", std::process::id()));
        let _ = fs::create_dir_all(&tmp_dir);
        let test_file = tmp_dir.join("state.json");

        // 1. Acquire lock
        let guard = acquire_sidecar_lock(&test_file, Duration::from_millis(100));
        assert!(guard.is_ok());

        // 2. Second acquire should timeout
        let second_try = acquire_sidecar_lock(&test_file, Duration::from_millis(50));
        assert!(second_try.is_err());

        // 3. Drop guard and acquire again
        drop(guard);
        let third_try = acquire_sidecar_lock(&test_file, Duration::from_millis(100));
        assert!(third_try.is_ok());

        let _ = fs::remove_dir_all(&tmp_dir);
    }

    #[test]
    fn test_sidecar_lock_succeeds_with_existing_anchor_file() {
        let tmp_dir = std::env::temp_dir().join(format!("tdq_lock_anchor_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp_dir);
        let _ = fs::create_dir_all(&tmp_dir);
        let test_file = tmp_dir.join("pending-reminders-s1.jsonl");
        let anchor_lock = sidecar_lock_path(&test_file);
        fs::write(&anchor_lock, b"").unwrap();

        let guard = acquire_sidecar_lock(&test_file, Duration::from_millis(100));
        assert!(
            guard.is_ok(),
            "must acquire OS lock even when Python leaves anchor .lock file: {:?}",
            guard.err()
        );

        let _ = fs::remove_dir_all(&tmp_dir);
    }

    #[test]
    fn test_atomic_write() {
        let tmp_dir = std::env::temp_dir().join(format!("tdq_atomic_test_{}", std::process::id()));
        let _ = fs::create_dir_all(&tmp_dir);
        let test_file = tmp_dir.join("sample.txt");

        let res = atomic_write_file(&test_file, b"hello atomic world");
        assert!(res.is_ok());
        assert_eq!(
            fs::read_to_string(&test_file).unwrap(),
            "hello atomic world"
        );

        let _ = fs::remove_dir_all(&tmp_dir);
    }

    #[test]
    fn test_lease_expiration_and_cleanup_reclaims_only_expired() {
        let tmp_dir =
            std::env::temp_dir().join(format!("tdq_lease_rust_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp_dir);
        fs::create_dir_all(&tmp_dir).unwrap();

        let now = 1_700_000_500.0;
        let expired_val = serde_json::json!({
            "lease_id": "task-1",
            "owner": "worker-1",
            "expires_at": 1_700_000_100.0
        });
        let active_val = serde_json::json!({
            "lease_id": "task-2",
            "owner": "worker-2",
            "expires_at": 1_700_000_900.0
        });
        let missing_exp = serde_json::json!({ "lease_id": "task-3" });
        let nan_val = serde_json::json!({ "expires_at": "not-a-number" });

        assert!(is_lease_expired(&expired_val, now));
        assert!(!is_lease_expired(&active_val, now));
        assert!(!is_lease_expired(&missing_exp, now));
        assert!(!is_lease_expired(&nan_val, now));

        let expired_file = tmp_dir.join("expired.json");
        let active_file = tmp_dir.join("active.json");
        let corrupt_file = tmp_dir.join("corrupt.json");
        let missing_exp_file = tmp_dir.join("no_exp.json");

        fs::write(&expired_file, expired_val.to_string()).unwrap();
        fs::write(&active_file, active_val.to_string()).unwrap();
        fs::write(&corrupt_file, "{corrupt-json").unwrap();
        fs::write(&missing_exp_file, missing_exp.to_string()).unwrap();

        let reclaimed = cleanup_expired_leases(&tmp_dir, now);
        assert_eq!(reclaimed, 1);
        assert!(!expired_file.exists());
        assert!(sidecar_lock_path(&expired_file).exists());
        assert!(active_file.exists());
        assert!(corrupt_file.exists());
        assert!(missing_exp_file.exists());

        let _ = fs::remove_dir_all(&tmp_dir);
    }

    #[test]
    fn test_live_pid_protection_and_acquire_renew_lifecycle() {
        let tmp = std::env::temp_dir().join(format!("tdq_lease_l4_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(&tmp).unwrap();

        let now = 1_700_000_500.0;
        let my_pid = std::process::id();
        let my_start = process_start_marker(my_pid);
        assert!(is_pid_alive(my_pid, my_start.as_deref()));

        // Expired lease owned by LIVE PID must NOT be reclaimed
        let live_expired = serde_json::json!({
            "lease_id": "live-task", "owner": "w1", "pid": my_pid,
            "pid_start": my_start, "expires_at": 1_700_000_100.0
        });
        fs::write(tmp.join("live-task.json"), live_expired.to_string()).unwrap();
        assert_eq!(cleanup_expired_leases(&tmp, now), 0);
        assert!(tmp.join("live-task.json").exists());

        // Expired lease with recycled/mismatched start marker MUST be reclaimed
        let recycled = serde_json::json!({
            "lease_id": "recycled", "owner": "w1", "pid": my_pid,
            "pid_start": "Mon Jan  1 00:00:00 1990", "expires_at": 1_700_000_100.0
        });
        fs::write(tmp.join("recycled.json"), recycled.to_string()).unwrap();
        // Expired lease with bogus dead PID MUST be reclaimed
        let dead = serde_json::json!({
            "lease_id": "dead", "owner": "w1", "pid": 999_999_999u32,
            "expires_at": 1_700_000_100.0
        });
        fs::write(tmp.join("dead.json"), dead.to_string()).unwrap();
        assert_eq!(cleanup_expired_leases(&tmp, now), 2);
        assert!(!tmp.join("dead.json").exists());

        // acquire_lease + renew_lease + contention check
        let acq = acquire_lease(&tmp, "slot-1", "worker-a", 60.0, now).unwrap();
        assert_eq!(acq["owner"], "worker-a");
        assert!(acquire_lease(&tmp, "slot-1", "worker-b", 60.0, now).is_err());
        assert!(renew_lease(&tmp, "slot-1", "worker-b", 60.0, now + 10.0).is_err());
        let ren = renew_lease(&tmp, "slot-1", "worker-a", 120.0, now + 10.0).unwrap();
        assert_eq!(ren["expires_at"], now + 130.0);

        let _ = fs::remove_dir_all(&tmp);
    }
}
