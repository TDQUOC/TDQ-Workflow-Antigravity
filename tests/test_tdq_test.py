"""Test `scripts/tdq_test.py` — bán kính ảnh hưởng của một tập file sửa (T1.1, 2026-10-03).

Nhóm theo DoD (tên nhóm nằm trong tên method để `-k` chọn được):
- `ca_da_do`: các ca đã đo ở brief, chạy trên repo THẬT;
- `tien_trinh_con`: test chỉ gọi hook qua tiến trình con vẫn được chọn;
- `duong_dan`: file luật dò theo đường dẫn tương đối, không theo tên trần;
- `quet_thu_muc`: test quét thư mục cha của file sửa được chọn (dò bằng AST);
- `tron_bo_khi`: các lúc phải rơi về trọn bộ;
- `vung_cham` (T1.2): lệnh `vung-cham` trên repo tạm — chọn, chạy một tiến trình, ghi sổ, log;
- `so` (T1.3): lệnh `tron-bo` ghi sổ + dòng bỏ sót, lệnh `so` đếm theo request, `dem()` thuần.
"""
import json
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import time
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace
from unittest import mock

from helper import ROOT

sys.path.insert(0, os.path.join(ROOT, "scripts"))
import tdq_test  # noqa: E402


def ghi(goc, duong, noi_dung):
    full = os.path.join(goc, *duong.split("/"))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(noi_dung)


class RepoTam(unittest.TestCase):
    """Repo tạm: vài module nguồn + nhiều test 'đệm' để bán kính nhỏ không chạm ngưỡng 60%."""

    SO_TEST_DEM = 10

    def setUp(self):
        self.goc = tempfile.mkdtemp(prefix="tdq-test-ban-kinh-")
        self.addCleanup(shutil.rmtree, self.goc, ignore_errors=True)
        ghi(self.goc, "scripts/lib_a.py", "X = 1\n")
        ghi(self.goc, "scripts/lib_b.py", "import lib_a\n")
        ghi(self.goc, "plugins/tdq-workflow-agy/scripts/_common.py", "Y = 2\n")
        ghi(self.goc, "plugins/tdq-workflow-agy/scripts/stop_gate.py",
            "def main():\n    from _common import Y\n    return Y\n")
        ghi(self.goc, "skills/a/SKILL.md", "# a\n")
        ghi(self.goc, "skills/b/SKILL.md", "# b\n")
        ghi(self.goc, "tests/helper.py", "ROOT = '.'\n")
        for i in range(self.SO_TEST_DEM):
            ghi(self.goc, f"tests/test_dem_{i:02d}.py", "import unittest\n")

    def ban_kinh(self, *files):
        return tdq_test.ban_kinh(list(files), self.goc)


class BanKinhCoBanTest(RepoTam):
    def test_ban_kinh_tat_ca_module_sap_xep(self):
        ghi(self.goc, "tests/test_aaa.py", "pass\n")
        mods = tdq_test.tat_ca_module(self.goc)
        self.assertEqual(mods, sorted(mods))
        self.assertIn("test_aaa.py", mods)
        self.assertNotIn("helper.py", mods)

    def test_ban_kinh_file_test_sua_chon_chinh_no(self):
        mods, ly_do = self.ban_kinh("tests/test_dem_03.py")
        self.assertIsNone(ly_do)
        self.assertEqual(mods, ["test_dem_03.py"])

    def test_ban_kinh_import_bac_cau(self):
        """lib_b import lib_a → test nhắc lib_b được chọn khi lib_a đổi."""
        ghi(self.goc, "tests/test_lib_b.py", "import lib_b\n")
        mods, ly_do = self.ban_kinh("scripts/lib_a.py")
        self.assertIsNone(ly_do)
        self.assertEqual(mods, ["test_lib_b.py"])

    def test_ban_kinh_import_trong_ham_cung_tinh(self):
        ghi(self.goc, "tests/test_sg.py", "import stop_gate\n")
        mods, _ = self.ban_kinh("plugins/tdq-workflow-agy/scripts/_common.py")
        self.assertEqual(mods, ["test_sg.py"])

    def test_ban_kinh_tap_rong(self):
        self.assertEqual(self.ban_kinh(), ([], None))

    def test_ban_kinh_xuyet_nguoc_va_dot_slash(self):
        ghi(self.goc, "tests/test_lib_a.py", "import lib_a\n")
        mods, ly_do = self.ban_kinh(".\\scripts\\lib_a.py")
        self.assertIsNone(ly_do)
        self.assertIn("test_lib_a.py", mods)


class TienTrinhConTest(RepoTam):
    def test_ban_kinh_tien_trinh_con_run_hook(self):
        """Test chỉ gọi `run_hook("stop_gate.py", …)`, không import, vẫn được chọn."""
        ghi(self.goc, "tests/test_qua_tien_trinh.py",
            "from helper import run_hook\n"
            "def test_x():\n    run_hook(\"stop_gate.py\", {})\n")
        mods, ly_do = self.ban_kinh("plugins/tdq-workflow-agy/scripts/stop_gate.py")
        self.assertIsNone(ly_do)
        self.assertEqual(mods, ["test_qua_tien_trinh.py"])

    def test_ban_kinh_tien_trinh_con_qua_module_bi_import(self):
        """Đổi `_common.py` → test gọi `stop_gate.py` (import `_common`) cũng được chọn."""
        ghi(self.goc, "tests/test_qua_tien_trinh.py", "run_hook('stop_gate.py', {})\n")
        mods, _ = self.ban_kinh("plugins/tdq-workflow-agy/scripts/_common.py")
        self.assertEqual(mods, ["test_qua_tien_trinh.py"])


class DuongDanTest(RepoTam):
    def test_ban_kinh_duong_dan_khong_theo_ten_tran(self):
        ghi(self.goc, "tests/test_skill_a.py", "P = 'skills/a/SKILL.md'\n")
        mods, ly_do = self.ban_kinh("skills/b/SKILL.md")
        self.assertIsNone(ly_do)
        self.assertNotIn("test_skill_a.py", mods)

    def test_ban_kinh_duong_dan_khop_dung_file(self):
        ghi(self.goc, "tests/test_skill_a.py", "P = 'skills/a/SKILL.md'\n")
        mods, _ = self.ban_kinh("skills/a/SKILL.md")
        self.assertEqual(mods, ["test_skill_a.py"])

    def test_ban_kinh_duong_dan_tach_thanh_doan(self):
        """`os.path.join(ROOT, "skills", "a", "SKILL.md")` cũng là nhắc đường dẫn."""
        ghi(self.goc, "tests/test_join.py",
            "import os\nP = os.path.join(ROOT, \"skills\", \"a\", \"SKILL.md\")\n")
        self.assertEqual(self.ban_kinh("skills/a/SKILL.md")[0], ["test_join.py"])
        self.assertEqual(self.ban_kinh("skills/b/SKILL.md")[0], [])

    def test_ban_kinh_duong_dan_xuyet_nguoc(self):
        ghi(self.goc, "tests/test_win.py", "P = r'skills\\a\\SKILL.md'\n")
        self.assertEqual(self.ban_kinh("skills/a/SKILL.md")[0], ["test_win.py"])


class QuetThuMucTest(RepoTam):
    def setUp(self):
        super().setUp()
        ghi(self.goc, "tests/test_duyet_skills.py",
            "import os\nfrom helper import ROOT\n"
            "X = os.path.join(ROOT, \"skills\")\n"
            "def test_x():\n"
            "    for r, d, f in os.walk(X):\n"
            "        pass\n")

    def test_ban_kinh_quet_thu_muc_chon_khi_sua_skills(self):
        for f in ("skills/a/SKILL.md", "skills/b/SKILL.md"):
            mods, ly_do = self.ban_kinh(f)
            self.assertIsNone(ly_do)
            self.assertEqual(mods, ["test_duyet_skills.py"], f)

    def test_ban_kinh_quet_thu_muc_khong_chon_khi_sua_hooks(self):
        mods, _ = self.ban_kinh("plugins/tdq-workflow-agy/scripts/stop_gate.py")
        self.assertNotIn("test_duyet_skills.py", mods)

    def test_ban_kinh_quet_thu_muc_qua_tham_so_ham(self):
        """`def duyet(goc): os.walk(goc)` gọi với `duyet(SKILLS)` — giải qua chỗ gọi hàm."""
        ghi(self.goc, "tests/test_tham_so.py",
            "import os\nSKILLS = os.path.join(ROOT, 'skills')\n"
            "def duyet(goc):\n    return list(os.walk(goc))\n"
            "def test_x():\n    duyet(SKILLS)\n")
        self.assertIn("test_tham_so.py", self.ban_kinh("skills/a/SKILL.md")[0])
        self.assertNotIn("test_tham_so.py", self.ban_kinh("plugins/tdq-workflow-agy/scripts/stop_gate.py")[0])

    def test_ban_kinh_quet_thu_muc_vong_for_va_path_glob(self):
        ghi(self.goc, "tests/test_vong_for.py",
            "import os\nfor folder in ('hooks', 'scripts'):\n"
            "    for r, _, f in os.walk(os.path.join(ROOT, folder)):\n        pass\n")
        ghi(self.goc, "tests/test_path_glob.py",
            "from pathlib import Path\nD = Path(ROOT) / 'agents'\nN = [p for p in D.glob('*.md')]\n")
        self.assertEqual(self.ban_kinh("hooks/hooks.json")[0], ["test_vong_for.py"])
        self.assertEqual(self.ban_kinh("agents/x.md")[0], ["test_path_glob.py"])


class TronBoKhiTest(RepoTam):
    def test_ban_kinh_tron_bo_khi_file_ngoai_5_thu_muc(self):
        # T5.6 (lệch spec #1, Q4): chỉ file MÃ / loại không rõ ngoài 5 thư mục mới rơi về trọn
        # bộ; file dữ liệu (.gitignore, README.md, docs/*.md) giờ chỉ dò theo đường dẫn.
        for f in ("setup.py", "tools/build.sh", "Makefile", "docs/x.cfg"):
            mods, ly_do = self.ban_kinh("scripts/lib_a.py", f)
            self.assertTrue(ly_do, f)
            self.assertEqual(mods, tdq_test.tat_ca_module(self.goc))

    def test_ban_kinh_tron_bo_khi_vuot_nguong(self):
        so = len(tdq_test.tat_ca_module(self.goc))
        for i in range(so * 2):  # 2/3 số module nhắc lib_a → vượt 60%
            ghi(self.goc, f"tests/test_nhac_{i:02d}.py", "import lib_a\n")
        mods, ly_do = self.ban_kinh("scripts/lib_a.py")
        self.assertTrue(ly_do)
        self.assertIn("60", ly_do)

    def test_ban_kinh_khong_ep_tron_bo_khi_vuot_nguong(self):
        so = len(tdq_test.tat_ca_module(self.goc))
        for i in range(so * 2):
            ghi(self.goc, f"tests/test_nhac_{i:02d}.py", "import lib_a\n")
        mods_khong_ep, ly_do_khong_ep = tdq_test.ban_kinh(["scripts/lib_a.py"], self.goc, ep_tron_bo=False)
        self.assertIsNone(ly_do_khong_ep)
        self.assertGreater(len(mods_khong_ep), 0)

    def test_ban_kinh_tron_bo_khi_khong_doc_duoc_py(self):
        ghi(self.goc, "scripts/hong.py", "def (:\n")
        mods, ly_do = self.ban_kinh("scripts/hong.py")
        self.assertTrue(ly_do)
        self.assertIn("hong.py", ly_do)

    def test_ban_kinh_tron_bo_khi_py_da_xoa(self):
        mods, ly_do = self.ban_kinh("scripts/khong_co.py")
        self.assertTrue(ly_do)

    def test_ban_kinh_duoi_nguong_khong_tron_bo(self):
        ghi(self.goc, "tests/test_lib_a.py", "import lib_a\n")
        self.assertIsNone(self.ban_kinh("scripts/lib_a.py")[1])


class CaDaDoTest(unittest.TestCase):
    """Repo THẬT — các ca đã đo ở brief (nguyên mẫu: 2 · 11 · 7 · 96 module)."""

    @classmethod
    def setUpClass(cls):
        cls.tong = len(tdq_test.tat_ca_module(ROOT))

    def test_ban_kinh_ca_da_do_stop_gate(self):
        mods, ly_do = tdq_test.ban_kinh(["scripts/mcp_policy.py"], ROOT)
        self.assertIsNone(ly_do)
        self.assertIn("test_mcp_policy_v2.py", mods)
        self.assertLessEqual(len(mods), 20, mods)

    def test_ban_kinh_ca_da_do_qc_md(self):
        duong = "skills/tdq-qc-report/references/qc.md"
        mods, ly_do = tdq_test.ban_kinh([duong], ROOT)
        self.assertIsNone(ly_do)
        self.assertIn("test_doc_lint.py", mods)
        self.assertLess(len(mods), tdq_test.NGUONG_TRON_BO * self.tong, mods)

    def test_ban_kinh_ca_da_do_tdq_state_tron_bo(self):
        mods, ly_do = tdq_test.ban_kinh(["scripts/tdq_state.py"], ROOT)
        self.assertTrue(ly_do)
        self.assertEqual(len(mods), self.tong)


# ---------- T1.2: lệnh `vung-cham` ----------

SCRIPT = os.path.join(ROOT, "scripts", "tdq_test.py")
TEST_DAT = "import unittest\nclass T(unittest.TestCase):\n    def test_ok(self):\n        pass\n"
TEST_TRUOT = ("import unittest\nclass T(unittest.TestCase):\n"
              "    def test_hong(self):\n        self.fail('co y')\n")
SO_DEM = 6


def lam_repo_vung_cham(goc, state=None):
    """Repo tạm nhỏ: `test_a` đạt, `test_b` trượt, `test_c` đạt, 6 module đệm (đạt)."""
    ghi(goc, "scripts/lib_a.py", "X = 1\n")
    ghi(goc, "tests/test_a.py", TEST_DAT)
    ghi(goc, "tests/test_b.py", TEST_TRUOT)
    ghi(goc, "tests/test_c.py", TEST_DAT)
    for i in range(SO_DEM):
        ghi(goc, f"tests/test_dem_{i:02d}.py", TEST_DAT)
    if state is None:
        state = '{"active_request": "req-1", "phase": "implement", "nhanh_goc": "main"}\n'
    ghi(goc, "docs/tdq/state.json", state)


def chay_cli(goc, *args, log=True):
    env = dict(os.environ)
    env["TDQ_LOG"] = "1" if log else "0"
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run([sys.executable, SCRIPT, "vung-cham", "--repo", goc, *args],
                          capture_output=True, text=True, encoding="utf-8", env=env,
                          timeout=120)


def doc_so(goc):
    duong = os.path.join(goc, "docs", "tdq", ".tdq-test.jsonl")
    with open(duong, encoding="utf-8") as f:
        return [json.loads(d) for d in f if d.strip().startswith("{")]


DONG_LOG = re.compile(r"^\[\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", re.M)


class VungCham(unittest.TestCase):
    def setUp(self):
        self.goc = tempfile.mkdtemp(prefix="tdq-test-vung-cham-")
        self.addCleanup(shutil.rmtree, self.goc, ignore_errors=True)
        lam_repo_vung_cham(self.goc)

    def test_plan_only_chon_module_khong_chay_hay_ghi_so(self):
        p = chay_cli(self.goc, "--files", "tests/test_b.py", "--plan-only")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("scope=direct", p.stdout)
        self.assertIn("selected=1/9", p.stdout)
        self.assertIn("selectors=tests/test_b.py", p.stdout)
        self.assertIn("modules=test_b.py", p.stdout)
        self.assertIn("reason=no fallback", p.stdout)
        self.assertNotIn("failed", p.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.goc, "docs/tdq/.tdq-test.jsonl")))
        self.assertFalse(os.path.exists(os.path.join(self.goc, "docs/tdq/cache/test-runs")))

    def test_plan_only_fallback_va_rong_khong_ghi_so(self):
        full = chay_cli(self.goc, "--files", "tools/build.sh", "--plan-only")
        self.assertEqual(full.returncode, 0, full.stdout + full.stderr)
        self.assertIn("scope=full selected=9/9 selectors=tests", full.stdout)
        self.assertIn("modules=test_a.py,test_b.py", full.stdout)
        self.assertIn("reason=", full.stdout)
        ghi(self.goc, "tests/nested/test_extra.py", TEST_DAT)
        nested = chay_cli(self.goc, "--files", "tools/build.sh", "--plan-only")
        self.assertIn("selected=10/10", nested.stdout)
        empty = chay_cli(self.goc, "--files", "--plan-only")
        self.assertEqual(empty.returncode, 0, empty.stdout + empty.stderr)
        self.assertIn("scope=none selected=0/10 selectors=(none) modules=(none)", empty.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.goc, "docs/tdq/.tdq-test.jsonl")))
        self.assertFalse(os.path.exists(os.path.join(self.goc, "docs/tdq/cache/test-runs")))

    def test_vung_cham_files_chi_chay_module_chon_dat(self):
        p = chay_cli(self.goc, "--files", "tests/test_a.py")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("1 passed", p.stderr)
        self.assertIn("1/9", p.stdout)

    def test_vung_cham_files_module_truot_thi_exit_1(self):
        p = chay_cli(self.goc, "--files", "tests/test_a.py", "tests/test_b.py")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("1 failed, 1 passed", p.stderr)

    def test_vung_cham_silent_flag_writes_log_file(self):
        p = chay_cli(self.goc, "--files", "tests/test_a.py", "--silent")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("[TDQ:TEST] PASS", p.stdout)
        self.assertNotIn("1 passed", p.stderr)
        log_path = os.path.join(self.goc, "docs", "tdq", ".tdq-test.log")
        self.assertTrue(os.path.isfile(log_path))
        with open(log_path, encoding="utf-8") as f:
            log_content = f.read()
        self.assertIn("1 passed", log_content)

    def test_vung_cham_ly_do_tron_bo_chay_het(self):
        p = chay_cli(self.goc, "--files", "tools/build.sh")  # T5.6: mã ngoài 5 thư mục
        self.assertEqual(p.returncode, 1)  # test_b trượt nằm trong trọn bộ
        self.assertIn("1 failed, 8 passed", p.stderr)
        self.assertIn("full suite", p.stdout)
        dong = doc_so(self.goc)[-1]
        self.assertTrue(dong["fallback"])
        self.assertEqual(len(dong["modules"]), 9)

    def test_vung_cham_khong_ep_tron_bo_cli(self):
        p = chay_cli(self.goc, "--files", "tests/test_a.py", "--khong-ep-tron-bo")
        self.assertEqual(p.returncode, 0)
        self.assertIn("1/9", p.stdout or "")

    def test_vung_cham_ep_tron_bo_cli(self):
        p = chay_cli(self.goc, "--files", "tests/test_a.py", "--ep-tron-bo")
        self.assertEqual(p.returncode, 0)
        self.assertIn("1/9", p.stdout or "")

    def test_tron_bo_parallel_cli(self):
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTEST_XDIST_AUTO_NUM_WORKERS"] = "1"
        p = subprocess.run([sys.executable, SCRIPT, "tron-bo", "--repo", self.goc, "--parallel"],
                           capture_output=True, text=True, encoding="utf-8", env=env,
                           timeout=120)
        self.assertEqual(p.returncode, 1)  # test_b fails
        self.assertIn("[parallel xdist]", p.stdout)
        self.assertEqual(doc_so(self.goc)[0]["failed_modules"], ["test_b.py"])

    def test_vung_cham_ghi_so_du_truong(self):
        p = chay_cli(self.goc, "--files", "tests\\test_a.py", "tests/test_a.py")
        self.assertEqual(p.returncode, 0, p.stderr)
        rows = doc_so(self.goc)
        self.assertEqual(len(rows), 1)
        dong = rows[0]
        self.assertEqual(dong["kind"], "vung-cham")
        self.assertEqual(dong["request"], "req-1")
        self.assertEqual(dong["phase"], "implement")
        self.assertEqual(dong["files"], ["tests/test_a.py"])
        self.assertEqual(dong["modules"], ["test_a.py"])
        self.assertIsNone(dong["fallback"])
        self.assertIs(dong["ok"], True)
        self.assertIsInstance(dong["seconds"], float)
        self.assertRegex(dong["ts"], r"^\d{4}-\d\d-\d\dT")

    def test_vung_cham_so_hong_va_state_hong_van_chay(self):
        ghi(self.goc, "docs/tdq/.tdq-test.jsonl", "khong phai json\n{\"cut\n")
        ghi(self.goc, "docs/tdq/state.json", "{hong")
        p = chay_cli(self.goc, "--files", "tests/test_a.py")
        self.assertEqual(p.returncode, 0, p.stderr)
        with mock.patch.dict(os.environ, {"TDQ_LOG": "0"}):
            rows = tdq_test._doc_so(self.goc)
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["request"])
        self.assertEqual(rows[0]["modules"], ["test_a.py"])

    def test_vung_cham_doc_so_khong_co_file(self):
        self.assertEqual(tdq_test._doc_so(self.goc), [])

    def test_vung_cham_log_iso_va_tdq_log_0_tat(self):
        bat = chay_cli(self.goc, "--files", "tests/test_a.py")
        self.assertTrue(DONG_LOG.search(bat.stderr), bat.stderr)
        self.assertIn("vung-cham", bat.stderr)
        tat = chay_cli(self.goc, "--files", "tests/test_a.py", log=False)
        self.assertEqual(tat.returncode, 0)
        self.assertIsNone(DONG_LOG.search(tat.stderr), tat.stderr)

    def test_vung_cham_tap_rong_khong_chay_gi(self):
        p = chay_cli(self.goc, "--files")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(doc_so(self.goc)[-1]["modules"], [])

    @unittest.skipUnless(shutil.which("git"), "git not installed")
    def test_vung_cham_lay_file_tu_git(self):
        g = self.goc

        def git(*args):
            subprocess.run(["git", "-C", g, *args], check=True, capture_output=True)

        ghi(g, ".gitignore", "__pycache__/\ndocs/tdq/state.json\n")
        git("init", "-q")
        git("symbolic-ref", "HEAD", "refs/heads/main")
        git("config", "user.email", "t@example.com")
        git("config", "user.name", "t")
        git("config", "core.autocrlf", "false")
        git("add", "-A")
        git("commit", "-q", "-m", "goc")
        git("checkout", "-q", "-b", "nhanh")
        ghi(g, "tests/test_a.py", TEST_DAT + "# doi\n")           # commit trên nhánh
        git("commit", "-q", "-am", "doi a")
        ghi(g, "tests/test_c.py", TEST_DAT + "# staged\n")        # staged
        git("add", "tests/test_c.py")
        ghi(g, "tests/test_dem_00.py", TEST_DAT + "# unstaged\n")  # chưa stage
        ghi(g, "tests/test_d.py", TEST_DAT)                        # untracked
        p = chay_cli(g)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        dong = doc_so(g)[-1]
        self.assertEqual(dong["files"], ["tests/test_a.py", "tests/test_c.py",
                                         "tests/test_d.py", "tests/test_dem_00.py"])
        self.assertEqual(dong["modules"], ["test_a.py", "test_c.py", "test_d.py",
                                           "test_dem_00.py"])
        self.assertIsNone(dong["fallback"])
        # Sổ của chính lệnh (untracked) không được tự kéo vào lần chạy sau.
        p2 = chay_cli(g)
        self.assertNotIn("docs/tdq/.tdq-test.jsonl", doc_so(g)[-1]["files"])
        self.assertEqual(p2.returncode, 0)

    def test_vung_cham_git_hong_thi_tron_bo(self):
        ghi(self.goc, "docs/tdq/state.json", '{"nhanh_goc": "khong-ton-tai"}')
        p = chay_cli(self.goc)  # không phải repo git
        self.assertEqual(p.returncode, 1)
        dong = doc_so(self.goc)[-1]
        self.assertIn("git", dong["fallback"])
        self.assertEqual(len(dong["modules"]), 9)


# ---------- T5.6: sửa 2 lỗi từ soát lỗi T5.3 ----------

class SuaLoi(RepoTam):
    """Lỗi 1: file DỮ LIỆU ngoài 5 thư mục không còn ép trọn bộ (lệch spec #1, Q4).
    Lỗi 2: `.py` không phải test trong `tests/` được dò import ngược như module."""

    def test_sua_loi_du_lieu_docs_chi_chon_test_nhac_duong_dan(self):
        ghi(self.goc, "docs/tdq/plan/x.md", "# plan\n")
        ghi(self.goc, "tests/test_doc_plan.py", "P = 'docs/tdq/plan/x.md'\n")
        ghi(self.goc, "tests/test_ten_tran.py", "P = 'x.md'\n")  # tên trần không tính
        mods, ly_do = self.ban_kinh("docs/tdq/plan/x.md")
        self.assertIsNone(ly_do)
        self.assertEqual(mods, ["test_doc_plan.py"])

    def test_sua_loi_du_lieu_khong_ai_nhac_khong_chon_khong_tron_bo(self):
        for f in ("docs/tdq/STATE.md", "docs/tdq/timing.jsonl", ".gitignore", "README.md",
                  "LICENSE", ".gitattributes", "docs/a.yaml", "docs/hinh.PNG"):
            self.assertEqual(self.ban_kinh(f), ([], None), f)

    def test_sua_loi_du_lieu_cung_ma_trong_5_thu_muc(self):
        ghi(self.goc, "tests/test_lib_a.py", "import lib_a\n")
        mods, ly_do = self.ban_kinh("scripts/lib_a.py", "docs/tdq/plan/x.md", ".gitignore")
        self.assertIsNone(ly_do)
        self.assertEqual(mods, ["test_lib_a.py"])

    def test_sua_loi_py_ngoai_5_thu_muc_tron_bo(self):
        for f in ("setup.py", "docs/gen.py", "tools/run.ps1", "build.sh", "x.js"):
            mods, ly_do = self.ban_kinh(f)
            self.assertTrue(ly_do, f)
            self.assertIn(f, ly_do or "")
            self.assertEqual(mods, tdq_test.tat_ca_module(self.goc))

    def test_sua_loi_duoi_khong_ro_tron_bo(self):
        for f in ("docs/x.cfg", "Makefile", "data.bin"):
            mods, ly_do = self.ban_kinh(f)
            self.assertTrue(ly_do, f)
            self.assertEqual(mods, tdq_test.tat_ca_module(self.goc))

    def test_sua_loi_helper_chon_moi_test_import_no(self):
        ghi(self.goc, "tests/helper2.py", "from helper import ROOT\n")
        ghi(self.goc, "tests/test_h1.py", "import helper\n")
        ghi(self.goc, "tests/test_h2.py", "def f():\n    from helper import ROOT\n")
        ghi(self.goc, "tests/test_h3.py", "import helper2\n")  # qua helper khác
        ghi(self.goc, "tests/test_khong.py", "X = 'helper'\nimport helperx\n")
        mods, ly_do = self.ban_kinh("tests/helper.py")
        self.assertIsNone(ly_do)
        self.assertEqual(mods, ["test_h1.py", "test_h2.py", "test_h3.py"])
        # Sửa helper2 → chỉ test import helper2.
        self.assertEqual(self.ban_kinh("tests/helper2.py")[0], ["test_h3.py"])

    def test_sua_loi_helper_vuot_nguong_thi_tron_bo(self):
        for i in range(self.SO_TEST_DEM):
            ghi(self.goc, f"tests/test_dem_{i:02d}.py", "import unittest\nimport helper\n")
        mods, ly_do = self.ban_kinh("tests/helper.py")
        self.assertTrue(ly_do)
        self.assertIn("60", ly_do or "")
        self.assertEqual(mods, tdq_test.tat_ca_module(self.goc))

    @unittest.skipUnless(shutil.which("git"), "git not installed")
    def test_sua_loi_vung_cham_git_doi_docs_va_script_la_khong_tron_bo(self):
        g = tempfile.mkdtemp(prefix="tdq-test-sua-loi-")
        self.addCleanup(shutil.rmtree, g, ignore_errors=True)
        lam_repo_vung_cham(g)
        ghi(g, "tests/test_a.py", TEST_DAT + "# dung lib_a\n")

        def git(*args):
            subprocess.run(["git", "-C", g, *args], check=True, capture_output=True)

        ghi(g, ".gitignore", "__pycache__/\ndocs/tdq/state.json\n")
        git("init", "-q")
        git("symbolic-ref", "HEAD", "refs/heads/main")
        git("config", "user.email", "t@example.com")
        git("config", "user.name", "t")
        git("config", "core.autocrlf", "false")
        git("add", "-A")
        git("commit", "-q", "-m", "goc")
        git("checkout", "-q", "-b", "nhanh")
        ghi(g, "docs/tdq/plan.md", "# plan\n")                  # commit trên nhánh
        ghi(g, ".gitignore", "__pycache__/\ndocs/tdq/state.json\n*.tmp\n")
        git("add", "-A")
        git("commit", "-q", "-m", "plan")
        ghi(g, "scripts/lib_a.py", "X = 2\n")                    # chưa stage, script lá
        ghi(g, "docs/tdq/STATE.md", "# state\n")                 # untracked
        p = chay_cli(g)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        dong = doc_so(g)[-1]
        self.assertIn("docs/tdq/plan.md", dong["files"])
        self.assertIn(".gitignore", dong["files"])
        self.assertIsNone(dong["fallback"])
        self.assertEqual(dong["modules"], ["test_a.py"])


# ---------- T1.3: lệnh `tron-bo` + `so` ----------

def chay_lenh(goc, lenh, *args, log=True):
    env = dict(os.environ)
    env["TDQ_LOG"] = "1" if log else "0"
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run([sys.executable, SCRIPT, lenh, "--repo", goc, *args],
                          capture_output=True, text=True, encoding="utf-8", env=env,
                          timeout=120)


def dong_vung_cham(request, modules, fallback=None):
    return {"ts": "2026-10-05T10:00:00+07:00", "kind": "vung-cham", "request": request,
            "phase": "implement", "files": [], "modules": modules, "fallback": fallback,
            "ok": True, "seconds": 0.1}


def ghi_so_tay(goc, *rows):
    ghi(goc, "docs/tdq/.tdq-test.jsonl", "".join(json.dumps(r) + "\n" for r in rows))


def capture_ledger_command(goc, *, as_json=False):
    """Capture the real ledger reader/formatter without launching a suite."""
    output, errors = io.StringIO(), io.StringIO()
    with redirect_stdout(output), redirect_stderr(errors):
        code = tdq_test.cmd_so(SimpleNamespace(repo=goc, json=as_json))
    return SimpleNamespace(returncode=code, stdout=output.getvalue(), stderr=errors.getvalue())


def capture_log_line(message, *, enabled=True):
    """Exercise the real log service with default-on or explicitly muted env."""
    errors = io.StringIO()
    with mock.patch.dict(os.environ), redirect_stderr(errors):
        if enabled:
            os.environ.pop("TDQ_LOG", None)
        else:
            os.environ["TDQ_LOG"] = "0"
        tdq_test._log(message)
    return SimpleNamespace(stderr=errors.getvalue())


class So(unittest.TestCase):
    """`tron-bo` ghi sổ + dòng bỏ sót; `so` đếm theo request (spec §2 hàng 3, 4b; Q6, Q6b)."""

    def setUp(self):
        self.goc = tempfile.mkdtemp(prefix="tdq-test-so-")
        self.addCleanup(shutil.rmtree, self.goc, ignore_errors=True)
        lam_repo_vung_cham(self.goc)

    def test_so_tron_bo_ghi_dong_va_module_do(self):
        p = chay_lenh(self.goc, "tron-bo")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("1 failed, 8 passed", p.stderr)
        rows = doc_so(self.goc)
        tron = [r for r in rows if r["kind"] == "tron-bo"]
        self.assertEqual(len(tron), 1)
        dong = tron[0]
        self.assertEqual(dong["request"], "req-1")
        self.assertEqual(dong["phase"], "implement")
        self.assertIs(dong["ok"], False)
        self.assertEqual(dong["failed_modules"], ["test_b.py"])
        self.assertIsInstance(dong["seconds"], float)
        self.assertRegex(dong["ts"], r"^\d{4}-\d\d-\d\dT")

    def test_so_tron_bo_xanh_exit_0(self):
        ghi(self.goc, "tests/test_b.py", TEST_DAT)
        p = chay_lenh(self.goc, "tron-bo")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        rows = doc_so(self.goc)
        self.assertEqual([r["kind"] for r in rows], ["tron-bo"])
        self.assertEqual(rows[0]["failed_modules"], [])

    def test_so_tron_bo_module_import_hong_tinh_la_do(self):
        ghi(self.goc, "tests/test_hong.py", "import khong_ton_tai_xyz\n")
        chay_lenh(self.goc, "tron-bo")
        dong = [r for r in doc_so(self.goc) if r["kind"] == "tron-bo"][-1]
        self.assertEqual(dong["failed_modules"], ["test_hong.py"])
        self.assertEqual(dong["status"], "ERROR")
        self.assertNotIn("execution", dong["process"])

    def test_so_bo_sot_khi_module_do_chua_tung_duoc_chon(self):
        ghi_so_tay(self.goc, dong_vung_cham("req-1", ["test_a.py"]))
        p = chay_lenh(self.goc, "tron-bo")
        bo_sot = [r for r in doc_so(self.goc) if r["kind"] == "bo-sot"]
        self.assertEqual(len(bo_sot), 1)
        self.assertEqual(bo_sot[0]["module"], "test_b.py")
        self.assertEqual(bo_sot[0]["request"], "req-1")
        self.assertIn("test_b.py", p.stdout)
        self.assertIn("missed", p.stdout)

    def test_so_khong_bo_sot_khi_da_chon_truoc(self):
        ghi_so_tay(self.goc, dong_vung_cham("req-1", ["test_a.py", "test_b.py"]))
        chay_lenh(self.goc, "tron-bo")
        self.assertEqual([r for r in doc_so(self.goc) if r["kind"] == "bo-sot"], [])

    def test_so_khong_bo_sot_khi_vung_cham_da_roi_ve_tron_bo(self):
        ghi_so_tay(self.goc, dong_vung_cham("req-1", ["test_a.py"], fallback="outside"))
        chay_lenh(self.goc, "tron-bo")
        self.assertEqual([r for r in doc_so(self.goc) if r["kind"] == "bo-sot"], [])

    def test_so_request_khac_khong_tinh(self):
        ghi_so_tay(self.goc, dong_vung_cham("req-0", ["test_b.py"]),
                   dong_vung_cham("req-0", [], fallback="outside"),
                   dong_vung_cham("req-1", ["test_a.py"]))
        chay_lenh(self.goc, "tron-bo")
        bo_sot = [r for r in doc_so(self.goc) if r["kind"] == "bo-sot"]
        self.assertEqual([r["module"] for r in bo_sot], ["test_b.py"])

    def test_so_json_dem_va_ngan_sach(self):
        p = capture_ledger_command(self.goc, as_json=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout), {"request": "req-1", "tron_bo": 0, "bo_sot": 0,
                                                "modules_bo_sot": [], "ngan_sach": 2})
        # Synthetic ledger input; real Full-to-ledger integration stays above.
        rows = [dong_vung_cham("req-1", ["test_a.py"])]
        for _ in range(2):
            rows.extend([
                {"kind": "tron-bo", "request": "req-1", "ok": False, "action": "executed"},
                {"kind": "bo-sot", "request": "req-1", "module": "test_b.py"},
            ])
        ghi_so_tay(self.goc, *rows)
        d = json.loads(capture_ledger_command(self.goc, as_json=True).stdout)
        self.assertEqual(d["tron_bo"], 2)
        self.assertEqual(d["bo_sot"], 2)
        self.assertEqual(d["modules_bo_sot"], ["test_b.py"])
        self.assertEqual(d["ngan_sach"], 3)
        chu = capture_ledger_command(self.goc)
        self.assertEqual(chu.returncode, 0)
        self.assertIn("req-1", chu.stdout)
        self.assertIn("test_b.py", chu.stdout)

    def test_so_dem_thuan(self):
        rows = [
            {"kind": "tron-bo", "request": "r", "ok": True},
            {"kind": "bo-sot", "request": "r", "module": "test_x.py"},
            {"kind": "bo-sot", "request": "r", "module": "test_x.py"},
            {"kind": "bo-sot", "request": "khac", "module": "test_y.py"},
            {"kind": "tron-bo", "request": "khac", "ok": False},
            {"kind": "vung-cham", "request": "r", "modules": []},
        ]
        truoc = json.dumps(rows)
        d = tdq_test.dem(rows, "r")
        self.assertEqual(d, {"request": "r", "tron_bo": 1, "bo_sot": 2,
                             "modules_bo_sot": ["test_x.py"], "ngan_sach": 2})
        self.assertEqual(json.dumps(rows), truoc)  # không đổi đầu vào
        self.assertEqual(tdq_test.dem(rows, "khac")["ngan_sach"], 3)
        self.assertEqual(tdq_test.dem([], None)["tron_bo"], 0)

    def test_so_hong_va_state_hong_coi_la_rong(self):
        ghi(self.goc, "docs/tdq/.tdq-test.jsonl", "hong\n")
        ghi(self.goc, "docs/tdq/state.json", "{hong")
        p = chay_lenh(self.goc, "so", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["tron_bo"], 0)
        self.assertIn("warning", p.stderr)

    def test_so_log_iso_va_tdq_log_0_tat(self):
        bat = capture_log_line("so")
        self.assertTrue(DONG_LOG.search(bat.stderr), bat.stderr)
        tat = capture_log_line("tron-bo", enabled=False)
        self.assertIsNone(DONG_LOG.search(tat.stderr), tat.stderr)
        tat = capture_log_line("so", enabled=False)
        self.assertIsNone(DONG_LOG.search(tat.stderr), tat.stderr)

    def test_so_gitignore_co_so_test(self):
        with open(os.path.join(ROOT, ".gitignore"), encoding="utf-8") as f:
            self.assertIn("docs/tdq/.tdq-test.jsonl", f.read().splitlines())


# ---------- QC1.1: chưa có vung-cham thì không kết luận bỏ sót ----------

class KhongCoVungCham(unittest.TestCase):
    """Bỏ sót chỉ đo được khi request có ít nhất một dòng `vung-cham` để đối chiếu."""

    def setUp(self):
        self.goc = tempfile.mkdtemp(prefix="tdq-test-kvc-")
        self.addCleanup(shutil.rmtree, self.goc, ignore_errors=True)
        lam_repo_vung_cham(self.goc)

    def test_khong_co_vung_cham_tron_bo_do_khong_ghi_bo_sot(self):
        p = chay_lenh(self.goc, "tron-bo")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        rows = doc_so(self.goc)
        self.assertEqual([r["kind"] for r in rows], ["tron-bo"])
        self.assertIn("radius check skipped: no vung-cham run recorded for this request",
                      p.stdout)
        self.assertIn("radius check skipped", p.stderr)  # cũng vào log

    def test_khong_co_vung_cham_cua_request_nay_du_request_khac_co(self):
        ghi_so_tay(self.goc, dong_vung_cham("req-0", ["test_a.py"]))
        p = chay_lenh(self.goc, "tron-bo")
        self.assertEqual([r for r in doc_so(self.goc) if r["kind"] == "bo-sot"], [])
        self.assertIn("radius check skipped", p.stdout)

    def test_khong_co_vung_cham_xanh_thi_khong_in_dong_bo_qua(self):
        ghi(self.goc, "tests/test_b.py", TEST_DAT)
        p = chay_lenh(self.goc, "tron-bo")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertNotIn("radius check skipped", p.stdout)

    def test_khong_co_vung_cham_nhung_co_dong_chua_chon_van_bo_sot(self):
        ghi_so_tay(self.goc, dong_vung_cham("req-1", ["test_a.py"]))
        p = chay_lenh(self.goc, "tron-bo")
        bo_sot = [r for r in doc_so(self.goc) if r["kind"] == "bo-sot"]
        self.assertEqual([r["module"] for r in bo_sot], ["test_b.py"])
        self.assertNotIn("radius check skipped", p.stdout)

    def test_khong_co_vung_cham_module_bo_sot_thuan(self):
        f = tdq_test.module_bo_sot
        self.assertEqual(f([], "r", ["test_x.py"]), [])
        self.assertEqual(f([{"kind": "tron-bo", "request": "r", "ok": False}], "r",
                           ["test_x.py"]), [])
        self.assertEqual(f([dong_vung_cham("khac", ["test_y.py"])], "r", ["test_x.py"]), [])
        self.assertEqual(f([dong_vung_cham("r", ["test_y.py"])], "r",
                           ["test_x.py", "test_y.py"]), ["test_x.py"])
        self.assertEqual(f([dong_vung_cham("r", [])], "r", ["test_x.py"]), ["test_x.py"])
        self.assertEqual(f([dong_vung_cham("r", ["test_y.py"]),
                            dong_vung_cham("r", [], fallback="outside")], "r",
                           ["test_x.py"]), [])


class NhanhGocMacDinhTest(unittest.TestCase):
    """Tự động nhận diện nhánh gốc `dev` khi `refs/heads/dev` tồn tại trong repo."""

    def setUp(self):
        self.goc = tempfile.mkdtemp(prefix="tdq-test-nhanh-goc-")
        self.addCleanup(shutil.rmtree, self.goc, ignore_errors=True)
        lam_repo_vung_cham(self.goc)

    def _git(self, *args):
        subprocess.run(["git", "-C", self.goc, *args], check=True, capture_output=True)

    @unittest.skipUnless(shutil.which("git"), "git not installed")
    def test_nhanh_goc_mac_dinh_fallback_main_khi_chua_co_dev(self):
        self._git("init", "-q")
        self._git("symbolic-ref", "HEAD", "refs/heads/main")
        self._git("config", "user.email", "t@example.com")
        self._git("config", "user.name", "t")
        self._git("add", "-A")
        self._git("commit", "-q", "-m", "init main")
        self.assertEqual(tdq_test.nhanh_goc_mac_dinh(self.goc), "main")

    @unittest.skipUnless(shutil.which("git"), "git not installed")
    def test_nhanh_goc_mac_dinh_uu_tien_dev_va_vung_cham_so_diff_voi_dev(self):
        ghi(self.goc, ".gitignore", "__pycache__/\ndocs/tdq/state.json\n")
        # Xóa state.json để không có khóa nhanh_goc
        state_file = os.path.join(self.goc, "docs", "tdq", "state.json")
        if os.path.exists(state_file):
            os.remove(state_file)
        self._git("init", "-q")
        self._git("symbolic-ref", "HEAD", "refs/heads/main")
        self._git("config", "user.email", "t@example.com")
        self._git("config", "user.name", "t")
        self._git("config", "core.autocrlf", "false")
        # Trên main chỉ có README.md (giả lập nhánh release sạch)
        ghi(self.goc, "README.md", "# release\n")
        self._git("add", "README.md", ".gitignore")
        self._git("commit", "-q", "-m", "release main")
        # Tạo nhánh dev chứa đầy đủ tests/ và scripts/
        self._git("checkout", "-q", "-b", "dev")
        self._git("add", "-A")
        self._git("commit", "-q", "-m", "full dev tree")
        self.assertEqual(tdq_test.nhanh_goc_mac_dinh(self.goc), "dev")
        # Tách nhánh feature từ dev và chỉ sửa tests/test_a.py
        self._git("checkout", "-q", "-b", "feature/x")
        ghi(self.goc, "tests/test_a.py", TEST_DAT + "# doi tren feature\n")
        self._git("commit", "-q", "-am", "sua test_a")
        p = chay_cli(self.goc)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        dong = doc_so(self.goc)[-1]
        self.assertEqual(dong["files"], ["tests/test_a.py"])
        self.assertEqual(dong["modules"], ["test_a.py"])


class IndirectSelection(unittest.TestCase):
    """Run CLI fixtures without changing the active request state."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="tdq-indirect-")
        self.addCleanup(temporary.cleanup)
        self.goc = temporary.name
        ghi(self.goc, "docs/tdq/state.json", json.dumps({
            "active_request": "indirect-fixture", "phase": "implement"}))
        ghi(self.goc, "scripts/core.py", "VALUE = 0\n")
        ghi(self.goc, "scripts/facade.py", "from core import VALUE\n")
        self.facade_test = (
            "import os, sys, unittest\n"
            "sys.path.insert(0, os.path.join(os.path.dirname(__file__), "
            "'..', 'scripts'))\n"
            "from facade import VALUE\n"
            "class Contract(unittest.TestCase):\n"
            "    def test_value(self):\n"
            "        self.assertEqual(VALUE, 1)\n")
        ghi(self.goc, "tests/test_facade.py", self.facade_test)

    def test_direct_empty_runs_transitive_failure(self):
        direct, _ = tdq_test.ban_kinh(
            ["scripts/core.py"], self.goc, ep_tron_bo=False,
            quet=False, truc_tiep=True)
        self.assertEqual(direct, [])
        run = chay_cli(self.goc, "--files", "scripts/core.py", "--silent")
        self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
        row = doc_so(self.goc)[-1]
        self.assertEqual(row["modules"], ["test_facade.py"])
        self.assertIs(row["ok"], False)
        self.assertEqual(row["selection_scope"], "transitive")
        self.assertEqual(row["status"], "FAIL")

    def test_direct_green_does_not_certify_indirect_test(self):
        ghi(self.goc, "tests/test_core.py", TEST_DAT + "# core\n")
        direct = chay_cli(self.goc, "--files", "scripts/core.py")
        self.assertEqual(direct.returncode, 0, direct.stdout + direct.stderr)
        self.assertEqual(doc_so(self.goc)[-1]["selection_scope"], "direct")
        full = chay_lenh(self.goc, "tron-bo")
        self.assertEqual(full.returncode, 1, full.stdout + full.stderr)
        row = next(row for row in reversed(doc_so(self.goc))
                   if row["kind"] == "tron-bo")
        self.assertEqual(row["failed_modules"], ["test_facade.py"])
        self.assertEqual(row["selection_scope"], "full")

    def test_docs_and_empty_input_are_skip_not_pass(self):
        for files in ([], ["README.md"]):
            with self.subTest(files=files):
                run = chay_cli(self.goc, "--files", *files, "--silent")
                self.assertEqual(run.returncode, 0)
                self.assertIn("[TDQ:TEST] SKIP", run.stdout)
                self.assertNotIn("[TDQ:TEST] PASS", run.stdout)
                row = doc_so(self.goc)[-1]
                self.assertIsNone(row["ok"])
                self.assertEqual(row["selection_scope"], "none")
                self.assertEqual(row["tests_run"], 0)

    def test_source_without_tests_stays_incomplete_with_flag(self):
        os.remove(os.path.join(self.goc, "tests", "test_facade.py"))
        run = chay_cli(self.goc, "--files", "scripts/core.py",
                       "--khong-ep-tron-bo")
        self.assertEqual(run.returncode, 1)
        row = doc_so(self.goc)[-1]
        self.assertEqual(row["status"], "INCOMPLETE")
        self.assertEqual(row["selection_scope"], "full")
        self.assertIs(row["ok"], False)

    def test_full_without_tests_is_incomplete(self):
        os.remove(os.path.join(self.goc, "tests", "test_facade.py"))
        run = chay_lenh(self.goc, "tron-bo", "--silent")
        self.assertEqual(run.returncode, 1)
        self.assertIn("[TDQ:TEST] INCOMPLETE", run.stdout)

    def test_unrelated_source_falls_back_to_full(self):
        ghi(self.goc, "scripts/unused.py", "VALUE = 1\n")
        run = chay_cli(self.goc, "--files", "scripts/unused.py")
        self.assertEqual(run.returncode, 1)
        row = doc_so(self.goc)[-1]
        self.assertEqual(row["selection_scope"], "full")
        self.assertEqual(row["failed_modules"], ["test_facade.py"])

    def test_deleted_source_uses_full_and_keeps_import_error(self):
        os.remove(os.path.join(self.goc, "scripts", "core.py"))
        run = chay_cli(self.goc, "--files", "scripts/core.py")
        self.assertEqual(run.returncode, 1)
        row = doc_so(self.goc)[-1]
        self.assertEqual(row["selection_scope"], "full")
        self.assertEqual(row["status"], "ERROR")
        self.assertEqual(row["failed_modules"], ["test_facade.py"])

    def test_skipped_or_testless_module_is_incomplete(self):
        skip = ("import unittest\n@unittest.skip('fixture')\n"
                "class T(unittest.TestCase):\n"
                "    def test_skip(self):\n        pass\n")
        for source in (skip, "VALUE = 1\n"):
            with self.subTest(source=source):
                ghi(self.goc, "tests/test_empty.py", source)
                run = chay_cli(self.goc, "--files", "tests/test_empty.py")
                self.assertEqual(run.returncode, 1)
                self.assertEqual(doc_so(self.goc)[-1]["status"], "INCOMPLETE")

    def test_docs_with_related_test_are_executed(self):
        ghi(self.goc, "tests/test_document.py", TEST_DAT + "# docs/guide.md\n")
        run = chay_cli(self.goc, "--files", "docs/guide.md")
        self.assertEqual(run.returncode, 0)
        row = doc_so(self.goc)[-1]
        self.assertEqual(row["status"], "PASS")
        self.assertEqual(row["modules"], ["test_document.py"])

    def test_document_noop_does_not_poison_later_real_comparison(self):
        docs = chay_cli(self.goc, "--files", "README.md")
        self.assertEqual(docs.returncode, 0)
        self.assertEqual(chay_cli(self.goc, "--files",
                                  "scripts/core.py").returncode, 1)
        self.assertEqual(chay_lenh(self.goc, "tron-bo").returncode, 1)
        row = next(row for row in reversed(doc_so(self.goc))
                   if row["kind"] == "tron-bo")
        self.assertTrue(row["radius_complete"])

    def test_nested_tests_and_duplicate_basenames_map_actual_modules(self):
        for package in ("left", "right"):
            ghi(self.goc, f"tests/{package}/__init__.py", "")
        ghi(self.goc, "tests/left/test_same.py", TEST_DAT)
        ghi(self.goc, "tests/right/test_same.py", TEST_TRUOT)
        ghi(self.goc, "tests/ignored/test_uncollected.py", TEST_TRUOT)
        run = chay_lenh(self.goc, "tron-bo")
        self.assertEqual(run.returncode, 1)
        row = doc_so(self.goc)[-1]
        self.assertEqual(row["failed_modules"],
                         ["ignored/test_uncollected.py", "right/test_same.py", "test_facade.py"])
        self.assertIn("left/test_same.py", row["modules"])
        self.assertIn("ignored/test_uncollected.py", row["modules"])
        self.assertIn("ignored/test_uncollected.py", row["selected_modules"])

    def test_unexpected_success_remains_failure_in_ledger(self):
        source = ("import unittest\nclass T(unittest.TestCase):\n"
                  "    @unittest.expectedFailure\n"
                  "    def test_xpass(self):\n        pass\n")
        ghi(self.goc, "tests/test_xpass.py", source)
        run = chay_cli(self.goc, "--files", "tests/test_xpass.py")
        self.assertEqual(run.returncode, 1)
        row = doc_so(self.goc)[-1]
        self.assertEqual(row["status"], "FAIL")
        self.assertEqual(row["failed_modules"], ["test_xpass.py"])


class BackendResults(unittest.TestCase):
    """Mock process boundaries, keeping the runner/parser/ledger real."""

    PASS_XML = ('<testsuite tests="1" failures="0" errors="0" skipped="0">'
                '<testcase classname="tests.test_backend.T" name="test_ok"/>'
                '</testsuite>')
    FAIL_XML = ('<testsuite tests="1" failures="1" errors="0" skipped="0">'
                '<testcase classname="tests.test_backend.T" name="test_bad[a-b]">'
                '<failure>assertion</failure></testcase></testsuite>')

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="tdq-backend-")
        self.addCleanup(temporary.cleanup)
        self.goc = temporary.name
        ghi(self.goc, "tests/test_backend.py", TEST_DAT)
        ghi(self.goc, "docs/tdq/state.json", json.dumps({
            "active_request": "backend-fixture", "phase": "qc"}))
        self.paths = []
        logging = mock.patch.dict(os.environ, {"TDQ_LOG": "0"})
        logging.start()
        self.addCleanup(logging.stop)
        self.saved_path = list(sys.path)
        self.addCleanup(
            lambda: sys.path.__setitem__(slice(None), self.saved_path))

    def process(self, xml, exit_code, output=""):
        def run(job, command, *, phase):
            report = next(arg.split("=", 1)[1] for arg in command
                          if arg.startswith("--junitxml="))
            self.assertFalse(os.path.exists(report))
            collecting = phase == "collection"
            self.assertEqual(command[command.index("-n") + 1], "0" if collecting else "2")
            self.assertGreater(job.deadline, time.monotonic())
            if not collecting:
                self.paths.append(report)
            if xml is not None and not collecting:
                with open(report, "w", encoding="utf-8") as target:
                    target.write(xml)
            self.sidecar(job, xml, exit_code, collecting)
            return self.process_record(0 if collecting else exit_code, output)
        return run

    def process_record(self, code, output="", reason="exited"):
        return {"exit_code": code, "stdout": output, "stderr": "", "reason": reason,
                "timed_out": reason == "timeout", "cancelled": reason == "cancelled",
                "cleanup_complete": True, "duration_seconds": 0.01,
                "execute_seconds": 0.005, "cleanup_seconds": 0.005,
                "ownership": {"verified": True}}

    def case_phases(self, outcome):
        phases = [{"phase": name, "outcome": "pass", "reason": "", "duration_seconds": 0.01}
                  for name in ("setup", "call", "teardown")]
        phases[1]["outcome"] = outcome
        if outcome == "error":
            phases = [dict(phases[0], outcome="error"), phases[2]]
        return phases

    def sidecar(self, job, xml, exit_code, collecting):
        identifier = "tests/test_backend.py::T::test_ok"
        outcome = "pass"
        if xml and "test_bad" in xml:
            identifier = "tests/test_backend.py::T::test_bad[a-b]"
            outcome = "fail"
        if xml and "<error>" in xml:
            outcome = "error"
        manifest = tdq_test.tdq_test_manifest.make_manifest(
            [identifier], selectors=["tests"], scope="full")
        cases = [{"case_id": identifier, "outcome": outcome, "reason": "",
                  "capability": None, "phases": self.case_phases(outcome), "subtests": []}]
        if collecting or (xml and xml != "<broken"):
            value = {"schema_version": 1, "manifest": manifest,
                     "outcomes": [] if collecting else cases,
                     "completed": not collecting, "exit_code": 0 if collecting else exit_code}
            with open(job.env["TDQ_TEST_MANIFEST_OUTPUT"], "w", encoding="utf-8") as target:
                json.dump(value, target)

    def run_parallel(self, process):
        if isinstance(process, BaseException):
            error = process
            def process(job, command, *, phase):
                if phase == "collection":
                    self.sidecar(job, self.PASS_XML, 0, True)
                    return self.process_record(0)
                if isinstance(error, OSError):
                    raise error
                output = tdq_test._partial_output(error)
                reason = "cancelled" if isinstance(error, KeyboardInterrupt) else "timeout"
                return self.process_record(None, output, reason)
        with mock.patch.object(tdq_test.importlib.util, "find_spec",
                               return_value=object()):
            with mock.patch.object(tdq_test.IsolatedJob, "run", new=process):
                with mock.patch.object(tdq_test, "chay_module_result",
                                       side_effect=AssertionError("fallback")):
                    return tdq_test.chay_tron_bo_result(
                        self.goc, stream=io.StringIO(), parallel=True)

    def test_pytest_failure_report_keeps_module_and_parameter(self):
        result = self.run_parallel(self.process(self.FAIL_XML, 1))
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["failed_modules"], ["test_backend.py"])
        self.assertEqual(result["modules"], ["test_backend.py"])
        self.assertIn("[a-b]", result["failures"][0]["id"])

    def test_report_is_unique_and_never_reused_after_green_run(self):
        first = self.run_parallel(self.process(self.PASS_XML, 0))
        second = self.run_parallel(self.process(None, 0))
        self.assertEqual(first["status"], "PASS", first)
        self.assertEqual(second["status"], "INCOMPLETE")
        self.assertEqual(len(set(self.paths)), 2)
        self.assertTrue(os.path.isfile(self.paths[0]))
        self.assertFalse(os.path.exists(self.paths[1]))

    def test_missing_and_malformed_report_never_fall_back(self):
        for xml in (None, "<broken"):
            with self.subTest(xml=xml):
                result = self.run_parallel(self.process(xml, 0))
                self.assertEqual(result["status"], "INCOMPLETE")
                self.assertFalse(result["details_complete"])

    def test_output_keeps_failure_when_xml_is_missing(self):
        output = "FAILED tests/test_backend.py::T::test_bad[a-b] - assertion"
        result = self.run_parallel(self.process(None, 1, output))
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["failed_modules"], ["test_backend.py"])
        self.assertFalse(result["details_complete"])

    def test_timeout_keeps_known_failure_and_interrupt_stays_incomplete(self):
        error = subprocess.TimeoutExpired(
            ["pytest"], 1,
            output=b"FAILED tests/test_backend.py::T::test_bad - assertion")
        result = self.run_parallel(error)
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["failed_modules"], ["test_backend.py"])
        self.assertFalse(result["details_complete"])
        result = self.run_parallel(KeyboardInterrupt())
        self.assertEqual(result["status"], "INCOMPLETE")

    def test_runner_error_and_worker_death_do_not_fall_back(self):
        result = self.run_parallel(OSError("cannot launch"))
        self.assertEqual(result["status"], "ERROR")
        result = self.run_parallel(self.process(None, 3, "worker crashed"))
        self.assertEqual(result["status"], "ERROR")
        self.assertFalse(result["details_complete"])

    def test_missing_dependency_falls_back_before_launch(self):
        with mock.patch.object(tdq_test.importlib.util, "find_spec",
                               return_value=None):
            with mock.patch.object(tdq_test.subprocess, "run") as process:
                result = tdq_test.chay_tron_bo_result(
                    self.goc, stream=io.StringIO(), parallel=True)
        process.assert_not_called()
        # Historical nodeid retained; full mixed collection now fails closed.
        self.assertEqual(result["backend"], "pytest")
        self.assertEqual(result["status"], "ERROR")
        self.assertIn("before launch", result["reason"])

    def test_legacy_wrappers_reject_empty_execution(self):
        self.assertIs(tdq_test.chay_module(self.goc, [], io.StringIO()), False)
        ghi(self.goc, "tests/test_backend.py", "VALUE = 1\n")
        result = tdq_test.chay_tron_bo(self.goc, stream=io.StringIO())
        self.assertEqual(result, (False, []))

    def test_cli_ledger_and_stdout_have_identical_incomplete_verdict(self):
        args = SimpleNamespace(repo=self.goc, silent=True, parallel=True)
        output = io.StringIO()
        with mock.patch.object(tdq_test.importlib.util, "find_spec",
                               return_value=object()):
            with mock.patch.object(tdq_test.IsolatedJob, "run",
                                   new=self.process(None, 0)):
                with redirect_stdout(output), redirect_stderr(io.StringIO()):
                    exit_code = tdq_test.cmd_tron_bo(args)
        self.assertEqual(exit_code, 1)
        self.assertIn("[TDQ:TEST] INCOMPLETE", output.getvalue())
        row = doc_so(self.goc)[-1]
        self.assertEqual(row["status"], "INCOMPLETE")
        self.assertEqual(row["backend"], "pytest")
        self.assertEqual(row["schema_version"], 2)
        self.assertIs(row["ok"], False)
        self.assertFalse(row["radius_complete"])
        self.assertEqual(row["modules"], [])

    def test_unittest_interrupt_keeps_previous_assertion(self):
        source = ("import unittest\nclass T(unittest.TestCase):\n"
                  "    def test_a_fail(self):\n        self.fail('known')\n"
                  "    def test_b_stop(self):\n"
                  "        raise KeyboardInterrupt\n")
        ghi(self.goc, "tests/test_interrupt.py", source)
        result = tdq_test.chay_module_result(
            self.goc, ["test_interrupt.py"], stream=io.StringIO())
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["failed_modules"], ["test_interrupt.py"])
        self.assertFalse(result["details_complete"])

    def test_unmapped_green_case_has_incomplete_module_details(self):
        xml = self.PASS_XML.replace("test_backend.T", "unmapped.T")
        result = self.run_parallel(self.process(xml, 0))
        self.assertFalse(result["details_complete"])
        self.assertEqual(result["modules"], [])
        self.assertIn("mapping is incomplete", result["reason"])

    def test_unittest_runner_crash_retains_prior_failure(self):
        source = (TEST_TRUOT + "\n"
                  "class BrokenSuite(unittest.TestSuite):\n"
                  "    def run(self, result, debug=False):\n"
                  "        super().run(result, debug)\n"
                  "        raise RuntimeError('runner crashed')\n"
                  "def load_tests(loader, tests, pattern):\n"
                  "    return BrokenSuite(tests)\n")
        ghi(self.goc, "tests/test_crash.py", source)
        result = tdq_test.chay_module_result(
            self.goc, ["test_crash.py"], stream=io.StringIO())
        self.assertEqual(result["status"], "ERROR")
        self.assertEqual(result["failed_modules"], ["test_crash.py"])
        self.assertEqual(len(result["failures"]), 2)
        self.assertEqual(len(result["unmapped_failures"]), 1)
        self.assertFalse(result["details_complete"])

    def test_collection_error_with_no_file_maps_module(self):
        xml = ('<testsuite tests="1" failures="0" errors="1" skipped="0">'
               '<testcase name="tests/test_backend.py">'
               '<error>collection failed</error></testcase></testsuite>')
        result = self.run_parallel(self.process(xml, 2))
        self.assertEqual(result["status"], "ERROR")
        self.assertEqual(result["modules"], ["test_backend.py"])
        self.assertEqual(result["failed_modules"], ["test_backend.py"])

    def test_report_directory_failure_does_not_fall_back(self):
        with mock.patch.object(tdq_test.tempfile, "TemporaryDirectory",
                               side_effect=PermissionError("report denied")):
            result = self.run_parallel(self.process(self.PASS_XML, 0))
        self.assertEqual(result["status"], "ERROR")
        self.assertEqual(result["backend"], "pytest")


class StructuredRadiusAccounting(unittest.TestCase):
    def test_fallback_text_does_not_certify_full_scope(self):
        row = dict(dong_vung_cham("r", ["test_a.py"], "transitive fallback"),
                   schema_version=2, selection_scope="transitive",
                   status="PASS", details_complete=True)
        for scope in ("direct", "transitive", "full"):
            with self.subTest(scope=scope):
                row["selection_scope"] = scope
                self.assertEqual(tdq_test.module_bo_sot(
                    [row], "r", ["test_b.py"]), ["test_b.py"])

    def test_incomplete_full_result_cannot_certify_zero_misses(self):
        rows = [{"kind": "tron-bo", "request": "r", "ok": False,
                 "schema_version": 2, "radius_complete": False,
                 "details_complete": False}]
        actual = tdq_test.dem(rows, "r")
        self.assertEqual(actual["bo_sot"], 0)
        self.assertFalse(actual["radius_complete"])
        self.assertIn("partial", actual["radius_reason"])
        self.assertEqual(actual["ngan_sach"], 3)

    def test_complete_comparison_reports_known_miss(self):
        rows = [{"kind": "tron-bo", "request": "r", "ok": False,
                 "schema_version": 2, "radius_complete": True},
                {"kind": "bo-sot", "request": "r", "module": "test_b.py"}]
        actual = tdq_test.dem(rows, "r")
        self.assertTrue(actual["radius_complete"])
        self.assertEqual(actual["modules_bo_sot"], ["test_b.py"])

    def test_legacy_rows_keep_previous_read_contract(self):
        row = dong_vung_cham("r", [], "old full fallback")
        self.assertEqual(tdq_test.module_bo_sot([row], "r", ["test_b.py"]), [])
        self.assertNotIn("radius_complete", tdq_test.dem([row], "r"))


class HtmlDataAndWorkerAutoTests(RepoTam):
    """HTML/HTM files count as data outside TOP_DIRS, and --workers auto is capped at 6."""

    def test_html_and_htm_are_data_files_without_full_fallback(self):
        self.assertTrue(tdq_test.la_du_lieu("docs/tdq/reports/summary.html"))
        self.assertTrue(tdq_test.la_du_lieu("preview/card.HTM"))
        self.assertEqual(self.ban_kinh("docs/tdq/reports/summary.html", "preview/card.htm"), ([], None))
        ghi(self.goc, "tests/test_html_report.py", "TARGET = 'docs/tdq/reports/summary.html'\n")
        mods, reason = self.ban_kinh("docs/tdq/reports/summary.html")
        self.assertIsNone(reason)
        self.assertEqual(mods, ["test_html_report.py"])

    def test_vung_cham_html_change_skips_instead_of_full_fallback(self):
        lam_repo_vung_cham(self.goc)
        ghi(self.goc, "docs/tdq/reports/preview.html", "<html></html>\n")
        proc = chay_cli(self.goc, "--files", "docs/tdq/reports/preview.html", "--plan-only")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("scope=none", proc.stdout)
        self.assertIn("selected=0/", proc.stdout)

    def test_worker_count_auto_caps_at_six_and_preserves_defaults(self):
        self.assertEqual(tdq_test._worker_count(1, False), 1)
        self.assertEqual(tdq_test._worker_count(None, True), 2)
        with mock.patch.object(tdq_test.os, "cpu_count", return_value=24):
            self.assertEqual(tdq_test._worker_count(None, False), 6)
            self.assertEqual(tdq_test._worker_count("auto", False), 6)
            self.assertEqual(tdq_test._worker_count("AUTO", False), 6)
        with mock.patch.object(tdq_test.os, "cpu_count", return_value=4):
            self.assertEqual(tdq_test._worker_count(None, False), 4)
            self.assertEqual(tdq_test._worker_count("auto", False), 4)
        with mock.patch.object(tdq_test.os, "cpu_count", return_value=None):
            self.assertEqual(tdq_test._worker_count(None, False), 1)
            self.assertEqual(tdq_test._worker_count("auto", False), 1)

    def test_worker_count_and_parser_reject_invalid_and_conflicting_flags(self):
        import argparse
        self.assertEqual(tdq_test._positive_workers("Auto"), "auto")
        for bad in ("0", "-1", "abc"):
            with self.subTest(bad=bad), self.assertRaises(argparse.ArgumentTypeError):
                tdq_test._positive_workers(bad)
        for bad_count, parallel in (("auto", True), ("bad", False), (0, False), (-1, False)):
            with self.subTest(bad_count=bad_count, parallel=parallel), self.assertRaises(ValueError):
                tdq_test._worker_count(bad_count, parallel)
        lam_repo_vung_cham(self.goc)
        ghi(self.goc, "tests/test_b.py", TEST_DAT)
        for cli_flags in (("--workers", "auto", "--parallel"), ("--workers", "0"), ("--workers", "-1")):
            with self.subTest(cli_flags=cli_flags):
                proc = chay_lenh(self.goc, "tron-bo", *cli_flags)
                self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)

    def test_chay_tron_bo_result_workers_auto_runs_with_bounded_workers(self):
        lam_repo_vung_cham(self.goc)
        ghi(self.goc, "tests/test_b.py", TEST_DAT)
        expected_workers = 6 if tdq_test.importlib.util.find_spec("xdist") is not None else 1
        with mock.patch.object(tdq_test.os, "cpu_count", return_value=16):
            result = tdq_test.chay_tron_bo_result(
                self.goc, stream=io.StringIO(), workers="auto", fresh=True, reuse="off",
            )
        self.assertEqual(result["status"], "PASS", result)
        self.assertEqual(result["run_options"]["workers"], expected_workers)


class AstIndexCacheTests(RepoTam):
    """AST index cache (`docs/tdq/cache/ast-index.json`) speeds up repeated `ban_kinh` calls."""

    def test_ban_kinh_writes_and_reuses_ast_index_cache(self):
        ghi(self.goc, "tests/test_lib_b.py", "import lib_b\n")
        ghi(self.goc, "tests/test_skill_a.py", "P = 'skills/a/SKILL.md'\n")
        cache_path = os.path.join(self.goc, "docs", "tdq", "cache", "ast-index.json")

        mods1, reason1 = self.ban_kinh("scripts/lib_a.py")
        self.assertIsNone(reason1)
        self.assertEqual(mods1, ["test_lib_b.py"])
        self.assertTrue(os.path.isfile(cache_path))
        with open(cache_path, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertIn("scripts/lib_b.py", data.get("entries", {}))
        self.assertIn("tests/test_lib_b.py", data.get("entries", {}))

        with mock.patch.object(tdq_test.ast, "parse", wraps=tdq_test.ast.parse) as mock_parse:
            mods_skill, reason_skill = self.ban_kinh("skills/a/SKILL.md")
        self.assertIsNone(reason_skill)
        self.assertEqual(mods_skill, ["test_skill_a.py"])
        self.assertEqual(mock_parse.call_count, 0)

        with mock.patch.object(tdq_test, "_ten_import", wraps=tdq_test._ten_import) as mock_imp, \
                mock.patch.object(tdq_test, "thu_muc_bi_quet", wraps=tdq_test.thu_muc_bi_quet) as mock_scan:
            mods2, reason2 = self.ban_kinh("scripts/lib_a.py")
        self.assertEqual((mods2, reason2), (mods1, reason1))
        self.assertEqual(mock_imp.call_count, 0)
        self.assertEqual(mock_scan.call_count, 0)

    def test_ast_index_cache_invalidates_on_file_change_and_corrupt_json(self):
        ghi(self.goc, "tests/test_lib_b.py", "import lib_b\n")
        self.assertEqual(self.ban_kinh("scripts/lib_a.py")[0], ["test_lib_b.py"])

        # Drop import in scripts/lib_b.py -> size/mtime change must invalidate cached imports.
        ghi(self.goc, "scripts/lib_b.py", "X = 2  # no longer imports lib_a\n")
        mods_after, reason_after = self.ban_kinh("scripts/lib_a.py")
        self.assertIsNone(reason_after)
        self.assertEqual(mods_after, [])

        # Corrupt JSON cache -> safely recover, re-parse, and rewrite valid cache.
        cache_path = os.path.join(self.goc, "docs", "tdq", "cache", "ast-index.json")
        with open(cache_path, "w", encoding="utf-8") as fh:
            fh.write("{broken json")
        ghi(self.goc, "scripts/lib_b.py", "import lib_a\n")
        mods_rec, reason_rec = self.ban_kinh("scripts/lib_a.py")
        self.assertIsNone(reason_rec)
        self.assertEqual(mods_rec, ["test_lib_b.py"])
        with open(cache_path, encoding="utf-8") as fh:
            repaired = json.load(fh)
        self.assertIn("scripts/lib_b.py", repaired.get("entries", {}))


class XdistAutoFallbackAndVenvTests(RepoTam):
    """Auto worker mode falls back smoothly without xdist, while explicit --workers N fails closed."""

    def _mock_no_xdist(self):
        real_find_spec = tdq_test.importlib.util.find_spec
        return mock.patch.object(
            tdq_test.importlib.util, "find_spec",
            side_effect=lambda name, *a, **kw: None if name == "xdist" else real_find_spec(name, *a, **kw),
        )

    def _run_with_xdist_blocked(self, *args, tdq_log="1"):
        shim_dir = tempfile.mkdtemp(prefix="tdq-no-xdist-shim-")
        self.addCleanup(shutil.rmtree, shim_dir, ignore_errors=True)
        ghi(shim_dir, "sitecustomize.py", (
            "import importlib.util as _u\n"
            "_orig_find_spec = _u.find_spec\n"
            "_u.find_spec = lambda name, *a, **kw: None if name == 'xdist' else _orig_find_spec(name, *a, **kw)\n"
        ))
        env = dict(os.environ)
        env["TDQ_LOG"] = tdq_log
        env["PYTHONIOENCODING"] = "utf-8"
        existing_pp = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = shim_dir + (os.pathsep + existing_pp if existing_pp else "")
        return subprocess.run(
            [sys.executable, SCRIPT, *args],
            capture_output=True, text=True, encoding="utf-8", env=env, timeout=120,
        )

    def test_validate_prereqs_auto_fallback_vs_explicit_workers(self):
        lam_repo_vung_cham(self.goc)
        with mock.patch.object(tdq_test.os, "cpu_count", return_value=8), self._mock_no_xdist():
            err_buf = io.StringIO()
            with mock.patch.dict(os.environ, {"TDQ_LOG": "1"}), redirect_stderr(err_buf):
                auto_res = tdq_test._validate_pytest_prereqs(self.goc, "auto", "loadgroup")
            self.assertIsNone(auto_res)
            self.assertEqual(len(err_buf.getvalue().strip().splitlines()), 1)
            self.assertIn("workers=1", err_buf.getvalue())

            silent_err = io.StringIO()
            with mock.patch.dict(os.environ, {"TDQ_LOG": "0"}), redirect_stderr(silent_err):
                auto_res_silent = tdq_test._validate_pytest_prereqs(self.goc, "auto", "loadgroup")
            self.assertIsNone(auto_res_silent)
            self.assertEqual(silent_err.getvalue(), "")

            explicit_res = tdq_test._validate_pytest_prereqs(self.goc, 4, "loadgroup")
            self.assertEqual(explicit_res["status"], "ERROR")
            self.assertIn("before launch", explicit_res["reason"])

    def test_cli_modes_auto_fallback_without_xdist_and_explicit_workers_4_fails(self):
        lam_repo_vung_cham(self.goc)
        ghi(self.goc, "tests/test_b.py", TEST_DAT)
        ghi(self.goc, "tests/test_a.py", (
            "import pytest\n"
            "@pytest.mark.smoke\n"
            "def test_ok():\n"
            "    assert True\n"
        ))
        for mode_args in (
            ("tron-bo", "--repo", self.goc, "--json"),
            ("vung-cham", "--repo", self.goc, "--files", "tests/test_a.py", "--json"),
            ("smoke-e2e", "--repo", self.goc, "--files", "tests/test_a.py", "--json"),
        ):
            with self.subTest(mode=mode_args[0]):
                quiet = self._run_with_xdist_blocked(*mode_args, tdq_log="0")
                self.assertEqual(quiet.returncode, 0, quiet.stdout + quiet.stderr)
                self.assertEqual(quiet.stderr, "")
                payload = json.loads(quiet.stdout)
                self.assertTrue(payload["ok"], payload)
                self.assertEqual(payload["status"], "PASS")
                self.assertTrue(payload["details_complete"])

                logged = self._run_with_xdist_blocked(*mode_args, tdq_log="1")
                self.assertEqual(logged.returncode, 0, logged.stdout + logged.stderr)
                json.loads(logged.stdout)
                self.assertIn("falling back to workers=1", logged.stderr)
                self.assertEqual(sum(1 for ln in logged.stderr.splitlines() if "falling back to workers=1" in ln), 1)

        explicit = self._run_with_xdist_blocked(
            "tron-bo", "--repo", self.goc, "--workers", "4", "--json", tdq_log="0",
        )
        self.assertEqual(explicit.returncode, 1, explicit.stdout + explicit.stderr)
        self.assertEqual(explicit.stderr, "")
        explicit_payload = json.loads(explicit.stdout)
        self.assertEqual(explicit_payload["status"], "ERROR")

    def test_existing_venv_python_reused_when_current_python_lacks_pytest(self):
        lam_repo_vung_cham(self.goc)
        ghi(self.goc, "tests/test_b.py", TEST_DAT)
        if os.name == "nt":
            venv_py = os.path.join(self.goc, ".venv", "Scripts", "python.exe")
            os.makedirs(os.path.dirname(venv_py), exist_ok=True)
            shutil.copy2(sys.executable, venv_py)
        else:
            venv_py = os.path.join(self.goc, ".venv", "bin", "python")
            os.makedirs(os.path.dirname(venv_py), exist_ok=True)
            with open(venv_py, "w", encoding="utf-8") as fh:
                fh.write(f"#!/bin/sh\nexec {sys.executable!r} \"$@\"\n")
            os.chmod(venv_py, 0o755)
        tdq_test._VENV_PROBE_CACHE.clear()
        with mock.patch.object(tdq_test.importlib.util, "find_spec", return_value=None):
            resolved, has_pytest, _ = tdq_test._resolve_pytest_env(self.goc)
        self.assertEqual(os.path.abspath(resolved), os.path.abspath(venv_py))
        self.assertTrue(has_pytest)

    def test_existing_symlink_venv_python_reused_when_realpath_matches_sys_executable(self):
        lam_repo_vung_cham(self.goc)
        ghi(self.goc, "tests/test_b.py", TEST_DAT)
        base_exe = os.path.realpath(sys.executable)
        venv_root = os.path.join(self.goc, ".venv")
        if os.name == "nt":
            venv_py = os.path.join(venv_root, "Scripts", "python.exe")
            site_dir = os.path.join(venv_root, "Lib", "site-packages")
        else:
            venv_py = os.path.join(venv_root, "bin", "python")
            site_dir = os.path.join(
                venv_root, "lib", f"python{sys.version_info.major}.{sys.version_info.minor}", "site-packages",
            )
        os.makedirs(os.path.dirname(venv_py), exist_ok=True)
        try:
            os.symlink(base_exe, venv_py)
        except OSError as exc:
            self.skipTest(f"symlink unsupported in test env: {exc}")
        ghi(venv_root, "pyvenv.cfg", (
            f"home = {os.path.dirname(base_exe)}\n"
            "include-system-site-packages = false\n"
        ))
        os.makedirs(os.path.join(site_dir, "pytest"), exist_ok=True)
        with open(os.path.join(site_dir, "pytest", "__init__.py"), "w", encoding="utf-8") as fh:
            fh.write("")
        tdq_test._VENV_PROBE_CACHE.clear()
        with mock.patch.object(tdq_test.importlib.util, "find_spec", return_value=None):
            candidates = list(tdq_test._venv_python_candidates(self.goc))
            resolved, has_pytest, _ = tdq_test._resolve_pytest_env(self.goc)
        self.assertIn(os.path.abspath(venv_py), [os.path.abspath(c) for c in candidates])
        self.assertEqual(os.path.abspath(resolved), os.path.abspath(venv_py))
        self.assertTrue(has_pytest)


if __name__ == "__main__":
    unittest.main()
