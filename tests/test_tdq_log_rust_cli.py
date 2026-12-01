"""Tests verifying TDQ_LOG default-on ISO-8601 logging and TDQ_LOG=0 muting across `tdq` Rust CLI subcommands."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
EXE_NAME = "tdq.exe" if os.name == "nt" else "tdq"
ISO_PREFIX_RE = re.compile(r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")


def _resolve_rust_binary() -> Path:
    """Locate compiled host Rust binary without falling back to mocked commands."""
    if os.name == "nt":
        candidates = [
            ROOT / "plugins" / "tdq-workflow-agy" / "bin" / "tdq-dispatch.exe",
            ROOT / "bin" / "tdq-dispatch.exe",
        ]
    elif os.uname().sysname.lower() == "darwin":
        candidates = [
            ROOT / "plugins" / "tdq-workflow-agy" / "bin" / "tdq-dispatch-darwin-arm64",
            ROOT / "bin" / "tdq-dispatch-darwin-arm64",
        ]
    else:
        candidates = [
            ROOT / "plugins" / "tdq-workflow-agy" / "bin" / "tdq-dispatch-linux-x86_64",
            ROOT / "bin" / "tdq-dispatch-linux-x86_64",
        ]
    for cand in candidates:
        if cand.is_file():
            return cand
    raise AssertionError(f"Missing compiled tdq-dispatch binary in {candidates}")


@pytest.fixture()
def isolated_tdq_env(tmp_path: Path) -> tuple[Path, Path]:
    """Create isolated temp project containing a `tdq` multi-call front-door binary."""
    proj = tmp_path / "proj"
    (proj / "docs" / "tdq" / "spec").mkdir(parents=True)
    (proj / "docs" / "tdq" / "plan").mkdir(parents=True)
    (proj / "docs" / "workinglog").mkdir(parents=True)
    (proj / "scripts").mkdir(parents=True)
    shutil.copy2(ROOT / "scripts" / "tdq_archify.py", proj / "scripts" / "tdq_archify.py")
    (proj / "docs" / "tdq" / "state.json").write_text(
        json.dumps(
            {
                "schema_version": 6,
                "active_request": "2026-12-01-0001-log-test",
                "loai_request": "full",
                "phase": "implement",
                "work_kind": "build",
                "doc_lang": "vi",
                "muc_qc": "full",
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    (proj / "CHANGELOG.md").write_text("# Changelog\n\n- Test entry.\n", encoding="utf-8")
    (proj / "docs" / "sample.md").write_text("# Mẫu kiểm thử\n\nNội dung hợp lệ.\n", encoding="utf-8")
    (proj / "docs" / "tdq" / "plan" / "2026-12-01-0001-log-test.md").write_text(
        "# PLAN — Test\n\n## P1\n- [ ] **T1.1** (e5m) Demo — Test: `echo ok`\n  - Chạm: `docs/sample.md`\n",
        encoding="utf-8",
    )
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    tdq_bin = bin_dir / EXE_NAME
    shutil.copy2(_resolve_rust_binary(), tdq_bin)
    if os.name != "nt":
        tdq_bin.chmod(0o755)
    return tdq_bin, proj


def _run_tdq(tdq_bin: Path, proj: Path, args: list[str], tdq_log: str | None) -> subprocess.CompletedProcess[str]:
    """Invoke `tdq` with explicit `TDQ_LOG` state (`None` clears `TDQ_LOG`)."""
    env = dict(os.environ)
    env["TDQ_PROJECT_DIR"] = str(proj)
    env["TDQ_RUST_CLI"] = "1"
    env.pop("TDQ_HOOK_ENGINE", None)
    env["TDQ_LOG"] = "" if tdq_log is None else tdq_log
    if tdq_log is None:
        env.pop("TDQ_LOG", None)
    return subprocess.run(
        [str(tdq_bin), *args],
        cwd=str(proj),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=15,
    )


@pytest.mark.parametrize(
    "args,expects_iso_when_enabled",
    [
        (["state", "get", "phase"], False),
        (["state", "set", "muc_qc=full"], False),
        (["mcp", "check", "--server", "lsp", "--tool", "find_symbol"], True),
        (["budget", "--kiem", "--goc", str(ROOT)], True),
        (["skill", "--match", "rust cli", "--json"], True),
        (["archify", "status", "--json"], True),
        (["doc", "url", "docs/sample.md"], True),
        (["lint", "CHANGELOG.md"], True),
        (["timing", "status"], True),
        (["finish", "--files", "docs/sample.md", "--log", "log test", "--phase", "implement"], True),
        (["team", "assign"], True),
        (["archify", "check"], True),
    ],
)
def test_tdq_cli_respects_tdq_log_modes(
    isolated_tdq_env: tuple[Path, Path],
    args: list[str],
    expects_iso_when_enabled: bool,
) -> None:
    """Every `tdq` command emits 0 stderr bytes on TDQ_LOG=0 and ISO-8601 logs otherwise."""
    tdq_bin, proj = isolated_tdq_env
    if args[:2] == ["budget", "--kiem"]:
        args = ["budget", "--kiem", "--goc", str(ROOT)]
    if args[:2] in (["archify", "status"], ["archify", "check"]):
        run_cwd = ROOT
    else:
        run_cwd = proj

    env_muted = dict(os.environ, TDQ_LOG="0", TDQ_PROJECT_DIR=str(proj), TDQ_RUST_CLI="1")
    env_muted.pop("TDQ_HOOK_ENGINE", None)
    proc_muted = subprocess.run(
        [str(tdq_bin), *args],
        cwd=str(run_cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env_muted,
        timeout=15,
    )
    assert proc_muted.stderr == "", f"{args} leaked stderr under TDQ_LOG=0: {proc_muted.stderr!r}"

    for mode in (None, "1"):
        proc_on = _run_tdq(tdq_bin, run_cwd, args, mode)
        if expects_iso_when_enabled:
            assert ISO_PREFIX_RE.search(proc_on.stderr), (
                f"{args} missing ISO-8601 stderr with TDQ_LOG={mode!r}: {proc_on.stderr!r}"
            )
