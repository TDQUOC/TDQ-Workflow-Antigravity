"""P5 — mỗi rule của scripts/doc_lint.py có 1 fixture bẩn + 1 fixture sạch.

Lint là thứ duy nhất chặn doc trôi về dạng văn xuôi mà model nhỏ đọc sai, nên
chính nó phải được kiểm: rule bắt đúng cái cần bắt và KHÔNG báo nhầm cái sạch.
"""
import os
import subprocess
import sys
import tempfile
import unittest

from helper import ROOT

LINT = os.path.join(ROOT, "scripts", "doc_lint.py")

sys.path.insert(0, os.path.join(ROOT, "scripts"))
import doc_lint  # đọc hằng CONTRACT_FIELDS trực tiếp


class LintBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def write(self, name, text, skill=None):
        """Ghi fixture. `skill` → đặt vào skills/<skill>/SKILL.md giả để R6/R7 soi."""
        path = os.path.join(self.tmp.name, *( [skill] if skill else [] ), name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def lint(self, *paths):
        proc = subprocess.run([sys.executable, LINT, *paths],
                              check=False, capture_output=True, encoding="utf-8", text=True)
        return proc.returncode, proc.stdout

    def assert_hits(self, path, rule):
        code, out = self.lint(path)
        self.assertEqual(code, 1, f"phải báo vi phạm:\n{out}")
        self.assertIn(f"[{rule}]", out, out)

    def assert_clean(self, path):
        code, out = self.lint(path)
        self.assertEqual(code, 0, f"fixture sạch mà vẫn báo:\n{out}")


class MissingPathTest(LintBase):
    """A19/A20 — path không tồn tại phải báo lỗi tử tế + exit ≠0."""

    def _lint_err(self, *paths):
        proc = subprocess.run([sys.executable, LINT, *paths],
                              check=False, capture_output=True, encoding="utf-8", text=True)
        return proc.returncode, proc.stdout, proc.stderr

    def test_missing_path_no_md_suffix_exit_nonzero(self):
        # A19: trước đây collect() bỏ lặng path ma không đuôi .md → exit 0
        code, _, err = self._lint_err("/duong/dan/khong/ton/tai")
        self.assertNotEqual(code, 0)
        self.assertIn("not found", err)

    def test_missing_md_file_friendly_message(self):
        # A20: path ma đuôi .md phải ra message, không traceback thô
        code, _, err = self._lint_err("/duong/dan/khong/ton/tai.md")
        self.assertNotEqual(code, 0)
        self.assertNotIn("Traceback", err)
        self.assertIn("not found", err)

    def test_mixed_missing_and_real_still_reports_missing(self):
        real = self.write("ok.md", "# Doc\n\nNội dung ngắn.\n")
        code, _, err = self._lint_err(real, "/duong/dan/ma.md")
        self.assertNotEqual(code, 0)
        self.assertIn("not found", err)


class DocLintTest(LintBase):
    # ------------------------------------------------------------ khung chạy
    def test_runner_and_allow_comment(self):
        self.assertEqual(self.lint()[0], 2, "không có đối số → exit 2")
        dirty = "# T\n\n## Các bước\n\n1. Một\n3. Ba\n"
        self.assert_hits(self.write("dirty.md", dirty), "R1")
        allowed = "# T\n\n## Các bước\n\n1. Một\n<!-- doc-lint: allow R1 -->\n3. Ba\n"
        self.assert_clean(self.write("allowed.md", allowed))
        # allow sai mã thì không tắt được rule
        wrong = "# T\n\n## Các bước\n\n1. Một\n<!-- doc-lint: allow R4 -->\n3. Ba\n"
        self.assert_hits(self.write("wrong.md", wrong), "R1")

    # ------------------------------------------------------------------- R1
    def test_r1(self):
        self.assert_hits(self.write("a.md", "# T\n\n## Các bước\n\n1. Một\n1. Lại một\n"), "R1")
        self.assert_clean(self.write("b.md", "# T\n\n## Các bước\n\n1. Một\n2. Hai\n3. Ba\n"))
        # ngoài mục "Các bước" thì số bước tự do
        self.assert_clean(self.write("c.md", "# T\n\n## Ghi chú\n\n1. Một\n5. Năm\n"))

    # ------------------------------------------------------------------- R2
    def test_r2(self):
        self.assert_hits(self.write("a.md", "# T\n\nChạy python3 scripts/tdq_state.py next.\n"), "R2")
        self.assert_clean(self.write("b.md", "# T\n\n```\npython3 scripts/tdq_state.py next\n```\n"))

    def test_r2_table_and_inline_ok(self):
        table = "# T\n\n| phase | lệnh |\n|---|---|\n| spec | python3 scripts/tdq_state.py next |\n"
        self.assert_clean(self.write("t.md", table))
        inline = "# T\n\nChạy `python3 scripts/tdq_state.py next` rồi làm theo.\n"
        self.assert_clean(self.write("i.md", inline))

    # ------------------------------------------------------------------- R3
    def test_r3(self):
        body = "---\nname: tdq-spec\n---\n\n# S\n\n## Các bước\n\n1. Làm gì đó.\n"
        self.assert_hits(self.write("SKILL.md", body + "\nreferences/spec-template.md\n",
                                    skill="tdq-spec"), "R3")
        ok = body + "\nreferences/spec-template.md\n\nXong khi: xong.\nBước kế tiếp: sang plan.\n"
        self.assert_clean(self.write("SKILL.md", ok, skill="tdq-spec"))

    # ------------------------------------------------------------------- R4
    def test_r4_scoped(self):
        self.assert_hits(self.write("a.md", "# T\n\n## Các bước\n\n1. Làm nếu cần.\n"), "R4")
        # ngoài mục bước/luật → không soát
        self.assert_clean(self.write("b.md", "# T\n\n## Ghi chú\n\nLàm nếu cần.\n"))
        # có `→` làm rõ ngay sau → tha
        self.assert_clean(self.write("c.md",
                                     "# T\n\n## Các bước\n\n1. Làm nếu cần.\n   Rỗng → bỏ qua.\n"))

    # ------------------------------------------------------------------- R5
    def test_r5(self):
        long_sentence = "một hai ba bốn năm " * 10 + "kết."
        self.assert_hits(self.write("a.md", f"# T\n\n{long_sentence}\n"), "R5")
        self.assert_clean(self.write("b.md", "# T\n\nCâu ngắn. Câu ngắn nữa.\n"))

    def test_allow_r5_ngay_tren_doan(self):
        """Cửa thoát chuẩn phải im được R5.

        Bug cũ: rule_r5 gom dòng liền nhau thành một buffer nên nuốt luôn dòng
        comment. `state["start"]` trỏ vào comment, `allowed()` soi lên dòng TRÊN
        comment và không thấy gì — cửa thoát vô hiệu, câu còn dài thêm.
        """
        long_sentence = "một hai ba bốn năm " * 10 + "kết."
        text = f"# T\n\n<!-- doc-lint: allow R5 -->\n{long_sentence}\n"
        self.assert_clean(self.write("allow5.md", text))

    def test_allow_r5_khong_lan_sang_doan_khac(self):
        """Miễn trừ chỉ cho đúng đoạn ngay dưới, không miễn cả file."""
        long_sentence = "một hai ba bốn năm " * 10 + "kết."
        text = (f"# T\n\n<!-- doc-lint: allow R5 -->\n{long_sentence}\n\n"
                f"{long_sentence}\n")
        self.assert_hits(self.write("allow5b.md", text), "R5")

    def test_r5_khong_dem_chu_trong_chu_thich_html(self):
        """Nhãn `i18n-allow` cuối dòng là ghi chú cho người sửa file, không phải câu
        văn. Đếm nó vào R5 thì mỗi nhãn đội thêm ~8 từ và câu sạch bị báo oan."""
        dau = "một hai ba bốn năm " * 6
        nhan = "<!-- i18n-allow: tên chuẩn viết bằng ngôn ngữ mặc định -->"
        # Nhãn nằm cuối dòng ĐẦU, câu còn chạy tiếp sang dòng sau — đúng cảnh thật.
        self.assert_clean(self.write("cmt5.md", f"# T\n\n{dau}{nhan}\nsáu bảy tám.\n"))

    # ------------------------------------------------------------------- R6
    def test_r6(self):
        self.assert_hits(self.write("big.md", "# T\n" + "dòng\n" * 600), "R6")
        head = "---\nname: tdq-status\n---\n\nXong khi: x.\nBước kế tiếp: y.\n"
        over = head + "ghi chú\n" * 100
        self.assert_hits(self.write("SKILL.md", over, skill="tdq-status"), "R6")
        self.assert_clean(self.write("SKILL.md", head, skill="tdq-status"))

    # ------------------------------------------------------------------- R7
    def test_r7(self):
        body = "---\nname: tdq-plan\n---\n\nXong khi: x.\nBước kế tiếp: y.\n"
        self.assert_hits(self.write("SKILL.md", body, skill="tdq-plan"), "R7")
        ok = body + "\nKhuôn: [references/plan-template.md](references/plan-template.md)\n"
        self.assert_clean(self.write("SKILL.md", ok, skill="tdq-plan"))
        # skill không sinh file cho user thì không đòi template
        self.assert_clean(self.write("SKILL.md", body, skill="tdq-status"))

    # ------------------------------------------------------------- repo thật
    def test_repo_docs_clean(self):
        code, out = self.lint(os.path.join(ROOT, "skills"))
        self.assertEqual(code, 0, f"doc trong repo còn vi phạm lint:\n{out}")


if __name__ == "__main__":
    unittest.main()


SPEC_3B_OK = """# SPEC — X

## 3b. Năng lực & công cụ

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `dataviz` | built-in | DÙNG | vẽ biểu đồ đầu ra #2 |
| `graphify` | user | KHÔNG | khác lĩnh vực |
| `tdq-intake` | plugin:tdq-workflow | NỀN | workflow đang chạy |
"""

PLAN_CONTRACT_OK = """# PLAN — X

- [ ] **T1.1** Vẽ biểu đồ — Test: chạy lệnh Kiểm
  - Dùng: `dataviz`
  - Để: chọn dạng biểu đồ, nạp skill TRƯỚC bước đỏ.
  - Ra: `src/chart.tsx`.
  - Kiểm: `test -f src/chart.tsx`
  - Không dùng cho: layout trang.

## Cụm song song

Một cụm vì chỉ có một task.
"""

# Bản KHÔNG có mục cụm song song — dùng cho ca đỏ của luật mới (2026-08-18).
PLAN_THIEU_CUM = PLAN_CONTRACT_OK.split("## Cụm song song")[0]


class ContractFieldsTest(unittest.TestCase):
    """Hợp đồng skill còn 5 trường: `Dùng` + 4 trường bắt buộc (bỏ `Nạp` 2026-08-09)."""

    def test_nap_khong_con_bat_buoc(self):
        self.assertNotIn("Nạp", doc_lint.CONTRACT_FIELDS)

    def test_dung_bon_truong_bat_buoc(self):
        self.assertEqual(("Để", "Ra", "Kiểm", "Không dùng cho"),
                         doc_lint.CONTRACT_FIELDS)


class R8Test(LintBase):
    """R8 chỉ soi file nằm trong thư mục tên `spec/`."""

    def test_r8_missing_3b(self):
        self.assert_hits(self.write(os.path.join("spec", "a.md"), "# SPEC\n\n## 1. X\n"), "R8")

    def test_r8_outside_spec_dir_ignored(self):
        self.assert_clean(self.write("a.md", "# SPEC\n\n## 1. X\n"))

    def test_r8_empty_table(self):
        text = "# S\n\n## 3b. Năng lực & công cụ\n\n| Skill | Nguồn | Phán quyết | Ghi chú |\n|---|---|---|---|\n"
        self.assert_hits(self.write(os.path.join("spec", "b.md"), text), "R8")

    def test_r8_bad_decision(self):
        text = SPEC_3B_OK.replace("| built-in | DÙNG |", "| built-in | CÓ THỂ |")
        self.assert_hits(self.write(os.path.join("spec", "c.md"), text), "R8")

    def test_r8_custom_reason(self):
        text = SPEC_3B_OK.replace("khác lĩnh vực", "thấy không thích")
        self.assert_hits(self.write(os.path.join("spec", "d.md"), text), "R8")

    def test_r8_clean(self):
        self.assert_clean(self.write(os.path.join("spec", "e.md"), SPEC_3B_OK))

    def test_r8_file_level_allow(self):
        """Spec viết trước 0.3.3: 1 dòng allow ở bất kỳ đâu miễn cả rule cho file đó."""
        text = "# SPEC cũ\n<!-- doc-lint: allow R8 -->\n\n## 1. X\n"
        self.assert_clean(self.write(os.path.join("spec", "f.md"), text))


class TdqDocsScopeTest(LintBase):
    """R1–R7 viết cho doc HƯỚNG DẪN. Output của workflow chỉ chịu R8."""

    def test_output_workflow_khong_chiu_r5(self):
        long_sentence = "một hai ba bốn năm " * 10 + "kết."
        path = self.write(os.path.join("docs", "tdq", "brief", "x.md"),
                          f"# Brief\n\n{long_sentence}\n")
        self.assert_clean(path)

    def test_output_workflow_khong_chiu_r2(self):
        # lệnh trần giữa văn bản: R2 bắt ở skills/, nhưng brief là biên bản
        path = self.write(os.path.join("docs", "tdq", "brief", "y.md"),
                          "# Brief\n\nĐã chạy python3 scripts/tdq_state.py next.\n")
        self.assert_clean(path)

    def test_spec_van_chiu_r8(self):
        path = self.write(os.path.join("docs", "tdq", "spec", "z.md"),
                          "# SPEC\n\n## 1. X\n")
        self.assert_hits(path, "R8")

    def test_working_log_khong_chiu_r2(self):
        # working log trích nguyên văn lệnh đã chạy — sửa để chiều R2 là làm sai biên bản
        path = self.write(os.path.join("docs", "workinglog", "2026-08-08.md"),
                          "# Log\n\nĐã chạy python3 -m unittest discover -q.\n")
        self.assert_clean(path)

    def test_ngoai_docs_tdq_van_chiu_r5(self):
        long_sentence = "một hai ba bốn năm " * 10 + "kết."
        path = self.write(os.path.join("skills", "x", "note.md"),
                          f"# T\n\n{long_sentence}\n")
        self.assert_hits(path, "R5")


class PairTest(LintBase):
    """--pair <spec> <plan>: mỗi DÙNG ở §3b phải có khối hợp đồng đủ 6 trường."""

    def pair(self, spec_text, plan_text):
        spec = self.write(os.path.join("spec", "s.md"), spec_text)
        plan = self.write(os.path.join("plan", "p.md"), plan_text)
        proc = subprocess.run([sys.executable, LINT, "--pair", spec, plan],
                              check=False, capture_output=True, encoding="utf-8", text=True)
        return proc.returncode, proc.stdout

    def test_pair_ok(self):
        code, out = self.pair(SPEC_3B_OK, PLAN_CONTRACT_OK)
        self.assertEqual(code, 0, out)

    def test_pair_missing_field_named(self):
        plan = PLAN_CONTRACT_OK.replace("  - Kiểm: `test -f src/chart.tsx`\n", "")
        code, out = self.pair(SPEC_3B_OK, plan)
        self.assertEqual(code, 1)
        self.assertIn("Kiểm", out)
        self.assertIn("dataviz", out)

    def test_pair_dung_without_block(self):
        code, out = self.pair(SPEC_3B_OK, "# PLAN — X\n\n- [ ] **T1.1** Không hợp đồng gì\n")
        self.assertEqual(code, 1)
        self.assertIn("dataviz", out)

    def test_pair_nen_khong_need_no_block(self):
        """NỀN và KHÔNG không đòi hợp đồng — chỉ DÙNG mới đòi."""
        spec = SPEC_3B_OK.replace("| built-in | DÙNG | vẽ biểu đồ đầu ra #2 |",
                                  "| built-in | KHÔNG | khác lĩnh vực |")
        code, out = self.pair(spec, "# PLAN — X\n\n- [ ] **T1.1** Trơn\n\n## Cụm song song\n\nMột cụm.\n")
        self.assertEqual(code, 0, out)

    def test_pair_bad_argc(self):
        proc = subprocess.run([sys.executable, LINT, "--pair", "mot-file"],
                              check=False, capture_output=True, encoding="utf-8", text=True)
        self.assertEqual(proc.returncode, 2)

    def test_pair_ok_with_mcp_label(self):
        """Nhãn `(mcp)` cuối dòng `- Dùng:` (cú pháp chuẩn) không được làm sai tên skill."""
        plan = PLAN_CONTRACT_OK.replace("  - Dùng: `dataviz`\n", "  - Dùng: `dataviz` (mcp)\n")
        code, out = self.pair(SPEC_3B_OK, plan)
        self.assertEqual(code, 0, out)


RULE_3_MUC_OK = """# Luật mẫu

## Khi nào áp dụng

- Thấy file đuôi `.py` trong danh sách file đổi.

## Làm gì

1. Chạy `ruff check <file>`.
2. Sửa từng dòng ruff báo, chạy lại đến khi sạch.

## Tự kiểm

- `ruff check <file>` exit 0.
"""
RULE_THIEU_MUC = RULE_3_MUC_OK.replace("## Tự kiểm", "## Ghi chú")


SPEC_LANE_FULL_CO_2B = SPEC_3B_OK.replace(
    "# SPEC — X\n",
    "# SPEC — X\n\nNgày: 2026-08-18 · Bản: 1.0 · Lane: full\n\n## 2b. Ranh giới module\n\n"
    "| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào |\n|---|---|---|---|\n"
    "| lõi | `a.py` | không | 1 |\n")

SPEC_LANE_FULL_THIEU_2B = SPEC_3B_OK.replace(
    "# SPEC — X\n", "# SPEC — X\n\nNgày: 2026-08-18 · Bản: 1.0 · Lane: full\n")

SPEC_LANE_QUICK_THIEU_2B = SPEC_3B_OK.replace(
    "# SPEC — X\n", "# SPEC — X\n\nNgày: 2026-08-18 · Bản: 1.0 · Lane: quick\n")


class R10Test(LintBase):
    """R10 — spec lane full phải có mục ranh giới module, để plan có sẵn đường cắt."""

    def test_r10_lane_full_thieu_2b(self):
        path = os.path.join("spec", "full-thieu.md")
        self.assert_hits(self.write(path, SPEC_LANE_FULL_THIEU_2B), "R10")

    def test_r10_lane_full_co_2b_sach(self):
        path = os.path.join("spec", "full-du.md")
        self.assert_clean(self.write(path, SPEC_LANE_FULL_CO_2B))

    def test_r10_lane_quick_khong_soi(self):
        """Lane quick cố ý bỏ mục này — báo ở đây là báo nhầm."""
        path = os.path.join("spec", "quick.md")
        self.assert_clean(self.write(path, SPEC_LANE_QUICK_THIEU_2B))

    def test_r10_allow_muc_file_cho_spec_cu(self):
        """Spec viết trước khi có R10 dán 1 dòng allow là qua — y hệt cơ chế của R8.

        Dòng allow dùng mã hai chữ số, nên regex ALLOW phải nhận `R\\d+` chứ không
        phải `R\\d`; đây là chỗ dễ vỡ nhất của luật này.
        """
        text = SPEC_LANE_FULL_THIEU_2B.replace(
            "# SPEC — X\n", "# SPEC — X\n\n<!-- doc-lint: allow R10 -->\n")
        self.assert_clean(self.write(os.path.join("spec", "cu.md"), text))

    def test_r10_allow_kem_ly_do_van_duoc(self):
        """Dòng allow được ghi kèm lý do; không cho thì người ta dán allow trần, mất vết."""
        text = SPEC_LANE_FULL_THIEU_2B.replace(
            "# SPEC — X\n",
            "# SPEC — X\n\n<!-- doc-lint: allow R10 — spec viết trước luật này -->\n")
        self.assert_clean(self.write(os.path.join("spec", "cu-ly-do.md"), text))

    def test_r10_ngoai_thu_muc_spec_khong_soi(self):
        self.assert_clean(self.write("ngoai.md", SPEC_LANE_FULL_THIEU_2B))

    def test_r10_investigate_spec_exempts_2b_while_build_still_fails(self):
        build_path = self.write(
            os.path.join("docs", "tdq", "spec", "2026-11-21-0100-build.md"),
            SPEC_LANE_FULL_THIEU_2B.replace("Lane: full", "Lane: full · Work kind: build"),
        )
        inv_path = self.write(
            os.path.join("docs", "tdq", "spec", "2026-11-21-0100-inv.md"),
            SPEC_LANE_FULL_THIEU_2B.replace("Lane: full", "Lane: full · Work kind: investigate"),
        )
        build_err = doc_lint.lint_file(build_path)
        inv_err = doc_lint.lint_file(inv_path)
        self.assertTrue(any("[R10]" in e for e in build_err), build_err)
        self.assertFalse(any("[R10]" in e for e in inv_err), inv_err)

    def test_is_investigate_doc_header_edges(self):
        self.assertTrue(doc_lint._is_investigate_doc(["# SPEC", "Ngày: 2026-11-21 · work kind: INVESTIGATE"]))
        self.assertFalse(doc_lint._is_investigate_doc(["# SPEC", "```", "Work kind: investigate", "```"]))
        self.assertFalse(doc_lint._is_investigate_doc(["# SPEC"] + ["line"] * 16 + ["Work kind: investigate"]))
        self.assertFalse(doc_lint._is_investigate_doc(["# SPEC", "Work kind: build | investigate"]))
        self.assertFalse(doc_lint._is_investigate_doc(["# SPEC", "Work kind: build"]))


class PairCumSongSongTest(LintBase):
    """Plan phải luôn có mục `## Cụm song song` — modular là thuộc tính của tài liệu."""

    def _pair(self, plan_text):
        spec = self.write(os.path.join("spec", "s.md"), SPEC_3B_OK)
        plan = self.write("p.md", plan_text)
        proc = subprocess.run([sys.executable, LINT, "--pair", spec, plan],
                              check=False, capture_output=True, encoding="utf-8", text=True)
        return proc.returncode, proc.stdout

    def test_pair_plan_thieu_cum_song_song(self):
        code, out = self._pair(PLAN_THIEU_CUM)
        self.assertEqual(code, 1, out)
        self.assertIn("Cụm song song", out)

    def test_pair_plan_du_cum_song_song(self):
        code, out = self._pair(PLAN_CONTRACT_OK)
        self.assertEqual(code, 0, out)


class R9Test(LintBase):
    """R9 chỉ soi soul.md + references/rules/ — khuôn 3 mục cho model yếu nhất."""

    def test_r9_soul_thieu_muc(self):
        self.assert_hits(self.write("soul.md", RULE_THIEU_MUC), "R9")

    def test_r9_rules_dir_thieu_muc(self):
        path = os.path.join("references", "rules", "python.md")
        self.assert_hits(self.write(path, RULE_THIEU_MUC), "R9")

    def test_r9_du_muc_sach(self):
        self.assert_clean(self.write("soul.md", RULE_3_MUC_OK))
        self.assert_clean(
            self.write(os.path.join("references", "rules", "go.md"), RULE_3_MUC_OK))

    def test_r9_ngoai_pham_vi_khong_soi(self):
        self.assert_clean(self.write("huong-dan.md", RULE_THIEU_MUC))

    def test_r9_clean_code_thieu_muc(self):
        """Luật clean code mất phần kiểm bằng lệnh (script scan đã xoá) — R9 gánh hình dạng."""
        path = os.path.join("references", "clean-code.md")
        self.assert_hits(self.write(path, RULE_THIEU_MUC), "R9")

    def test_r9_clean_code_du_muc_sach(self):
        self.assert_clean(
            self.write(os.path.join("references", "clean-code.md"), RULE_3_MUC_OK))

    def test_r9_chi_dung_ten_file_clean_code(self):
        """Đóng đinh ĐÚNG tên file, không mở cả thư mục `references/`."""
        self.assert_clean(
            self.write(os.path.join("references", "interview.md"), RULE_THIEU_MUC))

    def test_r9_heading_trong_fence_khong_tinh(self):
        gia = "# Luật\n\n```\n## Khi nào áp dụng\n## Làm gì\n## Tự kiểm\n```\n"
        self.assert_hits(self.write("soul.md", gia), "R9")


class LogServiceTest(LintBase):
    """Spec §4: mọi script của TDQ có log service bật mặc định, tắt được bằng TDQ_LOG=0."""

    def chay(self, path, env_them=None):
        env = dict(os.environ)
        env.update(env_them or {})
        return subprocess.run([sys.executable, LINT, path], check=False, capture_output=True,
                              encoding="utf-8", text=True, env=env)

    def test_log_bat_mac_dinh_ra_stderr(self):
        sach = self.write("sach.md", "# Tiêu đề\n\nMột dòng.\n")
        r = self.chay(sach)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("doc_lint", r.stderr)
        self.assertIn("sach.md", r.stderr)
        # timestamp ISO trong ngoặc vuông ở đầu dòng log
        self.assertRegex(r.stderr, r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\]")

    def test_log_tat_duoc_bang_bien_moi_truong(self):
        sach = self.write("sach.md", "# Tiêu đề\n\nMột dòng.\n")
        self.assertEqual(self.chay(sach, {"TDQ_LOG": "0"}).stderr, "")

    def test_log_khong_lam_ban_stdout(self):
        """stdout là kênh của vi phạm lint; log lẫn vào đó là hỏng hợp đồng máy đọc."""
        sach = self.write("sach.md", "# Tiêu đề\n\nMột dòng.\n")
        self.assertEqual(self.chay(sach).stdout, "")


R11_SPEC_MOI_BAN = """# SPEC — việc

Ngày: 2026-08-19 · Bản: 1.0 · Lane: full
Trạng thái: CHỜ DUYỆT

## 2b. Ranh giới module
- `scripts/` và `hooks/` tách rời

## 3b. Năng lực & công cụ
| Năng lực | Nguồn | DÙNG | Vì sao |
|---|---|---|---|
| graphify | plugin | KHÔNG | khác lĩnh vực |

## 6. QC & Definition of Done

| # | Hạng mục kiểm | Lệnh/cách kiểm | Điều kiện PASS |
|---|---|---|---|
| Q1 | Băm bỏ vùng sổ sách | `python3 -m pytest tests/test_state.py -q -k sha` | xanh |
"""

R11_SPEC_MOI_SACH = """# SPEC — việc

Ngày: 2026-08-19 · Bản: 1.0 · Lane: full
Trạng thái: CHỜ DUYỆT

## 2b. Ranh giới module
- `scripts/` và `hooks/` tách rời

## 3b. Năng lực & công cụ
| Năng lực | Nguồn | DÙNG | Vì sao |
|---|---|---|---|
| graphify | plugin | KHÔNG | khác lĩnh vực |

## 6. QC & Definition of Done

| # | Hạng mục kiểm | Điều kiện PASS |
|---|---|---|
| Q1 | Băm bỏ vùng sổ sách | sửa dòng Trạng thái không đổi sha, sửa mục 1 thì đổi |
"""


class R11Test(LintBase):
    """Đ2 — spec giữ ĐIỀU KIỆN PASS, lệnh kiểm để plan giữ (plan không bị niêm phong sha)."""

    def spec(self, ten, text):
        return self.write(os.path.join("docs", "tdq", "spec", ten), text)

    def test_r11_spec_moi_ghi_duong_dan_test_thi_bi_bat(self):
        self.assert_hits(self.spec("2026-08-19-0900-viec.md", R11_SPEC_MOI_BAN), "R11")

    def test_r11_spec_moi_ghi_co_k_thi_bi_bat(self):
        ban = R11_SPEC_MOI_BAN.replace("tests/test_state.py -q -k sha", "pytest -q -k sha")
        self.assert_hits(self.spec("2026-08-19-0901-viec.md", ban), "R11")

    def test_r11_spec_moi_chi_ghi_dieu_kien_pass_thi_sach(self):
        self.assert_clean(self.spec("2026-08-19-0902-viec.md", R11_SPEC_MOI_SACH))

    def test_r11_spec_cu_khong_bi_bat(self):
        """42 spec cũ giữ nguyên: luật mới chỉ soi spec từ mốc ra luật trở đi."""
        self.assert_clean(self.spec("2026-08-18-1744-viec.md", R11_SPEC_MOI_BAN))

    def test_r11_khong_soi_file_ngoai_thu_muc_spec(self):
        self.assert_clean(self.write("plan.md", R11_SPEC_MOI_BAN))


# ---------------------------------------------------------------- R12: ngôn ngữ đầu ra

R12_LAN_TIENG_ANH = """# Report — việc gì đó

Dòng mở đầu bằng tiếng Việt cho có bối cảnh rõ ràng ở đây.

This request rewrites the whole rule set into English prose so that the model can
follow the reasoning rules without switching languages in the middle of a turn.
The measurement below shows the token count before and after the rewrite happened.

Kết thúc bằng một dòng tiếng Việt nữa cho đủ bối cảnh.
"""

R12_SACH = """# Report — việc gì đó

Toàn bộ báo cáo này viết bằng tiếng Việt, có xen tên định danh tiếng Anh như
`MAX_MCP_OUTPUT_TOKENS` và `plan_tick_state` nhưng câu văn thì vẫn tiếng Việt.

| Khoá | Giá trị |
|---|---|
| status | idle |
| implement mode | main |

```
FAILED tests/test_doc_lint.py::R12Test::test_bat_doan_tieng_anh
1 failed, 2 passed in 0.30s
```

Dòng cuối vẫn tiếng Việt để đóng báo cáo.
"""

R12_CO_MIEN_TRU = """# Report — việc gì đó

Đoạn dưới đây là nguyên văn nguồn tiếng Anh, giữ nguyên không dịch.

<!-- doc-lint: allow R12 -->
The instruction language and the content language must match, otherwise accuracy
drops by up to fifty percent according to the study across thirty five languages.
This paragraph is quoted verbatim and must survive the language gate untouched.

Hết phần trích dẫn, quay lại tiếng Việt.
"""


class R12Test(LintBase):
    """Đ1 — file sinh ra (docs/tdq, docs/workinglog) phải viết bằng tiếng Việt.

    Gate này là điều kiện tiền đề của hướng A: viết luật bằng tiếng Anh chỉ an toàn khi
    có thứ đo được rằng đầu ra cho user KHÔNG trôi theo sang tiếng Anh.
    """

    def out(self, ten, text):
        return self.write(os.path.join("docs", "tdq", "reports", ten), text)

    def test_r12_bat_doan_van_tieng_anh_trong_file_sinh_ra(self):
        self.assert_hits(self.out("2026-08-19-1616-x.md", R12_LAN_TIENG_ANH), "R12")

    def test_r12_khong_bat_ten_dinh_danh_bang_va_khoi_ma(self):
        self.assert_clean(self.out("2026-08-19-1617-x.md", R12_SACH))

    def test_r12_ton_trong_dong_mien_tru(self):
        self.assert_clean(self.out("2026-08-19-1618-x.md", R12_CO_MIEN_TRU))

    def test_r12_khong_soi_file_ngoai_thu_muc_output(self):
        """`skills/` viết tiếng Anh là chuyện của hướng A, R12 không được đụng vào.

        Fixture này cố tình vi phạm vài rule khác của skill, nên chỉ soi vắng mặt R12
        chứ không đòi lint sạch — đòi sạch là trộn hai phép kiểm vào một.
        """
        _, out = self.lint(self.write("SKILL.md", R12_LAN_TIENG_ANH, skill="tdq-x"))
        self.assertNotIn("[R12]", out, out)

    def test_r12_bao_dung_so_dong_dau_doan(self):
        code, out = self.lint(self.out("2026-08-19-1619-x.md", R12_LAN_TIENG_ANH))
        self.assertEqual(code, 1, out)
        dong = [d for d in out.splitlines() if "[R12]" in d]
        self.assertEqual(len(dong), 1, f"một đoạn chỉ báo một lần:\n{out}")
        self.assertIn(":5:", dong[0], dong[0])


class R15ModelEffortAndAgentCallersTest(LintBase):
    """Kiểm R15 cho bảng Phân bổ Model & Effort (plan từ 2026-11-20-1230 / 2026-11-21 trở đi)."""

    def _plan_body(self, extra_section=""):
        return (
            "# PLAN — Kiểm thử model effort\n\n"
            "Ngày: 2026-11-21 · Spec: ../spec/2026-11-21-0100-x.md · Lane: full\n\n"
            f"{extra_section}"
            "## P1 — Code\n"
            "- [ ] **T1.1** (e5m) Sửa helper — Test: `pytest -q`\n"
            "  - Req: `§2#1` · Ngoài phạm vi: `GIỮ NGUYÊN` API cũ\n"
            "  - Chạm: `scripts/demo.py`\n"
            "  - Cần: Không\n"
            "  - Giao tiếp: Consumes: `cfg` | Produces: `fn()`\n"
            "  - Neo & Công cụ: `Edit` trên `scripts/demo.py`\n"
            "  - Trước → Sau: Cũ → Mới\n"
            "  - Tiêu chí chấp nhận (EARS): KHI chạy, HỆ THỐNG PHẢI trả về 0.\n"
            "  - Logic: cập nhật hàm xử lý chính.\n"
            "  - Ca góc hiểm & Assert: Input rỗng → raise ValueError\n\n"
            "## Definition of Done\n"
            "- [ ] Q1 Test pass — `pytest -q`\n"
        )

    def test_r15_yeu_cau_bang_model_effort_tu_moc_moi(self):
        p_missing = self.write("docs/tdq/plan/2026-11-21-0100-thieu-model.md", self._plan_body())
        self.assert_hits(p_missing, "R15")

        partial = "## Phân bổ Model & Effort\n\n| Pha | Vai trò | Model | Effort |\n|---|---|---|---|\n| `implement` | `tdq-implementer` | `inherit` | `high` |\n\n"
        p_partial = self.write("docs/tdq/plan/2026-11-21-0100-thieu-qc.md", self._plan_body(partial))
        self.assert_hits(p_partial, "R15")

        valid = (
            "## Phân bổ Model & Effort\n\n"
            "| Pha | Vai trò | Model | Effort | Ghi chú |\n|---|---|---|---|---|\n"
            "| `implement` | `tdq-implementer` | `gemini-4-hydrogen-high` | `high` | Có thể đổi |\n"
            "| `qc` | `tdq-qc-tester` | `gemini-4-neon-high` | `high` | Tối đa 5 song song |\n"
            "| `report` | Leader | `inherit` | `Theo phiên` | Tổng hợp |\n\n"
        )
        p_ok = self.write("docs/tdq/plan/2026-11-21-0100-du-model.md", self._plan_body(valid))
        loi = [d for d in doc_lint.r15_loi(doc_lint.Doc(p_ok)) if "Model" in d]
        self.assertEqual(loi, [], loi)

    def test_agent_callers_duoc_noi_trong_skills(self):
        with open(os.path.join(ROOT, "skills", "tdq-qc-report", "SKILL.md"), encoding="utf-8") as fh:
            qc_skill_md = fh.read()
        with open(os.path.join(ROOT, "skills", "tdq-qc-report", "references", "qc.md"), encoding="utf-8") as fh:
            qc_md = fh.read()
        self.assertIn("tdq-qc-tester", qc_skill_md)
        self.assertIn("ultra_max_subagents", qc_md)


class R14InvestigateTest(LintBase):
    """R14 — specs with `Work kind: investigate` in first 15 lines are exempt from benchmark thresholds."""

    @staticmethod
    def _spec_text(header_extra: str, table: str) -> str:
        return (
            "# SPEC — Điều tra\n\n"
            f"Ngày: 2026-11-21 · Bản: 1.0 · {header_extra}\n\n"
            "## 3b. Năng lực & công cụ\n\n"
            "| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |\n"
            "|---|---|---|---|\n"
            "| `tdq-intake` | plugin:tdq-workflow | NỀN | workflow |\n\n"
            "## 6. QC & Definition of Done\n\n"
            f"{table}\n"
        )

    def test_r14_loi_exempts_investigate_spec_thresholds_and_non_numeric_baseline(self):
        table_3col = "| # | Hạng mục kiểm | Điều kiện PASS |\n|---|---|---|\n| Q1 | Thời gian | <= 120 s |\n"
        table_5col = (
            "| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |\n"
            "|---|---|---|---|---|\n"
            "| Q1 | Báo cáo | <= 3000 token | sẽ đo trong implement | chia shard |\n"
        )
        inv_3 = self._spec_text("Lane: full · Work kind: investigate", table_3col)
        inv_5 = self._spec_text("Lane: full · Work kind: investigate", table_5col)
        build_5 = self._spec_text("Lane: full · Work kind: build", table_5col)
        fenced_inv = self._spec_text("Lane: full\n```\nWork kind: investigate\n```", table_3col)

        self.assertEqual(doc_lint.r14_loi(inv_3, "2026-11-21-0100-inv.md"), [])
        self.assertEqual(doc_lint.r14_loi(inv_5, "docs/tdq/spec/2026-11-21-0100-inv.md"), [])
        self.assertTrue(doc_lint.r14_loi(build_5, "2026-11-21-0100-build.md"))
        self.assertTrue(doc_lint.r14_loi(fenced_inv, "2026-11-21-0100-fenced.md"))

        inv_file = self.write(os.path.join("docs", "tdq", "spec", "2026-11-21-0100-inv.md"), inv_3)
        self.assertEqual(doc_lint.lint_file(inv_file), [])


class CliDocsRuleTest(LintBase):
    """R16 — docs/tdq/scenarios/ & docs/tdq/bugs/ validate scenario length & script CLI flags."""

    def _write_demo_scripts(self):
        self.write(
            os.path.join("scripts", "demo_tool.py"),
            "import argparse\n"
            "ap = argparse.ArgumentParser()\n"
            "ap.add_argument('--files', nargs='*')\n"
            "ap.add_argument('--dry-run', action='store_true')\n",
        )
        self.write(
            os.path.join("scripts", "manual_tool.py"),
            "import sys\n"
            "def main(argv):\n"
            "    if '--json' in argv:\n"
            "        return 0\n"
            "    return 1\n",
        )

    def test_bug_board_invalid_cli_flag_fails(self):
        self._write_demo_scripts()
        board = self.write(
            os.path.join("docs", "tdq", "bugs", "BUG_BOARD.md"),
            "# Bug Board\n\n- Repro: `py -3 -X utf8 scripts/demo_tool.py --khong-ton-tai`\n",
        )
        self.assert_hits(board, "R16")
        code, out = self.lint(board)
        self.assertEqual(code, 1)
        self.assertIn("--khong-ton-tai", out)

    def test_bug_board_missing_script_fails(self):
        self._write_demo_scripts()
        board = self.write(
            os.path.join("docs", "tdq", "bugs", "BUG_BOARD.md"),
            "# Bug Board\n\n- Repro: `python3 scripts/missing_script.py --dry-run`\n",
        )
        self.assert_hits(board, "R16")
        _, out = self.lint(board)
        self.assertIn("missing_script.py", out)

    def test_bug_board_valid_flags_both_argparse_and_manual_clean(self):
        self._write_demo_scripts()
        board = self.write(
            os.path.join("docs", "tdq", "bugs", "BUG_BOARD.md"),
            "# Bug Board\n\n"
            "- Repro: `py -3 scripts/demo_tool.py --files a.py --dry-run`\n"
            "```bash\n"
            "python3 scripts/manual_tool.py --json\n"
            "```\n",
        )
        self.assert_clean(board)

    def test_bug_board_manual_script_rejects_unknown_flag(self):
        self._write_demo_scripts()
        board = self.write(
            os.path.join("docs", "tdq", "bugs", "BUG_BOARD.md"),
            "# Bug Board\n\n- Repro: `python3 scripts/manual_tool.py --bogus`\n",
        )
        self.assert_hits(board, "R16")

    def test_scenario_line_cap_and_cli_validation(self):
        self._write_demo_scripts()
        ok_sc = self.write(
            os.path.join("docs", "tdq", "scenarios", "login.md"),
            "# Scenario: Demo CLI\n\n"
            "- Goal: Run demo tool safely\n"
            "- act: `py -3 scripts/demo_tool.py --dry-run`\n"
            "- assert: exit 0\n",
        )
        self.assert_clean(ok_sc)

        long_lines = ["# Scenario: Too long", "", "- Goal: Oversized"] + [
            f"- act {i}: step {i}" for i in range(1, 43)
        ]
        long_sc = self.write(
            os.path.join("docs", "tdq", "scenarios", "too_long.md"),
            "\n".join(long_lines) + "\n",
        )
        self.assert_hits(long_sc, "R16")

        bad_cmd_sc = self.write(
            os.path.join("docs", "tdq", "scenarios", "bad_cmd.md"),
            "# Scenario: Bad flag\n\n```bash\npy -3 scripts/demo_tool.py --nope\n```\n",
        )
        self.assert_hits(bad_cmd_sc, "R16")

    def test_empty_scenario_and_bug_board_no_command_clean(self):
        self.assert_clean(self.write(os.path.join("docs", "tdq", "scenarios", "empty.md"), ""))
        self.assert_clean(self.write(os.path.join("docs", "tdq", "bugs", "empty.md"), ""))
        self.assert_clean(
            self.write(
                os.path.join("docs", "tdq", "bugs", "notes.md"),
                "# Bugs\n\n- Chưa có lệnh tái hiện cụ thể.\n",
            )
        )

    def test_outside_scenarios_and_bugs_not_checked_by_r16(self):
        report = self.write(
            os.path.join("docs", "tdq", "reports", "2026-11-21-0100-rep.md"),
            "# Report\n\n- Đã ghi ví dụ `scripts/ghost_cmd.py --khong-ton-tai`.\n",
        )
        self.assert_clean(report)

    def test_validate_cli_flags_direct_api(self):
        self._write_demo_scripts()
        bad = self.write(
            os.path.join("docs", "tdq", "bugs", "direct.md"),
            "# Board\n\n- `py -3 scripts/demo_tool.py --unknown-flag`\n",
        )
        findings = doc_lint.validate_cli_flags(doc_lint.Doc(bad), repo_root=self.tmp.name)
        self.assertEqual(len(findings), 1)
        self.assertIn("--unknown-flag", findings[0])


class UltraQcReceiptAndPlanModeGuidanceTest(unittest.TestCase):
    """T3.2: verify ultra QC SHA receipt reuse and pre-filled Mode guidance + doc budgets."""

    TARGETS = (
        os.path.join(ROOT, "skills", "tdq-qc-report", "references", "qc.md"),
        os.path.join(ROOT, "skills", "tdq-plan", "SKILL.md"),
        os.path.join(ROOT, "skills", "tdq-plan", "references", "plan-template.md"),
    )

    def test_qc_md_batches_sha_receipts_and_enforces_edit_invalidation(self):
        qc_path = self.TARGETS[0]
        with open(qc_path, encoding="utf-8") as fh:
            text = fh.read()
        low = text.lower()
        for token in (
            "git_head",
            "worktree_diff_sha256",
            "tdq verify",
            "tdq_test",
            "tron-bo",
            "smoke-e2e",
            "tdq-qc-tester",
            "tdq-reviewer",
            "q<n>",
            "adversarial",
        ):
            self.assertIn(token, low, f"qc.md missing receipt batching token: {token}")
        self.assertIn("smoke-e2e --changed", low)
        self.assertIn("invalidates", low)
        self.assertIn("final edit", low)

    def test_plan_skill_and_template_prefill_mode_with_override(self):
        plan_skill_path, template_path = self.TARGETS[1], self.TARGETS[2]
        with open(plan_skill_path, encoding="utf-8") as fh:
            skill_text = fh.read()
        with open(template_path, encoding="utf-8") as fh:
            tpl_text = fh.read()
        for label, text in (("tdq-plan/SKILL.md", skill_text), ("plan-template.md", tpl_text)):
            low = text.lower()
            self.assertIn("mode thực thi:", low, label)
            self.assertIn("tdq bench mo-phong", low, label)
            self.assertIn("subagent", low, label)
            self.assertIn("swarm", low, label)
            self.assertIn("main", low, label)
            self.assertIn("parallel", low, label)
            self.assertIn("override", low, f"{label} must preserve explicit user override")
            self.assertIn("--mode", low, label)
        self.assertNotIn("Mode thực thi: <main|subagent>", tpl_text)

    def test_targets_pass_doc_lint_i18n_and_byte_budgets(self):
        i18n_script = os.path.join(ROOT, "scripts", "i18n_check.py")
        proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", i18n_script, *self.TARGETS],
            check=False,
            capture_output=True,
            encoding="utf-8",
            text=True,
            env={**os.environ, "TDQ_LOG": "0"},
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        for path in self.TARGETS:
            raw = open(path, "rb").read()
            self.assertNotIn(b"\r\n", raw, f"CRLF detected in {path}")
            self.assertLess(len(raw), 24000, f"{path} exceeded 24 KB budget: {len(raw)}")
            self.assertEqual(doc_lint.lint_file(path), [], f"lint_file failed for {path}")
        with open(self.TARGETS[1], encoding="utf-8") as fh:
            skill_lines = fh.read().splitlines()
        self.assertLessEqual(len(skill_lines), 100, f"tdq-plan/SKILL.md lines={len(skill_lines)}")


