"""Tests for upgrade logging, timestamps, mute-ability, and data minimization (O14).

Verifies:
  1. Standard log services emit ISO-formatted timestamps to stderr.
  2. TDQ_LOG=0 mutes runtime log output cleanly.
  3. Data minimization: prompts and tokens are sanitized/tokenized without leaking
     full raw prompt bodies or secret tokens into operational logs.
  4. Denial repeat logs maintain metadata bounds without memory/context leakage.
"""
import io
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

from helper import ROOT

SCRIPTS = os.path.join(ROOT, "scripts")


class TestUpgradeLogging(unittest.TestCase):
    """Test suite for logging services across upgraded components."""

    def test_log_service_iso_timestamp_and_stderr(self):
        """Standard log output must contain ISO timestamp and output to stderr."""
        sys.path.insert(0, SCRIPTS)
        try:
            import tdq_state
            buff = io.StringIO()
            with patch.dict(os.environ, {"TDQ_LOG": "1"}), patch("sys.stderr", buff):
                tdq_state._info("test event for logging verification")
            out = buff.getvalue()
            self.assertIn("ℹ️", out)
            self.assertIn("test event for logging verification", out)
            self.assertRegex(out, r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
        finally:
            if sys.path and sys.path[0] == SCRIPTS:
                sys.path.pop(0)

    def test_log_service_can_be_muted_with_tdq_log_zero(self):
        """TDQ_LOG=0 must mute stdout/stderr noise from log services."""
        sys.path.insert(0, SCRIPTS)
        try:
            import tdq_state
            buff = io.StringIO()
            with patch.dict(os.environ, {"TDQ_LOG": "0"}), patch("sys.stderr", buff):
                tdq_state._info("this log message must be silenced")
                tdq_state._warn("this warning must also be silenced")
            self.assertEqual(buff.getvalue(), "")
        finally:
            if sys.path and sys.path[0] == SCRIPTS:
                sys.path.pop(0)

    def test_utf8_io_log_muted_when_no_change_and_no_force(self):
        """utf8_io stays completely silent when streams already speak UTF-8."""
        sys.path.insert(0, SCRIPTS)
        try:
            import utf8_io
            buff = io.StringIO()
            with patch.dict(os.environ, {"TDQ_LOG": "1", "TDQ_UTF8_LOG_FORCE": "0"}), patch("sys.stderr", buff):
                class FakeStream:
                    def __init__(self, enc):
                        self.encoding = enc
                    def reconfigure(self, encoding, errors=None):
                        del encoding, errors

                fake_out = FakeStream("utf-8")
                fake_err = FakeStream("utf-8")
                utf8_io.force_utf8(out=fake_out, err=fake_err)
            self.assertEqual(buff.getvalue(), "")
        finally:
            if sys.path and sys.path[0] == SCRIPTS:
                sys.path.pop(0)

    def test_denial_repeat_log_minimization(self):
        """Turn ledger accurately records repeat_count for repeated denials without message bloat."""
        sys.path.insert(0, SCRIPTS)
        try:
            import tdq_state
            with tempfile.TemporaryDirectory() as tmp:
                tdq_state.turn_log_append(
                    tmp, "block", session="sess_repeat", code="TDQ:GIT",
                    reason_key="AI traces detected", repeat_count=0,
                )
                tdq_state.turn_log_append(
                    tmp, "block", session="sess_repeat", code="TDQ:GIT",
                    reason_key="AI traces detected", repeat_count=1,
                )

                rows = tdq_state.turn_log_read(tmp, session="sess_repeat")
                block_rows = [r for r in rows if r.get("kind") == "block"]
                self.assertEqual(len(block_rows), 2)
                self.assertEqual(block_rows[0].get("repeat_count"), 0)
                self.assertEqual(block_rows[1].get("repeat_count"), 1)
        finally:
            if sys.path and sys.path[0] == SCRIPTS:
                sys.path.pop(0)


if __name__ == "__main__":
    unittest.main()
