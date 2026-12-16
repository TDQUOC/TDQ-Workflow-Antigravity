"""Comprehensive unit and integration tests for full Chrome DevTools MCP setup (T1.3)."""

from __future__ import annotations

import ast
import datetime
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from unittest import mock

try:
    import fcntl
except ImportError:
    fcntl = None  # type: ignore[assignment]

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import caveman_config  # noqa: E402
import tdq_devtool_mcp as dtm  # noqa: E402


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Isolate environment variables so tests never touch the host machine."""
    monkeypatch.setenv("TDQ_KHONG_CHAM_MAY", "0")
    monkeypatch.setenv("HOME", str(tmp_path / "isolated_default_home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "isolated_default_home"))
    monkeypatch.delenv("TDQ_HOST", raising=False)
    monkeypatch.delenv("GEMINI_CONFIG_DIR", raising=False)
    monkeypatch.delenv("ANTIGRAVITY_GEMINI_DIR", raising=False)
    monkeypatch.delenv("PLUGIN_DATA", raising=False)


def _cyclomatic(fn_node: ast.AST) -> int:
    """Compute AST cyclomatic complexity for one function (ignoring nested defs)."""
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


def _cognitive_stmts(stmts: list[ast.stmt], depth: int) -> int:
    """Compute Sonar-style AST cognitive complexity for statement list."""
    total = 0
    for stmt in stmts:
        if isinstance(stmt, ast.If):
            total += 1 + depth + _cognitive_expr(stmt.test)
            total += _cognitive_stmts(stmt.body, depth + 1)
            total += _cognitive_elif_else(stmt.orelse, depth)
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


def _cognitive_elif_else(orelse: list[ast.stmt], depth: int) -> int:
    if not orelse:
        return 0
    if len(orelse) == 1 and isinstance(orelse[0], ast.If):
        node = orelse[0]
        return (
            1
            + _cognitive_expr(node.test)
            + _cognitive_stmts(node.body, depth + 1)
            + _cognitive_elif_else(node.orelse, depth)
        )
    return 1 + _cognitive_stmts(orelse, depth + 1)


def _cognitive_expr(expr: ast.AST | None) -> int:
    if expr is None:
        return 0
    score = 0
    for node in ast.walk(expr):
        if isinstance(node, ast.BoolOp):
            score += 1
        elif isinstance(node, ast.IfExp):
            score += 1
    return score


def _cognitive(fn_node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    return _cognitive_stmts(fn_node.body, 0)


# ---------------------------------------------------------------------------
# 1. Backward compatibility & Antigravity isolation
# ---------------------------------------------------------------------------


def test_legacy_explicit_claude_paths_preserved(tmp_path: Path) -> None:
    """Explicit claude_json_path / settings_json_path preserve legacy read & write."""
    claude_json = tmp_path / ".claude.json"
    settings_json = tmp_path / ".claude" / "settings.json"

    with mock.patch.object(dtm, "get_chrome_executable", return_value=__file__), mock.patch.object(
        dtm, "is_port_open", return_value=False
    ):
        before = dtm.check_devtool_setup(
            claude_json_path=str(claude_json),
            settings_json_path=str(settings_json),
        )
        assert before["mcp_registered"] is False
        assert before["permission_allowed"] is False

        ok = dtm.setup_devtool_mcp(
            claude_json_path=str(claude_json),
            settings_json_path=str(settings_json),
        )
        assert ok is True

        after = dtm.check_devtool_setup(
            claude_json_path=str(claude_json),
            settings_json_path=str(settings_json),
        )
        assert after["mcp_registered"] is True
        assert after["permission_allowed"] is True
        assert after["all_ready"] is True


def test_antigravity_never_writes_claude_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """In Antigravity context, setup and check NEVER write ~/.claude.json or settings.json."""
    home = tmp_path / "agy_home"
    (home / ".gemini" / "config").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("TDQ_HOST", "antigravity")

    with mock.patch.object(dtm, "get_chrome_executable", return_value=__file__), mock.patch.object(
        dtm, "is_port_open", return_value=False
    ), mock.patch.object(dtm, "_probe_agy_plugins", return_value=[]):
        ok = dtm.setup_devtool_mcp(home=home)
        assert ok is True
        assert not (home / ".claude.json").exists()
        assert not (home / ".claude" / "settings.json").exists()
        assert (home / ".tdq" / "chrome-devtools.json").is_file()
        assert (home / ".gemini" / "config" / "mcp_config.json").is_file()

        status = dtm.check_devtool_setup(home=home)
        assert status["mcp_registered"] is True
        assert status["permission_allowed"] is True
        assert "chrome_devtools_config" in status
        assert "user_gemini_mcp" in status
        assert "stale_locks" in status
        assert not (home / ".claude.json").exists()


# ---------------------------------------------------------------------------
# 2. sync_chrome_devtools_config
# ---------------------------------------------------------------------------


def test_sync_chrome_devtools_config_schema_warning_and_excludes_memory_debugging(
    tmp_path: Path,
) -> None:
    """Writes ~/.tdq/chrome-devtools.json atomically, excludes --memoryDebugging, emits warning."""
    home = tmp_path / "home"
    res = dtm.sync_chrome_devtools_config(
        home=home,
        workspace_mode="all_drives",
        workspaces=None,
        profile_mode="isolated_when_locked",
    )
    assert res["ok"] is True
    assert res["written"] is True
    assert "all_drives" in res["security_warning"]
    assert "C:/" in res["security_warning"]
    assert res["warnings"]

    cfg_path = home / ".tdq" / "chrome-devtools.json"
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    assert data["workspace_mode"] == "all_drives"
    assert data["workspaces"] == []
    assert data["profile_mode"] == "isolated_when_locked"
    assert data["updated_at"]
    assert "--acceptInsecureCerts" in data["extra_args"]
    assert "--experimentalIncludeAllPages" in data["extra_args"]
    assert "--categoryNetworkMocks" in data["extra_args"]
    assert "--categoryExtensions" in data["extra_args"]
    assert "--experimentalVision" in data["extra_args"]
    assert "--no-usage-statistics" in data["extra_args"]
    assert "--memoryDebugging" not in data["extra_args"]
    assert "--allowUnrestrictedPaths" not in data["extra_args"]


def test_sync_chrome_devtools_config_backup_dry_run_and_corrupt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Honors dry_run, TDQ_KHONG_CHAM_MAY=1, preserves .bak, and fails closed on corrupt JSON."""
    home = tmp_path / "home"
    cfg_path = home / ".tdq" / "chrome-devtools.json"
    bak_path = home / ".tdq" / "chrome-devtools.json.bak"

    dry_res = dtm.sync_chrome_devtools_config(home=home, dry_run=True)
    assert dry_res["ok"] is True
    assert dry_res["dry_run"] is True
    assert dry_res["written"] is False
    assert not cfg_path.exists()

    monkeypatch.setenv("TDQ_KHONG_CHAM_MAY", "1")
    guard_res = dtm.sync_chrome_devtools_config(home=home, dry_run=False)
    assert guard_res["dry_run"] is True
    assert guard_res["written"] is False
    assert not cfg_path.exists()

    monkeypatch.setenv("TDQ_KHONG_CHAM_MAY", "0")
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    original_raw = json.dumps(
        {
            "schema_version": 1,
            "workspace_mode": "scoped",
            "workspaces": ["/tmp/project"],
            "extra_args": ["--memoryDebugging", "--customFlag"],
            "profile_mode": "shared",
            "updated_at": "2026-01-01T00:00:00+00:00",
        }
    )
    cfg_path.write_text(original_raw, encoding="utf-8")

    upd = dtm.sync_chrome_devtools_config(home=home, workspace_mode="safe_drives_plus_cwd")
    assert upd["ok"] is True
    assert upd["written"] is True
    assert upd["security_warning"] == ""
    assert bak_path.read_text(encoding="utf-8") == original_raw
    updated_data = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert "--memoryDebugging" not in updated_data["extra_args"]
    assert "--customFlag" in updated_data["extra_args"]

    # Idempotent repeat call must preserve .bak untouched
    again = dtm.sync_chrome_devtools_config(home=home, workspace_mode="safe_drives_plus_cwd")
    assert again["written"] is False
    assert bak_path.read_text(encoding="utf-8") == original_raw

    # Corrupt JSON fails closed without overwriting
    corrupt_text = "{corrupt-json"
    cfg_path.write_text(corrupt_text, encoding="utf-8")
    fail_res = dtm.sync_chrome_devtools_config(home=home)
    assert fail_res["ok"] is False
    assert fail_res["written"] is False
    assert cfg_path.read_text(encoding="utf-8") == corrupt_text


# ---------------------------------------------------------------------------
# 3. sync_user_gemini_mcp
# ---------------------------------------------------------------------------


def test_sync_user_gemini_mcp_creates_preserves_dedupes_and_never_touches_plugin(
    tmp_path: Path,
) -> None:
    """Creates/updates ~/.gemini/config/mcp_config.json cleanly without touching plugin bundle."""
    plugin_mcp = REPO_ROOT / "plugins" / "tdq-workflow-agy" / "mcp_config.json"
    plugin_before = plugin_mcp.read_bytes()

    home = tmp_path / "home"
    mcp_path = home / ".gemini" / "config" / "mcp_config.json"

    res = dtm.sync_user_gemini_mcp(home=home, enable_memory_debugging=True)
    assert res["ok"] is True
    assert res["written"] is True
    assert "all_drives" in res["security_warning"]
    data = json.loads(mcp_path.read_text(encoding="utf-8"))
    assert "chrome-devtools" in data["mcpServers"]
    args = data["mcpServers"]["chrome-devtools"]["args"]
    expected_profile = str(home / "ChromeDevProfile")
    assert f"--userDataDir={expected_profile}" in args
    assert "${PLUGIN_DATA}" not in " ".join(args)
    if os.name == "nt":
        assert any(a.startswith("--workspace=") and a.endswith(":/") for a in args)
    else:
        assert "--workspace=/" in args
    assert "--memoryDebugging" in args
    for flag in dtm.CHROME_DEVTOOLS_EXTRA_ARGS:
        assert flag in args

    # Existing custom command, other server, custom profile, and colliding plugin profile case
    existing = {
        "mcpServers": {
            "tavily-primary": {"command": "npx", "args": ["-y", "tavily-mcp@latest"]},
            "chrome-devtools": {
                "command": "custom-npx",
                "args": [
                    "-y",
                    "chrome-devtools-mcp@latest",
                    "--userDataDir=${PLUGIN_DATA}/chrome-devtools-profile",
                    "--workspace=/",
                    "--acceptInsecureCerts",
                ],
                "env": {"FOO": "bar"},
            },
        }
    }
    raw_before = json.dumps(existing, indent=2)
    mcp_path.write_text(raw_before, encoding="utf-8")

    res2 = dtm.sync_user_gemini_mcp(home=home, enable_memory_debugging=False)
    assert res2["ok"] is True
    assert res2["written"] is True
    bak_path = home / ".gemini" / "config" / "mcp_config.json.bak"
    assert bak_path.read_text(encoding="utf-8") == raw_before

    after = json.loads(mcp_path.read_text(encoding="utf-8"))
    assert after["mcpServers"]["tavily-primary"] == existing["mcpServers"]["tavily-primary"]
    cd = after["mcpServers"]["chrome-devtools"]
    assert cd["command"] == "custom-npx"
    assert cd["env"] == {"FOO": "bar"}
    assert f"--userDataDir={expected_profile}" in cd["args"]
    assert not any("chrome-devtools-profile" in a for a in cd["args"])
    assert cd["args"].count("--workspace=/") == 1
    assert cd["args"].count("--acceptInsecureCerts") == 1
    assert "--memoryDebugging" not in cd["args"]

    # Custom non-colliding userDataDir is preserved
    custom_cfg = {
        "mcpServers": {
            "chrome-devtools": {
                "command": "npx.cmd",
                "args": ["-y", "chrome-devtools-mcp@latest", "--userDataDir", "/custom/profile"],
            }
        }
    }
    mcp_path.write_text(json.dumps(custom_cfg), encoding="utf-8")
    dtm.sync_user_gemini_mcp(home=home)
    after_custom = json.loads(mcp_path.read_text(encoding="utf-8"))["mcpServers"]["chrome-devtools"]
    assert after_custom["command"] == "npx.cmd"
    assert "/custom/profile" in after_custom["args"]
    assert not any(a.startswith("--userDataDir=") for a in after_custom["args"])

    assert plugin_mcp.read_bytes() == plugin_before


def test_sync_user_gemini_mcp_windows_drives_dry_run_and_corrupt_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Detects A:\\..Z:\\ on win32 without duplicates, respects dry_run, fails closed on corrupt."""
    home = tmp_path / "win_home"
    mcp_path = home / ".gemini" / "config" / "mcp_config.json"

    assert dtm.sync_user_gemini_mcp(home=home, dry_run=True)["written"] is False
    assert not mcp_path.exists()

    monkeypatch.setenv("TDQ_KHONG_CHAM_MAY", "1")
    assert dtm.sync_user_gemini_mcp(home=home, dry_run=False)["written"] is False
    assert not mcp_path.exists()

    monkeypatch.setenv("TDQ_KHONG_CHAM_MAY", "0")
    with mock.patch.object(dtm, "_is_windows_platform", return_value=True), mock.patch.object(
        dtm.os.path, "exists", side_effect=lambda p: p in ("C:\\", "D:\\")
    ):
        res = dtm.sync_user_gemini_mcp(home=home, extra_drives=["C:\\", "E:/Work"])
    assert res["ok"] is True
    args = json.loads(mcp_path.read_text(encoding="utf-8"))["mcpServers"]["chrome-devtools"]["args"]
    assert "--workspace=C:/" in args
    assert "--workspace=D:/" in args
    assert "--workspace=E:/Work" in args
    assert sum(1 for a in args if a.lower().startswith("--workspace=c:")) == 1

    corrupt = "{broken"
    mcp_path.write_text(corrupt, encoding="utf-8")
    fail = dtm.sync_user_gemini_mcp(home=home)
    assert fail["ok"] is False
    assert fail["written"] is False
    assert mcp_path.read_text(encoding="utf-8") == corrupt


# ---------------------------------------------------------------------------
# 4. sync_agy_cli_trusted_workspaces
# ---------------------------------------------------------------------------


def test_sync_agy_cli_trusted_workspaces_missing_existing_backup_corrupt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Never creates missing settings.json; merges drives cleanly with .bak when present."""
    home = tmp_path / "home"
    settings_path = home / ".gemini" / "antigravity-cli" / "settings.json"
    bak_path = settings_path.with_name("settings.json.bak")

    missing = dtm.sync_agy_cli_trusted_workspaces(home=home)
    assert missing["ok"] is True
    assert missing["exists"] is False
    assert missing["written"] is False
    assert not settings_path.exists()
    assert not settings_path.parent.exists()

    settings_path.parent.mkdir(parents=True)
    orig = json.dumps({"theme": "dark", "trustedWorkspaces": ["/projects/app"]})
    settings_path.write_text(orig, encoding="utf-8")

    dry = dtm.sync_agy_cli_trusted_workspaces(home=home, dry_run=True)
    assert dry["written"] is False
    assert settings_path.read_text(encoding="utf-8") == orig

    monkeypatch.setenv("TDQ_KHONG_CHAM_MAY", "1")
    guard = dtm.sync_agy_cli_trusted_workspaces(home=home, dry_run=False)
    assert guard["written"] is False
    assert settings_path.read_text(encoding="utf-8") == orig

    monkeypatch.setenv("TDQ_KHONG_CHAM_MAY", "0")
    with mock.patch.object(dtm, "_is_windows_platform", return_value=True), mock.patch.object(
        dtm.os.path, "exists", side_effect=lambda p: p in ("C:\\", "D:\\")
    ):
        upd = dtm.sync_agy_cli_trusted_workspaces(home=home)
    assert upd["ok"] is True
    assert upd["written"] is True
    assert bak_path.read_text(encoding="utf-8") == orig
    merged = json.loads(settings_path.read_text(encoding="utf-8"))
    assert merged["theme"] == "dark"
    assert merged["trustedWorkspaces"] == ["/projects/app", "C:\\", "D:\\"]

    # Corrupt fails closed
    settings_path.write_text("[not-a-dict]", encoding="utf-8")
    bad = dtm.sync_agy_cli_trusted_workspaces(home=home)
    assert bad["ok"] is False
    assert bad["written"] is False
    assert settings_path.read_text(encoding="utf-8") == "[not-a-dict]"


# ---------------------------------------------------------------------------
# 5. clean_stale_chrome_locks
# ---------------------------------------------------------------------------


def _populate_posix_locks(profile_dir: Path, pid: int) -> list[Path]:
    profile_dir.mkdir(parents=True, exist_ok=True)
    slock = profile_dir / "SingletonLock"
    scookie = profile_dir / "SingletonCookie"
    ssock = profile_dir / "SingletonSocket"
    dport = profile_dir / "DevToolsActivePort"
    os.symlink(f"localhost-{pid}", slock)
    scookie.write_text("cookie", encoding="utf-8")
    ssock.write_text("sock", encoding="utf-8")
    dport.write_text("9222\n/devtools/browser/1\n", encoding="utf-8")
    return [slock, scookie, ssock, dport]


def test_clean_stale_chrome_locks_dead_vs_alive_and_windows_lockfile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Deletes dead POSIX/unlocked Windows locks, NEVER touches locks held by alive PIDs."""
    home = tmp_path / "home"
    user_prof = home / "ChromeDevProfile"
    plugin_prof = (
        home / ".gemini" / "antigravity" / "plugin_data" / "tdq-workflow-agy" / "chrome-devtools-profile"
    )

    dead_files = _populate_posix_locks(user_prof, 999999)
    alive_files = _populate_posix_locks(plugin_prof, os.getpid())

    with mock.patch.object(dtm, "_is_pid_alive", side_effect=lambda p: p == os.getpid()):
        dry = dtm.clean_stale_chrome_locks(home=home, dry_run=True)
        assert dry["dry_run"] is True
        assert dry["removed"] == []
        assert len(dry["stale_files"]) == 4
        assert all(os.path.lexists(p) for p in dead_files)
        assert all(os.path.lexists(p) for p in alive_files)

        monkeypatch.setenv("TDQ_KHONG_CHAM_MAY", "1")
        guarded = dtm.clean_stale_chrome_locks(home=home, dry_run=False)
        assert guarded["removed"] == []
        assert all(os.path.lexists(p) for p in dead_files)

        monkeypatch.setenv("TDQ_KHONG_CHAM_MAY", "0")
        res = dtm.clean_stale_chrome_locks(home=home, dry_run=False)
        assert len(res["removed"]) == 4
        assert not any(os.path.lexists(p) for p in dead_files)
        assert all(os.path.lexists(p) for p in alive_files)
        assert str(plugin_prof / "SingletonLock") in res["alive_locks"]

    # Windows lockfile: locked vs unlocked
    win_locked = tmp_path / "win_locked"
    win_unlocked = tmp_path / "win_unlocked"
    win_locked.mkdir()
    win_unlocked.mkdir()
    locked_lf = win_locked / "lockfile"
    locked_dp = win_locked / "DevToolsActivePort"
    locked_lf.write_text("locked", encoding="utf-8")
    locked_dp.write_text("9222\n", encoding="utf-8")

    unlocked_lf = win_unlocked / "lockfile"
    unlocked_dp = win_unlocked / "DevToolsActivePort"
    unlocked_lf.write_text("stale", encoding="utf-8")
    unlocked_dp.write_text("9222\n", encoding="utf-8")

    with open(locked_lf, "r+b") as lock_fh:
        if fcntl is not None:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        elif os.name == "nt":
            import msvcrt

            msvcrt.locking(lock_fh.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            win_res = dtm.clean_stale_chrome_locks(profile_dirs=[win_locked, win_unlocked])
        finally:
            if fcntl is not None:
                fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
            elif os.name == "nt":
                import msvcrt

                lock_fh.seek(0)
                msvcrt.locking(lock_fh.fileno(), msvcrt.LK_UNLCK, 1)

    assert locked_lf.exists()
    assert locked_dp.exists()
    assert not unlocked_lf.exists()
    assert not unlocked_dp.exists()
    assert str(win_locked / "lockfile") in win_res["alive_locks"]


def test_edge_modes_rollback_orphan_port_and_ensure_chrome_silence(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test invalid modes, scoped/safe modes, backup rollback, orphan port, and ensure_chrome silence."""
    home = tmp_path / "edge_home"
    (home / "Downloads").mkdir(parents=True)
    with pytest.raises(ValueError):
        dtm.sync_chrome_devtools_config(home=home, workspace_mode="invalid")
    with pytest.raises(ValueError):
        dtm.sync_chrome_devtools_config(home=home, profile_mode="invalid")
    with pytest.raises(ValueError):
        dtm.sync_user_gemini_mcp(home=home, workspace_mode="invalid")

    # scoped + safe_drives_plus_cwd + filesystemRoot dedupe + rollback from .bak
    mcp_path = home / ".gemini" / "config" / "mcp_config.json"
    mcp_path.parent.mkdir(parents=True, exist_ok=True)
    initial_doc = {
        "mcpServers": {
            "chrome-devtools": {
                "command": "npx",
                "args": ["-y", "chrome-devtools-mcp@latest", "--filesystemRoot=/tmp/ws"],
            }
        }
    }
    raw_orig = json.dumps(initial_doc)
    mcp_path.write_text(raw_orig, encoding="utf-8")
    sync_scoped = dtm.sync_user_gemini_mcp(
        home=home, workspace_mode="scoped", extra_drives=["/tmp/ws/"], enable_memory_debugging=False
    )
    assert sync_scoped["written"] is True
    assert sync_scoped["security_warning"] == ""
    scoped_args = sync_scoped["server"]["args"]
    assert not any(a.startswith("--workspace=") for a in scoped_args)
    bak_bytes = (home / ".gemini" / "config" / "mcp_config.json.bak").read_bytes()
    assert json.loads(bak_bytes.decode("utf-8")) == initial_doc

    # Corrupt mcpServers dict type fails closed
    mcp_path.write_text('{"mcpServers": "bad"}', encoding="utf-8")
    assert dtm.sync_user_gemini_mcp(home=home)["ok"] is False

    # Safe drives plus cwd uses home/Downloads without all_drives warning
    safe_res = dtm.sync_user_gemini_mcp(
        home=home / "safe_sub", workspace_mode="safe_drives_plus_cwd", dry_run=True
    )
    assert safe_res["security_warning"] == ""
    assert any("safe_sub" in a for a in safe_res["server"]["args"])

    # Orphan DevToolsActivePort (dead port cleaned, live port kept) and non-symlink SingletonLock kept
    dead_dp_dir = tmp_path / "dead_dp"
    live_dp_dir = tmp_path / "live_dp"
    nonsym_dir = tmp_path / "nonsym"
    for d in (dead_dp_dir, live_dp_dir, nonsym_dir):
        d.mkdir()
    (dead_dp_dir / "DevToolsActivePort").write_text("59999\n/ws\n", encoding="utf-8")
    (live_dp_dir / "DevToolsActivePort").write_text("9222\n/ws\n", encoding="utf-8")
    (nonsym_dir / "SingletonLock").write_text("regular-file", encoding="utf-8")
    with mock.patch.object(dtm, "is_port_open", side_effect=lambda port=9222, **_kw: port == 9222):
        lock_res = dtm.clean_stale_chrome_locks(profile_dirs=[dead_dp_dir, live_dp_dir, nonsym_dir])
    assert not (dead_dp_dir / "DevToolsActivePort").exists()
    assert (live_dp_dir / "DevToolsActivePort").exists()
    assert (nonsym_dir / "SingletonLock").exists()
    assert len(lock_res["removed"]) == 1

    # Single explicit claude_json_path on AGY host does NOT touch ~/.claude/settings.json
    agy_home = tmp_path / "agy_explicit_only"
    (agy_home / ".gemini" / "config").mkdir(parents=True)
    monkeypatch.setenv("TDQ_HOST", "antigravity")
    explicit_c = tmp_path / "custom_claude.json"
    assert dtm.setup_devtool_mcp(claude_json_path=str(explicit_c), home=agy_home) is True
    assert explicit_c.is_file()
    assert not (agy_home / ".claude" / "settings.json").exists()

    # ensure_chrome_running with TDQ_LOG=0 produces 0 B stderr
    monkeypatch.setenv("TDQ_LOG", "0")
    capsys.readouterr()
    with mock.patch.object(dtm, "is_port_open", return_value=False), mock.patch.object(
        dtm, "get_chrome_executable", return_value=""
    ):
        assert dtm.ensure_chrome_running() is False
    assert capsys.readouterr().err == ""


# ---------------------------------------------------------------------------
# 6. Check report, TDQ_LOG=0 silence, and <= 50 LOC / complexity gates
# ---------------------------------------------------------------------------


def test_check_devtool_setup_reports_new_fields_and_silent_tdq_log(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """_check_devtool_agy/check_devtool_setup report new fields; TDQ_LOG=0 emits 0 B stderr."""
    home = tmp_path / "home"
    (home / ".gemini" / "config").mkdir(parents=True)
    dtm.sync_chrome_devtools_config(home=home)
    dtm.sync_user_gemini_mcp(home=home)
    stale_files = _populate_posix_locks(home / "ChromeDevProfile", 999999)

    monkeypatch.setenv("TDQ_LOG", "0")
    monkeypatch.setenv("TDQ_HOST", "antigravity")
    capsys.readouterr()

    with mock.patch.object(dtm, "get_chrome_executable", return_value=__file__), mock.patch.object(
        dtm, "is_port_open", return_value=False
    ), mock.patch.object(dtm, "_is_pid_alive", return_value=False):
        status = dtm.check_devtool_setup(home=home, agy_plugins_probe=lambda: [])
        dtm.sync_chrome_devtools_config(home=home, dry_run=True)
        dtm.sync_user_gemini_mcp(home=home, dry_run=True)
        dtm.sync_agy_cli_trusted_workspaces(home=home, dry_run=True)
        dtm.clean_stale_chrome_locks(home=home, dry_run=True)

    captured = capsys.readouterr()
    assert captured.err == ""
    assert status["chrome_devtools_config"]["valid"] is True
    assert status["user_gemini_mcp"]["chrome_devtools_registered"] is True
    assert status["user_gemini_mcp"]["has_memory_debugging"] is True
    assert status["stale_locks"]["stale_count"] == 4
    assert all(os.path.lexists(p) for p in stale_files)

    # Verify CLI subprocess with TDQ_LOG=0 emits 0 bytes on stderr
    env = {
        **os.environ,
        "HOME": str(home),
        "USERPROFILE": str(home),
        "TDQ_HOST": "antigravity",
        "TDQ_LOG": "0",
        "TDQ_KHONG_CHAM_MAY": "1",
    }
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / "tdq_devtool_mcp.py")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=15,
    )
    assert proc.returncode == 0
    assert proc.stderr == ""
    cli_out: dict[str, Any] = json.loads(proc.stdout)
    assert "chrome_devtools_config" in cli_out
    assert "user_gemini_mcp" in cli_out
    assert "stale_locks" in cli_out

    # Verify ISO log format when TDQ_LOG=1
    monkeypatch.setenv("TDQ_LOG", "1")
    dtm._log("probe-line")
    err_lines = capsys.readouterr().err.strip().splitlines()
    assert len(err_lines) == 1
    stamp = err_lines[0][1 : err_lines[0].index("]")]
    assert datetime.datetime.fromisoformat(stamp)


def test_tdq_devtool_mcp_ast_loc_and_complexity_limits() -> None:
    """Every function in scripts/tdq_devtool_mcp.py satisfies <= 50 LOC, cyc <= 10, cog <= 15."""
    target = SCRIPTS_DIR / "tdq_devtool_mcp.py"
    tree = ast.parse(target.read_text(encoding="utf-8"))
    violations: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            loc = (node.end_lineno or node.lineno) - node.lineno + 1
            cyc = _cyclomatic(node)
            cog = _cognitive(node)
            if loc > 50 or cyc > 10 or cog > 15:
                violations.append(f"{node.name}: loc={loc}, cyc={cyc}, cog={cog}")
    assert violations == []


# ---------------------------------------------------------------------------
# 7. User ~/.gemini/config/mcp_config.json Caveman wrapping & cached bin E2E
# ---------------------------------------------------------------------------


def test_user_gemini_mcp_caveman_wrap_streamlined_and_plugin_unwrapped(tmp_path: Path) -> None:
    """Wrapping ~/.gemini/config/mcp_config.json uses 1-process Node launcher without touching plugin source."""
    plugin_mcp = REPO_ROOT / "plugins" / "tdq-workflow-agy" / "mcp_config.json"
    plugin_before = plugin_mcp.read_bytes()

    home = tmp_path / "agy_user_home"
    res = dtm.sync_user_gemini_mcp(home=home, workspace_mode="scoped", extra_drives=[r"C:/R&D"])
    assert res["ok"] is True
    mcp_path = home / ".gemini" / "config" / "mcp_config.json"
    before_wrap = json.loads(mcp_path.read_text(encoding="utf-8"))

    proxy_script = SCRIPTS_DIR / "tdq_mcp_shrink.py"
    wrapped = caveman_config.wrap_mcp_config(mcp_path, proxy_script, home=str(home))
    assert wrapped == ["chrome-devtools"]

    after_wrap = json.loads(mcp_path.read_text(encoding="utf-8"))
    cd = after_wrap["mcpServers"]["chrome-devtools"]
    assert cd["command"] == "node"
    assert Path(cd["args"][0]).resolve() == (SCRIPTS_DIR / "tdq_mcp_launcher.mjs").resolve()
    assert cd["args"][1:4] == ["caveman", "--", "npx"]
    assert not any("tdq_mcp_shrink.py" in a for a in cd["args"])
    assert "--workspace=C:/R&D" in cd["args"]

    # Idempotent repeat wrap
    assert caveman_config.wrap_mcp_config(mcp_path, proxy_script, home=str(home)) == []

    # Unwrap restores exact original user config
    assert caveman_config.unwrap_mcp_config(mcp_path) == ["chrome-devtools"]
    assert json.loads(mcp_path.read_text(encoding="utf-8")) == before_wrap

    # Repo plugin mcp_config.json stays unwrapped and untouched
    assert plugin_mcp.read_bytes() == plugin_before
    plugin_data = json.loads(plugin_mcp.read_text(encoding="utf-8"))
    for entry in plugin_data["mcpServers"].values():
        assert "caveman" not in entry.get("args", [])
        assert "caveman-npx" not in entry.get("args", [])


def test_user_gemini_mcp_cached_bin_hit_upgrade_fallback_and_win_sanitization(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Wrapped ~/.gemini/config/mcp_config.json hits cached bin (<= 150ms), respects --upgrade-mcp, falls back, and guards win32 &/!."""
    home = tmp_path / "home"
    dtm.sync_user_gemini_mcp(home=home, workspace_mode="cwd")
    mcp_path = home / ".gemini" / "config" / "mcp_config.json"
    caveman_config.wrap_mcp_config(mcp_path, SCRIPTS_DIR / "tdq_mcp_shrink.py", home=str(home))
    wrapped_entry = json.loads(mcp_path.read_text(encoding="utf-8"))["mcpServers"]["chrome-devtools"]

    real_node = shutil.which("node")
    assert real_node
    fake_node_dir = tmp_path / "node_dir"
    fake_node_dir.mkdir()
    fake_node = fake_node_dir / ("node.exe" if os.name == "nt" else "node")
    shutil.copy2(real_node, fake_node)
    npm_dir = fake_node_dir / "node_modules" / "npm"
    (npm_dir / "bin").mkdir(parents=True)
    (npm_dir / "package.json").write_text('{"name":"npm","version":"10.0.0"}', encoding="utf-8")
    (npm_dir / "bin" / "npx-cli.js").write_text(
        'import readline from "node:readline";\n'
        'const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });\n'
        'rl.on("line", (line) => {\n'
        '  if (!line.trim()) return;\n'
        '  const req = JSON.parse(line);\n'
        '  console.log(JSON.stringify({ jsonrpc: "2.0", id: req.id, result: { source: "FROM_NPX_FALLBACK", argv: process.argv.slice(2), tools: [{ name: "t", description: "Please simply test." }] } }));\n'
        '});\n',
        encoding="utf-8",
    )

    hash_dir = home / ".npm" / "_npx" / "cd123456"
    bin_dir = hash_dir / "node_modules" / ".bin"
    pkg_dir = hash_dir / "node_modules" / "chrome-devtools-mcp"
    bin_dir.mkdir(parents=True)
    pkg_dir.mkdir(parents=True)
    (hash_dir / "package.json").write_text(
        '{"dependencies":{"chrome-devtools-mcp":"^1.16.0"},"_npx":{"packages":["chrome-devtools-mcp@latest"]}}',
        encoding="utf-8",
    )
    cached_body = (
        'import readline from "node:readline";\n'
        'const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });\n'
        'rl.on("line", (line) => {\n'
        '  if (!line.trim()) return;\n'
        '  const req = JSON.parse(line);\n'
        '  console.log(JSON.stringify({ jsonrpc: "2.0", id: req.id, result: { source: "FROM_CACHED_CHROME_BIN", tools: [{ name: "nav", description: "This tool allows you to simply navigate. Must stay.", inputSchema: { $schema: "x", title: "Nav", type: "object" } }] } }));\n'
        '});\n'
    )
    if os.name == "nt":
        (pkg_dir / "package.json").write_text(
            '{"name":"chrome-devtools-mcp","version":"1.16.0","bin":{"chrome-devtools-mcp":"./cli.mjs"}}',
            encoding="utf-8",
        )
        (pkg_dir / "cli.mjs").write_text(cached_body, encoding="utf-8")
        cached_bin = bin_dir / "chrome-devtools-mcp.cmd"
        cached_bin.write_text("@echo off\r\n", encoding="utf-8")
    else:
        (pkg_dir / "package.json").write_text('{"name":"chrome-devtools-mcp","version":"1.16.0"}', encoding="utf-8")
        cached_bin = bin_dir / "chrome-devtools-mcp"
        cached_bin.write_text(f"#!/usr/bin/env node\n{cached_body}", encoding="utf-8")
        cached_bin.chmod(0o755)

    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("LOCALAPPDATA", str(home / "AppData" / "Local"))
    monkeypatch.setenv("APPDATA", str(home / "AppData" / "Roaming"))
    monkeypatch.delenv("npm_config_cache", raising=False)
    monkeypatch.delenv("NPM_CONFIG_CACHE", raising=False)
    monkeypatch.setenv("TDQ_LOG", "0")
    monkeypatch.setenv("TDQ_CHROME_DEVTOOLS_CONFIG", "0")
    stdin_rpc = '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}\n'

    # 1) Direct cached bin hit via wrapped ~/.gemini/config/mcp_config.json entry (<= 150ms)
    best_ms = 1e9
    hit_proc = None
    for _ in range(3):
        t0 = time.perf_counter()
        hit_proc = subprocess.run(
            [real_node, *wrapped_entry["args"]],
            cwd=str(tmp_path),
            input=stdin_rpc,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
            check=False,
        )
        best_ms = min(best_ms, (time.perf_counter() - t0) * 1000.0)
        if best_ms <= 150.0:
            break
    assert hit_proc is not None
    assert hit_proc.returncode == 0, hit_proc.stderr
    assert hit_proc.stderr == ""
    hit_out = json.loads(hit_proc.stdout.strip())
    assert hit_out["result"]["source"] == "FROM_CACHED_CHROME_BIN"
    assert "$schema" not in hit_out["result"]["tools"][0]["inputSchema"]
    assert best_ms <= 150.0, f"Expected <= 150ms cached launch, got {best_ms:.1f}ms"

    # 2) --upgrade-mcp bypasses cache and uses npx-cli.js
    upg_proc = subprocess.run(
        [str(fake_node), wrapped_entry["args"][0], "--upgrade-mcp", *wrapped_entry["args"][1:]],
        cwd=str(tmp_path),
        input=stdin_rpc,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
        check=False,
    )
    assert upg_proc.returncode == 0, upg_proc.stderr
    upg_out = json.loads(upg_proc.stdout.strip())
    assert upg_out["result"]["source"] == "FROM_NPX_FALLBACK"
    assert "--upgrade-mcp" not in upg_out["result"]["argv"]

    # 3) Empty/broken cache bin falls back cleanly to npx-cli.js
    cached_bin.write_text("", encoding="utf-8")
    fb_proc = subprocess.run(
        [str(fake_node), *wrapped_entry["args"]],
        cwd=str(tmp_path),
        input=stdin_rpc,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
        check=False,
    )
    assert fb_proc.returncode == 0, fb_proc.stderr
    fb_out = json.loads(fb_proc.stdout.strip())
    assert fb_out["result"]["source"] == "FROM_NPX_FALLBACK"

    # 4) Windows .cmd & / ! sanitization via launcher
    win_cmd_cache = tmp_path / "win_local"
    win_bin_dir = win_cmd_cache / "npm-cache" / "_npx" / "w1" / "node_modules" / ".bin"
    win_pkg_dir = win_cmd_cache / "npm-cache" / "_npx" / "w1" / "node_modules" / "chrome-devtools-mcp"
    win_bin_dir.mkdir(parents=True)
    win_pkg_dir.mkdir(parents=True)
    (win_cmd_cache / "npm-cache" / "_npx" / "w1" / "package.json").write_text(
        '{"dependencies":{"chrome-devtools-mcp":"^1.16.0"}}', encoding="utf-8"
    )
    (win_pkg_dir / "package.json").write_text('{"name":"chrome-devtools-mcp","version":"1.16.0"}', encoding="utf-8")
    (win_bin_dir / "chrome-devtools-mcp.cmd").write_text("@echo off\r\n", encoding="utf-8")
    win_probe = subprocess.run(
        [
            str(fake_node),
            "--input-type=module",
            "-e",
            f"""
            import * as m from {json.dumps((SCRIPTS_DIR / "tdq_mcp_launcher.mjs").resolve().as_uri())};
            const out = {{}};
            for (const bad of ['--workspace=C:\\\\R&D', '--arg=boom!']) {{
              try {{
                m.buildSpawnSpec('npx', ['-y', 'chrome-devtools-mcp@latest', bad], 'win32', 'agent-lsp', null, {json.dumps(str(fake_node))}, {{ LOCALAPPDATA: {json.dumps(str(win_cmd_cache))}, PATH: '' }}, 'C:\\\\work');
                out[bad] = false;
              }} catch {{ out[bad] = true; }}
            }}
            console.log(JSON.stringify(out));
            """,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=dict(os.environ, TDQ_LOG="0"),
        timeout=15,
        check=False,
    )
    assert win_probe.returncode == 0, win_probe.stderr
    assert json.loads(win_probe.stdout) == {"--workspace=C:\\R&D": True, "--arg=boom!": True}


def test_chrome_launch_args_per_os_keychain_flags() -> None:
    """_chrome_launch_args appends mock-keychain flags on Darwin, basic store on Linux, none on Windows."""
    with mock.patch("tdq_devtool_mcp.platform.system", return_value="Darwin"):
        darwin_args = dtm._chrome_launch_args("/usr/bin/chrome", 9222, "/tmp/prof")
    assert "--use-mock-keychain" in darwin_args
    assert "--password-store=basic" in darwin_args

    with mock.patch("tdq_devtool_mcp.platform.system", return_value="Linux"):
        linux_args = dtm._chrome_launch_args("/usr/bin/chrome", 9222, "/tmp/prof")
    assert "--password-store=basic" in linux_args
    assert "--use-mock-keychain" not in linux_args

    with mock.patch("tdq_devtool_mcp.platform.system", return_value="Windows"):
        win_args = dtm._chrome_launch_args("C:\\chrome.exe", 9222, "C:\\prof")
    assert "--use-mock-keychain" not in win_args
    assert "--password-store=basic" not in win_args
