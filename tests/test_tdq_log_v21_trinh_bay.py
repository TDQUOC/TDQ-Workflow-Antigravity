"""Behavior tests verifying default-on ISO-8601 stderr logging and TDQ_LOG=0 silence.

Covers all scripts introduced or updated in 2026-11-30-1607-trinh-bay-tu-nhien-archify:
doc_lint.py, archify_registry.py, archify_portal.py, tdq_doc_server.py, and tdq_finish.py.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
ISO_TS_RE = re.compile(r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\]")


def _run_py(code_or_args: list[str], *, tdq_log: str, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    """Run Python with -B -X utf8 and explicit TDQ_LOG env value."""
    env = os.environ.copy()
    env["TDQ_LOG"] = tdq_log
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, "-B", "-X", "utf8", *code_or_args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=30,
    )


def test_doc_lint_r18_log_toggle(tmp_path: Path) -> None:
    """doc_lint.py emits ISO-8601 R18 logs when TDQ_LOG=1 and 0 bytes stderr when TDQ_LOG=0."""
    doc = tmp_path / "docs" / "tdq" / "reports" / "2026-11-30-1607-sample.md"
    doc.parent.mkdir(parents=True, exist_ok=True)
    doc.write_text(
        "# REPORT — Sample\n\n"
        "> **Plain summary:** Clear update for users with measurable improvement.\n\n"
        "## Before request\nShort plain note.\n\n"
        "## After request\nClean plain result.\n",
        encoding="utf-8",
    )
    proc_on = _run_py([str(SCRIPTS_DIR / "doc_lint.py"), str(doc)], tdq_log="1")
    proc_off = _run_py([str(SCRIPTS_DIR / "doc_lint.py"), str(doc)], tdq_log="0")
    assert ISO_TS_RE.search(proc_on.stderr), f"Expected ISO timestamp in stderr: {proc_on.stderr!r}"
    assert "R18" in proc_on.stderr
    assert proc_off.stderr == ""


def test_archify_registry_richness_log_toggle() -> None:
    """archify_registry.validate_node_richness logs with ISO-8601 on TDQ_LOG=1 and is silent on 0."""
    snippet = (
        f"import sys; sys.path.insert(0, {str(SCRIPTS_DIR)!r}); "
        "import archify_registry as r; "
        "r.validate_node_richness({'nodes': {'n1': {'node_id': 'n1', 'title': 'Root', "
        "'natural_explanation': {'summary': 'Detailed explanation for single node', "
        "'what_goes_where': 'Validates input payload cleanly.'}}}}, strict=True)"
    )
    proc_on = _run_py(["-c", snippet], tdq_log="1")
    proc_off = _run_py(["-c", snippet], tdq_log="0")
    assert proc_on.returncode == 0
    assert proc_off.returncode == 0
    assert ISO_TS_RE.search(proc_on.stderr)
    assert "validate_node_richness" in proc_on.stderr
    assert proc_off.stderr == ""


def test_archify_portal_drilldown_log_toggle() -> None:
    """archify_portal.render_drilldown_standalone logs on TDQ_LOG=1 and emits 0 stderr on 0."""
    snippet = (
        f"import sys; sys.path.insert(0, {str(SCRIPTS_DIR)!r}); "
        "import archify_portal as p; "
        "p.render_drilldown_standalone({'title': 'T', 'root_flows': ['n1'], 'nodes': {'n1': "
        "{'node_id': 'n1', 'title': 'Root Flow', 'depth': 1, 'tech_stack': ['Python 3'], "
        "'natural_explanation': {'summary': 'Rich standalone explanation text here', "
        "'what_goes_where': 'Renders full HTML card.', 'why_it_exists': 'Clarity.', 'edge_cases': []}}}}, strict=True)"
    )
    proc_on = _run_py(["-c", snippet], tdq_log="1")
    proc_off = _run_py(["-c", snippet], tdq_log="0")
    assert proc_on.returncode == 0
    assert proc_off.returncode == 0
    assert ISO_TS_RE.search(proc_on.stderr)
    assert "archify_portal" in proc_on.stderr
    assert proc_off.stderr == ""


def test_tdq_doc_server_log_toggle_including_error_branch(tmp_path: Path) -> None:
    """tdq_doc_server.py status/url/error branches honor TDQ_LOG=1 and stay silent on TDQ_LOG=0."""
    (tmp_path / "docs").mkdir(parents=True, exist_ok=True)
    sample = tmp_path / "docs" / "demo.md"
    sample.write_text("# Demo\n\nHello.\n", encoding="utf-8")

    proc_on = _run_py(
        [str(SCRIPTS_DIR / "tdq_doc_server.py"), "url", str(sample), "--root", str(tmp_path), "--no-start", "--json"],
        tdq_log="1",
    )
    proc_off = _run_py(
        [str(SCRIPTS_DIR / "tdq_doc_server.py"), "url", str(sample), "--root", str(tmp_path), "--no-start", "--json"],
        tdq_log="0",
    )
    assert proc_on.returncode == 0 and proc_off.returncode == 0
    assert ISO_TS_RE.search(proc_on.stderr)
    assert proc_off.stderr == ""
    data = json.loads(proc_off.stdout)
    assert data["ok"] is True and len(data["urls"]) == 1

    # Invalid host error path with TDQ_LOG=0 must still not emit _log stderr noise
    err_snippet = (
        f"import sys; sys.path.insert(0, {str(SCRIPTS_DIR)!r}); "
        "import tdq_doc_server as s\n"
        "try:\n"
        "    s.validate_bind_host('0.0.0.0')\n"
        "except ValueError:\n"
        "    pass\n"
    )
    err_off = _run_py(["-c", err_snippet], tdq_log="0")
    assert err_off.returncode == 0
    assert err_off.stderr == ""


def test_tdq_finish_urls_log_toggle(tmp_path: Path) -> None:
    """tdq_finish.py --urls honors TDQ_LOG=1 ISO-8601 logging and TDQ_LOG=0 silence."""
    (tmp_path / "docs" / "tdq").mkdir(parents=True, exist_ok=True)
    note = tmp_path / "docs" / "note.md"
    note.write_text("# Note\n", encoding="utf-8")
    env_base = os.environ.copy()
    env_base["TDQ_PROJECT_DIR"] = str(tmp_path)
    env_base["PYTHONIOENCODING"] = "utf-8"

    def _run_finish(log_val: str) -> subprocess.CompletedProcess[str]:
        env = dict(env_base)
        env["TDQ_LOG"] = log_val
        return subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(SCRIPTS_DIR / "tdq_finish.py"), "--files", str(note), "--urls"],
            cwd=str(tmp_path),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=30,
        )

    try:
        res_on = _run_finish("1")
        res_off = _run_finish("0")
        assert ISO_TS_RE.search(res_on.stderr)
        assert res_off.stderr == ""
        assert "http://" in res_off.stdout
    finally:
        subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(SCRIPTS_DIR / "tdq_doc_server.py"), "stop", "--root", str(tmp_path)],
            cwd=str(tmp_path),
            env={**env_base, "TDQ_LOG": "0"},
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
        )
