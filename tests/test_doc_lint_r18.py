"""Tests for doc_lint R18: Zone-1 content quality gate for spec, plan, and reports."""
import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest

import pytest

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
if TESTS_DIR not in sys.path:
    sys.path.insert(0, TESTS_DIR)

from helper import ROOT

sys.path.insert(0, os.path.join(ROOT, "scripts"))
import doc_lint

pytestmark = pytest.mark.smoke

MOC_SLUG = "2026-11-30-1607-demo.md"
OLD_SLUG = "2026-11-30-1606-old.md"

CLEAN_CALLOUT_VI = (
    "> **Tóm tắt dễ hiểu:** Hệ thống cũ trộn mã nguồn vào phần đầu tài liệu khiến người đọc khó nắm ý chính. "
    "Bản mới tách hai vùng đọc rõ ràng và thêm sơ đồ trực quan dễ theo dõi."
)
CLEAN_CALLOUT_EN = (
    "> **Plain summary:** The old layout mixed raw file paths into the opening section. "
    "The new layout separates plain user prose from engineering details."
)


def _report_doc(
    callout=CLEAN_CALLOUT_VI,
    body="- **Trước:** Báo cáo cũ dồn nhiều ý vào một dòng dài.\n- **Sau:** Tách thành từng ý ngắn gọn dễ đọc.",
    layer2_heading="## 3. Đã test gì",
    layer2_body="- Chạy `py -3 -B -X utf8 scripts/doc_lint.py --check` và gọi `validate_node_richness()` tại `src/a/b.ts`.",
    extra_meta="",
):
    parts = [
        "# BÁO CÁO — Nâng cấp chất lượng trình bày",
        "",
        "Ngày: 2026-11-30 · Mã yêu cầu: 2026-11-30-1607-demo",
        "Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md",
    ]
    if extra_meta:
        parts.append(extra_meta)
    if callout is not None:
        parts.extend(["", callout])
    if body:
        parts.extend(["", body])
    parts.extend(["", layer2_heading, "", layer2_body])
    return "\n".join(parts)


def _spec_doc(
    callout=CLEAN_CALLOUT_VI,
    sec1="- **Mục tiêu:** Giúp người đọc hiểu nhanh thay đổi trong ba mươi giây bằng tiếng Việt đời thường.",
    sec2c="Bản xem trước nằm tại [Mở web](http://100.70.184.78:18470/docs/tdq/spec/2026-11-30-1607-demo.html).",
    sec3d="- **Ẩn dụ:** Tài liệu giống bản đồ hai mặt: mặt trước cho khách, mặt sau cho kỹ sư.",
    tech_sec=(
        "## 3c. Giải thuật & Xử lý cốt lõi\n\n"
        "- Gọi `validate_node_richness()` trong `plugins/tdq-workflow-agy/scripts/archify_registry.py` "
        "với cờ `--strict` và kiểm tra mật độ `a` `b` `c` `d` `e` `f`.\n"
    ),
):
    return "\n".join([
        "# SPEC — Chuẩn hóa trình bày tự nhiên",
        "",
        "Ngày: 2026-11-30 · Bản: 1.0 · Brief: ../brief/2026-11-30-1607-demo.md",
        "Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md",
        "Lane: full · Work kind: build · Trạng thái: CHỜ DUYỆT",
        "",
        callout or "",
        "",
        "## 1. Mục tiêu & phạm vi",
        "",
        sec1,
        "",
        "## 1b. Lộ trình",
        "",
        "- Chạy `scripts/doc_lint.py --check` và `lint_file()` trong pha kiểm thử.",
        "",
        "## 2. Đầu ra cụ thể",
        "",
        "- Cập nhật `plugins/tdq-workflow-agy/scripts/doc_lint.py` và `tests/test_doc_lint_r18.py`.",
        "",
        "## 2b. Ranh giới module",
        "",
        "- M1 sở hữu `plugins/tdq-workflow-agy/scripts/doc_lint.py` và `r18_loi()`.",
        "",
        "## 2c. Luồng hoạt động & Sơ đồ kiến trúc",
        "",
        "```mermaid",
        "flowchart LR",
        "    a[\"scripts/doc_lint.py --check validate_node_richness()\"] --> b[\"OK\"]",
        "```",
        "",
        sec2c,
        "",
        "| Khía cạnh | Trước | Sau |",
        "|---|---|---|",
        "| Bộ kiểm | Dùng `--type explainer` ở `scripts/archify_portal.py` | Dùng `--type drilldown` qua `validate_node_richness()` |",
        "",
        tech_sec,
        "## 3d. Mental Model cho Fresher Dev",
        "",
        sec3d,
        "",
        "## 6. QC & Definition of Done",
        "",
        "- Q1 kiểm `scripts/doc_lint.py` với `--verify-plan` và `r18_loi()`.",
    ])


def _plan_doc(
    callout=CLEAN_CALLOUT_VI,
    ba_prose="Bản mới tách rõ phần đọc dễ hiểu khỏi chi tiết thực thi, mở nhanh tại [Mở web](http://100.70.184.78:18470/docs/tdq/plan/2026-11-30-1607-demo.md).",
):
    return "\n".join([
        "# PLAN — Chuẩn hóa trình bày tự nhiên",
        "",
        "Ngày: 2026-11-30 · Spec: ../spec/2026-11-30-1607-demo.md",
        "Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md",
        "Mode thực thi: subagent · Trạng thái plan: CHỜ DUYỆT",
        "",
        callout or "",
        "",
        "## Phân bổ Model & Effort",
        "",
        "- Chạy `scripts/doc_lint.py --check` với `r18_loi()`.",
        "",
        "## Quy tắc thi hành",
        "",
        "1. Chạy `pytest --tb=short` trên `plugins/tdq-workflow-agy/scripts/doc_lint.py`.",
        "",
        "## Thiết kế Trước vs Sau",
        "",
        "| Khía cạnh | Trước | Sau |",
        "|---|---|---|",
        "| Linter | `scripts/doc_lint.py` thiếu `--strict` | Có `r18_loi()` chuẩn |",
        "",
        ba_prose,
        "",
        "## P1 — Nền tảng",
        "",
        "- [ ] **T1.1** Cài `r18_loi()` trong `plugins/tdq-workflow-agy/scripts/doc_lint.py` — Test: `pytest --strict`",
        "  - Logic: gọi `validate_node_richness()` và kiểm tra nhiều `a` `b` `c` `d` `e` `f`.",
        "",
        "## Definition of Done",
        "",
        "- [ ] Q1 chạy `scripts/doc_lint.py --check` đạt chuẩn.",
    ])


class _TmpDocMixin:
    def _make_tmp(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        return tmp

    def _write_doc(self, tmp, rel_path, content):
        full = os.path.join(tmp, rel_path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as fh:
            fh.write(content)
        return full

    def _r18_lint_messages(self, path):
        with contextlib.redirect_stderr(io.StringIO()):
            return [line for line in doc_lint.lint_file(path) if "[R18]" in line]


class TestR18ScopeAndMoc(unittest.TestCase, _TmpDocMixin):
    """Historical docs before R18_MOC, non-slugs, and non-target dirs are exempt."""

    def test_r18_moc_constant_matches_cutoff(self):
        self.assertEqual(doc_lint.R18_MOC, "2026-11-30-1607")

    def test_historical_files_before_moc_exempt(self):
        dirty = _report_doc(
            callout="> **Tóm tắt dễ hiểu:** Hệ thống cũ còn vài lỗi nên được cải thiện tốt hơn.",
            body="- " + "; ".join(["một hai ba bốn năm sáu bảy tám chín mười"] * 8) + " scripts/doc_lint.py --check lint_file()",
        )
        for rel in (
            f"docs/tdq/reports/{OLD_SLUG}",
            "docs/tdq/reports/2026-11-30-1237-bump-release-v201.md",
            "docs/tdq/reports/2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2.md",
            "docs/tdq/spec/2026-11-30-1606-old.md",
            "docs/tdq/plan/2026-11-21-1819-old.md",
        ):
            self.assertEqual(doc_lint.r18_loi(dirty, rel), [], rel)

        tmp = self._make_tmp()
        path = self._write_doc(tmp, f"docs/tdq/reports/{OLD_SLUG}", dirty)
        self.assertEqual(self._r18_lint_messages(path), [])

    def test_non_slug_and_non_target_dirs_exempt(self):
        dirty = _report_doc(
            callout="> **Tóm tắt dễ hiểu:** Đã xử lý xong các lỗi và cải thiện hiệu năng chung.",
            body="- Sửa `scripts/doc_lint.py` với `--check` và `lint_file()`.",
        )
        for rel in (
            "docs/tdq/reports/README.md",
            "docs/tdq/spec/2026-11-30-notes.md",
            "docs/tdq/plan/summary.md",
            f"docs/tdq/brief/{MOC_SLUG}",
            f"docs/tdq/qc/{MOC_SLUG}",
            f"docs/tdq/research/{MOC_SLUG}",
            f"docs/tdq/artifacts/2026-11-30-1607-demo/reports/{MOC_SLUG}",
            "docs/workinglog/2026-11-30.md",
        ):
            self.assertEqual(doc_lint.r18_loi(dirty, rel), [], rel)

    def test_existing_historical_repo_docs_produce_zero_r18(self):
        for folder in ("spec", "plan", "reports"):
            dir_path = os.path.join(ROOT, "docs", "tdq", folder)
            if not os.path.isdir(dir_path):
                continue
            for name in sorted(os.listdir(dir_path)):
                if not name.endswith(".md") or name[:15] >= doc_lint.R18_MOC:
                    continue
                full = os.path.join(dir_path, name)
                self.assertEqual(self._r18_lint_messages(full), [], full)

    def test_real_legacy_dense_report_caught_when_dated_at_moc(self):
        legacy = os.path.join(ROOT, "docs", "tdq", "reports", "2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2.md")
        if not os.path.isfile(legacy):
            self.skipTest("historical report fixture not present")
        with open(legacy, encoding="utf-8") as fh:
            text = fh.read()
        self.assertEqual(doc_lint.r18_loi(text, legacy), [])
        findings = doc_lint.r18_loi(text, f"docs/tdq/reports/{MOC_SLUG}")
        self.assertGreaterEqual(len(findings), 4, findings)


class TestR18WallOfText(unittest.TestCase):
    """Check (a): >60-word Zone-1 bullet/paragraph cap without splitting on semicolons."""

    def test_semicolon_joined_wall_over_60_words_flagged(self):
        clauses = ["ý ngắn gồm đúng mười từ đọc nhanh rất gọn"] * 7  # 70 words joined by `;`
        wall = "- " + "; ".join(clauses) + "."
        doc = _report_doc(body=wall)
        findings = doc_lint.r18_loi(doc, f"docs/tdq/reports/{MOC_SLUG}")
        self.assertTrue(any("60" in msg for _, msg in findings), findings)

    def test_bullet_and_paragraph_60_word_exact_boundary(self):
        words_60 = " ".join(["từ"] * 60) + "."
        words_61 = " ".join(["từ"] * 61) + "."

        self.assertEqual(
            doc_lint.r18_loi(_report_doc(body="- " + words_60), f"docs/tdq/reports/{MOC_SLUG}"),
            [],
        )
        f_bullet = doc_lint.r18_loi(_report_doc(body="- " + words_61), f"docs/tdq/reports/{MOC_SLUG}")
        self.assertEqual(len(f_bullet), 1, f_bullet)

        self.assertEqual(
            doc_lint.r18_loi(_report_doc(body=words_60), f"docs/tdq/reports/{MOC_SLUG}"),
            [],
        )
        f_para = doc_lint.r18_loi(_report_doc(body=words_61), f"docs/tdq/reports/{MOC_SLUG}")
        self.assertEqual(len(f_para), 1, f_para)

    def test_callout_over_60_words_exempt_from_item_cap(self):
        # 4 sentences x 22 words = 88 words (valid under R16 120w cap, exempt from R18 60w cap)
        sent = " ".join(["từ"] * 22) + "."
        callout_88 = "> **Tóm tắt dễ hiểu:** " + " ".join([sent] * 4)
        self.assertEqual(
            doc_lint.r18_loi(_report_doc(callout=callout_88), f"docs/tdq/reports/{MOC_SLUG}"),
            [],
        )

    def test_fenced_blocks_and_tables_exempt_from_wall_cap(self):
        long_70 = " ".join(["từ"] * 70)
        body = (
            "```text\n" + long_70 + "\n```\n\n"
            "| Cột A | Cột B |\n|---|---|\n| " + long_70 + " | ngắn |\n"
        )
        self.assertEqual(
            doc_lint.r18_loi(_report_doc(body=body), f"docs/tdq/reports/{MOC_SLUG}"),
            [],
        )


class TestR18BacktickDensity(unittest.TestCase):
    """Check (b): Zone-1 inline-code density <= 3 pairs per 100 words when >= 20 words."""

    def test_density_boundary_3_per_100_words(self):
        # Exactly 100 words across callout + 2 bullets
        callout_40 = "> **Tóm tắt dễ hiểu:** " + " ".join(["từ"] * 20) + ". " + " ".join(["từ"] * 20) + "."
        ok_body = (
            "- `một` `hai` `ba` " + " ".join(["từ"] * 27) + ".\n"
            "- " + " ".join(["từ"] * 30) + "."
        )
        self.assertEqual(
            doc_lint.r18_loi(_report_doc(callout=callout_40, body=ok_body), f"docs/tdq/reports/{MOC_SLUG}"),
            [],
        )

        bad_body = (
            "- `một` `hai` `ba` `bốn` " + " ".join(["từ"] * 26) + ".\n"
            "- " + " ".join(["từ"] * 30) + "."
        )
        findings = doc_lint.r18_loi(_report_doc(callout=callout_40, body=bad_body), f"docs/tdq/reports/{MOC_SLUG}")
        self.assertEqual(len(findings), 1, findings)
        self.assertIn("backtick density", findings[0][1])

    def test_under_20_words_exempt_from_density_check(self):
        short_callout = "> **Tóm tắt dễ hiểu:** Đổi `alpha` sang `beta` gọn."
        doc = _report_doc(callout=short_callout, body="- Đạt `ok` ngay.")
        self.assertEqual(doc_lint.r18_loi(doc, f"docs/tdq/reports/{MOC_SLUG}"), [])


class TestR18RawTechIdentifiers(unittest.TestCase):
    """Check (c): raw paths, snake_case(), CLI --flags flagged; tech names & links allowed."""

    def test_raw_paths_functions_and_flags_flagged_in_zone1(self):
        cases = (
            ("- Sửa scripts/doc_lint.py để thêm luật mới.", "path"),
            ("- Cập nhật `plugins/tdq-workflow-agy/scripts/foo.py` xong.", "path"),
            ("- Chỉnh tệp src/a/b.ts trong bản này.", "path"),
            ("- Dọn thư mục hooks/scripts/ không còn dùng.", "path"),
            ("- Gọi validate_node_richness() trước khi xuất trang.", "function"),
            ("- Chạy `lint_file()` trên mọi báo cáo.", "function"),
            ("- Truyền cờ --type khi tạo sơ đồ.", "CLI flag"),
            ("- Bật `--verify-plan` và `--check` lúc kiểm.", "CLI flag"),
        )
        for line, expected in cases:
            doc = _report_doc(body=line)
            findings = doc_lint.r18_loi(doc, f"docs/tdq/reports/{MOC_SLUG}")
            self.assertTrue(
                any(expected in msg for _, msg in findings),
                (line, expected, findings),
            )

    def test_popular_tech_names_versions_ratios_and_markdown_links_allowed(self):
        clean_body = (
            "- Bản v2.0.1 ngày 2026-11-30 nâng cấp Python, Rust, Mermaid, HTML, SVG, Chrome, "
            "Tailscale, JSON, HTTP và SQLite cho chế độ Người dùng/Dev và Trước/Sau.\n"
            "- Mở trực tiếp tại [Mở web](http://100.70.184.78:18470/docs/tdq/reports/2026-11-30-1607-demo.md) "
            "hoặc [bản cục bộ](file:///C:/Users/admin/repo/docs/tdq/reports/2026-11-30-1607-demo.html) "
            "và đối chiếu [Spec](../spec/2026-11-30-1607-demo.md)."
        )
        doc = _report_doc(
            body=clean_body,
            extra_meta="- Request: `2026-11-30-1607-demo`\n- Nhánh: `feature/demo` · Ngày: `2026-11-30`",
        )
        self.assertEqual(doc_lint.r18_loi(doc, f"docs/tdq/reports/{MOC_SLUG}"), [])


class TestR18VagueCallout(unittest.TestCase):
    """Check (d): hollow vague phrases in summary callout flagged unless concrete/waived."""

    def test_vague_phrases_flagged_in_vi_and_en_callouts(self):
        vi_phrases = (
            "Hệ thống cũ còn vài lỗi cần theo dõi thêm.",
            "Trải nghiệm đọc đã được cải thiện tốt hơn nhiều.",
            "Đợt này xử lý nhiều vấn đề liên quan trong dự án.",
            "Phiên bản v2.0.1 đã xử lý xong các lỗi tồn đọng.",
            "Bản cập nhật giúp cải thiện hiệu năng chung cho hệ thống.",
        )
        for body in vi_phrases:
            doc = _report_doc(callout=f"> **Tóm tắt dễ hiểu:** {body}")
            findings = doc_lint.r18_loi(doc, f"docs/tdq/reports/{MOC_SLUG}")
            self.assertTrue(any("vague" in msg.lower() for _, msg in findings), (body, findings))

        en_phrases = (
            "We fixed some issues across the workflow.",
            "The update improved various things for readers.",
            "Several related issues were addressed in this release.",
        )
        for body in en_phrases:
            doc = _report_doc(callout=f"> **Plain summary:** {body}")
            findings = doc_lint.r18_loi(doc, f"docs/tdq/reports/{MOC_SLUG}")
            self.assertTrue(any("vague" in msg.lower() for _, msg in findings), (body, findings))

    def test_multiline_callout_vague_phrase_flagged(self):
        multi = (
            "> **Tóm tắt dễ hiểu:** Bản thiết kế mới tách rõ hai vùng đọc.\n"
            "> Ngoài ra hệ thống còn vài lỗi nhỏ chưa được nêu rõ."
        )
        findings = doc_lint.r18_loi(_report_doc(callout=multi), f"docs/tdq/spec/{MOC_SLUG}")
        self.assertTrue(any("vague" in msg.lower() for _, msg in findings), findings)

    def test_vague_phrase_accompanied_by_concrete_numbers_allowed(self):
        concrete_vi = (
            "> **Tóm tắt dễ hiểu:** Bản cũ còn vài lỗi (3 lỗi hiển thị và 2 lỗi lưu tệp) "
            "nên bản mới đã sửa dứt điểm cả 5 lỗi."
        )
        concrete_en = (
            "> **Plain summary:** Fixed some issues (4 timeout bugs, reducing latency from 500ms to 80ms)."
        )
        self.assertEqual(doc_lint.r18_loi(_report_doc(callout=concrete_vi), f"docs/tdq/reports/{MOC_SLUG}"), [])
        self.assertEqual(doc_lint.r18_loi(_report_doc(callout=concrete_en), f"docs/tdq/reports/{MOC_SLUG}"), [])

    def test_url_digits_in_callout_do_not_bypass_vague_check(self):
        vague_with_url = (
            "> **Tóm tắt dễ hiểu:** Đã xử lý xong các lỗi trong "
            "[tài liệu](http://100.70.184.78:18470/docs/tdq/reports/2026-11-30-1607-demo.md)."
        )
        findings = doc_lint.r18_loi(_report_doc(callout=vague_with_url), f"docs/tdq/reports/{MOC_SLUG}")
        self.assertTrue(any("vague" in msg.lower() for _, msg in findings), findings)

    def test_raw_function_and_flag_in_callout_flagged(self):
        raw_callout = "> **Tóm tắt dễ hiểu:** Bộ kiểm gọi validate_node_richness() với cờ --strict."
        findings = doc_lint.r18_loi(_report_doc(callout=raw_callout), f"docs/tdq/reports/{MOC_SLUG}")
        self.assertTrue(any("function" in msg for _, msg in findings), findings)
        self.assertTrue(any("CLI flag" in msg for _, msg in findings), findings)


class TestR18Zone1ExtractionByDocType(unittest.TestCase, _TmpDocMixin):
    """Verify exact Zone-1 boundaries for Report, Spec, and Plan documents."""

    def test_report_layer2_headings_stop_zone1_scanning(self):
        dirty_l2 = (
            "- " + "; ".join(["một hai ba bốn năm sáu bảy tám chín mười"] * 8)
            + " `scripts/doc_lint.py` `--check` `validate_node_richness()` `a` `b` `c` `d` `e`"
        )
        markers = (
            "## 3. Đã test gì",
            "## 4. Kết quả test",
            "**Đã test gì:**",
            "**What Was Tested:**",
            "## Chi tiết kỹ thuật",
            "## Technical Details",
            "## Thời gian",
            "## Timing",
        )
        for marker in markers:
            doc = _report_doc(layer2_heading=marker, layer2_body=dirty_l2)
            self.assertEqual(doc_lint.r18_loi(doc, f"docs/tdq/reports/{MOC_SLUG}"), [], marker)

    def test_spec_checks_zone1_only_and_ignores_technical_sections(self):
        self.assertEqual(doc_lint.r18_loi(_spec_doc(), f"docs/tdq/spec/{MOC_SLUG}"), [])

        dirty_s1 = _spec_doc(sec1="- Chạy scripts/doc_lint.py với --check để kiểm tra.")
        self.assertTrue(doc_lint.r18_loi(dirty_s1, f"docs/tdq/spec/{MOC_SLUG}"))

        dirty_s2c = _spec_doc(sec2c="Luồng này gọi validate_node_richness() trực tiếp.")
        self.assertTrue(doc_lint.r18_loi(dirty_s2c, f"docs/tdq/spec/{MOC_SLUG}"))

        dirty_s3d = _spec_doc(sec3d="- " + " ".join(["từ"] * 65) + ".")
        self.assertTrue(doc_lint.r18_loi(dirty_s3d, f"docs/tdq/spec/{MOC_SLUG}"))

    def test_plan_checks_callout_and_before_after_prose_only(self):
        self.assertEqual(doc_lint.r18_loi(_plan_doc(), f"docs/tdq/plan/{MOC_SLUG}"), [])

        dirty_ba = _plan_doc(ba_prose="Bản mới gọi validate_node_richness() ở scripts/archify_registry.py.")
        findings = doc_lint.r18_loi(dirty_ba, f"docs/tdq/plan/{MOC_SLUG}")
        self.assertGreaterEqual(len(findings), 2, findings)

    def test_clean_synthetic_spec_plan_report_pass_r16_and_r18(self):
        tmp = self._make_tmp()
        fixtures = (
            (f"docs/tdq/spec/{MOC_SLUG}", _spec_doc()),
            (f"docs/tdq/plan/{MOC_SLUG}", _plan_doc()),
            (f"docs/tdq/reports/{MOC_SLUG}", _report_doc()),
        )
        for rel, content in fixtures:
            path = self._write_doc(tmp, rel, content)
            with contextlib.redirect_stderr(io.StringIO()):
                msgs = [m for m in doc_lint.lint_file(path) if "[R16]" in m or "[R18]" in m]
            self.assertEqual(msgs, [], rel)

    def test_bare_slug_multiline_comment_and_backslash_path(self):
        dirty_win = _report_doc(body="- Chạm `plugins\\tdq-workflow-agy\\scripts\\doc_lint.py` ở bản mới.")
        self.assertTrue(doc_lint.r18_loi(dirty_win, MOC_SLUG))

        commented = _report_doc(
            body="<!--\nscripts/doc_lint.py --check validate_node_richness()\n-->\n- Bản mới gọn gàng."
        )
        self.assertEqual(doc_lint.r18_loi(commented, f"reports/{MOC_SLUG}"), [])

        dirty_spec = _spec_doc(sec1="- Chạy `--check` trên `scripts/doc_lint.py`.")
        self.assertTrue(doc_lint.r18_loi(dirty_spec, MOC_SLUG))
        self.assertTrue(doc_lint.r18_loi(dirty_spec, f"spec/{MOC_SLUG}"))


class TestR18EscapeAndLogging(unittest.TestCase, _TmpDocMixin):
    """Verify inline `allow R18` waivers and ISO-8601 stderr logging / TDQ_LOG=0."""

    def test_allow_r18_variants_and_wrong_code_rejection(self):
        tmp = self._make_tmp()

        # 1) Bare `<!-- allow R18: reason -->` above offending bullet
        doc1 = _report_doc(body="<!-- allow R18: intentional reference -->\n- Sửa scripts/doc_lint.py với --check.")
        self.assertEqual(doc_lint.r18_loi(doc1, f"docs/tdq/reports/{MOC_SLUG}"), [])
        p1 = self._write_doc(tmp, f"docs/tdq/reports/{MOC_SLUG}", doc1)
        self.assertEqual(self._r18_lint_messages(p1), [])

        # 2) `<!-- doc-lint: allow R18: reason -->` above vague callout
        doc2 = _report_doc(
            callout="<!-- doc-lint: allow R18: executive summary -->\n> **Tóm tắt dễ hiểu:** Hệ thống cũ còn vài lỗi."
        )
        self.assertEqual(doc_lint.r18_loi(doc2, f"docs/tdq/reports/{MOC_SLUG}"), [])

        # 3) Line-0 file waiver
        doc3 = "<!-- allow R18: archived fixture -->\n" + _report_doc(
            body="- Gọi validate_node_richness() tại scripts/doc_lint.py với --strict."
        )
        self.assertEqual(doc_lint.r18_loi(doc3, f"docs/tdq/reports/{MOC_SLUG}"), [])

        # 4) Wrong rule code does not suppress R18
        doc4 = _report_doc(body="<!-- doc-lint: allow R16: wrong rule -->\n- Gọi validate_node_richness() tại scripts/doc_lint.py.")
        self.assertTrue(doc_lint.r18_loi(doc4, f"docs/tdq/reports/{MOC_SLUG}"))

    def test_r18_logs_iso_timestamp_and_respects_tdq_log_zero(self):
        tmp = self._make_tmp()
        path = self._write_doc(tmp, f"docs/tdq/reports/{MOC_SLUG}", _report_doc())
        old_val = os.environ.get("TDQ_LOG")
        self.addCleanup(
            lambda: os.environ.__setitem__("TDQ_LOG", old_val)
            if old_val is not None
            else os.environ.pop("TDQ_LOG", None)
        )

        os.environ["TDQ_LOG"] = "1"
        buf_on = io.StringIO()
        with contextlib.redirect_stderr(buf_on):
            doc_lint.lint_file(path)
        self.assertRegex(buf_on.getvalue(), r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\].*R18")

        os.environ["TDQ_LOG"] = "0"
        buf_off = io.StringIO()
        with contextlib.redirect_stderr(buf_off):
            doc_lint.lint_file(path)
        self.assertEqual(buf_off.getvalue(), "")

    def test_wrapped_multiline_paragraph_over_60_words_is_flagged(self):
        line1 = " ".join(["từ"] * 35)  # i18n-allow
        line2 = " ".join(["chữ"] * 35)  # i18n-allow
        doc = _report_doc(body=f"{line1}\n{line2}")
        findings = doc_lint.r18_loi(doc, f"docs/tdq/reports/{MOC_SLUG}")
        self.assertTrue(any("70 words (> 60)" in msg for _, msg in findings), findings)


if __name__ == "__main__":
    unittest.main()
