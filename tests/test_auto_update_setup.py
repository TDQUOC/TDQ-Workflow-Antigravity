"""Unit tests cho tính năng tự động cập nhật setup khi phát hiện version mới qua SessionStart."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helper import ROOT

sys.path.insert(0, os.path.join(ROOT, "scripts"))
import search_rules  # noqa: E402
import tdq_setup  # noqa: E402


class TestAutoUpdateSetup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = self.tmp.name
        self.plugin_dir = os.path.join(self.project, "fake_plugin")
        os.makedirs(os.path.join(self.plugin_dir, ".claude-plugin"), exist_ok=True)
        with open(os.path.join(self.plugin_dir, ".claude-plugin", "plugin.json"), "w", encoding="utf-8") as f:
            json.dump({"name": "tdq-workflow", "version": "0.62.0"}, f)

    def tearDown(self):
        self.tmp.cleanup()

    def test_doc_phien_ban_plugin(self):
        ver = tdq_setup.doc_phien_ban_plugin(self.plugin_dir)
        self.assertEqual(ver, "0.62.0")

    def test_can_cap_nhat_phien_ban_khi_chua_co_stamp(self):
        self.assertTrue(tdq_setup.can_cap_nhat_phien_ban(self.project, self.plugin_dir))

    def test_khong_can_cap_nhat_khi_stamp_khop(self):
        tdq_setup.ghi_phat_hanh(self.project, "0.62.0")
        self.assertFalse(tdq_setup.can_cap_nhat_phien_ban(self.project, self.plugin_dir))

    def test_can_cap_nhat_khi_version_stamp_cu(self):
        tdq_setup.ghi_phat_hanh(self.project, "0.61.0")
        self.assertTrue(tdq_setup.can_cap_nhat_phien_ban(self.project, self.plugin_dir))

    def test_tu_dong_cap_nhat_khi_doi_phien_ban(self):
        inst_path = os.path.join(self.project, "CLAUDE.md")
        with mock.patch("tdq_setup.DUONG_INSTRUCTION", inst_path), \
             mock.patch("tdq_setup._tim_cong_cu", return_value=None), \
             mock.patch("tdq_setup.don_may", return_value=([], [])):
            ok = tdq_setup.tu_dong_cap_nhat_khi_doi_phien_ban(self.project, self.plugin_dir)
            self.assertTrue(ok)
            # Stamp đã ghi version 0.62.0
            stamp = tdq_setup.doc_phat_hanh(self.project)
            self.assertIsNotNone(stamp)
            assert stamp is not None
            self.assertEqual(stamp.get("phien_ban"), "0.62.0")
            # Instruction đã ghim nội dung
            with open(inst_path, encoding="utf-8") as f:
                content = f.read()
            self.assertIn("## Bộ tìm kiếm 3 tầng", content)
            self.assertIn("## Nguyên tắc TDQ Workflow bắt buộc", content)

    def test_instruction_failure_keeps_stamp_then_retries(self):
        inst_path = os.path.join(self.project, "CLAUDE.md")
        tdq_setup.ghi_phat_hanh(self.project, "0.61.0")
        with open(inst_path, "w", encoding="utf-8") as stream:
            stream.write(tdq_setup.MOC_MO + "\nprivate text")
        with mock.patch("tdq_setup.DUONG_INSTRUCTION", inst_path), \
             mock.patch("tdq_setup.kiem_va_cai_shim_python3", return_value=([], [], [])), \
             mock.patch("tdq_setup._tim_cong_cu", return_value=None), \
             mock.patch("tdq_setup.tdq_devtool_mcp.check_session_start", return_value=""), \
             mock.patch("tdq_setup.kiem_dryrun_hook", return_value=(True, "fixture")), \
             mock.patch("tdq_setup.don_may", return_value=([], [])):
            with self.assertRaises(ValueError):
                tdq_setup.tu_dong_cap_nhat_khi_doi_phien_ban(self.project, self.plugin_dir)
            self.assertEqual((tdq_setup.doc_phat_hanh(self.project) or {}).get("phien_ban"), "0.61.0")
            self.assertTrue(tdq_setup.can_cap_nhat_phien_ban(self.project, self.plugin_dir))
            with open(inst_path, "w", encoding="utf-8") as stream:
                stream.write("private text\n")
            self.assertTrue(tdq_setup.tu_dong_cap_nhat_khi_doi_phien_ban(self.project, self.plugin_dir))
            self.assertEqual((tdq_setup.doc_phat_hanh(self.project) or {}).get("phien_ban"), "0.62.0")

    def test_stamp_failure_does_not_report_update_success(self):
        with mock.patch("tdq_setup.thuc_hien_setup_bu", return_value=[]), \
             mock.patch("tdq_setup.ghi_phat_hanh", return_value=False):
            with self.assertRaises(OSError):
                tdq_setup.tu_dong_cap_nhat_khi_doi_phien_ban(self.project, self.plugin_dir)

    def test_tach_version(self):
        self.assertEqual(tdq_setup.tach_version("0.82.0"), (0, 82, 0))
        self.assertEqual(tdq_setup.tach_version("v1.2.3-rc1"), (1, 2, 3, 1))
        self.assertTrue(tdq_setup.tach_version("0.82.0") > tdq_setup.tach_version("0.81.0"))
        self.assertFalse(tdq_setup.tach_version("0.81.0") > tdq_setup.tach_version("0.82.0"))

    def test_khong_downgrade_phat_hanh_khi_stamp_cao_hon(self):
        # Mốc dự án ghi 0.82.0, plugin cũ 0.62.0 -> KHÔNG được cập nhật (chống downgrade)
        tdq_setup.ghi_phat_hanh(self.project, "0.82.0")
        self.assertFalse(tdq_setup.can_cap_nhat_phien_ban(self.project, self.plugin_dir))

    def test_tu_dong_cap_nhat_plugin_user_tu_cwd(self):
        fake_home = os.path.join(self.project, "fake_home")
        plugins_dir = os.path.join(fake_home, ".claude", "plugins")
        os.makedirs(plugins_dir, exist_ok=True)
        installed = {
            "version": 2,
            "plugins": {
                "tdq-workflow@tdq-local": [
                    {
                        "scope": "user",
                        "installPath": os.path.join(plugins_dir, "cache", "0.60.0"),
                        "version": "0.60.0",
                    }
                ]
            }
        }
        with open(os.path.join(plugins_dir, "installed_plugins.json"), "w", encoding="utf-8") as f:
            json.dump(installed, f)

        # Giả lập cwd là repo có plugin.json version 0.62.0
        calls = []
        def fake_runner(cmd):
            calls.append(cmd)
            return 0, "updated successfully"

        old_val = os.environ.get("TDQ_KHONG_CHAM_MAY")
        try:
            os.environ["TDQ_KHONG_CHAM_MAY"] = "0"
            ok, msg = tdq_setup.tu_dong_cap_nhat_plugin_user(
                home=fake_home, goc_plugin=None, chay_lenh=fake_runner, cwd=self.plugin_dir)
            self.assertTrue(ok)
            self.assertIn("0.62.0", msg)
            self.assertTrue(any("plugin update" in c for c in calls))
        finally:
            if old_val is None:
                os.environ.pop("TDQ_KHONG_CHAM_MAY", None)
            else:
                os.environ["TDQ_KHONG_CHAM_MAY"] = old_val

    def test_can_kiem_tra_remote_throttle(self):
        fake_home = os.path.join(self.project, "fake_home_remote")
        # Chưa có stamp -> True
        self.assertTrue(tdq_setup.can_kiem_tra_remote(fake_home, throttle_seconds=3600))
        # Vừa check -> False
        tdq_setup.ghi_update_stamp(fake_home, {"last_check": tdq_setup._now()})
        self.assertFalse(tdq_setup.can_kiem_tra_remote(fake_home, throttle_seconds=3600))

    def test_thuc_hien_cap_nhat_remote_va_thong_bao(self):
        fake_home = os.path.join(self.project, "fake_home_mkt")
        plugins_dir = os.path.join(fake_home, ".claude", "plugins")
        mkt_dir = os.path.join(plugins_dir, "marketplaces", "tdq-local", ".claude-plugin")
        os.makedirs(mkt_dir, exist_ok=True)
        with open(os.path.join(mkt_dir, "plugin.json"), "w", encoding="utf-8") as f:
            json.dump({"name": "tdq-workflow", "version": "0.63.0"}, f)

        installed = {
            "version": 2,
            "plugins": {
                "tdq-workflow@tdq-local": [
                    {
                        "scope": "user",
                        "installPath": os.path.join(plugins_dir, "cache", "0.60.0"),
                        "version": "0.60.0",
                    }
                ]
            }
        }
        with open(os.path.join(plugins_dir, "installed_plugins.json"), "w", encoding="utf-8") as f:
            json.dump(installed, f)

        calls = []
        def fake_runner(cmd):
            calls.append(cmd)
            return 0, "ok"

        with mock.patch("shutil.which", return_value="claude"), \
             mock.patch.dict(os.environ, {"TDQ_KHONG_CHAM_MAY": "0"}):
            ok, msg = tdq_setup.thuc_hien_cap_nhat_remote(home=fake_home, chay_lenh=fake_runner)
            self.assertTrue(ok)
            self.assertIn("0.63.0", msg)
            self.assertTrue(any("marketplace update" in c for c in calls))
            self.assertTrue(any("plugin update" in c for c in calls))

            # Thông báo update mới được đọc và xóa
            tb = tdq_setup.doc_thong_bao_update_moi(home=fake_home)
            self.assertIn("0.63.0", tb)
            # Lần 2 đã xóa -> rỗng
            self.assertEqual(tdq_setup.doc_thong_bao_update_moi(home=fake_home), "")

    def test_khoi_tao_nen_cung_ghim_instruction_va_stamp_version(self):
        inst_path = os.path.join(self.project, "CLAUDE.md")
        with mock.patch("tdq_setup.DUONG_INSTRUCTION", inst_path), \
             mock.patch("tdq_setup.GOC_REPO", self.plugin_dir), \
             mock.patch("tdq_setup.smoke_grep", return_value=(True, "ok")), \
             mock.patch("tdq_setup.kiem_va_cai_shim_python3", return_value=([], [], [])), \
             mock.patch("tdq_setup.tdq_lsp.chay_kiem", return_value=[]), \
             mock.patch("tdq_setup.khai_server_mcp", return_value=([], [])), \
             mock.patch("tdq_setup.don_may", return_value=([], [])), \
             mock.patch("tdq_setup._tim_cong_cu", return_value=None), \
             mock.patch("tdq_setup.tdq_lsp.chay_smoke", return_value=[("grep", True, "ok"), ("lsp", True, "ok"), ("graphify", True, "ok")]):
            rc = tdq_setup.khoi_tao_nen(self.project)
            self.assertEqual(rc, 0)
            self.assertTrue(os.path.isfile(inst_path))
            with open(inst_path, encoding="utf-8") as f:
                content = f.read()
            self.assertIn("đơn giản, dễ hiểu, ngắn gọn", content)
            self.assertIn("trực quan, đầy đủ thông tin", content)
            self.assertIn("Archify HTML", content)
            stamp = tdq_setup.doc_phat_hanh(self.project)
            self.assertIsNotNone(stamp)
            assert stamp is not None
            self.assertEqual(stamp.get("phien_ban"), "0.62.0")

    def test_cai_dat_env_timeout_mcp(self):
        fake_home = os.path.join(self.project, "fake_home_env")
        settings_path = os.path.join(fake_home, ".claude", "settings.json")

        # 1. Chưa có file settings -> tự tạo và đặt 90000
        ok = tdq_setup._cai_dat_env_timeout_mcp(settings_path, cham_may=True)
        self.assertTrue(ok)
        with open(settings_path, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data.get("env", {}).get("CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT"), "90000")
        self.assertTrue(os.path.isfile(settings_path))

        # 2. Đã có giá trị riêng của user -> giữ nguyên, không ghi đè
        data["env"]["CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT"] = "60000"
        with open(settings_path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        ok2 = tdq_setup._cai_dat_env_timeout_mcp(settings_path, cham_may=True)
        self.assertFalse(ok2)
        with open(settings_path, encoding="utf-8") as fh:
            data2 = json.load(fh)
        self.assertEqual(data2.get("env", {}).get("CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT"), "60000")

        # 3. Khi TDQ_KHONG_CHAM_MAY=1 -> không chạm
        with mock.patch.dict(os.environ, {"TDQ_KHONG_CHAM_MAY": "1"}):
            self.assertFalse(tdq_setup._cai_dat_env_timeout_mcp(settings_path, cham_may=True))

    def test_dong_bo_mcp_plugin_cache_va_quyen_allow(self):
        fake_home = os.path.join(self.project, "fake_home_mcp_sync")
        plugins_dir = os.path.join(fake_home, ".claude", "plugins")
        cache_062 = os.path.join(plugins_dir, "cache", "tdq-local", "tdq-workflow", "0.62.0")
        os.makedirs(cache_062, exist_ok=True)
        installed = {
            "version": 2,
            "plugins": {
                "tdq-workflow@tdq-local": [
                    {
                        "scope": "user",
                        "installPath": cache_062,
                        "version": "0.62.0",
                    }
                ]
            },
        }
        with open(os.path.join(plugins_dir, "installed_plugins.json"), "w", encoding="utf-8") as fh:
            json.dump(installed, fh)
        cjson_path = os.path.join(fake_home, ".claude.json")
        mcp_cfg = {
            "mcpServers": {
                "lsp": {"type": "stdio", "command": "agent-lsp", "args": ["python:pyright-langserver,--stdio"]},
                "chrome-devtools": {"type": "stdio", "command": "npx", "args": ["-y", "chrome-devtools-mcp@latest"]},
            }
        }
        with open(cjson_path, "w", encoding="utf-8") as fh:
            json.dump(mcp_cfg, fh)

        ok = tdq_setup.dong_bo_mcp_plugin_cache(home=fake_home, duong_cau_hinh=cjson_path, cham_may=True)
        self.assertTrue(ok)
        plugin_mcp = os.path.join(cache_062, ".mcp.json")
        self.assertTrue(os.path.isfile(plugin_mcp))
        with open(plugin_mcp, encoding="utf-8") as fh:
            synced = json.load(fh)
        self.assertEqual(set((synced.get("mcpServers") or {}).keys()), {"lsp", "chrome-devtools"})

        settings_path = os.path.join(fake_home, ".claude", "settings.json")
        with open(settings_path, encoding="utf-8") as fh:
            st = json.load(fh)
        allow = (st.get("permissions") or {}).get("allow") or []
        for rule in ("mcp__lsp__*", "mcp__plugin_tdq-workflow_lsp__*", "mcp__plugin_tdq-workflow_chrome-devtools__*"):
            self.assertIn(rule, allow)

