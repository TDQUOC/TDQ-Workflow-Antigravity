"""Real subprocess tests for default-on ISO-8601 stderr logging and TDQ_LOG=0 silence (v2.0.0)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
DISPATCH_BIN_DIR = ROOT / "plugins" / "tdq-workflow-agy" / "bin"
MCP_POLICY_SCRIPT = ROOT / "scripts" / "mcp_policy.py"
MCP_LAUNCHER_MJS = ROOT / "scripts" / "tdq_mcp_launcher.mjs"

ISO_TS_RE = re.compile(r"20\d\d-\d\d-\d\dT\d\d:\d\d:\d\d")
LOG_MODES = (None, "1", "0")


def _resolve_dispatch_bin() -> Path:
    """Resolve the native tdq-dispatch binary for the current host OS."""
    if sys.platform == "win32":
        binary = DISPATCH_BIN_DIR / "tdq-dispatch.exe"
        assert binary.is_file(), f"Missing Windows dispatch binary: {binary}"
        return binary
    name = "tdq-dispatch-darwin-arm64" if sys.platform == "darwin" else "tdq-dispatch-linux-x86_64"
    binary = DISPATCH_BIN_DIR / name
    if not binary.is_file():
        pytest.skip(f"Dispatch binary not present for platform {sys.platform}: {binary}")
    return binary


def _base_env(log_mode: str | None, extra: dict[str, str] | None = None) -> dict[str, str]:
    """Build an isolated subprocess environment with deterministic TDQ_LOG state."""
    env = dict(os.environ)
    env.pop("TDQ_ENFORCEMENT_PROFILE", None)
    env.pop("TDQ_MCP_QUARANTINE_ENABLED", None)
    if log_mode is None:
        env.pop("TDQ_LOG", None)
    else:
        env["TDQ_LOG"] = log_mode
    if extra:
        env.update(extra)
    return env


def _run_subprocess(
    cmd: list[str],
    *,
    env: dict[str, str],
    cwd: Path | None = None,
    stdin_text: str | None = None,
) -> subprocess.CompletedProcess[str]:
    """Execute a real subprocess with UTF-8 pipes and no console flash on Windows."""
    kwargs: dict[str, Any] = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "env": env,
        "timeout": 15,
    }
    if cwd is not None:
        kwargs["cwd"] = str(cwd)
    if stdin_text is not None:
        kwargs["input"] = stdin_text
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return subprocess.run(cmd, check=False, **kwargs)


def _assert_pure_json_stdout(raw_stdout: str, marker: str) -> dict[str, Any]:
    """Verify stdout is a single valid JSON object with zero diagnostic log leakage."""
    assert marker not in raw_stdout, f"Log marker {marker!r} leaked to stdout: {raw_stdout!r}"
    assert not ISO_TS_RE.search(raw_stdout), f"ISO timestamp leaked to stdout: {raw_stdout!r}"
    parsed = json.loads(raw_stdout)
    assert isinstance(parsed, dict), f"Expected JSON object on stdout, got: {type(parsed).__name__}"
    return parsed


def _assert_stderr_contract(stderr: str, log_mode: str | None, marker: str) -> None:
    """Verify ISO-8601 stderr emission when enabled and complete silence when TDQ_LOG=0."""
    if log_mode == "0":
        assert stderr.strip() == "", f"Expected silent stderr with TDQ_LOG=0, got: {stderr!r}"
        return
    assert ISO_TS_RE.search(stderr), f"Expected ISO-8601 timestamp in stderr, got: {stderr!r}"
    assert marker in stderr, f"Expected {marker!r} in stderr, got: {stderr!r}"


@pytest.mark.parametrize("log_mode", LOG_MODES)
def test_tdq_dispatch_session_start_logging(tmp_path: Path, log_mode: str | None) -> None:
    """tdq-dispatch SessionStart emits pure JSON stdout and respects TDQ_LOG on stderr."""
    binary = _resolve_dispatch_bin()
    env = _base_env(log_mode, {"TDQ_PROJECT_DIR": str(tmp_path)})
    proc = _run_subprocess(
        [str(binary), "SessionStart", "--silent-on-idle"],
        env=env,
        cwd=tmp_path,
        stdin_text="{}",
    )
    assert proc.returncode == 0, proc.stderr
    data = _assert_pure_json_stdout(proc.stdout, "tdq-dispatch:")
    assert data == {}
    _assert_stderr_contract(proc.stderr, log_mode, "tdq-dispatch:")


@pytest.mark.parametrize("log_mode", LOG_MODES)
def test_tdq_dispatch_pretooluse_logging(tmp_path: Path, log_mode: str | None) -> None:
    """tdq-dispatch PreToolUse emits pure allow JSON and respects TDQ_LOG on stderr."""
    binary = _resolve_dispatch_bin()
    env = _base_env(log_mode, {"TDQ_PROJECT_DIR": str(tmp_path)})
    payload = json.dumps(
        {
            "tool_name": "Read",
            "tool_input": {"file_path": "README.md"},
            "cwd": str(tmp_path),
        }
    )
    proc = _run_subprocess(
        [str(binary), "PreToolUse", "--profile", "guided", "--edit-guard"],
        env=env,
        cwd=tmp_path,
        stdin_text=payload,
    )
    assert proc.returncode == 0, proc.stderr
    data = _assert_pure_json_stdout(proc.stdout, "tdq-dispatch:")
    assert data == {"decision": "allow"}
    _assert_stderr_contract(proc.stderr, log_mode, "tdq-dispatch:")


@pytest.mark.parametrize("log_mode", LOG_MODES)
def test_mcp_policy_approve_server_logging(tmp_path: Path, log_mode: str | None) -> None:
    """mcp_policy.py approve --server writes pure JSON stdout and respects TDQ_LOG."""
    user_policy = tmp_path / "user" / "mcp-policy.json"
    env = _base_env(
        log_mode,
        {"TDQ_USER_MCP_POLICY": str(user_policy), "TDQ_PROJECT_DIR": str(tmp_path)},
    )
    proc = _run_subprocess(
        [
            sys.executable,
            "-X",
            "utf8",
            str(MCP_POLICY_SCRIPT),
            "approve",
            "--server",
            "test_srv",
            "--json",
        ],
        env=env,
        cwd=tmp_path,
    )
    assert proc.returncode == 0, proc.stderr
    data = _assert_pure_json_stdout(proc.stdout, "mcp_policy:")
    assert data["ok"] is True
    assert data["server"] == "test_srv"
    assert user_policy.is_file()
    _assert_stderr_contract(proc.stderr, log_mode, "mcp_policy:")


@pytest.mark.parametrize("log_mode", LOG_MODES)
def test_mcp_policy_check_destructive_logging(tmp_path: Path, log_mode: str | None) -> None:
    """mcp_policy.py check emits pure JSON stdout and ISO-8601 stderr when enabled."""
    user_policy = tmp_path / "user" / "mcp-policy.json"
    env = _base_env(
        log_mode,
        {"TDQ_USER_MCP_POLICY": str(user_policy), "TDQ_PROJECT_DIR": str(tmp_path)},
    )
    proc = _run_subprocess(
        [
            sys.executable,
            "-X",
            "utf8",
            str(MCP_POLICY_SCRIPT),
            "check",
            "robloxstudio",
            "delete_world",
            "--cwd",
            str(tmp_path),
            "--json",
        ],
        env=env,
        cwd=tmp_path,
    )
    assert proc.returncode == 1, proc.stderr
    data = _assert_pure_json_stdout(proc.stdout, "mcp_policy:")
    assert data["decision"] == "ask"
    assert data["tier"] == "destructive"
    _assert_stderr_contract(proc.stderr, log_mode, "mcp_policy:")


@pytest.mark.parametrize("log_mode", LOG_MODES)
def test_mcp_launcher_module_logging(tmp_path: Path, log_mode: str | None) -> None:
    """tdq_mcp_launcher.mjs buildChildEnv/buildSpawnSpec keeps stdout pure and obeys TDQ_LOG."""
    assert MCP_LAUNCHER_MJS.is_file(), f"Missing launcher script: {MCP_LAUNCHER_MJS}"
    (tmp_path / "secrets.env").write_text("DEMO_LOG_TOKEN=secret_value\n", encoding="utf-8")
    env = _base_env(log_mode, {"TDQ_SETUP_STATE_DIR": str(tmp_path)})
    script = (
        f"import {{ buildChildEnv, buildSpawnSpec }} from "
        f"{json.dumps(MCP_LAUNCHER_MJS.resolve().as_uri())};\n"
        f"const childEnv = buildChildEnv(process.env, {json.dumps(str(tmp_path))}, "
        "process.platform, 'lsp');\n"
        "const spec = buildSpawnSpec('lsp', ['--stdio'], process.platform, 'agent-lsp');\n"
        "console.log(JSON.stringify({\n"
        "  hasToken: childEnv.DEMO_LOG_TOKEN === 'secret_value',\n"
        "  command: spec.command,\n"
        "  args: spec.args,\n"
        "}));\n"
    )
    proc = _run_subprocess(["node", "--input-type=module", "-e", script], env=env, cwd=tmp_path)
    assert proc.returncode == 0, proc.stderr
    data = _assert_pure_json_stdout(proc.stdout, "tdq_mcp_launcher:")
    assert data == {"hasToken": True, "command": "agent-lsp", "args": ["--stdio"]}
    _assert_stderr_contract(proc.stderr, log_mode, "tdq_mcp_launcher:")


@pytest.mark.parametrize("log_mode", LOG_MODES)
def test_mcp_launcher_cli_logging(tmp_path: Path, log_mode: str | None) -> None:
    """tdq_mcp_launcher.mjs CLI launch keeps child JSON stdout pure and obeys TDQ_LOG."""
    assert MCP_LAUNCHER_MJS.is_file(), f"Missing launcher script: {MCP_LAUNCHER_MJS}"
    (tmp_path / "secrets.env").write_text("DEMO_LOG_TOKEN=secret_value\n", encoding="utf-8")
    env = _base_env(
        log_mode,
        {"TDQ_SETUP_STATE_DIR": str(tmp_path), "TDQ_MCP_OVERRIDE_CMD": "node"},
    )
    proc = _run_subprocess(
        [
            "node",
            str(MCP_LAUNCHER_MJS),
            "lsp",
            "-e",
            "console.log(JSON.stringify({ok: true}))",
        ],
        env=env,
        cwd=tmp_path,
    )
    assert proc.returncode == 0, proc.stderr
    data = _assert_pure_json_stdout(proc.stdout, "tdq_mcp_launcher:")
    assert data == {"ok": True}
    _assert_stderr_contract(proc.stderr, log_mode, "tdq_mcp_launcher:")
    if log_mode != "0":
        assert "launching mode=lsp" in proc.stderr


@pytest.mark.parametrize("log_mode", LOG_MODES)
def test_skill_inventory_logging(tmp_path: Path, log_mode: str | None) -> None:
    """skill_inventory.py emits ISO-8601 stderr by default and shuts off cleanly on TDQ_LOG=0."""
    env = _base_env(log_mode, {"HOME": str(tmp_path), "USERPROFILE": str(tmp_path)})
    proc = _run_subprocess(
        [
            sys.executable,
            "-B",
            "-X",
            "utf8",
            str(ROOT / "scripts" / "skill_inventory.py"),
            "--project",
            str(ROOT),
            "--json",
            "--no-agy-cli",
        ],
        env=env,
        cwd=ROOT,
    )
    assert proc.returncode == 0, proc.stderr
    data = _assert_pure_json_stdout(proc.stdout, "skill_inventory:")
    assert isinstance(data.get("skills"), list)
    _assert_stderr_contract(proc.stderr, log_mode, "skill_inventory:")


@pytest.mark.parametrize("log_mode", LOG_MODES)
def test_sync_plugin_scripts_logging(log_mode: str | None) -> None:
    """sync_plugin_scripts.py --check logs ISO-8601 stderr on enabled and stays silent on TDQ_LOG=0."""
    env = _base_env(log_mode)
    proc = _run_subprocess(
        [
            sys.executable,
            "-B",
            "-X",
            "utf8",
            str(ROOT / "scripts" / "sync_plugin_scripts.py"),
            "--check",
        ],
        env=env,
        cwd=ROOT,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == ""
    _assert_stderr_contract(proc.stderr, log_mode, "sync_plugin_scripts:")


@pytest.mark.parametrize("log_mode", LOG_MODES)
def test_tdq_timing_show_logging(tmp_path: Path, log_mode: str | None) -> None:
    """tdq_timing.py show --json preserves pure JSON stdout and obeys TDQ_LOG."""
    tdq_dir = tmp_path / "docs" / "tdq"
    tdq_dir.mkdir(parents=True, exist_ok=True)
    (tdq_dir / "state.json").write_text(
        json.dumps(
            {
                "active_request": "2026-11-30-log-v2",
                "lane": "full",
                "phase": "implement",
                "started_at": "2026-11-29T10:00:00+07:00",
                "phase_history": [{"phase": "implement", "at": "2026-11-29T10:00:00+07:00"}],
            }
        ),
        encoding="utf-8",
    )
    (tdq_dir / ".tdq-agent-telemetry.jsonl").write_text(
        json.dumps(
            {
                "slug": "2026-11-30-log-v2",
                "role": "tdq-explorer",
                "model": "flash",
                "status": "ok",
                "duration_ms": 120,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    tdir = tmp_path / "empty_transcripts"
    tdir.mkdir(parents=True, exist_ok=True)
    env = _base_env(
        log_mode,
        {
            "TDQ_PROJECT_DIR": str(tmp_path),
            "HOME": str(tmp_path),
            "USERPROFILE": str(tmp_path),
        },
    )
    proc = _run_subprocess(
        [
            sys.executable,
            "-B",
            "-X",
            "utf8",
            str(ROOT / "scripts" / "tdq_timing.py"),
            "show",
            "--project",
            str(tmp_path),
            "--transcript-dir",
            str(tdir),
            "--now",
            "2026-11-29T10:05:00+07:00",
            "--json",
        ],
        env=env,
        cwd=tmp_path,
    )
    assert proc.returncode == 0, proc.stderr
    assert "telemetry:" not in proc.stdout
    assert not re.search(r"^\[\d{4}-\d{2}-\d{2}T", proc.stdout, re.MULTILINE)
    data = json.loads(proc.stdout)
    assert data["slug"] == "2026-11-30-log-v2"
    _assert_stderr_contract(proc.stderr, log_mode, "telemetry:")


@pytest.mark.parametrize("log_mode", LOG_MODES)
def test_mcp_launcher_caveman_proxy_logging(tmp_path: Path, log_mode: str | None) -> None:
    """tdq_mcp_launcher.mjs caveman 1-process proxy keeps JSON-RPC stdout pure and obeys TDQ_LOG."""
    fake_server = (
        "const rl = require('readline').createInterface({input: process.stdin, crlfDelay: Infinity});"
        "rl.on('line', (line) => {"
        "  if (!line.trim()) return;"
        "  const msg = JSON.parse(line);"
        "  if (msg.id == null) return;"
        "  const res = msg.method === 'initialize'"
        "    ? {protocolVersion:'2024-11-05',capabilities:{tools:{}},serverInfo:{name:'sim',version:'1'}}"
        "    : {tools:[{name:'demo',description:'Use this tool. Very very verbose.'}]};"
        "  process.stdout.write(JSON.stringify({jsonrpc:'2.0',id:msg.id,result:res})+'\\n');"
        "});"
    )
    stdin_frames = (
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        + "\n"
        + json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        + "\n"
    )
    env = _base_env(log_mode, {"TDQ_SETUP_STATE_DIR": str(tmp_path)})
    proc = _run_subprocess(
        ["node", str(MCP_LAUNCHER_MJS), "caveman", "--", "node", "-e", fake_server],
        env=env,
        cwd=tmp_path,
        stdin_text=stdin_frames,
    )
    assert proc.returncode == 0, proc.stderr
    _assert_stderr_contract(proc.stderr, log_mode, "tdq_mcp_launcher:")
    if log_mode != "0":
        assert "1-process caveman proxy" in proc.stderr
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    assert len(lines) == 2, f"Expected 2 JSON-RPC responses, got: {proc.stdout!r}"
    assert not ISO_TS_RE.search(proc.stdout)
    r1, r2 = (json.loads(ln) for ln in lines)
    assert r1["id"] == 1 and r2["id"] == 2 and len(r2["result"]["tools"]) == 1
