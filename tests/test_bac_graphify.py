"""Bậc 7 (đồ thị graphify) phải kiểm bằng HIỆU ỨNG — đồ thị cũ hơn mã nguồn — không kiểm sự tồn tại.

Tách ra từ `test_bac_lumen_hieu_ung.py` ở 0.58.0, khi bậc lumen bị gỡ và thang còn 7 bậc.
Mọi ca đều vá lớp chạm máy thật để suite chạy được trên máy chưa cài gì. Chạy riêng: `-k graphify`.
"""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

from helper import ROOT

sys.path.insert(0, os.path.join(ROOT, "scripts"))
import tdq_graphify  # noqa: E402
import tdq_lsp  # noqa: E402


class Bac7Graphify(unittest.TestCase):
    """Ca `graphify` — tầng bản đồ của bộ tìm kiếm 3 tầng.

    Đo được 2026-09-28: đồ thị của repo này cũ 8 ngày, 34% node (845/2415) trỏ vào một thư mục
    đã bị xoá. Không ai dựng lại, và không ai bị chặn vì không dựng lại — nên thang bậc phải nói.
    """

    def setUp(self):
        self.thu_muc = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.thu_muc, True)

    def _ghi_do_thi(self, tuoi_giay):
        duong = os.path.join(self.thu_muc, "graphify-out")
        os.makedirs(duong, exist_ok=True)
        tep = os.path.join(duong, "graph.json")
        with open(tep, "w", encoding="utf-8") as fh:
            fh.write("{}")
        moc = time.time() - tuoi_giay
        os.utime(tep, (moc, moc))
        return tep

    def test_graphify_thieu_binary_thi_canh_bao_kem_lenh_cai(self):
        with mock.patch.object(tdq_lsp.shutil, "which", return_value=None):
            b = tdq_lsp.bac7_graphify(self.thu_muc)
        self.assertFalse(b.dat)
        self.assertTrue(b.chi_canh_bao, "graphify là lớp bổ trợ — thiếu thì cảnh báo, không chặn")
        self.assertIn("graphify", b.lenh_cai)

    def test_graphify_chua_co_do_thi_thi_canh_bao(self):
        with mock.patch.object(tdq_lsp.shutil, "which", return_value="/usr/bin/graphify"), \
                mock.patch.object(tdq_lsp, "_moc_code_moi_nhat", return_value=time.time()):
            b = tdq_lsp.bac7_graphify(self.thu_muc)
        self.assertFalse(b.dat)
        self.assertIn("extract", b.lenh_cai)

    def test_graphify_do_thi_cu_hon_ma_nguon_thi_canh_bao(self):
        self._ghi_do_thi(tuoi_giay=7200)
        with mock.patch.object(tdq_lsp.shutil, "which", return_value="/usr/bin/graphify"), \
                mock.patch.object(tdq_lsp, "_moc_code_moi_nhat", return_value=time.time()):
            b = tdq_lsp.bac7_graphify(self.thu_muc)
        self.assertFalse(b.dat)
        self.assertIn("cũ hơn", b.chi_tiet)

    def test_graphify_do_thi_moi_hon_ma_nguon_thi_dat(self):
        self._ghi_do_thi(tuoi_giay=0)
        with mock.patch.object(tdq_lsp.shutil, "which", return_value="/usr/bin/graphify"), \
                mock.patch.object(tdq_lsp, "_moc_code_moi_nhat", return_value=time.time() - 3600):
            b = tdq_lsp.bac7_graphify(self.thu_muc)
        self.assertTrue(b.dat, b.chi_tiet)

    def test_graphify_khong_co_file_ma_nguon_thi_khong_ket_luan_cu(self):
        """Không có file mã nguồn nào để so thì bậc không được bịa ra một phán quyết."""
        self._ghi_do_thi(tuoi_giay=7200)
        with mock.patch.object(tdq_lsp.shutil, "which", return_value="/usr/bin/graphify"), \
                mock.patch.object(tdq_lsp, "_moc_code_moi_nhat", return_value=None):
            b = tdq_lsp.bac7_graphify(self.thu_muc)
        self.assertTrue(b.dat)

    def test_graphify_nam_trong_thang_bac(self):
        """Thang có đúng 8 bậc đánh số liền; graphify là bậc 7, module LSP là bậc 8 (0.59.0)."""
        b = tdq_lsp.chay_kiem(ROOT)
        self.assertEqual([x.so for x in b], [1, 2, 3, 4, 5, 6, 7, 8])
        self.assertEqual(b[6].ten, "đồ thị graphify")


class GraphifyProvenanceAndSoftDriftTests(unittest.TestCase):
    """Verify docs/tdq exclusions, .graphifyignore, stat pre-check, and soft-stale query semantics."""

    def setUp(self):
        self.thu_muc = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.thu_muc, True)
        os.makedirs(os.path.join(self.thu_muc, "scripts"), exist_ok=True)
        os.makedirs(os.path.join(self.thu_muc, "docs", "tdq"), exist_ok=True)
        os.makedirs(os.path.join(self.thu_muc, "tests"), exist_ok=True)
        with open(os.path.join(self.thu_muc, ".graphifyignore"), "w", encoding="utf-8") as fh:
            fh.write("tests/\n")
        with open(os.path.join(self.thu_muc, "scripts", "core.py"), "w", encoding="utf-8") as fh:
            fh.write("def Core():\n    return 1\n")
        with open(os.path.join(self.thu_muc, "docs", "tdq", "plan.md"), "w", encoding="utf-8") as fh:
            fh.write("# Plan\n")
        with open(os.path.join(self.thu_muc, "tests", "test_core.py"), "w", encoding="utf-8") as fh:
            fh.write("assert True\n")

    def _run_extract(self):
        def _runner(command, cwd, _timeout):
            if command == ["graphify", "wiki"]:
                wiki_dir = os.path.join(cwd, "graphify-out", "wiki")
                os.makedirs(wiki_dir, exist_ok=True)
                with open(os.path.join(wiki_dir, "index.md"), "w", encoding="utf-8") as fh:
                    fh.write("# Wiki\n")
            return 0, "ok"

        return tdq_graphify.full_extract(self.thu_muc, runner=_runner)

    def test_docs_tdq_and_ignored_tests_keep_graphify_fresh(self):
        self.assertTrue(self._run_extract().ok)
        graph_file = os.path.join(self.thu_muc, "graphify-out", "graph.json")
        with open(graph_file, "w", encoding="utf-8") as fh:
            json.dump({"nodes": [{"id": "n1", "label": "Core", "norm_label": "core"}], "links": []}, fh)
        future = time.time() + 10
        os.utime(graph_file, (future, future))

        with open(os.path.join(self.thu_muc, "docs", "tdq", "plan.md"), "a", encoding="utf-8") as fh:
            fh.write("edited\n")
        with open(os.path.join(self.thu_muc, "tests", "test_core.py"), "a", encoding="utf-8") as fh:
            fh.write("# ignored\n")

        self.assertFalse(tdq_graphify.freshness(self.thu_muc).stale)
        with mock.patch.object(tdq_lsp.shutil, "which", return_value="/usr/bin/graphify"):
            rung = tdq_lsp.bac7_graphify(self.thu_muc)
        self.assertTrue(rung.dat, rung.chi_tiet)

    def test_soft_stale_query_returns_matches_with_warning_while_strict_refuses(self):
        self.assertTrue(self._run_extract().ok)
        graph_file = os.path.join(self.thu_muc, "graphify-out", "graph.json")
        with open(graph_file, "w", encoding="utf-8") as fh:
            json.dump({"nodes": [{"id": "n1", "label": "Core", "norm_label": "core"}], "links": []}, fh)

        with open(os.path.join(self.thu_muc, "scripts", "core.py"), "w", encoding="utf-8") as fh:
            fh.write("def Core():\n    return 2\n")

        soft = tdq_graphify._query_graph(self.thu_muc, "Core")
        self.assertTrue(soft["ok"])
        self.assertTrue(soft["stale"])
        self.assertEqual(soft["matches"][0]["id"], "n1")
        self.assertTrue(soft.get("stale_warning"))

        strict = tdq_graphify._query_graph(self.thu_muc, "Core", strict=True)
        self.assertFalse(strict["ok"])
        self.assertEqual(strict["matches"], [])
        self.assertIn("Stale graph refused", strict["error"])


if __name__ == "__main__":
    unittest.main()
