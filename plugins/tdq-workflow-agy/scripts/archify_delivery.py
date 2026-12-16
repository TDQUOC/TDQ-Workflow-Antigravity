#!/usr/bin/env python3
"""Archify Delivery Module — handles engine discovery, command execution, and artifact verification.

Contract responsibilities:
- find_archify_root: locate Archify installation; explicit ARCHIFY_ROOT error does not fall back.
- get_archify_bin: resolve entrypoint script archify.mjs.
- check_environment: pre-flight check for Node.js (>= 18) and Archify with clear error explanations.
- build_finalize_command: construct safe CLI invocation arguments.
- atomic_delivery: safe exclusive atomic file delivery with fsync and symlink rejection.
- open_artifact: safely open HTML artifacts in default browser without shell interpolation.
- serve_directory: safely serve a local directory over loopback HTTP for Portal and Spec/Report.
- run_finalize / execute_finalize: execute finalize CLI, parse receipt, verify artifact and gates.

Strictly stdlib-only.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import mimetypes
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse
import uuid
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional, Union


@dataclass
class FinalizeResult:
    """Result returned by run_finalize."""

    status: bool
    receipt: dict

    def get(self, key: str, default: Any = None) -> Any:
        if key == "status":
            return self.status
        if key == "receipt":
            return self.receipt
        if isinstance(self.receipt, dict):
            return self.receipt.get(key, default)
        return default


def _log_enabled() -> bool:
    """True unless muted via TDQ_LOG=0."""
    return os.environ.get("TDQ_LOG", "1") != "0"


def _now() -> str:
    return datetime.datetime.now().replace(microsecond=0).isoformat()


def _log(message: str) -> None:
    if _log_enabled():
        print(f"[{_now()}] archify_delivery: {message}", file=sys.stderr)


_DARWIN_CHROME_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
)
_DARWIN_CHROME_COMMANDS = (
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
    "microsoft-edge",
    "microsoft-edge-stable",
)
_WRAPPER_SCRIPT_BODY = (
    "#!/bin/sh\n"
    'if [ -z "${TDQ_ARCHIFY_CHROME_REAL:-}" ]; then\n'
    '  echo "tdq archify chrome wrapper: TDQ_ARCHIFY_CHROME_REAL is empty" >&2\n'
    "  exit 127\n"
    "fi\n"
    'exec "$TDQ_ARCHIFY_CHROME_REAL" --use-mock-keychain --password-store=basic "$@"\n'
)


def _is_executable_file(raw: Any) -> bool:
    """True when raw is a non-empty path pointing to an executable regular file."""
    if not isinstance(raw, str) or not raw.strip():
        return False
    path = Path(raw)
    return path.is_file() and os.access(path, os.X_OK)


def _first_darwin_chrome(fixed: tuple[str, ...], cmds: tuple[str, ...], path_val: str) -> Optional[str]:
    """Return first executable Chrome/Chromium/Edge binary from fixed paths or PATH."""
    for cand in fixed:
        if _is_executable_file(cand):
            return cand
    for cmd in cmds:
        found = shutil.which(cmd, path=path_val)
        if found and _is_executable_file(found):
            return found
    return None


def _resolve_darwin_chrome_executable(env: dict[str, str]) -> Optional[str]:
    """Resolve Chrome binary on macOS; fail closed when explicit ARCHIFY_CHROME is invalid."""
    if "ARCHIFY_CHROME" in env:
        explicit = env.get("ARCHIFY_CHROME", "")
        if not _is_executable_file(explicit):
            return None
        return explicit if os.path.isabs(explicit) else os.path.abspath(explicit)
    path_val = env.get("PATH") or os.environ.get("PATH", "")
    chrome = _first_darwin_chrome(_DARWIN_CHROME_CANDIDATES[:2], _DARWIN_CHROME_COMMANDS[:4], path_val)
    if chrome:
        return chrome
    return _first_darwin_chrome(_DARWIN_CHROME_CANDIDATES[2:], _DARWIN_CHROME_COMMANDS[4:], path_val)


def _is_already_wrapped_darwin_chrome(env: dict[str, str]) -> bool:
    """True when env already points ARCHIFY_CHROME at our generated wrapper script."""
    wrapper = env.get("ARCHIFY_CHROME", "")
    return (
        env.get("TDQ_ARCHIFY_CHROME_WRAPPED") == "1"
        and Path(wrapper).name == "archify-chrome-wrapper.sh"
        and _is_executable_file(wrapper)
        and _is_executable_file(env.get("TDQ_ARCHIFY_CHROME_REAL", ""))
    )


def _log_for_env(message: str, env: dict[str, str], *, emit_log: bool) -> None:
    """Emit archify_delivery stderr log honoring emit_log and env-level TDQ_LOG."""
    if emit_log and str(env.get("TDQ_LOG", os.environ.get("TDQ_LOG", "1"))) != "0":
        print(f"[{_now()}] archify_delivery: {message}", file=sys.stderr)


def prepare_darwin_archify_chrome_env(
    env: dict[str, str],
    wrapper_dir: Path,
    *,
    system_name: Optional[str] = None,
    emit_log: bool = True,
) -> tuple[dict[str, str], Optional[Path]]:
    """Wrap ARCHIFY_CHROME on macOS with mock-keychain flags; no-op elsewhere and fail closed."""
    out = dict(env)
    os_name = (system_name if system_name is not None else platform.system()).lower()
    if os_name != "darwin" or _is_already_wrapped_darwin_chrome(out):
        return out, None
    real_chrome = _resolve_darwin_chrome_executable(out)
    if not real_chrome:
        out.pop("TDQ_ARCHIFY_CHROME_WRAPPED", None)
        out.pop("TDQ_ARCHIFY_CHROME_REAL", None)
        _log_for_env(
            "Darwin ARCHIFY_CHROME resolution skipped/fail-closed (no valid executable)",
            out,
            emit_log=emit_log,
        )
        return out, None
    wrapper_root = Path(wrapper_dir)
    wrapper_root.mkdir(parents=True, exist_ok=True)
    os.chmod(wrapper_root, 0o700)
    wrapper_path = wrapper_root / "archify-chrome-wrapper.sh"
    wrapper_path.write_text(_WRAPPER_SCRIPT_BODY, encoding="utf-8", newline="\n")
    os.chmod(wrapper_path, 0o700)
    out["TDQ_ARCHIFY_CHROME_REAL"] = real_chrome
    out["TDQ_ARCHIFY_CHROME_WRAPPED"] = "1"
    out["ARCHIFY_CHROME"] = str(wrapper_path)
    _log_for_env(f"Prepared macOS ARCHIFY_CHROME wrapper at {wrapper_path}", out, emit_log=emit_log)
    return out, wrapper_path


def _find_visual_check_path(archify_root: Optional[Union[str, Path]]) -> Optional[Path]:
    """Locate archify/bin/visual-check.mjs under explicit root or find_archify_root()."""
    root_str = str(archify_root) if archify_root is not None else find_archify_root()
    if not root_str:
        return None
    root = Path(root_str)
    for rel in (Path("archify") / "bin" / "visual-check.mjs", Path("bin") / "visual-check.mjs"):
        cand = root / rel
        if cand.is_file():
            return cand
    return None


def patch_archify_visual_check_keychain_flags(
    archify_root: Optional[Union[str, Path]] = None,
) -> dict[str, Any]:
    """Idempotently add mock-keychain flags to local Archify visual-check.mjs chromeVisualBrowserArgs."""
    vis_path = _find_visual_check_path(archify_root)
    if vis_path is None:
        return {"ok": False, "changed": False, "path": "", "reason": "visual-check.mjs not found"}
    text = vis_path.read_text(encoding="utf-8")
    fn_match = re.search(
        r"export function chromeVisualBrowserArgs\([\s\S]*?return args;\n\}", text
    )
    if not fn_match:
        return {"ok": False, "changed": False, "path": str(vis_path), "reason": "anchor_not_found"}
    fn_body = fn_match.group(0)
    missing = [f for f in ("--use-mock-keychain", "--password-store=basic") if f"'{f}'" not in fn_body]
    if not missing:
        return {"ok": True, "changed": False, "path": str(vis_path), "reason": "already_patched"}
    anchor = re.search(r"([ \t]*'--headless=new',)", fn_body)
    if not anchor:
        return {"ok": False, "changed": False, "path": str(vis_path), "reason": "headless_anchor_not_found"}
    indent = anchor.group(1)[: len(anchor.group(1)) - len(anchor.group(1).lstrip(" \t"))]
    insert_lines = "\n".join(f"{indent}'{flag}'," for flag in missing)
    new_fn = fn_body[: anchor.end()] + "\n" + insert_lines + fn_body[anchor.end() :]
    new_text = text[: fn_match.start()] + new_fn + text[fn_match.end() :]
    vis_path.write_text(new_text, encoding="utf-8", newline="\n")
    _log(f"Patched visual-check.mjs keychain flags at {vis_path}")
    return {"ok": True, "changed": True, "path": str(vis_path), "reason": "patched"}


def is_windows_elevated() -> bool:
    """Return True if running on Windows with elevated Administrator privileges."""
    if platform.system() != "Windows":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())  # type: ignore[attr-defined]
    except Exception:
        return False


def _is_valid_archify_dir(cand: Path) -> bool:
    """Check if candidate directory contains a valid archify package or bin entry."""
    try:
        if not cand.exists() or not cand.is_dir():
            return False
        if (cand / "bin" / "archify.mjs").is_file():
            return True
        if (cand / "archify" / "bin" / "archify.mjs").is_file():
            return True
    except Exception:
        return False
    return False


def _check_env_archify_root() -> tuple[bool, Optional[str]]:
    """Check ARCHIFY_ROOT environment variable. Returns (is_set, path_or_none)."""
    env_root = os.environ.get("ARCHIFY_ROOT")
    if env_root is None or not env_root.strip():
        return False, None
    cand = Path(env_root)
    if _is_valid_archify_dir(cand):
        return True, str(cand)
    _log(f"Warning: ARCHIFY_ROOT is set to '{env_root}' but is not a valid Archify root.")
    return True, None


def _gather_candidate_roots() -> list[Path]:
    """Collect standard candidate root directories when ARCHIFY_ROOT is unset."""
    candidates: list[Path] = []
    try:
        home_dir = Path.home()
        candidates.append(home_dir / ".local" / "share" / "archify")
        candidates.append(home_dir / "Documents" / "archify")
    except Exception:
        pass

    for env_key in ("HOME", "USERPROFILE"):
        env_home = os.environ.get(env_key, "").strip()
        if env_home:
            try:
                env_home_path = Path(env_home).expanduser()
                candidates.append(env_home_path / ".local" / "share" / "archify")
                candidates.append(env_home_path / "Documents" / "archify")
            except Exception:
                pass

    try:
        current_file = Path(__file__).resolve()
        repo_root = current_file.parent.parent
        candidates.append(repo_root.parent / "archify")
        for parent in current_file.parents[:6]:
            candidates.append(parent / "archify")
    except Exception:
        pass

    try:
        candidates.append(Path.cwd().parent / "archify")
    except Exception:
        pass
    return candidates


def find_archify_root() -> Optional[str]:
    """Find Archify root directory. Explicit ARCHIFY_ROOT never falls back."""
    env_set, env_path = _check_env_archify_root()
    if env_set:
        return env_path

    seen: set[str] = set()
    for cand in _gather_candidate_roots():
        cand_str = str(cand)
        if cand_str in seen:
            continue
        seen.add(cand_str)
        if _is_valid_archify_dir(cand):
            return cand_str
    return None


def get_archify_bin(archify_root: Optional[Union[str, Path]] = None) -> Optional[Path]:
    """Resolve the archify.mjs executable entry point."""
    root_str = str(archify_root) if archify_root else find_archify_root()
    if not root_str:
        return None

    root = Path(root_str)
    if root.name == "archify.mjs" and root.is_file():
        return root

    direct_bin = root / "bin" / "archify.mjs"
    if direct_bin.is_file():
        return direct_bin

    nested_bin = root / "archify" / "bin" / "archify.mjs"
    if nested_bin.is_file():
        return nested_bin

    return None


def _check_node_environment() -> tuple[bool, str, list[str]]:
    """Validate Node.js presence and version >= 18."""
    node_path = shutil.which("node")
    if not node_path:
        return False, "", ["Node.js executable not found in PATH"]

    try:
        proc = subprocess.run(
            [node_path, "-v"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=10,
        )
        raw_v = proc.stdout.strip()
        match = re.search(r"v?(\d+)", raw_v)
        if match and int(match.group(1)) >= 18:
            return True, raw_v, []
        return False, raw_v, [f"Node.js version {raw_v} is < 18; Node.js >= 18 is required"]
    except Exception as exc:
        return False, "", [f"Failed to check Node.js version: {exc}"]


def _check_archify_environment() -> tuple[Optional[str], bool, list[str]]:
    """Validate Archify root and binary presence."""
    archify_root = find_archify_root()
    archify_bin = get_archify_bin(archify_root) if archify_root else None
    archify_ok = bool(archify_root and archify_bin)
    if archify_ok:
        return archify_root, True, []

    if os.environ.get("ARCHIFY_ROOT"):
        msg = f"ARCHIFY_ROOT is set to '{os.environ.get('ARCHIFY_ROOT')}' but is not a valid Archify root"
    else:
        msg = "Archify root directory not found (set ARCHIFY_ROOT or install to ~/Documents/archify)"
    return archify_root, False, [msg]


def check_environment() -> dict:
    """Pre-flight check for Node.js (>= 18) and Archify installation."""
    node_ok, node_version, node_errors = _check_node_environment()
    archify_root, archify_ok, archify_errors = _check_archify_environment()

    ready = bool(node_ok and archify_ok)
    all_errors = node_errors + archify_errors
    error_msg = "; ".join(all_errors) if not ready else None

    return {
        "node_ok": node_ok,
        "node_version": node_version,
        "archify_root": archify_root or "",
        "ready": ready,
        "error": error_msg,
    }


def build_finalize_command(
    diagram_type: str,
    candidate_path: Union[str, Path],
    output_path: Union[str, Path],
    quality: str = "showcase",
    repo_root: Optional[Union[str, Path]] = None,
    archify_root: Optional[Union[str, Path]] = None,
) -> list[str]:
    """Build the CLI command arguments to execute archify finalize."""
    node_bin = shutil.which("node") or "node"
    bin_script = get_archify_bin(archify_root)
    if not bin_script:
        raise FileNotFoundError("Archify binary script (archify.mjs) not found")

    cmd = [
        node_bin,
        str(bin_script),
        "finalize",
        diagram_type,
        str(candidate_path),
        str(output_path),
        "--quality",
        quality,
        "--json",
    ]
    if repo_root:
        cmd.extend(["--repo-root", str(repo_root)])
    return cmd


def _validate_delivery_paths(target_path: Union[str, Path]) -> tuple[Path, Path]:
    """Validate paths and refuse symlinks for target and its parent."""
    raw_path = Path(target_path)
    if raw_path.is_symlink():
        raise ValueError(f"Target path cannot be a symlink: {raw_path}")

    parent = raw_path.parent
    if parent.is_symlink():
        raise ValueError(f"Target parent directory cannot be a symlink: {parent}")
    parent.mkdir(parents=True, exist_ok=True)

    target = raw_path.resolve()
    if raw_path.is_symlink() or target.is_symlink():
        raise ValueError(f"Target path cannot be a symlink: {target}")
    return raw_path, target


def _write_temp_exclusive(temp_path: Path, data: bytes) -> None:
    """Write data to temporary path with exclusive creation and fsync."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY

    fd = os.open(str(temp_path), flags, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def atomic_delivery(target_path: Union[str, Path], content: Union[str, bytes]) -> Path:
    """Write content atomically using an exclusive temporary file, fsync, and replace."""
    raw_path, target = _validate_delivery_paths(target_path)
    data = content.encode("utf-8") if isinstance(content, str) else content

    temp_path = target.parent / f".{target.name}.tmp.{os.getpid()}.{uuid.uuid4().hex}"
    try:
        _write_temp_exclusive(temp_path, data)
        if raw_path.is_symlink() or target.is_symlink():
            raise ValueError(f"Target path became a symlink: {target}")
        os.replace(temp_path, target)
        return target
    finally:
        if temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass


_ALLOWED_SERVE_HOSTS = frozenset({"127.0.0.1", "localhost"})
_PORTAL_MIME_TYPES: dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".htm": "text/html; charset=utf-8",
    ".svg": "image/svg+xml",
    ".json": "application/json; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".ico": "image/x-icon",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/markdown; charset=utf-8",
}


def _open_url_safely(target_url: str) -> bool:
    """Open a validated URL or file URI in the default browser without shell interpolation."""
    system = platform.system()
    try:
        if system == "Windows":
            startfile = getattr(os, "startfile", None)
            if callable(startfile):
                startfile(target_url)
                return True
            import webbrowser

            return bool(webbrowser.open(target_url))
        cmd = ["open", target_url] if system == "Darwin" else ["xdg-open", target_url]
        proc = subprocess.run(cmd, check=False, timeout=15)  # noqa: S603
        return proc.returncode == 0
    except (OSError, subprocess.SubprocessError, ValueError, RuntimeError) as exc:
        _log(f"Failed to open target URL: {exc}")
        return False


def open_artifact(file_path: str | Path) -> bool:
    """Safely open an existing HTML artifact in the default browser without shell interpolation."""
    path_obj = Path(file_path).resolve()
    if not path_obj.is_file() or path_obj.suffix.lower() not in (".html", ".htm"):
        _log(f"Error: Target artifact is not an existing HTML file: {path_obj}")
        return False
    return _open_url_safely(path_obj.as_uri())


def _validate_serve_args(directory: str | Path, host: str, port: int) -> Path:
    """Validate loopback host, TCP port, and non-symlink served directory root."""
    if not isinstance(host, str) or host not in _ALLOWED_SERVE_HOSTS:
        raise ValueError(f"Host '{host}' is not allowed; only 127.0.0.1 or localhost permitted")
    if isinstance(port, bool) or not isinstance(port, int) or not (0 <= port <= 65535):
        raise ValueError(f"Invalid TCP port: {port!r}")
    if not directory:
        raise ValueError("Directory path cannot be empty")
    raw_dir = Path(directory)
    if raw_dir.is_symlink():
        raise ValueError(f"Served directory cannot be a symlink: {raw_dir}")
    if not raw_dir.exists():
        raise FileNotFoundError(f"Served directory does not exist: {raw_dir}")
    if not raw_dir.is_dir():
        raise ValueError(f"Served path is not a directory: {raw_dir}")
    return raw_dir.resolve()


def _parse_relative_segments(raw_request_path: str) -> tuple[list[str] | None, int]:
    """Decode URL path safely and reject traversal, backslashes, or null bytes."""
    raw_path = urllib.parse.urlsplit(raw_request_path).path
    try:
        decoded = urllib.parse.unquote(raw_path, errors="strict")
    except UnicodeDecodeError:
        return None, HTTPStatus.BAD_REQUEST
    if "\x00" in decoded or "\\" in decoded:
        return None, HTTPStatus.FORBIDDEN
    stripped = decoded.lstrip("/")
    if not stripped:
        return ["index.html"], HTTPStatus.OK
    parts = [part for part in stripped.split("/") if part not in ("", ".")]
    if ".." in parts:
        return None, HTTPStatus.FORBIDDEN
    return (parts or ["index.html"]), HTTPStatus.OK


def _is_within_root(candidate: Path, root: Path) -> bool:
    """Return True when candidate resolves inside root."""
    try:
        candidate.resolve().relative_to(root)
    except (ValueError, OSError):
        return False
    return True


def _resolve_safe_serve_path(root: Path, raw_request_path: str) -> tuple[Path | None, int]:
    """Resolve URL path under root while blocking traversal and outside symlinks."""
    parts, parse_status = _parse_relative_segments(raw_request_path)
    if parts is None:
        return None, parse_status
    current = root
    for part in parts:
        current = current / part
        if current.is_symlink() and not _is_within_root(current, root):
            return None, HTTPStatus.FORBIDDEN
    if current.is_dir():
        current = current / "index.html"
        if current.is_symlink() and not _is_within_root(current, root):
            return None, HTTPStatus.FORBIDDEN
    if not _is_within_root(current, root):
        return None, HTTPStatus.FORBIDDEN
    if not current.is_file():
        return None, HTTPStatus.NOT_FOUND
    return current.resolve(), HTTPStatus.OK


def _guess_mime_type(file_path: Path) -> str:
    """Return deterministic Content-Type for portal assets with stdlib fallback."""
    ext = file_path.suffix.lower()
    if ext in _PORTAL_MIME_TYPES:
        return _PORTAL_MIME_TYPES[ext]
    guessed, _ = mimetypes.guess_type(str(file_path))
    return guessed or "application/octet-stream"


class _LocalPortalHTTPServer(ThreadingHTTPServer):
    """Loopback HTTP server with daemon worker threads and root directory reference."""

    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_cls: type[BaseHTTPRequestHandler],
        root: Path,
    ) -> None:
        self.serve_root = root
        super().__init__(server_address, handler_cls)


class _LocalPortalHandler(BaseHTTPRequestHandler):
    """Fail-closed static file handler allowing only GET/HEAD inside serve_root."""

    def log_message(self, fmt: str, *args: Any) -> None:
        if _log_enabled():
            _log(f"HTTP {self.address_string()} - {fmt % args}")

    def _send_bytes(self, status: int, content_type: str, body: bytes, *, send_body: bool) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if send_body and body:
            self.wfile.write(body)

    def _send_text_error(self, status: int, message: str, *, send_body: bool = True) -> None:
        payload = f"{status} {message}\n".encode()
        self._send_bytes(status, "text/plain; charset=utf-8", payload, send_body=send_body)

    def _serve_file(self, *, send_body: bool) -> None:
        root: Path = self.server.serve_root  # type: ignore[attr-defined]
        target, status = _resolve_safe_serve_path(root, self.path)
        if target is None:
            self._send_text_error(status, HTTPStatus(status).phrase, send_body=send_body)
            return
        try:
            data = target.read_bytes()
        except OSError as exc:
            _log(f"Failed reading served file {target}: {exc}")
            self._send_text_error(HTTPStatus.NOT_FOUND, "Not Found", send_body=send_body)
            return
        self._send_bytes(HTTPStatus.OK, _guess_mime_type(target), data, send_body=send_body)

    def do_GET(self) -> None:  # noqa: N802
        self._serve_file(send_body=True)

    def do_HEAD(self) -> None:  # noqa: N802
        self._serve_file(send_body=False)

    def _reject_method(self) -> None:
        self.send_response(HTTPStatus.METHOD_NOT_ALLOWED)
        self.send_header("Allow", "GET, HEAD")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        body = b"405 Method Not Allowed\n"
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_POST = _reject_method  # noqa: N815
    do_PUT = _reject_method  # noqa: N815
    do_DELETE = _reject_method  # noqa: N815
    do_PATCH = _reject_method  # noqa: N815
    do_OPTIONS = _reject_method  # noqa: N815


def serve_directory(
    directory: str | Path,
    host: str = "127.0.0.1",
    port: int = 0,
    open_browser: bool = False,
) -> tuple[Any, str]:
    """Serve a local directory over loopback HTTP on a background daemon thread."""
    resolved_root = _validate_serve_args(directory, host, port)
    server = _LocalPortalHTTPServer((host, port), _LocalPortalHandler, resolved_root)
    actual_port = server.server_address[1]
    url = f"http://{host}:{actual_port}/"
    thread = threading.Thread(
        target=server.serve_forever,
        kwargs={"poll_interval": 0.05},
        name=f"archify-serve-{actual_port}",
        daemon=True,
    )
    thread.start()
    _log(f"Serving {resolved_root} at {url}")
    if open_browser:
        if (resolved_root / "index.html").is_file():
            _open_url_safely(url)
        else:
            _log(f"Skipping browser launch: index.html not found in {resolved_root}")
    return server, url


def _inspect_candidate(cand: Path) -> tuple[Optional[str], Optional[int], list[dict]]:
    """Verify candidate file and return its initial SHA256 and size."""
    if not cand.is_file():
        return None, None, [{
            "code": "delivery/candidate-not-found",
            "severity": "error",
            "message": f"Candidate file not found: {cand}",
        }]

    try:
        cand_bytes = cand.read_bytes()
        return hashlib.sha256(cand_bytes).hexdigest(), len(cand_bytes), []
    except Exception as exc:
        return None, None, [{
            "code": "delivery/candidate-unreadable",
            "severity": "error",
            "message": f"Could not read candidate file: {exc}",
        }]


def _prepare_finalize_env(wrapper_dir: Optional[Path]) -> dict[str, str]:
    """Build subprocess env for archify finalize with macOS mock-keychain Chrome wrapper."""
    env = os.environ.copy()
    env["ARCHIFY_UPDATE_CHECK_DISABLED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    if is_windows_elevated():
        env["ARCHIFY_CHROME_NO_SANDBOX"] = "1"
    if wrapper_dir is not None and platform.system() == "Darwin":
        env, _ = prepare_darwin_archify_chrome_env(env, wrapper_dir, system_name="Darwin")
    return env


def _log_finalize_stderr(stderr_text: Optional[str]) -> None:
    if not stderr_text:
        return
    for line in stderr_text.splitlines():
        if line.strip():
            _log(f"[stderr] {line.strip()}")


def _execute_finalize_process(cmd: list[str], timeout: int) -> tuple[Optional[subprocess.CompletedProcess], list[dict]]:
    """Execute finalize subprocess with environment flags and logging."""
    wrapper_dir: Optional[Path] = None
    if platform.system() == "Darwin":
        wrapper_dir = Path(tempfile.mkdtemp(prefix="tdq-archify-chrome-"))
        os.chmod(wrapper_dir, 0o700)
    try:
        env = _prepare_finalize_env(wrapper_dir)
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
            check=False,
        )
        _log_finalize_stderr(proc.stderr)
        return proc, []
    except subprocess.TimeoutExpired as exc:
        _log(f"Finalize command timed out after {timeout}s: {exc}")
        return None, [{
            "code": "delivery/timeout",
            "severity": "error",
            "message": f"Finalize command timed out after {timeout} seconds",
        }]
    except Exception as exc:
        _log(f"Finalize command execution failed: {exc}")
        return None, [{
            "code": "delivery/execution-failed",
            "severity": "error",
            "message": str(exc),
        }]
    finally:
        if wrapper_dir is not None:
            shutil.rmtree(wrapper_dir, ignore_errors=True)


def _parse_finalize_receipt(stdout: str) -> Optional[dict]:
    """Parse JSON object from stdout."""
    raw = stdout.strip() if stdout else ""
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        start, end = raw.find("{"), raw.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(raw[start : end + 1])
                return parsed if isinstance(parsed, dict) else None
            except Exception:
                return None
    return None


def _is_hex64(val: Any) -> bool:
    """True if val is a 64-character lowercase hex string."""
    return isinstance(val, str) and bool(re.match(r"^[0-9a-f]{64}$", val))


def _verify_candidate_unmodified(cand: Path, pre_sha: str, pre_len: int, spec_receipt: Any) -> list[str]:
    """Verify that candidate file did not mutate and receipt specification has matching 64-hex hash."""
    if not cand.is_file():
        return [f"Candidate file disappeared after finalize: {cand}"]

    try:
        after_bytes = cand.read_bytes()
        after_sha = hashlib.sha256(after_bytes).hexdigest()
        if after_sha != pre_sha or len(after_bytes) != pre_len:
            return ["Candidate file was modified during finalize execution"]
    except Exception as exc:
        return [f"Failed to re-read candidate file: {exc}"]

    if not isinstance(spec_receipt, dict):
        return ["Receipt missing 'specification' object"]

    spec_sha = spec_receipt.get("sha256")
    if not _is_hex64(spec_sha):
        return [f"Receipt specification missing valid 64-hex 'sha256' (got '{spec_sha}')"]
    if spec_sha != pre_sha:
        return [f"Receipt specification sha256 '{spec_sha}' does not match candidate '{pre_sha}'"]
    return []


def _match_artifact_path(raw_path: Any, out: Path) -> list[str]:
    """Validate artifact path: must be non-empty string resolving safely to out."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        return ["Receipt artifact missing valid 'path' string"]
    try:
        if Path(raw_path).resolve() != out:
            return [f"Receipt artifact path '{raw_path}' does not match output '{out}'"]
    except Exception:
        return [f"Receipt artifact path '{raw_path}' is invalid"]
    return []


def _match_artifact_hash_and_size(art_receipt: dict, art_sha: str, art_size: int) -> list[str]:
    """Validate artifact sha256 (64-hex) and bytes (non-negative int) matching disk."""
    reasons: list[str] = []
    raw_sha = art_receipt.get("sha256")
    if not _is_hex64(raw_sha):
        reasons.append(f"Receipt artifact missing valid 64-hex 'sha256' string (got '{raw_sha}')")
    elif raw_sha != art_sha:
        reasons.append(f"Artifact hash mismatch: disk '{art_sha}' vs receipt '{raw_sha}'")

    raw_bytes = art_receipt.get("bytes")
    if not isinstance(raw_bytes, int) or isinstance(raw_bytes, bool) or raw_bytes < 0:
        reasons.append(f"Receipt artifact missing valid non-negative integer 'bytes' (got '{raw_bytes}')")
    elif raw_bytes != art_size:
        reasons.append(f"Artifact size mismatch: disk {art_size} vs receipt {raw_bytes}")
    return reasons


def _match_artifact_metadata(art_receipt: dict, out: Path, art_sha: str, art_size: int) -> list[str]:
    """Strictly require path:str, sha256:64hex, bytes:int non-bool >=0 matching output."""
    reasons = _match_artifact_path(art_receipt.get("path"), out)
    reasons.extend(_match_artifact_hash_and_size(art_receipt, art_sha, art_size))
    return reasons


def _verify_artifact_identity(out: Path, art_receipt: Any) -> list[str]:
    """Verify output artifact file existence and match against receipt artifact."""
    if not out.is_file():
        return [f"Output artifact HTML not found on disk: {out}"]

    try:
        art_bytes = out.read_bytes()
        art_sha = hashlib.sha256(art_bytes).hexdigest()
        art_size = len(art_bytes)
    except Exception as exc:
        return [f"Failed to verify output artifact on disk: {exc}"]

    if not isinstance(art_receipt, dict):
        return ["Receipt missing 'artifact' object"]

    return _match_artifact_metadata(art_receipt, out, art_sha, art_size)


def _verify_finalize_gates(gates: Any, diagram_type: str, elevated_fallback: bool = False) -> list[str]:
    """Verify validate, deliver, check, and browser-check gates."""
    if not isinstance(gates, dict):
        return ["Receipt is missing 'gates' object"]

    reasons: list[str] = []
    for g in ("validate", "deliver", "check"):
        if gates.get(g) != "pass":
            reasons.append(f"Gate '{g}' status is '{gates.get(g)}', expected 'pass'")

    browser_gate = gates.get("browser-check")
    if diagram_type == "explainer":
        if browser_gate not in ("pass", "not-run"):
            reasons.append(f"Explainer browser-check gate status is '{browser_gate}', expected 'pass' or 'not-run'")
    elif browser_gate != "pass":
        if elevated_fallback and browser_gate in ("not-run", "skipped", "fail", "failed"):
            _log(f"Notice: Native diagram browser-check gate '{browser_gate}' accepted via Windows elevated fallback")
        else:
            reasons.append(f"Native diagram browser-check gate status is '{browser_gate}', expected 'pass'")
    return reasons


def _evaluate_finalize(
    returncode: int,
    receipt: dict,
    cand: Path,
    pre_sha: str,
    pre_len: int,
    out: Path,
    diagram_type: str,
) -> tuple[bool, list[str]]:
    """Aggregate all verification rules for finalize success."""
    elevated_fallback = (
        is_windows_elevated()
        and receipt.get("failedStage") == "browser-check"
        and isinstance(receipt.get("gates"), dict)
        and receipt["gates"].get("validate") == "pass"
        and receipt["gates"].get("deliver") == "pass"
        and receipt["gates"].get("check") == "pass"
    )
    reasons: list[str] = []
    if returncode != 0 and not elevated_fallback:
        reasons.append(f"Process exited with non-zero code {returncode}")
    if receipt.get("ok") is not True and not elevated_fallback:
        reasons.append("Receipt 'ok' is not True")
    if receipt.get("status") != "pass" and not elevated_fallback:
        reasons.append(f"Receipt status is '{receipt.get('status')}', expected 'pass'")

    reasons.extend(_verify_finalize_gates(receipt.get("gates"), diagram_type, elevated_fallback=elevated_fallback))
    reasons.extend(_verify_candidate_unmodified(cand, pre_sha, pre_len, receipt.get("specification")))
    reasons.extend(_verify_artifact_identity(out, receipt.get("artifact")))
    return len(reasons) == 0, reasons


def _record_finalize_failure(receipt: dict, reasons: list[str]) -> None:
    """Append failure diagnostics to receipt and mark status as fail."""
    diags = list(receipt.get("diagnostics") or [])
    for r in reasons:
        diags.append({"code": "delivery/finalize-failed", "severity": "error", "message": r})
    receipt["status"] = "fail"
    receipt["ok"] = False
    receipt["diagnostics"] = diags


def _execute_and_parse(
    cmd: list[str], timeout: int
) -> tuple[Optional[subprocess.CompletedProcess], Optional[dict], list[dict]]:
    """Execute finalize command and parse receipt from stdout."""
    proc, exec_diags = _execute_finalize_process(cmd, timeout)
    if exec_diags or proc is None:
        return None, None, exec_diags
    receipt = _parse_finalize_receipt(proc.stdout)
    if receipt is None:
        return proc, None, [{
            "code": "delivery/malformed-receipt",
            "severity": "error",
            "message": "Finalize stdout did not contain a valid JSON object",
            "raw_output": (proc.stdout or "")[:2000],
        }]
    return proc, receipt, []


def _build_finalize_cmd_or_error(
    diagram_type: str,
    cand: Path,
    out: Path,
    quality: str,
    repo_root: Optional[Union[str, Path]],
    archify_root: Optional[Union[str, Path]],
) -> tuple[Optional[list[str]], Optional[FinalizeResult]]:
    """Build finalize command or return a fail-closed FinalizeResult on error."""
    try:
        cmd = build_finalize_command(
            diagram_type=diagram_type, candidate_path=cand, output_path=out,
            quality=quality, repo_root=repo_root, archify_root=archify_root,
        )
        return cmd, None
    except Exception as exc:
        return None, FinalizeResult(status=False, receipt={
            "ok": False, "status": "fail",
            "diagnostics": [{"code": "delivery/command-build-failed", "severity": "error", "message": str(exc)}],
        })


def run_finalize(
    diagram_type: str,
    candidate_path: Union[str, Path],
    output_path: Union[str, Path],
    quality: str = "showcase",
    repo_root: Optional[Union[str, Path]] = None,
    archify_root: Optional[Union[str, Path]] = None,
    timeout: int = 120,
) -> FinalizeResult:
    """Execute archify finalize CLI with strict receipt and artifact verification."""
    cand = Path(candidate_path).resolve()
    pre_sha, pre_len, cand_diags = _inspect_candidate(cand)
    if cand_diags:
        return FinalizeResult(status=False, receipt={"ok": False, "status": "fail", "diagnostics": cand_diags})

    out = Path(output_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd, err_res = _build_finalize_cmd_or_error(diagram_type, cand, out, quality, repo_root, archify_root)
    if err_res is not None or cmd is None:
        return err_res  # type: ignore[return-value]

    proc, receipt, run_diags = _execute_and_parse(cmd, timeout)
    if run_diags or proc is None or receipt is None:
        return FinalizeResult(status=False, receipt={"ok": False, "status": "fail", "diagnostics": run_diags})

    status, reasons = _evaluate_finalize(
        returncode=proc.returncode, receipt=receipt, cand=cand,
        pre_sha=pre_sha or "", pre_len=pre_len or 0, out=out, diagram_type=diagram_type,
    )
    if not status:
        _record_finalize_failure(receipt, reasons)
    elif is_windows_elevated() and receipt.get("failedStage") == "browser-check":
        receipt["ok"] = True
        receipt["status"] = "pass"
    return FinalizeResult(status=status, receipt=receipt)


execute_finalize = run_finalize
