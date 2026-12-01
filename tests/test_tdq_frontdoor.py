#!/usr/bin/env python3
"""Tests for the unified `tdq` multi-call Rust front-door CLI and installer alias."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.xdist_group("serial_cargo")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import install as tdq_install  # noqa: E402


def _ensure_release_binary() -> Path:
    manifest = ROOT / "hooks" / "rust" / "tdq-dispatch" / "Cargo.toml"
    bin_name = "tdq-dispatch.exe" if platform.system() == "Windows" else "tdq-dispatch"
    exe = ROOT / "hooks" / "rust" / "tdq-dispatch" / "target" / "release" / bin_name
    subprocess.run(
        ["cargo", "build", "--release", "--manifest-path", str(manifest)],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert exe.is_file()
    return exe


def _tdq_alias_in(tmp_path: Path) -> Path:
    release_exe = _ensure_release_binary()
    alias_name = "tdq.exe" if platform.system() == "Windows" else "tdq"
    alias = tmp_path / alias_name
    shutil.copy2(release_exe, alias)
    if platform.system() != "Windows":
        alias.chmod(0o755)
    return alias


def test_tdq_frontdoor_version_help_and_group_c_passthrough(tmp_path: Path) -> None:
    tdq_bin = _tdq_alias_in(tmp_path)
    env = dict(os.environ, TDQ_LOG="0", TDQ_PLUGIN_ROOT=str(ROOT / "plugins" / "tdq-workflow-agy"))

    ver = subprocess.run([str(tdq_bin), "--version"], env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(ROOT))
    assert ver.returncode == 0
    assert "tdq-dispatch" in ver.stdout

    hlp = subprocess.run([str(tdq_bin), "--help"], env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(ROOT))
    assert hlp.returncode == 0
    assert "Usage: tdq <group>" in hlp.stdout

    state_proj = tmp_path / "state_proj"
    (state_proj / "docs" / "tdq").mkdir(parents=True)
    init_p = subprocess.run([str(tdq_bin), "state", "init", "2026-12-01-0001-fd", "full"], env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(state_proj))
    assert init_p.returncode == 0, init_p.stderr
    set_p = subprocess.run([str(tdq_bin), "state", "set", "phase=implement"], env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(state_proj))
    assert set_p.returncode == 0, set_p.stderr
    st = subprocess.run([str(tdq_bin), "state", "get", "phase"], env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(state_proj))
    assert st.returncode == 0
    assert st.stdout.strip() == "implement"

    grp_c = subprocess.run([str(tdq_bin), "test", "--help"], env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(ROOT))
    assert grp_c.returncode == 0
    assert "vung-cham" in grp_c.stdout or "usage:" in grp_c.stdout.lower()


def test_tdq_frontdoor_respects_tdq_rust_cli_zero_without_recursion(tmp_path: Path) -> None:
    tdq_bin = _tdq_alias_in(tmp_path)
    proj = tmp_path / "proj"
    (proj / "skills" / "tdq-demo" / "references").mkdir(parents=True)
    (proj / "docs" / "tdq").mkdir(parents=True)
    (proj / "docs" / "tdq" / "token-budget.json").write_text("{}", encoding="utf-8")
    env = dict(
        os.environ,
        TDQ_LOG="0",
        TDQ_RUST_CLI="0",
        TDQ_PLUGIN_ROOT=str(ROOT / "plugins" / "tdq-workflow-agy"),
    )
    proc = subprocess.run(
        [str(tdq_bin), "budget", "--kiem", "--goc", str(proj)],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(proj),
    )
    assert proc.returncode == 0
    assert proc.stderr == ""


def test_install_tdq_cli_alias_creates_sibling_and_local_bin(tmp_path: Path) -> None:
    release_exe = _ensure_release_binary()
    installed = tmp_path / "installed_plugin"
    (installed / "bin").mkdir(parents=True)
    native_name = "tdq-dispatch.exe" if platform.system() == "Windows" else "tdq-dispatch"
    native_dest = installed / "bin" / native_name
    shutil.copy2(release_exe, native_dest)
    local_bin = tmp_path / "local_bin"

    alias = tdq_install._install_tdq_cli_alias(native_dest, installed, local_bin_dir=local_bin)
    alias_name = "tdq.exe" if platform.system() == "Windows" else "tdq"
    assert alias is not None and alias.exists()
    assert (installed / "bin" / alias_name).is_file()
    assert (local_bin / alias_name).exists()
