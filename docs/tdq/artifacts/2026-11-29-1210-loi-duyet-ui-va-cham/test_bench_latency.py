"""Unit and integration tests for ``bench_latency.py``."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

ARTIFACT_DIR = Path(__file__).resolve().parent
BENCH_PATH = ARTIFACT_DIR / "bench_latency.py"
ISO_LOG_RE = re.compile(
    r"^\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:[+-]\d{2}:\d{2}|Z)?\]\s+bench_latency:\s+.+$",
    re.MULTILINE,
)


def _load_bench_module() -> ModuleType:
    """Import bench_latency.py directly by path without mutating sys.path."""
    spec = importlib.util.spec_from_file_location("tdq_bench_latency_under_test", BENCH_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _run_log_probe(tdq_log: str, message: str) -> subprocess.CompletedProcess[bytes]:
    """Run a clean Python subprocess invoking bench_latency._log with TDQ_LOG set."""
    code = (
        "import importlib.util\n"
        f"spec = importlib.util.spec_from_file_location('bl', {str(BENCH_PATH)!r})\n"
        "mod = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(mod)\n"
        "mod._configure_utf8_stdio()\n"
        f"mod._log({message!r})\n"
    )
    env = dict(os.environ, TDQ_LOG=tdq_log)
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-c", code],
        capture_output=True,
        env=env,
        check=False,
    )


def _run_bench_cli(args: list[str], *, tdq_log: str = "0") -> subprocess.CompletedProcess[str]:
    """Execute bench_latency.py CLI in a real subprocess with UTF-8 output."""
    env = dict(os.environ, TDQ_LOG=tdq_log)
    return subprocess.run(
        [sys.executable, "-X", "utf8", str(BENCH_PATH), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        check=False,
    )


def test_summarize_samples_computes_expected_stats() -> None:
    """Verify summary statistics for symmetric, asymmetric, and singleton inputs."""
    bench = _load_bench_module()

    sym = bench.summarize_samples([10.0, 20.0, 30.0])
    assert sym == {
        "count": 3,
        "min_ms": 10.0,
        "median_ms": 20.0,
        "mean_ms": 20.0,
        "p95_ms": 29.0,
        "max_ms": 30.0,
    }

    asym = bench.summarize_samples([100.0, 10.0, 25.0, 5.0, 20.0])
    assert asym == {
        "count": 5,
        "min_ms": 5.0,
        "median_ms": 20.0,
        "mean_ms": 32.0,
        "p95_ms": 85.0,
        "max_ms": 100.0,
    }

    single = bench.summarize_samples([12.3456])
    assert single == {
        "count": 1,
        "min_ms": 12.346,
        "median_ms": 12.346,
        "mean_ms": 12.346,
        "p95_ms": 12.346,
        "max_ms": 12.346,
    }


@pytest.mark.parametrize(
    "bad_samples",
    [
        [],
        [-1.0],
        [5.0, -0.001],
        [float("nan")],
        [1.0, float("nan")],
        [float("inf")],
        [float("-inf")],
        [True],
        [1.0, False],
    ],
)
def test_summarize_samples_rejects_empty_and_invalid_inputs(bad_samples: list[object]) -> None:
    """Ensure summarize_samples raises ValueError for empty, negative, NaN/Inf, or bool values."""
    bench = _load_bench_module()
    with pytest.raises(ValueError):
        bench.summarize_samples(bad_samples)  # type: ignore[arg-type]


def test_tdq_log_toggle_controls_stderr_output() -> None:
    """Verify TDQ_LOG=1 emits ISO-8601 stderr logs and TDQ_LOG=0 writes 0 bytes."""
    enabled = _run_log_probe("1", "probe-enabled")
    assert enabled.returncode == 0
    assert enabled.stdout == b""
    stderr_text = enabled.stderr.decode("utf-8", errors="strict")
    assert "probe-enabled" in stderr_text
    assert ISO_LOG_RE.search(stderr_text), f"unexpected stderr format: {stderr_text!r}"

    disabled = _run_log_probe("0", "probe-disabled")
    assert disabled.returncode == 0
    assert disabled.stdout == b""
    assert disabled.stderr == b""
    assert len(disabled.stderr) == 0


def test_measure_subprocess_runs_command_and_validates_args() -> None:
    """Confirm measure_subprocess measures real subprocess runs and validates bounds."""
    bench = _load_bench_module()
    with pytest.raises(ValueError):
        bench.measure_subprocess([sys.executable, "-c", "pass"], runs=0)
    with pytest.raises(ValueError):
        bench.measure_subprocess([sys.executable, "-c", "pass"], runs=1, warmup=-1)

    res = bench.measure_subprocess(
        [sys.executable, "-c", "print('bench-ok')"],
        runs=2,
        warmup=1,
    )
    assert res["samples"] == 2
    assert res["count"] == 2
    assert len(res["samples_ms"]) == 2
    assert res["returncodes"] == [0]
    assert res["last_stdout_bytes"] > 0
    assert res["last_stderr_bytes"] == 0
    assert 0.0 <= res["min_ms"] <= res["median_ms"] <= res["max_ms"]


def test_cli_runs_and_out_writes_valid_schema(tmp_path: Path) -> None:
    """Run bench_latency CLI with --runs 1 --out and validate schema plus invalid --runs 0."""
    out_file = tmp_path / "nested" / "out.json"
    proc = _run_bench_cli(["--runs", "1", "--out", str(out_file)], tdq_log="0")
    assert proc.returncode == 0, proc.stderr
    assert proc.stderr == ""
    assert out_file.is_file()

    report = json.loads(out_file.read_text(encoding="utf-8"))
    for key in ("meta", "benchmarks", "components", "totals", "timing_history", "test_history"):
        assert key in report

    assert report["meta"]["runs"] == 1
    assert report["meta"]["warmup"] == 0
    assert isinstance(report["timing_history"], dict)
    assert "present" in report["timing_history"]

    benchmarks = report["benchmarks"]
    assert isinstance(benchmarks, list) and len(benchmarks) > 0
    installed = [row for row in benchmarks if row.get("installed")]
    assert len(installed) > 0

    for row in installed:
        assert row["samples"] == 1
        assert row["count"] == 1
        assert len(row["samples_ms"]) == 1
        codes = row["returncodes"]
        assert isinstance(codes, list) and len(codes) == 1
        assert all(
            isinstance(code, int)
            and (code == 0 or (row["name"] == "rtk_rewrite_git_status" and code in (0, 3)))
            for code in codes
        ), f"unexpected returncodes for {row['name']}: {codes}"
        assert 0.0 <= row["min_ms"] <= row["median_ms"] <= row["max_ms"]
        assert row["min_ms"] <= row["p95_ms"] <= row["max_ms"]

    bad_out = tmp_path / "should_not_exist.json"
    bad_proc = _run_bench_cli(["--runs", "0", "--out", str(bad_out)], tdq_log="0")
    assert bad_proc.returncode != 0
    assert "--runs must be >= 1" in bad_proc.stderr
    assert not bad_out.exists()
