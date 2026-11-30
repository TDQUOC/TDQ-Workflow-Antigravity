"""Golden parity tests comparing Rust `tdq team ...` vs Python (`TDQ_RUST_CLI=0`)."""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_ROOT = ROOT / "plugins" / "tdq-workflow-agy"
MANIFEST_PATH = ROOT / "hooks" / "rust" / "tdq-dispatch" / "Cargo.toml"
ISO_LOG_RE = re.compile(r"^\[20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
OFFICIAL_SUBCMDS = (
    "assign",
    "audit",
    "wave",
    "open",
    "check",
    "merge",
    "sweep",
    "clean",
    "resolve",
    "packet",
    "validate-handoff",
    "blackboard",
    "evidence",
)
VIET_ALIASES = ("phan-cong", "kiem-ke", "cum", "mo", "kiem", "hop", "soat", "don")


def _exe_names() -> tuple[str, ...]:
    if sys.platform == "win32":
        return ("tdq-dispatch.exe",)
    arch = platform.machine().lower()
    if sys.platform == "darwin":
        arch_bin = "tdq-dispatch-darwin-arm64" if arch in ("arm64", "aarch64") else "tdq-dispatch-darwin-x64"
        return (arch_bin, "tdq-dispatch")
    if arch in ("x86_64", "amd64", "x64"):
        return ("tdq-dispatch-linux-x86_64", "tdq-dispatch")
    return ("tdq-dispatch",)


def _resolve_or_build_release_binary() -> Path:
    env_bin = os.environ.get("TDQ_RUST_BIN", "").strip()
    if env_bin and Path(env_bin).is_file():
        return Path(env_bin)

    temp_root = Path(os.environ.get("LOCALAPPDATA") or os.environ.get("TEMP") or os.environ.get("TMP") or "/tmp")
    cargo_target = os.environ.get("CARGO_TARGET_DIR", "").strip()
    candidates: list[Path] = []
    for base in [
        Path(cargo_target) if cargo_target else None,
        temp_root / "Temp" / "tdq_tgt_t42",
        temp_root / "tdq_tgt_t42",
        ROOT / "hooks" / "rust" / "tdq-dispatch" / "target",
    ]:
        if base is None:
            continue
        for name in _exe_names():
            candidates.append(base / "release" / name)
    for cand in candidates:
        if cand.is_file():
            return cand

    cargo = shutil.which("cargo")
    if cargo is None:
        pytest.skip("cargo not available to compile tdq-dispatch")
    build_target = Path(cargo_target) if cargo_target else (temp_root / "tdq_tgt_t42")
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
    work = tmp_path_factory.mktemp("tdq_team_bin")
    alias_name = "tdq.exe" if platform.system() == "Windows" else "tdq"
    alias = work / alias_name
    shutil.copy2(exe, alias)
    if platform.system() != "Windows":
        alias.chmod(0o755)
    return alias, exe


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
        timeout=60,
        check=False,
    )


def _run_dispatch_cli(
    dispatch_exe: Path,
    args: list[str],
    *,
    cwd: Path,
    tdq_log: str = "0",
) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ, TDQ_LOG=tdq_log, TDQ_PLUGIN_ROOT=str(PLUGIN_ROOT), TDQ_PROJECT_DIR=str(cwd))
    env.pop("TDQ_RUST_CLI", None)
    env.pop("TDQ_HOOK_ENGINE", None)
    return subprocess.run(
        [str(dispatch_exe), "cli", "team", *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )


def _write_utf8(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def _seed_project(proj: Path, slug: str, plan_text: str) -> Path:
    plan_rel = f"docs/tdq/plan/{slug}.md"
    _write_utf8(
        proj,
        "docs/tdq/state.json",
        json.dumps(
            {
                "active_request": slug,
                "lane": "full",
                "phase": "implement",
                "implement_mode": "subagent",
                "spec_approved": True,
                "plan_approved": True,
                "plan_file": plan_rel,
            },
            indent=2,
        )
        + "\n",
    )
    return _write_utf8(proj, plan_rel, plan_text)


def _init_git_repo(proj: Path) -> None:
    for cmd in (
        ["git", "init", "-q", "-b", "main"],
        ["git", "config", "user.email", "test@tdq.local"],
        ["git", "config", "user.name", "TDQ Test"],
    ):
        subprocess.run(cmd, cwd=str(proj), check=True, capture_output=True)
    _write_utf8(proj, "README.md", "# seed\n")
    subprocess.run(["git", "add", "README.md"], cwd=str(proj), check=True, capture_output=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=str(proj), check=True, capture_output=True)


def test_team_help_aliases_and_usage_errors_parity(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, dispatch_exe = tdq_binaries

    rs_help = _run_tdq(tdq_bin, ["team", "--help"], cwd=tmp_path, rust_cli=True)
    py_help = _run_tdq(tdq_bin, ["team", "--help"], cwd=tmp_path, rust_cli=False)
    assert rs_help.returncode == py_help.returncode == 0
    for cmd in OFFICIAL_SUBCMDS:
        assert cmd in rs_help.stdout
        assert cmd in py_help.stdout
    for alias in VIET_ALIASES:
        assert not re.search(rf"(?<![\w-]){re.escape(alias)}(?![\w-])", rs_help.stdout)

    for bad_args in (["team"], ["team", "no-such-subcommand"], ["team", "open"]):
        r = _run_tdq(tdq_bin, bad_args, cwd=tmp_path, rust_cli=True)
        p = _run_tdq(tdq_bin, bad_args, cwd=tmp_path, rust_cli=False)
        assert r.returncode == p.returncode == 2

    # Hidden alias `hop` works without rc=20 fallback
    assert _run_dispatch_cli(dispatch_exe, ["hop", "--help"], cwd=tmp_path).returncode == 0


def test_team_assign_audit_wave_parity(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, _ = tdq_binaries
    slug = "2026-11-30-team-assign"
    green_cmd = f'"{sys.executable}" -c "pass"'
    plan_text = (
        "# PLAN — team parity\n\n"
        "## P1 — foundation\n"
        f"- [ ] **T1.1** (n3 e10m) Build core — Test: `{green_cmd}`\n"
        "  - Chạm: `src/core.py`\n"
        f"- [ ] **T1.2** (n3 e5m) Build helper — Test: `{green_cmd}`\n"
        "  - Chạm: `src/helper.py`\n"
        "  - Cần: T1.1\n"
        f"- [ ] **T1.3** (n3 e5m) Touch rules — Test: `{green_cmd}`\n"
        "  - Chạm: `hooks/rules_x.py`\n"
        f"- [ ] **T1.4** (n3 e5m) Hot file share — Test: `{green_cmd}`\n"
        "  - Chạm: `src/core.py`, `src/extra.py`\n"
        f"- [ ] **T1.5** (n3 e5m) Artifact shard — Test: `{green_cmd}`\n"
        f"  - Chạm: `docs/tdq/artifacts/{slug}/notes.md`\n"
        "  - Worktree: no_worktree\n"
    )

    proj_r = tmp_path / "r_proj"
    proj_p = tmp_path / "p_proj"
    for p in (proj_r, proj_p):
        _write_utf8(p, "src/core.py", "def core_fn():\n    return 1\n")
        _write_utf8(p, "src/helper.py", "import core\ndef help_fn():\n    return core.core_fn()\n")
        _write_utf8(p, "src/extra.py", "def extra_fn():\n    return 2\n")
        _seed_project(p, slug, plan_text)

    r_ass = _run_tdq(tdq_bin, ["team", "assign"], cwd=proj_r, rust_cli=True)
    p_ass = _run_tdq(tdq_bin, ["team", "assign"], cwd=proj_p, rust_cli=False)
    assert r_ass.returncode == p_ass.returncode == 0, (r_ass.stderr, p_ass.stderr)
    assert "HOT FILE src/core.py" in r_ass.stdout
    assert "KEPT T1.3 — file-luat:" in r_ass.stdout

    map_r = json.loads((proj_r / "docs" / "tdq" / "team" / f"{slug}.json").read_text(encoding="utf-8"))
    map_p = json.loads((proj_p / "docs" / "tdq" / "team" / f"{slug}.json").read_text(encoding="utf-8"))
    assert map_r["plan_assignment_sha"] == map_p["plan_assignment_sha"]
    assert map_r["projection_mode"] == map_p["projection_mode"] == "explicit"
    assert map_r["plan_sha"] == map_p["plan_sha"]
    assert map_r["tasks"] == map_p["tasks"]

    for sub in (["team", "audit"], ["team", "wave"]):
        rr = _run_tdq(tdq_bin, sub, cwd=proj_r, rust_cli=True)
        rp = _run_tdq(tdq_bin, sub, cwd=proj_p, rust_cli=False)
        assert rr.returncode == rp.returncode == 0
        assert rr.stdout == rp.stdout

    # Mutate map to invalid reason and verify audit exits 1 on both
    map_r["tasks"]["T1.3"]["ly_do"] = "bad-reason"
    (proj_r / "docs" / "tdq" / "team" / f"{slug}.json").write_text(json.dumps(map_r), encoding="utf-8")
    map_p["tasks"]["T1.3"]["ly_do"] = "bad-reason"
    (proj_p / "docs" / "tdq" / "team" / f"{slug}.json").write_text(json.dumps(map_p), encoding="utf-8")
    assert _run_tdq(tdq_bin, ["team", "audit"], cwd=proj_r, rust_cli=True).returncode == 1
    assert _run_tdq(tdq_bin, ["team", "audit"], cwd=proj_p, rust_cli=False).returncode == 1


def test_team_packet_md_and_json_parity(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, _ = tdq_binaries
    slug = "2026-11-30-packet"
    plan_text = (
        "# PLAN — packet\n\n"
        "## P1 — work\n"
        "- [ ] **T1.1** (e10m) Update `compute_val` — Test: `pytest -q`\n"
        "  - Req: `§1` · Ngoài phạm vi: `GIỮ NGUYÊN` chữ ký cũ\n"
        "  - Chạm: `src/mod.py`\n"
        "  - Tham chiếu: `src/ref.py` (`ref_helper`)\n"
        "  - Tiêu chí chấp nhận (EARS): KHI gọi compute_val, HỆ THỐNG PHẢI trả về >= 0.\n"
        "  - Logic cốt lõi: cộng thêm offset.\n"
        "  - Ca góc hiểm & Assert: input âm -> 0\n"
        "  - Neo & Công cụ: `Edit` on `src/mod.py` at `compute_val()` (`L5-7`)\n"
    )
    proj = tmp_path / "pkt_proj"
    _write_utf8(
        proj,
        "src/mod.py",
        "# b1\n# b2\n# b3\n# b4\ndef compute_val(x):\n    return max(0, x + 1)\n# a1\n# a2\n",
    )
    _write_utf8(proj, "src/ref.py", "def ref_helper(name: str) -> str:\n    return name\n")
    _write_utf8(proj, "docs/kien-truc.md", "# Arch\n\n## Luật gọi\n\n- Rule 1: keep `src/mod.py` clean.\n")
    plan_path = _seed_project(proj, slug, plan_text)

    for fmt in ("json", "md"):
        r = _run_tdq(tdq_bin, ["team", "packet", "T1.1", "--plan", str(plan_path), "--format", fmt], cwd=proj, rust_cli=True)
        p = _run_tdq(tdq_bin, ["team", "packet", "T1.1", "--plan", str(plan_path), "--format", fmt], cwd=proj, rust_cli=False)
        assert r.returncode == p.returncode == 0, (r.stderr, p.stderr)
        if fmt == "json":
            assert json.loads(r.stdout) == json.loads(p.stdout)
        else:
            assert r.stdout == p.stdout


def test_team_blackboard_evidence_and_handoff_parity(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, _ = tdq_binaries
    slug = "2026-11-30-bb-ev"

    proj_r = tmp_path / "bb_r"
    proj_p = tmp_path / "bb_p"
    for p in (proj_r, proj_p):
        p.mkdir()

    # Blackboard parity
    for p, is_rust in ((proj_r, True), (proj_p, False)):
        assert _run_tdq(
            tdq_bin,
            ["team", "blackboard", "record", "--slug", slug, "--task", "T1.1", "--status", "failed", "--summary", "broken", "--role", "tdq-implementer", "--error", "E01"],
            cwd=p,
            rust_cli=is_rust,
        ).returncode == 0
    rr_bb = _run_tdq(tdq_bin, ["team", "blackboard", "read", "--slug", slug, "--json"], cwd=proj_r, rust_cli=True)
    rp_bb = _run_tdq(tdq_bin, ["team", "blackboard", "read", "--slug", slug, "--json"], cwd=proj_p, rust_cli=False)
    assert rr_bb.returncode == rp_bb.returncode == 0
    jr, jp = json.loads(rr_bb.stdout), json.loads(rp_bb.stdout)
    assert jr["slug"] == jp["slug"] == slug
    assert len(jr["entries"]) == len(jp["entries"]) == 1
    assert jr["entries"][0]["task_id"] == jp["entries"][0]["task_id"] == "T1.1"
    assert jr["entries"][0]["error"] == jp["entries"][0]["error"] == "E01"
    assert _run_tdq(tdq_bin, ["team", "blackboard", "clear", "--slug", slug], cwd=proj_r, rust_cli=True).returncode == 0

    # Evidence parity
    for p, is_rust in ((proj_r, True), (proj_p, False)):
        claim_file = _write_utf8(p, "claim.txt", "Phát hiện `src/a.py` | pipe & safe")
        r_add = _run_tdq(
            tdq_bin,
            ["team", "evidence", "add", "--slug", slug, "--shard", "T1", "--claim-file", str(claim_file), "--source", "src/a.py:10", "--confidence", "high", "--role", "tdq-explorer", "--json"],
            cwd=p,
            rust_cli=is_rust,
        )
        assert r_add.returncode == 0, r_add.stderr
        r_m = _run_tdq(tdq_bin, ["team", "evidence", "merge", "--slug", slug, "--json"], cwd=p, rust_cli=is_rust)
        assert r_m.returncode == 0, r_m.stderr
        r_r = _run_tdq(tdq_bin, ["team", "evidence", "render", "--slug", slug], cwd=p, rust_cli=is_rust)
        assert r_r.returncode == 0, r_r.stderr

    md_r = (proj_r / "docs" / "tdq" / "artifacts" / slug / "evidence-log.md").read_text(encoding="utf-8")
    md_p = (proj_p / "docs" / "tdq" / "artifacts" / slug / "evidence-log.md").read_text(encoding="utf-8")
    assert md_r == md_p

    # Validate-handoff parity
    good_digest = (
        "TASK: T1.1\n"
        "STATUS: done\n"
        "FILES: src/a.py, tests/test_a.py\n"
        "TEST: pytest -q -> 3 passed\n"
        "BRANCH: tdq/demo/t1.1 | MERGE-READY: yes\n"
        "TICK-READY: yes\n"
        "NOTES: src/a.py:10 — fn — ok"
    )
    for txt in (good_digest, '{"task_id":"T1.1"}'):
        vr = _run_tdq(tdq_bin, ["team", "validate-handoff", "--text", txt, "--json"], cwd=proj_r, rust_cli=True)
        vp = _run_tdq(tdq_bin, ["team", "validate-handoff", "--text", txt, "--json"], cwd=proj_p, rust_cli=False)
        assert vr.returncode == vp.returncode
        assert json.loads(vr.stdout) == json.loads(vp.stdout)


def test_team_git_open_check_merge_sweep_clean_and_forbidden_branch(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, _ = tdq_binaries
    slug = "2026-11-30-git-wt"
    green_cmd = f'"{sys.executable}" -c "pass"'
    plan_text = (
        "# PLAN — git parity\n\n"
        "## P1 — work\n"
        f"- [ ] **T1.1** (e5m) First task — Test: `{green_cmd}`\n"
        "  - Chạm: `src/a.txt`\n"
        f"- [ ] **T1.2** (e5m) Second task — Test: `{green_cmd}`\n"
        "  - Chạm: `src/b.txt`\n"
    )
    proj_r = tmp_path / "git_proj_r"
    proj_p = tmp_path / "git_proj_p"
    for p in (proj_r, proj_p):
        p.mkdir()
        _init_git_repo(p)
        _seed_project(p, slug, plan_text)

    # Forbidden branch rejection BEFORE calling git (verified via fake git spy on PATH)
    spy_dir = tmp_path / "spy_bin"
    spy_dir.mkdir()
    spy_marker = tmp_path / "git_was_called.txt"
    if sys.platform == "win32":
        (spy_dir / "git.cmd").write_text(f"@echo called > \"{spy_marker}\"\r\n@exit /b 99\r\n", encoding="utf-8")
    else:
        spy_git = spy_dir / "git"
        spy_git.write_text(f"#!/bin/sh\necho called > '{spy_marker}'\nexit 99\n", encoding="utf-8")
        spy_git.chmod(0o755)
    spy_env = {"PATH": f"{spy_dir}{os.pathsep}{os.environ.get('PATH', '')}"}
    for bad_cmd in (["team", "open", "gemini/bad"], ["team", "check", "gemini/bad"], ["team", "merge", "Claude/bad"]):
        res_bad = _run_tdq(tdq_bin, bad_cmd, cwd=proj_r, rust_cli=True, extra_env=spy_env)
        assert res_bad.returncode == 1
        assert "Forbidden" in res_bad.stderr
        assert not spy_marker.exists(), f"git must NOT be called for forbidden branch in {bad_cmd}"

    # Side-by-side Rust vs Python parity for assign -> open -> check -> sweep --clean -> merge (hop) -> clean
    for p, is_rust in ((proj_r, True), (proj_p, False)):
        assert _run_tdq(tdq_bin, ["team", "assign"], cwd=p, rust_cli=is_rust).returncode == 0
        op1 = _run_tdq(tdq_bin, ["team", "open", "T1.1"], cwd=p, rust_cli=is_rust)
        op2 = _run_tdq(tdq_bin, ["team", "open", "T1.2"], cwd=p, rust_cli=is_rust)
        assert op1.returncode == 0, op1.stderr
        assert op2.returncode == 0, op2.stderr

        wt1 = p / ".tdq-worktrees" / slug / "t1.1"
        wt2 = p / ".tdq-worktrees" / slug / "t1.2"
        assert wt1.is_dir() and wt2.is_dir()

        _write_utf8(wt1, "src/a.txt", "done\n")
        subprocess.run(["git", "add", "src/a.txt"], cwd=str(wt1), check=True)
        subprocess.run(["git", "commit", "-q", "-m", "T1.1 done"], cwd=str(wt1), check=True)
        _write_utf8(wt2, "src/b.txt", "unmerged\n")
        subprocess.run(["git", "add", "src/b.txt"], cwd=str(wt2), check=True)
        subprocess.run(["git", "commit", "-q", "-m", "T1.2 work"], cwd=str(wt2), check=True)
        chk = _run_tdq(tdq_bin, ["team", "check", "T1.1"], cwd=p, rust_cli=is_rust)
        assert chk.returncode == 0, chk.stderr

        # Sweep --clean must NOT delete unmerged T1.1 or dirty T1.2
        _write_utf8(wt2, "dirty.txt", "wip\n")
        sw_dirty = _run_tdq(tdq_bin, ["team", "sweep", "--clean"], cwd=p, rust_cli=is_rust)
        assert sw_dirty.returncode == 1
        assert wt1.is_dir() and wt2.is_dir()
        assert "NOT CLEANED UP YET" in sw_dirty.stdout

        # Merge T1.1 via hidden alias `hop`: lands and cleans T1.1
        mrg = _run_tdq(tdq_bin, ["team", "hop", "T1.1"], cwd=p, rust_cli=is_rust)
        assert mrg.returncode == 0, mrg.stderr
        assert not wt1.exists()

        # Clean T1.2 dirty file, then sweep --clean keeps unmerged T1.2 (`chua-merge`)
        (wt2 / "dirty.txt").unlink()
        sw_clean = _run_tdq(tdq_bin, ["team", "sweep", "--clean"], cwd=p, rust_cli=is_rust)
        assert sw_clean.returncode == 0
        assert wt2.is_dir()

        # `clean` removes remaining clean worktree directory
        cln = _run_tdq(tdq_bin, ["team", "clean"], cwd=p, rust_cli=is_rust)
        assert cln.returncode == 0, cln.stderr
        assert not wt2.exists()

    led_r = json.loads((proj_r / "docs" / "tdq" / "worktrees.json").read_text(encoding="utf-8"))
    led_p = json.loads((proj_p / "docs" / "tdq" / "worktrees.json").read_text(encoding="utf-8"))
    assert len(led_r["dong"]) == len(led_p["dong"]) == 2
    assert [r["trang_thai"] for r in led_r["dong"]] == [r["trang_thai"] for r in led_p["dong"]]


def test_team_tdq_log_on_and_muted_with_zero(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, _ = tdq_binaries
    slug = "2026-11-30-log"
    proj = tmp_path / "log_proj"
    _seed_project(proj, slug, "## P1\n- [ ] **T1.1** (e5m) X — Test: `pytest`\n  - Chạm: `src/x.py`\n")

    res_on = _run_tdq(tdq_bin, ["team", "assign"], cwd=proj, rust_cli=True, tdq_log="1")
    assert res_on.returncode == 0
    assert ISO_LOG_RE.search(res_on.stderr.strip()), res_on.stderr

    res_off = _run_tdq(tdq_bin, ["team", "assign"], cwd=proj, rust_cli=True, tdq_log="0")
    assert res_off.returncode == 0
    assert res_off.stderr.strip() == ""
