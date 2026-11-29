"""stop_gate.py (0.3.0) — đối chiếu lời nhắc với hiệu ứng thật trong sổ turn.

Điểm CHẶN duy nhất: repo đổi mà working log hôm nay chưa được append.
Không đọc transcript, không tin dòng echo model tự in.
"""
import datetime
import json
import os
import subprocess
import tempfile
import unittest

from helper import run_hook, load_fixture, write_state, tdq_state

import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "hooks", "scripts"))
import stop_gate  # noqa: E402

SESSION = "s1"


class StopGateBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cwd = self._tmp.name
        self.addCleanup(self._tmp.cleanup)

    def stop(self, **overrides):
        payload = load_fixture("stop.json", cwd=self.cwd, session_id=SESSION, **overrides)
        return run_hook("stop_gate.py", payload)

    def today_log(self):
        return f"docs/workinglog/{datetime.date.today().strftime('%Y-%m-%d')}.md"

    def remind(self, code):
        tdq_state.turn_log_append(self.cwd, "remind", session=SESSION, code=code)

    def observe(self, event, **fields):
        tdq_state.turn_log_append(self.cwd, "observe", session=SESSION, event=event, **fields)


class TestStopGate(StopGateBase):
    def test_stop_hook_active_silent(self):
        write_state(self.cwd, active_request="r1", lane="full")
        self.observe("edit", path="src/a.py")
        rc, out, _ = self.stop(stop_hook_active=True)
        self.assertEqual(rc, 0)
        self.assertEqual(out, "")

    def test_no_state_silent(self):
        self.observe("edit", path="src/a.py")
        rc, out, _ = self.stop()
        self.assertEqual(rc, 0)
        self.assertEqual(out, "")

    def test_block_when_repo_changed_without_log(self):
        write_state(self.cwd, active_request="r1", lane="full")
        self.observe("edit", path="src/fresh.py")
        rc, out, _ = self.stop()
        self.assertEqual(rc, 0)
        data = json.loads(out)
        self.assertEqual(data["decision"], "block")
        self.assertIn("docs/workinglog", data["reason"])
        self.assertIn("src/fresh.py", data["reason"])

    def test_silent_after_log_written(self):
        write_state(self.cwd, active_request="r1", lane="full")
        self.observe("edit", path="src/a.py")
        self.observe("edit", path=self.today_log())
        self.observe("log_written", path=self.today_log())
        rc, out, _ = self.stop()
        self.assertEqual(rc, 0)
        self.assertEqual(out, "")

    def test_log_only_edit_is_not_a_repo_change(self):
        """Sửa mỗi working log thì không tự đòi log lần nữa (tránh vòng lặp)."""
        write_state(self.cwd, active_request="r1", lane="full")
        self.observe("edit", path=self.today_log())
        self.observe("log_written", path=self.today_log())
        rc, out, _ = self.stop()
        self.assertEqual(out, "")

    def test_no_edit_no_block(self):
        write_state(self.cwd, active_request="r1", lane="full")
        rc, out, _ = self.stop()
        self.assertEqual(out, "")


class TestStopGateHints(StopGateBase):
    """Mã đã nhắc mà không thấy hiệu ứng → nhắc lại qua additionalContext."""

    def context(self, out):
        return json.loads(out)["hookSpecificOutput"]["additionalContext"]

    def test_next_reminded_but_never_run(self):
        write_state(self.cwd, active_request="r1", lane="full", spec_approved=True,
                    plan_approved=True)
        self.remind("TDQ:NEXT")
        rc, out, _ = self.stop()
        self.assertIn("[TDQ:NEXT]", self.context(out))

    def test_next_reminded_and_run_is_silent(self):
        write_state(self.cwd, active_request="r1", lane="full", spec_approved=True,
                    plan_approved=True)
        self.remind("TDQ:NEXT")
        self.observe("next_run")
        rc, out, _ = self.stop()
        self.assertEqual(out, "")

    def test_state_reminded_but_no_cli_call(self):
        write_state(self.cwd, active_request="r1", lane="full", spec_approved=True,
                    plan_approved=True)
        self.remind("TDQ:STATE")
        rc, out, _ = self.stop()
        self.assertIn("[TDQ:STATE]", self.context(out))

    def test_approve_reminded_and_still_unapproved(self):
        write_state(self.cwd, active_request="r1", lane="full")
        self.remind("TDQ:APPROVE")
        rc, out, _ = self.stop()
        ctx = self.context(out)
        self.assertIn("[TDQ:APPROVE]", ctx)
        self.assertIn("ASK", ctx)

    def test_lane_quick_da_duyet_thi_im_lang(self):
        # Ca kêu oan: lane quick không có cổng `spec`, nên `spec_approved` mãi False.
        # Bản cũ vẫn in "[TDQ:APPROVE] spec …" cho request đã duyệt và đã đóng sổ.
        write_state(self.cwd, active_request="r1", lane="quick", quick_approved=True)
        self.remind("TDQ:APPROVE")
        rc, out, _ = self.stop()
        self.assertEqual(out, "")

    def test_lane_quick_chua_duyet_thi_nhac_dung_ten_cong(self):
        write_state(self.cwd, active_request="r1", lane="quick")
        self.remind("TDQ:APPROVE")
        ctx = self.context(self.stop()[1])
        self.assertIn("[TDQ:APPROVE]", ctx)
        self.assertIn("quick", ctx)
        self.assertNotIn("spec", ctx)

    def test_lane_full_giu_nguyen_thu_tu_spec_roi_plan(self):
        write_state(self.cwd, active_request="r1", lane="full", spec_approved=True)
        self.remind("TDQ:APPROVE")
        ctx = self.context(self.stop()[1])
        self.assertIn("plan", ctx)

    def test_approve_reminded_but_now_approved_is_silent(self):
        write_state(self.cwd, active_request="r1", lane="full", spec_approved=True,
                    plan_approved=True, quick_approved=True)
        self.remind("TDQ:APPROVE")
        rc, out, _ = self.stop()
        self.assertEqual(out, "")

    def test_git_reminder_is_repeated(self):
        write_state(self.cwd, active_request="r1", lane="full", spec_approved=True,
                    plan_approved=True)
        self.remind("TDQ:GIT")
        rc, out, _ = self.stop()
        self.assertIn("[TDQ:GIT]", self.context(out))

    def test_budget(self):
        write_state(self.cwd, active_request="r1", lane="full")
        for code in ("TDQ:NEXT", "TDQ:STATE", "TDQ:APPROVE", "TDQ:GIT"):
            self.remind(code)
        rc, out, _ = self.stop()
        ctx = self.context(out)
        self.assertLessEqual(len(ctx.splitlines()), 4)
        self.assertLessEqual(len(ctx), 300)

    def test_block_wins_over_hints(self):
        write_state(self.cwd, active_request="r1", lane="full")
        self.remind("TDQ:GIT")
        self.observe("edit", path="src/a.py")
        rc, out, _ = self.stop()
        self.assertEqual(json.loads(out)["decision"], "block")


class TestStopGateDiskEffects(StopGateBase):
    """P3 (0.3.1) — hiệu ứng THẬT trên đĩa, không chỉ tin sổ turn.

    Sổ turn chỉ ghi được hành động đi qua tool Edit/Write. Mọi thay đổi qua shell
    trước đây vô hình → vừa chặn oan (log ghi bằng `cat >>`) vừa bỏ lọt (sửa repo
    bằng `sed -i`). Nhóm test này khoá cả hai chiều.
    """

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.cwd, capture_output=True, timeout=30)

    def snapshot(self):
        """Giả lập prompt_context: chụp trạng thái đĩa lúc mở turn."""
        tdq_state.turn_log_append(self.cwd, "turn_start", session=SESSION,
                                  **tdq_state.turn_snapshot(self.cwd))

    def write(self, rel, content="x\n", mode="w"):
        path = os.path.join(self.cwd, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, mode, encoding="utf-8") as f:
            f.write(content)
        return path

    # --------------------------------------------------- chiều 1: chặn oan
    def test_shell_append_log_not_blocked(self):
        """Bug gốc: log append bằng shell → không có `log_written` → chặn oan."""
        write_state(self.cwd, active_request="r1", lane="full")
        self.write(self.today_log(), "# log\n")
        self.snapshot()
        self.observe("edit", path="src/a.py")
        self.write(self.today_log(), "\n## 02:00 — việc\n", mode="a")   # không qua Edit
        rc, out, _ = self.stop()
        self.assertEqual(rc, 0)
        self.assertEqual(out, "", "log đã append thật mà vẫn bị chặn")

    def test_shell_created_log_not_blocked(self):
        """Log hôm nay chưa tồn tại đầu turn, được tạo bằng shell trong turn."""
        write_state(self.cwd, active_request="r1", lane="full")
        self.snapshot()
        self.observe("edit", path="src/a.py")
        self.write(self.today_log(), "# log\n")
        rc, out, _ = self.stop()
        self.assertEqual(out, "")

    def test_untouched_log_still_blocks(self):
        """Có ảnh chụp nhưng log KHÔNG đổi → vẫn phải chặn."""
        write_state(self.cwd, active_request="r1", lane="full")
        self.write(self.today_log(), "# log\n")
        self.snapshot()
        self.observe("edit", path="src/a.py")
        rc, out, _ = self.stop()
        self.assertEqual(json.loads(out)["decision"], "block")

    def test_non_git_repo_log_via_shell_not_blocked(self):
        """Không phải git repo → repo_sha None, nhưng chiều log vẫn vá được."""
        write_state(self.cwd, active_request="r1", lane="full")
        self.write(self.today_log(), "# log\n")
        self.snapshot()
        self.assertIsNone(tdq_state.repo_status_digest(self.cwd))
        self.observe("edit", path="src/a.py")
        self.write(self.today_log(), "x\n", mode="a")
        rc, out, _ = self.stop()
        self.assertEqual(out, "")

    # --------------------------------------------------- chiều 2: bỏ lọt
    def test_shell_only_change_is_blocked(self):
        """Sửa repo hoàn toàn bằng shell (không `observe` nào) → phải chặn."""
        self.git("init", "-q")
        write_state(self.cwd, active_request="r1", lane="full")
        self.snapshot()
        self.write(os.path.join("src", "a.py"), "print(1)\n")
        rc, out, _ = self.stop()
        data = json.loads(out)
        self.assertEqual(data["decision"], "block")
        self.assertIn("src/a.py", data["reason"])

    def test_shell_change_with_shell_log_is_silent(self):
        self.git("init", "-q")
        write_state(self.cwd, active_request="r1", lane="full")
        self.snapshot()
        self.write(os.path.join("src", "a.py"), "print(1)\n")
        self.write(self.today_log(), "# log\n")
        rc, out, _ = self.stop()
        self.assertEqual(out, "")

    def test_state_bookkeeping_alone_does_not_block(self):
        """Chỉ ghi state/sổ turn thì không phải "đổi repo" — tránh chặn oan mới."""
        self.git("init", "-q")
        write_state(self.cwd, active_request="r1", lane="full")
        self.snapshot()
        write_state(self.cwd, active_request="r1", lane="full", phase="spec")
        rc, out, _ = self.stop()
        self.assertEqual(out, "")

    def test_clean_git_repo_no_block(self):
        self.git("init", "-q")
        write_state(self.cwd, active_request="r1", lane="full")
        self.snapshot()
        rc, out, _ = self.stop()
        self.assertEqual(out, "")

    # --------------------------------------------------- fallback & resilience
    def test_no_snapshot_behaves_like_030(self):
        write_state(self.cwd, active_request="r1", lane="full")
        self.observe("edit", path="src/a.py")
        rc, out, _ = self.stop()
        self.assertEqual(json.loads(out)["decision"], "block")

    def test_malformed_turn_start_row(self):
        write_state(self.cwd, active_request="r1", lane="full")
        tdq_state.turn_log_append(self.cwd, "turn_start", session=SESSION,
                                  log_rel=123, log_sha=[], repo_sha={})
        self.observe("edit", path="src/a.py")
        rc, out, err = self.stop()
        self.assertEqual(rc, 0, err)
        self.assertNotIn("Traceback", err)   # log service được phép in, crash thì không
        self.assertEqual(json.loads(out)["decision"], "block")

    def test_last_turn_start_row_wins(self):
        """0.3.2 — sổ turn còn sót dòng cũ (turn_log_clear hụt) thì phải lấy ảnh
        chụp MỚI NHẤT; lấy dòng đầu là so với baseline có thể cũ tới 6 giờ."""
        write_state(self.cwd, active_request="r1", lane="full")
        self.write(self.today_log(), "# log\n")
        self.snapshot()                      # ảnh chụp sót lại của turn TRƯỚC
        self.write(self.today_log(), "x\n", mode="a")   # log của turn TRƯỚC
        self.snapshot()                      # ảnh chụp của turn NÀY
        self.observe("edit", path="src/a.py")
        rc, out, _ = self.stop()
        self.assertIn("[TDQ:LOG]", out)      # turn này chưa ghi log → vẫn phải chặn


class TestStopGateNoFalseBlock(StopGateBase):
    """0.3.2 — chặn oan do chính vân tay repo.

    0.3.1 so vân tay TOÀN repo nhưng chỉ loại trừ sổ sách lúc ĐẶT TÊN, nên hook
    tự append `.tdq-turn.jsonl` sau khi chụp baseline là đủ làm vân tay đổi →
    file bẩn có sẵn bị lôi ra làm vật tế thần, kể cả trong turn read-only.
    """

    git = TestStopGateDiskEffects.git
    snapshot = TestStopGateDiskEffects.snapshot
    write = TestStopGateDiskEffects.write

    def dirty_repo(self):
        write_state(self.cwd, active_request="r1", lane="full")
        self.git("init", "-q")
        self.write("a.py", "dở dang từ turn trước\n")
        self.write(self.today_log(), "# log\n")
        self.snapshot()

    def test_readonly_turn_with_dirty_repo_not_blocked(self):
        self.dirty_repo()
        self.remind("TDQ:NEXT")
        self.observe("next_run")
        rc, out, _ = self.stop()
        self.assertEqual(rc, 0)
        self.assertNotIn("[TDQ:LOG]", out)

    def test_state_write_only_turn_not_blocked(self):
        self.dirty_repo()
        self.write("docs/tdq/STATE.md", "# state\nphase: plan\n")
        self.observe("state_cli")
        rc, out, _ = self.stop()
        self.assertNotIn("[TDQ:LOG]", out)

    def test_touch_untracked_not_blocked(self):
        """Ghi đè y hệt byte / `touch` không phải là thay đổi repo."""
        self.dirty_repo()
        path = self.write("scratch.txt", "same\n")
        self.snapshot()
        st = os.stat(path)
        os.utime(path, ns=(st.st_atime_ns + 10 ** 9, st.st_mtime_ns + 10 ** 9))
        rc, out, _ = self.stop()
        self.assertNotIn("[TDQ:LOG]", out)

    def test_real_change_still_blocked(self):
        """Không hồi quy: sửa file thật bằng shell vẫn phải chặn."""
        self.dirty_repo()
        self.write("src/new.py", "print(1)\n")
        rc, out, _ = self.stop()
        self.assertIn("[TDQ:LOG]", out)
        self.assertIn("src/new.py", out)

    def test_block_logs_to_stderr(self):
        """§6 — quyết định chặn phải có dấu vết debug được."""
        self.dirty_repo()
        self.write("src/new.py", "print(1)\n")
        rc, out, err = self.stop()
        self.assertIn("[TDQ:LOG]", out)
        self.assertIn("stop_gate", err)

    def test_tdq_log_0_silences_stderr(self):
        self.dirty_repo()
        self.write("src/new.py", "print(1)\n")
        payload = load_fixture("stop.json", cwd=self.cwd, session_id=SESSION)
        rc, out, err = run_hook("stop_gate.py", payload, env={"TDQ_LOG": "0"})
        self.assertIn("[TDQ:LOG]", out)
        self.assertEqual(err, "")


PLAN_REL_DOD = os.path.join("docs", "tdq", "plan", "r1.md")
QC_REL_DOD = os.path.join("docs", "tdq", "qc", "r1.md")

PLAN_CON_O_TRONG = """## P1 — a
- [x] **T1.1** viec mot — Test: x
- [ ] **T1.2** viec hai — Test: x

## Definition of Done
- [x] Q1 dieu kien mot — lenh
- [ ] Q2 dieu kien hai — lenh
- [ ] Q3 dieu kien ba — lenh
"""

PLAN_TICK_DU = """## P1 — a
- [x] **T1.1** viec mot — Test: x

## Definition of Done
- [x] Q1 dieu kien mot — lenh
"""

PLAN_KHUON_CU = """## P1 — a
- [x] **T1.1** viec mot — Test: x

## Definition of Done
- Q1 dieu kien mot — lenh
- Q2 dieu kien hai — lenh
"""

QC_TOAN_PASS_DOD = """| # | Hang muc | Lenh | Ket qua | PASS/FAIL |
|---|---|---|---|---|
| Q1 | mot | lenh | ok | PASS |
| Q2 | hai | lenh | ok | PASS |
"""

QC_CO_FAIL_DOD = """| # | Hang muc | Lenh | Ket qua | PASS/FAIL |
|---|---|---|---|---|
| Q1 | mot | lenh | sai | FAIL |
"""


class TestDodNhac(StopGateBase):
    """[TDQ:DOD] — nhac (KHONG chan) khi dong so ma con o tick chua danh."""

    def _dung(self, plan=PLAN_CON_O_TRONG, qc=QC_TOAN_PASS_DOD, phase="report"):
        write_state(self.cwd, active_request="r1", lane="full", phase=phase,
                    plan_file=PLAN_REL_DOD)
        for rel, noi_dung in ((PLAN_REL_DOD, plan), (QC_REL_DOD, qc)):
            if noi_dung is None:
                continue
            duong = os.path.join(self.cwd, rel)
            os.makedirs(os.path.dirname(duong), exist_ok=True)
            with open(duong, "w", encoding="utf-8") as f:
                f.write(noi_dung)

    def test_dod_khong_bi_cat_khi_du_bon_nhac_khac(self):
        # `hints` bi cat con MAX_LINES dong: du bon nhac khac thi nhac dong so phai
        # dung dau, khong duoc la cai bi rot.
        self._dung()
        for code in ("TDQ:NEXT", "TDQ:STATE", "TDQ:APPROVE", "TDQ:GIT"):
            self.remind(code)
        _, out, _ = self.stop()
        text = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("[TDQ:DOD]", text)
        self.assertTrue(text.splitlines()[0].startswith("[TDQ:DOD]"))

    def test_dod_nhac_khi_dong_so_con_o_trong(self):
        self._dung()
        rc, out, _ = self.stop()
        self.assertEqual(rc, 0)
        self.assertIn("[TDQ:DOD]", out)

    def test_dod_nhac_neu_ca_so_task_lan_so_o_dod(self):
        self._dung()
        _, out, _ = self.stop()
        text = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("1 task(s)", text)
        self.assertIn("2 DoD line(s)", text)

    def test_dod_khong_chan_turn(self):
        self._dung()
        _, out, _ = self.stop()
        self.assertNotIn('"decision"', out)
        self.assertNotIn("block", out)

    def test_dod_im_o_phase_implement(self):
        self._dung(phase="implement")
        _, out, _ = self.stop()
        self.assertNotIn("[TDQ:DOD]", out)

    def test_dod_nhac_o_phase_idle(self):
        self._dung(phase="idle")
        _, out, _ = self.stop()
        self.assertIn("[TDQ:DOD]", out)

    def test_dod_im_khi_khuon_cu_khong_co_o_tick(self):
        self._dung(plan=PLAN_KHUON_CU)
        _, out, _ = self.stop()
        self.assertNotIn("[TDQ:DOD]", out)

    def test_dod_im_khi_tick_du(self):
        self._dung(plan=PLAN_TICK_DU)
        _, out, _ = self.stop()
        self.assertNotIn("[TDQ:DOD]", out)

    def test_dod_im_khi_qc_con_fail(self):
        self._dung(qc=QC_CO_FAIL_DOD)
        _, out, _ = self.stop()
        self.assertNotIn("[TDQ:DOD]", out)

    def test_dod_im_khi_chua_co_file_qc(self):
        self._dung(qc=None)
        _, out, _ = self.stop()
        self.assertNotIn("[TDQ:DOD]", out)

    def test_dod_im_khi_stop_hook_active(self):
        self._dung()
        _, out, _ = self.stop(stop_hook_active=True)
        self.assertEqual(out, "")

    def test_dod_ghi_log_neu_ly_do(self):
        self._dung()
        _, _, err = self.stop()
        self.assertIn("stop_gate:", err)
        self.assertIn("TDQ:DOD", err)

    def test_dod_im_khi_qc_timeout(self):
        qc = """| # | Hang muc | Lenh | Ket qua | PASS/FAIL |
|---|---|---|---|---|
| Q1 | mot | lenh | ok | TIMEOUT |
"""
        self._dung(qc=qc)
        _, out, _ = self.stop()
        self.assertNotIn("[TDQ:DOD]", out)

    def test_dod_im_khi_qc_missing(self):
        qc = """| # | Hang muc | Lenh | Ket qua | PASS/FAIL |
|---|---|---|---|---|
| Q1 | mot | lenh | ok | MISSING |
"""
        self._dung(qc=qc)
        _, out, _ = self.stop()
        self.assertNotIn("[TDQ:DOD]", out)

    def test_dod_im_khi_qc_unknown(self):
        qc = """| # | Hang muc | Lenh | Ket qua | PASS/FAIL |
|---|---|---|---|---|
| Q1 | mot | lenh | ok | UNKNOWN |
"""
        self._dung(qc=qc)
        _, out, _ = self.stop()
        self.assertNotIn("[TDQ:DOD]", out)

    def test_dod_nhac_khi_qc_4_cot_toan_pass(self):
        qc = """| # | Hang muc | Ket qua | Bang chung |
|---|---|---|---|
| Q1 | mot | PASS | ok |
"""
        self._dung(qc=qc)
        _, out, _ = self.stop()
        self.assertIn("[TDQ:DOD]", out)


class TestStopGateTick(StopGateBase):
    """[TDQ:TICK] — điểm chặn thứ hai: code đổi mà checkbox plan đứng yên.

    Rủi ro lớn nhất của hàng rào này là chặn oan (hook chạy user scope), nên số
    ca miễn trừ nhiều hơn hẳn số ca chặn.
    """

    PLAN_REL = "docs/tdq/plan/r1.md"
    CHUA_LAM = "- [ ] **T1** a — Test: x\n- [ ] **T2** b — Test: x\n"
    DANG_LAM = "- [~] **T1** a — Test: x\n- [ ] **T2** b — Test: x\n"
    XONG_HET = "- [x] **T1** a — Test: x\n- [x] **T2** b — Test: x\n"

    git = TestStopGateDiskEffects.git
    snapshot = TestStopGateDiskEffects.snapshot
    write = TestStopGateDiskEffects.write

    def dung(self, phase="implement", plan=CHUA_LAM, plan_file=PLAN_REL):
        """Turn hợp lệ về mặt log: có log, có ảnh chụp, có sửa code."""
        self.git("init", "-q")
        write_state(self.cwd, active_request="r1", lane="full", phase=phase,
                    plan_file=plan_file)
        if plan is not None:
            self.write(self.PLAN_REL, plan)
        self.write(self.today_log(), "# log\n")
        self.snapshot()
        self.write(self.today_log(), "## 10:00 — viec\n", mode="a")
        self.observe("log_written", path=self.today_log())
        self.observe("edit", path="src/a.py")
        self.write("src/a.py", "print(1)\n")

    def test_chan_khi_code_doi_ma_plan_dung_yen(self):
        self.dung()
        rc, out, err = self.stop()
        self.assertEqual(rc, 0)
        data = json.loads(out)
        self.assertEqual(data["decision"], "block")
        self.assertIn("[TDQ:TICK]", data["reason"])
        self.assertLessEqual(len(data["reason"]), 300)
        self.assertIn(self.PLAN_REL, err)          # T3.3: log truy vết

    def test_im_khi_plan_da_doi_trong_turn(self):
        self.dung()
        self.write(self.PLAN_REL, self.DANG_LAM)   # tick trong turn
        self.assertNotIn("TDQ:TICK", self.stop()[1])

    def test_im_khi_khong_co_file_plan(self):
        self.dung(plan=None)
        self.assertNotIn("TDQ:TICK", self.stop()[1])

    def test_im_khi_plan_da_xong_het(self):
        self.dung(plan=self.XONG_HET)
        self.assertNotIn("TDQ:TICK", self.stop()[1])

    def test_im_khi_phase_ngoai_implement_qc(self):
        self.dung(phase="report")
        self.assertNotIn("TDQ:TICK", self.stop()[1])

    def test_qc_van_chan(self):
        self.dung(phase="qc")
        self.assertIn("[TDQ:TICK]", self.stop()[1])

    def test_im_khi_khong_co_anh_chup(self):
        self.git("init", "-q")
        write_state(self.cwd, active_request="r1", lane="full", phase="implement",
                    plan_file=self.PLAN_REL)
        self.write(self.PLAN_REL, self.CHUA_LAM)
        self.write(self.today_log(), "# log\n")
        self.observe("log_written", path=self.today_log())
        self.observe("edit", path="src/a.py")
        self.assertNotIn("TDQ:TICK", self.stop()[1])

    def test_im_khi_stop_hook_active(self):
        """Cờ chống lặp tắt cổng TICK. Cổng UNFINISHED cố ý KHÔNG theo cờ đó."""
        self.dung()
        out = self.stop(stop_hook_active=True)[1]
        self.assertNotIn("TDQ:TICK", out)

    def test_im_khi_turn_khong_dong_code(self):
        self.git("init", "-q")
        write_state(self.cwd, active_request="r1", lane="full", phase="implement",
                    plan_file=self.PLAN_REL)
        self.write(self.PLAN_REL, self.CHUA_LAM)
        self.write(self.today_log(), "# log\n")
        self.snapshot()
        self.assertNotIn("TDQ:TICK", self.stop()[1])

    def test_thieu_log_thi_uu_tien_bao_log_truoc(self):
        self.git("init", "-q")
        write_state(self.cwd, active_request="r1", lane="full", phase="implement",
                    plan_file=self.PLAN_REL)
        self.write(self.PLAN_REL, self.CHUA_LAM)
        self.snapshot()
        self.observe("edit", path="src/a.py")
        data = json.loads(self.stop()[1])
        self.assertIn("[TDQ:LOG]", data["reason"])
        self.assertNotIn("[TDQ:TICK]", data["reason"])

    def test_log_service_tat_duoc_bang_bien_moi_truong(self):
        """Log bật mặc định (T3.3 đã khoá), TDQ_LOG=0 tắt log mà KHÔNG tắt chặn."""
        self.dung()
        payload = load_fixture("stop.json", cwd=self.cwd, session_id=SESSION)
        rc, out, err = run_hook("stop_gate.py", payload, env={"TDQ_LOG": "0"})
        self.assertEqual(rc, 0)
        self.assertIn("[TDQ:TICK]", out)
        self.assertNotIn("chặn TDQ:TICK", err)


class TestStopGateReprint(StopGateBase):
    """Lời chặn phải tự ra lệnh in LẠI NGUYÊN VĂN khối chat cuối.

    Stop chạy SAU khi model đã in xong đoạn text cuối turn, nên mỗi lần chặn là
    một lần model phải in thêm text mới — đoạn cũ tụt xuống và bị focus mode gập
    vào "N messages hidden". Mệnh lệnh in lại nằm ngay trong `reason` vì đó là
    thứ duy nhất tới đúng lúc bị chặn.
    """

    PLAN_REL = TestStopGateTick.PLAN_REL
    CHUA_LAM = TestStopGateTick.CHUA_LAM

    git = TestStopGateDiskEffects.git
    snapshot = TestStopGateDiskEffects.snapshot
    write = TestStopGateDiskEffects.write
    dung = TestStopGateTick.dung

    def reason(self, out):
        return json.loads(out)["reason"]

    def test_reprint_trong_loi_chan_log(self):
        write_state(self.cwd, active_request="r1", lane="full")
        self.observe("edit", path="src/fresh.py")
        reason = self.reason(self.stop()[1])
        self.assertIn("[TDQ:LOG]", reason)
        self.assertIn("reprint the last chat block VERBATIM", reason)
        self.assertLessEqual(len(reason), 300)

    def test_reprint_log_bao_dung_lenh_tdq_finish(self):
        """Không được bảo tự gõ mục "## HH:MM" — luật hiện hành cấm Edit tay log."""
        write_state(self.cwd, active_request="r1", lane="full")
        self.observe("edit", path="src/fresh.py")
        reason = self.reason(self.stop()[1])
        self.assertIn("tdq_finish.py", reason)
        self.assertNotIn("HH:MM", reason)

    def test_reprint_trong_loi_chan_tick(self):
        self.dung()
        reason = self.reason(self.stop()[1])
        self.assertIn("[TDQ:TICK]", reason)
        self.assertIn("reprint the last chat block VERBATIM", reason)
        self.assertLessEqual(len(reason), 300)

    def test_reprint_van_trong_tran_voi_duong_dan_dai(self):
        """Path dài bị cắt ở MAX_PATH_CHARS nên reason không thể vượt trần."""
        write_state(self.cwd, active_request="r1", lane="full")
        self.observe("edit", path="src/" + "z" * 400 + ".py")
        reason = self.reason(self.stop()[1])
        self.assertIn("reprint the last chat block VERBATIM", reason)
        self.assertLessEqual(len(reason), 300)



class TestUnfinishedDecision(unittest.TestCase):
    """B6-B12 of the flow chart: the pure branch that decides the [TDQ:UNFINISHED] block."""

    @staticmethod
    def _tick(**overrides):
        tick = {"path": "docs/tdq/plan/p.md", "exists": True, "sha": "abc",
                "has_doing": False, "all_done": False, "total": 5, "doing_count": 1,
                "dispatched_count": 0, "dispatched_ids": []}
        tick.update(overrides)
        return tick

    @staticmethod
    def _state(**overrides):
        state = {"phase": "implement", "lane": "full", "implement_pause": None}
        state.update(overrides)
        return state

    def test_unfinished_chan_ca_chinh(self):
        reason = stop_gate.unfinished_reason(self._state(), self._tick())
        self.assertIsNotNone(reason)
        self.assertIn("[TDQ:UNFINISHED]", reason)

    def test_unfinished_ngoai_phase(self):
        for phase in ("idle", "spec", "plan", "qc", "report"):
            self.assertIsNone(stop_gate.unfinished_reason(self._state(phase=phase), self._tick()))

    def test_unfinished_plan_xong(self):
        self.assertIsNone(stop_gate.unfinished_reason(self._state(), self._tick(all_done=True)))

    def test_unfinished_subagent(self):
        tick = self._tick(dispatched_count=1, dispatched_ids=["T2.1"])
        self.assertIsNone(stop_gate.unfinished_reason(self._state(), tick))

    def test_unfinished_tam_hoan(self):
        state = self._state(implement_pause={"ly_do": "thiếu khoá API", "at": "now", "by": "claude"})
        self.assertIsNone(stop_gate.unfinished_reason(state, self._tick()))

    def test_unfinished_thieu_bang_chung(self):
        self.assertIsNone(stop_gate.unfinished_reason(self._state(), self._tick(exists=False)))
        self.assertIsNone(stop_gate.unfinished_reason(self._state(), self._tick(total=0)))
        self.assertIsNone(stop_gate.unfinished_reason({}, self._tick()))

    def test_unfinished_noi_dung(self):
        reason = stop_gate.unfinished_reason(self._state(), self._tick(total=5), open_count=4)
        self.assertIn("4", reason)
        self.assertLessEqual(len(reason), 300)


class TestStopGateUnfinished(StopGateBase):
    """[TDQ:UNFINISHED] — the third block point: the turn ends while the plan is not finished."""

    PLAN_REL = "docs/tdq/plan/r1.md"
    CHUA_LAM = "- [ ] **T1** a — Test: x\n- [ ] **T2** b — Test: x\n"
    XONG_HET = "- [x] **T1** a — Test: x\n- [x] **T2** b — Test: x\n"
    DA_GIAO = "- [>] **T1** a — Test: x\n- [ ] **T2** b — Test: x\n"

    def write(self, rel, text):
        path = os.path.join(self.cwd, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def dung(self, phase="implement", plan=CHUA_LAM, **state_kw):
        """A turn that edits NOTHING — exactly the case the two older gates let through."""
        write_state(self.cwd, active_request="r1", lane="full", phase=phase,
                    plan_file=self.PLAN_REL, **state_kw)
        if plan is not None:
            self.write(self.PLAN_REL, plan)

    def test_unfinished_chan_luot_khong_sua_file(self):
        self.dung()
        rc, out, _ = self.stop()
        self.assertEqual(rc, 0)
        data = json.loads(out)
        self.assertEqual(data["decision"], "block")
        self.assertIn("[TDQ:UNFINISHED]", data["reason"])
        self.assertIn("T1", data["reason"])
        self.assertLessEqual(len(data["reason"]), 300)

    def test_unfinished_uu_tien_task_dang_lam(self):
        self.dung(plan="- [ ] **T1** a — Test: x\n- [~] **T2** b — Test: y\n")
        reason = json.loads(self.stop()[1])["reason"]
        self.assertIn("T2", reason)
        self.assertIn("Test: y", reason)

    def test_unfinished_task_id_dai_khong_vuot_tran(self):
        self.dung(plan="- [~] **T" + "x" * 400 + "** b — Test: x\n")
        self.assertLessEqual(len(json.loads(self.stop()[1])["reason"]), 300)

    def test_unfinished_chan_lap_khi_co_cua_bat(self):
        self.dung()
        rc, out, _ = self.stop(stop_hook_active=True)
        data = json.loads(out)
        self.assertEqual(data["decision"], "block")
        self.assertIs(data["stop_hook_active"], False)

    def test_unfinished_mien_khi_plan_xong(self):
        self.dung(plan=self.XONG_HET)
        rc, out, _ = self.stop()
        self.assertEqual(out, "")

    def test_unfinished_mien_khi_co_task_da_giao(self):
        self.dung(plan=self.DA_GIAO)
        rc, out, _ = self.stop()
        self.assertEqual(out, "")

    def test_unfinished_mien_khi_da_tam_hoan(self):
        self.dung(implement_pause={"ly_do": "chờ khoá API của user", "at": "n", "by": "claude"})
        rc, out, err = self.stop()
        self.assertNotIn('"decision"', out)
        self.assertIn("chờ khoá API của user", out + err)

    def test_unfinished_mien_ngoai_phase_implement(self):
        for phase in ("spec", "plan", "qc", "report", "idle"):
            with self.subTest(phase=phase):
                self.dung(phase=phase)
                rc, out, _ = self.stop()
                self.assertNotIn("[TDQ:UNFINISHED]", out)

    def test_unfinished_mien_khi_khong_co_plan(self):
        self.dung(plan=None)
        rc, out, _ = self.stop()
        self.assertNotIn("[TDQ:UNFINISHED]", out)


class TestUnfinishedTran(TestStopGateUnfinished):
    """The safety ceiling: three blocks with no checkbox movement and the gate steps down."""

    def test_unfinished_tran_ba_lan(self):
        self.dung()
        for lan in range(3):
            with self.subTest(lan=lan):
                self.assertIn("[TDQ:UNFINISHED]", self.stop()[1])
        out = self.stop()[1]
        self.assertNotIn("[TDQ:UNFINISHED]", out)
        self.assertIn("[TDQ:STUCK]", out)
        self.assertIn("T1", out)
        self.assertIn("2 open", out)

    def test_unfinished_tran_reset_khi_co_tien_trien(self):
        self.dung()
        for _ in range(2):
            self.stop()
        self.write(self.PLAN_REL, "- [x] **T1** a — Test: x\n- [ ] **T2** b — Test: x\n")
        self.assertIn("[TDQ:UNFINISHED]", self.stop()[1])
        self.assertIn("[TDQ:UNFINISHED]", self.stop()[1])
        self.assertIn("[TDQ:UNFINISHED]", self.stop()[1])
        self.assertNotIn("[TDQ:UNFINISHED]", self.stop()[1])


class TestUnfinishedImLang(TestStopGateUnfinished):
    """Every silent path: missing evidence must never turn into a block."""

    def test_unfinished_khong_co_state(self):
        self.write(self.PLAN_REL, self.CHUA_LAM)
        self.assertEqual(self.stop()[1], "")

    def test_unfinished_khong_co_active_request(self):
        write_state(self.cwd, active_request=None, lane="full", phase="implement",
                    plan_file=self.PLAN_REL)
        self.write(self.PLAN_REL, self.CHUA_LAM)
        self.assertEqual(self.stop()[1], "")

    def test_unfinished_plan_khong_doc_duoc(self):
        self.dung(plan=None)
        self.assertNotIn("[TDQ:UNFINISHED]", self.stop()[1])

    def test_unfinished_plan_khong_co_task_nao(self):
        self.dung(plan="# PLAN — chỉ có chữ, không có ô tick\n")
        self.assertNotIn("[TDQ:UNFINISHED]", self.stop()[1])


class TestUnfinishedLog(TestStopGateUnfinished):
    """Every block decision must say out loud what it was decided on."""

    def test_unfinished_log(self):
        self.dung()
        _, _, err = self.stop()
        self.assertIn("TDQ:UNFINISHED", err)
        self.assertIn("phase=implement", err)
        self.assertIn("open=2", err)
        self.assertIn(self.PLAN_REL, err)

    def test_unfinished_log_tat_duoc(self):
        self.dung()
        payload = load_fixture("stop.json", cwd=self.cwd, session_id=SESSION)
        _, out, err = run_hook("stop_gate.py", payload, env={"TDQ_LOG": "0"})
        self.assertIn("[TDQ:UNFINISHED]", out)
        self.assertNotIn("stop_gate:", err)


class TestStopOutsideRepoExemption(StopGateBase):
    """EV-008: parent-dir edits outside repo never trigger TDQ:LOG on Stop."""

    def test_ev008_outside_repo_edit_exempt_without_turn_start(self):
        write_state(self.cwd, active_request="2026-11-29-r3", lane="full", phase="spec")
        tdq_state.turn_log_append(self.cwd, "observe", session="s-out2",
                                  event="edit", path="../../../outside/scratch.txt")
        rc, out, err = run_hook("stop_gate.py", {"cwd": self.cwd, "session_id": "s-out2"})
        self.assertEqual(rc, 0, err)
        self.assertEqual(out, "")


if __name__ == "__main__":
    unittest.main()
