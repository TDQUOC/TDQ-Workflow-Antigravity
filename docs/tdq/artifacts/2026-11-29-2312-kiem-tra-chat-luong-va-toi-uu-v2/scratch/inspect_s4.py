import hashlib
import time
from pathlib import Path
import sys

sys.path.insert(0, "plugins/tdq-workflow-agy/scripts")
import tdq_transcript

# 1. Compare scripts/ vs plugins/tdq-workflow-agy/scripts/
s1 = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in Path("scripts").glob("*.py")}
s2 = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in Path("plugins/tdq-workflow-agy/scripts").glob("*.py")}
only_root = sorted(set(s1) - set(s2))
only_plug = sorted(set(s2) - set(s1))
diff = sorted(k for k in set(s1) & set(s2) if s1[k] != s2[k])
print(f"scripts={len(s1)} plugin_scripts={len(s2)} same={len(set(s1)&set(s2))-len(diff)} diff={len(diff)}")
print("only_root:", only_root)
print("only_plug:", only_plug)
print("diff:", diff)

# 2. Inspect tdq_timing transcript scan
t0 = time.perf_counter()
import tdq_state
st = tdq_state.load(".")
started = st.get("started_at")
min_mtime = tdq_transcript._min_mtime_from_started(started)
cands = tdq_transcript._candidate_paths(".", None, "auto", None, min_mtime=min_mtime)
dt_cands = (time.perf_counter() - t0) * 1000
print(f"\nstarted_at={started} min_mtime={min_mtime} candidate_count={len(cands)} scan_ms={dt_cands:.1f}")
for c in cands[:10]:
    sz = c.stat().st_size if c.exists() else -1
    print(f"  cand: {c} ({sz} bytes)")

t1 = time.perf_counter()
res = tdq_transcript.read_transcripts(".", started_at=started)
dt_read = (time.perf_counter() - t1) * 1000
print(f"read_transcripts ms={dt_read:.1f} sources={len(res.get('sources', []))}")
for src in res.get("sources", [])[:15]:
    print(f"  src: status={src.get('status')} reason={src.get('reason')} host={src.get('host')} counters={dict(src.get('counters', {}))} path={src.get('path')}")
