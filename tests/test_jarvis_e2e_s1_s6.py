"""End-to-end verification of TDQ-JARVIS v2.5.0 multi-domain scenarios S1-S6 and TDQ_LOG=0 silence."""

from __future__ import annotations

import ast
from decimal import Decimal
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_ROOT = ROOT / "plugins" / "tdq-workflow-agy"
PLUGIN_SCRIPTS = PLUGIN_ROOT / "scripts"
ISO_LOG_RE = re.compile(r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")


def _platform_bin_names() -> tuple[str, ...]:
    if sys.platform == "win32":
        return ("tdq-dispatch.exe",)
    arch = platform.machine().lower()
    if sys.platform == "darwin":
        primary = "tdq-dispatch-darwin-arm64" if arch in ("arm64", "aarch64") else "tdq-dispatch-darwin-x64"
        return (primary, "tdq-dispatch")
    return ("tdq-dispatch-linux-x86_64", "tdq-dispatch")


def _resolve_rust_bin() -> Path:
    env_bin = os.environ.get("TDQ_RUST_BIN", "").strip()
    if env_bin and Path(env_bin).is_file():
        return Path(env_bin).resolve()
    for base in (
        ROOT / "bin",
        PLUGIN_ROOT / "bin",
        ROOT / "hooks" / "rust" / "tdq-dispatch" / "target" / "release",
    ):
        for name in _platform_bin_names():
            cand = base / name
            if cand.is_file():
                return cand.resolve()
    pytest.fail("Compiled tdq-dispatch v2.5.0 binary not found")


@pytest.fixture(scope="session")
def tdq_bins(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    dispatch = _resolve_rust_bin()
    box = tmp_path_factory.mktemp("tdq_s1_s6_bin")
    tdq_alias = box / ("tdq.exe" if os.name == "nt" else "tdq")
    shutil.copy2(dispatch, tdq_alias)
    if os.name != "nt":
        tdq_alias.chmod(0o755)
    return tdq_alias, dispatch


def _make_env(
    proj: Path,
    mem_dir: Path,
    *,
    rust_cli: bool = True,
    tdq_log: str = "0",
    extra: dict[str, str] | None = None,
) -> dict[str, str]:
    env = dict(os.environ)
    env["TDQ_PROJECT_DIR"] = str(proj)
    env["TDQ_PLUGIN_ROOT"] = str(PLUGIN_ROOT)
    env["TDQ_MEMORY_DIR"] = str(mem_dir)
    env["TDQ_KHONG_CHAM_MAY"] = "1"
    env["TDQ_LOG"] = tdq_log
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["TDQ_RUST_CLI"] = "1" if rust_cli else "0"
    if extra:
        env.update(extra)
    return env


def _run_tdq(
    tdq_bin: Path,
    proj: Path,
    mem_dir: Path,
    args: list[str],
    *,
    rust_cli: bool = True,
    tdq_log: str = "0",
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(tdq_bin), *args],
        cwd=str(proj),
        env=_make_env(proj, mem_dir, rust_cli=rust_cli, tdq_log=tdq_log, extra=extra_env),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )


def _init_git_repo(proj: Path) -> None:
    proj.mkdir(parents=True, exist_ok=True)
    (proj / "docs" / "tdq").mkdir(parents=True, exist_ok=True)
    for cmd in (
        ["git", "init", "-q", "-b", "dev"],
        ["git", "config", "user.email", "jarvis@example.com"],
        ["git", "config", "user.name", "JARVIS Test"],
    ):
        subprocess.run(cmd, cwd=str(proj), check=True, capture_output=True)
    (proj / "README.md").write_text("# Demo\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=str(proj), check=True, capture_output=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=str(proj), check=True, capture_output=True)


def _s1_spec_tail() -> list[str]:
    return [
        "", "## 2b. Ranh gi\u1edbi module", "",
        "| Module | V\u00f9ng file | Ph\u1ee5 thu\u1ed9c | \u0110\u1ea7u ra |",
        "|---|---|---|---|",
        "| firmware | `src/arm.py` | none | 1 |",
        "", "## 2c. Lu\u1ed3ng ho\u1ea1t \u0111\u1ed9ng", "",
        "B\u1ed9 \u0111i\u1ec1u khi\u1ec3n \u0111\u1ecdc khung l\u1ec7nh, ki\u1ec3m tra m\u00e3 ki\u1ec3m l\u1ed7i v\u00e0 c\u1eadp nh\u1eadt xung \u0111\u1ed9ng c\u01a1.",
        "", "## 3b. N\u0103ng l\u1ef1c & c\u00f4ng c\u1ee5", "",
        "| Skill | Ngu\u1ed3n | Ph\u00e1n quy\u1ebft | D\u00f9ng \u1edf \u0111\u00e2u / L\u00fd do lo\u1ea1i |",
        "|---|---|---|---|",
        "| `tdq-deep` | plugin | N\u1ec0N | Core workflow orchestration |",
        "", "## 3d. Mental Model", "", "- Lu\u00f4n ng\u1eaft momen xo\u1eafn khi m\u1ea5t t\u00edn hi\u1ec7u.",
        "", "## 6. QC & Definition of Done", "",
        "| # | H\u1ea1ng m\u1ee5c | \u0110i\u1ec1u ki\u1ec7n PASS | \u0110o tr\u01b0\u1edbc | D\u1ef1 ph\u00f2ng n\u1ebfu tr\u01b0\u1ee3t |",
        "|---|---|---|---|---|",
        "| Q1 | Unit tests | 0 failures | 0 | halt motor |",
        "", "## 7. C\u00e2u h\u1ecfi c\u00f2n m\u1edf", "", "Kh\u00f4ng c\u00f3.", "",
    ]


def _build_s1_spec(include_safety: bool = True) -> str:
    third = (
        "| M3 | Watchdog Fail-Safe Stop | INCLUDED | Cut PWM torque within 5ms on bus timeout | \u00a72.3 |"
        if include_safety
        else "| M3 | Status LED Blink | INCLUDED | Blink green indicator during normal poll | \u00a72.3 |"
    )
    head = [
        "# SPEC \u2014 ESP32 Robotic Arm Firmware", "",
        "Ng\u00e0y: 2026-12-12 \u00b7 B\u1ea3n: 1.0 \u00b7 Lane: full", "Work kind: build",
        "Soul: ch\u1ea5t l\u01b0\u1ee3ng > runtime > context cost \u00b7 lu\u1eadt g\u1ed1c: skills/tdq-deep/references/soul.md", "",
        "> **T\u00f3m t\u1eaft d\u1ec5 hi\u1ec3u:** B\u1ea3n \u0111\u1eb7c t\u1ea3 x\u00e2y d\u1ef1ng b\u1ed9 \u0111i\u1ec1u khi\u1ec3n c\u00e1nh tay robot an to\u00e0n theo th\u1eddi gian th\u1ef1c.", "",
        "## 1. M\u1ee5c ti\u00eau & ph\u1ea1m vi", "", "- \u0110i\u1ec1u khi\u1ec3n 6 b\u1eadc t\u1ef1 do qua giao th\u1ee9c c\u00f4ng nghi\u1ec7p.", "",
        "## 1b. L\u1ed9 tr\u00ecnh", "", "| B\u01b0\u1edbc | Ch\u1ea1y? | V\u00ec sao |", "|---|---|---|",
        "| Research | C\u00d3 | Checked Modbus timing |", "| Interview | B\u1ece | Pinout fixed |", "",
        "## 1c. MVP Completeness", "Archetype: A2", "",
        "| ID | Slice | Status | Reason / Criteria | Ref \u00a72 |", "|---|---|---|---|---|",
        "| M1 | Frame Parser & CRC16 | INCLUDED | Validate Modbus RTU frames before actuation | \u00a72.1 |",
        "| M2 | Telemetry & Ring Buffer | INCLUDED | Emit 100Hz joint angles without heap alloc | \u00a72.2 |",
        third,
    ]
    return "\n".join(head + _s1_spec_tail())


def _build_s1_plan(include_m3: bool = True) -> str:
    refs = "Spec \u00a71c#M1, \u00a71c#M2, \u00a71c#M3" if include_m3 else "Spec \u00a71c#M1, \u00a71c#M2"
    return "\n".join([
        "# PLAN \u2014 ESP32 Robotic Arm Firmware", "",
        "Ng\u00e0y: 2026-12-12 \u00b7 Spec: docs/tdq/spec/2026-12-12-0900-esp32-arm.md \u00b7 Lane: full",
        "Soul: ch\u1ea5t l\u01b0\u1ee3ng > runtime > context cost \u00b7 lu\u1eadt g\u1ed1c: skills/tdq-deep/references/soul.md", "",
        "> **T\u00f3m t\u1eaft d\u1ec5 hi\u1ec3u:** K\u1ebf ho\u1ea1ch l\u1eadp tr\u00ecnh v\u00e0 ki\u1ec3m th\u1eed b\u1ed9 \u0111i\u1ec1u khi\u1ec3n c\u00e1nh tay robot.", "",
        "## Ph\u00e2n b\u1ed5 Model & Effort", "", "| Pha | Vai tr\u00f2 | Model | Effort |", "|---|---|---|---|",
        "| implement | tdq-implementer | inherit | high |", "| qc | tdq-qc-tester | inherit | high |",
        "| report | Leader | inherit | high |", "", "## P1 \u2014 Core Firmware", "",
        "- [ ] **T1.1** (e15m) Implement CRC16 and watchdog \u2014 Test: `python3 -m unittest discover -s tests`",
        f"  - Req: `{refs}` \u00b7 Ngo\u00e0i ph\u1ea1m vi: `GI\u1eee NGUY\u00caN` bootloader",
        "  - Ch\u1ea1m: `src/arm.py`", "  - C\u1ea7n: `kh\u00f4ng`",
        "  - Giao ti\u1ebfp: Consumes: `none` | Produces: `arm_controller`",
        "  - Neo & C\u00f4ng c\u1ee5: `Edit` `src/arm.py:step_control`",
        "  - Tr\u01b0\u1edbc \u2192 Sau: Stub loop \u2192 CRC16 + 5ms watchdog cut-off",
        "  - Ti\u00eau ch\u00ed ch\u1ea5p nh\u1eadn (EARS): KHI m\u1ea5t bus > 5ms, H\u1ec6 TH\u1ed0NG PH\u1ea2I ng\u1eaft xung PWM ngay",
        "  - Logic c\u1ed1t l\u00f5i: Ki\u1ec3m tra CRC16 tr\u01b0\u1edbc khi ghi thanh ghi momen",
        "  - Ca g\u00f3c hi\u1ec3m & Assert: Khung r\u1ed7ng 0 byte; `assert pwm_duty == 0`", "",
        "**Xong P1 khi**: `T1.1` tick `[x]` v\u00e0 test xanh.", "",
        "## C\u1ee5m song song", "- M\u1ed9t c\u1ee5m duy nh\u1ea5t v\u00ec ch\u1ec9 ch\u1ea1m `src/arm.py`.", "",
        "## Lu\u1eadt file n\u00f3ng (m\u1ed9t file, nhi\u1ec1u task ch\u1ea1m)", "- Kh\u00f4ng c\u00f3 file n\u00f3ng.", "",
        "## Definition of Done", "- [ ] Q1 Unit tests pass \u2014 `python3 -m unittest discover -s tests`", "",
    ])


def test_tdq_log_zero_silences_stderr_and_default_emits_iso8601(
    tmp_path: Path, tdq_bins: tuple[Path, Path]
) -> None:
    tdq_bin, _ = tdq_bins
    proj = tmp_path / "log_proj"
    mem_dir = tmp_path / "mem_home"
    _init_git_repo(proj)
    cmds = [
        ["domains", "route", "--prompt", "backtest quant sharpe", "--json"],
        ["domains", "synthesize", "--role", "Chuyen gia GDPR", "--json"],
        ["memory", "show", "--json"],
        ["memory", "remember", "--scope", "project", "--key", "lang", "--summary", "Prefer VI docs", "--json"],
        ["state", "get"],
        ["doc", "url", "README.md", "--no-start"],
    ]
    for rust_mode in (True, False):
        for cmd in cmds:
            muted = _run_tdq(tdq_bin, proj, mem_dir, cmd, rust_cli=rust_mode, tdq_log="0")
            assert muted.returncode == 0, (rust_mode, cmd, muted.stdout, muted.stderr)
            assert len(muted.stderr.encode("utf-8")) == 0, f"stderr leaked ({rust_mode}) {cmd}: {muted.stderr!r}"

    loud = _run_tdq(
        tdq_bin, proj, mem_dir,
        ["domains", "route", "--prompt", "backtest quant sharpe", "--json"],
        rust_cli=True, tdq_log="1",
    )
    assert loud.returncode == 0 and ISO_LOG_RE.search(loud.stderr)
    assert json.loads(loud.stdout)["domain_id"] == "finance-quant"


@pytest.mark.parametrize("rust_cli", [True, False])
def test_s1_robot_iot_a2_non_crudl_r20_and_plan_trace(
    tmp_path: Path, tdq_bins: tuple[Path, Path], rust_cli: bool
) -> None:
    tdq_bin, _ = tdq_bins
    proj = tmp_path / f"s1_{rust_cli}"
    mem_dir = tmp_path / f"mem_s1_{rust_cli}"
    _init_git_repo(proj)
    (proj / "src").mkdir(parents=True, exist_ok=True)
    (proj / "src" / "arm.py").write_text("def step_control():\n    return 0\n", encoding="utf-8")

    routed = _run_tdq(
        tdq_bin, proj, mem_dir,
        ["domains", "route", "--prompt", "Lap trinh firmware ESP32 cánh tay robot Modbus CAN bus", "--json"],
        rust_cli=rust_cli,
    )
    assert routed.returncode == 0 and routed.stderr == ""
    route_data = json.loads(routed.stdout)
    assert route_data["domain_id"] == "hardware-iot"
    assert route_data["qc_profile"]["code"] == "QC-IOT"
    assert route_data["qc_profile"]["require_r20_crudl"] is False

    spec_dir = proj / "docs" / "tdq" / "spec"
    spec_dir.mkdir(parents=True, exist_ok=True)
    spec_ok = spec_dir / "2026-12-12-0900-esp32-arm.md"
    spec_ok.write_text(_build_s1_spec(include_safety=True), encoding="utf-8")
    assert _run_tdq(tdq_bin, proj, mem_dir, ["lint", str(spec_ok)], rust_cli=rust_cli).returncode == 0

    spec_bad = spec_dir / "2026-12-12-0901-esp32-unsafe.md"
    spec_bad.write_text(_build_s1_spec(include_safety=False), encoding="utf-8")
    lint_bad = _run_tdq(tdq_bin, proj, mem_dir, ["lint", str(spec_bad)], rust_cli=rust_cli)
    assert lint_bad.returncode != 0 and "[R20]" in lint_bad.stdout

    plan_path = proj / "docs" / "tdq" / "plan" / "2026-12-12-0900-esp32-arm.md"
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    plan_path.write_text(_build_s1_plan(include_m3=True), encoding="utf-8")
    assert _run_tdq(tdq_bin, proj, mem_dir, ["plan", "--check-all", "--from-spec", str(spec_ok), str(plan_path)], rust_cli=rust_cli).returncode == 0
    plan_path.write_text(_build_s1_plan(include_m3=False), encoding="utf-8")
    chk_gap = _run_tdq(tdq_bin, proj, mem_dir, ["plan", "--check-all", "--from-spec", str(spec_ok), str(plan_path)], rust_cli=rust_cli)
    assert chk_gap.returncode != 0 and "M3" in (chk_gap.stdout + chk_gap.stderr)


def _write_s2_quant_fixtures(proj: Path) -> tuple[Path, Path, Path, Path]:
    gain = str(Decimal("118450.25") - Decimal("100000.00"))
    cand = proj / "docs" / "tdq" / "artifacts" / "2026-12-12-0910-quant" / "hologram.json"
    csv_f = cand.parent / "equity.csv"
    cand.parent.mkdir(parents=True, exist_ok=True)
    csv_f.write_text("quarter,nav\nQ1,100000.00\nQ2,118450.25\n", encoding="utf-8")
    cand.write_text(json.dumps({
        "title": "Quant Walk-Forward & Cohort Audit", "domain_id": "finance-quant", "kind": "dashboard",
        "summary": f"Out-of-sample net gain ${gain} after 12 bps slippage.",
        "kpis": [{"label": "Net Gain", "value": f"${gain}", "delta": "+18.45%", "status": "success"}],
        "series": [{"name": "Equity", "points": [{"label": "Q1", "value": 100.0}, {"label": "Q2", "value": 118.45}]}],
    }), encoding="utf-8")
    doc_md = proj / "docs" / "tdq" / "reports" / "2026-12-12-0910-quant.md"
    out_html = proj / "docs" / "tdq" / "reports" / "2026-12-12-0910-quant.html"
    doc_md.parent.mkdir(parents=True, exist_ok=True)
    doc_md.write_text(
        "# REPORT \u2014 Quant Walk-Forward\n\nNg\u00e0y: 2026-12-12 \u00b7 Request: 2026-12-12-0910-quant \u00b7 Lane: full\n\n"
        "> **T\u00f3m t\u1eaft d\u1ec5 hi\u1ec3u:** Chi\u1ebfn l\u01b0\u1ee3c \u0111\u1ea1t l\u1ee3i nhu\u1eadn r\u00f2ng 18.45% ($18,450.25) sau ph\u00ed 0.12%.\n\n"
        "## Tr\u01b0\u1edbc request\n- Ch\u01b0a t\u00e1ch chi ph\u00ed tr\u01b0\u1ee3t gi\u00e1.\n\n"
        "## Sau request\n- Ki\u1ec3m ch\u1ee9ng l\u1ee3i nhu\u1eadn tr\u00ean 1,240 phi\u00ean v\u1edbi s\u1ee5t gi\u1ea3m t\u1ed1i \u0111a 6.8%.\n\n"
        "```mermaid\nflowchart LR\n  A[\"In-Sample\"] --> B[\"Out-of-Sample\"]\n```\n\n---\n\n"
        "## \u0110\u00e3 test g\u00ec\n- Ki\u1ec3m \u0111\u1ecbnh Decimal.\n\n## K\u1ebft qu\u1ea3 test\n- PASS 100%.\n",
        encoding="utf-8",
    )
    return cand, doc_md, out_html, csv_f


def test_s2_data_quant_hologram_3part_manifest_and_tailscale(
    tmp_path: Path, tdq_bins: tuple[Path, Path]
) -> None:
    tdq_bin, _ = tdq_bins
    proj = tmp_path / "s2_quant"
    mem_dir = tmp_path / "mem_s2"
    _init_git_repo(proj)
    cand, doc_md, out_html, csv_f = _write_s2_quant_fixtures(proj)

    render = _run_tdq(tdq_bin, proj, mem_dir, [
        "archify", "render", "--type", "hologram", "--candidate", str(cand),
        "--out", str(out_html), "--document", str(doc_md), "--request", "2026-12-12-0910-quant",
    ])
    assert render.returncode == 0, (render.stdout, render.stderr)
    assert ":where(:root)" in out_html.read_text(encoding="utf-8")
    manifest_path = out_html.with_suffix(".manifest.json")
    assert manifest_path.is_file()
    verify = _run_tdq(tdq_bin, proj, mem_dir, ["archify", "verify", "--document", str(doc_md), "--manifest", str(manifest_path)])
    assert verify.returncode == 0
    assert _run_tdq(tdq_bin, proj, mem_dir, ["lint", str(doc_md)]).returncode == 0

    if os.name != "nt":
        mock_bin = tmp_path / "mock_ts"
        mock_bin.mkdir()
        ts_cfg = json.dumps({"Web": {"jarvis.tail.ts.net:443": {"Handlers": {
            "/tdq-workflow-reports": {"Proxy": "http://127.0.0.1:18470/docs/tdq/reports"},
            "/docs": {"Proxy": "http://127.0.0.1:18470/docs"},
        }}}})
        ts_sh = mock_bin / "tailscale"
        ts_sh.write_text(f"#!/bin/sh\nprintf '%s\\n' '{ts_cfg}'\n", encoding="utf-8")
        ts_sh.chmod(0o755)
        extra = {"PATH": f"{mock_bin}{os.pathsep}{os.environ.get('PATH', '')}"}
        rel_html = out_html.relative_to(proj).as_posix()
        rel_csv = csv_f.relative_to(proj).as_posix()
        u_res = _run_tdq(tdq_bin, proj, mem_dir, ["doc", "url", rel_html, rel_csv, "--root", str(proj), "--no-start", "--json"], extra_env=extra)
        urls = json.loads(u_res.stdout)["urls"]
        assert urls[0]["tailscale_url"] == "https://jarvis.tail.ts.net/tdq-workflow-reports/2026-12-12-0910-quant.html"
        assert urls[1]["tailscale_url"].endswith("/equity.csv")


def test_s3_designer_five_state_hologram_and_sandbox_security(
    tmp_path: Path, tdq_bins: tuple[Path, Path]
) -> None:
    tdq_bin, _ = tdq_bins
    proj = tmp_path / "s3_design"
    mem_dir = tmp_path / "mem_s3"
    _init_git_repo(proj)
    routed = _run_tdq(tdq_bin, proj, mem_dir, ["domains", "route", "--prompt", "Thiet ke wireframe UI UX dashboard responsive WCAG", "--json"])
    assert json.loads(routed.stdout)["domain_id"] == "designer"

    cand_dir = proj / "docs" / "tdq" / "artifacts" / "2026-12-12-0920-ui"
    cand_dir.mkdir(parents=True, exist_ok=True)
    good_cand = cand_dir / "ui.json"
    states = [
        {"id": sid, "label": sid.title(), "title": f"{sid.title()} View", "body": "WCAG AA ready", "cta": "Action"}
        for sid in ("empty", "loading", "populated", "degraded", "error")
    ]
    good_cand.write_text(json.dumps({"title": "Order Console", "domain_id": "designer", "kind": "prototype", "states": states}), encoding="utf-8")
    doc_md = proj / "docs" / "tdq" / "spec" / "2026-12-12-0920-ui.md"
    out_html = proj / "docs" / "tdq" / "spec" / "2026-12-12-0920-ui-preview.html"
    doc_md.parent.mkdir(parents=True, exist_ok=True)
    doc_md.write_text("# SPEC \u2014 UI Prototype\n", encoding="utf-8")

    ok_proc = _run_tdq(tdq_bin, proj, mem_dir, [
        "archify", "render", "--type", "hologram", "--candidate", str(good_cand),
        "--out", str(out_html), "--document", str(doc_md), "--request", "2026-12-12-0920-ui",
    ])
    assert ok_proc.returncode == 0
    rendered = out_html.read_text(encoding="utf-8")
    for label in ("Empty View", "Loading View", "Populated View", "Degraded View", "Error View"):
        assert label in rendered

    evil_cand = cand_dir / "evil.json"
    evil_cand.write_text(json.dumps({
        "title": "Evil", "domain_id": "designer", "kind": "prototype",
        "widget_html": '<script src="https://evil.example/steal.js"></script>',
    }), encoding="utf-8")
    bad_proc = _run_tdq(tdq_bin, proj, mem_dir, ["archify", "render", "--type", "hologram", "--candidate", str(evil_cand), "--out", str(cand_dir / "evil.html")])
    assert bad_proc.returncode != 0


@pytest.mark.parametrize("rust_cli", [True, False])
def test_s4_deep_research_alias_parity_and_epistemic_tags(
    tmp_path: Path, tdq_bins: tuple[Path, Path], rust_cli: bool
) -> None:
    tdq_bin, _ = tdq_bins
    proj = tmp_path / f"s4_{rust_cli}"
    mem_dir = tmp_path / f"mem_s4_{rust_cli}"
    _init_git_repo(proj)

    routed = _run_tdq(tdq_bin, proj, mem_dir, ["domains", "route", "--explicit", "research-rca", "--json"], rust_cli=rust_cli)
    assert routed.returncode == 0 and routed.stderr == ""
    payload = json.loads(routed.stdout)
    assert payload["domain_id"] == "deep-research"
    assert payload["qc_profile"]["code"] == "QC-RES"
    assert "research-rca" in payload.get("aliases", [])

    report_md = proj / "docs" / "tdq" / "reports" / "2026-12-12-0930-rca.md"
    report_md.parent.mkdir(parents=True, exist_ok=True)
    report_md.write_text(
        "# REPORT \u2014 Memory Leak Investigation\n\nNg\u00e0y: 2026-12-12 \u00b7 Request: 2026-12-12-0930-rca \u00b7 Lane: full\n\n"
        "> **T\u00f3m t\u1eaft d\u1ec5 hi\u1ec3u:** X\u00e1c \u0111\u1ecbnh nguy\u00ean nh\u00e2n r\u00f2 r\u1ec9 b\u1ed9 nh\u1edb \u1edf h\u00e0ng \u0111\u1ee3i k\u1ebft n\u1ed1i n\u1ec1n.\n\n"
        "## Tr\u01b0\u1edbc request\n- B\u1ed9 nh\u1edb t\u0103ng \u0111\u1ec1u sau m\u1ed7i gi\u1edd t\u1ea3i cao.\n\n"
        "## Sau request\n- Khoanh v\u00f9ng \u0111i\u1ec3m ngh\u1ebdn v\u00e0 \u0111\u1ec1 xu\u1ea5t gi\u1edbi h\u1ea1n h\u00e0ng \u0111\u1ee3i.\n\n"
        "```mermaid\nflowchart LR\n  A[\"Thu thap\"] --> B[\"Ket luan\"]\n```\n\n---\n\n"
        "## \u0110\u00e3 test g\u00ec\n- `[Verified]` Heap snapshot shows 14,000 retained buffers.\n"
        "- `[Inferred]` Retry burst amplifies retention under packet loss.\n"
        "- `[Disputed]` Vendor SDK claims automatic pool eviction.\n\n"
        "## K\u1ebft qu\u1ea3 test\n- 3/3 hypotheses triangulated.\n",
        encoding="utf-8",
    )
    lint_res = _run_tdq(tdq_bin, proj, mem_dir, ["lint", str(report_md)], rust_cli=rust_cli)
    assert lint_res.returncode == 0, lint_res.stdout


@pytest.mark.parametrize("rust_cli", [True, False])
def test_s5_security_custom_persona_and_escalate_to_build_preserves_lenses(
    tmp_path: Path, tdq_bins: tuple[Path, Path], rust_cli: bool
) -> None:
    tdq_bin, dispatch_bin = tdq_bins
    proj = tmp_path / f"s5_{rust_cli}"
    mem_dir = tmp_path / f"mem_s5_{rust_cli}"
    _init_git_repo(proj)

    routed = _run_tdq(tdq_bin, proj, mem_dir, [
        "domains", "route", "--prompt", "B\u1ea1n l\u00e0 chuy\u00ean gia b\u1ea3o m\u1eadt OWASP ki\u1ec3m to\u00e1n thanh to\u00e1n", "--json",
    ], rust_cli=rust_cli)
    r_json = json.loads(routed.stdout)
    assert r_json["domain_id"] == "security" and r_json.get("active_persona")

    synth = _run_tdq(tdq_bin, proj, mem_dir, ["domains", "synthesize", "--role", "Chuyen gia Luat ND13 & GDPR", "--json"], rust_cli=rust_cli)
    s_json = json.loads(synth.stdout)
    assert s_json["active_persona"].startswith("custom:") and s_json["qc_code"] == "QC-CUSTOM"
    assert s_json["safety_anchor_domain"] == "security" and "methodology" in s_json["contract_skeleton"]

    slug = "2026-12-12-0940-gdpr-audit"
    assert _run_tdq(tdq_bin, proj, mem_dir, [
        "state", "init", slug, "full", "--domain", "security", "--persona", "Chuyen gia Thuy van & ND13",
    ], rust_cli=rust_cli).returncode == 0
    _run_tdq(tdq_bin, proj, mem_dir, ["state", "set", "phase=analyze", "secondary_lenses=cto"], rust_cli=rust_cli)

    block_hook = subprocess.run(
        [str(dispatch_bin), "--event", "PreToolUse", "--profile", "guided", "--edit-guard"],
        cwd=str(proj), env=_make_env(proj, mem_dir, rust_cli=True),
        input=json.dumps({"tool_name": "write_file", "tool_input": {"Path": str(proj / "src" / "pay.py")}}),
        capture_output=True, text=True, encoding="utf-8", check=False,
    )
    assert "deny" in block_hook.stdout.lower() or block_hook.returncode != 0
    allow_hook = subprocess.run(
        [str(dispatch_bin), "--event", "PreToolUse", "--profile", "guided", "--edit-guard"],
        cwd=str(proj), env=_make_env(proj, mem_dir, rust_cli=True),
        input=json.dumps({"tool_name": "write_file", "tool_input": {"Path": str(proj / "docs" / "tdq" / "artifacts" / slug / "scan.py")}}),
        capture_output=True, text=True, encoding="utf-8", check=False,
    )
    assert "deny" not in allow_hook.stdout.lower()

    assert _run_tdq(tdq_bin, proj, mem_dir, ["state", "escalate-to-build", "--by", "patch payment auth"], rust_cli=rust_cli).returncode == 0
    shown = json.loads(_run_tdq(tdq_bin, proj, mem_dir, ["state", "get"], rust_cli=rust_cli).stdout)
    assert (shown["domain_id"], shown["work_kind"]) == ("code-build", "build")
    assert shown["active_persona"] == "Chuyen gia Thuy van & ND13"
    assert "cto" in shown["secondary_lenses"] and "security" in shown["secondary_lenses"]


@pytest.mark.parametrize("rust_cli", [True, False])
def test_s6_l0_zero_idle_session_start_and_working_memory_lifecycle(
    tmp_path: Path, tdq_bins: tuple[Path, Path], rust_cli: bool
) -> None:
    tdq_bin, dispatch_bin = tdq_bins
    proj = tmp_path / f"s6_{rust_cli}"
    mem_dir = tmp_path / f"mem_s6_{rust_cli}"
    _init_git_repo(proj)

    assert _run_tdq(tdq_bin, proj, mem_dir, [
        "memory", "remember", "--scope", "user", "--key", "style",
        "--summary", "Prefer concise VI tables on 2026-12-11-0127", "--json",
    ], rust_cli=rust_cli).returncode == 0
    assert _run_tdq(tdq_bin, proj, mem_dir, [
        "memory", "remember", "--scope", "project", "--key", "auth_note",
        "--summary", "Owner a@b.com token sk-1234567890abcdefghijklmnop on 2026-12-11-0127", "--json",
    ], rust_cli=rust_cli).returncode == 0
    shown_mem = _run_tdq(tdq_bin, proj, mem_dir, ["memory", "show", "--json"], rust_cli=rust_cli).stdout
    assert "sk-1234567890" not in shown_mem and "a@b.com" not in shown_mem and "2026-12-11-0127" in shown_mem

    idle_hook = subprocess.run(
        [str(dispatch_bin), "--event", "SessionStart", "--silent-on-idle"],
        cwd=str(proj), env=_make_env(proj, mem_dir, rust_cli=True),
        input="{}", capture_output=True, text=True, encoding="utf-8", check=False,
    )
    assert idle_hook.returncode == 0 and idle_hook.stdout.strip() == "{}"

    slug = "2026-12-12-0950-mem-check"
    _run_tdq(tdq_bin, proj, mem_dir, ["state", "init", slug, "full", "--bo-qua-lsp"], rust_cli=rust_cli)
    assert _run_tdq(tdq_bin, proj, mem_dir, ["state", "set", "phase=analyze"], rust_cli=rust_cli).returncode == 0
    digest = _run_tdq(tdq_bin, proj, mem_dir, ["memory", "show", "--digest"], rust_cli=rust_cli)
    assert "[TDQ:MEM]" in digest.stdout and len(digest.stdout.strip()) <= 400


def test_all_functions_in_suite_under_50_loc() -> None:
    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            span = (node.end_lineno or node.lineno) - node.lineno + 1
            assert span <= 50, f"{node.name} is {span} lines (> 50 LOC limit)"
