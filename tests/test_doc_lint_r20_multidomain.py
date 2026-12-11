"""Red->Green TDD and Rust<->Python parity tests for R20-1..6, 1-1 §1c traceability, and multi-domain lint fixes."""

from __future__ import annotations

import os
import platform
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_SCRIPTS = ROOT / "plugins" / "tdq-workflow-agy" / "scripts"
PY_DOC_LINT = PLUGIN_SCRIPTS / "doc_lint.py"
PY_PLAN = PLUGIN_SCRIPTS / "tdq_plan_scaffold.py"
RULE_CODE_RE = re.compile(r"\[(R\d+)\]")

if str(PLUGIN_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(PLUGIN_SCRIPTS))
import doc_lint  # noqa: E402


def _exe_names() -> tuple[str, ...]:
    if sys.platform == "win32":
        return ("tdq-dispatch.exe",)
    arch = platform.machine().lower()
    if sys.platform == "darwin":
        arch_name = "tdq-dispatch-darwin-arm64" if arch in ("arm64", "aarch64") else "tdq-dispatch-darwin-x64"
        return (arch_name, "tdq-dispatch")
    if arch in ("x86_64", "amd64", "x64"):
        return ("tdq-dispatch-linux-x86_64", "tdq-dispatch")
    return ("tdq-dispatch",)


def _resolve_rust_bin() -> Path | None:
    env_bin = os.environ.get("TDQ_RUST_BIN", "").strip()
    if env_bin and Path(env_bin).is_file():
        return Path(env_bin).resolve()
    if os.environ.get("TDQ_RUST_CLI", "").strip() == "0":
        return None
    candidates: list[Path] = []
    cargo_target = os.environ.get("CARGO_TARGET_DIR", "").strip()
    if cargo_target:
        for name in _exe_names():
            candidates.append(Path(cargo_target) / "release" / name)
    for name in _exe_names():
        candidates.append(ROOT / "hooks" / "rust" / "tdq-dispatch" / "target" / "release" / name)
    for name in _exe_names():
        candidates.append(ROOT / "plugins" / "tdq-workflow-agy" / "bin" / name)
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def _run_py_script(script: Path, args: list[str], cwd: Path, tdq_log: str = "0") -> subprocess.CompletedProcess[str]:
    env = dict(os.environ, TDQ_LOG=tdq_log, TDQ_RUST_CLI="0")
    return subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(script), *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )


def _run_rust_tdq(subcmd: str, args: list[str], cwd: Path, tdq_log: str = "0") -> subprocess.CompletedProcess[str] | None:
    rust_bin = _resolve_rust_bin()
    if rust_bin is None:
        return None
    env = dict(os.environ, TDQ_LOG=tdq_log, TDQ_RUST_CLI="1")
    env.setdefault("TDQ_PLUGIN_ROOT", str(ROOT / "plugins" / "tdq-workflow-agy"))
    return subprocess.run(
        [str(rust_bin), "tdq", subcmd, *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )


def _assert_lint_parity(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    py_proc = _run_py_script(PY_DOC_LINT, args, cwd)
    assert py_proc.stderr == ""
    rs_proc = _run_rust_tdq("lint", args, cwd)
    if rs_proc is not None:
        assert rs_proc.stderr == ""
        assert rs_proc.returncode == py_proc.returncode, (args, rs_proc.stdout, py_proc.stdout)
        assert rs_proc.stdout.splitlines() == py_proc.stdout.splitlines(), (args, rs_proc.stdout, py_proc.stdout)
    return py_proc


def _assert_plan_parity(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    py_proc = _run_py_script(PY_PLAN, args, cwd)
    assert py_proc.stderr == "" or py_proc.returncode != 0
    rs_proc = _run_rust_tdq("plan", args, cwd)
    if rs_proc is not None:
        assert rs_proc.returncode == py_proc.returncode, (args, rs_proc.stderr, py_proc.stderr)
        assert rs_proc.stdout == py_proc.stdout, (args, rs_proc.stdout, py_proc.stdout)
        if py_proc.returncode == 0:
            assert rs_proc.stderr == ""
        else:
            assert rs_proc.stderr == py_proc.stderr, (args, rs_proc.stderr, py_proc.stderr)
    return py_proc


def _write(base: Path, rel: str, text: str) -> Path:
    target = base / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8", newline="\n")
    return target


def _spec_tail(sec_2b_head: str, sec_2b_body: str, sec_6_head: str, sec_6_rows: str) -> list[str]:
    return [
        "", sec_2b_head, "", sec_2b_body,
        "", "## 2c. Lu\u1ed3ng ho\u1ea1t \u0111\u1ed9ng", "",
        "T\u00e0i li\u1ec7u t\u00e1ch b\u1ea1ch ph\u1ea7n t\u1ed5ng quan v\u00e0 chi ti\u1ebft k\u1ef9 thu\u1eadt.",
        "", "## 3b. N\u0103ng l\u1ef1c & c\u00f4ng c\u1ee5", "",
        "| Skill | Ngu\u1ed3n | Ph\u00e1n quy\u1ebft | D\u00f9ng \u1edf \u0111\u00e2u / L\u00fd do lo\u1ea1i |", "|---|---|---|---|",
        "| `tdq-deep` | plugin | D\u00d9NG | Orchestrate tasks |",
        "", "## 3d. Mental Model", "", "- R\u00e0 ch\u00e9o tr\u01b0\u1edbc khi ch\u1ed1t.",
        "", "## 6. QC & Definition of Done", "",
        sec_6_head, "|---" * (sec_6_head.count("|") - 1) + "|", sec_6_rows,
        "", "## 7. C\u00e2u h\u1ecfi c\u00f2n m\u1edf", "", "Kh\u00f4ng c\u00f3.",
    ]


def _spec_doc(
    *,
    header: str = "Ng\u00e0y: 2026-12-12 \u00b7 B\u1ea3n: 1.0 \u00b7 Lane: full\nWork kind: build",
    callout: str = "> **T\u00f3m t\u1eaft d\u1ec5 hi\u1ec3u:** B\u1ea3n n\u00e0y m\u00f4 t\u1ea3 ki\u1ebfn tr\u00fac r\u00f5 r\u00e0ng cho quy tr\u00ecnh m\u1edbi v\u1edbi c\u00e1c b\u01b0\u1edbc ki\u1ec3m \u0111\u1ecbnh \u0111\u1ea7y \u0111\u1ee7.",
    sec_1: str = "- B\u1ea3o v\u1ec7 \u0111\u1ed9 tin c\u1eady c\u1ee7a h\u1ec7 th\u1ed1ng.",
    sec_1b: str = "| Research | C\u00d3 | Checked existing repo |\n| Interview | B\u1ece | Scope confirmed upfront |",
    sec_1c: str | None = None,
    sec_2b_head: str = "## 2b. Ranh gi\u1edbi module",
    sec_2b_body: str = "| Module | V\u00f9ng file | Ph\u1ee5 thu\u1ed9c | \u0110\u1ea7u ra |\n|---|---|---|---|\n| core | `src/core.py` | none | 1 |",
    sec_6_head: str = "| # | H\u1ea1ng m\u1ee5c | \u0110i\u1ec1u ki\u1ec7n PASS | \u0110o tr\u01b0\u1edbc | D\u1ef1 ph\u00f2ng n\u1ebfu tr\u01b0\u1ee3t |",
    sec_6_rows: str = "| Q1 | Tests | 0 failures | 0 | fix |",
) -> str:
    parts = [
        "# SPEC \u2014 Multi-Domain Fixture", "", header,
        "Soul: ch\u1ea5t l\u01b0\u1ee3ng > runtime > context cost \u00b7 lu\u1eadt g\u1ed1c: skills/tdq-deep/references/soul.md",
        "", callout, "", "## 1. M\u1ee5c ti\u00eau & ph\u1ea1m vi", "", sec_1,
        "", "## 1b. L\u1ed9 tr\u00ecnh", "", "| B\u01b0\u1edbc | Ch\u1ea1y? | V\u00ec sao |", "|---|---|---|", sec_1b,
    ]
    if sec_1c is not None:
        parts.extend(["", sec_1c])
    parts.extend(_spec_tail(sec_2b_head, sec_2b_body, sec_6_head, sec_6_rows))
    return "\n".join(parts) + "\n"


def _sec_1c(archetype: str, rows: list[str]) -> str:
    head = [
        "## 1c. MVP Completeness",
        f"Archetype: {archetype}",
        "",
        "| ID | Slice | Status | Reason / Criteria | Ref \u00a72 |",
        "|---|---|---|---|---|",
    ]
    return "\n".join(head + rows)


def _plan_doc(tasks_block: str, spec_rel: str = "../spec/2026-12-12-0000-demo.md") -> str:
    return "\n".join([
        "# PLAN \u2014 Traceability",
        "",
        f"Ng\u00e0y: 2026-12-12 \u00b7 Spec: {spec_rel} \u00b7 Lane: full",
        "Soul: ch\u1ea5t l\u01b0\u1ee3ng > runtime > context cost \u00b7 lu\u1eadt g\u1ed1c: skills/tdq-deep/references/soul.md",
        "",
        "> **T\u00f3m t\u1eaft d\u1ec5 hi\u1ec3u:** K\u1ebf ho\u1ea1ch tri\u1ec3n khai chi ti\u1ebft v\u1edbi \u0111\u1ed1i chi\u1ebfu \u0111\u1ea7y \u0111\u1ee7 t\u1eeb b\u1ea3ng \u0111\u1eb7c t\u1ea3.",
        "",
        "## Ph\u00e2n b\u1ed5 Model & Effort",
        "",
        "| Pha | Vai tr\u00f2 | Model | Effort |",
        "|---|---|---|---|",
        "| implement | tdq-implementer | inherit | high |",
        "| qc | tdq-qc-tester | inherit | high |",
        "| report | Leader | inherit | high |",
        "",
        "## C\u1ee5m song song",
        "",
        "M\u1ed9t c\u1ee5m v\u00ec ch\u1ec9 ch\u1ea1m m\u1ed9t module.",
        "",
        "## Ownership Map",
        "",
        "| Contract | Owner | Consumers |",
        "|---|---|---|",
        "| `run` | `T1.1` | - |",
        "",
        "## Thi\u1ebft k\u1ebf Tr\u01b0\u1edbc vs Sau",
        "",
        "B\u1ea3n m\u1edbi \u0111\u1ed1i chi\u1ebfu \u0111\u1ea7y \u0111\u1ee7 t\u1eebng m\u1ee5c.",
        "",
        "## P1 \u2014 Core",
        "",
        tasks_block,
        "",
        "## Definition of Done",
        "",
        "- [ ] Q1 PASS.",
        "",
    ])


def _task_block(tid: str, req_line: str, file_path: str = "src/core.py") -> str:
    return "\n".join([
        f"- [ ] **{tid}** (e10m) Implement {tid} \u2014 Test: `pytest -q`",
        f"  - {req_line}",
        f"  - Ch\u1ea1m: `{file_path}`",
        "  - C\u1ea7n: None",
        "  - Giao ti\u1ebfp: Consumes: `None` | Produces: `run() -> int`",
        f"  - Neo & C\u00f4ng c\u1ee5: `Edit` `{file_path}` at `run()` (`L1-2`)",
        "  - Tr\u01b0\u1edbc \u2192 Sau: old -> new",
        "  - Ti\u00eau ch\u00ed ch\u1ea5p nh\u1eadn (EARS): KHI run, H\u1ec6 TH\u1ed0NG PH\u1ea2I pass",
        "  - Logic c\u1ed1t l\u00f5i:",
        "    1. Return 1.",
        "  - Ca g\u00f3c hi\u1ec3m & Assert:",
        "    - Ti\u00eau ch\u00ed: `assert run() == 1`",
        "  - D\u00f9ng: `tdq-deep`",
        "    - \u0110\u1ec3: Orchestrate task",
        f"    - Ra: `{file_path}`",
        "    - Ki\u1ec3m: `pytest -q`",
        "    - Kh\u00f4ng d\u00f9ng cho: unrelated",
    ])


def test_r16_line_ref_and_metadata_dots_parity(tmp_path: Path) -> None:
    """R16 ignores CVSS/CWE/N/ratios, catches file.ext:line, and allows <=5 dots on header metadata."""
    header_5 = "Domain: security \u00b7 Persona: AppSec \u00b7 Secondary lenses: data-analytics \u00b7 Work kind: investigate \u00b7 Lane: full \u00b7 Ng\u00e0y: 2026-12-12"
    callout_ok = "> **T\u00f3m t\u1eaft d\u1ec5 hi\u1ec3u:** B\u1ea3o m\u1eadt ph\u00e1t hi\u1ec7n l\u1ed7i CVSS:9.8 v\u00e0 CWE:89 tr\u00ean m\u1eabu N:5000 v\u1edbi t\u1ec9 l\u1ec7 1:10 r\u00f5 r\u00e0ng."
    ok_rep = _write(
        tmp_path,
        "docs/tdq/reports/2026-12-12-0000-r16-ok.md",
        f"# B\u00c1O C\u00c1O \u2014 Security\n\n{header_5}\n\n{callout_ok}\n\n## 3. \u0110\u00e3 test g\u00ec\n\n- Done.\n",
    )
    assert _assert_lint_parity([str(ok_rep)], tmp_path).returncode == 0

    bad_line = _write(
        tmp_path,
        "docs/tdq/reports/2026-12-12-0000-r16-line.md",
        "# B\u00c1O C\u00c1O \u2014 Line\n\n> **T\u00f3m t\u1eaft d\u1ec5 hi\u1ec3u:** L\u1ed7i n\u1eb1m t\u1ea1i auth.rs:42 c\u1ea7n s\u1eeda ngay tr\u01b0\u1edbc khi ph\u00e1t h\u00e0nh.\n\n## 3. \u0110\u00e3 test g\u00ec\n\n- Done.\n",
    )
    p_line = _assert_lint_parity([str(bad_line)], tmp_path)
    assert p_line.returncode == 1 and "[R16]" in p_line.stdout

    bad_dots = _write(
        tmp_path,
        "docs/tdq/reports/2026-12-12-0000-r16-dots.md",
        "# B\u00c1O C\u00c1O \u2014 Dots\n\nDomain: a \u00b7 b \u00b7 c \u00b7 d \u00b7 e \u00b7 f \u00b7 g\n\n> **T\u00f3m t\u1eaft d\u1ec5 hi\u1ec3u:** B\u00e1o c\u00e1o ng\u1eafn g\u1ecdn r\u00f5 r\u00e0ng.\n\n## 3. \u0110\u00e3 test g\u00ec\n\n- Done.\n",
    )
    p_dots = _assert_lint_parity([str(bad_dots)], tmp_path)
    assert p_dots.returncode == 1 and "[R16]" in p_dots.stdout


def test_r18_meta_stop_markers_and_stat_calls_parity(tmp_path: Path) -> None:
    """R18 recognizes new metadata, non-code Zone-2 stop markers, and unbackticked statistical labels."""
    quant_rep = _write(
        tmp_path,
        "docs/tdq/reports/2026-12-12-0000-r18-quant.md",
        textwrap.dedent("""\
            # B\u00c1O C\u00c1O \u2014 Quant

            Domain: finance-quant \u00b7 Persona: Quant Lead \u00b7 Work kind: investigate
            Secondary lenses: data-analytics
            Dataset: crypto_1h.parquet
            Confidence: High

            > **T\u00f3m t\u1eaft d\u1ec5 hi\u1ec3u:** Chi\u1ebfn l\u01b0\u1ee3c \u0111\u1ea1t sharpe_ratio(1.85) v\u00e0 p_value(0.02) r\u1ea5t \u1ed5n \u0111\u1ecbnh.

            - K\u1ebft qu\u1ea3 \u0111\u1ea1t p_adj(0.03), sortino_ratio(2.4), max_drawdown(-8.2%), cagr(0.24), var_95(-1.9%), ci_95(1.1, 2.4).

            **Ph\u01b0\u01a1ng ph\u00e1p ki\u1ec3m ch\u1ee9ng:**

            - Ch\u1ea1y `scripts/backtest.py` v\u1edbi `--strict` v\u00e0 `compute_alpha()`.
        """),
    )
    assert _assert_lint_parity([str(quant_rep)], tmp_path).returncode == 0

    for marker in ("## Verification Method", "**K\u1ebft qu\u1ea3 ki\u1ec3m ch\u1ee9ng:**", "## Detailed Findings"):
        p_m = _write(
            tmp_path,
            f"docs/tdq/reports/2026-12-12-0000-stop-{abs(hash(marker)) % 10000}.md",
            f"# REPORT\n\nDomain: data-analytics\n\n> **Plain summary:** Verified 50000 rows cleanly.\n\n{marker}\n\n- Ran `scripts/analyze.py` with `--check` and `helper_fn()`.\n",
        )
        assert _assert_lint_parity([str(p_m)], tmp_path).returncode == 0

    bad_bt = _write(
        tmp_path,
        "docs/tdq/reports/2026-12-12-0000-r18-bt.md",
        "# REPORT\n\nDomain: data-analytics\n\n> **Plain summary:** Checked `p_value(0.03)` across 1000 rows.\n\n## Verification Result\n\n- Done.\n",
    )
    assert _assert_lint_parity([str(bad_bt)], tmp_path).returncode == 1

    bad_code = _write(
        tmp_path,
        "docs/tdq/reports/2026-12-12-0000-r18-code.md",
        "# REPORT\n\nDomain: code-build\nWork kind: build\n\n> **Plain summary:** Build checked p_value(0.03) on 100 rows.\n\n## 3. What Was Tested\n\n- Done.\n",
    )
    assert _assert_lint_parity([str(bad_code)], tmp_path).returncode == 1


def test_r10_r14_r19_multidomain_and_cli_domains_flags_parity(tmp_path: Path) -> None:
    """R10/R14/R19 handle non-software domains and `tdq domains` allows --persona/--cwd/--role."""
    data_spec = _write(
        tmp_path,
        "docs/tdq/spec/2026-12-11-1000-data.md",
        _spec_doc(
            header="Ng\u00e0y: 2026-12-11 \u00b7 Domain: data-analytics \u00b7 Lane: full\nWork kind: build",
            sec_1b="| Source Triangulation | C\u00d3 | Checked 2 warehouse tables |\n| Dataset Audit | C\u00d3 | Profiled 50k rows |",
            sec_2b_head="## 2b. Pipeline & Dataset",
            sec_2b_body="| Stage | Dataset | Grain | Output |\n|---|---|---|---|",
            sec_6_head="| # | Check | Pass condition |\n|---|---|---|",
            sec_6_rows="| Q1 | Significance | p < 0.05 and p <= 0.01 |\n| Q2 | Contrast | >= 4.5:1 and 3.0:1 |",
        ),
    )
    assert _assert_lint_parity([str(data_spec)], tmp_path).returncode == 0

    code_bad_2b = _write(
        tmp_path,
        "docs/tdq/spec/2026-12-11-1000-code-bad.md",
        _spec_doc(
            header="Ng\u00e0y: 2026-12-11 \u00b7 Domain: code-build \u00b7 Lane: full\nWork kind: build",
            sec_2b_head="## 2b. Pipeline",
            sec_6_head="| # | Check | Pass condition |\n|---|---|---|",
            sec_6_rows="| Q1 | Significance | p < 0.05 |",
        ),
    )
    p_bad = _assert_lint_parity([str(code_bad_2b)], tmp_path)
    assert p_bad.returncode == 1
    assert "[R10]" in p_bad.stdout and "[R14]" in p_bad.stdout

    sec_inv = _write(
        tmp_path,
        "docs/tdq/spec/2026-12-12-0000-sec-inv.md",
        _spec_doc(
            header="Ng\u00e0y: 2026-12-12 \u00b7 Domain: security \u00b7 Lane: full\nWork kind: investigate",
            sec_1b="| Research | C\u00d3 | Reviewed auth flow |\n| Threat Scope | C\u00d3 | STRIDE trust boundary mapped |\n| Baseline Run | B\u1ece | Static audit only |",
        ),
    )
    assert _assert_lint_parity([str(sec_inv)], tmp_path).returncode == 0

    _write(tmp_path, "scripts/tdq_domains.py", "import argparse\nap = argparse.ArgumentParser()\nap.add_argument('--prompt')\n")
    bug = _write(
        tmp_path,
        "docs/tdq/bugs/BUG.md",
        "# Bugs\n\n- Ok: `tdq domains route --prompt \"audit\" --persona security --cwd . --role auditor --json`\n",
    )
    assert _assert_lint_parity([str(bug)], tmp_path).returncode == 0


def test_r20_watermark_opt_in_and_non_software_exemptions(tmp_path: Path) -> None:
    """R20_JARVIS_MOC == 2026-12-12; pre-watermark specs stay exempt unless opting into §1c."""
    assert doc_lint.R20_JARVIS_MOC == "2026-12-12"

    pre_spec = _write(tmp_path, "docs/tdq/spec/2026-12-11-0127-tdq-jarvis-v25-build.md", _spec_doc(header="Ng\u00e0y: 2026-12-11 \u00b7 Lane: full\nWork kind: build"))
    assert _assert_lint_parity([str(pre_spec)], tmp_path).returncode == 0

    opt_in_bad = _write(
        tmp_path,
        "docs/tdq/spec/2026-12-11-0127-optin.md",
        _spec_doc(header="Ng\u00e0y: 2026-12-11 \u00b7 Lane: full\nWork kind: build", sec_1c=_sec_1c("A1", ["| M1 | Core | N/A | unused feature | \u00a72 |"])),
    )
    p_opt = _assert_lint_parity([str(opt_in_bad)], tmp_path)
    assert p_opt.returncode == 1 and "[R20]" in p_opt.stdout

    missing_1c = _write(tmp_path, "docs/tdq/spec/2026-12-12-0000-no1c.md", _spec_doc())
    p_miss = _assert_lint_parity([str(missing_1c)], tmp_path)
    assert p_miss.returncode == 1 and "[R20]" in p_miss.stdout

    inv_post = _write(tmp_path, "docs/tdq/spec/2026-12-12-0000-inv.md", _spec_doc(header="Ng\u00e0y: 2026-12-12 \u00b7 Lane: full\nWork kind: investigate"))
    assert _assert_lint_parity([str(inv_post)], tmp_path).returncode == 0

    non_sw = _write(
        tmp_path,
        "docs/tdq/spec/2026-12-12-0000-quant-build.md",
        _spec_doc(
            header="Ng\u00e0y: 2026-12-12 \u00b7 Domain: finance-quant \u00b7 Lane: full\nWork kind: build",
            sec_1b="| Research | C\u00d3 | Checked market data |\n| Dataset Audit | C\u00d3 | Checked bars |",
            sec_2b_head="## 2b. Strategy",
        ),
    )
    assert _assert_lint_parity([str(non_sw)], tmp_path).returncode == 0


def test_r20_archetypes_anti_gaming_and_safety_dimensions(tmp_path: Path) -> None:
    """R20-1..6 enforces Archetype safety without forcing CRUDL on A2/A3/A4, and blocks A5 spoofing."""
    a2_ok = _write(
        tmp_path,
        "docs/tdq/spec/2026-12-12-0000-a2-ok.md",
        _spec_doc(
            header="Ng\u00e0y: 2026-12-12 \u00b7 Domain: hardware-iot \u00b7 Lane: full\nWork kind: build",
            sec_1c=_sec_1c("A2 realtime-control", [
                "| M1 | Control lease | INCLUDED | Single operator lease | \u00a72#1 |",
                "| M2 | Watchdog 200ms & E-Stop safe-zero | C\u00d3 | Latches velocity=0 on heartbeat loss | \u00a72#2 |",
                "| M3 | Telemetry HUD | DEFERRED | Backlog P2 telemetry chart | P2 |",
            ]),
        ),
    )
    assert _assert_lint_parity([str(a2_ok)], tmp_path).returncode == 0

    a2_no_safety = _write(
        tmp_path,
        "docs/tdq/spec/2026-12-12-0000-a2-bad.md",
        _spec_doc(
            header="Ng\u00e0y: 2026-12-12 \u00b7 Domain: hardware-iot \u00b7 Lane: full\nWork kind: build",
            sec_1c=_sec_1c("A2", [
                "| M1 | Telemetry stream | INCLUDED | Stream sensor values | \u00a72#1 |",
                "| M2 | Video preview | INCLUDED | Display robot feed | \u00a72#2 |",
                "| M3 | Watchdog E-Stop | DEFERRED | P2 later | P2 |",
            ]),
        ),
    )
    assert _assert_lint_parity([str(a2_no_safety)], tmp_path).returncode == 1


def test_r20_a3_a4_non_crudl_safety_dimensions(tmp_path: Path) -> None:
    """R20-6 accepts A3 pipeline eval/budget and A4 webhook/auth without forcing CRUDL."""
    a3_ok = _write(
        tmp_path,
        "docs/tdq/spec/2026-12-12-0000-a3-ok.md",
        _spec_doc(
            header="Ng\u00e0y: 2026-12-12 \u00b7 Domain: ai-ml \u00b7 Lane: full\nWork kind: build",
            sec_1c=_sec_1c("A3", [
                "| M1 | RAG indexing | INCLUDED | Core ingestion CLI | \u00a72#1 |",
                "| M2 | Eval & cost budget | INCLUDED | 20 cases and token cap | \u00a72#2 |",
                "| M3 | Idempotency retry | DEFERRED | P2 queue | P2 |",
            ]),
        ),
    )
    assert _assert_lint_parity([str(a3_ok)], tmp_path).returncode == 0

    a4_ok = _write(
        tmp_path,
        "docs/tdq/spec/2026-12-12-0000-a4-ok.md",
        _spec_doc(
            sec_1c=_sec_1c("A4", [
                "| M1 | Checkout flow | INCLUDED | Core Stripe session | \u00a72#1 |",
                "| M2 | Signed webhook & idempotency | INCLUDED | Prevent double charge | \u00a72#2 |",
                "| M3 | Invoice PDF | N/A | Handled externally by provider portal | \u2014 |",
            ]),
        ),
    )
    assert _assert_lint_parity([str(a4_ok)], tmp_path).returncode == 0


def test_r20_na_cap_and_minimum_row_floor(tmp_path: Path) -> None:
    """R20-2/3/4 rejects >40% N/A on A1..A4 and <3 rows on A1..A4."""
    high_na = _write(
        tmp_path,
        "docs/tdq/spec/2026-12-12-0000-high-na.md",
        _spec_doc(
            sec_1c=_sec_1c("A1", [
                "| M1 | List & delete recovery | INCLUDED | Core management | \u00a72#1 |",
                "| M2 | Export | N/A | Out of scope for v1 | \u2014 |",
                "| M3 | Audit | N/A | Internal admin only | \u2014 |",
                "| M4 | Quota | N/A | Unlimited local store | \u2014 |",
            ]),
        ),
    )
    assert _assert_lint_parity([str(high_na)], tmp_path).returncode == 1

    too_few = _write(
        tmp_path,
        "docs/tdq/spec/2026-12-12-0000-few.md",
        _spec_doc(
            sec_1c=_sec_1c("A1", [
                "| M1 | List & delete | INCLUDED | Core CRUDL | \u00a72#1 |",
                "| M2 | Export | DEFERRED | P2 later | P2 |",
            ]),
        ),
    )
    assert _assert_lint_parity([str(too_few)], tmp_path).returncode == 1


def test_r20_a5_anti_spoofing_and_all_na_rejection(tmp_path: Path) -> None:
    """R20-5 blocks spoofed A5 unless waived via r20-allow-a5, and rejects 100% N/A on A5."""
    a5_clean = _write(
        tmp_path,
        "docs/tdq/spec/2026-12-12-0000-a5-clean.md",
        _spec_doc(
            sec_1="- Internal parser cleanup with no external contract change.",
            sec_1c=_sec_1c("A5", ["| M1 | Helper cleanup | INCLUDED | Clean helper | \u00a72#1 |"]),
        ),
    )
    assert _assert_lint_parity([str(a5_clean)], tmp_path).returncode == 0

    a5_spoof = _write(
        tmp_path,
        "docs/tdq/spec/2026-12-12-0000-a5-spoof.md",
        _spec_doc(
            sec_1="- Build React dashboard modal and /api/checkout Stripe payment webhook.",
            sec_1c=_sec_1c("A5", ["| M1 | Helper cleanup | INCLUDED | Clean helper | \u00a72#1 |"]),
        ),
    )
    p_spoof = _assert_lint_parity([str(a5_spoof)], tmp_path)
    assert p_spoof.returncode == 1 and "[R20]" in p_spoof.stdout

    a5_allowed = _write(
        tmp_path,
        "docs/tdq/spec/2026-12-12-0000-a5-ok.md",
        "<!-- r20-allow-a5: internal helper refactor only; mentions React and /api/ in context -->\n"
        + _spec_doc(
            sec_1="- Refactor internal helper used by React dashboard and /api/checkout.",
            sec_1c=_sec_1c("A5", ["| M1 | Helper cleanup | INCLUDED | Clean helper | \u00a72#1 |"]),
        ),
    )
    assert _assert_lint_parity([str(a5_allowed)], tmp_path).returncode == 0

    a5_all_na = _write(
        tmp_path,
        "docs/tdq/spec/2026-12-12-0000-a5-na.md",
        _spec_doc(
            sec_1="- Internal helper cleanup.",
            sec_1c=_sec_1c("A5", ["| M1 | Helper cleanup | N/A | Internal cleanup only | \u2014 |"]),
        ),
    )
    assert _assert_lint_parity([str(a5_all_na)], tmp_path).returncode == 1


def test_r20_traceability_pair_check_all_and_emit_cards_parity(tmp_path: Path) -> None:
    """1-1 §1c#M<k> traceability across doc_lint --pair, plan --check-all, and --emit-cards."""
    _write(tmp_path, "src/core.py", "def run() -> int:\n    return 1\n")
    _write(tmp_path, "docs/tdq/state.json", '{"doc_lang": "en"}\n')
    spec = _write(
        tmp_path,
        "docs/tdq/spec/2026-12-12-0000-demo.md",
        _spec_doc(
            sec_1c=_sec_1c("A1", [
                "| M1 | Core manage flow | INCLUDED | Create and manage items | \u00a72#1 |",
                "| M2 | Delete & recovery | C\u00d3 | Cascade delete and restore | \u00a72#2 |",
                "| M3 | Team sharing | DEFERRED | Backlog P2 feature | P2 |",
            ]),
        ) + "\n## 3c. Core\n- `src/core.py`: `run() -> int`\n",
    )

    good_plan = _write(
        tmp_path,
        "docs/tdq/plan/2026-12-12-0000-good.md",
        _plan_doc(_task_block("T1.1", "Req: `\u00a71c#M1` \u00b7 Out of scope: `GI\u1eee NGUY\u00caN` others") + "\n" + _task_block("T1.2", "Req: `M2` \u00b7 Ngo\u00e0i ph\u1ea1m vi: `GI\u1eee NGUY\u00caN` others")),
    )
    assert _assert_lint_parity(["--pair", str(spec), str(good_plan)], tmp_path).returncode == 0
    assert _assert_plan_parity(["--check-all", str(good_plan), "--from-spec", str(spec), "--root", str(tmp_path)], tmp_path).returncode == 0

    unmapped_plan = _write(
        tmp_path,
        "docs/tdq/plan/2026-12-12-0000-unmapped.md",
        _plan_doc(_task_block("T1.1", "Req: `\u00a71c#M1` \u00b7 Ngo\u00e0i ph\u1ea1m vi: `GI\u1eee NGUY\u00caN` M2")),
    )
    p_unmap = _assert_lint_parity(["--pair", str(spec), str(unmapped_plan)], tmp_path)
    assert p_unmap.returncode == 1 and "[R20]" in p_unmap.stdout and "M2" in p_unmap.stdout
    p_chk = _assert_plan_parity(["--check-all", str(unmapped_plan), "--from-spec", str(spec), "--root", str(tmp_path)], tmp_path)
    assert p_chk.returncode == 1 and "[R20]" in p_chk.stderr and "M2" in p_chk.stderr

    creep_plan = _write(
        tmp_path,
        "docs/tdq/plan/2026-12-12-0000-creep.md",
        _plan_doc(_task_block("T1.1", "Req: `\u00a71c#M1`, `\u00a71c#M2`, `\u00a71c#M3` \u00b7 Ngo\u00e0i ph\u1ea1m vi: `GI\u1eee NGUY\u00caN` others")),
    )
    p_creep = _assert_lint_parity(["--pair", str(spec), str(creep_plan)], tmp_path)
    assert p_creep.returncode == 1 and "[R20]" in p_creep.stdout and "M3" in p_creep.stdout

    cards_proc = _assert_plan_parity(["--emit-cards", "--files", "src/core.py", "--from-spec", str(spec), "--root", str(tmp_path)], tmp_path)
    assert cards_proc.returncode == 0
    assert "\u00a71c#M1" in cards_proc.stdout and "\u00a71c#M2" in cards_proc.stdout
