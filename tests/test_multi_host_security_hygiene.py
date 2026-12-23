#!/usr/bin/env python3
"""Security, TDQ_LOG=0 silence, dry-run immutability, .bak rollback, and repo hygiene tests (T6.1)."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import tdq_setup_hosts


def _native_bin_path(plugin_dir: Path) -> Path:
    sys_name = platform.system().lower()
    machine = platform.machine().lower()
    if sys_name.startswith("win"):
        name = "tdq-dispatch.exe"
    elif sys_name == "darwin":
        name = "tdq-dispatch-darwin-arm64" if machine in ("arm64", "aarch64") else "tdq-dispatch-darwin-x64"
    else:
        name = "tdq-dispatch-linux-x86_64"
    return plugin_dir / "bin" / name


def _tree_sha_snapshot(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            out[p.relative_to(root).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def test_tdq_log_zero_emits_zero_stderr_across_rust_node_python(tmp_path: Path) -> None:
    """Rust, Node, and Python multi-host entrypoints emit 0 bytes on stderr when TDQ_LOG=0."""
    env = dict(os.environ, TDQ_LOG="0", PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")

    # 1. Rust binary
    rust_bin = _native_bin_path(REPO_ROOT / "claude-plugin")
    p_rust = subprocess.run(
        [str(rust_bin), "--host", "codex", "--event", "SessionStart", "--silent-on-idle"],
        input=json.dumps({"cwd": str(tmp_path)}),
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    assert p_rust.stderr == "", f"Rust stderr not silent: {p_rust.stderr!r}"

    # 2. Node hook executor & MCP launcher (caveman wrapper -> immediate node exit 0)
    p_hook = subprocess.run(
        ["node", str(REPO_ROOT / "codex-plugin" / "scripts" / "tdq_hook_exec.mjs"), "--host", "codex", "--event", "Stop", "--deep-only"],
        input=json.dumps({"cwd": str(tmp_path)}),
        cwd=str(REPO_ROOT),
        env=dict(env, PLUGIN_ROOT=str(REPO_ROOT / "codex-plugin")),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    assert p_hook.stderr == "", f"tdq_hook_exec.mjs stderr not silent: {p_hook.stderr!r}"

    p_mcp = subprocess.run(
        ["node", str(REPO_ROOT / "claude-plugin" / "scripts" / "tdq_mcp_launcher.mjs"), "caveman", "--", "node", "-e", "process.exit(0)"],
        input="",
        cwd=str(REPO_ROOT),
        env=dict(env, CLAUDE_PLUGIN_ROOT=str(REPO_ROOT / "claude-plugin")),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert p_mcp.stderr == "", f"tdq_mcp_launcher.mjs stderr not silent: {p_mcp.stderr!r}"

    # 3. Python multi-host CLI utilities
    for cmd in (
        [sys.executable, "-B", str(SCRIPTS_DIR / "sync_plugin_scripts.py"), "--check"],
        [sys.executable, "-B", str(SCRIPTS_DIR / "tdq_setup.py"), "--host", "all", "--dry-run", "--scan-json"],
    ):
        proc = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True, encoding="utf-8", check=True)
        assert proc.stderr == "", f"{cmd[1]} stderr not silent: {proc.stderr!r}"


def test_dry_run_zero_mutations_and_bak_rollback_on_failure(tmp_path: Path) -> None:
    """--dry-run leaves disk hashes untouched; mid-install failure rolls back original configs."""
    fake_home = tmp_path / "home"
    proj = tmp_path / "proj"
    proj.mkdir()
    (fake_home / ".claude").mkdir(parents=True)
    (fake_home / ".codex").mkdir(parents=True)

    orig_claude = '{\n  "mcpServers": {"user_custom": {"command": "echo"}}\n}\n'
    orig_toml = '# user comment\nmodel = "gpt-example"\n'
    (fake_home / ".claude.json").write_text(orig_claude, encoding="utf-8")
    (fake_home / ".claude" / "settings.json").write_text('{"env": {"FOO": "1"}}\n', encoding="utf-8")
    (fake_home / ".codex" / "config.toml").write_text(orig_toml, encoding="utf-8")

    before = _tree_sha_snapshot(fake_home)
    dry_res = tdq_setup_hosts.apply_multi_host_setup(
        host="all", project=str(proj), home=fake_home, repo_root=REPO_ROOT, dry_run=True
    )
    assert dry_res["ok"] is True
    assert _tree_sha_snapshot(fake_home) == before

    # Simulate failure during Codex add-on step -> rollback MUST restore original config.toml verbatim
    with mock.patch.object(tdq_setup_hosts, "_apply_addons", side_effect=RuntimeError("simulated smoke fail")):
        with pytest.raises(RuntimeError, match="simulated smoke fail"):
            tdq_setup_hosts.apply_host_setup(
                host="codex", project=str(proj), home=fake_home, repo_root=REPO_ROOT, dry_run=False, backup=True
            )

    assert (fake_home / ".codex" / "config.toml").read_text(encoding="utf-8") == orig_toml
    assert not (fake_home / ".codex" / "hooks.json").exists()


def test_zero_secrets_private_ips_or_personal_paths_in_shipped_and_request_files() -> None:
    """Distribution trees, scripts, tools, and active request docs contain 0 secrets, private IPs, or personal paths."""
    patterns = [
        re.compile("100" + r"\.67\."),
        re.compile("100" + r"\.70\."),
        re.compile("sk_" + "9router"),
        re.compile("/Users/" + "tdq"),
    ]
    roots = [
        REPO_ROOT / "claude-plugin",
        REPO_ROOT / "codex-plugin",
        REPO_ROOT / "plugins",
        REPO_ROOT / "scripts",
        REPO_ROOT / "tools",
        REPO_ROOT / ".agents",
        REPO_ROOT / "install.py",
    ]
    for sub in ("brief", "research", "spec", "plan", "qc", "reports"):
        folder = REPO_ROOT / "docs" / "tdq" / sub
        if folder.is_dir():
            roots.extend(sorted(folder.glob("*2026-12-19-2212*")))

    hits: list[str] = []
    text_exts = {".py", ".mjs", ".js", ".json", ".sh", ".ps1", ".md", ".toml", ".svg"}
    for target in roots:
        paths = [target] if target.is_file() else sorted(target.rglob("*"))
        for p in paths:
            if not p.is_file() or p.suffix.lower() not in text_exts:
                continue
            if any(part in ("bin", "prebuilt", "__pycache__") for part in p.parts):
                continue
            txt = p.read_text(encoding="utf-8", errors="ignore")
            for pat in patterns:
                if pat.search(txt):
                    hits.append(f"{p.relative_to(REPO_ROOT).as_posix()}: {pat.pattern}")
    assert hits == [], f"Sensitive pattern leaks found: {hits}"


def test_zero_pyc_in_plugins_and_legacy_dirs_preserved() -> None:
    """All 3 plugins stay free of `.pyc`/`__pycache__` and legacy compatibility dirs stay intact."""
    for pdir in (
        REPO_ROOT / "plugins" / "tdq-workflow-agy",
        REPO_ROOT / "claude-plugin",
        REPO_ROOT / "codex-plugin",
    ):
        assert list(pdir.rglob("*.pyc")) == [], f"Found .pyc under {pdir}"
        assert [d for d in pdir.rglob("__pycache__") if d.is_dir()] == [], f"Found __pycache__ under {pdir}"

    assert (REPO_ROOT / "claude-export").is_dir()
    assert (REPO_ROOT / "portable_src").is_dir()
    assert (REPO_ROOT / ".claude" / "settings.json").is_file()
