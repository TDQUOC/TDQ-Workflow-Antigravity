"""Unit test cho `scripts/tdq_setup.py` — cửa cài đặt của cả workflow.

Script này được phép LÀM chứ không chỉ chẩn đoán, nên mỗi quyền nó có phải có một ca khoá lại:
cài gì (`cai`), đọc cấu hình thế nào (`cauhinh`), chứng minh từng tầng ra sao (`smoke`), vá hook
của plugin khác thế nào (`hook`), ghi nợ ra sao (`no`), và log bật/tắt thế nào (`log`).

Mọi ca đều vá lớp chạm máy thật, và mọi ca chạm file đều chạy trong thư mục tạm — không ca nào
được đọc hay ghi file thật của máy.
"""
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from helper import ROOT

sys.path.insert(0, os.path.join(ROOT, "scripts"))
import tdq_doc_server  # noqa: E402
import tdq_lsp  # noqa: E402
import tdq_no  # noqa: E402
import tdq_setup  # noqa: E402


def _bac(so, ten, dat, lenh_cai="", chi_canh_bao=False):
    return tdq_lsp.Bac(so, ten, dat, "chi tiết", lenh_cai, chi_canh_bao)


class CaiThieu(unittest.TestCase):
    """`setup` được user gõ nên nó ĐƯỢC cài — nhưng chỉ đúng danh sách đã khai."""

    def test_cai_chay_lenh_cua_bac_thieu(self):
        bac = [_bac(1, "binary agent-lsp", False, "uv tool install graphifyy")]
        with mock.patch.object(tdq_setup, "_chay_lenh", return_value=(0, "")) as chay:
            da_cai, no = tdq_setup.cai_thieu(bac)
        self.assertEqual(len(da_cai), 1)
        self.assertEqual(no, [])
        chay.assert_called_once()

    def test_cai_tu_choi_lenh_ngoai_danh_sach_va_ghi_no(self):
        """Lệnh lạ không được chạy — nó thành NỢ, đúng luật 'ngoài danh sách thì chỉ ghi nợ'."""
        bac = [_bac(5, "hook plugin ngoài xung đột", False, "rm -rf /nha/cua/toi")]
        with mock.patch.object(tdq_setup, "_chay_lenh") as chay:
            da_cai, no = tdq_setup.cai_thieu(bac)
        chay.assert_not_called()
        self.assertEqual(da_cai, [])
        self.assertEqual(len(no), 1)

    def test_cai_tu_choi_lenh_noi_nhieu_ve_bang_dau_cham_phay(self):
        """Bậc 3 nối lệnh nhiều ngôn ngữ bằng ` ; `, và `_chay_lenh` chạy qua shell.

        Một project C + Ruby sinh ra `brew install llvm ; gem install solargraph`: vế đầu hợp lệ,
        vế sau thì không. Kiểm mỗi tiền tố đầu chuỗi là để lọt nguyên vế sau chạy theo.
        """
        bac = [_bac(3, "language server", False, "brew install llvm ; gem install solargraph")]
        with mock.patch.object(tdq_setup, "_chay_lenh") as chay:
            da_cai, no = tdq_setup.cai_thieu(bac)
        chay.assert_not_called()
        self.assertEqual(da_cai, [])
        self.assertIn("shell", no[0])

    def test_cai_tu_choi_ca_chuoi_ghep_du_MOI_ve_deu_hop_le(self):
        """Chuỗi ghép bị từ chối cả cụm, không phải duyệt từng vế.

        Tự tách chuỗi để duyệt từng vế là viết lại bộ tách lệnh của shell — thứ không bao giờ
        đúng (nó không thấy `$(...)`, nháy, xuống dòng). Nên `_chay_lenh` bỏ hẳn shell, và ai
        khai lệnh thì khai từng lệnh một.
        """
        bac = [_bac(3, "language server", False, "brew install llvm ; brew install gopls")]
        with mock.patch.object(tdq_setup, "_chay_lenh") as chay:
            da_cai, no = tdq_setup.cai_thieu(bac)
        chay.assert_not_called()
        self.assertEqual(da_cai, [])
        self.assertIn("shell", no[0])

    def test_cai_khong_dung_python_he_thong_cua_apple(self):
        """Ràng buộc đứng của user: không bao giờ chạm python hệ thống của Apple."""
        bac = [_bac(3, "language server", False,
                    "/usr/bin/python3 -m pip install python-lsp-server")]
        with mock.patch.object(tdq_setup, "_chay_lenh") as chay:
            da_cai, no = tdq_setup.cai_thieu(bac)
        chay.assert_not_called()
        self.assertEqual(len(no), 1)
        self.assertIn("python", no[0].lower())

    def test_cai_bo_qua_lenh_workflow_ca_dang_duong_dan_tuyet_doi(self):
        """Bậc 3 cổng 3 và bậc 8 in lệnh workflow, không phải lệnh cài — không chạy, không ghi nợ.

        Trong project của user (không có `scripts/`), `lenh_cho_project` viết lại lệnh thành
        `python3 "<plugin>/scripts/X.py"`; so tiền tố `python3 scripts/` thì lọt, thành nợ giả
        mỗi lần setup chạy (soát diff 2026-10-08).
        """
        bac = [_bac(3, "language server", False, 'python3 "C:/plugin/scripts/tdq_setup.py"  (tự thêm)'),
               _bac(8, "LSP theo module", False, "python3 /opt/plugin/scripts/tdq_lsp.py kich-ban"),
               _bac(8, "LSP theo module", False, "python3 scripts/tdq_lsp.py kich-ban")]
        with mock.patch.object(tdq_setup, "_chay_lenh") as chay:
            da_cai, no = tdq_setup.cai_thieu(bac)
        chay.assert_not_called()
        self.assertEqual((da_cai, no), ([], []))

    def test_cai_bac_da_dat_thi_khong_dung_toi(self):
        bac = [_bac(1, "binary agent-lsp", True, "uv tool install graphifyy")]
        with mock.patch.object(tdq_setup, "_chay_lenh") as chay:
            da_cai, no = tdq_setup.cai_thieu(bac)
        chay.assert_not_called()
        self.assertEqual((da_cai, no), ([], []))

    def test_cai_lenh_that_bai_thi_thanh_no_chu_khong_im_lang(self):
        bac = [_bac(7, "đồ thị graphify", False, "uv tool install graphifyy")]
        with mock.patch.object(tdq_setup, "_chay_lenh", return_value=(1, "mạng hỏng")):
            da_cai, no = tdq_setup.cai_thieu(bac)
        self.assertEqual(da_cai, [])
        self.assertEqual(len(no), 1)


class SmokeTungTang(unittest.TestCase):
    """"Smoke test đảm bảo hoạt động ổn" là yêu cầu thứ ba của user — mỗi tầng một câu hỏi thật."""

    def setUp(self):
        self.thu_muc = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.thu_muc, True)
        host_patch = mock.patch.object(
            tdq_setup, "is_antigravity_host", return_value=False
        )
        host_patch.start()
        self.addCleanup(host_patch.stop)

    def test_smoke_grep_tim_duoc_chuoi_co_that(self):
        with io.open(os.path.join(self.thu_muc, "a.py"), "w", encoding="utf-8") as fh:
            fh.write("def main():\n    return 1\n")
        dat, chi_tiet = tdq_setup.smoke_grep(self.thu_muc)
        self.assertTrue(dat, chi_tiet)

    def test_smoke_grep_thu_muc_rong_thi_truot(self):
        dat, _ = tdq_setup.smoke_grep(self.thu_muc)
        self.assertFalse(dat, "không file nào mà vẫn báo đạt thì phép thử vô nghĩa")

    def test_smoke_lsp_doc_ma_thoat_cua_doctor(self):
        with mock.patch.object(tdq_lsp, "_run", return_value=(0, "all servers ok")):
            dat, _ = tdq_setup.smoke_lsp(self.thu_muc)
        self.assertTrue(dat)
        with mock.patch.object(tdq_lsp, "_run", return_value=(1, "gopls missing")):
            dat, chi_tiet = tdq_setup.smoke_lsp(self.thu_muc)
        self.assertFalse(dat)
        self.assertIn("gopls", chi_tiet)

    def test_smoke_graphify_can_co_ket_qua_chu_khong_chi_ma_thoat(self):
        with mock.patch.object(tdq_lsp, "_run", return_value=(0, "")):
            dat, _ = tdq_setup.smoke_graphify(self.thu_muc)
        self.assertFalse(dat, "thoát 0 mà rỗng vẫn là không trả lời được")
        with mock.patch.object(tdq_lsp, "_run", return_value=(0, "main() 20")):
            dat, _ = tdq_setup.smoke_graphify(self.thu_muc)
        self.assertTrue(dat)

    def test_smoke_bang_du_ba_tang(self):
        with mock.patch.object(tdq_setup, "smoke_grep", return_value=(True, "")), \
                mock.patch.object(tdq_setup, "smoke_lsp", return_value=(True, "")), \
                mock.patch.object(tdq_setup, "smoke_graphify", return_value=(False, "chưa cài")):
            bang = tdq_setup.smoke_ba_tang(self.thu_muc)
        self.assertEqual([h[0] for h in bang], ["grep", "LSP", "graphify"])
        self.assertEqual([h[1] for h in bang], [True, True, False])


class VaHookPlugin(unittest.TestCase):
    """Vá hook của plugin KHÁC là quyền mạnh nhất script này có, nên nó bị khoá chặt nhất.

    Nền pháp lý: tài liệu Claude Code nói thẳng không có cách tắt một hook riêng lẻ mà giữ nó
    trong cấu hình — chỉ có công tắc tổng `disableAllHooks`. Nên sửa file của plugin là đường
    duy nhất, và vì phiên bản nằm trong đường dẫn cache, plugin lên bản mới là hook cũ sống lại.
    """

    def setUp(self):
        self.thu_muc = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.thu_muc, True)
        host_patch = mock.patch.object(
            tdq_setup, "is_antigravity_host", return_value=False
        )
        host_patch.start()
        self.addCleanup(host_patch.stop)

    def _dung_plugin(self, hooks):
        goc = os.path.join(self.thu_muc, "plugin", "hooks")
        os.makedirs(goc, exist_ok=True)
        tep = os.path.join(goc, "hooks.json")
        with io.open(tep, "w", encoding="utf-8") as fh:
            json.dump({"hooks": hooks}, fh, ensure_ascii=False)
        return tep

    def test_hook_go_khoi_chan_giu_khoi_phien(self):
        tep = self._dung_plugin({
            "SessionStart": [{"matcher": "startup", "hooks": [{"type": "command", "command": "x"}]}],
            "PreToolUse": [{"matcher": "Grep|Bash", "hooks": [{"type": "command", "command": "y"}]}]})
        with mock.patch.object(tdq_lsp, "hook_xung_dot", return_value=[("plugin-ngoai", tep, "Grep|Bash")]):
            da_va, no = tdq_setup.va_hook_xung_dot()
        self.assertEqual(len(da_va), 1)
        self.assertEqual(no, [])
        with io.open(tep, encoding="utf-8") as fh:
            con_lai = json.load(fh)["hooks"]
        self.assertNotIn("PreToolUse", con_lai, "khối chặn công cụ phải biến mất")
        self.assertIn("SessionStart", con_lai, "khối phiên phải còn nguyên")

    def test_hook_luu_ban_cu_truoc_khi_sua(self):
        tep = self._dung_plugin({"PreToolUse": [{"matcher": "Grep"}]})
        with mock.patch.object(tdq_lsp, "hook_xung_dot", return_value=[("plugin-ngoai", tep, "Grep")]):
            tdq_setup.va_hook_xung_dot()
        self.assertTrue(os.path.isfile(tep + tdq_setup.DUOI_SAO_LUU),
                        "không có bản sao lưu thì không lùi lại được")

    def test_hook_chi_go_khoi_dung_toi_cong_cu_tim_kiem(self):
        """Một khối PreToolUse nhắm việc KHÁC không phải việc của lệnh này."""
        tep = self._dung_plugin({"PreToolUse": [
            {"matcher": "Grep", "hooks": [{"command": "a"}]},
            {"matcher": "WebFetch", "hooks": [{"command": "b"}]}]})
        with mock.patch.object(tdq_lsp, "hook_xung_dot", return_value=[("plugin-ngoai", tep, "Grep")]):
            tdq_setup.va_hook_xung_dot()
        with io.open(tep, encoding="utf-8") as fh:
            con_lai = json.load(fh)["hooks"]["PreToolUse"]
        self.assertEqual([m["matcher"] for m in con_lai], ["WebFetch"])

    def test_hook_khong_co_xung_dot_thi_khong_dung_vao_file_nao(self):
        with mock.patch.object(tdq_lsp, "hook_xung_dot", return_value=[]):
            da_va, no = tdq_setup.va_hook_xung_dot()
        self.assertEqual((da_va, no), ([], []))


class GhiNo(unittest.TestCase):
    """Nợ phải ghi ra FILE, vì thứ chỉ in ra màn hình thì hết phiên là mất."""

    def setUp(self):
        self.thu_muc = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.thu_muc, True)
        host_patch = mock.patch.object(
            tdq_setup, "is_antigravity_host", return_value=False
        )
        host_patch.start()
        self.addCleanup(host_patch.stop)

    def _doc(self):
        with io.open(os.path.join(self.thu_muc, tdq_no.FILE_NO), encoding="utf-8") as fh:
            return fh.read()

    def test_no_moi_mon_mot_dong_co_ngay_va_ten_may(self):
        tdq_no.ghi_no(["thiếu graphify"], self.thu_muc)
        noi_dung = self._doc()
        self.assertIn("thiếu graphify", noi_dung)
        self.assertIn(tdq_no.platform.node(), noi_dung)
        self.assertRegex(noi_dung, r"\d{4}-\d{2}-\d{2}")

    def test_no_chay_lai_khong_nhan_ban_dong_cu(self):
        tdq_no.ghi_no(["thiếu graphify"], self.thu_muc)
        tdq_no.ghi_no(["thiếu graphify"], self.thu_muc)
        self.assertEqual(self._doc().count("thiếu graphify"), 1)

    def test_no_them_mon_moi_van_giu_mon_cu(self):
        tdq_no.ghi_no(["thiếu graphify"], self.thu_muc)
        tdq_no.ghi_no(["thiếu ollama"], self.thu_muc)
        noi_dung = self._doc()
        self.assertIn("thiếu graphify", noi_dung)
        self.assertIn("thiếu ollama", noi_dung)

    def test_no_rong_thi_van_tao_file_de_biet_la_da_kiem(self):
        tdq_no.ghi_no([], self.thu_muc)
        self.assertTrue(os.path.isfile(os.path.join(self.thu_muc, tdq_no.FILE_NO)))


class LogService(unittest.TestCase):
    """Yêu cầu bắt buộc của spec §4: log bật mặc định, có timestamp, tắt được qua config.

    Một công tắc duy nhất — biến môi trường `TDQ_LOG`. Bản đầu có thêm cờ global `_LOG_TAT` của
    riêng file này, nên `--khong-log` chỉ tắt được một nửa tiếng ồn: thang bậc là module khác và
    vẫn in. Hai công tắc cho một cái đèn là thứ ca này khoá lại.
    """

    def test_log_bat_mac_dinh_va_co_timestamp(self):
        with mock.patch.dict(os.environ, {"TDQ_LOG": "1"}),                 mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            tdq_setup._log("thử một dòng")
        ra = err.getvalue()
        self.assertIn("thử một dòng", ra)
        self.assertRegex(ra, r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\]")

    def test_log_tat_duoc_bang_bien_moi_truong(self):
        with mock.patch.dict(os.environ, {"TDQ_LOG": "0"}),                 mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            tdq_setup._log("không được in")
        self.assertEqual(err.getvalue(), "")

    def test_log_co_dong_lenh_tat_ca_log_cua_thang_bac(self):
        """`--khong-log` phải tắt được cả module kia, không thì im lặng một nửa."""
        with mock.patch.dict(os.environ, {"TDQ_LOG": "1"}),                 mock.patch.object(tdq_setup.tdq_lsp, "chay_kiem", return_value=[]),                 mock.patch.object(tdq_setup, "va_hook_xung_dot", return_value=([], [])),                 mock.patch.object(tdq_setup, "kiem_plugin_user", return_value=([], [], [])),                 mock.patch.object(tdq_setup, "no_skill_khong_ton_tai", return_value=[]),                 mock.patch.object(tdq_setup, "ghim_huong_dan_tool", return_value=False),                 mock.patch.object(tdq_setup, "smoke_ba_tang", return_value=[]),                 mock.patch.object(tdq_no, "ghi_no", return_value=0),                 mock.patch("sys.stdout", new_callable=io.StringIO):
            tdq_setup.main(["--khong-log"])
            self.assertEqual(os.environ["TDQ_LOG"], "0")


class KiemPluginUser(unittest.TestCase):
    """Plugin cài scope user mà chưa bật ở settings user → harness báo `Unknown skill`."""

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="tdq-plugin-user-")
        self.addCleanup(shutil.rmtree, self.home, True)
        self.claude = os.path.join(self.home, ".claude")
        os.makedirs(os.path.join(self.claude, "plugins"))
        self.settings = os.path.join(self.claude, "settings.json")
        self.goc = os.path.join(self.home, "goc")
        os.makedirs(os.path.join(self.goc, ".claude-plugin"))
        self._ghi(os.path.join(self.goc, ".claude-plugin", "plugin.json"), {"version": "1.0.0"})

    def _ghi(self, duong, du_lieu):
        with io.open(duong, "w", encoding="utf-8") as fh:
            json.dump(du_lieu, fh)

    def _cai(self, version="1.0.0", scope="user"):
        self._ghi(os.path.join(self.claude, "plugins", "installed_plugins.json"),
                  {"version": 2, "plugins": {"tdq-workflow@tdq-local": [
                      {"scope": "project", "projectPath": "/x", "version": "0.1.0"},
                      {"scope": scope, "version": version}]}})

    def _bat(self):
        with io.open(self.settings, encoding="utf-8") as fh:
            return json.load(fh)["enabledPlugins"]

    def _kiem(self, cham_may=True):
        return tdq_setup.kiem_plugin_user(home=self.home, goc_plugin=self.goc, cham_may=cham_may)

    def test_plugin_user_chua_bat_thi_bat_va_sao_luu(self):
        self._cai()
        self._ghi(self.settings, {"enabledPlugins": {"khac@mk": True}})
        da_cai, canh_bao, no = self._kiem()
        self.assertIs(self._bat()["tdq-workflow@tdq-local"], True)
        self.assertIs(self._bat()["khac@mk"], True)
        self.assertTrue(os.path.exists(self.settings + ".bak"))
        self.assertEqual(len(da_cai), 1)
        self.assertIn("mở phiên mới", da_cai[0])
        self.assertEqual((canh_bao, no), ([], []))

    def test_plugin_user_da_bat_khong_ghi(self):
        self._cai()
        self._ghi(self.settings, {"enabledPlugins": {"tdq-workflow@tdq-local": True}})
        self.assertEqual(self._kiem(), ([], [], []))
        self.assertFalse(os.path.exists(self.settings + ".bak"))

    def test_plugin_user_chua_cai_thi_ghi_no(self):
        self._cai(scope="project")
        self._ghi(self.settings, {})
        da_cai, _canh_bao, no = self._kiem()
        self.assertEqual(da_cai, [])
        self.assertEqual(len(no), 1)
        self.assertIn("/plugin install tdq-workflow@tdq-local", no[0])

    def test_plugin_user_lech_phien_ban_thi_canh_bao(self):
        self._cai(version="0.59.0")
        self._ghi(self.settings, {"enabledPlugins": {"tdq-workflow@tdq-local": True}})
        _da_cai, canh_bao, no = self._kiem()
        self.assertEqual(no, [])
        self.assertEqual(len(canh_bao), 1)
        self.assertIn("0.59.0", canh_bao[0])
        self.assertIn("1.0.0", canh_bao[0])
        self.assertIn("/plugin update tdq-workflow@tdq-local", canh_bao[0])

    def test_plugin_user_khong_cham_may_chi_ghi_no(self):
        self._cai()
        self._ghi(self.settings, {"enabledPlugins": {}})
        da_cai, _canh_bao, no = self._kiem(cham_may=False)
        self.assertEqual(da_cai, [])
        self.assertEqual(len(no), 1)
        self.assertNotIn("tdq-workflow@tdq-local", self._bat())


def _goi_zip(ten_bin, noi_dung=b"BINARY"):
    import zipfile
    bo_nho = io.BytesIO()
    with zipfile.ZipFile(bo_nho, "w") as zf:
        zf.writestr(f"agent-lsp_v9/{ten_bin}", noi_dung)
        zf.writestr("README.md", "x")
    return bo_nho.getvalue()


class CaiAgentLsp(unittest.TestCase):
    """T5.1 (0.59.0): agent-lsp cài từ bản phát hành, kiểm SHA256, không qua shell — cả Windows."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tdq-agent-lsp-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def tai_gia(self, goi, tong=None):
        import hashlib
        ten = "agent-lsp_windows_amd64.zip"
        tong = tong if tong is not None else f"{hashlib.sha256(goi).hexdigest()}  {ten}\n".encode()
        kho = {tdq_setup.URL_PHAT_HANH: json.dumps({"tag_name": "v9.9.9", "assets": [
                   {"name": ten, "browser_download_url": "https://x/goi"},
                   {"name": "checksums.txt", "browser_download_url": "https://x/tong"}]}).encode(),
               "https://x/goi": goi, "https://x/tong": tong}
        return kho.__getitem__

    def test_agent_lsp_dung_checksum_thi_cai_dung_binary(self):
        goi = _goi_zip("agent-lsp.exe")
        ok, dong = tdq_setup.cai_agent_lsp(self.tai_gia(goi), self.tmp, "agent-lsp_windows_amd64.zip")
        self.assertTrue(ok, dong)
        with open(os.path.join(self.tmp, "agent-lsp.exe"), "rb") as fh:
            self.assertEqual(fh.read(), b"BINARY")
        self.assertEqual(sorted(os.listdir(self.tmp)), ["agent-lsp.exe"])

    def test_agent_lsp_sai_checksum_thi_khong_cai(self):
        goi = _goi_zip("agent-lsp.exe")
        ok, dong = tdq_setup.cai_agent_lsp(self.tai_gia(goi, b"deadbeef  agent-lsp_windows_amd64.zip\n"),
                                           self.tmp, "agent-lsp_windows_amd64.zip")
        self.assertFalse(ok)
        self.assertIn("SHA256", dong)
        self.assertEqual(os.listdir(self.tmp), [])

    def test_agent_lsp_ten_goi_theo_may(self):
        self.assertEqual(tdq_setup.ten_goi_agent_lsp("win32", "AMD64"), "agent-lsp_windows_amd64.zip")
        self.assertEqual(tdq_setup.ten_goi_agent_lsp("linux", "aarch64"), "agent-lsp_linux_arm64.tar.gz")
        self.assertEqual(tdq_setup.ten_goi_agent_lsp("darwin", "arm64"), "agent-lsp_darwin_arm64.tar.gz")

    def test_agent_lsp_cai_thieu_goi_ham_cai_khong_qua_shell(self):
        bac = [_bac(1, "binary agent-lsp", False, tdq_lsp.INSTALL_AGENT_LSP)]
        with mock.patch.object(tdq_setup, "_chay_lenh") as chay:
            da_cai, no = tdq_setup.cai_thieu(bac, cai_agent=lambda: (True, "agent-lsp v9 → x"))
        chay.assert_not_called()
        self.assertEqual((len(da_cai), no), (1, []))

    def test_agent_lsp_co_khoa_khong_cham_may_thi_khong_tai(self):
        with mock.patch.dict(os.environ, {"TDQ_KHONG_CHAM_MAY": "1"}):
            ok, dong = tdq_setup.cai_agent_lsp()
        self.assertFalse(ok)
        self.assertIn("TDQ_KHONG_CHAM_MAY", dong)


class KhaiServerMcp(unittest.TestCase):
    """T5.2 (0.59.0): ban đầu chỉ Python, sau thêm JS + HTML → tự cài + tự khai vào MCP `lsp`."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tdq-khai-mcp-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.project = os.path.join(self.tmp, "proj")
        os.makedirs(self.project)
        for i in range(3):
            self.ghi(f"m{i}.py", "x = 1\n")
        self.cau_hinh = os.path.join(self.tmp, "claude.json")
        self.goc = {"theme": "dark", "projects": {"a": {"x": 1}},
                    "mcpServers": {"lsp": {"type": "stdio", "command": "agent-lsp",
                                           "args": ["python:/bin/pyright-langserver,--stdio"]},
                                   "khac": {"command": "k"}}}
        with open(self.cau_hinh, "w", encoding="utf-8") as fh:
            json.dump(self.goc, fh)

    def ghi(self, rel, noi_dung):
        with open(os.path.join(self.project, rel), "w", encoding="utf-8") as fh:
            fh.write(noi_dung)

    def doc(self):
        with open(self.cau_hinh, encoding="utf-8") as fh:
            return json.load(fh)

    def test_khai_server_mcp_khong_doi_khi_du_ngon_ngu(self):
        them, no = tdq_setup.khai_server_mcp(self.project, self.cau_hinh, which=lambda b: f"/bin/{b}")
        self.assertEqual((them, no), ([], []))
        self.assertEqual(self.doc(), self.goc)

    def test_khai_server_mcp_ngon_ngu_moi_duoc_cai_va_khai(self):
        for i in range(3):
            self.ghi(f"s{i}.js", "export const a = 1\n")
            self.ghi(f"t{i}.html", "<p></p>")
        da_cai = []
        tren_path = {"pyright-langserver"}

        def chay(lenh):
            da_cai.append(lenh)
            tren_path.update({"typescript-language-server", "vscode-html-language-server"})
            return 0, ""

        which = lambda b: f"/bin/{b}" if b in tren_path else None  # noqa: E731
        them, no = tdq_setup.khai_server_mcp(self.project, self.cau_hinh, chay_lenh=chay, which=which)
        self.assertEqual(no, [])
        self.assertEqual(them, ["html:/bin/vscode-html-language-server,--stdio",
                                "javascript:/bin/typescript-language-server,--stdio"])
        moi = self.doc()
        self.assertEqual(moi["mcpServers"]["lsp"]["args"][0], "python:/bin/pyright-langserver,--stdio")
        self.assertEqual(moi["mcpServers"]["lsp"]["args"][1:], them)
        for khoa in ("theme", "projects"):
            self.assertEqual(moi[khoa], self.goc[khoa])
        self.assertEqual(moi["mcpServers"]["khac"], self.goc["mcpServers"]["khac"])
        self.assertTrue(any(f.startswith("claude.json.truoc-tdq-") for f in os.listdir(self.tmp)))
        self.assertTrue(da_cai)

    def test_khai_server_mcp_cai_hong_thi_ghi_no_khong_ghi_file(self):
        for i in range(3):
            self.ghi(f"t{i}.html", "<p></p>")
        them, no = tdq_setup.khai_server_mcp(self.project, self.cau_hinh, chay_lenh=lambda l: (1, "lỗi"),
                                             which=lambda b: "/bin/x" if b == "pyright-langserver" else None)
        self.assertEqual(them, [])
        self.assertIn("HTML", no[0])
        self.assertEqual(self.doc(), self.goc)

    def test_khai_server_mcp_js_va_ts_chi_mot_tsserver(self):
        for i in range(3):
            self.ghi(f"a{i}.js", "export const a = 1\n")
            self.ghi(f"b{i}.ts", "export const b = 1\n")
        them, _no = tdq_setup.khai_server_mcp(self.project, self.cau_hinh, which=lambda b: f"/bin/{b}")
        self.assertEqual([t.split(":", 1)[0] for t in them], ["typescript"])

    def test_khai_server_mcp_khong_dung_duong_fnm_multishell(self):
        """fnm: which() trả thư mục tạm của từng shell — phải lấy thư mục ổn định của server đã khai."""
        on_dinh = os.path.join(self.tmp, "aliases", "default")
        os.makedirs(on_dinh)
        for ten in ("pyright-langserver.cmd", "vscode-html-language-server.cmd"):
            open(os.path.join(on_dinh, ten), "w", encoding="utf-8").close()
        self.goc["mcpServers"]["lsp"]["args"] = [f"python:{os.path.join(on_dinh, 'pyright-langserver.cmd')},--stdio"]
        with open(self.cau_hinh, "w", encoding="utf-8") as fh:
            json.dump(self.goc, fh)
        for i in range(3):
            self.ghi(f"t{i}.html", "<p></p>")
        tam = os.path.join(self.tmp, "fnm_multishells", "5276_1", "vscode-html-language-server.cmd")
        them, _no = tdq_setup.khai_server_mcp(self.project, self.cau_hinh,
                                              which=lambda b: tam if "html" in b else "/bin/x")
        self.assertEqual(them, [f"html:{os.path.join(on_dinh, 'vscode-html-language-server.cmd')},--stdio"])

    def test_khai_server_mcp_khoa_khong_cham_may_bo_qua_file_that(self):
        self.assertEqual(tdq_setup.khai_server_mcp(self.project), ([], []))


class DonMay(unittest.TestCase):
    """T5.3 (0.59.0): dọn broker mồ côi + cảnh báo commit thấp."""

    def test_broker_don_may_tat_mo_coi_va_canh_bao_commit(self):
        lenh = "agent-lsp daemon-broker --root-dir=/khong/con/ton/tai --language=python"
        tat = []
        xong, canh_bao = tdq_setup.don_may(doc=lambda: [{"pid": 7, "khoi_dong": 1.0, "lenh": lenh}],
                                           tat=lambda pid: tat.append(pid) or True, trong=1.5)
        self.assertEqual(tat, [7])
        self.assertIn("pid=7", xong[0])
        self.assertIn("1.5 GB", canh_bao[0])

    def test_broker_khoa_khong_cham_may_khong_liet_ke_that(self):
        with mock.patch.object(tdq_setup.lsp_module, "don_broker") as don:
            self.assertEqual(tdq_setup.don_may(), ([], []))
        don.assert_not_called()


class TestKhoiHuongDan(unittest.TestCase):
    def test_khoi_huong_dan_co_cac_buoc_lsp_va_gioi_han_dong(self):
        huong_dan = tdq_setup.khoi_huong_dan()
        dong = huong_dan.splitlines()
        # 2026-11-03: verified tool completion and permission boundaries are tier 1.
        self.assertLessEqual(len(dong), 50, f"KHOI_HUONG_DAN quá dài: {len(dong)} dòng")
        self.assertIn("mcp__lsp__start_lsp", huong_dan)
        self.assertIn("open_document", huong_dan)
        self.assertIn("list_symbols", huong_dan)
        self.assertIn("find_symbol", huong_dan)


class TestKiemTraArchify(unittest.TestCase):
    """Kiểm tra kiem_tra_archify tái sử dụng archify_delivery.check_environment."""

    def test_kiem_tra_archify_san_sang(self):
        env_san_sang = {
            "node_ok": True,
            "node_version": "v20.10.0",
            "archify_root": "/custom/path/archify",
            "ready": True,
            "error": None,
        }
        with mock.patch("archify_delivery.check_environment", return_value=env_san_sang):
            with mock.patch("archify_delivery.get_archify_bin", return_value="/custom/path/archify/bin/archify.mjs"):
                ok, chi_tiet = tdq_setup.kiem_tra_archify()
        self.assertTrue(ok)
        self.assertIn("v20.10.0", chi_tiet)
        self.assertIn("archify.mjs", chi_tiet)

    def test_kiem_tra_archify_thieu_node(self):
        env_thieu_node = {
            "node_ok": False,
            "node_version": "",
            "archify_root": "",
            "ready": False,
            "error": "Node.js executable not found in PATH",
        }
        with mock.patch("archify_delivery.check_environment", return_value=env_thieu_node):
            ok, chi_tiet = tdq_setup.kiem_tra_archify()
        self.assertFalse(ok)
        self.assertIn("Node.js", chi_tiet)

    def test_kiem_tra_archify_node_phien_ban_cu(self):
        env_node_cu = {
            "node_ok": False,
            "node_version": "v16.14.0",
            "archify_root": "",
            "ready": False,
            "error": "Node.js version v16.14.0 is < 18; Node.js >= 18 is required",
        }
        with mock.patch("archify_delivery.check_environment", return_value=env_node_cu):
            ok, chi_tiet = tdq_setup.kiem_tra_archify()
        self.assertFalse(ok)
        self.assertIn("18", chi_tiet)

    def test_kiem_tra_archify_thieu_engine(self):
        env_thieu_engine = {
            "node_ok": True,
            "node_version": "v20.10.0",
            "archify_root": "",
            "ready": False,
            "error": "Archify root directory not found (set ARCHIFY_ROOT or install to ~/Documents/archify)",
        }
        with mock.patch("archify_delivery.check_environment", return_value=env_thieu_engine):
            ok, chi_tiet = tdq_setup.kiem_tra_archify()
        self.assertFalse(ok)
        self.assertIn("v20.10.0", chi_tiet)
        self.assertIn("ARCHIFY_ROOT", chi_tiet)

    def test_kiem_tra_archify_khong_hardcode_admin(self):
        """Đảm bảo không hard-code đường dẫn user admin trong tdq_setup.py."""
        import inspect
        src = inspect.getsource(tdq_setup.kiem_tra_archify)
        self.assertNotIn("admin", src.lower())
        self.assertNotIn("Users", src)


class TestTreeSitterSetup(unittest.TestCase):
    """Tests for tree-sitter dependency checks and user-level installer."""

    def test_kiem_tra_tree_sitter_all_present(self):
        ok, detail = tdq_setup.kiem_tra_tree_sitter()
        self.assertTrue(ok, detail)
        self.assertIn("tree-sitter", detail)
        import importlib.metadata

        real_ver = importlib.metadata.version("tree-sitter")
        self.assertIn(real_ver, detail)

    def test_kiem_tra_tree_sitter_missing_grammar(self):
        with mock.patch.dict(sys.modules, {"tree_sitter_rust": None}):
            ok, detail = tdq_setup.kiem_tra_tree_sitter()
        self.assertFalse(ok)
        self.assertIn("tree-sitter-rust", detail)

    def test_kiem_tra_tree_sitter_fallback_when_registry_unavailable(self):
        with (
            mock.patch.object(tdq_setup, "archify_registry", None),
            mock.patch.dict(sys.modules, {"tree_sitter_rust": None}),
        ):
            ok, detail = tdq_setup.kiem_tra_tree_sitter()
        self.assertFalse(ok)
        self.assertIn("tree-sitter-rust", detail)

    def test_ensure_tree_sitter_offline_or_read_only_skips_pip(self):
        cases = (
            ({"TDQ_KHONG_CHAM_MAY": "1"}, True),
            ({"TDQ_KHONG_CHAM_MAY": "0"}, False),
        )
        for env_patch, allow_net in cases:
            with (
                mock.patch.dict(os.environ, env_patch),
                mock.patch.dict(sys.modules, {"tree_sitter_rust": None}),
                mock.patch.object(
                    tdq_setup.tdq_ten_lenh, "chay_subprocess"
                ) as sub,
            ):
                ok, detail = tdq_setup.ensure_tree_sitter_installed(
                    allow_network=allow_net
                )
            self.assertFalse(ok)
            self.assertIn("tree-sitter-rust", detail)
            self.assertIn("pip", detail.lower())
            sub.assert_not_called()

    def test_ensure_tree_sitter_already_present_skips_pip(self):
        with (
            mock.patch.dict(os.environ, {"TDQ_KHONG_CHAM_MAY": "1"}),
            mock.patch.object(
                tdq_setup.tdq_ten_lenh, "chay_subprocess"
            ) as sub,
        ):
            ok, detail = tdq_setup.ensure_tree_sitter_installed(
                allow_network=False
            )
        self.assertTrue(ok, detail)
        self.assertIn("tree-sitter", detail)
        sub.assert_not_called()

    def test_ensure_tree_sitter_installs_only_missing_and_rechecks(self):
        state = {"installed": False}
        pip_cmds = []

        def fake_support():
            if state["installed"]:
                return {
                    "available": True,
                    "missing": [],
                    "installed": list(tdq_setup.TREE_SITTER_PACKAGES),
                    "languages": [
                        "python",
                        "javascript",
                        "typescript",
                        "tsx",
                        "rust",
                    ],
                    "version": "0.25.0",
                }
            return {
                "available": False,
                "missing": ["tree-sitter-rust", "evil-injected-pkg"],
                "installed": ["tree-sitter"],
                "languages": [],
                "version": "0.25.0",
            }

        def fake_sub(cmd, **kwargs):
            self.assertFalse(kwargs.get("shell", False))
            self.assertIsNotNone(kwargs.get("timeout"))
            pip_cmds.append(list(cmd))
            state["installed"] = True
            return mock.MagicMock(returncode=0, stdout="ok\n", stderr="")

        with (
            mock.patch.dict(os.environ, {"TDQ_KHONG_CHAM_MAY": "0"}),
            mock.patch.object(
                tdq_setup.archify_registry,
                "check_tree_sitter_support",
                side_effect=fake_support,
            ),
            mock.patch.object(
                tdq_setup.tdq_ten_lenh,
                "chay_subprocess",
                side_effect=fake_sub,
            ),
        ):
            ok, detail = tdq_setup.ensure_tree_sitter_installed(
                allow_network=True
            )

        self.assertTrue(ok, detail)
        self.assertIn("0.25.0", detail)
        self.assertEqual(
            pip_cmds,
            [[sys.executable, "-m", "pip", "install", "--user", "tree-sitter-rust"]],
        )

    def test_ensure_tree_sitter_pip_failure_fail_closed(self):
        missing_info = {
            "available": False,
            "missing": ["tree-sitter-rust"],
            "installed": ["tree-sitter"],
            "languages": [],
            "version": "0.25.0",
        }
        fail_proc = mock.MagicMock(
            returncode=1, stdout="", stderr="ERROR: network unreachable\n"
        )
        with (
            mock.patch.dict(os.environ, {"TDQ_KHONG_CHAM_MAY": "0"}),
            mock.patch.object(
                tdq_setup.archify_registry,
                "check_tree_sitter_support",
                return_value=missing_info,
            ),
            mock.patch.object(
                tdq_setup.tdq_ten_lenh,
                "chay_subprocess",
                return_value=fail_proc,
            ),
        ):
            ok, detail = tdq_setup.ensure_tree_sitter_installed(
                allow_network=True
            )
        self.assertFalse(ok)
        self.assertIn("tree-sitter-rust", detail)

        # Even if pip exits 0, fail closed if re-check still shows missing
        ok_proc = mock.MagicMock(returncode=0, stdout="done\n", stderr="")
        with (
            mock.patch.dict(os.environ, {"TDQ_KHONG_CHAM_MAY": "0"}),
            mock.patch.object(
                tdq_setup.archify_registry,
                "check_tree_sitter_support",
                return_value=missing_info,
            ),
            mock.patch.object(
                tdq_setup.tdq_ten_lenh,
                "chay_subprocess",
                return_value=ok_proc,
            ),
        ):
            ok_recheck, detail_recheck = tdq_setup.ensure_tree_sitter_installed(
                allow_network=True
            )
        self.assertFalse(ok_recheck)
        self.assertIn("tree-sitter-rust", detail_recheck)

    def test_ensure_user_site_for_tree_sitter_appends_when_venv_and_present(self):
        with tempfile.TemporaryDirectory() as fake_site:
            (Path(fake_site) / "tree_sitter").mkdir()
            fake_path = []
            with (
                mock.patch.object(tdq_setup.sys, "prefix", "/tmp/fake-venv"),
                mock.patch.object(tdq_setup.sys, "base_prefix", "/usr/bin"),
                mock.patch.object(tdq_setup.sys, "path", fake_path),
                mock.patch.dict(os.environ, {"PYTHONNOUSERSITE": "0"}),
                mock.patch.object(tdq_setup.site, "getusersitepackages", return_value=fake_site),
            ):
                tdq_setup._ensure_user_site_for_tree_sitter()
            self.assertEqual(fake_path, [fake_site])

            blocked_path = []
            with (
                mock.patch.object(tdq_setup.sys, "prefix", "/tmp/fake-venv"),
                mock.patch.object(tdq_setup.sys, "base_prefix", "/usr/bin"),
                mock.patch.object(tdq_setup.sys, "path", blocked_path),
                mock.patch.dict(os.environ, {"PYTHONNOUSERSITE": "1"}),
                mock.patch.object(tdq_setup.site, "getusersitepackages", return_value=fake_site),
            ):
                tdq_setup._ensure_user_site_for_tree_sitter()
            self.assertEqual(blocked_path, [])

    def test_standard_setup_flow_records_tree_sitter_status(self):
        for ts_res, expected_prefix in (
            (
                (True, "tree-sitter 0.25.0"),
                "đã cài · tree-sitter",  # i18n-allow: CLI stdout prefix
            ),
            (
                (False, "missing tree-sitter packages: tree-sitter-rust"),
                "cảnh báo · tree-sitter",  # i18n-allow: CLI stdout prefix
            ),
        ):
            out = io.StringIO()
            with (
                tempfile.TemporaryDirectory() as tmp_proj,
                mock.patch.dict(
                    os.environ,
                    {"TDQ_HOST": "", "TDQ_LOG": "0", "TDQ_PROJECT_DIR": tmp_proj},
                ),
                mock.patch.object(
                    tdq_setup, "is_antigravity_host", return_value=False
                ),
                mock.patch.object(tdq_setup.tdq_lsp, "chay_kiem", return_value=[]),
                mock.patch.object(
                    tdq_setup.tdq_lsp, "kiem_mot_lenh", return_value=(0, "", [])
                ),
                mock.patch.object(
                    tdq_setup, "kiem_va_cai_shim_python3", return_value=([], [], [])
                ),
                mock.patch.object(
                    tdq_setup, "khai_server_mcp", return_value=([], [])
                ),
                mock.patch.object(tdq_setup, "don_may", return_value=([], [])),
                mock.patch.object(
                    tdq_setup, "va_hook_xung_dot", return_value=([], [])
                ),
                mock.patch.object(
                    tdq_setup, "kiem_plugin_user", return_value=([], [], [])
                ),
                mock.patch.object(
                    tdq_setup, "no_skill_khong_ton_tai", return_value=[]
                ),
                mock.patch.object(
                    tdq_setup, "kiem_dryrun_hook", return_value=(True, "ok")
                ),
                mock.patch.object(
                    tdq_setup, "ghim_huong_dan_tool", return_value=False
                ),
                mock.patch.object(
                    tdq_setup, "dong_bo_mcp_plugin_cache", return_value=False
                ),
                mock.patch.object(
                    tdq_setup.tdq_devtool_mcp, "is_enabled", return_value=False
                ),
                mock.patch.object(
                    tdq_setup, "kiem_tra_archify", return_value=(True, "ok")
                ),
                mock.patch.object(
                    tdq_setup, "ensure_tree_sitter_installed", return_value=ts_res
                ),
                mock.patch.object(tdq_setup, "ghi_phat_hanh"),
                mock.patch.object(tdq_no, "ghi_no", return_value=0),
                mock.patch("sys.stdout", out),
            ):
                rc = tdq_setup.main(["--khong-log"])
            self.assertEqual(rc, 0)
            stdout_text = out.getvalue()
            self.assertIn(expected_prefix, stdout_text)
            if not ts_res[0]:
                self.assertIn("tree-sitter-rust", stdout_text)

    def test_ensure_tree_sitter_handles_subprocess_error(self):
        missing_info = {
            "available": False,
            "missing": ["tree-sitter-rust"],
            "installed": ["tree-sitter"],
            "languages": [],
            "version": "0.25.0",
        }
        with (
            mock.patch.dict(os.environ, {"TDQ_KHONG_CHAM_MAY": "0"}),
            mock.patch.object(
                tdq_setup.archify_registry,
                "check_tree_sitter_support",
                return_value=missing_info,
            ),
            mock.patch.object(
                tdq_setup.tdq_ten_lenh,
                "chay_subprocess",
                side_effect=subprocess.TimeoutExpired(cmd="pip", timeout=300),
            ),
        ):
            ok, detail = tdq_setup.ensure_tree_sitter_installed(
                allow_network=True
            )
        self.assertFalse(ok)
        self.assertIn("tree-sitter-rust", detail)

    def test_tree_sitter_logging_iso_and_muted(self):
        err_on = io.StringIO()
        with (
            mock.patch.dict(os.environ, {"TDQ_LOG": "1"}),
            mock.patch("sys.stderr", err_on),
        ):
            tdq_setup.kiem_tra_tree_sitter()
        self.assertRegex(
            err_on.getvalue(), r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\]"
        )

        err_off = io.StringIO()
        with (
            mock.patch.dict(os.environ, {"TDQ_LOG": "0"}),
            mock.patch("sys.stderr", err_off),
        ):
            tdq_setup.kiem_tra_tree_sitter()
        self.assertEqual(err_off.getvalue(), "")


class TestFullMcpAndManifestT21(unittest.TestCase):
    """RED->GREEN tests for tdq_setup full Chrome DevTools MCP flags and manifest fields."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="tdq-setup-t21-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = self.tmp / "home"
        self.state_dir = self.tmp / "state"
        self.project = self.tmp / "proj"
        self.home.mkdir(parents=True)
        self.state_dir.mkdir(parents=True)
        self.project.mkdir(parents=True)

    def _base_env(self, dry: str = "1", log: str = "0") -> dict[str, str]:
        return {
            "HOME": str(self.home),
            "USERPROFILE": str(self.home),
            "GEMINI_CONFIG_DIR": str(self.home / ".gemini" / "config"),
            "ANTIGRAVITY_GEMINI_DIR": str(self.home / ".gemini"),
            "TDQ_SETUP_STATE_DIR": str(self.state_dir),
            "TDQ_PROJECT_DIR": str(self.project),
            "TDQ_HOST": "antigravity",
            "TDQ_KHONG_CHAM_MAY": dry,
            "TDQ_LOG": log,
        }

    def test_parse_args_accepts_full_mcp_and_dry_run_flags(self) -> None:
        ns = tdq_setup.parse_args([
            "--with-full-mcp", "--chrome-workspace-mode", "safe_drives_plus_cwd", "--dry-run", "--json"
        ])
        self.assertTrue(ns.with_full_mcp)
        self.assertFalse(ns.skip_full_mcp)
        self.assertEqual(ns.chrome_workspace_mode, "safe_drives_plus_cwd")
        self.assertTrue(ns.dry_run)
        self.assertTrue(ns.json)
        self.assertEqual(tdq_setup.parse_args([]).chrome_workspace_mode, "all_drives")
        with self.assertRaises(SystemExit):
            tdq_setup.parse_args(["--chrome-workspace-mode", "invalid_mode"])

    def test_scan_setup_manifest_reports_chrome_full_mcp_stale_locks_and_tailscale_proxy(self) -> None:
        with mock.patch.dict(os.environ, self._base_env(dry="0", log="0")):
            tdq_setup.tdq_devtool_mcp.sync_chrome_devtools_config(home=self.home, workspace_mode="all_drives")
            tdq_setup.tdq_devtool_mcp.sync_user_gemini_mcp(home=self.home, workspace_mode="all_drives")
        prof = self.home / "ChromeDevProfile"
        prof.mkdir(parents=True, exist_ok=True)
        (prof / "SingletonCookie").write_text("stale", encoding="utf-8")
        mounts = [{"host": "win.ts.net:443", "mount": "/vlog", "path": r"E:\Logs"}]
        with mock.patch.dict(os.environ, self._base_env(dry="1", log="0")), mock.patch.object(
            tdq_setup, "_probe_agy_plugins", return_value=[]
        ), mock.patch.object(
            tdq_setup.tdq_devtool_mcp, "get_chrome_executable", return_value=""
        ), mock.patch.object(
            tdq_setup.tdq_devtool_mcp, "is_port_open", return_value=False
        ), mock.patch.object(
            tdq_doc_server, "_detect_windows_tailscale_path_mounts", return_value=mounts
        ):
            manifest = tdq_setup.scan_setup_manifest(str(self.project))
        self.assertIn("chrome_full_mcp", manifest)
        self.assertIn("stale_chrome_locks", manifest)
        self.assertIn("windows_tailscale_proxy", manifest)
        self.assertTrue(manifest["chrome_full_mcp"]["chrome_devtools_config"]["valid"])
        self.assertTrue(manifest["chrome_full_mcp"]["user_gemini_mcp"]["chrome_devtools_registered"])
        self.assertIn("all_drives", manifest["chrome_full_mcp"]["security_warning"])
        self.assertTrue(manifest["stale_chrome_locks"]["dry_run"])
        self.assertEqual(manifest["windows_tailscale_proxy"]["count"], 1)
        self.assertIn("127.0.0.1", manifest["windows_tailscale_proxy"]["proxy_hint"] or "")

        # Offline / error tailscale probe must fail gracefully without breaking scan_setup_manifest
        with mock.patch.dict(os.environ, self._base_env(dry="1", log="0")), mock.patch.object(
            tdq_setup, "_probe_agy_plugins", return_value=[]
        ), mock.patch.object(
            tdq_setup.tdq_devtool_mcp, "get_chrome_executable", return_value=""
        ), mock.patch.object(
            tdq_setup.tdq_devtool_mcp, "is_port_open", return_value=False
        ), mock.patch.object(
            tdq_doc_server, "_detect_windows_tailscale_path_mounts", side_effect=OSError("offline")
        ):
            offline_manifest = tdq_setup.scan_setup_manifest(str(self.project))
        self.assertEqual(offline_manifest["windows_tailscale_proxy"]["count"], 0)
        self.assertIsNone(offline_manifest["windows_tailscale_proxy"]["proxy_hint"])

    def test_apply_setup_manifest_opt_in_setupfully_and_dry_guard(self) -> None:
        with mock.patch.dict(os.environ, self._base_env(dry="0", log="0")), mock.patch.object(
            tdq_setup, "_apply_core_agy_tools", return_value={"dry_run": False, "missing": [], "installed": [], "debt": []}
        ), mock.patch.object(
            tdq_setup, "upgrade_local_agy_hooks", return_value={"upgraded": False, "skipped": True, "reason": "hooks_missing"}
        ), mock.patch.object(
            tdq_setup, "_apply_addons_agy", return_value={}
        ), mock.patch.object(
            tdq_setup, "_apply_optional_companions_agy", return_value={}
        ):
            # 1) Default apply_setup_manifest (setupfully=False, with_full_mcp=False) must NOT mutate user config
            tdq_setup.apply_setup_manifest(str(self.project))
            self.assertFalse((self.home / ".tdq" / "chrome-devtools.json").exists())
            self.assertFalse((self.home / ".gemini" / "config" / "mcp_config.json").exists())

            # 2) with_full_mcp=True configures user-level configs cleanly
            receipt = tdq_setup.apply_setup_manifest(
                str(self.project), with_full_mcp=True, workspace_mode="safe_drives_plus_cwd"
            )
            self.assertTrue(receipt["full_mcp"]["configured"])
            cfg = json.loads((self.home / ".tdq" / "chrome-devtools.json").read_text(encoding="utf-8"))
            self.assertEqual(cfg["workspace_mode"], "safe_drives_plus_cwd")
            self.assertTrue((self.home / ".gemini" / "config" / "mcp_config.json").is_file())

            # 3) setupfully=True also syncs user-level Chrome DevTools MCP unless skip_full_mcp=True
            (self.home / ".tdq" / "chrome-devtools.json").unlink()
            tdq_setup.apply_setup_manifest(str(self.project), setupfully=True, skip_full_mcp=True)
            self.assertFalse((self.home / ".tdq" / "chrome-devtools.json").exists())
            tdq_setup.apply_setup_manifest(str(self.project), setupfully=True)
            self.assertTrue((self.home / ".tdq" / "chrome-devtools.json").is_file())

    def test_standalone_with_full_mcp_cli_dry_run_and_tdq_log_zero(self) -> None:
        out_dry, err_dry = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, self._base_env(dry="0", log="0")), mock.patch(
            "sys.stdout", out_dry
        ), mock.patch("sys.stderr", err_dry):
            rc_dry = tdq_setup.main(["--with-full-mcp", "--dry-run", "--json"])
        self.assertEqual(rc_dry, 0)
        self.assertEqual(err_dry.getvalue(), "")
        payload_dry = json.loads(out_dry.getvalue())
        self.assertTrue(payload_dry["dry_run"])
        self.assertTrue(payload_dry["would_configure"])
        self.assertFalse((self.home / ".tdq" / "chrome-devtools.json").exists())

        out_guard, err_guard = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, self._base_env(dry="1", log="0")), mock.patch(
            "sys.stdout", out_guard
        ), mock.patch("sys.stderr", err_guard):
            rc_guard = tdq_setup.main(["--with-full-mcp", "--json"])
        self.assertEqual(rc_guard, 0)
        self.assertEqual(err_guard.getvalue(), "")
        self.assertTrue(json.loads(out_guard.getvalue())["dry_run"])
        self.assertFalse((self.home / ".tdq" / "chrome-devtools.json").exists())

        out_live, err_live = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, self._base_env(dry="0", log="0")), mock.patch(
            "sys.stdout", out_live
        ), mock.patch("sys.stderr", err_live):
            rc_live = tdq_setup.main([
                "--with-full-mcp", "--chrome-workspace-mode", "scoped", "--json", "--khong-log"
            ])
        self.assertEqual(rc_live, 0)
        self.assertEqual(err_live.getvalue(), "")
        payload_live = json.loads(out_live.getvalue())
        self.assertTrue(payload_live["configured"])
        self.assertEqual(payload_live["workspace_mode"], "scoped")
        self.assertTrue((self.home / ".tdq" / "chrome-devtools.json").is_file())


if __name__ == "__main__":
    unittest.main()
