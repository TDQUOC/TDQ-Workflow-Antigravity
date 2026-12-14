//! Cross-platform sidecar file locking and atomic writes.
//! Uses OS advisory/byte-range locking (`std::fs::File::try_lock`) matching Python
//! `with_ntfs_lock` so lock anchor files left on disk never cause false timeouts.

use crate::anti_hang::{run_command_with_timeout_pgid, warn_log};
use serde_json::Value;
use std::fs::{self, File, OpenOptions, TryLockError};
use std::path::{Path, PathBuf};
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

/// Read OS process start time marker (`ps -p <pid> -o lstart=` on Unix) with bounded timeout.
pub fn process_start_marker(pid: u32) -> Option<String> {
    if pid <= 1 {
        return None;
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
    #[cfg(not(unix))]
    {
        None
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
        let _ = expected_start;
        windows_pid_alive(pid)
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
    }
    unsafe {
        let h = OpenProcess(0x0010_0000, 0, pid); // SYNCHRONIZE
        if h.is_null() {
            return false;
        }
        let alive = WaitForSingleObject(h, 0) == 258; // WAIT_TIMEOUT
        CloseHandle(h);
        alive
    }
}

fn lease_owner_pid_alive(val: &Value) -> bool {
    let Some(pid) = val
        .get("pid")
        .and_then(|v| v.as_u64())
        .and_then(|p| u32::try_from(p).ok())
    else {
        return false;
    };
    let expected_start = val
        .get("pid_start")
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
    let payload = serde_json::json!({
        "lease_id": lease_id, "owner": owner, "pid": pid,
        "pid_start": process_start_marker(pid),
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
        map.insert("pid_start".to_string(), Value::String(st));
    }
    map.insert("expires_at".to_string(), serde_json::json!(now_epoch + ttl_sec));
    map.insert("ttl_sec".to_string(), serde_json::json!(ttl_sec));
    let updated = Value::Object(map);
    let bytes = format!("{}\n", serde_json::to_string_pretty(&updated).unwrap_or_default());
    atomic_write_file(&path, bytes.as_bytes()).map_err(|e| e.to_string())?;
    Ok(updated)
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
