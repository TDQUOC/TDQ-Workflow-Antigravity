"""Comprehensive red->green tests for TDQ SDD 2.0 Milestone P2 Living Specs (T3.1: M9)."""
from __future__ import annotations

import functools
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
if TESTS_DIR not in sys.path:
    sys.path.insert(0, TESTS_DIR)
from helper import ROOT  # noqa: E402

SCRIPTS_DIR = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS_DIR)

CARGO_TOML = os.path.join(ROOT, "hooks", "rust", "tdq-dispatch", "Cargo.toml")
EXE_NAME = "tdq-dispatch.exe" if sys.platform == "win32" else "tdq-dispatch"
RUST_BIN = os.path.join(ROOT, "hooks", "rust", "tdq-dispatch", "target", "debug", EXE_NAME)


@functools.lru_cache(maxsize=1)
def _ensure_rust_bin() -> str:
    """Compile the debug `tdq-dispatch` binary once so tests always exercise fresh Rust code."""
    subprocess.run(
        ["cargo", "build", "--manifest-path", CARGO_TOML, "--locked"],
        cwd=ROOT, check=True, capture_output=True, encoding="utf-8", text=True,
    )
    return RUST_BIN


def _run_py(cwd: str | Path, *args: str, tdq_log: str = "0") -> subprocess.CompletedProcess[str]:
    """Run Python `scripts/tdq_spec_sync.py` directly with TDQ_RUST_CLI=0."""
    env = {**os.environ, "TDQ_RUST_CLI": "0", "TDQ_LOG": tdq_log, "TDQ_PROJECT_DIR": str(cwd)}
    return subprocess.run(
        [sys.executable, "-B", os.path.join(SCRIPTS_DIR, "tdq_spec_sync.py"), *args],
        cwd=str(cwd), capture_output=True, encoding="utf-8", text=True, timeout=30, env=env,
    )


def _run_rust_cli(cwd: str | Path, *args: str, tdq_log: str = "0") -> subprocess.CompletedProcess[str]:
    """Run Rust `tdq-dispatch cli spec ...` directly."""
    env = {**os.environ, "TDQ_LOG": tdq_log, "TDQ_PROJECT_DIR": str(cwd)}
    return subprocess.run(
        [_ensure_rust_bin(), "cli", "spec", *args],
        stdin=subprocess.DEVNULL, cwd=str(cwd), capture_output=True, encoding="utf-8", text=True, timeout=30, env=env,
    )


def _run_frontdoor(cwd: str | Path, *args: str, tdq_log: str = "0") -> subprocess.CompletedProcess[str]:
    """Run unified `tdq-dispatch tdq spec ...` front-door entrypoint."""
    env = {**os.environ, "TDQ_LOG": tdq_log, "TDQ_PROJECT_DIR": str(cwd)}
    return subprocess.run(
        [_ensure_rust_bin(), "tdq", "spec", *args],
        stdin=subprocess.DEVNULL, cwd=str(cwd), capture_output=True, encoding="utf-8", text=True, timeout=30, env=env,
    )


def _write(cwd: str | Path, rel: str, content: str) -> Path:
    path = Path(cwd, rel)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")
    return path


def _sample_new_spec(slug: str = "2026-12-15-0100-auth") -> str:
    return "\n".join([
        f"# SPEC — Auth ({slug})",
        "",
        "Ngày: 2026-12-15 · Bản: 1.0 · Brief: ../brief/" + slug + ".md",
        "Lane: full · Work kind: build · Domain: code-build · Trạng thái: ĐÃ DUYỆT",
        "",
        "## 1c. Hoàn chỉnh MVP",
        "Archetype: A4",
        "| ID | Hạng mục | Trạng thái | Tiêu chí EARS | Oracle | Đối chiếu |",
        "|---|---|---|---|---|---|",
        "| M1 | Token login | INCLUDED | WHEN valid creds arrive, SYSTEM SHALL issue HMAC token | Example-GWT | §2#1 |",
        "| M2 | Brute-force lockout | ADDED | IF 5 failures occur, SYSTEM SHALL lock for 15m | Metric | §2#2 |",
        "| M3 | Social OAuth | DEFERRED | Deferred to Phase 2 | — | — |",
        "",
        "## 3. Cách tiếp cận & lý do",
        "- **Delta:** `NEW auth`",
        "- **Drivers:** Prevent token forgery.",
        "- **Options & Outcome (MADR-lite):** Adopt stateless HMAC tokens with 15m lockout.",
        "- **Consequences:** Requires rotating secret keys.",
        "",
    ])


def _sample_modifies_spec(slug: str = "2026-12-16-0200-auth-v2") -> str:
    return "\n".join([
        f"# SPEC — Auth v2 ({slug})",
        "",
        "Date: 2026-12-16 · Version: 1.0",
        "Lane: full · Work kind: build · Domain: code-build · Status: APPROVED",
        "",
        "## 1c. MVP Completeness",
        "Archetype: A4",
        "| ID | Slice | Status | Criteria | Ref |",
        "|---|---|---|---|---|",
        "| M1 | Legacy token | REMOVED | Replaced by rotating refresh tokens (Oracle: Example-GWT) | §2#1 |",
        "| M2 | Brute-force lockout | MODIFIED | IF 3 failures occur, SYSTEM SHALL lock for 30m (Oracle: Metric) | §2#2 |",
        "| M3 | Context row | INCLUDED | Kept as unchanged context without ADDED/MODIFIED tag | §2#3 |",
        "| M4 | Refresh rotation | ADDED | WHEN refresh runs, SYSTEM SHALL revoke prior jti (Oracle: Property) | §2#4 |",
        "",
        "## 3. Approach",
        "- **Delta:** `MODIFIES auth`",
        "- **Chosen (MADR-lite):**",
        "  - **Drivers:** Tighten lockout and rotate refresh tokens.",
        "  - **Outcome:** Lower lockout threshold to 3 attempts and rotate jti.",
        "  - **Consequences:** Store active jti hashes.",
        "",
    ])


def _sample_fallback_spec() -> str:
    return "\n".join([
        "# SPEC — Auth Fallback",
        "Lane: full · Work kind: build",
        "## 1c. MVP",
        "| ID | Slice | Status | Criteria | Ref |",
        "|---|---|---|---|---|",
        "| M5 | Audit log | ADDED | WHEN locked, SYSTEM SHALL log IP (Oracle: Example-GWT) | §2#5 |",
        "## 3. Approach",
        "- **Outcome:** Emit structured audit log.",
    ])


def _seed_kien_truc(cwd: str | Path) -> Path:
    return _write(cwd, "docs/kien-truc.md", "\n".join([
        "# Architecture",
        "",
        "## Đã chốt",
        "",
        "- 2026-12-01: Initial baseline architecture.",
        "",
        "## Hub",
        "",
        "- Existing section below.",
        "",
    ]))


def _seed_state_with_lech(cwd: str | Path) -> Path:
    return _write(cwd, "docs/tdq/state.json", json.dumps({
        "schema_version": 6,
        "active_request": "2026-12-15-0100-auth",
        "lech_spec": [
            {
                "id": 1, "kind": "behavior", "target": "M2", "trang_thai": "duyet",
                "nguong": "5 fails", "do": "6 fails", "chon": "allow 6 on VPN",
                "ly_do": "corp NAT", "quyet_by": "approved by user",
            },
            {
                "id": 2, "kind": "scope", "target": "src/pending.py", "trang_thai": "cho",
                "nguong": "declared", "do": "src/pending.py", "chon": "src/pending.py",
                "ly_do": "pending",
            },
            {
                "id": 3, "kind": "metric", "q": "Q1", "trang_thai": "bac",
                "nguong": "10ms", "do": "50ms", "chon": "revert",
                "ly_do": "rejected", "quyet_by": "rejected",
            },
        ],
    }))


class TestLivingSpecSyncParity(unittest.TestCase):
    """M9: Rust/Python parity for `tdq spec sync`, ADR promotion, idempotency, and hygiene."""

    def test_new_delta_adr_merged_and_parity(self):
        outputs: list[str] = []
        for label, runner in (("rust", _run_rust_cli), ("frontdoor", _run_frontdoor), ("python", _run_py)):
            with tempfile.TemporaryDirectory() as tmp:
                _seed_kien_truc(tmp)
                spec_rel = "docs/tdq/spec/2026-12-15-0100-auth.md"
                _write(tmp, spec_rel, _sample_new_spec())
                res = runner(tmp, "sync", "--from", spec_rel, "--json")
                self.assertEqual(res.returncode, 0, f"{label}: {res.stderr}\n{res.stdout}")
                self.assertEqual(res.stderr, "", f"{label} stderr must be empty with TDQ_LOG=0")
                data = json.loads(res.stdout)
                self.assertTrue(data["ok"] and not data["dry_run"])
                self.assertEqual((data["capability"], data["delta_mode"]), ("auth", "NEW"))
                self.assertEqual(data["added"], ["M1", "M2"])
                self.assertEqual((data["modified"], data["removed"]), ([], []))
                self.assertTrue(data["adr_promoted"] and data["source_marked_merged"])
                living = Path(tmp, "docs/tdq/specs/auth.md").read_text(encoding="utf-8")
                outputs.append(living)
                self.assertIn("# LIVING SPEC — auth", living)
                self.assertTrue("| M1 |" in living and "| M2 |" in living and "| M3 |" not in living)
                kt = Path(tmp, "docs/kien-truc.md").read_text(encoding="utf-8")
                self.assertIn("(candidate from 2026-12-15-0100-auth): Adopt stateless HMAC tokens", kt)
                self.assertLess(kt.index("candidate from 2026-12-15-0100-auth"), kt.index("## Hub"))
                self.assertIn("Trạng thái: MERGED", Path(tmp, spec_rel).read_text(encoding="utf-8"))
        self.assertEqual(outputs[0], outputs[1])
        self.assertEqual(outputs[0], outputs[2])

    def test_modifies_delta_and_idempotency(self):
        for label, runner in (("rust", _run_rust_cli), ("python", _run_py)):
            with tempfile.TemporaryDirectory() as tmp:
                _seed_kien_truc(tmp)
                s1 = "docs/tdq/spec/2026-12-15-0100-auth.md"
                s2 = "docs/tdq/spec/2026-12-16-0200-auth-v2.md"
                _write(tmp, s1, _sample_new_spec())
                _write(tmp, s2, _sample_modifies_spec())
                self.assertEqual(runner(tmp, "sync", "--from", s1).returncode, 0)
                r2 = runner(tmp, "sync", "--from", s2, "--json")
                self.assertEqual(r2.returncode, 0, f"{label}: {r2.stderr}")
                d2 = json.loads(r2.stdout)
                self.assertEqual((d2["delta_mode"], d2["removed"], d2["modified"], d2["added"]), ("MODIFIES", ["M1"], ["M2"], ["M4"]))
                living = Path(tmp, "docs/tdq/specs/auth.md").read_text(encoding="utf-8")
                self.assertNotIn("| M1 |", living)
                self.assertNotIn("| M3 |", living)
                self.assertTrue("3 failures occur" in living and "| M4 |" in living)
                self.assertIn("Source Specs: [2026-12-15-0100-auth, 2026-12-16-0200-auth-v2]", living)
                self.assertIn("Status: MERGED", Path(tmp, s2).read_text(encoding="utf-8"))

                snap = (living, Path(tmp, "docs/kien-truc.md").read_text(encoding="utf-8"), Path(tmp, s2).read_text(encoding="utf-8"))
                r_again = runner(tmp, "sync", "--from", s2, "--json")
                self.assertEqual(r_again.returncode, 0, f"{label}: {r_again.stderr}")
                da = json.loads(r_again.stdout)
                self.assertTrue(da["already_merged"])
                self.assertEqual((da["added"], da["modified"], da["removed"]), ([], [], []))
                self.assertFalse(da["adr_promoted"] or da["source_marked_merged"])
                self.assertEqual((Path(tmp, "docs/tdq/specs/auth.md").read_text(encoding="utf-8"), Path(tmp, "docs/kien-truc.md").read_text(encoding="utf-8"), Path(tmp, s2).read_text(encoding="utf-8")), snap)

    def test_cap_fallback_and_no_adr_flag(self):
        for label, runner in (("rust", _run_rust_cli), ("python", _run_py)):
            with tempfile.TemporaryDirectory() as tmp:
                _seed_kien_truc(tmp)
                s1 = "docs/tdq/spec/2026-12-15-0100-auth.md"
                s3 = "docs/tdq/spec/2026-12-17-0300-auth-fallback.md"
                _write(tmp, s1, _sample_new_spec())
                _write(tmp, s3, _sample_fallback_spec())
                self.assertEqual(runner(tmp, "sync", "--from", s1).returncode, 0)
                r3 = runner(tmp, "sync", "--from", s3, "--cap", "auth", "--no-adr", "--json")
                self.assertEqual(r3.returncode, 0, f"{label}: {r3.stderr}")
                d3 = json.loads(r3.stdout)
                self.assertEqual((d3["delta_mode"], d3["added"]), ("MODIFIES", ["M5"]))
                self.assertFalse(d3["adr_promoted"])
                self.assertIsNone(d3["adr_candidate"])
                self.assertNotIn("2026-12-17-0300-auth-fallback", Path(tmp, "docs/kien-truc.md").read_text(encoding="utf-8"))

    def test_dry_run_no_disk_mutation_and_readonly_state_lech(self):
        for label, runner in (("rust", _run_rust_cli), ("python", _run_py)):
            with tempfile.TemporaryDirectory() as tmp:
                kt_path = _seed_kien_truc(tmp)
                spec_rel = "docs/tdq/spec/2026-12-15-0100-auth.md"
                spec_path = _write(tmp, spec_rel, _sample_new_spec())
                state_path = _seed_state_with_lech(tmp)
                kt_before, spec_before = kt_path.read_bytes(), spec_path.read_bytes()
                state_sha = hashlib.sha256(state_path.read_bytes()).hexdigest()

                dry = runner(tmp, "sync", "--from", spec_rel, "--dry-run", "--json")
                self.assertEqual(dry.returncode, 0, f"{label}: {dry.stderr}")
                dj = json.loads(dry.stdout)
                self.assertTrue(dj["ok"] and dj["dry_run"])
                self.assertEqual((dj["added"], dj["target_living_spec"]), (["M1", "M2"], "docs/tdq/specs/auth.md"))
                self.assertIn("candidate from 2026-12-15-0100-auth", dj["adr_candidate"])
                self.assertFalse(Path(tmp, "docs/tdq/specs").exists())
                self.assertEqual((kt_path.read_bytes(), spec_path.read_bytes()), (kt_before, spec_before))

                real = runner(tmp, "sync", "--from", spec_rel, "--json")
                self.assertEqual(real.returncode, 0, f"{label}: {real.stderr}")
                self.assertEqual(hashlib.sha256(state_path.read_bytes()).hexdigest(), state_sha)
                living = Path(tmp, "docs/tdq/specs/auth.md").read_text(encoding="utf-8")
                self.assertIn("[lech #1 · behavior]", living)
                self.assertTrue("lech #2" not in living and "lech #3" not in living)

    def test_log_hygiene_and_security_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec_rel = "docs/tdq/spec/2026-12-15-0100-auth.md"
            _write(tmp, spec_rel, _sample_new_spec())
            bad_spec = "docs/tdq/spec/2026-12-15-0101-evil.md"
            _write(tmp, bad_spec, "# SPEC\n## 3. Approach\n- **Delta:** `NEW ../../evil`\n")

            for label, runner in (("rust", _run_rust_cli), ("python", _run_py)):
                r0 = runner(tmp, "sync", "--from", spec_rel, "--dry-run", "--json", tdq_log="0")
                self.assertEqual((r0.returncode, r0.stderr), (0, ""), f"{label}: TDQ_LOG=0 leaked")
                self.assertTrue(json.loads(r0.stdout)["ok"])
                r1 = runner(tmp, "sync", "--from", spec_rel, "--dry-run", "--json", tdq_log="1")
                self.assertEqual(r1.returncode, 0, f"{label}: {r1.stderr}")
                self.assertRegex(r1.stderr, r"^\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
                self.assertTrue(json.loads(r1.stdout)["ok"])
                self.assertNotEqual(runner(tmp, "sync", "--from", bad_spec).returncode, 0)
                self.assertNotEqual(runner(tmp, "sync", "--from", spec_rel, "--cap", "../evil").returncode, 0)
                self.assertNotEqual(runner(tmp, "sync", "--from", "docs/tdq/spec/missing.md").returncode, 0)

    def test_l2_placeholder_none_recorded_yet_stripped_when_real_decision_synced(self):
        s_empty = "\n".join([
            "# SPEC — L2 Cap", "Lane: full · Work kind: build · Status: APPROVED",
            "## 1c. MVP Completeness", "| ID | Slice | Status | Criteria | Ref |", "|---|---|---|---|---|",
            "| L1 | Init contract | ADDED | WHEN init runs, SYSTEM SHALL create doc (Oracle: Example-GWT) | §2#1 |",
            "## 3. Approach", "- **Delta:** `NEW l2cap`",
        ])
        s_dec = "\n".join([
            "# SPEC — L2 Cap v2", "Lane: full · Work kind: build · Status: APPROVED",
            "## 1c. MVP Completeness", "| ID | Slice | Status | Criteria | Ref |", "|---|---|---|---|---|",
            "| L2 | Decision row | ADDED | WHEN decision lands, SYSTEM SHALL drop placeholder (Oracle: Example-GWT) | §2#2 |",
            "## 3. Approach", "- **Delta:** `MODIFIES l2cap`", "- **Outcome:** Adopt strict validation.",
        ])
        for label, runner in (("rust", _run_rust_cli), ("python", _run_py)):
            with tempfile.TemporaryDirectory() as tmp:
                _seed_kien_truc(tmp)
                p1, p2 = "docs/tdq/spec/2026-12-15-0500-l2-a.md", "docs/tdq/spec/2026-12-16-0500-l2-b.md"
                _write(tmp, p1, s_empty)
                _write(tmp, p2, s_dec)
                self.assertEqual(runner(tmp, "sync", "--from", p1).returncode, 0, label)
                living1 = Path(tmp, "docs/tdq/specs/l2cap.md").read_text(encoding="utf-8")
                self.assertIn("- None recorded yet.", living1, label)
                self.assertEqual(runner(tmp, "sync", "--from", p2).returncode, 0, label)
                living2 = Path(tmp, "docs/tdq/specs/l2cap.md").read_text(encoding="utf-8")
                self.assertNotIn("- None recorded yet.", living2, label)
                self.assertIn("Adopt strict validation.", living2, label)


class TestSeededLivingSpecsAndQcTemplate(unittest.TestCase):
    """M9: Validate the 3 seeded Living Behavioral Specs and qc.md trace table."""

    def test_three_seeded_living_specs_exist_valid_and_syncable(self):
        specs_dir = Path(ROOT, "docs", "tdq", "specs")
        files = sorted(p.name for p in specs_dir.glob("*.md"))
        self.assertEqual(files, ["interview.md", "qc-report.md", "spec-plan-engine.md"])
        expected_markers = {
            "interview.md": ("# LIVING SPEC — interview", "disable_ask_question_ui", "markdown_table", "R21", "stop_streak.rs", "--no-ask-reason"),
            "spec-plan-engine.md": ("# LIVING SPEC — spec-plan-engine", "WRITABLE_VIA_SET", "canonical_plan_sha256", "spec-ledger-<slug>.json", "tdq verify", "SDD2_MOC", "K-1..K-5"),
            "qc-report.md": ("# LIVING SPEC — qc-report", "13 domain QC profiles", "tdq finish --pre-qc", "archify_bo_qua.cong", "R16", "tdq archify sync-master"),
        }
        for name, markers in expected_markers.items():
            text = (specs_dir / name).read_text(encoding="utf-8")
            self.assertIn("## Behavioral Contracts (EARS & Oracles)", text)
            self.assertIn("## Approved Decisions & Deviations", text)
            self.assertIn("Source Specs: [2026-12-13-2031-tdq-sdd-2-0]", text)
            for mk in markers:
                self.assertIn(mk, text, f"{name} missing marker {mk!r}")
        lint_proc = subprocess.run(
            [sys.executable, "-B", os.path.join(SCRIPTS_DIR, "doc_lint.py"), *(str(specs_dir / f) for f in files)],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
            env={**os.environ, "TDQ_LOG": "0", "TDQ_RUST_CLI": "0"},
        )
        self.assertEqual(lint_proc.returncode, 0, lint_proc.stdout + lint_proc.stderr)

    def test_seeded_living_spec_accepts_modifies_delta(self):
        specs_dir = Path(ROOT, "docs", "tdq", "specs")
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(specs_dir, Path(tmp, "docs/tdq/specs"))
            mod_rel = "docs/tdq/spec/2026-12-20-0100-iv-delta.md"
            _write(tmp, mod_rel, "\n".join([
                "# SPEC — Interview Patch",
                "Lane: full · Work kind: build · Status: APPROVED",
                "## 1c. MVP Completeness",
                "| ID | Slice | Status | Criteria | Ref |",
                "|---|---|---|---|---|",
                "| IV-7 | Round cap warning | ADDED | WHEN round > 4, SYSTEM SHALL emit cap warning (Oracle: Metric) | §2#1 |",
                "## 3. Approach",
                "- **Delta:** `MODIFIES interview`",
                "- **Outcome:** Warn when interview exceeds 4 rounds.",
            ]))
            for runner in (_run_rust_cli, _run_py):
                res = runner(tmp, "sync", "--from", mod_rel, "--dry-run", "--json")
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertEqual(json.loads(res.stdout)["added"], ["IV-7"])

    def test_qc_md_has_trace_table_i18n_clean_and_within_token_budget(self):
        qc_path = Path(ROOT, "skills", "tdq-qc-report", "references", "qc.md")
        text = qc_path.read_text(encoding="utf-8")
        self.assertIn("## Truy vết Spec §1c (M1..Mn)", text)
        self.assertIn("| M<k> | Plan Task(s) | Changed File(s) | Verified By Command + Result |", text)
        self.assertIn("tdq finish --pre-qc", text)
        self.assertIn("tdq spec sync", text)
        i18n_proc = subprocess.run(
            [sys.executable, "-B", os.path.join(SCRIPTS_DIR, "i18n_check.py"), str(qc_path), os.path.join(SCRIPTS_DIR, "tdq_spec_sync.py")],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
            env={**os.environ, "TDQ_LOG": "0", "TDQ_RUST_CLI": "0"},
        )
        self.assertEqual(i18n_proc.returncode, 0, i18n_proc.stdout + i18n_proc.stderr)
        try:
            from anthropic_tokenizer import count_tokens
            self.assertLessEqual(count_tokens(text), 3500)
        except ImportError:
            pass


if __name__ == "__main__":
    unittest.main()
