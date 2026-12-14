"""Golden parity tests comparing Rust `tdq-dispatch tdq state ...` vs Python `tdq_state.py`."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
TDQ_STATE_PY = ROOT / "plugins" / "tdq-workflow-agy" / "scripts" / "tdq_state.py"
MANIFEST_PATH = ROOT / "hooks" / "rust" / "tdq-dispatch" / "Cargo.toml"
EXE_NAME = "tdq-dispatch.exe" if sys.platform.startswith("win") else "tdq-dispatch"


def _cargo_target_dir() -> Path:
    env_dir = os.environ.get("CARGO_TARGET_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    return Path(os.environ.get("TEMP") or os.environ.get("TMP") or "/tmp") / "tdq-t21-target"


@pytest.fixture(scope="session")
def rust_bin() -> Path:
    """Locate or build the worktree's `tdq-dispatch` release/debug binary."""
    env_bin = os.environ.get("TDQ_RUST_BIN", "").strip()
    if env_bin and Path(env_bin).is_file():
        return Path(env_bin)

    env_target = os.environ.get("CARGO_TARGET_DIR", "").strip()
    if env_target:
        for profile in ("release", "debug"):
            cand = Path(env_target) / profile / EXE_NAME
            if cand.is_file():
                return cand

    crate_target = ROOT / "hooks" / "rust" / "tdq-dispatch" / "target"
    for cand in (
        crate_target / "release" / EXE_NAME,
        ROOT / "bin" / EXE_NAME,
        ROOT / "plugins" / "tdq-workflow-agy" / "bin" / EXE_NAME,
        crate_target / "debug" / EXE_NAME,
    ):
        if cand.is_file():
            return cand

    target_dir = _cargo_target_dir()
    for profile in ("release", "debug"):
        cand = target_dir / profile / EXE_NAME
        if cand.is_file():
            return cand

    cargo = shutil.which("cargo")
    if cargo is None:
        pytest.skip("cargo not available to compile tdq-dispatch")

    env = dict(os.environ)
    env["CARGO_TARGET_DIR"] = str(target_dir)
    proc = subprocess.run(
        [cargo, "build", "--manifest-path", str(MANIFEST_PATH)],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert proc.returncode == 0, f"cargo build failed:\n{proc.stdout}\n{proc.stderr}"
    built = target_dir / "debug" / EXE_NAME
    assert built.is_file(), f"missing compiled binary at {built}"
    return built


def _run_py(proj: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["TDQ_PROJECT_DIR"] = str(proj)
    env["TDQ_RUST_CLI"] = "0"
    env["TDQ_LOG"] = "0"
    cmd = (
        ["py", "-3", "-B", "-X", "utf8", str(TDQ_STATE_PY), *args]
        if sys.platform.startswith("win")
        else [sys.executable, "-B", "-X", "utf8", str(TDQ_STATE_PY), *args]
    )
    return subprocess.run(
        cmd,
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _run_rust(bin_path: Path, proj: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["TDQ_PROJECT_DIR"] = str(proj)
    env["TDQ_PLUGIN_ROOT"] = str(ROOT / "plugins" / "tdq-workflow-agy")
    env["TDQ_LOG"] = "0"
    env.pop("TDQ_RUST_CLI", None)
    return subprocess.run(
        [str(bin_path), "tdq", "state", *args],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _run_rust_cli(bin_path: Path, proj: Path, subcmd: str, args: list[str]) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["TDQ_PROJECT_DIR"] = str(proj)
    env["TDQ_PLUGIN_ROOT"] = str(ROOT / "plugins" / "tdq-workflow-agy")
    env["TDQ_LOG"] = "0"
    env.pop("TDQ_RUST_CLI", None)
    return subprocess.run(
        [str(bin_path), "cli", subcmd, *args],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _write_state(proj: Path, data: dict[str, Any]) -> None:
    path = proj / "docs" / "tdq" / "state.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _read_state(proj: Path) -> dict[str, Any]:
    return json.loads((proj / "docs" / "tdq" / "state.json").read_text(encoding="utf-8"))


def _strip_timestamps(obj: Any) -> Any:
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k in ("updated_at", "started_at", "at", "quyet_at", "spec_approved_at", "plan_approved_at", "quick_approved_at", "opened_at"):
                out[k] = "<TS>" if v is not None else None
            else:
                out[k] = _strip_timestamps(v)
        return out
    if isinstance(obj, list):
        return [_strip_timestamps(i) for i in obj]
    return obj


def _normalize_md(text: str, proj: Path) -> str:
    norm = re.sub(r"^Updated: [^\s·]+", "Updated: <TS>", text, flags=re.MULTILINE)
    return norm.replace(str(proj), "<PROJ>")


def test_next_brief_idle_with_active_request_parity(tmp_path: Path, rust_bin: Path) -> None:
    """Fix bug: state-next --brief and tdq state next --brief must handle phase=idle with active_request."""
    cases = [
        {"schema_version": 6, "active_request": "2026-11-30-1800-idle-full", "lane": "full", "phase": "idle"},
        {"schema_version": 6, "active_request": "2026-11-30-1800-idle-q0", "lane": "quick", "phase": "idle", "quick_approved": False},
        {"schema_version": 6, "active_request": "2026-11-30-1800-idle-q1", "lane": "quick", "phase": "idle", "quick_approved": True},
        {"schema_version": 6, "active_request": "2026-11-30-1800-inv", "lane": "full", "phase": "idle", "work_kind": "investigate"},
    ]
    for idx, st in enumerate(cases):
        proj = tmp_path / f"case_{idx}"
        _write_state(proj, st)
        py_res = _run_py(proj, ["next", "--brief"])
        rs_tdq = _run_rust(rust_bin, proj, ["next", "--brief"])
        rs_cli = _run_rust_cli(rust_bin, proj, "state-next", ["--brief", "--cwd", str(proj)])
        assert py_res.returncode == 0
        assert rs_tdq.returncode == 0
        assert rs_cli.returncode == 0
        assert rs_tdq.stdout == py_res.stdout
        assert rs_cli.stdout == py_res.stdout


def test_get_and_next_full_parity(tmp_path: Path, rust_bin: Path) -> None:
    """Compare get (missing/full/keys) and full next across multiple phases and modes."""
    proj_empty = tmp_path / "empty"
    proj_empty.mkdir()
    assert _run_rust(rust_bin, proj_empty, ["next"]).stdout == _run_py(proj_empty, ["next"]).stdout
    assert _run_rust(rust_bin, proj_empty, ["next", "--brief"]).stdout == _run_py(proj_empty, ["next", "--brief"]).stdout
    assert json.loads(_run_rust(rust_bin, proj_empty, ["get"]).stdout) == json.loads(_run_py(proj_empty, ["get"]).stdout)

    states = [
        {"schema_version": 6, "active_request": "2026-11-30-1800-a", "lane": "full", "phase": "analyze"},
        {"schema_version": 6, "active_request": "2026-11-30-1800-b", "lane": "full", "phase": "spec"},
        {"schema_version": 6, "active_request": "2026-11-30-1800-c", "lane": "full", "phase": "mode", "spec_approved": True, "plan_approved": True},
        {"schema_version": 6, "active_request": "2026-11-30-1800-d", "lane": "full", "phase": "implement", "implement_mode": "subagent"},
        {"schema_version": 6, "active_request": "2026-11-30-1800-e", "lane": "quick", "phase": "analyze", "quick_approved": False},
        {
            "schema_version": 6,
            "active_request": "2026-11-30-1800-f",
            "lane": "full",
            "phase": "qc",
            "work_kind": "investigate",
            "lech_spec": [{"id": 1, "q": "Q1", "nguong": "<5ms", "do": "8ms", "chon": "10ms", "ly_do": "io", "trang_thai": "cho"}],
        },
    ]
    for idx, st in enumerate(states):
        proj = tmp_path / f"st_{idx}"
        _write_state(proj, st)
        for cmd in (["next"], ["next", "--brief"], ["get", "phase"], ["get", "active_request"], ["get", "spec_approved"], ["get", "unknown_k"]):
            rs = _run_rust(rust_bin, proj, cmd)
            py = _run_py(proj, cmd)
            assert rs.returncode == py.returncode, f"rc mismatch on {cmd} case {idx}"
            assert rs.stdout == py.stdout, f"stdout mismatch on {cmd} case {idx}"
        assert json.loads(_run_rust(rust_bin, proj, ["get"]).stdout) == json.loads(_run_py(proj, ["get"]).stdout)


def test_modes_and_phases_doc_parity(tmp_path: Path, rust_bin: Path) -> None:
    """Compare modes, modes --json, phases-doc, and phases-doc --plugin-root."""
    for args in (["modes"], ["modes", "--json"], ["phases-doc"], ["phases-doc", "--plugin-root"]):
        rs = _run_rust(rust_bin, tmp_path, args)
        py = _run_py(tmp_path, args)
        assert rs.returncode == py.returncode == 0
        if "--json" in args:
            assert json.loads(rs.stdout) == json.loads(py.stdout)
        else:
            assert rs.stdout == py.stdout


def test_state_mutations_parity_init_set_pause_resume_lech(tmp_path: Path, rust_bin: Path) -> None:
    """Compare init, set, pause, resume, lech add/list/duyet across Rust and Python."""
    proj_r = tmp_path / "rust_proj"
    proj_p = tmp_path / "py_proj"
    proj_r.mkdir()
    proj_p.mkdir()

    slug = "2026-11-30-1800-parity-mut"
    sequence = [
        ["init", slug, "full", "--kind", "build", "--lang", "en"],
        ["set", f"spec_file=docs/tdq/spec/{slug}.md", "muc_gat=lite", "muc_qc=ultra"],
        ["set", "phase=spec"],
        ["pause", "--loai", "dau-vao-user", "--ly-do", "waiting on secret"],
        ["resume"],
        ["lech", "add", "--q", "Q1", "--nguong", "<100ms", "--do", "140ms", "--chon", "160ms", "--ly-do", "cold disk"],
        ["lech", "list"],
        ["lech", "list", "--json"],
        ["lech", "duyet", "1", "--by", "accepted"],
    ]
    for cmd in sequence:
        rs = _run_rust(rust_bin, proj_r, cmd)
        py = _run_py(proj_p, cmd)
        assert rs.returncode == py.returncode == 0, f"cmd={cmd}\nrs_err={rs.stderr}\npy_err={py.stderr}"
        if "--json" in cmd:
            assert _strip_timestamps(json.loads(rs.stdout)) == _strip_timestamps(json.loads(py.stdout))
        else:
            assert rs.stdout == py.stdout, f"stdout mismatch on {cmd}"
        assert _strip_timestamps(_read_state(proj_r)) == _strip_timestamps(_read_state(proj_p))

    md_r_bytes = (proj_r / "docs" / "tdq" / "STATE.md").read_bytes()
    md_p_bytes = (proj_p / "docs" / "tdq" / "STATE.md").read_bytes()
    assert b"\r\n" not in md_r_bytes, "Rust STATE.md must use LF endings"
    md_r_txt = md_r_bytes.decode("utf-8")
    assert "schema 6" in md_r_txt and "tdq state" in md_r_txt and "tdq_state.py" in md_r_txt
    ts_r = _read_state(proj_r)["updated_at"]
    ts_p = _read_state(proj_p)["updated_at"]
    assert re.search(r"[+-]\d{2}:\d{2}$", ts_r) and ts_r[-6:] == ts_p[-6:]
    assert _normalize_md(md_r_txt, proj_r) == _normalize_md(
        md_p_bytes.decode("utf-8").replace("\r\n", "\n"), proj_p
    )
    # Confirm native Rust execution (no rc=20 fallback) on core cli state subcommands
    assert _run_rust_cli(rust_bin, proj_r, "state", ["get", "phase", "--cwd", str(proj_r)]).returncode == 0
    assert _run_rust_cli(rust_bin, proj_r, "state", ["modes", "--cwd", str(proj_r)]).returncode == 0


def _setup_valid_spec_and_manifest(proj: Path, slug: str) -> None:
    spec_rel = f"docs/tdq/spec/{slug}.md"
    spec_path = proj / spec_rel
    spec_path.parent.mkdir(parents=True, exist_ok=True)
    cand_rel = f"docs/tdq/spec/{slug}-cand.json"
    cand_path = proj / cand_rel
    cand_path.write_text('{"schema_version": 1}\n', encoding="utf-8")
    art_rel = f"docs/tdq/spec/{slug}-preview.html"
    art_path = proj / art_rel
    art_path.write_text("<html><body>preview</body></html>\n", encoding="utf-8")
    man_rel = f"docs/tdq/spec/{slug}-preview.manifest.json"
    man_path = proj / man_rel

    doc_digest = hashlib.sha256(b"# Spec\n\n## 1. Scope\nDemo scope.\n\n\n").hexdigest()
    cand_digest = hashlib.sha256(cand_path.read_bytes()).hexdigest()
    art_digest = hashlib.sha256(art_path.read_bytes()).hexdigest()

    manifest = {
        "schema_version": 1,
        "request": slug,
        "lane": "full",
        "evidence_kind": "planned",
        "revision": None,
        "document_path": spec_rel,
        "document_digest": doc_digest,
        "candidate_path": cand_rel,
        "candidate_digest": cand_digest,
        "artifact_path": art_rel,
        "artifact_digest": art_digest,
        "source_paths": [],
        "source_files": {},
        "coverage": {},
        "engine": "archify",
        "receipt": {},
    }
    man_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    man_digest = hashlib.sha256(man_path.read_bytes()).hexdigest()
    bound_text = (
        "# Spec\n\n## 1. Scope\nDemo scope.\n\n"
        f"<!-- tdq-archify-binding:start -->\n"
        f"<!-- manifest: {slug}-preview.manifest.json -->\n"
        f"<!-- manifest_digest: {man_digest} -->\n"
        f"<!-- tdq-archify-binding:end -->\n"
    )
    spec_path.write_text(bound_text, encoding="utf-8")


def test_approve_bo_qua_archify_and_manifest_parity(tmp_path: Path, rust_bin: Path) -> None:
    """Compare approve spec (refusal, --bo-qua-archify, valid manifest JSON), approve plan, approve quick."""
    slug = "2026-11-30-1800-app-gate"

    # 1. Refusal without manifest or --bo-qua-archify, then success with --bo-qua-archify
    for runner_name, runner in (("rust", lambda p, a: _run_rust(rust_bin, p, a)), ("py", _run_py)):
        proj = tmp_path / f"bo_qua_{runner_name}"
        proj.mkdir()
        assert runner(proj, ["init", slug, "full"]).returncode == 0
        spec_p = proj / "docs" / "tdq" / "spec" / f"{slug}.md"
        spec_p.parent.mkdir(parents=True, exist_ok=True)
        spec_p.write_text("# Spec\n\n## 1. Overview\nSimple spec.\n", encoding="utf-8")
        assert runner(proj, ["set", f"spec_file=docs/tdq/spec/{slug}.md", "phase=spec"]).returncode == 0

        refused = runner(proj, ["approve", "spec", "--by", "looks good"])
        assert refused.returncode == 1
        assert _read_state(proj)["spec_approved"] is False

        ok_spec = runner(proj, ["approve", "spec", "--by", "looks good", "--bo-qua-archify", "text only"])
        assert ok_spec.returncode == 0, ok_spec.stderr

    assert _strip_timestamps(_read_state(tmp_path / "bo_qua_rust")) == _strip_timestamps(_read_state(tmp_path / "bo_qua_py"))

    # 2. Valid manifest JSON + plan approval + quick approval
    proj_mr = tmp_path / "man_rust"
    proj_mp = tmp_path / "man_py"
    for p, run in ((proj_mr, lambda a: _run_rust(rust_bin, proj_mr, a)), (proj_mp, lambda a: _run_py(proj_mp, a))):
        p.mkdir()
        assert run(["init", slug, "full"]).returncode == 0
        _setup_valid_spec_and_manifest(p, slug)
        assert run(["set", f"spec_file=docs/tdq/spec/{slug}.md", "phase=spec"]).returncode == 0
        res = run(["approve", "spec", "--by", "verified"])
        assert res.returncode == 0, res.stderr
        assert _read_state(p)["archify_bo_qua"] is None

        plan_p = p / "docs" / "tdq" / "plan" / f"{slug}.md"
        plan_p.parent.mkdir(parents=True, exist_ok=True)
        plan_p.write_text(
            "# Plan\n\n"
            "## Phân bổ Model & Effort\n"
            "- implement: model A\n- qc: model B\n- report: model C\n\n"
            "## Tasks\n"
            "- [ ] **T1** Update docs note\n"
            "  - Chạm: `docs/tdq/note.md`\n"
            "  - Test: `py -3 -m pytest tests/test_rust_parity_state.py`\n",
            encoding="utf-8",
        )
        assert run(["set", "phase=plan", f"plan_file=docs/tdq/plan/{slug}.md"]).returncode == 0
        assert run(["approve", "plan", "--mode", "subagent", "--by", "go ahead"]).returncode == 0

    assert _strip_timestamps(_read_state(proj_mr)) == _strip_timestamps(_read_state(proj_mp))
    assert _run_rust_cli(rust_bin, proj_mr, "state", ["approve", "spec", "--by", "verified", "--cwd", str(proj_mr)]).returncode == 0


def test_escalate_eval_hotfix_reset_and_legacy_delegate(tmp_path: Path, rust_bin: Path) -> None:
    """Compare escalate-to-build, eval-enable, hotfix, reset-breaker, reset, and schema<6 delegation."""
    slug = "2026-11-30-1800-misc"
    proj_r = tmp_path / "misc_r"
    proj_p = tmp_path / "misc_p"
    proj_r.mkdir()
    proj_p.mkdir()

    cmds = [
        ["init", slug, "full", "--kind", "investigate"],
        ["eval-enable", "--by", "run evals"],
        ["escalate-to-build", "--by", "need code fix"],
        ["hotfix", slug, "--by", "urgent fix"],
        ["reset-breaker", "--json"],
        ["reset"],
    ]
    for cmd in cmds:
        rs = _run_rust(rust_bin, proj_r, cmd)
        py = _run_py(proj_p, cmd)
        assert rs.returncode == py.returncode == 0, f"cmd={cmd}\nrs_err={rs.stderr}\npy_err={py.stderr}"
        if "--json" in cmd:
            assert json.loads(rs.stdout) == json.loads(py.stdout)
        assert _strip_timestamps(_read_state(proj_r)) == _strip_timestamps(_read_state(proj_p))

    # Legacy schema_version < 6: cli returns 20, frontdoor tdq delegates seamlessly to Python
    proj_leg = tmp_path / "legacy"
    _write_state(proj_leg, {"schema_version": 5, "active_request": "2026-08-01-old", "phase": "spec"})
    assert _run_rust_cli(rust_bin, proj_leg, "state-get", ["phase", "--cwd", str(proj_leg)]).returncode == 20
    tdq_leg = _run_rust(rust_bin, proj_leg, ["get", "phase"])
    assert tdq_leg.returncode == 0
    assert tdq_leg.stdout.strip() == "spec"


def _seed_preapprove_plan(proj: Path, slug: str, ops_lines: list[str], *, lane: str = "full") -> Path:
    plan_rel = f"docs/tdq/plan/{slug}.md"
    plan_p = proj / plan_rel
    plan_p.parent.mkdir(parents=True, exist_ok=True)
    ops_md = "\n".join(["## Quyền lệnh bảo vệ", *ops_lines])
    plan_p.write_text(
        f"# PLAN — {slug}\n\n"
        "## Phân bổ Model & Effort\n- implement: model A\n- qc: model B\n- report: model C\n\n"
        f"{ops_md}\n\n## P1 — core\n"
        "- [ ] **T1.1** (e5m) Update note — Test: `py -3 -m pytest`\n"
        "  - Req: §2 #1 · Ngoài phạm vi: GIỮ NGUYÊN phần khác\n"
        "  - Chạm: `docs/tdq/note.md`\n"
        "  - Trước → Sau: Cũ → Mới\n"
        "  - Tiêu chí chấp nhận (EARS): KHI chạy test, HỆ THỐNG PHẢI trả về 0\n"
        "  - Logic cốt lõi: Cập nhật ghi chú\n",
        encoding="utf-8",
    )
    if lane == "full":
        _setup_valid_spec_and_manifest(proj, slug)
    return plan_p


def test_approve_protected_ops_exclude_no_preapprove_and_quick_parity(
    tmp_path: Path, rust_bin: Path
) -> None:
    """Compare Python and Rust approve --exclude-op, --no-preapprove, invalid key error, and quick lane."""
    slug_f = "2026-12-05-2206-approve-full"
    ops_lines = [
        "- `git:worktree-clean` — Clean worktrees",
        "- `git:push` — Push branch",
        "- `mcp:demo::delete_item` — Clean staging",
    ]
    pr_f, pp_f = tmp_path / "ap_r", tmp_path / "ap_p"
    for proj, runner in ((pr_f, lambda args: _run_rust(rust_bin, pr_f, args)), (pp_f, lambda args: _run_py(pp_f, args))):
        _seed_preapprove_plan(proj, slug_f, ops_lines, lane="full")
        assert runner(["init", slug_f, "full"]).returncode == 0
        assert runner(["set", f"spec_file=docs/tdq/spec/{slug_f}.md", "phase=spec"]).returncode == 0
        assert runner(["approve", "spec", "--by", "duyet spec"]).returncode == 0
        assert runner(["set", "phase=plan", f"plan_file=docs/tdq/plan/{slug_f}.md"]).returncode == 0
        assert runner(["approve", "plan", "--mode", "subagent", "--by", "ok", "--exclude-op", "git:*"]).returncode != 0
        assert runner(["approve", "plan", "--mode", "subagent", "--by", "duyet", "--exclude-op", "git:push"]).returncode == 0
        assert runner(["set", "phase=plan"]).returncode == 0
        assert runner(["approve", "plan", "--mode", "subagent", "--by", "duyet", "--no-preapprove"]).returncode == 0

    sr, sp = _strip_timestamps(_read_state(pr_f)), _strip_timestamps(_read_state(pp_f))
    assert sr == sp and sr["schema_version"] == 6
    assert sr["plan_descriptor"]["pre_approved_ops"] == []
    assert len(sr["plan_descriptor"]["ops_section_sha256"]) == 64

    slug_q = "2026-12-05-2207-approve-quick"
    pr_q, pp_q = tmp_path / "aq_r", tmp_path / "aq_p"
    for proj, runner in ((pr_q, lambda args: _run_rust(rust_bin, pr_q, args)), (pp_q, lambda args: _run_py(pp_q, args))):
        _seed_preapprove_plan(proj, slug_q, ops_lines, lane="quick")
        assert runner(["init", slug_q, "quick"]).returncode == 0
        assert runner(["approve", "quick", "--mode", "main", "--by", "ok", "--bo-qua-archify", "test", "--exclude-op", "git:push"]).returncode == 0

    qr, qp = _strip_timestamps(_read_state(pr_q)), _strip_timestamps(_read_state(pp_q))
    assert qr == qp
    assert qr["quick_descriptor"]["pre_approved_ops"] == ["git:worktree-clean", "mcp:demo::delete_item"]
    assert qr["quick_descriptor"]["pre_approved_ops_excluded"] == ["git:push"]


def test_approve_rejects_out_of_workspace_plan_file_for_preapprove(
    tmp_path: Path, rust_bin: Path
) -> None:
    """QC1.2 + H4 parity: `set plan_file` rejects out-of-workspace path AND direct tampered state never pre-approves."""
    ext_plan = tmp_path / "ext_plan.md"
    ext_plan.write_text("# PLAN\n\n## Protected Operations\n- `git:repo-clean` — Escape\n", encoding="utf-8")
    slug = "2026-12-05-2212-ext-plan"
    for tag, is_rs in (("r", True), ("p", False)):
        proj = tmp_path / f"ws_{tag}"
        proj.mkdir(parents=True)
        runner = (lambda a, d=proj: _run_rust(rust_bin, d, a)) if is_rs else (lambda a, d=proj: _run_py(d, a))
        assert runner(["init", slug, "quick"]).returncode == 0
        assert runner(["set", f"plan_file={ext_plan}"]).returncode == 1
        st_path = proj / "docs" / "tdq" / "state.json"
        st_seed = json.loads(st_path.read_text(encoding="utf-8"))
        st_seed["plan_file"] = str(ext_plan)
        st_path.write_text(json.dumps(st_seed), encoding="utf-8")
        assert runner(["approve", "quick", "--mode", "main", "--by", "ok", "--bo-qua-archify", "t"]).returncode == 0
        st = _read_state(proj)
        assert st["quick_descriptor"].get("pre_approved_ops") is None
        assert st["quick_descriptor"].get("ops_section_sha256") is None


def _valid_v242_plan(slug: str, mode_line: str) -> str:
    return (
        f"# PLAN — {slug}\n\n"
        f"{mode_line}\n\n"
        "## Phân bổ Model & Effort\n- implement: model A\n- qc: model B\n- report: model C\n\n"
        "## P1 — core\n"
        "- [ ] **T1.1** (e5m) Update note — Test: `uv run pytest tests/test_state_file.py -q`\n"
        "  - Req: §2 #1 · Ngoài phạm vi: GIỮ NGUYÊN phần khác\n"
        "  - Chạm: `docs/tdq/note.md`\n"
        "  - Neo & Công cụ: `Edit` on `docs/tdq/note.md`\n"
        "  - Trước → Sau: Cũ → Mới\n"
        "  - Tiêu chí chấp nhận (EARS): KHI chạy test, HỆ THỐNG PHẢI trả về 0\n"
        "  - Logic cốt lõi: Cập nhật ghi chú\n"
        "  - Ca góc hiểm & Assert:\n"
        "    - Tiêu chí: `assert ok`\n"
    )


def test_direct_cli_state_gates_no_delegate_and_auto_mode(tmp_path: Path, rust_bin: Path) -> None:
    """Direct `cli state` runs R14, R15, Archify, auto-mode, and quick exemption without rc=20."""
    slug = "2026-12-08-2130-direct-gate"
    pr_r, pr_p = tmp_path / "dir_r", tmp_path / "dir_p"
    for proj, is_rs in ((pr_r, True), (pr_p, False)):
        proj.mkdir()
        run = (lambda a, d=proj: _run_rust_cli(rust_bin, d, "state", [*a, "--cwd", str(d)])) if is_rs else (lambda a, d=proj: _run_py(d, a))
        assert run(["init", slug, "full"]).returncode == 0
        _setup_valid_spec_and_manifest(proj, slug)
        spec_p = proj / "docs" / "tdq" / "spec" / f"{slug}.md"
        # Unmeasured numeric threshold in ## 6. blocks approve spec natively (rc=1, not 20)
        unmeasured_body = (
            "# Spec\n\n## 1. Scope\nDemo.\n\n## 6. Định nghĩa xong\n"
            "| ID | Mục | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |\n"
            "|---|---|---|---|---|\n"
            "| Q1 | Speed | <= 50ms | — | — |\n"
        )
        spec_p.write_text(unmeasured_body, encoding="utf-8")
        assert run(["set", f"spec_file=docs/tdq/spec/{slug}.md", "phase=spec"]).returncode == 0
        r_bad = run(["approve", "spec", "--by", "ok", "--bo-qua-archify", "test"])
        assert r_bad.returncode == 1
        assert "[R14]" in r_bad.stderr
        r_bq = run(["approve", "spec", "--by", "ok", "--bo-qua-do", "measured later", "--bo-qua-archify", "test"])
        assert r_bq.returncode == 0, r_bq.stderr
        assert _read_state(proj)["spec_bo_qua_do"]["ly_do"] == "measured later"

        # Valid plan with R15 and declared mode `subagent` sets phase=implement without --mode
        plan_rel = f"docs/tdq/plan/{slug}.md"
        plan_p = proj / plan_rel
        plan_p.parent.mkdir(parents=True, exist_ok=True)
        plan_p.write_text("# Plan\n\n- [ ] **T1** Bad — Test: `true`\n", encoding="utf-8")
        r_set_bad = run(["set", f"plan_file={plan_rel}"])
        assert r_set_bad.returncode == 1

        plan_p.write_text(_valid_v242_plan(slug, "Mode thực thi: subagent — parallel"), encoding="utf-8")
        r_set_ok = run(["set", "phase=plan", f"plan_file={plan_rel}"])
        assert r_set_ok.returncode == 0, r_set_ok.stderr
        r_app_auto = run(["approve", "plan", "--by", "duyet plan"])
        assert r_app_auto.returncode == 0, r_app_auto.stderr
        st = _read_state(proj)
        assert st["phase"] == "implement" and st["implement_mode"] == "subagent"

        # --mode main overrides declared subagent
        assert run(["set", "phase=plan"]).returncode == 0
        plan_p.write_text(_valid_v242_plan(slug, "Mode thực thi: subagent — parallel #2"), encoding="utf-8")
        r_app_ovr = run(["approve", "plan", "--mode", "main", "--by", "override"])
        assert r_app_ovr.returncode == 0, r_app_ovr.stderr
        assert _read_state(proj)["implement_mode"] == "main"

    assert _strip_timestamps(_read_state(pr_r)) == _strip_timestamps(_read_state(pr_p))

    # Quick lane without flow manifest + lightweight R14 + auto-mode
    q_slug = "2026-12-08-2131-quick-direct"
    qr_d, qp_d = tmp_path / "qd_r", tmp_path / "qd_p"
    for proj, is_rs in ((qr_d, True), (qp_d, False)):
        proj.mkdir()
        run = (lambda a, d=proj: _run_rust_cli(rust_bin, d, "state", [*a, "--cwd", str(d)])) if is_rs else (lambda a, d=proj: _run_py(d, a))
        assert run(["init", q_slug, "quick"]).returncode == 0
        qp = proj / "docs" / "tdq" / "plan" / f"{q_slug}.md"
        qp.parent.mkdir(parents=True, exist_ok=True)
        qp.write_text(
            "# QUICK — test\nMode thực thi: subagent\n\n## DoD\n"
            "| ID | Mục | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |\n"
            "|---|---|---|---|---|\n"
            "| Q1 | Latency | <= 50ms | — | — |\n",
            encoding="utf-8",
        )
        r_q_bad = run(["approve", "quick", "--by", "ok"])
        assert r_q_bad.returncode == 1 and "[R14]" in r_q_bad.stderr
        r_q_ok = run(["approve", "quick", "--by", "ok", "--bo-qua-do", "measured offline"])
        assert r_q_ok.returncode == 0, r_q_ok.stderr
        st_q = _read_state(proj)
        assert st_q["quick_approved"] is True
        assert st_q["implement_mode"] == "subagent"
        assert st_q["archify_bo_qua"] is None

    assert _strip_timestamps(_read_state(qr_d)) == _strip_timestamps(_read_state(qp_d))
