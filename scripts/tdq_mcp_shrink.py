#!/usr/bin/env python3
"""Stdio JSON-RPC 2.0 MCP proxy that shrinks schema metadata and filler prose.

Intercepts `tools/list`, `prompts/list`, and `resources/list` responses to strip
redundant JSON Schema metadata (`$schema`, `title`, `examples`, `example`,
`$comment`) and trim filler prose in descriptions while preserving structural
keys (`properties`, `required`, `enum`, `const`, `default`, `$ref`, `type`) and
sentences containing constraint tokens verbatim. All `tools/call` payloads and
unparsed lines pass through untouched.

Env:
    TDQ_CAVEMAN=0: Disable shrinking and run raw line-by-line passthrough.
    TDQ_LOG=0: Silence ISO-timestamped diagnostic logs on stderr.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime
from typing import Any, Mapping

import utf8_io  # noqa: F401 — forces UTF-8 stdio on Windows

SHRINK_METHODS = frozenset({"tools/list", "prompts/list", "resources/list"})
DROP_SCHEMA_KEYS = frozenset({"$schema", "title", "examples", "example", "$comment"})
PROPERTY_MAP_KEYS = frozenset({"properties", "patternProperties", "$defs", "definitions"})
VERBATIM_SCHEMA_KEYS = frozenset({"const", "default", "enum"})
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
CREATE_NEW_PROCESS_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)

_CONSTRAINT_RE = re.compile(
    r"(?:\b(?:not|never|only|must|cannot|required|default|const|warning|deprecated)\b"
    r"|\b\w+n't\b|\$ref)",
    re.IGNORECASE,
)
_SENT_SPLIT_RE = re.compile(
    r"(?<!e\.g)(?<!i\.e)(?<!etc)(?<!vs)(?<=[.!?])\s+(?=[A-Z0-9`\"'(\[])"
)
_PAREN_EG_RE = re.compile(
    r"\s*\((?:e\.g\.|for example|such as)(?=[\W_])[^)]*\)",
    re.IGNORECASE,
)
_LEAD_FILLER_RE = re.compile(
    r"^(?:(?:This tool|Use this(?:\s+tool)?\s+to|Allows you to|Enables you to|"
    r"Used to|In order to)\s+)+",
    re.IGNORECASE,
)
_FILLER_WORD_RE = re.compile(
    r"\b(?:please|simply|just|basically|actually|essentially|generally|"
    r"typically|usually)\b\s*",
    re.IGNORECASE,
)


def _log(message: str) -> None:
    """Write an ISO-timestamped diagnostic line to stderr unless TDQ_LOG=0."""
    if os.environ.get("TDQ_LOG", "1") != "0":
        stamp = datetime.now().isoformat(timespec="seconds")
        print(f"[{stamp}] tdq_mcp_shrink: {message}", file=sys.stderr, flush=True)


def _clean_lead_sentence(sentence: str) -> str:
    """Strip parenthetical examples and filler phrases from a non-constraint sentence."""
    cleaned = _PAREN_EG_RE.sub("", sentence)
    cleaned = _LEAD_FILLER_RE.sub("", cleaned)
    cleaned = _FILLER_WORD_RE.sub("", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if cleaned and cleaned[0].islower():
        return cleaned[0].upper() + cleaned[1:]
    return cleaned


def shrink_description(text: str) -> str:
    """Shorten a description while keeping every constraint sentence verbatim."""
    if not isinstance(text, str):
        return text
    stripped = text.strip()
    if not stripped:
        return ""
    sentences = [s.strip() for s in _SENT_SPLIT_RE.split(stripped) if s.strip()]
    if not sentences:
        return stripped
    kept: list[str] = []
    for idx, sent in enumerate(sentences):
        if _CONSTRAINT_RE.search(sent):
            kept.append(sent)
        elif idx == 0:
            cleaned = _clean_lead_sentence(sent)
            if cleaned:
                kept.append(cleaned)
    return " ".join(kept) if kept else sentences[0]


def _shrink_schema_dict(node: dict[str, Any], in_prop_map: bool) -> dict[str, Any]:
    """Recursively shrink one JSON Schema dictionary node."""
    if in_prop_map:
        return {key: shrink_schema_node(val) for key, val in node.items()}
    out: dict[str, Any] = {}
    for key, val in node.items():
        if key in DROP_SCHEMA_KEYS:
            continue
        if key in VERBATIM_SCHEMA_KEYS:
            out[key] = val
        elif key == "description" and isinstance(val, str):
            out[key] = shrink_description(val)
        elif key in PROPERTY_MAP_KEYS and isinstance(val, dict):
            out[key] = _shrink_schema_dict(val, True)
        else:
            out[key] = shrink_schema_node(val)
    return out


def shrink_schema_node(node: Any) -> Any:
    """Recursively remove redundant schema metadata while keeping constraints intact."""
    if isinstance(node, list):
        return [shrink_schema_node(item) for item in node]
    if isinstance(node, dict):
        return _shrink_schema_dict(node, False)
    return node


def _shrink_tool_entry(tool: Any) -> Any:
    """Shrink description and input/output schema on a single tools/list entry."""
    if not isinstance(tool, dict):
        return tool
    out = dict(tool)
    if isinstance(out.get("description"), str):
        out["description"] = shrink_description(out["description"])
    for key in ("inputSchema", "outputSchema", "parameters"):
        if key in out:
            out[key] = shrink_schema_node(out[key])
    return out


def _shrink_prompt_entry(prompt: Any) -> Any:
    """Shrink description and argument descriptions on a prompts/list entry."""
    if not isinstance(prompt, dict):
        return prompt
    out = dict(prompt)
    if isinstance(out.get("description"), str):
        out["description"] = shrink_description(out["description"])
    args = out.get("arguments")
    if isinstance(args, list):
        out["arguments"] = [_shrink_resource_entry(arg) for arg in args]
    return out


def _shrink_resource_entry(item: Any) -> Any:
    """Shrink description on a resources/list entry or prompt argument."""
    if not isinstance(item, dict):
        return item
    out = dict(item)
    if isinstance(out.get("description"), str):
        out["description"] = shrink_description(out["description"])
    return out


def transform_rpc_response(msg: dict[str, Any], method: str | None) -> dict[str, Any]:
    """Transform list responses for tracked MCP methods; leave all else untouched."""
    if not isinstance(msg, dict) or method not in SHRINK_METHODS:
        return msg
    result = msg.get("result")
    if not isinstance(result, dict):
        return msg
    new_result = dict(result)
    if method == "tools/list" and isinstance(new_result.get("tools"), list):
        new_result["tools"] = [_shrink_tool_entry(t) for t in new_result["tools"]]
    elif method == "prompts/list" and isinstance(new_result.get("prompts"), list):
        new_result["prompts"] = [_shrink_prompt_entry(p) for p in new_result["prompts"]]
    elif method == "resources/list" and isinstance(new_result.get("resources"), list):
        new_result["resources"] = [
            _shrink_resource_entry(r) for r in new_result["resources"]
        ]
    out = dict(msg)
    out["result"] = new_result
    return out


def _id_key(msg_id: Any) -> tuple[str, Any]:
    """Build a collision-free lookup key for JSON-RPC request IDs."""
    return (type(msg_id).__name__, msg_id)


def _is_binary_stream(stream: Any) -> bool:
    """Return True if stream reads or writes raw bytes rather than str."""
    if isinstance(stream, io.TextIOBase):
        return False
    return isinstance(stream, (io.RawIOBase, io.BufferedIOBase)) or hasattr(
        stream, "read1"
    )


def _read_line_bytes(stream: Any) -> bytes | None:
    """Read one line from a binary or text stream, returning None at EOF."""
    raw = stream.readline()
    if not raw:
        return None
    if isinstance(raw, bytes):
        return raw
    return raw.encode("utf-8", errors="replace")


def _write_line_bytes(stream: Any, data: bytes) -> None:
    """Write bytes to a binary or text stream and flush immediately."""
    if _is_binary_stream(stream):
        stream.write(data)
    else:
        stream.write(data.decode("utf-8", errors="replace"))
    stream.flush()


def _resolve_command(cmd: list[str]) -> list[str]:
    """Resolve executable path on PATH when not already an explicit file."""
    if not cmd:
        return cmd
    head = cmd[0]
    if os.path.exists(head):
        return cmd
    try:
        resolved = shutil.which(head)
    except AttributeError:
        resolved = None
    if resolved:
        return [resolved, *cmd[1:]]
    return cmd


def _build_popen_kwargs(platform: str | None = None) -> dict[str, Any]:
    """Build subprocess.Popen kwargs with UTF-8/unbuffered env and process-group isolation."""
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    kwargs: dict[str, Any] = {
        "stdin": subprocess.PIPE,
        "stdout": subprocess.PIPE,
        "stderr": None,
        "env": env,
    }
    target_platform = platform or sys.platform
    if target_platform.startswith("win"):
        kwargs["creationflags"] = CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    return kwargs


def _eof_grace_seconds(env: Mapping[str, str] | None = None) -> float:
    """Resolve EOF shutdown grace window in seconds (default 5.0s)."""
    source = os.environ if env is None else env
    raw_s = source.get("TDQ_MCP_EOF_GRACE_S", "").strip()
    if raw_s:
        try:
            val = float(raw_s)
            if val >= 0.0:
                return val
        except ValueError:
            pass
    raw_ms = source.get("TDQ_MCP_EOF_GRACE_MS", "").strip()
    if raw_ms:
        try:
            ms_val = float(raw_ms)
            if ms_val >= 0.0:
                return max(0.01, (ms_val / 1000.0) * 0.8)
        except ValueError:
            pass
    return 5.0


def _pgid_alive(pgid: int) -> bool:
    if os.name == "nt" or pgid <= 1:
        return False
    try:
        os.killpg(pgid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _assign_windows_job(proc: Any) -> int | None:
    if os.name != "nt":
        return None
    handle = getattr(proc, "_handle", None)
    if not handle:
        return None
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        job = k32.CreateJobObjectW(None, None)
        if not job:
            return None
        info = ctypes.create_string_buffer(144)
        # JOBOBJECT_EXTENDED_LIMIT_INFORMATION.BasicLimitInformation.LimitFlags (offset 16) = KILL_ON_JOB_CLOSE (0x2000)
        ctypes.c_uint32.from_buffer(info, 16).value = 0x2000
        k32.SetInformationJobObject(job, 9, info, len(info))
        if not k32.AssignProcessToJobObject(job, handle):
            k32.CloseHandle(job)
            return None
        return int(job)
    except (OSError, AttributeError, ValueError):
        return None


def _close_windows_job(job: int | None, terminate: bool = False) -> None:
    if os.name != "nt" or not job:
        return
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        if terminate:
            k32.TerminateJobObject(job, 1)
        k32.CloseHandle(job)
    except (OSError, AttributeError):
        pass


def _kill_process_group(proc: Any, sigkill_delay: float = 0.5) -> None:
    pid = getattr(proc, "pid", None)
    if not isinstance(pid, int) or pid <= 0:
        return
    if os.name == "nt":
        _close_windows_job(getattr(proc, "_tdq_win_job", None), terminate=True)
        try:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                check=False,
                timeout=5,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=CREATE_NO_WINDOW,
            )
            return
        except (OSError, subprocess.SubprocessError):
            pass
        try:
            proc.kill()
        except OSError:
            pass
        return
    try:
        os.killpg(pid, signal.SIGTERM)
    except OSError:
        try:
            proc.terminate()
        except OSError:
            pass
    deadline = time.monotonic() + max(0.05, sigkill_delay)
    while time.monotonic() < deadline:
        if proc.poll() is not None and not _pgid_alive(pid):
            return
        time.sleep(0.02)
    try:
        os.killpg(pid, signal.SIGKILL)
    except OSError:
        try:
            proc.kill()
        except OSError:
            pass
    if proc.poll() is None:
        try:
            proc.wait(timeout=0.5)
        except (subprocess.TimeoutExpired, OSError):
            pass


def _track_request_line(
    raw_line: bytes,
    pending: dict[tuple[str, Any], str],
    lock: threading.Lock,
) -> None:
    """Record id -> method for tracked JSON-RPC list requests; ignore invalid JSON."""
    text = raw_line.strip()
    if not text:
        return
    try:
        msg = json.loads(text.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return
    if not isinstance(msg, dict):
        return
    method = msg.get("method")
    msg_id = msg.get("id")
    if method in SHRINK_METHODS and msg_id is not None:
        with lock:
            pending[_id_key(msg_id)] = method


def _forward_client_to_child(
    in_stream: Any,
    child_stdin: Any,
    pending: dict[tuple[str, Any], str],
    lock: threading.Lock,
    passthrough: bool,
    eof_event: threading.Event | None = None,
) -> None:
    """Pump lines from client stdin to child stdin and signal EOF when closed."""
    try:
        while True:
            raw_line = _read_line_bytes(in_stream)
            if raw_line is None:
                break
            if not passthrough:
                _track_request_line(raw_line, pending, lock)
            child_stdin.write(raw_line)
            child_stdin.flush()
    except (BrokenPipeError, OSError, ValueError):
        pass
    finally:
        try:
            child_stdin.close()
        except OSError:
            pass
        if eof_event is not None:
            eof_event.set()


def _process_server_line(
    raw_line: bytes,
    pending: dict[tuple[str, Any], str],
    lock: threading.Lock,
    passthrough: bool,
) -> bytes:
    """Shrink tracked MCP list responses; pass all other lines through safely."""
    if passthrough:
        return raw_line
    stripped = raw_line.rstrip(b"\r\n")
    if not stripped.strip():
        return b"\n" if raw_line.endswith(b"\n") else raw_line
    try:
        msg = json.loads(stripped.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return stripped + b"\n" if raw_line.endswith(b"\n") else raw_line
    if isinstance(msg, dict) and "id" in msg and "method" not in msg:
        with lock:
            method = pending.pop(_id_key(msg["id"]), None)
        if method in SHRINK_METHODS:
            shrunk = transform_rpc_response(msg, method)
            payload = json.dumps(shrunk, ensure_ascii=False, separators=(",", ":"))
            out_bytes = (payload + "\n").encode("utf-8")
            _log(f"shrunk {method} ({len(raw_line)}B -> {len(out_bytes)}B)")
            return out_bytes
    return stripped + b"\n"


def _watch_eof_grace(
    proc: Any,
    eof_event: threading.Event,
    stop_event: threading.Event,
    grace_s: float,
) -> None:
    """Wait indefinitely while stdin stays open, then enforce grace + PGID cleanup on EOF."""
    while not stop_event.is_set():
        if eof_event.wait(timeout=0.5):
            break
    if stop_event.is_set():
        return
    if stop_event.wait(timeout=grace_s):
        return
    pid = getattr(proc, "pid", None)
    if isinstance(pid, int) and not isinstance(pid, bool) and proc.poll() is None:
        _log(f"EOF grace ({grace_s:.2f}s) expired; terminating child group pid={pid}")
        _kill_process_group(proc)


def _install_termination_handlers(
    proc: Any, eof_event: threading.Event, stop_event: threading.Event
) -> dict[int, Any]:
    """Attach SIGINT/SIGTERM handlers on main thread so parent termination cleans up child group."""
    prev: dict[int, Any] = {}
    if threading.current_thread() is not threading.main_thread():
        return prev

    def _on_signal(_signum: int, _frame: Any) -> None:
        stop_event.set()
        eof_event.set()
        try:
            if proc.stdin is not None:
                proc.stdin.close()
        except OSError:
            pass
        _kill_process_group(proc, sigkill_delay=0.2)

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            prev[sig] = signal.signal(sig, _on_signal)
        except (ValueError, OSError):
            pass
    return prev


def _restore_signal_handlers(prev: dict[int, Any]) -> None:
    """Restore previous signal handlers registered before proxy start."""
    for sig, handler in prev.items():
        try:
            signal.signal(sig, handler)
        except (ValueError, OSError):
            pass


def _wait_child_bounded(proc: Any, grace_s: float) -> int:
    """Wait up to grace_s for child exit, then kill process group to prevent hangs."""
    try:
        rc = proc.wait(timeout=grace_s)
        if isinstance(rc, int) and not isinstance(rc, bool):
            return rc
    except subprocess.TimeoutExpired:
        _log(f"child did not exit within {grace_s:.2f}s; killing process group")
        _kill_process_group(proc)
        try:
            rc = proc.wait(timeout=1.0)
            if isinstance(rc, int) and not isinstance(rc, bool):
                return rc
        except subprocess.TimeoutExpired:
            return 1
    rc_attr = getattr(proc, "returncode", 0)
    return int(rc_attr) if isinstance(rc_attr, int) else 0


def _pump_server_stdout(
    proc: Any,
    out_stream: Any,
    pending: dict[tuple[str, Any], str],
    lock: threading.Lock,
    passthrough: bool,
) -> None:
    """Read lines from child stdout, shrink list responses, and write to client stdout."""
    try:
        while proc.stdout is not None:
            raw_line = _read_line_bytes(proc.stdout)
            if raw_line is None:
                break
            out_line = _process_server_line(raw_line, pending, lock, passthrough)
            _write_line_bytes(out_stream, out_line)
    except (BrokenPipeError, OSError):
        pass


def run_proxy(cmd: list[str], stdin: Any = None, stdout: Any = None) -> int:
    """Spawn target MCP stdio server and proxy JSON-RPC lines between stdio pipes."""
    if not cmd:
        _log("missing target command")
        return 2
    in_stream = stdin if stdin is not None else getattr(sys.stdin, "buffer", sys.stdin)
    out_stream = stdout if stdout is not None else getattr(sys.stdout, "buffer", sys.stdout)
    passthrough = os.environ.get("TDQ_CAVEMAN", "1") == "0"
    grace_s = _eof_grace_seconds()
    resolved_cmd = _resolve_command(cmd)
    _log(f"starting proxy (passthrough={passthrough}) cmd={resolved_cmd[0]}")
    try:
        proc = subprocess.Popen(resolved_cmd, **_build_popen_kwargs())
    except OSError as exc:
        _log(f"failed to start target command: {exc}")
        return 1
    win_job = _assign_windows_job(proc)
    if win_job:
        setattr(proc, "_tdq_win_job", win_job)

    pending: dict[tuple[str, Any], str] = {}
    lock = threading.Lock()
    eof_event = threading.Event()
    stop_event = threading.Event()
    prev_signals = _install_termination_handlers(proc, eof_event, stop_event)
    writer = threading.Thread(
        target=_forward_client_to_child,
        args=(in_stream, proc.stdin, pending, lock, passthrough, eof_event),
        daemon=True,
    )
    watcher = threading.Thread(
        target=_watch_eof_grace,
        args=(proc, eof_event, stop_event, grace_s),
        daemon=True,
    )
    writer.start()
    watcher.start()
    try:
        _pump_server_stdout(proc, out_stream, pending, lock, passthrough)
    finally:
        stop_event.set()
        eof_event.set()
        writer.join(timeout=0.2)
        watcher.join(timeout=0.5)
        _restore_signal_handlers(prev_signals)
    rc = _wait_child_bounded(proc, grace_s)
    if os.name != "nt" and isinstance(getattr(proc, "pid", None), int) and _pgid_alive(proc.pid):
        _kill_process_group(proc, sigkill_delay=0.3)
    _close_windows_job(win_job, terminate=True)
    _log(f"proxy exiting rc={rc}")
    return int(rc)


def _split_cmd_string(raw_cmd: str) -> list[str]:
    """Split a single command string into argv tokens safely across Windows/POSIX."""
    tokens = shlex.split(raw_cmd, posix=(os.name != "nt"))
    cleaned: list[str] = []
    for token in tokens:
        if len(token) >= 2 and token[0] == token[-1] and token[0] in ('"', "'"):
            cleaned.append(token[1:-1])
        else:
            cleaned.append(token)
    return cleaned


def parse_args(argv: list[str] | None = None) -> list[str]:
    """Extract target MCP server command from `-- <cmd...>` or `--cmd <cmd...>`."""
    args_list = list(sys.argv[1:] if argv is None else argv)
    if "--" in args_list:
        idx = args_list.index("--")
        return args_list[idx + 1 :]

    parser = argparse.ArgumentParser(
        prog="tdq_mcp_shrink.py",
        description="Stdio JSON-RPC 2.0 MCP proxy that shrinks schema descriptions.",
    )
    parser.add_argument(
        "--cmd",
        nargs="+",
        required=True,
        help="Target MCP server command and arguments.",
    )
    ns = parser.parse_args(args_list)
    if len(ns.cmd) == 1 and " " in ns.cmd[0] and not os.path.exists(ns.cmd[0]):
        return _split_cmd_string(ns.cmd[0])
    return list(ns.cmd)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for tdq_mcp_shrink."""
    cmd = parse_args(argv)
    return run_proxy(cmd)


if __name__ == "__main__":
    sys.exit(main())
