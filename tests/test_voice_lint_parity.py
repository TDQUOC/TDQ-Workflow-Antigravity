"""TDD parity tests for T1.4 R16/R18 common tech noun allowlist and --warn calque warnings."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUST_BIN = ROOT / "hooks" / "rust" / "tdq-dispatch" / "target" / "debug" / "tdq-dispatch"
PY_LINT = ROOT / "scripts" / "doc_lint.py"


def _ensure_debug_rust_bin() -> Path:
    """Build or return debug tdq-dispatch binary for isolated Wave-1 parity checks."""
    if not RUST_BIN.is_file():
        subprocess.run(
            ["cargo", "build", "--manifest-path", str(ROOT / "hooks/rust/tdq-dispatch/Cargo.toml"), "--locked", "--quiet"],
            check=True,
        )
    return RUST_BIN


def _run_py(args: list[str], tdq_log: str = "0") -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["TDQ_LOG"] = tdq_log
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["TDQ_RUST_CLI"] = "0"
    return subprocess.run(
        [sys.executable, "-B", str(PY_LINT), *args],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def _run_rs(args: list[str], tdq_log: str = "0") -> subprocess.CompletedProcess[str]:
    rs = _ensure_debug_rust_bin()
    env = dict(os.environ)
    env["TDQ_LOG"] = tdq_log
    return subprocess.run(
        [str(rs), "tdq", "lint", *args],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def _write_report(tmp_path: Path, name: str, callout: str) -> str:
    target = tmp_path / "docs" / "tdq" / "reports" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    text = (
        f"# REPORT — Demo\n\n"
        f"Ngày: 2026-12-19 · Lane: full · Work kind: build · Domain: code-build\n\n"  # i18n-allow
        f"> **Tóm tắt dễ hiểu:** {callout}\n\n"  # i18n-allow
        f"## 1. Chi tiết\nDone.\n"  # i18n-allow
    )
    target.write_text(text, encoding="utf-8")
    return str(target)


def test_common_tech_nouns_exempt_from_density_penalty_in_both_engines(tmp_path: Path) -> None:
    """Backticked common tech nouns pass R16/R18 even above 3 per 100 words."""
    doc = _write_report(
        tmp_path,
        "2026-12-19-0001-tech-nouns.md",
        "Đợt sửa này giúp `Chrome`, `Git`, `Rust`, `Python`, `Node`, `Hook`, `Keychain` và `Tailscale` chạy mượt hơn. Người dùng vẫn có báo cáo `HTML` sạch sẽ qua `MCP` và `API` ổn định.",  # i18n-allow
    )
    py_res, rs_res = _run_py([doc]), _run_rs([doc])
    assert py_res.returncode == 0 and py_res.stdout == "" and py_res.stderr == "", py_res.stdout + py_res.stderr
    assert rs_res.returncode == 0 and rs_res.stdout == "" and rs_res.stderr == "", rs_res.stdout + rs_res.stderr


def test_generic_backticks_and_raw_paths_still_blocked(tmp_path: Path) -> None:
    """Generic single-letter tokens and raw paths remain blocked in Zone 1."""
    doc = _write_report(
        tmp_path,
        "2026-12-19-0002-generic-bad.md",
        "Kiểm thử `a` `b` `c` `d` qua `scripts/demo.py` cho kết quả tốt hơn nhiều.",  # i18n-allow
    )
    py_res, rs_res = _run_py([doc]), _run_rs([doc])
    assert py_res.returncode == 1 and rs_res.returncode == 1
    assert "backtick density" in py_res.stdout and "backtick density" in rs_res.stdout
    assert "raw file path" in py_res.stdout and "raw file path" in rs_res.stdout


def test_calque_warn_respects_tdq_log_and_warn_stdout_parity(tmp_path: Path) -> None:
    """Calque warning is non-blocking, silent when TDQ_LOG=0, and identical under --warn."""
    doc = _write_report(
        tmp_path,
        "2026-12-19-0003-calque.md",
        "Đợt này tự động chèn cặp cờ kho khóa giả lập để tránh hiện hộp thoại khó chịu khi chạy kiểm thử.",  # i18n-allow
    )
    py_mute, rs_mute = _run_py([doc], "0"), _run_rs([doc], "0")
    assert py_mute.returncode == 0 and py_mute.stdout == "" and py_mute.stderr == ""
    assert rs_mute.returncode == 0 and rs_mute.stdout == "" and rs_mute.stderr == ""

    py_log, rs_log = _run_py([doc], "1"), _run_rs([doc], "1")
    assert py_log.returncode == 0 and py_log.stdout == "" and "[WARN]" in py_log.stderr
    assert rs_log.returncode == 0 and rs_log.stdout == "" and "[WARN]" in rs_log.stderr

    py_w, rs_w = _run_py(["--warn", doc], "0"), _run_rs(["--warn", doc], "0")
    assert py_w.returncode == 0 and py_w.stderr == "" and "[WARN]" in py_w.stdout
    assert rs_w.returncode == 0 and rs_w.stderr == "" and "[WARN]" in rs_w.stdout
    assert py_w.stdout.splitlines() == rs_w.stdout.splitlines(), (py_w.stdout, rs_w.stdout)


def test_help_text_parity_includes_warn_flag() -> None:
    """Both Rust and Python --help include --warn and match verbatim."""
    py_h, rs_h = _run_py(["--help"]), _run_rs(["--help"])
    assert py_h.returncode == 0 and rs_h.returncode == 0
    assert "--warn" in py_h.stdout
    assert py_h.stdout == rs_h.stdout
