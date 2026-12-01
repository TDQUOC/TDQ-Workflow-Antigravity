//! Rust CLI implementation for `tdq doc url|status|stop|ensure` (`tdq_doc_server.py`).

use crate::cli::{cli_log, resolve_cli_cwd, DELEGATE_EXIT};
use serde::Serialize;
use serde_json::{Map, Value};
use std::env;
use std::fs;
use std::io::{Read, Write};
use std::net::{Ipv4Addr, SocketAddr, TcpStream, ToSocketAddrs, UdpSocket};
use std::path::{Component, Path, PathBuf};
use std::process::{Command, Stdio};
use std::thread;
use std::time::{Duration, Instant};

#[cfg(windows)]
use std::os::windows::process::CommandExt;

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

const DEFAULT_PORT_START: u16 = 18470;
const HEALTH_TIMEOUT: Duration = Duration::from_millis(250);
const ALLOWED_ROOT_FILES: &[&str] = &["README.md", "CHANGELOG.md"];
const ALLOWED_DOC_URL_EXTS: &[&str] = &["html", "htm", "md"];

#[derive(Debug, Serialize)]
struct DocUrlEntry {
    path: String,
    relative_path: String,
    file_uri: String,
    http_url: String,
    source: String,
    markdown_pair: String,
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

fn detect_tailscale_ipv4() -> Option<String> {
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
    if let Some(ts) = detect_tailscale_ipv4() {
        return Ok((ts, "tailscale"));
    }
    if let Some(lan) = detect_lan_ipv4() {
        return Ok((lan, "lan"));
    }
    Ok(("127.0.0.1".to_string(), "loopback"))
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
    root.join(".tdq-runtime").join("doc-server.json")
}

fn read_state(root: &Path) -> Option<Map<String, Value>> {
    let path = state_file_path(root);
    if !path.is_file() {
        return None;
    }
    match fs::read_to_string(&path).and_then(|s| {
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
    if pid <= 0 || pid == std::process::id() as i64 {
        return false;
    }
    let mut cmd = if cfg!(windows) {
        let mut c = Command::new("taskkill");
        c.args(["/PID", &pid.to_string(), "/F"]);
        #[cfg(windows)]
        c.creation_flags(CREATE_NO_WINDOW);
        c
    } else {
        let mut c = Command::new("kill");
        c.args(["-TERM", &pid.to_string()]);
        c
    };
    cmd.stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status()
        .is_ok_and(|s| s.success())
}

fn try_reuse_running(root: &Path, state: Option<&Map<String, Value>>, target_host: &str, source: &str) -> Option<EnsurePayload> {
    let st = state?;
    let (Some(saved_host), Some(saved_port), saved_pid, _) = state_host_port_pid(st) else {
        return None;
    };
    if saved_host != target_host {
        return None;
    }
    let health = probe_health(&saved_host, saved_port)?;
    let h_root = health.get("repo_root").and_then(|v| v.as_str()).unwrap_or("");
    let h_host = health.get("host").and_then(|v| v.as_str()).unwrap_or("");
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
    if let (Some(ref h), Some(p)) = (&saved_host, saved_port) {
        if let Some(health) = probe_health(h, p) {
            let h_root = health.get("repo_root").and_then(|v| v.as_str()).unwrap_or("");
            alive = same_repo_root(h_root, root);
        }
    }
    let host = if alive { saved_host.clone().unwrap_or_else(|| res_host.clone()) } else { res_host.clone() };
    let source = if alive {
        saved_src.unwrap_or_else(|| classify_host_source(&host).to_string())
    } else {
        res_src.to_string()
    };
    let base_url = if alive {
        saved_port.map(|p| format!("http://{}:{}", host, p))
    } else {
        None
    };
    let host_matches = alive && saved_host.as_deref() == Some(res_host.as_str());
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
    let spath = state_file_path(root);
    let Some(state) = read_state(root) else {
        let _ = fs::remove_file(&spath);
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
    let _ = fs::remove_file(&spath);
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

fn build_url_entries(validated: Vec<(PathBuf, String)>, base_url: &str, source: &str) -> Vec<DocUrlEntry> {
    let trimmed_base = base_url.trim_end_matches('/');
    validated
        .into_iter()
        .map(|(resolved_path, rel_posix)| {
            let encoded_rel = rel_posix.split('/').map(encode_uri_segment).collect::<Vec<_>>().join("/");
            let file_uri = path_to_file_uri(&resolved_path);
            let http_url = format!("{}/{}", trimmed_base, encoded_rel);
            let basename = resolved_path.file_name().and_then(|n| n.to_str()).unwrap_or("");
            DocUrlEntry {
                path: resolved_path.to_string_lossy().into_owned(),
                relative_path: rel_posix,
                file_uri: file_uri.clone(),
                http_url: http_url.clone(),
                source: source.to_string(),
                markdown_pair: format!("[{}]({}) \u{00b7} [URL]({})", basename, file_uri, http_url),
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
            "--port" if i + 1 < args.len() => { let _ = args[i + 1].parse::<u16>().ok()?; i += 2; }
            s if s.starts_with("--port=") => { let _ = s[7..].parse::<u16>().ok()?; i += 1; }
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
            "--port" if i + 1 < args.len() => { port = Some(args[i + 1].parse::<u16>().ok()?); i += 2; }
            s if s.starts_with("--port=") => { port = Some(s[7..].parse::<u16>().ok()?); i += 1; }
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
}
