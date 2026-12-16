//! Rust CLI implementation for `tdq doc url|status|stop|ensure` (`tdq_doc_server.py`).

use crate::anti_hang::{run_command_with_timeout_pgid, terminate_process_tree};
use crate::cli::{cli_log, resolve_cli_cwd, DELEGATE_EXIT};
use crate::lock::atomic_write_file;
use serde::Serialize;
use serde_json::{Map, Value};
use std::env;
use std::fs;
use std::io::{Read, Write};
use std::net::{Ipv4Addr, SocketAddr, TcpListener, TcpStream, ToSocketAddrs, UdpSocket};
use std::path::{Component, Path, PathBuf};
use std::process::Command;
use std::thread;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

#[cfg(unix)]
use std::os::unix::fs::PermissionsExt;

const DEFAULT_PORT_START: u16 = 18470;
const DEFAULT_PORT_END: u16 = 18490;
const LOOPBACK_IP: &str = "127.0.0.1";
const HEALTH_TIMEOUT: Duration = Duration::from_millis(250);
const TAILSCALE_CMD_TIMEOUT: Duration = Duration::from_secs(2);
const TAILSCALE_CACHE_TTL_SECS: f64 = 60.0;
const TAILSCALE_CACHE_MAX_ENTRIES: usize = 32;
const MACOS_TAILSCALE_EXE: &str = "/Applications/Tailscale.app/Contents/MacOS/Tailscale";
const WINDOWS_TAILSCALE_EXE: &str = r"C:\Program Files\Tailscale\tailscale.exe";
const ALLOWED_ROOT_FILES: &[&str] = &["README.md", "CHANGELOG.md"];
const ALLOWED_DOC_URL_EXTS: &[&str] = &["html", "htm", "md", "csv", "tsv", "webp"];

#[derive(Debug, Serialize)]
struct DocUrlEntry {
    path: String,
    relative_path: String,
    file_uri: String,
    http_url: String,
    source: String,
    markdown_pair: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    tailscale_url: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct ServeMount {
    origin: String,
    mount_norm: String,
    proxy_prefix: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct WindowsPathMount {
    host: String,
    mount: String,
    path: String,
}

#[derive(Debug, Serialize)]
struct StatusPayload {
    ok: bool,
    running: bool,
    host: String,
    source: String,
    port: Option<u16>,
    pid: Option<i64>,
    base_url: Option<String>,
    host_matches: bool,
    resolved_host: String,
    resolved_source: String,
    repo_root: String,
    windows_path_mounts: Vec<WindowsPathMount>,
    proxy_hint: Option<String>,
}

#[derive(Debug, Serialize)]
struct EnsurePayload {
    ok: bool,
    host: String,
    source: String,
    port: u16,
    pid: i64,
    base_url: String,
    reused: bool,
}

#[derive(Debug)]
enum DocSubcmd {
    Status { root: Option<String>, as_json: bool },
    Stop { root: Option<String>, as_json: bool },
    Ensure { root: Option<String>, as_json: bool },
    Url { paths: Vec<String>, root: Option<String>, port: Option<u16>, no_start: bool, as_json: bool },
}

fn is_tailscale_ipv4(ip: Ipv4Addr) -> bool {
    (u32::from(ip) & 0xFFC0_0000) == 0x6440_0000
}

fn is_rfc1918_ipv4(ip: Ipv4Addr) -> bool {
    let o = ip.octets();
    o[0] == 10 || (o[0] == 172 && (16..=31).contains(&o[1])) || (o[0] == 192 && o[1] == 168)
}

fn is_valid_lan_ipv4(ip: Ipv4Addr) -> bool {
    is_rfc1918_ipv4(ip) && !ip.is_loopback() && !ip.is_link_local() && !is_tailscale_ipv4(ip)
}

fn classify_host_source(host: &str) -> &'static str {
    let Ok(ip) = host.trim().parse::<Ipv4Addr>() else { return "custom" };
    if ip == Ipv4Addr::LOCALHOST {
        "loopback"
    } else if is_tailscale_ipv4(ip) {
        "tailscale"
    } else if is_rfc1918_ipv4(ip) {
        "lan"
    } else {
        "custom"
    }
}

fn validate_bind_host(host: &str) -> Result<String, String> {
    let cleaned = host.trim();
    let ip: Ipv4Addr = cleaned
        .parse()
        .map_err(|_| format!("Invalid IPv4 bind host: {:?}", host))?;
    if ip == Ipv4Addr::LOCALHOST || is_tailscale_ipv4(ip) || is_rfc1918_ipv4(ip) {
        return Ok(ip.to_string());
    }
    Err(format!(
        "Bind host {} is rejected; only 100.64.0.0/10, RFC 1918, or 127.0.0.1 allowed",
        ip
    ))
}

fn probe_udp_local_ip(target: &str) -> Option<Ipv4Addr> {
    let sock = UdpSocket::bind("0.0.0.0:0").ok()?;
    sock.connect(target).ok()?;
    match sock.local_addr().ok()? {
        SocketAddr::V4(sa) => Some(*sa.ip()),
        SocketAddr::V6(_) => None,
    }
}

fn is_executable_file(path: &Path) -> bool {
    if !path.is_file() {
        return false;
    }
    #[cfg(unix)]
    {
        fs::metadata(path)
            .map(|m| (m.permissions().mode() & 0o111) != 0)
            .unwrap_or(false)
    }
    #[cfg(not(unix))]
    {
        true
    }
}

fn find_tailscale_exe_with(
    path_var: Option<&std::ffi::OsStr>,
    macos_fallback: &Path,
    windows_fallback: &Path,
) -> Option<PathBuf> {
    if let Some(raw_path) = path_var {
        let names: &[&str] = if cfg!(windows) {
            &["tailscale.exe", "tailscale.cmd", "tailscale"]
        } else {
            &["tailscale"]
        };
        for dir in env::split_paths(raw_path) {
            for name in names {
                let cand = dir.join(name);
                if is_executable_file(&cand) {
                    return Some(cand);
                }
            }
        }
    }
    if cfg!(target_os = "macos") && macos_fallback.is_file() {
        return Some(macos_fallback.to_path_buf());
    }
    if cfg!(windows) && windows_fallback.is_file() {
        return Some(windows_fallback.to_path_buf());
    }
    None
}

fn find_tailscale_exe() -> Option<PathBuf> {
    let path_var = env::var_os("PATH");
    find_tailscale_exe_with(
        path_var.as_deref(),
        Path::new(MACOS_TAILSCALE_EXE),
        Path::new(WINDOWS_TAILSCALE_EXE),
    )
}

fn current_unix_secs() -> f64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs_f64())
        .unwrap_or(0.0)
}

fn tailscale_cache_path() -> PathBuf {
    let base = env::var_os("TDQ_TAILSCALE_CACHE_DIR")
        .filter(|v| !v.is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(env::temp_dir);
    base.join("tdq-tailscale-probe-cache.json")
}

fn tailscale_cache_key(exe: &Path, args: &[&str]) -> String {
    let (size, mtime_ns) = fs::metadata(exe)
        .map(|m| {
            let ns = m
                .modified()
                .ok()
                .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
                .map(|d| d.as_nanos())
                .unwrap_or(0);
            (m.len(), ns)
        })
        .unwrap_or((0, 0));
    format!("{}|{}|{}|{}", exe.to_string_lossy(), size, mtime_ns, args.join("\x1f"))
}

fn read_tailscale_cache(cache_path: &Path, key: &str, now_secs: f64) -> Option<Option<String>> {
    let raw = fs::read_to_string(cache_path).ok()?;
    let Value::Object(root) = serde_json::from_str::<Value>(&raw).ok()? else {
        return None;
    };
    let entry = root.get("entries").and_then(Value::as_object)?.get(key)?.as_object()?;
    let ts = entry.get("ts").and_then(Value::as_f64)?;
    let age = now_secs - ts;
    if !(0.0..TAILSCALE_CACHE_TTL_SECS).contains(&age) {
        return None;
    }
    let ok = entry.get("ok").and_then(Value::as_bool)?;
    let stdout = entry.get("stdout").and_then(Value::as_str).unwrap_or("");
    Some(ok.then(|| stdout.to_string()))
}

fn write_tailscale_cache(cache_path: &Path, key: &str, now_secs: f64, res: Option<&str>) {
    let mut entries = fs::read_to_string(cache_path)
        .ok()
        .and_then(|s| serde_json::from_str::<Value>(&s).ok())
        .and_then(|v| v.get("entries").and_then(Value::as_object).cloned())
        .unwrap_or_default();
    if entries.len() >= TAILSCALE_CACHE_MAX_ENTRIES {
        if let Some(first_key) = entries.keys().next().cloned() {
            entries.remove(&first_key);
        }
    }
    entries.insert(
        key.to_string(),
        serde_json::json!({
            "ts": now_secs,
            "ok": res.is_some(),
            "stdout": res.unwrap_or(""),
        }),
    );
    let payload = serde_json::json!({ "entries": entries });
    if let Ok(text) = serde_json::to_string(&payload) {
        if let Err(exc) = atomic_write_file(cache_path, text.as_bytes()) {
            cli_log("doc", &format!("Tailscale cache write skipped: {}", exc));
        }
    }
}

fn run_tailscale_cmd_with_cache(
    exe: &Path,
    args: &[&str],
    cache_path: &Path,
    now_secs: f64,
) -> Option<String> {
    let use_cache = env::var("TDQ_TAILSCALE_CACHE").as_deref() != Ok("0");
    let key = if use_cache { tailscale_cache_key(exe, args) } else { String::new() };
    if use_cache {
        if let Some(cached) = read_tailscale_cache(cache_path, &key, now_secs) {
            return cached;
        }
    }
    let mut cmd = Command::new(exe);
    cmd.args(args);
    let out = match run_command_with_timeout_pgid(
        cmd,
        TAILSCALE_CMD_TIMEOUT,
        Duration::from_millis(200),
    ) {
        Ok(o) => o,
        Err(exc) => {
            cli_log("doc", &format!("Tailscale probe failed ({}): {}", args.first().copied().unwrap_or(""), exc));
            return None;
        }
    };
    if out.timed_out {
        cli_log("doc", "Tailscale probe timed out");
        return None;
    }
    let result = (out.exit_code == 0).then(|| String::from_utf8_lossy(&out.stdout).into_owned());
    if use_cache {
        write_tailscale_cache(cache_path, &key, now_secs, result.as_deref());
    }
    result
}

fn run_tailscale_cmd(exe: &Path, args: &[&str]) -> Option<String> {
    run_tailscale_cmd_with_cache(exe, args, &tailscale_cache_path(), current_unix_secs())
}

fn tailscale_ip_from_status(exe: &Path) -> (Option<String>, bool) {
    let Some(raw) = run_tailscale_cmd(exe, &["status", "--json"]) else {
        return (None, false);
    };
    let Ok(Value::Object(map)) = serde_json::from_str::<Value>(&raw) else {
        return (None, false);
    };
    if let Some(state) = map.get("BackendState").and_then(Value::as_str) {
        if state != "Running" {
            return (None, true);
        }
        let ips = map
            .get("Self")
            .and_then(Value::as_object)
            .and_then(|s| s.get("TailscaleIPs"))
            .and_then(Value::as_array);
        if let Some(arr) = ips {
            for val in arr {
                if let Some(ip) = val.as_str().and_then(|s| s.trim().parse::<Ipv4Addr>().ok()) {
                    if is_tailscale_ipv4(ip) {
                        return (Some(ip.to_string()), true);
                    }
                }
            }
        }
        return (None, false);
    }
    (None, false)
}

fn tailscale_ip_from_cli(exe: &Path) -> Option<String> {
    let raw = run_tailscale_cmd(exe, &["ip", "-4"])?;
    for line in raw.lines() {
        if let Ok(ip) = line.trim().parse::<Ipv4Addr>() {
            if is_tailscale_ipv4(ip) {
                return Some(ip.to_string());
            }
        }
    }
    None
}

#[allow(dead_code)]
fn detect_tailscale_ipv4() -> Option<String> {
    if let Some(exe) = find_tailscale_exe() {
        let (ip_opt, handled) = tailscale_ip_from_status(&exe);
        if ip_opt.is_some() {
            return ip_opt;
        }
        if handled {
            return None;
        }
        return tailscale_ip_from_cli(&exe);
    }
    if let Some(ip) = probe_udp_local_ip("100.100.100.100:80").filter(|ip| is_tailscale_ipv4(*ip)) {
        return Some(ip.to_string());
    }
    let host = env::var("COMPUTERNAME")
        .or_else(|_| env::var("HOSTNAME"))
        .ok()?;
    let addrs = format!("{}:0", host.trim()).to_socket_addrs().ok()?;
    for sa in addrs {
        if let SocketAddr::V4(v4) = sa {
            if is_tailscale_ipv4(*v4.ip()) {
                return Some(v4.ip().to_string());
            }
        }
    }
    None
}

#[allow(dead_code)]
fn detect_lan_ipv4() -> Option<String> {
    for target in ["10.255.255.255:1", "8.8.8.8:80"] {
        if let Some(ip) = probe_udp_local_ip(target).filter(|ip| is_valid_lan_ipv4(*ip)) {
            return Some(ip.to_string());
        }
    }
    None
}

fn resolve_preview_host() -> Result<(String, &'static str), String> {
    if let Ok(raw) = env::var("TDQ_PREVIEW_HOST") {
        if !raw.trim().is_empty() {
            return Ok((validate_bind_host(&raw)?, "env"));
        }
    }
    Ok((LOOPBACK_IP.to_string(), "loopback"))
}

fn validate_doc_port(port: u16) -> Result<u16, String> {
    if (DEFAULT_PORT_START..=DEFAULT_PORT_END).contains(&port) {
        Ok(port)
    } else {
        Err(format!(
            "Port {} outside allowed range {}..={}",
            port, DEFAULT_PORT_START, DEFAULT_PORT_END
        ))
    }
}

/// Bind a loopback (`127.0.0.1`) TCP listener within dynamic port range `18470..=18490`.
pub fn bind_loopback_listener(preferred_port: Option<u16>) -> Result<(TcpListener, u16), String> {
    if let Some(pref) = preferred_port {
        validate_doc_port(pref)?;
        if let Ok(l) = TcpListener::bind((Ipv4Addr::LOCALHOST, pref)) {
            return Ok((l, pref));
        }
    }
    for cand in DEFAULT_PORT_START..=DEFAULT_PORT_END {
        if let Ok(l) = TcpListener::bind((Ipv4Addr::LOCALHOST, cand)) {
            return Ok((l, cand));
        }
    }
    Err(format!(
        "No free loopback port on {} in {}..={}",
        LOOPBACK_IP, DEFAULT_PORT_START, DEFAULT_PORT_END
    ))
}

fn strip_windows_verbatim(path: PathBuf) -> PathBuf {
    if !cfg!(windows) {
        return path;
    }
    let s = path.to_string_lossy();
    if let Some(unc) = s.strip_prefix(r"\\?\UNC\") {
        return PathBuf::from(format!(r"\\{}", unc));
    }
    if let Some(rest) = s.strip_prefix(r"\\?\") {
        return PathBuf::from(rest);
    }
    path
}

fn resolve_lenient(path: &Path) -> PathBuf {
    if let Ok(canon) = fs::canonicalize(path) {
        return strip_windows_verbatim(canon);
    }
    let abs = if path.is_absolute() {
        path.to_path_buf()
    } else {
        env::current_dir().unwrap_or_else(|_| PathBuf::from(".")).join(path)
    };
    let mut existing = abs.clone();
    let mut tail: Vec<std::ffi::OsString> = Vec::new();
    while !existing.exists() {
        let Some(name) = existing.file_name() else { break };
        tail.push(name.to_os_string());
        if !existing.pop() {
            break;
        }
    }
    let mut base = fs::canonicalize(&existing)
        .map(strip_windows_verbatim)
        .unwrap_or(existing);
    for seg in tail.into_iter().rev() {
        if seg == "." {
            continue;
        }
        if seg == ".." {
            base.pop();
        } else {
            base.push(seg);
        }
    }
    base
}

fn validate_repo_root(raw: &Path) -> Result<PathBuf, String> {
    if raw.as_os_str().is_empty() {
        return Err("Repository root path cannot be empty".to_string());
    }
    let meta = fs::symlink_metadata(raw)
        .map_err(|_| format!("Repository root does not exist: {}", raw.display()))?;
    if meta.file_type().is_symlink() {
        return Err(format!("Repository root cannot be a symlink: {}", raw.display()));
    }
    if !meta.is_dir() {
        return Err(format!("Repository root is not a directory: {}", raw.display()));
    }
    fs::canonicalize(raw)
        .map(strip_windows_verbatim)
        .map_err(|e| format!("Cannot resolve repository root {}: {}", raw.display(), e))
}

fn same_repo_root(left: &str, right: &Path) -> bool {
    if left.trim().is_empty() {
        return false;
    }
    let l = resolve_lenient(Path::new(left));
    let r = resolve_lenient(right);
    if cfg!(windows) {
        l.to_string_lossy().eq_ignore_ascii_case(&r.to_string_lossy())
    } else {
        l == r
    }
}

fn state_file_path(root: &Path) -> PathBuf {
    root.join("docs").join("tdq").join(".tdq-runtime").join("doc-server.json")
}

fn legacy_state_file_path(root: &Path) -> PathBuf {
    root.join(".tdq-runtime").join("doc-server.json")
}

fn read_state_from_path(path: &Path) -> Option<Map<String, Value>> {
    if !path.is_file() {
        return None;
    }
    match fs::read_to_string(path).and_then(|s| {
        serde_json::from_str::<Value>(&s).map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))
    }) {
        Ok(Value::Object(map)) => Some(map),
        Ok(_) => None,
        Err(exc) => {
            cli_log("doc", &format!("ignoring unreadable state file {}: {}", path.display(), exc));
            None
        }
    }
}

fn read_state(root: &Path) -> Option<Map<String, Value>> {
    read_state_from_path(&state_file_path(root))
        .or_else(|| read_state_from_path(&legacy_state_file_path(root)))
}

/// Atomically persist doc server state to `docs/tdq/.tdq-runtime/doc-server.json`.
pub fn write_doc_state_atomic(root: &Path, payload: &Value) -> Result<(), String> {
    let path = state_file_path(root);
    let mut raw = serde_json::to_string_pretty(payload).map_err(|e| e.to_string())?;
    raw.push('\n');
    atomic_write_file(&path, raw.as_bytes()).map_err(|e| e.to_string())
}

fn remove_state_files(root: &Path) {
    let _ = fs::remove_file(state_file_path(root));
    let _ = fs::remove_file(legacy_state_file_path(root));
}

fn parse_content_length(headers: &str) -> Option<usize> {
    for line in headers.lines() {
        if let Some((k, v)) = line.split_once(':') {
            if k.trim().eq_ignore_ascii_case("content-length") {
                return v.trim().parse::<usize>().ok();
            }
        }
    }
    None
}

fn find_header_end(buf: &[u8]) -> Option<(usize, usize)> {
    if let Some(pos) = buf.windows(4).position(|w| w == b"\r\n\r\n") {
        return Some((pos, pos + 4));
    }
    buf.windows(2).position(|w| w == b"\n\n").map(|pos| (pos, pos + 2))
}

fn read_http_response(stream: &mut TcpStream) -> Option<(Vec<u8>, usize, usize, Option<usize>)> {
    let mut buf = Vec::with_capacity(1024);
    let mut chunk = [0u8; 1024];
    let mut hdr_end: Option<(usize, usize)> = None;
    let mut content_len: Option<usize> = None;
    while buf.len() < 65536 {
        let n = stream.read(&mut chunk).ok().filter(|&n| n > 0)?;
        buf.extend_from_slice(&chunk[..n]);
        if hdr_end.is_none() {
            if let Some((h_end, b_start)) = find_header_end(&buf) {
                hdr_end = Some((h_end, b_start));
                content_len = parse_content_length(&String::from_utf8_lossy(&buf[..h_end]));
            }
        }
        if let (Some((_, b_start)), Some(cl)) = (hdr_end, content_len) {
            if buf.len().saturating_sub(b_start) >= cl {
                break;
            }
        }
    }
    let (h_end, b_start) = hdr_end?;
    Some((buf, h_end, b_start, content_len))
}

fn probe_health(host: &str, port: u16) -> Option<Map<String, Value>> {
    let ip: Ipv4Addr = host.trim().parse().ok()?;
    if port == 0 {
        return None;
    }
    let addr = SocketAddr::from((ip, port));
    let mut stream = TcpStream::connect_timeout(&addr, HEALTH_TIMEOUT).ok()?;
    let _ = stream.set_read_timeout(Some(HEALTH_TIMEOUT));
    let _ = stream.set_write_timeout(Some(HEALTH_TIMEOUT));
    let req = format!("GET /__tdq_health HTTP/1.1\r\nHost: {}:{}\r\nConnection: close\r\n\r\n", ip, port);
    stream.write_all(req.as_bytes()).ok()?;

    let (buf, h_end, b_start, content_len) = read_http_response(&mut stream)?;
    let status_line = String::from_utf8_lossy(&buf[..h_end]).lines().next()?.to_string();
    if status_line.split_whitespace().nth(1)?.parse::<u16>().ok()? != 200 {
        return None;
    }
    let body = match content_len {
        Some(cl) if buf.len() >= b_start + cl => &buf[b_start..b_start + cl],
        _ => &buf[b_start..],
    };
    let Value::Object(obj) = serde_json::from_slice::<Value>(body).ok()? else { return None };
    (obj.get("ok").and_then(|v| v.as_bool()) == Some(true)).then_some(obj)
}

fn state_host_port_pid(state: &Map<String, Value>) -> (Option<String>, Option<u16>, Option<i64>, Option<String>) {
    let host = state.get("host").and_then(|v| v.as_str()).map(String::from);
    let port = state
        .get("port")
        .and_then(|v| v.as_u64())
        .and_then(|p| u16::try_from(p).ok())
        .filter(|&p| p > 0);
    let pid = state.get("pid").and_then(|v| v.as_i64());
    let source = state.get("source").and_then(|v| v.as_str()).map(String::from);
    (host, port, pid, source)
}

fn is_owned_doc_server(root: &Path, state: &Map<String, Value>) -> bool {
    let (Some(host), Some(port), Some(pid), _) = state_host_port_pid(state) else {
        return false;
    };
    if pid <= 0 || pid == std::process::id() as i64 {
        return false;
    }
    let Some(health) = probe_health(&host, port) else { return false };
    let h_pid = health.get("pid").and_then(|v| v.as_i64());
    let h_root = health.get("repo_root").and_then(|v| v.as_str()).unwrap_or("");
    h_pid == Some(pid) && same_repo_root(h_root, root)
}

fn terminate_pid(pid: i64) -> bool {
    let Ok(pid_u32) = u32::try_from(pid) else {
        return false;
    };
    terminate_process_tree(pid_u32, Duration::from_millis(250))
}

fn has_active_prefix_field(obj: &Map<String, Value>) -> bool {
    match obj.get("prefix") {
        None | Some(Value::Null) => false,
        Some(Value::String(s)) => !s.is_empty(),
        Some(_) => true,
    }
}

fn normalize_valid_prefix(raw: &str) -> String {
    let cleaned = raw.trim();
    if !cleaned.starts_with('/') || cleaned.chars().any(|c| matches!(c, '\\' | '\0' | ':' | '?' | '#' | '%')) {
        return String::new();
    }
    let trimmed = cleaned.trim_end_matches('/');
    if trimmed.is_empty() {
        return String::new();
    }
    let segs: Vec<&str> = trimmed.trim_start_matches('/').split('/').collect();
    let bad = segs.is_empty()
        || segs.iter().any(|seg| {
            let lower = seg.to_ascii_lowercase();
            matches!(lower.as_str(), "" | "." | ".." | ".tdq-runtime" | ".git")
        });
    if bad {
        String::new()
    } else {
        format!("/{}", segs.join("/"))
    }
}

fn extract_active_prefix(state: Option<&Map<String, Value>>, health: Option<&Map<String, Value>>) -> String {
    for src in [health, state].into_iter().flatten() {
        if let Some(raw) = src.get("prefix").and_then(|v| v.as_str()) {
            let norm = normalize_valid_prefix(raw);
            if !norm.is_empty() {
                return norm;
            }
        }
    }
    String::new()
}

fn try_reuse_running(root: &Path, state: Option<&Map<String, Value>>, target_host: &str, source: &str) -> Option<EnsurePayload> {
    let st = state?;
    let (Some(saved_host), Some(saved_port), saved_pid, _) = state_host_port_pid(st) else {
        return None;
    };
    if saved_host != target_host || has_active_prefix_field(st) {
        return None;
    }
    let health = probe_health(&saved_host, saved_port)?;
    let h_root = health.get("repo_root").and_then(|v| v.as_str()).unwrap_or("");
    let h_host = health.get("host").and_then(|v| v.as_str()).unwrap_or("");
    if has_active_prefix_field(&health) {
        return None;
    }
    if !same_repo_root(h_root, root) || h_host != target_host {
        return None;
    }
    let pid = health.get("pid").and_then(|v| v.as_i64()).or(saved_pid).unwrap_or(0);
    Some(EnsurePayload {
        ok: true,
        host: target_host.to_string(),
        source: source.to_string(),
        port: saved_port,
        pid,
        base_url: format!("http://{}:{}", target_host, saved_port),
        reused: true,
    })
}

fn compute_status(root: &Path) -> Result<StatusPayload, String> {
    let (res_host, res_src) = resolve_preview_host()?;
    let state = read_state(root);
    let (saved_host, saved_port, saved_pid, saved_src) = state
        .as_ref()
        .map(state_host_port_pid)
        .unwrap_or((None, None, None, None));
    let mut alive = false;
    let mut active_prefix = String::new();
    if let (Some(ref h), Some(p)) = (&saved_host, saved_port) {
        if let Some(health) = probe_health(h, p) {
            let h_root = health.get("repo_root").and_then(|v| v.as_str()).unwrap_or("");
            if same_repo_root(h_root, root) {
                alive = true;
                active_prefix = extract_active_prefix(state.as_ref(), Some(&health));
            }
        }
    }
    let host = if alive { saved_host.clone().unwrap_or_else(|| res_host.clone()) } else { res_host.clone() };
    let source = if alive {
        saved_src.unwrap_or_else(|| classify_host_source(&host).to_string())
    } else {
        res_src.to_string()
    };
    let base_url = if alive {
        saved_port.map(|p| format!("http://{}:{}{}", host, p, active_prefix))
    } else {
        None
    };
    let host_matches = alive && saved_host.as_deref() == Some(res_host.as_str());
    let hint_port = if alive { saved_port.unwrap_or(DEFAULT_PORT_START) } else { DEFAULT_PORT_START };
    let path_mounts = if cfg!(windows) {
        detect_windows_tailscale_path_mounts()
    } else {
        Vec::new()
    };
    let proxy_hint = if path_mounts.is_empty() {
        None
    } else {
        build_windows_proxy_hint(&path_mounts, hint_port)
    };
    Ok(StatusPayload {
        ok: true,
        running: alive,
        host,
        source,
        port: if alive { saved_port } else { None },
        pid: if alive { saved_pid } else { None },
        base_url,
        host_matches,
        resolved_host: res_host,
        resolved_source: res_src.to_string(),
        repo_root: root.to_string_lossy().into_owned(),
        windows_path_mounts: path_mounts,
        proxy_hint,
    })
}

fn encode_uri_segment(seg: &str) -> String {
    let mut out = String::with_capacity(seg.len());
    for b in seg.as_bytes() {
        if b.is_ascii_alphanumeric() || matches!(b, b'_' | b'.' | b'-' | b'~') {
            out.push(*b as char);
        } else {
            out.push_str(&format!("%{:02X}", b));
        }
    }
    out
}

fn path_to_file_uri(resolved: &Path) -> String {
    let raw = resolved.to_string_lossy().replace('\\', "/");
    let bytes = raw.as_bytes();
    if cfg!(windows) && bytes.len() >= 3 && bytes[0].is_ascii_alphabetic() && bytes[1] == b':' && bytes[2] == b'/' {
        let drive = &raw[..2];
        let rest = raw[3..].split('/').map(encode_uri_segment).collect::<Vec<_>>().join("/");
        return format!("file:///{}/{}", drive, rest);
    }
    let trimmed = raw.trim_start_matches('/');
    let rest = trimmed.split('/').map(encode_uri_segment).collect::<Vec<_>>().join("/");
    format!("file:///{}", rest)
}

fn validate_doc_url_target(root: &Path, raw_path: &str) -> Result<(PathBuf, String), String> {
    let raw = Path::new(raw_path);
    let candidate = if raw.is_absolute() { raw.to_path_buf() } else { root.join(raw) };
    if fs::symlink_metadata(&candidate).is_ok_and(|m| m.file_type().is_symlink()) {
        return Err(format!("Symlink document path is not allowed: {}", raw_path));
    }
    let resolved = resolve_lenient(&candidate);
    let ext = resolved
        .extension()
        .and_then(|e| e.to_str())
        .map(str::to_ascii_lowercase)
        .unwrap_or_default();
    if !ALLOWED_DOC_URL_EXTS.contains(&ext.as_str()) {
        let name = resolved.file_name().and_then(|n| n.to_str()).unwrap_or("");
        return Err(format!("Unsupported preview document extension: {}", name));
    }
    let rel = resolved
        .strip_prefix(root)
        .map_err(|_| format!("Document path is outside repository root: {}", raw_path))?;
    let parts: Vec<String> = rel
        .components()
        .filter_map(|c| match c {
            Component::Normal(s) => Some(s.to_string_lossy().into_owned()),
            _ => None,
        })
        .collect();
    let rel_posix = parts.join("/");
    let in_docs = parts.first().is_some_and(|p| p == "docs") && parts.len() > 1;
    let in_root = parts.len() == 1 && ALLOWED_ROOT_FILES.contains(&parts[0].as_str());
    if !in_docs && !in_root {
        return Err(format!("Document path is outside allowed preview roots: {}", rel_posix));
    }
    Ok((resolved, rel_posix))
}

fn emit_doc_error(msg: &str, as_json: bool) -> i32 {
    cli_log("doc", &format!("Error: {}", msg));
    if as_json {
        let payload = serde_json::json!({"ok": false, "error": msg});
        println!("{}", serde_json::to_string_pretty(&payload).unwrap_or_else(|_| "{}".into()));
    } else {
        println!("error: {}", msg);
    }
    1
}

fn handle_status(root: &Path, as_json: bool) -> i32 {
    let res = match compute_status(root) {
        Ok(s) => s,
        Err(e) => return emit_doc_error(&e, as_json),
    };
    cli_log("doc", &format!("status running={} host={} source={}", res.running, res.host, res.source));
    if as_json {
        println!("{}", serde_json::to_string_pretty(&res).unwrap_or_else(|_| "{}".into()));
        return 0;
    }
    let lbl = if res.running { "running" } else { "stopped" };
    let target = res.base_url.as_deref().unwrap_or(&res.host);
    println!("{}: {} ({})", lbl, target, res.source);
    0
}

fn handle_stop(root: &Path, as_json: bool) -> i32 {
    let Some(state) = read_state(root) else {
        remove_state_files(root);
        let payload = serde_json::json!({"ok": true, "stopped": false, "pid": Value::Null});
        if as_json {
            println!("{}", serde_json::to_string_pretty(&payload).unwrap_or_default());
        } else {
            println!("stopped=False pid=None");
        }
        return 0;
    };
    let (saved_host, saved_port, pid, _) = state_host_port_pid(&state);
    let owned = is_owned_doc_server(root, &state);
    let stopped = if owned { pid.is_some_and(terminate_pid) } else { false };
    remove_state_files(root);
    if stopped {
        if let (Some(ref h), Some(p)) = (saved_host, saved_port) {
            let deadline = Instant::now() + Duration::from_secs(1);
            while Instant::now() < deadline && probe_health(h, p).is_some() {
                thread::sleep(Duration::from_millis(50));
            }
        }
    }
    let pid_lbl = pid.map(|n| n.to_string()).unwrap_or_else(|| "None".into());
    cli_log("doc", &format!("stopped doc preview server (pid={}, stopped={})", pid_lbl, stopped));
    if as_json {
        let payload = serde_json::json!({"ok": true, "stopped": stopped, "pid": pid});
        println!("{}", serde_json::to_string_pretty(&payload).unwrap_or_default());
    } else {
        println!("stopped={} pid={}", if stopped { "True" } else { "False" }, pid_lbl);
    }
    0
}

fn handle_ensure(root: &Path, as_json: bool) -> i32 {
    let (target_host, source) = match resolve_preview_host() {
        Ok(v) => v,
        Err(e) => return emit_doc_error(&e, as_json),
    };
    let state = read_state(root);
    let Some(reused) = try_reuse_running(root, state.as_ref(), &target_host, source) else {
        return DELEGATE_EXIT;
    };
    cli_log("doc", &format!("reusing doc preview server at {} (pid={})", reused.base_url, reused.pid));
    if as_json {
        println!("{}", serde_json::to_string_pretty(&reused).unwrap_or_else(|_| "{}".into()));
    } else {
        println!("{} ({})", reused.base_url, reused.source);
    }
    0
}

enum BaseUrlOutcome {
    Ready(String, String),
    Delegate,
    Error(String),
}

fn resolve_url_base(root: &Path, port_opt: Option<u16>, no_start: bool) -> BaseUrlOutcome {
    if no_start {
        return match compute_status(root) {
            Err(e) => BaseUrlOutcome::Error(e),
            Ok(st) => match st.base_url.filter(|_| st.running) {
                Some(bu) => BaseUrlOutcome::Ready(bu, st.source),
                None => BaseUrlOutcome::Ready(
                    format!("http://{}:{}", st.resolved_host, port_opt.unwrap_or(DEFAULT_PORT_START)),
                    st.resolved_source,
                ),
            },
        };
    }
    let (target_host, src) = match resolve_preview_host() {
        Ok(v) => v,
        Err(e) => return BaseUrlOutcome::Error(e),
    };
    let state = read_state(root);
    match try_reuse_running(root, state.as_ref(), &target_host, src) {
        Some(reused) => BaseUrlOutcome::Ready(reused.base_url, reused.source),
        None => BaseUrlOutcome::Delegate,
    }
}

fn norm_host_cmp(host: &str) -> String {
    let cleaned = host.trim().to_ascii_lowercase();
    if cleaned == "localhost" { "127.0.0.1".to_string() } else { cleaned }
}

fn parse_http_host_port(raw_url: &str) -> Option<(String, u16, String)> {
    let trimmed = raw_url.trim();
    let (default_port, rest) = trimmed
        .strip_prefix("http://")
        .map(|r| (80u16, r))
        .or_else(|| trimmed.strip_prefix("https://").map(|r| (443u16, r)))?;
    let (auth, path_part) = match rest.split_once('/') {
        Some((a, p)) => (a, p),
        None => (rest, ""),
    };
    let (host, port) = match auth.rsplit_once(':') {
        Some((h, p)) if !h.is_empty() => (h, p.parse::<u16>().ok()?),
        _ => (auth, default_port),
    };
    if host.is_empty() {
        return None;
    }
    Some((norm_host_cmp(host), port, path_part.trim_matches('/').to_string()))
}

fn parse_serve_https_origin(web_host: &str, tcp_map: Option<&Map<String, Value>>) -> Option<String> {
    let raw = web_host.trim();
    if raw.is_empty() {
        return None;
    }
    let (dns_name, port_str) = match raw.rsplit_once(':') {
        Some((d, p)) if !d.is_empty() && !p.is_empty() && p.chars().all(|c| c.is_ascii_digit()) => (d, p),
        _ => (raw, "443"),
    };
    if let Some(tcp) = tcp_map {
        let is_https = tcp
            .get(port_str)
            .and_then(Value::as_object)
            .and_then(|o| o.get("HTTPS"))
            .and_then(Value::as_bool)
            == Some(true);
        if !is_https {
            return None;
        }
    } else if port_str != "443" {
        return None;
    }
    Some(if port_str == "443" {
        format!("https://{}", dns_name)
    } else {
        format!("https://{}:{}", dns_name, port_str)
    })
}

fn parse_tailscale_serve_mounts_json(raw_json: &str, base_port: u16) -> Vec<ServeMount> {
    let Ok(Value::Object(root)) = serde_json::from_str::<Value>(raw_json) else {
        return Vec::new();
    };
    let tcp_map = root.get("TCP").and_then(Value::as_object);
    let Some(web_map) = root.get("Web").and_then(Value::as_object) else {
        return Vec::new();
    };
    let mut mounts = Vec::new();
    for (web_host, web_cfg) in web_map {
        let Some(origin) = parse_serve_https_origin(web_host, tcp_map) else { continue };
        let Some(handlers) = web_cfg.get("Handlers").and_then(Value::as_object) else { continue };
        for (mount_key, handler_cfg) in handlers {
            let Some(proxy_str) = handler_cfg.get("Proxy").and_then(Value::as_str) else { continue };
            let Some((_, proxy_port, proxy_prefix)) = parse_http_host_port(proxy_str) else { continue };
            if proxy_port != base_port {
                continue;
            }
            let mount_clean = mount_key.trim_matches('/');
            let mount_norm = if mount_clean.is_empty() { String::new() } else { format!("/{}", mount_clean) };
            mounts.push(ServeMount { origin: origin.clone(), mount_norm, proxy_prefix });
        }
    }
    mounts
}

fn parse_windows_path_mounts_json(raw_json: &str) -> Vec<WindowsPathMount> {
    let Ok(Value::Object(root)) = serde_json::from_str::<Value>(raw_json) else {
        return Vec::new();
    };
    let Some(web_map) = root.get("Web").and_then(Value::as_object) else {
        return Vec::new();
    };
    let mut mounts = Vec::new();
    for (web_host, web_cfg) in web_map {
        let Some(handlers) = web_cfg.get("Handlers").and_then(Value::as_object) else { continue };
        for (mount_key, handler_cfg) in handlers {
            if handler_cfg.get("Proxy").and_then(Value::as_str).is_some() {
                continue;
            }
            let raw_path = handler_cfg
                .get("Path")
                .or_else(|| handler_cfg.get("File"))
                .and_then(Value::as_str)
                .map(str::trim)
                .filter(|s| !s.is_empty());
            let Some(path_str) = raw_path else { continue };
            let clean = mount_key.trim().trim_matches('/');
            let mount_norm = if clean.is_empty() { "/".to_string() } else { format!("/{}", clean) };
            mounts.push(WindowsPathMount {
                host: web_host.clone(),
                mount: mount_norm,
                path: path_str.to_string(),
            });
        }
    }
    mounts.sort_by(|a, b| (&a.host, &a.mount, &a.path).cmp(&(&b.host, &b.mount, &b.path)));
    mounts
}

fn detect_windows_tailscale_path_mounts() -> Vec<WindowsPathMount> {
    if !cfg!(windows) {
        return Vec::new();
    }
    let Some(exe) = find_tailscale_exe() else { return Vec::new(); };
    let Some(stdout) = run_tailscale_cmd(&exe, &["serve", "status", "--json"]) else {
        return Vec::new();
    };
    parse_windows_path_mounts_json(&stdout)
}

fn build_windows_proxy_hint(mounts: &[WindowsPathMount], port: u16) -> Option<String> {
    let first = mounts.first()?;
    let prefix_arg = if first.mount == "/" {
        String::new()
    } else {
        format!(" --prefix {}", first.mount)
    };
    Some(format!(
        "Windows Tailscale Path mount {} requires Admin UAC (401 Unauthorized); serve locally over HTTP loopback instead: python3 scripts/tdq_doc_server.py serve --host 127.0.0.1 --port {}{} --root \"{}\" && tailscale serve --bg --set-path {} http://127.0.0.1:{}",
        first.mount, port, prefix_arg, first.path, first.mount, port
    ))
}

fn detect_tailscale_serve_mounts(base_url: &str) -> Vec<ServeMount> {
    let Some((_, base_port, _)) = parse_http_host_port(base_url) else {
        return Vec::new();
    };
    let Some(exe) = find_tailscale_exe() else {
        return Vec::new();
    };
    let Some(stdout) = run_tailscale_cmd(&exe, &["serve", "status", "--json"]) else {
        return Vec::new();
    };
    parse_tailscale_serve_mounts_json(&stdout, base_port)
}

fn match_tailscale_serve_url(rel_posix: &str, mounts: &[ServeMount]) -> Option<String> {
    let mut best: Option<(usize, usize, &ServeMount, &str)> = None;
    for m in mounts {
        let suffix = if m.proxy_prefix.is_empty() {
            rel_posix
        } else if rel_posix == m.proxy_prefix {
            ""
        } else if let Some(rest) = rel_posix.strip_prefix(&format!("{}/", m.proxy_prefix)) {
            rest
        } else {
            continue;
        };
        let key = (m.proxy_prefix.len(), m.mount_norm.len());
        let replace = match best {
            None => true,
            Some((bp, bm, b_mount, _)) => {
                key > (bp, bm)
                    || (key == (bp, bm) && (&m.origin, &m.mount_norm) < (&b_mount.origin, &b_mount.mount_norm))
            }
        };
        if replace {
            best = Some((key.0, key.1, m, suffix));
        }
    }
    let (_, _, m, suffix) = best?;
    let encoded_suffix = suffix
        .split('/')
        .filter(|s| !s.is_empty())
        .map(encode_uri_segment)
        .collect::<Vec<_>>()
        .join("/");
    let base_mount = format!("{}{}", m.origin, m.mount_norm);
    Some(if encoded_suffix.is_empty() {
        base_mount
    } else {
        format!("{}/{}", base_mount, encoded_suffix)
    })
}

fn build_url_entries(validated: Vec<(PathBuf, String)>, base_url: &str, source: &str) -> Vec<DocUrlEntry> {
    let trimmed_base = base_url.trim_end_matches('/');
    let serve_mounts = detect_tailscale_serve_mounts(trimmed_base);
    validated
        .into_iter()
        .map(|(resolved_path, rel_posix)| {
            let encoded_rel = rel_posix.split('/').map(encode_uri_segment).collect::<Vec<_>>().join("/");
            let file_uri = path_to_file_uri(&resolved_path);
            let http_url = format!("{}/{}", trimmed_base, encoded_rel);
            let basename = resolved_path.file_name().and_then(|n| n.to_str()).unwrap_or("");
            let base_pair = format!("[{}]({}) \u{00b7} [URL]({})", basename, file_uri, http_url);
            let tailscale_url = match_tailscale_serve_url(&rel_posix, &serve_mounts);
            let markdown_pair = match &tailscale_url {
                Some(ts_url) => format!("{} \u{00b7} [Tailscale]({})", base_pair, ts_url),
                None => base_pair,
            };
            DocUrlEntry {
                path: resolved_path.to_string_lossy().into_owned(),
                relative_path: rel_posix,
                file_uri,
                http_url,
                source: source.to_string(),
                markdown_pair,
                tailscale_url,
            }
        })
        .collect()
}

fn handle_url(root: &Path, paths: &[String], port_opt: Option<u16>, no_start: bool, as_json: bool) -> i32 {
    let mut validated = Vec::with_capacity(paths.len());
    for raw in paths {
        match validate_doc_url_target(root, raw) {
            Ok(v) => validated.push(v),
            Err(e) => return emit_doc_error(&e, as_json),
        }
    }
    let (base_url, source) = match resolve_url_base(root, port_opt, no_start) {
        BaseUrlOutcome::Ready(bu, src) => (bu, src),
        BaseUrlOutcome::Delegate => return DELEGATE_EXIT,
        BaseUrlOutcome::Error(e) => return emit_doc_error(&e, as_json),
    };
    let entries = build_url_entries(validated, &base_url, &source);
    cli_log("doc", &format!("generated {} preview URL(s)", entries.len()));
    if as_json {
        let payload = serde_json::json!({"ok": true, "urls": entries});
        println!("{}", serde_json::to_string_pretty(&payload).unwrap_or_else(|_| "{}".into()));
    } else {
        for item in &entries {
            println!("{}", item.markdown_pair);
        }
    }
    0
}

fn parse_root_json_flags(args: &[String]) -> Option<(Option<String>, bool)> {
    let (mut root, mut as_json, mut i) = (None, false, 0);
    while i < args.len() {
        match args[i].as_str() {
            "-h" | "--help" => return None,
            "--json" => { as_json = true; i += 1; }
            "--root" if i + 1 < args.len() => { root = Some(args[i + 1].clone()); i += 2; }
            s if s.starts_with("--root=") => { root = Some(s[7..].to_string()); i += 1; }
            _ => return None,
        }
    }
    Some((root, as_json))
}

fn parse_ensure_flags(args: &[String]) -> Option<(Option<String>, bool)> {
    let (mut root, mut as_json, mut i) = (None, false, 0);
    while i < args.len() {
        match args[i].as_str() {
            "-h" | "--help" => return None,
            "--json" => { as_json = true; i += 1; }
            "--root" if i + 1 < args.len() => { root = Some(args[i + 1].clone()); i += 2; }
            s if s.starts_with("--root=") => { root = Some(s[7..].to_string()); i += 1; }
            "--port" if i + 1 < args.len() => {
                let p = args[i + 1].parse::<u16>().ok()?;
                validate_doc_port(p).ok()?;
                i += 2;
            }
            s if s.starts_with("--port=") => {
                let p = s[7..].parse::<u16>().ok()?;
                validate_doc_port(p).ok()?;
                i += 1;
            }
            _ => return None,
        }
    }
    Some((root, as_json))
}

fn parse_url_flags(args: &[String]) -> Option<DocSubcmd> {
    let (mut paths, mut root, mut port, mut no_start, mut as_json, mut i) =
        (Vec::new(), None, None, false, false, 0);
    while i < args.len() {
        match args[i].as_str() {
            "-h" | "--help" => return None,
            "--json" => { as_json = true; i += 1; }
            "--no-start" => { no_start = true; i += 1; }
            "--root" if i + 1 < args.len() => { root = Some(args[i + 1].clone()); i += 2; }
            s if s.starts_with("--root=") => { root = Some(s[7..].to_string()); i += 1; }
            "--port" if i + 1 < args.len() => {
                let p = validate_doc_port(args[i + 1].parse::<u16>().ok()?).ok()?;
                port = Some(p);
                i += 2;
            }
            s if s.starts_with("--port=") => {
                let p = validate_doc_port(s[7..].parse::<u16>().ok()?).ok()?;
                port = Some(p);
                i += 1;
            }
            s if s.starts_with('-') => return None,
            val => { paths.push(val.to_string()); i += 1; }
        }
    }
    if paths.is_empty() {
        return None;
    }
    Some(DocSubcmd::Url { paths, root, port, no_start, as_json })
}

fn parse_doc_args(args: &[String]) -> Option<DocSubcmd> {
    let sub = args.first()?.as_str();
    let rest = &args[1..];
    match sub {
        "status" => {
            let (root, as_json) = parse_root_json_flags(rest)?;
            Some(DocSubcmd::Status { root, as_json })
        }
        "stop" => {
            let (root, as_json) = parse_root_json_flags(rest)?;
            Some(DocSubcmd::Stop { root, as_json })
        }
        "ensure" => {
            let (root, as_json) = parse_ensure_flags(rest)?;
            Some(DocSubcmd::Ensure { root, as_json })
        }
        "url" => parse_url_flags(rest),
        _ => None,
    }
}

/// Execute `tdq doc ...`, delegating `serve`, `_serve-bg`, `--help`, or cold daemon startup (`20`).
pub fn run_doc_cmd(args: &[String], default_root: &Path) -> i32 {
    let Some(cmd) = parse_doc_args(args) else {
        return DELEGATE_EXIT;
    };
    let (root_opt, as_json) = match &cmd {
        DocSubcmd::Status { root, as_json }
        | DocSubcmd::Stop { root, as_json }
        | DocSubcmd::Ensure { root, as_json, .. }
        | DocSubcmd::Url { root, as_json, .. } => (root.as_deref(), *as_json),
    };
    let raw_root = resolve_cli_cwd(root_opt, default_root);
    let root = match validate_repo_root(&raw_root) {
        Ok(r) => r,
        Err(e) => return emit_doc_error(&e, as_json),
    };
    match cmd {
        DocSubcmd::Status { as_json, .. } => handle_status(&root, as_json),
        DocSubcmd::Stop { as_json, .. } => handle_stop(&root, as_json),
        DocSubcmd::Ensure { as_json, .. } => handle_ensure(&root, as_json),
        DocSubcmd::Url { paths, port, no_start, as_json, .. } => {
            handle_url(&root, &paths, port, no_start, as_json)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_validate_bind_host_ranges() {
        assert_eq!(validate_bind_host("127.0.0.1").unwrap(), "127.0.0.1");
        assert_eq!(validate_bind_host("100.70.184.78").unwrap(), "100.70.184.78");
        assert_eq!(validate_bind_host("192.168.10.188").unwrap(), "192.168.10.188");
        assert_eq!(validate_bind_host("10.0.0.1").unwrap(), "10.0.0.1");
        assert_eq!(validate_bind_host("172.16.0.1").unwrap(), "172.16.0.1");
        for bad in ["0.0.0.0", "8.8.8.8", "localhost", "100.63.255.255", "100.128.0.1", "172.32.0.1", "127.0.0.2"] {
            assert!(validate_bind_host(bad).is_err(), "expected error for {}", bad);
        }
    }

    #[test]
    fn test_serve_and_help_delegate_20() {
        let tmp = env::temp_dir();
        assert_eq!(run_doc_cmd(&["serve".into(), "--help".into()], &tmp), DELEGATE_EXIT);
        assert_eq!(run_doc_cmd(&["_serve-bg".into()], &tmp), DELEGATE_EXIT);
        assert_eq!(run_doc_cmd(&["--help".into()], &tmp), DELEGATE_EXIT);
        assert_eq!(run_doc_cmd(&[], &tmp), DELEGATE_EXIT);
    }

    #[test]
    fn test_encode_uri_and_root_validation() {
        assert_eq!(encode_uri_segment("my spec.md"), "my%20spec.md");
        assert_eq!(encode_uri_segment("a+b(1).md"), "a%2Bb%281%29.md");
        let tmp = env::temp_dir().join(format!("tdq_doc_cmd_unit_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs")).unwrap();
        fs::write(tmp.join("docs").join("a.md"), "# hi\n").unwrap();
        fs::write(tmp.join(".env"), "SECRET=1\n").unwrap();
        let root = validate_repo_root(&tmp).unwrap();
        assert!(validate_doc_url_target(&root, "docs/a.md").is_ok());
        assert!(validate_doc_url_target(&root, ".env").is_err());
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_allowed_csv_tsv_webp_targets() {
        let tmp = env::temp_dir().join(format!("tdq_doc_cmd_exts_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs").join("tdq").join("artifacts")).unwrap();
        for name in ["metrics.csv", "rows.tsv", "chart.webp"] {
            fs::write(tmp.join("docs").join("tdq").join("artifacts").join(name), "ok\n").unwrap();
        }
        fs::write(tmp.join("root.csv"), "nope\n").unwrap();
        let root = validate_repo_root(&tmp).unwrap();
        for rel in [
            "docs/tdq/artifacts/metrics.csv",
            "docs/tdq/artifacts/rows.tsv",
            "docs/tdq/artifacts/chart.webp",
        ] {
            assert!(validate_doc_url_target(&root, rel).is_ok(), "expected ok for {}", rel);
        }
        assert!(validate_doc_url_target(&root, "root.csv").is_err());
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_find_tailscale_exe_fallback_and_serve_matching() {
        let tmp = env::temp_dir().join(format!("tdq_doc_cmd_ts_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(&tmp).unwrap();
        let fake_mac = tmp.join("Tailscale");
        let fake_win = tmp.join("tailscale.exe");
        fs::write(&fake_mac, "#!/bin/sh\n").unwrap();
        fs::write(&fake_win, "stub").unwrap();
        let found = find_tailscale_exe_with(Some(std::ffi::OsStr::new("")), &fake_mac, &fake_win);
        if cfg!(target_os = "macos") {
            assert_eq!(found.as_deref(), Some(fake_mac.as_path()));
        } else if cfg!(windows) {
            assert_eq!(found.as_deref(), Some(fake_win.as_path()));
        }

        let serve_json = r#"{
            "TCP": { "443": { "HTTPS": true } },
            "Web": {
                "box.tail99896.ts.net:443": {
                    "Handlers": {
                        "/tdq-workflow-reports": { "Proxy": "http://192.168.1.92:18470/docs/tdq/reports" },
                        "/tdq-workflow-spec": { "Proxy": "http://192.168.1.92:18470/docs/tdq/spec" },
                        "/docs": { "Proxy": "http://192.168.1.92:18470/docs" }
                    }
                }
            }
        }"#;
        let mounts = parse_tailscale_serve_mounts_json(serve_json, 18470);
        assert_eq!(mounts.len(), 3);
        assert_eq!(
            match_tailscale_serve_url("docs/tdq/reports/my report.html", &mounts).as_deref(),
            Some("https://box.tail99896.ts.net/tdq-workflow-reports/my%20report.html")
        );
        assert_eq!(
            match_tailscale_serve_url("docs/tdq/artifacts/demo/out.csv", &mounts).as_deref(),
            Some("https://box.tail99896.ts.net/docs/tdq/artifacts/demo/out.csv")
        );
        assert_eq!(match_tailscale_serve_url("README.md", &mounts), None);
        assert!(parse_tailscale_serve_mounts_json(serve_json, 19999).is_empty());
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_loopback_port_range_and_canonical_doc_server_state_fallback() {
        assert_eq!(validate_doc_port(18470), Ok(18470));
        assert_eq!(validate_doc_port(18490), Ok(18490));
        assert!(validate_doc_port(18469).is_err());
        assert!(validate_doc_port(18491).is_err());
        assert!(parse_url_flags(&["docs/a.md".into(), "--port".into(), "8080".into()]).is_none());

        let (listener, port) = bind_loopback_listener(None).unwrap();
        assert!((DEFAULT_PORT_START..=DEFAULT_PORT_END).contains(&port));
        assert_eq!(listener.local_addr().unwrap().ip(), Ipv4Addr::LOCALHOST);
        drop(listener);

        let tmp = env::temp_dir().join(format!("tdq_doc_state_fb_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(&tmp).unwrap();
        // Fallback read from legacy .tdq-runtime/doc-server.json
        fs::create_dir_all(tmp.join(".tdq-runtime")).unwrap();
        fs::write(
            legacy_state_file_path(&tmp),
            r#"{"host":"127.0.0.1","port":18471,"pid":999999}"#,
        )
        .unwrap();
        assert_eq!(read_state(&tmp).unwrap()["port"], 18471);

        // Canonical write to docs/tdq/.tdq-runtime/doc-server.json overrides fallback
        write_doc_state_atomic(&tmp, &serde_json::json!({"host": "127.0.0.1", "port": 18472, "pid": 888888})).unwrap();
        assert!(state_file_path(&tmp).is_file());
        assert_eq!(read_state(&tmp).unwrap()["port"], 18472);

        remove_state_files(&tmp);
        assert!(read_state(&tmp).is_none());
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_detect_windows_tailscale_path_mounts_and_proxy_hint() {
        let serve_json = r#"{
            "TCP": { "443": { "HTTPS": true } },
            "Web": {
                "unity-pc-rtx3060.tail99896.ts.net:443": {
                    "Handlers": {
                        "/vlog": { "Path": "E:\\Dịch thuật & Speech\\VTranslateDataLog" },
                        "/": { "Proxy": "http://127.0.0.1:9109" }
                    }
                }
            }
        }"#;
        let mounts = parse_windows_path_mounts_json(serve_json);
        assert_eq!(mounts.len(), 1);
        assert_eq!(mounts[0].host, "unity-pc-rtx3060.tail99896.ts.net:443");
        assert_eq!(mounts[0].mount, "/vlog");
        assert_eq!(mounts[0].path, "E:\\Dịch thuật & Speech\\VTranslateDataLog");
        let hint = build_windows_proxy_hint(&mounts, 18475).unwrap();
        assert!(hint.contains("127.0.0.1:18475"));
        assert!(hint.contains("--prefix /vlog"));

        let root_json = r#"{ "Web": { "box.ts.net:443": { "Handlers": { "/": { "Path": "E:\\Logs" } } } } }"#;
        let root_mounts = parse_windows_path_mounts_json(root_json);
        let root_hint = build_windows_proxy_hint(&root_mounts, 18475).unwrap();
        assert!(!root_hint.contains("--prefix"));
        assert!(root_hint.contains("--set-path / http://127.0.0.1:18475"));
    }

    #[test]
    fn test_try_reuse_running_rejects_prefix_and_status_preserves_prefix() {
        let tmp = env::temp_dir().join(format!("tdq_doc_prefix_parity_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(&tmp).unwrap();
        let root_canon = fs::canonicalize(&tmp).unwrap_or_else(|_| tmp.clone());

        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let port = listener.local_addr().unwrap().port();
        let body = serde_json::json!({
            "ok": true,
            "repo_root": root_canon.to_string_lossy(),
            "host": "127.0.0.1",
            "pid": 42424,
            "prefix": "/vlog",
        })
        .to_string();
        let handle = thread::spawn(move || {
            for _ in 0..3 {
                if let Ok((mut stream, _)) = listener.accept() {
                    let mut buf = [0u8; 512];
                    let _ = stream.read(&mut buf);
                    let resp = format!(
                        "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
                        body.len(),
                        body
                    );
                    let _ = stream.write_all(resp.as_bytes());
                }
            }
        });

        // 1) State with prefix rejects reuse before probing; health with prefix rejects reuse too
        let state_with_prefix = serde_json::json!({"host": "127.0.0.1", "port": port, "pid": 42424, "prefix": "/vlog"});
        assert!(try_reuse_running(&root_canon, state_with_prefix.as_object(), "127.0.0.1", "loopback").is_none());

        let state_no_prefix = serde_json::json!({"host": "127.0.0.1", "port": port, "pid": 42424});
        assert!(try_reuse_running(&root_canon, state_no_prefix.as_object(), "127.0.0.1", "loopback").is_none());

        // 2) compute_status appends active /vlog prefix to base_url
        write_doc_state_atomic(&root_canon, &state_with_prefix).unwrap();
        let st = compute_status(&root_canon).unwrap();
        assert_eq!(st.base_url.as_deref(), Some(format!("http://127.0.0.1:{}/vlog", port).as_str()));

        let _ = TcpStream::connect(("127.0.0.1", port));
        let _ = handle.join();
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_non_windows_never_probes_windows_tailscale_path_mounts() {
        if cfg!(windows) {
            return;
        }
        assert!(detect_windows_tailscale_path_mounts().is_empty());
        let tmp = env::temp_dir().join(format!("tdq_doc_nonwin_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(&tmp).unwrap();
        let root = validate_repo_root(&tmp).unwrap();
        let st = compute_status(&root).unwrap();
        assert!(st.windows_path_mounts.is_empty());
        assert!(st.proxy_hint.is_none());
        let _ = fs::remove_dir_all(&tmp);
    }

    #[cfg(unix)]
    #[test]
    fn test_tailscale_probe_60s_ttl_cache_hit_and_expiry() {
        use std::os::unix::fs::PermissionsExt;

        let tmp = env::temp_dir().join(format!("tdq_doc_ts_cache_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(&tmp).unwrap();
        let counter_file = tmp.join("calls.txt");
        let stub = tmp.join("tailscale");
        let script = format!(
            "#!/bin/sh\necho x >> \"{}\"\nprintf '{{\"BackendState\":\"Running\",\"Self\":{{\"TailscaleIPs\":[\"100.70.184.78\"]}}}}\\n'\n",
            counter_file.display()
        );
        fs::write(&stub, script).unwrap();
        fs::set_permissions(&stub, fs::Permissions::from_mode(0o755)).unwrap();
        let cache_file = tmp.join("ts_cache.json");

        let r1 = run_tailscale_cmd_with_cache(&stub, &["status", "--json"], &cache_file, 1000.0);
        let r2 = run_tailscale_cmd_with_cache(&stub, &["status", "--json"], &cache_file, 1020.0);
        assert!(r1.is_some());
        assert_eq!(r1, r2);
        let calls_after_hit = fs::read_to_string(&counter_file).unwrap().lines().count();
        assert_eq!(calls_after_hit, 1);

        let r3 = run_tailscale_cmd_with_cache(&stub, &["status", "--json"], &cache_file, 1061.0);
        assert_eq!(r3, r1);
        let calls_after_expiry = fs::read_to_string(&counter_file).unwrap().lines().count();
        assert_eq!(calls_after_expiry, 2);
        let _ = fs::remove_dir_all(&tmp);
    }
}
