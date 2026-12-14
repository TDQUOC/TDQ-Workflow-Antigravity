"""Red->green TDD tests for TDQ-JARVIS v2.5 state, finish, memory wiring, and Rust parity."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_ROOT = ROOT / "plugins" / "tdq-workflow-agy"
PLUGIN_SCRIPTS = PLUGIN_ROOT / "scripts"
ROOT_SCRIPTS = ROOT / "scripts"
MANIFEST_PATH = ROOT / "hooks" / "rust" / "tdq-dispatch" / "Cargo.toml"
EXE_NAME = "tdq-dispatch.exe" if sys.platform.startswith("win") else "tdq-dispatch"


def _resolve_rust_bin() -> Path:
    env_bin = os.environ.get("TDQ_RUST_BIN", "").strip()
    if env_bin and Path(env_bin).is_file():
        return Path(env_bin).resolve()
    crate_rel = ROOT / "hooks" / "rust" / "tdq-dispatch" / "target" / "release" / EXE_NAME
    if crate_rel.is_file():
        return crate_rel
    target_dir = Path(os.environ.get("TEMP") or os.environ.get("TMP") or "/tmp") / "tdq-t22-target"
    built = target_dir / "release" / EXE_NAME
    if built.is_file():
        return built
    cargo = shutil.which("cargo")
    if cargo is None:
        pytest.skip("cargo not available to compile tdq-dispatch")
    env = dict(os.environ, CARGO_TARGET_DIR=str(target_dir))
    proc = subprocess.run(
        [cargo, "build", "--release", "--locked", "--manifest-path", str(MANIFEST_PATH)],
        env=env,
        capture_output=True,
        encoding="utf-8",
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"cargo build failed:\n{proc.stdout}\n{proc.stderr}"
    return built


@pytest.fixture(scope="session")
def tdq_bins(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    exe = _resolve_rust_bin()
    work = tmp_path_factory.mktemp("tdq_v25_bins")
    alias = work / ("tdq.exe" if sys.platform.startswith("win") else "tdq")
    shutil.copy2(exe, alias)
    if not sys.platform.startswith("win"):
        alias.chmod(0o755)
    return alias, exe


def _base_env(proj: Path, *, rust_cli: bool, extra: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ)
    env["TDQ_PROJECT_DIR"] = str(proj)
    env["TDQ_PLUGIN_ROOT"] = str(PLUGIN_ROOT)
    env["TDQ_LOG"] = "0"
    env["TDQ_KHONG_CHAM_MAY"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("TDQ_MEMORY_DIR", None)
    env.pop("TDQ_MEMORY_ENABLED", None)
    if rust_cli:
        env.pop("TDQ_RUST_CLI", None)
        env.pop("TDQ_HOOK_ENGINE", None)
    else:
        env["TDQ_RUST_CLI"] = "0"
    if extra:
        env.update(extra)
    return env


def _run_tdq(
    tdq_bin: Path, proj: Path, args: list[str], *, rust_cli: bool = True, extra_env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(tdq_bin), *args],
        cwd=str(proj),
        env=_base_env(proj, rust_cli=rust_cli, extra=extra_env),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=25,
        check=False,
    )


def _run_state_py(
    proj: Path, args: list[str], *, extra_env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(PLUGIN_SCRIPTS / "tdq_state.py"), *args],
        cwd=str(proj),
        env=_base_env(proj, rust_cli=False, extra=extra_env),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=25,
        check=False,
    )


def _run_finish_py(
    proj: Path, args: list[str], *, extra_env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(PLUGIN_SCRIPTS / "tdq_finish.py"), *args],
        cwd=str(proj),
        env=_base_env(proj, rust_cli=False, extra=extra_env),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=25,
        check=False,
    )


def _read_state(proj: Path) -> dict[str, Any]:
    return json.loads((proj / "docs" / "tdq" / "state.json").read_text(encoding="utf-8"))


def _strip_ts(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {
            k: ("<TS>" if v is not None else None)
            if k in ("updated_at", "started_at", "at", "spec_approved_at", "plan_approved_at", "quick_approved_at")
            else _strip_ts(v)
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [_strip_ts(x) for x in obj]
    return obj


def test_tdq_memory_frontdoor_routing_and_help(tdq_bins: tuple[Path, Path], tmp_path: Path) -> None:
    tdq_bin, _ = tdq_bins
    proj = tmp_path / "frontdoor_mem"
    proj.mkdir()

    help_proc = _run_tdq(tdq_bin, proj, ["--help"])
    assert help_proc.returncode == 0
    assert "memory" in help_proc.stdout

    mem_dir = tmp_path / "mem_home"
    for rust_mode in (True, False):
        r1 = _run_tdq(
            tdq_bin,
            proj,
            ["memory", "remember", "--key", f"k-{rust_mode}", "--summary", f"Memory item {rust_mode}"],
            rust_cli=rust_mode,
            extra_env={"TDQ_MEMORY_DIR": str(mem_dir)},
        )
        assert r1.returncode == 0, r1.stderr

    dig = _run_tdq(tdq_bin, proj, ["memory", "show", "--digest", "--cwd", str(proj)])
    assert dig.returncode == 0
    assert dig.stdout.strip().startswith("[TDQ:MEM] ")


def test_init_domain_alias_persona_set_lenses_and_memory_digest_parity(
    tdq_bins: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, dispatch_exe = tdq_bins
    slug = "2026-12-11-0300-lens-init"

    proj_r = tmp_path / "lens_r"
    proj_p = tmp_path / "lens_p"
    for proj, runner in (
        (proj_r, lambda a: _run_tdq(tdq_bin, proj_r, ["state", *a])),
        (proj_p, lambda a: _run_state_py(proj_p, a)),
    ):
        proj.mkdir()
        init_res = runner(["init", slug, "full", "--domain", "research-rca", "--persona", "Principal Researcher"])
        assert init_res.returncode == 0, init_res.stderr
        assert "[TDQ:CONSULT|lens=deep-research:Principal Researcher]" in init_res.stdout
        assert "[TDQ:MEM]" not in init_res.stdout  # 0 B extra when memory is empty

        st = _read_state(proj)
        assert st["schema_version"] == 6
        assert st["domain_id"] == "deep-research"
        assert st["work_kind"] == "investigate"
        assert st["active_persona"] == "Principal Researcher"
        assert st["domain_source"] == "explicit_user"
        assert st["persona_history"][-1]["persona"] == "Principal Researcher"

        set_res = runner(["set", "phase=analyze", "secondary_lenses=security,custom:nd13-gdpr,extra-dropped"])
        assert set_res.returncode == 0, set_res.stderr
        assert "[TDQ:CONSULT|lens=deep-research:Principal Researcher(+security,custom:nd13-gdpr)]" in set_res.stdout
        assert _read_state(proj)["secondary_lenses"] == ["security", "custom:nd13-gdpr"]

        clr_res = runner(["set", "secondary_lenses=null"])
        assert clr_res.returncode == 0
        assert _read_state(proj)["secondary_lenses"] == []

    assert _strip_ts(_read_state(proj_r)) == _strip_ts(_read_state(proj_p))

    # S1 combo: --kind build --domain code-build --persona hardware-iot sets muc_qc="ultra".
    proj_s1 = tmp_path / "s1"
    proj_s1.mkdir()
    s1_init = _run_tdq(
        tdq_bin,
        proj_s1,
        ["state", "init", slug, "full", "--kind", "build", "--domain", "code-build", "--persona", "hardware-iot"],
    )
    assert s1_init.returncode == 0, s1_init.stderr
    s1_st = _read_state(proj_s1)
    assert s1_st["domain_id"] == "code-build"
    assert s1_st["work_kind"] == "build"
    assert s1_st["active_persona"] == "hardware-iot"
    assert s1_st["muc_qc"] == "ultra"

    # With memory entries present, init & next during analyze emit [TDQ:MEM] identically in Rust and Python.
    for proj in (proj_r, proj_p):
        mem_file = proj / "docs" / "tdq" / "memory" / "project-memory.json"
        mem_file.parent.mkdir(parents=True, exist_ok=True)
        mem_file.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "scope": "project",
                    "updated_at": "2026-12-11T00:00:00+07:00",
                    "auto_policy": False,
                    "entries": [
                        {
                            "id": "mem-11112222",
                            "kind": "decision",
                            "domain_id": "deep-research",
                            "key": "bench-rule",
                            "summary": "Always cite >= 2 independent sources.",
                            "source": "user_explicit",
                            "evidence": None,
                            "confidence": 0.95,
                            "pinned": True,
                            "use_count": 1,
                            "ttl_days": None,
                            "created_at": "2026-12-11T00:00:00+07:00",
                            "last_used_at": "2026-12-11T00:00:00+07:00",
                            "superseded_by": None,
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
    rs_init_m = _run_tdq(tdq_bin, proj_r, ["state", "init", slug, "full", "--domain", "deep-research"])
    py_init_m = _run_state_py(proj_p, ["init", slug, "full", "--domain", "deep-research"])
    assert rs_init_m.returncode == py_init_m.returncode == 0
    assert rs_init_m.stdout == py_init_m.stdout
    assert "[TDQ:MEM] bench-rule:" in rs_init_m.stdout

    assert _run_tdq(tdq_bin, proj_r, ["state", "set", "phase=analyze"]).returncode == 0
    assert _run_state_py(proj_p, ["set", "phase=analyze"]).returncode == 0
    rs_next_m = _run_tdq(tdq_bin, proj_r, ["state", "next"])
    py_next_m = _run_state_py(proj_p, ["next"])
    assert rs_next_m.stdout.replace("lens_r", "lens_p") == py_next_m.stdout
    assert "[TDQ:MEM] bench-rule:" in rs_next_m.stdout

    # next --brief stays strictly single-line; --json init stays pure JSON.
    rs_brief = _run_tdq(tdq_bin, proj_r, ["state", "next", "--brief"])
    assert len(rs_brief.stdout.strip().splitlines()) == 1
    rs_json = _run_tdq(tdq_bin, proj_r, ["state", "init", slug, "full", "--domain", "deep-research", "--json"])
    assert json.loads(rs_json.stdout)["domain_id"] == "deep-research"

    # Direct cli state init without rc=20 fallback even when docs/tdq/artifacts/<slug>/script.py exists.
    art_py = proj_r / "docs" / "tdq" / "artifacts" / slug / "analyze_data.py"
    art_py.parent.mkdir(parents=True, exist_ok=True)
    art_py.write_text("print('ok')\n", encoding="utf-8")
    direct = subprocess.run(
        [str(dispatch_exe), "cli", "state", "init", slug, "full", "--domain", "data-analytics", "--cwd", str(proj_r)],
        cwd=str(proj_r),
        env=_base_env(proj_r, rust_cli=True),
        capture_output=True,
        encoding="utf-8",
        text=True,
        check=False,
    )
    assert direct.returncode == 0, direct.stderr


def test_escalate_to_build_preserves_lenses_quick_reset_and_approve_plan(
    tdq_bins: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, dispatch_exe = tdq_bins
    slug = "2026-12-11-0301-sec-esc"

    # 1. Full lane escalation from security -> code-build preserves lenses natively in Rust (no rc=20).
    for tag, is_rust in (("r", True), ("p", False)):
        proj = tmp_path / f"esc_{tag}"
        proj.mkdir()
        run = (lambda a, d=proj: _run_tdq(tdq_bin, d, ["state", *a])) if is_rust else (lambda a, d=proj: _run_state_py(d, a))
        assert run(["init", slug, "full", "--domain", "security"]).returncode == 0
        # Investigate-authored spec lacking R14/§2b.
        spec_rel = f"docs/tdq/spec/{slug}.md"
        (proj / "docs" / "tdq" / "spec").mkdir(parents=True, exist_ok=True)
        (proj / spec_rel).write_text("# Security Audit Spec\n\n## 1. Scope\nAudit export_api.\n", encoding="utf-8")
        assert run(["set", f"spec_file={spec_rel}", "phase=spec"]).returncode == 0
        assert run(["approve", "spec", "--by", "ok"]).returncode == 0

        plan_rel = f"docs/tdq/plan/{slug}.md"
        (proj / "docs" / "tdq" / "plan").mkdir(parents=True, exist_ok=True)
        (proj / plan_rel).write_text(
            "\n".join(
                [
                    "# Plan",
                    "Mode thực thi: main — 1 worker",  # i18n-allow
                    "",
                    "## Phân bổ Model & Effort",  # i18n-allow
                    "- implement: m",
                    "- qc: m",
                    "- report: m",
                    "",
                    "## Escalated Remediation §1c",
                    "- M1: IDOR fix",
                    "",
                    "## P1",
                    "- [ ] **T1** (e5m) Fix IDOR — Test: `pytest`",
                    "  - Req: §1 · Ngoài phạm vi: keep",  # i18n-allow
                    "  - Chạm: `api.py`",  # i18n-allow
                    "  - Neo & Công cụ: `Edit` on `api.py`",  # i18n-allow
                    "  - Trước → Sau: open → checked",  # i18n-allow
                    "  - Tiêu chí chấp nhận (EARS): KHI run PHẢI ok",  # i18n-allow
                    "  - Logic cốt lõi: ok",  # i18n-allow
                    "  - Ca góc hiểm & Assert:",  # i18n-allow
                    "    - Tiêu chí: `assert ok`",  # i18n-allow
                    "",
                    "## 6. DoD",
                    "- [ ] **Q1**: No regression (`pytest` pass = 100%)",
                ]
            ),
            encoding="utf-8",
        )
        assert run(["set", f"plan_file={plan_rel}", "phase=plan"]).returncode == 0
        assert run(["approve", "plan", "--mode", "main", "--by", "go"]).returncode == 0

        if is_rust:
            esc = subprocess.run(
                [str(dispatch_exe), "cli", "state", "escalate-to-build", "--by", "patch IDOR now", "--cwd", str(proj)],
                cwd=str(proj),
                env=_base_env(proj, rust_cli=True),
                capture_output=True,
                encoding="utf-8",
                text=True,
                check=False,
            )
        else:
            esc = run(["escalate-to-build", "--by", "patch IDOR now"])
        assert esc.returncode == 0, esc.stderr
        assert "[TDQ:CONSULT|lens=code-build:security(+security)]" in esc.stdout
        st = _read_state(proj)
        assert st["domain_id"] == "code-build"
        assert st["work_kind"] == "build"
        assert st["downgrade_locked"] is True
        assert st["origin_domain_id"] == "security"
        assert st["active_persona"] == "security"
        assert st["secondary_lenses"] == ["security"]
        assert st["plan_approved"] is False
        assert st["phase"] == "plan"

        # approve plan does not deadlock on investigate-origin spec lacking R14/§2b.
        re_app = run(["approve", "plan", "--mode", "main", "--by", "reapproved"])
        assert re_app.returncode == 0, re_app.stderr
        assert _read_state(proj)["plan_approved"] is True
        assert "[TDQ:GON|lens=code-build:security(+security)]" in re_app.stdout

    assert _strip_ts(_read_state(tmp_path / "esc_r")) == _strip_ts(_read_state(tmp_path / "esc_p"))

    # 2. Quick lane bug fix: resets quick_approved=false when not --inline-fix; --inline-fix blocked in analyze.
    q_proj = tmp_path / "esc_quick"
    q_proj.mkdir()
    assert _run_tdq(tdq_bin, q_proj, ["state", "init", slug, "quick", "--domain", "designer", "--persona", "UX Lead"]).returncode == 0
    bad_inline = _run_tdq(tdq_bin, q_proj, ["state", "escalate-to-build", "--by", "fix", "--inline-fix"])
    assert bad_inline.returncode != 0
    assert _run_tdq(tdq_bin, q_proj, ["state", "approve", "quick", "--by", "go"]).returncode == 0
    assert _read_state(q_proj)["quick_approved"] is True

    q_esc = _run_tdq(tdq_bin, q_proj, ["state", "escalate-to-build", "--by", "convert to code"])
    assert q_esc.returncode == 0, q_esc.stderr
    q_st = _read_state(q_proj)
    assert q_st["quick_approved"] is False
    assert q_st["phase"] == "analyze"
    assert q_st["active_persona"] == "UX Lead"
    assert q_st["secondary_lenses"] == ["designer"]


def test_verify_report_aliases_and_finish_artifact_exclusion_and_memory_harvest(
    tdq_bins: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, _ = tdq_bins
    slug = "2026-12-11-0302-data-rep"

    for tag, is_rust in (("r", True), ("p", False)):
        proj = tmp_path / f"fin_{tag}"
        (proj / "docs" / "tdq" / "brief").mkdir(parents=True, exist_ok=True)
        (proj / "docs" / "tdq" / "reports").mkdir(parents=True, exist_ok=True)
        (proj / "docs" / "tdq" / "artifacts" / slug).mkdir(parents=True, exist_ok=True)
        (proj / "docs" / "tdq" / "bench").mkdir(parents=True, exist_ok=True)

        run_s = (lambda a, d=proj: _run_tdq(tdq_bin, d, ["state", *a])) if is_rust else (lambda a, d=proj: _run_state_py(d, a))
        run_f = (lambda a, e=None, d=proj: _run_tdq(tdq_bin, d, ["finish", *a], extra_env=e)) if is_rust else (lambda a, e=None, d=proj: _run_finish_py(d, a, extra_env=e))

        assert run_s(["init", slug, "quick", "--domain", "data-analytics", "--persona", "Data Analyst"]).returncode == 0
        assert run_s(["approve", "quick", "--by", "go"]).returncode == 0

        # Diagnostic .py files under docs/tdq/artifacts/ and docs/tdq/bench/ MUST NOT trigger graphify or archify code check!
        art_py = proj / "docs" / "tdq" / "artifacts" / slug / "analyze_data.py"
        bench_py = proj / "docs" / "tdq" / "bench" / "bench.py"
        art_py.write_text("print('analytics')\n", encoding="utf-8")
        bench_py.write_text("print('bench')\n", encoding="utf-8")

        (proj / "docs" / "tdq" / "brief" / f"{slug}.md").write_text(
            "\n".join(
                [
                    f"# Brief {slug}",
                    "### Phạm vi đã chốt",  # i18n-allow
                    "- Grain is 1 row per invoice line_item in UTC+7.",
                    "- [Disputed] Tentative unverified discount tier",
                ]
            ),
            encoding="utf-8",
        )
        rep_md = proj / "docs" / "tdq" / "reports" / f"{slug}.md"
        rep_md.write_text(
            "\n".join(
                [
                    f"# Report {slug}",
                    "",
                    "**Trước request:** Raw CSV had duplicate rows.",  # i18n-allow
                    "**Sau request:** Deduplicated 100% of rows cleanly.",  # i18n-allow
                    "**Phương pháp kiểm chứng:** Row conservation audit script.",  # i18n-allow
                    "**Kết quả kiểm chứng:** N=418 rows verified with 0 loss.",  # i18n-allow
                ]
            ),
            encoding="utf-8",
        )

        # Mock graphify on PATH; diagnostic .py files must keep graphify=skip and memory=skip on --phase qc.
        mock_bin = tmp_path / f"mock_bin_{tag}"
        mock_bin.mkdir(exist_ok=True)
        g_marker = tmp_path / f"graphify_hit_{tag}.txt"
        g_cmd = mock_bin / ("graphify.cmd" if sys.platform.startswith("win") else "graphify")
        g_cmd.write_text(f"#!/bin/sh\necho HIT >> '{g_marker}'\n", encoding="utf-8")
        if not sys.platform.startswith("win"):
            g_cmd.chmod(0o755)

        fin_qc = run_f(
            ["--files", str(art_py), str(bench_py), "--phase", "qc", "--skip-lint"],
            {"PATH": f"{mock_bin}{os.pathsep}{os.environ.get('PATH', '')}"},
        )
        assert fin_qc.returncode == 0, fin_qc.stderr + fin_qc.stdout
        assert "graphify=skip" in fin_qc.stdout
        assert "memory=skip" in fin_qc.stdout
        assert not g_marker.exists()
        assert not (proj / "docs" / "tdq" / "memory" / "project-memory.json").exists()

        # --phase spec with artifact .py skips archify as well.
        fin_spec = run_f(["--files", str(art_py), "--phase", "spec", "--skip-lint"])
        assert "archify=skip" in fin_spec.stdout

        # Create QC artifact required by SDD 2.0 set phase=report gate.
        qc_md = proj / "docs" / "tdq" / "qc" / f"{slug}.md"
        qc_md.parent.mkdir(parents=True, exist_ok=True)
        qc_md.write_text("# QC — Data Audit\nPASS\n", encoding="utf-8")

        # --phase report harvests settled brief + state domain/persona (skipping [Disputed]).
        fin_rep = run_f(["--files", str(rep_md), "--phase", "report", "--skip-lint"])
        assert fin_rep.returncode == 0, fin_rep.stderr + fin_rep.stdout
        assert "memory=ok" in fin_rep.stdout
        mem_data = json.loads((proj / "docs" / "tdq" / "memory" / "project-memory.json").read_text(encoding="utf-8"))
        summaries = "\n".join(e["summary"] for e in mem_data["entries"])
        assert "invoice line_item" in summaries
        assert "Disputed" not in summaries

        # Multi-domain report section aliases satisfy set phase=idle (using sanctioned --bo-qua-archify waiver).
        assert run_s(["set", "archify_bo_qua=test"]).returncode != 0
        idle_res = run_s(["set", "phase=idle", "--bo-qua-archify", "test"])
        assert idle_res.returncode == 0, idle_res.stderr
        assert _read_state(proj)["phase"] == "idle"
