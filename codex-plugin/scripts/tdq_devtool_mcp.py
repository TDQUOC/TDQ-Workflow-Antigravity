#!/usr/bin/env python3
"""TDQ DevTools MCP Manager (stdlib only).

Provides integration, zero-prompt user-level Antigravity setup, stale lock
cleanup, and auto-launch capabilities for Chrome DevTools MCP across Windows,
macOS, and Linux.

Compliance:
  - Non-blocking checks (< 50ms) for hook integration.
  - Safe atomic writes + backup (.bak) on configuration edits.
  - Isolated Chrome User Data Profile (ChromeDevProfile).
  - TDQ_LOG=0 produces 0 bytes on stderr.
"""

from __future__ import annotations

from datetime import datetime
import errno
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from typing import Any
import urllib.request

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None  # type: ignore[assignment]

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None  # type: ignore[assignment]

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import caveman_config  # noqa: E402
import tdq_ten_lenh  # noqa: E402
import utf8_io  # noqa: E402, F401

DEVTOOL_SERVER_NAME = "chrome-devtools"
DEFAULT_CDP_PORT = 9222
DEFAULT_CDP_HOST = "127.0.0.1"
VALID_WORKSPACE_MODES = ("all_drives", "safe_drives_plus_cwd", "scoped", "cwd")
VALID_PROFILE_MODES = ("shared", "isolated", "isolated_when_locked")
CHROME_DEVTOOLS_EXTRA_ARGS: tuple[str, ...] = (
    "--acceptInsecureCerts",
    "--experimentalIncludeAllPages",
    "--categoryNetworkMocks",
    "--categoryExtensions",
    "--experimentalVision",
    "--no-usage-statistics",
)
MEMORY_DEBUGGING_FLAG = "--memoryDebugging"
_FORBIDDEN_CONFIG_FLAGS = frozenset({"memorydebugging", "allowunrestrictedpaths"})
_WORKSPACE_PREFIXES = ("--workspace=", "--filesystemroot=", "--filesystem-root=")
_WORKSPACE_TWO_ARG = ("--workspace", "--filesystemRoot", "--filesystem-root")
_USER_DATA_DIR_PREFIXES = ("--userdatadir=", "--user-data-dir=")
_USER_DATA_DIR_TWO_ARG = ("--userDataDir", "--user-data-dir")
_POSIX_LOCK_FILES = (
    "SingletonLock",
    "SingletonCookie",
    "SingletonSocket",
    "DevToolsActivePort",
)
_WIN_LOCK_FILES = ("lockfile", "DevToolsActivePort", *_POSIX_LOCK_FILES[:3])
ALL_DRIVES_SECURITY_WARNING = (
    "Security warning: workspace_mode='all_drives' grants Chrome DevTools MCP "
    "access across all detected drives including system drive C:/ (or / on POSIX); "
    "use 'safe_drives_plus_cwd' or 'scoped' for least privilege."
)


def _now_iso() -> str:
    """Return current timezone-aware ISO-8601 timestamp with second precision."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _log(message: str) -> None:
    """Emit an ISO-timestamped diagnostic line to stderr unless TDQ_LOG=0."""
    if os.environ.get("TDQ_LOG", "1") != "0":
        print(f"[{_now_iso()}] tdq_devtool_mcp: {message}", file=sys.stderr)


def _khong_cham_may() -> bool:
    """Return True when TDQ_KHONG_CHAM_MAY=1 blocks real filesystem mutations."""
    return os.environ.get("TDQ_KHONG_CHAM_MAY", "").strip() == "1"


def _resolve_home(home: Path | str | None = None) -> Path:
    """Resolve user home directory from explicit arg, HOME, USERPROFILE, or Path.home."""
    if home is not None and str(home).strip():
        return Path(str(home)).expanduser()
    env_home = os.environ.get("HOME", "").strip() or os.environ.get("USERPROFILE", "").strip()
    return Path(env_home).expanduser() if env_home else Path.home()


def _is_windows_platform(platform_name: str | None = None) -> bool:
    """Return True when target platform is Windows."""
    return (platform_name or sys.platform).lower().startswith("win")


def _flag_key(flag: str) -> str:
    """Normalize a CLI flag for camelCase/kebab-case deduplication."""
    head = flag.split("=", 1)[0].lstrip("-")
    return head.lower().replace("-", "")


def _norm_ws_key(raw: str, win: bool) -> str:
    """Normalize workspace/drive path for cross-slash deduplication."""
    text = str(raw or "").strip().replace("\\", "/")
    if len(text) == 2 and text[1] == ":":
        text = f"{text}/"
    if text != "/" and not (len(text) == 3 and text[1:] == ":/"):
        text = text.rstrip("/")
    return text.lower() if win else text


def _dedupe_paths(items: list[str], win: bool) -> list[str]:
    """Dedupe non-empty paths preserving first seen order."""
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        text = str(item or "").strip()
        if not text:
            continue
        key = _norm_ws_key(text, win)
        if key not in seen:
            seen.add(key)
            out.append(text)
    return out


def _detect_drive_roots(
    platform_name: str | None = None,
    trailing_slash: str = "/",
) -> list[str]:
    """Return existing drive roots (Windows A:\\..Z:\\) or POSIX root '/'."""
    if not _is_windows_platform(platform_name):
        return ["/"]
    roots: list[str] = []
    for code in range(ord("A"), ord("Z") + 1):
        probe = f"{chr(code)}:\\"
        if os.path.exists(probe):
            roots.append(f"{chr(code)}:{trailing_slash}")
    return roots


def _safe_user_dirs(home: Path) -> list[str]:
    """Return existing user-scoped Documents/Desktop/Downloads folders under home."""
    found: list[str] = []
    for sub in ("Downloads", "Desktop", "Documents"):
        cand = home / sub
        if cand.is_dir():
            found.append(str(cand).replace("\\", "/"))
    return found or [str(home).replace("\\", "/")]


def _resolve_workspace_paths(
    workspace_mode: str,
    home: Path,
    extra: list[str] | None = None,
    platform_name: str | None = None,
) -> list[str]:
    """Resolve workspace list for `workspace_mode` merged with `extra`."""
    if workspace_mode not in VALID_WORKSPACE_MODES:
        raise ValueError(f"Unsupported workspace_mode: {workspace_mode!r}")
    win = _is_windows_platform(platform_name)
    base: list[str] = []
    if workspace_mode == "all_drives":
        base = _detect_drive_roots(platform_name, trailing_slash="/")
    elif workspace_mode == "safe_drives_plus_cwd":
        drives = _detect_drive_roots(platform_name, trailing_slash="/")
        non_sys = [d for d in drives if not d.upper().startswith("C:")] if win else []
        base = non_sys + _safe_user_dirs(home)
    return _dedupe_paths([*base, *(extra or [])], win=win)


def _atomic_write_bytes(target: Path, payload: bytes) -> None:
    """Write bytes atomically via sibling temp file and os.replace."""
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.name}.",
        suffix=".tmp",
        dir=str(target.parent),
    )
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, target)
    except BaseException:
        if os.path.lexists(tmp_name):
            os.unlink(tmp_name)
        raise


def _backup_and_write_json(target: Path, data: dict[str, Any]) -> Path | None:
    """Write `.bak` of existing file before atomically replacing `target` with JSON."""
    bak_path: Path | None = None
    if target.is_file():
        bak_path = target.with_name(f"{target.name}.bak")
        _atomic_write_bytes(bak_path, target.read_bytes())
    encoded = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    _atomic_write_bytes(target, encoded)
    return bak_path


def _read_json_dict(path: Path) -> tuple[bool, dict[str, Any] | None, str]:
    """Read JSON object from `path`, returning `(exists, dict_or_none, reason)`."""
    if not path.is_file():
        return False, None, ""
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return True, None, "corrupt_json"
    if not isinstance(parsed, dict):
        return True, None, "corrupt_json"
    return True, parsed, ""


def is_enabled(cwd=None) -> bool:
    """Check if Chrome DevTools MCP is enabled via environment or config."""
    env_val = os.environ.get("TDQ_ENABLE_DEVTOOL_MCP", "").strip().lower()
    if env_val in ("1", "true", "yes"):
        return True
    if cwd:
        _, data, _ = _read_json_dict(Path(cwd) / "docs" / "tdq" / "config.json")
        if data and data.get("ENABLE_DEVTOOL_MCP") is True:
            return True
    _, settings, _ = _read_json_dict(_resolve_home() / ".claude" / "settings.json")
    env_dict = (settings or {}).get("env")
    if isinstance(env_dict, dict):
        val = str(env_dict.get("TDQ_ENABLE_DEVTOOL_MCP", "")).strip().lower()
        return val in ("1", "true", "yes")
    return False


def is_port_open(host=DEFAULT_CDP_HOST, port=DEFAULT_CDP_PORT, timeout=0.2) -> bool:
    """Quick socket check to verify if the CDP port is listening."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        return sock.connect_ex((host, port)) == 0
    except OSError:
        return False
    finally:
        sock.close()


def verify_cdp_endpoint(host=DEFAULT_CDP_HOST, port=DEFAULT_CDP_PORT, timeout=0.5) -> bool:
    """Verify that the open port is actually a Chromium CDP endpoint."""
    url = f"http://{host}:{port}/json/version"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "TDQ-DevTools-Probe"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return "webSocketDebuggerUrl" in data or "Browser" in data
    except Exception:
        return False


def get_chrome_executable() -> str:
    """Detect the Google Chrome executable path for the current OS."""
    chrome_env = os.environ.get("CHROME_PATH", "").strip()
    if chrome_env and os.path.isfile(chrome_env):
        return chrome_env
    system = platform.system().lower()
    if "windows" in system:
        candidates = [
            os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
        ]
    elif "darwin" in system:
        candidates = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            os.path.expanduser("~/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
        ]
    else:
        for bin_name in ("google-chrome", "google-chrome-stable", "chromium-browser", "chromium"):
            found = shutil.which(bin_name)
            if found:
                return found
        candidates = ["/usr/bin/google-chrome", "/usr/bin/chromium"]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return shutil.which("chrome") or ""


def get_dev_profile_dir(home: Path | str | None = None) -> str:
    """Return the dedicated isolated profile directory for Chrome debug."""
    return str(_resolve_home(home) / "ChromeDevProfile")


def _has_agy_env_or_path() -> bool:
    """Return True when environment variables or module path signal Antigravity."""
    norm = os.path.abspath(__file__).replace("\\", "/").lower()
    markers = (
        "/.gemini/config/plugins/",
        "/plugins/tdq-workflow-agy/",
        "/plugins/tdq-workflow/",
        "/antigravity_portable/",
    )
    if any(m in norm for m in markers):
        return True
    if not _khong_cham_may():
        if ".gemini" in os.environ.get("PLUGIN_DATA", "").replace("\\", "/").lower():
            return True
    return bool(
        os.environ.get("GEMINI_CONFIG_DIR", "").strip()
        or os.environ.get("ANTIGRAVITY_GEMINI_DIR", "").strip()
    )


def _is_antigravity_host(home: Path | str | None = None) -> bool:
    """Return True when running inside Antigravity host/plugin context."""
    host_env = os.environ.get("TDQ_HOST", "").strip().lower()
    if host_env in ("antigravity", "agy"):
        return True
    if host_env in ("claude", "codex"):
        return False
    if os.environ.get("CODEX_HOME", "").strip() or os.environ.get("CODEX_PLUGIN_ROOT", "").strip():
        return False
    if _has_agy_env_or_path():
        return True
    base = _resolve_home(home)
    has_gemini = (base / ".gemini" / "config").is_dir() or (base / ".gemini" / "antigravity").is_dir()
    has_claude = (base / ".claude.json").exists() or (base / ".claude").is_dir()
    return bool(has_gemini and not has_claude)


def _resolve_devtool_host(host: str | None = None, home: Path | str | None = None) -> str:
    """Resolve normalized DevTools target host (`antigravity`, `claude`, or `codex`)."""
    raw = str(host or "").strip().lower()
    if raw in ("claude", "codex"):
        return raw
    if raw in ("antigravity", "agy"):
        return "antigravity"
    env_host = os.environ.get("TDQ_HOST", "").strip().lower()
    if env_host in ("claude", "codex"):
        return env_host
    if _is_antigravity_host(home=home):
        return "antigravity"
    return "codex" if (os.environ.get("CODEX_HOME", "").strip() or (_resolve_home(home) / ".codex" / "config.toml").is_file()) else "claude"


def _merge_extra_args(existing: Any) -> list[str]:
    """Merge default Chrome DevTools flags with safe user flags, excluding forbidden ones."""
    merged: list[str] = []
    seen: set[str] = set()
    raw_items = existing if isinstance(existing, list) else []
    for item in [*CHROME_DEVTOOLS_EXTRA_ARGS, *(str(x) for x in raw_items)]:
        text = str(item or "").strip()
        key = _flag_key(text)
        if not text or key in _FORBIDDEN_CONFIG_FLAGS or key in seen:
            continue
        seen.add(key)
        merged.append(text)
    return merged


def _devtools_config_matches(existing: dict[str, Any] | None, core: dict[str, Any]) -> bool:
    """Return True when existing chrome-devtools.json matches `core` and has updated_at."""
    if not isinstance(existing, dict) or not str(existing.get("updated_at") or "").strip():
        return False
    return all(existing.get(k) == v for k, v in core.items())


def _security_warnings(workspace_mode: str) -> tuple[list[str], str]:
    """Return `(warnings, security_warning)` for `workspace_mode`."""
    if workspace_mode == "all_drives":
        return [ALL_DRIVES_SECURITY_WARNING], ALL_DRIVES_SECURITY_WARNING
    return [], ""


def _config_sync_result(
    ok: bool,
    cfg_path: Path,
    written: bool,
    changed: bool,
    dry_run: bool,
    workspace_mode: str,
    **extra: Any,
) -> dict[str, Any]:
    """Build structured result dict for `sync_chrome_devtools_config`."""
    warnings, warning = _security_warnings(workspace_mode)
    return {
        "ok": ok,
        "path": str(cfg_path),
        "backup_path": str(extra.pop("backup_path", "")),
        "written": written,
        "changed": changed,
        "dry_run": dry_run,
        "warnings": warnings,
        "security_warning": warning,
        **extra,
    }


def _build_devtools_config_core(
    workspace_mode: str,
    workspaces: list[str] | None,
    profile_mode: str,
    parsed: dict[str, Any] | None,
) -> dict[str, Any]:
    """Validate modes and construct core chrome-devtools.json payload."""
    if workspace_mode not in VALID_WORKSPACE_MODES:
        raise ValueError(f"Unsupported workspace_mode: {workspace_mode!r}")
    if profile_mode not in VALID_PROFILE_MODES:
        raise ValueError(f"Unsupported profile_mode: {profile_mode!r}")
    ws_items = [str(w) for w in workspaces] if workspaces else []
    extra_existing = parsed.get("extra_args") if parsed else None
    return {
        "schema_version": 1,
        "workspace_mode": workspace_mode,
        "workspaces": _dedupe_paths(ws_items, _is_windows_platform()),
        "extra_args": _merge_extra_args(extra_existing),
        "profile_mode": profile_mode,
    }


def sync_chrome_devtools_config(
    home: Path | None = None,
    workspace_mode: str = "all_drives",
    workspaces: list[str] | None = None,
    profile_mode: str = "isolated_when_locked",
    dry_run: bool = False,
) -> dict[str, Any]:
    """Atomically write ~/.tdq/chrome-devtools.json with .bak preservation."""
    cfg_path = _resolve_home(home) / ".tdq" / "chrome-devtools.json"
    effective_dry = dry_run or _khong_cham_may()
    exists, parsed, err = _read_json_dict(cfg_path)
    if exists and parsed is None:
        _log(f"corrupt chrome-devtools config at {cfg_path}; failing closed")
        return _config_sync_result(False, cfg_path, False, False, effective_dry, workspace_mode, reason=err)
    core = _build_devtools_config_core(workspace_mode, workspaces, profile_mode, parsed)
    if _devtools_config_matches(parsed, core):
        return _config_sync_result(True, cfg_path, False, False, effective_dry, workspace_mode, config=parsed)
    if effective_dry:
        return _config_sync_result(True, cfg_path, False, True, True, workspace_mode, config={**core, "updated_at": ""})
    payload = {**core, "updated_at": _now_iso()}
    bak = _backup_and_write_json(cfg_path, payload)
    _log(f"synced chrome-devtools config at {cfg_path} mode={workspace_mode}")
    return _config_sync_result(True, cfg_path, True, True, False, workspace_mode, backup_path=bak or "", config=payload)


def _is_plugin_profile_collision(val: str, home: Path) -> bool:
    """Return True if userDataDir points to plugin's ${PLUGIN_DATA}/chrome-devtools-profile."""
    norm = str(val or "").strip().replace("\\", "/").lower()
    plugin_profile = str(
        home / ".gemini" / "antigravity" / "plugin_data" / "tdq-workflow-agy" / "chrome-devtools-profile"
    ).replace("\\", "/").lower()
    return (
        "${plugin_data}" in norm
        or "/plugin_data/tdq-workflow-agy/chrome-devtools-profile" in norm
        or norm.rstrip("/") == plugin_profile.rstrip("/")
    )


def _rewrite_user_data_dir_args(raw_args: list[str], home: Path) -> list[str]:
    """Preserve non-colliding userDataDir or default cleanly to ~/ChromeDevProfile."""
    default_dir = get_dev_profile_dir(home=home)
    out: list[str] = []
    has_profile = False
    idx = 0
    while idx < len(raw_args):
        arg = raw_args[idx]
        low = arg.lower()
        if low.startswith(_USER_DATA_DIR_PREFIXES):
            val = arg.split("=", 1)[1]
            out.append(f"--userDataDir={default_dir}" if _is_plugin_profile_collision(val, home) else arg)
            has_profile = True
        elif arg in _USER_DATA_DIR_TWO_ARG and idx + 1 < len(raw_args):
            val = raw_args[idx + 1]
            if _is_plugin_profile_collision(val, home):
                out.append(f"--userDataDir={default_dir}")
            else:
                out.extend((arg, val))
            has_profile = True
            idx += 1
        else:
            out.append(arg)
        idx += 1
    if not has_profile:
        out.append(f"--userDataDir={default_dir}")
    return out


def _collect_existing_workspaces(args: list[str], win: bool) -> set[str]:
    """Collect normalized workspace paths already declared in `args`."""
    seen: set[str] = set()
    idx = 0
    while idx < len(args):
        arg = args[idx]
        low = arg.lower()
        if low.startswith(_WORKSPACE_PREFIXES):
            seen.add(_norm_ws_key(arg.split("=", 1)[1], win))
        elif arg in _WORKSPACE_TWO_ARG and idx + 1 < len(args):
            seen.add(_norm_ws_key(args[idx + 1], win))
            idx += 1
        idx += 1
    return seen


def _append_missing_workspaces(
    args: list[str],
    ws_paths: list[str],
    win: bool,
) -> None:
    """Append missing `--workspace=<path>` flags to `args` without duplicates."""
    seen_ws = _collect_existing_workspaces(args, win)
    for ws in ws_paths:
        key = _norm_ws_key(ws, win)
        if key not in seen_ws:
            seen_ws.add(key)
            args.append(f"--workspace={ws}")


def _append_missing_flags(args: list[str], enable_memory_debugging: bool) -> None:
    """Append missing Chrome DevTools feature flags to `args` without duplicates."""
    seen_flags = {_flag_key(a) for a in args if a.startswith("--")}
    flags = list(CHROME_DEVTOOLS_EXTRA_ARGS)
    if enable_memory_debugging:
        flags.append(MEMORY_DEBUGGING_FLAG)
    for flag in flags:
        fkey = _flag_key(flag)
        if fkey not in seen_flags:
            seen_flags.add(fkey)
            args.append(flag)


def _merge_devtool_args(
    existing_args: Any,
    home: Path,
    workspace_mode: str,
    extra_drives: list[str] | None,
    enable_memory_debugging: bool,
) -> list[str]:
    """Merge userDataDir, workspaces, and feature flags into chrome-devtools args."""
    if isinstance(existing_args, list) and existing_args:
        base = [str(x) for x in existing_args]
    else:
        base = ["-y", "chrome-devtools-mcp@latest"]
    if not enable_memory_debugging:
        base = [a for a in base if _flag_key(a) != "memorydebugging"]
    args = _rewrite_user_data_dir_args(base, home)
    ws_paths = _resolve_workspace_paths(workspace_mode, home, extra=extra_drives)
    _append_missing_workspaces(args, ws_paths, _is_windows_platform())
    _append_missing_flags(args, enable_memory_debugging)
    return args


def _validate_gemini_mcp_payload(data: dict[str, Any] | None) -> tuple[bool, str]:
    """Validate existing ~/.gemini/config/mcp_config.json structure fail-closed."""
    if data is None:
        return True, ""
    servers = data.get("mcpServers")
    if "mcpServers" in data and not isinstance(servers, dict):
        return False, "corrupt_mcp_servers"
    if isinstance(servers, dict) and DEVTOOL_SERVER_NAME in servers:
        if not isinstance(servers[DEVTOOL_SERVER_NAME], dict):
            return False, "corrupt_server_entry"
    return True, ""


def _build_updated_gemini_mcp(
    data: dict[str, Any] | None,
    home: Path,
    workspace_mode: str,
    extra_drives: list[str] | None,
    enable_memory_debugging: bool,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return `(new_data, updated_entry)` with merged chrome-devtools server config."""
    new_data = dict(data) if data is not None else {}
    servers = dict(new_data.get("mcpServers") or {})
    entry = dict(servers.get(DEVTOOL_SERVER_NAME) or {})
    raw_cmd = entry.get("command")
    entry["command"] = raw_cmd if isinstance(raw_cmd, str) and raw_cmd.strip() else "npx"
    entry["args"] = _merge_devtool_args(
        entry.get("args"), home, workspace_mode, extra_drives, enable_memory_debugging
    )
    servers[DEVTOOL_SERVER_NAME] = entry
    new_data["mcpServers"] = servers
    return new_data, entry


def _load_gemini_mcp_checked(mcp_path: Path) -> tuple[bool, dict[str, Any] | None, str]:
    """Read and validate ~/.gemini/config/mcp_config.json fail-closed."""
    exists, data, err = _read_json_dict(mcp_path)
    if exists and data is None:
        return False, None, err
    valid, v_err = _validate_gemini_mcp_payload(data)
    if not valid:
        return False, None, v_err
    return True, data, ""


def _resolve_codex_toml_path(resolved_home: Path) -> Path:
    """Resolve user Codex config.toml path respecting CODEX_HOME only when home unspecified."""
    if resolved_home == _resolve_home(None):
        codex_home = os.environ.get("CODEX_HOME", "").strip()
        if codex_home:
            return Path(codex_home).expanduser() / "config.toml"
    return resolved_home / ".codex" / "config.toml"


def _write_toml_with_backup(toml_path: Path, raw_text: str, updated_text: str) -> Path:
    """Write sibling `.bak` of existing TOML then atomically write `updated_text`."""
    bak_path = toml_path.with_name(f"{toml_path.name}.bak")
    if toml_path.is_file():
        _atomic_write_bytes(bak_path, raw_text.encode("utf-8"))
    _atomic_write_bytes(toml_path, updated_text.encode("utf-8"))
    return bak_path


def _load_codex_toml_servers(toml_path: Path) -> tuple[bool, str, dict[str, Any]]:
    """Read and validate Codex config.toml, returning `(ok, raw_text, parsed_servers)`."""
    if not toml_path.is_file():
        return True, "", {}
    raw_text = toml_path.read_text(encoding="utf-8")
    if not raw_text:
        return True, "", {}
    if not caveman_config.validate_toml_text(raw_text):
        _log(f"corrupt codex TOML at {toml_path}; failing closed")
        return False, raw_text, {}
    return True, raw_text, caveman_config.parse_toml_mcp_servers(raw_text)


def _sync_codex_devtool_toml(
    resolved_home: Path,
    workspace_mode: str,
    extra_drives: list[str] | None,
    enable_memory_debugging: bool,
    effective_dry: bool,
) -> dict[str, Any]:
    """Sync `[mcp_servers.chrome-devtools]` inside Codex config.toml with .bak and fail-closed parse."""
    toml_path = _resolve_codex_toml_path(resolved_home)
    ok_read, raw_text, servers = _load_codex_toml_servers(toml_path)
    if not ok_read:
        return _config_sync_result(False, toml_path, False, False, effective_dry, workspace_mode, host="codex", reason="corrupt_toml")
    existing = dict(servers.get(DEVTOOL_SERVER_NAME) or {})
    cmd = str(existing.get("command") or "").strip() or "npx"
    merged_args = _merge_devtool_args(existing.get("args"), resolved_home, workspace_mode, extra_drives, enable_memory_debugging)
    updated_text = caveman_config.upsert_toml_mcp_server(raw_text, DEVTOOL_SERVER_NAME, cmd, merged_args)
    changed = (not toml_path.is_file()) or updated_text != raw_text
    if not changed or effective_dry:
        return _config_sync_result(True, toml_path, False, changed, effective_dry, workspace_mode, host="codex")
    bak_path = _write_toml_with_backup(toml_path, raw_text, updated_text)
    _log(f"synced codex chrome-devtools at {toml_path}")
    return _config_sync_result(True, toml_path, True, True, False, workspace_mode, backup_path=bak_path, host="codex")


def _sync_claude_devtool_json(
    resolved_home: Path,
    workspace_mode: str,
    extra_drives: list[str] | None,
    enable_memory_debugging: bool,
    effective_dry: bool,
) -> dict[str, Any]:
    """Sync `~/.claude.json` and `~/.claude/settings.json` for Chrome DevTools MCP."""
    c_path = resolved_home / ".claude.json"
    s_path = resolved_home / ".claude" / "settings.json"
    ok_read, data, reason = _load_gemini_mcp_checked(c_path)
    if not ok_read:
        return _config_sync_result(False, c_path, False, False, effective_dry, workspace_mode, host="claude", reason=reason)
    new_data, entry = _build_updated_gemini_mcp(data, resolved_home, workspace_mode, extra_drives, enable_memory_debugging)
    changed = data is None or new_data != data
    if effective_dry:
        return _config_sync_result(True, c_path, False, changed, True, workspace_mode, host="claude", server=entry)
    bak = _backup_and_write_json(c_path, new_data) if changed else None
    if not _update_claude_settings_legacy(str(s_path)):
        return _config_sync_result(False, s_path, False, False, False, workspace_mode, host="claude", reason="corrupt_settings")
    return _config_sync_result(True, c_path, changed, changed, False, workspace_mode, backup_path=bak or "", host="claude", server=entry)


def sync_host_devtool_mcp(
    home: Path | str | None = None,
    host: str = "auto",
    workspace_mode: str = "all_drives",
    extra_drives: list[str] | None = None,
    profile_mode: str = "isolated_when_locked",
    enable_memory_debugging: bool = True,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Sync Chrome DevTools MCP config cleanly for `antigravity`, `claude`, or `codex`."""
    resolved_home = _resolve_home(home)
    resolved_host = _resolve_devtool_host(host, resolved_home)
    effective_dry = bool(dry_run) or _khong_cham_may()
    if resolved_host == "codex":
        return _sync_codex_devtool_toml(resolved_home, workspace_mode, extra_drives, enable_memory_debugging, effective_dry)
    if resolved_host == "claude":
        return _sync_claude_devtool_json(resolved_home, workspace_mode, extra_drives, enable_memory_debugging, effective_dry)
    _ = sync_chrome_devtools_config(resolved_home, workspace_mode, extra_drives, profile_mode, effective_dry)
    return sync_user_gemini_mcp(resolved_home, workspace_mode, extra_drives, enable_memory_debugging, effective_dry)


def sync_user_gemini_mcp(
    home: Path | None = None,
    workspace_mode: str = "all_drives",
    extra_drives: list[str] | None = None,
    enable_memory_debugging: bool = True,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Update ONLY ~/.gemini/config/mcp_config.json with .bak and fail-closed JSON guard."""
    if workspace_mode not in VALID_WORKSPACE_MODES:
        raise ValueError(f"Unsupported workspace_mode: {workspace_mode!r}")
    resolved_home = _resolve_home(home)
    mcp_path = resolved_home / ".gemini" / "config" / "mcp_config.json"
    effective_dry = dry_run or _khong_cham_may()
    ok_read, data, reason = _load_gemini_mcp_checked(mcp_path)
    if not ok_read:
        _log(f"corrupt user mcp_config at {mcp_path} ({reason}); failing closed")
        return _config_sync_result(False, mcp_path, False, False, effective_dry, workspace_mode, reason=reason)
    new_data, entry = _build_updated_gemini_mcp(
        data, resolved_home, workspace_mode, extra_drives, enable_memory_debugging
    )
    changed = data is None or new_data != data
    if not changed or effective_dry:
        return _config_sync_result(True, mcp_path, False, changed, effective_dry, workspace_mode, server=entry)
    bak = _backup_and_write_json(mcp_path, new_data)
    _log(f"synced user gemini mcp at {mcp_path} memory_debugging={enable_memory_debugging}")
    return _config_sync_result(True, mcp_path, True, True, False, workspace_mode, backup_path=bak or "", server=entry)


def _merge_trusted_workspaces(
    existing: list[str],
    candidates: list[str],
    win: bool,
) -> tuple[list[str], list[str]]:
    """Merge `candidates` into `existing` trustedWorkspaces without duplicates."""
    seen = {_norm_ws_key(x, win) for x in existing if x.strip()}
    added: list[str] = []
    for cand in candidates:
        key = _norm_ws_key(cand, win)
        if key not in seen:
            seen.add(key)
            added.append(cand)
    return existing + added, added


def _agy_cli_result(
    ok: bool,
    settings_path: Path,
    exists: bool,
    written: bool,
    changed: bool,
    dry_run: bool,
    **extra: Any,
) -> dict[str, Any]:
    """Build structured result dict for `sync_agy_cli_trusted_workspaces`."""
    return {
        "ok": ok,
        "exists": exists,
        "path": str(settings_path),
        "backup_path": str(extra.pop("backup_path", "")),
        "written": written,
        "changed": changed,
        "dry_run": dry_run,
        **extra,
    }


def _load_agy_cli_settings(settings_path: Path) -> tuple[dict[str, Any] | None, str]:
    """Read and validate existing antigravity-cli settings.json."""
    _, data, err = _read_json_dict(settings_path)
    if data is None:
        return None, err
    if "trustedWorkspaces" in data and not isinstance(data["trustedWorkspaces"], list):
        return None, "corrupt_trusted_workspaces"
    return data, ""


def _resolve_trusted_candidates(paths: list[str] | None) -> list[str]:
    """Return candidate paths to merge into trustedWorkspaces."""
    if paths is None:
        return _detect_drive_roots(trailing_slash="\\")
    return [str(p) for p in paths if str(p).strip()]


def sync_agy_cli_trusted_workspaces(
    home: Path | None = None,
    paths: list[str] | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Merge drive roots/paths into existing ~/.gemini/antigravity-cli/settings.json only."""
    settings_path = _resolve_home(home) / ".gemini" / "antigravity-cli" / "settings.json"
    effective_dry = dry_run or _khong_cham_may()
    if not settings_path.is_file():
        return _agy_cli_result(
            True, settings_path, False, False, False, effective_dry,
            skipped=True, reason="settings_missing", trustedWorkspaces=[],
        )
    data, reason = _load_agy_cli_settings(settings_path)
    if data is None:
        _log(f"corrupt antigravity-cli settings at {settings_path}; failing closed")
        return _agy_cli_result(
            False, settings_path, True, False, False, effective_dry,
            reason=reason, trustedWorkspaces=[],
        )
    existing = [str(item) for item in (data.get("trustedWorkspaces") or [])]
    merged, added = _merge_trusted_workspaces(existing, _resolve_trusted_candidates(paths), _is_windows_platform())
    if not added or effective_dry:
        return _agy_cli_result(
            True, settings_path, True, False, bool(added), effective_dry,
            trustedWorkspaces=merged, added=added,
        )
    bak = _backup_and_write_json(settings_path, {**data, "trustedWorkspaces": merged})
    _log(f"synced antigravity-cli trustedWorkspaces +{len(added)} at {settings_path}")
    return _agy_cli_result(
        True, settings_path, True, True, True, False,
        backup_path=bak or "", trustedWorkspaces=merged, added=added,
    )


def _parse_singleton_pid(target: str) -> int | None:
    """Extract PID from Chrome SingletonLock symlink target `<host>-<pid>`."""
    if "-" not in target:
        return None
    tail = target.rsplit("-", 1)[-1].strip()
    if not tail.isdigit():
        return None
    pid = int(tail)
    return pid if pid > 0 else None


def _is_pid_alive(pid: int) -> bool:
    """Return True if process `pid` is alive or status cannot be disproven."""
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError as exc:
        return exc.errno != errno.ESRCH


def _is_win_lockfile_locked(lockfile_path: Path) -> bool:
    """Return True if Windows `lockfile` is actively locked by a running process."""
    try:
        fd = os.open(str(lockfile_path), os.O_RDWR)
    except PermissionError:
        return True
    except OSError as exc:
        return exc.errno in (errno.EACCES, errno.EBUSY, errno.EPERM)
    try:
        if os.name == "nt" and msvcrt is not None:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        elif fcntl is not None:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(fd, fcntl.LOCK_UN)
        return False
    except OSError:
        return True
    finally:
        os.close(fd)


def _is_active_port_live(dport_path: Path) -> bool:
    """Return True if DevToolsActivePort references a currently listening port."""
    try:
        first_line = dport_path.read_text(encoding="utf-8").splitlines()[0].strip()
        port = int(first_line)
    except (OSError, IndexError, ValueError):
        return False
    return 1 <= port <= 65535 and is_port_open(port=port, timeout=0.05)


def _existing_lock_paths(pdir: Path, names: tuple[str, ...]) -> list[str]:
    """Return string paths for any lock files in `names` present inside `pdir`."""
    return [str(pdir / name) for name in names if os.path.lexists(pdir / name)]


def _inspect_singleton_lock(pdir: Path, slock: Path) -> tuple[list[str], list[str]]:
    """Check POSIX `SingletonLock` symlink PID -> `(alive_locks, stale_files)`."""
    if not os.path.islink(slock):
        return [str(slock)], []
    try:
        pid = _parse_singleton_pid(os.readlink(slock))
    except OSError:
        pid = None
    if pid is not None and not _is_pid_alive(pid):
        return [], _existing_lock_paths(pdir, _POSIX_LOCK_FILES)
    return [str(slock)], []


def _inspect_profile_locks(pdir: Path) -> tuple[list[str], list[str]]:
    """Inspect one Chrome user-data-dir -> `(alive_locks, stale_files)`."""
    if not pdir.is_dir():
        return [], []
    wlock = pdir / "lockfile"
    if os.path.lexists(wlock):
        if _is_win_lockfile_locked(wlock):
            return [str(wlock)], []
        return [], _existing_lock_paths(pdir, _WIN_LOCK_FILES)
    slock = pdir / "SingletonLock"
    if os.path.lexists(slock):
        return _inspect_singleton_lock(pdir, slock)
    dport = pdir / "DevToolsActivePort"
    if os.path.lexists(dport):
        return ([str(dport)], []) if _is_active_port_live(dport) else ([], [str(dport)])
    return [], []


def clean_stale_chrome_locks(
    profile_dirs: list[Path | str] | None = None,
    home: Path | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Remove stale Chrome lock files without touching locks held by alive processes."""
    resolved_home = _resolve_home(home)
    effective_dry = bool(dry_run) or _khong_cham_may()
    raw_dirs = (
        [Path(p).expanduser() for p in profile_dirs]
        if profile_dirs is not None
        else [
            resolved_home / "ChromeDevProfile",
            resolved_home / ".gemini" / "antigravity" / "plugin_data" / "tdq-workflow-agy" / "chrome-devtools-profile",
        ]
    )
    checked_dirs: list[str] = []
    alive_locks: list[str] = []
    stale_files: list[str] = []
    for pdir in raw_dirs:
        p_str = str(pdir)
        if p_str in checked_dirs:
            continue
        checked_dirs.append(p_str)
        alive, stale = _inspect_profile_locks(pdir)
        alive_locks.extend(alive)
        stale_files.extend(stale)
    removed: list[str] = []
    if not effective_dry:
        for path_str in stale_files:
            try:
                os.unlink(path_str)
                removed.append(path_str)
            except OSError:
                continue
        if removed:
            _log(f"cleaned {len(removed)} stale Chrome lock file(s)")
    return {"ok": True, "dry_run": effective_dry, "checked_dirs": checked_dirs, "alive_locks": alive_locks, "stale_files": stale_files, "stale_count": len(stale_files), "removed": removed}


def _probe_agy_plugins() -> list:
    """Query `agy plugin list --json` cleanly when CLI is available."""
    agy_bin = shutil.which("agy")
    if not agy_bin:
        return []
    try:
        proc = tdq_ten_lenh.chay_subprocess(
            [agy_bin, "plugin", "list", "--json"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
        )
        if proc.returncode != 0:
            return []
        parsed = json.loads(proc.stdout or "[]")
        return parsed if isinstance(parsed, list) else []
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        _log(f"agy plugin list failed: {type(exc).__name__}")
        return []


def _has_devtool_in_mcp(path: str) -> bool:
    """Return True if mcp_config file at `path` registers chrome-devtools."""
    _, data, _ = _read_json_dict(Path(path))
    servers = (data or {}).get("mcpServers")
    return isinstance(servers, dict) and DEVTOOL_SERVER_NAME in servers


def _agy_plugin_flags(plugins: list, home: Path | None = None) -> tuple[bool, bool]:
    """Return `(installed, enabled)` for Antigravity chrome-devtools-plugin."""
    for item in plugins or []:
        if isinstance(item, dict) and item.get("name") == "chrome-devtools-plugin":
            return True, bool(item.get("enabled"))
    disk_plugin = _resolve_home(home) / ".gemini" / "config" / "plugins" / "chrome-devtools-plugin" / "plugin.json"
    return (True, False) if disk_plugin.is_file() else (False, False)


def _inspect_chrome_devtools_config(home: Path) -> dict[str, Any]:
    """Inspect ~/.tdq/chrome-devtools.json without mutating disk."""
    cfg_path = home / ".tdq" / "chrome-devtools.json"
    exists, data, _ = _read_json_dict(cfg_path)
    if not exists or data is None:
        return {"path": str(cfg_path), "exists": exists, "valid": False, "workspace_mode": "", "profile_mode": "", "workspaces_count": 0, "extra_args_count": 0}
    return {
        "path": str(cfg_path),
        "exists": True,
        "valid": True,
        "workspace_mode": str(data.get("workspace_mode") or ""),
        "profile_mode": str(data.get("profile_mode") or ""),
        "workspaces_count": len(data.get("workspaces") or []) if isinstance(data.get("workspaces"), list) else 0,
        "extra_args_count": len(data.get("extra_args") or []) if isinstance(data.get("extra_args"), list) else 0,
    }


def _extract_user_data_dir(args: list[str]) -> str:
    """Extract `--userDataDir` value from Chrome DevTools MCP args if present."""
    for idx, arg in enumerate(args):
        if arg.lower().startswith(_USER_DATA_DIR_PREFIXES):
            return arg.split("=", 1)[1]
        if arg in _USER_DATA_DIR_TWO_ARG and idx + 1 < len(args):
            return args[idx + 1]
    return ""


def _inspect_user_gemini_mcp(home: Path) -> dict[str, Any]:
    """Inspect ~/.gemini/config/mcp_config.json chrome-devtools entry without writing."""
    mcp_path = home / ".gemini" / "config" / "mcp_config.json"
    exists, data, _ = _read_json_dict(mcp_path)
    servers = (data or {}).get("mcpServers") if data else None
    entry = servers.get(DEVTOOL_SERVER_NAME) if isinstance(servers, dict) else None
    args = [str(a) for a in entry.get("args", [])] if isinstance(entry, dict) and isinstance(entry.get("args"), list) else []
    ws_count = sum(1 for a in args if a.lower().startswith(_WORKSPACE_PREFIXES) or a in _WORKSPACE_TWO_ARG)
    return {
        "path": str(mcp_path),
        "exists": exists,
        "valid": data is not None,
        "chrome_devtools_registered": isinstance(entry, dict),
        "has_memory_debugging": any(_flag_key(a) == "memorydebugging" for a in args),
        "workspaces_count": ws_count,
        "user_data_dir": _extract_user_data_dir(args),
    }


def _check_devtool_agy(
    mcp_registered: bool,
    permission_allowed: bool,
    agy_plugins_probe,
    home: Path | None = None,
) -> tuple[bool, bool, dict[str, Any]]:
    """Inspect Antigravity mcp_config.json, user Chrome config, and stale locks."""
    resolved_home = _resolve_home(home)
    for cand in (
        resolved_home / ".gemini" / "config" / "mcp_config.json",
        resolved_home / ".gemini" / "config" / "plugins" / "tdq-workflow-agy" / "mcp_config.json",
    ):
        if _has_devtool_in_mcp(str(cand)):
            mcp_registered = True
            permission_allowed = True
    plugins = agy_plugins_probe() if agy_plugins_probe is not None else _probe_agy_plugins()
    cdp_installed, cdp_enabled = _agy_plugin_flags(plugins, home=resolved_home)
    if cdp_enabled:
        mcp_registered = True
        permission_allowed = True
    return mcp_registered, permission_allowed, {
        "chrome_devtools_plugin_installed": cdp_installed,
        "chrome_devtools_plugin_enabled": cdp_enabled,
        "chrome_devtools_config": _inspect_chrome_devtools_config(resolved_home),
        "user_gemini_mcp": _inspect_user_gemini_mcp(resolved_home),
        "stale_locks": clean_stale_chrome_locks(home=resolved_home, dry_run=True),
    }


def _check_devtool_claude(
    mcp_registered: bool,
    permission_allowed: bool,
    claude_json_path,
    settings_json_path,
    home: Path | None = None,
) -> tuple[bool, bool]:
    """Inspect Claude Code `~/.claude.json` and `~/.claude/settings.json`."""
    base = _resolve_home(home)
    c_json = claude_json_path or str(base / ".claude.json")
    s_json = settings_json_path or str(base / ".claude" / "settings.json")
    if _has_devtool_in_mcp(c_json):
        mcp_registered = True
    _, settings, _ = _read_json_dict(Path(s_json))
    allows = ((settings or {}).get("permissions") or {}).get("allow") or []
    if isinstance(allows, list) and any("chrome-devtools" in str(a) or "chrome_devtools" in str(a) for a in allows):
        permission_allowed = True
    return mcp_registered, permission_allowed


def _check_devtool_codex(home: Path | None = None) -> tuple[bool, bool, dict[str, Any]]:
    """Inspect Codex `config.toml` for `[mcp_servers.chrome-devtools]`."""
    toml_path = (
        Path(os.environ["CODEX_HOME"]).expanduser() / "config.toml"
        if home is None and os.environ.get("CODEX_HOME", "").strip()
        else _resolve_home(home) / ".codex" / "config.toml"
    )
    if not toml_path.is_file():
        return False, False, {"codex_config_path": str(toml_path)}
    try:
        raw = toml_path.read_text(encoding="utf-8")
        registered = caveman_config.validate_toml_text(raw) and DEVTOOL_SERVER_NAME in caveman_config.parse_toml_mcp_servers(raw)
    except OSError:
        registered = False
    return registered, registered, {"codex_config_path": str(toml_path)}


def check_devtool_setup(
    claude_json_path=None,
    settings_json_path=None,
    agy_plugins_probe=None,
    home: Path | None = None,
    host: str | None = None,
) -> dict[str, Any]:
    """Check Chrome DevTools MCP readiness for Antigravity, Claude Code, or Codex."""
    plugin_mcp = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mcp_config.json")
    resolved_host = "claude" if (claude_json_path is not None or settings_json_path is not None) else (
        "antigravity" if agy_plugins_probe is not None else _resolve_devtool_host(host, home)
    )
    extra: dict[str, Any] = {}
    if resolved_host == "antigravity":
        mcp_registered, permission_allowed, extra = _check_devtool_agy(
            _has_devtool_in_mcp(plugin_mcp), _has_devtool_in_mcp(plugin_mcp), agy_plugins_probe, home=home
        )
    elif resolved_host == "codex":
        mcp_registered, permission_allowed, extra = _check_devtool_codex(home=home)
    else:
        mcp_registered, permission_allowed = _check_devtool_claude(False, False, claude_json_path, settings_json_path, home=home)
    chrome_exe = get_chrome_executable()
    chrome_available = bool(chrome_exe and os.path.isfile(chrome_exe))
    all_ready = mcp_registered and permission_allowed and chrome_available
    _log(f"check_devtool_setup host={resolved_host} ready={all_ready}")
    return {
        "host": resolved_host,
        "mcp_registered": mcp_registered,
        "permission_allowed": permission_allowed,
        "chrome_available": chrome_available,
        "profile_exists": os.path.isdir(get_dev_profile_dir(home=home)),
        "cdp_listening": is_port_open(),
        "all_ready": all_ready,
        **extra,
    }


def _update_claude_json_legacy(c_json: str) -> bool:
    """Register chrome-devtools MCP in explicit legacy claude.json path."""
    path = Path(c_json)
    exists, data, err = _read_json_dict(path)
    if exists and data is None:
        _log(f"Error registering MCP in {c_json}: {err}")
        return False
    payload = dict(data) if data is not None else {}
    mcp_servers = dict(payload.get("mcpServers") or {})
    if DEVTOOL_SERVER_NAME not in mcp_servers:
        mcp_servers[DEVTOOL_SERVER_NAME] = {
            "type": "stdio",
            "command": "npx",
            "args": ["-y", "chrome-devtools-mcp@latest", f"--browserUrl=http://{DEFAULT_CDP_HOST}:{DEFAULT_CDP_PORT}"],
        }
        payload["mcpServers"] = mcp_servers
        _backup_and_write_json(path, payload)
    return True


def _update_claude_settings_legacy(s_json: str) -> bool:
    """Allow chrome-devtools permissions in explicit legacy settings.json path."""
    path = Path(s_json)
    exists, data, err = _read_json_dict(path)
    if exists and data is None:
        _log(f"Error updating permissions in {s_json}: {err}")
        return False
    payload = dict(data) if data is not None else {}
    perms = dict(payload.get("permissions") or {})
    allows = list(perms.get("allow") or [])
    modified = False
    for rule in ("mcp__chrome-devtools__*", "mcp__chrome_devtools__*"):
        if rule not in allows:
            allows.append(rule)
            modified = True
    if modified:
        perms["allow"] = allows
        payload["permissions"] = perms
        _backup_and_write_json(path, payload)
    return True


def _setup_claude_legacy(
    claude_json_path: str | None,
    settings_json_path: str | None,
    home: Path | None,
    dry_run: bool,
) -> bool:
    """Update explicit or legacy Claude Code config paths and ChromeDevProfile."""
    if dry_run:
        return False
    try:
        if claude_json_path and not _update_claude_json_legacy(claude_json_path):
            return False
        if settings_json_path and not _update_claude_settings_legacy(settings_json_path):
            return False
        os.makedirs(get_dev_profile_dir(home=home), exist_ok=True)
        return True
    except OSError as exc:
        _log(f"Legacy Chrome DevTools setup error: {exc}")
        return False


def _setup_antigravity_user(home: Path | None = None, dry_run: bool = False) -> bool:
    """Configure user-level Antigravity Chrome DevTools setup without touching ~/.claude*."""
    effective_dry = bool(dry_run) or _khong_cham_may()
    r1 = sync_chrome_devtools_config(home=home, dry_run=effective_dry)
    r2 = sync_user_gemini_mcp(home=home, dry_run=effective_dry)
    r3 = sync_agy_cli_trusted_workspaces(home=home, dry_run=effective_dry)
    r4 = clean_stale_chrome_locks(home=home, dry_run=effective_dry)
    if not effective_dry:
        try:
            os.makedirs(get_dev_profile_dir(home=home), exist_ok=True)
        except OSError as exc:
            _log(f"Error creating profile dir: {exc}")
            return False
    return bool(r1.get("ok") and r2.get("ok") and r3.get("ok") and r4.get("ok"))


def _setup_explicit_host_devtool(
    host: str,
    home: Path | None,
    dry_run: bool,
    workspace_mode: str,
    extra_drives: list[str] | None,
    profile_mode: str,
    enable_memory_debugging: bool,
) -> bool:
    """Configure Chrome DevTools MCP for explicit host arg and ensure ChromeDevProfile."""
    effective_dry = bool(dry_run) or _khong_cham_may()
    res = sync_host_devtool_mcp(
        home=home, host=host, workspace_mode=workspace_mode,
        extra_drives=extra_drives, profile_mode=profile_mode,
        enable_memory_debugging=enable_memory_debugging, dry_run=effective_dry,
    )
    if res.get("ok") and not effective_dry:
        os.makedirs(get_dev_profile_dir(home=home), exist_ok=True)
    return bool(res.get("ok"))


def _resolve_legacy_claude_paths(
    claude_json_path: Any,
    settings_json_path: Any,
    is_agy: bool,
) -> tuple[Any, Any]:
    """Resolve explicit or default `~/.claude*` paths while keeping AGY isolated."""
    default_c = None if is_agy else os.path.expanduser("~/.claude.json")
    default_s = None if is_agy else os.path.expanduser("~/.claude/settings.json")
    c_path = default_c if claude_json_path is None else claude_json_path
    s_path = default_s if settings_json_path is None else settings_json_path
    return c_path, s_path


def setup_devtool_mcp(
    claude_json_path=None,
    settings_json_path=None,
    home: Path | None = None,
    dry_run: bool = False,
    host: str | None = None,
    workspace_mode: str = "all_drives",
    extra_drives: list[str] | None = None,
    profile_mode: str = "isolated_when_locked",
    enable_memory_debugging: bool = True,
) -> bool:
    """Configure Chrome DevTools MCP for Antigravity, Claude Code, or Codex."""
    if host is not None:
        return _setup_explicit_host_devtool(
            host, home, dry_run, workspace_mode, extra_drives, profile_mode, enable_memory_debugging
        )
    is_agy = _is_antigravity_host(home=home)
    if claude_json_path is not None or settings_json_path is not None:
        c_path, s_path = _resolve_legacy_claude_paths(claude_json_path, settings_json_path, is_agy)
        return _setup_claude_legacy(c_path, s_path, home=home, dry_run=dry_run)
    if is_agy:
        return _setup_antigravity_user(home=home, dry_run=dry_run)
    if dry_run or _khong_cham_may():
        _log("setup_devtool_mcp skipped: dry_run or TDQ_KHONG_CHAM_MAY=1")
        return False
    return _setup_claude_legacy(os.path.expanduser("~/.claude.json"), os.path.expanduser("~/.claude/settings.json"), home=home, dry_run=False)


def _chrome_launch_args(chrome_exe: str, port: int, profile_dir: str) -> list[str]:
    """Build detached Chrome launch flags for CDP debugging."""
    args = [
        chrome_exe,
        f"--remote-debugging-port={port}",
        f"--user-data-dir={profile_dir}",
        "--remote-allow-origins=*",
        "--no-first-run",
        "--no-default-browser-check",
    ]
    sys_name = platform.system().lower()
    if sys_name == "darwin":
        args.extend(["--use-mock-keychain", "--password-store=basic"])
    elif sys_name == "linux":
        args.append("--password-store=basic")
    return args


def ensure_chrome_running(port=DEFAULT_CDP_PORT, timeout=3.0) -> bool:
    """Ensure Chrome is running with Remote Debugging enabled on the port."""
    if is_port_open(port=port) and verify_cdp_endpoint(port=port):
        return True
    chrome_exe = get_chrome_executable()
    if not chrome_exe:
        _log("Chrome executable not found. Cannot auto-launch.")
        return False
    profile_dir = get_dev_profile_dir()
    os.makedirs(profile_dir, exist_ok=True)
    args = _chrome_launch_args(chrome_exe, port, profile_dir)
    try:
        creationflags = 0
        if platform.system().lower() == "windows":
            creationflags = 0x00000008 | getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        subprocess.Popen(
            args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, creationflags=creationflags
        )
    except Exception as exc:
        _log(f"Failed to auto-launch Chrome: {exc}")
        return False
    start = time.time()
    while time.time() - start < timeout:
        if is_port_open(port=port) and verify_cdp_endpoint(port=port, timeout=0.3):
            return True
        time.sleep(0.2)
    return False


def check_session_start(cwd=None) -> str:
    """Fast check intended for SessionStart hook (< 30ms)."""
    if not is_enabled(cwd=cwd):
        return ""
    status = check_devtool_setup()
    if status["all_ready"]:
        cdp_status = "active (9222)" if status["cdp_listening"] else "ready (auto-launch on call)"
        return f"[TDQ:DEVTOOL] Chrome DevTools MCP: {cdp_status}"
    return "[TDQ:DEVTOOL] Chrome DevTools MCP enabled but incomplete. Run: python3 scripts/tdq_setup.py"


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting check, setup, launch, --host, and --home."""
    import argparse
    ap = argparse.ArgumentParser(description="Manage Chrome DevTools MCP across hosts.")
    ap.add_argument("action", nargs="?", choices=("check", "setup", "launch"), default="check")
    ap.add_argument("--host", default=None)
    ap.add_argument("--home", default=None)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    if args.action == "setup":
        ok = setup_devtool_mcp(home=args.home, dry_run=args.dry_run, host=args.host)
        print("Setup successful." if ok else "Setup failed.")
        return 0 if ok else 1
    if args.action == "launch":
        ok = ensure_chrome_running()
        print("Chrome running." if ok else "Chrome failed to launch.")
        return 0 if ok else 1
    st = check_devtool_setup(home=args.home, host=args.host)
    print(json.dumps(st, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
