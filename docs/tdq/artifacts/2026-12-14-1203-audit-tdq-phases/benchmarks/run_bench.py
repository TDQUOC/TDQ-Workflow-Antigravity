#!/usr/bin/env python3
"""Isolated TDQ v2.7.0 benchmark runner, timing.jsonl & QC miner, and --verify-only checker."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tempfile
import time
from typing import Any


def find_repo_root(start: Path | None = None) -> Path:
    """Locate repository root containing hooks/rust/tdq-dispatch."""
    cur = (start or Path(__file__).resolve()).resolve()
    for candidate in (cur, *cur.parents):
        if (candidate / "hooks" / "rust" / "tdq-dispatch").is_dir():
            return candidate
    raise RuntimeError("Could not locate TDQ repository root")


def percentile(sorted_vals: list[float], pct: float) -> float:
    """Compute linear-interpolated percentile on sorted values."""
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    idx = pct * (len(sorted_vals) - 1)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return float(sorted_vals[lo])
    frac = idx - lo
    return float(sorted_vals[lo] + frac * (sorted_vals[hi] - sorted_vals[lo]))


def summarize_ms(
    samples_ms: list[float],
    rcs: list[int],
    expected_rc: int | list[int],
    measurement_mode: str,
) -> dict[str, Any]:
    """Compute min/med/p95/max/mean statistics in milliseconds with measurement mode."""
    ordered = sorted(samples_ms)
    exp = [expected_rc] if isinstance(expected_rc, int) else list(expected_rc)
    return {
        "measurement_mode": measurement_mode,
        "n": len(samples_ms),
        "expected_rc": exp,
        "rc_all_expected": all(r in exp for r in rcs),
        "observed_rcs": sorted(set(rcs)),
        "min_ms": round(ordered[0], 3),
        "med_ms": round(statistics.median(ordered), 3),
        "p95_ms": round(percentile(ordered, 0.95), 3),
        "max_ms": round(ordered[-1], 3),
        "mean_ms": round(statistics.mean(ordered), 3),
        "first_run_ms": round(samples_ms[0], 3),
        "samples_ms": [round(v, 3) for v in samples_ms],
    }


def _fixture_docs(slug: str) -> tuple[str, str, str]:
    """Return valid SDD 2.0 brief, spec, and plan markdown for isolated PreToolUse benchmarking."""
    brief = (
        "# BRIEF — Bench Fixture\n\n"
        "## Nguyên văn\nIsolated benchmark fixture for PreToolUse allow/deny latency.\n\n"
        "### B3\nScope: isolated build workspace verifying Chạm: scope allow and deny.\n\n"
        "### Giả định & Bẫy\n"
        "- Isolated temp workspace prevents repo mutation.\n"
        "- File scope guard enforces Chạm: against spec-ledger allowed_files.\n\n"
        "## Hỏi đáp\n"
        "<!-- interview-skip: deterministic — isolated benchmark fixture without interactive user session -->\n"
        "- **Q1 (Phạm vi):** Chỉ đo trên file `src/allowed.py`? -> **Đáp:** Đúng.\n"
    )
    spec = (
        f"# SPEC — Bench Fixture\n\nNgày: 2026-12-14 · Bản: 1.0 · Brief: ../brief/{slug}.md\n"
        "Lane: full · Work kind: build · Trạng thái: CHỜ DUYỆT\n\n"
        "> **Tóm tắt dễ hiểu:** Đặc tả thử nghiệm giúp đo độ trễ bộ gác ghi tệp trong thư mục cô lập.\n\n"
        "## 1. Mục tiêu & phạm vi\n- Trong phạm vi: đo bộ gác.\n- Ngoài phạm vi: mã sản phẩm.\n\n"
        "## 1b. Lộ trình\n| Bước | Chạy? | Vì sao |\n|---|---|---|\n"
        "| Research | BỎ | nội bộ |\n| Interview | BỎ | deterministic |\n"
        "| PRE-SPEC-UX-AUDIT | CÓ | PASS |\n| QC độc lập | CÓ | đo chuẩn |\n\n"
        "## 1c. Hoàn chỉnh MVP\nArchetype: A1: cli-tool\n"
        "| ID | Hạng mục | Trạng thái | Tiêu chí EARS | Oracle | Đối chiếu |\n|---|---|---|---|---|---|\n"
        "| M1 | Cổng đọc ghi cơ bản | INCLUDED | KHI chạy PHẢI quyết định đúng | Example-GWT | §2#1 |\n"
        "| M2 | An toàn lỗi phạm vi và khôi phục | INCLUDED | NẾU LỖI ngoài phạm vi PHẢI chặn fail-closed | Example-GWT | §2#1 |\n"
        "| M3 | Xuất kết quả đo | INCLUDED | LUÔN bảo đảm ghi đúng định dạng | Metric | §2#1 |\n\n"
        "## 2. Đầu ra cụ thể\n| # | Đầu ra | Vị trí | Xong |\n|---|---|---|---|\n| 1 | Module | `src/allowed.py` | PASS |\n\n"
        "## 2b. Ranh giới module\n- Đổi: `src/allowed.py`.\n- Không chạm: `src/outside_cham.py`.\n\n"
        "## 3. Cách tiếp cận & lý do\n- **Delta:** `NEW bench`\n- **Drivers:** benchmark.\n"
        "- **Options & Outcome:** giữ đơn giản.\n- **Consequences:** cô lập sạch.\n\n"
        "## 3b. Năng lực & công cụ\n| Skill | Nguồn | Phán quyết | Lý do |\n|---|---|---|---|\n"
        "| `tdq-deep` | repo | DÙNG | chuẩn |\n\n"
        "## 5. Ràng buộc & rủi ro\n- Bám `K-1`..`K-5`.\n\n"
        "## 6. QC & Definition of Done\n| # | Hạng mục | PASS | Đo trước | Dự phòng |\n|---|---|---|---|---|\n"
        "| Q1 | Kiểm thử | exit 0 | 5 ms | kiểm lại |\n\n## 7. Câu hỏi còn mở\n(RỖNG)\n"
    )
    plan = (
        f"# PLAN — Bench Fixture\n\nNgày: 2026-12-14 · Spec: ../spec/{slug}.md\n"
        "Mode thực thi: main — inline\n\n"
        "> **Tóm tắt dễ hiểu:** Kế hoạch một tác vụ dùng để đo kiểm chứng bộ gác trong thư mục tạm.\n\n"
        "## Phân bổ Model & Effort\n| Pha | Vai trò | Model | Effort |\n|---|---|---|---|\n"
        "| implement | main | inherit | high |\n| qc | tdq-qc-tester | inherit | high |\n"
        "| report | coordinator | inherit | high |\n\n"
        "## Thiết kế Trước vs Sau\n| Khía cạnh | Trước | Sau |\n|---|---|---|\n| Đo | Chưa | Đã đo |\n\n"
        "## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng\n| Hợp đồng | Sở hữu | Tiêu thụ |\n|---|---|---|\n| bench | T1.1 | Q1 |\n\n"
        "## P1\n- [ ] **T1.1** (e5m) Work — Test: `python3 -B -c \"import pathlib; assert pathlib.Path('src/allowed.py').is_file()\"`\n"
        "  - Req: §1c#M1, §1c#M2, §1c#M3 · Ngoài phạm vi: none\n  - Chạm: `src/allowed.py`\n  - Sinh ra: `src/allowed.py`\n  - Cần: Không\n"
        "  - Giao tiếp: Consumes: a | Produces: b\n  - Neo & Công cụ: Edit `src/allowed.py`\n  - Trước → Sau: a → b\n"
        "  - Tiêu chí chấp nhận (EARS): KHI chạy PHẢI ok\n  - Logic cốt lõi: ok\n  - Ca góc hiểm & Assert: ok\n"
        "  - Dùng: `tdq-deep`\n  - Để: benchmark\n  - Ra: `src/allowed.py`\n  - Kiểm: pass\n  - Không dùng cho: other\n\n"
        "## Cụm song song\n- Một cụm vì chỉ có 1 task cô lập.\n\n"
        "## Definition of Done\n- [ ] Q1 Verify check — `python3 -B -c \"import pathlib; assert pathlib.Path('src/allowed.py').is_file()\"`\n"
    )
    return brief, spec, plan


def create_isolated_workspace(root_dir: Path, bin_path: Path) -> tuple[Path, str, dict[str, str]]:
    """Create a fresh isolated SDD 2.0 build workspace in implement phase."""
    slug = "2026-12-14-1200-bench-demo"
    for rel in ("docs/tdq/brief", "docs/tdq/spec", "docs/tdq/plan", "docs/tdq/artifacts/bench", "src"):
        (root_dir / rel).mkdir(parents=True, exist_ok=True)
    (root_dir / "docs/kien-truc.md").write_text("# Arch\n\n## Đã chốt\n\n- 2026-12-14: demo.\n", encoding="utf-8")
    (root_dir / "src/allowed.py").write_text("x = 1\n", encoding="utf-8")
    (root_dir / "src/outside_cham.py").write_text("y = 2\n", encoding="utf-8")
    brief, spec, plan = _fixture_docs(slug)
    (root_dir / f"docs/tdq/brief/{slug}.md").write_text(brief, encoding="utf-8")
    (root_dir / f"docs/tdq/spec/{slug}.md").write_text(spec, encoding="utf-8")
    (root_dir / f"docs/tdq/plan/{slug}.md").write_text(plan, encoding="utf-8")
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(root_dir),
        "TDQ_LOG": "0",
        "TDQ_PROJECT_DIR": str(root_dir),
        "TDQ_KHOI_TAO_NEN": "0",
        "TDQ_KHONG_CHAM_MAY": "1",
        "TDQ_MEMORY_DIR": str(root_dir / ".mem"),
    }
    setup_cmds = [
        [str(bin_path), "cli", "state", "init", slug, "full", "--bo-qua-lsp", "bench"],
        [str(bin_path), "cli", "state", "set", f"brief_file=docs/tdq/brief/{slug}.md",
         f"spec_file=docs/tdq/spec/{slug}.md", "phase=spec", "--no-ask-reason", "deterministic"],
        [str(bin_path), "cli", "state", "approve", "spec", "--by", "duyet", "--bo-qua-do", "bench", "--bo-qua-archify", "bench"],
        [str(bin_path), "cli", "state", "set", f"plan_file=docs/tdq/plan/{slug}.md", "phase=plan"],
        [str(bin_path), "cli", "state", "approve", "plan", "--mode", "main", "--by", "duyet"],
    ]
    for cmd in setup_cmds:
        subprocess.run(cmd, cwd=str(root_dir), env=env, check=True, capture_output=True, text=True)
    return root_dir, slug, env


def _clean_env(base_env: dict[str, str], cwd: Path) -> dict[str, str]:
    """Return clean isolated environment dictionary without mutating host state."""
    env = dict(base_env)
    env["TDQ_LOG"] = "0"
    env["TDQ_PROJECT_DIR"] = str(cwd)
    env["TDQ_KHOI_TAO_NEN"] = "0"
    env["TDQ_KHONG_CHAM_MAY"] = "1"
    return env


def run_timed_cmd(
    cmd: list[str], cwd: Path, env: dict[str, str], stdin_text: str | None = None
) -> tuple[float, int, str]:
    """Execute one subprocess call and return (elapsed_ms, returncode, stdout)."""
    t0 = time.perf_counter()
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        env=env,
        input=stdin_text,
        stdin=None if stdin_text is not None else subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    dt_ms = (time.perf_counter() - t0) * 1000.0
    return dt_ms, proc.returncode, proc.stdout


def measure_cold_and_warm(
    name: str,
    cmd_builder: Any,
    n_runs: int,
    expected_rc: int | list[int],
    repo_root: Path,
    bin_path: Path,
    use_isolated_cold_ws: bool = False,
    validator: Any = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run n_runs cold subprocesses then 3 warmup + n_runs warm subprocesses."""
    cold_samples: list[float] = []
    cold_rcs: list[int] = []
    with tempfile.TemporaryDirectory(prefix=f"tdq_bench_cold_{name}_") as tmp_base:
        base_p = Path(tmp_base)
        for i in range(n_runs):
            if use_isolated_cold_ws:
                ws, slug, ws_env = create_isolated_workspace(base_p / f"c{i}", bin_path)
                cmd, cwd, env, stdin_text = cmd_builder(ws, slug, ws_env, i)
            else:
                cmd, cwd, env, stdin_text = cmd_builder(repo_root, "2026-12-14-1203-audit-tdq-phases", _clean_env(os.environ, repo_root), i)
            dt_ms, rc, out = run_timed_cmd(cmd, cwd, env, stdin_text)
            if validator is not None:
                validator(out, rc, f"{name}:cold[{i}]")
            cold_samples.append(dt_ms)
            cold_rcs.append(rc)

    warm_samples: list[float] = []
    warm_rcs: list[int] = []
    with tempfile.TemporaryDirectory(prefix=f"tdq_bench_warm_{name}_") as tmp_warm:
        if use_isolated_cold_ws:
            ws, slug, ws_env = create_isolated_workspace(Path(tmp_warm), bin_path)
        else:
            ws, slug, ws_env = repo_root, "2026-12-14-1203-audit-tdq-phases", _clean_env(os.environ, repo_root)
        for w in range(3):
            cmd, cwd, env, stdin_text = cmd_builder(ws, slug, ws_env, w)
            run_timed_cmd(cmd, cwd, env, stdin_text)
        for i in range(n_runs):
            cmd, cwd, env, stdin_text = cmd_builder(ws, slug, ws_env, i + 100)
            dt_ms, rc, out = run_timed_cmd(cmd, cwd, env, stdin_text)
            if validator is not None:
                validator(out, rc, f"{name}:warm[{i}]")
            warm_samples.append(dt_ms)
            warm_rcs.append(rc)

    cold_mode = "isolated-cold" if use_isolated_cold_ws else "no-warmup"
    return (
        summarize_ms(cold_samples, cold_rcs, expected_rc, cold_mode),
        summarize_ms(warm_samples, warm_rcs, expected_rc, "warm"),
    )


def audit_cli_delegate_surface(repo_root: Path, bin_path: Path) -> dict[str, Any]:
    """Inspect cli/mod.rs vs cli/passthrough.rs and probe native vs DELEGATE_EXIT=20 groups."""
    mod_rs = (repo_root / "hooks/rust/tdq-dispatch/src/cli/mod.rs").read_text(encoding="utf-8")
    pass_rs = (repo_root / "hooks/rust/tdq-dispatch/src/cli/passthrough.rs").read_text(encoding="utf-8")
    m_nat = re.search(r"fn dispatch_native_group.*?match group \{(.*?)_ => DELEGATE_EXIT", mod_rs, re.S)
    native_arms = re.findall(r'"([^"]+)"', m_nat.group(1)) if m_nat else []
    m_ps = re.search(r"pub fn script_for_group.*?match group[^{]*\{(.*?)_ => None", pass_rs, re.S)
    script_map_groups = re.findall(r'"([^"]+)"\s*(?:\|\s*"[^"]+"\s*)*=>\s*Some\("([^"]+)"\)', m_ps.group(1)) if m_ps else []
    partial_delegate_groups = ["state", "finish", "lint", "mcp", "domains", "i18n-check", "ccr", "archify", "doc", "timing", "config", "lease", "lsp"]
    pure_native_groups = ["plan", "team", "spec", "verify", "budget", "readiness", "skill", "archify-hash"]
    full_delegate_groups = ["memory", "test", "setup", "vision-diff", "simulate", "bench", "graphify", "devtool-mcp"]
    canonical_total = len(pure_native_groups) + len(partial_delegate_groups) + len(full_delegate_groups)

    probes = {}
    env = _clean_env(os.environ, repo_root)
    for label, subcmd in [
        ("memory_show", ["cli", "memory", "show", "--json"]),
        ("test_so", ["cli", "test", "so", "--json"]),
        ("bench_simulate", ["cli", "bench", "simulate", "--mac-dinh"]),
        ("archify_check", ["cli", "archify", "check"]),
        ("lsp_check", ["cli", "lsp", "check"]),
        ("state_next_legacy_alias", ["cli", "state-next"]),
    ]:
        dt, rc, _ = run_timed_cmd([str(bin_path), *subcmd], repo_root, env)
        probes[label] = {"rc": rc, "delegate_exit_20": rc == 20, "probe_ms": round(dt, 3)}

    return {
        "canonical_total_groups": canonical_total,
        "pure_rust_native_groups": pure_native_groups,
        "partial_rust_with_delegate_20_subcmds": partial_delegate_groups,
        "full_delegate_exit_20_python_groups": full_delegate_groups,
        "pure_native_count": len(pure_native_groups),
        "partial_native_count": len(partial_delegate_groups),
        "full_python_fallback_count": len(full_delegate_groups),
        "full_python_fallback_pct": round(100.0 * len(full_delegate_groups) / canonical_total, 2),
        "rust_handled_group_pct": round(100.0 * (len(pure_native_groups) + len(partial_delegate_groups)) / canonical_total, 2),
        "memory_in_frontdoor_help": "memory      Working memory" in mod_rs,
        "memory_in_dispatch_native_group": "memory" in native_arms,
        "memory_finding": "Listed as first-class group in cli/mod.rs:70 frontdoor_help_text, yet omitted from dispatch_native_group (cli/mod.rs:88-115); 100% DELEGATE_EXIT=20 to scripts/tdq_memory.py despite memory_digest_for_state already existing natively in state_cmd.rs:918.",
        "native_match_tokens_count": len(native_arms),
        "passthrough_script_entries_count": len(script_map_groups),
        "live_cli_delegate_probes": probes,
    }


def build_benchmark_specs(bin_path: Path) -> list[tuple[str, Any, int | list[int], bool, Any]]:
    """Define the 15 benchmark scenarios covering native, PreToolUse, and DELEGATE_EXIT=20 paths."""
    b = str(bin_path)

    def _assert_allow(out: str, rc: int, tag: str) -> None:
        if rc != 0 or '"decision":"allow"' not in out:
            raise AssertionError(f"{tag} expected allow, got rc={rc} out={out[:120]}")

    def _assert_deny(out: str, rc: int, tag: str) -> None:
        if rc != 0 or '"decision":"deny"' not in out:
            raise AssertionError(f"{tag} expected deny, got rc={rc} out={out[:120]}")

    def _assert_rc0(out: str, rc: int, tag: str) -> None:
        if rc != 0:
            raise AssertionError(f"{tag} expected rc=0, got rc={rc} out={out[:120]}")

    def _assert_rc20(out: str, rc: int, tag: str) -> None:
        if rc != 20:
            raise AssertionError(f"{tag} expected rc=20, got rc={rc}")

    return [
        ("state_get", lambda ws, s, env, i: ([b, "tdq", "state", "get"], ws, env, None), 0, True, _assert_rc0),
        ("state_next", lambda ws, s, env, i: ([b, "tdq", "state", "next"], ws, env, None), 0, True, _assert_rc0),
        ("state_next_brief", lambda ws, s, env, i: ([b, "tdq", "state", "next", "--brief"], ws, env, None), 0, True, _assert_rc0),
        ("lint_spec_real", lambda ws, s, env, i: ([b, "tdq", "lint", "docs/tdq/spec/2026-12-14-1203-audit-tdq-phases.md"], ws, env, None), 0, False, _assert_rc0),
        ("lint_plan_real", lambda ws, s, env, i: ([b, "tdq", "lint", "docs/tdq/plan/2026-12-14-1203-audit-tdq-phases.md"], ws, env, None), 0, False, _assert_rc0),
        ("plan_check_all_real", lambda ws, s, env, i: ([b, "tdq", "plan", "--check-all", "docs/tdq/plan/2026-12-14-1203-audit-tdq-phases.md"], ws, env, None), 0, False, _assert_rc0),
        (
            "pre_tool_use_read_docs",
            lambda ws, s, env, i: (
                [b, "--event", "PreToolUse"],
                ws,
                env,
                json.dumps({"conversationId": f"b-{i}", "cwd": str(ws), "toolName": "read_file", "toolInput": {"Path": f"docs/tdq/spec/{s}.md"}}),
            ),
            0,
            True,
            _assert_allow,
        ),
        (
            "pre_tool_use_edit_docs_allow",
            lambda ws, s, env, i: (
                [b, "--event", "PreToolUse", "--profile", "guided", "--edit-guard"],
                ws,
                env,
                json.dumps({"conversationId": f"b-{i}", "cwd": str(ws), "toolName": "edit_file", "toolInput": {"TargetFile": "docs/tdq/artifacts/bench/out.md"}}),
            ),
            0,
            True,
            _assert_allow,
        ),
        (
            "pre_tool_use_edit_outside_cham_deny",
            lambda ws, s, env, i: (
                [b, "--event", "PreToolUse", "--profile", "guided", "--edit-guard"],
                ws,
                env,
                json.dumps({"conversationId": f"b-{i}", "cwd": str(ws), "toolName": "edit_file", "toolInput": {"TargetFile": "src/outside_cham.py"}}),
            ),
            0,
            True,
            _assert_deny,
        ),
        ("delegate_cli_memory_exit20", lambda ws, s, env, i: ([b, "cli", "memory", "show", "--json"], ws, env, None), 20, False, _assert_rc20),
        ("fallback_tdq_memory_show", lambda ws, s, env, i: ([b, "tdq", "memory", "show", "--json"], ws, env, None), 0, False, _assert_rc0),
        ("fallback_tdq_test_so", lambda ws, s, env, i: ([b, "tdq", "test", "so", "--json"], ws, env, None), 0, False, _assert_rc0),
        ("fallback_tdq_bench_simulate", lambda ws, s, env, i: ([b, "tdq", "bench", "simulate", "--mac-dinh"], ws, env, None), 0, False, _assert_rc0),
        ("fallback_tdq_archify_check", lambda ws, s, env, i: ([b, "tdq", "archify", "check"], ws, env, None), 0, False, _assert_rc0),
        ("native_tdq_archify_status", lambda ws, s, env, i: ([b, "tdq", "archify", "status", "--json"], ws, env, None), 0, False, _assert_rc0),
    ]


def _stats_list(vals: list[float]) -> dict[str, Any]:
    """Return min/med/p95/max/mean/sum summary for non-empty numeric values."""
    if not vals:
        return {"count": 0, "sum": 0.0, "min": None, "med": None, "p95": None, "max": None, "mean": None}
    s = sorted(vals)
    return {
        "count": len(s),
        "sum": round(sum(s), 2),
        "min": round(s[0], 2),
        "med": round(statistics.median(s), 2),
        "p95": round(percentile(s, 0.95), 2),
        "max": round(s[-1], 2),
        "mean": round(statistics.mean(s), 2),
    }


def _extract_v2_active(row: dict[str, Any]) -> tuple[float | None, float | None, float | None, float | None]:
    """Return (observed_union_s, api_s, tool_s, unattributed_s) for a v2 timing row."""
    m = row.get("metrics") or {}
    obs = (m.get("observed_union_seconds") or {}).get("seconds")
    api = (m.get("api_request_seconds") or {}).get("seconds")
    tool = (m.get("tool_call_seconds") or {}).get("seconds")
    unattr = (m.get("unattributed_seconds") or {}).get("seconds")
    return obs, api, tool, unattr


def mine_timing_jsonl(repo_root: Path) -> dict[str, Any]:
    """Mine all rows of docs/tdq/timing.jsonl separating schema v1 vs v2."""
    path = repo_root / "docs/tdq/timing.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    v1 = [r for r in rows if r.get("schema_version") != 2]
    v2 = [r for r in rows if r.get("schema_version") == 2]

    def _summarize_v1() -> dict[str, Any]:
        walls = [float(r["treo_tuong_giay"]) for r in v1 if r.get("treo_tuong_giay") is not None]
        models = [float(r["model_giay"]) for r in v1 if r.get("model_giay") is not None]
        wait_vals = [
            max(0.0, float(r["treo_tuong_giay"]) - float(r["model_giay"]))
            for r in v1
            if r.get("treo_tuong_giay") is not None and r.get("model_giay") is not None
        ]
        paired_wall = sum(float(r["treo_tuong_giay"]) for r in v1 if r.get("model_giay") is not None)
        paired_model = sum(models)
        phases: dict[str, dict[str, list[float]]] = {}
        for r in v1:
            for p in r.get("phases", []):
                ph = p.get("phase") or "unknown"
                bucket = phases.setdefault(ph, {"wall": [], "active": []})
                if p.get("treo_tuong_giay") is not None:
                    bucket["wall"].append(float(p["treo_tuong_giay"]))
                if p.get("model_giay") is not None:
                    bucket["active"].append(float(p["model_giay"]))
        phase_summary = {
            ph: {
                "wall_seconds": _stats_list(b["wall"]),
                "active_model_seconds": _stats_list(b["active"]),
                "active_share_of_total_wall_pct": round(100.0 * sum(b["active"]) / sum(b["wall"]), 2) if sum(b["wall"]) > 0 and b["active"] else None,
            }
            for ph, b in sorted(phases.items())
        }
        return {
            "count": len(v1),
            "date_range": [v1[0].get("started_at"), v1[-1].get("started_at")] if v1 else [],
            "rows_with_model_giay": len(models),
            "rows_missing_model_giay": len(v1) - len(models),
            "wall_seconds": _stats_list(walls),
            "active_model_seconds": _stats_list(models),
            "user_wait_approx_seconds": _stats_list(wait_vals),
            "paired_active_pct": round(100.0 * paired_model / paired_wall, 2) if paired_wall > 0 else None,
            "paired_user_wait_pct": round(100.0 * (paired_wall - paired_model) / paired_wall, 2) if paired_wall > 0 else None,
            "phases": phase_summary,
        }

    def _summarize_v2() -> dict[str, Any]:
        walls = [float(r["treo_tuong_giay"]) for r in v2 if r.get("treo_tuong_giay") is not None]
        obs_list, api_list, tool_list, unattr_list, wait_list = [], [], [], [], []
        gate_list, chat_wait_list, chat_turns_list = [], [], []
        paired_wall = 0.0
        paired_obs = 0.0
        md_rows = []
        phases: dict[str, dict[str, list[float]]] = {}
        for r in v2:
            obs, api, tool, unattr = _extract_v2_active(r)
            w = float(r["treo_tuong_giay"]) if r.get("treo_tuong_giay") is not None else None
            if obs is not None:
                obs_list.append(float(obs))
                if w is not None:
                    paired_wall += w
                    paired_obs += float(obs)
                    wait_list.append(max(0.0, w - float(obs)))
            if api is not None:
                api_list.append(float(api))
            if tool is not None:
                tool_list.append(float(tool))
            if unattr is not None:
                unattr_list.append(float(unattr))
            if r.get("user_gate_seconds") is not None:
                gate_list.append(float(r["user_gate_seconds"]))
            if r.get("analyze_chat_wait_sec") is not None:
                chat_wait_list.append(float(r["analyze_chat_wait_sec"]))
            if r.get("analyze_chat_turns") is not None:
                chat_turns_list.append(float(r["analyze_chat_turns"]))
            if "md_to_code" in r:
                md_rows.append({"slug": r.get("slug"), "md_to_code": r["md_to_code"]})
            for p in r.get("phases", []):
                ph = p.get("phase") or "unknown"
                b = phases.setdefault(ph, {"wall": [], "obs": [], "api": [], "tool": [], "unattr": [], "paired_wall": []})
                pw = p.get("treo_tuong_giay")
                if pw is not None:
                    b["wall"].append(float(pw))
                p_obs, p_api, p_tool, p_unattr = _extract_v2_active(p)
                if p_obs is not None:
                    b["obs"].append(float(p_obs))
                    if pw is not None:
                        b["paired_wall"].append(float(pw))
                if p_api is not None:
                    b["api"].append(float(p_api))
                if p_tool is not None:
                    b["tool"].append(float(p_tool))
                if p_unattr is not None:
                    b["unattr"].append(float(p_unattr))
        phase_summary = {}
        for ph, b in sorted(phases.items()):
            pw_sum = sum(b["paired_wall"])
            obs_sum = sum(b["obs"])
            phase_summary[ph] = {
                "wall_seconds": _stats_list(b["wall"]),
                "observed_active_seconds": _stats_list(b["obs"]),
                "api_request_seconds": _stats_list(b["api"]),
                "tool_call_seconds": _stats_list(b["tool"]),
                "unattributed_seconds": _stats_list(b["unattr"]),
                "paired_active_pct": round(100.0 * obs_sum / pw_sum, 2) if pw_sum > 0 and b["obs"] else None,
                "paired_wait_or_unattributed_pct": round(100.0 * max(0.0, pw_sum - obs_sum) / pw_sum, 2) if pw_sum > 0 and b["obs"] else None,
            }
        return {
            "count": len(v2),
            "date_range": [v2[0].get("started_at"), v2[-1].get("started_at")] if v2 else [],
            "rows_with_model_giay_non_null": sum(1 for r in v2 if r.get("model_giay") is not None),
            "rows_with_observed_union_seconds": len(obs_list),
            "rows_missing_active_seconds": len(v2) - len(obs_list),
            "rows_missing_active_pct": round(100.0 * (len(v2) - len(obs_list)) / len(v2), 2) if v2 else 0.0,
            "rows_with_user_gate_seconds": len(gate_list),
            "rows_with_analyze_chat_fields": len(chat_wait_list),
            "wall_seconds": _stats_list(walls),
            "observed_union_seconds": _stats_list(obs_list),
            "api_request_seconds": _stats_list(api_list),
            "tool_call_seconds": _stats_list(tool_list),
            "unattributed_or_user_wait_seconds": _stats_list(wait_list),
            "user_gate_seconds": _stats_list(gate_list),
            "analyze_chat_wait_sec": _stats_list(chat_wait_list),
            "analyze_chat_turns": _stats_list(chat_turns_list),
            "paired_active_pct": round(100.0 * paired_obs / paired_wall, 2) if paired_wall > 0 else None,
            "paired_user_wait_or_unattributed_pct": round(100.0 * max(0.0, paired_wall - paired_obs) / paired_wall, 2) if paired_wall > 0 else None,
            "md_to_code_rows_count": len(md_rows),
            "md_to_code_rows": md_rows,
            "phases": phase_summary,
        }

    return {
        "total_rows": len(rows),
        "v1": _summarize_v1(),
        "v2": _summarize_v2(),
    }


_QC_ZERO_NEG_RE = re.compile(
    r"(?i)(?:\b0\s*(?:HIGH|MEDIUM|CRITICAL|LOW|defect|defects|khuyết|khiếm khuyết|error|errors|issue|issues|lỗi|fail|warning|warnings|finding|findings|drift|lỗ\s*hổng|hồi\s*quy)\b"
    r"|không\s+(?:có|phát hiện|tìm thấy|còn)\s+(?:hạng mục\s+)?(?:FAIL|lỗi|khiếm khuyết|lỗ\s*hổng|defect)"
    r"|DEFECTS:\s*None|PASS\s+toàn bộ|0\s*lỗ\s*hổng)"
)
_QC_PASS_ROW_RE = re.compile(r"^\|\s*.*\|\s*(?:\*\*)?PASS(?:\*\*)?\s*(?:\([^)]*\))?\s*\|\s*$")
_QC_HEADER_PASSFAIL_RE = re.compile(r"PASS\s*/\s*FAIL")


def _extract_qc_header_block(lines: list[str]) -> str:
    """Return top metadata lines before the first markdown table or section heading."""
    meta = []
    for line in lines[:10]:
        if line.lstrip().startswith("|") or line.startswith("## "):
            break
        meta.append(line)
    return "\n".join(meta)


def _categorize_qc_defects(defect_blob: str, defect_cats: Counter[str]) -> None:
    """Accumulate recurring defect category hits from filtered defect lines."""
    if re.search(r"doc_lint|r\d{1,2}\b|40\s*từ|50\s*từ|i18n|mục lục|doc_index|crlf|bảng|markdown|trình bày", defect_blob):
        defect_cats["doc_lint_formatting_i18n"] += 1
    if re.search(r"fail-closed|injection|bypass|symlink|wildcard|traversal|sandbox|guard|leak|security|red-?team|bảo mật|chặn|scope|nhanh_goc|writable_via_set", defect_blob):
        defect_cats["security_fail_closed_guardrails"] += 1
    if re.search(r"test.*fail|flaky|timeout|xdist|worker|mock|assert|chưa có test|thiếu test|coverage|đỏ", defect_blob):
        defect_cats["test_suite_coverage_or_flaky"] += 1
    if re.search(r"parity|rust.*python|python.*rust|lệch|drift|mirror|sync_plugin|6 bề mặt", defect_blob):
        defect_cats["rust_python_or_surface_parity"] += 1
    if re.search(r"thiếu.*deliverable|dod|spec.*drift|chưa gắn|lệch.*spec|contract|schema|readme", defect_blob):
        defect_cats["spec_dod_contract_drift"] += 1
    if re.search(r"50\s*(?:loc|dòng)|qc-?f4|dead code|clean code|trùng|duplicate|except:\s*pass|nuốt lỗi|vượt ngưỡng\s*50", defect_blob):
        defect_cats["clean_code_loc50_error_handling"] += 1
    if re.search(r"archify|manifest|stale|hologram|drilldown|mermaid|spine", defect_blob):
        defect_cats["archify_manifest_diagram"] += 1
    if re.search(r"\.pyc|__pycache__|token.?budget|vượt.*byte|vượt.*token|ngân sách", defect_blob):
        defect_cats["hygiene_pyc_token_budget"] += 1


def mine_qc_archive(repo_root: Path) -> dict[str, Any]:
    """Scan historical docs/tdq/qc/*.md reports (excluding active in-flight request) for yield and defects."""
    all_qc_files = sorted((repo_root / "docs/tdq/qc").glob("*.md"))
    state_path = repo_root / "docs/tdq/state.json"
    active_slug = ""
    if state_path.is_file():
        active_slug = str(json.loads(state_path.read_text(encoding="utf-8")).get("active_request") or "").strip()
    excluded_files = [f.name for f in all_qc_files if active_slug and f.stem == active_slug]
    qc_files = [f for f in all_qc_files if not (active_slug and f.stem == active_slug)]
    round_counts: Counter[str] = Counter()
    defect_cats: Counter[str] = Counter()
    rework_files: list[str] = []
    clean_first_pass: list[str] = []

    for f in qc_files:
        txt = f.read_text(encoding="utf-8", errors="replace")
        lines = txt.splitlines()
        hdr = _extract_qc_header_block(lines)
        r_hdr = [int(x) for x in re.findall(r"(?:Vòng|vòng|Round|round)\s*[:#]?\s*([1-9]\d*)", hdr)]
        r_sec = [int(x) for x in re.findall(r"(?m)^(?:#{1,4}\s+.*|[-*]\s+\*\*|\*\*)(?:Vòng|vòng|Round|round)\s*[:#]?\s*([1-9]\d*)", txt)]
        txt_no_bt = re.sub(r"`[^`\n]+`", "", txt)
        r_qcn = [int(x) for x in re.findall(r"\bQC([1-9])\.\d+\b", txt_no_bt)]
        r_phrase = [int(x) for x in re.findall(r"(?:Vòng|vòng|Round|round)\s+([1-9])\s*(?:\(|:|—|–|-|FAIL|PASS|→|->)", txt_no_bt)]
        all_r = r_hdr + r_sec + r_qcn + r_phrase
        max_r = max(all_r) if all_r else None
        round_counts[f"round_{max_r}" if max_r is not None else "unspecified"] += 1

        r1_fail = False
        for line in lines:
            l_no_bt = re.sub(r"`[^`\n]+`", "", line)
            if _QC_HEADER_PASSFAIL_RE.search(line):
                continue
            if _QC_PASS_ROW_RE.match(line.strip()) and not re.search(r"(?i)(?:vòng\s*1[^|\n]{0,40}fail|QC1\.\d+|vòng\s*2|round\s*2)", l_no_bt):
                continue
            cleaned_r1 = _QC_ZERO_NEG_RE.sub("", l_no_bt)
            if re.search(
                r"(?i)(?:vòng\s*1[^.\n]{0,80}(?:\bFAIL\b|thất bại|cần sửa|không đạt|reject|\b[1-9]\d*\s*(?:lỗi|khiếm khuyết|HIGH|MEDIUM))"
                r"|\bFAIL\b\s+(?:ở\s+)?vòng\s*1|lượt\s+đầu\s+(?:\bFAIL\b|lỗi)|round\s*1[^.\n]{0,60}\bFAIL\b"
                r"|QC1\.\d+|vòng\s*2|round\s*2|vòng\s*3|vòng\s*4)",
                cleaned_r1,
            ):
                r1_fail = True
                break

        if r1_fail or (max_r is not None and max_r >= 2):
            rework_files.append(f.name)
            defect_lines = []
            for line in lines:
                s = line.strip()
                if _QC_HEADER_PASSFAIL_RE.search(s):
                    continue
                if _QC_PASS_ROW_RE.match(s) and not re.search(r"(?i)(?:QC[1-4]\.\d+|vòng\s*1[^|\n]{0,40}(?:fail|lỗi|đỏ|sửa))", line):
                    continue
                cleaned = _QC_ZERO_NEG_RE.sub("", line)
                if re.search(r"(?i)(?:\bFAIL\b|CẦN SỬA|QC[1-4]\.\d+|\bVá\b|phát hiện\s+[1-9]|phát hiện\s+lỗi|khiếm khuyết|thất bại|\bHIGH\b|\bMEDIUM\b|vòng\s*1[^.\n]{0,40}lỗi|lượt\s+đầu)", cleaned):
                    defect_lines.append(cleaned)
            _categorize_qc_defects("\n".join(defect_lines).lower(), defect_cats)
        else:
            clean_first_pass.append(f.name)

    total = len(qc_files)
    multi_round_explicit = sum(v for k, v in round_counts.items() if k in ("round_2", "round_3", "round_4"))
    return {
        "total_files": total,
        "on_disk_total_files": len(all_qc_files),
        "excluded_in_flight_files": excluded_files,
        "clean_first_pass_count": len(clean_first_pass),
        "clean_first_pass_yield_pct": round(100.0 * len(clean_first_pass) / total, 2) if total else 0.0,
        "rework_or_multi_round_count": len(rework_files),
        "rework_or_multi_round_pct": round(100.0 * len(rework_files) / total, 2) if total else 0.0,
        "explicit_multi_round_count": multi_round_explicit,
        "explicit_multi_round_pct": round(100.0 * multi_round_explicit / total, 2) if total else 0.0,
        "max_round_distribution": dict(sorted(round_counts.items())),
        "top_recurring_defect_groups": [
            {"category": k, "files_affected": v, "pct_of_rework_files": round(100.0 * v / len(rework_files), 2)}
            for k, v in defect_cats.most_common()
        ],
    }


def run_full(repo_root: Path, out_dir: Path, n_runs: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run full benchmark suite + timing.jsonl & QC archive mining and persist JSON artifacts."""
    bin_path = repo_root / "plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64"
    if not bin_path.is_file():
        raise FileNotFoundError(f"Missing binary: {bin_path}")

    git_head = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=str(repo_root), text=True).strip()
    specs = build_benchmark_specs(bin_path)
    cold_res: dict[str, Any] = {}
    warm_res: dict[str, Any] = {}
    for name, builder, exp_rc, iso_cold, validator in specs:
        c_stat, w_stat = measure_cold_and_warm(name, builder, n_runs, exp_rc, repo_root, bin_path, iso_cold, validator)
        cold_res[name] = c_stat
        warm_res[name] = w_stat

    # Verify `tdq state show` explicitly fails because CLI expects `tdq state get`.
    _, state_show_rc, _ = run_timed_cmd([str(bin_path), "tdq", "state", "show"], repo_root, _clean_env(os.environ, repo_root))

    deny_cold = cold_res["pre_tool_use_edit_outside_cham_deny"]
    deny_warm = warm_res["pre_tool_use_edit_outside_cham_deny"]
    warm_samples = deny_warm["samples_ms"]
    half = len(warm_samples) // 2
    warm_deny_streak_note = {
        "cold_med_ms": deny_cold["med_ms"],
        "warm_med_ms": deny_warm["med_ms"],
        "warm_p95_ms": deny_warm["p95_ms"],
        "warm_max_ms": deny_warm["max_ms"],
        "warm_vs_cold_med_ratio": round(deny_warm["med_ms"] / deny_cold["med_ms"], 2) if deny_cold["med_ms"] else None,
        "warm_early_half_med_ms": round(statistics.median(warm_samples[:half]), 3),
        "warm_late_half_med_ms": round(statistics.median(warm_samples[half:]), 3),
        "cause": "Repeated denies in the same workspace trigger deny_with_block -> append_turn_row (storage.rs:925-928) writing turns-<sid>.jsonl under sidecar lock and accumulating .tdq-runtime files, whereas allow skips append_turn_row.",
    }

    delegate_info = audit_cli_delegate_surface(repo_root, bin_path)
    bench_payload = {
        "schema": "tdq-audit-bench/v1",
        "commit": git_head,
        "binary": "plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64",
        "binary_bytes": bin_path.stat().st_size,
        "platform": sys.platform,
        "machine": os.uname().machine if hasattr(os, "uname") else "unknown",
        "n_runs": n_runs,
        "methodology": {
            "isolated-cold": f"6/15 stateful workspace/hook commands (use_isolated_cold_ws=True): n={n_runs} sequential subprocesses each against a freshly built temporary SDD 2.0 directory (uncached state/spec/plan/runtime inodes) with no prior warmup; first_run_ms records iteration 0.",
            "no-warmup": f"9/15 read-only repo-level / fallback commands (use_isolated_cold_ws=False): n={n_runs} sequential fresh subprocesses executed before any warmup loop against the shared repo; first_run_ms captures the first uncached invocation while iterations 2..n benefit from OS file/page cache.",
            "warm": f"3 discarded warmup invocations followed by n={n_runs} sequential runs in the warmed directory.",
            "os_note": "Unprivileged macOS cannot purge kernel VM page cache across repeated invocations of the 3.83 MB binary without root; isolated-cold vs no-warmup are explicitly labeled per benchmark entry.",
            "state_show_note": f"`tdq state show` does not exist in state_cmd.rs (observed rc={state_show_rc}); `tdq state get` is the read command benchmarked here.",
        },
        "warm_deny_streak_analysis": warm_deny_streak_note,
        "cold": cold_res,
        "warm": warm_res,
        "delegate_exit_20": delegate_info,
    }

    timing_summary = mine_timing_jsonl(repo_root)
    qc_summary = mine_qc_archive(repo_root)
    timing_qc_payload = {
        "schema": "tdq-audit-timing-qc/v1",
        "commit": git_head,
        "total_rows": timing_summary["total_rows"],
        "timing_jsonl": timing_summary,
        "qc_archive": qc_summary,
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "bench_results.json").write_text(json.dumps(bench_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out_dir / "timing_qc_summary.json").write_text(json.dumps(timing_qc_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return bench_payload, timing_qc_payload


def run_verify_only(repo_root: Path, out_dir: Path) -> int:
    """Fast verification for QC loop: assert saved JSON contracts + run n=20 live probe + check hygiene."""
    bench_file = out_dir / "bench_results.json"
    timing_file = out_dir / "timing_qc_summary.json"
    if not bench_file.is_file() or not timing_file.is_file():
        print("FAIL: missing bench_results.json or timing_qc_summary.json", file=sys.stderr)
        return 1
    b = json.loads(bench_file.read_text(encoding="utf-8"))
    t = json.loads(timing_file.read_text(encoding="utf-8"))
    assert b.get("n_runs", 0) >= 20, f"n_runs={b.get('n_runs')} < 20"
    assert "cold" in b and "warm" in b and "delegate_exit_20" in b
    assert len(b["cold"]) >= 12 and len(b["warm"]) >= 12
    for grp in ("cold", "warm"):
        for k, v in b[grp].items():
            assert v["n"] >= 20 and v["rc_all_expected"] is True, f"{grp}.{k} invariant failed"
    assert t.get("total_rows") == 235, f"total_rows={t.get('total_rows')}"
    assert t["timing_jsonl"]["v1"]["count"] + t["timing_jsonl"]["v2"]["count"] == 235
    assert t["qc_archive"]["total_files"] >= 219

    # Live n=20 spot-check on PreToolUse allow/deny + DELEGATE_EXIT=20 in isolated tempdir
    bin_path = repo_root / "plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64"
    with tempfile.TemporaryDirectory(prefix="tdq_bench_verify_") as tmp:
        ws, slug, ws_env = create_isolated_workspace(Path(tmp), bin_path)
        allow_ms, deny_ms, mem_ms = [], [], []
        for i in range(20):
            p_allow = json.dumps({"conversationId": f"v-{i}", "cwd": str(ws), "toolName": "edit_file", "toolInput": {"TargetFile": "docs/tdq/artifacts/bench/out.md"}})
            dt_a, rc_a, out_a = run_timed_cmd([str(bin_path), "--event", "PreToolUse", "--profile", "guided", "--edit-guard"], ws, ws_env, p_allow)
            assert rc_a == 0 and '"decision":"allow"' in out_a, f"verify allow failed: {out_a}"
            allow_ms.append(dt_a)

            p_deny = json.dumps({"conversationId": f"v-{i}", "cwd": str(ws), "toolName": "edit_file", "toolInput": {"TargetFile": "src/outside_cham.py"}})
            dt_d, rc_d, out_d = run_timed_cmd([str(bin_path), "--event", "PreToolUse", "--profile", "guided", "--edit-guard"], ws, ws_env, p_deny)
            assert rc_d == 0 and '"decision":"deny"' in out_d, f"verify deny failed: {out_d}"
            deny_ms.append(dt_d)

            dt_m, rc_m, _ = run_timed_cmd([str(bin_path), "cli", "memory", "show", "--json"], repo_root, _clean_env(os.environ, repo_root))
            assert rc_m == 20, f"expected DELEGATE_EXIT=20, got {rc_m}"
            mem_ms.append(dt_m)

    assert not list(Path("/tmp").glob("tdq_bench_*")), "temp dirs leaked in /tmp"
    summary = {
        "verify_only": True,
        "status": "PASS",
        "saved_n_runs": b["n_runs"],
        "timing_total_rows": t["total_rows"],
        "qc_total_files": t["qc_archive"]["total_files"],
        "live_probe_n": 20,
        "live_pre_tool_allow_med_ms": round(statistics.median(allow_ms), 3),
        "live_pre_tool_deny_med_ms": round(statistics.median(deny_ms), 3),
        "live_delegate_exit_20_med_ms": round(statistics.median(mem_ms), 3),
    }
    print(json.dumps(summary, indent=2))
    return 0


def main() -> int:
    """CLI entrypoint for isolated TDQ benchmark and timing/QC verification."""
    parser = argparse.ArgumentParser(description="TDQ v2.7.0 isolated benchmark & timing/QC miner.")
    parser.add_argument("--n-runs", type=int, default=20, help="Number of cold and warm iterations (min 20)")
    parser.add_argument("--verify-only", action="store_true", help="Validate saved outputs and run quick n=20 live probe")
    args = parser.parse_args()
    if args.n_runs < 20:
        raise ValueError("--n-runs must be >= 20")
    repo_root = find_repo_root()
    out_dir = Path(__file__).resolve().parent
    if args.verify_only:
        return run_verify_only(repo_root, out_dir)
    bench_payload, timing_qc_payload = run_full(repo_root, out_dir, args.n_runs)
    print(
        json.dumps(
            {
                "status": "OK",
                "n_runs": bench_payload["n_runs"],
                "benchmarks": len(bench_payload["cold"]),
                "timing_rows": timing_qc_payload["total_rows"],
                "qc_files": timing_qc_payload["qc_archive"]["total_files"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
