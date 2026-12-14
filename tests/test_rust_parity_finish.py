"""Golden parity tests comparing Rust `tdq finish` vs Python (`TDQ_RUST_CLI=0`)."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_ROOT = ROOT / "plugins" / "tdq-workflow-agy"
MANIFEST_PATH = ROOT / "hooks" / "rust" / "tdq-dispatch" / "Cargo.toml"
ISO_RE = re.compile(r"^\[20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
BINDING_START = "<!-- tdq-archify-binding:start -->"
BINDING_END = "<!-- tdq-archify-binding:end -->"

pytestmark = pytest.mark.smoke


def _exe_names() -> tuple[str, ...]:
    if sys.platform == "win32":
        return ("tdq-dispatch.exe",)
    arch = platform.machine().lower()
    if sys.platform == "darwin":
        arch_bin = (
            "tdq-dispatch-darwin-arm64"
            if arch in ("arm64", "aarch64")
            else "tdq-dispatch-darwin-x64"
        )
        return (arch_bin, "tdq-dispatch")
    if arch in ("x86_64", "amd64", "x64"):
        return ("tdq-dispatch-linux-x86_64", "tdq-dispatch")
    return ("tdq-dispatch",)


def _resolve_or_build_release_binary() -> Path:
    env_bin = os.environ.get("TDQ_RUST_BIN", "").strip()
    if env_bin and Path(env_bin).is_file():
        return Path(env_bin)

    temp_root = Path(os.environ.get("TEMP") or os.environ.get("TMP") or "/tmp")
    candidates: list[Path] = []
    cargo_target = os.environ.get("CARGO_TARGET_DIR", "").strip()
    for rel_cand in (
        ROOT / "hooks" / "rust" / "tdq-dispatch" / "target" / "release",
        ROOT / "bin",
        ROOT / "plugins" / "tdq-workflow-agy" / "bin",
        Path(cargo_target) / "release" if cargo_target else None,
        temp_root / "tdq_tgt_t41" / "release",
    ):
        if rel_cand is None:
            continue
        for name in _exe_names():
            candidates.append(rel_cand / name)
    for cand in candidates:
        if cand.is_file():
            return cand

    cargo = shutil.which("cargo")
    if cargo is None:
        pytest.skip("cargo not available to compile tdq-dispatch")
    build_target = Path(cargo_target) if cargo_target else (temp_root / "tdq_tgt_t41")
    env = dict(os.environ, CARGO_TARGET_DIR=str(build_target))
    proc = subprocess.run(
        [cargo, "build", "--release", "--manifest-path", str(MANIFEST_PATH)],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert proc.returncode == 0, f"cargo build failed:\n{proc.stdout}\n{proc.stderr}"
    built = build_target / "release" / _exe_names()[0]
    assert built.is_file(), f"missing compiled binary at {built}"
    return built


@pytest.fixture(scope="module")
def tdq_binaries(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    exe = _resolve_or_build_release_binary()
    work = tmp_path_factory.mktemp("tdq_finish_bin")
    alias_name = "tdq.exe" if platform.system() == "Windows" else "tdq"
    alias = work / alias_name
    shutil.copy2(exe, alias)
    if platform.system() != "Windows":
        alias.chmod(0o755)
    return alias, exe


def _init_project(proj: Path) -> Path:
    (proj / "docs" / "tdq").mkdir(parents=True, exist_ok=True)
    doc = proj / "docs" / "ghi-chu.md"
    doc.write_text("# Ghi chu\n\n- Mot dong ngan.\n", encoding="utf-8")
    env = {**os.environ, "TDQ_PROJECT_DIR": str(proj), "TDQ_LOG": "0"}
    proc = subprocess.run(
        [
            sys.executable,
            "-B",
            "-X",
            "utf8",
            str(PLUGIN_ROOT / "scripts" / "tdq_state.py"),
            "init",
            "2026-12-01-0100-demo",
            "full",
        ],
        cwd=str(proj),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    st_path = proj / "docs" / "tdq" / "state.json"
    st_obj = json.loads(st_path.read_text(encoding="utf-8"))
    st_obj["plan_approved"] = True
    st_path.write_text(json.dumps(st_obj, indent=2) + "\n", encoding="utf-8")
    return doc


def _run_tdq(
    tdq_bin: Path,
    args: list[str],
    *,
    cwd: Path,
    rust_cli: bool = True,
    tdq_log: str = "0",
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["TDQ_LOG"] = tdq_log
    env["TDQ_PLUGIN_ROOT"] = str(PLUGIN_ROOT)
    env["TDQ_PROJECT_DIR"] = str(cwd)
    if rust_cli:
        env.pop("TDQ_RUST_CLI", None)
        env.pop("TDQ_HOOK_ENGINE", None)
    else:
        env["TDQ_RUST_CLI"] = "0"
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [str(tdq_bin), *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )


def _install_python_trap(trap_dir: Path, marker: Path) -> None:
    trap_dir.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        for name in ("py.cmd", "python.cmd", "python3.cmd", "py.bat", "python.bat", "python3.bat"):
            (trap_dir / name).write_text(
                f"@echo off\necho SPAWNED>>\"{marker}\"\nexit /b 99\n",
                encoding="utf-8",
            )
    else:
        for name in ("python", "python3"):
            p = trap_dir / name
            p.write_text(f"#!/bin/sh\necho SPAWNED >> \"{marker}\"\nexit 99\n", encoding="utf-8")
            p.chmod(0o755)


def test_finish_dry_run_parity_and_untouched_disk(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, dispatch_exe = tdq_binaries
    proj_rs = tmp_path / "dry_rs"
    proj_py = tmp_path / "dry_py"
    doc_rs = _init_project(proj_rs)
    doc_py = _init_project(proj_py)

    rs = _run_tdq(
        tdq_bin,
        ["finish", "--dry-run", "--files", str(doc_rs), "--phase", "qc", "--log", "test"],
        cwd=proj_rs,
        rust_cli=True,
    )
    py = _run_tdq(
        tdq_bin,
        ["finish", "--dry-run", "--files", str(doc_py), "--phase", "qc", "--log", "test"],
        cwd=proj_py,
        rust_cli=False,
    )
    assert rs.returncode == py.returncode == 0
    assert rs.stdout == py.stdout
    assert not (proj_rs / "docs" / "workinglog").exists()
    assert not (proj_rs / "docs" / "tdq" / "timing.jsonl").exists()
    st = json.loads((proj_rs / "docs" / "tdq" / "state.json").read_text(encoding="utf-8"))
    assert st["phase"] != "qc"

    direct = subprocess.run(
        [str(dispatch_exe), "cli", "finish", "--dry-run", "--files"],
        cwd=str(proj_rs),
        env={**os.environ, "TDQ_LOG": "0", "TDQ_PROJECT_DIR": str(proj_rs)},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert direct.returncode == 0


def test_finish_happy_path_parity_and_zero_python_spawns(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, _ = tdq_binaries
    proj_rs = tmp_path / "happy_rs"
    proj_py = tmp_path / "happy_py"
    doc_rs = _init_project(proj_rs)
    doc_py = _init_project(proj_py)

    trap_dir = tmp_path / "python_trap"
    marker = tmp_path / "python_spawned.txt"
    _install_python_trap(trap_dir, marker)
    empty_plugin = tmp_path / "empty_plugin"
    empty_plugin.mkdir()

    rs = _run_tdq(
        tdq_bin,
        ["finish", "--files", str(doc_rs), "--log", "summary entry", "--phase", "qc"],
        cwd=proj_rs,
        rust_cli=True,
        extra_env={
            "PATH": f"{trap_dir}{os.pathsep}{os.environ.get('PATH', '')}",
            "TDQ_PLUGIN_ROOT": str(empty_plugin),
        },
    )
    py = _run_tdq(
        tdq_bin,
        ["finish", "--files", str(doc_py), "--log", "summary entry", "--phase", "qc"],
        cwd=proj_py,
        rust_cli=False,
    )
    assert not marker.exists(), "Rust tdq finish spawned a child Python process!"
    assert rs.returncode == py.returncode == 0, f"RS ERR: {rs.stderr}\nRS OUT: {rs.stdout}"
    assert len(rs.stdout) <= 200, rs.stdout
    assert len(rs.stdout.strip().splitlines()) == 1, rs.stdout
    assert rs.stdout == py.stdout

    rs_state = json.loads((proj_rs / "docs" / "tdq" / "state.json").read_text(encoding="utf-8"))
    py_state = json.loads((proj_py / "docs" / "tdq" / "state.json").read_text(encoding="utf-8"))
    assert rs_state["phase"] == py_state["phase"] == "qc"

    rs_logs = list((proj_rs / "docs" / "workinglog").glob("*.md"))
    py_logs = list((proj_py / "docs" / "workinglog").glob("*.md"))
    assert len(rs_logs) == len(py_logs) == 1
    assert rs_logs[0].name == py_logs[0].name
    assert "summary entry" in rs_logs[0].read_text(encoding="utf-8")


def test_finish_lint_failure_does_not_block_worklog_or_phase(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, _ = tdq_binaries
    proj_rs = tmp_path / "fail_rs"
    proj_py = tmp_path / "fail_py"
    _init_project(proj_rs)
    _init_project(proj_py)

    bad_rs = proj_rs / "docs" / "bad.md"
    bad_py = proj_py / "docs" / "bad.md"
    bad_text = "# Broken\n\nRun python3 scripts/tdq_state.py next now.\n"
    bad_rs.write_text(bad_text, encoding="utf-8")
    bad_py.write_text(bad_text, encoding="utf-8")

    rs = _run_tdq(
        tdq_bin,
        ["finish", "--files", str(bad_rs), "--log", "still logged", "--phase", "qc"],
        cwd=proj_rs,
        rust_cli=True,
    )
    py = _run_tdq(
        tdq_bin,
        ["finish", "--files", str(bad_py), "--log", "still logged", "--phase", "qc"],
        cwd=proj_py,
        rust_cli=False,
    )
    assert rs.returncode == py.returncode == 1
    assert "lint=fail" in rs.stdout
    assert "worklog=ok" in rs.stdout
    assert "phase=ok" in rs.stdout
    assert "lint fail" in rs.stdout

    st = json.loads((proj_rs / "docs" / "tdq" / "state.json").read_text(encoding="utf-8"))
    assert st["phase"] == "qc"
    wl = list((proj_rs / "docs" / "workinglog").glob("*.md"))
    assert len(wl) == 1
    assert "still logged" in wl[0].read_text(encoding="utf-8")


def test_finish_tdq_log_toggle_and_verbose_order(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, _ = tdq_binaries
    proj = tmp_path / "log_proj"
    doc = _init_project(proj)

    off = _run_tdq(
        tdq_bin,
        ["finish", "--files", str(doc), "--log", "entry", "--phase", "qc"],
        cwd=proj,
        rust_cli=True,
        tdq_log="0",
    )
    assert off.returncode == 0
    assert off.stderr.strip() == ""

    (proj / "docs" / "tdq" / "qc").mkdir(parents=True, exist_ok=True)
    (proj / "docs" / "tdq" / "qc" / "2026-12-01-0100-demo.md").write_text("# QC\nPASS\n", encoding="utf-8")
    on = _run_tdq(
        tdq_bin,
        ["finish", "--files", str(doc), "--log", "entry 2", "--phase", "report", "--verbose"],
        cwd=proj,
        rust_cli=True,
        tdq_log="1",
    )
    assert on.returncode == 0
    assert on.stderr.strip() != ""
    assert any(ISO_RE.match(line) for line in on.stderr.splitlines())
    assert "worklog" in on.stderr
    assert len(on.stdout) > len(off.stdout)
    order = [s for s in ("khoa-token", "lint", "worklog", "timing", "phase", "archify", "graphify") if s in on.stdout]
    assert order == ["khoa-token", "lint", "worklog", "timing", "phase", "archify", "graphify"]


def test_finish_phase_idle_closes_timing_and_keeps_stdout_short(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, _ = tdq_binaries
    proj_rs = tmp_path / "idle_rs"
    proj_py = tmp_path / "idle_py"
    doc_rs = _init_project(proj_rs)
    doc_py = _init_project(proj_py)

    rs = _run_tdq(
        tdq_bin,
        ["finish", "--files", str(doc_rs), "--log", "done", "--phase", "idle"],
        cwd=proj_rs,
        rust_cli=True,
    )
    py = _run_tdq(
        tdq_bin,
        ["finish", "--files", str(doc_py), "--log", "done", "--phase", "idle"],
        cwd=proj_py,
        rust_cli=False,
    )
    assert rs.returncode == py.returncode == 0
    assert len(rs.stdout) <= 200, rs.stdout
    assert rs.stdout == py.stdout
    assert (proj_rs / "docs" / "tdq" / "timing.jsonl").is_file()
    assert json.loads((proj_rs / "docs" / "tdq" / "state.json").read_text(encoding="utf-8"))["phase"] == "idle"


def test_finish_archify_and_urls_and_graphify_parity(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, _ = tdq_binaries
    proj = tmp_path / "arch_url_proj"
    _init_project(proj)
    src = proj / "src" / "app.py"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_text("def run() -> int:\n    return 1\n", encoding="utf-8", newline="\n")

    spec_body = "# Demo Note\n\n- Short clean line.\n"
    spec_doc = proj / "docs" / "tdq" / "notes.md"
    spec_doc.parent.mkdir(parents=True, exist_ok=True)

    arch_dir = proj / "docs" / "architecture"
    arch_dir.mkdir(parents=True, exist_ok=True)
    cand = arch_dir / "master.candidate.json"
    cand.write_text('{"schema_version": 1}\n', encoding="utf-8", newline="\n")
    art = arch_dir / "index.html"
    art.write_text("<html><body>ok</body></html>\n", encoding="utf-8", newline="\n")

    def sha(p: Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest()

    manifest: dict[str, Any] = {
        "schema_version": 1,
        "evidence_kind": "working-tree",
        "document_path": "docs/tdq/notes.md",
        "document_digest": hashlib.sha256(spec_body.encode("utf-8")).hexdigest(),
        "candidate_path": "docs/architecture/master.candidate.json",
        "candidate_digest": sha(cand),
        "artifact_path": "docs/architecture/index.html",
        "artifact_digest": sha(art),
        "source_files": {
            "src/app.py": sha(src),
            "docs/ghi-chu.md": sha(proj / "docs" / "ghi-chu.md"),
        },
    }
    man_path = arch_dir / "manifest.json"
    man_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    spec_doc.write_text(
        f"{spec_body}{BINDING_START}\n"
        f"<!-- manifest: ../architecture/manifest.json -->\n"
        f"<!-- manifest_digest: {sha(man_path)} -->\n"
        f"{BINDING_END}",
        encoding="utf-8",
        newline="\n",
    )

    rs = _run_tdq(
        tdq_bin,
        ["finish", "--files", str(spec_doc), "--urls"],
        cwd=proj,
        rust_cli=True,
        extra_env={"TDQ_PREVIEW_HOST": "127.0.0.1", "TDQ_DOC_NO_START": "1"},
    )
    assert rs.returncode == 0, rs.stdout + rs.stderr
    assert "archify=ok" in rs.stdout
    assert "URLs:" in rs.stdout
    assert "notes.md" in rs.stdout
    assert "index.html" in rs.stdout
    status_json = json.loads((arch_dir / "status.json").read_text(encoding="utf-8"))
    assert status_json["status"] == "current"

    # Mutating source file makes archify stale in both Rust and Python.
    src.write_text("def run() -> int:\n    return 2\n", encoding="utf-8", newline="\n")
    rs_stale = _run_tdq(
        tdq_bin,
        ["finish", "--files", str(spec_doc)],
        cwd=proj,
        rust_cli=True,
    )
    py_stale = _run_tdq(
        tdq_bin,
        ["finish", "--files", str(spec_doc)],
        cwd=proj,
        rust_cli=False,
    )
    assert rs_stale.returncode == py_stale.returncode == 0
    assert "archify=stale" in rs_stale.stdout
    assert rs_stale.stdout == py_stale.stdout

    # Mock `graphify` on PATH and pass a .py file to verify graphify step runs.
    mock_bin = tmp_path / "mock_graphify_bin"
    mock_bin.mkdir()
    graphify_log = tmp_path / "graphify_called.txt"
    if sys.platform == "win32":
        (mock_bin / "graphify.cmd").write_text(
            f"@echo off\necho %*>>\"{graphify_log}\"\nexit /b 0\n",
            encoding="utf-8",
        )
    else:
        g = mock_bin / "graphify"
        g.write_text(f"#!/bin/sh\necho \"$*\" >> \"{graphify_log}\"\nexit 0\n", encoding="utf-8")
        g.chmod(0o755)

    rs_g = _run_tdq(
        tdq_bin,
        ["finish", "--files", str(src), "--no-urls"],
        cwd=proj,
        rust_cli=True,
        extra_env={"PATH": f"{mock_bin}{os.pathsep}{os.environ.get('PATH', '')}"},
    )
    assert rs_g.returncode == 0, rs_g.stdout + rs_g.stderr
    assert "graphify=ok" in rs_g.stdout
    assert "URLs:" not in rs_g.stdout
    assert graphify_log.is_file()
    assert "extract . --code-only" in graphify_log.read_text(encoding="utf-8")


def test_finish_phase_aware_skip_archify_skip_lint_and_urls_autostart(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, _ = tdq_binaries
    proj_rs = tmp_path / "phase_rs"
    proj_py = tmp_path / "phase_py"
    _init_project(proj_rs)
    _init_project(proj_py)

    for proj in (proj_rs, proj_py):
        src = proj / "src" / "app.py"
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_text("def run() -> int:\n    return 1\n", encoding="utf-8", newline="\n")
        arch_dir = proj / "docs" / "architecture"
        arch_dir.mkdir(parents=True, exist_ok=True)
        cand = arch_dir / "master.candidate.json"
        cand.write_text('{"schema_version": 1}\n', encoding="utf-8", newline="\n")
        art = arch_dir / "index.html"
        art.write_text("<html><body>ok</body></html>\n", encoding="utf-8", newline="\n")
        plan_doc = proj / "docs" / "tdq" / "notes.md"
        plan_doc.write_text("# Clean Note\n\n- Simple bullet.\n", encoding="utf-8", newline="\n")
        bad_doc = proj / "docs" / "bad.md"
        bad_doc.write_text("# Broken\n\nRun python3 scripts/tdq_state.py next now.\n", encoding="utf-8")
        (arch_dir / "manifest.json").write_text(
            json.dumps({
                "schema_version": 1,
                "evidence_kind": "working-tree",
                "document_path": "docs/tdq/notes.md",
                "document_digest": hashlib.sha256(plan_doc.read_bytes()).hexdigest(),
                "candidate_path": "docs/architecture/master.candidate.json",
                "candidate_digest": hashlib.sha256(cand.read_bytes()).hexdigest(),
                "artifact_path": "docs/architecture/index.html",
                "artifact_digest": hashlib.sha256(art.read_bytes()).hexdigest(),
                "source_files": {"src/app.py": "d" * 64},
            }),
            encoding="utf-8",
            newline="\n",
        )
        # Allow transitioning directly to phase=plan in test projects.
        st_path = proj / "docs" / "tdq" / "state.json"
        st_data = json.loads(st_path.read_text(encoding="utf-8"))
        st_data["spec_approved"] = True
        st_path.write_text(json.dumps(st_data, indent=2) + "\n", encoding="utf-8")

    # 1. --phase spec|plan without code/master skips archify even with stale manifest
    for ph in ("spec", "plan"):
        rs = _run_tdq(
            tdq_bin, ["finish", "--files", "docs/tdq/notes.md", "--phase", ph], cwd=proj_rs, rust_cli=True
        )
        py = _run_tdq(
            tdq_bin, ["finish", "--files", "docs/tdq/notes.md", "--phase", ph], cwd=proj_py, rust_cli=False
        )
        assert rs.returncode == py.returncode == 0
        assert "archify=skip" in rs.stdout
        assert rs.stdout == py.stdout

    # 2. --phase plan WITH a code file still checks archify (stale)
    rs_code = _run_tdq(
        tdq_bin, ["finish", "--files", "docs/tdq/notes.md", "src/app.py", "--phase", "plan"],
        cwd=proj_rs, rust_cli=True,
    )
    py_code = _run_tdq(
        tdq_bin, ["finish", "--files", "docs/tdq/notes.md", "src/app.py", "--phase", "plan"],
        cwd=proj_py, rust_cli=False,
    )
    assert rs_code.returncode == py_code.returncode == 0
    assert "archify=stale" in rs_code.stdout and rs_code.stdout == py_code.stdout

    # 3. --skip-lint bypasses doc_lint failure cleanly
    rs_sl = _run_tdq(
        tdq_bin, ["finish", "--files", "docs/bad.md", "--skip-lint", "--phase", "plan"],
        cwd=proj_rs, rust_cli=True,
    )
    py_sl = _run_tdq(
        tdq_bin, ["finish", "--files", "docs/bad.md", "--skip-lint", "--phase", "plan"],
        cwd=proj_py, rust_cli=False,
    )
    assert rs_sl.returncode == py_sl.returncode == 0
    assert "lint=skip" in rs_sl.stdout and rs_sl.stdout == py_sl.stdout

    # 4. --urls --no-start stays stopped; --urls without --no-start auto-starts server and cleans up
    rs_ns = _run_tdq(
        tdq_bin, ["finish", "--files", "docs/tdq/notes.md", "--phase", "plan", "--urls", "--no-start"],
        cwd=proj_rs, rust_cli=True, extra_env={"TDQ_PREVIEW_HOST": "127.0.0.1"},
    )
    assert rs_ns.returncode == 0 and "URLs:" in rs_ns.stdout
    st_stopped = _run_tdq(tdq_bin, ["doc", "status", "--json"], cwd=proj_rs, rust_cli=True)
    assert json.loads(st_stopped.stdout)["running"] is False

    try:
        rs_up = _run_tdq(
            tdq_bin, ["finish", "--files", "docs/tdq/notes.md", "--phase", "plan", "--urls"],
            cwd=proj_rs, rust_cli=True, extra_env={"TDQ_PREVIEW_HOST": "127.0.0.1"},
        )
        assert rs_up.returncode == 0 and "URLs:" in rs_up.stdout
        st_running = _run_tdq(tdq_bin, ["doc", "status", "--json"], cwd=proj_rs, rust_cli=True)
        assert json.loads(st_running.stdout)["running"] is True
    finally:
        _run_tdq(tdq_bin, ["doc", "stop", "--root", str(proj_rs)], cwd=proj_rs, rust_cli=True)
