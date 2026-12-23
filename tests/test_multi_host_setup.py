#!/usr/bin/env python3
"""RED->GREEN TDD tests for T4.1: Multi-host tdq-setup & install.py (--host, dry-run, rollback)."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
for path in (str(REPO_ROOT), str(SCRIPTS_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

from tests.test_multi_host_addons import _cognitive_stmts, _cyclomatic  # noqa: E402


def _tree_sha_digest(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not root.exists():
        return out
    for fp in sorted(root.rglob("*")):
        if fp.is_symlink():
            out[str(fp.relative_to(root))] = f"LINK:{os.readlink(fp)}"
        elif fp.is_file():
            out[str(fp.relative_to(root))] = hashlib.sha256(fp.read_bytes()).hexdigest()
    return out


def _make_fake_dispatch_bin(bundle_dir: Path, name: str, version: str = "2.10.0") -> Path:
    bin_dir = bundle_dir / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    target = bin_dir / name
    if sys.platform == "win32":
        target.write_bytes(b"MZstub")
        return target
    py = sys.executable
    target.write_text(
        f"#!{py}\n"
        "import json, sys\n"
        "if '--version' in sys.argv:\n"
        f"    print('tdq-dispatch {version}')\n"
        "    raise SystemExit(0)\n"
        "print(json.dumps({'continue': True}))\n",
        encoding="utf-8",
    )
    os.chmod(target, 0o755)
    return target


def _host_bin_name() -> str:
    if sys.platform == "win32":
        return "tdq-dispatch.exe"
    if sys.platform == "darwin":
        mach = os.uname().machine.lower()
        return "tdq-dispatch-darwin-arm64" if mach in ("arm64", "aarch64") else "tdq-dispatch-darwin-x64"
    return "tdq-dispatch-linux-x86_64"


def _create_fake_repo_bundles(base: Path) -> Path:
    repo = base / "repo"
    bname = _host_bin_name()

    # Fake claude-plugin source
    c_src = repo / "claude-plugin"
    (c_src / ".claude-plugin").mkdir(parents=True)
    (c_src / "hooks").mkdir(parents=True)
    (c_src / "scripts").mkdir(parents=True)
    (c_src / "skills" / "tdq-setup").mkdir(parents=True)
    (c_src / "agents").mkdir(parents=True)
    (c_src / ".claude-plugin" / "plugin.json").write_text(
        json.dumps({"name": "tdq-workflow-claude", "version": "2.10.0"}), encoding="utf-8"
    )
    (c_src / "hooks" / "hooks.json").write_text(
        json.dumps({"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "node \"${CLAUDE_PLUGIN_ROOT}/scripts/tdq_hook_exec.mjs\" --host claude --event SessionStart"}]}]}}),
        encoding="utf-8",
    )
    (c_src / "scripts" / "tdq_mcp_launcher.mjs").write_text("// launcher\n", encoding="utf-8")
    (c_src / "scripts" / "tdq_hook_exec.mjs").write_text("// hook exec\n", encoding="utf-8")
    (c_src / "skills" / "tdq-setup" / "SKILL.md").write_text("# Setup\n", encoding="utf-8")
    (c_src / "agents" / "tdq-reviewer.md").write_text("# Reviewer\n", encoding="utf-8")
    _make_fake_dispatch_bin(c_src, bname)

    # Fake codex-plugin source
    x_src = repo / "codex-plugin"
    (x_src / ".codex-plugin").mkdir(parents=True)
    (x_src / "codex-agents").mkdir(parents=True)
    (x_src / "scripts").mkdir(parents=True)
    (x_src / "skills" / "tdq-setup").mkdir(parents=True)
    manifest = {"name": "tdq-workflow-codex", "version": "2.10.0", "description": "Codex TDQ"}
    (x_src / ".codex-plugin" / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")
    (x_src / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")
    (x_src / "hooks.json").write_text(
        json.dumps({"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "node \"${CODEX_PLUGIN_ROOT}/scripts/tdq_hook_exec.mjs\" --host codex --event SessionStart"}]}]}}),
        encoding="utf-8",
    )
    (x_src / "AGENTS.md").write_text("# Codex TDQ\n", encoding="utf-8")
    (x_src / "codex-agents" / "tdq-reviewer.toml").write_text(
        'name = "tdq-reviewer"\nsandbox_mode = "read-only"\ndeveloper_instructions = "Review read-only."\n',
        encoding="utf-8",
    )
    (x_src / "codex-agents" / "tdq-implementer.toml").write_text(
        'name = "tdq-implementer"\nsandbox_mode = "workspace-write"\ndeveloper_instructions = "Implement tasks."\n',
        encoding="utf-8",
    )
    (x_src / "scripts" / "tdq_mcp_launcher.mjs").write_text("// launcher\n", encoding="utf-8")
    (x_src / "scripts" / "tdq_hook_exec.mjs").write_text("// hook exec\n", encoding="utf-8")
    (x_src / "skills" / "tdq-setup" / "SKILL.md").write_text("# Setup\n", encoding="utf-8")
    _make_fake_dispatch_bin(x_src, bname)

    return repo


def test_tdq_setup_hosts_resolution_and_unhijacked_is_antigravity_host(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Explicit --host claude|codex|all is NEVER hijacked by is_antigravity_host()."""
    import tdq_setup
    import tdq_setup_hosts

    # Even with Antigravity footprint and TDQ_HOST=antigravity, explicit --host wins
    (tmp_path / ".gemini" / "config").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("TDQ_HOST", "antigravity")

    assert tdq_setup_hosts.resolve_target_hosts("claude", home=tmp_path) == ["claude"]
    assert tdq_setup_hosts.resolve_target_hosts("codex", home=tmp_path) == ["codex"]
    assert tdq_setup_hosts.resolve_target_hosts("all", home=tmp_path) == ["antigravity", "claude", "codex"]
    assert tdq_setup_hosts.resolve_target_hosts("auto", home=tmp_path) == ["antigravity"]

    monkeypatch.setenv("TDQ_HOST", "codex")
    assert tdq_setup.is_antigravity_host() is False

    monkeypatch.setenv("TDQ_HOST", "claude")
    assert tdq_setup.is_antigravity_host() is False


def test_dry_run_scan_json_and_zero_stderr_for_claude_and_codex(tmp_path: Path) -> None:
    """--scan-json and --dry-run produce 0 disk mutations and 0 B stderr with TDQ_LOG=0."""
    home = tmp_path / "home"
    proj = tmp_path / "proj"
    home.mkdir()
    proj.mkdir()
    (home / ".gemini" / "config").mkdir(parents=True)
    (home / ".gemini" / "config" / "mcp_config.json").write_text('{"mcpServers":{}}\n', encoding="utf-8")
    (home / ".claude.json").write_text('{"numStartups": 7}\n', encoding="utf-8")
    (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text('# untouched\nmodel = "gpt-5.4"\n', encoding="utf-8")

    before = _tree_sha_digest(home)
    env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home), "TDQ_LOG": "0", "TDQ_PROJECT_DIR": str(proj)}
    env.pop("CODEX_HOME", None)

    for cmd in (
        [sys.executable, "-B", str(SCRIPTS_DIR / "tdq_setup.py"), "--host", "all", "--scan-json"],
        [sys.executable, "-B", str(SCRIPTS_DIR / "tdq_setup.py"), "--host", "claude", "--apply-manifest", "--dry-run", "--json"],
        [sys.executable, "-B", str(SCRIPTS_DIR / "tdq_setup.py"), "--host", "codex", "--apply-manifest", "--dry-run", "--json"],
        [sys.executable, "-B", str(REPO_ROOT / "install.py"), "--host", "all", "--dry-run"],
    ):
        proc = subprocess.run(cmd, cwd=str(proj), capture_output=True, text=True, encoding="utf-8", env=env, check=False)
        assert proc.returncode == 0, f"failed {cmd}: {proc.stderr}\n{proc.stdout}"
        assert proc.stderr == "", f"unexpected stderr for {cmd}: {proc.stderr!r}"
        assert _tree_sha_digest(home) == before


def test_apply_claude_isolated_writes_absolute_bin_preserves_agy_and_tdq_symlink(tmp_path: Path) -> None:
    """--host claude installs claude-plugin, writes abs bin hooks, keeps ~/.gemini and ~/.local/bin/tdq intact."""
    import tdq_setup_hosts

    home = tmp_path / "home"
    proj = tmp_path / "proj"
    proj.mkdir()
    repo = _create_fake_repo_bundles(tmp_path)

    # Existing Antigravity config + existing ~/.local/bin/tdq symlink MUST stay untouched!
    agy_mcp = home / ".gemini" / "config" / "mcp_config.json"
    agy_mcp.parent.mkdir(parents=True)
    agy_mcp.write_text('{"sentinel": "keep-agy"}\n', encoding="utf-8")

    local_bin = home / ".local" / "bin"
    local_bin.mkdir(parents=True)
    existing_target = tmp_path / "existing-tdq-bin"
    existing_target.write_text("existing-tdq", encoding="utf-8")
    tdq_link = local_bin / ("tdq.exe" if sys.platform == "win32" else "tdq")
    if hasattr(os, "symlink") and sys.platform != "win32":
        tdq_link.symlink_to(existing_target)
    else:
        tdq_link.write_text("existing-tdq", encoding="utf-8")

    claude_json = home / ".claude.json"
    claude_json.write_text(json.dumps({"numStartups": 9, "mcpServers": {"userSrv": {"command": "echo"}}}), encoding="utf-8")
    settings_json = home / ".claude" / "settings.json"
    settings_json.parent.mkdir(parents=True)
    settings_json.write_text(json.dumps({"permissions": {"allow": ["Bash(git status)"]}}), encoding="utf-8")

    res = tdq_setup_hosts.apply_host_setup(
        host="claude", project=str(proj), home=home, repo_root=repo, dry_run=False, backup=True
    )
    assert res["ok"] is True
    assert res["host"] == "claude"

    # Backup files created with exact prior contents
    assert claude_json.with_name(".claude.json.truoc-tdq.bak").is_file()
    assert settings_json.with_name("settings.json.truoc-tdq.bak").is_file()

    # ~/.claude.json merged without clobbering existing data
    c_after = json.loads(claude_json.read_text(encoding="utf-8"))
    assert c_after["numStartups"] == 9
    assert c_after["mcpServers"]["userSrv"] == {"command": "echo"}
    assert "lsp" in c_after["mcpServers"]
    assert "tdq_mcp_launcher.mjs" in " ".join(c_after["mcpServers"]["lsp"]["args"])

    # ~/.claude/settings.json has resolved absolute native binary path (NOT ./bin/...)
    s_after = json.loads(settings_json.read_text(encoding="utf-8"))
    assert "Bash(git status)" in s_after["permissions"]["allow"]
    assert "mcp__lsp__*" in s_after["permissions"]["allow"]
    assert len(s_after["hooks"]["PreToolUse"]) == 3
    cmds = [g["hooks"][0]["command"] for g in s_after["hooks"]["PreToolUse"]]
    assert any("--profile guided --edit-guard" in c for c in cmds)
    assert any("--profile guided --shell-guard" in c for c in cmds)
    assert any("--profile guided --mcp-guard" in c for c in cmds)
    assert "SubagentStop" not in s_after["hooks"]
    assert "--silent-on-idle" in s_after["hooks"]["SessionStart"][0]["hooks"][0]["command"]
    assert "--deep-only" in s_after["hooks"]["Stop"][0]["hooks"][0]["command"]
    cmd_str = cmds[0]
    assert "./bin/" not in cmd_str and "bin\\tdq-dispatch" not in cmd_str
    abs_bin = Path(res["native_binary"])
    assert abs_bin.is_absolute()
    assert abs_bin.name == _host_bin_name()
    assert str(abs_bin) in cmd_str

    # Zero cross-host overwrite and preserved ~/.local/bin/tdq
    assert agy_mcp.read_text(encoding="utf-8") == '{"sentinel": "keep-agy"}\n'
    if hasattr(os, "symlink") and sys.platform != "win32":
        assert tdq_link.is_symlink() and os.readlink(tdq_link) == str(existing_target)


def test_apply_codex_isolated_updates_toml_agents_hooks_and_rolls_back_on_error(tmp_path: Path) -> None:
    """--host codex installs agents/*.toml, multi_agent_v2, hooks.json abs bin, and rolls back cleanly on failure."""
    import tdq_setup_hosts

    home = tmp_path / "home"
    proj = tmp_path / "proj"
    proj.mkdir()
    repo = _create_fake_repo_bundles(tmp_path)

    codex_dir = home / ".codex"
    codex_dir.mkdir(parents=True)
    orig_toml = (
        "# User codex settings\n"
        'model = "gpt-5.4"\n\n'
        "[model_providers.custom]\n"
        'base_url = "https://example.invalid/v1"\n'
    )
    codex_toml = codex_dir / "config.toml"
    codex_toml.write_text(orig_toml, encoding="utf-8")

    # Failure mid-flight MUST rollback codex/config.toml to exact orig_toml and delete created files
    with mock.patch.object(tdq_setup_hosts, "_install_codex_hooks_json", side_effect=OSError("disk full")):
        with pytest.raises(OSError):
            tdq_setup_hosts.apply_host_setup(
                host="codex", project=str(proj), home=home, repo_root=repo, dry_run=False, backup=True
            )
    assert codex_toml.read_text(encoding="utf-8") == orig_toml
    assert not (codex_dir / "agents" / "tdq-reviewer.toml").exists()

    # Successful apply
    res = tdq_setup_hosts.apply_host_setup(
        host="codex", project=str(proj), home=home, repo_root=repo, dry_run=False, backup=True
    )
    assert res["ok"] is True
    assert res["host"] == "codex"
    assert codex_toml.with_name("config.toml.truoc-tdq.bak").read_text(encoding="utf-8") == orig_toml

    updated_toml = codex_toml.read_text(encoding="utf-8")
    assert "# User codex settings" in updated_toml
    assert "[model_providers.custom]" in updated_toml
    assert "multi_agent_v2 = true" in updated_toml
    assert "[mcp_servers.lsp]" in updated_toml

    reviewer_toml = codex_dir / "agents" / "tdq-reviewer.toml"
    assert reviewer_toml.is_file()
    assert 'sandbox_mode = "read-only"' in reviewer_toml.read_text(encoding="utf-8")

    hooks_json = json.loads((codex_dir / "hooks.json").read_text(encoding="utf-8"))
    assert len(hooks_json["hooks"]["PreToolUse"]) == 3
    matchers = [g["matcher"] for g in hooks_json["hooks"]["PreToolUse"]]
    assert "*" not in matchers
    assert any("apply_patch" in m for m in matchers)
    assert any("shell" in m for m in matchers)
    cmd_str = hooks_json["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    assert "./bin/" not in cmd_str
    assert "--host codex" in cmd_str
    assert Path(res["native_binary"]).is_absolute()


def test_skills_tdq_setup_english_only_and_ast_hygiene() -> None:
    """skills/tdq-setup/SKILL.md passes i18n_check=0 and new setup modules pass AST limits."""
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPTS_DIR / "i18n_check.py"), str(REPO_ROOT / "skills" / "tdq-setup" / "SKILL.md")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "TDQ_LOG": "0"},
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr

    hosts_mod = SCRIPTS_DIR / "tdq_setup_hosts.py"
    assert hosts_mod.is_file()
    text = hosts_mod.read_text(encoding="utf-8")
    assert "/Users/tdq" not in text
    assert "100.67." not in text and "100.70." not in text and "sk_9router" not in text

    violations: list[str] = []
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            loc = (node.end_lineno or node.lineno) - node.lineno + 1
            cyc = _cyclomatic(node)
            cog = _cognitive_stmts(node.body, 0)
            if loc > 50 or cyc > 10 or cog > 15:
                violations.append(f"tdq_setup_hosts.py:{node.name}: loc={loc}, cyc={cyc}, cog={cog}")
    assert violations == []

    py39 = Path("/usr/bin/python3")
    if py39.is_file():
        comp = subprocess.run(
            [str(py39), "-B", "-m", "py_compile", str(hosts_mod), str(SCRIPTS_DIR / "tdq_setup.py"), str(REPO_ROOT / "install.py")],
            capture_output=True,
            text=True,
            check=False,
        )
        assert comp.returncode == 0, comp.stderr
        imp = subprocess.run(
            [str(py39), "-B", "-c", "import install; assert callable(install._run_multi_host_installer)"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        assert imp.returncode == 0, imp.stderr


def test_qc_round1_setup_guards_and_addons_order(tmp_path: Path) -> None:
    """QC regression: --check-rtk no-write, antigravity->apply_setup_manifest, addons order + enable_caveman."""
    import caveman_config
    import rtk_integration
    import tdq_devtool_mcp
    import tdq_setup
    import tdq_setup_hosts

    home = tmp_path / "home"
    proj = tmp_path / "proj"
    home.mkdir()
    proj.mkdir()
    (home / ".claude.json").write_text('{"mcpServers":{}}\n', encoding="utf-8")
    before = _tree_sha_digest(home)
    env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home), "TDQ_LOG": "0"}
    chk = subprocess.run(
        [sys.executable, "-B", str(SCRIPTS_DIR / "tdq_setup.py"), "--host", "claude", "--check-rtk", "--json"],
        cwd=str(proj), env=env, capture_output=True, text=True, check=False,
    )
    assert chk.returncode == 0, chk.stderr
    assert _tree_sha_digest(home) == before

    with mock.patch.object(tdq_setup, "apply_setup_manifest", return_value={"ok": True, "host": "antigravity"}) as m_agy:
        res_agy = tdq_setup_hosts.apply_host_setup("antigravity", project=str(proj), home=home, repo_root=REPO_ROOT, dry_run=False)
        assert res_agy["ok"] is True
        m_agy.assert_called_once()

    order: list[str] = []
    toml_path = home / ".codex" / "config.toml"
    toml_path.parent.mkdir(parents=True)
    toml_path.write_text('[features]\nhooks = true\n', encoding="utf-8")
    with (
        mock.patch.object(rtk_integration, "install_rtk_and_rg", return_value={"ok": True}),
        mock.patch.object(tdq_devtool_mcp, "sync_host_devtool_mcp", side_effect=lambda **kw: order.append("chrome") or {"ok": True}),
        mock.patch.object(caveman_config, "wrap_mcp_config", side_effect=lambda *a, **kw: order.append("wrap") or ["lsp"]),
        mock.patch.object(caveman_config, "enable_caveman", side_effect=lambda **kw: order.append("enable") or {"ok": True}),
    ):
        tdq_setup_hosts._apply_addons("codex", home, with_rtk=True, with_caveman=True, with_full_mcp=True, workspace_mode="all_drives")
    assert order == ["chrome", "wrap", "enable"]

    # Un-mocked real apply_host_setup(..., with_caveman=True, with_full_mcp=True) on claude & codex
    repo = _create_fake_repo_bundles(tmp_path / "live")
    live_home = tmp_path / "live_home"
    live_home.mkdir()
    with mock.patch.dict(os.environ, {"HOME": str(live_home), "USERPROFILE": str(live_home)}, clear=False):
        os.environ.pop("CODEX_HOME", None)
        res_c = tdq_setup_hosts.apply_host_setup(
            host="claude", project=str(proj), home=live_home, repo_root=repo, dry_run=False, backup=True,
            with_caveman=True, with_full_mcp=True,
        )
        res_x = tdq_setup_hosts.apply_host_setup(
            host="codex", project=str(proj), home=live_home, repo_root=repo, dry_run=False, backup=True,
            with_caveman=True, with_full_mcp=True,
        )
    assert res_c["ok"] is True and res_x["ok"] is True
    assert "chrome-devtools" in res_c["addons"]["caveman"]
    assert "chrome-devtools" in res_x["addons"]["caveman"]
    cav_cfg = json.loads((live_home / ".tdq" / "caveman.json").read_text(encoding="utf-8"))
    assert cav_cfg["enabled"] is True
