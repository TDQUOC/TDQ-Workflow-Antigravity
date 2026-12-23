#!/usr/bin/env python3
"""Strict validation, security frontmatter, script parity, and hook smoke tests for `claude-plugin/`."""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
CLAUDE_PLUGIN = REPO_ROOT / "claude-plugin"


def _native_bin_name() -> str:
    sys_name = platform.system().lower()
    machine = platform.machine().lower()
    if sys_name.startswith("win"):
        return "tdq-dispatch.exe"
    if sys_name == "darwin":
        return "tdq-dispatch-darwin-arm64" if machine in ("arm64", "aarch64") else "tdq-dispatch-darwin-x64"
    return "tdq-dispatch-linux-x86_64"


def _compiled_tdq_dispatch() -> Path:
    exe = "tdq-dispatch.exe" if os.name == "nt" else "tdq-dispatch"
    candidates = [
        REPO_ROOT / "hooks" / "rust" / "tdq-dispatch" / "target" / profile / exe
        for profile in ("debug", "release")
    ]
    existing = [p for p in candidates if p.is_file()]
    if existing:
        return max(existing, key=lambda p: p.stat().st_mtime)
    subprocess.run(
        ["cargo", "build", "--manifest-path", str(REPO_ROOT / "hooks" / "rust" / "tdq-dispatch" / "Cargo.toml"), "--locked"],
        cwd=str(REPO_ROOT),
        check=True,
        capture_output=True,
        text=True,
    )
    cand = REPO_ROOT / "hooks" / "rust" / "tdq-dispatch" / "target" / "debug" / exe
    assert cand.is_file(), f"Missing built tdq-dispatch binary at {cand}"
    return cand


def test_claude_plugin_validate_strict_passes() -> None:
    """Official `claude plugin validate --strict --json` succeeds with 0 errors and 0 warnings."""
    claude_cli = shutil.which("claude")
    if not claude_cli:
        pytest.skip("claude CLI not installed on test host")
    proc = subprocess.run(
        [claude_cli, "plugin", "validate", "--strict", "--json", str(CLAUDE_PLUGIN)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"validate failed:\nstdout={proc.stdout}\nstderr={proc.stderr}"
    payload = json.loads(proc.stdout)
    assert payload["success"] is True
    assert payload["manifest"]["errors"] == []
    assert payload["manifest"]["warnings"] == []
    for entry in payload.get("contents", []):
        assert entry.get("errors", []) == [], entry
        assert entry.get("warnings", []) == [], entry


def test_claude_plugin_structure_and_untouched_references() -> None:
    """Required bundle files exist, references/ match root LF bytes, and no root CLAUDE.md/CRLF/.pyc exist."""
    required = (
        ".claude-plugin/plugin.json",
        "hooks/hooks.json",
        ".mcp.json",
        "tdq-config.json",
        "README.md",
        "scripts/tdq_hook_exec.mjs",
        "scripts/tdq_mcp_launcher.mjs",
        "scripts/tdq_setup_hosts.py",
    )
    for rel in required:
        assert (CLAUDE_PLUGIN / rel).is_file(), f"Missing {rel}"
    assert not (CLAUDE_PLUGIN / "CLAUDE.md").exists(), "Plugin-root CLAUDE.md causes Claude strict warning"

    skills = sorted(p.name for p in (REPO_ROOT / "skills").iterdir() if p.is_dir())
    assert len(skills) == 5
    for skill in skills:
        assert (CLAUDE_PLUGIN / "skills" / skill / "SKILL.md").is_file()
        ref_src = REPO_ROOT / "skills" / skill / "references"
        if ref_src.is_dir():
            for ref in sorted(ref_src.rglob("*.md")):
                rel = ref.relative_to(REPO_ROOT / "skills")
                dst_ref = CLAUDE_PLUGIN / "skills" / rel
                assert dst_ref.is_file(), f"Missing reference {rel}"
                assert dst_ref.read_bytes() == ref.read_bytes().replace(b"\r\n", b"\n")

    assert list(CLAUDE_PLUGIN.rglob("*.pyc")) == []
    for p in CLAUDE_PLUGIN.rglob("*"):
        if p.is_file() and p.suffix.lower() in {".py", ".mjs", ".json", ".md"}:
            assert b"\r\n" not in p.read_bytes(), f"CRLF detected in {p}"


def test_claude_reviewer_agent_strictly_read_only_and_hooks_mcp_valid() -> None:
    """tdq-reviewer.md enforces Read/Grep/Glob + disallowedTools + plan mode with 0 AGY tools."""
    reviewer = (CLAUDE_PLUGIN / "agents" / "tdq-reviewer.md").read_text(encoding="utf-8")
    assert "permissionMode: plan" in reviewer
    assert "disallowedTools: Edit, Write, MultiEdit, Bash, NotebookEdit" in reviewer
    for forbidden in ("read_file", "edit_file", "write_file", "run_command"):
        assert forbidden not in reviewer

    hooks = json.loads((CLAUDE_PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    assert set(hooks["hooks"].keys()) == {"SessionStart", "PreToolUse", "Stop"}
    raw_hooks = json.dumps(hooks)
    assert "${CLAUDE_PLUGIN_ROOT}/scripts/tdq_hook_exec.mjs" in raw_hooks
    assert "--host claude" in raw_hooks

    mcp = json.loads((CLAUDE_PLUGIN / ".mcp.json").read_text(encoding="utf-8"))
    assert set(mcp["mcpServers"].keys()) == {"lsp", "chrome-devtools", "tavily-primary"}
    assert "${CLAUDE_PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs" in json.dumps(mcp)


def test_claude_hook_exec_smoke_blocks_state_mutation(tmp_path: Path) -> None:
    """`node tdq_hook_exec.mjs --host claude` denies direct edits to state.json and STATE.md via Edit/MultiEdit."""
    plugin_root = tmp_path / "claude-plugin"
    (plugin_root / "scripts").mkdir(parents=True)
    (plugin_root / "bin").mkdir(parents=True)
    shutil.copy2(CLAUDE_PLUGIN / "scripts" / "tdq_hook_exec.mjs", plugin_root / "scripts" / "tdq_hook_exec.mjs")
    native_dst = plugin_root / "bin" / _native_bin_name()
    shutil.copy2(_compiled_tdq_dispatch(), native_dst)
    if os.name != "nt":
        native_dst.chmod(0o755)

    proj = tmp_path / "proj"
    (proj / "docs" / "tdq").mkdir(parents=True)
    (proj / "docs" / "tdq" / "state.json").write_text('{"schema_version": 6}\n', encoding="utf-8")

    env = dict(os.environ, TDQ_LOG="0", CLAUDE_PLUGIN_ROOT=str(plugin_root), TDQ_HOST="claude")
    for tool_name, path_val in (("Edit", "docs/tdq/state.json"), ("MultiEdit", "docs/tdq/STATE.md")):
        payload = json.dumps(
            {"tool_name": tool_name, "tool_input": {"file_path": str(proj / path_val)}, "cwd": str(proj)}
        )
        proc = subprocess.run(
            ["node", str(plugin_root / "scripts" / "tdq_hook_exec.mjs"), "--host", "claude", "--event", "PreToolUse", "--profile", "guided", "--edit-guard"],
            input=payload,
            cwd=str(proj),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        assert proc.stderr == ""
        out = json.loads(proc.stdout)
        assert out["hookSpecificOutput"]["permissionDecision"] == "deny", (tool_name, out)


def test_claude_plugin_i18n_clean() -> None:
    """claude-plugin/skills/ and claude-plugin/agents/ pass i18n_check.py with 0 findings."""
    proc = subprocess.run(
        [
            sys.executable,
            "-B",
            str(REPO_ROOT / "scripts" / "i18n_check.py"),
            str(CLAUDE_PLUGIN / "skills"),
            str(CLAUDE_PLUGIN / "agents"),
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"i18n failed:\n{proc.stdout}\n{proc.stderr}"

    lint_proc = subprocess.run(
        [sys.executable, "-B", str(REPO_ROOT / "scripts" / "doc_lint.py"), str(CLAUDE_PLUGIN / "skills")],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert lint_proc.returncode == 0, f"doc_lint failed:\n{lint_proc.stdout}\n{lint_proc.stderr}"
