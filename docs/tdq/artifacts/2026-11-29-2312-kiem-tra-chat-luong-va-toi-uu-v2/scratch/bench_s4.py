import os
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

repo = Path.cwd()
out_dir = repo / "docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/raw"
out_dir.mkdir(parents=True, exist_ok=True)


def bench(label, cmd, stdin_text=None, env_extra=None, runs=5):
    env = os.environ.copy()
    if env_extra:
        env.update(env_extra)
    times = []
    last_rc, last_out, last_err = None, "", ""
    for _ in range(runs):
        t0 = time.perf_counter()
        p = subprocess.run(
            cmd,
            input=stdin_text,
            text=True,
            capture_output=True,
            env=env,
            encoding="utf-8",
            errors="replace",
        )
        dt = (time.perf_counter() - t0) * 1000.0
        times.append(dt)
        last_rc, last_out, last_err = p.returncode, p.stdout, p.stderr
    s = sorted(times)
    med = statistics.median(s)
    mean = statistics.mean(s)
    p95 = s[min(len(s) - 1, int(0.95 * len(s)))]
    return {
        "label": label,
        "runs": runs,
        "rc": last_rc,
        "min_ms": min(s),
        "med_ms": med,
        "mean_ms": mean,
        "p95_ms": p95,
        "max_ms": max(s),
        "stdout_head": last_out.strip()[:260].replace("\n", " | "),
        "stderr_head": last_err.strip()[:260].replace("\n", " | "),
    }


def main():
    lines = []
    with tempfile.TemporaryDirectory(prefix="tdq_s4_bench_") as tmp:
        idle_dir = Path(tmp) / "idle"
        idle_dir.mkdir()

        v2_bin = str(repo / "plugins/tdq-workflow-agy/bin/tdq-dispatch.exe")
        v0_bin = str(repo / "bin/tdq-dispatch.exe")

        pre_payload = '{"tool_name":"Bash","tool_input":{"command":"git status"}}'
        ss_payload = '{"session_id":"s4-bench"}'
        stop_payload = '{"session_id":"s4-bench"}'

        cases = [
            ("v2 tdq-dispatch SessionStart (idle)", [v2_bin, "session-start", "--agy", "--silent-on-idle"], ss_payload, {"TDQ_PROJECT_DIR": str(idle_dir)}, 10),
            ("v2 tdq-dispatch PreToolUse (guided)", [v2_bin, "pre-tool-use", "--agy", "--profile", "guided", "--edit-guard", "--mcp-guard", "--shell-guard"], pre_payload, {"TDQ_PROJECT_DIR": str(idle_dir)}, 10),
            ("v2 tdq-dispatch Stop (idle)", [v2_bin, "stop-streak", "--agy", "--deep-only"], stop_payload, {"TDQ_PROJECT_DIR": str(idle_dir)}, 10),
            ("v0.111.0 bin/tdq-dispatch --version", [v0_bin, "--version"], "", {}, 10),
            ("v0.111.0 bin/tdq-dispatch PreToolUse", [v0_bin, "--event", "PreToolUse"], pre_payload, {"TDQ_PROJECT_DIR": str(idle_dir)}, 10),
            ("plugins/../tdq_state.py next", ["py", "-3", "-B", "-X", "utf8", "plugins/tdq-workflow-agy/scripts/tdq_state.py", "next"], None, {}, 5),
            ("scripts/tdq_state.py next", ["py", "-3", "-B", "-X", "utf8", "scripts/tdq_state.py", "next"], None, {}, 5),
            ("plugins/../tdq_timing.py status", ["py", "-3", "-B", "-X", "utf8", "plugins/tdq-workflow-agy/scripts/tdq_timing.py", "status"], None, {}, 5),
            ("plugins/../tdq_timing.py show", ["py", "-3", "-B", "-X", "utf8", "plugins/tdq-workflow-agy/scripts/tdq_timing.py", "show"], None, {}, 5),
            ("plugins/../doc_lint.py (1 file)", ["py", "-3", "-B", "-X", "utf8", "plugins/tdq-workflow-agy/scripts/doc_lint.py", "plugins/tdq-workflow-agy/skills/tdq-spec/SKILL.md"], None, {}, 5),
            ("plugins/../doc_lint.py (all skills)", ["py", "-3", "-B", "-X", "utf8", "plugins/tdq-workflow-agy/scripts/doc_lint.py", "plugins/tdq-workflow-agy/skills"], None, {}, 5),
            ("plugins/../token_budget.py --kiem", ["py", "-3", "-B", "-X", "utf8", "plugins/tdq-workflow-agy/scripts/token_budget.py", "--kiem"], None, {}, 5),
            ("scripts/token_budget.py --kiem", ["py", "-3", "-B", "-X", "utf8", "scripts/token_budget.py", "--kiem"], None, {}, 5),
        ]
        for label, cmd, inp, env_ex, runs in cases:
            r = bench(label, cmd, inp, env_ex, runs)
            line = (
                f"{r['label']}: rc={r['rc']} n={r['runs']} "
                f"min={r['min_ms']:.1f}ms med={r['med_ms']:.1f}ms mean={r['mean_ms']:.1f}ms "
                f"p95={r['p95_ms']:.1f}ms max={r['max_ms']:.1f}ms\n"
                f"  stdout: {r['stdout_head']}\n"
                f"  stderr: {r['stderr_head']}"
            )
            lines.append(line)
            print(line)

    (out_dir / "EV-S4-01.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
