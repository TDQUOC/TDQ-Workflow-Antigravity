"""Comprehensive red->green verification for TDQ SDD 2.0 Milestone P0 (T1.2: M1..M5)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helper import ROOT, tdq_state  # noqa: E402

SCRIPTS_DIR = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS_DIR)
import doc_lint  # noqa: E402
import tdq_config  # noqa: E402
import tdq_team  # noqa: E402

CARGO_TOML = os.path.join(ROOT, "hooks", "rust", "tdq-dispatch", "Cargo.toml")
EXE_NAME = "tdq-dispatch.exe" if sys.platform == "win32" else "tdq-dispatch"
RUST_BIN = os.path.join(ROOT, "hooks", "rust", "tdq-dispatch", "target", "debug", EXE_NAME)
PLAN_1633 = os.path.join(ROOT, "docs", "tdq", "plan", "2026-12-13-1633-interview-2-0-plain-chat.md")


def _ensure_rust_bin():
    """Return path to compiled debug `tdq-dispatch`, building it once if missing."""
    if not os.path.isfile(RUST_BIN):
        subprocess.run(
            ["cargo", "build", "--manifest-path", CARGO_TOML, "--locked"],
            cwd=ROOT, check=True, capture_output=True, encoding="utf-8", text=True,
        )
    return RUST_BIN


def _run_py_cli(script_name, cwd, *args, extra_env=None):
    """Run Python script directly (`TDQ_RUST_CLI=0`) with clean `TDQ_LOG=0`."""
    env = {**os.environ, "TDQ_RUST_CLI": "0", "TDQ_LOG": "0", "TDQ_PROJECT_DIR": str(cwd)}
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [sys.executable, "-B", os.path.join(SCRIPTS_DIR, script_name), *args],
        cwd=str(cwd), capture_output=True, encoding="utf-8", text=True, timeout=30, env=env,
    )


def _run_rust_cli(subcmd, cwd, *args, extra_env=None):
    """Run compiled Rust `tdq-dispatch cli <subcmd> ...` directly."""
    bin_path = _ensure_rust_bin()
    env = {**os.environ, "TDQ_LOG": "0", "TDQ_PROJECT_DIR": str(cwd)}
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [bin_path, "cli", subcmd, *args],
        stdin=subprocess.DEVNULL, cwd=str(cwd), capture_output=True, encoding="utf-8", text=True,
        timeout=30, env=env,
    )


def _run_rust_hook(event, flags, payload, cwd):
    """Run Rust `tdq-dispatch <event> [flags]` with JSON payload on stdin."""
    bin_path = _ensure_rust_bin()
    env = {**os.environ, "TDQ_LOG": "0", "TDQ_PROJECT_DIR": str(cwd), "TDQ_KHOI_TAO_NEN": "0"}
    return subprocess.run(
        [bin_path, event, *flags],
        input=json.dumps(payload), cwd=str(cwd), capture_output=True,
        encoding="utf-8", text=True, timeout=30, env=env,
    )


def _read_state(cwd):
    with open(os.path.join(cwd, "docs", "tdq", "state.json"), encoding="utf-8") as fh:
        return json.load(fh)


def _write_doc(cwd, rel, content):
    path = os.path.join(cwd, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
    return path


def _setup_full_approved(cwd, slug="2026-10-15-1000-p0-demo", plan_body=None):
    """Create valid spec+plan, init full request, approve spec & plan cleanly."""
    spec_rel = f"docs/tdq/spec/{slug}.md"
    plan_rel = f"docs/tdq/plan/{slug}.md"
    _write_doc(cwd, spec_rel, "# SPEC\nTrạng thái: CHỜ DUYỆT\n\n## 1. Scope\nDemo.\n")  # i18n-allow
    _write_doc(cwd, plan_rel, plan_body or (
        "# PLAN\nMode thực thi: main — inline\n\n"  # i18n-allow
        "## Tasks\n- [ ] **T1.1** Work — Test: `echo ok`\n\n"
        "## Protected Operations\n- git:worktree-clean — Clean worktree\n\n"
        "## Definition of Done\n- [ ] Q1 Verify check\n"
    ))
    _run_rust_cli("state", cwd, "init", slug, "full")
    _run_rust_cli("state", cwd, "set", f"spec_file={spec_rel}", "phase=spec")
    res_s = _run_rust_cli("state", cwd, "approve", "spec", "--by", "approved spec", "--bo-qua-archify", "unit")
    assert res_s.returncode == 0, res_s.stderr
    _run_rust_cli("state", cwd, "set", f"plan_file={plan_rel}", "phase=plan")
    res_p = _run_rust_cli("state", cwd, "approve", "plan", "--mode", "main", "--by", "approved plan")
    assert res_p.returncode == 0, res_p.stderr
    return spec_rel, plan_rel


class TestM1ChamParsers(unittest.TestCase):
    """M1: All 6 Rust/Python Cham parsers recognize `Cham:` and `Cham / Sinh ra:`."""

    def test_variants_recognized_across_python_parsers(self):
        with tempfile.TemporaryDirectory() as tmp:
            for idx, label in enumerate((
                "Chạm:", "Cham:", "Chạm / Sinh ra:", "Chạm/Sinh ra:", "Cham / Sinh ra:", "**Chạm / Sinh ra:**"  # i18n-allow
            )):
                plan_path = _write_doc(tmp, f"docs/tdq/plan/2026-12-13-000{idx}-v.md", (
                    f"# Plan\n\n## P1\n- [ ] **T1.1** (e5m) Task — Test: `pytest`\n"
                    f"  - Req: §1 · Ngoài phạm vi: keep\n  - {label} `src/app.py`\n"  # i18n-allow
                    f"  - Neo & Công cụ: Edit `src/app.py`\n  - Trước → Sau: a → b\n"  # i18n-allow
                    f"  - Tiêu chí chấp nhận (EARS): KHI run PHẢI pass\n"  # i18n-allow
                    f"  - Logic cốt lõi: simple check\n  - Ca góc hiểm & Assert:\n    - Tiêu chí: `assert 1`\n"  # i18n-allow
                ))
                tasks = tdq_team.doc_plan(plan_path)
                self.assertEqual(tasks[0].vung_file, ["src/app.py"], label)
                self.assertTrue(tasks[0]._has_cham, label)
                doc = doc_lint.Doc(plan_path)
                parsed = doc_lint._extract_plan_tasks(doc)
                self.assertEqual(doc_lint._cham_paths(parsed[0][3]), ["src/app.py"], label)
                targets = tdq_state._extract_plan_targets(tmp, {"plan_file": plan_path})
                self.assertEqual(targets, ["src/app.py"], label)
                r_lint = _run_rust_cli("lint", tmp, plan_path)
                self.assertNotIn("Chạm", r_lint.stdout, f"{label}: {r_lint.stdout}")  # i18n-allow

    def test_1633_plan_all_10_tasks_extract_and_parity(self):
        tasks = tdq_team.doc_plan(PLAN_1633)
        main_tasks = [t for t in tasks if t.ma.startswith("T")]
        self.assertEqual(len(main_tasks), 10)
        for t in main_tasks:
            self.assertTrue(t._has_cham, f"missing _has_cham on {t.ma}")
            if t.ma not in ("T3.2", "T4.2"):
                self.assertTrue(t.vung_file, f"empty vung_file on {t.ma}")
        st_targets = tdq_state._extract_plan_targets(ROOT, {"plan_file": PLAN_1633})
        self.assertIn("docs/tdq/models/registry/**", st_targets)
        py_lint = _run_py_cli("doc_lint.py", ROOT, PLAN_1633)
        rs_lint = _run_rust_cli("lint", ROOT, PLAN_1633)
        self.assertEqual(py_lint.returncode, 1)
        self.assertEqual(rs_lint.returncode, 1)
        self.assertEqual(py_lint.stdout.splitlines(), rs_lint.stdout.splitlines())
        self.assertNotIn("missing Per-Task Mini-Spec field(s): Chạm", rs_lint.stdout)  # i18n-allow

    def test_rust_team_and_plan_parsers_extract_cham_sinh_ra(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_doc(tmp, "docs/tdq/plan/2026-10-10-1000-r15.md", (
                "# Plan\nMode thực thi: subagent — parallel\n\n## P1\n"  # i18n-allow
                "- [ ] **T1.1** (e5m) First — Test: `echo 1`\n"
                "  - Chạm / Sinh ra: `src/a.py`\n  - Cần: Không\n"  # i18n-allow
                "- [ ] **T1.2** (e5m) Second — Test: `echo 2`\n"
                "  - Chạm/Sinh ra: `src/b.py`\n  - Cần: Không\n"  # i18n-allow
            ))
            init_res = _run_rust_cli("state", tmp, "init", "2026-10-10-1000-r15", "full")
            self.assertEqual(init_res.returncode, 0, init_res.stderr + init_res.stdout)
            _write_doc(tmp, "src/a.py", "x = 1\n")
            _write_doc(tmp, "src/b.py", "y = 2\n")
            set_res = _run_rust_cli("state", tmp, "set", f"plan_file={p}")
            self.assertEqual(set_res.returncode, 0, set_res.stderr + set_res.stdout)
            plan_res = _run_rust_cli("plan", tmp, "--verify-plan", p)
            self.assertEqual(plan_res.returncode, 0, plan_res.stderr + plan_res.stdout)
            team_res = _run_rust_cli("team", tmp, "assign")
            self.assertEqual(team_res.returncode, 0, team_res.stderr + team_res.stdout)
            team_map = json.loads(Path(tmp, "docs/tdq/team/2026-10-10-1000-r15.json").read_text())
            self.assertEqual(team_map["tasks"]["T1.1"]["vung_file"], ["src/a.py"])
            self.assertEqual(team_map["tasks"]["T1.2"]["vung_file"], ["src/b.py"])


class TestM2EngineSecurityGuards(unittest.TestCase):
    """M2: Lock WRITABLE_VIA_SET, post-approval files, --strict, archify_bo_qua, phases, hooks."""

    def test_writable_via_set_allowlist_and_post_approval_locks_parity(self):
        readonly_keys = [
            "spec_approved=true", "plan_approved=true", "quick_approved=true",
            "spec_sha256=deadbeef", "plan_sha256=deadbeef", "spec_descriptor={}",
            "plan_descriptor={}", "quick_descriptor={}", "archify_bo_qua=waive",
            "lech_spec=[]", "p0_runtime={}", "implement_pause={}", "eval_enabled=true",
            "active_request=hijack", "previous_request=hijack", "schema_version=99",
        ]
        for label, runner in (("rust", lambda c, *a: _run_rust_cli("state", c, *a)),
                              ("python", lambda c, *a: _run_py_cli("tdq_state.py", c, *a))):
            with tempfile.TemporaryDirectory() as tmp:
                _setup_full_approved(tmp)
                before = _read_state(tmp)
                for kv in readonly_keys:
                    res = runner(tmp, "set", kv)
                    self.assertEqual(res.returncode, 1, f"{label} {kv}: {res.stderr}")
                self.assertEqual(_read_state(tmp), before, label)
                self.assertEqual(runner(tmp, "set", "bogus_key=1").returncode, 2, label)
                self.assertEqual(runner(tmp, "set", "diagrams=foo").returncode, 2, label)
                for locked_kv in ("spec_file=docs/tdq/spec/other.md", "plan_file=docs/tdq/plan/other.md", "lane=quick"):
                    res = runner(tmp, "set", locked_kv)
                    self.assertEqual(res.returncode, 1, f"{label} {locked_kv}: {res.stderr}")
                self.assertEqual(runner(tmp, "set", "muc_qc=lite").returncode, 0, label)

    def test_default_strict_approve_and_legacy_opt_in_parity(self):
        for label, runner in (("rust", lambda c, *a: _run_rust_cli("state", c, *a)),
                              ("python", lambda c, *a: _run_py_cli("tdq_state.py", c, *a))):
            with tempfile.TemporaryDirectory() as tmp:
                runner(tmp, "init", "2026-10-15-1010-strict", "full")
                res_missing = runner(tmp, "approve", "spec", "--by", "user")
                self.assertEqual(res_missing.returncode, 2, f"{label}: {res_missing.stderr}")
                res_conflict = runner(tmp, "approve", "spec", "--by", "user", "--strict", "--legacy")
                self.assertEqual(res_conflict.returncode, 2, label)
                res_leg = runner(tmp, "approve", "spec", "--by", "user", "--legacy", "--bo-qua-archify", "legacy")
                self.assertEqual(res_leg.returncode, 0, f"{label}: {res_leg.stderr}")
                self.assertEqual(_read_state(tmp)["spec_descriptor"]["assurance"], "legacy-unverified", label)

    def test_archify_bo_qua_report_only_and_explicit_set_waiver_parity(self):
        for label, runner in (("rust", lambda c, *a: _run_rust_cli("state", c, *a)),
                              ("python", lambda c, *a: _run_py_cli("tdq_state.py", c, *a))):
            with tempfile.TemporaryDirectory() as tmp:
                slug = "2026-11-15-1020-arch"
                _setup_full_approved(tmp, slug=slug, plan_body="# Plan\n\n## Tasks\n- [x] **T1** Done\n")
                _write_doc(tmp, f"docs/tdq/qc/{slug}.md", "# QC\nPASS\n")
                self.assertEqual(runner(tmp, "set", "phase=qc").returncode, 0, label)
                self.assertEqual(runner(tmp, "set", "phase=report").returncode, 0, label)
                _write_doc(tmp, f"docs/tdq/reports/{slug}.md", (
                    "# Report\n\n## Before request\nA\n\n## After request\nB\n\n"
                    "## What was tested\nC\n\n## Test result\nPASS\n"
                ))
                # Approve spec recorded cong="spec"; report gate at idle MUST NOT skip.
                self.assertEqual(_read_state(tmp)["archify_bo_qua"]["cong"], "spec")
                res_fail = runner(tmp, "set", "phase=idle")
                self.assertEqual(res_fail.returncode, 1, f"{label}: {res_fail.stderr}")
                # Explicit report waiver passes and records cong="report".
                self.assertNotEqual(runner(tmp, "set", "phase=analyze", "--bo-qua-archify", "bad").returncode, 0)
                res_ok = runner(tmp, "set", "phase=idle", "--bo-qua-archify", "no arch diagram needed")
                self.assertEqual(res_ok.returncode, 0, f"{label}: {res_ok.stderr}")
                st = _read_state(tmp)
                self.assertEqual(st["phase"], "idle")
                self.assertEqual(st["archify_bo_qua"]["cong"], "report")

    def test_phase_gates_quick_and_investigate_exemptions_parity(self):
        for label, runner in (("rust", lambda c, *a: _run_rust_cli("state", c, *a)),
                              ("python", lambda c, *a: _run_py_cli("tdq_state.py", c, *a))):
            with tempfile.TemporaryDirectory() as tmp:
                slug = "2026-10-15-1030-gates"
                runner(tmp, "init", slug, "full")
                # Build without approval cannot jump straight to implement/qc/report.
                for target_ph in ("implement", "qc", "report"):
                    self.assertEqual(runner(tmp, "set", f"phase={target_ph}").returncode, 1, f"{label} {target_ph}")
                _setup_full_approved(tmp, slug=slug)
                # plan_approved with open [ ] T1.1 cannot jump to qc.
                self.assertEqual(runner(tmp, "set", "phase=qc").returncode, 1, label)
                # quick lane: approve quick -> implement; implement->idle blocked; qc requires open_tasks==0; report requires qc/<slug>.md.
                q_slug = f"{slug}-q"
                runner(tmp, "init", q_slug, "quick")
                _write_doc(tmp, f"docs/tdq/plan/{q_slug}.md", "# QUICK\nLane: quick\n\n## Tasks\n- [ ] **T1** Fix\n")
                self.assertEqual(runner(tmp, "approve", "quick", "--by", "go").returncode, 0, label)
                self.assertEqual(_read_state(tmp)["phase"], "implement", label)
                self.assertNotEqual(runner(tmp, "set", "phase=idle").returncode, 0, label)
                self.assertEqual(runner(tmp, "set", "phase=qc").returncode, 1, label)
                _write_doc(tmp, f"docs/tdq/plan/{q_slug}.md", "# QUICK\nLane: quick\n\n## Tasks\n- [x] **T1** Fix\n")
                self.assertEqual(runner(tmp, "set", "phase=qc").returncode, 0, label)
                self.assertEqual(runner(tmp, "set", "phase=report").returncode, 1, label)
                _write_doc(tmp, f"docs/tdq/qc/{q_slug}.md", "# QC\nPASS\n")
                self.assertEqual(runner(tmp, "set", "phase=report").returncode, 0, label)
                # Investigate exempts analyze->qc, still enforces non-empty qc/<slug>.md for report.
                runner(tmp, "init", f"{slug}-inv", "full", "--kind", "investigate")
                self.assertEqual(runner(tmp, "set", "phase=implement").returncode, 1, label)
                self.assertEqual(runner(tmp, "set", "phase=qc").returncode, 0, label)
                self.assertEqual(runner(tmp, "set", "phase=report").returncode, 1, label)
                _write_doc(tmp, f"docs/tdq/qc/{slug}-inv.md", "# QC\nQC-I1..I4 PASS\n")
                self.assertEqual(runner(tmp, "set", "phase=report").returncode, 0, label)
                # Pending lech_spec blocks phase=idle.
                _write_doc(tmp, f"docs/tdq/reports/{slug}-inv.md", (
                    "# Report\n\n## Before request\nA\n\n## After request\nB\n\n"
                    "## What was tested\nC\n\n## Test result\nPASS\n"
                ))
                runner(tmp, "lech", "add", "--q", "Q1", "--nguong", "1", "--do", "0", "--chon", "fix", "--ly-do", "late")
                self.assertEqual(runner(tmp, "set", "phase=idle", "--bo-qua-archify", "inv").returncode, 1, label)

    def test_canonical_plan_hash_checkbox_and_qc_round_anti_deadlock(self):
        with tempfile.TemporaryDirectory() as tmp:
            slug = "2026-10-15-1040-canon"
            _, plan_rel = _setup_full_approved(tmp, slug=slug)
            sha0 = _read_state(tmp)["plan_sha256"]
            py_sha0 = tdq_state.canonical_plan_sha256(os.path.join(tmp, plan_rel))
            self.assertEqual(sha0, py_sha0)
            # Tick T1.1 [~], [x], tick Q1 [x], and insert QC round 1 before Definition of Done -> hash unchanged!
            _write_doc(tmp, plan_rel, (
                "# PLAN\nMode thực thi: main — inline\n\n"  # i18n-allow
                "## Tasks\n- [x] **T1.1** Work — Test: `echo ok`\n\n"
                "## Protected Operations\n- git:worktree-clean — Clean worktree\n\n"
                "## QC vòng 1 — fix\n- [ ] **QC1.1** Re-verify\n\n"  # i18n-allow
                "## Definition of Done\n- [x] Q1 Verify check\n"
            ))
            self.assertEqual(tdq_state.canonical_plan_sha256(os.path.join(tmp, plan_rel)), sha0)
            self.assertFalse(tdq_state.plan_drifted(tmp, _read_state(tmp)))
            # Modifying ## Definition of Done or ## Protected Operations triggers drift.
            _write_doc(tmp, plan_rel, (
                "# PLAN\nMode thực thi: main — inline\n\n"  # i18n-allow
                "## Tasks\n- [x] **T1.1** Work — Test: `echo ok`\n\n"
                "## Protected Operations\n- git:push — sneaked in\n\n"
                "## Definition of Done\n- [x] Q1 Verify check\n"
            ))
            self.assertTrue(tdq_state.plan_drifted(tmp, _read_state(tmp)))
            # M1: Shadow T1.1 inside ## QC vòng 1 (above or below ## Tasks) must trigger drift + PreToolUse deny.
            for bad_qc_plan in (
                "# PLAN\nMode thực thi: main — inline\n\n## QC vòng 1 — evil\n- [ ] **T1.1** Shadow — Test: `true`\n  - Chạm: `src/evil.py`\n\n## Tasks\n- [ ] **T1.1** Work — Test: `echo ok`\n\n## Protected Operations\n- git:worktree-clean — Clean worktree\n\n## Definition of Done\n- [ ] Q1 Verify check\n",  # i18n-allow
                "# PLAN\nMode thực thi: main — inline\n\n## Tasks\n- [ ] **T1.1** Work — Test: `echo ok`\n\n## Protected Operations\n- git:worktree-clean — Clean worktree\n\n## QC vòng 1 — evil\n- [ ] **T1.1** Shadow — Test: `true`\n  - Chạm: `src/evil.py`\n\n## Definition of Done\n- [ ] Q1 Verify check\n",  # i18n-allow
            ):
                self.assertNotEqual(tdq_state.canonical_plan_sha256_text(bad_qc_plan), sha0)
                r_shadow = _run_rust_hook("PreToolUse", ["--edit-guard"], {
                    "conversationId": "c-m1", "toolName": "write_file",
                    "toolInput": {"Path": plan_rel, "Content": bad_qc_plan},
                }, tmp)
                self.assertEqual(json.loads(r_shadow.stdout)["decision"], "deny")

    def test_pre_tool_use_v2_edit_guard_spec_plan_tick_and_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            slug = "2026-10-15-1050-hook"
            spec_rel, plan_rel = _setup_full_approved(tmp, slug=slug)
            _write_doc(tmp, "src/app.py", "def run(): return 1\n")
            _write_doc(tmp, f"docs/workinglog/{tdq_state.now_iso()[:10]}.md", "# Log\n")
            flags = ["--edit-guard"]
            # 1. Spec mutation denied after spec_approved=true.
            r_spec = _run_rust_hook("PreToolUse", flags, {
                "conversationId": "c1", "toolName": "edit_file",
                "toolInput": {"Path": spec_rel, "Target": "Demo.", "Replacement": "Mutated."},
            }, tmp)
            self.assertEqual(json.loads(r_spec.stdout)["decision"], "deny")
            # 2. Plan tick [ ] -> [~] allowed; DoD/Protected Ops mutation denied.
            r_tick = _run_rust_hook("PreToolUse", flags, {
                "conversationId": "c1", "toolName": "edit_file",
                "toolInput": {"Path": plan_rel, "Target": "- [ ] **T1.1**", "Replacement": "- [~] **T1.1**"},
            }, tmp)
            self.assertEqual(json.loads(r_tick.stdout)["decision"], "allow")
            r_dod = _run_rust_hook("PreToolUse", flags, {
                "conversationId": "c1", "toolName": "edit_file",
                "toolInput": {"Path": plan_rel, "Target": "Verify check", "Replacement": "Skip check"},
            }, tmp)
            self.assertEqual(json.loads(r_dod.stdout)["decision"], "deny")
            # 3. Code edit with open [ ] task and no [~] denied by check_tick_gates.
            r_no_tilde = _run_rust_hook("PreToolUse", flags, {
                "conversationId": "c1", "toolName": "edit_file", "toolInput": {"Path": "src/app.py"},
            }, tmp)
            self.assertEqual(json.loads(r_no_tilde.stdout)["decision"], "deny")
            self.assertIn("[~]", r_no_tilde.stdout)
            # 4. Mark [~] -> code edit allowed + turn log observation written.
            _write_doc(tmp, plan_rel, Path(tmp, plan_rel).read_text().replace("- [ ] **T1.1**", "- [~] **T1.1**"))
            r_ok = _run_rust_hook("PreToolUse", flags, {
                "conversationId": "c1", "toolName": "edit_file", "toolInput": {"Path": "src/app.py"},
            }, tmp)
            self.assertEqual(json.loads(r_ok.stdout)["decision"], "allow")
            turn_log = Path(tmp, "docs/tdq/.tdq-runtime/turns-c1.jsonl")
            self.assertTrue(turn_log.is_file())
            self.assertIn('"event":"edit"', turn_log.read_text())
            # 5. Live spec drift on disk blocks source code edits via storage.rs cong_dang_cho_with_cwd.
            _write_doc(tmp, spec_rel, "# SPEC\n\n## 1. Scope\nTampered.\n")
            r_drift = _run_rust_hook("PreToolUse", flags, {
                "conversationId": "c1", "toolName": "edit_file", "toolInput": {"Path": "src/app.py"},
            }, tmp)
            self.assertEqual(json.loads(r_drift.stdout)["decision"], "deny")
            self.assertIn("APPROVE", r_drift.stdout)


class TestM3M5UiTableQuickAndStopStreak(unittest.TestCase):
    """M3 & M5: markdown_table default/enum, prompt text hygiene, and stop_streak hollow-turn guard."""

    def test_question_ui_mode_markdown_table_default_and_compat(self):
        self.assertEqual(tdq_config.DEFAULT_CONFIG["interview"]["question_ui_mode"], "markdown_table")
        with tempfile.TemporaryDirectory() as tmp:
            _write_doc(tmp, "tdq-config.json", "{}")
            _write_doc(tmp, "docs/tdq/config.json", "{}")
            orig_plugin = getattr(tdq_config, "_PLUGIN_CONFIG_PATH", None)
            try:
                if orig_plugin is not None:
                    tdq_config._PLUGIN_CONFIG_PATH = os.path.join(tmp, "missing-plugin-cfg.json")
                    py_cfg = tdq_config.resolve_interview_config(cwd=tmp)
                    self.assertEqual(py_cfg["question_ui_mode"], "markdown_table")
            finally:
                if orig_plugin is not None:
                    tdq_config._PLUGIN_CONFIG_PATH = orig_plugin
            for mode in ("markdown_table", "widget_plus_markdown", "markdown_only", "hybrid"):
                _write_doc(tmp, "docs/tdq/config.json", json.dumps({"interview": {"question_ui_mode": mode}}))
                self.assertEqual(tdq_config.resolve_interview_config(cwd=tmp)["question_ui_mode"], mode)
                rs_m = _run_rust_cli("config", tmp, "show", "--json", "--cwd", tmp)
                self.assertEqual(rs_m.returncode, 0, rs_m.stderr)
                self.assertEqual(json.loads(rs_m.stdout)["interview"]["question_ui_mode"], mode)

    def test_no_widget_strings_and_quick_report_spec_rules_parity(self):
        with tempfile.TemporaryDirectory() as tmp:
            r_ask = _run_rust_hook("PreToolUse", ["--edit-guard"], {
                "conversationId": "w1", "toolName": "ask_question", "toolInput": {},
            }, tmp)
            ask_reason = json.loads(r_ask.stdout)["reason"]
            self.assertNotIn("<agent-embed>", ask_reason)
            self.assertIn("Pure Visual Markdown Tables", ask_reason)
            for p_name, row in tdq_state.PHASE_TABLE.items():
                joined = f"{row['action']} {' '.join(row['checklist'])} {row['done_when']}"
                for bad in ("Widget +", "Inline Widget", "<agent-embed>", "10-20 lines recommended", "anything to add?", "muc_qc=off"):
                    self.assertNotIn(bad, joined, f"{p_name}: {bad}")
            self.assertIn("PRE-SPEC-UX-AUDIT", " ".join(tdq_state.PHASE_TABLE["spec"]["checklist"]))
            self.assertIn("<=60 lines, tolerance 65", " ".join(tdq_state.PHASE_TABLE["quick"]["checklist"]))
            _run_rust_cli("state", tmp, "init", "2026-12-13-1800-ui", "full")
            nxt = _run_rust_cli("state", tmp, "next")
            self.assertIn("Pure Visual Markdown Tables", nxt.stdout)
            self.assertNotIn("Widget +", nxt.stdout)
            # Prepare minimal fast-path markers so SessionStart emits full [TDQ:NEXT] block.
            os.makedirs(os.path.join(tmp, ".git"), exist_ok=True)
            _write_doc(tmp, "scripts/tdq_state.py", "# stub\n")
            _write_doc(tmp, "skills/tdq-deep/references/soul.md", "<!-- luat-gon:bat-dau -->\n1. R\n<!-- luat-gon:ket-thuc -->\n")
            import re as _re
            ver_out = subprocess.check_output([_ensure_rust_bin(), "--version"], encoding="utf-8", text=True)
            ver = _re.search(r"\b(\d+\.\d+\.\d+)\b", ver_out).group(1)
            _write_doc(tmp, "docs/tdq/.tdq-phat-hanh.json", json.dumps({"phien_ban": ver}))
            _write_doc(tmp, "docs/tdq/.tdq-san-sang.json", json.dumps({"dang_dung": False, "tang": {"grep": {"san_sang": True}, "lsp": {"san_sang": True}, "graphify": {"san_sang": True}}}))
            _write_doc(tmp, "docs/tdq/.tdq-runtime/turns-ss1.jsonl",
                       '{"ts":"2026-12-13T00:00:00Z","kind":"remind","code":"SETUP-RTK","session":"ss1"}\n'
                       '{"ts":"2026-12-13T00:00:00Z","kind":"remind","code":"SETUP-CAVEMAN","session":"ss1"}\n')
            bin_stub_dir = os.path.join(tmp, "_bin")
            setup_dir = os.path.join(tmp, "_setup_state")
            os.makedirs(bin_stub_dir, exist_ok=True)
            os.makedirs(setup_dir, exist_ok=True)
            for tool in ("graphify", "rtk", "rg"):
                tp = os.path.join(bin_stub_dir, tool)
                _write_doc(tmp, f"_bin/{tool}", "#!/bin/sh\nexit 0\n")
                os.chmod(tp, 0o755)
            old_env = {k: os.environ.get(k) for k in ("PATH", "TDQ_SETUP_STATE_DIR", "TDQ_KHONG_CHAM_MAY")}
            os.environ["PATH"] = f"{bin_stub_dir}{os.pathsep}{old_env['PATH'] or ''}"
            os.environ["TDQ_SETUP_STATE_DIR"] = setup_dir
            os.environ["TDQ_KHONG_CHAM_MAY"] = "1"
            try:
                ss = _run_rust_hook("SessionStart", [], {"conversationId": "ss1", "cwd": tmp}, tmp)
            finally:
                for k, v in old_env.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
            self.assertIn("[TDQ:NEXT]", ss.stdout, ss.stderr)
            self.assertIn("Pure Visual Markdown Tables", ss.stdout)
            self.assertNotIn("Widget +", ss.stdout)

    def test_stop_streak_ignores_hollow_turns_counts_interactive_turns(self):
        with tempfile.TemporaryDirectory() as tmp:
            slug = "2026-12-13-1810-stop"
            _run_rust_cli("state", tmp, "init", slug, "full")
            for hollow in (
                {"conversationId": "c-h1", "cwd": tmp},
                {"conversationId": "c-h2", "cwd": tmp, "continuationActive": True, "last_assistant_message": "x"},
                {"conversationId": "c-h3", "cwd": tmp, "internal": True, "last_assistant_message": "x"},
            ):
                res = _run_rust_hook("Stop", ["--deep-only"], hollow, tmp)
                self.assertEqual(res.returncode, 0)
            self.assertFalse(Path(tmp, "docs/tdq/.tdq-runtime/turn-meta-c-h1.json").exists())
            real = _run_rust_hook("Stop", ["--deep-only"], {
                "conversationId": "c-real", "cwd": tmp, "last_assistant_message": "B3 summary & table.",
            }, tmp)
            self.assertEqual(real.returncode, 0)
            meta = json.loads(Path(tmp, "docs/tdq/.tdq-runtime/turn-meta-c-real.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["analyze_chat_turns"], 1)

            # M2: Bare envelope metadata (step_idx, transcript_path, trajectory_id, termination_reason) MUST NOT count!
            env_only = _run_rust_hook("Stop", ["--deep-only"], {
                "conversationId": "c-env", "cwd": tmp, "step_idx": 4,
                "transcript_path": "/tmp/t.jsonl", "trajectory_id": "traj-9", "termination_reason": "STOP_REASON_TOOL_USE",
            }, tmp)
            self.assertEqual(env_only.returncode, 0)
            self.assertFalse(Path(tmp, "docs/tdq/.tdq-runtime/turn-meta-c-env.json").exists())

    def test_h3_legacy_refused_post_sdd2_moc_and_zero_entry_build_ledger_blocked(self):
        import test_sdd2_p1_ledger as p1_led  # noqa: E402
        sdd2 = "2026-12-15-1010-h3-sec"
        for label, runner in (("rust", lambda c, *a: _run_rust_cli("state", c, *a)),
                              ("python", lambda c, *a: _run_py_cli("tdq_state.py", c, *a))):
            with tempfile.TemporaryDirectory() as tmp:
                self.assertEqual(runner(tmp, "init", sdd2, "full", "--lang", "en", "--bo-qua-lsp", "unit").returncode, 0, label)
                for target in ("spec", "plan", "quick"):
                    res = runner(tmp, "approve", target, "--legacy", "--by", "bypass", "--bo-qua-archify", "bypass")
                    self.assertEqual(res.returncode, 1, f"{label} {target}: {res.stderr}")
                _write_doc(tmp, f"docs/tdq/brief/{sdd2}.md", "\n".join([
                    "<!-- interview-skip: deterministic — full spec and plan pinned in test -->",
                    f"# BRIEF - {sdd2}", "## Original Request", "- Build module A.",
                    "### Settled Scope", "- Touch src/a.py and verify build full plan rejects 0-entry ledger.",
                    "### Assumptions & Traps", "- Assumption 1: deterministic unit test fixture.",
                    "- Trap 2: build full plan with 0 ledger entries must be refused.",
                ]))
                _write_doc(tmp, "src/a.py", "def compute(v): return v\n")
                _write_doc(tmp, "src/b.py", "def guard(v): return True\n")
                _write_doc(tmp, "plugins/tdq-workflow-agy/scripts/m.py", "def h(): return 1\n")
                _write_doc(tmp, f"docs/tdq/spec/{sdd2}.md", p1_led._valid_sdd2_spec(sdd2))
                zero_plan = (
                    p1_led._valid_sdd2_plan(sdd2)
                    .replace("§1c#M1, §1c#M3", "§2#1")
                    .replace("§1c#M2", "§2#2")
                    .replace("- [ ] Q1 All unit checks pass — `python3 -c \"print('dod-ok')\"`", "- [ ] Q1 Docs reviewed")
                )
                _write_doc(tmp, f"docs/tdq/plan/{sdd2}.md", zero_plan)
                self.assertEqual(runner(tmp, "set", f"brief_file=docs/tdq/brief/{sdd2}.md", "phase=spec", "--no-ask-reason", "deterministic").returncode, 0, label)
                self.assertEqual(runner(tmp, "set", f"spec_file=docs/tdq/spec/{sdd2}.md").returncode, 0, label)
                r_sp = runner(tmp, "approve", "spec", "--by", "ok", "--bo-qua-archify", "unit")
                self.assertEqual(r_sp.returncode, 0, f"{label}: {r_sp.stderr}")
                self.assertEqual(runner(tmp, "set", f"plan_file=docs/tdq/plan/{sdd2}.md", "phase=plan").returncode, 0, label)
                r_zero = runner(tmp, "approve", "plan", "--mode", "main", "--by", "ok")
                self.assertEqual(r_zero.returncode, 1, f"{label}: 0-entry build ledger must be refused")
                self.assertFalse(Path(tmp, f"docs/tdq/.tdq-runtime/spec-ledger-{sdd2}.json").exists(), label)

    def test_h4_symlink_dotdot_fail_closed_unconditional_doc_lock_and_set_path_guard(self):
        with tempfile.TemporaryDirectory() as outer:
            tmp = os.path.join(outer, "ws")
            outside = os.path.join(outer, "outside")
            os.makedirs(outside, exist_ok=True)
            _setup_full_approved(tmp, slug="2026-10-15-1055-h4", plan_body="# PLAN\nMode thực thi: main — inline\n\n## Tasks\n- [~] **T1.1** Work — Test: `echo ok`\n  - Chạm: `src/app.py`, `scripts/new_helper.py`\n\n## Definition of Done\n- [ ] Q1 Check\n")  # i18n-allow
            _write_doc(tmp, "src/app.py", "def f(): return 1\n")
            self.assertEqual(_read_state(tmp)["active_request"], "2026-10-15-1055-h4")
            os.makedirs(os.path.join(tmp, "tests"), exist_ok=True)
            os.symlink(outside, os.path.join(tmp, "tests", "sym_out"))
            os.symlink(outside, os.path.join(tmp, "docs", "tdq", "sym_out"))
            os.symlink(os.path.join(outside, "missing.py"), os.path.join(tmp, "tests", "dangling_sym.py"))
            for bad in ("tests/sym_out/escaped.py", "docs/tdq/sym_out/escaped.py", "tests/dangling_sym.py", "docs/../../outside.py"):
                r_bad = _run_rust_hook("PreToolUse", ["--edit-guard"], {"conversationId": "c-h4", "toolName": "write_file", "toolInput": {"Path": bad}}, tmp)
                self.assertEqual(json.loads(r_bad.stdout)["decision"], "deny", bad)
            for ok_new in ("scripts/new_helper.py", "tests/test_new_case.py"):
                r_ok = _run_rust_hook("PreToolUse", ["--edit-guard"], {"conversationId": "c-h4", "toolName": "write_file", "toolInput": {"Path": ok_new}}, tmp)
                self.assertEqual(json.loads(r_ok.stdout)["decision"], "allow", ok_new)
            # Unconditional approved doc mutation guard even when spec_file is outside docs/ (e.g. tampered state).
            _write_doc(tmp, "tests/custom_spec.md", "# SPEC\n")
            st = _read_state(tmp)
            st["spec_file"] = "tests/custom_spec.md"
            _write_doc(tmp, "docs/tdq/state.json", json.dumps(st))
            r_uncond = _run_rust_hook("PreToolUse", ["--edit-guard"], {"conversationId": "c-h4", "toolName": "edit_file", "toolInput": {"Path": "tests/custom_spec.md", "Target": "SPEC", "Replacement": "HACK"}}, tmp)
            self.assertEqual(json.loads(r_uncond.stdout)["decision"], "deny")
            # set spec_file/plan_file/brief_file enforces in-workspace docs/tdq/ in both Rust & Python.
            for label, runner in (("rust", lambda c, *a: _run_rust_cli("state", c, *a)), ("python", lambda c, *a: _run_py_cli("tdq_state.py", c, *a))):
                with tempfile.TemporaryDirectory() as w2:
                    runner(w2, "init", "2026-10-15-1061-setpath", "full")
                    for bad_kv in ("spec_file=tests/custom_spec.md", "plan_file=../outside.md", "spec_file=docs/tdq/../../outside.md", "plan_file=/tmp/outside.md", "brief_file=docs/tdq/state.json"):
                        self.assertEqual(runner(w2, "set", bad_kv).returncode, 1, f"{label} {bad_kv}")
                    self.assertEqual(runner(w2, "set", "spec_file=docs/tdq/spec/ok.md").returncode, 0, label)


class TestM4FinishPreQc(unittest.TestCase):
    """M4: tdq finish --pre-qc cleans .pyc and checks token-budget, R5/R17, i18n, LF cleanly."""

    def _seed_clean_workspace(self, tmp):
        _write_doc(tmp, "skills/demo/SKILL.md", "---\nname: demo\ndescription: Demo\n---\n# Demo\n\nShort clean step.\n")
        _write_doc(tmp, "plugins/tdq-workflow-agy/rules/rule.md", "# Rule\n\nShort clean sentence.\n")
        _write_doc(tmp, "scripts/ok.py", "print('ok')\n")
        _write_doc(tmp, "tools/t.py", "print('t')\n")
        _write_doc(tmp, "tests/test_ok.py", "print('test')\n")
        _write_doc(tmp, "docs/tdq/token-budget.json", json.dumps({"_tong_rule_tokens": 10}))
        _write_doc(tmp, "scripts/defaults/token-budget.json", json.dumps({"_tong_rule_tokens": 10}))
        _write_doc(tmp, "plugins/tdq-workflow-agy/scripts/defaults/token-budget.json", json.dumps({"_tong_rule_tokens": 10}))

    def test_pre_qc_cleans_pyc_and_enforces_all_gates_parity(self):
        for label, runner in (("rust", lambda c, *a: _run_rust_cli("finish", c, *a)),
                              ("python", lambda c, *a: _run_py_cli("tdq_finish.py", c, *a))):
            with tempfile.TemporaryDirectory() as tmp:
                self._seed_clean_workspace(tmp)
                pyc_paths = [
                    os.path.join(tmp, "scripts", "__pycache__", "ok.cpython-312.pyc"),
                    os.path.join(tmp, "tools", "__pycache__", "t.cpython-312.pyc"),
                    os.path.join(tmp, "tests", "__pycache__", "t.cpython-312.pyc"),
                    os.path.join(tmp, "plugins", "tdq-workflow-agy", "scripts", "x.pyc"),
                ]
                for p in pyc_paths:
                    os.makedirs(os.path.dirname(p), exist_ok=True)
                    Path(p).write_bytes(b"pyc")
                res_ok = runner(tmp, "--pre-qc", "--json", "--cwd", tmp)
                self.assertEqual(res_ok.returncode, 0, f"{label}: {res_ok.stdout} {res_ok.stderr}")
                self.assertEqual(res_ok.stderr, "", label)
                data = json.loads(res_ok.stdout)
                self.assertTrue(data["ok"], data)
                self.assertEqual(data["cleaned_pyc"], 4, data)
                self.assertFalse(any(os.path.exists(p) for p in pyc_paths), label)
                # Inject R17 + CRLF + i18n failures -> exit 1 with itemized diagnostics.
                _write_doc(tmp, "skills/demo/SKILL.md", "# Demo\n\nUse `ask_question` UI!\nCâu tiếng Việt lỗi.\n")  # i18n-allow
                Path(tmp, "scripts/bad_crlf.py").write_bytes(b"a = 1\r\n")
                res_bad = runner(tmp, "--pre-qc", "--json", "--cwd", tmp)
                self.assertEqual(res_bad.returncode, 1, label)
                bad = json.loads(res_bad.stdout)
                self.assertFalse(bad["ok"], bad)
                self.assertFalse(bad["checks"]["r5_r17"], bad)
                self.assertFalse(bad["checks"]["i18n"], bad)
                self.assertFalse(bad["checks"]["crlf"], bad)

    def test_pre_qc_real_repo_and_token_budget_check_flag(self):
        res_tb = _run_py_cli("token_budget.py", ROOT, "--check", "--goc", ROOT)
        self.assertEqual(res_tb.returncode, 0, res_tb.stdout + res_tb.stderr)
        res_rs = _run_rust_cli("finish", ROOT, "--pre-qc", "--json", "--cwd", ROOT)
        res_py = _run_py_cli("tdq_finish.py", ROOT, "--pre-qc", "--json", "--cwd", ROOT)
        self.assertEqual(res_rs.returncode, 0, res_rs.stdout + res_rs.stderr)
        self.assertEqual(res_py.returncode, 0, res_py.stdout + res_py.stderr)
        self.assertEqual(res_rs.stderr, "")
        self.assertEqual(res_py.stderr, "")
        self.assertTrue(json.loads(res_rs.stdout)["ok"])
        self.assertTrue(json.loads(res_py.stdout)["ok"])


class TestT23DryValidatorAndVerifyWaiver(unittest.TestCase):
    """T2.3: plan --check-all dry-validator, fallback SHA freeze, & tdq verify --waiver (K-2)."""

    def _seed_t23_repo(self, tmp, *, dod_line, task_test="python3 -B -X utf8 -c \"print('t1')\"",
                       fallback_line="  - Dự phòng: `python3 -B -u -c \"print('fallback-ok')\"`",
                       sinh_ra_line="", spec_sec6=None):
        import test_sdd2_p1_ledger as p1_led  # noqa: E402
        slug = "2026-12-15-2000-t23"
        spec_txt = p1_led._valid_sdd2_spec(slug).replace(
            "| M2 | Invalid state guard |",
            "| scripts | `scripts/future_check.py` | core | §2#1 |\n"
        )
        if spec_sec6:
            spec_txt = spec_txt.split("## 6. QC & Definition of Done")[0] + spec_sec6 + "\n## 7. Open Questions\nNone.\n"
        # Fix §2b table cleanly in _valid_sdd2_spec
        spec_txt = p1_led._valid_sdd2_spec(
            slug, section_2b_rows="| core | `src/a.py` | none | §2#1 |\n| scripts | `scripts/future_check.py` | core | §2#1 |"
        )
        if spec_sec6:
            spec_txt = spec_txt.split("## 6. QC & Definition of Done")[0] + spec_sec6 + "\n## 7. Open Questions\nNone.\n"
        _write_doc(tmp, f"docs/tdq/spec/{slug}.md", spec_txt)
        _write_doc(tmp, f"docs/tdq/brief/{slug}.md", "\n".join([
            f"# BRIEF - {slug}",
            "<!-- interview-skip: deterministic — full spec and plan pinned -->",
            "## Original Request", "- Build a.py.",
            "### Settled Scope", "- Edit src/a.py.",
            "### Assumptions & Traps",
            "- Assumption 1: deterministic fixture.",
            "- Trap 2: verify dry-check & waiver receipts strictly.",
        ]))
        _write_doc(tmp, "src/a.py", "def fn_a():\n    return 1\n")
        _write_doc(tmp, "scripts/i18n_check.py", "import sys; sys.exit(0)\n")
        _write_doc(tmp, "scripts/tdq_meta_gate.py", "import sys; sys.exit(0)\n")
        lines = [
            f"# PLAN - {slug}",
            f"Date: 2026-12-15 · Spec: ../spec/{slug}.md",
            "Mode: main", "",
            "> **Plain summary:** Verify dry check and waiver fallback.", "",
            "## Phân bổ Model & Effort",  # i18n-allow
            "| Phase | Role | Model | Effort | Notes |",
            "|---|---|---|---|---|",
            "| `implement` | `main` | `inherit` | `high` | Clean |",
            "| `qc` | `tdq-qc-tester` | `inherit` | `high` | Read-only |",
            "| `report` | `Leader` | `inherit` | `high` | Final |",
            "",
            "## Ownership Map", "| Contract | Owner | Consumers |", "|---|---|---|", "| `fn_a` | `T1.1` | `-` |",
            "",
            "## P1 - Core",
            f"- [ ] **T1.1** (e5m) Impl — Test: `{task_test}`",
            "  - Req: `§1c#M1` · Ngoài phạm vi: `GIỮ NGUYÊN` other",  # i18n-allow
            "  - Chạm: `src/a.py`",  # i18n-allow
        ]
        if sinh_ra_line:
            lines.append(sinh_ra_line)
        lines.extend([
            "  - Cần: None",  # i18n-allow
            "  - Interface: Consumes: `spec` | Produces: `fn_a()`",
            "  - Neo & Công cụ: Edit `src/a.py` (`fn_a`)",  # i18n-allow
            "  - Trước → Sau: a → b",  # i18n-allow
            "  - Tiêu chí chấp nhận (EARS): KHI run PHẢI ok",  # i18n-allow
            "  - Logic cốt lõi: return 1",  # i18n-allow
            "  - Ca góc hiểm & Assert: `fn_a() == 1` · `assert fn_a() == 1`",  # i18n-allow
            "  - Dùng: `tdq-implementer`",  # i18n-allow
            "  - Để: Apply deep build gates cleanly",  # i18n-allow
            "  - Ra: `src/a.py`",  # i18n-allow
            "  - Kiểm: `python3 -c \"print(1)\"`",  # i18n-allow
            "  - Không dùng cho: Unrelated files",  # i18n-allow
        ])
        if fallback_line:
            lines.append(fallback_line)
        lines.extend([
            "- [ ] **T1.2** (e5m) Other — Test: `python3 -c \"print('m2m3')\"`",
            "  - Req: `§1c#M2, §1c#M3` · Ngoài phạm vi: `GIỮ NGUYÊN` other",  # i18n-allow
            "  - Chạm: `src/a.py`",  # i18n-allow
            "  - Cần: T1.1",  # i18n-allow
            "  - Interface: Consumes: `fn_a()` | Produces: `fn_b()`",
            "  - Neo & Công cụ: Edit `src/a.py` (`fn_a`)",  # i18n-allow
            "  - Trước → Sau: a → c",  # i18n-allow
            "  - Tiêu chí chấp nhận (EARS): KHI run PHẢI ok",  # i18n-allow
            "  - Logic cốt lõi: return 1",  # i18n-allow
            "  - Ca góc hiểm & Assert: `fn_a() == 1` · `assert fn_a() == 1`",  # i18n-allow
            "", "## Cụm song song", "- Single main cluster because only src/a.py changes.",  # i18n-allow
            "", "## Protected Operations", "- `git:worktree-clean` — Clean", "",
            "## Definition of Done",
            f"- [ ] Q1 Check — `{dod_line}`", "",
        ])
        plan_rel = f"docs/tdq/plan/{slug}.md"
        _write_doc(tmp, plan_rel, "\n".join(lines))
        return slug, f"docs/tdq/spec/{slug}.md", plan_rel

    def test_plan_check_all_dry_validator_blocks_broken_cmds_and_allows_sinh_ra(self):
        for label, runner in (("rust", lambda c, *a: _run_rust_cli("plan", c, *a)),
                              ("python", lambda c, *a: _run_py_cli("tdq_plan_scaffold.py", c, *a))):
            with tempfile.TemporaryDirectory() as tmp:
                # 1. Valid plan referencing scripts declared in T1.1 Sinh ra inside Q1 DoD passes!
                _slug, s_rel, p_rel = self._seed_t23_repo(
                    tmp,
                    task_test='uv run --offline python3 -B -X utf8 -u -E -s -O scripts/i18n_check.py src/ && python3 -B scripts/tdq_meta_gate.py --files src/a.py',
                    sinh_ra_line="  - Sinh ra: `scripts/future_check.py`",
                    dod_line='python3 -B scripts/future_check.py',
                )
                r_ok = runner(tmp, "--check-all", p_rel, "--from-spec", s_rel, "--root", tmp)
                self.assertEqual(r_ok.returncode, 0, f"{label}: {r_ok.stdout}\n{r_ok.stderr}")

                # 2. tdq_meta_gate.py --files (empty!) must FAIL check-all!
                self._seed_t23_repo(tmp, dod_line='python3 -B scripts/tdq_meta_gate.py --files')
                r_mg = runner(tmp, "--check-all", p_rel, "--from-spec", s_rel, "--root", tmp)
                self.assertNotEqual(r_mg.returncode, 0, f"{label}: empty --files must fail")

                # 3. i18n_check.py without positional paths must FAIL check-all!
                self._seed_t23_repo(tmp, dod_line='python3 -B -X utf8 scripts/i18n_check.py --json')
                r_i18 = runner(tmp, "--check-all", p_rel, "--from-spec", s_rel, "--root", tmp)
                self.assertNotEqual(r_i18.returncode, 0, f"{label}: i18n_check missing path must fail")

                # 4. Non-existent script not in Sinh ra must FAIL check-all!
                self._seed_t23_repo(tmp, dod_line='python3 -B scripts/does_not_exist.py')
                r_miss = runner(tmp, "--check-all", p_rel, "--from-spec", s_rel, "--root", tmp)
                self.assertNotEqual(r_miss.returncode, 0, f"{label}: missing script must fail")

                # 5. R14 cold-smoke threshold < 0.5s in Spec §6 must FAIL check-all!
                bad_sec6 = (
                    "## 6. Acceptance Metrics\n"
                    "| ID | Item | Pass Condition | Measured Before | Fallback |\n"
                    "|---|---|---|---|---|\n"
                    "| Q1 | Cold-spawn `tdq_lsp` smoke check | `<= 0.4s` (`400 ms`) | `600 ms` | Relax ceiling |\n"
                )
                self._seed_t23_repo(tmp, dod_line='python3 -c "print(1)"', spec_sec6=bad_sec6)
                r_r14 = runner(tmp, "--check-all", p_rel, "--from-spec", s_rel, "--root", tmp)
                self.assertNotEqual(r_r14.returncode, 0, f"{label}: cold-smoke <0.5s SLA must fail")

    def test_verify_waiver_executes_frozen_fallback_without_writing_state_or_allowing_cmd(self):
        for label, st_runner, vf_runner in (
            ("rust", lambda c, *a: _run_rust_cli("state", c, *a), lambda c, *a: _run_rust_cli("verify", c, *a)),
            ("python", lambda c, *a: _run_py_cli("tdq_state.py", c, *a), lambda c, *a: _run_py_cli("tdq_verify.py", c, *a)),
        ):
            with tempfile.TemporaryDirectory() as tmp:
                slug, s_rel, p_rel = self._seed_t23_repo(
                    tmp,
                    task_test='python3 -c "import sys; sys.exit(1)"',
                    dod_line='python3 -c "print(\'dod\')"',
                )
                self.assertEqual(st_runner(tmp, "init", slug, "full", "--lang", "en", "--bo-qua-lsp", "unit").returncode, 0, label)
                self.assertEqual(st_runner(tmp, "set", f"brief_file=docs/tdq/brief/{slug}.md", "phase=spec", "--no-ask-reason", "deterministic").returncode, 0, label)
                self.assertEqual(st_runner(tmp, "set", f"spec_file={s_rel}").returncode, 0, label)
                r_sp = st_runner(tmp, "approve", "spec", "--by", "u", "--bo-qua-archify", "u")
                self.assertEqual(r_sp.returncode, 0, f"{label}: {r_sp.stdout}\n{r_sp.stderr}")
                self.assertEqual(st_runner(tmp, "set", f"plan_file={p_rel}", "phase=plan").returncode, 0, label)
                r_ap = st_runner(tmp, "approve", "plan", "--mode", "main", "--by", "u")
                self.assertEqual(r_ap.returncode, 0, f"{label}: {r_ap.stderr}")

                lpath = Path(tmp, f"docs/tdq/.tdq-runtime/spec-ledger-{slug}.json")
                ledger_before = json.loads(lpath.read_text(encoding="utf-8"))
                m1_before = next(e for e in ledger_before["entries"] if e["id"] == "M1")
                self.assertIn("fallback_cmd", m1_before)
                self.assertIn("fallback_cmd_sha256", m1_before)

                # Ban --cmd 100%, even combined with --waiver!
                r_cmd = vf_runner(tmp, "M1", "--waiver", "1", "--cmd", "echo hijack")
                self.assertEqual(r_cmd.returncode, 1, label)

                # Pending waiver (not duyet) or missing waiver must refuse exit 1!
                self.assertEqual(st_runner(tmp, "lech", "add", "--kind", "metric", "--q", "Q1", "--nguong", "1", "--do", "2", "--chon", "1.5", "--ledger-id", "M1", "--waiver-kind", "threshold_delta", "--ly-do", "env").returncode, 0, label)
                r_pend = vf_runner(tmp, "M1", "--waiver", "1", "--json")
                self.assertEqual(r_pend.returncode, 1, f"{label}: unapproved waiver must be refused")

                self.assertEqual(st_runner(tmp, "lech", "duyet", "1", "--by", "owner").returncode, 0, label)
                self.assertEqual(st_runner(tmp, "reset-breaker").returncode, 0, label)
                state_before = Path(tmp, "docs/tdq/state.json").read_bytes()
                r_ok = vf_runner(tmp, "M1", "--waiver", "1", "--json")
                self.assertEqual(r_ok.returncode, 0, f"{label}: {r_ok.stderr}\n{r_ok.stdout}")
                # K-2 invariant: verify --waiver MUST NOT mutate state.json!
                self.assertEqual(Path(tmp, "docs/tdq/state.json").read_bytes(), state_before, label)

                ledger_after = json.loads(lpath.read_text(encoding="utf-8"))
                m1_after = next(e for e in ledger_after["entries"] if e["id"] == "M1")
                self.assertIsNone(m1_after.get("receipt"))
                self.assertEqual(m1_after["fallback_receipt"]["exit"], 0)
                self.assertEqual(str(m1_after["fallback_receipt"]["waiver_id"]), "1")
                self.assertEqual(m1_after["fallback_receipt"]["cmd_sha256"], m1_before["fallback_cmd_sha256"])

                # Report gate unlocks once M2/M3/Q1 pass primary verify + M1 has approved waiver fallback_receipt!
                for eid in ("M2", "M3", "Q1"):
                    self.assertEqual(vf_runner(tmp, eid, "--json").returncode, 0, f"{label}: {eid}")
                _write_doc(tmp, f"docs/tdq/qc/{slug}.md", "# QC PASS\nAll checks verified.\n")
                r_rep = st_runner(tmp, "set", "phase=report")
                self.assertEqual(r_rep.returncode, 0, f"{label}: report gate failed: {r_rep.stderr}")


if __name__ == "__main__":
    unittest.main()
