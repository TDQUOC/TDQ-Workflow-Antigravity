"""prompt_context.py — nhắc [TDQ:INTAKE] khi KHÔNG có request mở (spec 2026-08-02).

Định nghĩa đóng: request mở = có active_request VÀ phase != idle.
4 case: (a) state None → chỉ INTAKE; (b) thiếu active_request → chỉ INTAKE;
(c) phase idle còn active_request → NEXT + INTAKE, INTAKE nguyên vẹn, tổng ≤ MAX_CHARS;
(d) phase spec (request mở) → KHÔNG có INTAKE.
"""
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest

_DIR = os.path.dirname(os.path.abspath(__file__))
if _DIR not in sys.path:
    sys.path.insert(0, _DIR)
from helper import run_hook, write_state, tdq_state

MAX_CHARS = 240
INTAKE = "[TDQ:INTAKE]"

# 2026-09-17 (T3.2): nạp module để đo dedupe ở mức hàm — hook chạy ra tiến trình riêng nên
# không đo được "hai lần trong CÙNG một lượt" qua đường hook.
HOOKS = os.path.normpath(os.path.join(tdq_state.__file__, "..", "..", "hooks", "scripts"))
if HOOKS not in sys.path:
    sys.path.insert(0, HOOKS)
_spec = importlib.util.spec_from_file_location(
    "pc_for_test", os.path.join(HOOKS, "prompt_context.py"))
pc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pc)


def _run(cwd, prompt="câu hỏi bất kỳ"):
    rc, out, err = run_hook("prompt_context.py", {
        "hook_event_name": "UserPromptSubmit", "cwd": cwd,
        "session_id": "s1", "prompt": prompt})
    return rc, out


class TestIntakeReminder(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cwd = self._tmp.name
        self.addCleanup(self._tmp.cleanup)

    def _intake_line(self, out):
        lines = [l for l in out.splitlines() if l.startswith(INTAKE)]
        self.assertEqual(len(lines), 1, out)
        return lines[0]

    def test_a_no_state_prints_only_intake(self):
        rc, out = _run(self.cwd)
        self.assertEqual(rc, 0)
        line = self._intake_line(out)
        self.assertNotIn("[TDQ:NEXT]", out)
        self.assertLessEqual(len(line), 160, line)
        self.assertNotIn("…", line)
        self.assertIn("tdq-workflow:tdq-intake", line)

    def test_b_state_without_active_request_prints_only_intake(self):
        write_state(self.cwd, active_request=None, lane="full", phase="idle")
        rc, out = _run(self.cwd)
        self.assertEqual(rc, 0)
        self._intake_line(out)
        self.assertNotIn("[TDQ:NEXT]", out)

    def test_c_idle_with_active_request_prints_next_and_intake(self):
        write_state(self.cwd, active_request="2026-08-02-0900-demo", lane="full", phase="idle")
        rc, out = _run(self.cwd)
        self.assertEqual(rc, 0)
        self.assertIn("[TDQ:NEXT]", out)
        line = self._intake_line(out)
        # INTAKE phải nguyên vẹn (không bị _truncate cắt) và tổng ≤ trần
        self.assertNotIn("…", line)
        self.assertLessEqual(len(line), 160, line)
        self.assertLessEqual(len(out), MAX_CHARS, out)

    def test_d_open_request_has_no_intake(self):
        write_state(self.cwd, active_request="2026-08-02-0900-demo", lane="full",
                    phase="spec", spec_file="docs/tdq/spec/x.md")
        rc, out = _run(self.cwd)
        self.assertEqual(rc, 0)
        self.assertNotIn(INTAKE, out)
        self.assertIn("[TDQ:NEXT]", out)


class TestIntakeDirectReminder(unittest.TestCase):
    """T1.1 (2026-10-14): Kiểm tra nhận diện `_tdq_direct` và phát dòng nhắc direct."""

    DONG_DIRECT = (
        "[TDQ:INTAKE] Yêu cầu chứa '_tdq_direct' → chạy chế độ direct: "
        "tự động phân tích & tìm kiếm, lập mini-plan và chỉ dừng ở 1 cổng duyệt "
        "mini-plan (không hỏi chọn pipeline, không phỏng vấn)."
    )
    DONG_DIRECT_LEN = len(DONG_DIRECT)

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cwd = self._tmp.name
        self.addCleanup(self._tmp.cleanup)

    def _chay(self, prompt, session="s1"):
        rc, out, _err = run_hook("prompt_context.py", {
            "hook_event_name": "UserPromptSubmit", "cwd": self.cwd,
            "session_id": session, "prompt": prompt})
        return rc, out

    def _intake_line(self, out):
        lines = [l for l in out.splitlines() if l.startswith(INTAKE)]
        self.assertEqual(len(lines), 1, out)
        return lines[0]

    def test_dong_direct_len(self):
        """DoD Q2: Dòng nhắc direct ≤ 240 ký tự."""
        self.assertLessEqual(self.DONG_DIRECT_LEN, 240)
        self.assertLessEqual(len(self.DONG_DIRECT), 240)

    def test_prompt_direct_state_none(self):
        """Prompt có _tdq_direct khi state None -> phát dòng nhắc direct."""
        rc, out = self._chay("_tdq_direct")
        self.assertEqual(rc, 0)
        line = self._intake_line(out)
        self.assertEqual(line, self.DONG_DIRECT)
        self.assertNotIn("…", line)
        self.assertLessEqual(len(line), MAX_CHARS)

    def test_prompt_direct_case_insensitive(self):
        """Prompt có _TDQ_DIRECT hoa thường các kiểu -> phát dòng nhắc direct."""
        prompts = ("_TDQ_DIRECT", "_tdq_direct", "_Tdq_Direct",
                   "làm _tdq_direct giúp tôi", "yêu cầu này cần _TDQ_DIRECT nhé")
        for idx, p in enumerate(prompts):
            with self.subTest(prompt=p):
                rc, out = self._chay(p, session=f"s-case-{idx}")
                self.assertEqual(rc, 0)
                line = self._intake_line(out)
                self.assertEqual(line, self.DONG_DIRECT)

    def test_prompt_direct_without_active_request(self):
        """State không có active_request và prompt có _tdq_direct -> phát dòng nhắc direct."""
        write_state(self.cwd, active_request=None, lane="full", phase="idle")
        rc, out = self._chay("tính năng X _tdq_direct")
        self.assertEqual(rc, 0)
        line = self._intake_line(out)
        self.assertEqual(line, self.DONG_DIRECT)

    def test_prompt_direct_phase_idle(self):
        """State có phase idle và prompt có _tdq_direct -> phát dòng nhắc direct và NEXT."""
        write_state(self.cwd, active_request="2026-08-02-0900-demo", lane="full", phase="idle")
        rc, out = self._chay("_TDQ_DIRECT làm tiếp task")
        self.assertEqual(rc, 0)
        self.assertIn("[TDQ:NEXT]", out)
        line = self._intake_line(out)
        self.assertEqual(line, self.DONG_DIRECT)
        self.assertNotIn("…", line)
        self.assertLessEqual(len(line), MAX_CHARS)

    def test_prompt_binh_thuong_khong_phat_direct(self):
        """Prompt bình thường không chứa _tdq_direct -> nhận dòng INTAKE tiêu chuẩn cũ."""
        rc, out = self._chay("làm tính năng mới")
        self.assertEqual(rc, 0)
        line = self._intake_line(out)
        self.assertIn("No request is open", line)
        self.assertNotIn("chế độ direct", line)

    def test_prompt_co_active_request_phase_not_idle_khong_phat_intake(self):
        """Khi có active_request và phase != idle -> không phát dòng [TDQ:INTAKE] nào."""
        write_state(self.cwd, active_request="2026-08-02-0900-demo", lane="full",
                    phase="spec", spec_file="docs/tdq/spec/x.md")
        rc, out = self._chay("chạy _tdq_direct")
        self.assertEqual(rc, 0)
        self.assertNotIn(INTAKE, out)
        self.assertIn("[TDQ:NEXT]", out)

    def test_regex_direct_boundary_cases(self):
        r"""Kiểm tra các trường hợp biên của regex r'(?:^|\s|[^\w])_tdq_direct(?:\s|[^\w]|$)'."""
        khop = [
            "_tdq_direct",
            "_TDQ_DIRECT",
            "[_tdq_direct]",
            "(_tdq_direct)",
            "tính năng: _tdq_direct.",
            "prompt với `_tdq_direct`",
        ]
        for idx, p in enumerate(khop):
            with self.subTest(prompt=p, should_match=True):
                rc, out = self._chay(p, session=f"s-match-{idx}")
                self.assertEqual(rc, 0)
                line = self._intake_line(out)
                self.assertEqual(line, self.DONG_DIRECT)

        khong_khop = [
            "my_tdq_direct",
            "_tdq_direction",
            "not_tdq_direct_really",
        ]
        for idx, p in enumerate(khong_khop):
            with self.subTest(prompt=p, should_match=False):
                rc, out = self._chay(p, session=f"s-nomatch-{idx}")
                self.assertEqual(rc, 0)
                line = self._intake_line(out)
                self.assertIn("No request is open", line)
                self.assertNotIn("chế độ direct", line)


class TestNhacGonKenhLuot(unittest.TestCase):
    """T3.2 (2026-09-17): kênh lượt chỉ NHẮC luật gọn, chỉ ở phase `implement`.

    Kênh này KHÔNG đọc `chung.md` — `UserPromptSubmit` chia một ngân sách 30s với mọi
    hook khác trên cùng sự kiện, nên thân luật thuộc về `SessionStart`/`SubagentStart`.
    Trần 3 dòng / 240 ký tự của spec §2.7 giữ NGUYÊN SỐ, chỉ đo trên khối đứng trước
    mốc `[TDQ:GON]`; dòng nhắc có trần riêng 3 dòng / 200 ký tự (cùng cách đặt lại chỗ
    đo như T3.1).
    """

    MOC = "[TDQ:GON]"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cwd = self._tmp.name
        self.addCleanup(self._tmp.cleanup)

    def state(self, phase="implement", **thay):
        write_state(self.cwd, active_request="2026-09-16-2234-cong-sinh-ponytail-tdq",
                    lane="full", phase=phase, spec_approved=True, plan_approved=True,
                    implement_mode="subagent", spec_file="docs/tdq/spec/x.md",
                    plan_file="docs/tdq/plan/x.md", **thay)

    def chay(self, session="g1"):
        rc, out, _err = run_hook("prompt_context.py", {
            "hook_event_name": "UserPromptSubmit", "cwd": self.cwd,
            "session_id": session, "prompt": "làm tiếp task sau giúp tôi"})
        self.assertEqual(rc, 0)
        return out

    def dong_gon(self, out):
        dong = [l for l in out.splitlines() if l.startswith(self.MOC)]
        self.assertEqual(len(dong), 1, out)
        return dong[0]

    def test_phase_implement_thi_nhac(self):
        self.state()
        out = self.chay()
        self.assertIn("[TDQ:NEXT]", out)
        self.dong_gon(out)

    def test_phase_khac_thi_khong_nhac(self):
        for phase in ("analyze", "spec", "plan", "qc", "report"):
            with self.subTest(phase=phase):
                self.state(phase=phase)
                out = self.chay(session=f"g-{phase}")
                self.assertNotIn(self.MOC, out)
                self.assertIn("[TDQ:NEXT]", out)

    def test_muc_off_thi_khong_nhac(self):
        self.state(muc_gat="off")
        out = self.chay()
        self.assertNotIn(self.MOC, out)

    def test_dong_nhac_trong_tran_rieng(self):
        self.state()
        dong = self.dong_gon(self.chay())
        self.assertLessEqual(len(dong.splitlines()), 3)
        self.assertLessEqual(len(dong), 200, dong)

    def test_khoi_dau_van_trong_tran_cu(self):
        self.state()
        dau = self.chay().split(self.MOC, 1)[0].rstrip()
        self.assertLessEqual(len(dau.splitlines()), 3)
        self.assertLessEqual(len(dau), MAX_CHARS, dau)

    def test_khong_doc_than_luat(self):
        """Dòng nhắc là con trỏ, không phải thân luật: cấm bê bậc thang vào đây."""
        self.state()
        dong = self.dong_gon(self.chay())
        self.assertNotIn("| 1 |", dong)
        self.assertNotIn("### ", dong)

    def test_ghi_dung_mot_dong_log(self):
        self.state()
        self.chay()
        with open(os.path.join(self.cwd, "docs", "tdq", ".tdq-turn.jsonl"),
                  encoding="utf-8") as f:
            rows = [json.loads(l) for l in f if l.strip()]
        gon = [r for r in rows if r.get("code") == "TDQ:GON"]
        self.assertEqual(len(gon), 1, f"kênh lượt phải ghi đúng một dòng log: {rows}")
        self.assertEqual(gon[0].get("event"), "UserPromptSubmit")

    def test_goi_hai_lan_trong_MOT_luot_thi_nhac_mot_lan(self):
        """Bug #10871 chạy hook plugin hai lần với hai PID — dedupe dùng lại
        `already_reminded`, không viết cơ chế thứ hai.

        Đo ở mức HÀM chứ không mức hook, vì `main()` mở đầu bằng `turn_log_clear`: hai
        lần chạy hook là hai LƯỢT khác nhau, mỗi lượt được nhắc lại là đúng. Cái cần
        khoá là trong CÙNG một lượt thì chỉ nhắc một lần.
        """
        self.state()
        payload = {"hook_event_name": "UserPromptSubmit", "cwd": self.cwd,
                   "session_id": "g-dedupe", "prompt": "làm tiếp"}
        state = tdq_state.load(self.cwd)
        lan1 = io.StringIO()
        with contextlib.redirect_stdout(lan1):
            pc._nhac_gon(self.cwd, state, payload, "g-dedupe")
        lan2 = io.StringIO()
        with contextlib.redirect_stdout(lan2):
            pc._nhac_gon(self.cwd, state, payload, "g-dedupe")
        self.assertIn(self.MOC, lan1.getvalue())
        self.assertEqual(lan2.getvalue(), "")


class TestSignalWritten(unittest.TestCase):
    """T1.1-T1.4 (2026-08-04-0900-approval-gate-bug): looks_like_approval() phải lưu
    lại kết quả vào sổ turn (kind="signal") để bash_gate.py đối chiếu sau."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cwd = self._tmp.name
        self.addCleanup(self._tmp.cleanup)

    def _signal_rows(self, session):
        rows = tdq_state.turn_log_read(self.cwd, session=session)
        return [r for r in rows if r.get("kind") == "signal"]

    def test_signal_written_matched_and_unmatched(self):
        write_state(self.cwd, active_request="2026-08-04-0900-x", lane="full",
                    phase="spec", spec_file="docs/tdq/spec/x.md")
        _run(self.cwd, "duyệt spec")
        rows = self._signal_rows("s1")
        self.assertEqual(len(rows), 1, rows)
        row = rows[0]
        self.assertEqual(row.get("event"), "approve_pending")
        self.assertEqual(row.get("target"), "spec")
        self.assertTrue(row.get("matched"))

        _run(self.cwd, "tôi góp ý thêm chỗ này")
        rows2 = self._signal_rows("s1")
        self.assertEqual(len(rows2), 1, rows2)
        self.assertFalse(rows2[0].get("matched"))

    def test_signal_mode_conflict(self):
        write_state(self.cwd, active_request="2026-08-04-0900-x", lane="full",
                    phase="plan", spec_file="docs/tdq/spec/x.md", spec_approved=True,
                    plan_file="docs/tdq/plan/x.md")
        write_file_plan_mode(self.cwd, "docs/tdq/plan/x.md", "subagent")
        _run(self.cwd, "duyệt plan mode main")
        rows = self._signal_rows("s1")
        self.assertTrue(rows)
        row = rows[-1]
        self.assertEqual(row.get("target"), "plan")
        self.assertTrue(row.get("matched"))
        self.assertTrue(row.get("mode_conflict"))


class TestModeNaming(unittest.TestCase):
    """Cổng mode nói bằng nhãn người đọc, nhưng vẫn nhận tên máy cũ."""

    def setUp(self):
        import importlib.util
        import os
        import sys
        hooks = os.path.join(tdq_state.__file__, "..", "..", "hooks", "scripts")
        hooks = os.path.normpath(hooks)
        if hooks not in sys.path:
            sys.path.insert(0, hooks)
        self.common = importlib.import_module("_common")
        spec = importlib.util.spec_from_file_location(
            "pc_under_test", os.path.join(hooks, "prompt_context.py"))
        self.pc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.pc)

    def test_hint_uses_reader_labels(self):
        hint = self.common.approve_hint("mode", "main")
        self.assertIn("inline", hint)
        self.assertIn("sub-agent", hint)
        # Nhãn của mode ĐỀ XUẤT phải là chữ người đọc, không phải định danh máy.
        self.assertIn(tdq_state.mode_label("main"), hint)

    def test_hint_stays_short_enough_to_survive_truncation(self):
        self.assertLessEqual(len(self.common.approve_hint("mode", "subagent")), 240)

    def test_answer_accepts_old_and_new_names(self):
        for said in ("main", "subagent", "inline", "inline implement", "sub-agent",
                     "chọn sub-agent implement"):
            with self.subTest(said=said):
                self.assertTrue(self.pc.looks_like_approval(said, "mode"), said)

    def test_answer_accepts_option_letters(self):
        """Khuôn cổng mode bảo user nhắn "A"/"B" — hook phải nhận đúng thứ nó mời gõ."""
        for said in ("A", "b", " A ", "chọn A", "B nhé"):
            with self.subTest(said=said):
                self.assertTrue(self.pc.looks_like_approval(said, "mode"), said)

    def test_letter_a_means_plan_mode_and_b_the_other(self):
        self.assertEqual(self.pc.mode_from_answer("A", "subagent"), "subagent")
        self.assertEqual(self.pc.mode_from_answer("B", "subagent"), "main")
        self.assertEqual(self.pc.mode_from_answer("B", "main"), "subagent")
        # Tên mode gõ thẳng vẫn thắng chữ cái.
        self.assertEqual(self.pc.mode_from_answer("inline implement", "subagent"), "main")

    def test_answer_rejects_noise(self):
        for said in ("để tôi xem lại đã", "mainline branch nào?", "inlineable",
                     "Ai làm cũng được", "bạn quyết đi"):
            with self.subTest(said=said):
                self.assertFalse(self.pc.looks_like_approval(said, "mode"), said)


class TestChuCaiTheoDanhSachMode(unittest.TestCase):
    """Chữ cái ở cổng mode map theo ĐÚNG danh sách đã in ra, không theo phép lật nhị phân.

    Phép cũ `"subagent" if x == "main" else "main"` chỉ đúng khi đời chỉ có hai mode:
    thêm mode thứ ba thì "B" vẫn trả về mode thứ hai và "C" thì vô nghĩa — user chọn
    một đằng, state ghi một nẻo. Nên bất biến là: thứ tự option = mode plan đề xuất
    đứng A, phần còn lại giữ nguyên thứ tự của danh sách `modes --json`.
    """

    setUp = TestModeNaming.setUp

    BA = ["main", "subagent", "codex"]
    HAI = ["main", "subagent"]

    def test_ba_lua_chon_map_dung(self):
        for letter, want in (("a", "main"), ("b", "subagent"), ("c", "codex")):
            with self.subTest(letter=letter):
                self.assertEqual(
                    self.pc.mode_from_answer(letter, "main", self.BA), want)

    def test_mode_plan_de_xuat_luon_dung_o_A(self):
        got = [self.pc.mode_from_answer(c, "subagent", self.BA) for c in "abc"]
        self.assertEqual(got, ["subagent", "main", "codex"])

    def test_hai_lua_chon_thi_chu_cai_thu_ba_vo_nghia(self):
        self.assertEqual(self.pc.mode_from_answer("a", "main", self.HAI), "main")
        self.assertEqual(self.pc.mode_from_answer("b", "main", self.HAI), "subagent")
        self.assertIsNone(self.pc.mode_from_answer("c", "main", self.HAI))

    def test_chu_cai_ngoai_danh_sach_tra_none(self):
        for letter in ("d", "c"):
            with self.subTest(letter=letter):
                self.assertIsNone(self.pc.mode_from_answer(letter, "main", self.HAI))

    def test_go_thang_ten_codex_van_thang_chu_cai(self):
        for said in ("codex", "codex implement", "chọn codex-implement"):
            with self.subTest(said=said):
                self.assertEqual(
                    self.pc.mode_from_answer(said, "main", self.BA), "codex")

    def test_cong_mode_chi_nhan_chu_cai_co_trong_danh_sach(self):
        self.assertTrue(self.pc.looks_like_approval("C", "mode", self.BA))
        self.assertFalse(self.pc.looks_like_approval("C", "mode", self.HAI))
        self.assertTrue(self.pc.looks_like_approval("codex", "mode", self.HAI))

    def test_khong_con_phep_lat_nhi_phan_trong_nguon(self):
        """Xoá hẳn khỏi nguồn, không chỉ đi vòng qua nó."""
        with open(self.pc.__file__, encoding="utf-8") as f:
            nguon = f.read()
        self.assertFalse('"subagent" if' in nguon or "'subagent' if" in nguon,
                         "phép lật nhị phân vẫn còn trong prompt_context.py")


class TestMultilingualGates(unittest.TestCase):
    """Cả 4 cổng nhận 3 dạng trả lời: câu tiếng Việt · câu tiếng Anh · chữ cái đứng riêng."""

    setUp = TestModeNaming.setUp

    def test_letter_a_approves_at_every_gate(self):
        for gate in ("spec", "plan", "quick"):
            for said in ("A", "a", " A ", "chọn A", "choose a", "A."):
                with self.subTest(gate=gate, said=said):
                    self.assertTrue(self.pc.looks_like_approval(said, gate), (gate, said))

    def test_other_letters_are_not_an_approval(self):
        """Ở 3 cổng duyệt, đề xuất luôn nằm ở A — b/c/d trả lời câu khác, cấm suy diễn."""
        for gate in ("spec", "plan", "quick"):
            for said in ("B", "c", "chọn D"):
                with self.subTest(gate=gate, said=said):
                    self.assertFalse(self.pc.looks_like_approval(said, gate), (gate, said))

    def test_letter_lookalike_still_rejected(self):
        for said in ("Ai làm cũng được", "a hay b thì hơn", "bạn quyết đi"):
            with self.subTest(said=said):
                self.assertFalse(self.pc.looks_like_approval(said, "spec"), said)

    def test_english_approval_sentences(self):
        cases = [("approve the spec", "spec"), ("ok, approved plan", "plan"),
                 ("yes, approve this", "spec"), ("lgtm, approve the plan", "plan"),
                 ("go ahead with the plan", "plan"), ("approve quick", "quick"),
                 ("approve express", "quick")]
        for said, gate in cases:
            with self.subTest(said=said, gate=gate):
                self.assertTrue(self.pc.looks_like_approval(said, gate), (said, gate))

    def test_reject_english_question_and_negation(self):
        """Từ đồng ý + đối tượng vẫn TRƯỢT khi câu có dấu hỏi hoặc phủ định."""
        cases = [("ok but not yet", "plan"), ("approve? not sure", "plan"),
                 ("approve the plan?", "plan"), ("do not approve the spec", "spec"),
                 ("no", "spec"), ("maybe approve the plan later", "plan"),
                 ("wait, approve the spec after the fix", "spec"),
                 ("A?", "spec"), ("not A", "spec")]
        for said, gate in cases:
            with self.subTest(said=said, gate=gate):
                self.assertFalse(self.pc.looks_like_approval(said, gate), (said, gate))

    def test_reject_english_negation_at_mode_gate(self):
        for said in ("not main", "subagent? not sure", "no"):
            with self.subTest(said=said):
                self.assertFalse(self.pc.looks_like_approval(said, "mode"), said)

    def test_english_noise_still_rejected(self):
        for said, gate in [("what does the spec say", "spec"),
                           ("the plan looks big", "plan"),
                           ("ok I understand", "spec")]:
            with self.subTest(said=said, gate=gate):
                self.assertFalse(self.pc.looks_like_approval(said, gate), (said, gate))


class TestActionApprovalSentences(unittest.TestCase):
    """Câu hành động dứt khoát ('làm đi', 'tiến hành đi'...) buộc phải bị từ chối
    nếu không kèm đối tượng (spec/plan/quick) hoặc đại từ (cái này).
    """

    setUp = TestModeNaming.setUp

    def test_action_sentences_rejected_without_object(self):
        cases = [
            "làm đi",
            "okay làm đi",
            "ok làm đi",
            "tiến hành đi",
            "ok tiến hành",
            "triển đi",
            "cứ triển đi nhé",
            "go ahead",
            "làm luôn đi",
            "thực hiện đi",
            "chạy đi",
        ]
        for gate in ("spec", "plan", "quick"):
            for said in cases:
                with self.subTest(gate=gate, said=said):
                    self.assertFalse(self.pc.looks_like_approval(said, gate), (said, gate))


def write_file_plan_mode(cwd, rel, mode):
    import os
    path = os.path.join(cwd, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"Mode thực thi: {mode}\n")


class TestUiApprovalAndPromptPreservation(unittest.TestCase):
    """T1.3 RED->GREEN: EV-001..EV-008 + 4 anti-spoof guards on Python hooks."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cwd = self._tmp.name
        self.addCleanup(self._tmp.cleanup)

    def test_ev006_user_message_not_overwritten(self):
        write_state(self.cwd, active_request="2026-11-29-r1", lane="quick",
                    phase="idle", quick_approved=False)
        rc, _, err = run_hook("prompt_context.py", {
            "hook_event_name": "UserPromptSubmit",
            "cwd": self.cwd,
            "session_id": "s-ev006",
            "user_message": "duyệt nhanh",
        })
        self.assertEqual(rc, 0, err)
        rows = tdq_state.turn_log_read(self.cwd, session="s-ev006")
        sigs = [r for r in rows if r.get("kind") == "signal" and r.get("target") == "quick"]
        self.assertTrue(sigs and sigs[-1].get("matched") is True, rows)

    def test_ev004_strip_matched_ui_explanation_declared_vs_other(self):
        opts = [
            "(Recommended) Duyệt spec — xác nhận phạm vi để chuyển sang lập plan",
            "(Recommended) Cho phép git push (không force-push) — đẩy nhánh lên remote",
        ]
        lbl, decl = pc.strip_matched_ui_explanation_py(
            "A1: (Recommended) Duyệt spec — xác nhận phạm vi để chuyển sang lập plan",
            opts,
        )
        self.assertTrue(decl)
        self.assertEqual(lbl, "Duyệt spec")
        lbl2, decl2 = pc.strip_matched_ui_explanation(
            "A2: (Recommended) Cho phép git push (không force-push) — đẩy nhánh lên remote",
            opts,
        )
        self.assertTrue(decl2)
        self.assertIn("không force-push", lbl2)
        other_lbl, decl_other = pc.strip_matched_ui_explanation_py(
            "không duyệt — sửa lại giúp tôi", opts,
        )
        self.assertFalse(decl_other)
        self.assertIn("không duyệt", other_lbl)

    def test_ev001_to_ev005_and_4_spoof_guards_python_fallback(self):
        write_state(self.cwd, active_request="2026-11-29-r2", lane="full",
                    phase="spec", spec_file="docs/tdq/spec/r2.md",
                    spec_approved=False, plan_approved=False)
        rc, _, err = run_hook("search_observe.py", {
            "hook_event_name": "PostToolUse",
            "cwd": self.cwd,
            "session_id": "s-ui-py",
            "tool_name": "ask_question",
            "tool_input": {"questions": [{
                "question": "Bạn duyệt spec này chứ?",
                "options": [
                    "(Recommended) Duyệt spec — xác nhận phạm vi",
                    "Chỉnh sửa lại",
                ],
            }]},
            "response": "A1: (Recommended) Duyệt spec — xác nhận phạm vi",
        }, env={"TDQ_LOG": "0"})
        self.assertEqual(rc, 0, err)
        self.assertEqual(err, "")
        rows = tdq_state.turn_log_read(self.cwd, session="s-ui-py")
        sigs = [r for r in rows if r.get("kind") == "signal" and r.get("target") == "spec"]
        self.assertTrue(sigs and sigs[-1].get("matched") is True and sigs[-1].get("via") == "ui")

        git_out = pc.evaluate_ui_tool_approval_py({
            "session_id": "s-git-py",
            "tool_name": "ask_question",
            "tool_input": {"questions": [{
                "question": "Xác nhận git push?",
                "options": ["(Recommended) Cho phép git push (không force-push) — lên origin", "Hủy"],
            }]},
            "response": "A1: (Recommended) Cho phép git push (không force-push) — lên origin",
        }, self.cwd, True)
        self.assertEqual(git_out.get("git_grants"), ["push"])

        neg_out = pc.evaluate_ui_tool_approval_py({
            "session_id": "s-neg-py",
            "tool_name": "ask_question",
            "tool_input": {"questions": [{
                "question": "Xác nhận git push?",
                "options": ["Cho phép git push", "Hủy"],
            }]},
            "response": "A1: không push",
        }, self.cwd, True)
        self.assertEqual(neg_out.get("git_grants"), [])

        for spoof in (
            {"session_id": "sp1", "tool_name": "ask_question", "raw_tool_name": "call_mcp_tool",
             "tool_input": {"questions": [{"question": "Duyệt spec?", "options": ["Duyệt spec"]}]},
             "response": "A1: Duyệt spec"},
            {"session_id": "sp2", "tool_name": "ask_question", "agent_type": "tdq-implementer",
             "tool_input": {"questions": [{"question": "Duyệt spec?", "options": ["Duyệt spec"]}]},
             "response": "A1: Duyệt spec"},
            {"session_id": "sp3", "tool_name": "ask_question",
             "tool_input": {"questions": [{"question": "Bạn duyệt plan?", "options": ["Duyệt plan"]}]},
             "response": "A1: Duyệt plan"},
        ):
            res = pc.evaluate_ui_tool_approval_py(spoof, self.cwd, True)
            self.assertFalse(res.get("matched"), spoof)

    def test_ev008_outside_repo_edit_exempt_in_edit_gate(self):
        write_state(self.cwd, active_request="2026-11-29-r3", lane="full", phase="spec")
        ext_dir = tempfile.TemporaryDirectory()
        self.addCleanup(ext_dir.cleanup)
        outside_path = os.path.join(ext_dir.name, "scratch_note.txt")
        rc, _, err = run_hook("edit_gate.py", {
            "cwd": self.cwd, "session_id": "s-out",
            "tool_input": {"file_path": outside_path},
        })
        self.assertEqual(rc, 0, err)
        edits = [r for r in tdq_state.turn_log_read(self.cwd, session="s-out")
                 if r.get("kind") == "observe" and r.get("event") == "edit"]
        self.assertEqual(edits, [])

    def test_ev007_agy_midturn_preserves_ui_signal_and_patches_apply(self):
        import shutil
        import subprocess
        from pathlib import Path
        root = Path(tdq_state.__file__).resolve().parent.parent
        sys.path.insert(0, str(root / "tools"))
        from patches import agy_dispatch, agy_hooks

        stage = Path(self.cwd) / "staged_plugin"
        shutil.copytree(root / "scripts", stage / "scripts")
        shutil.copytree(root / "hooks", stage / "hooks")
        agy_hooks.apply_all(stage / "hooks" / "scripts")
        agy_dispatch.apply_dispatch(stage / "hooks" / "scripts")

        proj = Path(self.cwd) / "proj"
        proj.mkdir()
        write_state(str(proj), active_request="2026-11-29-ev7", lane="full",
                    phase="spec", spec_file="docs/tdq/spec/ev7.md", spec_approved=False)
        dispatch_py = str(stage / "hooks" / "scripts" / "dispatch.py")
        env = dict(os.environ, TDQ_PROJECT_DIR=str(proj), TDQ_HOST="antigravity", TDQ_LOG="0")

        p1 = subprocess.run(
            [sys.executable, "-X", "utf8", dispatch_py, "--event", "PreInvocation"],
            input=json.dumps({"cwd": str(proj), "conversationId": "conv-ev7", "user_message": "tiếp tục"}),
            capture_output=True, text=True, encoding="utf-8", env=env, timeout=20, check=False,
        )
        self.assertEqual(p1.returncode, 0, p1.stderr)
        p2 = subprocess.run(
            [sys.executable, "-X", "utf8", dispatch_py, "--event", "PostToolUse"],
            input=json.dumps({
                "cwd": str(proj), "conversationId": "conv-ev7",
                "toolName": "ask_question",
                "toolInput": {"questions": [{"question": "Duyệt spec?", "options": ["Duyệt spec"]}]},
                "response": "A1: Duyệt spec",
            }),
            capture_output=True, text=True, encoding="utf-8", env=env, timeout=20, check=False,
        )
        self.assertEqual(p2.returncode, 0, p2.stderr)
        p3 = subprocess.run(
            [sys.executable, "-X", "utf8", dispatch_py, "--event", "PreInvocation"],
            input=json.dumps({"cwd": str(proj), "conversationId": "conv-ev7", "user_message": "tiếp tục"}),
            capture_output=True, text=True, encoding="utf-8", env=env, timeout=20, check=False,
        )
        self.assertEqual(p3.returncode, 0, p3.stderr)
        self.assertIn("approve spec", p3.stdout)
        rows = tdq_state.turn_log_read(str(proj), session="conv-ev7")
        sigs = [r for r in rows if r.get("kind") == "signal" and r.get("target") == "spec"]
        self.assertTrue(sigs and sigs[-1].get("matched") is True, rows)


if __name__ == "__main__":
    unittest.main()


class ShaDriftTest(unittest.TestCase):
    """Đ1 — cảnh báo `[TDQ:APPROVE]` chỉ kêu khi NỘI DUNG spec đổi, không kêu vì sổ sách."""

    HEADER = ("# SPEC — demo\n\nNgày: 2026-08-19 · Bản: 1.0 · Lane: full\n"
              "Trạng thái: CHỜ DUYỆT\n\n")
    THAN = "## 1. Mục tiêu\n- làm X\n"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cwd = self._tmp.name
        self.addCleanup(self._tmp.cleanup)
        self.rel = "docs/tdq/spec/x.md"
        self.path = os.path.join(self.cwd, self.rel)
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.ghi(self.HEADER + self.THAN)
        write_state(self.cwd, active_request="r1", lane="full", phase="plan",
                    spec_file=self.rel, spec_approved=True,
                    spec_sha256=tdq_state.sha256_noi_dung(self.path))

    def ghi(self, text):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)

    def test_sha_doi_dong_so_sach_thi_khong_canh_bao(self):
        self.ghi(self.HEADER.replace("CHỜ DUYỆT", "ĐÃ DUYỆT 22:00") + self.THAN)
        _rc, out = _run(self.cwd)
        self.assertNotIn("[TDQ:APPROVE]", out)

    def test_sha_doi_noi_dung_thi_van_canh_bao(self):
        self.ghi(self.HEADER + self.THAN.replace("làm X", "làm X và Z"))
        _rc, out = _run(self.cwd)
        self.assertIn("[TDQ:APPROVE]", out)


class TestAgyTranscriptUiBridge(unittest.TestCase):
    """T1.3: Bridge Antigravity PostToolUse(ask_question) via PreToolUse ticket + transcript_full tail."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cwd = self._tmp.name
        self.addCleanup(self._tmp.cleanup)

    def _transcript_paths(self, name="transcript.jsonl"):
        tdir = os.path.join(self.cwd, ".agy_conv")
        os.makedirs(tdir, exist_ok=True)
        return os.path.join(tdir, name), os.path.join(tdir, "transcript_full.jsonl")

    def test_agy_transcript_bridge_pre_post_and_spoof_guards(self):
        write_state(
            self.cwd, active_request="2026-11-29-ui-bridge", lane="full",
            phase="spec", spec_file="docs/tdq/spec/ui-bridge.md", spec_approved=False,
        )
        tpath, tfull = self._transcript_paths()
        with open(tpath, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"step_index": 0, "type": "USER_INPUT", "content": "check spec"}) + "\n")

        questions = [{
            "question": "Ban duyet spec nay chu?",
            "options": ["(Recommended) Duyet spec", "Chinh sua lai"],
        }]
        # 1. PreToolUse(ask_question) stashes pending_ui_call in turn-meta
        rc, _, err = run_hook("ask_gate.py", {
            "hook_event_name": "PreToolUse",
            "cwd": self.cwd,
            "conversationId": "conv-ui-bridge",
            "stepIdx": 7,
            "transcriptPath": tpath,
            "toolName": "ask_question",
            "toolCall": {"id": "tc-7", "name": "ask_question"},
            "toolInput": {"questions": questions},
        }, env={"TDQ_HOST": "antigravity", "TDQ_LOG": "0"})
        self.assertEqual(rc, 0, err)
        meta_path = os.path.join(self.cwd, "docs", "tdq", ".tdq-runtime", "turn-meta-conv-ui-bridge.json")
        with open(meta_path, "r", encoding="utf-8") as fh:
            meta = json.load(fh)
        self.assertEqual(meta["pending_ui_call"]["step_idx"], 7)

        # 2. Fake read_file step at step_index=8 + valid ask_question GENERIC at step_index=7 in sibling transcript_full
        with open(tfull, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"step_index": 0, "type": "USER_INPUT", "content": "check spec"}) + "\n")
            fh.write(json.dumps({
                "step_index": 6, "type": "PLANNER_RESPONSE",
                "tool_calls": [{"name": "ask_question"}],
            }) + "\n")
            fh.write(json.dumps({
                "step_index": 7, "type": "GENERIC", "status": "DONE",
                "content": "Created At: 2026-11-29T07:00:00Z\nCompleted At: 2026-11-29T07:00:05Z\n\nA1: (Recommended) Duyệt spec",
            }) + "\n")
            fh.write(json.dumps({
                "step_index": 8, "type": "GENERIC", "status": "DONE",
                "content": "A1: Duyệt plan",
            }) + "\n")

        # 3. PostToolUse(ask_question) WITHOUT response resolves step 7 and clears ticket
        rc, _, err = run_hook("search_observe.py", {
            "hook_event_name": "PostToolUse",
            "cwd": self.cwd,
            "conversationId": "conv-ui-bridge",
            "stepIdx": 7,
            "transcriptPath": tpath,
            "toolName": "ask_question",
            "toolInput": {"questions": questions},
        }, env={"TDQ_HOST": "antigravity", "TDQ_LOG": "0"})
        self.assertEqual(rc, 0, err)
        with open(meta_path, "r", encoding="utf-8") as fh:
            meta_after = json.load(fh)
        self.assertNotIn("pending_ui_call", meta_after)

        # Verify approve_pending signal landed in turn ledger (merged .tdq-turn.jsonl + shard)
        rows = tdq_state.turn_log_read(self.cwd, session="conv-ui-bridge")
        self.assertTrue(any(
            r.get("event") == "approve_pending" and r.get("target") == "spec" and r.get("matched") is True
            for r in rows
        ), rows)

        # 4. Spoof guards: call_mcp_tool, subagent, wrong tool_calls, turn_closed all fail closed
        self.assertEqual(pc.evaluate_ui_tool_approval_py({
            "hook_event_name": "PostToolUse", "cwd": self.cwd, "conversationId": "conv-ui-bridge",
            "tool_name": "call_mcp_tool", "tool_input": {"ToolName": "ask_question", "questions": questions},
            "stepIdx": 7, "transcriptPath": tpath,
        }, self.cwd, is_agy_host=True)["rejected_reason"], "mcp_wrapper")
        self.assertEqual(pc.evaluate_ui_tool_approval_py({
            "hook_event_name": "PostToolUse", "cwd": self.cwd, "conversationId": "conv-ui-bridge",
            "agentId": "sub-1", "tool_name": "ask_question",
            "tool_input": {"questions": questions}, "stepIdx": 7, "transcriptPath": tpath,
        }, self.cwd, is_agy_host=True)["rejected_reason"], "subagent")

    def test_agy_delayed_flush_lazy_resolve_via_bash_gate_and_expired_ticket(self):
        write_state(
            self.cwd, active_request="2026-11-29-ui-lazy", lane="full",
            phase="implement", implement_mode="subagent", spec_approved=True, plan_approved=True,
        )
        tpath, tfull = self._transcript_paths("delayed.jsonl")
        with open(tpath, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"step_index": 0, "type": "USER_INPUT", "content": "tiep tuc"}) + "\n")
        questions = [{"question": "Cho phép git push lên origin?", "options": ["Đồng ý git push", "Không"]}]

        # PreToolUse(ask_question) stashes ticket
        rc, _, err = run_hook("ask_gate.py", {
            "hook_event_name": "PreToolUse",
            "cwd": self.cwd,
            "conversationId": "conv-lazy",
            "stepIdx": 12,
            "transcriptPath": tpath,
            "toolName": "ask_question",
            "toolInput": {"questions": questions},
        }, env={"TDQ_HOST": "antigravity", "TDQ_LOG": "0"})
        self.assertEqual(rc, 0, err)

        # PostToolUse before transcript flush: stays deferred, keeps ticket
        with open(tfull, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"step_index": 0, "type": "USER_INPUT", "content": "tiep tuc"}) + "\n")
        rc, _, err = run_hook("search_observe.py", {
            "hook_event_name": "PostToolUse",
            "cwd": self.cwd,
            "conversationId": "conv-lazy",
            "stepIdx": 12,
            "transcriptPath": tpath,
            "toolName": "ask_question",
            "toolInput": {"questions": questions},
        }, env={"TDQ_HOST": "antigravity", "TDQ_LOG": "0"})
        self.assertEqual(rc, 0, err)
        meta_path = os.path.join(self.cwd, "docs", "tdq", ".tdq-runtime", "turn-meta-conv-lazy.json")
        with open(meta_path, "r", encoding="utf-8") as fh:
            self.assertIn("pending_ui_call", json.load(fh))

        # Transcript flushes step 12 later; bash_gate PreToolUse(git push) lazy-resolves ticket first
        with open(tfull, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"step_index": 11, "type": "PLANNER_RESPONSE", "tool_calls": [{"name": "ask_question"}]}) + "\n")
            fh.write(json.dumps({
                "step_index": 12, "type": "GENERIC", "status": "DONE",
                "content": "Created At: 2026-11-29T07:05:00Z\nCompleted At: 2026-11-29T07:05:06Z\n\nA1: Đồng ý git push",
            }) + "\n")
        rc, out, err = run_hook("bash_gate.py", {
            "hookEventName": "PreToolUse",
            "cwd": self.cwd,
            "conversationId": "conv-lazy",
            "transcriptPath": tpath,
            "toolName": "run_command",
            "toolInput": {"CommandLine": "git push origin feat/demo"},
        }, env={"TDQ_HOST": "antigravity", "TDQ_LOG": "0"})
        self.assertEqual(rc, 0, err)
        decision = json.loads(out)
        self.assertEqual(decision.get("decision"), "allow", out)
        with open(meta_path, "r", encoding="utf-8") as fh:
            meta_done = json.load(fh)
        self.assertNotIn("pending_ui_call", meta_done)
        self.assertIn("push", meta_done.get("git_grants", []))

        # Expired ticket (>1800s) clears even if transcript holds A1 answer, and mints no grant
        with open(tfull, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"step_index": 12, "type": "PLANNER_RESPONSE", "tool_calls": [{"name": "ask_question"}]}) + "\n")
            fh.write(json.dumps({
                "step_index": 13, "type": "GENERIC", "status": "DONE",
                "content": "Created At: 2026-11-29T07:10:00Z\nCompleted At: 2026-11-29T07:10:02Z\n\nA1: Đồng ý git push",
            }) + "\n")
        exp_meta_path = os.path.join(self.cwd, "docs", "tdq", ".tdq-runtime", "turn-meta-conv-expired.json")
        with open(exp_meta_path, "w", encoding="utf-8") as fh:
            json.dump({
                "turn_closed": False,
                "git_grants": [],
                "pending_ui_call": {
                    "step_idx": 13, "questions": questions, "transcript_path": tpath,
                    "captured_at": "2020-01-01T00:00:00Z",
                },
            }, fh)
        rc, _, err = run_hook("bash_gate.py", {
            "hookEventName": "PreToolUse",
            "cwd": self.cwd,
            "conversationId": "conv-expired",
            "transcriptPath": tpath,
            "toolName": "run_command",
            "toolInput": {"CommandLine": "git status"},
        }, env={"TDQ_HOST": "antigravity", "TDQ_LOG": "0"})
        self.assertEqual(rc, 0, err)
        with open(exp_meta_path, "r", encoding="utf-8") as fh:
            meta_exp = json.load(fh)
        self.assertNotIn("pending_ui_call", meta_exp)
        self.assertNotIn("push", meta_exp.get("git_grants", []))

    def test_agy_subagent_cid_transcript_fallback_and_apply_all_parity(self):
        import shutil
        import subprocess
        from pathlib import Path
        root = Path(tdq_state.__file__).resolve().parent.parent
        sys.path.insert(0, str(root / "tools"))
        from patches import agy_dispatch, agy_hooks

        stage = Path(self.cwd) / "staged_plugin"
        shutil.copytree(root / "scripts", stage / "scripts")
        shutil.copytree(root / "hooks", stage / "hooks")
        agy_hooks.apply_all(stage / "hooks" / "scripts")
        agy_dispatch.apply_dispatch(stage / "hooks" / "scripts")

        proj = Path(self.cwd) / "proj"
        proj.mkdir()
        write_state(str(proj), active_request="2026-11-29-ui-stage", lane="full",
                    phase="spec", spec_file="docs/tdq/spec/ui-stage.md", spec_approved=False)
        tdir = proj / ".agy_logs"
        tdir.mkdir()
        tpath = str(tdir / "transcript.jsonl")
        tfull = str(tdir / "transcript_full.jsonl")
        with open(tfull, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"step_index": 0, "type": "USER_INPUT", "content": "run"}) + "\n")
            fh.write(json.dumps({
                "step_index": 5, "type": "GENERIC", "status": "DONE",
                "content": '{"conversationId": "sub-cid-99887766"}',
            }) + "\n")

        dispatch_py = str(stage / "hooks" / "scripts" / "dispatch.py")
        env = dict(os.environ, TDQ_PROJECT_DIR=str(proj), TDQ_HOST="antigravity", TDQ_LOG="0")

        # 1. Verify UI-first [TDQ:APPROVE] hint via staged PreInvocation
        p_hint = subprocess.run(
            [sys.executable, "-X", "utf8", dispatch_py, "--event", "PreInvocation"],
            input=json.dumps({"cwd": str(proj), "conversationId": "conv-st", "user_message": "giải thích thêm"}),
            capture_output=True, text=True, encoding="utf-8", env=env, timeout=20, check=False,
        )
        self.assertEqual(p_hint.returncode, 0, p_hint.stderr)
        self.assertIn("ask_question", p_hint.stdout)

        # 2. Verify invoke_subagent PostToolUse registers role via transcript_full fallback
        p_sub = subprocess.run(
            [sys.executable, "-X", "utf8", dispatch_py, "--event", "PostToolUse"],
            input=json.dumps({
                "cwd": str(proj), "conversationId": "conv-st",
                "stepIdx": 5, "transcriptPath": tpath,
                "toolName": "invoke_subagent",
                "toolInput": {"TypeName": "tdq-implementer", "Role": "Worker"},
            }),
            capture_output=True, text=True, encoding="utf-8", env=env, timeout=20, check=False,
        )
        self.assertEqual(p_sub.returncode, 0, p_sub.stderr)
        sessions_file = proj / "docs" / "tdq" / ".tdq-runtime" / "sessions.json"
        self.assertTrue(sessions_file.is_file())
        sessions_data = json.loads(sessions_file.read_text(encoding="utf-8"))
        self.assertIn("sub-cid-99887766", sessions_data)
        self.assertEqual(sessions_data["sub-cid-99887766"]["role"], "tdq-implementer")
