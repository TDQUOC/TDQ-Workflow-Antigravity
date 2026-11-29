import subprocess
import time
from pathlib import Path

t0 = time.perf_counter()
p = subprocess.run(
    [
        "py",
        "-3",
        "-B",
        "-X",
        "utf8",
        "plugins/tdq-workflow-agy/scripts/tdq_simulate_verify.py",
        "--json",
        "--khong-log",
    ],
    text=True,
    capture_output=True,
    encoding="utf-8",
    errors="replace",
)
dt = (time.perf_counter() - t0) * 1000.0
out = f"elapsed_ms={dt:.1f} rc={p.returncode}\n--- STDOUT ---\n{p.stdout}\n--- STDERR ---\n{p.stderr}\n"
Path(
    "docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/raw/EV-S4-02.txt"
).write_text(out, encoding="utf-8")
print(f"elapsed_ms={dt:.1f} rc={p.returncode}")
print(p.stdout[:2000])
