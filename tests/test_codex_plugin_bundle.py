#!/usr/bin/env python3
"""Codex CLI 0.179.0 manifest, TOML, marketplace, i18n, and hook smoke tests for `codex-plugin/`."""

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
CODEX_PLUGIN = REPO_ROOT / "codex-plugin"
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import caveman_config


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


def test_codex_manifests_marketplace_and_structure() -> None:
    """Both Codex manifests omit `agents`, marketplace points cleanly, and AGENTS.md <= 32 KiB."""
    required = (
        ".codex-plugin/plugin.json",
        "plugin.json",
        "hooks.json",
        ".mcp.json",
        "AGENTS.md",
        "config.toml.template",
        "tdq-config.json",
        "README.md",
        "scripts/tdq_hook_exec.mjs",
        "scripts/tdq_mcp_launcher.mjs",
        "scripts/tdq_setup_hosts.py",
    )
    for rel in required:
        assert (CODEX_PLUGIN / rel).is_file(), f"Missing codex-plugin/{rel}"

    m1 = json.loads((CODEX_PLUGIN / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
    m2 = json.loads((CODEX_PLUGIN / "plugin.json").read_text(encoding="utf-8"))
    assert m1 == m2
    assert m1["name"] == "tdq-workflow"
    assert "agents" not in m1, "RawPluginManifest rejects/ignores agents field in plugin.json"
    assert m1.get("hooks") == "./hooks.json"
    assert m1.get("mcpServers") == "./.mcp.json"
    assert m1.get("skills") == "./skills/"

    mkt_path = REPO_ROOT / ".agents" / "plugins" / "marketplace.json"
    assert mkt_path.is_file()
    mkt = json.loads(mkt_path.read_text(encoding="utf-8"))
    assert any(p.get("name") == "tdq-workflow" and p.get("source", {}).get("path") == "./codex-plugin" for p in mkt.get("plugins", []))

    agents_bytes = (CODEX_PLUGIN / "AGENTS.md").read_bytes()
    assert len(agents_bytes) <= 32768

    skills = sorted(p.name for p in (REPO_ROOT / "skills").iterdir() if p.is_dir())
    for skill in skills:
        assert (CODEX_PLUGIN / "skills" / skill / "SKILL.md").is_file()
        ref_src = REPO_ROOT / "skills" / skill / "references"
        if ref_src.is_dir():
            for ref in sorted(ref_src.rglob("*.md")):
                rel = ref.relative_to(REPO_ROOT / "skills")
                assert (CODEX_PLUGIN / "skills" / rel).read_bytes() == ref.read_bytes().replace(b"\r\n", b"\n")

    assert list(CODEX_PLUGIN.rglob("*.pyc")) == []
    for p in CODEX_PLUGIN.rglob("*"):
        if p.is_file() and p.suffix.lower() in {".py", ".mjs", ".json", ".md", ".toml"}:
            assert b"\r\n" not in p.read_bytes(), f"CRLF detected in {p}"


def test_codex_agents_toml_and_clean_config_template() -> None:
    """codex-agents/*.toml parse cleanly, reviewer locks sandbox_mode=read-only, and config.toml.template is clean."""
    expected_agents = ("tdq-explorer.toml", "tdq-implementer.toml", "tdq-qc-tester.toml", "tdq-reviewer.toml")
    for fname in expected_agents:
        fpath = CODEX_PLUGIN / "codex-agents" / fname
        assert fpath.is_file(), f"Missing {fpath}"
        text = fpath.read_text(encoding="utf-8")
        assert caveman_config.validate_toml_text(text) is True
        if fname == "tdq-reviewer.toml":
            assert 'sandbox_mode = "read-only"' in text

    tpl_text = (CODEX_PLUGIN / "config.toml.template").read_text(encoding="utf-8")
    assert caveman_config.validate_toml_text(tpl_text) is True
    assert "hooks = true" in tpl_text and "multi_agent_v2 = true" in tpl_text
    assert "codex_hooks" not in tpl_text
    for secret_frag in ("100" + ".67.", "100" + ".70.", "sk_" + "9router", "/Users/" + "tdq"):
        assert secret_frag not in tpl_text


def test_codex_cli_marketplace_add_and_plugin_install(tmp_path: Path) -> None:
    """Official `codex 0.179.0` CLI accepts marketplace add, lists --available, and installs tdq-workflow."""
    codex_cli = shutil.which("codex")
    if not codex_cli:
        pytest.skip("codex CLI not installed on test host")
    codex_home = tmp_path / "codex-home"
    codex_home.mkdir()
    env = dict(os.environ, CODEX_HOME=str(codex_home), TDQ_LOG="0")

    mkt_res = subprocess.run(
        [codex_cli, "plugin", "marketplace", "add", str(REPO_ROOT)],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert mkt_res.returncode == 0, f"marketplace add failed:\n{mkt_res.stdout}\n{mkt_res.stderr}"

    avail = subprocess.run(
        [codex_cli, "plugin", "list", "--available", "--json"],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert avail.returncode == 0, avail.stderr
    avail_json = json.loads(avail.stdout)
    assert any(p.get("name") == "tdq-workflow" for p in avail_json.get("available", []))

    add_res = subprocess.run(
        [codex_cli, "plugin", "add", "tdq-workflow@tdq-workflow-local"],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert add_res.returncode == 0, f"plugin add failed:\n{add_res.stdout}\n{add_res.stderr}"

    listed = json.loads(
        subprocess.run(
            [codex_cli, "plugin", "list", "--json"],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        ).stdout
    )
    assert any(p.get("name") == "tdq-workflow" and p.get("installed") is True for p in listed.get("installed", []))


def test_codex_hook_exec_smoke_apply_patch_and_session_start(tmp_path: Path) -> None:
    """`node tdq_hook_exec.mjs --host codex` emits valid Codex 0.179.0 wire JSON across PreToolUse & SessionStart."""
    plugin_root = tmp_path / "codex-plugin"
    (plugin_root / "scripts").mkdir(parents=True)
    (plugin_root / "bin").mkdir(parents=True)
    shutil.copy2(CODEX_PLUGIN / "scripts" / "tdq_hook_exec.mjs", plugin_root / "scripts" / "tdq_hook_exec.mjs")
    native_dst = plugin_root / "bin" / _native_bin_name()
    shutil.copy2(_compiled_tdq_dispatch(), native_dst)
    if os.name != "nt":
        native_dst.chmod(0o755)

    proj = tmp_path / "proj"
    (proj / "docs" / "tdq").mkdir(parents=True)
    (proj / "docs" / "tdq" / "state.json").write_text('{"schema_version": 6}\n', encoding="utf-8")
    (proj / "hello.txt").write_text("hi\n", encoding="utf-8")

    env = dict(os.environ, TDQ_LOG="0", PLUGIN_ROOT=str(plugin_root), TDQ_HOST="codex")
    runner = ["node", str(plugin_root / "scripts" / "tdq_hook_exec.mjs"), "--host", "codex"]

    # 1. apply_patch targeting docs/tdq/state.json MUST deny cleanly
    deny_payload = json.dumps({
        "tool_name": "apply_patch",
        "tool_input": {"patch": "*** Begin Patch\n*** Update File: docs/tdq/state.json\n@@\n+x\n*** End Patch"},
        "cwd": str(proj),
    })
    deny_proc = subprocess.run(
        [*runner, "--event", "PreToolUse", "--profile", "guided", "--edit-guard"],
        input=deny_payload,
        cwd=str(proj),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert deny_proc.stderr == ""
    deny_out = json.loads(deny_proc.stdout)
    assert deny_out["hookSpecificOutput"]["permissionDecision"] == "deny"

    # 2. Pure allow on apply_patch omits "permissionDecision": "allow" (forbidden without updatedInput)
    allow_payload = json.dumps({
        "tool_name": "apply_patch",
        "tool_input": {"patch": "*** Begin Patch\n*** Update File: hello.txt\n@@\n-hi\n+hello\n*** End Patch"},
        "cwd": str(proj),
    })
    allow_proc = subprocess.run(
        [*runner, "--event", "PreToolUse", "--profile", "guided", "--edit-guard"],
        input=allow_payload,
        cwd=str(proj),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert allow_proc.stderr == ""
    allow_out = json.loads(allow_proc.stdout)
    assert allow_out.get("hookSpecificOutput", {}).get("permissionDecision") != "allow"

    # 3. SessionStart emits Codex SessionStart wire output cleanly
    ss_proc = subprocess.run(
        [*runner, "--event", "SessionStart", "--silent-on-idle"],
        input=json.dumps({"cwd": str(proj)}),
        cwd=str(proj),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert ss_proc.returncode == 0
    assert ss_proc.stderr == ""
    ss_out = json.loads(ss_proc.stdout)
    assert ss_out == {} or ss_out.get("hookSpecificOutput", {}).get("hookEventName") == "SessionStart"


def test_codex_plugin_i18n_clean() -> None:
    """codex-plugin/skills/ passes i18n_check.py with 0 findings."""
    proc = subprocess.run(
        [sys.executable, "-B", str(REPO_ROOT / "scripts" / "i18n_check.py"), str(CODEX_PLUGIN / "skills")],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"i18n failed:\n{proc.stdout}\n{proc.stderr}"
