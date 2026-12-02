#!/usr/bin/env python3
"""Non-destructive empirical simulation harness for TDQ desktop/multi-MCP design.

Runs Sim-A (schema bloat), Sim-B (WinSta0/policy/launcher), Sim-C (setup/router),
and Sim-D (transparent analytical 3D workflow model) in an isolated temp sandbox.
Honors TDQ_LOG=0 (empty stderr) and TDQ_KHONG_CHAM_MAY=1 (zero host mutation).
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[5]
SCRIPTS_DIR = REPO_ROOT / "scripts"
OUT_JSON = Path(__file__).resolve().with_name("sim-results.json")
BYTES_PER_TOKEN = 4

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import context_surface  # noqa: E402
import mcp_policy  # noqa: E402
import skill_inventory  # noqa: E402
import skill_router  # noqa: E402
import tdq_mcp_shrink  # noqa: E402

_V2_DESTRUCTIVE_VERBS = frozenset({
    "delete", "remove", "drop", "destroy", "purge", "truncate",
    "wipe", "reset", "deploy", "push", "exec", "execute", "run",
})
_V2_READ_WORDS = frozenset({
    "read", "get", "list", "select", "search", "find", "inspect", "explore",
    "view", "show", "describe", "status", "check", "query", "fetch",
    "detect", "preview", "callers", "go", "take", "wait",
})
_V2_READ_EXACT = frozenset({
    "blast_radius", "start_lsp", "take_snapshot",
    "take_screenshot", "wait_for", "type_hierarchy",
})
_READ_TRUTH = frozenset({
    "desktop_snapshot", "desktop_find", "desktop_screenshot", "desktop_get",
    "desktop_is", "desktop_list_windows", "desktop_list_displays",
    "desktop_list_apps", "desktop_list_surfaces", "desktop_list_notifications",
    "desktop_clipboard_get", "desktop_wait", "desktop_status",
    "desktop_permissions", "desktop_version", "desktop_skills_list",
    "desktop_skills_get", "desktop_skills_path", "desktop_session_list",
    "desktop_trace_show", "desktop_sandbox_status", "desktop_sandbox_list",
})
_DESTRUCTIVE_TRUTH = frozenset({
    "desktop_launch", "desktop_close_app", "desktop_clipboard_clear",
    "desktop_dismiss_notification", "desktop_dismiss_all_notifications",
    "desktop_session_gc", "desktop_batch", "desktop_sandbox_install",
    "desktop_sandbox_rm", "desktop_sandbox_exec",
})
_PII_PATTERN = re.compile(r"(?:[a-z]:\\users\\[^\\]+|/users/[^/]+)", re.I)


def _log(msg: str) -> None:
    """Emit timestamped diagnostic log to stderr unless TDQ_LOG=0."""
    if os.environ.get("TDQ_LOG", "1") != "0":
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S")
        print(f"[{stamp}] bench_sim: {msg}", file=sys.stderr, flush=True)


def _clean_env(tmp_dir: Path, extra: dict[str, str] | None = None) -> dict[str, str]:
    """Build isolated subprocess env preserving TDQ_LOG=0 and non-mutating guards."""
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["TDQ_KHONG_CHAM_MAY"] = "1"
    env["TDQ_LOG"] = os.environ.get("TDQ_LOG", "1")
    env["TDQ_SETUP_STATE_DIR"] = str(tmp_dir / "state")
    env["TDQ_USER_MCP_POLICY"] = str(tmp_dir / "nonexistent-policy.json")
    env["HOME"] = str(tmp_dir / "home")
    env["USERPROFILE"] = str(tmp_dir / "home")
    (tmp_dir / "home").mkdir(parents=True, exist_ok=True)
    if extra:
        env.update(extra)
    return env


def _snapshot_file(path: Path) -> tuple[bool, int, int, str]:
    """Capture file presence, size, mtime_ns, and sha256 without modifying it."""
    if not path.is_file():
        return (False, 0, 0, "")
    raw = path.read_bytes()
    st = path.stat()
    return (True, st.st_size, st.st_mtime_ns, hashlib.sha256(raw).hexdigest())


def _host_guard_targets() -> list[Path]:
    """Return host config and state paths that must remain untouched."""
    home = Path.home()
    return [
        home / ".gemini" / "config" / "mcp_config.json",
        home / ".tdq" / "mcp-policy.json",
        REPO_ROOT / "docs" / "tdq" / "state.json",
    ]


def _p95(values: list[float]) -> float:
    """Compute p95 via linear interpolation matching prior Windows benchmarks."""
    ordered = sorted(values)
    if not ordered:
        return 0.0
    idx = 0.95 * (len(ordered) - 1)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(ordered[lo], 3)
    frac = idx - lo
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * frac, 3)


def _discover_agent_desktop_bin() -> tuple[Path, str]:
    """Discover local agent-desktop native executable dynamically without PII literals."""
    env_bin = os.environ.get("AGENT_DESKTOP_BIN", "").strip()
    if env_bin and Path(env_bin).is_file():
        return Path(env_bin), "env:AGENT_DESKTOP_BIN"
    candidates = [
        (Path(os.path.expandvars(r"%APPDATA%\fnm\aliases\default\node_modules\agent-desktop\bin\agent-desktop-win32-x64.exe")), "fnm_default"),
        (Path(os.path.expandvars(r"%APPDATA%\npm\node_modules\agent-desktop\bin\agent-desktop-win32-x64.exe")), "appdata_npm"),
    ]
    which_hit = shutil.which("agent-desktop")
    if which_hit:
        base = Path(which_hit).resolve().parent
        exe = base / "node_modules" / "agent-desktop" / "bin" / "agent-desktop-win32-x64.exe"
        candidates.insert(0, (exe if exe.is_file() else Path(which_hit), "shutil.which"))
    for cand, tag in candidates:
        if cand.is_file() and cand.suffix.lower() == ".exe":
            return cand, tag
    raise FileNotFoundError("agent-desktop native binary not found via env, which, fnm, or npm")


def _build_redaction_pairs(tmp_dir: Path) -> list[tuple[str, str]]:
    """Build ordered (raw_path, token) replacements to eliminate all PII paths."""
    appdata = os.path.expandvars("%APPDATA%")
    pairs = [
        (str(Path(appdata) / "fnm" / "aliases" / "default"), "<FNM_DEFAULT>"),
        (str(Path(appdata) / "npm"), "<APPDATA_NPM>"),
        (str(REPO_ROOT), "<REPO_ROOT>"),
        (str(tmp_dir), "<TEMP_SANDBOX>"),
        (tempfile.gettempdir(), "<TEMP_DIR>"),
        (str(Path.home()), "<USER_HOME>"),
    ]
    expanded: list[tuple[str, str]] = []
    for raw, label in pairs:
        for variant in {raw, raw.replace("\\", "/"), raw.lower(), raw.replace("\\", "/").lower()}:
            if variant and len(variant) > 3:
                expanded.append((variant, label))
    return sorted(expanded, key=lambda item: -len(item[0]))


def _redact_text(text: str, pairs: list[tuple[str, str]]) -> str:
    """Redact host filesystem paths and exebox IDs from a string value."""
    out = text
    for raw, label in pairs:
        idx = out.lower().find(raw.lower())
        while idx != -1:
            out = out[:idx] + label + out[idx + len(raw) :]
            idx = out.lower().find(raw.lower(), idx + len(label))
    out = re.sub(r"exebox-[A-Za-z0-9_-]+", "exebox-<REDACTED_ID>", out)
    if _PII_PATTERN.search(out):
        raise ValueError(f"Unredacted PII pattern detected in output string: {out[:120]}")
    return out


def _redact_obj(obj: Any, pairs: list[tuple[str, str]]) -> Any:
    """Recursively redact strings across dicts and lists before JSON serialization."""
    if isinstance(obj, str):
        return _redact_text(obj, pairs)
    if isinstance(obj, list):
        return [_redact_obj(item, pairs) for item in obj]
    if isinstance(obj, dict):
        return {str(k): _redact_obj(v, pairs) for k, v in obj.items()}
    return obj


def _json_bytes(obj: Any) -> int:
    """Return compact UTF-8 JSON byte length using standard separators."""
    return len(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _probe_stdio_tools_list(cmd: list[str], env: dict[str, str]) -> dict[str, Any]:
    """Run non-mutating JSON-RPC initialize + tools/list over stdio and close cleanly."""
    t0 = time.perf_counter()
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        env=env,
    )
    assert proc.stdin is not None and proc.stdout is not None and proc.stderr is not None
    try:
        reqs = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                "protocolVersion": "2024-11-05", "capabilities": {},
                "clientInfo": {"name": "tdq-bench-sim", "version": "1.0"},
            }},
            {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        ]
        proc.stdin.write("".join(json.dumps(r) + "\n" for r in reqs))
        proc.stdin.flush()
        init_line = proc.stdout.readline().strip()
        tools_line = proc.stdout.readline().strip()
    finally:
        proc.stdin.close()
        proc.terminate()
        proc.wait(timeout=5)
    stderr_txt = proc.stderr.read()
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "init_msg": json.loads(init_line),
        "tools_msg": json.loads(tools_line),
        "tools_line_bytes": len(tools_line.encode("utf-8")),
        "stderr_bytes": len(stderr_txt.encode("utf-8")),
        "latency_ms": elapsed_ms,
    }


def _facade_tool(name: str, desc: str, props: dict[str, Any], req: list[str]) -> dict[str, Any]:
    """Construct a clean stdio MCP tool definition matching mcp-app-development rules."""
    return {
        "name": name,
        "description": desc,
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": props,
            "required": req,
        },
        "_meta": {"tdq.facade": True, "ui": {"visibility": ["model"]}},
    }


def _facade_observe_schema() -> dict[str, Any]:
    """Schema for unified read-only desktop observation tool (12 actions)."""
    actions = [
        "snapshot", "find", "screenshot", "get", "is", "wait", "list_windows",
        "list_displays", "list_apps", "list_surfaces", "list_notifications", "clipboard_get",
    ]
    props = {
        "action": {"type": "string", "enum": actions, "description": "Read-only observation operation"},
        "app": {"type": "string", "description": "Filter by application name"},
        "window_id": {"type": "string", "description": "Target window ID from list_windows"},
        "ref_id": {"type": "string", "description": "Qualified snapshot ref (@id:eN)"},
        "surface": {"type": "string", "description": "Surface scope (window, focused, menu, taskbar)"},
        "query": {"type": "string", "description": "Find/wait text, role, or property name"},
        "interactive_only": {"type": "boolean", "description": "Return interactive elements only"},
        "compact": {"type": "boolean", "description": "Collapse unnamed single-child nodes"},
        "skeleton": {"type": "boolean", "description": "Shallow tree overview with child counts"},
        "max_depth": {"type": "integer", "default": 10, "description": "Maximum tree depth"},
        "root": {"type": "string", "description": "Start traversal from ref"},
        "timeout_ms": {"type": "integer", "default": 3000, "description": "Observation deadline ms"},
        "output_path": {"type": "string", "description": "Optional PNG screenshot save path"},
    }
    return _facade_tool("desktop_observe", "agent-desktop read-only observation facade", props, ["action"])


def _facade_act_schema() -> dict[str, Any]:
    """Schema for unified desktop input/mutation facade (32 actions)."""
    actions = [
        "click", "double_click", "triple_click", "right_click", "type", "set_value",
        "clear", "focus", "select", "toggle", "check", "uncheck", "expand",
        "collapse", "scroll", "scroll_to", "press", "key_down", "key_up", "hover",
        "drag", "mouse_move", "mouse_click", "mouse_down", "mouse_up", "mouse_wheel",
        "clipboard_set", "clipboard_clear", "notification_action",
        "dismiss_notification", "dismiss_all_notifications", "batch",
    ]
    props = {
        "action": {"type": "string", "enum": actions, "description": "UI or clipboard mutation action"},
        "ref_id": {"type": "string", "description": "Qualified ref from snapshot (@id:eN)"},
        "text": {"type": "string", "description": "Text or key combo payload"},
        "value": {"type": "string", "description": "Target ValuePattern or option value"},
        "x": {"type": "number", "description": "Screen X coordinate for pointer actions"},
        "y": {"type": "number", "description": "Screen Y coordinate for pointer actions"},
        "direction": {"type": "string", "enum": ["up", "down", "left", "right"], "description": "Scroll direction"},
        "amount": {"type": "integer", "description": "Scroll ticks or notification index"},
        "commands_json": {"type": "string", "description": "JSON batch array for batch action"},
        "headed": {"type": "boolean", "description": "Allow physical cursor/focus delivery"},
        "timeout_ms": {"type": "integer", "default": 5000, "description": "Actionability wait ms"},
    }
    return _facade_tool("desktop_act", "agent-desktop element input and batch action facade", props, ["action"])


def _facade_window_schema() -> dict[str, Any]:
    """Schema for window lifecycle and system surface facade (9 actions)."""
    actions = [
        "launch", "close_app", "focus_window", "resize_window", "move_window",
        "minimize", "maximize", "restore", "open_system_surface",
    ]
    props = {
        "action": {"type": "string", "enum": actions, "description": "Window or app lifecycle operation"},
        "app": {"type": "string", "description": "Application name or executable"},
        "title": {"type": "string", "description": "Window title substring"},
        "window_id": {"type": "string", "description": "Window ID from list_windows"},
        "surface": {"type": "string", "description": "Shell surface for open_system_surface"},
        "x": {"type": "integer", "description": "Target X coordinate"},
        "y": {"type": "integer", "description": "Target Y coordinate"},
        "width": {"type": "integer", "description": "Target width"},
        "height": {"type": "integer", "description": "Target height"},
        "force": {"type": "boolean", "description": "Force-terminate app on close_app"},
    }
    return _facade_tool("desktop_window", "agent-desktop app and window management facade", props, ["action"])


def _facade_system_schema() -> dict[str, Any]:
    """Schema for health, session, trace, and sandbox management facade (22 actions)."""
    actions = [
        "status", "permissions", "version", "skills_list", "skills_get",
        "skills_path", "session_start", "session_end", "session_list", "session_gc",
        "cursor_overlay_enable", "cursor_overlay_disable", "trace_show", "trace_export",
        "sandbox_install", "sandbox_create", "sandbox_start", "sandbox_stop",
        "sandbox_status", "sandbox_list", "sandbox_rm", "sandbox_exec",
    ]
    props = {
        "action": {"type": "string", "enum": actions, "description": "System, trace, or sandbox operation"},
        "name": {"type": "string", "description": "Skill, session, or sandbox identifier"},
        "args": {"type": "array", "items": {"type": "string"}, "description": "Subcommand arguments"},
        "out": {"type": "string", "description": "Export file path for trace_export"},
        "limit": {"type": "integer", "default": 5000, "description": "Event limit for trace_show/export"},
    }
    return _facade_tool("desktop_system", "agent-desktop diagnostics, trace, and sandbox facade", props, ["action"])


def _measure_tdq_mcp_surface() -> dict[str, Any]:
    """Measure TDQ's existing 108 MCP tool schemas via scripts/context_surface.py."""
    items = context_surface._iter_mcp_measurements()
    by_srv: dict[str, dict[str, int]] = {}
    for rel, raw_b, shrunk_b, count in items:
        srv = rel.split("/")[0]
        slot = by_srv.setdefault(srv, {"tools": 0, "raw_bytes": 0, "shrunk_bytes": 0})
        slot["tools"] += count
        slot["raw_bytes"] += raw_b
        slot["shrunk_bytes"] += shrunk_b
    raw_tot = sum(v["raw_bytes"] for v in by_srv.values())
    shrunk_tot = sum(v["shrunk_bytes"] for v in by_srv.values())
    tools_tot = sum(v["tools"] for v in by_srv.values())
    pct = round(((raw_tot - shrunk_tot) / raw_tot * 100.0) if raw_tot else 0.0, 2)
    return {
        "total_tools": tools_tot, "raw_bytes": raw_tot,
        "raw_est_tokens": round(raw_tot / BYTES_PER_TOKEN),
        "shrunk_bytes": shrunk_tot, "shrunk_est_tokens": round(shrunk_tot / BYTES_PER_TOKEN),
        "saved_bytes": raw_tot - shrunk_tot, "reduction_pct": pct, "by_server": by_srv,
    }


def _measure_cli_on_demand(bin_path: Path, env: dict[str, str]) -> dict[str, Any]:
    """Measure 0 upfront MCP schema tax vs on-demand bundled skill payload."""
    t0 = time.perf_counter()
    proc = subprocess.run(
        [str(bin_path), "skills", "get", "desktop"],
        capture_output=True, text=True, encoding="utf-8", env=env, timeout=15, check=True,
    )
    ms = round((time.perf_counter() - t0) * 1000.0, 2)
    payload_b = len(proc.stdout.encode("utf-8"))
    stub_txt = (
        "---\nname: desktop-e2e\ndescription: Native OS desktop/UIA/Win32 automation.\n---\n"
        "Use `agent-desktop snapshot -i --compact` -> `set-value`/`click` -> `wait`.\n"
    )
    stub_b = len(stub_txt.encode("utf-8"))
    return {
        "upfront_mcp_schema_bytes": 0, "upfront_mcp_tool_names": 0, "upfront_est_tokens": 0,
        "skills_get_desktop_bytes": payload_b, "skills_get_desktop_tokens": round(payload_b / BYTES_PER_TOKEN),
        "skills_get_desktop_ms": ms, "compact_tdq_skill_stub_bytes": stub_b,
        "compact_tdq_skill_stub_tokens": round(stub_b / BYTES_PER_TOKEN),
    }


def _measure_facade_4_tools(raw_rpc_b: int) -> dict[str, Any]:
    """Build and measure the 4-tool Facade MCP schema vs raw 75-tool payload."""
    facade_tools = [
        _facade_observe_schema(),
        _facade_act_schema(),
        _facade_window_schema(),
        _facade_system_schema(),
    ]
    facade_rpc = {"jsonrpc": "2.0", "id": 2, "result": {"tools": facade_tools}}
    facade_rpc_b = _json_bytes(facade_rpc)
    facade_shrunk_b = _json_bytes(tdq_mcp_shrink.transform_rpc_response(facade_rpc, "tools/list"))
    facade_names = [t["name"] for t in facade_tools]
    facade_csv_b = len(", ".join(facade_names).encode("utf-8"))
    return {
        "tool_count": len(facade_tools), "tools": facade_names,
        "actions_covered": sum(len(t["inputSchema"]["properties"]["action"]["enum"]) for t in facade_tools),
        "bytes": facade_rpc_b, "tools_array_bytes": _json_bytes(facade_tools),
        "est_tokens": round(facade_rpc_b / BYTES_PER_TOKEN),
        "name_list_only_bytes": facade_csv_b,
        "name_list_only_tokens": round(facade_csv_b / BYTES_PER_TOKEN),
        "reduction_pct_vs_raw": round((raw_rpc_b - facade_rpc_b) / raw_rpc_b * 100.0, 2),
        "caveman_shrunk_bytes": facade_shrunk_b,
        "caveman_shrunk_pct_vs_raw": round((raw_rpc_b - facade_shrunk_b) / raw_rpc_b * 100.0, 2),
        "schemas": facade_tools,
    }


def run_sim_a_schema_bloat(bin_path: Path, env: dict[str, str]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Sim-A: Measure live 75-tool raw vs Caveman shrink vs 4-tool Facade vs CLI."""
    _log("running Sim-A schema bloat probe")
    live = _probe_stdio_tools_list([str(bin_path), "mcp", "--headed"], env)
    tools_msg = live["tools_msg"]
    tools = tools_msg["result"]["tools"]
    names = [str(t["name"]) for t in tools]
    raw_rpc_b = _json_bytes(tools_msg)
    csv_b = len(", ".join(names).encode("utf-8"))
    prefixed_b = len(("agent-desktop: " + ", ".join(names)).encode("utf-8"))
    shrunk_msg = tdq_mcp_shrink.transform_rpc_response(tools_msg, "tools/list")
    shrunk_rpc_b = _json_bytes(shrunk_msg)
    result = {
        "measured": True, "confidence": "Verified",
        "server_info": live["init_msg"].get("result", {}).get("serverInfo", {}),
        "handshake_ms": live["latency_ms"],
        "raw_75_tools": {
            "tool_count": len(tools), "bytes": raw_rpc_b, "tools_array_bytes": _json_bytes(tools),
            "est_tokens": round(raw_rpc_b / BYTES_PER_TOKEN), "name_list_only_bytes": csv_b,
            "name_list_only_tokens": round(csv_b / BYTES_PER_TOKEN),
            "prefixed_names_bytes": prefixed_b, "prefixed_names_tokens": round(prefixed_b / BYTES_PER_TOKEN),
        },
        "caveman_shrunk_75_tools": {
            "tool_count": len(tools), "bytes": shrunk_rpc_b,
            "tools_array_bytes": _json_bytes(shrunk_msg["result"]["tools"]),
            "est_tokens": round(shrunk_rpc_b / BYTES_PER_TOKEN), "saved_bytes": raw_rpc_b - shrunk_rpc_b,
            "reduction_pct": round((raw_rpc_b - shrunk_rpc_b) / raw_rpc_b * 100.0, 2),
        },
        "facade_4_tools": _measure_facade_4_tools(raw_rpc_b),
        "cli_on_demand": _measure_cli_on_demand(bin_path, env),
        "tdq_existing_mcp_surface": _measure_tdq_mcp_surface(),
    }
    return result, tools_msg


def _get_user_obj_name(handle: int) -> str:
    """Query UOI_NAME=2 for a Win32 WindowStation or Desktop handle via ctypes."""
    u32 = ctypes.windll.user32
    buf = ctypes.create_unicode_buffer(256)
    needed = wt.DWORD(0)
    ok = u32.GetUserObjectInformationW(handle, 2, buf, ctypes.sizeof(buf), ctypes.byref(needed))
    if not ok:
        raise ctypes.WinError()
    return str(buf.value)


def _probe_win32_desktop(runs: int = 5) -> dict[str, Any]:
    """Measure WinSta0 + thread desktop probe latency and EnumWindows visibility."""
    u32 = ctypes.windll.user32
    k32 = ctypes.windll.kernel32
    enum_cb = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    winsta = ""
    desktop = ""
    hwnd_count = 0

    def _once() -> tuple[str, str, int]:
        ws = _get_user_obj_name(u32.GetProcessWindowStation())
        dt = _get_user_obj_name(u32.GetThreadDesktop(k32.GetCurrentThreadId()))
        seen: list[int] = []
        u32.EnumWindows(enum_cb(lambda hwnd, _: seen.append(int(hwnd)) or True), 0)
        return ws, dt, len(seen)

    _once()
    samples: list[float] = []
    for _ in range(runs):
        t0 = time.perf_counter()
        winsta, desktop, hwnd_count = _once()
        samples.append(round((time.perf_counter() - t0) * 1000.0, 4))
    return {
        "winsta_name": winsta, "desktop_name": desktop,
        "is_sandbox_desktop": desktop.lower().startswith("exebox-"),
        "enum_windows_count": hwnd_count, "runs": runs,
        "median_ms": round(statistics.median(samples), 4),
        "p95_ms": _p95(samples), "samples_ms": samples,
    }


def _bench_shrink_transform(tools_msg: dict[str, Any], runs: int = 5) -> dict[str, Any]:
    """Benchmark tdq_mcp_shrink.transform_rpc_response across all 75 schemas."""
    tdq_mcp_shrink.transform_rpc_response(tools_msg, "tools/list")
    samples: list[float] = []
    for _ in range(runs):
        t0 = time.perf_counter()
        tdq_mcp_shrink.transform_rpc_response(tools_msg, "tools/list")
        samples.append(round((time.perf_counter() - t0) * 1000.0, 3))
    return {
        "runs": runs, "median_ms": round(statistics.median(samples), 3),
        "p95_ms": _p95(samples), "samples_ms": samples,
    }


def _bench_launcher(bin_path: Path, env: dict[str, str]) -> dict[str, Any]:
    """Run node --check and a non-mutating caveman stdio handshake via tdq_mcp_launcher.mjs."""
    launcher = REPO_ROOT / "scripts" / "tdq_mcp_launcher.mjs"
    t0 = time.perf_counter()
    chk = subprocess.run(["node", "--check", str(launcher)], capture_output=True, text=True, timeout=10, check=True)
    chk_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    live = _probe_stdio_tools_list(
        ["node", str(launcher), "caveman", "--", str(bin_path), "mcp", "--headed"],
        env,
    )
    tools_msg = live["tools_msg"]
    return {
        "node_syntax_ok": chk.returncode == 0, "syntax_check_ms": chk_ms,
        "caveman_stdio_ok": len(tools_msg["result"]["tools"]) == 75,
        "caveman_stdio_ms": live["latency_ms"],
        "caveman_tools_count": len(tools_msg["result"]["tools"]),
        "caveman_rpc_bytes": live["tools_line_bytes"],
        "caveman_stderr_bytes": live["stderr_bytes"],
    }


def _split_tool_words_rust(raw: str) -> list[str]:
    """Exact Python mirror of split_tool_words in pre_tool_use.rs:2657-2679."""
    words: list[str] = []
    cur: list[str] = []
    prev_lower = False
    for ch in raw:
        if ch in "_-./: ":
            if cur:
                words.append("".join(cur))
                cur = []
            prev_lower = False
            continue
        if ch.isupper() and prev_lower and cur:
            words.append("".join(cur))
            cur = []
        prev_lower = ch.islower() or ch.isdigit()
        cur.append(ch.lower())
    if cur:
        words.append("".join(cur))
    return words


def _classify_v2_rust_mirror(short: str) -> str:
    """Exact Python mirror of classify_mcp_v2_tier in pre_tool_use.rs:2693-2710."""
    words = _split_tool_words_rust(short)
    if any(w in _V2_DESTRUCTIVE_VERBS for w in words):
        return "Destructive"
    low = short.strip().lower()
    if low in _V2_READ_EXACT or (words and words[0] in _V2_READ_WORDS):
        return "Read"
    return "Write"


def _ground_truth_tier(name: str) -> str:
    """Return expected security tier (read, write, destructive) for a desktop_* tool."""
    if name in _READ_TRUTH:
        return "read"
    if name in _DESTRUCTIVE_TRUTH:
        return "destructive"
    return "write"


def _audit_all_75_tools(tool_names: list[str], tmp_dir: Path, env: dict[str, str]) -> dict[str, Any]:
    """Audit all 75 desktop_* tools against mcp_policy v1 and Rust v2 classifier."""
    default_pol = json.loads((SCRIPTS_DIR / "defaults" / "mcp-policy.default.json").read_text("utf-8"))
    trusted_pol_path = tmp_dir / "trusted-user-policy.json"
    trusted_pol_path.write_text(json.dumps({"schema_version": 1, "trusted_servers": ["agent-desktop"], "approved_tools": {}}), "utf-8")
    old_pol_env = os.environ.get("TDQ_USER_MCP_POLICY")
    os.environ["TDQ_USER_MCP_POLICY"] = env["TDQ_USER_MCP_POLICY"]
    rows: list[dict[str, Any]] = []
    try:
        for name in tool_names:
            truth = _ground_truth_tier(name)
            os.environ["TDQ_USER_MCP_POLICY"] = env["TDQ_USER_MCP_POLICY"]
            v1_untrusted = mcp_policy.classify_tool_tier("agent-desktop", name, default_pol)
            os.environ["TDQ_USER_MCP_POLICY"] = str(trusted_pol_path)
            v1_trusted = mcp_policy.classify_tool_tier("agent-desktop", name, default_pol)
            v2_untrusted = _classify_v2_rust_mirror(name)
            rows.append({
                "name": name, "ground_truth": truth,
                "v1_untrusted": v1_untrusted, "v1_user_trusted": v1_trusted,
                "v2_untrusted": v2_untrusted,
                "v1_trusted_false_negative": truth != "read" and v1_trusted == "read",
                "v1_untrusted_downgrade": truth == "destructive" and v1_untrusted != "destructive",
                "v1_untrusted_overblock_read": truth == "read" and v1_untrusted != "read",
                "v2_false_positive_write": truth == "read" and v2_untrusted == "Write",
                "v2_missed_destructive": truth == "destructive" and v2_untrusted != "Destructive",
            })
    finally:
        if old_pol_env is None:
            os.environ.pop("TDQ_USER_MCP_POLICY", None)
        else:
            os.environ["TDQ_USER_MCP_POLICY"] = old_pol_env
    return {"tools_audited": rows, "summary": _summarize_policy_audit(rows)}


def _summarize_policy_audit(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize exact false negatives and false positives across 75 tools."""
    v1_fn = [r["name"] for r in rows if r["v1_trusted_false_negative"]]
    v1_down = [r["name"] for r in rows if r["v1_untrusted_downgrade"]]
    v1_over = [r["name"] for r in rows if r["v1_untrusted_overblock_read"]]
    v2_fp = [r["name"] for r in rows if r["v2_false_positive_write"]]
    v2_miss_d = [r["name"] for r in rows if r["v2_missed_destructive"]]
    return {
        "total_tools_audited": len(rows),
        "ground_truth_counts": {
            t: sum(1 for r in rows if r["ground_truth"] == t) for t in ("read", "write", "destructive")
        },
        "v1_trusted_fn_count": len(v1_fn), "v1_trusted_fn_tools": v1_fn,
        "v1_untrusted_downgrade_count": len(v1_down), "v1_untrusted_downgrade_tools": v1_down,
        "v1_untrusted_overblock_read_count": len(v1_over),
        "v2_fp_write_count": len(v2_fp), "v2_fp_write_tools": v2_fp,
        "v2_missed_destructive_count": len(v2_miss_d), "v2_missed_destructive_tools": v2_miss_d,
    }


def _probe_rust_binary_v2(tmp_dir: Path, env: dict[str, str]) -> dict[str, Any]:
    """Run live tdq-dispatch.exe --event PreToolUse --mcp-guard on 8 representative tools."""
    exe = REPO_ROOT / "plugins" / "tdq-workflow-agy" / "bin" / "tdq-dispatch.exe"
    if not exe.is_file():
        raise FileNotFoundError(f"tdq-dispatch binary not found: {exe}")
    sample_tools = (
        "desktop_snapshot", "desktop_list_windows", "desktop_click", "desktop_launch",
        "desktop_close_app", "desktop_batch", "desktop_sandbox_rm", "desktop_sandbox_exec",
    )
    probe_cwd = tmp_dir / "rust_probe_cwd"
    probe_cwd.mkdir(parents=True, exist_ok=True)
    cases: list[dict[str, Any]] = []
    for name in sample_tools:
        payload = json.dumps({"tool_name": f"mcp_agent-desktop_{name}", "tool_input": {}})
        proc = subprocess.run(
            [str(exe), "--event", "PreToolUse", "--mcp-guard", "--profile", "strict"],
            input=payload, cwd=str(probe_cwd), env=env,
            capture_output=True, text=True, timeout=10, check=True,
        )
        out = json.loads(proc.stdout.strip())
        reason = str(out.get("reason", ""))
        live_tier = "Destructive" if "destructive" in reason.lower() else ("Write" if "write" in reason.lower() else "Read")
        mirror_tier = _classify_v2_rust_mirror(name)
        cases.append({
            "tool": name, "mirror_tier": mirror_tier, "live_tier": live_tier,
            "live_decision": out.get("decision"), "matches_mirror": live_tier == mirror_tier,
        })
    return {
        "binary_path": str(exe),
        "tools_probed": len(cases),
        "all_match_mirror": all(c["matches_mirror"] for c in cases),
        "cases": cases,
    }


def run_sim_b_env_and_policy(
    bin_path: Path, tools_msg: dict[str, Any], tmp_dir: Path, env: dict[str, str]
) -> dict[str, Any]:
    """Sim-B: WinSta0 ctypes probe, shrink/launcher latency, and 75-tool policy audit."""
    _log("running Sim-B environment and policy audit")
    tool_names = [str(t["name"]) for t in tools_msg["result"]["tools"]]
    audit = _audit_all_75_tools(tool_names, tmp_dir, env)
    return {
        "measured": True, "confidence": "Verified",
        "win32_desktop_probe": _probe_win32_desktop(runs=5),
        "caveman_shrink_perf": _bench_shrink_transform(tools_msg, runs=5),
        "launcher_check": _bench_launcher(bin_path, env),
        "rust_binary_v2_live": _probe_rust_binary_v2(tmp_dir, env),
        "tools_audited": audit["tools_audited"],
        "policy_audit_summary": audit["summary"],
    }


def _run_setup_scan_json(env: dict[str, str]) -> dict[str, Any]:
    """Execute tdq_setup.py --scan-json in isolated temp env and verify slot absence."""
    t0 = time.perf_counter()
    proc = subprocess.run(
        ["py", "-3", "-B", "-X", "utf8", str(SCRIPTS_DIR / "tdq_setup.py"), "--scan-json"],
        cwd=str(REPO_ROOT), env=env, capture_output=True, text=True, timeout=30, check=True,
    )
    ms = round((time.perf_counter() - t0) * 1000.0, 2)
    payload = json.loads(proc.stdout)
    blob = json.dumps(payload).lower()
    return {
        "exit_code": proc.returncode, "latency_ms": ms,
        "stderr_bytes": len(proc.stderr.encode("utf-8")),
        "host": payload.get("host"), "claude_debt_count": payload.get("claude_debt_count"),
        "core_keys": sorted(payload.get("core", {}).keys()),
        "addon_keys": sorted(payload.get("addons", {}).keys()),
        "optional_keys": sorted(payload.get("optional_companions", {}).keys()),
        "action_ids": [a.get("id") for a in payload.get("actions", [])],
        "agent_desktop_present": "agent-desktop" in blob or "agent_desktop" in blob,
    }


def _inspect_simulate_verify_slots() -> dict[str, Any]:
    """Inspect existing T1..T6 verification slots in scripts/tdq_simulate_verify.py."""
    src = (SCRIPTS_DIR / "tdq_simulate_verify.py").read_text("utf-8")
    layers = re.findall(r"def _run_(t\d+_[a-z0-9_]+)\(", src)
    has_desktop = "agent-desktop" in src or "GetThreadDesktop" in src
    return {
        "existing_layer_fns": layers,
        "existing_layer_count": len(layers),
        "note": "tdq_simulate_verify.py already implements T1..T6; desktop checks should extend T3 or add T7/T6b",
        "agent_desktop_coverage": has_desktop,
    }


def _routing_prompts() -> list[tuple[str, str, list[str]]]:
    """Return 10 realistic mixed prompts and expected routing domains."""
    return [
        ("code_bugfix", "Fix Python bug in session_start hook where state.json path fails", ["tdq-deep"]),
        ("rust_refactor", "Refactor classify_mcp_v2_tier in hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs", ["tdq-deep"]),
        ("web_ui_debug", "Debug React SPA web page console error, failed network request and LCP performance", ["chrome-devtools", "debug-optimize-lcp"]),
        ("hybrid_zalo_upload", "Hybrid Zalo Web upload file triggering native Win32 Open file dialog", ["chrome-devtools", "agent-desktop"]),
        ("native_desktop_test", "Automate native Windows desktop app UIA accessibility snapshot and click button", ["agent-desktop"]),
        ("visual_pixel_diff", "Compare Figma design reference image against rendered screenshot pixel diff", ["tdq-qc-report", "chrome-devtools"]),
        ("deep_arch_research", "Deep architecture investigation research on multi-MCP orchestration and SOTA 2026", ["tdq-deep"]),
        ("tdq_setup_check", "Check TDQ workflow setup status, caveman MCP wrapper, rtk and lsp toolchain", ["tdq-setup"]),
        ("multi_mcp_e2e", "Run full E2E QC test verifying web DOM, desktop dialog and visual screenshot diff", ["tdq-qc-report", "chrome-devtools", "agent-desktop"]),
        ("ambiguous_gui_api", "Automate desktop CRM login and export CSV report via API or UI", ["tdq-deep", "agent-desktop"]),
    ]


def _run_routing_probe() -> dict[str, Any]:
    """Benchmark skill_inventory and skill_router BM25 across 10 realistic prompts."""
    inv_records = skill_inventory.inventory_records(str(REPO_ROOT))
    live_store = skill_router.dung_kho(str(REPO_ROOT))
    kho_live = skill_router.KhoBM25(live_store)
    legacy_store = skill_router.doc_kho()
    kho_legacy = skill_router.KhoBM25(legacy_store)
    results: list[dict[str, Any]] = []
    for pid, query, expected in _routing_prompts():
        t0 = time.perf_counter()
        inv_top = skill_inventory.match_skills(inv_records, query, top=3)["matches"]
        inv_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        t1 = time.perf_counter()
        bm_live = kho_live.tra(query, k=3)
        bm_ms = round((time.perf_counter() - t1) * 1000.0, 2)
        bm_leg = kho_legacy.tra(query, k=3)
        live_names = [r["ten"] for _, r in bm_live]
        results.append({
            "id": pid, "query": query, "expected_capabilities": expected,
            "skill_inventory_top3": [{"name": m["name"], "score": m["score"]} for m in inv_top],
            "skill_inventory_ms": inv_ms,
            "bm25_live_top3": [{"name": r["ten"], "score": round(s, 2)} for s, r in bm_live],
            "bm25_live_ms": bm_ms,
            "bm25_legacy_top3": [{"name": r["ten"], "score": round(s, 2)} for s, r in bm_leg],
            "missing_expected": [e for e in expected if e not in live_names],
        })
    gaps = [r["id"] for r in results if r["missing_expected"]]
    return {
        "prompt_count": len(results), "live_skill_count": len(live_store),
        "legacy_index_count": len(legacy_store), "prompts_with_gaps": gaps, "results": results,
    }


def run_sim_c_setup_and_router(env: dict[str, str]) -> dict[str, Any]:
    """Sim-C: Run tdq_setup --scan-json dry-run, verify slots, and 10-prompt routing."""
    _log("running Sim-C setup dry-run and router probe")
    return {
        "measured": True, "confidence": "Verified",
        "setup_scan_json": _run_setup_scan_json(env),
        "simulate_verify_slots": _inspect_simulate_verify_slots(),
        "routing_probe": _run_routing_probe(),
    }


def _model_workflow(
    wid: str,
    title: str,
    naive: dict[str, Any],
    orch: dict[str, Any],
) -> dict[str, Any]:
    """Compute deltas for one transparently modeled 3D workflow comparison."""
    return {
        "id": wid, "title": title, "modeled": True, "confidence": "Inferred",
        "naive_baseline": naive, "orchestrated_5layer": orch,
        "delta": {
            "quality_gain_pts": round(orch["quality_score"] - naive["quality_score"], 1),
            "latency_diff_ms": round(orch["latency_ms"] - naive["latency_ms"], 1),
            "latency_speedup_x": round(naive["latency_ms"] / orch["latency_ms"], 2),
            "token_saved": naive["context_tokens"] - orch["context_tokens"],
            "token_reduction_pct": round(
                (naive["context_tokens"] - orch["context_tokens"]) / naive["context_tokens"] * 100.0, 2
            ),
        },
    }


def _build_sim_d_anchors(sim_a: dict[str, Any], sim_b: dict[str, Any]) -> dict[str, Any]:
    """Assemble measured Sim-A/B and prior Windows benchmark anchors for Sim-D."""
    by_srv = sim_a["tdq_existing_mcp_surface"]["by_server"]
    return {
        "agent_desktop_raw_75_tokens": sim_a["raw_75_tools"]["est_tokens"],
        "agent_desktop_facade_4_tokens": sim_a["facade_4_tools"]["est_tokens"],
        "agent_desktop_cli_stub_tokens": sim_a["cli_on_demand"]["compact_tdq_skill_stub_tokens"],
        "chrome_devtools_33_shrunk_bytes": by_srv.get("tdq-workflow-agy_chrome-devtools", {}).get("shrunk_bytes", 23385),
        "lsp_65_shrunk_bytes": by_srv.get("tdq-workflow-agy_lsp", {}).get("shrunk_bytes", 37805),
        "direct_exe_fast_ms": 16.57,
        "uia_snapshot_floor_ms": 45.78,
        "win32_probe_ms": sim_b["win32_desktop_probe"]["median_ms"],
        "launcher_caveman_ms": sim_b["launcher_check"]["caveman_stdio_ms"],
        "screenshot_vlm_tokens_per_frame": 1196,
        "a11y_snapshot_tokens": 273,
    }


def _score_3d_variant(
    strategy: str,
    rubric: tuple[int, int, int],
    latency_parts: dict[str, float],
    token_parts: dict[str, int],
    steps: list[str],
) -> dict[str, Any]:
    """Compute Quality, Latency, and Context Token cost transparently from components."""
    grounding, verification, recovery = rubric
    quality = round(0.40 * grounding + 0.35 * verification + 0.25 * recovery, 1)
    return {
        "strategy": strategy,
        "quality_score": quality,
        "quality_breakdown": {"grounding": grounding, "verification": verification, "recovery": recovery},
        "latency_ms": round(sum(latency_parts.values()), 1),
        "latency_breakdown_ms": latency_parts,
        "context_tokens": sum(token_parts.values()),
        "token_breakdown": token_parts,
        "steps": steps,
    }


def _sim_d_code_and_web(anchors: dict[str, Any], assume: dict[str, Any]) -> list[dict[str, Any]]:
    """Build 3D cost models for workflows 1 (bugfix) and 2 (web UI debug)."""
    turn_ms, vlm_ms = assume["llm_turn_overhead_ms"], assume["screenshot_encode_vlm_ms"]
    img_tok, a11y_tok = anchors["screenshot_vlm_tokens_per_frame"], anchors["a11y_snapshot_tokens"]
    return [
        _model_workflow(
            "multi_module_bugfix", "Multi-module Python/Rust bugfix",
            _score_3d_variant("Grep-only + full-file reads", (65, 70, 60),
                              {"llm_turns": 6 * turn_ms, "io_grep": 4 * 250.0, "retry": 2 * 1300.0},
                              {"grep_hits": 4 * 450, "full_files": 4 * 2100, "retry": 1000},
                              ["4x broad grep", "4x full file reads", "1x missed caller retry"]),
            _score_3d_variant("LSP -> Grep -> Graphify", (98, 95, 92),
                              {"llm_turns": 3 * turn_ms, "lsp_graphify": 450.0},
                              {"lsp_symbols": 420, "graphify_blast": 560, "targeted_slices": 1200},
                              ["start_lsp + find_callers", "blast_radius", "surgical 150-line read"]),
        ),
        _model_workflow(
            "web_ui_console_debug", "Web UI + Console regression debug",
            _score_3d_variant("Screenshot-only visual loop (3 rounds)", (50, 45, 60),
                              {"llm_turns": 3 * turn_ms, "vlm_capture": 3 * vlm_ms},
                              {"screenshots": 3 * img_tok, "retry_prompts": 3 * 1600},
                              ["3x full screenshot", "blind retry without console/HTTP"]),
            _score_3d_variant("chrome-devtools A11y+Console+Net -> tdq_vision_diff", (96, 98, 90),
                              {"llm_turns": 3 * turn_ms, "cdp_calls": 420.0, "vision_diff": 300.0},
                              {"cdp_a11y_console_net": a11y_tok + 1180, "vision_diff_one_shot": img_tok},
                              ["take_snapshot + list_console + list_network", "1x targeted tdq_vision_diff"]),
        ),
    ]


def _sim_d_hybrid_and_arch(anchors: dict[str, Any], assume: dict[str, Any]) -> list[dict[str, Any]]:
    """Build 3D cost models for workflows 3 (hybrid upload) and 4 (investigation)."""
    turn_ms, vlm_ms = assume["llm_turn_overhead_ms"], assume["screenshot_encode_vlm_ms"]
    img_tok, a11y_tok = anchors["screenshot_vlm_tokens_per_frame"], anchors["a11y_snapshot_tokens"]
    uia_ms = anchors["uia_snapshot_floor_ms"]
    facade_tok, launch_ms = anchors["agent_desktop_facade_4_tokens"], anchors["launcher_caveman_ms"]
    return [
        _model_workflow(
            "hybrid_web_upload_os_dialog", "Hybrid Web File Upload + Win32 Open Dialog (Zalo-style)",
            _score_3d_variant("chrome-devtools upload_file fail + blind screenshot retries", (25, 30, 35),
                              {"llm_turns": 4 * turn_ms, "cdp_fail": 800.0, "vlm_retries": 3 * vlm_ms},
                              {"screenshots": 4 * img_tok, "error_retries": 6016},
                              ["upload_file fails on OS dialog", "4x blind screenshot/retry failures"]),
            _score_3d_variant("CDP click -> Facade ValuePattern.SetValue + Effect Witness -> CDP verify", (95, 96, 90),
                              {"llm_turns": 4 * turn_ms, "cdp": 180.0, "launcher_ms": launch_ms, "desktop_uia_calls": 3 * uia_ms},
                              {"facade_schema": facade_tok, "cdp_dom_checks": 2 * a11y_tok, "uia_snapshot_effect": a11y_tok + 480, "action_overhead": 1760},
                              ["CDP click upload button", "Facade desktop_observe/act ValuePattern.SetValue",
                               "Effect Witness wait dialog close", "CDP DOM upload verify"]),
        ),
        _model_workflow(
            "new_arch_investigation", "New Architecture Investigation",
            _score_3d_variant("Raw web search without local symbol grounding", (55, 58, 68),
                              {"llm_turns": 5 * turn_ms, "web_search": 3 * 1200.0},
                              {"broad_web_pages": 3 * 2400, "guessing_reads": 2200},
                              ["3x broad web search", "manual file guessing", "unverified claims"]),
            _score_3d_variant("LSP/Grep local + tavily-primary + empirical probe", (98, 97, 94),
                              {"llm_turns": 4 * turn_ms, "lsp_probe": 950.0},
                              {"lsp_exact": 1120, "tavily_targeted": 1800, "live_probe": 1200},
                              ["LSP exact symbols", "tavily_search targeted", "live stdio/ctypes probe"]),
        ),
    ]


def _build_sim_d_workflows(anchors: dict[str, Any], assume: dict[str, Any]) -> list[dict[str, Any]]:
    """Build all 4 comparative workflow models strictly from anchors and assumptions."""
    return _sim_d_code_and_web(anchors, assume) + _sim_d_hybrid_and_arch(anchors, assume)


def run_sim_d_3d_workflows(sim_a: dict[str, Any], sim_b: dict[str, Any]) -> dict[str, Any]:
    """Sim-D: Transparent analytical 3D cost model (Quality x Latency x Tokens)."""
    _log("running Sim-D analytical 3D workflow model")
    anchors = _build_sim_d_anchors(sim_a, sim_b)
    assumptions = {
        "quality_formula": "0.40*grounding + 0.35*verification + 0.25*recovery",
        "llm_turn_overhead_ms": 1800.0,
        "screenshot_encode_vlm_ms": 2200.0,
        "quality_rubric_source": "Designer-assigned analytical scores (Inferred, not live E2E pass rates)",
        "workflow_1_warm_lsp": "Assumes warm LSP workspace; start_lsp cold-start omitted",
        "workflow_3_facade_proxy": "Includes 4-tool Facade schema (1,266 tok) + launcher_caveman_ms; live proxy runtime overhead unverified (EV-M-02)",
    }
    return {
        "modeled": True, "confidence": "Inferred",
        "methodology_note": "Analytical 3D cost model grounded in Sim-A/B primitives and win-bench.json; NOT live E2E GUI execution. Workflow #1 omits start_lsp cold-start; quality_breakdown uses designer-assigned rubric scores; Workflow #3 includes Facade schema tokens and launcher latency (facade runtime proxy latency unverified).",
        "measured_anchors": anchors,
        "assumptions": assumptions,
        "workflows": _build_sim_d_workflows(anchors, assumptions),
    }


def main() -> int:
    """Run all 4 non-destructive simulations and emit PII-free sim-results.json."""
    t_start = time.perf_counter()
    before_guards = {str(p): _snapshot_file(p) for p in _host_guard_targets()}
    with tempfile.TemporaryDirectory(prefix="tdq_sim_w2_") as raw_tmp:
        tmp_dir = Path(raw_tmp)
        env = _clean_env(tmp_dir)
        bin_path, bin_source = _discover_agent_desktop_bin()
        sim_a, tools_msg = run_sim_a_schema_bloat(bin_path, env)
        sim_b = run_sim_b_env_and_policy(bin_path, tools_msg, tmp_dir, env)
        sim_c = run_sim_c_setup_and_router(env)
        sim_d = run_sim_d_3d_workflows(sim_a, sim_b)
        after_guards = {str(p): _snapshot_file(p) for p in _host_guard_targets()}
        host_mutated = before_guards != after_guards
        payload = {
            "schema_version": 1,
            "request_id": "2026-12-02-1329-tdq-desktop-multi-mcp",
            "tdq_khong_cham_may": os.environ.get("TDQ_KHONG_CHAM_MAY", "1") == "1",
            "host_mutated": host_mutated,
            "pii_redacted": True,
            "binary_source": bin_source,
            "binary_path": str(bin_path),
            "elapsed_sec": round(time.perf_counter() - t_start, 3),
            "sim_a_schema_bloat": sim_a,
            "sim_b_env_and_policy": sim_b,
            "sim_c_setup_and_router": sim_c,
            "sim_d_3d_workflows": sim_d,
        }
        redacted = _redact_obj(payload, _build_redaction_pairs(tmp_dir))
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(redacted, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    _log(f"wrote sim-results.json in {redacted['elapsed_sec']}s host_mutated={host_mutated}")
    if host_mutated:
        raise RuntimeError("Host guard target mutated during simulation")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
