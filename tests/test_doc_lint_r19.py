"""Red->Green TDD tests for doc_lint R19 and standalone plugin tdq_bench.py execution."""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).resolve().parent
ROOT = TESTS_DIR.parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

PLUGIN_SCRIPTS = ROOT / "plugins" / "tdq-workflow-agy" / "scripts"
PLUGIN_DOC_LINT = PLUGIN_SCRIPTS / "doc_lint.py"
PLUGIN_BENCH = PLUGIN_SCRIPTS / "tdq_bench.py"

sys.path.insert(0, str(PLUGIN_SCRIPTS))
import doc_lint  # noqa: E402

pytestmark = pytest.mark.smoke

MOC_SLUG = "2026-12-01-1546-demo.md"
PRE_MOC_SLUG = "2026-12-01-1116-old.md"
JUST_BEFORE_SLUG = "2026-12-01-1545-old.md"

_RESEARCH_OK = "| Research web | C\u00d3 | Checked internal hooks and specs before drafting |"
_INTERVIEW_OK = "| Interview | B\u1ece | User locked all four design decisions upfront |"
_SECTION_7_OK = "(Kh\u00f4ng c\u00f3 \u2014 all design choices are finalized.)"


def _spec_text(
    sec_1b: str | None = None,
    sec_7: str | None = None,
    header_prefix: str = "",
) -> str:
    """Build a spec document passing R8/R10/R14/R16/R18 so CLI tests isolate R19."""
    parts = []
    if header_prefix:
        parts.append(header_prefix.rstrip("\n"))
    parts.extend([
        "# SPEC \u2014 R19 Validation Fixture",
        "",
        "Ng\u00e0y: 2026-12-01 \u00b7 B\u1ea3n: 1.0 \u00b7 Lane: full",
        "Work kind: build",
        "Soul: ch\u1ea5t l\u01b0\u1ee3ng > runtime > context cost \u00b7 lu\u1eadt g\u1ed1c: skills/tdq-deep/references/soul.md",
        "",
        "> **T\u00f3m t\u1eaft d\u1ec5 hi\u1ec3u:** B\u1ea3n c\u0169 thi\u1ebfu r\u00e0ng bu\u1ed9c n\u00ean d\u1ec5 s\u00f3t m\u1ee5c h\u1ecfi \u0111\u00e1p. B\u1ea3n m\u1edbi ki\u1ec3m tra c\u1ea5u tr\u00fac b\u1ea3ng l\u1ed9 tr\u00ecnh v\u00e0 m\u1ee5c c\u00e2u h\u1ecfi m\u1edf.",
        "",
        "## 1. M\u1ee5c ti\u00eau & ph\u1ea1m vi",
        "",
        "- Ki\u1ec3m tra r\u00f5 hai m\u1ee5c b\u1eaft bu\u1ed9c trong t\u00e0i li\u1ec7u \u0111\u1eb7c t\u1ea3 m\u1edbi.",
    ])
    if sec_1b is not None:
        parts.extend(["", sec_1b.rstrip("\n")])
    parts.extend([
        "",
        "## 2b. Ranh gi\u1edbi module",
        "",
        "| Module | V\u00f9ng file | Ph\u1ee5 thu\u1ed9c module | \u0110\u1ea7u ra \u00a72 n\u00e0o |",
        "|---|---|---|---|",
        "| lint | `scripts/doc_lint.py` | none | 1 |",
        "",
        "## 2c. Lu\u1ed3ng ho\u1ea1t \u0111\u1ed9ng & S\u01a1 \u0111\u1ed3 ki\u1ebfn tr\u00fac",
        "",
        "T\u00e0i li\u1ec7u m\u1edbi gi\u1eef ph\u1ea7n \u0111\u1ea7u g\u1ecdn g\u00e0ng, t\u00e1ch ri\u00eang chi ti\u1ebft k\u1ef9 thu\u1eadt xu\u1ed1ng ph\u1ea7n sau.",
        "",
        "## 3b. N\u0103ng l\u1ef1c & c\u00f4ng c\u1ee5",
        "",
        "| Skill | Ngu\u1ed3n | Ph\u00e1n quy\u1ebft | D\u00f9ng \u1edf \u0111\u00e2u / L\u00fd do lo\u1ea1i |",
        "|---|---|---|---|",
        "| `tdq-spec` | plugin | N\u1ec0N | workflow |",
        "",
        "## 3d. Mental Model cho Fresher Dev",
        "",
        "- H\u00e3y xem lu\u1eadt n\u00e0y nh\u01b0 c\u1ed5ng so\u00e1t danh s\u00e1ch tr\u01b0\u1edbc khi ch\u1ed1t \u0111\u1eb7c t\u1ea3.",
        "",
        "## 6. QC & Definition of Done",
        "",
        "| # | H\u1ea1ng m\u1ee5c ki\u1ec3m | \u0110i\u1ec1u ki\u1ec7n PASS | \u0110o tr\u01b0\u1edbc | D\u1ef1 ph\u00f2ng n\u1ebfu tr\u01b0\u1ee3t |",
        "|---|---|---|---|---|",
        "| Q1 | R19 | exit 0 | 0 | fix |",
    ])
    if sec_7 is not None:
        parts.extend(["", sec_7.rstrip("\n")])
    return "\n".join(parts) + "\n"


def _default_1b(
    research_row: str = _RESEARCH_OK,
    interview_row: str = _INTERVIEW_OK,
) -> str:
    rows = [
        "## 1b. L\u1ed9 tr\u00ecnh",
        "",
        "| B\u01b0\u1edbc/phase | Ch\u1ea1y? | V\u00ec sao |",
        "|---|---|---|",
    ]
    if research_row:
        rows.append(research_row)
    if interview_row:
        rows.append(interview_row)
    return "\n".join(rows)


def _default_7(body: str = _SECTION_7_OK) -> str:
    return f"## 7. C\u00e2u h\u1ecfi c\u00f2n m\u1edf\n\n{body}"


def _run_py_lint(path: Path, tdq_log: str = "0") -> subprocess.CompletedProcess[str]:
    env = dict(os.environ, TDQ_RUST_CLI="0", TDQ_LOG=tdq_log)
    return subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(PLUGIN_DOC_LINT), str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        env=env,
        check=False,
    )


def _write_spec(tmp_path: Path, rel: str, content: str) -> Path:
    target = tmp_path / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target


def test_r19_moc_and_group_scripts_contract() -> None:
    """Verify R19_MOC constant and _TDQ_GROUP_SCRIPTS['bench'] registration."""
    assert doc_lint.R19_MOC == "2026-12-01-1546"
    assert doc_lint._TDQ_GROUP_SCRIPTS.get("bench") == "tdq_bench.py"


def test_r19_exempts_pre_moc_and_non_spec_documents(tmp_path: Path) -> None:
    """Specs before R19_MOC and non-spec documents produce zero R19 findings."""
    dirty = _spec_text(sec_1b=None, sec_7=_default_7("- Should we support X?"))

    for rel in (
        f"docs/tdq/spec/{PRE_MOC_SLUG}",
        f"docs/tdq/spec/{JUST_BEFORE_SLUG}",
        f"docs/tdq/plan/{MOC_SLUG}",
        f"docs/tdq/reports/{MOC_SLUG}",
        f"docs/tdq/brief/{MOC_SLUG}",
        f"docs/tdq/artifacts/demo/spec/{MOC_SLUG}",
        "docs/tdq/spec/notes.md",
    ):
        assert doc_lint.r19_loi(dirty, rel) == [], rel

    assert doc_lint.r19_loi("# PLAN \u2014 Demo\n\n## 7. Open\n- Question?\n", MOC_SLUG) == []
    assert doc_lint.r19_loi("# REPORT \u2014 Demo\n\n## 7. Open\n- Question?\n", MOC_SLUG) == []

    pre_file = _write_spec(tmp_path, f"docs/tdq/spec/{PRE_MOC_SLUG}", dirty)
    with contextlib.redirect_stderr(io.StringIO()):
        findings = [line for line in doc_lint.lint_file(str(pre_file)) if "[R19]" in line]
    assert findings == []


def test_r19_historical_repo_specs_before_moc_have_zero_findings() -> None:
    """Every historical spec in docs/tdq/spec/ before R19_MOC remains clean under R19."""
    spec_dir = ROOT / "docs" / "tdq" / "spec"
    for spec_path in sorted(spec_dir.glob("*.md")):
        if spec_path.name[:15] >= doc_lint.R19_MOC:
            continue
        with contextlib.redirect_stderr(io.StringIO()):
            r19_hits = [line for line in doc_lint.lint_file(str(spec_path)) if "[R19]" in line]
        assert r19_hits == [], f"Unexpected R19 on pre-MOC spec {spec_path.name}: {r19_hits}"


def test_r19_valid_specs_and_real_1546_spec_pass(tmp_path: Path) -> None:
    """Valid specs >= R19_MOC and the real 2026-12-01-1546 spec pass with exit 0."""
    valid = _spec_text(sec_1b=_default_1b(), sec_7=_default_7())
    assert doc_lint.r19_loi(valid, f"docs/tdq/spec/{MOC_SLUG}") == []
    assert doc_lint.r19_loi(valid, MOC_SLUG) == []

    # Lowercase statuses, bare `Research`, and accepted empty markers in §7
    for empty_7 in (
        "Kh\u00f4ng c\u00f3",
        "- Kh\u00f4ng c\u00f3",
        "R\u1ed7ng",
        "None",
        "\u2014",
        "(R\u1ed7ng \u2014 no remaining ambiguity.)",
        "<!-- hidden note -->",
    ):
        alt = _spec_text(
            sec_1b=_default_1b(
                "| research | c\u00f3 | Valid reason |",
                "| interview | b\u1ecf | Clear scope |",
            ),
            sec_7=_default_7(empty_7),
        )
        assert doc_lint.r19_loi(alt, MOC_SLUG) == [], empty_7

    spec_file = _write_spec(tmp_path, f"docs/tdq/spec/{MOC_SLUG}", valid)
    proc = _run_py_lint(spec_file)
    assert proc.returncode == 0, proc.stdout + proc.stderr

    real_spec = ROOT / "docs" / "tdq" / "spec" / "2026-12-01-1546-restore-tdq-core-behavior.md"
    assert real_spec.is_file()
    real_proc = _run_py_lint(real_spec)
    assert real_proc.returncode == 0, real_proc.stdout + real_proc.stderr


def test_r19_flags_missing_or_invalid_1b_section_and_rows(tmp_path: Path) -> None:
    """Missing §1b, missing Research/Interview rows, bad statuses, or placeholder reasons fail [R19]."""
    bad_cases = (
        ("missing_1b", _spec_text(sec_1b=None, sec_7=_default_7())),
        ("missing_research", _spec_text(sec_1b=_default_1b(research_row=""), sec_7=_default_7())),
        ("missing_interview", _spec_text(sec_1b=_default_1b(interview_row=""), sec_7=_default_7())),
        (
            "bad_status_template",
            _spec_text(sec_1b=_default_1b(research_row="| Research | C\u00d3/B\u1ece | Valid |"), sec_7=_default_7()),
        ),
        (
            "bad_status_word",
            _spec_text(sec_1b=_default_1b(interview_row="| Interview | MAYBE | Valid |"), sec_7=_default_7()),
        ),
        (
            "placeholder_angle",
            _spec_text(sec_1b=_default_1b(research_row="| Research | C\u00d3 | <l\u00fd do> |"), sec_7=_default_7()),
        ),
        (
            "placeholder_dots",
            _spec_text(sec_1b=_default_1b(research_row="| Research | C\u00d3 | ... |"), sec_7=_default_7()),
        ),
        (
            "placeholder_tbd",
            _spec_text(sec_1b=_default_1b(interview_row="| Interview | B\u1ece | TBD |"), sec_7=_default_7()),
        ),
        (
            "placeholder_dash",
            _spec_text(sec_1b=_default_1b(interview_row="| Interview | B\u1ece | - |"), sec_7=_default_7()),
        ),
        (
            "placeholder_emdash",
            _spec_text(sec_1b=_default_1b(interview_row="| Interview | B\u1ece | \u2014 |"), sec_7=_default_7()),
        ),
        (
            "empty_reason",
            _spec_text(sec_1b=_default_1b(research_row="| Research | C\u00d3 |   |"), sec_7=_default_7()),
        ),
    )
    for idx, (label, text) in enumerate(bad_cases):
        findings = doc_lint.r19_loi(text, f"docs/tdq/spec/{MOC_SLUG}")
        assert findings, f"Expected R19 findings for {label}"
        spec_file = _write_spec(tmp_path, f"docs/tdq/spec/2026-12-01-1546-bad1b-{idx}.md", text)
        proc = _run_py_lint(spec_file)
        assert proc.returncode == 1, (label, proc.stdout)
        assert "[R19]" in proc.stdout, (label, proc.stdout)


def test_r19_flags_missing_or_unresolved_section_7(tmp_path: Path) -> None:
    """Missing §7 or unresolved bullets/prose/? in §7 fails [R19] on the offending line."""
    missing_7 = _spec_text(sec_1b=_default_1b(), sec_7=None)
    assert doc_lint.r19_loi(missing_7, f"docs/tdq/spec/{MOC_SLUG}")
    p_missing = _write_spec(tmp_path, f"docs/tdq/spec/2026-12-01-1546-no7.md", missing_7)
    proc_missing = _run_py_lint(p_missing)
    assert proc_missing.returncode == 1
    assert "[R19]" in proc_missing.stdout

    for label, bad_body, needle in (
        ("question_bullet", "- Should we support X?", "- Should we support X?"),
        ("unresolved_prose", "Still waiting for confirmation on schema migration.", "Still waiting"),
        ("paren_question", "(Should we support X?)", "(Should we support X?)"),
    ):
        text = _spec_text(sec_1b=_default_1b(), sec_7=_default_7(bad_body))
        expected_line = next(i for i, ln in enumerate(text.splitlines(), start=1) if needle in ln)
        findings = doc_lint.r19_loi(text, f"docs/tdq/spec/{MOC_SLUG}")
        assert len(findings) == 1, (label, findings)
        assert findings[0][0] == expected_line, (label, findings, expected_line)

        p_bad = _write_spec(tmp_path, f"docs/tdq/spec/2026-12-01-1546-{label}.md", text)
        proc = _run_py_lint(p_bad)
        assert proc.returncode == 1, (label, proc.stdout)
        assert f":{expected_line}: [R19]" in proc.stdout, (label, proc.stdout)


def test_r19_escape_hatches_and_wrong_code(tmp_path: Path) -> None:
    """`allow R19` and `spec-skip-r19` suppress R19 cleanly; wrong codes do not."""
    broken = _spec_text(sec_1b=None, sec_7=_default_7("- Should we support X?"))

    # 1) File-level allow R19 before heading
    waived_top = f"<!-- doc-lint: allow R19 -->\n{broken}"
    assert doc_lint.r19_loi(waived_top, f"docs/tdq/spec/{MOC_SLUG}") == []
    p_top = _write_spec(tmp_path, f"docs/tdq/spec/2026-12-01-1546-waive-top.md", waived_top)
    assert _run_py_lint(p_top).returncode == 0

    # 2) File-level spec-skip-r19
    waived_skip = f"<!-- spec-skip-r19 -->\n{broken}"
    assert doc_lint.r19_loi(waived_skip, f"docs/tdq/spec/{MOC_SLUG}") == []
    p_skip = _write_spec(tmp_path, f"docs/tdq/spec/2026-12-01-1546-waive-skip.md", waived_skip)
    assert _run_py_lint(p_skip).returncode == 0

    # 3) Line-above allow R19 for §7 bullet
    waived_line = _spec_text(
        sec_1b=_default_1b(),
        sec_7=_default_7("<!-- doc-lint: allow R19 -->\n- Should we support X?"),
    )
    assert doc_lint.r19_loi(waived_line, f"docs/tdq/spec/{MOC_SLUG}") == []
    p_line = _write_spec(tmp_path, f"docs/tdq/spec/2026-12-01-1546-waive-line.md", waived_line)
    assert _run_py_lint(p_line).returncode == 0

    # 4) Wrong rule code does NOT suppress R19
    wrong_code = _spec_text(
        sec_1b=_default_1b(),
        sec_7=_default_7("<!-- doc-lint: allow R18 -->\n- Should we support X?"),
    )
    assert len(doc_lint.r19_loi(wrong_code, f"docs/tdq/spec/{MOC_SLUG}")) == 1


def test_r19_log_respects_tdq_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """rule_r19 emits one ISO-8601 stderr line with TDQ_LOG=1 and 0 lines with TDQ_LOG=0."""
    spec_file = _write_spec(
        tmp_path,
        f"docs/tdq/spec/{MOC_SLUG}",
        _spec_text(sec_1b=_default_1b(), sec_7=_default_7()),
    )
    monkeypatch.setenv("TDQ_LOG", "1")
    proc_on = _run_py_lint(spec_file, tdq_log="1")
    assert proc_on.returncode == 0
    assert proc_on.stdout == ""
    assert re.search(
        r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\]\s+doc_lint:\s+R19\s+"
        + re.escape(MOC_SLUG)
        + r"\s+(?:->|\u2192)\s+0 finding\(s\)",
        proc_on.stderr,
    ), proc_on.stderr

    proc_off = _run_py_lint(spec_file, tdq_log="0")
    assert proc_off.returncode == 0
    assert proc_off.stdout == ""
    assert proc_off.stderr == ""


def test_plugin_tdq_bench_runs_standalone_in_tmp_path(tmp_path: Path) -> None:
    """Bundled plugins/tdq-workflow-agy/scripts/tdq_bench.py runs standalone from tmp_path."""
    assert PLUGIN_BENCH.is_file()
    for sibling in ("tdq_ten_lenh.py", "tdq_state.py", "tdq_team.py"):
        assert (PLUGIN_SCRIPTS / sibling).is_file(), sibling

    # --help standalone from an empty tmp_path (no scripts/ dir at cwd)
    proc_help = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(PLUGIN_BENCH), "--help"],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        env=dict(os.environ, TDQ_LOG="0"),
        check=False,
    )
    assert proc_help.returncode == 0, proc_help.stderr
    for cmd in ("gen-plan", "calibrate", "simulate", "scan"):
        assert cmd in proc_help.stdout

    # Real measurement JSON in isolated tmp_path -> run both `mo-phong` and `simulate`
    meas_path = tmp_path / "measured.json"
    meas_data = {
        "slug": "standalone",
        "ngay": "2026-12-01",
        "hang_so": {
            key: {"giay": val, "so_mau": 3, "do_tan": 0.0, "nguon": "stub", "mau": [val] * 3}
            for key, val in (
                ("t_task", 100.0),
                ("t_tick", 10.0),
                ("t_phat", 20.0),
                ("t_kiem", 5.0),
                ("t_hop", 5.0),
                ("t_don", 15.0),
            )
        },
    }
    meas_path.write_text(json.dumps(meas_data), encoding="utf-8")

    # TDQ_LOG=0 -> 0 bytes stderr on `mo-phong`
    proc_muted = subprocess.run(
        [
            sys.executable, "-B", "-X", "utf8", str(PLUGIN_BENCH),
            "mo-phong", "--thuc-do", str(meas_path), "--task", "4", "--chong", "0.5",
        ],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        env=dict(os.environ, TDQ_LOG="0"),
        check=False,
    )
    assert proc_muted.returncode == 0, proc_muted.stderr
    assert proc_muted.stderr == ""
    assert "| Metric | main | team |" in proc_muted.stdout
    assert "Winner:" in proc_muted.stdout

    # TDQ_LOG=1 -> ISO-8601 stderr on `simulate`
    proc_logged = subprocess.run(
        [
            sys.executable, "-B", "-X", "utf8", str(PLUGIN_BENCH),
            "simulate", "--thuc-do", str(meas_path), "--task", "4", "--chong", "0.5",
        ],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        env=dict(os.environ, TDQ_LOG="1"),
        check=False,
    )
    assert proc_logged.returncode == 0, proc_logged.stderr
    assert re.search(r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\]", proc_logged.stderr), proc_logged.stderr
    assert "| Metric | main | team |" in proc_logged.stdout


def test_r19_inline_backtick_waiver_zero_space_and_en_statuses(tmp_path: Path) -> None:
    """Backticked waivers never self-waive; zero-space skip and EN YES/SKIP work cleanly."""
    broken = _spec_text(sec_1b=None, sec_7=_default_7("- Still unresolved?"))
    backticked = broken.replace(
        "- Kiểm tra rõ hai mục bắt buộc trong tài liệu đặc tả mới.",
        "- Examples `<!-- spec-skip-r19 -->` and `` `<!-- doc-lint: allow R19 -->` `` stay inert.",
    )
    findings = doc_lint.r19_loi(backticked, f"docs/tdq/spec/{MOC_SLUG}")
    assert len(findings) == 2, findings

    zero_space = f"<!--spec-skip-r19-->\n{broken}"
    assert doc_lint.r19_loi(zero_space, f"docs/tdq/spec/{MOC_SLUG}") == []

    en_spec = _spec_text(
        sec_1b=_default_1b(
            "| Research | YES | Checked codebase |",
            "| Interview | SKIP | User locked scope upfront |",
        ),
        sec_7=_default_7("No open questions."),
    )
    assert doc_lint.r19_loi(en_spec, f"docs/tdq/spec/{MOC_SLUG}") == []
    p_en = _write_spec(tmp_path, f"docs/tdq/spec/{MOC_SLUG}", en_spec)
    assert _run_py_lint(p_en).returncode == 0
