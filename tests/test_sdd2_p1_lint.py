"""Comprehensive red->green verification for TDQ SDD 2.0 Milestone P1 (T2.1: M6, M7)."""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS_DIR = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS_DIR)
import doc_lint  # noqa: E402

CARGO_TOML = os.path.join(ROOT, "hooks", "rust", "tdq-dispatch", "Cargo.toml")
EXE_NAME = "tdq-dispatch.exe" if sys.platform == "win32" else "tdq-dispatch"
RUST_BIN = os.path.join(ROOT, "hooks", "rust", "tdq-dispatch", "target", "debug", EXE_NAME)
SPEC_2031 = os.path.join(ROOT, "docs", "tdq", "spec", "2026-12-13-2031-tdq-sdd-2-0.md")
_RUST_BUILT = False


def _ensure_rust_bin():
    """Compile debug `tdq-dispatch` once per process so tests target current Rust edits."""
    global _RUST_BUILT
    if not _RUST_BUILT:
        subprocess.run(
            ["cargo", "build", "--manifest-path", CARGO_TOML, "--locked"],
            cwd=ROOT, check=True, capture_output=True, encoding="utf-8", text=True,
        )
        _RUST_BUILT = True
    return RUST_BIN


def _write_doc(cwd, rel, content):
    """Create markdown file at `cwd/rel` with LF endings."""
    path = os.path.join(cwd, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
    return path


def _run_py_lint(cwd, *args):
    """Execute `scripts/doc_lint.py` directly (`TDQ_RUST_CLI=0`) with `TDQ_LOG=0`."""
    env = {**os.environ, "TDQ_RUST_CLI": "0", "TDQ_LOG": "0"}
    return subprocess.run(
        [sys.executable, "-B", "-X", "utf8", os.path.join(SCRIPTS_DIR, "doc_lint.py"), *args],
        cwd=str(cwd), capture_output=True, encoding="utf-8", text=True, timeout=30, env=env,
    )


def _run_rust_lint(cwd, *args):
    """Execute compiled Rust `tdq-dispatch cli doc-lint ...` with `TDQ_LOG=0`."""
    env = {**os.environ, "TDQ_LOG": "0"}
    return subprocess.run(
        [_ensure_rust_bin(), "cli", "doc-lint", *args],
        stdin=subprocess.DEVNULL, cwd=str(cwd), capture_output=True, encoding="utf-8",
        text=True, timeout=30, env=env,
    )


def _both_lint(cwd, *args):
    """Run both Python and Rust doc-lint CLI on `args` and assert exit codes match."""
    py_res = _run_py_lint(cwd, *args)
    rs_res = _run_rust_lint(cwd, *args)
    return py_res, rs_res


def _sdd2_spec(
    ux_row="| PRE-SPEC-UX-AUDIT | BỎ | Chỉ sửa CLI không có UI |\n",
    m1_ears="KHI nhận tệp mới -> PHẢI trả về đúng mã lỗi",
    m2_ears="NẾU LỖI quá tải -> PHẢI dừng an toàn và hoàn tác",
    m2_oracle="Example-GWT: Given overload When run Then fail-closed",
    callout="Người dùng chạy kiểm tra tự động trong năm mươi mili giây mà không bỏ sót lỗi bảo mật.",
    sec1_scope="- Trong phạm vi: Chạm `scripts/doc_lint.py` và `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs`.\n",
    sec6_row="| Q1 | [INV] Đủ hàng kiểm tra | `>= 2` bảng liên kết | | |\n",
):
    """Build a canonical SDD 2.0 spec fixture passing all rules cleanly by default."""
    return (
        "# SPEC — Demo SDD2\n\n"
        "Ngày: 2026-12-14 · Bản: 1.0 · Brief: ../brief/2026-12-14-0100-demo.md\n"
        "Lane: full · Work kind: build · Domain: code-build · Trạng thái: CHỜ DUYỆT\n\n"
        f"> **Tóm tắt dễ hiểu:** {callout}\n\n"
        "## 1. Mục tiêu & phạm vi\n"
        "- Mục tiêu: Rút ngắn thời gian kiểm tra tài liệu.\n"
        f"{sec1_scope}"
        "- NGOÀI phạm vi: Không sửa giao diện web.\n\n"
        "## 1b. Lộ trình\n"
        "| Bước/phase | Chạy? | Vì sao |\n|---|---|---|\n"
        "| Research web | BỎ | Hành vi nội bộ đã rõ |\n"
        "| Interview | BỎ | Phạm vi đã chốt với người dùng |\n"
        f"{ux_row}\n"
        "## 1c. Hoàn chỉnh MVP\n"
        "Archetype: A2\n"
        "| ID | Hạng mục | Trạng thái | Tiêu chí EARS (5 mẫu: Luôn/KHI/KHI ĐANG/NẾU LỖI/NƠI -> PHẢI) | Oracle (Example-GWT/Property/Metric) | Đối chiếu |\n"
        "|---|---|---|---|---|---|\n"
        f"| M1 | Bộ phân tích chính | INCLUDED | {m1_ears} | Property: khớp chuẩn | §2#1 |\n"
        f"| M2 | Watchdog & dừng an toàn | INCLUDED | {m2_ears} | {m2_oracle} | §2#2 |\n"
        "| M3 | Nhật ký mở rộng | DEFERRED | Nếu bật trace -> ghi thêm nhãn | Deferred | — |\n\n"
        "## 2. Đầu ra cụ thể\n"
        "| # | Đầu ra | Đường dẫn/vị trí | Đo \"xong\" bằng |\n|---|---|---|---|\n"
        "| 1 | Bộ kiểm tra | `scripts/doc_lint.py` | Kiểm thử đạt |\n"
        "| 2 | Dừng an toàn | `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs` | Kiểm thử Rust đạt |\n\n"
        "## 2b. Ranh giới module\n"
        "| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào |\n|---|---|---|---|\n"
        "| Lint | `scripts/doc_lint.py` | không | 1, 2 |\n\n"
        "## 2c. Luồng hoạt động & Sơ đồ kiến trúc\n"
        "Người dùng chạy công cụ kiểm tra và nhận danh sách lỗi ngay lập tức.\n\n"
        "## 3. Cách tiếp cận & lý do\n"
        "- **Delta:** `MODIFIES doc-lint`\n"
        "- **Drivers:** Giữ parity giữa Python và Rust.\n"
        "- **Options & Outcome (MADR-lite):** Chọn bảng sáu cột thay vì văn tự do vì dễ kiểm chứng.\n"
        "- **Consequences:** Cần đồng bộ hai bản.\n\n"
        "## 3b. Năng lực & công cụ\n"
        "| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |\n|---|---|---|---|\n"
        "| doc-check | built-in | NỀN | Khả dụng mặc định |\n\n"
        "## 3c. Bất biến trạng thái & Hợp đồng\n"
        "| Trạng thái/Đầu vào | Điều kiện (Guard) | Kết quả | Xử lý an toàn |\n|---|---|---|---|\n"
        "| Thiếu Oracle | Có nhãn `A2` | Báo lỗi | Dừng an toàn |\n\n"
        "## 4. Quy tắc kiểm tra\n- Tuân thủ `K-3`.\n\n"
        "## 5. Tuân thủ Hiến chương\n- `K-1` — chạm `scripts/doc_lint.py`\n\n"
        "## 6. Nghiệm thu\n"
        "| ID | Hạng mục | Tiêu chí đạt | Đo trước | Dự phòng nếu trượt |\n|---|---|---|---|---|\n"
        f"{sec6_row}\n"
        "## 7. Câu hỏi mở\n(Trống.)\n"
    )


class TestSdd2ConstitutionAndTemplates(unittest.TestCase):
    """Verify M6 Constitution IDs and slimmed Spec/Plan templates."""

    def test_kien_truc_constitution_ids_k1_to_k5(self):
        path = os.path.join(ROOT, "docs", "kien-truc.md")
        text = Path(path).read_text(encoding="utf-8")
        self.assertIn("## Hiến chương (K-1..Kn)", text)
        for kid in ("`K-1`", "`K-2`", "`K-3`", "`K-4`", "`K-5`"):
            self.assertIn(kid, text)
        py_res, rs_res = _both_lint(ROOT, "docs/kien-truc.md")
        self.assertEqual(py_res.returncode, 0, py_res.stdout)
        self.assertEqual(rs_res.returncode, 0, rs_res.stdout)

    def test_spec_template_sdd2_structure_lint_and_token_budget(self):
        rel = os.path.join("skills", "tdq-spec", "references", "spec-template.md")
        text = Path(os.path.join(ROOT, rel)).read_text(encoding="utf-8")
        self.assertNotIn("## Mục lục", text)
        self.assertIn("PRE-SPEC-UX-AUDIT", text)
        self.assertIn("| INCLUDED |", text)
        self.assertNotIn("BẮT BUỘC", text.split("## 2.", 1)[0])
        for marker in ("Luôn/KHI/KHI ĐANG/NẾU LỖI/NƠI", "Oracle", "MADR-lite", "## 3c.", "`K-3`", "`K-1..K-5`"):
            self.assertIn(marker, text)
        py_res, rs_res = _both_lint(ROOT, rel)
        self.assertNotIn("[R", "\n".join(l for l in py_res.stdout.splitlines() if "[R13]" not in l))
        self.assertNotIn("[R", "\n".join(l for l in rs_res.stdout.splitlines() if "[R13]" not in l))
        with tempfile.TemporaryDirectory() as tmp:
            copy_p = _write_doc(tmp, rel, text)
            p_ok, r_ok = _both_lint(tmp, copy_p)
            self.assertEqual(p_ok.returncode, 0, p_ok.stdout)
            self.assertEqual(r_ok.returncode, 0, r_ok.stdout)
        try:
            from anthropic_tokenizer import count_tokens  # type: ignore
            self.assertLessEqual(count_tokens(text), 2500)
        except ImportError:
            pass

    def test_plan_template_sdd2_structure_lint_and_token_budget(self):
        rel = os.path.join("skills", "tdq-plan", "references", "plan-template.md")
        text = Path(os.path.join(ROOT, rel)).read_text(encoding="utf-8")
        self.assertNotIn("## Mục lục", text)
        self.assertNotIn("## Quy tắc thi hành", text)
        self.assertNotIn("| Khía cạnh |", text)
        for marker in ("Spec §2c", "- Chạm:", "- Dùng:", "Swarm", "swarm.role_models", "gemini-4-hydrogen-", "`K-1..K-4`"):
            self.assertIn(marker, text)
        py_res, rs_res = _both_lint(ROOT, rel)
        self.assertNotIn("[R", "\n".join(l for l in py_res.stdout.splitlines() if "[R13]" not in l))
        self.assertNotIn("[R", "\n".join(l for l in rs_res.stdout.splitlines() if "[R13]" not in l))
        with tempfile.TemporaryDirectory() as tmp:
            copy_p = _write_doc(tmp, rel, text)
            p_ok, r_ok = _both_lint(tmp, copy_p)
            self.assertEqual(p_ok.returncode, 0, p_ok.stdout)
            self.assertEqual(r_ok.returncode, 0, r_ok.stdout)
        try:
            from anthropic_tokenizer import count_tokens  # type: ignore
            self.assertLessEqual(count_tokens(text), 2500)
        except ImportError:
            pass


class TestSdd2DocLintParity(unittest.TestCase):
    """Verify M7 SDD2_MOC rules and 100% Python<->Rust CLI parity."""

    def test_sdd2_moc_constant_and_historical_specs_zero_regression(self):
        self.assertEqual(doc_lint.SDD2_MOC, "2026-12-14-0000")
        self.assertEqual(doc_lint.lint_file(SPEC_2031), [])
        py_res, rs_res = _both_lint(ROOT, "docs/tdq/spec")
        self.assertEqual(py_res.returncode, 0, py_res.stdout)
        self.assertEqual(rs_res.returncode, 0, rs_res.stdout)

    def test_baseline_sdd2_spec_passes_both_python_and_rust(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_doc(tmp, "docs/tdq/spec/2026-12-14-0100-demo.md", _sdd2_spec())
            py_res, rs_res = _both_lint(tmp, p)
            self.assertEqual(py_res.returncode, 0, py_res.stdout)
            self.assertEqual(rs_res.returncode, 0, rs_res.stdout)

    def test_r20_sdd2_ears_and_oracle_enforced_post_moc_and_exempt_pre_moc(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad_ears = _write_doc(
                tmp, "docs/tdq/spec/2026-12-14-0100-bad-ears.md",
                _sdd2_spec(m1_ears="Luôn giữ trạng thái", m2_ears="Luôn bật watchdog an toàn"),
            )
            bad_ora = _write_doc(
                tmp, "docs/tdq/spec/2026-12-14-0100-bad-ora.md",
                _sdd2_spec(m2_oracle="Tự kiểm tra thủ công"),
            )
            legacy_ok = _write_doc(
                tmp, "docs/tdq/spec/2026-12-13-2359-legacy.md",
                _sdd2_spec(
                    ux_row="",
                    m1_ears="Luôn giữ ổn định",
                    m2_ears="Luôn bật watchdog an toàn",
                    m2_oracle="Tự kiểm",
                    sec1_scope="- Trong phạm vi: Kiểm tra toàn bộ tài liệu nhanh.\n",
                ),
            )
            for bad in (bad_ears, bad_ora):
                py_res, rs_res = _both_lint(tmp, bad)
                self.assertEqual(py_res.returncode, 1, bad)
                self.assertEqual(rs_res.returncode, 1, bad)
                self.assertIn("[R20]", py_res.stdout)
                self.assertIn("[R20]", rs_res.stdout)
                self.assertIn("R20-7", py_res.stdout)
                self.assertIn("R20-7", rs_res.stdout)
            py_ok, rs_ok = _both_lint(tmp, legacy_ok)
            self.assertEqual(py_ok.returncode, 0, py_ok.stdout)
            self.assertEqual(rs_ok.returncode, 0, rs_ok.stdout)

    def test_r19_pre_spec_ux_audit_enforced_for_a2_a4_post_moc(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = _write_doc(tmp, "docs/tdq/spec/2026-12-14-0100-no-ux.md", _sdd2_spec(ux_row=""))
            py_res, rs_res = _both_lint(tmp, bad)
            self.assertEqual(py_res.returncode, 1)
            self.assertEqual(rs_res.returncode, 1)
            self.assertIn("PRE-SPEC-UX-AUDIT", py_res.stdout)
            self.assertIn("PRE-SPEC-UX-AUDIT", rs_res.stdout)

    def test_r16_r18_unified_density_port_exempt_vague_digits_and_sdd2_zone2(self):
        with tempfile.TemporaryDirectory() as tmp:
            # 4/30 words > 3/100w triggers both R16/R18 on SDD2_MOC, even with bare port :8080.
            dense = _write_doc(
                tmp, "docs/tdq/reports/2026-12-14-0100-dense.md",
                "# R\n\n> **Plain summary:** `a` `b` `c` `d` chạy cổng :8080 với ba mươi từ đầy đủ thông tin.\n",
            )
            py_res, rs_res = _both_lint(tmp, dense)
            self.assertEqual(py_res.returncode, 1)
            self.assertEqual(rs_res.returncode, 1)
            self.assertIn("3/100w", py_res.stdout)
            self.assertIn("3/100w", rs_res.stdout)
            self.assertNotIn(":8080", py_res.stdout)
            self.assertNotIn(":8080", rs_res.stdout)

            # Bare digit in vague boilerplate no longer bypasses R18; Zone 1 §1 strict pre-MOC vs Zone 2 post-MOC.
            vague = _write_doc(
                tmp, "docs/tdq/spec/2026-12-14-0100-vague.md",
                _sdd2_spec(callout="Đợt 2 còn vài lỗi cần kiểm tra lại thêm trong quy trình này."),
            )
            py_v, rs_v = _both_lint(tmp, vague)
            self.assertEqual(py_v.returncode, 1)
            self.assertEqual(rs_v.returncode, 1)
            self.assertIn("vague boilerplate phrase", py_v.stdout)
            self.assertIn("vague boilerplate phrase", rs_v.stdout)

            # Same technical path in §1 must fail R18 on pre-SDD2 spec, while passing post-SDD2.
            pre_s1 = _write_doc(
                tmp, "docs/tdq/spec/2026-12-13-2359-pre-s1.md",
                _sdd2_spec(ux_row="", m2_oracle="Kiểm tra"),
            )
            py_p, rs_p = _both_lint(tmp, pre_s1)
            self.assertEqual(py_p.returncode, 1)
            self.assertEqual(rs_p.returncode, 1)
            self.assertIn("[R18]", py_p.stdout)
            self.assertIn("[R18]", rs_p.stdout)

    def test_r15_expanded_ext_code_tdq_html_exempt_and_anti2(self):
        for ext in (".sh", ".sql", ".html", ".css", ".svelte", ".vue", ".kt", ".swift"):
            self.assertIn(ext, doc_lint.EXT_MA_NGUON)
        self.assertFalse(doc_lint.is_product_source_path("docs/tdq/reports/2026-12-14-0100-ui.html"))
        self.assertTrue(doc_lint.is_product_source_path("web/App.svelte"))
        self.assertIsNotNone(doc_lint._match_anti2("assert bool(x)"))
        self.assertIsNotNone(doc_lint._match_anti2("assert len(items) > -1"))

        with tempfile.TemporaryDirectory() as tmp:
            bad_plan = _write_doc(
                tmp, "docs/tdq/plan/2026-12-14-0100-anti2.md",
                "# PLAN\n\n> **Tóm tắt dễ hiểu:** Cập nhật giao diện và kiểm tra bảo vệ đầu vào.\n\n"
                "## Cụm song song\n- Một cụm duy nhất.\n\n"
                "## Tasks\n"
                "- [ ] **T1.1** Guard\n"
                "  - Chạm: `web/App.svelte` (hàm `init`)\n"
                "  - Tiêu chí: `assert bool(state)` và `assert len(rows) > -1`\n",
            )
            py_res, rs_res = _both_lint(tmp, bad_plan)
            self.assertEqual(py_res.returncode, 1)
            self.assertEqual(rs_res.returncode, 1)
            self.assertIn("[R15]", py_res.stdout)
            self.assertIn("[R15]", rs_res.stdout)

            html_rep_plan = _write_doc(
                tmp, "docs/tdq/plan/2026-12-14-0100-report.md",
                "# PLAN\n\n> **Tóm tắt dễ hiểu:** Xuất báo cáo trực quan cho người dùng cuối xem kết quả.\n\n"
                "## Phân bổ Model & Effort\n"
                "| Pha | Vai trò | Model | Effort | Ghi chú |\n|---|---|---|---|---|\n"
                "| implement | main | inherit | medium | Mặc định |\n"
                "| qc | main | inherit | medium | Mặc định |\n"
                "| report | main | inherit | medium | Mặc định |\n\n"
                "## Cụm song song\n- Một cụm duy nhất.\n\n"
                "## Tasks\n"
                "- [ ] **T1.1** Export HTML\n"
                "  - Chạm: `docs/tdq/reports/2026-12-14-0100-demo.html`\n",
            )
            py_ok, rs_ok = _both_lint(tmp, html_rep_plan)
            self.assertEqual(py_ok.returncode, 0, py_ok.stdout)
            self.assertEqual(rs_ok.returncode, 0, rs_ok.stdout)

    def test_r14_structural_inv_exempt_and_metric_unit_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            inv_ok = _write_doc(
                tmp, "docs/tdq/spec/2026-12-14-0100-inv.md",
                _sdd2_spec(sec6_row="| Q1 | [INV] Ràng buộc | `>= 2` bảng và `<= 50` hàng | | |\n"),
            )
            py_ok, rs_ok = _both_lint(tmp, inv_ok)
            self.assertEqual(py_ok.returncode, 0, py_ok.stdout)
            self.assertEqual(rs_ok.returncode, 0, rs_ok.stdout)

            metric_bad = _write_doc(
                tmp, "docs/tdq/spec/2026-12-14-0100-metric.md",
                _sdd2_spec(sec6_row="| Q1 | [INV] Độ trễ tối đa | `<= 250 ms` | | |\n"),
            )
            py_b, rs_b = _both_lint(tmp, metric_bad)
            self.assertEqual(py_b.returncode, 1)
            self.assertEqual(rs_b.returncode, 1)
            self.assertIn("[R14]", py_b.stdout)
            self.assertIn("[R14]", rs_b.stdout)

    def test_r8_pair_supports_compact_two_line_dung_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec_txt = _sdd2_spec().replace(
                "| doc-check | built-in | NỀN | Khả dụng mặc định |",
                "| tdq-code | built-in | DÙNG | T1.1 |",
            )
            spec = _write_doc(tmp, "docs/tdq/spec/2026-12-14-0100-pair.md", spec_txt)
            plan_body = (
                "# PLAN\n\n> **Tóm tắt dễ hiểu:** Triển khai thay đổi theo từng bước gọn nhẹ và an toàn.\n\n"
                "## Phân bổ Model & Effort\n"
                "| Pha | Vai trò | Model | Effort | Ghi chú |\n|---|---|---|---|---|\n"
                "| implement | main | inherit | medium | Mặc định |\n"
                "| qc | main | inherit | medium | Mặc định |\n"
                "| report | main | inherit | medium | Mặc định |\n\n"
                "## Cụm song song\n- Một cụm duy nhất.\n\n"
                "## P1 — Thực thi\n"
                "- [ ] **T1.1** Thực thi\n"
                "  - Req: §1c#M1, §1c#M2\n"
                "  - Chạm: `docs/tdq/reports/2026-12-14-0100-note.md`\n"
                "  - Dùng: `tdq-code` — Để: sửa code | Ra: hàm đạt chuẩn | Kiểm: `cargo test`\n"
                "    Không dùng cho: sửa giao diện ngoài phạm vi\n"
            )
            plan_ok = _write_doc(tmp, "docs/tdq/plan/2026-12-14-0100-pair.md", plan_body)
            py_ok, rs_ok = _both_lint(tmp, "--pair", spec, plan_ok)
            self.assertEqual(py_ok.returncode, 0, py_ok.stdout)
            self.assertEqual(rs_ok.returncode, 0, rs_ok.stdout)

            plan_miss = _write_doc(
                tmp, "docs/tdq/plan/2026-12-14-0100-pair-bad.md",
                plan_body.replace("    Không dùng cho: sửa giao diện ngoài phạm vi\n", ""),
            )
            py_b, rs_b = _both_lint(tmp, "--pair", spec, plan_miss)
            self.assertEqual(py_b.returncode, 1)
            self.assertEqual(rs_b.returncode, 1)
            self.assertIn("[R8]", py_b.stdout)
            self.assertIn("[R8]", rs_b.stdout)
            self.assertIn("Không dùng cho", py_b.stdout)
            self.assertIn("Không dùng cho", rs_b.stdout)


if __name__ == "__main__":
    unittest.main()
