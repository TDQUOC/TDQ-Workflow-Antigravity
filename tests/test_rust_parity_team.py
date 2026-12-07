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
    for rel_cand in [
        ROOT / "hooks" / "rust" / "tdq-dispatch" / "target" / "release",
        ROOT / "bin",
        PLUGIN_ROOT / "bin",
        Path(cargo_target) / "release" if cargo_target else None,
        temp_root / "Temp" / "tdq_tgt_t42" / "release",
        temp_root / "tdq_tgt_t42" / "release",
    ]:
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
    for k in (
        "TDQ_MAX_PARALLEL_BRANCHES",
        "TDQ_ALLOW_DOC_ONLY_FILE_LUAT",
        "TDQ_TCAS_MODE",
        "TDQ_REUSE_CHECK_CACHE",
        "TDQ_WORKTREE_POOL_DEFAULT",
    ):
        env.pop(k, None)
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


def test_team_p0_doc_only_symbol_tcas_and_cap6_parity(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, _ = tdq_binaries
    slug = "2026-12-04-p0-parity"
    green_cmd = f'"{sys.executable}" -c "pass"'
    lines = [
        "# PLAN — P0 parity",
        "",
        "## P1 — par",
        f"- [ ] **T1.1** (e5m) Mutate helper — Test: `{green_cmd}`",
        "  - Chạm: `src/mod_a.py`",
        "  - CONTRACT-DELTA: update `internal_fn()`",
        f"- [ ] **T1.2** (e5m) Passive reader — Test: `{green_cmd}`",
        "  - Chạm: `src/mod_b.py`",
        "  - Giao tiếp: Consumes: `stable()` | Produces: `use_b()`",
        f"- [ ] **T1.3** (e5m) Skill doc edit — Test: `{green_cmd}`",
        "  - Chạm: `skills/guide.md`",
        f"- [ ] **T1.4** (e5m) Hook script — Test: `{green_cmd}`",
        "  - Chạm: `hooks/blocker.py`",
    ]
    for idx in range(5, 10):
        lines.extend([
            f"- [ ] **T1.{idx}** (e5m) Extra {idx} — Test: `{green_cmd}`",
            f"  - Chạm: `src/ext_{idx}.py`",
        ])
    plan_text = "\n".join(lines) + "\n"

    proj_r = tmp_path / "p0_r"
    proj_p = tmp_path / "p0_p"
    for proj in (proj_r, proj_p):
        _write_utf8(proj, "src/mod_a.py", "def stable():\n    return 1\ndef internal_fn():\n    return 2\n")
        _write_utf8(proj, "src/mod_b.py", "from mod_a import stable\ndef use_b():\n    return stable()\n")
        _seed_project(proj, slug, plan_text)
        assert _run_tdq(tdq_bin, ["team", "assign"], cwd=proj, rust_cli=(proj == proj_r)).returncode == 0

    map_r = json.loads((proj_r / "docs" / "tdq" / "team" / f"{slug}.json").read_text(encoding="utf-8"))
    map_p = json.loads((proj_p / "docs" / "tdq" / "team" / f"{slug}.json").read_text(encoding="utf-8"))
    assert map_r["tasks"] == map_p["tasks"]
    assert map_r["tasks"]["T1.1"]["dot"] == map_r["tasks"]["T1.2"]["dot"] == 1
    assert map_r["tasks"]["T1.3"]["quyet_dinh"] == "giao"
    assert map_r["tasks"]["T1.4"]["quyet_dinh"] == "tu_lam"
    assert map_r["tasks"]["T1.4"]["ly_do"] == "file-luat"

    wr = _run_tdq(tdq_bin, ["team", "wave"], cwd=proj_r, rust_cli=True)
    wp = _run_tdq(tdq_bin, ["team", "wave"], cwd=proj_p, rust_cli=False)
    assert wr.returncode == wp.returncode == 0
    assert wr.stdout == wp.stdout
    assert "Ready: 6 task(s)" in wr.stdout
    assert "WAITING FOR A SLOT: 2 task(s)" in wr.stdout

    # Fallback TDQ_TCAS_MODE=import splits T1.1 & T1.2 across waves in BOTH Rust and Python
    for proj, is_rust in ((proj_r, True), (proj_p, False)):
        assert _run_tdq(
            tdq_bin, ["team", "assign"], cwd=proj, rust_cli=is_rust, extra_env={"TDQ_TCAS_MODE": "import"}
        ).returncode == 0
    imp_r = json.loads((proj_r / "docs" / "tdq" / "team" / f"{slug}.json").read_text(encoding="utf-8"))
    imp_p = json.loads((proj_p / "docs" / "tdq" / "team" / f"{slug}.json").read_text(encoding="utf-8"))
    assert imp_r["tasks"] == imp_p["tasks"]
    assert imp_r["tasks"]["T1.1"]["dot"] != imp_r["tasks"]["T1.2"]["dot"]


def test_team_p1_cross_tool_check_cache_and_pool_reuse_parity(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, _ = tdq_binaries
    slug = "2026-12-04-pool-cache"
    counter = tmp_path / "hits.log"
    c_fwd = str(counter).replace("\\", "/")
    plan_text = (
        "# PLAN — cross-tool pool & cache\n\n"
        "## P1 — par\n"
        f"- [ ] **T1.1** (e5m) First — Test: `python3 bump.py {c_fwd}`\n"
        "  - Chạm: `src/a.txt`\n"
        f"- [ ] **T1.2** (e5m) Second — Test: `python3 bump.py {c_fwd}`\n"
        "  - Chạm: `src/b.txt`\n"
    )
    proj = tmp_path / "repo"
    proj.mkdir()
    _init_git_repo(proj)
    _write_utf8(proj, ".gitignore", ".env\n.tdq-worktrees/\n.tdq-runtime/\n")
    _write_utf8(
        proj,
        "bump.py",
        "import pathlib, sys\np = pathlib.Path(sys.argv[1])\np.write_text((p.read_text() if p.exists() else '') + 'hit\\n', encoding='utf-8')\n",
    )
    subprocess.run(["git", "add", ".gitignore", "bump.py"], cwd=str(proj), check=True)
    subprocess.run(["git", "commit", "-q", "-m", "add bump"], cwd=str(proj), check=True)
    _seed_project(proj, slug, plan_text)

    assert _run_tdq(tdq_bin, ["team", "assign"], cwd=proj, rust_cli=True).returncode == 0
    # Open T1.1 with Python --reuse, commit, check with Python (writes check-cache), merge with Rust --reuse (cache HIT!)
    assert _run_tdq(tdq_bin, ["team", "open", "T1.1", "--reuse"], cwd=proj, rust_cli=False).returncode == 0
    pool = json.loads((proj / ".tdq-runtime" / "worktree-pool.json").read_text(encoding="utf-8"))
    slot1 = Path(pool["slots"][0]["path"])
    assert slot1.is_dir() and "slot-1" in str(slot1)
    _write_utf8(slot1, "src/a.txt", "one\n")
    subprocess.run(["git", "add", "src/a.txt"], cwd=str(slot1), check=True)
    subprocess.run(["git", "commit", "-q", "-m", "t1.1"], cwd=str(slot1), check=True)

    assert _run_tdq(tdq_bin, ["team", "check", "T1.1"], cwd=proj, rust_cli=False).returncode == 0
    assert len(counter.read_text(encoding="utf-8").splitlines()) == 1

    mrg = _run_tdq(tdq_bin, ["team", "merge", "T1.1", "--reuse"], cwd=proj, rust_cli=True)
    assert mrg.returncode == 0, mrg.stderr
    assert "Check-cache HIT" in mrg.stdout
    assert len(counter.read_text(encoding="utf-8").splitlines()) == 1

    # Rust opens T1.2 --reuse and reuses slot-1; drop .env and verify quarantine keeps it safe
    assert _run_tdq(tdq_bin, ["team", "open", "T1.2", "--reuse"], cwd=proj, rust_cli=True).returncode == 0
    pool_after = json.loads((proj / ".tdq-runtime" / "worktree-pool.json").read_text(encoding="utf-8"))
    assert len(pool_after["slots"]) == 1
    assert pool_after["slots"][0]["ma_task"] == "T1.2"
    _write_utf8(slot1, "src/b.txt", "two\n")
    subprocess.run(["git", "add", "src/b.txt"], cwd=str(slot1), check=True)
    subprocess.run(["git", "commit", "-q", "-m", "t1.2"], cwd=str(slot1), check=True)
    _write_utf8(slot1, ".env", "SECRET=keep\n")
    assert _run_tdq(tdq_bin, ["team", "merge", "T1.2", "--reuse"], cwd=proj, rust_cli=False).returncode == 0
    assert (slot1 / ".env").is_file()
    pool_q = json.loads((proj / ".tdq-runtime" / "worktree-pool.json").read_text(encoding="utf-8"))
    assert pool_q["slots"][0]["status"] == "quarantined"

    # Ledger maintains exact 7-field TRUONG rows
    ledger = json.loads((proj / "docs" / "tdq" / "worktrees.json").read_text(encoding="utf-8"))
    for row in ledger["dong"]:
        assert len(row) == 7

    (slot1 / ".env").unlink()
    assert _run_tdq(tdq_bin, ["team", "sweep", "--clean"], cwd=proj, rust_cli=True).returncode == 0


def test_team_qc_remediation_rust_python_parity(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    """QC1.1-QC1.4 parity: file-luat bypass, cmd_wave TCAS hold, corrupt/outside pool containment."""
    tdq_bin, _ = tdq_binaries
    green_cmd = f'"{sys.executable}" -c "pass"'

    # 1. Canonical file-luat normalization parity across bypass vectors
    slug_luat = "2026-12-04-luat-parity"
    bypass_plan = (
        "# PLAN — luat bypass parity\n\n## P1 — sec\n"
        f"- [ ] **T1.1** (e5m) Doc skill — Test: `{green_cmd}`\n  - Chạm: `plugins/tdq-workflow-agy/skills/x/SKILL.md`\n"
        f"- [ ] **T1.2** (e5m) Plugin hook txt — Test: `{green_cmd}`\n  - Chạm: `plugins/tdq-workflow-agy/hooks/a.txt`\n"
        f"- [ ] **T1.3** (e5m) Plugin rules AGENTS — Test: `{green_cmd}`\n  - Chạm: `plugins/tdq-workflow-agy/rules/AGENTS.md`\n"
        f"- [ ] **T1.4** (e5m) Parent traversal hook — Test: `{green_cmd}`\n  - Chạm: `docs/../hooks/foo.md`\n"
        f"- [ ] **T1.5** (e5m) Root escape — Test: `{green_cmd}`\n  - Chạm: `../escape.md`\n"
        f"- [ ] **T1.6** (e5m) Case hook — Test: `{green_cmd}`\n  - Chạm: `Hooks/foo.md`\n"
    )
    pr_l, pp_l = tmp_path / "luat_r", tmp_path / "luat_p"
    for p, is_rs in ((pr_l, True), (pp_l, False)):
        _seed_project(p, slug_luat, bypass_plan)
        assert _run_tdq(tdq_bin, ["team", "assign"], cwd=p, rust_cli=is_rs).returncode == 0
    mr = json.loads((pr_l / "docs" / "tdq" / "team" / f"{slug_luat}.json").read_text(encoding="utf-8"))
    mp = json.loads((pp_l / "docs" / "tdq" / "team" / f"{slug_luat}.json").read_text(encoding="utf-8"))
    assert mr["tasks"] == mp["tasks"]
    assert mr["tasks"]["T1.1"]["quyet_dinh"] == "giao"
    for tid in ("T1.2", "T1.3", "T1.4", "T1.5", "T1.6"):
        assert mr["tasks"][tid]["quyet_dinh"] == "tu_lam"
        assert mr["tasks"][tid]["ly_do"] == "file-luat"

    # 2. team wave stdout parity on TCAS collision (after assign)
    slug_w = "2026-12-04-wave-tcas-parity"
    wave_plan = (
        "# PLAN — wave tcas\n\n## P1 — par\n"
        f"- [>] **T1.1** (e5m) Producer — Test: `{green_cmd}`\n"
        "  - Chạm: `src/prod_a.py`\n  - CONTRACT-DELTA: change `shared_sig()`\n"
        f"- [ ] **T1.2** (e5m) Consumer — Test: `{green_cmd}`\n"
        "  - Chạm: `src/cons_b.py`\n  - Cần: Không\n"
        f"- [ ] **T1.3** (e5m) Clean C — Test: `{green_cmd}`\n"
        "  - Chạm: `src/indep_c.py`\n  - Cần: Không\n"
    )
    pr_w, pp_w = tmp_path / "wave_r", tmp_path / "wave_p"
    outs_w = []
    for p, is_rs in ((pr_w, True), (pp_w, False)):
        _write_utf8(p, "src/prod_a.py", "def shared_sig():\n    return 1\n")
        _write_utf8(p, "src/cons_b.py", "def f():\n    return 0\n")
        _write_utf8(p, "src/indep_c.py", "def ok():\n    return 2\n")
        _seed_project(p, slug_w, wave_plan)
        assert _run_tdq(tdq_bin, ["team", "assign"], cwd=p, rust_cli=is_rs).returncode == 0
        _write_utf8(p, "src/cons_b.py", "from src.prod_a import shared_sig\n\ndef f():\n    return shared_sig()\n")
        res = _run_tdq(tdq_bin, ["team", "wave"], cwd=p, rust_cli=is_rs)
        assert res.returncode == 0
        outs_w.append(res.stdout)
    assert outs_w[0] == outs_w[1]
    assert "Ready: 1 task(s)" in outs_w[0]
    assert "HELD T1.2 — TCAS collision with T1.1:" in outs_w[0]

    # 3. Corrupt worktree-pool.json fail-closed + out-of-pool slot quarantine parity
    for idx, is_rs in enumerate((True, False)):
        proj = tmp_path / f"pool_sec_{idx}"
        proj.mkdir()
        _init_git_repo(proj)
        slug_p = "2026-12-04-pool-sec"
        plan_p = (
            "# PLAN — pool sec\n\n## P1 — par\n"
            f"- [ ] **T1.1** (e5m) Task 1 — Test: `{green_cmd}`\n  - Chạm: `src/a.txt`\n"
        )
        _seed_project(proj, slug_p, plan_p)
        assert _run_tdq(tdq_bin, ["team", "assign"], cwd=proj, rust_cli=is_rs).returncode == 0
        pool_file = proj / ".tdq-runtime" / "worktree-pool.json"
        pool_file.parent.mkdir(parents=True, exist_ok=True)
        pool_file.write_text("{corrupt-json", encoding="utf-8")
        fail_res = _run_tdq(tdq_bin, ["team", "open", "T1.1", "--reuse"], cwd=proj, rust_cli=is_rs)
        assert fail_res.returncode != 0
        assert pool_file.read_text(encoding="utf-8") == "{corrupt-json"

        victim = tmp_path / f"victim_{idx}"
        subprocess.run(["git", "-C", str(proj), "branch", "victim-br", "HEAD"], check=True)
        subprocess.run(["git", "-C", str(proj), "worktree", "add", str(victim), "victim-br"], check=True)
        pool_file.write_text(
            json.dumps({
                "schema_version": 1,
                "slots": [{
                    "slot_id": "slot-victim", "path": str(victim), "status": "free",
                    "slug": "", "ma_task": "", "nhanh": "", "updated_at": "2026-12-04T00:00:00",
                }],
            }),
            encoding="utf-8",
        )
        ok_res = _run_tdq(tdq_bin, ["team", "open", "T1.1", "--reuse"], cwd=proj, rust_cli=is_rs)
        assert ok_res.returncode == 0, ok_res.stderr
        assert "slot-1" in ok_res.stdout
        v_br = subprocess.check_output(["git", "-C", str(victim), "rev-parse", "--abbrev-ref", "HEAD"], text=True, encoding="utf-8").strip()
        assert v_br == "victim-br"
        q_pool = json.loads(pool_file.read_text(encoding="utf-8"))
        assert q_pool["slots"][0]["status"] == "quarantined"


def _setup_force_clean_parity_proj(proj: Path, slug: str, plan_text: str) -> None:
    proj.mkdir(parents=True, exist_ok=True)
    _init_git_repo(proj)
    _write_utf8(proj, ".gitignore", ".env\n.env.*\n*.pem\n*.key\n*secret*\n*credential*\nid_rsa*\n.venv/\ntarget/\n.tdq-worktrees/\n.tdq-runtime/\n")
    _write_utf8(proj, "src/f1.txt", "seed1\n")
    _write_utf8(proj, "src/f2.txt", "seed2\n")
    subprocess.run(["git", "-C", str(proj), "add", ".gitignore", "src/f1.txt", "src/f2.txt"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(proj), "commit", "-q", "-m", "seed"], check=True, capture_output=True)
    _seed_project(proj, slug, plan_text)


def _commit_task_branch(proj: Path, tdq_bin: Path, slug: str, task_id: str, rel: str, content: str, *, rust_cli: bool) -> Path:
    assert _run_tdq(tdq_bin, ["team", "open", task_id], cwd=proj, rust_cli=rust_cli).returncode == 0
    wt = proj / ".tdq-worktrees" / slug / task_id.lower()
    _write_utf8(wt, rel, content)
    subprocess.run(["git", "-C", str(wt), "add", rel], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(wt), "commit", "-q", "-m", task_id], check=True, capture_output=True)
    return wt


def test_team_sweep_force_clean_secret_denylist_and_7_field_parity(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    """Compare Python and Rust sweep --clean --force-clean on caches, secrets, unmerged, and 7 fields."""
    tdq_bin, _ = tdq_binaries
    slug = "2026-12-05-2208-sweep-fc-par"
    green_cmd = f'"{sys.executable}" -c "pass"'
    plan_text = (
        "# PLAN — sweep fc parity\n\n## P1 — work\n"
        f"- [ ] **T1.1** (e5m) Task 1 — Test: `{green_cmd}`\n  - Chạm: `src/f1.txt`\n"
        f"- [ ] **T1.2** (e5m) Task 2 — Test: `{green_cmd}`\n  - Chạm: `src/f2.txt`\n"
    )
    for is_rs, tag in ((True, "fc_rs"), (False, "fc_py")):
        proj = tmp_path / tag
        _setup_force_clean_parity_proj(proj, slug, plan_text)
        req_clean = _run_tdq(tdq_bin, ["team", "sweep", "--force-clean"], cwd=proj, rust_cli=is_rs)
        assert req_clean.returncode == 1 and "--force-clean requires --clean" in req_clean.stderr
        assert _run_tdq(tdq_bin, ["team", "assign"], cwd=proj, rust_cli=is_rs).returncode == 0

        wt1 = _commit_task_branch(proj, tdq_bin, slug, "T1.1", "src/f1.txt", "done\n", rust_cli=is_rs)
        _write_utf8(wt1, ".venv/site/ok.py", "ok = 1\n")
        _write_utf8(wt1, "target/debug/bin.dat", "bin\n")
        _write_utf8(wt1, ".env", "API_KEY=keep\n")
        _write_utf8(wt1, "untracked_keys/id_ed25519", "ED25519_KEEP\n")
        _write_utf8(wt1, "cert.pem", "CERT\n")
        assert _run_tdq(tdq_bin, ["team", "merge", "T1.1"], cwd=proj, rust_cli=is_rs).returncode == 0
        assert wt1.is_dir()

        wt2 = _commit_task_branch(proj, tdq_bin, slug, "T1.2", "src/f2.txt", "unmerged\n", rust_cli=is_rs)
        _write_utf8(wt2, "target/unmerged.o", "keep\n")

        assert _run_tdq(tdq_bin, ["team", "sweep", "--clean"], cwd=proj, rust_cli=is_rs).returncode == 1
        blk = _run_tdq(tdq_bin, ["team", "sweep", "--clean", "--force-clean"], cwd=proj, rust_cli=is_rs)
        assert blk.returncode == 1 and blk.stderr == ""
        assert (wt1 / ".env").is_file() and (wt1 / "cert.pem").is_file() and (wt1 / "untracked_keys" / "id_ed25519").is_file()
        assert (wt2 / "target" / "unmerged.o").is_file()

        for sec in (".env", "cert.pem", "untracked_keys/id_ed25519"):
            (wt1 / sec).unlink()
        (wt1 / "untracked_keys").rmdir()
        assert _run_tdq(tdq_bin, ["team", "merge", "T1.2"], cwd=proj, rust_cli=is_rs).returncode == 0
        ok = _run_tdq(tdq_bin, ["team", "sweep", "--don", "--don-manh"], cwd=proj, rust_cli=is_rs)
        assert ok.returncode == 0 and ok.stderr == "", ok.stdout + ok.stderr
        assert not wt1.exists() and not wt2.exists()
        ledger = json.loads((proj / "docs" / "tdq" / "worktrees.json").read_text(encoding="utf-8"))
        assert len(ledger["dong"]) == 2 and all(len(row) == 7 for row in ledger["dong"])
        assert all(row["trang_thai"] == "dong" for row in ledger["dong"])


def test_team_sweep_qc12_utf8_secrets_sibling_scope_and_untracked_unmerged(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    """QC1.2 parity: non-ASCII dir secrets preserved, sibling prefix kept, untracked unmerged kept."""
    tdq_bin, _ = tdq_binaries
    slug = "2026-12-05-2211-qc12-sweep"
    green_cmd = f'"{sys.executable}" -c "pass"'
    plan_text = f"# PLAN\n\n## P1 — w\n- [ ] **T1.1** (e5m) T1 — Test: `{green_cmd}`\n  - Chạm: `src/f1.txt`\n"
    for is_rs, tag in ((True, "u_rs"), (False, "u_py")):
        proj = tmp_path / tag
        _setup_force_clean_parity_proj(proj, slug, plan_text)
        assert _run_tdq(tdq_bin, ["team", "assign"], cwd=proj, rust_cli=is_rs).returncode == 0
        wt = _commit_task_branch(proj, tdq_bin, slug, "T1.1", "src/f1.txt", "ok\n", rust_cli=is_rs)
        _write_utf8(wt, "thư-mục/.env", "SECRET_VN=keep\n")
        _write_utf8(wt, "thư-mục/server.key", "KEY_VN=keep\n")
        assert _run_tdq(tdq_bin, ["team", "merge", "T1.1"], cwd=proj, rust_cli=is_rs).returncode == 0

        sib = proj / ".tdq-worktrees-other" / "wt-sib"
        subprocess.run(["git", "-C", str(proj), "worktree", "add", "-b", f"tdq/{slug}/sib", str(sib), "HEAD"], check=True, capture_output=True)
        unm = proj / ".tdq-worktrees" / slug / "wt-unm"
        subprocess.run(["git", "-C", str(proj), "worktree", "add", "-b", f"tdq/{slug}/unm", str(unm), "HEAD"], check=True, capture_output=True)
        _write_utf8(unm, "ahead.txt", "ahead\n")
        subprocess.run(["git", "-C", str(unm), "add", "ahead.txt"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(unm), "commit", "-q", "-m", "unmerged"], check=True, capture_output=True)

        blk = _run_tdq(tdq_bin, ["team", "sweep", "--clean", "--force-clean"], cwd=proj, rust_cli=is_rs)
        assert blk.returncode == 1
        assert (wt / "thư-mục" / ".env").is_file() and (wt / "thư-mục" / "server.key").is_file()
        assert sib.is_dir() and unm.is_dir()
        subprocess.run(["git", "-C", str(proj), "worktree", "remove", "--force", str(sib)], check=False, capture_output=True)
        subprocess.run(["git", "-C", str(proj), "worktree", "remove", "--force", str(unm)], check=False, capture_output=True)

