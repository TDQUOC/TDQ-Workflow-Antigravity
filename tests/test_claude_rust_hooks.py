"""Tests for T3.2 Claude Code Rust hook launcher (`tdq_claude_hook_launcher.mjs`) and `hooks/hooks.json`."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
LAUNCHER = REPO / "scripts" / "tdq_claude_hook_launcher.mjs"
HOOKS_JSON = REPO / "hooks" / "hooks.json"


def _find_rust_bin() -> Path | None:
    ext = ".exe" if sys.platform == "win32" else ""
    for cand in (
        REPO / "hooks" / "rust" / "tdq-dispatch" / "target" / "debug" / f"tdq-dispatch{ext}",
        REPO / "hooks" / "rust" / "tdq-dispatch" / "target" / "release" / f"tdq-dispatch{ext}",
    ):
        if cand.is_file():
            return cand
    return None


def _stage_plugin_root(tmp_path: Path, *, with_binary: bool) -> Path:
    root = tmp_path / "plugin"
    (root / "scripts").mkdir(parents=True)
    (root / "bin").mkdir(parents=True)
    (root / "hooks" / "scripts").mkdir(parents=True)
    shutil.copy2(LAUNCHER, root / "scripts" / "tdq_claude_hook_launcher.mjs")
    for py_file in (REPO / "scripts").glob("*.py"):
        shutil.copy2(py_file, root / "scripts" / py_file.name)
    for py_file in (REPO / "hooks" / "scripts").glob("*.py"):
        shutil.copy2(py_file, root / "hooks" / "scripts" / py_file.name)
    if with_binary:
        bin_src = _find_rust_bin()
        if bin_src is not None:
            dest_name = "tdq-dispatch.exe" if sys.platform == "win32" else "tdq-dispatch"
            shutil.copy2(bin_src, root / "bin" / dest_name)
    return root


def _run_launcher(
    plugin_root: Path,
    args: list[str],
    payload: dict,
    *,
    env_extra: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    env = os.environ.copy()
    env["CLAUDE_PLUGIN_ROOT"] = str(plugin_root)
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [node, str(plugin_root / "scripts" / "tdq_claude_hook_launcher.mjs"), *args],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=15,
    )


def test_hooks_json_consolidates_matchers_and_keeps_python_fallback():
    data = json.loads(HOOKS_JSON.read_text(encoding="utf-8"))
    pre = data["hooks"]["PreToolUse"]
    matchers = [entry["matcher"] for entry in pre]
    assert "Bash|PowerShell" in matchers
    assert "Bash|Grep|PowerShell" not in matchers
    assert "mcp__.*|call_mcp_tool|search_web" in matchers
    for entry in pre:
        cmd = entry["hooks"][0]["command"]
        assert "tdq_claude_hook_launcher.mjs" in cmd
        assert "|| python3 " in cmd
        assert "|| py -3 " in cmd
    stop_cmd = data["hooks"]["Stop"][0]["hooks"][0]["command"]
    assert "tdq_claude_hook_launcher.mjs" in stop_cmd
    assert "stop_gate.py" in stop_cmd


def test_launcher_rust_hot_path_and_python_engine_fallback(tmp_path: Path):
    if _find_rust_bin() is None:
        pytest.skip("debug/release tdq-dispatch binary not compiled yet")
    plugin_root = _stage_plugin_root(tmp_path, with_binary=True)
    ws = tmp_path / "ws"
    (ws / "docs" / "tdq").mkdir(parents=True)
    (ws / "docs" / "tdq" / "state.json").write_text(
        json.dumps({"schema_version": 6, "active_request": "req1", "lane": "full", "phase": "implement"}),
        encoding="utf-8",
    )

    # TDQ-protected Bash command blocked natively in Rust and in Python fallback via P0 breaker
    (ws / "docs" / "tdq" / "state.json").write_text(
        json.dumps({
            "schema_version": 6,
            "active_request": "req1",
            "lane": "full",
            "phase": "implement",
            "p0_runtime": {"breaker": {"open": True, "reason": "test-block"}},
        }),
        encoding="utf-8",
    )
    payload = {
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": "echo hello"},
        "cwd": str(ws),
        "session_id": "s_claude_test",
    }
    res_rust = _run_launcher(
        plugin_root,
        ["--event", "PreToolUse", "--fallback", "bash_gate.py,search_gate.py"],
        payload,
        env_extra={"TDQ_LOG": "0"},
    )
    assert res_rust.returncode == 0
    assert res_rust.stderr == ""
    out_rust = json.loads(res_rust.stdout)
    assert out_rust["hookSpecificOutput"]["permissionDecision"] == "deny"

    # TDQ_HOOK_ENGINE=python forces exact Python fallback (bash_gate returns exit 2 / deny)
    res_py = _run_launcher(
        plugin_root,
        ["--event", "PreToolUse", "--fallback", "bash_gate.py,search_gate.py"],
        payload,
        env_extra={"TDQ_HOOK_ENGINE": "python", "TDQ_LOG": "1"},
    )
    assert res_py.returncode != 0 or '"deny"' in res_py.stdout
    assert "tdq_claude_hook_launcher:" in res_py.stderr


def test_launcher_falls_back_when_binary_missing_or_delegates_20(tmp_path: Path):
    # No binary staged -> falls back cleanly to Python on Read
    plugin_no_bin = _stage_plugin_root(tmp_path, with_binary=False)
    ws = tmp_path / "ws2"
    ws.mkdir()
    sample = ws / "hello.txt"
    sample.write_text("hi\n", encoding="utf-8")
    read_payload = {
        "hook_event_name": "PreToolUse",
        "tool_name": "Read",
        "tool_input": {"file_path": str(sample)},
        "cwd": str(ws),
        "session_id": "s_read_fallback",
    }
    res_no_bin = _run_launcher(
        plugin_no_bin,
        ["--event", "PreToolUse", "--fallback", "read_gate.py"],
        read_payload,
        env_extra={"TDQ_LOG": "0"},
    )
    assert res_no_bin.returncode == 0

    # Cold event with binary staged returns exit 20 internally and runs Python fallback
    if _find_rust_bin() is not None:
        plugin_with_bin = _stage_plugin_root(tmp_path / "b", with_binary=True)
        res_cold = _run_launcher(
            plugin_with_bin,
            ["--event", "SubagentStop", "--fallback", "subagent_stop.py", "--fallback-args", "--event SubagentStop"],
            {"hook_event_name": "SubagentStop", "cwd": str(ws), "session_id": "s_sub"},
            env_extra={"TDQ_LOG": "1"},
        )
        assert res_cold.returncode == 0
        assert "delegated event=SubagentStop" in res_cold.stderr
