"""Phase `mode` — cổng chọn cách thực thi, tách khỏi cổng duyệt plan.

Bốn bất biến:
1. `PHASE_TABLE["mode"]` có đủ 6 trường và nằm đúng chỗ trong PHASE_ORDER.
2. `approve plan` KHÔNG kèm mode là hợp lệ và dừng ở phase `mode`.
3. `approve plan --mode <x>` bỏ qua cổng, vào thẳng `implement`.
4. Trả lời cổng mode sau đó cũng đẩy sang `implement`.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

from helper import ROOT, tdq_state

STATE_CLI = os.path.join(ROOT, "scripts", "tdq_state.py")


def run(cwd, *args):
    proc = subprocess.run([sys.executable, STATE_CLI, *args], capture_output=True,
                          encoding="utf-8", text=True, timeout=30,
                          env=dict(os.environ, TDQ_PROJECT_DIR=cwd))
    return proc.returncode, proc.stdout.strip()


def read_state(cwd):
    with open(os.path.join(cwd, "docs", "tdq", "state.json"), encoding="utf-8") as f:
        return json.load(f)


class ModePhaseTableTest(unittest.TestCase):
    def test_mode_row_is_complete(self):
        row = tdq_state.PHASE_TABLE["mode"]
        for field in ("entry", "action", "cmd", "checklist", "done_when", "forbidden"):
            with self.subTest(field=field):
                self.assertTrue(row.get(field), f"phase mode thiếu trường {field}")

    def test_mode_sits_between_plan_and_implement(self):
        order = tdq_state.PHASE_ORDER
        self.assertEqual(order.index("mode"), order.index("plan") + 1)
        self.assertEqual(order.index("implement"), order.index("mode") + 1)
        self.assertIn("mode", tdq_state.VALID_PHASES)

    def test_plan_row_no_longer_demands_mode(self):
        plan = tdq_state.PHASE_TABLE["plan"]
        self.assertNotIn("--mode", plan["cmd"], "cổng plan vẫn bắt nói mode")
        self.assertNotIn("do not ask about the mode here", " ".join(plan["checklist"]))
        self.assertNotIn("at most 50 lines", " ".join(tdq_state.PHASE_TABLE["spec"]["checklist"]))
        self.assertNotIn("at most 10 lines", " ".join(tdq_state.PHASE_TABLE["quick"]["checklist"]))
        self.assertIn("--mode", tdq_state.PHASE_TABLE["mode"]["cmd"])

    def test_mode_row_explains_both_modes(self):
        text = " ".join(tdq_state.PHASE_TABLE["mode"]["checklist"])
        self.assertIn("inline implement", text)
        self.assertIn("sub-agent implement", text)

    def test_mode_row_demands_reason_analysis(self):
        """Cổng mode phải bắt trình phân tích lý do, không chỉ nêu suông tên mode."""
        text = " ".join(tdq_state.PHASE_TABLE["mode"]["checklist"])
        self.assertIn("grounded IN THE PLAN", text)


class ModeLabelTest(unittest.TestCase):
    """Nhãn hiển thị tách khỏi định danh máy, y hệt cặp lane_label/LANE_LABELS."""

    def test_label_for_each_mode(self):
        self.assertEqual(tdq_state.mode_label("main"), "inline implement")
        self.assertEqual(tdq_state.mode_label("subagent"),
                         "sub-agent implement")

    def test_label_is_display_layer_not_validator(self):
        # Mode lạ trả lại nguyên chuỗi, None trả rỗng — in ra xấu còn hơn nổ.
        self.assertEqual(tdq_state.mode_label("xyz"), "xyz")
        self.assertEqual(tdq_state.mode_label(None), "")

    def test_normalize_accepts_old_and_new_names(self):
        cases = {
            "main": "main", "inline": "main", "inline implement": "main",
            "inline-implement": "main", "  INLINE  ": "main",
            "subagent": "subagent", "sub-agent": "subagent",
            "sub agent": "subagent", "sub-agent implement": "subagent",
        }
        for raw, want in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(tdq_state.normalize_mode(raw), want)

    def test_codex_la_mode_thu_ba(self):
        """Mode `codex` phải là công dân hạng nhất: có trong VALID_MODES,
        có nhãn người đọc, và ba cách gõ đều về đúng mã máy."""
        self.assertIn("codex", tdq_state.VALID_MODES)
        self.assertEqual(tdq_state.MODE_LABELS["codex"], "codex implement")
        for raw in ("codex", "codex implement", "codex-implement",
                    "  CODEX IMPLEMENT  "):
            with self.subTest(raw=raw):
                self.assertEqual(tdq_state.normalize_mode(raw), "codex")

    def test_moi_mode_deu_co_nhan(self):
        """Thêm mode mà quên nhãn là lỗi im lặng ở cổng chọn mode."""
        for mode in tdq_state.VALID_MODES:
            with self.subTest(mode=mode):
                self.assertTrue(tdq_state.MODE_LABELS.get(mode))

    def test_normalize_rejects_junk(self):
        for raw in ("xyz", "", None, 5):
            with self.subTest(raw=raw):
                self.assertIsNone(tdq_state.normalize_mode(raw))


class ApproveFlowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = self.tmp.name
        self.addCleanup(self.tmp.cleanup)
        run(self.cwd, "init", "2026-08-13-0900-thu-mode", "full")
        spec_p = os.path.join(self.cwd, "docs", "tdq", "spec", "2026-08-13-0900-thu-mode.md")
        plan_p = os.path.join(self.cwd, "docs", "tdq", "plan", "2026-08-13-0900-thu-mode.md")
        os.makedirs(os.path.dirname(spec_p), exist_ok=True)
        os.makedirs(os.path.dirname(plan_p), exist_ok=True)
        with open(spec_p, "w", encoding="utf-8") as f:
            f.write("# SPEC\n\n## 1. Goal\nTest mode phase.\n")
        with open(plan_p, "w", encoding="utf-8") as f:
            f.write("# PLAN\n\n- [ ] **T1.1** demo — Test: `python3 -m unittest`\n")
        run(self.cwd, "set", "spec_file=docs/tdq/spec/2026-08-13-0900-thu-mode.md")
        run(self.cwd, "approve", "spec", "--by", "duyệt spec")
        run(self.cwd, "set", "plan_file=docs/tdq/plan/2026-08-13-0900-thu-mode.md")

    def test_approve_plan_without_mode_stops_at_mode_phase(self):
        rc, _ = run(self.cwd, "approve", "plan", "--by", "duyệt plan")
        self.assertEqual(rc, 0)
        state = read_state(self.cwd)
        self.assertTrue(state["plan_approved"])
        self.assertIsNone(state["implement_mode"])
        self.assertEqual(state["phase"], "mode")

    def test_answering_mode_gate_moves_to_implement(self):
        run(self.cwd, "approve", "plan", "--by", "duyệt plan")
        rc, _ = run(self.cwd, "approve", "plan", "--mode", "subagent", "--by", "subagent")
        self.assertEqual(rc, 0)
        state = read_state(self.cwd)
        self.assertEqual(state["implement_mode"], "subagent")
        self.assertEqual(state["phase"], "implement")

    def test_mode_said_inside_approval_skips_the_gate(self):
        rc, _ = run(self.cwd, "approve", "plan", "--mode", "main", "--by", "duyệt plan mode main")
        self.assertEqual(rc, 0)
        state = read_state(self.cwd)
        self.assertEqual(state["implement_mode"], "main")
        self.assertEqual(state["phase"], "implement")

    def test_new_mode_name_maps_to_machine_value(self):
        """User gõ nhãn mới ở cổng mode; state vẫn lưu định danh máy cũ."""
        run(self.cwd, "approve", "plan", "--by", "duyệt plan")
        rc, _ = run(self.cwd, "approve", "plan", "--mode", "inline", "--by", "inline")
        self.assertEqual(rc, 0)
        self.assertEqual(read_state(self.cwd)["implement_mode"], "main")

    def test_new_mode_name_as_positional_shortcut(self):
        rc, _ = run(self.cwd, "approve", "plan", "sub-agent", "--by", "sub-agent implement")
        self.assertEqual(rc, 0)
        self.assertEqual(read_state(self.cwd)["implement_mode"], "subagent")

    def test_junk_mode_still_rejected(self):
        # _fail in ra stderr, nên bắt riêng chứ không dùng helper run() (chỉ lấy stdout).
        proc = subprocess.run([sys.executable, STATE_CLI, "approve", "plan",
                               "--mode", "xyz", "--by", "xyz"],
                              capture_output=True, encoding="utf-8", text=True, timeout=30,
                              env=dict(os.environ, TDQ_PROJECT_DIR=self.cwd))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Invalid mode", proc.stderr)
        self.assertIsNone(read_state(self.cwd)["implement_mode"])

    def test_next_at_mode_phase_asks_for_mode(self):
        run(self.cwd, "approve", "plan", "--by", "duyệt plan")
        rc, out = run(self.cwd, "next")
        self.assertEqual(rc, 0)
        self.assertIn("phase mode", out)
        self.assertIn("mode", out.lower())

    def test_approve_plan_reads_declared_mode_and_allows_override(self):
        plan_rel = "docs/tdq/plan/2026-08-13-0900-thu-mode.md"
        plan_abs = os.path.join(self.cwd, plan_rel)
        os.makedirs(os.path.dirname(plan_abs), exist_ok=True)
        with open(plan_abs, "w", encoding="utf-8") as f:
            f.write("# PLAN\n\nMode thực thi: subagent — parallel tasks\n")
        run(self.cwd, "set", f"plan_file={plan_rel}")
        rc, _ = run(self.cwd, "approve", "plan", "--by", "duyệt plan")
        self.assertEqual(rc, 0)
        state = read_state(self.cwd)
        self.assertEqual(state["implement_mode"], "subagent")
        self.assertEqual(state["phase"], "implement")

        # Placeholder `<main|subagent>` must not auto-settle and still stops at mode phase
        with open(plan_abs, "w", encoding="utf-8") as f:
            f.write("# PLAN\n\nMode thực thi: <main|subagent> — choose later\n")
        run(self.cwd, "init", "2026-08-13-0900-thu-mode", "full")
        spec_p = os.path.join(self.cwd, "docs", "tdq", "spec", "2026-08-13-0900-thu-mode.md")
        plan_p = os.path.join(self.cwd, "docs", "tdq", "plan", "2026-08-13-0900-thu-mode.md")
        os.makedirs(os.path.dirname(spec_p), exist_ok=True)
        os.makedirs(os.path.dirname(plan_p), exist_ok=True)
        with open(spec_p, "w", encoding="utf-8") as f:
            f.write("# SPEC\n\n## 1. Goal\nTest mode phase.\n")
        with open(plan_p, "w", encoding="utf-8") as f:
            f.write("# PLAN\n\n- [ ] **T1.1** demo — Test: `python3 -m unittest`\n")
        run(self.cwd, "set", "spec_file=docs/tdq/spec/2026-08-13-0900-thu-mode.md")
        run(self.cwd, "approve", "spec", "--by", "duyệt spec")
        run(self.cwd, "set", "plan_file=docs/tdq/plan/2026-08-13-0900-thu-mode.md")
        run(self.cwd, "set", f"plan_file={plan_rel}")
        rc, _ = run(self.cwd, "approve", "plan", "--by", "duyệt plan")
        self.assertEqual(rc, 0)
        state_ph = read_state(self.cwd)
        self.assertIsNone(state_ph["implement_mode"])
        self.assertEqual(state_ph["phase"], "mode")

        # --mode overrides declared plan mode
        with open(plan_abs, "w", encoding="utf-8") as f:
            f.write("# PLAN\n\nMode thực thi: subagent — parallel tasks\n")
        run(self.cwd, "init", "2026-08-13-0900-thu-mode", "full")
        spec_p = os.path.join(self.cwd, "docs", "tdq", "spec", "2026-08-13-0900-thu-mode.md")
        plan_p = os.path.join(self.cwd, "docs", "tdq", "plan", "2026-08-13-0900-thu-mode.md")
        os.makedirs(os.path.dirname(spec_p), exist_ok=True)
        os.makedirs(os.path.dirname(plan_p), exist_ok=True)
        with open(spec_p, "w", encoding="utf-8") as f:
            f.write("# SPEC\n\n## 1. Goal\nTest mode phase.\n")
        with open(plan_p, "w", encoding="utf-8") as f:
            f.write("# PLAN\n\n- [ ] **T1.1** demo — Test: `python3 -m unittest`\n")
        run(self.cwd, "set", "spec_file=docs/tdq/spec/2026-08-13-0900-thu-mode.md")
        run(self.cwd, "approve", "spec", "--by", "duyệt spec")
        run(self.cwd, "set", "plan_file=docs/tdq/plan/2026-08-13-0900-thu-mode.md")
        run(self.cwd, "set", f"plan_file={plan_rel}")
        rc, _ = run(self.cwd, "approve", "plan", "--mode", "main", "--by", "main please")
        self.assertEqual(rc, 0)
        self.assertEqual(read_state(self.cwd)["implement_mode"], "main")
        self.assertEqual(read_state(self.cwd)["phase"], "implement")

    def test_approve_quick_settles_mode_from_plan(self):
        slug = "2026-08-13-0901-thu-quick"
        run(self.cwd, "init", slug, "quick")
        plan_abs = os.path.join(self.cwd, "docs", "tdq", "plan", f"{slug}.md")
        os.makedirs(os.path.dirname(plan_abs), exist_ok=True)
        with open(plan_abs, "w", encoding="utf-8") as f:
            f.write("# QUICK\n\nExecution mode: subagent — 2 workers\n")
        rc, _ = run(self.cwd, "approve", "quick", "--by", "go")
        self.assertEqual(rc, 0)
        state = read_state(self.cwd)
        self.assertEqual(state["implement_mode"], "subagent")
        self.assertEqual(state["phase"], "implement")


class SwarmTeamModeInferenceTest(unittest.TestCase):
    """T3.1 (§1c#M7): infer subagent ONLY on unambiguous Swarm/Team runtime context."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = self.tmp.name
        self.addCleanup(self.tmp.cleanup)
        self.slug = "2026-08-13-0910-infer-mode"
        self._run_py("init", self.slug, "full")
        spec_p = os.path.join(self.cwd, "docs", "tdq", "spec", f"{self.slug}.md")
        plan_p = os.path.join(self.cwd, "docs", "tdq", "plan", f"{self.slug}.md")
        os.makedirs(os.path.dirname(spec_p), exist_ok=True)
        os.makedirs(os.path.dirname(plan_p), exist_ok=True)
        with open(spec_p, "w", encoding="utf-8") as f:
            f.write("# SPEC\n\n## 1. Goal\nInfer mode cleanly.\n")
        with open(plan_p, "w", encoding="utf-8") as f:
            f.write(
                "# PLAN\n"
                "Mode thực thi: <main|subagent> — choose\n\n"  # i18n-allow
                "- [ ] **T1.1** demo — Test: `python3 -m unittest`\n"
            )
        self._run_py("set", f"spec_file=docs/tdq/spec/{self.slug}.md")
        self._run_py("approve", "spec", "--by", "ok")
        self._run_py("set", f"plan_file=docs/tdq/plan/{self.slug}.md")

    def _run_py(self, *args, extra_env=None):
        env = {**os.environ, "TDQ_PROJECT_DIR": self.cwd, "TDQ_RUST_CLI": "0", "TDQ_LOG": "0"}
        if extra_env:
            env.update(extra_env)
        proc = subprocess.run(
            [sys.executable, "-B", STATE_CLI, *args],
            capture_output=True,
            encoding="utf-8",
            text=True,
            timeout=30,
            env=env,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()

    def test_unrelated_or_closed_team_artifacts_preserve_phase_mode(self):
        team_dir = os.path.join(self.cwd, "docs", "tdq", "team")
        os.makedirs(team_dir, exist_ok=True)
        with open(os.path.join(team_dir, "2026-08-01-0000-other.json"), "w", encoding="utf-8") as f:
            json.dump({"slug": "2026-08-01-0000-other", "swarm": True, "tasks": {"T1": {"quyet_dinh": "giao"}}}, f)
        with open(os.path.join(team_dir, f"{self.slug}.json"), "w", encoding="utf-8") as f:
            json.dump({"slug": self.slug, "tasks": {"T1.1": {"quyet_dinh": "tu_lam"}}}, f)
        with open(os.path.join(self.cwd, "docs", "tdq", "worktrees.json"), "w", encoding="utf-8") as f:
            json.dump({"schema_version": 1, "dong": [
                {"slug": self.slug, "ma_task": "T1.1", "trang_thai": "dong"},
                {"slug": "2026-08-01-0000-other", "ma_task": "T1", "trang_thai": "mo"},
            ]}, f)
        rc, _, err = self._run_py("approve", "plan", "--by", "go")
        self.assertEqual(rc, 0, err)
        st = read_state(self.cwd)
        self.assertEqual(st["phase"], "mode")
        self.assertIsNone(st["implement_mode"])

    def test_active_team_dispatched_task_infers_subagent_and_override_wins(self):
        team_dir = os.path.join(self.cwd, "docs", "tdq", "team")
        os.makedirs(team_dir, exist_ok=True)
        with open(os.path.join(team_dir, f"{self.slug}.json"), "w", encoding="utf-8") as f:
            json.dump({"slug": self.slug, "tasks": {"T1.1": {"quyet_dinh": "giao", "workspace": "branch"}}}, f)
        rc, _, err = self._run_py("approve", "plan", "--by", "go")
        self.assertEqual(rc, 0, err)
        st = read_state(self.cwd)
        self.assertEqual(st["implement_mode"], "subagent")
        self.assertEqual(st["phase"], "implement")

        # Explicit --mode main overrides inferred team context on fresh approval
        self.setUp()
        os.makedirs(team_dir, exist_ok=True)
        with open(os.path.join(team_dir, f"{self.slug}.json"), "w", encoding="utf-8") as f:
            json.dump({"slug": self.slug, "swarm": True, "tasks": {}}, f)
        rc_ovr, _, err_ovr = self._run_py("approve", "plan", "--mode", "main", "--by", "main only")
        self.assertEqual(rc_ovr, 0, err_ovr)
        st_ovr = read_state(self.cwd)
        self.assertEqual(st_ovr["implement_mode"], "main")
        self.assertEqual(st_ovr["phase"], "implement")

    def test_open_worktree_slot_and_active_swarm_board_infer_subagent(self):
        with open(os.path.join(self.cwd, "docs", "tdq", "worktrees.json"), "w", encoding="utf-8") as f:
            json.dump({"schema_version": 1, "dong": [{"slug": self.slug, "ma_task": "T1.1", "trang_thai": "mo"}]}, f)
        rc_wt, _, err_wt = self._run_py("approve", "plan", "--by", "go wt")
        self.assertEqual(rc_wt, 0, err_wt)
        self.assertEqual(read_state(self.cwd)["implement_mode"], "subagent")
        self.assertEqual(read_state(self.cwd)["phase"], "implement")

        # Session-scoped .system_generated/swarm/plan.json via turn-meta + ANTIGRAVITY_GEMINI_DIR
        self.setUp()
        gem_dir = os.path.join(self.cwd, "_fake_gem")
        sid = "conv-swarm-1"
        rt_dir = os.path.join(self.cwd, "docs", "tdq", ".tdq-runtime")
        os.makedirs(rt_dir, exist_ok=True)
        with open(os.path.join(rt_dir, f"turn-meta-{sid}.json"), "w", encoding="utf-8") as f:
            json.dump({"analyze_request_slug": self.slug, "analyze_chat_turns": 1}, f)
        swarm_plan = os.path.join(gem_dir, "antigravity", "brain", sid, ".system_generated", "swarm", "plan.json")
        os.makedirs(os.path.dirname(swarm_plan), exist_ok=True)
        with open(swarm_plan, "w", encoding="utf-8") as f:
            json.dump({"goal": {"title": "Run swarm"}, "status": "done"}, f)
        # Closed swarm status=done must NOT infer subagent
        rc_done, _, err_done = self._run_py("approve", "plan", "--by", "go", extra_env={"ANTIGRAVITY_GEMINI_DIR": gem_dir})
        self.assertEqual(rc_done, 0, err_done)
        self.assertEqual(read_state(self.cwd)["phase"], "mode")
        self.assertIsNone(read_state(self.cwd)["implement_mode"])

        # Active swarm board infers subagent and moves to implement
        self.setUp()
        gem_dir2 = os.path.join(self.cwd, "_fake_gem")
        rt_dir2 = os.path.join(self.cwd, "docs", "tdq", ".tdq-runtime")
        os.makedirs(rt_dir2, exist_ok=True)
        with open(os.path.join(rt_dir2, f"turn-meta-{sid}.json"), "w", encoding="utf-8") as f:
            json.dump({"analyze_request_slug": self.slug, "analyze_chat_turns": 1}, f)
        swarm_plan2 = os.path.join(gem_dir2, "antigravity", "brain", sid, ".system_generated", "swarm", "plan.json")
        os.makedirs(os.path.dirname(swarm_plan2), exist_ok=True)
        with open(swarm_plan2, "w", encoding="utf-8") as f:
            json.dump({"goal": {"title": "Run swarm"}, "tasks": {"w1": "code"}}, f)
        rc_sw, _, err_sw = self._run_py("approve", "plan", "--by", "go", extra_env={"ANTIGRAVITY_GEMINI_DIR": gem_dir2})
        self.assertEqual(rc_sw, 0, err_sw)
        self.assertEqual(read_state(self.cwd)["implement_mode"], "subagent")
        self.assertEqual(read_state(self.cwd)["phase"], "implement")


if __name__ == "__main__":
    unittest.main()
