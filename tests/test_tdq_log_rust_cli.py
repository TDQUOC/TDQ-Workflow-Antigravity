"""Tests verifying TDQ_LOG default-on ISO-8601 logging and TDQ_LOG=0 muting across `tdq` Rust CLI subcommands."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import sys

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_SCRIPTS = ROOT / "plugins" / "tdq-workflow-agy" / "scripts"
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
    (proj / "docs" / "sample.md").write_text(
        "# M\u1eabu ki\u1ec3m th\u1eed\n\nN\u1ed9i dung h\u1ee3p l\u1ec7.\n",
        encoding="utf-8",
    )
    (proj / "docs" / "tdq" / "plan" / "2026-12-01-0001-log-test.md").write_text(
        "# PLAN \u2014 Test\n\n## P1\n- [ ] **T1.1** (e5m) Demo \u2014 Test: `echo ok`\n"
        "  - Ch\u1ea1m: `docs/sample.md`\n",
        encoding="utf-8",
    )
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    tdq_bin = bin_dir / EXE_NAME
    shutil.copy2(_resolve_rust_binary(), tdq_bin)
    if os.name != "nt":
        tdq_bin.chmod(0o755)
    return tdq_bin, proj


def _run_tdq(
    tdq_bin: Path,
    proj: Path,
    args: list[str],
    tdq_log: str | None,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Invoke `tdq` with explicit `TDQ_LOG` state (`None` clears `TDQ_LOG`)."""
    env = dict(os.environ)
    env["TDQ_PROJECT_DIR"] = str(proj)
    env["TDQ_RUST_CLI"] = "1"
    env.pop("TDQ_HOOK_ENGINE", None)
    if extra_env:
        env.update(extra_env)
    if tdq_log is None:
        env.pop("TDQ_LOG", None)
    else:
        env["TDQ_LOG"] = tdq_log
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


def _run_py_script(
    script_path: Path,
    proj: Path,
    args: list[str],
    tdq_log: str | None,
) -> subprocess.CompletedProcess[str]:
    """Invoke a plugin Python script directly with `TDQ_RUST_CLI=0` and explicit `TDQ_LOG`."""
    env = dict(os.environ)
    env["TDQ_PROJECT_DIR"] = str(proj)
    env["TDQ_RUST_CLI"] = "0"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if tdq_log is None:
        env.pop("TDQ_LOG", None)
    else:
        env["TDQ_LOG"] = tdq_log
    return subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(script_path), *args],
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
    try:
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
    finally:
        if args and args[0] in ("doc", "finish"):
            subprocess.run(
                [str(tdq_bin), "doc", "stop", "--root", str(proj)],
                cwd=str(proj),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env_muted,
                timeout=10,
                check=False,
            )


def _r19_spec_fixture(valid: bool) -> str:
    """Build a minimal 2026-12-01-1546 spec fixture for R19 TDQ_LOG tests."""
    sec_1b = (
        "## 1b. L\u1ed9 tr\u00ecnh\n\n"
        "| B\u01b0\u1edbc/phase | Ch\u1ea1y? | V\u00ec sao |\n"
        "|---|---|---|\n"
        "| Research | C\u00d3 | Checked local rules and specs |\n"
        "| Interview | B\u1ece | Scope was clear upfront |\n\n"
        if valid
        else ""
    )
    sec_7 = (
        "## 7. C\u00e2u h\u1ecfi c\u00f2n m\u1edf\n\n(Kh\u00f4ng c\u00f3 \u2014 closed.)\n"
        if valid
        else "## 7. C\u00e2u h\u1ecfi c\u00f2n m\u1edf\n\n- Should we ship flag X?\n"
    )
    return (
        "# SPEC \u2014 Log R19\n\n"
        "Ng\u00e0y: 2026-12-01 \u00b7 B\u1ea3n: 1.0 \u00b7 Lane: full\n"
        "Work kind: build\n"
        "Soul: ch\u1ea5t l\u01b0\u1ee3ng > runtime > context cost \u00b7 "
        "lu\u1eadt g\u1ed1c: skills/tdq-deep/references/soul.md\n\n"
        "> **T\u00f3m t\u1eaft d\u1ec5 hi\u1ec3u:** Ki\u1ec3m R19 tr\u00ean spec m\u1edbi.\n\n"
        "## 1. M\u1ee5c ti\u00eau\n\n- Check R19 logging.\n\n"
        f"{sec_1b}"
        "## 2b. Ranh gi\u1edbi module\n\n"
        "| Module | V\u00f9ng file | Ph\u1ee5 thu\u1ed9c | \u0110\u1ea7u ra |\n"
        "|---|---|---|---|\n| lint | `scripts/doc_lint.py` | none | 1 |\n\n"
        "## 2c. Lu\u1ed3ng ho\u1ea1t \u0111\u1ed9ng\n\nSimple summary.\n\n"
        "## 3b. N\u0103ng l\u1ef1c\n\n"
        "| Skill | Ngu\u1ed3n | Ph\u00e1n quy\u1ebft | D\u00f9ng |\n"
        "|---|---|---|---|\n| `tdq-spec` | plugin | N\u1ec0N | R19 |\n\n"
        "## 3d. Mental Model\n\n- Guard.\n\n"
        "## 6. QC\n\n"
        "| # | H\u1ea1ng m\u1ee5c | PASS | \u0110o tr\u01b0\u1edbc | D\u1ef1 ph\u00f2ng |\n"
        "|---|---|---|---|---|\n| Q1 | R19 | exit 0 | 0 | fix |\n\n"
        f"{sec_7}"
    )


def test_tdq_lint_r19_and_bench_tdq_log_modes(isolated_tdq_env: tuple[Path, Path]) -> None:
    """Verify TDQ_LOG=0 vs default/1 on Rust & Python R19 lint and tdq bench."""
    tdq_bin, proj = isolated_tdq_env
    spec_ok = proj / "docs" / "tdq" / "spec" / "2026-12-01-1546-r19-ok.md"
    spec_bad = proj / "docs" / "tdq" / "spec" / "2026-12-01-1546-r19-bad.md"
    spec_ok.write_text(_r19_spec_fixture(valid=True), encoding="utf-8")
    spec_bad.write_text(_r19_spec_fixture(valid=False), encoding="utf-8")

    plugin_env = {"TDQ_PLUGIN_ROOT": str(ROOT / "plugins" / "tdq-workflow-agy")}
    cases = [
        ("rust_lint_ok", lambda m: _run_tdq(tdq_bin, proj, ["lint", str(spec_ok)], m), 0, ""),
        ("rust_lint_bad", lambda m: _run_tdq(tdq_bin, proj, ["lint", str(spec_bad)], m), 1, "[R19]"),
        ("py_lint_ok", lambda m: _run_py_script(PLUGIN_SCRIPTS / "doc_lint.py", proj, [str(spec_ok)], m), 0, ""),
        ("py_lint_bad", lambda m: _run_py_script(PLUGIN_SCRIPTS / "doc_lint.py", proj, [str(spec_bad)], m), 1, "[R19]"),
        ("rust_bench_help", lambda m: _run_tdq(tdq_bin, proj, ["bench", "--help"], m, plugin_env), 0, "tdq_bench.py"),
        ("rust_bench_gen", lambda m: _run_tdq(tdq_bin, proj, ["bench", "gen-plan", "--task", "4"], m, plugin_env), 0, "# PLAN"),
        ("py_bench_gen", lambda m: _run_py_script(PLUGIN_SCRIPTS / "tdq_bench.py", proj, ["gen-plan", "--task", "4"], m), 0, "# PLAN"),
    ]
    for label, runner, exp_rc, exp_out in cases:
        muted = runner("0")
        assert muted.returncode == exp_rc, f"{label} muted rc={muted.returncode}: {muted.stdout} {muted.stderr}"
        assert muted.stderr == "", f"{label} leaked stderr with TDQ_LOG=0: {muted.stderr!r}"
        if exp_out:
            assert exp_out in muted.stdout, f"{label} stdout missing {exp_out!r}: {muted.stdout!r}"
        for mode in (None, "1"):
            enabled = runner(mode)
            assert enabled.returncode == exp_rc, f"{label} mode={mode} rc={enabled.returncode}"
            assert ISO_PREFIX_RE.search(enabled.stderr), (
                f"{label} missing ISO-8601 stderr with TDQ_LOG={mode!r}: {enabled.stderr!r}"
            )
            if exp_out:
                assert exp_out in enabled.stdout, f"{label} mode={mode} stdout missing {exp_out!r}"


def test_sdd2_2lane_cli_and_progress_tdq_log_modes(isolated_tdq_env: tuple[Path, Path], tmp_path: Path) -> None:
    """T4.1: TDQ_LOG=0 silences stderr (0 B) and TDQ_LOG=1 emits ISO-8601 for all SDD2 2-lane paths."""
    tdq_bin, _ = isolated_tdq_env
    proj = tmp_path / "sdd2_log"
    for d in ("src", "scripts", "plugins/tdq-workflow-agy/scripts", "docs/tdq/spec", "docs/tdq/plan", "docs/tdq/brief"):
        (proj / d).mkdir(parents=True, exist_ok=True)
    for cmd in (["git", "init", "-q"], ["git", "config", "user.email", "t@local"], ["git", "config", "user.name", "t"]):
        subprocess.run(cmd, cwd=proj, check=True)
    (proj / "src" / "a.py").write_text("def compute(val: int) -> int:\n    return val + 1\n", encoding="utf-8")
    (proj / "src" / "b.py").write_text("def guard(val: int) -> bool:\n    return val > 0\n", encoding="utf-8")
    (proj / "plugins" / "tdq-workflow-agy" / "scripts" / "m.py").write_text("def helper() -> int:\n    return 1\n", encoding="utf-8")
    (proj / "scripts" / "tdq_verify.py").write_text("print('orig')\n", encoding="utf-8")
    subprocess.run(["git", "add", "src/a.py", "scripts/tdq_verify.py"], cwd=proj, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=proj, check=True)

    import sys as _sys
    _sys.path.insert(0, str(ROOT / "tests"))
    import test_sdd2_p1_ledger as p1_led  # noqa: E402
    slug = "2026-12-15-2250-log2lane"
    spec_rel, plan_rel = f"docs/tdq/spec/{slug}.md", f"docs/tdq/plan/{slug}.md"
    (proj / f"docs/tdq/brief/{slug}.md").write_text(
        f"# BRIEF - {slug}\n<!-- interview-skip: deterministic — full spec and plan pinned in log check -->\n"
        "## Original Request\n- Build a.py.\n### Settled Scope\n- Touch src/a.py.\n"
        "### Assumptions & Traps\n- A1: deterministic\n- T2: log check\n", encoding="utf-8",
    )
    (proj / spec_rel).write_text(p1_led._valid_sdd2_spec(slug), encoding="utf-8")
    plan_txt = p1_led._valid_sdd2_plan(
        slug,
        test_t1='python3 -c "import sys; sys.exit(1)"',
        test_t2='python3 -c "print(2)"',
        dod_q1='python3 -c "print(3)"',
    ).replace("  - Req: `§1c#M1, §1c#M3`", "  - Dự phòng: `python3 -c \"print('fb')\"`\n  - Req: `§1c#M1, §1c#M3`")
    (proj / plan_rel).write_text(plan_txt, encoding="utf-8")
    assert _run_tdq(tdq_bin, proj, ["state", "init", slug, "full", "--lang", "en", "--bo-qua-lsp", "t"], "0").returncode == 0
    assert _run_tdq(tdq_bin, proj, ["state", "set", f"brief_file=docs/tdq/brief/{slug}.md", "phase=spec", "--no-ask-reason", "deterministic"], "0").returncode == 0
    assert _run_tdq(tdq_bin, proj, ["state", "set", f"spec_file={spec_rel}"], "0").returncode == 0
    assert _run_tdq(tdq_bin, proj, ["state", "approve", "spec", "--by", "u", "--bo-qua-archify", "u"], "0").returncode == 0
    assert _run_tdq(tdq_bin, proj, ["state", "set", f"plan_file={plan_rel}", "phase=plan"], "0").returncode == 0
    assert _run_tdq(tdq_bin, proj, ["state", "approve", "plan", "--mode", "main", "--by", "u"], "0").returncode == 0
    assert _run_tdq(tdq_bin, proj, ["state", "lech", "add", "--kind", "metric", "--q", "Q1", "--nguong", "1", "--do", "2", "--chon", "1.5", "--ledger-id", "M1", "--waiver-kind", "threshold_delta", "--ly-do", "env"], "0").returncode == 0
    assert _run_tdq(tdq_bin, proj, ["state", "lech", "duyet", "1", "--by", "u"], "0").returncode == 0

    for mode in ("0", "1"):
        p_chk = _run_tdq(tdq_bin, proj, ["plan", "--check-all", plan_rel, "--from-spec", spec_rel, "--root", str(proj)], mode)
        assert p_chk.returncode == 0, p_chk.stderr
        p_vf = _run_tdq(tdq_bin, proj, ["verify", "M1", "--waiver", "1", "--no-cache", "--json"], mode)
        assert p_vf.returncode == 0 and json.loads(p_vf.stdout)["ok"] is True, p_vf.stderr + p_vf.stdout
        if mode == "0":
            assert p_chk.stderr == "" and p_vf.stderr == ""
        else:
            assert ISO_PREFIX_RE.search(p_chk.stderr) and ISO_PREFIX_RE.search(p_vf.stderr)

    # hub-backup & lech bac TDQ_LOG=0 vs 1 (fresh items so override warning does not fire)
    hb0 = _run_tdq(tdq_bin, proj, ["state", "lech", "hub-backup", "--file", "scripts/tdq_verify.py", "--reason", "m0", "--json"], "0")
    hb_item = json.loads(hb0.stdout)
    assert hb0.returncode == 0 and hb0.stderr == "" and hb_item["kind"] == "hub_scope", hb0.stderr + hb0.stdout
    bac0 = _run_tdq(tdq_bin, proj, ["state", "lech", "bac", str(hb_item["id"]), "--by", "r0", "--json"], "0")
    assert bac0.returncode == 0 and bac0.stderr == "" and json.loads(bac0.stdout)["trang_thai"] == "bac"
    hb1 = _run_tdq(tdq_bin, proj, ["state", "lech", "hub-backup", "--file", "scripts/tdq_state.py", "--reason", "m1", "--json"], "1")
    hb1_item = json.loads(hb1.stdout)
    assert hb1.returncode == 0 and (hb1.stderr == "" or ISO_PREFIX_RE.search(hb1.stderr)) and hb1_item["kind"] == "hub_scope"
    bac1 = _run_tdq(tdq_bin, proj, ["state", "lech", "bac", str(hb1_item["id"]), "--by", "r1", "--json"], "1")
    assert bac1.returncode == 0 and ISO_PREFIX_RE.search(bac1.stderr) and json.loads(bac1.stdout)["trang_thai"] == "bac"
    # Re-deciding an already decided deviation stays silent under TDQ_LOG=0 and ISO-prefixed with "overriding" under TDQ_LOG=1
    re0 = _run_tdq(tdq_bin, proj, ["state", "lech", "duyet", str(hb_item["id"]), "--by", "re0", "--json"], "0")
    assert re0.returncode == 0 and re0.stderr == "", re0.stderr
    re1 = _run_tdq(tdq_bin, proj, ["state", "lech", "duyet", str(hb1_item["id"]), "--by", "re1", "--json"], "1")
    assert re1.returncode == 0 and ISO_PREFIX_RE.search(re1.stderr) and "overriding" in re1.stderr, re1.stderr

    # [TDQ:PROGRESS] injectSteps emits cleanly in stdout JSON with 0 B stderr under TDQ_LOG=0
    proposed = plan_txt.replace("- [ ] **T1.1**", "- [x] **T1.1**")
    hook_in = json.dumps({"conversationId": "c-log", "toolName": "edit_file", "toolInput": {"Path": plan_rel, "Target": "- [ ] **T1.1**", "Replacement": "- [x] **T1.1**"}})
    assert "- [x] **T1.1**" in proposed
    for mode in ("0", "1"):
        env = {**os.environ, "TDQ_LOG": mode, "TDQ_PROJECT_DIR": str(proj), "TDQ_KHOI_TAO_NEN": "0"}
        hk = subprocess.run([str(_resolve_rust_binary()), "PreToolUse", "--edit-guard"], input=hook_in, cwd=proj, capture_output=True, text=True, encoding="utf-8", env=env)
        assert hk.returncode == 0, hk.stderr
        dec = json.loads(hk.stdout)
        assert dec["decision"] == "allow"
        assert any("[TDQ:PROGRESS]" in json.dumps(step) for step in dec.get("injectSteps") or ()), dec
        if mode == "0":
            assert hk.stderr == "", hk.stderr
        else:
            assert hk.stderr == "" or ISO_PREFIX_RE.search(hk.stderr), hk.stderr
