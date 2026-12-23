#!/usr/bin/env python3
"""Unit and integration tests for multi-host add-on adapters (T2.2)."""

from __future__ import annotations

import ast
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import caveman_config  # noqa: E402
import i18n_check  # noqa: E402
import rtk_integration  # noqa: E402
import tdq_devtool_mcp  # noqa: E402
import tdq_lsp  # noqa: E402
import tdq_rust_cli  # noqa: E402


SAMPLE_CODEX_TOML = """# User Codex configuration
model = "gpt-5.4"
model_provider = "custom_proxy"

[features]
multi_agent_v2 = true

[agents]
max_threads = 6

[model_providers.custom_proxy]
name = "custom_proxy"
base_url = "https://example.invalid/v1"

[projects."/tmp/demo-project"]
trust_level = "trusted"

[mcp_servers.lsp]
command = "agent-lsp"
args = ["python:pyright-langserver,--stdio"]

[mcp_servers.chrome-devtools]
command = "npx"
args = [
  "-y",
  "chrome-devtools-mcp@latest",
]
startup_timeout_sec = 25

[mcp_servers."tavily-primary"]
command = 'C:\\bin\\npx.cmd'
args = ["-y", "tavily-mcp@latest"]

[mcp_servers."tavily-primary".env]
TAVILY_API_KEY = "placeholder-key"
"""


def _parse_toml_if_supported(text: str) -> dict:
    if sys.version_info >= (3, 11):
        import tomllib

        return tomllib.loads(text)
    return {}


def _cyclomatic(fn_node: ast.AST) -> int:
    score = 1
    for node in ast.walk(fn_node):
        if node is not fn_node and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if isinstance(node, (ast.If, ast.IfExp, ast.While, ast.For, ast.AsyncFor, ast.ExceptHandler)):
            score += 1
        elif isinstance(node, ast.comprehension):
            score += len(node.ifs)
        elif isinstance(node, ast.BoolOp):
            score += max(0, len(node.values) - 1)
    return score


def _cognitive_expr(expr: ast.AST | None) -> int:
    if expr is None:
        return 0
    return sum(1 for node in ast.walk(expr) if isinstance(node, (ast.BoolOp, ast.IfExp)))


def _cognitive_stmts(stmts: list[ast.stmt], depth: int) -> int:
    total = 0
    for stmt in stmts:
        if isinstance(stmt, ast.If):
            total += 1 + depth + _cognitive_expr(stmt.test)
            total += _cognitive_stmts(stmt.body, depth + 1)
            orelse = stmt.orelse
            while len(orelse) == 1 and isinstance(orelse[0], ast.If):
                elif_node = orelse[0]
                total += 1 + _cognitive_expr(elif_node.test)
                total += _cognitive_stmts(elif_node.body, depth + 1)
                orelse = elif_node.orelse
            if orelse:
                total += 1 + _cognitive_stmts(orelse, depth + 1)
        elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
            total += 1 + depth + _cognitive_expr(getattr(stmt, "iter", getattr(stmt, "test", None)))
            total += _cognitive_stmts(stmt.body, depth + 1)
            if stmt.orelse:
                total += 1 + _cognitive_stmts(stmt.orelse, depth + 1)
        elif isinstance(stmt, ast.Try):
            total += _cognitive_stmts(stmt.body, depth)
            for handler in stmt.handlers:
                total += 1 + depth + _cognitive_stmts(handler.body, depth + 1)
            total += _cognitive_stmts(stmt.orelse, depth) + _cognitive_stmts(stmt.finalbody, depth)
        elif isinstance(stmt, ast.With):
            total += _cognitive_stmts(stmt.body, depth)
        else:
            for child in ast.iter_child_nodes(stmt):
                if isinstance(child, ast.expr):
                    total += _cognitive_expr(child)
    return total


# ---------------------------------------------------------------------------
# 1. caveman_config multi-host (Claude JSON + Codex TOML + AGY default)
# ---------------------------------------------------------------------------


def test_caveman_codex_toml_wrap_unwrap_backup_rollback_preserves_sections(
    tmp_path: Path,
) -> None:
    """Wrap/unwrap/restore Codex config.toml preserving comments and unrelated tables."""
    home = tmp_path / "home"
    codex_cfg = home / ".codex" / "config.toml"
    codex_cfg.parent.mkdir(parents=True)
    codex_cfg.write_text(SAMPLE_CODEX_TOML, encoding="utf-8")
    proxy = SCRIPTS_DIR / "tdq_mcp_shrink.py"

    wrapped = caveman_config.wrap_mcp_config(codex_cfg, proxy, home=str(home))
    assert wrapped == ["chrome-devtools", "tavily-primary"]

    bak_file = codex_cfg.with_name("config.toml.bak")
    assert bak_file.is_file()
    assert bak_file.read_text(encoding="utf-8") == SAMPLE_CODEX_TOML

    wrapped_text = codex_cfg.read_text(encoding="utf-8")
    assert "# User Codex configuration" in wrapped_text
    assert 'model = "gpt-5.4"' in wrapped_text
    assert "[features]" in wrapped_text
    assert "multi_agent_v2 = true" in wrapped_text
    assert "[agents]" in wrapped_text
    assert "[model_providers.custom_proxy]" in wrapped_text
    assert '[projects."/tmp/demo-project"]' in wrapped_text
    assert "startup_timeout_sec = 25" in wrapped_text

    parsed = _parse_toml_if_supported(wrapped_text)
    if parsed:
        assert parsed["features"]["multi_agent_v2"] is True
        assert parsed["model_providers"]["custom_proxy"]["base_url"] == "https://example.invalid/v1"
        cd = parsed["mcp_servers"]["chrome-devtools"]
        assert cd["command"] == sys.executable
        assert cd["args"] == ["-u", str(proxy), "--", "npx", "-y", "chrome-devtools-mcp@latest"]
        assert cd["env"]["PYTHONUTF8"] == "1"
        assert cd["env"]["PYTHONUNBUFFERED"] == "1"
        assert cd["startup_timeout_sec"] == 25
        tp = parsed["mcp_servers"]["tavily-primary"]
        assert tp["args"] == ["-u", str(proxy), "--", r"C:\bin\npx.cmd", "-y", "tavily-mcp@latest"]
        assert tp["env"]["TAVILY_API_KEY"] == "placeholder-key"
        assert tp["env"]["PYTHONUTF8"] == "1"
        assert parsed["mcp_servers"]["lsp"]["command"] == "agent-lsp"

    # Idempotent repeat wrap
    assert caveman_config.wrap_mcp_config(codex_cfg, proxy, home=str(home)) == []

    # Unwrap restores original command/args and removes empty chrome-devtools.env
    unwrapped = caveman_config.unwrap_mcp_config(codex_cfg)
    assert unwrapped == ["chrome-devtools", "tavily-primary"]
    unwrapped_text = codex_cfg.read_text(encoding="utf-8")
    parsed_after = _parse_toml_if_supported(unwrapped_text)
    if parsed_after:
        cd_after = parsed_after["mcp_servers"]["chrome-devtools"]
        assert cd_after["command"] == "npx"
        assert cd_after["args"] == ["-y", "chrome-devtools-mcp@latest"]
        assert "env" not in cd_after
        tp_after = parsed_after["mcp_servers"]["tavily-primary"]
        assert tp_after["command"] == r"C:\bin\npx.cmd"
        assert tp_after["env"] == {"TAVILY_API_KEY": "placeholder-key"}

    # Backup restore recovers exact original text
    assert caveman_config.restore_mcp_backup(codex_cfg, home=str(home)) is True
    assert codex_cfg.read_text(encoding="utf-8") == SAMPLE_CODEX_TOML


def test_caveman_cli_host_claude_and_codex_and_auto_agy_default(
    tmp_path: Path,
) -> None:
    """CLI --host claude/codex/auto updates right config targets with 0 B stderr under TDQ_LOG=0."""
    home = tmp_path / "home"
    proj = tmp_path / "proj"
    home.mkdir()
    proj.mkdir()

    claude_json = home / ".claude.json"
    proj_mcp = proj / ".mcp.json"
    claude_payload = {
        "numStartups": 3,
        "mcpServers": {
            "chrome-devtools": {"command": "npx", "args": ["-y", "chrome-devtools-mcp@latest"]},
            "lsp": {"command": "agent-lsp", "args": ["python:pyright-langserver,--stdio"]},
        },
    }
    proj_payload = {
        "mcpServers": {
            "tavily-primary": {"command": "npx", "args": ["-y", "tavily-mcp@latest"]},
        }
    }
    claude_json.write_text(json.dumps(claude_payload, indent=2), encoding="utf-8")
    proj_mcp.write_text(json.dumps(proj_payload, indent=2), encoding="utf-8")

    env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home), "TDQ_LOG": "0"}
    env.pop("TDQ_CAVEMAN_CONFIG", None)
    env.pop("TDQ_HOST", None)

    proc = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS_DIR / "caveman_config.py"),
            "--host",
            "claude",
            "--home",
            str(home),
            "--project-dir",
            str(proj),
            "--wrap",
            "--approve",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stderr == ""
    out = json.loads(proc.stdout)
    assert out["host"] == "claude"
    assert "chrome-devtools" in out["wrapped"]
    assert "tavily-primary" in out["wrapped"]

    c_after = json.loads(claude_json.read_text(encoding="utf-8"))
    assert c_after["numStartups"] == 3
    assert c_after["mcpServers"]["chrome-devtools"]["command"] == sys.executable
    assert c_after["mcpServers"]["lsp"]["command"] == "agent-lsp"
    p_after = json.loads(proj_mcp.read_text(encoding="utf-8"))
    assert p_after["mcpServers"]["tavily-primary"]["command"] == sys.executable

    # Probe claude reports wrapped servers
    probe_c = caveman_config.probe_caveman(home=str(home), host="claude", project_dir=proj)
    assert probe_c["host"] == "claude"
    assert set(probe_c["mcp_wrapped_servers"]) == {"chrome-devtools", "tavily-primary"}
    assert probe_c["active"] is True

    # Codex CLI wrap + unwrap
    codex_cfg = home / ".codex" / "config.toml"
    codex_cfg.parent.mkdir(parents=True)
    codex_cfg.write_text(SAMPLE_CODEX_TOML, encoding="utf-8")
    proc_cx = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS_DIR / "caveman_config.py"),
            "--host",
            "codex",
            "--home",
            str(home),
            "--wrap",
            "--approve",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=False,
    )
    assert proc_cx.returncode == 0, proc_cx.stderr
    assert proc_cx.stderr == ""
    probe_cx = caveman_config.probe_caveman(home=str(home), host="codex")
    assert probe_cx["host"] == "codex"
    assert set(probe_cx["mcp_wrapped_servers"]) == {"chrome-devtools", "tavily-primary"}

    # Auto default preserves Antigravity mcp_config.json when .gemini exists
    agy_home = tmp_path / "agy_home"
    agy_mcp = agy_home / ".gemini" / "config" / "mcp_config.json"
    agy_mcp.parent.mkdir(parents=True)
    agy_mcp.write_text(json.dumps(claude_payload, indent=2), encoding="utf-8")
    probe_agy = caveman_config.probe_caveman(home=str(agy_home))
    assert probe_agy["host"] == "antigravity"
    assert Path(probe_agy["mcp_config_path"]) == agy_mcp


# ---------------------------------------------------------------------------
# 2. tdq_devtool_mcp multi-host (Claude JSON + Codex TOML + AGY defaults)
# ---------------------------------------------------------------------------


def test_devtool_mcp_sync_claude_and_codex_toml_preserves_comments_and_backups(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """tdq_devtool_mcp supports host=claude and host=codex cleanly with .bak and dry_run."""
    monkeypatch.setenv("TDQ_KHONG_CHAM_MAY", "0")
    monkeypatch.setenv("TDQ_LOG", "0")
    monkeypatch.delenv("TDQ_HOST", raising=False)

    # Codex TOML sync
    codex_home = tmp_path / "codex_home"
    codex_toml = codex_home / ".codex" / "config.toml"
    codex_toml.parent.mkdir(parents=True)
    orig_toml = (
        "# Codex header comment\n"
        'model = "gpt-5.4"\n\n'
        "[features]\n"
        "multi_agent_v2 = true\n\n"
        "[model_providers.p1]\n"
        'base_url = "https://example.invalid/v1"\n'
    )
    codex_toml.write_text(orig_toml, encoding="utf-8")

    dry = tdq_devtool_mcp.sync_host_devtool_mcp(
        home=codex_home,
        host="codex",
        workspace_mode="scoped",
        extra_drives=["/tmp/ws"],
        dry_run=True,
    )
    assert dry["ok"] is True
    assert dry["written"] is False
    assert dry["changed"] is True
    assert codex_toml.read_text(encoding="utf-8") == orig_toml

    res = tdq_devtool_mcp.setup_devtool_mcp(
        home=codex_home,
        host="codex",
        workspace_mode="scoped",
        extra_drives=["/tmp/ws"],
    )
    assert res is True
    assert codex_toml.with_name("config.toml.bak").read_text(encoding="utf-8") == orig_toml
    updated_toml = codex_toml.read_text(encoding="utf-8")
    assert "# Codex header comment" in updated_toml
    assert "[features]" in updated_toml
    assert "[model_providers.p1]" in updated_toml
    assert "[mcp_servers.chrome-devtools]" in updated_toml
    parsed = _parse_toml_if_supported(updated_toml)
    if parsed:
        cd = parsed["mcp_servers"]["chrome-devtools"]
        assert cd["command"] == "npx"
        assert "--acceptInsecureCerts" in cd["args"]
        assert f"--userDataDir={codex_home / 'ChromeDevProfile'}" in cd["args"]
        assert parsed["features"]["multi_agent_v2"] is True

    with mock.patch.object(tdq_devtool_mcp, "get_chrome_executable", return_value=__file__), mock.patch.object(
        tdq_devtool_mcp, "is_port_open", return_value=False
    ):
        status = tdq_devtool_mcp.check_devtool_setup(home=codex_home, host="codex")
    assert status["host"] == "codex"
    assert status["mcp_registered"] is True
    assert status["permission_allowed"] is True
    assert status["all_ready"] is True

    # Corrupt TOML fails closed without overwriting
    codex_toml.write_text("[unclosed\n", encoding="utf-8")
    fail = tdq_devtool_mcp.sync_host_devtool_mcp(home=codex_home, host="codex")
    assert fail["ok"] is False
    assert fail["written"] is False
    assert codex_toml.read_text(encoding="utf-8") == "[unclosed\n"

    # Claude JSON sync preserves existing servers and permissions
    claude_home = tmp_path / "claude_home"
    claude_json = claude_home / ".claude.json"
    settings_json = claude_home / ".claude" / "settings.json"
    settings_json.parent.mkdir(parents=True)
    claude_json.write_text(json.dumps({"mcpServers": {"other": {"command": "echo"}}}), encoding="utf-8")
    settings_json.write_text(json.dumps({"permissions": {"allow": ["Bash"]}}), encoding="utf-8")

    ok_c = tdq_devtool_mcp.setup_devtool_mcp(home=claude_home, host="claude", workspace_mode="all_drives")
    assert ok_c is True
    c_data = json.loads(claude_json.read_text(encoding="utf-8"))
    assert c_data["mcpServers"]["other"] == {"command": "echo"}
    assert "chrome-devtools" in c_data["mcpServers"]
    assert "--acceptInsecureCerts" in c_data["mcpServers"]["chrome-devtools"]["args"]
    s_data = json.loads(settings_json.read_text(encoding="utf-8"))
    assert "Bash" in s_data["permissions"]["allow"]
    assert "mcp__chrome-devtools__*" in s_data["permissions"]["allow"]
    assert claude_json.with_name(".claude.json.bak").is_file()

    # CLI check under TDQ_LOG=0 produces 0 B stderr
    env = {**os.environ, "HOME": str(claude_home), "USERPROFILE": str(claude_home), "TDQ_LOG": "0"}
    cli_proc = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / "tdq_devtool_mcp.py"), "--host", "claude", "--home", str(claude_home)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=False,
    )
    assert cli_proc.returncode == 0, cli_proc.stderr
    assert cli_proc.stderr == ""
    assert json.loads(cli_proc.stdout)["mcp_registered"] is True


# ---------------------------------------------------------------------------
# 3. tdq_lsp multi-host & excludes
# ---------------------------------------------------------------------------


def test_tdq_lsp_excludes_claude_and_codex_plugin_mirrors_and_reads_codex_toml(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """tdq_lsp excludes claude-plugin/codex-plugin and inspects Codex TOML lsp/tdq-lsp."""
    assert "claude-plugin" in tdq_lsp.SKIP_REL_PREFIXES
    assert "codex-plugin" in tdq_lsp.SKIP_REL_PREFIXES

    proj = tmp_path / "proj"
    for rel in (
        "plugins/tdq-workflow-agy/scripts/p1.py",
        "plugins/tdq-workflow-agy/scripts/p2.py",
        "plugins/tdq-workflow-agy/scripts/p3.py",
        "claude-plugin/scripts/c1.py",
        "claude-plugin/scripts/c2.py",
        "claude-plugin/scripts/c3.py",
        "claude-plugin/skills/s1.py",
        "codex-plugin/scripts/x1.rs",
        "codex-plugin/scripts/x2.rs",
        "codex-plugin/scripts/x3.rs",
    ):
        p = proj / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x = 1\n", encoding="utf-8")

    assert tdq_lsp.do_ngon_ngu(str(proj)) == {}
    assert tdq_lsp._moc_code_moi_nhat(str(proj)) is None

    # Codex TOML inspection for lsp and tdq-lsp
    codex_home = tmp_path / "codex_home"
    codex_toml = codex_home / ".codex" / "config.toml"
    codex_toml.parent.mkdir(parents=True)
    codex_toml.write_text(
        '[mcp_servers.tdq-lsp]\ncommand = "agent-lsp"\nargs = ["python:pyright-langserver,--stdio"]\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("HOME", str(codex_home))
    monkeypatch.setenv("USERPROFILE", str(codex_home))
    monkeypatch.delenv("CODEX_HOME", raising=False)
    monkeypatch.setenv("TDQ_HOST", "codex")

    assert tdq_lsp.mcp_args() == ["python:pyright-langserver,--stdio"]
    b2 = tdq_lsp.bac2_mcp()
    b4 = tdq_lsp.bac4_quyen_tool()
    assert b2.dat is True
    assert b4.dat is True

    reg = tdq_lsp.inspect_host_lsp_registration(host="codex", home=str(codex_home))
    assert reg["host"] == "codex"
    assert reg["registered"] is True
    assert reg["server_name"] == "tdq-lsp"


# ---------------------------------------------------------------------------
# 4. tdq_rust_cli multi-host bin & manifest resolution
# ---------------------------------------------------------------------------


def test_tdq_rust_cli_resolves_claude_codex_bins_and_manifests_preserving_agy_priority(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """_candidate_binaries & _read_expected_version resolve claude-plugin and codex-plugin cleanly."""
    monkeypatch.delenv("TDQ_RUST_BIN", raising=False)
    monkeypatch.delenv("PLUGIN_ROOT", raising=False)
    monkeypatch.delenv("CLAUDE_PLUGIN_ROOT", raising=False)
    monkeypatch.delenv("CODEX_PLUGIN_ROOT", raising=False)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")
    if hasattr(os, "uname"):
        monkeypatch.setattr(os, "uname", lambda: SimpleNamespace(machine="x86_64"))

    repo = tmp_path / "repo"
    codex_bin = repo / "codex-plugin" / "bin" / "tdq-dispatch-linux-x86_64"
    codex_bin.parent.mkdir(parents=True)
    codex_bin.write_bytes(b"codex")
    (repo / "codex-plugin" / ".codex-plugin").mkdir(parents=True)
    (repo / "codex-plugin" / ".codex-plugin" / "plugin.json").write_text(
        json.dumps({"version": "2.10.2"}), encoding="utf-8"
    )
    assert tdq_rust_cli.resolve_rust_cli_binary(repo) == codex_bin
    assert tdq_rust_cli._read_expected_version(repo) == "2.10.2"

    claude_bin = repo / "claude-plugin" / "bin" / "tdq-dispatch-linux-x86_64"
    claude_bin.parent.mkdir(parents=True)
    claude_bin.write_bytes(b"claude")
    (repo / "claude-plugin" / ".claude-plugin").mkdir(parents=True)
    (repo / "claude-plugin" / ".claude-plugin" / "plugin.json").write_text(
        json.dumps({"version": "2.10.1"}), encoding="utf-8"
    )
    assert tdq_rust_cli.resolve_rust_cli_binary(repo) == claude_bin
    assert tdq_rust_cli._read_expected_version(repo) == "2.10.1"

    # Antigravity plugin bin keeps top priority when present
    agy_bin = repo / "plugins" / "tdq-workflow-agy" / "bin" / "tdq-dispatch-linux-x86_64"
    agy_bin.parent.mkdir(parents=True)
    agy_bin.write_bytes(b"agy")
    (repo / "plugins" / "tdq-workflow-agy" / "plugin.json").write_text(
        json.dumps({"version": "2.10.0"}), encoding="utf-8"
    )
    assert tdq_rust_cli.resolve_rust_cli_binary(repo) == agy_bin
    assert tdq_rust_cli._read_expected_version(repo) == "2.10.0"

    # Env hints work when repo_root=None
    ext_codex = tmp_path / "ext_codex"
    ext_bin = ext_codex / "bin" / "tdq-dispatch-linux-x86_64"
    ext_bin.parent.mkdir(parents=True)
    ext_bin.write_bytes(b"ext")
    (ext_codex / ".codex-plugin").mkdir(parents=True)
    (ext_codex / ".codex-plugin" / "plugin.json").write_text(
        json.dumps({"version": "3.1.0"}), encoding="utf-8"
    )
    monkeypatch.setenv("CODEX_PLUGIN_ROOT", str(ext_codex))
    assert tdq_rust_cli.resolve_rust_cli_binary() == ext_bin
    assert tdq_rust_cli._read_expected_version(None) == "3.1.0"


# ---------------------------------------------------------------------------
# 5. rtk_integration multi-host + TOML idempotency + TDQ_LOG=0
# ---------------------------------------------------------------------------


def test_rtk_integration_host_awareness_toml_idempotency_and_silent_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """rtk_integration handles --host, idempotent TOML merge with projects/comments, and TDQ_LOG=0."""
    cfg = tmp_path / "rtk" / "config.toml"
    cfg.parent.mkdir(parents=True)
    orig = (
        "# RTK config\n"
        "[hooks]\n"
        'exclude_commands = ["ls"]\n\n'
        '[projects."/tmp/repo"]\n'
        "enabled = true\n"
    )
    cfg.write_text(orig, encoding="utf-8")

    ok1, _ = rtk_integration.ensure_rtk_config(cfg, host="codex")
    assert ok1 is True
    after1 = cfg.read_text(encoding="utf-8")
    assert '[projects."/tmp/repo"]' in after1
    assert '"ls"' in after1
    assert '"grep"' in after1
    assert '"rg"' in after1
    assert cfg.with_name("config.toml.truoc-tdq.bak").read_text(encoding="utf-8") == orig

    # Second run is a clean no-op
    ok2, msg2 = rtk_integration.ensure_rtk_config(cfg, host="codex")
    assert ok2 is True
    assert "up to date" in msg2
    assert cfg.read_text(encoding="utf-8") == after1

    # Host-aware probe + CLI with TDQ_LOG=0 -> 0 B stderr
    monkeypatch.setenv("TDQ_RTK_BIN", str(tmp_path / "nonexistent-rtk"))
    p = rtk_integration.probe_rtk(cwd=str(tmp_path), host="codex")
    assert p["host"] == "codex"

    proc = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS_DIR / "rtk_integration.py"),
            "--host",
            "codex",
            "--config-path",
            str(cfg),
            "--cwd",
            str(tmp_path),
            "--ensure-config",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "TDQ_LOG": "0", "TDQ_RTK_BIN": str(tmp_path / "nonexistent-rtk")},
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stderr == ""
    data = json.loads(proc.stdout)
    assert data["host"] == "codex"
    assert data["config_ok"] is True


# ---------------------------------------------------------------------------
# 6. i18n_check multi-plugin scan + script mirror skips + strict skills/agents
# ---------------------------------------------------------------------------


def test_i18n_check_skips_plugin_scripts_and_enforces_skills_agents_even_with_generated_header(
    tmp_path: Path,
) -> None:
    """i18n_check skips claude-plugin/scripts & codex-plugin/scripts while catching violations in skills/agents."""
    ws = tmp_path / "repo"
    for p, body in (
        ("claude-plugin/scripts/helper.py", "# tiếng Việt trong mirror scripts\n"),
        ("codex-plugin/scripts/helper.py", "# tiếng Việt trong mirror scripts\n"),
        ("plugins/tdq-workflow-agy/scripts/helper.py", "# tiếng Việt trong mirror scripts\n"),
        (
            "claude-plugin/README.md",
            "<!-- generated-by: build_multi_host_plugins -->\nTài liệu sinh tự động\n",
        ),
        (
            "claude-plugin/skills/tdq-deep/SKILL.md",
            "<!-- generated-by: build_multi_host_plugins -->\n# Skill\nClean English body.\n",
        ),
        (
            "codex-plugin/skills/tdq-deep/SKILL.md",
            "<!-- generated-by: build_multi_host_plugins -->\n# Skill\nClean English body.\n",
        ),
        (
            "claude-plugin/agents/tdq-reviewer.md",
            "<!-- generated-by: build_multi_host_plugins -->\nClean reviewer.\n",
        ),
    ):
        fp = ws / p
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(body, encoding="utf-8")

    collected = i18n_check.collect([str(ws)])
    assert not any("/scripts/" in item.replace("\\", "/") for item in collected)

    res_clean = subprocess.run(
        [sys.executable, "-B", str(SCRIPTS_DIR / "i18n_check.py"), str(ws)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "TDQ_LOG": "0"},
        check=False,
    )
    assert res_clean.returncode == 0, res_clean.stdout + res_clean.stderr
    assert res_clean.stderr == ""

    # Non-exempt Vietnamese inside skills/ or agents/ MUST STILL FAIL even with generated header!
    bad_skill = ws / "codex-plugin" / "skills" / "tdq-deep" / "SKILL.md"
    bad_skill.write_text(
        "<!-- generated-by: build_multi_host_plugins -->\n# Skill\nDòng tiếng Việt lọt lưới.\n",
        encoding="utf-8",
    )
    res_bad = subprocess.run(
        [sys.executable, "-B", str(SCRIPTS_DIR / "i18n_check.py"), str(ws / "codex-plugin" / "skills")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "TDQ_LOG": "0"},
        check=False,
    )
    assert res_bad.returncode == 1
    assert "SKILL.md:3" in res_bad.stdout


# ---------------------------------------------------------------------------
# 7. AST complexity, Python 3.9 compatibility & zero hardcoded user paths
# ---------------------------------------------------------------------------


def test_modified_scripts_ast_limits_py39_compile_and_no_hardcoded_user_paths() -> None:
    """All T2.2 scripts stay clean (<=50 LOC, cyc<=10, cog<=15 on touched/full-governed fns) and Py 3.9 valid."""
    full_governed = (
        SCRIPTS_DIR / "caveman_config.py",
        SCRIPTS_DIR / "tdq_devtool_mcp.py",
    )
    touched_only: dict[Path, set[str]] = {
        SCRIPTS_DIR / "tdq_lsp.py": {
            "_is_antigravity_host", "_is_codex_host", "_codex_lsp_server",
            "_inspect_agy_lsp_registration", "inspect_host_lsp_registration",
            "mcp_args", "bac2_mcp", "_bac4_claude_quyen_tool", "bac4_quyen_tool",
            "_moc_code_moi_nhat", "_codex_plugins_installed", "_claude_plugins_installed", "_plugin_dang_bat",
        },
        SCRIPTS_DIR / "tdq_rust_cli.py": {
            "_effective_roots", "_resolve_env_override_bin", "_collect_root_binaries",
            "_candidate_binaries", "_read_expected_version",
        },
        SCRIPTS_DIR / "rtk_integration.py": {
            "_resolve_rtk_host", "_probe_result", "_finalize_rtk_probe", "probe_rtk",
            "_split_toml_sections", "ensure_rtk_config", "main",
        },
        SCRIPTS_DIR / "i18n_check.py": {
            "_is_mirrored_plugin_scripts_dir", "_collect_dir_files", "collect",
            "_is_exempt_generated_file", "scan_file",
        },
    }
    targets = [*full_governed, *touched_only.keys()]
    violations: list[str] = []
    for target in targets:
        text = target.read_text(encoding="utf-8")
        assert "/Users/tdq" not in text, f"Hardcoded user path in {target}"
        scoped = touched_only.get(target)
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if scoped is not None and node.name not in scoped:
                    continue
                loc = (node.end_lineno or node.lineno) - node.lineno + 1
                cyc = _cyclomatic(node)
                cog = _cognitive_stmts(node.body, 0)
                if loc > 50 or cyc > 10 or cog > 15:
                    violations.append(f"{target.name}:{node.name}: loc={loc}, cyc={cyc}, cog={cog}")
    assert violations == []

    py39 = Path("/usr/bin/python3")
    if py39.is_file():
        proc = subprocess.run(
            [str(py39), "-B", "-m", "py_compile", *[str(p) for p in targets]],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
