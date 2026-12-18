#!/usr/bin/env python3
"""Behavior tests for AGY-Native v2.0.0 installer, manifests, sync filter, and simulate_verify."""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

WORKTREE_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = WORKTREE_ROOT / "tools"
SCRIPTS_DIR = WORKTREE_ROOT / "scripts"
PLUGIN_SRC = WORKTREE_ROOT / "plugins" / "tdq-workflow-agy"
for _path in (str(WORKTREE_ROOT), str(TOOLS_DIR), str(SCRIPTS_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import install
import install_agy_plugin
import tdq_simulate_verify as sim_verify
from patches import agy_manifests, common_utils


def _isolate_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Keep all installer state, backups, and home paths strictly inside tmp_path."""
    fake_home = tmp_path / "fake_home"
    state_dir = tmp_path / "plugin_data"
    fake_home.mkdir(parents=True, exist_ok=True)
    state_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("TDQ_KHONG_CHAM_MAY", "1")
    monkeypatch.setenv("TDQ_SETUP_STATE_DIR", str(state_dir))
    monkeypatch.setenv("HOME", str(fake_home))
    monkeypatch.setenv("USERPROFILE", str(fake_home))
    monkeypatch.delenv("PLUGIN_DATA", raising=False)
    return state_dir


def _collect_hook_commands(hooks_data: dict) -> list[str]:
    """Return every parsed hook `command` string in a compiled AGY hooks.json dict."""
    cmds: list[str] = []
    for group in hooks_data.values():
        if not isinstance(group, dict):
            continue
        for key, value in group.items():
            if key == "enabled" or not isinstance(value, list):
                continue
            for item in value:
                if isinstance(item, dict) and isinstance(item.get("hooks"), list):
                    cmds.extend(str(h.get("command", "")) for h in item["hooks"] if isinstance(h, dict))
                elif isinstance(item, dict) and "command" in item:
                    cmds.append(str(item["command"]))
    return cmds


def _count_hook_entries(hooks_data: dict) -> tuple[set[str], int]:
    """Return `(event_names, total_command_entries)` for a compiled AGY hooks.json dict."""
    events: set[str] = set()
    for group in hooks_data.values():
        if not isinstance(group, dict):
            continue
        for key, value in group.items():
            if key != "enabled" and isinstance(value, list):
                events.add(key)
    return events, len(_collect_hook_commands(hooks_data))


def _make_sample_plugin_src(tmp_path: Path, *, bin_placeholder: str | None = None) -> Path:
    """Create a self-contained v2 plugin source tree with a dummy __pycache__/foo.pyc."""
    src = tmp_path / "src_plugin"
    (src / "scripts" / "__pycache__").mkdir(parents=True, exist_ok=True)
    (src / "bin").mkdir(parents=True, exist_ok=True)
    agy_manifests.generate_plugin_json(src)
    agy_manifests.generate_hooks_json(src, bin_cmd=bin_placeholder)
    agy_manifests.generate_mcp_config(src)
    (src / "scripts" / "sample.py").write_text("VALUE = 1\n", encoding="utf-8")
    (src / "scripts" / "__pycache__" / "foo.pyc").write_bytes(b"\x00pyc-junk")
    real_win_bin = PLUGIN_SRC / "bin" / "tdq-dispatch.exe"
    real_mac_arm = PLUGIN_SRC / "bin" / "tdq-dispatch-darwin-arm64"
    real_mac_x64 = PLUGIN_SRC / "bin" / "tdq-dispatch-darwin-x64"
    real_lin_x64 = PLUGIN_SRC / "bin" / "tdq-dispatch-linux-x86_64"
    if os.name == "nt" and real_win_bin.is_file():
        shutil.copy2(real_win_bin, src / "bin" / "tdq-dispatch.exe")
    elif sys.platform == "darwin" and real_mac_arm.is_file():
        shutil.copy2(real_mac_arm, src / "bin" / "tdq-dispatch-darwin-arm64")
        if real_mac_x64.is_file():
            shutil.copy2(real_mac_x64, src / "bin" / "tdq-dispatch-darwin-x64")
    elif sys.platform.startswith("linux") and real_lin_x64.is_file():
        shutil.copy2(real_lin_x64, src / "bin" / "tdq-dispatch-linux-x86_64")
    else:
        (src / "bin" / ("tdq-dispatch.exe" if os.name == "nt" else "tdq-dispatch")).write_bytes(b"stub")
    return src


def test_sync_tree_inplace_filters_pyc_and_deletes_stale_caches(tmp_path: Path) -> None:
    """sync_tree_inplace excludes __pycache__/*.pyc from src and deletes stale caches in dst."""
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    (src / "scripts" / "__pycache__").mkdir(parents=True)
    (src / ".pytest_cache").mkdir(parents=True)
    (src / ".ruff_cache").mkdir(parents=True)
    (src / "scripts" / "ok.py").write_text("x = 1\n", encoding="utf-8")
    (src / "scripts" / "__pycache__" / "ok.cpython-312.pyc").write_bytes(b"pyc")
    (src / "scripts" / "top.pyo").write_bytes(b"pyo")
    (src / ".pytest_cache" / "state").write_text("cache", encoding="utf-8")
    (src / ".ruff_cache" / "state").write_text("cache", encoding="utf-8")

    (dst / "scripts" / "__pycache__").mkdir(parents=True)
    (dst / "scripts" / "__pycache__" / "stale.pyc").write_bytes(b"old-pyc")
    (dst / "scripts" / "stale_root.pyc").write_bytes(b"old-root-pyc")

    copied = common_utils.sync_tree_inplace(src, dst)
    assert copied == 1
    assert (dst / "scripts" / "ok.py").is_file()
    assert list(dst.rglob("*.pyc")) == []
    assert list(dst.rglob("*.pyo")) == []
    assert not (dst / "scripts" / "__pycache__").exists()
    assert not (dst / ".pytest_cache").exists()
    assert not (dst / ".ruff_cache").exists()


def test_sync_tree_inplace_rotates_locked_windows_exe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """On Windows PermissionError when overwriting an .exe, rename target to <name>.old.<pid>."""
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    (src / "bin").mkdir(parents=True)
    (dst / "bin").mkdir(parents=True)
    (src / "bin" / "tdq-dispatch.exe").write_bytes(b"new-exe-bytes")
    (dst / "bin" / "tdq-dispatch.exe").write_bytes(b"old-exe-bytes")
    stale_old = dst / "bin" / "tdq-dispatch.exe.old.999999"
    stale_old.write_bytes(b"ancient-exe")

    real_copy2 = common_utils.shutil.copy2
    calls = {"n": 0}

    def _flaky_copy2(s, d, *args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1 and str(d).endswith(".exe"):
            raise PermissionError("WinError 32 simulated lock")
        return real_copy2(s, d, *args, **kwargs)

    monkeypatch.setattr(common_utils.os, "name", "nt")
    monkeypatch.setattr(common_utils.shutil, "copy2", _flaky_copy2)

    copied = common_utils.sync_tree_inplace(src, dst)
    assert copied == 1
    assert (dst / "bin" / "tdq-dispatch.exe").read_bytes() == b"new-exe-bytes"
    assert not stale_old.exists()
    rotated = dst / "bin" / f"tdq-dispatch.exe.old.{os.getpid()}"
    assert rotated.is_file()
    assert rotated.read_bytes() == b"old-exe-bytes"


def test_agy_manifests_v2_plugin_and_hooks_json(tmp_path: Path) -> None:
    """agy_manifests generates v2.10.0 plugin.json and strictly 5 hooks across 3 events."""
    assert agy_manifests.PLUGIN_VERSION == "2.10.0"

    agy_manifests.generate_plugin_json(tmp_path)
    plugin_data = json.loads((tmp_path / "plugin.json").read_text(encoding="utf-8"))
    ref_plugin = json.loads((PLUGIN_SRC / "plugin.json").read_text(encoding="utf-8"))
    assert plugin_data == ref_plugin

    agy_manifests.generate_hooks_json(tmp_path, bin_cmd="<INSTALLER_BIN>")
    hooks_raw = (tmp_path / "hooks.json").read_text(encoding="utf-8")
    hooks_data = json.loads(hooks_raw)
    events, total = _count_hook_entries(hooks_data)
    assert events == {"SessionStart", "PreToolUse", "Stop"}
    assert total == 5
    assert "tdq_hook_launcher.mjs" not in hooks_raw
    for banned in ("PostToolUse", "PreInvocation", "PostInvocation"):
        assert banned not in hooks_raw
    assert "<INSTALLER_BIN> --event SessionStart --silent-on-idle" in hooks_raw
    assert "<INSTALLER_BIN> --event PreToolUse --profile guided --edit-guard" in hooks_raw
    assert "<INSTALLER_BIN> --event PreToolUse --profile guided --shell-guard" in hooks_raw
    assert "<INSTALLER_BIN> --event PreToolUse --profile guided --mcp-guard" in hooks_raw
    assert "<INSTALLER_BIN> --event Stop --deep-only" in hooks_raw


def test_install_agy_plugin_e2e_pyc_free_hooks_gemini_strip_and_backup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Installer strips .pyc, writes OS-correct v2 hooks, strips GEMINI.md, and creates backup."""
    state_dir = _isolate_env(monkeypatch, tmp_path)
    src = _make_sample_plugin_src(tmp_path, bin_placeholder="<INSTALLER_BIN>")
    dst = tmp_path / "installed_plugin"
    gemini_md = tmp_path / "GEMINI.md"
    gemini_md.write_text(
        "<!-- TDQ:TOOLS -->\n## Legacy Block\n- old rule\n<!-- /TDQ:TOOLS -->\n\n"
        "## Ngôn ngữ trong chat\n\n- Luôn trình bày trong chat bằng tiếng Việt.\n",
        encoding="utf-8",
    )

    monkeypatch.setenv("TDQ_LOG", "1")
    rc1 = install_agy_plugin.main([
        "--src", str(src),
        "--target", str(dst),
        "--gemini-md", str(gemini_md),
        "--skip-rtk",
        "--skip-caveman",
        "--backup",
    ])
    captured1 = capsys.readouterr()
    assert rc1 == 0
    assert re.search(r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\]", captured1.err)
    res1 = json.loads(captured1.out)
    assert res1["gemini_md_cleaned"] is True
    assert list(dst.rglob("*.pyc")) == []

    hooks_raw = (dst / "hooks.json").read_text(encoding="utf-8")
    hooks_data = json.loads(hooks_raw)
    events, total = _count_hook_entries(hooks_data)
    cmds = _collect_hook_commands(hooks_data)
    assert events == {"SessionStart", "PreToolUse", "Stop"}
    assert total <= 5
    expected_bin = "bin\\tdq-dispatch.exe" if os.name == "nt" else "./bin/tdq-dispatch"
    assert f"{expected_bin} --event SessionStart --silent-on-idle" in cmds
    assert f"{expected_bin} --event PreToolUse --profile guided --edit-guard" in cmds
    assert f"{expected_bin} --event PreToolUse --profile guided --shell-guard" in cmds
    assert f"{expected_bin} --event PreToolUse --profile guided --mcp-guard" in cmds
    assert f"{expected_bin} --event Stop --deep-only" in cmds
    assert "tdq_hook_launcher.mjs" not in hooks_raw
    assert "<INSTALLER_BIN>" not in hooks_raw

    cleaned_gemini = gemini_md.read_text(encoding="utf-8")
    assert "<!-- TDQ:TOOLS -->" not in cleaned_gemini
    assert "<!-- /TDQ:TOOLS -->" not in cleaned_gemini
    assert "## Ngôn ngữ trong chat" in cleaned_gemini
    assert "Luôn trình bày trong chat bằng tiếng Việt." in cleaned_gemini

    # Second run with --backup and TDQ_LOG=0 creates backup outside dst and emits zero stderr
    monkeypatch.setenv("TDQ_LOG", "0")
    rc2 = install_agy_plugin.main([
        "--src", str(src),
        "--target", str(dst),
        "--gemini-md", str(gemini_md),
        "--skip-rtk",
        "--skip-caveman",
        "--backup",
    ])
    captured2 = capsys.readouterr()
    assert rc2 == 0
    assert captured2.err == ""
    res2 = json.loads(captured2.out)
    assert res2["gemini_md_cleaned"] is False
    backup_path = Path(res2["backup_path"])
    assert backup_path.is_dir()
    assert state_dir.resolve() in backup_path.resolve().parents
    assert dst.resolve() not in backup_path.resolve().parents


def test_smoke_test_and_posix_prefix_specialization(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """smoke_test_rust_binary uses SessionStart --silent-on-idle and POSIX rewrites <INSTALLER_BIN>."""
    fake_bin = tmp_path / "tdq-dispatch.exe"
    fake_bin.write_bytes(b"stub")
    ok_proc = subprocess.CompletedProcess([str(fake_bin)], 0, stdout="{}\n", stderr="")
    with mock.patch.object(install_agy_plugin.subprocess, "run", return_value=ok_proc) as run_mock:
        assert install_agy_plugin.smoke_test_rust_binary(fake_bin) is True
    assert run_mock.call_args[0][0] == [str(fake_bin), "--event", "SessionStart", "--silent-on-idle"]
    assert run_mock.call_args[1]["input"] == "{}"

    posix_dst = tmp_path / "posix_plugin"
    (posix_dst / "bin").mkdir(parents=True)
    (posix_dst / "scripts").mkdir(parents=True)
    agy_manifests.generate_hooks_json(posix_dst, bin_cmd="<INSTALLER_BIN>")
    (posix_dst / "bin" / "tdq-dispatch-linux-x86_64").write_bytes(b"elf")
    with mock.patch.object(install_agy_plugin.os, "name", "posix"), mock.patch.object(
        install_agy_plugin.sys, "platform", "linux"
    ), mock.patch.object(install_agy_plugin, "smoke_test_rust_binary", return_value=True):
        st = install_agy_plugin._ensure_binary_executable_and_hooks(posix_dst)
    assert st["direct_binary"] is True
    hooks_text = (posix_dst / "hooks.json").read_text(encoding="utf-8")
    assert "./bin/tdq-dispatch --event SessionStart --silent-on-idle" in hooks_text
    assert "./bin/tdq-dispatch --event PreToolUse --profile guided --edit-guard" in hooks_text
    assert "<INSTALLER_BIN>" not in hooks_text


def test_gemini_md_dry_guard_skips_non_temp_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Under TDQ_KHONG_CHAM_MAY=1, non-temp GEMINI.md path is never modified."""
    monkeypatch.setenv("TDQ_KHONG_CHAM_MAY", "1")
    outside_gemini = WORKTREE_ROOT / "README.md"
    with mock.patch("tdq_setup.strip_tdq_block_from_gemini_md") as strip_mock:
        cleaned = install_agy_plugin._clean_legacy_gemini_md(PLUGIN_SRC, outside_gemini)
    assert cleaned is False
    strip_mock.assert_not_called()


def test_simulate_verify_v2_events_agents_and_reviewer_guard(tmp_path: Path) -> None:
    """tdq_simulate_verify enforces 3 v2 events, 4 agents, and read-only tdq-reviewer tools."""
    assert sim_verify.LIFECYCLE_EVENTS == ("SessionStart", "PreToolUse", "Stop")
    assert sim_verify.HOT_EVENTS == frozenset({"SessionStart", "PreToolUse", "Stop"})
    assert sim_verify.EXPECTED_AGENTS == (
        "tdq-explorer.md",
        "tdq-implementer.md",
        "tdq-qc-tester.md",
        "tdq-reviewer.md",
    )

    # Real compiled agents must all validate cleanly
    for agent_name in sim_verify.EXPECTED_AGENTS:
        assert sim_verify._validate_agent_markdown(PLUGIN_SRC / "agents" / agent_name, require_tools=True)

    # tdq-reviewer.md declaring edit_file, write_file, or run_command MUST be rejected
    for forbidden_tool in ("edit_file", "write_file", "run_command"):
        bad_reviewer = tmp_path / "tdq-reviewer.md"
        bad_reviewer.write_text(
            "---\n"
            "name: tdq-reviewer\n"
            "description: Bad reviewer with write/shell tool.\n"
            f"tools: [read_file, {forbidden_tool}, send_message]\n"
            "model: inherit\n"
            "---\n\n"
            "# Reviewer\n",
            encoding="utf-8",
        )
        assert sim_verify._validate_agent_markdown(bad_reviewer, require_tools=True) is False

    # _validate_manifest_files checks bundle_root without expecting .claude-plugin/
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    agy_manifests.generate_plugin_json(bundle)
    agy_manifests.generate_hooks_json(bundle)
    agy_manifests.generate_mcp_config(bundle)
    assert sim_verify._validate_manifest_files("repo", bundle, tmp_path) == []

    # Verify v2 flags in _hook_cmd_for_event
    fake_rust = tmp_path / "tdq-dispatch.exe"
    _, cmd_ss = sim_verify._hook_cmd_for_event(PLUGIN_SRC, "SessionStart", fake_rust)
    _, cmd_pt = sim_verify._hook_cmd_for_event(PLUGIN_SRC, "PreToolUse", fake_rust)
    _, cmd_st = sim_verify._hook_cmd_for_event(PLUGIN_SRC, "Stop", fake_rust)
    assert cmd_ss == [str(fake_rust), "--event", "SessionStart", "--silent-on-idle"]
    assert cmd_pt == [str(fake_rust), "--event", "PreToolUse", "--profile", "guided", "--edit-guard"]
    assert cmd_st == [str(fake_rust), "--event", "Stop", "--deep-only"]


def _count_ast_violations(py_path: Path, only_names: set[str] | None = None) -> list[str]:
    """Check Python functions in `py_path` against <= 50 LOC and cyclomatic <= 10."""
    tree = ast.parse(py_path.read_text(encoding="utf-8"))
    bad: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if only_names is not None and node.name not in only_names:
                continue
            loc = (node.end_lineno or node.lineno) - node.lineno + 1
            cyc = 1 + sum(
                1 for sub in ast.walk(node)
                if (sub is node or not isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)))
                and isinstance(sub, (ast.If, ast.IfExp, ast.While, ast.For, ast.AsyncFor, ast.ExceptHandler))
            )
            if loc > 50 or cyc > 10:
                bad.append(f"{node.name}:loc={loc},cyc={cyc}")
    return bad


def _isolate_full_mcp_home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, dry: str) -> Path:
    """Point HOME/USERPROFILE/TDQ_SETUP_STATE_DIR at tmp_path and set dry-run flag."""
    home = tmp_path / "user_home"
    home.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("TDQ_SETUP_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("TDQ_KHONG_CHAM_MAY", dry)
    monkeypatch.setenv("TDQ_LOG", "0")
    monkeypatch.delenv("PLUGIN_DATA", raising=False)
    return home


def test_install_py_full_mcp_flags_dry_run_and_backward_compat(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """install.py supports --with-full-mcp/--skip-full-mcp/--chrome-workspace-mode and dry-run."""
    ns = install._build_arg_parser().parse_args(["--with-full-mcp", "--chrome-workspace-mode", "safe_drives_plus_cwd"])
    assert ns.with_full_mcp is True and ns.skip_full_mcp is False
    assert ns.chrome_workspace_mode == "safe_drives_plus_cwd"
    assert install._build_arg_parser().parse_args([]).chrome_workspace_mode == "all_drives"

    home = _isolate_full_mcp_home(monkeypatch, tmp_path, dry="0")
    src = _make_sample_plugin_src(tmp_path, bin_placeholder="<INSTALLER_BIN>")
    dst = tmp_path / "installed_plugin"
    with mock.patch.object(sys, "argv", ["install.py", "--src", str(src), "--target", str(dst), "--dry-run", "--with-full-mcp", "--skip-rtk", "--skip-caveman"]):
        assert install.main() == 0
    out_dry = capsys.readouterr()
    assert "[DRY-RUN]" in out_dry.out
    assert "all_drives" in out_dry.out
    assert out_dry.err == ""
    assert not (home / ".tdq" / "chrome-devtools.json").exists()
    assert not (home / ".gemini" / "config" / "mcp_config.json").exists()

    # TDQ_KHONG_CHAM_MAY=1 without --dry-run must also simulate & write 0 bytes to user MCP configs
    monkeypatch.setenv("TDQ_KHONG_CHAM_MAY", "1")
    with mock.patch.object(install, "smoke_test_rust_binary", return_value=True), mock.patch.object(
        install, "_run_agy_command", return_value=subprocess.CompletedProcess(["agy"], 0, "{}", "")
    ), mock.patch.object(
        sys, "argv", ["install.py", "--src", str(src), "--target", str(dst), "--no-enable", "--skip-rtk", "--skip-caveman", "--with-full-mcp"]
    ):
        assert install.main() == 0
    assert "[DRY-RUN]" in capsys.readouterr().out
    assert not (home / ".tdq" / "chrome-devtools.json").exists()
    monkeypatch.setenv("TDQ_KHONG_CHAM_MAY", "0")

    with mock.patch.object(install, "smoke_test_rust_binary", return_value=True), mock.patch.object(
        install, "_run_agy_command", return_value=subprocess.CompletedProcess(["agy"], 0, "{}", "")
    ), mock.patch.object(
        sys, "argv", ["install.py", "--src", str(src), "--target", str(dst), "--no-enable", "--skip-rtk", "--skip-caveman"]
    ):
        assert install.main() == 0
    assert not (home / ".tdq" / "chrome-devtools.json").exists()
    assert not (home / ".gemini" / "config" / "mcp_config.json").exists()


def test_install_py_full_mcp_live_sync_warns_and_keeps_plugin_portable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """install.py --with-full-mcp configures user MCP, cleans stale locks, and keeps bundle portable."""
    home = _isolate_full_mcp_home(monkeypatch, tmp_path, dry="0")
    stale_dir = home / "ChromeDevProfile"
    stale_dir.mkdir(parents=True)
    stale_cookie = stale_dir / "SingletonCookie"
    stale_cookie.write_text("stale", encoding="utf-8")
    try:
        os.symlink("localhost-999999", stale_dir / "SingletonLock")
    except OSError:
        pytest.skip("symlinks unsupported on this filesystem")

    src = _make_sample_plugin_src(tmp_path, bin_placeholder="<INSTALLER_BIN>")
    dst = tmp_path / "installed_live"
    with mock.patch.object(install, "smoke_test_rust_binary", return_value=True), mock.patch.object(
        install, "_run_agy_command", return_value=subprocess.CompletedProcess(["agy"], 0, "{}", "")
    ), mock.patch("tdq_devtool_mcp._is_pid_alive", return_value=False), mock.patch.object(
        sys, "argv", ["install.py", "--src", str(src), "--target", str(dst), "--no-enable", "--skip-rtk", "--skip-caveman", "--with-full-mcp"]
    ):
        rc = install.main()
    cap = capsys.readouterr()
    assert rc == 0
    assert cap.err == ""
    assert "all_drives" in cap.out and "C:/" in cap.out
    assert (home / ".tdq" / "chrome-devtools.json").is_file()
    user_mcp = json.loads((home / ".gemini" / "config" / "mcp_config.json").read_text(encoding="utf-8"))
    assert "--memoryDebugging" in user_mcp["mcpServers"]["chrome-devtools"]["args"]
    assert not stale_cookie.exists()
    plugin_mcp_raw = (dst / "mcp_config.json").read_text(encoding="utf-8")
    assert "--memoryDebugging" not in plugin_mcp_raw
    assert not sim_verify._PERSONAL_PATH_RE.search(plugin_mcp_raw)


def test_install_agy_plugin_full_mcp_flags_receipt_and_dry_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """install_agy_plugin.py supports --with-full-mcp/--skip-full-mcp/--chrome-workspace-mode."""
    ns = install_agy_plugin.parse_args(["--with-full-mcp", "--chrome-workspace-mode", "scoped"])
    assert ns.with_full_mcp is True and ns.skip_full_mcp is False and ns.chrome_workspace_mode == "scoped"

    home = _isolate_full_mcp_home(monkeypatch, tmp_path, dry="0")
    src = _make_sample_plugin_src(tmp_path, bin_placeholder="<INSTALLER_BIN>")
    dst = tmp_path / "agy_dst"
    rc_dry = install_agy_plugin.main([
        "--src", str(src), "--target", str(dst), "--dry-run", "--with-full-mcp", "--skip-rtk", "--skip-caveman"
    ])
    cap_dry = capsys.readouterr()
    assert rc_dry == 0 and cap_dry.err == ""
    dry_json = json.loads(cap_dry.out)
    assert dry_json["full_mcp"]["would_configure"] is True
    assert "all_drives" in dry_json["full_mcp"]["security_warning"]
    assert not (home / ".tdq" / "chrome-devtools.json").exists()

    rc_skip = install_agy_plugin.main([
        "--src", str(src), "--target", str(dst), "--with-full-mcp", "--skip-full-mcp", "--skip-rtk", "--skip-caveman"
    ])
    skip_json = json.loads(capsys.readouterr().out)
    assert rc_skip == 0 and skip_json["full_mcp"]["skipped"] is True
    assert not (home / ".tdq" / "chrome-devtools.json").exists()

    rc_live = install_agy_plugin.main([
        "--src", str(src), "--target", str(dst), "--with-full-mcp", "--chrome-workspace-mode", "safe_drives_plus_cwd", "--skip-rtk", "--skip-caveman"
    ])
    cap_live = capsys.readouterr()
    assert rc_live == 0 and cap_live.err == ""
    live_json = json.loads(cap_live.out)
    assert live_json["full_mcp"]["configured"] is True
    assert live_json["full_mcp"]["workspace_mode"] == "safe_drives_plus_cwd"
    cfg_data = json.loads((home / ".tdq" / "chrome-devtools.json").read_text(encoding="utf-8"))
    assert cfg_data["workspace_mode"] == "safe_drives_plus_cwd"
    assert "--memoryDebugging" not in cfg_data["extra_args"]
    plugin_mcp_raw = (dst / "mcp_config.json").read_text(encoding="utf-8")
    assert "--memoryDebugging" not in plugin_mcp_raw
    assert _count_ast_violations(
        WORKTREE_ROOT / "install.py",
        only_names={"_import_devtool_mcp", "_apply_full_mcp_sync", "_run_full_mcp_live", "_handle_full_mcp_trigger", "_build_arg_parser", "main"},
    ) == []
    assert _count_ast_violations(
        WORKTREE_ROOT / "tools" / "install_agy_plugin.py",
        only_names={"_import_devtool_mcp", "_apply_full_mcp_live", "_handle_full_mcp", "parse_args", "_run_dry_run", "_run_post_copy_addons", "main"},
    ) == []
