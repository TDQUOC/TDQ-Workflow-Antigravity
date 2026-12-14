"""A3 — tdq_state.py: default schema, CLI, protected keys, atomic write."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import helper
from helper import ROOT, run_state_cli, run_state_cli_in, read_state, write_state
from archify_artifacts import bind_document, build_manifest
import tdq_state


class TestState(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cwd = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def test_brief_file_dang_ky_duoc(self):
        """Brief là sản phẩm của bước phân tích — phải đăng ký được như spec/plan.

        Trước 2026-09-01 chỉ `spec_file` và `plan_file` có chỗ trong schema, nên brief
        của lane nhanh không đâu ghi lại đường dẫn.
        """
        self.assertIn("brief_file", tdq_state.default_state())
        self.assertIsNone(tdq_state.default_state()["brief_file"])
        run_state_cli(self.cwd, "init", "2026-09-01-2142-x", "quick")
        ma, _, err = run_state_cli(self.cwd, "set", "brief_file=docs/tdq/brief/x.md")
        self.assertEqual(ma, 0, err)
        self.assertEqual(read_state(self.cwd)["brief_file"], "docs/tdq/brief/x.md")

    def test_load_missing_returns_none(self):
        self.assertIsNone(tdq_state.load(self.cwd))

    def test_default_schema_keys(self):
        state = tdq_state.default_state()
        for key in ("active_request", "lane", "phase", "spec_file", "spec_approved",
                    "spec_sha256", "spec_approved_at", "plan_file", "plan_approved",
                    "plan_sha256", "plan_approved_at", "quick_approved",
                    "quick_approved_at", "implement_mode", "updated_at"):
            self.assertIn(key, state)
        self.assertEqual(state["phase"], "idle")

    def test_cli_init_and_get(self):
        rc, out, _ = run_state_cli(self.cwd, "init", "2026-07-27-0900-demo", "full")
        self.assertEqual(rc, 0)
        state = read_state(self.cwd)
        self.assertEqual(state["active_request"], "2026-07-27-0900-demo")
        self.assertEqual(state["lane"], "full")
        # 0.3.0: `get <key>` in giá trị trần (dễ dùng trong shell), không phải JSON.
        rc, out, _ = run_state_cli(self.cwd, "get", "lane")
        self.assertEqual(rc, 0)
        self.assertEqual(out, "full")

    def test_init_set_reset_in_mot_dong_khong_json(self):
        """Tối ưu token: init/set/reset mặc định in 1 dòng, không dump nguyên state."""
        for args in (("init", "2026-08-04-0900-demo", "quick"),
                     ("set", "phase=spec"),
                     ("reset",)):
            rc, out, _ = run_state_cli(self.cwd, *args)
            with self.subTest(cmd=args[0]):
                self.assertEqual(rc, 0)
                self.assertEqual(len(out.splitlines()), 1, f"{args[0]}: phải đúng 1 dòng")
                self.assertNotIn("{", out, f"{args[0]}: không được dump JSON")

    def test_co_co_json_thi_in_lai_nguyen_state(self):
        """Cần soi đầy đủ thì `--json` phải trả lại hành vi cũ."""
        rc, out, _ = run_state_cli(self.cwd, "init", "2026-08-04-0900-demo", "quick", "--json")
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out)["active_request"], "2026-08-04-0900-demo")
        rc, out, _ = run_state_cli(self.cwd, "set", "phase=spec", "--json")
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out)["phase"], "spec")

    def test_dong_tom_tat_co_du_request_lane_phase(self):
        run_state_cli(self.cwd, "init", "2026-08-04-0900-demo", "quick")
        run_state_cli(self.cwd, "approve", "quick", "--by", "ok")
        rc, out, _ = run_state_cli(self.cwd, "set", "phase=implement")
        self.assertEqual(rc, 0)
        for chunk in ("2026-08-04-0900-demo", "quick", "implement"):
            self.assertIn(chunk, out)

    def test_cli_set_roundtrip(self):
        run_state_cli(self.cwd, "init", "2026-08-04-0900-r1", "full")
        rc, _, _ = run_state_cli(self.cwd, "set", "phase=spec", "spec_file=docs/tdq/spec/x.md")
        self.assertEqual(rc, 0)
        state = read_state(self.cwd)
        self.assertEqual(state["phase"], "spec")
        self.assertEqual(state["spec_file"], "docs/tdq/spec/x.md")

    def test_cli_can_set_approval_keys(self):
        # SDD 2.0: WRITABLE_VIA_SET blocks direct approval/sha forgery while allowing implement_mode.
        run_state_cli(self.cwd, "init", "2026-08-04-0900-r1", "full")
        for pair in ("spec_approved=true", "plan_approved=true", "quick_approved=true",
                     "spec_sha256=abc", "plan_approved_at=now"):
            rc, _, _ = run_state_cli(self.cwd, "set", pair)
            self.assertNotEqual(rc, 0, f"{pair} must be blocked by WRITABLE_VIA_SET")
        rc, _, err = run_state_cli(self.cwd, "set", "implement_mode=main")
        self.assertEqual(rc, 0, err)
        state = read_state(self.cwd)
        self.assertFalse(state["spec_approved"])
        self.assertFalse(state["plan_approved"])
        self.assertFalse(state["quick_approved"])
        self.assertEqual(state["implement_mode"], "main")

    def test_cli_rejects_invalid_lane_phase_key(self):
        # 0.3.0 exit code: 2 = sai cú pháp lệnh; mọi vấn đề của state chỉ cảnh báo (0).
        run_state_cli(self.cwd, "init", "2026-08-04-0900-r1")
        self.assertEqual(run_state_cli(self.cwd, "set", "lane=turbo")[0], 2)
        self.assertEqual(run_state_cli(self.cwd, "set", "phase=deploy")[0], 2)
        self.assertEqual(run_state_cli(self.cwd, "set", "nonexistent=1")[0], 2)

    def test_load_backfills_missing_keys(self):
        # State ghi bởi schema cũ (thiếu previous_request) vẫn nạp được, không mất dữ liệu.
        os.makedirs(os.path.join(self.cwd, "docs", "tdq"), exist_ok=True)
        with open(os.path.join(self.cwd, "docs", "tdq", "state.json"), "w", encoding="utf-8") as f:
            json.dump({"schema_version": 1, "active_request": "cu", "lane": "full",
                       "phase": "implement"}, f)
        state = tdq_state.load(self.cwd)
        self.assertEqual(state["active_request"], "cu")
        self.assertEqual(state["phase"], "implement")
        self.assertIn("previous_request", state)
        self.assertIsNone(state["previous_request"])

    def test_init_over_unfinished_request_warns(self):
        run_state_cli(self.cwd, "init", "2026-08-04-0900-req-cu", "full")
        run_state_cli(self.cwd, "set", "phase=implement", "spec_file=docs/tdq/spec/x.md")
        rc, _, err = run_state_cli(self.cwd, "init", "2026-08-04-0910-req-moi", "quick")
        self.assertEqual(rc, 0)
        self.assertIn("Overwriting", err)
        self.assertIn("2026-08-04-0900-req-cu", err)
        state = read_state(self.cwd)
        self.assertEqual(state["active_request"], "2026-08-04-0910-req-moi")
        self.assertEqual(state["lane"], "quick")
        self.assertEqual(state["previous_request"], "2026-08-04-0900-req-cu")
        self.assertEqual(state["phase"], "analyze")

        rc_idle, _, _ = run_state_cli(self.cwd, "init", "2026-08-04-0915-req-idle", "full", "--phase", "idle")
        self.assertEqual(rc_idle, 0)
        self.assertEqual(read_state(self.cwd)["phase"], "idle")
        self.assertIsNone(state["spec_file"])
        self.assertIsNone(state["plan_file"])
        self.assertIsNone(state["implement_mode"])
        for key in ("spec_approved", "plan_approved", "quick_approved"):
            self.assertFalse(state[key], key)

    def test_init_clean_state_is_silent(self):
        rc, _, err = run_state_cli(self.cwd, "init", "2026-08-04-0920-req-dau", "quick")
        self.assertEqual(rc, 0)
        self.assertEqual(err, "")
        self.assertIsNone(read_state(self.cwd)["previous_request"])

    def test_init_over_finished_request_is_silent(self):
        run_state_cli(self.cwd, "init", "2026-08-04-0900-req-cu", "full", "--kind", "investigate")
        qc_p = os.path.join(self.cwd, "docs", "tdq", "qc", "2026-08-04-0900-req-cu.md")
        os.makedirs(os.path.dirname(qc_p), exist_ok=True)
        with open(qc_p, "w", encoding="utf-8") as f:
            f.write("# QC\nPASS\n")
        rc_rep, _, err_rep = run_state_cli(self.cwd, "set", "phase=report")
        self.assertEqual(rc_rep, 0, err_rep)
        rc, _, err = run_state_cli(self.cwd, "init", "2026-08-04-0910-req-moi", "quick")
        self.assertEqual(rc, 0)
        self.assertEqual(err, "")
        self.assertEqual(read_state(self.cwd)["previous_request"], "2026-08-04-0900-req-cu")

    def test_previous_request_is_settable(self):
        run_state_cli(self.cwd, "init", "2026-08-04-0900-r1", "full")
        # SDD 2.0: previous_request is system-managed via init, not directly writable via set
        rc, _, _ = run_state_cli(self.cwd, "set", "previous_request=r0")
        self.assertNotEqual(rc, 0)

    def test_load_backfills_approved_by(self):
        # state ghi bởi schema 2 (chưa có *_approved_by) vẫn nạp đủ, không mất dữ liệu
        os.makedirs(os.path.join(self.cwd, "docs", "tdq"), exist_ok=True)
        with open(os.path.join(self.cwd, "docs", "tdq", "state.json"), "w", encoding="utf-8") as f:
            json.dump({"schema_version": 2, "active_request": "cu", "lane": "full",
                       "phase": "plan", "spec_approved": True}, f)
        state = tdq_state.load(self.cwd)
        # Bản schema hiện hành, không ghim số: nâng schema là chuyện thường,
        # ca này chỉ khẳng định load() nâng cấp file cũ lên bản mới nhất.
        self.assertEqual(state["schema_version"],
                         tdq_state.default_state()["schema_version"])
        self.assertTrue(state["spec_approved"])
        for key in ("spec_approved_by", "plan_approved_by", "quick_approved_by"):
            self.assertIn(key, state)
            self.assertIsNone(state[key])

    def test_approve_writes_all_fields(self):
        run_state_cli(self.cwd, "init", "2026-08-04-0900-r1", "full")
        spec = os.path.join(self.cwd, "docs", "tdq", "spec", "x.md")
        os.makedirs(os.path.dirname(spec), exist_ok=True)
        with open(spec, "w", encoding="utf-8") as f:
            f.write("# spec\n")
        run_state_cli(self.cwd, "set", "spec_file=docs/tdq/spec/x.md")
        rc, out, err = run_state_cli(self.cwd, "approve", "spec", "--by", "duyệt spec")
        self.assertEqual(rc, 0, err)
        self.assertIn("Recorded", out)
        state = read_state(self.cwd)
        self.assertTrue(state["spec_approved"])
        self.assertIsNotNone(state["spec_approved_at"])
        self.assertEqual(state["spec_approved_by"], "duyệt spec")
        self.assertEqual(state["spec_sha256"], tdq_state.sha256_noi_dung(spec))

        plan = os.path.join(self.cwd, "docs", "tdq", "plan", "x.md")
        os.makedirs(os.path.dirname(plan), exist_ok=True)
        with open(plan, "w", encoding="utf-8") as f:
            f.write("# plan\n- [ ] **T1** demo — Test: `python3 -m unittest`\n")
        rc, _, err = run_state_cli(self.cwd, "set", "plan_file=docs/tdq/plan/x.md")
        rc, out, err = run_state_cli(self.cwd, "approve", "plan", "--mode", "main",
                                     "--by", "x" * 500)
        self.assertEqual(rc, 0, err)
        state = read_state(self.cwd)
        self.assertTrue(state["plan_approved"])
        self.assertEqual(state["implement_mode"], "main")
        self.assertEqual(len(state["plan_approved_by"]), 200)

    def test_reapprove_refreshes_sha256_after_file_changed(self):
        """Sửa spec trong lúc QC rồi xin duyệt lại phải ghi được — nếu không,
        cảnh báo "spec đã đổi sau khi duyệt" treo vĩnh viễn."""
        run_state_cli(self.cwd, "init", "2026-08-04-0900-r1", "full")
        spec = os.path.join(self.cwd, "docs", "tdq", "spec", "x.md")
        os.makedirs(os.path.dirname(spec), exist_ok=True)
        with open(spec, "w", encoding="utf-8") as f:
            f.write("# spec\n")
        run_state_cli(self.cwd, "set", "spec_file=docs/tdq/spec/x.md")
        run_state_cli(self.cwd, "approve", "spec", "--by", "duyệt spec")
        first = read_state(self.cwd)["spec_approved_at"]

        with open(spec, "a", encoding="utf-8") as f:
            f.write("\n## 7. Câu hỏi còn mở\n\n- thêm sau QC\n")
        rc, out, err = run_state_cli(self.cwd, "approve", "spec", "--by", "approve spec")
        self.assertEqual(rc, 0, err)
        self.assertIn("re-approval", out)
        state = read_state(self.cwd)
        self.assertEqual(state["spec_sha256"], tdq_state.sha256_noi_dung(spec))
        self.assertEqual(state["spec_approved_by"], "approve spec")
        # dấu thời gian chỉ tới giây nên duyệt lại trong cùng giây vẫn bằng nhau —
        # chỉ đòi không lùi về quá khứ.
        self.assertGreaterEqual(state["spec_approved_at"], first)

    def test_reapprove_unchanged_file_stays_idempotent(self):
        """File không đổi thì duyệt lại là lệnh thừa — không ghi đè dấu duyệt cũ."""
        run_state_cli(self.cwd, "init", "2026-08-04-0900-r1", "full")
        spec = os.path.join(self.cwd, "docs", "tdq", "spec", "x.md")
        os.makedirs(os.path.dirname(spec), exist_ok=True)
        with open(spec, "w", encoding="utf-8") as f:
            f.write("# spec\n")
        run_state_cli(self.cwd, "set", "spec_file=docs/tdq/spec/x.md")
        run_state_cli(self.cwd, "approve", "spec", "--by", "duyệt spec")
        first = read_state(self.cwd)["spec_approved_at"]
        rc, out, err = run_state_cli(self.cwd, "approve", "spec", "--by", "approve spec")
        self.assertEqual(rc, 0, err)
        self.assertIn("was already approved at", out)
        state = read_state(self.cwd)
        self.assertEqual(state["spec_approved_at"], first)
        self.assertEqual(state["spec_approved_by"], "duyệt spec")

    def test_approve_accepts_bare_mode(self):
        run_state_cli(self.cwd, "init", "2026-08-04-0900-r1", "full")
        run_state_cli(self.cwd, "approve", "spec", "--legacy")
        rc, _, err = run_state_cli(self.cwd, "approve", "plan", "--legacy", "subagent")
        self.assertEqual(rc, 0, err)
        self.assertEqual(read_state(self.cwd)["implement_mode"], "subagent")

    def test_mode_external_bi_tu_choi(self):
        """Nhánh external đã bỏ: mode này phải bị chặn, không âm thầm nhận."""
        run_state_cli(self.cwd, "init", "2026-08-04-0900-r1", "full")
        run_state_cli(self.cwd, "approve", "spec")
        rc, _, _ = run_state_cli(self.cwd, "approve", "plan", "--mode", "external",
                                 "--by", "duyệt plan mode external")
        self.assertNotEqual(rc, 0)
        self.assertIsNone(read_state(self.cwd)["implement_mode"])

    def test_mode_mentions_chi_con_main_subagent(self):
        for text in (tdq_state.USAGE, tdq_state.PHASE_TABLE["plan"]["cmd"],
                     " ".join(tdq_state.PHASE_TABLE["plan"]["checklist"])):
            self.assertNotIn("external", text)
        # Từ khi có phase `mode`, cổng chọn mode nằm ở hàng `mode`, không ở `plan`.
        self.assertIn("main", tdq_state.PHASE_TABLE["mode"]["cmd"])
        self.assertIn("subagent", tdq_state.PHASE_TABLE["mode"]["cmd"])

    def test_quick_report_transition_requires_report_before_idle(self):
        run_state_cli(self.cwd, "init", "2026-11-03-0715-express-report", "quick")
        run_state_cli(self.cwd, "approve", "quick", "--by", "duyệt nhanh")
        rc, _, err = run_state_cli(self.cwd, "set", "phase=idle")
        self.assertNotEqual(rc, 0, err)
        self.assertEqual(read_state(self.cwd)["phase"], "implement")
        qc_p = os.path.join(self.cwd, "docs", "tdq", "qc", "2026-11-03-0715-express-report.md")
        os.makedirs(os.path.dirname(qc_p), exist_ok=True)
        with open(qc_p, "w", encoding="utf-8") as f:
            f.write("# QC\nPASS\n")
        rc, _, err = run_state_cli(self.cwd, "set", "phase=report")
        self.assertEqual(rc, 0, err)
        self.assertEqual(tdq_state.phase_key(read_state(self.cwd)), "report")
        rc, _, err = run_state_cli(self.cwd, "set", "phase=idle")
        self.assertEqual(rc, 0, err)
        self.assertEqual(tdq_state.phase_key(read_state(self.cwd)), "idle")

    def test_approve_quick_moves_phase_to_implement(self):
        """A6: duyệt quick phải đẩy phase=implement để idle sau đó thành terminal."""
        run_state_cli(self.cwd, "init", "2026-08-04-0900-r1", "quick")
        run_state_cli(self.cwd, "approve", "quick", "--by", "duyệt quick")
        self.assertEqual(read_state(self.cwd)["phase"], "implement")

    def test_row_age_ok_bad_ts_types(self):
        """A18: ts kiểu số/None/thiếu không được crash hook."""
        self.assertFalse(tdq_state._row_age_ok({"ts": 123}))
        self.assertFalse(tdq_state._row_age_ok({"ts": None}))
        self.assertFalse(tdq_state._row_age_ok({}))

    def test_approve_is_idempotent(self):
        run_state_cli(self.cwd, "init", "2026-08-04-0900-r1", "quick")
        rc, _, err = run_state_cli(self.cwd, "approve", "quick", "--by", "duyệt quick")
        self.assertEqual(rc, 0, err)
        first_at = read_state(self.cwd)["quick_approved_at"]
        rc, out, err = run_state_cli(self.cwd, "approve", "quick")
        self.assertEqual(rc, 0, err)  # duyệt lần hai KHÔNG phải lỗi
        self.assertIn("was already approved at", out)
        self.assertEqual(read_state(self.cwd)["quick_approved_at"], first_at)

    def test_approve_warns_but_records(self):
        run_state_cli(self.cwd, "init", "2026-08-04-0900-r1", "quick")
        # SDD 2.0 default --strict blocks mismatched lane/missing spec; --legacy keeps opt-in warn behavior
        rc_strict, _, _ = run_state_cli(self.cwd, "approve", "plan", "--mode", "main", "--by", "ok plan")
        self.assertNotEqual(rc_strict, 0)
        rc, _, err = run_state_cli(self.cwd, "approve", "plan", "--legacy", "--mode", "main", "--by", "ok plan")
        self.assertEqual(rc, 0)
        self.assertIn("lane quick", err)
        self.assertIn("no spec approval is recorded", err)
        state = read_state(self.cwd)
        self.assertTrue(state["plan_approved"])
        self.assertEqual(state["implement_mode"], "main")

    def test_approve_rejects_bad_syntax(self):
        run_state_cli(self.cwd, "init", "2026-08-04-0900-r1", "full")
        self.assertEqual(run_state_cli(self.cwd, "approve")[0], 2)
        self.assertEqual(run_state_cli(self.cwd, "approve", "design")[0], 2)
        self.assertEqual(run_state_cli(self.cwd, "approve", "spec", "--mode", "turbo")[0], 2)
        self.assertFalse(read_state(self.cwd)["spec_approved"])

    def test_atomic_overwrite_keeps_valid_json(self):
        write_state(self.cwd, active_request="r1", lane="full")
        state = tdq_state.load(self.cwd)
        state["phase"] = "plan"
        tdq_state.save(self.cwd, state)
        with open(os.path.join(self.cwd, "docs", "tdq", "state.json"), encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["phase"], "plan")
        self.assertIsNotNone(data["updated_at"])
        leftovers = [n for n in os.listdir(os.path.join(self.cwd, "docs", "tdq")) if n.startswith(".state-")]
        self.assertEqual(leftovers, [])


class BamNoiDungTest(unittest.TestCase):
    """Đ1 — dấu niêm phong phải niêm phong Ý ĐỊNH, không niêm phong sổ sách.

    Đo được ở request 2026-08-18-2050: 2/7 ca "spec đổi sau khi duyệt" chỉ là đổi dòng
    `Trạng thái`/`Bản` ở đầu file, nội dung không đổi một chữ.
    """

    HEADER = ("# SPEC — demo\n\n"
              "Ngày: 2026-08-19 · Bản: 1.0 · Lane: full\n"
              "Trạng thái: CHỜ DUYỆT\n\n")
    THAN = "## 1. Mục tiêu\n- làm X\n\n## 6. QC\n- kiểm Y\n"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = os.path.join(self._tmp.name, "spec.md")

    def ghi(self, text):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)
        return tdq_state.sha256_noi_dung(self.path)

    def test_doi_dong_trang_thai_thi_sha_khong_doi(self):
        truoc = self.ghi(self.HEADER + self.THAN)
        sau = self.ghi(self.HEADER.replace("CHỜ DUYỆT", "ĐÃ DUYỆT 22:00") + self.THAN)
        self.assertEqual(truoc, sau)

    def test_doi_so_ban_thi_sha_khong_doi(self):
        truoc = self.ghi(self.HEADER + self.THAN)
        sau = self.ghi(self.HEADER.replace("Bản: 1.0", "Bản: 1.1") + self.THAN)
        self.assertEqual(truoc, sau)

    def test_doi_noi_dung_muc_danh_so_thi_sha_doi(self):
        """Cổng an toàn phải còn nguyên tác dụng — đây mới là thứ đáng chặn."""
        truoc = self.ghi(self.HEADER + self.THAN)
        sau = self.ghi(self.HEADER + self.THAN.replace("làm X", "làm X và Z"))
        self.assertNotEqual(truoc, sau)

    def test_them_muc_moi_thi_sha_doi(self):
        truoc = self.ghi(self.HEADER + self.THAN)
        sau = self.ghi(self.HEADER + self.THAN + "\n## 7. Thêm sau\n- mở rộng\n")
        self.assertNotEqual(truoc, sau)

    def test_file_khong_co_heading_thi_bam_ca_file(self):
        """Không có `##` nào → không suy được ranh giới, bám an toàn: băm tất."""
        truoc = self.ghi("chỉ một dòng\n")
        sau = self.ghi("chỉ một dòng khác\n")
        self.assertNotEqual(truoc, sau)


class TestProjectRootResolution(unittest.TestCase):
    """State phải luôn về MỘT file ở project root — chạy CLI từ thư mục con
    không được đẻ ra 'state bóng'."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self._tmp.name)
        self.sub = os.path.join(self.root, "frontend", "src")
        os.makedirs(self.sub)

    def tearDown(self):
        self._tmp.cleanup()

    def shadow_states(self):
        found = []
        for dirpath, _, files in os.walk(self.root):
            if "state.json" in files and dirpath.endswith(os.path.join("docs", "tdq")):
                found.append(os.path.relpath(dirpath, self.root))
        return sorted(found)

    def test_env_var_always_wins(self):
        os.makedirs(os.path.join(self.root, ".git"))
        env_dir = os.path.join(self.root, "elsewhere")
        os.makedirs(env_dir)
        self.assertEqual(os.path.realpath(tdq_state.resolve_project_dir(self.sub, env=env_dir)),
                         os.path.realpath(env_dir))

    def test_resolve_uses_git_root_from_subdir(self):
        os.makedirs(os.path.join(self.root, ".git"))
        self.assertEqual(os.path.realpath(tdq_state.resolve_project_dir(self.sub, env=None)),
                         self.root)

    def test_resolve_uses_existing_state_root(self):
        write_state(self.root, active_request="r1", lane="quick")
        self.assertEqual(os.path.realpath(tdq_state.resolve_project_dir(self.sub, env=None)),
                         self.root)

    def test_resolve_fallback_to_cwd(self):
        self.assertEqual(os.path.realpath(tdq_state.resolve_project_dir(self.sub, env=None)),
                         os.path.realpath(self.sub))

    def test_cli_from_subdir_writes_root_state(self):
        os.makedirs(os.path.join(self.root, ".git"))
        rc, out, err = run_state_cli_in(self.sub, "init", "2026-08-04-0900-r1", "quick")
        self.assertEqual(rc, 0, err)
        self.assertEqual(self.shadow_states(), [os.path.join("docs", "tdq")])
        self.assertEqual(read_state(self.root)["active_request"], "2026-08-04-0900-r1")
        self.assertIn("Project root", err)

        run_state_cli_in(self.sub, "approve", "quick", "--by", "ok")
        rc, _, err = run_state_cli_in(self.sub, "set", "phase=implement")
        self.assertEqual(rc, 0, err)
        self.assertEqual(read_state(self.root)["phase"], "implement")
        self.assertEqual(self.shadow_states(), [os.path.join("docs", "tdq")])

    def test_cli_warns_about_shadow_states(self):
        os.makedirs(os.path.join(self.root, ".git"))
        write_state(self.root, active_request="r1", lane="quick")
        write_state(os.path.join(self.root, "frontend"), active_request="r1", lane="quick")
        rc, _, err = run_state_cli_in(self.sub, "set", "phase=analyze")
        self.assertEqual(rc, 0)
        self.assertIn("state", err.lower())
        self.assertIn("frontend", err)


if __name__ == "__main__":
    unittest.main()


class CongDangChoTest(unittest.TestCase):
    """`cong_dang_cho` — cổng duyệt còn thiếu, tính theo ĐÚNG lane đang chạy.

    Trước bản này mỗi hook tự chọn cổng theo cách riêng; lane quick không có cổng
    `spec` nên `spec_approved` vĩnh viễn False và stop_gate nhắc oan mọi request.
    """

    def test_quick_chua_duyet_thi_ra_quick(self):
        self.assertEqual(tdq_state.cong_dang_cho({"lane": "quick"}), "quick")

    def test_quick_da_duyet_thi_khong_con_cong_nao(self):
        state = {"lane": "quick", "quick_approved": True}
        self.assertIsNone(tdq_state.cong_dang_cho(state))

    def test_full_neu_cong_gan_nhat_truoc(self):
        self.assertEqual(tdq_state.cong_dang_cho({"lane": "full"}), "spec")
        self.assertEqual(
            tdq_state.cong_dang_cho({"lane": "full", "spec_approved": True}), "plan")

    def test_full_duyet_du_thi_none(self):
        state = {"lane": "full", "spec_approved": True, "plan_approved": True}
        self.assertIsNone(tdq_state.cong_dang_cho(state))

    def test_full_khong_quan_tam_quick_approved(self):
        # Lane full mà `quick_approved` bị bật (state cũ, đổi lane giữa chừng) không
        # được che mất cổng spec/plan còn thiếu.
        state = {"lane": "full", "quick_approved": True}
        self.assertEqual(tdq_state.cong_dang_cho(state), "spec")

    def test_lane_rong_hay_la_thi_giu_thu_tu_cu(self):
        # State hỏng thì im lặng là bỏ lọt — rơi về đúng danh sách cũ.
        self.assertEqual(tdq_state.cong_dang_cho({}), "spec")
        self.assertEqual(tdq_state.cong_dang_cho({"lane": "linh tinh"}), "spec")
        self.assertEqual(
            tdq_state.cong_dang_cho({"lane": None, "spec_approved": True}), "plan")

    def test_state_none(self):
        self.assertEqual(tdq_state.cong_dang_cho(None), "spec")


class ChanWorktreeTest(unittest.TestCase):
    """T3.1 — cổng `qc` đóng khi sổ worktree còn dòng mở.

    Vì sao chặn ở đây mà không chỉ nhắc: QC là lúc cuối cùng còn ai nhìn vào request
    này. Qua được QC thì worktree thừa nằm lại vĩnh viễn, và đúng cái đó là thứ request
    này sinh ra để chặn.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = self.tmp.name
        self.addCleanup(self.tmp.cleanup)
        write_state(self.cwd, active_request="2026-08-22-1033-x", lane="full",
                    phase="implement", spec_approved=True, plan_approved=True, implement_mode="main")
        qc_p = os.path.join(self.cwd, "docs", "tdq", "qc", "2026-08-22-1033-x.md")
        os.makedirs(os.path.dirname(qc_p), exist_ok=True)
        with open(qc_p, "w", encoding="utf-8") as f:
            f.write("# QC\nPASS\n")

    def _so(self, noi_dung):
        duong = os.path.join(self.cwd, "docs", "tdq", "worktrees.json")
        os.makedirs(os.path.dirname(duong), exist_ok=True)
        with open(duong, "w", encoding="utf-8") as f:
            f.write(noi_dung)

    def _mot_dong_mo(self):
        return json.dumps({"schema": 1, "dong": [{
            "slug": "2026-08-22-1033-x", "ma_task": "T1.1",
            "nhanh": "tdq/2026-08-22-1033-x/t1.1",
            "duong_dan": os.path.join(self.cwd, ".tdq-worktrees", "x", "t1.1"),
            "tao_luc": "2026-08-22T10:00:00", "trang_thai": "mo", "dong_luc": None}]})

    def test_chan_worktree_con_mo_thi_khong_vao_qc(self):
        self._so(self._mot_dong_mo())
        rc, _out, err = run_state_cli(self.cwd, "set", "phase=qc")
        self.assertNotEqual(rc, 0)
        self.assertIn("T1.1", err)
        self.assertEqual(read_state(self.cwd)["phase"], "implement")

    def test_chan_worktree_khong_can_cho_phase_khac(self):
        self._so(self._mot_dong_mo())
        rc, _out, _err = run_state_cli(self.cwd, "set", "phase=report")
        self.assertEqual(rc, 0)

    def test_chan_worktree_so_rong_thi_qua(self):
        self._so(json.dumps({"schema": 1, "dong": []}))
        rc, _out, err = run_state_cli(self.cwd, "set", "phase=qc")
        self.assertEqual(rc, 0, err)

    def test_chan_worktree_khong_co_so_thi_qua(self):
        rc, _out, err = run_state_cli(self.cwd, "set", "phase=qc")
        self.assertEqual(rc, 0, err)

    def test_chan_worktree_so_hong_khong_chan_oan(self):
        """File hỏng là mất dữ liệu, không phải bằng chứng còn worktree — cấm chặn oan."""
        self._so("{ hong")
        rc, _out, err = run_state_cli(self.cwd, "set", "phase=qc")
        self.assertEqual(rc, 0, err)


class ModesJsonTest(unittest.TestCase):
    """T1.3 — `modes --json` là NGUỒN DUY NHẤT của cổng chọn mode.

    `chon_duoc` của mode `codex` đến từ một hàm TIÊM ĐƯỢC: state không được
    biết tầng Codex tồn tại (xem tests.test_kien_truc), nên phép kiểm ở đây
    tiêm cả hai chiều thay vì phụ thuộc máy có cài Codex hay không.
    """

    def test_ba_mode_du_bon_truong(self):
        rows = tdq_state.liet_ke_modes(kiem_codex=lambda: (True, ""))
        self.assertEqual([r["ma"] for r in rows], list(tdq_state.VALID_MODES))
        for r in rows:
            with self.subTest(ma=r["ma"]):
                self.assertEqual({"ma", "nhan", "chon_duoc", "ly_do"}, set(r))
                self.assertTrue(r["nhan"])

    def test_codex_song_thi_chon_duoc(self):
        rows = tdq_state.liet_ke_modes(kiem_codex=lambda: (True, ""))
        codex = [r for r in rows if r["ma"] == "codex"][0]
        self.assertTrue(codex["chon_duoc"])

    def test_codex_chua_cai_thi_khong_chon_duoc_kem_ly_do(self):
        rows = tdq_state.liet_ke_modes(
            kiem_codex=lambda: (False, "chưa cài `codex` trên máy này"))
        codex = [r for r in rows if r["ma"] == "codex"][0]
        self.assertFalse(codex["chon_duoc"])
        self.assertTrue(codex["ly_do"].strip(),
                        "không chọn được thì PHẢI nói vì sao")

    def test_hai_mode_kia_luon_chon_duoc(self):
        rows = tdq_state.liet_ke_modes(kiem_codex=lambda: (False, "x"))
        for r in rows:
            if r["ma"] != "codex":
                with self.subTest(ma=r["ma"]):
                    self.assertTrue(r["chon_duoc"])
                    self.assertEqual(r["ly_do"], "")

    def test_lenh_modes_json_chay_duoc(self):
        with tempfile.TemporaryDirectory() as cwd:
            proc = subprocess.run(
                [sys.executable, os.path.join(ROOT, "scripts", "tdq_state.py"),
                 "modes", "--json"],
                capture_output=True, encoding="utf-8", text=True, timeout=60,
                env=dict(os.environ, TDQ_PROJECT_DIR=cwd))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            rows = json.loads(proc.stdout)
            self.assertEqual([r["ma"] for r in rows], list(tdq_state.VALID_MODES))


class WorkKindAndInvestigateV2Test(unittest.TestCase):
    """M1 contracts for work_kind, escalate-to-build, telemetry, Archify waiver, and spec drift."""

    SLUG_NEW = "2026-11-21-0217-inv-v2-demo"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cwd = self._tmp.name
        self.addCleanup(self._tmp.cleanup)

    def _run_raw(self, *args, log=None):
        env = dict(os.environ, TDQ_PROJECT_DIR=self.cwd)
        if log is None:
            env.pop("TDQ_LOG", None)
        else:
            env["TDQ_LOG"] = log
        return subprocess.run(
            [sys.executable, os.path.join(ROOT, "scripts", "tdq_state.py"), *args],
            check=False,
            capture_output=True,
            encoding="utf-8",
            text=True,
            timeout=60,
            env=env,
        )

    def _write_doc(self, rel, text):
        path = Path(self.cwd) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def _bind_archify(self, doc_rel, man_rel, art_rel):
        doc_path = Path(self.cwd) / doc_rel
        man_path = Path(self.cwd) / man_rel
        art_path = Path(self.cwd) / art_rel
        art_path.parent.mkdir(parents=True, exist_ok=True)
        man_path.parent.mkdir(parents=True, exist_ok=True)
        art_path.write_text("<html>report</html>", encoding="utf-8")
        cand_path = Path(self.cwd) / "cand.md"
        cand_path.write_text("candidate", encoding="utf-8")
        manifest = build_manifest(
            project=self.cwd,
            document=doc_path,
            candidate=cand_path,
            artifact=art_path,
            receipt={"ok": True},
            evidence_kind="planned",
            request=self.SLUG_NEW,
            lane="quick",
            source_paths=[],
        )
        man_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        bind_document(doc_path, man_path)

    def test_default_schema_has_work_kind_build_and_schema_6(self):
        state = tdq_state.default_state()
        self.assertEqual(state["schema_version"], 6)
        self.assertEqual(state["work_kind"], "build")
        self.assertEqual(tdq_state.VALID_WORK_KINDS, ("build", "investigate"))
        self.assertEqual(tdq_state.WORK_KIND_MAC_DINH, "build")

    def test_normalize_work_kind_aliases_and_fail_closed_warn(self):
        inv_aliases = (
            "research", "analysis", "audit", "debug-rca", "rca", "report",
            "phan-tich", "dieu-tra", "nghien-cuu", "investigate", "  Debug-RCA ",
        )
        build_aliases = ("build", "code", "dev", "feature", "  FEATURE ")
        with mock.patch("tdq_state._warn") as warned:
            for alias in inv_aliases:
                with self.subTest(alias=alias):
                    self.assertEqual(tdq_state.normalize_work_kind(alias), "investigate")
            for alias in build_aliases:
                with self.subTest(alias=alias):
                    self.assertEqual(tdq_state.normalize_work_kind(alias), "build")
            self.assertFalse(warned.called)

        for bad in ("", "   ", "unknown", None, 42, ["investigate"]):
            with self.subTest(bad=repr(bad)), mock.patch("tdq_state._warn") as warned:
                self.assertEqual(tdq_state.normalize_work_kind(bad), "build")
                self.assertTrue(warned.called, f"expected _warn for {bad!r}")

    def test_work_kind_hieu_luc_legacy_silent_vs_invalid_warns(self):
        with mock.patch("tdq_state._warn") as warned:
            self.assertEqual(tdq_state.work_kind_hieu_luc(None), "build")
            self.assertEqual(tdq_state.work_kind_hieu_luc({}), "build")
            self.assertEqual(tdq_state.work_kind_hieu_luc({"work_kind": None}), "build")
            self.assertEqual(tdq_state.work_kind_hieu_luc({"work_kind": "research"}), "investigate")
            self.assertFalse(warned.called)

        with mock.patch("tdq_state._warn") as warned:
            self.assertEqual(tdq_state.work_kind_hieu_luc({"work_kind": "invalid"}), "build")
            self.assertTrue(warned.called)

    def test_cli_init_with_kind_flag_and_invalid_kind(self):
        rc, _, err = run_state_cli(self.cwd, "init", self.SLUG_NEW, "full", "--kind", "investigate")
        self.assertEqual(rc, 0, err)
        self.assertEqual(read_state(self.cwd)["work_kind"], "investigate")

        rc, _, err = run_state_cli(self.cwd, "init", self.SLUG_NEW, "quick", "--kind", "debug-rca")
        self.assertEqual(rc, 0, err)
        self.assertEqual(read_state(self.cwd)["work_kind"], "investigate")

        rc, _, _ = run_state_cli(self.cwd, "init", self.SLUG_NEW, "full", "--kind", "bogus")
        self.assertEqual(rc, 2)

    def test_set_work_kind_allowed_in_analyze_and_locked_midflight(self):
        run_state_cli(self.cwd, "init", self.SLUG_NEW, "full")
        run_state_cli(self.cwd, "set", "phase=analyze")
        rc, _, err = run_state_cli(self.cwd, "set", "work_kind=investigate")
        self.assertEqual(rc, 0, err)
        self.assertEqual(read_state(self.cwd)["work_kind"], "investigate")

        # Switching investigate -> build during spec/plan/mode/implement/qc via `set` is refused.
        for phase in ("spec", "plan", "mode", "implement", "qc"):
            write_state(
                self.cwd, active_request=self.SLUG_NEW, lane="full",
                phase=phase, work_kind="investigate",
            )
            rc, _, err = run_state_cli(self.cwd, "set", "work_kind=build")
            self.assertEqual(rc, 2, f"expected refusal in phase={phase}: {err}")
            self.assertIn("escalate-to-build", err)
            self.assertEqual(read_state(self.cwd)["work_kind"], "investigate")

        # Also refused in quick/idle once approved, and build -> investigate past analyze.
        write_state(
            self.cwd, active_request=self.SLUG_NEW, lane="quick",
            phase="idle", work_kind="investigate", quick_approved=True,
        )
        rc, _, err = run_state_cli(self.cwd, "set", "work_kind=build")
        self.assertEqual(rc, 2, err)
        self.assertIn("escalate-to-build", err)

        write_state(
            self.cwd, active_request=self.SLUG_NEW, lane="full",
            phase="implement", work_kind="build", spec_approved=True,
        )
        rc2, _, _ = run_state_cli(self.cwd, "set", "work_kind=investigate")
        self.assertEqual(rc2, 2)
        self.assertEqual(read_state(self.cwd)["work_kind"], "build")

    def test_escalate_to_build_validation_state_and_logging(self):
        # Fails closed when no active request.
        rc, _, _ = run_state_cli(self.cwd, "escalate-to-build", "--by", "need code fix")
        self.assertNotEqual(rc, 0)

        run_state_cli(self.cwd, "init", self.SLUG_NEW, "full", "--kind", "investigate")
        # Fails closed when --by is missing or blank.
        self.assertEqual(run_state_cli(self.cwd, "escalate-to-build")[0], 2)
        self.assertEqual(run_state_cli(self.cwd, "escalate-to-build", "--by", "   ")[0], 2)

        write_state(
            self.cwd,
            active_request=self.SLUG_NEW,
            lane="full",
            phase="implement",
            work_kind="investigate",
            spec_approved=True,
            plan_approved=True,
            implement_mode="main",
        )
        proc = self._run_raw("escalate-to-build", "--by", "fix root cause in parser", "--json", log="1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertRegex(proc.stderr, r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
        self.assertIn("escalate-to-build:", proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["work_kind"], "build")
        self.assertFalse(payload["plan_approved"])
        self.assertEqual(payload["phase"], "plan")
        self.assertEqual(payload["phase_history"][-1]["phase"], "plan")
        self.assertEqual(payload["escalated_from_investigate"]["by"], "fix root cause in parser")
        self.assertFalse(payload["escalated_from_investigate"]["inline_fix"])

        # --inline-fix preserves plan_approved and stays quiet with TDQ_LOG=0.
        write_state(
            self.cwd,
            active_request=self.SLUG_NEW,
            lane="full",
            phase="implement",
            work_kind="investigate",
            spec_approved=True,
            plan_approved=True,
            implement_mode="main",
        )
        proc2 = self._run_raw("escalate-to-build", "--by", "tiny 1-line fix", "--inline-fix", log="0")
        self.assertEqual(proc2.returncode, 0, proc2.stderr)
        self.assertEqual(proc2.stderr, "")
        state2 = read_state(self.cwd)
        self.assertEqual(state2["work_kind"], "build")
        self.assertTrue(state2["plan_approved"])
        self.assertEqual(state2["phase"], "implement")
        self.assertTrue(state2["escalated_from_investigate"]["inline_fix"])

    def test_cli_approve_records_implement_and_mode_phase_history(self):
        # 1) approve plan --mode main records implement in phase_history
        run_state_cli(self.cwd, "init", self.SLUG_NEW, "full")
        run_state_cli(self.cwd, "approve", "spec", "--legacy", "--by", "ok", "--bo-qua-archify", "test")
        run_state_cli(self.cwd, "approve", "plan", "--legacy", "--mode", "main", "--by", "ok plan")
        hist1 = [m["phase"] for m in read_state(self.cwd)["phase_history"]]
        self.assertIn("implement", hist1)

        # 2) approve plan without mode records "mode", then settling mode records "implement"
        run_state_cli(self.cwd, "init", self.SLUG_NEW, "full")
        run_state_cli(self.cwd, "approve", "spec", "--legacy", "--by", "ok", "--bo-qua-archify", "test")
        run_state_cli(self.cwd, "approve", "plan", "--legacy", "--by", "ok plan")
        hist_mode = [m["phase"] for m in read_state(self.cwd)["phase_history"]]
        self.assertEqual(hist_mode[-1], "mode")
        run_state_cli(self.cwd, "approve", "plan", "--legacy", "--mode", "subagent", "--by", "use subagent")
        hist2 = [m["phase"] for m in read_state(self.cwd)["phase_history"]]
        self.assertEqual(hist2[-2:], ["mode", "implement"])

        # 3) approve quick records implement in phase_history
        run_state_cli(self.cwd, "init", self.SLUG_NEW, "quick")
        run_state_cli(self.cwd, "approve", "quick", "--legacy", "--by", "ok", "--bo-qua-archify", "test")
        hist3 = [m["phase"] for m in read_state(self.cwd)["phase_history"]]
        self.assertIn("implement", hist3)

    def test_archify_gate_waived_for_investigate_pre_approval_but_idle_enforced(self):
        spec_rel = f"docs/tdq/spec/{self.SLUG_NEW}.md"
        self._write_doc(spec_rel, "# Spec\n\n## 1. Goal\nInvestigate.\n")

        # Control: build fails without preview manifest.
        run_state_cli(self.cwd, "init", self.SLUG_NEW, "full", "--kind", "build")
        run_state_cli(self.cwd, "set", "phase=spec", f"spec_file={spec_rel}")
        rc_build, _, _ = run_state_cli(self.cwd, "approve", "spec", "--by", "ok")
        self.assertNotEqual(rc_build, 0)

        # Investigate passes approve spec without preview manifest, leaves archify_bo_qua None.
        run_state_cli(self.cwd, "init", self.SLUG_NEW, "full", "--kind", "investigate")
        run_state_cli(self.cwd, "set", "phase=spec", f"spec_file={spec_rel}")
        rc_inv, _, err_inv = run_state_cli(self.cwd, "approve", "spec", "--by", "ok")
        self.assertEqual(rc_inv, 0, err_inv)
        st = read_state(self.cwd)
        self.assertTrue(st["spec_approved"])
        self.assertIsNone(st["archify_bo_qua"])

        # Quick investigate also skips pre-approval flow manifest.
        run_state_cli(self.cwd, "init", self.SLUG_NEW, "quick", "--kind", "investigate")
        self._write_doc(
            f"docs/tdq/plan/{self.SLUG_NEW}.md",
            "# QUICK — inv demo\nLane: quick\n\n- [ ] **T1** check\n",
        )
        rc_q, _, err_q = run_state_cli(self.cwd, "approve", "quick", "--by", "ok")
        self.assertEqual(rc_q, 0, err_q)
        self.assertTrue(read_state(self.cwd)["quick_approved"])

        # Report gate at idle is NOT bypassed for investigate (express enters report first).
        self._write_doc(f"docs/tdq/qc/{self.SLUG_NEW}.md", "# QC\nPASS\n")
        run_state_cli(self.cwd, "set", "phase=report")
        rep_rel = f"docs/tdq/reports/{self.SLUG_NEW}.md"
        self._write_doc(
            rep_rel,
            "# Report\n\n## Before request\nA.\n\n## After request\nB.\n\n"
            "## What was tested\nC.\n\n## Test result\nPASS.\n",
        )
        rc_idle_fail, _, err_idle_fail = run_state_cli(self.cwd, "set", "phase=idle")
        self.assertNotEqual(rc_idle_fail, 0)
        self.assertIn("Archify", err_idle_fail)

        self._bind_archify(
            rep_rel,
            f"docs/tdq/reports/{self.SLUG_NEW}.manifest.json",
            f"docs/tdq/reports/{self.SLUG_NEW}.html",
        )
        rc_idle_ok, _, err_idle = run_state_cli(self.cwd, "set", "phase=idle")
        self.assertEqual(rc_idle_ok, 0, err_idle)
        self.assertEqual(read_state(self.cwd)["phase"], "idle")

    def test_next_headline_and_state_md_show_work_kind(self):
        inv_state = write_state(
            self.cwd, active_request=self.SLUG_NEW, lane="full", phase="implement", work_kind="investigate"
        )
        head_inv = tdq_state.next_headline(self.cwd, inv_state)
        self.assertIn("· kind:inv", head_inv)
        md_inv = tdq_state.render_state_md(self.cwd, inv_state)
        self.assertIn("| Work kind | investigate |", md_inv)
        self.assertLessEqual(len(md_inv.splitlines()), 30)

        build_state = write_state(
            self.cwd, active_request=self.SLUG_NEW, lane="full", phase="implement", work_kind="build"
        )
        head_build = tdq_state.next_headline(self.cwd, build_state)
        self.assertNotIn("kind:inv", head_build)
        md_build = tdq_state.render_state_md(self.cwd, build_state)
        self.assertIn("| Work kind | build |", md_build)
        self.assertLessEqual(len(md_build.splitlines()), 30)

    def test_spec_drifted_and_cong_dang_cho(self):
        spec_rel = f"docs/tdq/spec/{self.SLUG_NEW}.md"
        header = "# SPEC\n\nStatus: PENDING\n\n"
        body = "## 1. Goal\nInvestigate A.\n"
        spec_path = self._write_doc(spec_rel, header + body)

        run_state_cli(self.cwd, "init", self.SLUG_NEW, "full", "--kind", "investigate")
        run_state_cli(self.cwd, "set", "phase=spec", f"spec_file={spec_rel}")
        run_state_cli(self.cwd, "approve", "spec", "--by", "ok")
        rc_pl, _, err_pl = run_state_cli(self.cwd, "approve", "plan", "--legacy", "--mode", "main", "--by", "ok")
        self.assertEqual(rc_pl, 0, err_pl)
        state = read_state(self.cwd)

        self.assertFalse(tdq_state.spec_drifted(self.cwd, state))
        self.assertIsNone(tdq_state.cong_dang_cho(state, cwd=self.cwd))

        # Bookkeeping header edit above ## does not trigger drift.
        spec_path.write_text(header.replace("PENDING", "APPROVED") + body, encoding="utf-8")
        self.assertFalse(tdq_state.spec_drifted(self.cwd, state))
        self.assertIsNone(tdq_state.cong_dang_cho(state, cwd=self.cwd))

        # Real body edit triggers drift and surfaces "spec" gate.
        spec_path.write_text(header + body + "\nAdded requirement.\n", encoding="utf-8")
        self.assertTrue(tdq_state.spec_drifted(self.cwd, state))
        self.assertEqual(tdq_state.cong_dang_cho(state, cwd=self.cwd), "spec")
        self.assertEqual(
            tdq_state.cong_dang_cho(
                {"lane": "full", "spec_approved": True, "plan_approved": True, "spec_drifted": True}
            ),
            "spec",
        )
        # Lane quick has no spec gate.
        self.assertIsNone(
            tdq_state.cong_dang_cho(
                {"lane": "quick", "quick_approved": True, "spec_approved": True, "spec_drifted": True},
                cwd=self.cwd,
            )
        )


class DomainAndZeroDowngradeLockTest(unittest.TestCase):
    """P1 T2.2: v6 domain_id/downgrade_locked fields and zero-downgrade lock."""

    SLUG = "2026-11-26-0210-domain-lock"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cwd = self._tmp.name
        self.addCleanup(self._tmp.cleanup)

    def _run_raw(self, *args, log="0"):
        env = dict(os.environ, TDQ_PROJECT_DIR=self.cwd, TDQ_LOG=log)
        return subprocess.run(
            [
                sys.executable,
                "-X",
                "utf8",
                os.path.join(ROOT, "scripts", "tdq_state.py"),
                *args,
            ],
            check=False,
            capture_output=True,
            encoding="utf-8",
            text=True,
            timeout=60,
            env=env,
        )

    def test_default_state_and_legacy_v6_backfill(self):
        defaults = tdq_state.default_state()
        self.assertEqual(defaults["schema_version"], 6)
        self.assertIn("domain_id", defaults)
        self.assertIsNone(defaults["domain_id"])
        self.assertIn("downgrade_locked", defaults)
        self.assertIs(defaults["downgrade_locked"], False)

        tdq_dir = Path(self.cwd) / "docs" / "tdq"
        tdq_dir.mkdir(parents=True, exist_ok=True)
        (tdq_dir / "state.json").write_text(
            json.dumps(
                {
                    "schema_version": 6,
                    "active_request": self.SLUG,
                    "lane": "full",
                    "phase": "analyze",
                    "work_kind": "investigate",
                    "custom_tag": "keep-me",
                    "downgrade_locked": None,
                }
            ),
            encoding="utf-8",
        )
        loaded = tdq_state.load(self.cwd)
        self.assertEqual(loaded["schema_version"], 6)
        self.assertIsNone(loaded["domain_id"])
        self.assertIs(loaded["downgrade_locked"], False)
        self.assertEqual(loaded["custom_tag"], "keep-me")

    def test_set_domain_id_allowed_before_approval_and_with_override(self):
        run_state_cli(self.cwd, "init", self.SLUG, "full", "--kind", "investigate")
        run_state_cli(self.cwd, "set", "phase=analyze")

        proc = self._run_raw("set", "domain_id=research-rca", log="0")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, "")
        self.assertEqual(read_state(self.cwd)["domain_id"], "research-rca")

        rc_peer, _, err_peer = run_state_cli(
            self.cwd, "set", "domain_id=pm-ba-content"
        )
        self.assertEqual(rc_peer, 0, err_peer)
        self.assertEqual(read_state(self.cwd)["domain_id"], "pm-ba-content")

        override_dir = Path(self.cwd) / "docs" / "tdq" / "domains"
        override_dir.mkdir(parents=True, exist_ok=True)
        (override_dir / "security-audit.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "domain_id": "security-audit",
                    "title": "Security Audit",
                    "default_work_kind": "investigate",
                    "allow_downgrade": False,
                    "escalate_on_code_edit": True,
                }
            ),
            encoding="utf-8",
        )
        rc_ov, _, err_ov = run_state_cli(
            self.cwd, "set", "domain_id=security-audit"
        )
        self.assertEqual(rc_ov, 0, err_ov)
        self.assertEqual(read_state(self.cwd)["domain_id"], "security-audit")

        for bad in ("unknown-pack", "null", "true", ""):
            with self.subTest(bad=bad):
                rc_bad, _, _ = run_state_cli(self.cwd, "set", f"domain_id={bad}")
                self.assertNotEqual(rc_bad, 0)
                self.assertEqual(
                    read_state(self.cwd)["domain_id"], "security-audit"
                )

    def test_escalate_to_build_sets_code_build_and_locks_downgrade(self):
        write_state(
            self.cwd,
            active_request=self.SLUG,
            lane="full",
            phase="implement",
            work_kind="investigate",
            domain_id="research-rca",
            downgrade_locked=False,
            spec_approved=True,
            plan_approved=True,
            implement_mode="main",
        )
        proc = self._run_raw(
            "escalate-to-build", "--by", "fix bug", "--json", log="1"
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertRegex(
            proc.stderr, r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}"
        )
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["schema_version"], 6)
        self.assertEqual(payload["work_kind"], "build")
        self.assertEqual(payload["domain_id"], "code-build")
        self.assertIs(payload["downgrade_locked"], True)

        write_state(
            self.cwd,
            active_request=self.SLUG,
            lane="full",
            phase="implement",
            work_kind="build",
            domain_id="research-rca",
            downgrade_locked=False,
            spec_approved=True,
            plan_approved=True,
        )
        proc_dom = self._run_raw(
            "escalate-to-build", "--by", "need code edit", "--inline-fix", log="0"
        )
        self.assertEqual(proc_dom.returncode, 0, proc_dom.stderr)
        self.assertEqual(proc_dom.stderr, "")
        state_dom = read_state(self.cwd)
        self.assertEqual(state_dom["work_kind"], "build")
        self.assertEqual(state_dom["domain_id"], "code-build")
        self.assertIs(state_dom["downgrade_locked"], True)

    def test_zero_downgrade_lock_blocks_domain_work_kind_and_unlock(self):
        write_state(
            self.cwd,
            active_request=self.SLUG,
            lane="full",
            phase="implement",
            work_kind="investigate",
            domain_id="research-rca",
            spec_approved=True,
            plan_approved=True,
        )
        rc, _, err = run_state_cli(
            self.cwd, "escalate-to-build", "--by", "fix bug", "--inline-fix"
        )
        self.assertEqual(rc, 0, err)

        for target in ("research-rca", "pm-ba-content", "ops-checklist"):
            with self.subTest(target=target):
                rc_d, _, err_d = run_state_cli(
                    self.cwd, "set", f"domain_id={target}"
                )
                self.assertNotEqual(rc_d, 0)
                self.assertTrue(err_d.strip())
                self.assertEqual(read_state(self.cwd)["domain_id"], "code-build")

        rc_same, _, err_same = run_state_cli(
            self.cwd, "set", "domain_id=code-build"
        )
        self.assertEqual(rc_same, 0, err_same)

        rc_wk, _, err_wk = run_state_cli(
            self.cwd, "set", "work_kind=investigate"
        )
        self.assertNotEqual(rc_wk, 0)
        self.assertTrue(err_wk.strip())
        self.assertEqual(read_state(self.cwd)["work_kind"], "build")

        rc_unlock, _, _ = run_state_cli(
            self.cwd, "set", "downgrade_locked=false"
        )
        self.assertNotEqual(rc_unlock, 0)
        self.assertIs(read_state(self.cwd)["downgrade_locked"], True)

        rc_atomic, _, _ = run_state_cli(
            self.cwd, "set", "phase=qc", "domain_id=research-rca"
        )
        self.assertNotEqual(rc_atomic, 0)
        after = read_state(self.cwd)
        self.assertEqual(after["phase"], "implement")
        self.assertEqual(after["domain_id"], "code-build")

    def test_direct_validators_reject_downgrade_without_mutating_state(self):
        locked_analyze = {
            "active_request": self.SLUG,
            "lane": "full",
            "phase": "analyze",
            "work_kind": "build",
            "domain_id": "code-build",
            "downgrade_locked": True,
        }
        with self.assertRaises(SystemExit) as ctx_wk:
            tdq_state._validate_work_kind_set(locked_analyze, "investigate")
        self.assertNotEqual(ctx_wk.exception.code, 0)
        self.assertEqual(locked_analyze["work_kind"], "build")

        escalated_only = {
            "active_request": self.SLUG,
            "lane": "full",
            "phase": "analyze",
            "work_kind": "build",
            "escalated_from_investigate": {"by": "ok", "at": "now"},
            "downgrade_locked": False,
        }
        with self.assertRaises(SystemExit) as ctx_esc:
            tdq_state._validate_work_kind_set(escalated_only, "investigate")
        self.assertNotEqual(ctx_esc.exception.code, 0)
        self.assertEqual(escalated_only["work_kind"], "build")

        with self.assertRaises(SystemExit) as ctx_dom:
            tdq_state._validate_domain_id_set(
                self.cwd, locked_analyze, "research-rca"
            )
        self.assertNotEqual(ctx_dom.exception.code, 0)
        self.assertEqual(locked_analyze["domain_id"], "code-build")

        locked_non_code = {
            "active_request": self.SLUG,
            "lane": "full",
            "phase": "analyze",
            "work_kind": "investigate",
            "domain_id": "research-rca",
            "downgrade_locked": True,
        }
        with self.assertRaises(SystemExit) as ctx_peer:
            tdq_state._validate_domain_id_set(
                self.cwd, locked_non_code, "pm-ba-content"
            )
        self.assertNotEqual(ctx_peer.exception.code, 0)
        self.assertEqual(locked_non_code["domain_id"], "research-rca")

        midflight_build = {
            "active_request": self.SLUG,
            "lane": "full",
            "phase": "implement",
            "work_kind": "build",
            "domain_id": None,
            "downgrade_locked": False,
        }
        with self.assertRaises(SystemExit) as ctx_mid:
            tdq_state._validate_domain_id_set(
                self.cwd, midflight_build, "research-rca"
            )
        self.assertNotEqual(ctx_mid.exception.code, 0)
        self.assertIsNone(midflight_build["domain_id"])


class ReadOnlyShadowSkipTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cwd = self._tmp.name
        write_state(self.cwd, active_request="2026-11-28-0900-demo", lane="quick", phase="analyze")

    def tearDown(self):
        self._tmp.cleanup()

    def test_read_only_commands_skip_find_shadow_states(self):
        import contextlib
        import io

        orig_cwd = os.getcwd()
        os.chdir(self.cwd)
        try:
            with mock.patch.dict(os.environ, {"TDQ_PROJECT_DIR": self.cwd, "TDQ_LOG": "0"}), \
                    mock.patch.object(tdq_state, "find_shadow_states", return_value=[]) as mock_find:
                for argv in (
                    ["get"],
                    ["get", "phase"],
                    ["next"],
                    ["modes"],
                    ["phases-doc"],
                    ["lech", "list"],
                    ["lech-spec", "list", "--json"],
                ):
                    with contextlib.redirect_stdout(io.StringIO()):
                        tdq_state.cli(argv)
                self.assertEqual(mock_find.call_count, 0)
                with contextlib.redirect_stdout(io.StringIO()):
                    tdq_state.cli(["set", "phase=analyze"])
                self.assertEqual(mock_find.call_count, 1)
        finally:
            os.chdir(orig_cwd)

