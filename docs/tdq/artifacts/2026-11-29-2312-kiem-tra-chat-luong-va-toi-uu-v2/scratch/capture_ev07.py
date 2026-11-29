import hashlib
import subprocess
import sys
import time
from pathlib import Path

out = []
bins = [
    "bin/tdq-dispatch.exe",
    "bin/tdq-dispatch-darwin-arm64",
    "bin/tdq-dispatch-linux-x86_64",
    "plugins/tdq-workflow-agy/bin/tdq-dispatch.exe",
    "plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64",
    "plugins/tdq-workflow-agy/bin/tdq-dispatch-linux-x86_64",
    "hooks/rust/tdq-dispatch/target/release/tdq-dispatch.exe",
]
out.append("=== BINARIES ===")
for b in bins:
    p = Path(b)
    h = hashlib.sha256(p.read_bytes()).hexdigest()[:16] if p.is_file() else "MISSING"
    ver = ""
    if b.endswith(".exe") and p.is_file():
        ver = subprocess.run([str(p), "--version"], capture_output=True, text=True).stdout.strip()
    out.append(f"{b}: sha256={h} size={p.stat().st_size if p.is_file() else 0} ver={ver!r}")

out.append("\n=== TIMING TRANSCRIPT CACHE AUTO (WARM) ===")
t0 = time.perf_counter()
p = subprocess.run(
    ["py", "-3", "-B", "-X", "utf8", "plugins/tdq-workflow-agy/scripts/tdq_timing.py", "status", "--transcript-cache", "auto"],
    capture_output=True,
    text=True,
    encoding="utf-8",
)
out.append(f"warm_cache_auto_ms={(time.perf_counter() - t0) * 1000:.1f} rc={p.returncode}")
out.append(f"stdout: {p.stdout.strip()}")

sys.path.insert(0, "plugins/tdq-workflow-agy/scripts")
import lsp_module
import tdq_state
import tdq_transcript

st = tdq_state.load(".")
started = st.get("started_at")
min_mtime = tdq_transcript._min_mtime_from_started(started)
cands = tdq_transcript._candidate_paths(".", None, "auto", None, min_mtime=min_mtime)
out.append(f"\n=== TRANSCRIPT CANDIDATES (started_at={started}, count={len(cands)}) ===")
for c in cands:
    sz = c.stat().st_size if c.exists() else -1
    out.append(f"{c}: {sz} bytes")

out.append("\n=== LSP CONG_INIT ===")
out.append(str(lsp_module.cong_init(".")))

Path("docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/raw/EV-S4-07.txt").write_text(
    "\n".join(out) + "\n", encoding="utf-8"
)
print("\n".join(out))
