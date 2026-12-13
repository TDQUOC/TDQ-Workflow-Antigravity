#!/usr/bin/env python3
"""Tests for T1.2: scripts/tdq_plan_scaffold.py (AST/spec scaffolder, card emitter, verifier, wave checker)."""
from __future__ import annotations

import ast
import os
import sys
import tempfile
import unittest

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(TESTS_DIR)
SCRIPTS_DIR = os.path.join(ROOT_DIR, "scripts")
for _p in (TESTS_DIR, SCRIPTS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import tdq_plan_scaffold as scaffold  # noqa: E402
import tdq_ten_lenh  # noqa: E402


def _write(root: str, rel_path: str, content: str) -> str:
    full = os.path.join(root, rel_path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as fh:
        fh.write(content)
    return full


def _run_scaffold(cwd: str, *args: str, env: dict | None = None):
    full_env = dict(os.environ)
    full_env["TDQ_PROJECT_DIR"] = cwd
    if env is not None:
        full_env.update(env)
    proc = tdq_ten_lenh.chay_subprocess(
        [sys.executable, os.path.join(SCRIPTS_DIR, "tdq_plan_scaffold.py"), *args],
        cwd=cwd,
        env=full_env,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        text=True,
        timeout=60,
    )
    return proc.returncode, proc.stdout, proc.stderr


class TestExtractSymbols(unittest.TestCase):
    """AST extraction for Python (HIGH) and regex fallback for .rs/.ts/.tsx/.js/.jsx (LOW)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = self.tmp.name
        self.addCleanup(self.tmp.cleanup)

    def test_python_ast_extracts_functions_classes_decorators_with_high_confidence(self):
        py_file = _write(
            self.cwd,
            "src/sample.py",
            "\n".join([
                "CONST_VER = 1",
                "",
                "def _helper(x: int) -> int:",
                "    return x + 1",
                "",
                "class Processor:",
                "    @staticmethod",
                "    async def run_async(item: dict) -> bool:",
                "        return bool(item)",
                "",
            ]),
        )
        syms = scaffold.extract_symbols(py_file)
        by_qual = {s["qual"]: s for s in syms}
        self.assertIn("_helper", by_qual)
        self.assertIn("Processor", by_qual)
        self.assertIn("Processor.run_async", by_qual)
        helper = by_qual["_helper"]
        self.assertEqual(helper["name"], "_helper")
        self.assertEqual(helper["start"], 3)
        self.assertEqual(helper["end"], 4)
        self.assertIn("def _helper(x: int) -> int:", helper["sig"])
        self.assertEqual(helper["anchor_confidence"], "HIGH")
        run_async = by_qual["Processor.run_async"]
        self.assertEqual(run_async["start"], 7)  # includes decorator line
        self.assertEqual(run_async["end"], 9)
        self.assertEqual(run_async["anchor_confidence"], "HIGH")

    def test_python_syntax_error_and_missing_file_return_empty(self):
        broken = _write(self.cwd, "src/broken.py", "def bad(:\n    pass\n")
        self.assertEqual(scaffold.extract_symbols(broken), [])
        self.assertEqual(scaffold.extract_symbols(os.path.join(self.cwd, "nope.py")), [])

    def test_rust_and_ts_js_fallback_regex_assigns_low_confidence(self):
        rs_file = _write(
            self.cwd,
            "src/engine.rs",
            "\n".join([
                "pub struct Engine {",
                "    pub active: bool,",
                "}",
                "",
                "pub async fn start_engine(port: u16) -> Result<(), String> {",
                "    Ok(())",
                "}",
                "",
            ]),
        )
        ts_file = _write(
            self.cwd,
            "src/client.ts",
            "\n".join([
                "export interface ClientConfig {",
                "  endpoint: string;",
                "}",
                "",
                "export async function fetchStatus(id: string): Promise<boolean> {",
                "  return id.length > 0;",
                "}",
                "",
                "export const formatLabel = (raw: string): string => {",
                "  return raw.trim();",
                "};",
                "",
            ]),
        )
        jsx_file = _write(
            self.cwd,
            "src/widget.jsx",
            "export function StatusBadge({ ok }) {\n  return ok;\n}\n",
        )
        rs_syms = scaffold.extract_symbols(rs_file)
        ts_syms = scaffold.extract_symbols(ts_file)
        jsx_syms = scaffold.extract_symbols(jsx_file)

        self.assertEqual({s["name"] for s in rs_syms} >= {"Engine", "start_engine"}, True)
        self.assertTrue(all(s["anchor_confidence"] == "LOW" for s in rs_syms))
        start_fn = next(s for s in rs_syms if s["name"] == "start_engine")
        self.assertEqual(start_fn["start"], 5)
        self.assertEqual(start_fn["end"], 7)

        self.assertEqual({s["name"] for s in ts_syms} >= {"ClientConfig", "fetchStatus", "formatLabel"}, True)
        self.assertTrue(all(s["anchor_confidence"] == "LOW" for s in ts_syms))
        self.assertEqual([s["name"] for s in jsx_syms], ["StatusBadge"])
        self.assertEqual(jsx_syms[0]["anchor_confidence"], "LOW")


class TestParseSpecContracts(unittest.TestCase):
    """Parsing §3c interface/signature contracts for Greenfield files."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = self.tmp.name
        self.addCleanup(self.tmp.cleanup)

    def test_parses_3c_bullets_tables_and_code_fences(self):
        spec = _write(
            self.cwd,
            "docs/tdq/spec/2026-11-20-green.md",
            "\n".join([
                "# SPEC — Greenfield",
                "## 2. Đầu ra",  # i18n-allow
                "- `src/outside.py`: `ignored_outside_3c()`",
                "## 3c. Giải thuật & Xử lý cốt lõi",  # i18n-allow
                "- `src/orders.py`:",
                "  - `create_order(user_id: str, total: float) -> dict`",
                "  - `OrderValidator`: validates payload",
                "",
                "| File | Signature | Purpose |",
                "|---|---|---|",
                "| `src/billing.py` | `charge_card(order_id: str, cents: int) -> bool` | Charge card |",
                "",
                "### `src/hooks_helper.py`",
                "```python",
                "def normalize_key(raw: str) -> str:",
                "    ...",
                "```",
                "## 3d. Mental Model",
                "- Glossary item",
                "",
            ]),
        )
        contracts = scaffold.parse_spec_contracts(spec)
        pairs = {(c["file"], c["symbol"]) for c in contracts}
        self.assertIn(("src/orders.py", "create_order"), pairs)
        self.assertIn(("src/orders.py", "OrderValidator"), pairs)
        self.assertIn(("src/billing.py", "charge_card"), pairs)
        self.assertIn(("src/hooks_helper.py", "normalize_key"), pairs)
        self.assertNotIn(("src/outside.py", "ignored_outside_3c"), pairs)

    def test_returns_empty_when_3c_has_only_generic_prose(self):
        spec = _write(
            self.cwd,
            "docs/tdq/spec/2026-11-20-empty3c.md",
            "\n".join([
                "# SPEC — Empty 3c",
                "## 3c. Giải thuật & Xử lý cốt lõi",  # i18n-allow
                "1. Step one: initialize structures.",
                "2. Step two: process items in loop.",
                "- Time Complexity: $O(N)$",
                "## 4. Yêu cầu bắt buộc",  # i18n-allow
                "",
            ]),
        )
        self.assertEqual(scaffold.parse_spec_contracts(spec), [])


class TestEmitCardsAndCLI(unittest.TestCase):
    """CLI --files, --refs, --from-spec, --emit-cards, and Greenfield fail-closed behavior."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = self.tmp.name
        self.addCleanup(self.tmp.cleanup)

    def test_cli_files_and_refs_prints_high_and_low_confidence(self):
        _write(self.cwd, "src/core.py", "def compute(a: int) -> int:\n    return a * 2\n")
        _write(self.cwd, "src/native.rs", "pub fn fast_hash(v: &str) -> u64 {\n    42\n}\n")
        _write(self.cwd, "src/utils.py", "def slugify(text: str) -> str:\n    return text.lower()\n")
        rc, out, err = _run_scaffold(
            self.cwd, "--files", "src/core.py", "src/native.rs", "--refs", "src/utils.py"
        )
        self.assertEqual(rc, 0, out + err)
        self.assertIn("ANCHOR_CONFIDENCE: HIGH", out)
        self.assertIn("ANCHOR_CONFIDENCE: LOW", out)
        self.assertIn("def compute(a: int) -> int:", out)
        self.assertIn("pub fn fast_hash", out)
        self.assertIn("def slugify(text: str) -> str:", out)

    def test_emit_cards_preserves_pass1_fields_and_emits_mini_spec_skeleton(self):
        _write(
            self.cwd,
            "src/calc.py",
            "def add_tax(amount: float, rate: float = 0.1) -> float:\n    return amount * (1.0 + rate)\n",
        )
        _write(
            self.cwd,
            "src/fmt.py",
            "def fmt_money(val: float) -> str:\n    return f'{val:.2f}'\n",
        )
        plan_path = _write(
            self.cwd,
            "docs/tdq/plan/2026-11-20-pass1.md",
            "\n".join([
                "# PLAN — pass1",
                "## P1 — core",
                "- [ ] **T1.1** (e10m) Update tax rounding — Test: `py -3 -m unittest tests/test_calc.py -v`",
                "  - Chạm: `src/calc.py`",  # i18n-allow
                "  - Cần: T0.1",  # i18n-allow
                "",
            ]),
        )
        rc, out, err = _run_scaffold(
            self.cwd, "--emit-cards", plan_path, "--refs", "src/fmt.py"
        )
        self.assertEqual(rc, 0, out + err)
        self.assertIn("- [ ] **T1.1** (e10m) Update tax rounding — Test: `py -3 -m unittest tests/test_calc.py -v`", out)
        self.assertIn("ANCHOR_CONFIDENCE: HIGH", out)
        self.assertIn("add_tax", out)
        self.assertIn("fmt_money", out)
        for label in (
            "Req:",
            "Ngoài phạm vi:",  # i18n-allow
            "Chạm:",  # i18n-allow
            "Cần:",  # i18n-allow
            "Giao tiếp:",  # i18n-allow
            "Neo & Công cụ:",  # i18n-allow
            "Trước → Sau:",  # i18n-allow
            "Tiêu chí chấp nhận (EARS):",  # i18n-allow
            "Logic cốt lõi:",  # i18n-allow
            "Ca góc hiểm & Assert:",  # i18n-allow
        ):
            self.assertIn(label, out)
        self.assertLessEqual(len(out.strip().splitlines()), 25)

    def test_greenfield_from_spec_pass_and_fail_closed_exit_1(self):
        spec_ok = _write(
            self.cwd,
            "docs/tdq/spec/2026-11-20-gf.md",
            "\n".join([
                "# SPEC — GF",
                "## 3c. Giải thuật & Xử lý cốt lõi",  # i18n-allow
                "- `src/new_service.py`:",
                "  - `build_service(cfg: dict) -> str`",
                "## 4. Yêu cầu",  # i18n-allow
                "",
            ]),
        )
        spec_empty = _write(
            self.cwd,
            "docs/tdq/spec/2026-11-20-gf-empty.md",
            "# SPEC — Empty\n## 3c. Giải thuật\n1. Do work.\n## 4. Req\n",  # i18n-allow
        )
        plan_gf = _write(
            self.cwd,
            "docs/tdq/plan/2026-11-20-gf.md",
            "\n".join([
                "# PLAN — GF",
                "## P1 — greenfield",
                "- [ ] **T1.1** (e10m) Create service — Test: `py -3 -m unittest tests/test_gf.py`",
                "  - Chạm: `src/new_service.py`",  # i18n-allow
                "  - Cần: Không",  # i18n-allow
                "",
            ]),
        )
        rc_ok, out_ok, err_ok = _run_scaffold(
            self.cwd, "--emit-cards", plan_gf, "--from-spec", spec_ok
        )
        self.assertEqual(rc_ok, 0, out_ok + err_ok)
        self.assertIn("build_service(cfg: dict) -> str", out_ok)

        # Empty §3c with --from-spec must fail closed with exit 1 mentioning §3c
        rc_empty, _out_empty, err_empty = _run_scaffold(
            self.cwd, "--emit-cards", plan_gf, "--from-spec", spec_empty
        )
        self.assertEqual(rc_empty, 1)
        self.assertIn("§3c", err_empty)

        # Missing Greenfield file without --from-spec must fail closed with exit 1
        rc_nospec, _out_nospec, err_nospec = _run_scaffold(
            self.cwd, "--emit-cards", plan_gf
        )
        self.assertEqual(rc_nospec, 1)
        self.assertIn("src/new_service.py", err_nospec)


class TestVerifyPlan(unittest.TestCase):
    """--verify-plan symbol existence, Write exemption, Python assert AST, and ANTI-2 blocking."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = self.tmp.name
        self.addCleanup(self.tmp.cleanup)
        _write(
            self.cwd,
            "src/real_mod.py",
            "\n".join([
                "MAX_ITEMS = 50",
                "",
                "def real_func(val: int) -> int:",
                "    return val + 1",
                "",
            ]),
        )
        _write(
            self.cwd,
            "src/ref_mod.py",
            "def real_helper(name: str) -> str:\n    return name.strip()\n",
        )

    def test_verify_plan_passes_with_real_symbols_write_file_and_real_assert(self):
        plan = _write(
            self.cwd,
            "docs/tdq/plan/2026-11-20-good.md",
            "\n".join([
                "# PLAN — good",
                "## P1 — core",
                "- [ ] **T1.1** (e10m) Update `real_func` — Test: `py -3 -m unittest tests/test_real.py`",
                "  - Chạm: `src/real_mod.py`, `tests/test_real.py`",  # i18n-allow
                "  - Tham chiếu: `src/ref_mod.py` (`real_helper`)",  # i18n-allow
                "  - Neo & Công cụ: `Edit` on `src/real_mod.py` at `real_func()` (`L3-4`), `MAX_ITEMS`; `Write` for `tests/test_real.py`",  # i18n-allow
                "  - Ca góc hiểm & Assert:",  # i18n-allow
                "    - Tiêu chí: `assert real_func(2) == 3 and len(items) > 0`",  # i18n-allow
                "  ```markdown",
                "  - Tiêu chí: `assert True`",  # inside fence -> must NOT trigger  # i18n-allow
                "  ```",
                "",
            ]),
        )
        rc, errs = scaffold.verify_plan(plan, self.cwd)
        self.assertEqual(rc, 0, errs)
        self.assertEqual(errs, [])

    def test_verify_plan_blocks_fake_symbol_in_anchor_and_reference(self):
        plan = _write(
            self.cwd,
            "docs/tdq/plan/2026-11-20-bad-sym.md",
            "\n".join([
                "# PLAN — bad symbol",
                "## P1 — core",
                "- [ ] **T1.1** (e10m) Update fake — Test: `py -3 -m unittest tests/test_real.py`",
                "  - Chạm: `src/real_mod.py`",  # i18n-allow
                "  - Tham chiếu: `src/ref_mod.py` (`ghost_helper`)",  # i18n-allow
                "  - Neo & Công cụ: `Edit` on `src/real_mod.py` at `missing_func()` (`L1-4`)",  # i18n-allow
                "  - Ca góc hiểm & Assert:",  # i18n-allow
                "    - Tiêu chí: `assert real_func(1) == 2`",  # i18n-allow
                "",
            ]),
        )
        rc, out, err = _run_scaffold(self.cwd, "--verify-plan", plan)
        self.assertEqual(rc, 1)
        combined = out + err
        self.assertIn("symbol", combined.lower())
        self.assertIn("missing_func", combined)
        self.assertIn("ghost_helper", combined)

    def test_verify_plan_blocks_anti2_tautologies_and_broken_assert_syntax(self):
        for bad_assert in (
            "`assert True`",
            "`assert 1 == 1`",
            "`assert len(result) >= 0`",
            "`assert x == x`",
            "`assert ok or True`",
            "`assert broken_syntax( == 1`",
        ):
            plan = _write(
                self.cwd,
                "docs/tdq/plan/2026-11-20-bad-assert.md",
                "\n".join([
                    "# PLAN — bad assert",
                    "## P1 — core",
                    "- [ ] **T1.1** (e5m) Check — Test: `py -3 -m unittest tests/test_real.py`",
                    "  - Chạm: `src/real_mod.py`",  # i18n-allow
                    "  - Neo & Công cụ: `Edit` on `src/real_mod.py` at `real_func()`",  # i18n-allow
                    "  - Ca góc hiểm & Assert:",  # i18n-allow
                    f"    - Tiêu chí: {bad_assert}",  # i18n-allow
                    "",
                ]),
            )
            rc, errs = scaffold.verify_plan(plan, self.cwd)
            self.assertEqual(rc, 1, f"Expected failure for {bad_assert}, got {errs}")

    def test_verify_plan_accepts_greenfield_write_symbols_from_spec(self):
        spec = _write(
            self.cwd,
            "docs/tdq/spec/2026-11-20-gf.md",
            "## 3c. Contracts\n- `src/gf.py`:\n  - `init_gf(flag: bool) -> dict`\n## 4. Req\n",
        )
        plan = _write(
            self.cwd,
            "docs/tdq/plan/2026-11-20-gf.md",
            "\n".join([
                "# PLAN — gf",
                "## P1 — gf",
                "- [ ] **T1.1** (e5m) Add gf — Test: `py -3 -m unittest tests/test_gf.py`",
                "  - Chạm: `src/gf.py`",  # i18n-allow
                "  - Neo & Công cụ: `Write` new `src/gf.py` (`init_gf`)",  # i18n-allow
                "  - Ca góc hiểm & Assert:",  # i18n-allow
                "    - Tiêu chí: `assert init_gf(True)['ok'] is True`",  # i18n-allow
                "",
            ]),
        )
        rc, out, err = _run_scaffold(self.cwd, "--verify-plan", plan, "--from-spec", spec)
        self.assertEqual(rc, 0, out + err)

    def test_verify_plan_ignores_assert_true_in_ears_prose_and_allows_upstream_write(self):
        plan = _write(
            self.cwd,
            "docs/tdq/plan/2026-11-20-upstream.md",
            "\n".join([
                "# PLAN — upstream write and EARS prose",
                "## P1 — core",
                "- [ ] **T1.1** (e5m) Create generated module — Test: `py -3 -m unittest tests/test_gen.py`",
                "  - Chạm: `src/generated.py`",  # i18n-allow
                "  - Cần: Không",  # i18n-allow
                "  - Neo & Công cụ: `Write` tạo mới `src/generated.py`",  # i18n-allow
                "  - Tiêu chí chấp nhận (EARS): WHEN input has `assert True`, SYSTEM MUST block it.",  # i18n-allow
                "  - Ca góc hiểm & Assert:",  # i18n-allow
                "    - Ca hiểm: negative case rejects `assert True` input",  # i18n-allow
                "    - Tiêu chí: `assert real_func(1) == 2`",  # i18n-allow
                "- [ ] **T1.2** (e5m) Consume generated module — Test: `py -3 -m unittest tests/test_gen.py`",
                "  - Chạm: `src/real_mod.py`, `src/generated.py`",  # i18n-allow
                "  - Cần: T1.1",  # i18n-allow
                "  - Neo & Công cụ: `Edit` on `src/real_mod.py` at `real_func()`",  # i18n-allow
                "  - Ca góc hiểm & Assert:",  # i18n-allow
                "    - Tiêu chí: `assert real_func(3) == 4`",  # i18n-allow
                "",
            ]),
        )
        rc, errs = scaffold.verify_plan(plan, self.cwd)
        self.assertEqual(rc, 0, errs)


class TestCheckWave(unittest.TestCase):
    """--check-wave validates CONTRACT-DELTA and producer/consumer consistency across waves."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = self.tmp.name
        self.addCleanup(self.tmp.cleanup)

    def test_check_wave_passes_consistent_waves(self):
        plan = _write(
            self.cwd,
            "docs/tdq/plan/2026-11-20-wave-ok.md",
            "\n".join([
                "# PLAN — wave ok",
                "## P1 — core",
                "- [ ] **T1.1** (e10m) Build index — Test: `pytest`",
                "  - Chạm: `src/idx.py`",  # i18n-allow
                "  - Cần: Không",  # i18n-allow
                "  - Giao tiếp: Consumes: `dict` | Produces: `build_index(items: list) -> dict`",  # i18n-allow
                "  - CONTRACT-DELTA: adds `build_index(items: list) -> dict` in `src/idx.py`",
                "- [ ] **T1.2** (e10m) Use index — Test: `pytest`",
                "  - Chạm: `src/cli.py`",  # i18n-allow
                "  - Cần: T1.1",  # i18n-allow
                "  - Tham chiếu: `src/idx.py` (`build_index`)",  # i18n-allow
                "  - Giao tiếp: Consumes: `build_index(items: list) -> dict` | Produces: `run_cli()`",  # i18n-allow
                "  - CONTRACT-DELTA: none",
                "",
            ]),
        )
        rc, out, err = _run_scaffold(self.cwd, "--check-wave", plan)
        self.assertEqual(rc, 0, out + err)

    def test_check_wave_catches_parallel_conflict_missing_dep_and_signature_mismatch(self):
        plan_parallel = _write(
            self.cwd,
            "docs/tdq/plan/2026-11-20-wave-conflict.md",
            "\n".join([
                "# PLAN — parallel conflict",
                "## P1 — core",
                "- [ ] **T1.1** (e10m) Producer A — Test: `pytest`",
                "  - Chạm: `src/a.py`",  # i18n-allow
                "  - Cần: Không",  # i18n-allow
                "  - CONTRACT-DELTA: adds `parse_cfg(path: str) -> dict`",
                "- [ ] **T1.2** (e10m) Producer B — Test: `pytest`",
                "  - Chạm: `src/b.py`",  # i18n-allow
                "  - Cần: Không",  # i18n-allow
                "  - CONTRACT-DELTA: adds `parse_cfg(path: str, strict: bool) -> dict`",
                "",
            ]),
        )
        rc_par, out_par, err_par = _run_scaffold(self.cwd, "--check-wave", plan_parallel)
        self.assertEqual(rc_par, 1, out_par + err_par)

        plan_sig = _write(
            self.cwd,
            "docs/tdq/plan/2026-11-20-wave-sig.md",
            "\n".join([
                "# PLAN — sig mismatch",
                "## P1 — core",
                "- [ ] **T1.1** (e10m) Producer — Test: `pytest`",
                "  - Chạm: `src/a.py`",  # i18n-allow
                "  - Cần: Không",  # i18n-allow
                "  - CONTRACT-DELTA: adds `parse_cfg(path: str, strict: bool) -> dict`",
                "- [ ] **T1.2** (e10m) Consumer — Test: `pytest`",
                "  - Chạm: `src/b.py`",  # i18n-allow
                "  - Cần: T1.1",  # i18n-allow
                "  - Giao tiếp: Consumes: `parse_cfg(path: str)` | Produces: `run()`",  # i18n-allow
                "",
            ]),
        )
        rc_sig, errs_sig = scaffold.check_wave(plan_sig, self.cwd)
        self.assertEqual(rc_sig, 1, errs_sig)

        plan_removed = _write(
            self.cwd,
            "docs/tdq/plan/2026-11-20-wave-removed.md",
            "\n".join([
                "# PLAN — removed symbol",
                "## P1 — core",
                "- [ ] **T1.1** (e5m) Drop legacy — Test: `pytest`",
                "  - Chạm: `src/a.py`",  # i18n-allow
                "  - Cần: Không",  # i18n-allow
                "  - CONTRACT-DELTA: removes `legacy_fn`",
                "- [ ] **T1.2** (e5m) Use legacy — Test: `pytest`",
                "  - Chạm: `src/b.py`",  # i18n-allow
                "  - Cần: T1.1",  # i18n-allow
                "  - Tham chiếu: `src/a.py` (`legacy_fn`)",  # i18n-allow
                "",
            ]),
        )
        rc_rem, errs_rem = scaffold.check_wave(plan_removed, self.cwd)
        self.assertEqual(rc_rem, 1, errs_rem)

        plan_missing_dep = _write(
            self.cwd,
            "docs/tdq/plan/2026-11-20-wave-nodep.md",
            "\n".join([
                "# PLAN — missing dep",
                "## P1 — core",
                "- [ ] **T1.1** (e5m) Add api — Test: `pytest`",
                "  - Chạm: `src/a.py`",  # i18n-allow
                "  - Giao tiếp: Consumes: `None` | Produces: `make_token(id: str) -> str`",  # i18n-allow
                "- [ ] **T1.2** (e5m) Call api — Test: `pytest`",
                "  - Chạm: `src/b.py`",  # i18n-allow
                "  - Tham chiếu: `src/a.py` (`make_token`)",  # i18n-allow
                "",
            ]),
        )
        rc_dep, errs_dep = scaffold.check_wave(plan_missing_dep, self.cwd)
        self.assertEqual(rc_dep, 1, errs_dep)

    def _write_passive_import_fixture(self) -> str:
        _write(self.cwd, "src/mod_a.py", "def helper():\n    return 1\n\ndef stable():\n    return 2\n")
        _write(self.cwd, "src/mod_b.py", "from mod_a import stable\n\ndef use_b():\n    return stable()\n")
        return _write(
            self.cwd,
            "docs/tdq/plan/2026-12-04-tcas-wave.md",
            "\n".join([
                "# PLAN — tcas wave",
                "## P1 — core",
                "- [ ] **T1.1** (e5m) Update helper — Test: `pytest`",
                "  - Chạm: `src/mod_a.py`",  # i18n-allow
                "  - Cần: Không",  # i18n-allow
                "  - CONTRACT-DELTA: update helper()",
                "- [ ] **T1.2** (e5m) Use stable — Test: `pytest`",
                "  - Chạm: `src/mod_b.py`",  # i18n-allow
                "  - Cần: Không",  # i18n-allow
                "  - Giao tiếp: Consumes: stable() | Produces: use_b()",  # i18n-allow
                "",
            ]),
        )

    def test_check_wave_tcas_symbol_mode_keeps_wave1_and_import_mode_splits(self):
        plan = self._write_passive_import_fixture()
        calls: list[tuple[str | None, dict[str, int]]] = []
        orig_chia_dot = scaffold.tdq_team.chia_dot
        orig_env = os.environ.pop("TDQ_TCAS_MODE", None)

        def spy_chia_dot(tasks, quyet_dinh, project_root=".", tcas_mode="symbol"):
            waves = orig_chia_dot(tasks, quyet_dinh, project_root=project_root, tcas_mode=tcas_mode)
            calls.append((tcas_mode, dict(waves)))
            return waves

        scaffold.tdq_team.chia_dot = spy_chia_dot
        try:
            rc_sym, errs_sym = scaffold.check_wave(plan, self.cwd)
            self.assertEqual(rc_sym, 0, errs_sym)
            _write(self.cwd, "docs/tdq/config.json", '{"team": {"tcas_mode": "import"}}')
            rc_imp, errs_imp = scaffold.check_wave(plan, self.cwd)
            self.assertEqual(rc_imp, 0, errs_imp)
        finally:
            scaffold.tdq_team.chia_dot = orig_chia_dot
            if orig_env is not None:
                os.environ["TDQ_TCAS_MODE"] = orig_env

        self.assertEqual(calls[0], ("symbol", {"T1.1": 1, "T1.2": 1}))
        self.assertEqual(calls[1], ("import", {"T1.1": 1, "T1.2": 2}))

    def test_check_wave_tcas_env_override_to_import_splits_waves(self):
        plan = self._write_passive_import_fixture()
        orig = os.environ.get("TDQ_TCAS_MODE")
        os.environ["TDQ_TCAS_MODE"] = "import"
        calls: list[dict[str, int]] = []
        orig_chia_dot = scaffold.tdq_team.chia_dot

        def spy_chia_dot(tasks, quyet_dinh, project_root=".", tcas_mode="symbol"):
            waves = orig_chia_dot(tasks, quyet_dinh, project_root=project_root, tcas_mode=tcas_mode)
            calls.append(dict(waves))
            return waves

        scaffold.tdq_team.chia_dot = spy_chia_dot
        try:
            rc, errs = scaffold.check_wave(plan, self.cwd)
            self.assertEqual(rc, 0, errs)
        finally:
            scaffold.tdq_team.chia_dot = orig_chia_dot
            if orig is None:
                os.environ.pop("TDQ_TCAS_MODE", None)
            else:
                os.environ["TDQ_TCAS_MODE"] = orig

        self.assertEqual(calls[0], {"T1.1": 1, "T1.2": 2})

    def test_check_wave_blocks_same_wave_produces_conflict_and_arity_mismatch(self):
        plan_produces_dup = _write(
            self.cwd,
            "docs/tdq/plan/2026-12-04-produces-dup.md",
            "\n".join([
                "# PLAN — parallel produces",
                "## P1 — core",
                "- [ ] **T1.1** (e5m) Producer A — Test: `pytest`",
                "  - Chạm: `src/a.py`",  # i18n-allow
                "  - Cần: Không",  # i18n-allow
                "  - Giao tiếp: Consumes: None | Produces: f(a)",  # i18n-allow
                "- [ ] **T1.2** (e5m) Producer B — Test: `pytest`",
                "  - Chạm: `src/b.py`",  # i18n-allow
                "  - Cần: Không",  # i18n-allow
                "  - Giao tiếp: Consumes: None | Produces: f(a, b)",  # i18n-allow
                "",
            ]),
        )
        rc_dup, errs_dup = scaffold.check_wave(plan_produces_dup, self.cwd)
        self.assertEqual(rc_dup, 1, errs_dup)

        plan_arity = _write(
            self.cwd,
            "docs/tdq/plan/2026-12-04-arity-mismatch.md",
            "\n".join([
                "# PLAN — arity mismatch",
                "## P1 — core",
                "- [ ] **T1.1** (e5m) Producer — Test: `pytest`",
                "  - Chạm: `src/a.py`",  # i18n-allow
                "  - Cần: Không",  # i18n-allow
                "  - Giao tiếp: Consumes: None | Produces: f(a, b)",  # i18n-allow
                "- [ ] **T1.2** (e5m) Consumer — Test: `pytest`",
                "  - Chạm: `src/b.py`",  # i18n-allow
                "  - Cần: T1.1",  # i18n-allow
                "  - Giao tiếp: Consumes: f(a) | Produces: g()",  # i18n-allow
                "",
            ]),
        )
        rc_arity, errs_arity = scaffold.check_wave(plan_arity, self.cwd)
        self.assertEqual(rc_arity, 1, errs_arity)
        self.assertTrue(any("Signature mismatch" in e for e in errs_arity), errs_arity)

    def test_check_wave_blocks_mixed_delta_produces_and_mutated_import_without_dep(self):
        plan_mixed = _write(
            self.cwd,
            "docs/tdq/plan/2026-12-04-mixed-conflict.md",
            "\n".join([
                "# PLAN — mixed conflict",
                "## P1 — core",
                "- [ ] **T1.1** (e5m) Producer A — Test: `pytest`",
                "  - Chạm: `src/a.py`",  # i18n-allow
                "  - Cần: Không",  # i18n-allow
                "  - CONTRACT-DELTA: update shared_api()",
                "- [ ] **T1.2** (e5m) Producer B — Test: `pytest`",
                "  - Chạm: `src/b.py`",  # i18n-allow
                "  - Cần: Không",  # i18n-allow
                "  - Giao tiếp: Consumes: None | Produces: shared_api()",  # i18n-allow
                "",
            ]),
        )
        rc_mix, errs_mix = scaffold.check_wave(plan_mixed, self.cwd)
        self.assertEqual(rc_mix, 1, errs_mix)

        _write(self.cwd, "src/mod_a.py", "def stable():\n    return 2\n")
        _write(self.cwd, "src/mod_b.py", "from mod_a import stable\n\ndef use_b():\n    return stable()\n")
        plan_mutated = _write(
            self.cwd,
            "docs/tdq/plan/2026-12-04-mutated-sym.md",
            "\n".join([
                "# PLAN — mutated imported symbol",
                "## P1 — core",
                "- [ ] **T1.1** (e5m) Mutate stable — Test: `pytest`",
                "  - Chạm: `src/mod_a.py`",  # i18n-allow
                "  - Cần: Không",  # i18n-allow
                "  - CONTRACT-DELTA: update stable()",
                "- [ ] **T1.2** (e5m) Use stable — Test: `pytest`",
                "  - Chạm: `src/mod_b.py`",  # i18n-allow
                "  - Cần: Không",  # i18n-allow
                "  - Giao tiếp: Consumes: stable() | Produces: use_b()",  # i18n-allow
                "",
            ]),
        )
        rc_mut, errs_mut = scaffold.check_wave(plan_mutated, self.cwd)
        self.assertEqual(rc_mut, 1, errs_mut)


class TestLoggingAndCompliance(unittest.TestCase):
    """TDQ_LOG default-on / TDQ_LOG=0 muted, stdlib-only, no hooks import."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = self.tmp.name
        self.addCleanup(self.tmp.cleanup)

    def test_tdq_log_on_by_default_and_silent_when_0(self):
        _write(self.cwd, "src/mod.py", "def ping() -> str:\n    return 'pong'\n")
        rc_on, _out_on, err_on = _run_scaffold(
            self.cwd, "--files", "src/mod.py", env={"TDQ_LOG": "1"}
        )
        self.assertEqual(rc_on, 0, err_on)
        self.assertRegex(err_on, r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\]")

        rc_off, _out_off, err_off = _run_scaffold(
            self.cwd, "--files", "src/mod.py", env={"TDQ_LOG": "0"}
        )
        self.assertEqual(rc_off, 0, err_off)
        self.assertEqual(err_off.strip(), "")

    def test_check_wave_tdq_log_0_silences_stderr(self):
        _write(self.cwd, "src/mod_a.py", "def helper():\n    return 1\n\ndef stable():\n    return 2\n")
        _write(self.cwd, "src/mod_b.py", "from mod_a import stable\n\ndef use_b():\n    return stable()\n")
        plan = _write(
            self.cwd,
            "docs/tdq/plan/2026-12-04-log-wave.md",
            "\n".join([
                "# PLAN — log check wave",
                "## P1 — core",
                "- [ ] **T1.1** (e5m) Update helper — Test: `pytest`",
                "  - Chạm: `src/mod_a.py`",  # i18n-allow
                "  - Cần: Không",  # i18n-allow
                "  - CONTRACT-DELTA: update helper()",
                "- [ ] **T1.2** (e5m) Use stable — Test: `pytest`",
                "  - Chạm: `src/mod_b.py`",  # i18n-allow
                "  - Cần: Không",  # i18n-allow
                "  - Giao tiếp: Consumes: stable() | Produces: use_b()",  # i18n-allow
                "",
            ]),
        )
        rc_off, _out_off, err_off = _run_scaffold(
            self.cwd, "--check-wave", plan, "--root", self.cwd,
            env={"TDQ_RUST_CLI": "0", "TDQ_LOG": "0"},
        )
        self.assertEqual(rc_off, 0, err_off)
        self.assertEqual(err_off.strip(), "")

        rc_on, _out_on, err_on = _run_scaffold(
            self.cwd, "--check-wave", plan, "--root", self.cwd,
            env={"TDQ_RUST_CLI": "0", "TDQ_LOG": "1"},
        )
        self.assertEqual(rc_on, 0, err_on)
        self.assertRegex(err_on, r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\]")

    def test_no_hooks_import_and_stdlib_only(self):
        src_path = os.path.join(SCRIPTS_DIR, "tdq_plan_scaffold.py")
        with open(src_path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), filename=src_path)
        imported = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.extend(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.append(node.module.split(".")[0])
        self.assertNotIn("hooks", imported)
        allowed_local = {"utf8_io", "tdq_config", "tdq_team", "tdq_ten_lenh", "tdq_rust_cli", "doc_lint", "tdq_verify"}
        stdlib = getattr(sys, "stdlib_module_names", set())
        for mod in imported:
            if mod in allowed_local:
                continue
            self.assertIn(mod, stdlib, f"Non-stdlib import not allowed: {mod}")


class TestP14Hardening(unittest.TestCase):
    """P1-4 tests: multi-file card split, --summary, §3c cutoff, §3b/doc_lang, cycles, Interface:, and --check-all."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = self.tmp.name
        self.addCleanup(self.tmp.cleanup)

    def test_emit_cards_multi_files_without_plan_splits_into_t1_cards(self):
        _write(self.cwd, "src/alpha.py", "def alpha_fn(x: int) -> int:\n    return x\n")
        _write(self.cwd, "src/beta.py", "def beta_fn(y: str) -> str:\n    return y\n")
        rc, out, err = _run_scaffold(
            self.cwd, "--emit-cards", "--files", "src/alpha.py,src/beta.py", env={"TDQ_LOG": "0"}
        )
        self.assertEqual(rc, 0, err)
        self.assertEqual(err, "")
        self.assertIn("**T1.1**", out)
        self.assertIn("**T1.2**", out)
        self.assertIn("alpha_fn", out)
        self.assertIn("beta_fn", out)

    def test_files_and_emit_cards_summary_is_compact(self):
        big = "\n".join(f"def func_{i}(x: int) -> int:\n    return x + {i}\n" for i in range(40))
        _write(self.cwd, "src/big.py", big)
        rc_full, out_full, _ = _run_scaffold(self.cwd, "--files", "src/big.py", env={"TDQ_LOG": "0"})
        rc_sum, out_sum, _ = _run_scaffold(self.cwd, "--files", "src/big.py", "--summary", env={"TDQ_LOG": "0"})
        self.assertEqual(rc_full, 0)
        self.assertEqual(rc_sum, 0)
        self.assertLess(len(out_sum), len(out_full))
        self.assertIn("more; total=40", out_sum)

        rc_c_full, c_full, _ = _run_scaffold(self.cwd, "--emit-cards", "--files", "src/big.py", env={"TDQ_LOG": "0"})
        rc_c_sum, c_sum, _ = _run_scaffold(
            self.cwd, "--emit-cards", "--files", "src/big.py", "--summary", env={"TDQ_LOG": "0"}
        )
        self.assertEqual(rc_c_full, 0)
        self.assertEqual(rc_c_sum, 0)
        self.assertLess(len(c_sum), len(c_full))
        self.assertNotIn("<step one>", c_sum)

    def test_empty_3c_cutoff_soft_warn_and_allow_flag(self):
        _write(self.cwd, "src/existing.py", "def run() -> int:\n    return 1\n")
        pre_spec = _write(
            self.cwd, "docs/tdq/spec/2026-11-20-empty.md", "# SPEC\n## 3c. Algo\n1. Prose only.\n## 4. Req\n"
        )
        post_spec = _write(
            self.cwd, "docs/tdq/spec/2026-12-08-2113-empty.md", "# SPEC\n## 3c. Algo\n1. Prose only.\n## 4. Req\n"
        )
        # Pre-cutoff fails without --allow-empty-3c, passes with --allow-empty-3c
        rc_pre, _, err_pre = _run_scaffold(
            self.cwd, "--emit-cards", "--files", "src/existing.py", "--from-spec", pre_spec
        )
        self.assertEqual(rc_pre, 1)
        self.assertIn("§3c", err_pre)
        rc_allow, _, err_allow = _run_scaffold(
            self.cwd, "--emit-cards", "--files", "src/existing.py", "--from-spec", pre_spec, "--allow-empty-3c",
            env={"TDQ_LOG": "1"},
        )
        self.assertEqual(rc_allow, 0, err_allow)
        self.assertIn("WARN", err_allow)

        # Post-cutoff soft-warns on existing file (0 B stderr when TDQ_LOG=0)
        rc_post, out_post, err_post = _run_scaffold(
            self.cwd, "--emit-cards", "--files", "src/existing.py", "--from-spec", post_spec, env={"TDQ_LOG": "1"}
        )
        self.assertEqual(rc_post, 0, err_post)
        self.assertIn("run", out_post)
        self.assertIn("WARN", err_post)
        rc_quiet, _, err_quiet = _run_scaffold(
            self.cwd, "--emit-cards", "--files", "src/existing.py", "--from-spec", post_spec, env={"TDQ_LOG": "0"}
        )
        self.assertEqual(rc_quiet, 0)
        self.assertEqual(err_quiet, "")

        # Post-cutoff on missing Greenfield non-test file still fails without --allow-empty-3c
        rc_gf, _, err_gf = _run_scaffold(
            self.cwd, "--emit-cards", "--files", "src/missing_gf.py", "--from-spec", post_spec
        )
        self.assertEqual(rc_gf, 1)
        self.assertIn("§3c", err_gf)

    def test_emit_cards_respects_doc_lang_and_extracts_3b_use_rows(self):
        _write(self.cwd, "docs/tdq/state.json", '{"doc_lang": "en"}\n')
        _write(self.cwd, "src/app.py", "def handle() -> None:\n    pass\n")
        spec = _write(
            self.cwd,
            "docs/tdq/spec/2026-12-08-2113-en.md",
            "\n".join([
                "# SPEC",
                "## 3b. Capabilities & Tools",
                "| Skill | Source | Verdict | Where used |",
                "|---|---|---|---|",
                "| `pdf-reader` | plugin | USE | Parse inputs in `src/app.py` |",
                "| `unused-sk` | plugin | NO | different domain |",
                "## 3c. Core",
                "- `src/app.py`: `handle() -> None`",
                "## 4. Req",
            ]),
        )
        rc, out, err = _run_scaffold(
            self.cwd, "--emit-cards", "--files", "src/app.py", "--from-spec", spec, env={"TDQ_LOG": "0"}
        )
        self.assertEqual(rc, 0, err)
        self.assertIn("- Interface:", out)
        self.assertNotIn("- Giao tiếp:", out)
        self.assertIn("Cần: None", out)
        self.assertIn("Out of scope:", out)
        self.assertIn("- Dùng: `pdf-reader`", out)
        self.assertIn("- Để: Parse inputs in `src/app.py`", out)
        self.assertNotIn("unused-sk", out)

    def test_check_wave_fails_exit_1_on_cycle_and_supports_english_interface(self):
        plan_cycle = _write(
            self.cwd,
            "docs/tdq/plan/2026-12-08-2113-cycle.md",
            "\n".join([
                "# PLAN — cycle",
                "## P1 — core",
                "- [ ] **T1.1** (e5m) A — Test: `pytest -q`",
                "  - Chạm: `src/a.py`",
                "  - Cần: T1.2",
                "- [ ] **T1.2** (e5m) B — Test: `pytest -q`",
                "  - Chạm: `src/b.py`",
                "  - Cần: T1.1",
            ]),
        )
        rc_c, err_c = scaffold.check_wave(plan_cycle, self.cwd)
        self.assertEqual(rc_c, 1)
        self.assertTrue(any("cycle" in e.lower() and "T1.1 -> T1.2 -> T1.1" in e for e in err_c), err_c)

        plan_iface = _write(
            self.cwd,
            "docs/tdq/plan/2026-12-08-2113-iface.md",
            "\n".join([
                "# PLAN — english interface",
                "## P1 — core",
                "- [ ] **T1.1** (e5m) Producer — Test: `pytest -q`",
                "  - Chạm: `src/a.py`",
                "  - Cần: None",
                "  - Interface: consumes: None | produces: `make_tok(a: str, b: int)`",
                "- [ ] **T1.2** (e5m) Consumer — Test: `pytest -q`",
                "  - Chạm: `src/b.py`",
                "  - Cần: T1.1",
                "  - interface: consumes: `make_tok(a: str)` | produces: `run()`",
            ]),
        )
        rc_i, err_i = scaffold.check_wave(plan_iface, self.cwd)
        self.assertEqual(rc_i, 1)
        self.assertTrue(any("Signature mismatch" in e for e in err_i), err_i)

    def test_verify_plan_post_cutoff_dummy_test_and_ownership_map(self):
        _write(self.cwd, "src/mod.py", "def ok() -> int:\n    return 1\n")
        pre = _write(
            self.cwd,
            "docs/tdq/plan/2026-11-30-pre.md",
            "\n".join([
                "# PLAN — pre",
                "## Ownership Map",
                "| Contract | Owner | Consumers |",
                "|---|---|---|",
                "| `ok` | `T9.9` | - |",
                "## P1 — core",
                "- [ ] **T1.1** (e5m) Work — Test: `true`",
                "  - Chạm: `src/mod.py`",
            ]),
        )
        rc_pre, errs_pre = scaffold.verify_plan(pre, self.cwd)
        self.assertEqual(rc_pre, 0, errs_pre)

        post = _write(
            self.cwd,
            "docs/tdq/plan/2026-12-08-2113-post.md",
            "\n".join([
                "# PLAN — post",
                "## Ownership Map",
                "| Contract | Owner | Consumers |",
                "|---|---|---|",
                "| `ok` | `T9.9` | - |",
                "## P1 — core",
                "- [ ] **T1.1** (e5m) Work — Test: `echo ok && exit 0`",
                "  - Chạm: `src/mod.py`",
            ]),
        )
        rc_post, errs_post = scaffold.verify_plan(post, self.cwd)
        self.assertEqual(rc_post, 1)
        joined = "\n".join(errs_post)
        self.assertIn("trivial dummy Test command", joined)
        self.assertIn("T9.9", joined)

    def test_check_all_unifies_verify_wave_and_pair(self):
        _write(self.cwd, "src/app.py", "def run() -> int:\n    return 1\n")
        spec = _write(
            self.cwd,
            "docs/tdq/spec/2026-12-08-2113-all.md",
            "\n".join([
                "# SPEC",
                "## 3b. Capabilities",
                "| Skill | Source | Verdict | Where used |",
                "|---|---|---|---|",
                "| `tdq-deep` | plugin | DÙNG | Run in T1.1 |",
                "## 3c. Core",
                "- `src/app.py`: `run() -> int`",
                "## 4. Req",
            ]),
        )
        good_plan = _write(
            self.cwd,
            "docs/tdq/plan/2026-12-08-2113-all.md",
            "\n".join([
                "# PLAN — all",
                "## P1 — core",
                "- [ ] **T1.1** (e5m) Update `run` — Test: `pytest -q`",
                "  - Req: §1 · Ngoài phạm vi: `GIỮ NGUYÊN` other modules",
                "  - Chạm: `src/app.py`",
                "  - Cần: Không",
                "  - Giao tiếp: Consumes: `None` | Produces: `run() -> int`",
                "  - Neo & Công cụ: `Edit` on `src/app.py` at `run()` (`L1-2`)",
                "  - Trước → Sau: old -> new",
                "  - Tiêu chí chấp nhận (EARS): KHI chạy, HỆ THỐNG PHẢI trả `1`",
                "  - Logic cốt lõi:",
                "    1. Keep `run()` returning `1`.",
                "  - Ca góc hiểm & Assert:",
                "    - Tiêu chí: `assert run() == 1`",
                "  - Dùng: `tdq-deep`",
                "    - Để: Orchestrate T1.1",
                "    - Ra: `src/app.py`",
                "    - Kiểm: `pytest -q`",
                "    - Không dùng cho: unrelated tasks",
                "## Phân bổ Model & Effort",
                "- implement / qc / report: inherit",
                "## Cụm song song",
                "- Một cụm vì chỉ 1 task.",
            ]),
        )
        rc_ok, out_ok, err_ok = _run_scaffold(
            self.cwd, "--check-all", good_plan, "--from-spec", spec, env={"TDQ_LOG": "0"}
        )
        self.assertEqual(rc_ok, 0, out_ok + err_ok)
        self.assertIn("check-all passed", out_ok)

        bad_pair = _write(
            self.cwd,
            "docs/tdq/plan/2026-12-08-2113-bad-pair.md",
            "\n".join([
                "# PLAN — missing cluster",
                "## P1 — core",
                "- [ ] **T1.1** (e5m) Update `run` — Test: `pytest -q`",
                "  - Req: §1 · Ngoài phạm vi: `GIỮ NGUYÊN` other modules",
                "  - Chạm: `src/app.py`",
                "  - Cần: Không",
                "  - Neo & Công cụ: `Edit` on `src/app.py` at `run()` (`L1-2`)",
                "  - Trước → Sau: old -> new",
                "  - Tiêu chí chấp nhận (EARS): KHI chạy, HỆ THỐNG PHẢI trả `1`",
                "  - Logic cốt lõi: return 1",
                "  - Ca góc hiểm & Assert:",
                "    - Tiêu chí: `assert run() == 1`",
            ]),
        )
        rc_bad, _, err_bad = _run_scaffold(
            self.cwd, "--check-all", bad_pair, "--from-spec", spec, env={"TDQ_LOG": "0"}
        )
        self.assertEqual(rc_bad, 1)
        self.assertIn("Cụm song song", err_bad)


if __name__ == "__main__":
    unittest.main()
