#!/usr/bin/env python3
"""Read-only Document Preview Server and Tailscale/LAN URL Resolver.

Provides:
- 3-tier IPv4 host resolution: TDQ_PREVIEW_HOST override -> Tailscale CGNAT
  (100.64.0.0/10) -> RFC 1918 LAN -> loopback (127.0.0.1).
- Strict read-only HTTP server bound to a single validated private/Tailscale/loopback
  IPv4 (never 0.0.0.0), serving only docs/ and allowlisted root Markdown files.
- Friendly UTF-8 HTML reader for Markdown files with XSS escaping and ?raw=1 mode.
- Single-instance detached daemon lifecycle tracked in .tdq-runtime/doc-server.json.
- CLI subcommands: ensure, url, status, stop, _serve-bg.

Strictly stdlib-only. Env: TDQ_LOG=0 disables ISO-8601 stderr logging.
"""
from __future__ import annotations

import argparse
import contextlib
import html
import http.client
import ipaddress
import json
import os
import platform
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from collections.abc import Mapping, Sequence
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)
import utf8_io  # noqa: E402

utf8_io.force_utf8()

DEFAULT_PORT_START = 18470
DEFAULT_PORT_END = 18490
_MAX_TCP_PORT = 65535
_TAILSCALE_TIMEOUT_S = 2
_TAILSCALE_CACHE_TTL_S = 60.0
_TAILSCALE_CACHE_MAX_ENTRIES = 32
_HEALTH_PROBE_TIMEOUT_S = 0.5
_STARTUP_WAIT_S = 3.0
_LOOPBACK_IP = "127.0.0.1"
_MACOS_TAILSCALE_EXE = Path("/Applications/Tailscale.app/Contents/MacOS/Tailscale")
_WINDOWS_TAILSCALE_EXE = Path(r"C:\Program Files\Tailscale\tailscale.exe")

_TAILSCALE_NET = ipaddress.IPv4Network("100.64.0.0/10")
_RFC1918_NETS = (
    ipaddress.IPv4Network("10.0.0.0/8"),
    ipaddress.IPv4Network("172.16.0.0/12"),
    ipaddress.IPv4Network("192.168.0.0/16"),
)
_ALLOWED_ROOT_FILES = frozenset({"README.md", "CHANGELOG.md"})
_ALLOWED_DOC_URL_EXTS = frozenset({".html", ".htm", ".md", ".csv", ".tsv", ".webp"})
_ALLOWED_EXTENSIONS = frozenset({
    ".html",
    ".htm",
    ".md",
    ".css",
    ".js",
    ".mjs",
    ".json",
    ".csv",
    ".tsv",
    ".svg",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".ico",
    ".txt",
})
_MIME_TYPES: dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".htm": "text/html; charset=utf-8",
    ".md": "text/markdown; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".csv": "text/csv; charset=utf-8",
    ".tsv": "text/tab-separated-values; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".txt": "text/plain; charset=utf-8",
}

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$")
_UNORDERED_ITEM_RE = re.compile(r"^\s*[-*+]\s+(.*)$")
_ORDERED_ITEM_RE = re.compile(r"^\s*\d+\.\s+(.*)$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)*\|?\s*$")
_INLINE_CODE_SPLIT_RE = re.compile(r"`([^`\n]+)`")
_MD_LINK_RE = re.compile(r"\[([^\[\]\n]+)\]\(((?:[^()\n]+|\([^()\n]*\))+)\)")
_BOLD_RE = re.compile(r"\*\*([^*\n]+)\*\*")
_CONTROL_RE = re.compile(r"[\x00-\x20]+")
_SCHEME_PREFIX_RE = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*):")

_READER_CSS = """
:root {
  --bg: #ffffff; --fg: #1b1f23; --muted: #57606a; --border: #d0d7de;
  --bar: #f6f8fa; --code-bg: #f3f4f6; --accent: #0969da; --quote: #eef2f6;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #0d1117; --fg: #e6edf3; --muted: #8b949e; --border: #30363d;
    --bar: #161b22; --code-bg: #1c2128; --accent: #58a6ff; --quote: #161b22;
  }
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--bg); color: var(--fg);
  font: 16px/1.65 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
}
.topbar {
  position: sticky; top: 0; display: flex; justify-content: space-between;
  align-items: center; gap: 12px; padding: 12px 24px;
  background: var(--bar); border-bottom: 1px solid var(--border);
}
.topbar-title { font-weight: 600; word-break: break-word; }
.raw-link {
  color: var(--accent); text-decoration: none; font-size: 14px;
  padding: 4px 10px; border: 1px solid var(--border); border-radius: 6px;
  white-space: nowrap;
}
.raw-link:hover { text-decoration: underline; }
main { max-width: 920px; margin: 0 auto; padding: 24px 24px 56px; }
h1, h2, h3, h4 { line-height: 1.3; margin-top: 1.4em; }
h1, h2 { border-bottom: 1px solid var(--border); padding-bottom: 0.25em; }
a { color: var(--accent); }
blockquote {
  margin: 16px 0; padding: 10px 16px; background: var(--quote);
  border-left: 4px solid var(--accent); color: var(--muted);
}
code {
  background: var(--code-bg); padding: 2px 6px; border-radius: 4px;
  font: 14px/1.45 ui-monospace, SFMono-Regular, Consolas, monospace;
}
pre.code {
  background: var(--code-bg); padding: 14px 16px; border-radius: 8px;
  border: 1px solid var(--border); overflow-x: auto;
}
pre.code code { background: transparent; padding: 0; }
pre.mermaid-src { border-left: 4px solid var(--accent); }
table { border-collapse: collapse; width: 100%; margin: 16px 0; }
th, td { border: 1px solid var(--border); padding: 8px 12px; text-align: left; }
th { background: var(--bar); }
""".strip()


def _configure_utf8_streams() -> None:
    """Ensure stdout and stderr emit UTF-8 cleanly via shared utf8_io helper."""
    utf8_io.force_utf8()


def _log_enabled() -> bool:
    """Return True unless stderr logging is disabled via TDQ_LOG=0."""
    return os.environ.get("TDQ_LOG", "1") != "0"


def _now_iso() -> str:
    """Return current local ISO-8601 timestamp without microseconds."""
    return datetime.now().replace(microsecond=0).isoformat()


def _log(message: str) -> None:
    """Emit one ISO-8601 log line to stderr unless muted by TDQ_LOG=0."""
    if _log_enabled():
        print(f"[{_now_iso()}] tdq_doc_server: {message}", file=sys.stderr)


def _parse_ipv4(raw: str) -> ipaddress.IPv4Address | None:
    """Parse strict IPv4 string or return None on invalid input."""
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    try:
        return ipaddress.IPv4Address(cleaned)
    except ValueError:
        return None


def _is_tailscale_ipv4(addr: ipaddress.IPv4Address) -> bool:
    """Return True when addr is inside Tailscale CGNAT 100.64.0.0/10."""
    return addr in _TAILSCALE_NET


def _is_rfc1918_ipv4(addr: ipaddress.IPv4Address) -> bool:
    """Return True when addr is inside RFC 1918 private IPv4 ranges."""
    return any(addr in net for net in _RFC1918_NETS)


def _is_valid_lan_ipv4(addr: ipaddress.IPv4Address) -> bool:
    """Return True for private RFC 1918 IPv4 excluding loopback, link-local, CGNAT."""
    return (
        addr.is_private
        and _is_rfc1918_ipv4(addr)
        and not addr.is_loopback
        and not addr.is_link_local
        and not _is_tailscale_ipv4(addr)
    )


def _classify_host_source(host: str) -> str:
    """Classify a validated IPv4 host as tailscale, lan, loopback, or custom."""
    addr = _parse_ipv4(host)
    if addr is None:
        return "custom"
    if str(addr) == _LOOPBACK_IP:
        return "loopback"
    if _is_tailscale_ipv4(addr):
        return "tailscale"
    if _is_rfc1918_ipv4(addr):
        return "lan"
    return "custom"


def validate_bind_host(host: str) -> str:
    """Validate that host is a single IPv4 in Tailscale CGNAT, RFC 1918, or 127.0.0.1."""
    addr = _parse_ipv4(host)
    if addr is None:
        raise ValueError(f"Invalid IPv4 bind host: {host!r}")
    if str(addr) == _LOOPBACK_IP or _is_tailscale_ipv4(addr) or _is_rfc1918_ipv4(addr):
        return str(addr)
    raise ValueError(
        f"Bind host {addr} is rejected; only 100.64.0.0/10, RFC 1918, or 127.0.0.1 allowed",
    )


def _find_tailscale_exe() -> str | None:
    """Locate the tailscale CLI binary on PATH or macOS/Windows install directories."""
    found = shutil.which("tailscale")
    if found:
        return found
    sys_name = platform.system()
    if sys_name == "Darwin" and _MACOS_TAILSCALE_EXE.is_file():
        return str(_MACOS_TAILSCALE_EXE)
    if sys_name == "Windows" and _WINDOWS_TAILSCALE_EXE.is_file():
        return str(_WINDOWS_TAILSCALE_EXE)
    return None


def _run_tailscale_cmd(cmd: list[str]) -> subprocess.CompletedProcess[str] | None:
    """Execute a short-lived tailscale CLI command with a 2-second timeout."""
    kwargs: dict[str, Any] = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": _TAILSCALE_TIMEOUT_S,
        "check": False,
    }
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        return subprocess.run(cmd, **kwargs)  # noqa: S603
    except (OSError, subprocess.SubprocessError) as exc:
        _log(f"Tailscale probe failed ({cmd[1] if len(cmd) > 1 else cmd[0]}): {exc}")
        return None


def _tailscale_cache_path() -> Path:
    """Return on-disk path for the 60s Tailscale probe TTL cache."""
    base = os.environ.get("TDQ_TAILSCALE_CACHE_DIR", "").strip() or tempfile.gettempdir()
    return Path(base) / "tdq-tailscale-probe-cache.json"


def _tailscale_cache_key(cmd: Sequence[str]) -> str:
    """Build cache key from binary path, stat (size, mtime_ns), and command args."""
    exe = str(cmd[0]) if cmd else ""
    try:
        st = os.stat(exe)
        size, mtime_ns = st.st_size, st.st_mtime_ns
    except OSError:
        size, mtime_ns = 0, 0
    joined_args = "\x1f".join(str(a) for a in cmd[1:])
    return f"{exe}|{size}|{mtime_ns}|{joined_args}"


def _read_tailscale_cache(
    cache_path: Path, key: str, now_s: float
) -> subprocess.CompletedProcess[str] | None:
    """Return cached CompletedProcess when unexpired (< 60s), else None."""
    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        entries = data.get("entries") if isinstance(data, dict) else None
        entry = entries.get(key) if isinstance(entries, dict) else None
        if not isinstance(entry, dict):
            return None
        ts = entry.get("ts")
        if not isinstance(ts, (int, float)) or not (0.0 <= now_s - float(ts) < _TAILSCALE_CACHE_TTL_S):
            return None
        rc = 0 if entry.get("ok") is True else int(entry.get("rc", 1))
        stdout = str(entry.get("stdout") or "")
        return subprocess.CompletedProcess([], rc, stdout=stdout, stderr="")
    except (OSError, ValueError, TypeError):
        return None


def _write_tailscale_cache(
    cache_path: Path, key: str, now_s: float, proc: subprocess.CompletedProcess[str]
) -> None:
    """Atomically store a completed tailscale probe output in the 60s TTL cache."""
    entries: dict[str, Any] = {}
    try:
        old = json.loads(cache_path.read_text(encoding="utf-8"))
        if isinstance(old, dict) and isinstance(old.get("entries"), dict):
            entries = dict(old["entries"])
    except (OSError, ValueError):
        pass
    entries.pop(key, None)
    entries[key] = {"ts": now_s, "ok": proc.returncode == 0, "rc": proc.returncode, "stdout": proc.stdout or ""}
    if len(entries) > _TAILSCALE_CACHE_MAX_ENTRIES:
        keep = list(entries.keys())[-_TAILSCALE_CACHE_MAX_ENTRIES:]
        entries = {k: entries[k] for k in keep}
    tmp_path: Path | None = None
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        fd, raw_tmp = tempfile.mkstemp(dir=str(cache_path.parent), prefix=".ts-cache-", suffix=".tmp")
        tmp_path = Path(raw_tmp)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"entries": entries}, fh)
        os.replace(tmp_path, cache_path)
    except OSError as exc:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
        _log(f"Tailscale cache write skipped: {exc}")


def _run_tailscale_cmd_cached(cmd: list[str]) -> subprocess.CompletedProcess[str] | None:
    """Execute read-only tailscale probe with a 60s disk TTL cache."""
    if os.environ.get("TDQ_TAILSCALE_CACHE", "1") == "0":
        return _run_tailscale_cmd(cmd)
    cache_path = _tailscale_cache_path()
    key = _tailscale_cache_key(cmd)
    now_s = time.time()
    cached = _read_tailscale_cache(cache_path, key, now_s)
    if cached is not None:
        return subprocess.CompletedProcess(cmd, cached.returncode, stdout=cached.stdout, stderr="")
    proc = _run_tailscale_cmd(cmd)
    if proc is not None:
        _write_tailscale_cache(cache_path, key, now_s, proc)
    return proc


def _extract_tailscale_status_ip(data: dict[str, Any]) -> str | None:
    """Extract the first 100.64.0.0/10 IPv4 from a Tailscale status JSON payload."""
    self_info = data.get("Self")
    raw_ips = self_info.get("TailscaleIPs") if isinstance(self_info, dict) else None
    if not isinstance(raw_ips, list):
        return None
    for raw_ip in raw_ips:
        addr = _parse_ipv4(str(raw_ip))
        if addr is not None and _is_tailscale_ipv4(addr):
            return str(addr)
    return None


def _tailscale_ip_from_status(exe: str) -> tuple[str, str | None]:
    """Inspect `tailscale status --json`; return (state, ipv4_or_none)."""
    proc = _run_tailscale_cmd_cached([exe, "status", "--json"])
    if proc is None or proc.returncode != 0:
        return "error", None
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return "error", None
    if not isinstance(data, dict):
        return "error", None
    backend_state = data.get("BackendState")
    if isinstance(backend_state, str) and backend_state != "Running":
        return "stopped", None
    if backend_state == "Running":
        ip_addr = _extract_tailscale_status_ip(data)
        return ("running", ip_addr) if ip_addr else ("error", None)
    return "error", None


def _tailscale_ip_from_cli(exe: str) -> str | None:
    """Query `tailscale ip -4` and return the first 100.64.0.0/10 address."""
    proc = _run_tailscale_cmd_cached([exe, "ip", "-4"])
    if proc is None or proc.returncode != 0:
        return None
    for line in proc.stdout.splitlines():
        addr = _parse_ipv4(line)
        if addr is not None and _is_tailscale_ipv4(addr):
            return str(addr)
    return None


def _tailscale_ip_from_interfaces() -> str | None:
    """Scan local hostname IPv4 addresses for a Tailscale 100.64.0.0/10 address."""
    try:
        entries = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    except OSError:
        return None
    for entry in entries:
        sockaddr = entry[4]
        if not sockaddr:
            continue
        addr = _parse_ipv4(str(sockaddr[0]))
        if addr is not None and _is_tailscale_ipv4(addr):
            return str(addr)
    return None


def _detect_tailscale_ipv4() -> str | None:
    """Detect active Tailscale IPv4 via CLI status, CLI ip -4, or local interfaces."""
    exe = _find_tailscale_exe()
    if exe is not None:
        state, ip_addr = _tailscale_ip_from_status(exe)
        if state == "running" and ip_addr:
            return ip_addr
        if state == "stopped":
            return None
        return _tailscale_ip_from_cli(exe)
    return _tailscale_ip_from_interfaces()


def _detect_lan_ipv4() -> str | None:
    """Detect primary RFC 1918 LAN IPv4 using non-sending UDP route lookup."""
    for target in (("10.255.255.255", 1), ("8.8.8.8", 80)):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(target)
            ip_str = sock.getsockname()[0]
        except OSError:
            continue
        finally:
            sock.close()
        addr = _parse_ipv4(ip_str)
        if addr is not None and _is_valid_lan_ipv4(addr):
            return str(addr)
    return None


def resolve_preview_host(env: Mapping[str, str] | None = None) -> dict[str, str]:
    """Resolve bind host via TDQ_PREVIEW_HOST -> Tailscale -> LAN -> 127.0.0.1."""
    active_env = os.environ if env is None else env
    raw_override = active_env.get("TDQ_PREVIEW_HOST")
    if raw_override is not None and raw_override.strip() != "":
        return {"host": validate_bind_host(raw_override), "source": "env"}

    tailscale_ip = _detect_tailscale_ipv4()
    if tailscale_ip is not None:
        return {"host": tailscale_ip, "source": "tailscale"}

    lan_ip = _detect_lan_ipv4()
    if lan_ip is not None:
        return {"host": lan_ip, "source": "lan"}

    return {"host": _LOOPBACK_IP, "source": "loopback"}


def _validate_repo_root(repo_root: str | Path) -> Path:
    """Validate that repo_root is an existing non-symlink directory."""
    if not repo_root:
        raise ValueError("Repository root path cannot be empty")
    raw = Path(repo_root)
    if raw.is_symlink():
        raise ValueError(f"Repository root cannot be a symlink: {raw}")
    if not raw.exists():
        raise FileNotFoundError(f"Repository root does not exist: {raw}")
    if not raw.is_dir():
        raise ValueError(f"Repository root is not a directory: {raw}")
    return raw.resolve()


def _validate_port(port: int) -> int:
    """Validate TCP port integer in range 0..65535."""
    if isinstance(port, bool) or not isinstance(port, int) or not (0 <= port <= _MAX_TCP_PORT):
        raise ValueError(f"Invalid TCP port: {port!r}")
    return port


def _is_within_root(candidate: Path, root: Path) -> bool:
    """Return True when candidate resolves inside root."""
    try:
        candidate.resolve().relative_to(root)
    except (ValueError, OSError):
        return False
    return True


def _parse_relative_segments(
    raw_request_path: str, *, already_decoded: bool = False
) -> tuple[list[str] | None, int]:
    """Decode request path safely, blocking traversal, backslashes, colons, null bytes."""
    raw_path = raw_request_path if already_decoded else urllib.parse.urlsplit(raw_request_path).path
    try:
        decoded = raw_path if already_decoded else urllib.parse.unquote(raw_path, errors="strict")
    except UnicodeDecodeError:
        return None, HTTPStatus.BAD_REQUEST
    if "\x00" in decoded or "\\" in decoded:
        return None, HTTPStatus.FORBIDDEN
    stripped = decoded.lstrip("/")
    if not stripped:
        return None, HTTPStatus.FORBIDDEN
    parts = [part for part in stripped.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." or ":" in part for part in parts):
        return None, HTTPStatus.FORBIDDEN
    return parts, HTTPStatus.OK


def _resolve_root_markdown(root: Path, filename: str) -> tuple[Path | None, int]:
    """Resolve an allowlisted root Markdown file while refusing symlinks."""
    if filename not in _ALLOWED_ROOT_FILES:
        return None, HTTPStatus.FORBIDDEN
    candidate = root / filename
    if candidate.is_symlink():
        return None, HTTPStatus.FORBIDDEN
    resolved = candidate.resolve()
    if resolved.parent != root or resolved.name not in _ALLOWED_ROOT_FILES:
        return None, HTTPStatus.FORBIDDEN
    if not resolved.is_file():
        return None, HTTPStatus.NOT_FOUND
    return resolved, HTTPStatus.OK


def _walk_docs_segments(docs_dir: Path, docs_root: Path, segments: list[str]) -> Path | None:
    """Walk relative segments inside docs_dir while rejecting any escaping symlink."""
    current = docs_dir
    for part in segments:
        current = current / part
        if current.is_symlink() and not _is_within_root(current, docs_root):
            return None
    if current.is_dir():
        current = current / "index.html"
        if current.is_symlink() and not _is_within_root(current, docs_root):
            return None
    return current if _is_within_root(current, docs_root) else None


def _has_forbidden_segment(parts: Sequence[str]) -> bool:
    """Return True if any path segment targets .tdq-runtime or .git (case-insensitive)."""
    return any(seg.lower() in (".tdq-runtime", ".git") for seg in parts)


def _resolve_docs_file(root: Path, parts: list[str]) -> tuple[Path | None, int]:
    """Resolve a path strictly inside <repo_root>/docs/ with extension and symlink checks."""
    docs_dir = root / "docs"
    docs_root = docs_dir.resolve()
    if (docs_dir.is_symlink() and not _is_within_root(docs_dir, root)) or not _is_within_root(docs_root, root):
        return None, HTTPStatus.FORBIDDEN

    if _has_forbidden_segment(parts):
        return None, HTTPStatus.FORBIDDEN

    current = _walk_docs_segments(docs_dir, docs_root, parts[1:])
    if current is None or current.suffix.lower() not in _ALLOWED_EXTENSIONS:
        return None, HTTPStatus.FORBIDDEN
    resolved = current.resolve()
    if (
        resolved.suffix.lower() not in _ALLOWED_EXTENSIONS
        or not _is_within_root(resolved, docs_root)
        or _has_forbidden_segment(resolved.relative_to(docs_root).parts)
    ):
        return None, HTTPStatus.FORBIDDEN
    if not resolved.is_file():
        return None, HTTPStatus.NOT_FOUND
    return resolved, HTTPStatus.OK


def validate_mount_prefix(raw_prefix: str | None) -> str:
    """Normalize and validate an HTTP mount prefix such as '/vlog/' -> '/vlog'."""
    if raw_prefix is None:
        return ""
    cleaned = str(raw_prefix).strip()
    if (
        not cleaned
        or not cleaned.startswith("/")
        or any(ch in cleaned for ch in ("\\", "\x00", ":", "?", "#", "%"))
    ):
        raise ValueError(f"Invalid mount prefix: {raw_prefix!r}")
    trimmed = cleaned.rstrip("/")
    if not trimmed:
        raise ValueError(f"Mount prefix must name a non-root path: {raw_prefix!r}")
    segs = trimmed.lstrip("/").split("/")
    if not segs or any(seg.lower() in ("", ".", "..", ".tdq-runtime", ".git") for seg in segs):
        raise ValueError(f"Invalid segment in mount prefix: {raw_prefix!r}")
    return "/" + "/".join(segs)


def _strip_mount_prefix(raw_request_path: str, mount_prefix: str) -> tuple[str | None, int]:
    """Strip validated mount_prefix from raw HTTP request path, blocking traversal."""
    if not mount_prefix:
        return raw_request_path, HTTPStatus.OK
    raw_path = urllib.parse.urlsplit(raw_request_path).path
    try:
        decoded = urllib.parse.unquote(raw_path, errors="strict")
    except UnicodeDecodeError:
        return None, HTTPStatus.BAD_REQUEST
    if "\x00" in decoded or "\\" in decoded or ":" in decoded:
        return None, HTTPStatus.FORBIDDEN
    if any(seg == ".." for seg in decoded.split("/")):
        return None, HTTPStatus.FORBIDDEN
    if decoded != mount_prefix and not decoded.startswith(mount_prefix + "/"):
        return None, HTTPStatus.NOT_FOUND
    sub = decoded[len(mount_prefix):]
    if sub in ("", "/"):
        return "/index.html", HTTPStatus.OK
    return sub, HTTPStatus.OK


def _resolve_root_static_file(root: Path, parts: list[str]) -> tuple[Path | None, int]:
    """Resolve an allowlisted static file under root when --prefix proxy mode is enabled."""
    if _has_forbidden_segment(parts):
        return None, HTTPStatus.FORBIDDEN
    root_real = root.resolve()
    current = _walk_docs_segments(root, root_real, parts)
    if current is None or current.suffix.lower() not in _ALLOWED_EXTENSIONS:
        return None, HTTPStatus.FORBIDDEN
    resolved = current.resolve()
    if (
        resolved.suffix.lower() not in _ALLOWED_EXTENSIONS
        or not _is_within_root(resolved, root_real)
        or _has_forbidden_segment(resolved.relative_to(root_real).parts)
    ):
        return None, HTTPStatus.FORBIDDEN
    if not resolved.is_file():
        return None, HTTPStatus.NOT_FOUND
    return resolved, HTTPStatus.OK


def _resolve_safe_doc_path(
    root: Path, raw_request_path: str, *, mount_prefix: str = ""
) -> tuple[Path | None, int]:
    """Resolve an HTTP request path against strict docs/, root Markdown, or prefixed static root."""
    sub_path, prefix_status = _strip_mount_prefix(raw_request_path, mount_prefix)
    if sub_path is None:
        return None, prefix_status
    parts, parse_status = _parse_relative_segments(sub_path, already_decoded=bool(mount_prefix))
    if parts is None:
        return None, parse_status
    if mount_prefix:
        if parts[0].lower() == "docs" and (root / "docs").exists():
            return _resolve_docs_file(root, parts)
        return _resolve_root_static_file(root, parts)
    if len(parts) == 1 and parts[0] in _ALLOWED_ROOT_FILES:
        return _resolve_root_markdown(root, parts[0])
    if parts[0] == "docs":
        return _resolve_docs_file(root, parts)
    return None, HTTPStatus.FORBIDDEN


def _sanitize_link_url(raw_url: str) -> str | None:
    """Allow http(s), fragment, and relative URLs while blocking javascript:/data: schemes."""
    trimmed = raw_url.strip()
    if not trimmed:
        return None
    compact = _CONTROL_RE.sub("", trimmed)
    if not compact or compact.startswith("//"):
        return None
    scheme_match = _SCHEME_PREFIX_RE.match(compact)
    if scheme_match is not None:
        scheme = scheme_match.group(1).lower()
        if scheme not in ("http", "https"):
            return None
        return compact
    return trimmed


def _render_bold(segment: str) -> str:
    """Escape HTML in plain text and convert **bold** spans."""
    escaped = html.escape(segment, quote=True)
    return _BOLD_RE.sub(r"<strong>\1</strong>", escaped)


def _render_links_and_bold(segment: str) -> str:
    """Convert safe [label](url) links and **bold** while neutralizing unsafe schemes."""
    out: list[str] = []
    cursor = 0
    for match in _MD_LINK_RE.finditer(segment):
        if match.start() > cursor:
            out.append(_render_bold(segment[cursor : match.start()]))
        label_html = _render_bold(match.group(1))
        safe_url = _sanitize_link_url(match.group(2))
        if safe_url is None:
            out.append(label_html)
        else:
            href = html.escape(safe_url, quote=True)
            out.append(f'<a href="{href}">{label_html}</a>')
        cursor = match.end()
    if cursor < len(segment):
        out.append(_render_bold(segment[cursor:]))
    return "".join(out)


def _render_inline(text: str) -> str:
    """Render inline code, safe links, and bold with full HTML escaping."""
    parts = _INLINE_CODE_SPLIT_RE.split(text)
    rendered: list[str] = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            rendered.append(f"<code>{html.escape(part, quote=True)}</code>")
        else:
            rendered.append(_render_links_and_bold(part))
    return "".join(rendered)


def _parse_fenced_block(lines: list[str], start: int) -> tuple[str, int]:
    """Parse a ``` fenced block (highlighting mermaid blocks cleanly)."""
    rest = lines[start].strip()[len("```") :].strip()
    lang = rest.split()[0].lower() if rest else ""
    body_lines: list[str] = []
    idx = start + 1
    while idx < len(lines):
        if lines[idx].strip().startswith("```"):
            idx += 1
            break
        body_lines.append(lines[idx])
        idx += 1
    escaped = html.escape("\n".join(body_lines), quote=False)
    css_class = "code mermaid-src" if lang == "mermaid" else "code"
    return f'<pre class="{css_class}"><code>{escaped}</code></pre>', idx


def _split_table_row(line: str) -> list[str]:
    """Split a Markdown pipe-table row into trimmed cells."""
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def _is_table_start(lines: list[str], idx: int) -> bool:
    """Return True when lines[idx] and lines[idx + 1] form a Markdown table header."""
    if idx + 1 >= len(lines):
        return False
    return "|" in lines[idx] and bool(_TABLE_SEP_RE.match(lines[idx + 1]))


def _parse_table(lines: list[str], start: int) -> tuple[str, int]:
    """Convert a Markdown pipe table into an escaped HTML table."""
    headers = _split_table_row(lines[start])
    head_cells = "".join(f"<th>{_render_inline(cell)}</th>" for cell in headers)
    rows_html: list[str] = []
    idx = start + 2
    while idx < len(lines) and lines[idx].strip() and "|" in lines[idx]:
        cells = _split_table_row(lines[idx])
        row_cells = "".join(f"<td>{_render_inline(cell)}</td>" for cell in cells)
        rows_html.append(f"<tr>{row_cells}</tr>")
        idx += 1
    body_block = "".join(rows_html)
    return f"<table><thead><tr>{head_cells}</tr></thead><tbody>{body_block}</tbody></table>", idx


def _parse_blockquote(lines: list[str], start: int) -> tuple[str, int]:
    """Convert consecutive `>` blockquote lines into a single HTML blockquote."""
    quoted: list[str] = []
    idx = start
    while idx < len(lines) and lines[idx].lstrip().startswith(">"):
        text = lines[idx].lstrip()[1:].lstrip()
        quoted.append(_render_inline(text))
        idx += 1
    return f"<blockquote><p>{'<br>'.join(quoted)}</p></blockquote>", idx


def _parse_list(lines: list[str], start: int, *, ordered: bool) -> tuple[str, int]:
    """Convert consecutive unordered or ordered Markdown list items to HTML."""
    pattern = _ORDERED_ITEM_RE if ordered else _UNORDERED_ITEM_RE
    tag = "ol" if ordered else "ul"
    items: list[str] = []
    idx = start
    while idx < len(lines):
        match = pattern.match(lines[idx])
        if match is None:
            break
        items.append(f"<li>{_render_inline(match.group(1))}</li>")
        idx += 1
    return f"<{tag}>{''.join(items)}</{tag}>", idx


def _is_block_boundary(lines: list[str], idx: int) -> bool:
    """Return True when lines[idx] starts a non-paragraph Markdown block."""
    line = lines[idx]
    stripped = line.strip()
    if not stripped:
        return True
    if stripped.startswith("```") or stripped.startswith(">"):
        return True
    if _HEADING_RE.match(stripped) or _is_table_start(lines, idx):
        return True
    return bool(_UNORDERED_ITEM_RE.match(line) or _ORDERED_ITEM_RE.match(line))


def _parse_paragraph(lines: list[str], start: int) -> tuple[str, int]:
    """Consume plain text lines into a single HTML paragraph."""
    para: list[str] = [_render_inline(lines[start].strip())]
    idx = start + 1
    while idx < len(lines) and not _is_block_boundary(lines, idx):
        para.append(_render_inline(lines[idx].strip()))
        idx += 1
    return f"<p>{' '.join(para)}</p>", idx


def _parse_next_markdown_block(lines: list[str], idx: int) -> tuple[str, int]:
    """Parse one non-empty Markdown block starting at lines[idx]."""
    line = lines[idx]
    stripped = line.strip()
    if stripped.startswith("```"):
        return _parse_fenced_block(lines, idx)
    heading = _HEADING_RE.match(stripped)
    if heading is not None:
        level = len(heading.group(1))
        return f"<h{level}>{_render_inline(heading.group(2))}</h{level}>", idx + 1
    if stripped.startswith(">"):
        return _parse_blockquote(lines, idx)
    if _is_table_start(lines, idx):
        return _parse_table(lines, idx)
    if _UNORDERED_ITEM_RE.match(line) or _ORDERED_ITEM_RE.match(line):
        return _parse_list(lines, idx, ordered=bool(_ORDERED_ITEM_RE.match(line)))
    return _parse_paragraph(lines, idx)


def _markdown_blocks_to_html(md_text: str) -> str:
    """Convert Markdown text to safe HTML body fragments using stdlib only."""
    lines = md_text.replace("\r\n", "\n").split("\n")
    blocks: list[str] = []
    idx = 0
    while idx < len(lines):
        if not lines[idx].strip():
            idx += 1
            continue
        frag, idx = _parse_next_markdown_block(lines, idx)
        blocks.append(frag)
    return "\n".join(blocks)


def render_markdown_to_html(md_text: str, title: str, raw_href: str = "?raw=1") -> str:
    """Render Markdown source into a standalone offline UTF-8 HTML reader page."""
    escaped_title = html.escape(title, quote=True)
    escaped_raw_href = html.escape(raw_href, quote=True)
    body_html = _markdown_blocks_to_html(md_text)
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"  <title>{escaped_title}</title>\n"
        f"  <style>{_READER_CSS}</style>\n"
        "</head>\n"
        "<body>\n"
        '  <header class="topbar">\n'
        f'    <span class="topbar-title">{escaped_title}</span>\n'
        f'    <a class="raw-link" href="{escaped_raw_href}">View raw Markdown</a>\n'
        "  </header>\n"
        f"  <main>\n{body_html}\n  </main>\n"
        "</body>\n"
        "</html>\n"
    )


class _DocPreviewHTTPServer(ThreadingHTTPServer):
    """Read-only HTTP server with daemon threads bound to one validated IPv4."""

    daemon_threads = True
    allow_reuse_address = os.name != "nt"

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_cls: type[BaseHTTPRequestHandler],
        repo_root: Path,
        bound_host: str,
        mount_prefix: str = "",
    ) -> None:
        self.repo_root = repo_root
        self.bound_host = bound_host
        self.mount_prefix = validate_mount_prefix(mount_prefix) if mount_prefix else ""
        super().__init__(server_address, handler_cls)


class _DocPreviewHandler(BaseHTTPRequestHandler):
    """Fail-closed read-only HTTP handler serving docs/ and allowlisted Markdown."""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        if _log_enabled():
            _log(f"HTTP {self.address_string()} - {format % args}")

    def _send_bytes(
        self,
        status: int,
        content_type: str,
        body: bytes,
        *,
        send_body: bool,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        if send_body and body:
            self.wfile.write(body)

    def _send_error_text(self, status: int, *, send_body: bool) -> None:
        phrase = HTTPStatus(status).phrase
        payload = f"{status} {phrase}\n".encode()
        self._send_bytes(status, "text/plain; charset=utf-8", payload, send_body=send_body)

    def _send_health(self, *, send_body: bool) -> None:
        srv: _DocPreviewHTTPServer = self.server  # type: ignore[assignment]
        payload: dict[str, Any] = {
            "ok": True,
            "repo_root": str(srv.repo_root),
            "host": srv.bound_host,
            "port": int(srv.server_address[1]),
            "pid": os.getpid(),
        }
        if srv.mount_prefix:
            payload["prefix"] = srv.mount_prefix
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(HTTPStatus.OK, "application/json; charset=utf-8", body, send_body=send_body)

    def _serve_markdown(self, target: Path, query: str, *, send_body: bool) -> None:
        raw_bytes = target.read_bytes()
        params = urllib.parse.parse_qs(query, keep_blank_values=True)
        if params.get("raw") == ["1"]:
            self._send_bytes(
                HTTPStatus.OK,
                "text/markdown; charset=utf-8",
                raw_bytes,
                send_body=send_body,
            )
            return
        md_text = raw_bytes.decode("utf-8", errors="replace")
        html_doc = render_markdown_to_html(md_text, title=target.name, raw_href="?raw=1")
        self._send_bytes(
            HTTPStatus.OK,
            "text/html; charset=utf-8",
            html_doc.encode("utf-8"),
            send_body=send_body,
        )

    def _handle_read(self, *, send_body: bool) -> None:
        split = urllib.parse.urlsplit(self.path)
        srv: _DocPreviewHTTPServer = self.server  # type: ignore[assignment]
        health_paths = ("/__tdq_health",) + ((f"{srv.mount_prefix}/__tdq_health",) if srv.mount_prefix else ())
        if split.path in health_paths:
            self._send_health(send_body=send_body)
            return
        if not srv.mount_prefix and split.path == "/favicon.ico":
            self._send_bytes(HTTPStatus.NO_CONTENT, "image/x-icon", b"", send_body=False)
            return
        target, status = _resolve_safe_doc_path(srv.repo_root, self.path, mount_prefix=srv.mount_prefix)
        if target is None:
            self._send_error_text(status, send_body=send_body)
            return
        try:
            if target.suffix.lower() == ".md":
                self._serve_markdown(target, split.query, send_body=send_body)
                return
            data = target.read_bytes()
        except OSError as exc:
            _log(f"Failed reading {target}: {exc}")
            self._send_error_text(HTTPStatus.NOT_FOUND, send_body=send_body)
            return
        mime = _MIME_TYPES.get(target.suffix.lower(), "application/octet-stream")
        self._send_bytes(HTTPStatus.OK, mime, data, send_body=send_body)

    def do_GET(self) -> None:  # noqa: N802
        self._handle_read(send_body=True)

    def do_HEAD(self) -> None:  # noqa: N802
        self._handle_read(send_body=False)

    def _reject_method(self) -> None:
        self._send_bytes(
            HTTPStatus.METHOD_NOT_ALLOWED,
            "text/plain; charset=utf-8",
            b"405 Method Not Allowed\n",
            send_body=True,
            extra_headers={"Allow": "GET, HEAD"},
        )

    do_POST = _reject_method  # noqa: N815
    do_PUT = _reject_method  # noqa: N815
    do_DELETE = _reject_method  # noqa: N815
    do_PATCH = _reject_method  # noqa: N815
    do_OPTIONS = _reject_method  # noqa: N815


def _state_file_path(root: Path) -> Path:
    """Return canonical path to per-repo daemon state file inside docs/tdq/.tdq-runtime/."""
    return root / "docs" / "tdq" / ".tdq-runtime" / "doc-server.json"


def _legacy_state_file_path(root: Path) -> Path:
    """Return legacy daemon state path under .tdq-runtime/doc-server.json for read fallback."""
    return root / ".tdq-runtime" / "doc-server.json"


def _remove_state_files(root: Path) -> None:
    _state_file_path(root).unlink(missing_ok=True)
    _legacy_state_file_path(root).unlink(missing_ok=True)


def _read_state(root: Path) -> dict[str, Any] | None:
    """Read daemon state JSON from canonical path with fallback to legacy .tdq-runtime/."""
    for state_path in (_state_file_path(root), _legacy_state_file_path(root)):
        if not state_path.is_file():
            continue
        try:
            data = json.loads(state_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, json.JSONDecodeError) as exc:
            _log(f"Ignoring unreadable state file {state_path}: {exc}")
    return None


def _write_state_atomic(root: Path, payload: dict[str, Any]) -> None:
    """Atomically write daemon state JSON to docs/tdq/.tdq-runtime/doc-server.json."""
    state_path = _state_file_path(root)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = state_path.with_name(f".doc-server.tmp.{os.getpid()}")
    tmp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp_path, state_path)


def _same_repo_root(left: str | Path, right: str | Path) -> bool:
    """Compare two repository root paths case-safely across platforms."""
    try:
        norm_left = os.path.normcase(str(Path(left).resolve()))
        norm_right = os.path.normcase(str(Path(right).resolve()))
        return norm_left == norm_right
    except OSError:
        return False


def _probe_health(host: str, port: int, timeout: float = _HEALTH_PROBE_TIMEOUT_S) -> dict[str, Any] | None:
    """Probe GET /__tdq_health on host:port directly without proxy interference."""
    conn = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        conn.request("GET", "/__tdq_health")
        resp = conn.getresponse()
        body = resp.read()
        if resp.status != HTTPStatus.OK:
            return None
        parsed = json.loads(body.decode("utf-8"))
        if isinstance(parsed, dict) and parsed.get("ok") is True:
            return parsed
        return None
    except (OSError, http.client.HTTPException, json.JSONDecodeError, ValueError):
        return None
    finally:
        conn.close()


def _terminate_pid(pid: int) -> bool:
    """Terminate an external daemon process by PID cleanly."""
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0 or pid == os.getpid():
        return False
    try:
        os.kill(pid, signal.SIGTERM)
        return True
    except (ProcessLookupError, PermissionError, OSError) as exc:
        _log(f"Could not terminate PID {pid}: {exc}")
        return False


def _pick_free_port(host: str, preferred: int) -> int:
    """Choose a free TCP port on host (ephemeral when preferred==0, else range scan)."""
    if preferred == 0:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.bind((host, 0))
            return int(sock.getsockname()[1])
        finally:
            sock.close()
    end_port = DEFAULT_PORT_END if preferred == DEFAULT_PORT_START else max(preferred + 20, DEFAULT_PORT_END)
    for candidate in range(preferred, min(end_port, _MAX_TCP_PORT) + 1):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.bind((host, candidate))
            return candidate
        except OSError:
            continue
        finally:
            sock.close()
    raise RuntimeError(f"No free TCP port on {host} in range {preferred}..{end_port}")


def _spawn_detached_server(root: Path, host: str, port: int) -> subprocess.Popen[bytes]:
    """Spawn a detached background `_serve-bg` process without inherited stdio handles."""
    cmd = [
        sys.executable,
        "-B",
        "-X",
        "utf8",
        str(Path(__file__).resolve()),
        "_serve-bg",
        "--root",
        str(root),
        "--host",
        host,
        "--port",
        str(port),
    ]
    kwargs: dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if os.name == "nt":
        kwargs["creationflags"] = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
            | getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
        )
    else:
        kwargs["start_new_session"] = True
    return subprocess.Popen(cmd, **kwargs)  # noqa: S603


def _wait_for_health(
    proc: subprocess.Popen[bytes],
    host: str,
    port: int,
    root: Path,
    timeout_s: float = _STARTUP_WAIT_S,
) -> dict[str, Any] | None:
    """Poll /__tdq_health until ready or timeout expires."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return None
        health = _probe_health(host, port, timeout=_HEALTH_PROBE_TIMEOUT_S)
        if health is not None and _same_repo_root(health.get("repo_root", ""), root):
            return health
        time.sleep(0.05)
    return None


def _resolve_target_host(host: str | None) -> tuple[str, str]:
    """Return validated (bind_host, source); default to 127.0.0.1 unless host or TDQ_PREVIEW_HOST is set."""
    if host is None:
        raw_override = os.environ.get("TDQ_PREVIEW_HOST")
        if raw_override is not None and raw_override.strip() != "":
            return validate_bind_host(raw_override), "env"
        return _LOOPBACK_IP, "loopback"
    validated = validate_bind_host(host)
    return validated, _classify_host_source(validated)


def start_in_process_server(
    repo_root: str | Path,
    host: str | None = None,
    port: int = 0,
    prefix: str | None = None,
) -> tuple[ThreadingHTTPServer, str, dict[str, Any]]:
    """Start a read-only document server on a background daemon thread in-process."""
    root = _validate_repo_root(repo_root)
    valid_port = _validate_port(port)
    valid_prefix = validate_mount_prefix(prefix)
    bind_host, source = _resolve_target_host(host)

    server = _DocPreviewHTTPServer(
        (bind_host, valid_port),
        _DocPreviewHandler,
        root,
        bind_host,
        mount_prefix=valid_prefix,
    )
    actual_port = int(server.server_address[1])
    base_url = f"http://{bind_host}:{actual_port}"
    thread = threading.Thread(
        target=server.serve_forever,
        kwargs={"poll_interval": 0.05},
        name=f"tdq-doc-server-{actual_port}",
        daemon=True,
    )
    thread.start()
    _log(f"In-process preview server listening at {base_url} ({source}) for {root}")
    info: dict[str, Any] = {
        "host": bind_host,
        "source": source,
        "port": actual_port,
        "repo_root": str(root),
        "base_url": base_url,
        "pid": os.getpid(),
    }
    if valid_prefix:
        info["prefix"] = valid_prefix
    return server, base_url, info


def _try_reuse_running(
    root: Path,
    state: dict[str, Any] | None,
    target_host: str,
    source: str,
) -> dict[str, Any] | None:
    """Return reuse info dict if saved server is healthy and matches root and target_host."""
    if not state:
        return None
    saved_host = state.get("host")
    saved_port = state.get("port")
    if saved_host != target_host or not isinstance(saved_port, int) or saved_port <= 0:
        return None
    if state.get("prefix"):
        return None
    health = _probe_health(saved_host, saved_port, timeout=_HEALTH_PROBE_TIMEOUT_S)
    if health is None or health.get("prefix") or not _same_repo_root(health.get("repo_root", ""), root):
        return None
    if health.get("host") != target_host:
        return None
    return {
        "ok": True,
        "host": target_host,
        "source": source,
        "port": saved_port,
        "pid": int(health.get("pid") or state.get("pid") or 0),
        "base_url": f"http://{target_host}:{saved_port}",
        "reused": True,
    }


def _start_fresh_daemon(
    root: Path,
    target_host: str,
    source: str,
    preferred_port: int,
) -> dict[str, Any]:
    """Spawn a fresh detached daemon, verify health, persist state, and return metadata."""
    chosen_port = _pick_free_port(target_host, preferred_port)
    proc = _spawn_detached_server(root, target_host, chosen_port)
    health = _wait_for_health(proc, target_host, chosen_port, root)
    if health is None:
        _terminate_pid(proc.pid)
        raise RuntimeError(f"Document preview server failed health check on {target_host}:{chosen_port}")

    daemon_pid = int(health.get("pid") or proc.pid)
    state_payload = {
        "pid": daemon_pid,
        "host": target_host,
        "source": source,
        "port": chosen_port,
        "repo_root": str(root),
        "started_at": _now_iso(),
    }
    _write_state_atomic(root, state_payload)
    base_url = f"http://{target_host}:{chosen_port}"
    _log(f"Started doc preview server at {base_url} ({source}, pid={daemon_pid})")
    return {
        "ok": True,
        "host": target_host,
        "source": source,
        "port": chosen_port,
        "pid": daemon_pid,
        "base_url": base_url,
        "reused": False,
    }


def _is_owned_doc_server(root: Path, state: dict[str, Any] | None) -> bool:
    """Verify recorded PID still belongs to our doc preview server via /__tdq_health."""
    if not state:
        return False
    pid = state.get("pid")
    saved_host = state.get("host")
    saved_port = state.get("port")
    if not (isinstance(pid, int) and isinstance(saved_host, str) and isinstance(saved_port, int) and saved_port > 0):
        return False
    health = _probe_health(saved_host, saved_port)
    if not health or not health.get("ok"):
        return False
    return health.get("pid") == pid and _same_repo_root(health.get("repo_root", ""), root)


def ensure_server(
    repo_root: str | Path,
    host: str | None = None,
    port: int = DEFAULT_PORT_START,
) -> dict[str, Any]:
    """Ensure a single detached doc preview server is running for repo_root."""
    root = _validate_repo_root(repo_root)
    preferred_port = _validate_port(port)
    target_host, source = _resolve_target_host(host)

    state = _read_state(root)
    reused = _try_reuse_running(root, state, target_host, source)
    if reused is not None:
        _log(f"Reusing doc preview server at {reused['base_url']} (pid={reused['pid']})")
        return reused

    if (
        state
        and not state.get("prefix")
        and isinstance(state.get("pid"), int)
        and _is_owned_doc_server(root, state)
    ):
        _terminate_pid(state["pid"])
    _remove_state_files(root)
    return _start_fresh_daemon(root, target_host, source, preferred_port)


def stop_server(repo_root: str | Path) -> dict[str, Any]:
    """Stop recorded daemon process for repo_root and remove state file."""
    root = _validate_repo_root(repo_root)
    state = _read_state(root)
    if state is None:
        _remove_state_files(root)
        return {"ok": True, "stopped": False, "pid": None}

    pid = state.get("pid")
    saved_host = state.get("host")
    saved_port = state.get("port")
    owned = _is_owned_doc_server(root, state)
    stopped = _terminate_pid(pid) if (owned and isinstance(pid, int)) else False
    _remove_state_files(root)

    if stopped and isinstance(saved_host, str) and isinstance(saved_port, int) and saved_port > 0:
        deadline = time.monotonic() + 1.0
        while time.monotonic() < deadline:
            if _probe_health(saved_host, saved_port, timeout=0.15) is None:
                break
            time.sleep(0.05)
    _log(f"Stopped doc preview server (pid={pid}, stopped={stopped})")
    return {"ok": True, "stopped": stopped, "pid": pid}


def _parse_windows_path_mounts_from_data(data: Mapping[str, Any]) -> list[dict[str, str]]:
    """Extract Tailscale Serve Path/File mounts lacking Proxy (blocked by Windows 401 UAC)."""
    web_map = data.get("Web") if isinstance(data.get("Web"), Mapping) else {}
    mounts: list[dict[str, str]] = []
    for web_host, web_cfg in web_map.items():
        if not isinstance(web_cfg, Mapping):
            continue
        handlers = web_cfg.get("Handlers")
        if not isinstance(handlers, Mapping):
            continue
        for mount_key, handler_cfg in handlers.items():
            if not isinstance(handler_cfg, Mapping) or isinstance(handler_cfg.get("Proxy"), str):
                continue
            raw_path = handler_cfg.get("Path") or handler_cfg.get("File")
            if not isinstance(raw_path, str) or not raw_path.strip():
                continue
            cleaned = str(mount_key).strip().strip("/")
            mount_norm = f"/{cleaned}" if cleaned else "/"
            mounts.append({"host": str(web_host), "mount": mount_norm, "path": raw_path})
    mounts.sort(key=lambda item: (item["host"], item["mount"], item["path"]))
    return mounts


def _detect_windows_tailscale_path_mounts() -> list[dict[str, str]]:
    """Query `tailscale serve status --json` on Windows for unproxied Path/File mounts."""
    if sys.platform != "win32":
        return []
    exe = _find_tailscale_exe()
    if exe is None:
        return []
    proc = _run_tailscale_cmd_cached([exe, "serve", "status", "--json"])
    if proc is None or proc.returncode != 0 or not proc.stdout.strip():
        return []
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return []
    return _parse_windows_path_mounts_from_data(data) if isinstance(data, Mapping) else []


def _build_windows_proxy_hint(mounts: Sequence[Mapping[str, str]], port: int) -> str | None:
    """Build a user-space loopback HTTP proxy command avoiding Windows Admin 401 errors."""
    if not mounts:
        return None
    first = mounts[0]
    prefix_arg = "" if first["mount"] == "/" else f" --prefix {first['mount']}"
    return (
        f"Windows Tailscale Path mount {first['mount']} requires Admin UAC (401 Unauthorized); "
        f"serve locally over HTTP loopback instead: python3 scripts/tdq_doc_server.py serve "
        f"--host 127.0.0.1 --port {port}{prefix_arg} --root \"{first['path']}\" "
        f"&& tailscale serve --bg --set-path {first['mount']} http://127.0.0.1:{port}"
    )


def _extract_active_prefix(
    state: Mapping[str, Any] | None,
    health: Mapping[str, Any] | None,
) -> str:
    """Return validated mount prefix (e.g. '/vlog') when an active prefixed daemon reports one."""
    for src in (health, state):
        if isinstance(src, Mapping):
            raw = src.get("prefix")
            if isinstance(raw, str) and raw.strip():
                try:
                    return validate_mount_prefix(raw)
                except ValueError:
                    return ""
    return ""


def server_status(repo_root: str | Path) -> dict[str, Any]:
    """Inspect current daemon status and resolved preferred host for repo_root."""
    root = _validate_repo_root(repo_root)
    resolved = resolve_preview_host()
    state = _read_state(root)
    alive = False
    health: dict[str, Any] | None = None
    saved_host = state.get("host") if state else None
    saved_port = state.get("port") if state else None
    saved_pid = state.get("pid") if state else None
    saved_source = state.get("source") if state else None

    if isinstance(saved_host, str) and isinstance(saved_port, int) and saved_port > 0:
        health = _probe_health(saved_host, saved_port, timeout=_HEALTH_PROBE_TIMEOUT_S)
        alive = health is not None and _same_repo_root(health.get("repo_root", ""), root)

    active_prefix = _extract_active_prefix(state, health) if alive else ""
    hint_port = saved_port if (alive and isinstance(saved_port, int) and saved_port > 0) else DEFAULT_PORT_START
    path_mounts = _detect_windows_tailscale_path_mounts() if sys.platform == "win32" else []
    proxy_hint = _build_windows_proxy_hint(path_mounts, hint_port) if path_mounts else None

    return {
        "ok": True,
        "running": alive,
        "host": saved_host if alive else resolved["host"],
        "source": saved_source if alive else resolved["source"],
        "port": saved_port if alive else None,
        "pid": saved_pid if alive else None,
        "base_url": f"http://{saved_host}:{saved_port}{active_prefix}" if alive else None,
        "host_matches": bool(alive and saved_host == resolved["host"]),
        "resolved_host": resolved["host"],
        "resolved_source": resolved["source"],
        "repo_root": str(root),
        "windows_path_mounts": path_mounts,
        "proxy_hint": proxy_hint,
    }


def _norm_host_cmp(host: str) -> str:
    """Normalize hostnames so localhost and 127.0.0.1 compare identically."""
    cleaned = host.strip().lower()
    return _LOOPBACK_IP if cleaned == "localhost" else cleaned


def _parse_proxy_target(raw_proxy: Any) -> tuple[str, int, str] | None:
    """Parse Tailscale Serve Proxy URL into (host, port, trimmed_path)."""
    if not isinstance(raw_proxy, str) or not raw_proxy.strip():
        return None
    parsed = urllib.parse.urlsplit(raw_proxy.strip())
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https") or not parsed.hostname:
        return None
    try:
        port = parsed.port or (443 if scheme == "https" else 80)
    except ValueError:
        return None
    return _norm_host_cmp(parsed.hostname), port, parsed.path.strip("/")


def _parse_serve_https_origin(web_host: str, tcp_map: Mapping[str, Any]) -> str | None:
    """Validate an HTTPS Web key from `tailscale serve status --json` into an https:// origin."""
    raw = web_host.strip()
    if not raw:
        return None
    dns_name, sep, port_raw = raw.rpartition(":")
    if sep and port_raw.isdigit() and dns_name:
        port_str = port_raw
    else:
        dns_name, port_str = raw, "443"
    if not dns_name:
        return None
    if tcp_map:
        tcp_cfg = tcp_map.get(port_str)
        if not isinstance(tcp_cfg, Mapping) or tcp_cfg.get("HTTPS") is not True:
            return None
    elif port_str != "443":
        return None
    return f"https://{dns_name}" if port_str == "443" else f"https://{dns_name}:{port_str}"


def _detect_tailscale_serve_mounts(base_url: str, *, strict_host: bool) -> list[tuple[str, str, str]]:
    """Query active Tailscale Serve HTTPS mounts matching the preview server port/host."""
    base_split = urllib.parse.urlsplit(base_url)
    base_host = _norm_host_cmp(base_split.hostname or "")
    try:
        base_port = base_split.port or 80
    except ValueError:
        return []
    exe = _find_tailscale_exe()
    if exe is None:
        return []
    proc = _run_tailscale_cmd_cached([exe, "serve", "status", "--json"])
    if proc is None or proc.returncode != 0 or not proc.stdout.strip():
        return []
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, dict):
        return []
    tcp_map = data.get("TCP") if isinstance(data.get("TCP"), dict) else {}
    web_map = data.get("Web") if isinstance(data.get("Web"), dict) else {}
    mounts: list[tuple[str, str, str]] = []
    for web_host, web_cfg in web_map.items():
        origin = _parse_serve_https_origin(str(web_host), tcp_map)
        handlers = web_cfg.get("Handlers") if isinstance(web_cfg, dict) else None
        if origin is None or not isinstance(handlers, dict):
            continue
        for mount_key, handler_cfg in handlers.items():
            proxy = _parse_proxy_target(handler_cfg.get("Proxy") if isinstance(handler_cfg, dict) else None)
            if proxy is None or proxy[1] != base_port:
                continue
            if strict_host and proxy[0] != base_host:
                continue
            mount_clean = str(mount_key).strip("/")
            mount_norm = f"/{mount_clean}" if mount_clean else ""
            mounts.append((origin, mount_norm, proxy[2]))
    return mounts


def _match_tailscale_serve_url(rel_posix: str, mounts: Sequence[tuple[str, str, str]]) -> str | None:
    """Resolve the most specific active Tailscale HTTPS URL covering rel_posix, if any."""
    candidates: list[tuple[int, int, str, str, str]] = []
    for origin, mount_norm, proxy_prefix in mounts:
        if proxy_prefix == "":
            suffix = rel_posix
        elif rel_posix == proxy_prefix:
            suffix = ""
        elif rel_posix.startswith(proxy_prefix + "/"):
            suffix = rel_posix[len(proxy_prefix) + 1 :]
        else:
            continue
        candidates.append((len(proxy_prefix), len(mount_norm), origin, mount_norm, suffix))
    if not candidates:
        return None
    candidates.sort(key=lambda item: (-item[0], -item[1], item[2], item[3]))
    _, _, origin, mount_norm, suffix = candidates[0]
    encoded_suffix = "/".join(urllib.parse.quote(seg, safe="") for seg in suffix.split("/") if seg)
    base_mount = f"{origin}{mount_norm}"
    return f"{base_mount}/{encoded_suffix}" if encoded_suffix else base_mount


def _validate_doc_url_target(root: Path, raw_path: str | Path) -> tuple[Path, str]:
    """Validate that raw_path is an allowed doc/static path under docs/ or root allowlist."""
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        candidate = root / candidate
    if candidate.is_symlink():
        raise ValueError(f"Symlink document path is not allowed: {raw_path}")
    resolved = candidate.resolve()
    if resolved.suffix.lower() not in _ALLOWED_DOC_URL_EXTS:
        raise ValueError(f"Unsupported preview document extension: {resolved.name}")
    try:
        rel = resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"Document path is outside repository root: {raw_path}") from exc
    parts = rel.parts
    in_docs = parts[0] == "docs" and bool(parts[1:])
    in_root_allow = len(parts) == 1 and parts[0] in _ALLOWED_ROOT_FILES
    if not (in_docs or in_root_allow):
        raise ValueError(f"Document path is outside allowed preview roots: {rel.as_posix()}")
    return resolved, rel.as_posix()


def _resolve_base_for_urls(
    root: Path,
    *,
    ensure: bool,
    base_url: str | None,
) -> tuple[str, str]:
    """Determine (base_url, source) for build_doc_urls."""
    if base_url is not None:
        cleaned = base_url.rstrip("/")
        hostname = urllib.parse.urlsplit(cleaned).hostname or ""
        return cleaned, _classify_host_source(hostname)
    if ensure:
        started = ensure_server(root)
        return str(started["base_url"]).rstrip("/"), str(started["source"])
    status = server_status(root)
    if status["running"] and status["base_url"]:
        return str(status["base_url"]).rstrip("/"), str(status["source"])
    resolved = resolve_preview_host()
    return f"http://{resolved['host']}:{DEFAULT_PORT_START}", resolved["source"]


def build_doc_urls(
    repo_root: str | Path,
    file_paths: Sequence[str | Path],
    *,
    ensure: bool = True,
    base_url: str | None = None,
) -> list[dict[str, str]]:
    """Build file_uri, http_url, optional tailscale_url, and markdown_pair entries."""
    root = _validate_repo_root(repo_root)
    validated = [_validate_doc_url_target(root, item) for item in file_paths]
    if not validated:
        return []
    resolved_base, source = _resolve_base_for_urls(root, ensure=ensure, base_url=base_url)
    serve_mounts = _detect_tailscale_serve_mounts(resolved_base, strict_host=(base_url is not None))
    results: list[dict[str, str]] = []
    for resolved_path, rel_posix in validated:
        encoded_rel = "/".join(urllib.parse.quote(seg, safe="") for seg in rel_posix.split("/"))
        file_uri = resolved_path.as_uri()
        http_url = f"{resolved_base}/{encoded_rel}"
        ts_url = _match_tailscale_serve_url(rel_posix, serve_mounts)
        pair = f"[{resolved_path.name}]({file_uri}) \u00b7 [URL]({http_url})"
        entry: dict[str, str] = {
            "path": str(resolved_path),
            "relative_path": rel_posix,
            "file_uri": file_uri,
            "http_url": http_url,
            "source": source,
            "markdown_pair": f"{pair} \u00b7 [Tailscale]({ts_url})" if ts_url else pair,
        }
        if ts_url:
            entry["tailscale_url"] = ts_url
        results.append(entry)
    return results


def _detect_default_root() -> Path:
    """Locate default repository root via TDQ_PROJECT_DIR, nearest .git, or cwd."""
    env_dir = os.environ.get("TDQ_PROJECT_DIR", "").strip()
    if env_dir:
        return Path(env_dir).resolve()
    current = Path.cwd().resolve()
    for candidate in (current, *current.parents):
        if (candidate / ".git").exists():
            return candidate
    return current


def _run_foreground_server(root: Path, host: str, port: int, prefix: str = "") -> int:
    """Run blocking HTTP server loop for the detached `_serve-bg` or `serve` process."""
    valid_host = validate_bind_host(host)
    valid_port = _validate_port(port)
    valid_prefix = validate_mount_prefix(prefix) if prefix else ""
    server = _DocPreviewHTTPServer(
        (valid_host, valid_port),
        _DocPreviewHandler,
        root,
        valid_host,
        mount_prefix=valid_prefix,
    )

    def _on_signal(_signum: int, _frame: Any) -> None:
        threading.Thread(target=server.shutdown, daemon=True).start()

    for sig_name in ("SIGTERM", "SIGINT"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            with contextlib.suppress(OSError, ValueError):
                signal.signal(sig, _on_signal)
    _log(f"Background preview server serving {root} on http://{valid_host}:{server.server_address[1]}")
    try:
        server.serve_forever(poll_interval=0.2)
    finally:
        server.server_close()
    return 0


def _emit_json(payload: dict[str, Any]) -> None:
    """Print deterministic UTF-8 JSON to stdout."""
    print(json.dumps(payload, indent=2, ensure_ascii=False))


def _cmd_ensure(root: Path, args: argparse.Namespace) -> int:
    """Handle `ensure` CLI subcommand."""
    res = ensure_server(root, port=args.port)
    _emit_json(res) if args.json else print(f"{res['base_url']} ({res['source']})")
    return 0


def _cmd_status(root: Path, args: argparse.Namespace) -> int:
    """Handle `status` CLI subcommand."""
    res = server_status(root)
    _log(f"status running={res['running']} host={res['host']} source={res['source']}")
    if args.json:
        _emit_json(res)
        return 0
    state_lbl = "running" if res["running"] else "stopped"
    print(f"{state_lbl}: {res['base_url'] or res['host']} ({res['source']})")
    return 0


def _cmd_stop(root: Path, args: argparse.Namespace) -> int:
    """Handle `stop` CLI subcommand."""
    res = stop_server(root)
    _emit_json(res) if args.json else print(f"stopped={res['stopped']} pid={res['pid']}")
    return 0


def _cmd_url(root: Path, args: argparse.Namespace) -> int:
    """Handle `url` CLI subcommand."""
    items = build_doc_urls(root, args.paths, ensure=not args.no_start)
    _log(f"generated {len(items)} preview URL(s)")
    if args.json:
        _emit_json({"ok": True, "urls": items})
        return 0
    for item in items:
        print(item["markdown_pair"])
    return 0


def _cmd_serve(root: Path, args: argparse.Namespace) -> int:
    """Handle `serve` CLI subcommand (foreground daemon-friendly loop with state registration)."""
    valid_prefix = validate_mount_prefix(getattr(args, "prefix", None))
    host, source = _resolve_target_host(args.host)
    port = _pick_free_port(host, args.port)
    payload: dict[str, Any] = {
        "pid": os.getpid(),
        "host": host,
        "source": source,
        "port": port,
        "repo_root": str(root),
        "started_at": _now_iso(),
    }
    if valid_prefix:
        payload["prefix"] = valid_prefix
    _write_state_atomic(root, payload)
    print(f"http://{host}:{port}{valid_prefix} ({source})", flush=True)
    try:
        return _run_foreground_server(root, host, port, prefix=valid_prefix)
    finally:
        cur = _read_state(root)
        if cur and cur.get("pid") == os.getpid():
            with contextlib.suppress(OSError):
                _remove_state_files(root)


def _handle_cli_command(args: argparse.Namespace) -> int:
    """Dispatch parsed CLI arguments to the selected subcommand."""
    root = _validate_repo_root(args.root) if args.root else _detect_default_root()
    if args.command == "_serve-bg":
        return _run_foreground_server(root, args.host, args.port)
    handlers = {
        "ensure": _cmd_ensure,
        "serve": _cmd_serve,
        "status": _cmd_status,
        "stop": _cmd_stop,
        "url": _cmd_url,
    }
    handler = handlers.get(args.command)
    return handler(root, args) if handler is not None else 2


def _build_arg_parser() -> argparse.ArgumentParser:
    """Construct argparse CLI parser for tdq_doc_server subcommands."""
    parser = argparse.ArgumentParser(description="Read-only TDQ document preview server and URL resolver.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ensure = sub.add_parser("ensure", help="Ensure single-instance preview server is running.")
    p_ensure.add_argument("--root", default=None, help="Repository root directory.")
    p_ensure.add_argument("--port", type=int, default=DEFAULT_PORT_START, help="Preferred TCP port.")
    p_ensure.add_argument("--json", action="store_true", help="Output JSON.")

    p_serve = sub.add_parser("serve", help="Run foreground preview server and register state for reuse.")
    p_serve.add_argument("--root", default=None, help="Repository root directory.")
    p_serve.add_argument("--host", default=None, help="Optional validated private/Tailscale/loopback IPv4.")
    p_serve.add_argument("--port", type=int, default=DEFAULT_PORT_START, help="Preferred TCP port.")
    p_serve.add_argument("--prefix", default=None, help="Optional URL mount prefix such as /vlog/ for Tailscale proxy.")

    p_url = sub.add_parser("url", help="Resolve paired file:///, HTTP, and Tailscale HTTPS URLs for document files.")
    p_url.add_argument("paths", nargs="+", help="Document paths (.html, .htm, .md, .csv, .tsv, .webp).")
    p_url.add_argument("--root", default=None, help="Repository root directory.")
    p_url.add_argument("--no-start", action="store_true", help="Do not start daemon if stopped.")
    p_url.add_argument("--json", action="store_true", help="Output JSON.")

    p_status = sub.add_parser("status", help="Show document preview server status.")
    p_status.add_argument("--root", default=None, help="Repository root directory.")
    p_status.add_argument("--json", action="store_true", help="Output JSON.")

    p_stop = sub.add_parser("stop", help="Stop the running document preview server.")
    p_stop.add_argument("--root", default=None, help="Repository root directory.")
    p_stop.add_argument("--json", action="store_true", help="Output JSON.")

    p_bg = sub.add_parser("_serve-bg", help="Internal foreground server loop for detached daemon.")
    p_bg.add_argument("--root", required=True, help="Repository root directory.")
    p_bg.add_argument("--host", required=True, help="Validated IPv4 bind host.")
    p_bg.add_argument("--port", type=int, required=True, help="TCP port.")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for tdq_doc_server."""
    _configure_utf8_streams()
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    import tdq_rust_cli
    rust_rc = tdq_rust_cli.try_forward_to_rust_cli("doc", raw_argv)
    if rust_rc is not None:
        return rust_rc
    parser = _build_arg_parser()
    args = parser.parse_args(argv)
    try:
        return _handle_cli_command(args)
    except (ValueError, FileNotFoundError, RuntimeError, OSError) as exc:
        _log(f"Error: {exc}")
        if getattr(args, "json", False):
            _emit_json({"ok": False, "error": str(exc)})
        else:
            print(f"error: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
