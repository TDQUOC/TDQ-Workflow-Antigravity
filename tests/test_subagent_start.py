"""T3.3 (2026-09-17) — kênh sub-agent: bơm thân luật gọn vào đầu hội thoại trợ lý.

Kênh này là LỜI NHẮC, không phải hàng rào: issue #23885 đo được `additionalContext` của
sub-agent bị prune, non-compliance 40–60%. Nên test khoá hai chuyện khác nhau:
1. Có bơm thật (đúng nội dung, đúng mức `muc_gat`, đúng một dòng log).
2. Không bao giờ CHẶN: payload thiếu khoá, state hỏng, không có request nào mở → in rỗng
   và **thoát mã 0**.
"""
import json
import os
import tempfile
import unittest

from helper import run_hook, write_state

MOC = "[TDQ:GON]"


class TestKenhSubagent(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cwd = self._tmp.name
        self.addCleanup(self._tmp.cleanup)

    def state(self, **thay):
        write_state(self.cwd, active_request="2026-09-16-2234-cong-sinh-ponytail-tdq",
                    lane="full", phase="implement", spec_approved=True, plan_approved=True,
                    implement_mode="subagent", spec_file="docs/tdq/spec/x.md",
                    plan_file="docs/tdq/plan/x.md", **thay)

    def chay(self, session="sa1", **payload):
        goi = {"hook_event_name": "SubagentStart", "cwd": self.cwd,
               "session_id": session, "agent_type": "tdq-implementer"}
        goi.update(payload)
        return run_hook("subagent_start.py", goi)

    def test_bom_than_luat(self):
        self.state()
        rc, out, _err = self.chay()
        self.assertEqual(rc, 0)
        self.assertIn(MOC, out)
        # Nội dung thật của thân luật, không phải một câu tóm tắt
        self.assertIn("| 1 |", out)

    def test_muc_off_thi_im_lang_nhung_van_thoat_0(self):
        self.state(muc_gat="off")
        rc, out, _err = self.chay()
        self.assertEqual(rc, 0)
        self.assertNotIn(MOC, out)

    def test_lite_ngan_hon_full_ngan_hon_ultra(self):
        dai = {}
        for muc in ("lite", "full", "ultra"):
            self.state(muc_gat=muc)
            _rc, out, _err = self.chay(session=f"sa-{muc}")
            dai[muc] = len(out)
        self.assertLess(dai["lite"], dai["full"])
        self.assertLess(dai["full"], dai["ultra"])

    def test_payload_thieu_khoa_van_thoat_0(self):
        """Fail-open: thiếu khoá nào cũng không được chặn lượt của trợ lý."""
        self.state()
        for scenario, goi in (("empty", {}), ("cwd-only", {"cwd": self.cwd}),
                              ("session-only", {"session_id": "x"}),
                              ("null-values", {"cwd": None, "session_id": None})):
            with self.subTest(scenario=scenario):
                rc, _out, _err = run_hook("subagent_start.py", goi)
                self.assertEqual(rc, 0)

    def test_khong_co_request_mo_van_thoat_0(self):
        rc, _out, _err = self.chay(session="sa-rong")
        self.assertEqual(rc, 0)

    def test_state_hong_van_thoat_0(self):
        os.makedirs(os.path.join(self.cwd, "docs", "tdq"), exist_ok=True)
        with open(os.path.join(self.cwd, "docs", "tdq", "state.json"), "w",
                  encoding="utf-8") as f:
            f.write("{khong phai json")
        rc, _out, _err = self.chay(session="sa-hong")
        self.assertEqual(rc, 0)

    def test_ghi_dung_mot_dong_log(self):
        self.state()
        self.chay()
        with open(os.path.join(self.cwd, "docs", "tdq", ".tdq-turn.jsonl"),
                  encoding="utf-8") as f:
            rows = [json.loads(l) for l in f if l.strip()]
        gon = [r for r in rows if r.get("code") == "TDQ:GON"]
        self.assertEqual(len(gon), 1, f"kênh sub-agent phải ghi đúng một dòng log: {rows}")
        self.assertEqual(gon[0].get("event"), "SubagentStart")

    def test_noi_ro_la_loi_nhac_khong_phai_hang_rao(self):
        """Docstring phải nói thẳng giới hạn của kênh, để người sau không tin nó là cổng."""
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "hooks", "scripts", "subagent_start.py")
        with open(path, encoding="utf-8") as f:
            doc = f.read().split('"""')[1].lower()
        self.assertIn("reminder", doc)
        self.assertIn("not a fence", doc)
        self.assertIn("23885", doc)


class TestKhaiTrongHooksJson(unittest.TestCase):
    """`hooks.json` phải khai kênh mới: 6 mục trên 5 sự kiện."""

    def setUp(self):
        goc = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(goc, "hooks", "hooks.json"), encoding="utf-8") as f:
            self.cfg = json.load(f)["hooks"]

    def test_co_su_kien_subagent_start(self):
        self.assertIn("SubagentStart", self.cfg)

    def test_dung_12_muc_tren_6_su_kien(self):
        """2026-10-02: 6 → 7 mục (matcher `Read` cho cổng nhắc đọc lại).
        2026-10-03: 7 → 10 mục, 5 → 6 sự kiện — cổng tìm kiếm: `search_gate` trên `PreToolUse`
        `Bash|Grep`, và `search_observe` ở hai chỗ: `PostToolUse` (ghi lần gọi tầng khái niệm SAU
        khi tool chạy thật) và `UserPromptSubmit` (ghi token định danh của prompt).
        2026-10-03 (yêu cầu 0732): 10 → 11 mục — `ask_gate` trên `PreToolUse` `AskUserQuestion`,
        chỉ nhắc `[TDQ:ASK]` khi hỏi user giữa implement/qc.
        2026-10-07 (0.58.0): 11 → 12 mục — `search_observe` thêm trên `PreToolUse` `mcp__lsp__.*`,
        để lời gọi LSP lỗi ("chưa khởi động", không tới PostToolUse) vẫn được tính là đã hỏi.
        2026-10-08 (0.59.0): 12 → 13 mục — `lsp_gate` trên `PreToolUse` `mcp__lsp__start_lsp`,
        CHẶN `start_lsp` thiếu `language_id` hoặc sai cặp (gốc, ngôn ngữ).
        2026-10-26: 13 → 14 mục, 6 → 7 sự kiện — `search_observe` thêm trên `PostToolUseFailure`
        để ghi nhận telemetry lỗi/timeout cho các lệnh `mcp__lsp__.*`.
        2026-11-20: 14 → 17 mục, 7 → 8 sự kiện — thêm `SubagentStop` (`subagent_stop.py`) cùng
        `PreToolUse`/`PostToolUse` `Task|Agent|invoke_subagent|swarm` cho role tracking.
        2026-11-28: 17 → 16 mục, 8 sự kiện — gộp `PreToolUse` `mcp__.*` (`lsp_gate.py` +
        `search_observe.py`) qua `tdq_claude_hook_launcher.mjs` (`--host claude` + fallback Python)."""
        self.assertEqual(len(self.cfg), 8, sorted(self.cfg))
        muc = sum(len(nhom["hooks"]) for ds in self.cfg.values() for nhom in ds)
        self.assertEqual(muc, 16, self.cfg)

    def test_tro_dung_file(self):
        cmd = self.cfg["SubagentStart"][0]["hooks"][0]["command"]
        self.assertIn("subagent_start.py", cmd)
        self.assertIn("${CLAUDE_PLUGIN_ROOT}", cmd)


class TestAutoClarityAgents(unittest.TestCase):
    """All 8 agents/tdq-*.md and plugin patches carry Auto-Clarity + Compact Handoff."""

    def test_six_agents_have_auto_clarity_and_compact_handoff(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        agent_dir = os.path.join(root, "agents")
        files = sorted(f for f in os.listdir(agent_dir) if f.startswith("tdq-") and f.endswith(".md"))
        self.assertEqual(len(files), 8, files)
        for name in files:
            with open(os.path.join(agent_dir, name), encoding="utf-8") as fh:
                text = fh.read()
            self.assertIn("Auto-Clarity", text, f"{name} missing Auto-Clarity")
            self.assertIn("path:line", text, f"{name} missing Compact Handoff path:line")
            self.assertIn("symbol", text, f"{name} missing Compact Handoff symbol")


if __name__ == "__main__":
    unittest.main()
