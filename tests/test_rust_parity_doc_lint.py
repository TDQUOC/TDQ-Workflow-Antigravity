"""Golden parity tests comparing Rust `tdq-dispatch tdq lint` against Python `doc_lint.py`."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PY_DOC_LINT = ROOT / "plugins" / "tdq-workflow-agy" / "scripts" / "doc_lint.py"
RULE_CODE_RE = re.compile(r"\[(R\d+)\]")

pytestmark = pytest.mark.smoke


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


def _resolve_rust_bin() -> Path:
    env_bin = os.environ.get("TDQ_RUST_BIN", "").strip()
    if env_bin and Path(env_bin).is_file():
        return Path(env_bin)
    candidates: list[Path] = []
    cargo_target = os.environ.get("CARGO_TARGET_DIR", "").strip()
    if cargo_target:
        for name in _exe_names():
            candidates.append(Path(cargo_target) / "release" / name)
    for name in _exe_names():
        candidates.append(ROOT / "plugins" / "tdq-workflow-agy" / "bin" / name)
        candidates.append(ROOT / "hooks" / "rust" / "tdq-dispatch" / "target" / "release" / name)
    for cand in candidates:
        if cand.is_file():
            return cand
    pytest.skip("tdq-dispatch release binary not found")


def _run_py(args: list[str], cwd: Path, tdq_log: str = "0") -> subprocess.CompletedProcess[str]:
    env = dict(os.environ, TDQ_LOG=tdq_log)
    return subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(PY_DOC_LINT), *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )


def _run_rust_tdq_lint(args: list[str], cwd: Path, tdq_log: str = "0") -> subprocess.CompletedProcess[str]:
    rust_bin = _resolve_rust_bin()
    env = dict(os.environ, TDQ_LOG=tdq_log, TDQ_RUST_CLI="1")
    env.setdefault("TDQ_PLUGIN_ROOT", str(ROOT / "plugins" / "tdq-workflow-agy"))
    return subprocess.run(
        [str(rust_bin), "tdq", "lint", *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )


def _run_rust_cli_direct(args: list[str], cwd: Path, tdq_log: str = "0") -> subprocess.CompletedProcess[str]:
    rust_bin = _resolve_rust_bin()
    env = dict(os.environ, TDQ_LOG=tdq_log, TDQ_RUST_CLI="1")
    env.setdefault("TDQ_PLUGIN_ROOT", str(ROOT / "plugins" / "tdq-workflow-agy"))
    return subprocess.run(
        [str(rust_bin), "cli", "doc-lint", *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )


def _rule_codes(stdout: str) -> list[str]:
    return [m.group(1) for line in stdout.splitlines() if (m := RULE_CODE_RE.search(line))]


def _assert_parity(args: list[str], cwd: Path) -> tuple[subprocess.CompletedProcess[str], subprocess.CompletedProcess[str]]:
    py_proc = _run_py(args, cwd)
    rs_proc = _run_rust_tdq_lint(args, cwd)
    cli_proc = _run_rust_cli_direct(args, cwd)
    assert cli_proc.returncode != 20, f"Rust doc-lint unexpectedly delegated rc=20 for {args}"
    assert rs_proc.returncode == py_proc.returncode, (
        f"Exit mismatch for {args}: rust={rs_proc.returncode} py={py_proc.returncode}\n"
        f"RUST OUT:\n{rs_proc.stdout}\nRUST ERR:\n{rs_proc.stderr}\n"
        f"PY OUT:\n{py_proc.stdout}\nPY ERR:\n{py_proc.stderr}"
    )
    assert _rule_codes(rs_proc.stdout) == _rule_codes(py_proc.stdout), (
        f"Rule codes mismatch for {args}:\nRUST:\n{rs_proc.stdout}\nPY:\n{py_proc.stdout}"
    )
    assert rs_proc.stdout.splitlines() == py_proc.stdout.splitlines(), (
        f"Output lines mismatch for {args}:\nRUST:\n{rs_proc.stdout}\nPY:\n{py_proc.stdout}"
    )
    return rs_proc, py_proc


def _write(base: Path, rel: str, text: str) -> Path:
    target = base / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target


def _clean_spec_text() -> str:
    return textwrap.dedent("""\
        # SPEC — Chuẩn hóa CLI

        Ngày: 2026-11-30 · Bản: 1.0 · Lane: full
        Work kind: build
        Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

        > **Tóm tắt dễ hiểu:** Hệ thống cũ chạy chậm vì phải mở nhiều tiến trình phụ mỗi lượt. Bản mới gom toàn bộ kiểm tra vào một công cụ duy nhất giúp phản hồi nhanh hơn.

        ## 1. Mục tiêu & phạm vi

        - Giúp người dùng xem tài liệu sạch đẹp và nhận phản hồi nhanh hơn đáng kể.

        ## 2b. Ranh giới module

        - M1 sở hữu `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs`.

        ## 2c. Luồng hoạt động & Sơ đồ kiến trúc

        Xem bản xem trước tại [Mở web](http://100.70.184.78:18470/docs/tdq/spec/2026-11-30-1607-demo.html).

        ## 3b. Năng lực & công cụ

        | Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
        |---|---|---|---|
        | `tdq-intake` | plugin | NỀN | workflow đang chạy |
        | `graphify` | user | KHÔNG | khác lĩnh vực |

        ## 3d. Mental Model cho Fresher Dev

        - Hãy coi công cụ này như một nhân viên gác cổng kiểm tra từng trang trước khi xuất bản.

        ## 6. QC & Definition of Done

        | # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
        |---|---|---|---|---|
        | Q1 | Tốc độ kiểm | chạy xong <= 50 ms | 102 ms trên Windows | tối ưu regex |
    """)


def _clean_plan_text() -> str:
    return textwrap.dedent("""\
        # PLAN — Chuẩn hóa CLI

        Ngày: 2026-11-30 · Spec: ../spec/2026-11-30-1607-demo.md · Lane: full
        Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

        > **Tóm tắt dễ hiểu:** Kế hoạch chia thành từng bước rõ ràng để chuyển bộ kiểm sang lõi mới.

        ## Phân bổ Model & Effort

        | Pha | Vai trò | Model | Effort |
        |---|---|---|---|
        | implement | tdq-implementer | inherit | high |
        | qc | tdq-qc-tester | inherit | high |
        | report | Leader | inherit | high |

        ## Cụm song song

        Một cụm vì chỉ sửa một module.

        ## Thiết kế Trước vs Sau

        Bản mới giữ phần đầu gọn gàng, mở nhanh tại [Mở web](http://100.70.184.78:18470/docs/tdq/plan/2026-11-30-1607-demo.md).

        ## P1 — Thực thi

        - [ ] **T1.1** Cài đặt bộ kiểm — Test: `py -3 -m pytest tests/test_rust_parity_doc_lint.py -q`
          - Req: `§2#1` · Ngoài phạm vi: `GIỮ NGUYÊN` luật cũ
          - Chạm: `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs`
          - Neo & Công cụ: `Write` trên `doc_lint_cmd.rs`
          - Trước → Sau: Python → Rust
          - Tiêu chí chấp nhận (EARS): KHI chạy kiểm tra, HỆ THỐNG PHẢI khớp 100%.
          - Logic: đọc tệp và kiểm tra từng luật.
          - Ca góc hiểm & Assert: `assert rust_rc == py_rc`

        ## Definition of Done

        - [ ] Q1 kiểm tra parity PASS.
    """)


def _clean_report_text() -> str:
    return textwrap.dedent("""\
        # BÁO CÁO — Chuẩn hóa CLI

        Ngày: 2026-11-30 · Mã yêu cầu: 2026-11-30-1607-demo
        Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

        > **Tóm tắt dễ hiểu:** Bản cũ chạy mất 102 mili-giây cho mỗi tệp. Bản mới chạy nhanh hơn và giữ nguyên mọi quy tắc kiểm tra đã có.

        - **Trước:** Cần gọi nhiều lệnh phụ gây chậm.
        - **Sau:** Xử lý trực tiếp trong một tiến trình và xem tại [Mở web](http://100.70.184.78:18470/docs/tdq/reports/2026-11-30-1607-demo.md).

        ## 3. Đã test gì

        - Chạy `scripts/doc_lint.py` và `validate_node_richness()` tại `src/a/b.ts` với `--strict`.
    """)


def test_parity_repo_skills_and_changelog() -> None:
    """Repo `skills` directory and `CHANGELOG.md` pass with identical output and exit 0."""
    rs_proc, _ = _assert_parity(["skills", "CHANGELOG.md"], ROOT)
    assert rs_proc.returncode == 0
    assert rs_proc.stdout == ""


def test_parity_clean_spec_plan_report_and_tdq_commands(tmp_path: Path) -> None:
    """Clean R18-era spec, plan, report, and skill docs using `tdq <group>` pass in both."""
    _write(tmp_path, "docs/tdq/spec/2026-11-30-1607-demo.md", _clean_spec_text())
    _write(tmp_path, "docs/tdq/plan/2026-11-30-1607-demo.md", _clean_plan_text())
    _write(tmp_path, "docs/tdq/reports/2026-11-30-1607-demo.md", _clean_report_text())
    _write(
        tmp_path,
        "skills/tdq-status/SKILL.md",
        "---\nname: tdq-status\n---\n\n# Status\n\n## Steps\n1. Run `tdq state get --json`.\n\nDone when: printed.\nNext step: stop.\n",
    )
    for rel in (
        "docs/tdq/spec/2026-11-30-1607-demo.md",
        "docs/tdq/plan/2026-11-30-1607-demo.md",
        "docs/tdq/reports/2026-11-30-1607-demo.md",
        "skills/tdq-status/SKILL.md",
    ):
        rs_proc, _ = _assert_parity([rel], tmp_path)
        assert rs_proc.returncode == 0, (rel, rs_proc.stdout)


def test_parity_r1_to_r12_violations(tmp_path: Path) -> None:
    """Parity on R1, R2, R5, R6, R8, R10, R11, and R12 violations."""
    long_sentence = " ".join(["word"] * 42) + "."
    _write(tmp_path, "skills/tdq-status/SKILL.md", f"# S\n\n## Steps\n1. A\n3. B\n\n{long_sentence}\n\nRun python3 scripts/tdq_state.py next.\n")
    _assert_parity(["skills/tdq-status/SKILL.md"], tmp_path)

    _write(tmp_path, "big.md", "# Big\n" + "line\n" * 505)
    _assert_parity(["big.md"], tmp_path)

    _write(
        tmp_path,
        "docs/tdq/spec/2026-11-30-1607-bad.md",
        "# SPEC\n\nNgày: 2026-11-30 · Lane: full · Work kind: build\n\n> **Tóm tắt dễ hiểu:** Ngắn gọn rõ ràng.\n\n"
        "## 3b. Năng lực & công cụ\n\n| Skill | Nguồn | Phán quyết | Ghi chú |\n|---|---|---|---|\n"
        "| `a` | user | MAYBE | ok |\n| `b` | user | KHÔNG | custom reason |\n\n"
        "## 6. QC & Definition of Done\n\n| # | Mục | Điều kiện PASS |\n|---|---|---|\n| Q1 | Test | `tests/test_x.py -k foo` |\n",
    )
    _assert_parity(["docs/tdq/spec/2026-11-30-1607-bad.md"], tmp_path)

    _write(
        tmp_path,
        "docs/tdq/reports/2026-11-30-1607-en.md",
        "# Báo cáo\n\n> **Tóm tắt dễ hiểu:** Ngắn gọn rõ ràng.\n\n"
        "This first English line has more than six words inside it.\n"
        "This second English line also has more than six words inside.\n"
        "This third English line triggers the output language gate cleanly.\n",
    )
    _assert_parity(["docs/tdq/reports/2026-11-30-1607-en.md"], tmp_path)


def test_parity_r13_token_lock_check(tmp_path: Path) -> None:
    """Parity on R13 stale token lock detection under `skills/`."""
    ref = _write(tmp_path, "skills/tdq-demo/references/guide.md", "# Guide\n\nShort rule.\n")
    lock_path = tmp_path / "docs" / "tdq" / "token-budget.json"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(ref.read_text(encoding="utf-8").encode("utf-8")).hexdigest()
    lock_path.write_text(json.dumps({"skills/tdq-demo/references/guide.md": {"token": 10, "sha256": digest}}), encoding="utf-8")
    rs_clean, _ = _assert_parity(["skills"], tmp_path)
    assert rs_clean.returncode == 0

    ref.write_text("# Guide\n\nModified rule.\n", encoding="utf-8")
    rs_stale, _ = _assert_parity(["skills"], tmp_path)
    assert rs_stale.returncode == 1
    assert "[R13]" in rs_stale.stdout


def test_parity_r14_r16_r17_r18_violations(tmp_path: Path) -> None:
    """Parity across R14, R16, R17, and R18 violations and markdown link exemptions."""
    _write(
        tmp_path,
        "docs/tdq/spec/2026-11-30-1607-r14.md",
        "# SPEC\n\nNgày: 2026-11-30 · Lane: quick\n\n> **Tóm tắt dễ hiểu:** Hệ thống cũ còn vài lỗi.\n\n"
        "## 3b. Năng lực & công cụ\n\n| S | N | P | G |\n|---|---|---|---|\n| `x` | u | NỀN | ok |\n\n"
        "## 6. QC & Definition of Done\n\n| # | Hạng mục | Điều kiện PASS |\n|---|---|---|\n| Q1 | Size | <= 200 MB |\n",
    )
    _assert_parity(["docs/tdq/spec/2026-11-30-1607-r14.md"], tmp_path)

    _write(
        tmp_path,
        "docs/tdq/reports/2026-11-30-1607-r16-r18.md",
        "# REPORT — A · B · C · D\n\n"
        "> **Tóm tắt dễ hiểu:** Đã xử lý xong các lỗi ở `a` `b` `c` `d`.\n\n"
        "- " + " ".join(["từ"] * 65) + ".\n"
        "- Sửa `scripts/doc_lint.py` với `--strict` và gọi `lint_file()`.\n",
    )
    _assert_parity(["docs/tdq/reports/2026-11-30-1607-r16-r18.md"], tmp_path)

    _write(
        tmp_path,
        "skills/tdq-spec/SKILL.md",
        "---\nname: tdq-spec\n---\n\n# tdq-spec\n\n## Steps\n"
        "1. Open `ask_question` to approve the spec.\n"
        "2. Use `AskUserQuestion` fallback.\n"
        "Use [references/spec-template.md](references/spec-template.md).\n\nDone when: ok.\nNext step: plan.\n",
    )
    _assert_parity(["skills/tdq-spec/SKILL.md"], tmp_path)


def test_parity_historical_doc_exemption_and_cli_docs(tmp_path: Path) -> None:
    """Historical docs before R18_MOC produce 0 R18 findings; bug/scenario CLI checks match Python."""
    _write(
        tmp_path,
        "docs/tdq/reports/2026-11-29-2353-old.md",
        "# REPORT — Cũ\n\n> **Tóm tắt dễ hiểu:** Hệ thống cũ còn vài lỗi.\n\n"
        "- " + " ".join(["từ"] * 65) + ".\n"
        "- Sửa `scripts/doc_lint.py` với `--strict` và gọi `lint_file()`.\n",
    )
    rs_hist, _ = _assert_parity(["docs/tdq/reports/2026-11-29-2353-old.md"], tmp_path)
    assert rs_hist.returncode == 0

    _write(
        tmp_path,
        "docs/tdq/reports/2026-11-21-1536-pre-r16.md",
        "# REPORT — Cũ · a · b · c\n\nDòng mở đầu · một · hai · ba\n",
    )
    rs_pre_r16, _ = _assert_parity(["docs/tdq/reports/2026-11-21-1536-pre-r16.md"], tmp_path)
    assert rs_pre_r16.returncode == 0

    real_hist = ROOT / "docs" / "tdq" / "reports" / "2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2.md"
    if real_hist.is_file():
        rs_real, _ = _assert_parity([str(real_hist)], ROOT)
        assert rs_real.returncode == 0

    _write(
        tmp_path,
        "scripts/demo_tool.py",
        "import argparse\nap = argparse.ArgumentParser()\nap.add_argument('--dry-run', action='store_true')\n",
    )
    _write(
        tmp_path,
        "docs/tdq/bugs/BUG_BOARD.md",
        "# Bugs\n\n- Ok: `py -3 scripts/demo_tool.py --dry-run`\n- Bad: `python3 scripts/demo_tool.py --bogus`\n",
    )
    _assert_parity(["docs/tdq/bugs/BUG_BOARD.md"], tmp_path)


def test_parity_pair_and_cli_errors(tmp_path: Path) -> None:
    """Parity for `--pair`, missing paths, empty args, `TDQ_LOG=0`, and unsupported option fallback."""
    spec_p = _write(
        tmp_path,
        "docs/tdq/spec/2026-11-30-1607-s.md",
        _clean_spec_text().replace("| `graphify` | user | KHÔNG | khác lĩnh vực |", "| `dataviz` | user | DÙNG | chart |"),
    )
    plan_ok = _write(
        tmp_path,
        "docs/tdq/plan/2026-11-30-1607-p-ok.md",
        _clean_plan_text().replace(
            "  - Req:",
            "  - Dùng: `dataviz`\n  - Để: vẽ\n  - Ra: `a.svg`\n  - Kiểm: `test -f a.svg`\n  - Không dùng cho: text\n  - Req:",
        ),
    )
    plan_bad = _write(tmp_path, "docs/tdq/plan/2026-11-30-1607-p-bad.md", _clean_plan_text())

    rs_ok, _ = _assert_parity(["--pair", str(spec_p), str(plan_ok)], tmp_path)
    assert rs_ok.returncode == 0
    rs_bad, _ = _assert_parity(["--pair", str(spec_p), str(plan_bad)], tmp_path)
    assert rs_bad.returncode == 1

    assert _run_rust_tdq_lint([], tmp_path).returncode == 2
    assert _run_py([], tmp_path).returncode == 2
    assert _run_rust_tdq_lint(["--pair", "only-one"], tmp_path).returncode == 2
    assert _run_rust_tdq_lint(["nonexistent.md"], tmp_path).returncode == 2

    # Exotic unknown flag returns 20 directly in `cli doc-lint` and falls back to Python in `tdq lint`
    assert _run_rust_cli_direct(["--exotic-unknown"], tmp_path).returncode == 20
    assert _run_rust_tdq_lint(["--exotic-unknown"], tmp_path).returncode == _run_py(["--exotic-unknown"], tmp_path).returncode

    # TDQ_LOG=0 silences stderr, TDQ_LOG=1 emits ISO timestamp
    assert _run_rust_tdq_lint([str(spec_p)], tmp_path, tdq_log="0").stderr == ""
    err_on = _run_rust_tdq_lint([str(spec_p)], tmp_path, tdq_log="1").stderr
    assert re.search(r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", err_on), err_on


def test_parity_p1_bugfixes_and_help(tmp_path: Path) -> None:
    """Parity for --help, R19 inline backtick/zero-space, R11 fence/allow, and NEEDS_TEMPLATE."""
    rs_help, py_help = _assert_parity(["--help"], tmp_path)
    assert rs_help.returncode == 0
    assert rs_help.stderr == "" and py_help.stderr == ""
    assert "-h, --help" in rs_help.stdout

    _write(
        tmp_path,
        "docs/tdq/spec/2026-12-08-2113-r19-bt.md",
        _clean_spec_text().replace(
            "- Giúp người dùng xem tài liệu sạch đẹp và nhận phản hồi nhanh hơn đáng kể.",
            "- Avoid `<!-- spec-skip-r19 -->` in backticks.",
        ),
    )
    rs_bt, _ = _assert_parity(["docs/tdq/spec/2026-12-08-2113-r19-bt.md"], tmp_path)
    assert rs_bt.returncode == 1 and "[R19]" in rs_bt.stdout

    _write(tmp_path, "docs/tdq/spec/2026-12-08-2113-r19-zs.md", "<!--spec-skip-r19-->\n" + _clean_spec_text())
    rs_zs, _ = _assert_parity(["docs/tdq/spec/2026-12-08-2113-r19-zs.md"], tmp_path)
    assert rs_zs.returncode == 0

    _write(
        tmp_path,
        "docs/tdq/spec/2026-12-08-2113-r11.md",
        "<!--spec-skip-r19-->\n"
        + _clean_spec_text()
        + "\n```bash\npython3 -m pytest tests/test_ok_fenced.py -k foo\n```\n"
        + "<!-- doc-lint: allow R4 -->\n- Bad: `tests/test_bad_leak.py`\n"
        + "<!-- doc-lint: allow R11 -->\n- Waived: `tests/test_ok_waived.py`\n",
    )
    rs_r11, _ = _assert_parity(["docs/tdq/spec/2026-12-08-2113-r11.md"], tmp_path)
    assert rs_r11.returncode == 1 and len(rs_r11.stdout.splitlines()) == 1 and "[R11]" in rs_r11.stdout

    qc_no_tmpl = _write(
        tmp_path,
        "skills/tdq-qc-report/SKILL.md",
        "---\nname: tdq-qc-report\n---\n\n# QC\n\n## Steps\n1. Present summary in plain chat.\n\nDone when: ok.\nNext step: stop.\n",
    )
    rs_qc, _ = _assert_parity([str(qc_no_tmpl)], tmp_path)
    assert rs_qc.returncode == 1 and "[R7]" in rs_qc.stdout


def test_parity_p1_en_i18n_and_v242_plan_checks(tmp_path: Path) -> None:
    """Parity for EN R8/R10/R16/R19, --pair USE, and >= OPT_V242_MOC dummy Test:/Ownership Map."""
    en_spec = _write(
        tmp_path,
        "docs/tdq/spec/2026-12-08-2113-en-ok.md",
        "# SPEC — English Spec\n\nDate: 2026-12-08 · Lane: full · Work kind: build\n\n"
        "> **Plain summary:** Short English summary describing the architectural design cleanly.\n\n"
        "## 1. Goal\n- Clear goal.\n\n"
        "## 1b. Roadmap\n| Step | Run? | Why |\n|---|---|---|\n"
        "| Research | YES | Checked codebase |\n| Interview | SKIP | Scope locked |\n\n"
        "## 2b. Module Boundaries\n| Mod | Files | Deps | Out |\n|---|---|---|---|\n| core | `a.py` | none | 1 |\n\n"
        "## 3b. Capabilities\n| Skill | Source | Verdict | Reason |\n|---|---|---|---|\n"
        "| `dataviz` | user | USE | charts |\n| `bg` | plugin | BACKGROUND | active |\n"
        "| `other` | user | NO | different domain |\n"
        "| Remaining | Brief | BACKGROUND/NO | see Brief capability table |\n\n"
        "## 6. QC\n| # | Item | Pass condition | Measured before | Fallback |\n|---|---|---|---|---|\n"
        "| Q1 | Speed | <= 10 ms | 20 ms | cache |\n\n## 7. Open Questions\nNo open questions.\n",
    )
    assert _assert_parity([str(en_spec)], tmp_path)[0].returncode == 0

    bad_plan_body = (
        "# PLAN — Post-Cutoff\n\nNgày: 2026-12-08 · Lane: full\n\n"
        "> **Tóm tắt dễ hiểu:** Kế hoạch kiểm thử các quy tắc mới rõ ràng và ngắn gọn.\n\n"
        "## Phân bổ Model & Effort\n| Pha |\n|---|\n| implement / qc / report |\n\n"
        "## Cụm song song\nMột cụm.\n\n"
        "## Ownership Map\n| Contract | Owner | Users |\n|---|---|---|\n"
        "| `c1` | `src/a.py` | `T1.2` |\n| `c2` | `src/b.py` (`T9.9`) | `T1.1` |\n\n"
        "- [ ] **T1.1** A — Test: `:`\n  - Req: `§1` · Ngoài phạm vi: `GIỮ NGUYÊN` x\n"
        "  - Chạm: `src/a.py`\n  - Giao tiếp: Produces: `c1`\n  - Neo & Công cụ: `Edit` `src/a.py`\n"
        "  - Trước → Sau: a -> b\n  - Tiêu chí chấp nhận (EARS): KHI x, HỆ THỐNG PHẢI y\n"
        "  - Logic: run\n  - Ca góc hiểm & Assert: `assert x == 1`\n"
        "- [ ] **T1.2** B — Test: `echo ok && exit 0`\n  - Req: `§2` · Ngoài phạm vi: `GIỮ NGUYÊN` x\n"
        "  - Chạm: `src/b.py`\n  - Giao tiếp: Consumes: `c1` | Produces: `c2`\n  - Neo & Công cụ: `Edit` `src/b.py`\n"
        "  - Trước → Sau: a -> b\n  - Tiêu chí chấp nhận (EARS): KHI x, HỆ THỐNG PHẢI y\n"
        "  - Logic: run\n  - Ca góc hiểm & Assert: `assert y == 1`\n"
    )
    _write(tmp_path, "docs/tdq/plan/2026-12-08-2113-bad-p.md", bad_plan_body)
    rs_bad_p, _ = _assert_parity(["docs/tdq/plan/2026-12-08-2113-bad-p.md"], tmp_path)
    assert rs_bad_p.returncode == 1 and len([l for l in rs_bad_p.stdout.splitlines() if "[R15]" in l]) == 4

    _write(tmp_path, "docs/tdq/plan/2026-12-08-1231-pre-p.md", bad_plan_body)
    assert _assert_parity(["docs/tdq/plan/2026-12-08-1231-pre-p.md"], tmp_path)[0].returncode == 0


def test_parity_p1_en_pair_use_verdict(tmp_path: Path) -> None:
    """Parity for `--pair` on English §3b `USE` / `BACKGROUND` / `NO` verdicts."""
    pair_spec = _write(
        tmp_path,
        "docs/tdq/spec/2026-12-08-2113-pair-en.md",
        "# SPEC\n\nDate: 2026-12-08 · Lane: full\n\n"
        "> **Plain summary:** Short English summary describing the architectural design cleanly.\n\n"
        "## 3b. Capabilities\n| Skill | Source | Verdict | Reason |\n|---|---|---|---|\n"
        "| `dataviz` | user | USE | charts |\n| `bg` | plugin | BACKGROUND | active |\n",
    )
    plan_text = (
        "# PLAN — Pair EN\n\nNgày: 2026-12-08 · Lane: full\n\n"
        "> **Tóm tắt dễ hiểu:** Kế hoạch đối khớp hợp đồng tiếng Anh ngắn gọn.\n\n"
        "## Phân bổ Model & Effort\n| Pha |\n|---|\n| implement / qc / report |\n\n"
        "## Cụm song song\nMột cụm.\n\n"
        "- [ ] **T1.1** Chart — Test: `pytest -q`\n"
        "  - Dùng: `dataviz`\n  - Để: chart\n  - Ra: `a.svg`\n  - Kiểm: `test -f a.svg`\n  - Không dùng cho: text\n"
        "  - Req: `§1` · Ngoài phạm vi: `GIỮ NGUYÊN` x\n  - Chạm: `src/a.py`\n  - Neo & Công cụ: `Edit` `src/a.py`\n"
        "  - Trước → Sau: a -> b\n  - Tiêu chí chấp nhận (EARS): KHI x, HỆ THỐNG PHẢI y\n"
        "  - Logic: run\n  - Ca góc hiểm & Assert: `assert x == 1`\n"
    )
    ok_pair_plan = _write(tmp_path, "docs/tdq/plan/2026-12-08-2113-pair-ok.md", plan_text)
    assert _assert_parity(["--pair", str(pair_spec), str(ok_pair_plan)], tmp_path)[0].returncode == 0
    bad_pair_plan = _write(
        tmp_path,
        "docs/tdq/plan/2026-12-08-2113-pair-bad.md",
        plan_text.replace("  - Dùng: `dataviz`\n", ""),
    )
    assert _assert_parity(["--pair", str(pair_spec), str(bad_pair_plan)], tmp_path)[0].returncode == 1
