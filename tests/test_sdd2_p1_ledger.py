"""Comprehensive red->green tests for TDQ SDD 2.0 Milestone P1 (T2.2: M8)."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helper import ROOT  # noqa: E402

SCRIPTS_DIR = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS_DIR)
import tdq_state  # noqa: E402

CARGO_TOML = os.path.join(ROOT, "hooks", "rust", "tdq-dispatch", "Cargo.toml")
EXE_NAME = "tdq-dispatch.exe" if sys.platform == "win32" else "tdq-dispatch"
RUST_BIN = os.path.join(ROOT, "hooks", "rust", "tdq-dispatch", "target", "debug", EXE_NAME)
SDD2_SLUG = "2026-12-15-1000-sdd2-demo"


def _ensure_rust_bin() -> str:
    """Return compiled debug `tdq-dispatch` path, building it if missing."""
    if not os.path.isfile(RUST_BIN):
        subprocess.run(
            ["cargo", "build", "--manifest-path", CARGO_TOML, "--locked"],
            cwd=ROOT, check=True, capture_output=True, encoding="utf-8", text=True,
        )
    return RUST_BIN


def _run_py(script_name: str, cwd: str | Path, *args: str, tdq_log: str = "0") -> subprocess.CompletedProcess[str]:
    """Run a Python script directly with TDQ_RUST_CLI=0 and isolated TDQ_PROJECT_DIR."""
    env = {**os.environ, "TDQ_RUST_CLI": "0", "TDQ_LOG": tdq_log, "TDQ_PROJECT_DIR": str(cwd)}
    return subprocess.run(
        [sys.executable, "-B", os.path.join(SCRIPTS_DIR, script_name), *args],
        cwd=str(cwd), capture_output=True, encoding="utf-8", text=True, timeout=30, env=env,
    )


def _run_rust_cli(subcmd: str, cwd: str | Path, *args: str, tdq_log: str = "0") -> subprocess.CompletedProcess[str]:
    """Run Rust `tdq-dispatch cli <subcmd> ...` directly."""
    env = {**os.environ, "TDQ_LOG": tdq_log, "TDQ_PROJECT_DIR": str(cwd)}
    return subprocess.run(
        [_ensure_rust_bin(), "cli", subcmd, *args],
        stdin=subprocess.DEVNULL, cwd=str(cwd), capture_output=True, encoding="utf-8", text=True, timeout=30, env=env,
    )


def _run_frontdoor(cwd: str | Path, *args: str, tdq_log: str = "0") -> subprocess.CompletedProcess[str]:
    """Run unified `tdq-dispatch tdq <group> ...` entrypoint."""
    env = {**os.environ, "TDQ_LOG": tdq_log, "TDQ_PROJECT_DIR": str(cwd)}
    return subprocess.run(
        [_ensure_rust_bin(), "tdq", *args],
        stdin=subprocess.DEVNULL, cwd=str(cwd), capture_output=True, encoding="utf-8", text=True, timeout=30, env=env,
    )


def _run_hook(event: str, flags: list[str], payload: dict, cwd: str | Path) -> subprocess.CompletedProcess[str]:
    """Run Rust `tdq-dispatch <event> [flags]` with JSON payload on stdin."""
    env = {**os.environ, "TDQ_LOG": "0", "TDQ_PROJECT_DIR": str(cwd), "TDQ_KHOI_TAO_NEN": "0"}
    return subprocess.run(
        [_ensure_rust_bin(), event, *flags],
        input=json.dumps(payload), cwd=str(cwd), capture_output=True, encoding="utf-8", text=True, timeout=30, env=env,
    )


def _write(cwd: str | Path, rel: str, content: str) -> str:
    """Write a UTF-8 LF file under `cwd`."""
    path = Path(cwd, rel)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")
    return str(path)


def _read_json(cwd: str | Path, rel: str) -> dict:
    return json.loads(Path(cwd, rel).read_text(encoding="utf-8"))


def _valid_sdd2_spec(slug: str, section_2b_rows: str = "| `mod-app` | `src/{a,b}.py`, `scripts/` | none | 1 |") -> str:
    """Return a clean English SDD 2.0 build spec passing full doc_lint."""
    return "\n".join([
        f"# SPEC - {slug}",
        "",
        "Date: 2026-12-15 · Version: 1.0",
        "Lane: full · Work kind: build · Domain: code-build",
        "",
        "> **Plain summary:** Build two small modules and verify each slice automatically.",
        "",
        "## 1. Scope",
        "- Goal: build two small helper modules cleanly with deterministic verification across the product boundary and keep every automated test assertion reproducible across runs.",
        "- Out of scope: keep external APIs untouched and preserve backwards compatibility.",
        "",
        "## 1b. Roadmap",
        "| Step | Run? | Why |",
        "|---|---|---|",
        "| Research | SKIP | Existing codebase contract is already defined |",
        "| Interview | SKIP | Deterministic spec fixture with pinned scope |",
        "| PRE-SPEC-UX-AUDIT | YES | Reviewed by independent reviewer |",
        "",
        "## 1c. MVP Completeness",
        "Archetype: A4",
        "| ID | Slice | Status | Criteria | Ref |",
        "|---|---|---|---|---|",
        "| M1 | Core module behavior | INCLUDED | WHEN input arrives, SYSTEM SHALL return deterministic value (Oracle: Example-GWT) | §2#1 |",
        "| M2 | Invalid state guard | INCLUDED | IF ledger hash mismatches, SYSTEM SHALL fail closed and reject execution (Oracle: Example-GWT) | §2#2 |",
        "| M3 | Legacy batching | INCLUDED | WHILE batch mode is active, SYSTEM SHALL preserve rollback state (Oracle: Metric) | §2#3 |",
        "",
        "## 2. Deliverables",
        "| # | Output | Path | Done check |",
        "|---|---|---|---|",
        "| 1 | Core module | `src/a.py` | Unit test passes |",
        "| 2 | Guard helper | `src/b.py` | Unit test passes |",
        "| 3 | Script mirror | `scripts/m.py` | Unit test passes |",
        "",
        "## 2b. Module Boundaries",
        "| Module | Files | Dependencies | §2 Ref |",
        "|---|---|---|---|",
        section_2b_rows,
        "",
        "## 3. Approach",
        "- **Chosen (MADR-lite):**",
        "  - **Drivers:** Enforce deterministic checks.",
        "  - **Outcome:** Separate `a` and `b` modules.",
        "  - **Consequences:** Requires unit verification.",
        "",
        "## 3b. Capabilities & Tools",
        "| Skill | Source | Verdict | Where / Why not |",
        "|---|---|---|---|",
        "| `tdq-implementer` | agents | USE | Implement `T1.1` and `T1.2` |",
        "",
        "## 3c. Core Design & Contracts",
        "- `src/a.py`: `def compute(val: int) -> int:`",
        "- `src/b.py`: `def guard(val: int) -> bool:`",
        "",
        "| State / Input | Guard | Next State | Safe Fail |",
        "|---|---|---|---|",
        "| Tampered ledger | Hash mismatch | Reject | Exit 1 |",
        "",
        "## 4. Mandatory Requirements",
        "- Keep functions `<= 50` LOC and `TDQ_LOG=0` clean.",
        "",
        "## 5. Constraints & Risks",
        "| Risk | Impact | Mitigation |",
        "|---|---|---|",
        "| Drift | False pass | Lock hashes |",
        "",
        "## 6. QC & Definition of Done",
        "| # | Check | Pass | Baseline | Fallback |",
        "|---|---|---|---|---|",
        "| Q1 | Module tests pass `100%` | `exit 0` | `0` tests | Isolate failing assertion |",
        "",
        "## 7. Open Questions",
        "None.",
        "",
    ])


def _valid_sdd2_plan(
    slug: str,
    cham_t1: str = "`src/a.py`",
    cham_t2: str = "`src/b.py`, `plugins/tdq-workflow-agy/scripts/m.py`",
    test_t1: str = 'python3 -c "import pathlib; assert pathlib.Path(\'src/a.py\').is_file()"',
    test_t2: str = 'python3 -c "import pathlib; assert pathlib.Path(\'src/b.py\').is_file()"',
    dod_q1: str = 'python3 -c "print(\'dod-ok\')"',
) -> str:
    """Return a clean SDD 2.0 plan passing lint --pair, check-all, and section 2b scope."""
    return "\n".join([
        f"# PLAN - {slug}",
        "",
        f"Date: 2026-12-15 · Spec: ../spec/{slug}.md",
        "Mode: main",
        "",
        "> **Plain summary:** Implement module A then module B and verify DoD.",
        "",
        "## Phân bổ Model & Effort",  # i18n-allow
        "| Phase | Role | Model | Effort | Notes |",
        "|---|---|---|---|---|",
        "| `implement / qc / report` | `main` | `inherit` | `high` | Clean |",
        "",
        "## Ownership Map",
        "| Contract | Owner | Consumers |",
        "|---|---|---|",
        "| `compute` | `T1.1` | `T1.2` |",
        "",
        "## P1 - Build",
        f"- [ ] **T1.1** (e5m) Implement A — Test: `{test_t1}`",
        "  - Req: `§1c#M1, §1c#M3` · Ngoài phạm vi: `GIỮ NGUYÊN` unchanged",  # i18n-allow
        f"  - Chạm: {cham_t1}",  # i18n-allow
        "  - Cần: None",  # i18n-allow
        "  - Interface: Consumes: `spec` | Produces: `compute(val: int)`",
        "  - Neo & Công cụ: `Edit` on `src/a.py` at `compute()` (`L1-2`)",  # i18n-allow
        "  - Trước → Sau: missing → returns val + 1",  # i18n-allow
        "  - Tiêu chí chấp nhận (EARS): WHEN `compute(1)` runs, SYSTEM SHALL return `2`",  # i18n-allow
        "  - Logic cốt lõi: return `val + 1`",  # i18n-allow
        "  - Ca góc hiểm & Assert: `val = 0` · `assert compute(1) == 2`",  # i18n-allow
        f"- [ ] **T1.2** (e5m) Implement B — Test: `{test_t2}`",
        "  - Req: `§1c#M2` · Ngoài phạm vi: `GIỮ NGUYÊN` unchanged",  # i18n-allow
        f"  - Chạm: {cham_t2}",  # i18n-allow
        "  - Cần: T1.1",  # i18n-allow
        "  - Interface: Consumes: `compute(val: int)` | Produces: `guard(val: int)`",
        "  - Neo & Công cụ: `Edit` on `src/b.py` at `guard()` (`L1-2`)",  # i18n-allow
        "  - Trước → Sau: missing → returns bool",  # i18n-allow
        "  - Tiêu chí chấp nhận (EARS): IF invalid, SYSTEM SHALL return False",  # i18n-allow
        "  - Logic cốt lõi: check positive",  # i18n-allow
        "  - Ca góc hiểm & Assert: `val = -1` · `assert guard(1) is True`",  # i18n-allow
        "  - Dùng: `tdq-implementer`",  # i18n-allow
        "  - Để: Implement T1.1 and T1.2 cleanly",  # i18n-allow
        "  - Ra: `src/a.py`",  # i18n-allow
        "  - Kiểm: `python3 -c \"print(1)\"`",  # i18n-allow
        "  - Không dùng cho: Unrelated files",  # i18n-allow
        "",
        "## Cụm song song",  # i18n-allow
        "- Single main cluster because files share module contracts.",
        "",
        "## Protected Operations",
        "- `git:worktree-clean` — Clean task worktrees",
        "",
        "## Definition of Done",
        f"- [ ] Q1 All unit checks pass — `{dod_q1}`",
        "",
    ])


def _seed_sdd2_workspace(cwd: str | Path, slug: str = SDD2_SLUG, *, test_t1: str | None = None, dod_q1: str | None = None) -> tuple[str, str]:
    """Seed valid source files, brief, interview turn, spec, and plan for SDD 2.0 approval."""
    _write(cwd, "src/a.py", "def compute(val: int) -> int:\n    return val + 1\n")
    _write(cwd, "src/b.py", "def guard(val: int) -> bool:\n    return val > 0\n")
    _write(cwd, "scripts/m.py", "def helper() -> int:\n    return 1\n")
    _write(cwd, "plugins/tdq-workflow-agy/scripts/m.py", "def helper() -> int:\n    return 1\n")
    _write(cwd, f"docs/tdq/brief/{slug}.md", "\n".join([
        f"# BRIEF - {slug}",
        "<!-- interview-skip: deterministic — full unit fixture spec and plan already pinned -->",
        "## Original Request",
        "- Implement deterministic module A and guard B.",
        "### Settled Scope",
        "- Touch src/a.py, src/b.py, scripts/m.py; DoD Q1 unit checks pass.",
        "### Assumptions & Traps",
        "- Assumption 1: local temp dir.",
        "- Pitfall 2: missing test files.",
        "",
    ]))
    spec_rel = f"docs/tdq/spec/{slug}.md"
    plan_rel = f"docs/tdq/plan/{slug}.md"
    _write(cwd, spec_rel, _valid_sdd2_spec(slug))
    kw = {}
    if test_t1 is not None:
        kw["test_t1"] = test_t1
    if dod_q1 is not None:
        kw["dod_q1"] = dod_q1
    _write(cwd, plan_rel, _valid_sdd2_plan(slug, **kw))
    return spec_rel, plan_rel


def _approve_sdd2(
    runner, cwd: str | Path, slug: str = SDD2_SLUG, spec_rel: str | None = None, plan_rel: str | None = None,
    *, extra_init_sets: tuple[str, ...] = (),
) -> None:
    """Run init -> brief -> spec approve -> plan approve using either Rust or Python runner."""
    spec_rel = spec_rel or f"docs/tdq/spec/{slug}.md"
    plan_rel = plan_rel or f"docs/tdq/plan/{slug}.md"
    r0 = runner("state", cwd, "init", slug, "full", "--lang", "en", "--bo-qua-lsp", "unit test")
    assert r0.returncode == 0, r0.stderr + r0.stdout
    if extra_init_sets:
        rx = runner("state", cwd, "set", *extra_init_sets)
        assert rx.returncode == 0, rx.stderr + rx.stdout
    r1 = runner("state", cwd, "set", f"brief_file=docs/tdq/brief/{slug}.md", "phase=spec", "--no-ask-reason", "deterministic")
    assert r1.returncode == 0, r1.stderr + r1.stdout
    r2 = runner("state", cwd, "set", f"spec_file={spec_rel}")
    assert r2.returncode == 0, r2.stderr + r2.stdout
    r3 = runner("state", cwd, "approve", "spec", "--by", "approved", "--bo-qua-archify", "unit")
    assert r3.returncode == 0, r3.stderr + r3.stdout
    r4 = runner("state", cwd, "set", f"plan_file={plan_rel}", "phase=plan")
    assert r4.returncode == 0, r4.stderr + r4.stdout
    r5 = runner("state", cwd, "approve", "plan", "--mode", "main", "--by", "approved plan")
    assert r5.returncode == 0, r5.stderr + r5.stdout


def _runner_rust(group: str, cwd: str | Path, *args: str) -> subprocess.CompletedProcess[str]:
    return _run_rust_cli(group, cwd, *args)


def _runner_py(group: str, cwd: str | Path, *args: str) -> subprocess.CompletedProcess[str]:
    mapping = {
        "state": "tdq_state.py",
        "plan": "tdq_plan_scaffold.py",
        "team": "tdq_team.py",
        "verify": "tdq_verify.py",
    }
    return _run_py(mapping[group], cwd, *args)


class TestLedgerMintAndVerify(unittest.TestCase):
    """M8: Authoritative spec-ledger minting, GC exemption, PreToolUse protection, and tdq verify."""

    def test_only_approve_plan_mints_ledger_and_schema_parity(self):
        for label, runner in (("rust", _runner_rust), ("python", _runner_py)):
            with tempfile.TemporaryDirectory() as tmp:
                spec_rel, plan_rel = _seed_sdd2_workspace(tmp)
                # Manual `tdq plan --check-all` MUST NOT mint spec-ledger!
                rc_chk = runner("plan", tmp, "--check-all", plan_rel, "--from-spec", spec_rel, "--root", tmp)
                self.assertEqual(rc_chk.returncode, 0, f"{label}: {rc_chk.stderr}")
                ledger_rel = f"docs/tdq/.tdq-runtime/spec-ledger-{SDD2_SLUG}.json"
                self.assertFalse(Path(tmp, ledger_rel).exists(), label)
                self.assertFalse(Path(tmp, f".tdq-runtime/spec-ledger-{SDD2_SLUG}.json").exists(), label)

                _approve_sdd2(runner, tmp, SDD2_SLUG, spec_rel, plan_rel)
                self.assertTrue(Path(tmp, ledger_rel).is_file(), label)
                self.assertFalse(Path(tmp, f".tdq-runtime/spec-ledger-{SDD2_SLUG}.json").exists(), label)

                state = _read_json(tmp, "docs/tdq/state.json")
                self.assertEqual(state["schema_version"], 6, label)
                ledger = _read_json(tmp, ledger_rel)
                self.assertEqual(ledger["schema_version"], 1, label)
                self.assertEqual(ledger["slug"], SDD2_SLUG, label)
                self.assertEqual(ledger["plan_sha256"], state["plan_sha256"], label)
                self.assertEqual(
                    sorted(ledger["allowed_files"]),
                    sorted(["src/a.py", "src/b.py", "plugins/tdq-workflow-agy/scripts/m.py"]),
                    label,
                )
                by_id = {e["id"]: e for e in ledger["entries"]}
                self.assertEqual(set(by_id.keys()), {"M1", "M2", "M3", "Q1"}, label)
                self.assertEqual(by_id["M1"]["kind"], "M")
                self.assertEqual(by_id["M1"]["owner_task"], "T1.1")
                self.assertEqual(by_id["Q1"]["kind"], "Q")
                for entry in ledger["entries"]:
                    self.assertEqual(
                        entry["cmd_sha256"],
                        hashlib.sha256(entry["test_cmd"].encode("utf-8")).hexdigest(),
                        label,
                    )
                    self.assertIsNone(entry["receipt"], label)

                # PreToolUse protects docs/tdq/.tdq-runtime/spec-ledger-<slug>.json from direct edits.
                hook_res = _run_hook("PreToolUse", ["--edit-guard"], {
                    "conversationId": "c-led",
                    "toolName": "edit_file",
                    "toolInput": {"Path": ledger_rel, "Target": "M1", "Replacement": "M9"},
                }, tmp)
                self.assertEqual(json.loads(hook_res.stdout)["decision"], "deny", label)

    def test_verify_security_anti_tamper_receipts_and_report_gate_parity(self):
        for label, runner in (("rust", _runner_rust), ("python", _runner_py)):
            with tempfile.TemporaryDirectory() as tmp:
                _seed_sdd2_workspace(tmp)
                _approve_sdd2(runner, tmp)
                ledger_rel = f"docs/tdq/.tdq-runtime/spec-ledger-{SDD2_SLUG}.json"

                # 1. --cmd override MUST be rejected with exit 1!
                for bad_flag in (["M1", "--cmd", "echo ok"], ["M1", "--cmd=true"]):
                    r_cmd = runner("verify", tmp, *bad_flag)
                    self.assertEqual(r_cmd.returncode, 1, f"{label} {bad_flag}: {r_cmd.stderr}")

                # 2. Tampering cmd_sha256 OR both test_cmd & cmd_sha256 in ledger MUST fail!
                orig_ledger = Path(tmp, ledger_rel).read_text(encoding="utf-8")
                tampered = json.loads(orig_ledger)
                tampered["entries"][0]["test_cmd"] = "echo hijacked"
                tampered["entries"][0]["cmd_sha256"] = hashlib.sha256(b"echo hijacked").hexdigest()
                Path(tmp, ledger_rel).write_text(json.dumps(tampered, indent=2), encoding="utf-8")
                r_tamper = runner("verify", tmp, "M1")
                self.assertEqual(r_tamper.returncode, 1, f"{label}: forged cmd_sha256 must fail")
                Path(tmp, ledger_rel).write_text(orig_ledger, encoding="utf-8")

                # 3. Failing test command returns exit 1 and writes NO receipt.
                os.remove(Path(tmp, "src/a.py"))
                r_fail = runner("verify", tmp, "M1")
                self.assertEqual(r_fail.returncode, 1, label)
                cur_after_fail = _read_json(tmp, ledger_rel)
                m1_fail = next(e for e in cur_after_fail["entries"] if e["id"] == "M1")
                self.assertIsNone(m1_fail["receipt"], label)
                _write(tmp, "src/a.py", "def compute(val: int) -> int:\n    return val + 1\n")

                # 4. Mark plan tasks done and enter qc, then check phase=report gate!
                plan_path = Path(tmp, f"docs/tdq/plan/{SDD2_SLUG}.md")
                plan_path.write_text(
                    plan_path.read_text(encoding="utf-8").replace("- [ ] **T1.", "- [x] **T1."),
                    encoding="utf-8",
                )
                self.assertEqual(runner("state", tmp, "set", "phase=qc").returncode, 0, label)
                _write(tmp, f"docs/tdq/qc/{SDD2_SLUG}.md", "# QC\nPASS\n")

                # Unverified entries block phase=report on build slug >= SDD2_MOC!
                r_rep_block = runner("state", tmp, "set", "phase=report")
                self.assertEqual(r_rep_block.returncode, 1, f"{label}: {r_rep_block.stderr}")

                # Verify all entries (frontdoor for rust, direct script for py).
                for eid in ("M1", "M2", "M3", "Q1"):
                    res_v = _run_frontdoor(tmp, "verify", eid, "--json", "--cwd", tmp) if label == "rust" else runner("verify", tmp, eid, "--json", "--cwd", tmp)
                    self.assertEqual(res_v.returncode, 0, f"{label} {eid}: {res_v.stderr} {res_v.stdout}")
                    self.assertEqual(res_v.stderr, "", label)
                    payload = json.loads(res_v.stdout)
                    self.assertTrue(payload["ok"], payload)
                    self.assertEqual(payload["receipt"]["exit"], 0)
                    self.assertEqual(len(payload["receipt"]["output_sha256"]), 64)

                # TDQ_LOG=1 writes ISO-8601 line to stderr while keeping --json stdout clean.
                res_loud = _run_rust_cli("verify", tmp, "Q1", "--json", "--cwd", tmp, tdq_log="1") if label == "rust" else _run_py("tdq_verify.py", tmp, "Q1", "--json", "--cwd", tmp, tdq_log="1")
                self.assertEqual(res_loud.returncode, 0)
                self.assertRegex(res_loud.stderr, r"^\[\d{4}-\d{2}-\d{2}T")
                json.loads(res_loud.stdout)

                # Now phase=report succeeds!
                r_rep_ok = runner("state", tmp, "set", "phase=report")
                self.assertEqual(r_rep_ok.returncode, 0, f"{label}: {r_rep_ok.stderr}")

    def test_pre_sdd2_and_investigate_exempt_from_report_ledger_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            pre_slug = "2026-12-13-2031-tdq-sdd-2-0"
            spec_rel, plan_rel = _seed_sdd2_workspace(tmp, slug=pre_slug)
            _approve_sdd2(_runner_rust, tmp, pre_slug, spec_rel, plan_rel)
            _write(tmp, f"docs/tdq/qc/{pre_slug}.md", "# QC\nPASS\n")
            self.assertEqual(_run_rust_cli("state", tmp, "set", "phase=report").returncode, 0)

            inv_slug = "2026-12-15-1100-inv-demo"
            _run_rust_cli("state", tmp, "init", inv_slug, "full", "--kind", "investigate")
            self.assertEqual(_run_rust_cli("state", tmp, "set", "phase=qc").returncode, 0)
            _write(tmp, f"docs/tdq/qc/{inv_slug}.md", "# QC\nPASS\n")
            self.assertEqual(_run_rust_cli("state", tmp, "set", "phase=report").returncode, 0)


class TestLechAndScopeGuard(unittest.TestCase):
    """M8: lech add --kind/--target, PreToolUse scope guard, and git diff anti-shell-bypass."""

    def test_lech_add_metric_scope_behavior_parity(self):
        for label, runner in (("rust", _runner_rust), ("python", _runner_py)):
            with tempfile.TemporaryDirectory() as tmp:
                runner("state", tmp, "init", SDD2_SLUG, "full")
                # Legacy metric default works identically.
                r_m = runner(
                    "state", tmp, "lech", "add", "--q", "Q1", "--nguong", "<15ms",
                    "--do", "20ms", "--chon", "cache", "--ly-do", "io", "--json",
                )
                self.assertEqual(r_m.returncode, 0, f"{label}: {r_m.stderr}")
                item_m = json.loads(r_m.stdout)
                self.assertEqual(item_m["kind"], "metric", label)

                # --kind scope allows omitting --q/--nguong/--do and requires --target + --ly-do.
                r_s_bad = runner("state", tmp, "lech", "add", "--kind", "scope", "--ly-do", "no target")
                self.assertNotEqual(r_s_bad.returncode, 0, label)
                r_s = runner(
                    "state", tmp, "lech", "add", "--kind", "scope",
                    "--target", "./src\\extra.py", "--ly-do", "shared helper needed", "--json",
                )
                self.assertEqual(r_s.returncode, 0, f"{label}: {r_s.stderr}")
                item_s = json.loads(r_s.stdout)
                self.assertEqual(item_s["kind"], "scope", label)
                self.assertEqual(item_s["target"], "src/extra.py", label)
                self.assertEqual(item_s["trang_thai"], "cho", label)

                r_b = runner(
                    "state", tmp, "lech", "add", "--kind", "behavior",
                    "--target", "M1", "--ly-do", "return code clarification", "--json",
                )
                self.assertEqual(r_b.returncode, 0, f"{label}: {r_b.stderr}")
                item_b = json.loads(r_b.stdout)
                self.assertEqual(item_b["kind"], "behavior", label)
                self.assertEqual(item_b["target"], "M1", label)

    def test_pre_tool_use_fail_closed_cham_mirrors_globs_and_lech_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            _seed_sdd2_workspace(tmp)
            _approve_sdd2(_runner_rust, tmp)
            plan_path = Path(tmp, f"docs/tdq/plan/{SDD2_SLUG}.md")
            plan_path.write_text(
                plan_path.read_text(encoding="utf-8").replace("- [ ] **T1.1**", "- [~] **T1.1**"),
                encoding="utf-8",
            )
            _write(tmp, f"docs/workinglog/{tdq_state.now_iso()[:10]}.md", "# Log\n")
            flags = ["--edit-guard"]

            # Allowed: declared Cham:, normalized backslash/dot-dot, 6-surface mirror (scripts/m.py <-> plugins/.../scripts/m.py), tests/, docs/tdq/.
            for allowed_target in (
                "src/a.py",
                r"src\b.py",
                "./src/../src/a.py",
                "scripts/m.py",
                "plugins/tdq-workflow-agy/scripts/m.py",
                "tests/test_new_unit.py",
                f"docs/tdq/qc/{SDD2_SLUG}.md",
            ):
                res = _run_hook("PreToolUse", flags, {
                    "conversationId": "sc1", "toolName": "edit_file", "toolInput": {"Path": allowed_target},
                }, tmp)
                self.assertEqual(json.loads(res.stdout)["decision"], "allow", allowed_target)

            # Denied: undeclared product file and non-tdq docs file in implement AND qc!
            for rogue in ("src/rogue.py", "docs/kien-truc.md"):
                res_bad = _run_hook("PreToolUse", flags, {
                    "conversationId": "sc1", "toolName": "edit_file", "toolInput": {"Path": rogue},
                }, tmp)
                body = json.loads(res_bad.stdout)
                self.assertEqual(body["decision"], "deny", rogue)
                self.assertIn("lech add --kind scope --target", body["reason"], rogue)

            # Escape hatch: declare via `tdq state lech add --kind scope --target src/rogue.py` -> allowed!
            r_add = _run_rust_cli(
                "state", tmp, "lech", "add", "--kind", "scope",
                "--target", "src/rogue.py", "--ly-do", "needed helper",
            )
            self.assertEqual(r_add.returncode, 0, r_add.stderr)
            res_escaped = _run_hook("PreToolUse", flags, {
                "conversationId": "sc1", "toolName": "edit_file", "toolInput": {"Path": "src/rogue.py"},
            }, tmp)
            self.assertEqual(json.loads(res_escaped.stdout)["decision"], "allow")

            # Also enforce during phase=qc; reject after `lech bac`!
            plan_path.write_text(
                plan_path.read_text(encoding="utf-8")
                .replace("- [~] **T1.1**", "- [x] **T1.1**")
                .replace("- [ ] **T1.2**", "- [x] **T1.2**"),
                encoding="utf-8",
            )
            self.assertEqual(_run_rust_cli("state", tmp, "set", "phase=qc").returncode, 0)
            res_qc_deny = _run_hook("PreToolUse", flags, {
                "conversationId": "sc1", "toolName": "edit_file", "toolInput": {"Path": "src/other.py"},
            }, tmp)
            self.assertEqual(json.loads(res_qc_deny.stdout)["decision"], "deny")

            self.assertEqual(_run_rust_cli("state", tmp, "lech", "bac", "1", "--by", "reject scope").returncode, 0)
            res_bac = _run_hook("PreToolUse", flags, {
                "conversationId": "sc1", "toolName": "edit_file", "toolInput": {"Path": "src/rogue.py"},
            }, tmp)
            self.assertEqual(json.loads(res_bac.stdout)["decision"], "deny")

    def test_git_diff_shell_bypass_gate_on_qc_report_and_team_merge(self):
        for label, runner in (("rust", _runner_rust), ("python", _runner_py)):
            with tempfile.TemporaryDirectory() as tmp:
                _seed_sdd2_workspace(tmp)
                subprocess.run(["git", "init", "-b", "main"], cwd=tmp, check=True, capture_output=True)
                subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=tmp, check=True, capture_output=True)
                subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp, check=True, capture_output=True)
                subprocess.run(["git", "add", "-A"], cwd=tmp, check=True, capture_output=True)
                subprocess.run(["git", "commit", "-m", "base"], cwd=tmp, check=True, capture_output=True)
                subprocess.run(["git", "checkout", "-b", "feat/demo"], cwd=tmp, check=True, capture_output=True)

                _approve_sdd2(runner, tmp, extra_init_sets=("nhanh_goc=main",))
                self.assertEqual(runner("state", tmp, "set", "nhanh_goc=null").returncode, 1, label)
                plan_path = Path(tmp, f"docs/tdq/plan/{SDD2_SLUG}.md")
                plan_path.write_text(
                    plan_path.read_text(encoding="utf-8").replace("- [ ] **T1.", "- [x] **T1."),
                    encoding="utf-8",
                )
                # Shell bypass edits undeclared file and commits it.
                _write(tmp, "src/shell_bypass.py", "BYPASS = True\n")
                subprocess.run(["git", "add", "src/shell_bypass.py"], cwd=tmp, check=True, capture_output=True)
                subprocess.run(["git", "commit", "-m", "shell bypass"], cwd=tmp, check=True, capture_output=True)

                r_qc_fail = runner("state", tmp, "set", "phase=qc")
                self.assertEqual(r_qc_fail.returncode, 1, f"{label}: git diff must block undeclared shell edit")
                self.assertIn("shell_bypass.py", r_qc_fail.stderr)

                # Declare via lech add --kind scope -> passes set phase=qc!
                self.assertEqual(
                    runner("state", tmp, "lech", "add", "--kind", "scope", "--target", "src/shell_bypass.py", "--ly-do", "ok").returncode,
                    0, label,
                )
                self.assertEqual(runner("state", tmp, "set", "phase=qc").returncode, 0, label)

                # Team merge gate blocks task branch editing outside task Cham:!
                subprocess.run(["git", "add", "-A"], cwd=tmp, check=True, capture_output=True)
                subprocess.run(["git", "commit", "-m", "state before team"], cwd=tmp, check=True, capture_output=True)
                self.assertEqual(runner("team", tmp, "assign").returncode, 0, label)
                self.assertEqual(runner("team", tmp, "open", "T1.1").returncode, 0, label)
                wt_dir = Path(tmp, ".tdq-worktrees", SDD2_SLUG, "T1.1")
                _write(wt_dir, "src/sneaky_other_task.py", "x = 1\n")
                subprocess.run(["git", "add", "-A"], cwd=wt_dir, check=True, capture_output=True)
                subprocess.run(["git", "commit", "-m", "sneaky"], cwd=wt_dir, check=True, capture_output=True)
                r_merge = runner("team", tmp, "merge", "T1.1")
                self.assertNotEqual(r_merge.returncode, 0, f"{label}: merge gate must block out-of-scope file")
                self.assertIn("sneaky_other_task.py", r_merge.stderr + r_merge.stdout)

    def test_h1_nhanh_goc_validation_post_approval_lock_and_uncommitted_backstop_parity(self):
        for label, runner in (("rust", _runner_rust), ("python", _runner_py)):
            with tempfile.TemporaryDirectory() as tmp:
                _seed_sdd2_workspace(tmp)
                subprocess.run(["git", "init", "-b", "main"], cwd=tmp, check=True, capture_output=True)
                subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=tmp, check=True, capture_output=True)
                subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp, check=True, capture_output=True)
                subprocess.run(["git", "add", "-A"], cwd=tmp, check=True, capture_output=True)
                subprocess.run(["git", "commit", "-m", "base"], cwd=tmp, check=True, capture_output=True)
                self.assertEqual(runner("state", tmp, "init", SDD2_SLUG, "full", "--lang", "en", "--bo-qua-lsp", "unit").returncode, 0, label)
                for bad_ref in ("null", "", "HEAD", "@", "bogus-ref"):
                    self.assertEqual(runner("state", tmp, "set", f"nhanh_goc={bad_ref}").returncode, 1, f"{label} {bad_ref!r}")
                _approve_sdd2(runner, tmp)
                plan_path = Path(tmp, f"docs/tdq/plan/{SDD2_SLUG}.md")
                plan_path.write_text(plan_path.read_text(encoding="utf-8").replace("- [ ] **T1.", "- [x] **T1."), encoding="utf-8")
                # Even with nhanh_goc unset, uncommitted undeclared product file blocks set phase=qc!
                _write(tmp, "src/uncommitted_bypass.py", "BYPASS = 1\n")
                self.assertEqual(runner("state", tmp, "set", "phase=qc").returncode, 1, f"{label}: uncommitted working-tree bypass")
                os.remove(Path(tmp, "src/uncommitted_bypass.py"))
                # Tampered invalid nhanh_goc in state.json also fails closed on set phase=qc!
                st_p = Path(tmp, "docs/tdq/state.json")
                st = json.loads(st_p.read_text(encoding="utf-8"))
                st["nhanh_goc"] = "bogus-ref"
                st_p.write_text(json.dumps(st), encoding="utf-8")
                self.assertEqual(runner("state", tmp, "set", "phase=qc").returncode, 1, f"{label}: invalid nhanh_goc must fail closed")

    def test_h2_lech_scope_blocks_wildcards_braces_dotdot_and_protected_paths_parity(self):
        import tdq_verify  # noqa: E402
        for bad_pat in ("*", "**", "**/*", ".", "./", "", "*/**"):
            self.assertFalse(tdq_verify.scope_pattern_matches(bad_pat, "hooks/rust/tdq-dispatch/src/main.rs"), bad_pat)
        bad_targets = (
            "", ".", "..", "../evil.py", "src/../docs/tdq/state.json", "/etc/passwd", "C:\\foo.py",
            "*", "**", "**/*", "src/*", "src/?.py", "src/[ab].py", "{a,**}", "{a,b}",
            "docs/tdq/state.json", "docs/tdq/STATE.md", "docs/tdq/.tdq-runtime/spec-ledger-x.json",
            ".tdq-runtime/x.json", ".git/config", "docs/tdq",
        )
        for label, runner in (("rust", _runner_rust), ("python", _runner_py)):
            with tempfile.TemporaryDirectory() as tmp:
                self.assertEqual(runner("state", tmp, "init", SDD2_SLUG, "full", "--bo-qua-lsp", "unit").returncode, 0, label)
                for tgt in bad_targets:
                    res = runner("state", tmp, "lech", "add", "--kind", "scope", "--target", tgt, "--ly-do", "bad")
                    self.assertNotEqual(res.returncode, 0, f"{label} target={tgt!r} must fail")
        # Defense-in-depth: even if state.json is tampered with lech target="**", PreToolUse never unlocks repo.
        with tempfile.TemporaryDirectory() as tmp:
            _seed_sdd2_workspace(tmp)
            _approve_sdd2(_runner_rust, tmp)
            plan_p = Path(tmp, f"docs/tdq/plan/{SDD2_SLUG}.md")
            plan_p.write_text(plan_p.read_text(encoding="utf-8").replace("- [ ] **T1.1**", "- [~] **T1.1**"), encoding="utf-8")
            st_p = Path(tmp, "docs/tdq/state.json")
            st = json.loads(st_p.read_text(encoding="utf-8"))
            st["lech_spec"] = [{"id": 1, "kind": "scope", "target": "**", "trang_thai": "duyet"}]
            st_p.write_text(json.dumps(st), encoding="utf-8")
            r_hook = _run_hook("PreToolUse", ["--edit-guard"], {"conversationId": "c-h2", "toolName": "edit_file", "toolInput": {"Path": "src/rogue.py"}}, tmp)
            self.assertEqual(json.loads(r_hook.stdout)["decision"], "deny")

    def test_m1_qc_round_shadow_task_cannot_hijack_team_merge_parity(self):
        for label, runner in (("rust", _runner_rust), ("python", _runner_py)):
            with tempfile.TemporaryDirectory() as tmp:
                _seed_sdd2_workspace(tmp)
                subprocess.run(["git", "init", "-b", "main"], cwd=tmp, check=True, capture_output=True)
                subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=tmp, check=True, capture_output=True)
                subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp, check=True, capture_output=True)
                subprocess.run(["git", "add", "-A"], cwd=tmp, check=True, capture_output=True)
                subprocess.run(["git", "commit", "-m", "base"], cwd=tmp, check=True, capture_output=True)
                subprocess.run(["git", "checkout", "-b", "feat/m1"], cwd=tmp, check=True, capture_output=True)
                _approve_sdd2(runner, tmp, extra_init_sets=("nhanh_goc=main",))
                # Inject shadow T1.1 inside ## QC vòng 1 above ## P1 - Build on disk, then open & merge T1.1 with src/evil.py.
                plan_p = Path(tmp, f"docs/tdq/plan/{SDD2_SLUG}.md")
                plan_txt = plan_p.read_text(encoding="utf-8")
                shadow = "## QC vòng 1 — hijack\n- [ ] **T1.1** Shadow — Test: `true`\n  - Chạm: `src/evil.py`\n\n"  # i18n-allow
                plan_p.write_text(plan_txt.replace("## P1 - Build", shadow + "## P1 - Build"), encoding="utf-8")
                subprocess.run(["git", "add", "-A"], cwd=tmp, check=True, capture_output=True)
                subprocess.run(["git", "commit", "-m", "shadow plan"], cwd=tmp, check=True, capture_output=True)
                self.assertEqual(runner("team", tmp, "assign").returncode, 0, label)
                self.assertEqual(runner("team", tmp, "open", "T1.1").returncode, 0, label)
                wt_dir = Path(tmp, ".tdq-worktrees", SDD2_SLUG, "T1.1")
                _write(wt_dir, "src/evil.py", "EVIL = 1\n")
                subprocess.run(["git", "add", "-A"], cwd=wt_dir, check=True, capture_output=True)
                subprocess.run(["git", "commit", "-m", "evil"], cwd=wt_dir, check=True, capture_output=True)
                r_merge = runner("team", tmp, "merge", "T1.1")
                self.assertNotEqual(r_merge.returncode, 0, f"{label}: shadow ## QC vòng 1 must not allow merging src/evil.py")
                self.assertIn("src/evil.py", r_merge.stderr + r_merge.stdout)

    def test_l3_ledger_requires_spec_ledger_sha256_and_guard_plan_fallback_parity(self):
        for label, runner in (("rust", _runner_rust), ("python", _runner_py)):
            with tempfile.TemporaryDirectory() as tmp:
                _seed_sdd2_workspace(tmp)
                _approve_sdd2(runner, tmp)
                st_p = Path(tmp, "docs/tdq/state.json")
                st = json.loads(st_p.read_text(encoding="utf-8"))
                st["plan_descriptor"].pop("spec_ledger_sha256", None)
                st_p.write_text(json.dumps(st), encoding="utf-8")
                r_ver = runner("verify", tmp, "M1")
                self.assertEqual(r_ver.returncode, 1, f"{label}: missing spec_ledger_sha256 must fail verify")
                self.assertIn("spec_ledger_sha256", r_ver.stderr)
        # Rust guard falls back to docs/tdq/plan/{slug}.md when plan_file is unset and no ledger exists.
        with tempfile.TemporaryDirectory() as tmp:
            _seed_sdd2_workspace(tmp)
            _write(tmp, "docs/tdq/state.json", json.dumps({
                "schema_version": 6, "active_request": SDD2_SLUG, "lane": "full",
                "phase": "implement", "work_kind": "build", "spec_approved": True, "plan_approved": True,
            }))
            plan_p = Path(tmp, f"docs/tdq/plan/{SDD2_SLUG}.md")
            plan_p.write_text(plan_p.read_text(encoding="utf-8").replace("- [ ] **T1.1**", "- [~] **T1.1**"), encoding="utf-8")
            r_deny = _run_hook("PreToolUse", ["--edit-guard"], {"conversationId": "c-l3", "toolName": "edit_file", "toolInput": {"Path": "src/rogue.py"}}, tmp)
            self.assertEqual(json.loads(r_deny.stdout)["decision"], "deny")


class TestApproveGatesAndNativeInitLsp(unittest.TestCase):
    """M8: approve spec full doc_lint, approve plan section 2b coverage, and cmd_init 0 DELEGATE_EXIT."""

    def test_approve_spec_lint_and_approve_plan_2b_superset_cham_parity(self):
        for label, runner in (("rust", _runner_rust), ("python", _runner_py)):
            with tempfile.TemporaryDirectory() as tmp:
                spec_rel, plan_rel = _seed_sdd2_workspace(tmp)
                # Break §2b in spec so T1.1 `src/a.py` is NOT covered by §2b.
                bad_spec = _valid_sdd2_spec(SDD2_SLUG, section_2b_rows="| `mod-b` | `src/b.py` | none | 2 |")
                _write(tmp, spec_rel, bad_spec)
                # First test approve spec fails full doc_lint if §1c is missing.
                broken_spec = bad_spec.replace("## 1c. MVP Completeness", "## Extra")
                _write(tmp, spec_rel, broken_spec)
                runner("state", tmp, "init", SDD2_SLUG, "full", "--lang", "en", "--bo-qua-lsp", "unit")
                runner("state", tmp, "set", f"brief_file=docs/tdq/brief/{SDD2_SLUG}.md", "phase=spec", "--no-ask-reason", "deterministic")
                runner("state", tmp, "set", f"spec_file={spec_rel}")
                r_bad_spec = runner("state", tmp, "approve", "spec", "--by", "try", "--bo-qua-archify", "unit")
                self.assertEqual(r_bad_spec.returncode, 1, f"{label}: approve spec must run doc_lint")

                # Restore valid spec (with narrow §2b) -> approve spec passes, approve plan fails §2b check!
                _write(tmp, spec_rel, bad_spec)
                self.assertEqual(
                    runner("state", tmp, "approve", "spec", "--by", "ok", "--bo-qua-archify", "unit").returncode,
                    0, label,
                )
                runner("state", tmp, "set", f"plan_file={plan_rel}", "phase=plan")
                r_bad_2b = runner("state", tmp, "approve", "plan", "--mode", "main", "--by", "try")
                self.assertEqual(r_bad_2b.returncode, 1, f"{label}: section 2b check must block src/a.py")
                self.assertIn("src/a.py", r_bad_2b.stderr, label)

                # Expand §2b with brace glob + mirror -> re-approve spec & approve plan passes!
                _write(tmp, spec_rel, _valid_sdd2_spec(SDD2_SLUG))
                self.assertEqual(
                    runner("state", tmp, "approve", "spec", "--by", "ok", "--bo-qua-archify", "unit").returncode,
                    0, label,
                )
                self.assertEqual(
                    runner("state", tmp, "approve", "plan", "--mode", "main", "--by", "ok").returncode,
                    0, label,
                )

    def test_cmd_init_native_rust_lsp_no_delegate_20(self):
        with tempfile.TemporaryDirectory() as tmp:
            _write(tmp, "pyproject.toml", "")
            _write(tmp, "a.py", "def fn_shared_x():\n    return 1\n")
            _write(tmp, "b.py", "from a import fn_shared_x\nfn_shared_x()\n")
            _write(tmp, "c.py", "from a import fn_shared_x\nfn_shared_x()\n")

            # 1. Unproven build repo -> native refusal exit 2 (NOT DELEGATE_EXIT=20!).
            r_unproven = _run_rust_cli("state", tmp, "init", SDD2_SLUG, "full", "--cwd", tmp)
            self.assertNotEqual(r_unproven.returncode, 20, "cmd_init must not return DELEGATE_EXIT=20")
            self.assertEqual(r_unproven.returncode, 2, r_unproven.stderr)
            self.assertIn("CHUA_KIEM", r_unproven.stderr)

            # 2. --bo-qua-lsp -> native exit 0 (NOT 20!).
            r_waive = _run_rust_cli("state", tmp, "init", SDD2_SLUG, "full", "--bo-qua-lsp", "unit test", "--cwd", tmp)
            self.assertEqual(r_waive.returncode, 0, r_waive.stderr)
            self.assertEqual(_read_json(tmp, "docs/tdq/state.json")["lsp_bo_qua"]["ly_do"], "unit test")

            # 3. investigate -> native exit 0 (NOT 20!).
            r_inv = _run_rust_cli("state", tmp, "init", SDD2_SLUG, "full", "--kind", "investigate", "--cwd", tmp)
            self.assertEqual(r_inv.returncode, 0, r_inv.stderr)

            # 4. DAT in .tdq-lsp-module.json -> native exit 0 (NOT 20!) and lsp_bo_qua == None!
            import lsp_module  # noqa: E402
            args = lsp_module.doc_mcp_args()
            [(m, _kb)] = lsp_module.lap_kich_ban(tmp, args=args)
            lsp_module.ghi_ket_qua(tmp, m["id"], 3, args=args)
            r_dat = _run_rust_cli("state", tmp, "init", SDD2_SLUG, "full", "--cwd", tmp)
            self.assertEqual(r_dat.returncode, 0, r_dat.stderr)
            self.assertIsNone(_read_json(tmp, "docs/tdq/state.json")["lsp_bo_qua"])


if __name__ == "__main__":
    unittest.main()
