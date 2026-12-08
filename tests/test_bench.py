"""Test cho scripts/tdq_bench.py — bộ cân đo mode main với mode đội.

Luật của bộ test này: không hằng số nào được đặt tay trong code sản phẩm. Test tự
dựng file thực đo giả để kiểm công thức, và kiểm luôn rằng thiếu file thì lệnh LỖI.
"""
import atexit
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import pytest
import helper  # noqa: F401  — chèn scripts/ vào sys.path
import tdq_bench

pytestmark = pytest.mark.xdist_group("serial_timing")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BENCH = os.path.join(ROOT, "scripts", "tdq_bench.py")


_THU_MUC_TRUE = []


def _path_co_true():
    """PATH bảo đảm có lệnh `true`, chạy qua chính trình thông dịch Python.

    Plan mẫu do `tdq_bench.sinh_plan` sinh ghi `Test: `true``, và `calibrate` chạy dòng đó qua
    shell. `true` chỉ có trong PATH của Git Bash; gọi từ cmd/PowerShell thì mọi ca `calibrate`
    đỏ vì lý do sai. Thiếu thì dựng `true.cmd` gọi `python -c "pass"` (luôn thoát 0) ở thư mục
    tạm, chèn vào đầu PATH của tiến trình con — không đụng `os.environ` của tiến trình test.
    """
    path = os.environ.get("PATH", "")
    if shutil.which("true"):
        return path
    if not _THU_MUC_TRUE:
        thu_muc = tempfile.mkdtemp(prefix="tdq-true-")
        atexit.register(shutil.rmtree, thu_muc, True)
        with open(os.path.join(thu_muc, "true.cmd"), "w", encoding="utf-8") as f:
            f.write(f'@"{sys.executable}" -c "pass"\r\n')
        _THU_MUC_TRUE.append(thu_muc)
    return _THU_MUC_TRUE[0] + os.pathsep + path


def chay(*args, env=None):
    proc = subprocess.run([sys.executable, BENCH, *args], capture_output=True,
                          encoding="utf-8", text=True, timeout=300,
                          env=dict(os.environ, TDQ_LOG="0", PATH=_path_co_true(),
                                   **(env or {})))
    return proc.returncode, proc.stdout, proc.stderr


class KhungTest(unittest.TestCase):
    """T1.1/T1.2 — khung CLI và log service."""

    def test_help_exit_0_va_liet_ke_du_4_lenh_con(self):
        rc, out, _err = chay("--help")
        self.assertEqual(rc, 0)
        for ten in ("gen-plan", "calibrate", "simulate", "scan"):
            self.assertIn(ten, out)

    def test_bon_lenh_con_deu_co_that_trong_bang_lenh(self):
        self.assertEqual(sorted(tdq_bench.LENH),
                         ["calibrate", "gen-plan", "scan", "simulate"])

    def test_thieu_lenh_con_thi_exit_2_chu_khong_lam_gi(self):
        rc, _out, err = chay()
        self.assertEqual(rc, 2)
        self.assertIn("Missing sub-command", err)

    def test_log_service_bat_mac_dinh_va_tat_bang_bien_moi_truong(self):
        proc = subprocess.run(
            [sys.executable, BENCH, "gen-plan", "--task", "2"],
            capture_output=True, encoding="utf-8", text=True, timeout=60,
            env={k: v for k, v in os.environ.items() if k != "TDQ_LOG"})
        self.assertNotEqual(proc.stderr.strip(), "")
        self.assertIn("gen-plan", proc.stderr)
        # timestamp ISO: [YYYY-MM-DDTHH:MM:SS]
        self.assertRegex(proc.stderr, r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\]")
        rc, _out, err = chay("gen-plan", "--task", "2")
        self.assertEqual(rc, 0)
        self.assertEqual(err.strip(), "")


class DungPlanTest(unittest.TestCase):
    """T2.1 — plan mẫu phải là plan TDQ hợp lệ, không phải chuỗi trang trí."""

    def _sinh(self, **kw):
        van_ban, so_cap = tdq_bench.sinh_plan(**kw)
        return van_ban, so_cap, tdq_bench._tasks_tu_van_ban(van_ban)

    def test_dung_so_task_va_dung_so_cap_chong_file(self):
        for so_task, chong in ((12, 0.25), (12, 0.0), (8, 1.0), (10, 0.5)):
            with self.subTest(so_task=so_task, chong=chong):
                _vb, so_cap, tasks = self._sinh(so_task=so_task, chong=chong)
                self.assertEqual(len(tasks), so_task)
                m = round(chong * so_task)
                self.assertEqual(so_cap, m * (m - 1) // 2)
                self.assertEqual(tdq_bench.dem_cap_chong(tasks), so_cap)

    def test_moi_task_khai_vung_file_nen_khong_roi_vao_vung_khoa(self):
        _vb, _cap, tasks = self._sinh(so_task=6, chong=0.0)
        for t in tasks:
            self.assertTrue(t.vung_file, f"{t.ma} không khai Chạm:")

    def test_phu_thuoc_lam_task_bi_giu_lai_cho_leader(self):
        _vb, _cap, tasks = self._sinh(so_task=6, chong=0.0, phu_thuoc=2)
        giu = [t.ma for t in tasks
               if tdq_bench.tdq_team.quyet_dinh_task(t, tasks) == ("tu_lam", "phu-thuoc")]
        self.assertEqual(len(giu), 2, f"giữ lại {giu}")

    def test_plan_sinh_ra_qua_duoc_doc_lint(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            duong = os.path.join(tmp, "plan-mau.md")
            rc, out, err = chay("gen-plan", "--task", "12", "--chong", "0.25",
                                "--ra", duong)
            self.assertEqual(rc, 0, err)
            self.assertIn("12 task", out)
            lint = subprocess.run(
                [sys.executable, os.path.join(ROOT, "scripts", "doc_lint.py"), duong],
                capture_output=True, encoding="utf-8", text=True, timeout=60)
            self.assertEqual(lint.returncode, 0, lint.stdout + lint.stderr)

    def test_tham_so_vo_ly_thi_loi_chu_khong_sinh_plan_rac(self):
        for args in (("--task", "0"), ("--chong", "1.5"), ("--phu-thuoc", "99")):
            with self.subTest(args=args):
                rc, _out, err = chay("gen-plan", *args)
                self.assertEqual(rc, 1)
                self.assertTrue(err.strip())


class PlanMauChayThatTest(unittest.TestCase):
    """T2.2 — plan mẫu phải chạy được với ĐÚNG công cụ thật, không phải bản mô phỏng."""

    def test_phan_cong_va_kiem_ke_chay_sach_tren_plan_mau(self):
        import tempfile
        goc = tempfile.mkdtemp(prefix="tdq-bench-test-")
        try:
            slug = "2026-01-01-0000-plan-mau-bench"
            repo, _rel = tdq_bench._dung_repo_tam(goc, slug, 5)
            wt = os.path.join(goc, "worktrees")
            _giay, rc, ra = tdq_bench._team(repo, "assign", wt=wt)
            self.assertEqual(rc, 0, ra)
            _giay, rc, ra = tdq_bench._team(repo, "audit", wt=wt)
            self.assertEqual(rc, 0, ra)
            duong = os.path.join(repo, "docs", "tdq", "team", f"{slug}.json")
            with open(duong, encoding="utf-8") as f:
                ban_do = json.load(f)
            self.assertEqual(len(ban_do["tasks"]), 5)
            for ma, rec in ban_do["tasks"].items():
                self.assertEqual(sorted(rec), ["dot", "ly_do", "quyet_dinh", "vung_file"],
                                 f"{ma} thiếu trường")
                self.assertEqual(rec["quyet_dinh"], "giao", f"{ma} bị giữ lại vô cớ")
        finally:
            import shutil
            shutil.rmtree(goc, ignore_errors=True)


# Hằng số đặt sẵn CHỈ dùng trong test, để kiểm tay công thức. Code sản phẩm không có
# số nào như thế này — nó bắt buộc đọc từ file thực đo.
HS_KIEM_TAY = {"t_task": 100.0, "t_tick": 10.0, "t_phat": 20.0,
               "t_kiem": 5.0, "t_hop": 5.0, "t_don": 15.0}


def _calibrate_fixture(*args):
    """Check calibration data/format with explicit samples, not real git work."""
    output, error = io.StringIO(), io.StringIO()
    with mock.patch.object(tdq_bench, "_do_mot_luot", side_effect=lambda task: {
            name: [value] * (1 if name in ("t_phat", "t_don") else task)
            for name, value in HS_KIEM_TAY.items()}), \
            mock.patch.dict(os.environ, {"TDQ_LOG": "0"}), \
            redirect_stdout(output), redirect_stderr(error):
        code = tdq_bench.main(list(args))
    return code, output.getvalue(), error.getvalue()


def _file_thuc_do(thu_muc, hang_so=None, bo=(), so_mau=3):
    hang_so = dict(hang_so or HS_KIEM_TAY)
    du_lieu = {"slug": "test", "ngay": "2026-01-01", "hang_so": {
        ten: {"giay": giay, "so_mau": so_mau, "do_tan": 0.0, "nguon": "stub",
              "mau": [giay] * so_mau}
        for ten, giay in hang_so.items() if ten not in bo}}
    duong = os.path.join(thu_muc, "thuc-do.json")
    with open(duong, "w", encoding="utf-8") as f:
        json.dump(du_lieu, f, ensure_ascii=False)
    return duong


class HangSoTest(unittest.TestCase):
    """T3.1 — cấm bịa hằng số. Thiếu số thật thì lệnh phải chết, không đoán."""

    def test_thieu_file_thuc_do_thi_loi_va_khong_in_bang(self):
        rc, out, err = chay("simulate", "--task", "4")
        self.assertEqual(rc, 1)
        self.assertNotIn("| Metric |", out)
        self.assertIn("--thuc-do", err)

    def test_file_thuc_do_khong_ton_tai_thi_neu_ten_file_phai_co(self):
        rc, out, err = chay("simulate", "--thuc-do", "/khong/co/that.json")
        self.assertEqual(rc, 1)
        self.assertEqual(out.strip(), "")
        self.assertIn("/khong/co/that.json", err)
        self.assertIn("calibrate", err)

    def test_thieu_mot_hang_so_thi_goi_ten_hang_so_do(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            duong = _file_thuc_do(tmp, bo=("t_hop",))
            rc, out, err = chay("simulate", "--thuc-do", duong, "--task", "4")
            self.assertEqual(rc, 1)
            self.assertNotIn("| Metric |", out)
            self.assertIn("t_hop", err)

    def test_hang_so_ghi_0_mau_bi_tu_choi(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            duong = _file_thuc_do(tmp, so_mau=0)
            with self.assertRaises(tdq_bench.LoiThieuSo) as bat:
                tdq_bench.nap_hang_so(duong)
            self.assertIn("so_mau", str(bat.exception))

    def test_file_thuc_do_hong_thi_bao_do_lai_chu_khong_van_traceback(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            duong = os.path.join(tmp, "hong.json")
            with open(duong, "w", encoding="utf-8") as f:
                f.write("{khong-phai-json")
            rc, _out, err = chay("simulate", "--thuc-do", duong)
            self.assertEqual(rc, 1)
            self.assertNotIn("Traceback", err)
            self.assertIn("Measure again", err)


class CongThucTest(unittest.TestCase):
    """T3.2 — số máy in ra phải khớp số tính tay ghi ngay trong test."""

    def test_vi_du_4_task_2_dot_khop_so_tinh_tay(self):
        van_ban, _cap = tdq_bench.sinh_plan(4, chong=0.5)
        kq = tdq_bench.mo_phong_van_ban(van_ban, HS_KIEM_TAY)
        # Tính tay: T1.1 và T1.2 cùng `src/chung.py` nên phải nằm hai đợt khác nhau.
        # Đợt 1 = {T1.1, T1.3, T1.4}, đợt 2 = {T1.2}; mỗi task (e10m = 600s), phí setup t_phat trả 1 lần.
        self.assertEqual((kq.so_task, kq.so_giao, kq.so_tu_lam, kq.so_dot), (4, 4, 0, 2))
        # T_main = 4×600 + 4×10 = 2440
        self.assertAlmostEqual(kq.t_main, 2440.0)
        # T_đội = 20 + 2×(5+5) + 2×600 + 15 + max(0, 0−1200) = 40 + 1200 + 15 = 1255
        self.assertAlmostEqual(kq.t_doi, 1255.0)
        self.assertEqual(kq.thang, "đội")
        # Biến thể kèm tick: 1255 + 4×10 = 1295
        self.assertAlmostEqual(kq.t_doi_kem_tick, 1295.0)

    def test_leader_lam_chen_duoc_cong_dung_phan_vuot(self):
        # 4 task (e10m = 600s), 2 task cuối phụ thuộc → leader giữ 2, giao 2 (rời nhau → 1 đợt).
        van_ban, _cap = tdq_bench.sinh_plan(4, chong=0.0, phu_thuoc=2)
        kq = tdq_bench.mo_phong_van_ban(van_ban, HS_KIEM_TAY)
        self.assertEqual((kq.so_giao, kq.so_tu_lam, kq.so_dot), (2, 2, 1))
        # chen = max(0, 2×600 − 1×600) = 600
        self.assertAlmostEqual(kq.chen, 600.0)
        # T_đội = (20+5+5) + 600 + 15 + 600 = 1245 ; T_main = 4×600 + 4×10 = 2440
        self.assertAlmostEqual(kq.t_doi, 1245.0)
        self.assertAlmostEqual(kq.t_main, 2440.0)

    def test_bang_in_ra_co_du_dong_va_cau_ket_luan_thang(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            duong = _file_thuc_do(tmp)
            rc, out, _err = chay("simulate", "--thuc-do", duong, "--task", "4",
                                 "--chong", "0.5")
            self.assertEqual(rc, 0)
            self.assertIn("| Metric | main | team |", out)
            self.assertIn("Winner: đội", out)
            self.assertIn("4 task", out)


class QuetTest(unittest.TestCase):
    """T3.3 — quét dải tỉ lệ tách được, phải chỉ ra ngưỡng đổi chiều."""

    def test_quet_in_bang_va_neu_ro_nguong_doi_chieu(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            duong = _file_thuc_do(tmp)
            rc, out, _err = chay("scan", "--thuc-do", duong, "--task", "12",
                                 "--buoc", "10")
            self.assertEqual(rc, 0)
            self.assertIn("| Splittable | Waves |", out)
            self.assertIn("THRESHOLD:", out)
            dong = [d for d in out.splitlines() if d.startswith("| ") and "%" in d]
            self.assertEqual(len(dong), 11)      # 0,10,…,100
            thang = [d.rsplit("|", 2)[1].strip() for d in dong]
            self.assertIn("main", thang)
            self.assertIn("đội", thang)

    def test_quet_khong_dung_hang_so_bia_khi_thieu_file(self):
        rc, out, err = chay("scan", "--task", "6")
        self.assertEqual(rc, 1)
        self.assertNotIn("| Splittable |", out)
        self.assertIn("--thuc-do", err)


class BienTest(unittest.TestCase):
    """T3.4 — plan không tách được thì mode đội KHÔNG được thắng."""

    def test_bien_6_task_cung_mot_file_thi_doi_khong_nhanh_hon(self):
        van_ban, so_cap = tdq_bench.sinh_plan(6, chong=1.0)
        self.assertEqual(so_cap, 15)             # C(6,2)
        kq = tdq_bench.mo_phong_van_ban(van_ban, HS_KIEM_TAY)
        self.assertEqual(kq.so_dot, 6)           # mỗi task một đợt
        # T_main = 6×600 + 6×10 = 3660 ; T_đội = 20 + 6×(5+5) + 6×600 + 15 = 3695
        self.assertAlmostEqual(kq.t_main, 3660.0)
        self.assertAlmostEqual(kq.t_doi, 3695.0)
        self.assertGreaterEqual(kq.t_doi, kq.t_main)
        self.assertEqual(kq.thang, "main")

    def test_bien_giu_dung_voi_moi_bo_hang_so_duong(self):
        for t_task in (30.0, 100.0, 600.0):
            with self.subTest(t_task=t_task):
                hs = dict(HS_KIEM_TAY, t_task=t_task)
                van_ban, _cap = tdq_bench.sinh_plan(6, chong=1.0)
                kq = tdq_bench.mo_phong_van_ban(van_ban, hs)
                self.assertGreaterEqual(kq.t_doi, kq.t_main)


class ThucDoTest(unittest.TestCase):
    """T4.1 — lượt đo phải chạy vòng đội THẬT rồi ghi số, và dọn sạch sau lưng."""

    def test_thuc_do_ghi_du_6_hang_so_kem_so_mau_va_do_tan(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            ra = os.path.join(tmp, "thuc-do.json")
            rc, out, err = chay("calibrate", "--ra", ra, "--task", "3", "--lap", "3")
            self.assertEqual(rc, 0, err)
            with open(ra, encoding="utf-8") as f:
                du_lieu = json.load(f)
            self.assertEqual(sorted(du_lieu["hang_so"]), sorted(tdq_bench.HANG_SO))
            for ten, rec in du_lieu["hang_so"].items():
                self.assertGreaterEqual(rec["so_mau"], 3, ten)
                self.assertIn("do_tan", rec)
                self.assertIn(rec["nguon"], tdq_bench.NGUON_HOP_LE)
                self.assertEqual(len(rec["mau"]), rec["so_mau"], ten)
            self.assertIn("t_task", out)

    def test_thuc_do_khong_de_lai_worktree_hay_thu_muc_tam(self):
        import glob
        import tempfile
        # So TRƯỚC-SAU chứ không đòi thư mục tạm rỗng tuyệt đối: máy có thể đang chạy
        # một lượt đo khác, và test này chỉ chịu trách nhiệm cho rác của chính nó.
        khuon = os.path.join(tempfile.gettempdir(), "tdq-bench-*")
        truoc = set(glob.glob(khuon))
        with tempfile.TemporaryDirectory() as tmp:
            ra = os.path.join(tmp, "thuc-do.json")
            rc, _out, err = chay("calibrate", "--ra", ra, "--task", "3", "--lap", "1",
                                 "--cho-it-mau")
            self.assertEqual(rc, 0, err)
        self.assertEqual(set(glob.glob(khuon)) - truoc, set())

    def test_mau_that_thay_han_so_stub_va_danh_dau_nguon(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            ra = os.path.join(tmp, "thuc-do.json")
            rc, _out, err = _calibrate_fixture("calibrate", "--ra", ra, "--task", "3", "--lap", "1",
                                 "--cho-it-mau",
                                 "--mau-that", "t_task=91.2,t_task=104.7,t_task=88.0")
            self.assertEqual(rc, 0, err)
            with open(ra, encoding="utf-8") as f:
                rec = json.load(f)["hang_so"]["t_task"]
            self.assertEqual(rec["nguon"], "that")
            self.assertEqual(rec["so_mau"], 3)
            self.assertAlmostEqual(rec["giay"], (91.2 + 104.7 + 88.0) / 3, places=3)
            self.assertGreater(rec["do_tan"], 0)

    def test_mau_that_sai_khuon_thi_loi_ro_rang(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            ra = os.path.join(tmp, "thuc-do.json")
            for chuoi in ("t_task", "t_khong_co=1", "t_task=nhanh"):
                with self.subTest(chuoi=chuoi):
                    rc, _out, err = _calibrate_fixture("calibrate", "--ra", ra, "--task", "2",
                                         "--lap", "1", "--cho-it-mau",
                                         "--mau-that", chuoi)
                    self.assertEqual(rc, 1)
                    self.assertNotIn("Traceback", err)

    def test_khong_du_3_mau_thi_tu_choi_ghi_file(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            ra = os.path.join(tmp, "thuc-do.json")
            rc, _out, err = _calibrate_fixture("calibrate", "--ra", ra, "--task", "1", "--lap", "1")
            self.assertEqual(rc, 1)
            self.assertFalse(os.path.exists(ra))
            self.assertIn("samples", err)

    def test_repo_that_khong_moc_nhanh_hay_worktree_nao(self):
        import tempfile
        def nhanh_tdq():
            # So trước/sau chứ không đòi rỗng: chạy trong worktree của một đội đang làm thì
            # nhánh `tdq/*` của chính đội đó đã có sẵn — không phải do `calibrate` mọc ra.
            return subprocess.run(["git", "-C", ROOT, "branch", "--list", "tdq/*"],
                                  capture_output=True, encoding="utf-8", text=True,
                                  timeout=60).stdout
        truoc = subprocess.run(["git", "-C", ROOT, "worktree", "list"],
                               capture_output=True, encoding="utf-8", text=True, timeout=60).stdout
        nhanh_truoc = nhanh_tdq()
        with tempfile.TemporaryDirectory() as tmp:
            chay("calibrate", "--ra", os.path.join(tmp, "t.json"), "--task", "3",
                 "--lap", "1", "--cho-it-mau")
        sau = subprocess.run(["git", "-C", ROOT, "worktree", "list"],
                             capture_output=True, encoding="utf-8", text=True, timeout=60).stdout
        self.assertEqual(truoc, sau)
        self.assertEqual(nhanh_tdq(), nhanh_truoc)


class VongFix1Test(unittest.TestCase):
    """Vòng fix 1 — mọi ca agent QC độc lập bới ra. Đỏ trước khi vá, xanh sau khi vá."""

    def test_lap_0_bi_tu_choi(self):
        """`--lap 0` + `--mau-that` = bịa trọn 6 hằng số mà file vẫn ghi nguon=that."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            ra = os.path.join(tmp, "bia.json")
            chuoi = ",".join(f"{ten}=1.0" for ten in tdq_bench.HANG_SO for _ in range(3))
            rc, _out, err = chay("calibrate", "--ra", ra, "--lap", "0", "--mau-that", chuoi)
            self.assertEqual(rc, 1)
            self.assertFalse(os.path.exists(ra))
            self.assertIn("--lap", err)
            self.assertNotIn("Traceback", err)

    def test_mau_that_ghi_ro_la_nhap_tay(self):
        """Số người nhập phải mang cach_do=nhap-tay, và mẫu máy đo phải còn ở mau_may."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            ra = os.path.join(tmp, "thuc-do.json")
            chuoi = "t_task=90.0,t_task=100.0,t_task=110.0"
            rc, _out, _err = _calibrate_fixture("calibrate", "--ra", ra, "--task", "3", "--lap", "1",
                                  "--cho-it-mau", "--mau-that", chuoi)
            self.assertEqual(rc, 0)
            with open(ra, encoding="utf-8") as f:
                bang = json.load(f)["hang_so"]
            self.assertEqual(bang["t_task"]["cach_do"], "nhap-tay")
            self.assertIn("mau_may", bang["t_task"])
            self.assertEqual(bang["t_phat"]["cach_do"], "may")
            self.assertNotIn("mau_may", bang["t_phat"])

    def test_so_mau_duoi_nguong_bi_tu_choi_luc_doc(self):
        """Cửa so_mau phải khoá ở chỗ ĐỌC: file có thể bị sửa tay sau khi ghi."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            duong = _file_thuc_do(tmp, so_mau=1)
            rc, out, err = chay("simulate", "--thuc-do", duong, "--task", "4")
            self.assertEqual(rc, 1)
            self.assertNotIn("| Metric |", out)
            self.assertIn("so_mau", err)
            self.assertNotIn("Traceback", err)

    def test_hang_so_am_hoac_vo_cuc_bi_tu_choi(self):
        import tempfile
        for xau in (-5.0, 0.0, float("inf")):
            with self.subTest(giay=xau), tempfile.TemporaryDirectory() as tmp:
                hs = dict(HS_KIEM_TAY, t_task=xau)
                duong = _file_thuc_do(tmp, hang_so=hs)
                rc, out, err = chay("simulate", "--thuc-do", duong, "--task", "4")
                self.assertEqual(rc, 1)
                self.assertNotIn("| Metric |", out)
                self.assertIn("t_task", err)
                self.assertNotIn("Traceback", err)

    def test_moi_ca_hong_deu_bao_loi_co_lenh_sua(self):
        """5 ca hỏng agent QC tìm được: không ca nào được văng traceback thô."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            tot = _file_thuc_do(tmp)
            chu = _file_thuc_do(os.path.join(tmp, ""), hang_so=dict(
                HS_KIEM_TAY, t_task="nhanh"))
            khong_so = os.path.join(tmp, "null.json")
            with open(tot, encoding="utf-8") as f:
                du_lieu = json.load(f)
            du_lieu["hang_so"]["t_task"]["giay"] = None
            with open(khong_so, "w", encoding="utf-8") as f:
                json.dump(du_lieu, f)
            ca = [
                ("plan không có", ("simulate", "--thuc-do", tot,
                                   "--plan", os.path.join(tmp, "khong-co.md"))),
                ("thư mục ra không có", ("gen-plan", "--task", "2", "--ra",
                                         os.path.join(tmp, "khong/co/plan.md"))),
                ("giay không phải số", ("simulate", "--thuc-do", chu, "--task", "4")),
                ("giay null", ("simulate", "--thuc-do", khong_so, "--task", "4")),
                ("buoc 0", ("scan", "--thuc-do", tot, "--buoc", "0")),
                ("buoc âm", ("scan", "--thuc-do", tot, "--buoc", "-10")),
            ]
            for ten, lenh in ca:
                with self.subTest(ca=ten):
                    rc, out, err = chay(*lenh)
                    self.assertEqual(rc, 1)
                    self.assertNotIn("Traceback", err)
                    self.assertIn("tdq_bench.py", err)   # lỗi phải kèm câu lệnh sửa
                    self.assertNotIn("| Splittable |", out)

    def test_he_so_agent_lam_doi_thua_khi_agent_con_cham_hon(self):
        """Trục độ nhạy agent QC chỉ ra: agent con chậm gấp đôi thì lợi thế bốc hơi."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            duong = _file_thuc_do(tmp)
            rc, nhanh, _err = chay("simulate", "--thuc-do", duong, "--task", "12",
                                   "--chong", "0.5", "--he-so-agent", "1")
            self.assertEqual(rc, 0)
            self.assertIn("agent factor 1.0", nhanh)
            rc, cham, _err = chay("simulate", "--thuc-do", duong, "--task", "12",
                                  "--chong", "0.5", "--he-so-agent", "3")
            self.assertEqual(rc, 0)
            self.assertIn("agent factor 3.0", cham)
            self.assertIn("Winner: đội", nhanh)
            self.assertIn("Winner: main", cham)
            rc, quet, _err = chay("scan", "--thuc-do", duong, "--task", "12",
                                  "--buoc", "50", "--he-so-agent", "2")
            self.assertEqual(rc, 0)
            self.assertIn("agent factor 2.0", quet)


if __name__ == "__main__":
    unittest.main()


class HeSoCodexTest(unittest.TestCase):
    """T8.1 — hệ số mode `codex` là khoá TUỲ CHỌN của file thực đo.

    Hai tính chất phải cùng đúng: file đo CŨ (không có khoá) vẫn chạy y như trước,
    và file đo mới in thêm cột `codex`. Nếu chỉ kiểm ca mới thì mọi file đo đã ghi
    trước hôm nay bỗng thành lỗi — một phép đo cũ không được hết hạn vì mode mới.
    """

    def _file(self, thu_muc, codex=None, so_mau=3):
        import copy
        hs = copy.deepcopy(HS_KIEM_TAY)
        duong = _file_thuc_do(thu_muc, hang_so=hs, so_mau=so_mau)
        if codex is not None:
            with open(duong, encoding="utf-8") as f:
                du_lieu = json.load(f)
            for ten, giay in codex.items():
                du_lieu["hang_so"][ten] = {"giay": giay, "so_mau": so_mau, "do_tan": 0.0,
                                           "nguon": "that", "mau": [giay] * so_mau}
            with open(duong, "w", encoding="utf-8") as f:
                json.dump(du_lieu, f, ensure_ascii=False)
        return duong

    def test_file_do_cu_khong_co_khoa_van_chay_nhu_truoc(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            duong = self._file(tmp)
            rc, out, _err = chay("simulate", "--thuc-do", duong, "--task", "4")
            self.assertEqual(rc, 0)
            self.assertIn("| Metric | main | team |", out)
            self.assertNotIn("| codex |", out)
            self.assertIn("codex", out.lower(), "phải nói vì sao KHÔNG có dòng codex")

    def test_co_khoa_thi_in_ba_mode(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            duong = self._file(tmp, codex={"t_codex": 105.8, "t_codex_khoi_dong": 5.0})
            rc, out, _err = chay("simulate", "--thuc-do", duong, "--task", "4")
            self.assertEqual(rc, 0)
            self.assertIn("| Metric | main | team | codex |", out)
            self.assertIn("Winner:", out)

    def test_khoi_dong_co_dinh_cong_vao_tung_task(self):
        """4 task × (105,8 + 5) + tick — số tính tay nằm ngay trong test."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            duong = self._file(tmp, codex={"t_codex": 105.8, "t_codex_khoi_dong": 5.0})
            hs = tdq_bench.nap_hang_so(duong)
            hs_codex = tdq_bench.nap_hang_so_codex(duong)[0]
            van_ban, _ = tdq_bench.sinh_plan(4, chong=0.5)
            kq = tdq_bench.mo_phong_van_ban(van_ban, hs, hs_codex=hs_codex)
            mong = 4 * (105.8 + 5.0) + 4 * hs["t_tick"]
            self.assertAlmostEqual(kq.t_codex, mong, places=6)

    def test_so_mau_duoi_nguong_thi_tu_choi_khoa_codex(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            duong = self._file(tmp, codex={"t_codex": 105.8, "t_codex_khoi_dong": 5.0},
                               so_mau=1)
            with self.assertRaises(tdq_bench.LoiThieuSo) as bat:
                tdq_bench.nap_hang_so_codex(duong)
            self.assertIn("so_mau", str(bat.exception))

    def test_khai_nua_voi_thi_bao_thieu_chu_khong_doan_not(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            duong = self._file(tmp, codex={"t_codex": 105.8})
            hs_codex, ly_do = tdq_bench.nap_hang_so_codex(duong)
            self.assertIsNone(hs_codex)
            self.assertIn("t_codex_khoi_dong", ly_do)

    def test_he_so_codex_khong_duoc_viet_cung_trong_nguon(self):
        """Số 5s khởi động phải tới từ file đo, không phải từ một literal trong code."""
        with open(os.path.join(ROOT, "scripts", "tdq_bench.py"), encoding="utf-8") as f:
            nguon = f.read()
        for so in ("105.8", "= 5.0", "= 5 "):
            self.assertFalse(so in nguon,
                             f"hệ số {so!r} bị viết cứng trong tdq_bench.py — phải đọc file đo")


class LogCodexTest(unittest.TestCase):
    """T8.2 — `calibrate` lấy mẫu từ DÒNG LOG lúc implement, không chạy vòng đo riêng.

    Vì sao đọc log thay vì chạy thêm một vòng benchmark: một vòng tổng hợp đo Codex
    trên plan giả, còn dòng log là số của chính công việc thật vừa làm. Số thật rẻ hơn
    và đúng hơn — nó đã được trả tiền một lần rồi.
    """

    DONG = ('[2026-09-12T09:00:01+07:00] luot T1.1 · model=gpt-5-codex · home=/tmp/h · '
            '101.5s · xong · sha256=abc · dau="x"')

    def _log(self, thu_muc, giay, trang_thai="xong"):
        duong = os.path.join(thu_muc, "implement.log")
        with open(duong, "w", encoding="utf-8") as f:
            for i, s in enumerate(giay):
                f.write(f'[2026-09-12T09:0{i}:01+07:00] luot T1.{i} · model=gpt-5-codex · '
                        f'home=/tmp/h · {s}s · {trang_thai} · sha256=abc · dau="x"\n')
        return duong

    def test_doc_dung_giay_va_ma_task(self):
        mau = tdq_bench.doc_log_codex(self.DONG)
        self.assertEqual(mau, [("T1.1", 101.5)])

    def test_bo_qua_luot_khong_xong(self):
        """Một lượt `timeout` hay `deny` không phải một mẫu thời gian làm task."""
        for trang_thai in ("timeout", "deny", "fail"):
            with self.subTest(trang_thai=trang_thai):
                self.assertEqual(tdq_bench.doc_log_codex(
                    self.DONG.replace("· xong ·", f"· {trang_thai} ·")), [])

    def test_ba_mau_thi_ghi_duoc_hang_so_codex(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            log = self._log(tmp, [101.5, 110.0, 99.5])
            ra = os.path.join(tmp, "thuc-do.json")
            rc, out, err = _calibrate_fixture("calibrate", "--ra", ra, "--lap", "3", "--task", "3",
                                "--log-codex", log,
                                "--mau-that", "t_codex_khoi_dong=5.0,t_codex_khoi_dong=5.2,"
                                              "t_codex_khoi_dong=4.9")
            self.assertEqual(rc, 0, err)
            with open(ra, encoding="utf-8") as f:
                bang = json.load(f)["hang_so"]
            self.assertIn("t_codex", bang)
            self.assertEqual(bang["t_codex"]["so_mau"], 3)
            self.assertEqual(bang["t_codex"]["nguon"], "that")
            self.assertAlmostEqual(bang["t_codex"]["giay"], 103.6666667, places=4)
            hs_codex, ly_do = tdq_bench.nap_hang_so_codex(ra)
            self.assertEqual(ly_do, "")
            self.assertAlmostEqual(hs_codex["t_codex_khoi_dong"], 5.0333333, places=4)

    def test_hai_mau_thi_tu_choi_va_noi_con_thieu_may_mau(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            log = self._log(tmp, [101.5, 110.0])
            ra = os.path.join(tmp, "thuc-do.json")
            rc, _out, err = _calibrate_fixture("calibrate", "--ra", ra, "--lap", "3", "--task", "3",
                                 "--log-codex", log)
            self.assertEqual(rc, 1)
            self.assertIn("t_codex", err)
            self.assertIn("1 more", err)
            self.assertFalse(os.path.exists(ra), "từ chối thì không được để lại file nửa vời")

    def test_khong_dua_log_thi_file_do_khong_co_khoa_codex(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            ra = os.path.join(tmp, "thuc-do.json")
            rc, _out, err = _calibrate_fixture("calibrate", "--ra", ra, "--lap", "3", "--task", "3")
            self.assertEqual(rc, 0, err)
            with open(ra, encoding="utf-8") as f:
                self.assertNotIn("t_codex", json.load(f)["hang_so"])


class EarlyValidationTest(unittest.TestCase):
    """Invalid calibration inputs must fail before expensive work or output."""

    def reject_before_measurement(self, output, *options):
        args = tdq_bench.build_parser().parse_args(
            ["calibrate", "--ra", output, "--lap", "3", *options])
        with mock.patch.object(tdq_bench, "_do_mot_luot",
                               side_effect=AssertionError("machine round started")) as measured:
            with self.assertRaises(tdq_bench.LoiThieuSo):
                tdq_bench.lenh_thuc_do(args)
        measured.assert_not_called()

    def test_bad_manual_input_keeps_existing_output_and_never_measures(self):
        values = ("t_task", "unknown=1", "t_task=bad", "t_task=nan", "t_task=inf",
                  "t_task=-1", "t_task=0", "t_task=1,t_task=2",
                  "t_codex=1,t_codex=2,t_codex=3")
        for value in values:
            with self.subTest(value=value), tempfile.TemporaryDirectory() as tmp:
                output = os.path.join(tmp, "existing.json")
                with open(output, "w", encoding="utf-8") as stream:
                    stream.write("existing evidence")
                self.reject_before_measurement(output, "--mau-that", value)
                with open(output, encoding="utf-8") as stream:
                    self.assertEqual(stream.read(), "existing evidence")

    def test_bad_log_and_missing_codex_samples_never_measure_or_create_output(self):
        for kind in ("missing", "empty", "unfinished", "short", "zero"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                log_path = os.path.join(tmp, "codex.log")
                if kind != "missing":
                    line = LogCodexTest.DONG
                    text = {"empty": "", "unfinished": line.replace("· xong ·", "· timeout ·"),
                            "short": line + "\n" + line, "zero": line.replace("101.5s", "0.0s")}[kind]
                    with open(log_path, "w", encoding="utf-8") as stream:
                        stream.write(text)
                output = os.path.join(tmp, "output.json")
                self.reject_before_measurement(
                    output, "--log-codex", log_path, "--mau-that",
                    "t_codex_khoi_dong=1,t_codex_khoi_dong=1,t_codex_khoi_dong=1")
                self.assertFalse(os.path.exists(output))

    def test_predictable_machine_shortfall_never_measures(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = os.path.join(tmp, "output.json")
            self.reject_before_measurement(output, "--lap", "1", "--task", "1")
            self.assertFalse(os.path.exists(output))

    def test_valid_inputs_measure_and_preserve_machine_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = os.path.join(tmp, "output.json")
            log_path = os.path.join(tmp, "codex.log")
            with open(log_path, "w", encoding="utf-8") as stream:
                stream.write((LogCodexTest.DONG + "\n") * 3)
            args = tdq_bench.build_parser().parse_args([
                "calibrate", "--ra", output, "--lap", "3", "--log-codex", log_path,
                "--mau-that", "t_task=90,t_task=100,t_task=110,"
                "t_codex_khoi_dong=1,t_codex_khoi_dong=2,t_codex_khoi_dong=3"])
            samples = {name: [value] for name, value in HS_KIEM_TAY.items()}
            with mock.patch.object(tdq_bench, "_do_mot_luot", return_value=samples) as measured, \
                    mock.patch.object(tdq_bench, "nap_log_codex", wraps=tdq_bench.nap_log_codex) as read_log:
                self.assertEqual(tdq_bench.lenh_thuc_do(args), 0)
            self.assertEqual(measured.call_count, 3)
            read_log.assert_called_once_with(log_path)
            with open(output, encoding="utf-8") as stream:
                data = json.load(stream)
            self.assertEqual(data["hang_so"]["t_task"]["mau"], [90.0, 100.0, 110.0])
            self.assertEqual(data["hang_so"]["t_task"]["mau_may"], [100.0] * 3)
            self.assertEqual(data["hang_so"]["t_task"]["cach_do"], "nhap-tay")
            self.assertEqual(data["hang_so"]["t_codex"]["cach_do"], "doc-log")
            self.assertEqual(data["hang_so"]["t_codex_khoi_dong"]["cach_do"], "nhap-tay")

    def test_actual_machine_shortfall_is_still_checked_after_measurement(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = os.path.join(tmp, "output.json")
            args = tdq_bench.build_parser().parse_args(["calibrate", "--ra", output])
            with mock.patch.object(tdq_bench, "_do_mot_luot",
                                   return_value={name: [] for name in tdq_bench.HANG_SO}) as measured:
                with self.assertRaises(tdq_bench.LoiThieuSo):
                    tdq_bench.lenh_thuc_do(args)
            self.assertEqual(measured.call_count, 3)
            self.assertFalse(os.path.exists(output))

    def test_debug_short_samples_still_require_a_machine_round(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = os.path.join(tmp, "output.json")
            args = tdq_bench.build_parser().parse_args([
                "calibrate", "--ra", output, "--lap", "1", "--task", "1", "--cho-it-mau"])
            with mock.patch.object(tdq_bench, "_do_mot_luot",
                                   return_value={name: [value] for name, value in HS_KIEM_TAY.items()}) as measured:
                self.assertEqual(tdq_bench.lenh_thuc_do(args), 0)
            measured.assert_called_once_with(1)
            with open(output, encoding="utf-8") as stream:
                self.assertEqual(json.load(stream)["hang_so"]["t_task"]["so_mau"], 1)

    def test_cli_rejects_nonfinite_samples_without_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = os.path.join(tmp, "output.json")
            code, _out, error = chay("calibrate", "--ra", output, "--lap", "1",
                                    "--task", "1", "--cho-it-mau", "--mau-that", "t_task=nan")
            self.assertEqual(code, 1)
            self.assertNotIn("Traceback", error)
            self.assertFalse(os.path.exists(output))


class UpgradeP21Test(unittest.TestCase):
    """P2-1 upgrade: (eNm), Ready-Queue cap=6, 1x setup fee, tcas_mode, --swarm-hooks, --mac-dinh."""

    def test_enm_durations_and_fallback_to_t_task_when_absent(self):
        plan_with_est = (
            "# PLAN — Mixed estimates\n\n## P1 — Tasks\n\n"
            "- [ ] **T1.1** (e5m) First — Test: `pytest`\n  - Chạm: `src/a.py`\n"
            "- [ ] **T1.2** (e10m) Second — Test: `pytest`\n  - Chạm: `src/b.py`\n"
            "- [ ] **T1.3** (e15m) Third — Test: `pytest`\n  - Chạm: `src/c.py`\n"
        )
        kq_est = tdq_bench.mo_phong_van_ban(plan_with_est, HS_KIEM_TAY)
        self.assertAlmostEqual(kq_est.t_main, 300.0 + 600.0 + 900.0 + 3 * 10.0)
        self.assertAlmostEqual(kq_est.tong_max, 900.0)
        self.assertAlmostEqual(kq_est.phi_dot, 30.0)
        self.assertAlmostEqual(kq_est.t_doi, 30.0 + 900.0 + 15.0)

        plan_no_est = (
            "# PLAN — No estimate labels\n\n## P1 — Tasks\n\n"
            "- [ ] **T1.1** First — Test: `pytest`\n  - Chạm: `src/a.py`\n"
            "- [ ] **T1.2** Second — Test: `pytest`\n  - Chạm: `src/b.py`\n"
            "- [ ] **T1.3** Third — Test: `pytest`\n  - Chạm: `src/c.py`\n"
        )
        kq_fb = tdq_bench.mo_phong_van_ban(plan_no_est, HS_KIEM_TAY)
        self.assertAlmostEqual(kq_fb.t_main, 3 * 100.0 + 3 * 10.0)
        self.assertAlmostEqual(kq_fb.tong_max, 100.0)
        self.assertAlmostEqual(kq_fb.t_doi, 30.0 + 100.0 + 15.0)

    def test_ready_queue_cap_backfill_and_single_setup_fee(self):
        # 8 disjoint (e10m) tasks with cap=6 → 2 batches, 1x t_phat (20) + 2*(5+5) = 40
        plan_8, _ = tdq_bench.sinh_plan(8, chong=0.0)
        kq_8 = tdq_bench.mo_phong_van_ban(plan_8, HS_KIEM_TAY)
        self.assertEqual(kq_8.cap, 6)
        self.assertEqual(kq_8.so_dot, 2)
        self.assertAlmostEqual(kq_8.phi_dot, 40.0)
        self.assertAlmostEqual(kq_8.tong_max, 1200.0)

        # Backfill: T1.1 (e5m) finishes at 300s, freeing slot for T1.7 (e5m) to finish at 600s!
        lines = ["# PLAN — Backfill\n", "## P1 — Tasks\n"]
        durs = [5, 10, 10, 10, 10, 10, 5]
        for idx, mins in enumerate(durs, start=1):
            lines.append(f"- [ ] **T1.{idx}** (e{mins}m) Task {idx} — Test: `pytest`\n  - Chạm: `src/f{idx}.py`\n")
        kq_bf = tdq_bench.mo_phong_van_ban("\n".join(lines), HS_KIEM_TAY)
        self.assertEqual(kq_bf.so_dot, 2)
        self.assertAlmostEqual(kq_bf.tong_max, 600.0)

        # Config cap override via env TDQ_MAX_PARALLEL_BRANCHES=4
        with mock.patch.dict(os.environ, {"TDQ_MAX_PARALLEL_BRANCHES": "4"}):
            kq_cap4 = tdq_bench.mo_phong_van_ban(plan_8, HS_KIEM_TAY)
        self.assertEqual(kq_cap4.cap, 4)
        self.assertEqual(kq_cap4.so_dot, 2)

    def test_tcas_mode_and_project_root_passed_to_chia_dot(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "docs", "tdq"), exist_ok=True)
            os.makedirs(os.path.join(tmp, "src"), exist_ok=True)
            with open(os.path.join(tmp, "src", "__init__.py"), "w", encoding="utf-8") as fh:
                fh.write("")
            with open(os.path.join(tmp, "src", "producer.py"), "w", encoding="utf-8") as fh:
                fh.write("def value():\n    return 1\ndef helper():\n    return 2\n")
            with open(os.path.join(tmp, "src", "consumer.py"), "w", encoding="utf-8") as fh:
                fh.write("from src.producer import value\n\ndef read():\n    return value()\n")
            with open(os.path.join(tmp, "docs", "tdq", "config.json"), "w", encoding="utf-8") as fh:
                json.dump({"team": {"tcas_mode": "import", "max_parallel_branches": 6}}, fh)
            plan_txt = (
                "# PLAN — TCAS\n\n## P1 — Tasks\n\n"
                "- [ ] **T1.1** (e5m) Update helper — Test: `pytest`\n"
                "  - Chạm: `src/producer.py`\n"
                "  - Contract-Delta: `helper`\n"
                "- [ ] **T1.2** (e5m) Read value — Test: `pytest`\n"
                "  - Chạm: `src/consumer.py`\n"
            )
            plan_file = os.path.join(tmp, "plan.md")
            with open(plan_file, "w", encoding="utf-8") as fh:
                fh.write(plan_txt)
            with mock.patch.object(tdq_bench.tdq_team, "chia_dot", wraps=tdq_bench.tdq_team.chia_dot) as spy:
                kq_import = tdq_bench.mo_phong_van_ban(plan_txt, HS_KIEM_TAY, project_root=tmp)
            self.assertEqual(kq_import.tcas_mode, "import")
            self.assertEqual(kq_import.so_dot, 2)
            self.assertEqual(spy.call_args.kwargs["project_root"], tmp)
            self.assertEqual(spy.call_args.kwargs["tcas_mode"], "import")

            with open(os.path.join(tmp, "docs", "tdq", "config.json"), "w", encoding="utf-8") as fh:
                json.dump({"team": {"tcas_mode": "symbol", "max_parallel_branches": 6}}, fh)
            kq_symbol = tdq_bench.mo_phong_van_ban(plan_txt, HS_KIEM_TAY, project_root=tmp)
            self.assertEqual(kq_symbol.tcas_mode, "symbol")
            self.assertEqual(kq_symbol.so_dot, 1)

    def test_swarm_hooks_flag_assigns_hooks_tasks_only(self):
        plan_hooks = (
            "# PLAN — Hooks\n\n## P1 — Tasks\n\n"
            "- [ ] **T1.1** (e10m) Edit hook A — Test: `cargo test`\n  - Chạm: `hooks/rust/a.rs`\n"
            "- [ ] **T1.2** (e10m) Edit hook B — Test: `cargo test`\n  - Chạm: `hooks/rust/b.rs`\n"
            "- [ ] **T1.3** (e5m) Edit root rule — Test: `pytest`\n  - Chạm: `AGENTS.md`\n"
        )
        kq_default = tdq_bench.mo_phong_van_ban(plan_hooks, HS_KIEM_TAY)
        self.assertEqual((kq_default.so_giao, kq_default.so_tu_lam), (0, 3))

        kq_swarm = tdq_bench.mo_phong_van_ban(plan_hooks, HS_KIEM_TAY, swarm_hooks=True)
        self.assertEqual((kq_swarm.so_giao, kq_swarm.so_tu_lam, kq_swarm.so_dot), (2, 1, 1))

        with tempfile.TemporaryDirectory() as tmp:
            plan_path = os.path.join(tmp, "plan.md")
            with open(plan_path, "w", encoding="utf-8") as fh:
                fh.write(plan_hooks)
            rc, out, err = chay("simulate", "--mac-dinh", "--swarm-hooks", "--plan", plan_path)
            self.assertEqual(rc, 0, err)
            self.assertIn("assigned 2 · leader keeps 1", out)
            self.assertEqual(err, "")

    def test_mac_dinh_flag_calibrated_defaults_and_fail_closed_default(self):
        rc_fail, _out_fail, err_fail = chay("simulate", "--task", "4")
        self.assertEqual(rc_fail, 1)
        self.assertIn("--thuc-do", err_fail)

        rc_sim, out_sim, err_sim = chay("simulate", "--mac-dinh", "--task", "4")
        self.assertEqual(rc_sim, 0, err_sim)
        self.assertEqual(err_sim, "")
        self.assertIn("--mac-dinh", out_sim)
        self.assertIn("| Metric | main | team |", out_sim)

        rc_scan, out_scan, err_scan = chay("scan", "--mac-dinh", "--task", "8", "--buoc", "50")
        self.assertEqual(rc_scan, 0, err_scan)
        self.assertEqual(err_scan, "")
        self.assertIn("| Splittable | Waves |", out_scan)
