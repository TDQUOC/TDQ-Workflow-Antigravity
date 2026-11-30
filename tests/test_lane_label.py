"""Nhãn lane cho người đọc + bí danh cho người gõ.

Định danh máy vẫn là `quick`/`full` (không migrate state). Chỉ hai thứ đổi:
  - NHÃN người ĐỌC: lane_label() -> "chế độ nhanh (express)" / "chế độ chuyên sâu (deep)"
  - BÍ DANH người GÕ: normalize_lane() nhận nhanh|express|quick, chuyên sâu|deep|full
Spec: docs/tdq/spec/2026-08-12-0900-doi-ten-lane.md
"""
import sys
import tempfile
import unittest

from helper import read_state, run_state_cli, tdq_state

LABEL_QUICK = "express mode"
LABEL_FULL = "deep mode"


class LaneLabelTest(unittest.TestCase):
    def test_nhan_hai_lane(self):
        self.assertEqual(tdq_state.lane_label("quick"), LABEL_QUICK)
        self.assertEqual(tdq_state.lane_label("full"), LABEL_FULL)

    def test_lane_la_tra_lai_nguyen_chuoi(self):
        """Nhãn là lớp hiển thị, không phải lớp kiểm tra — lane lạ không được nổ."""
        self.assertEqual(tdq_state.lane_label("xyz"), "xyz")
        self.assertEqual(tdq_state.lane_label(None), "")

    def test_bang_nhan_phu_dung_hai_lane_hop_le(self):
        self.assertEqual(set(tdq_state.LANE_LABELS), {"quick", "full"})


class NormalizeLaneTest(unittest.TestCase):
    CASES = [
        ("quick", "quick"), ("nhanh", "quick"), ("express", "quick"),
        ("QUICK", "quick"), ("Express", "quick"), ("  nhanh  ", "quick"),
        ("full", "full"), ("deep", "full"), ("chuyen-sau", "full"),
        ("chuyensau", "full"), ("chuyên sâu", "full"), ("DEEP", "full"),
        ("xyz", None), ("", None), (None, None), ("quicky", None),
    ]

    def test_bang_bi_danh(self):
        for raw, want in self.CASES:
            with self.subTest(raw=raw):
                self.assertEqual(tdq_state.normalize_lane(raw), want)


class LaneCliAliasTest(unittest.TestCase):
    def test_init_bang_bi_danh_ghi_dinh_danh_cu(self):
        """`init t express` phải ghi lane=quick — bí danh chỉ ở cửa vào, state không đổi."""
        for alias, want in (("express", "quick"), ("chuyen-sau", "full"), ("nhanh", "quick")):
            with self.subTest(alias=alias), tempfile.TemporaryDirectory() as tmp:
                code, _, err = run_state_cli(tmp, "init", "2026-08-12-0900-t", alias)
                self.assertEqual(code, 0, err)
                self.assertEqual(read_state(tmp)["lane"], want)

    def test_init_lane_rac_van_bao_loi(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err = run_state_cli(tmp, "init", "2026-08-12-0900-t", "xyz")
            self.assertNotEqual(code, 0)
            self.assertIn("nhanh", err.lower())

    def test_approve_bi_danh_ghi_khoa_quick(self):
        for alias in ("nhanh", "express", "quick"):
            with self.subTest(alias=alias), tempfile.TemporaryDirectory() as tmp:
                run_state_cli(tmp, "init", "2026-08-12-0900-t", "nhanh")
                code, _, err = run_state_cli(tmp, "approve", alias, "--by", "duyệt " + alias)
                self.assertEqual(code, 0, err)
                self.assertTrue(read_state(tmp)["quick_approved"])


class UsageLabelTest(unittest.TestCase):
    def test_usage_neu_nhan_moi(self):
        self.assertIn("nhanh", tdq_state.USAGE)
        self.assertIn("express", tdq_state.USAGE)


if __name__ == "__main__":
    unittest.main()
