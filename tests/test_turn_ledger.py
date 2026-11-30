"""P2 — sổ turn docs/tdq/.tdq-turn.jsonl (T2.1, T2.2)."""
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from helper import tdq_state


class TurnLedgerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = self.tmp.name
        self.addCleanup(self.tmp.cleanup)

    def _raw(self, rows):
        path = tdq_state.turn_log_path(self.cwd)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def test_append_read_and_stale_skip(self):
        tdq_state.turn_log_append(self.cwd, "remind", session="s1", code="TDQ:LOG")
        tdq_state.turn_log_append(self.cwd, "observe", session="s1", event="edit", path="a.py")
        tdq_state.turn_log_append(self.cwd, "observe", session="s2", event="edit", path="b.py")
        rows = tdq_state.turn_log_read(self.cwd, session="s1")
        self.assertEqual(len(rows), 2)
        self.assertEqual({r["kind"] for r in rows}, {"remind", "observe"})
        self.assertEqual(len(tdq_state.turn_log_read(self.cwd, session="s2")), 1)

        old = (datetime.now(timezone.utc) - timedelta(hours=7)).astimezone().isoformat(timespec="seconds")
        self._raw([{"ts": old, "session": "s1", "kind": "remind", "code": "TDQ:LOG"}])
        self.assertEqual(tdq_state.turn_log_read(self.cwd, session="s1"), [])

    def test_bad_lines_ignored(self):
        path = tdq_state.turn_log_path(self.cwd)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write("khong-phai-json\n\n[1,2]\n")
            f.write(json.dumps({"ts": tdq_state.now_iso(), "session": "s1",
                                "kind": "observe", "event": "edit"}) + "\n")
        self.assertEqual(len(tdq_state.turn_log_read(self.cwd, session="s1")), 1)

    def test_missing_file_is_empty(self):
        self.assertEqual(tdq_state.turn_log_read(self.cwd, session="s1"), [])

    def test_append_never_raises(self):
        blocked = os.path.join(self.cwd, "ro")
        os.makedirs(os.path.join(blocked, "docs", "tdq"))
        os.chmod(os.path.join(blocked, "docs", "tdq"), 0o500)
        self.addCleanup(os.chmod, os.path.join(blocked, "docs", "tdq"), 0o700)
        tdq_state.turn_log_append(blocked, "remind", session="s1", code="TDQ:LOG")  # không raise

    def test_clear_only_current_session(self):
        tdq_state.turn_log_append(self.cwd, "remind", session="s1", code="TDQ:LOG")
        tdq_state.turn_log_append(self.cwd, "remind", session="s2", code="TDQ:GIT")
        tdq_state.turn_log_clear(self.cwd, "s1")
        self.assertEqual(tdq_state.turn_log_read(self.cwd, session="s1"), [])
        self.assertEqual(len(tdq_state.turn_log_read(self.cwd, session="s2")), 1)


if __name__ == "__main__":
    unittest.main()
