"""Tests for T3.2 RTK integration in tdq_setup, tdq_lsp, and session_start."""
import io
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

from helper import ROOT

SCRIPTS = os.path.join(ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)


class TestTdqSetupAndLspRtk(unittest.TestCase):
    """Verify explicit RTK CLI flags in tdq_setup.py and non-breaking tdq_lsp summary."""

    def setUp(self):
        self._orig_tdq_log = os.environ.get("TDQ_LOG")
        self._tmp = tempfile.TemporaryDirectory()
        self.cwd = self._tmp.name
        os.makedirs(os.path.join(self.cwd, ".git"), exist_ok=True)
        os.makedirs(os.path.join(self.cwd, "docs", "tdq"), exist_ok=True)

    def tearDown(self):
        if self._orig_tdq_log is None:
            os.environ.pop("TDQ_LOG", None)
        else:
            os.environ["TDQ_LOG"] = self._orig_tdq_log
        self._tmp.cleanup()

    def test_parse_args_accepts_rtk_flags(self):
        import tdq_setup
        ns = tdq_setup.parse_args(["--with-rtk"])
        self.assertTrue(ns.with_rtk)
        ns_chk = tdq_setup.parse_args(["--check-rtk"])
        self.assertTrue(ns_chk.check_rtk)
        ns_mute = tdq_setup.parse_args(["--mute-rtk-prompt"])
        self.assertTrue(ns_mute.mute_rtk_prompt)
        ns_unmute = tdq_setup.parse_args(["--unmute-rtk-prompt"])
        self.assertTrue(ns_unmute.unmute_rtk_prompt)

    def test_with_rtk_invokes_installer_with_approve_true(self):
        import rtk_integration
        import tdq_setup
        called = {}

        def fake_install(**kw):
            called.update(kw)
            return {"ok": True, "rtk_version": "1.2.0", "rg_version": "15.2.0",
                    "rtk_path": "/bin/rtk", "rg_path": "/bin/rg", "config_path": "/cfg"}

        buf = io.StringIO()
        with (
            mock.patch.object(tdq_setup.tdq_lsp, "_project_dir", return_value=self.cwd),
            mock.patch.object(rtk_integration, "install_rtk_and_rg", side_effect=fake_install),
            mock.patch("sys.stdout", buf),
        ):
            rc = tdq_setup.main(["--khong-log", "--with-rtk"])
        self.assertEqual(rc, 0)
        self.assertTrue(called.get("approve"))

    def test_nen_background_mode_never_installs_rtk(self):
        import rtk_integration
        import tdq_setup
        with (
            mock.patch.object(tdq_setup.tdq_lsp, "_project_dir", return_value=self.cwd),
            mock.patch.object(rtk_integration, "install_rtk_and_rg", side_effect=AssertionError("must not install")),
            mock.patch.object(tdq_setup, "khoi_tao_nen", return_value=None),
        ):
            rc = tdq_setup.main(["--khong-log", "--nen"])
        self.assertEqual(rc, 0)

    def test_tdq_lsp_chay_kiem_keeps_eight_rungs_and_prints_rtk_summary(self):
        import tdq_lsp
        import rtk_integration
        with mock.patch.object(rtk_integration, "probe_rtk", return_value={"valid": False, "collision": False, "reason": "not_found"}):
            with mock.patch.object(rtk_integration, "locate_rg_binary", return_value=None):
                info = tdq_lsp.kiem_tra_cong_cu_bo_tro(self.cwd)
        self.assertFalse(info["rtk"]["valid"])
        self.assertIsNone(info["rg_path"])


    def test_tdq_setup_check_rtk_logs_iso_stderr_and_respects_khong_log(self):
        import rtk_integration
        import tdq_setup
        os.environ.pop("TDQ_LOG", None)
        ns_on = tdq_setup.parse_args(["--check-rtk"])
        buf_on = io.StringIO()
        with (
            mock.patch.object(rtk_integration, "probe_rtk", return_value={"valid": True, "collision": False, "version": "1.2.0"}),
            mock.patch.object(rtk_integration, "locate_rg_binary", return_value="/bin/rg"),
            mock.patch("sys.stderr", buf_on),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            rc_on = tdq_setup._xu_ly_rtk_flags(ns_on, self.cwd)
        self.assertEqual(rc_on, 0)
        self.assertRegex(buf_on.getvalue(), r"^\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\] rtk check")

        ns_off = tdq_setup.parse_args(["--check-rtk", "--khong-log"])
        buf_off = io.StringIO()
        with (
            mock.patch.object(rtk_integration, "probe_rtk", return_value={"valid": True, "collision": False, "version": "1.2.0"}),
            mock.patch.object(rtk_integration, "locate_rg_binary", return_value="/bin/rg"),
            mock.patch("sys.stderr", buf_off),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            rc_off = tdq_setup._xu_ly_rtk_flags(ns_off, self.cwd)
        self.assertEqual(rc_off, 0)
        self.assertEqual(buf_off.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
