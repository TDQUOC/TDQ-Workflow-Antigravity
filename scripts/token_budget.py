#!/usr/bin/env python3
"""token_budget.py — lock the measured token count of every rule file so CI can enforce the cap.

The problem. A token cap on `skills/**/*.md` only means something if somebody enforces it, and the
place that enforces it is `doc_lint` in CI — where this repo DELIBERATELY installs no outside tool,
so there is no tokenizer. And no substitute quantity is trustworthy enough: measured over 43
reference files (2026-10-02), tokens per line ranged 11.6-47.2 (a 4.1× spread) and bytes per token
2.20-3.98 (1.81×). A cap on lines or bytes either reddens a sparse file unfairly or lets a dense
one through.

The answer: separate MEASURING from CHECKING.
  * `sinh_khoa()` runs on a machine that HAS a tokenizer and writes `docs/tdq/token-budget.json` =
    `{path: {token, sha256}}`.
  * `kiem_khoa()` runs ANYWHERE: it compares the file's `sha256` against the record. A match means
    that token number still describes this exact content, so it can be compared to the cap. A
    mismatch means the measurement is stale — and it says exactly that, rather than guessing.

This is npm/pip's lockfile mechanism applied to tokens: the measured number is locked by a hash of
the thing that was measured.

    python3 scripts/token_budget.py            # regenerate the lock (needs a tokenizer)
    python3 scripts/token_budget.py --kiem     # check only, exit 1 on findings (no tokenizer)

Exit: 0 clean · 1 findings under `--kiem` · 2 bad syntax · 3 no token counter when generating.
Env: TDQ_LOG=0 turns the log off.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import io
import json
import math
import os
import sys
from datetime import datetime

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SCRIPTS_DIR)
sys.path.insert(0, SCRIPTS_DIR)
import tdq_rust_cli  # noqa: E402
import utf8_io  # noqa: E402,F401 — imported so stdout/stderr become UTF-8

FILE_KHOA = os.path.join("docs", "tdq", "token-budget.json")
DEFAULT_FILE_KHOA = os.path.join(SCRIPTS_DIR, "defaults", "token-budget.json")
# The cap for one rule file. Settled 2026-10-02 by the user's choice: 3,500 NOW, not a cap relaxed
# to fit the current state. The three files that were over it (plan-template 5,067, quick-lane
# 4,356, team-mode 3,652) had their CONDITIONAL parts moved to a sibling file rather than squeezed
# — `soul.md` does not allow squeezing a law.
TRAN_TOKEN = 3500
# `references/` only. A `SKILL.md` body already has its OWN cap, counted in lines, in `doc_lint`
# (`SKILL_LINE_LIMITS`), and two caps over the same file are two numbers that have to be raised
# together on every edit — one of them would be forgotten.
VUNG = os.path.join("skills", "*", "references", "**", "*.md")
SKILL_VUNG = os.path.join("skills", "*", "SKILL.md")
SKILL_MAX_LINES = 100
SKILL_MAX_BYTES = 10240
PHASE1_JIT_MAX_BYTES = 24576
PHASE1_JIT_MAX_TOKENS = 7500
PHASE1_BASE_RULES = ("rules/AGENTS.md", "rules/domain-deep-workflow.md")
PHASE1_JIT_STAGES = (
    ("analyze:research", "skills/tdq-deep/references/analyze-research.md"),
    ("analyze:discovery", "skills/tdq-deep/references/product-discovery.md"),
    ("interview", "skills/tdq-deep/references/interview.md"),
    ("personas", "skills/tdq-deep/references/expert-personas.md"),
    ("soul", "skills/tdq-deep/references/soul.md"),
)


def _log(message):
    if os.environ.get("TDQ_LOG", "1") != "0":
        print(f"[{datetime.now().strftime('%Y-%m-%dT%H:%M:%S')}] token_budget: {message}",
              file=sys.stderr)


def _doc(duong):
    with io.open(duong, encoding="utf-8") as fh:
        return fh.read()


def sha_file(duong):
    """sha256 of the CONTENT with line endings normalised.

    Normalising `\\r\\n` to `\\n` is required, not over-caution: Windows can hand the file back with
    CRLF once git touches it, and a lock that breaks over a line ending teaches people to switch
    the check off. The token count does not change with the line ending either.
    """
    return hashlib.sha256(_doc(duong).replace("\r\n", "\n").encode("utf-8")).hexdigest()


def file_luat(goc=ROOT):
    """-> every rule file's path, relative and with `/`, sorted by name."""
    ra = []
    for duong in glob.glob(os.path.join(goc, VUNG), recursive=True):
        ra.append(os.path.relpath(duong, goc).replace(os.sep, "/"))
    return sorted(ra)


def _resolve_lock_path(goc=ROOT):
    """Return project lockfile or bundled plugin default lockfile when applicable."""
    duong = os.path.join(goc, FILE_KHOA)
    if os.path.isfile(duong):
        return duong
    if os.path.realpath(goc) == os.path.realpath(ROOT):
        bundled = os.path.join(SCRIPTS_DIR, "defaults", "token-budget.json")
        if os.path.isfile(bundled):
            return bundled
    return None


def doc_khoa(goc=ROOT):
    """-> the lock's content; {} when there is none. A corrupt lock also yields {} — the check
    is what says so."""
    duong = _resolve_lock_path(goc)
    if duong is None:
        return {}
    try:
        return json.loads(_doc(duong))
    except ValueError:
        return {}


def sinh_khoa(goc=ROOT):
    """Measure every rule file and write the lock. -> number of records. Needs a real counter.

    Counts in ONE BATCH through the venv when the running python lacks the library, rather than
    `execv`-ing into the venv: a test calling this function in-process would have its own test
    runner replaced by that `execv` (the lesson is recorded in `skill_tokens.nap_bo_dem`). The cost
    is in starting the process, so one batch is enough.
    """
    import skill_tokens
    rels = file_luat(goc)
    duong_file = [os.path.join(goc, r.replace("/", os.sep)) for r in rels]
    van = [_doc(d) for d in duong_file]
    try:
        dem = skill_tokens.nap_bo_dem()
        so = [dem(v) for v in van]
    except skill_tokens.ThieuThuVienDem:
        so = skill_tokens.dem_qua_venv(van)
    ban = {rel: {"token": tk, "sha256": sha_file(d)}
           for rel, d, tk in zip(rels, duong_file, so)}
    duong_khoa = os.path.join(goc, FILE_KHOA)
    os.makedirs(os.path.dirname(duong_khoa), exist_ok=True)
    with io.open(duong_khoa, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(ban, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write("\n")
    _log(f"{len(ban)} file · cap {TRAN_TOKEN} · {FILE_KHOA}")
    return len(ban)


def kiem_khoa(goc=ROOT):
    """-> the list of findings. Uses NO tokenizer: it reads the lock and compares sha256.

    Three failures, three different sentences — merging them into one "bad lock" line would force
    the reader to guess what they have to do: regenerate the lock, or cut the file.
    """
    if _resolve_lock_path(goc) is None:
        # Never having generated a lock is not the rule file's fault. An EMPTY lock is different:
        # somebody did generate it, and every file is missing its record — that has to be said.
        return []
    khoa = doc_khoa(goc)
    loi = []
    for rel in file_luat(goc):
        duong = os.path.join(goc, rel.replace("/", os.sep))
        ban = khoa.get(rel)
        if ban is None:
            loi.append(f"{rel}: no record in the token lock — run `token_budget.py`")
            continue
        if ban.get("sha256") != sha_file(duong):
            loi.append(f"{rel}: the token measurement is stale (sha256 differs) — run `token_budget.py`")
            continue
        if ban.get("token", 0) > TRAN_TOKEN:
            loi.append(f"{rel}: {ban['token']} tokens > the cap of {TRAN_TOKEN} — "
                       "move the CONDITIONAL part to a sibling file, do not squeeze the law")
    return loi


def _estimate_text_tokens(text):
    """Conservative tokenizer-free estimate calibrated for mixed EN/VI markdown."""
    non_ascii = sum(1 for ch in text if ord(ch) > 127)
    ascii_ch = len(text) - non_ascii
    return max(1, math.ceil(ascii_ch / 3.4 + non_ascii / 1.9)) if text else 0


def _load_lock_fallback(goc):
    """Load project lock or plugin default lock for token reporting."""
    khoa = doc_khoa(goc)
    if khoa:
        return khoa
    if os.path.isfile(DEFAULT_FILE_KHOA):
        try:
            return json.loads(_doc(DEFAULT_FILE_KHOA))
        except ValueError:
            return {}
    return {}


def _resolve_repo_rel(goc, rel):
    """Resolve rel directly under goc or fallback plugin rules path."""
    norm = rel.replace("/", os.sep)
    direct = os.path.join(goc, norm)
    if os.path.isfile(direct):
        return direct
    plugin_rel = os.path.join(goc, "plugins", "tdq-workflow-agy", norm)
    return plugin_rel if os.path.isfile(plugin_rel) else None


def _measure_file(goc, rel, khoa):
    """Return {rel, lines, bytes, tokens, locked} for an existing file."""
    path = _resolve_repo_rel(goc, rel)
    if path is None:
        return None
    text = _doc(path)
    raw_bytes = len(text.encode("utf-8"))
    lines = len(text.splitlines())
    ban = khoa.get(rel)
    if ban and ban.get("sha256") == sha_file(path) and isinstance(ban.get("token"), int):
        tokens, locked = ban["token"], True
    else:
        tokens, locked = _estimate_text_tokens(text), False
    return {"path": rel, "lines": lines, "bytes": raw_bytes, "tokens": tokens, "locked": locked}


def check_skill_caps(goc=ROOT):
    """Enforce SKILL.md line (<=100), byte (<=10KB), and token (<=3500) limits."""
    khoa = _load_lock_fallback(goc)
    loi = []
    caps = []
    for duong in sorted(glob.glob(os.path.join(goc, SKILL_VUNG))):
        rel = os.path.relpath(duong, goc).replace(os.sep, "/")
        info = _measure_file(goc, rel, khoa)
        if info is None:
            continue
        over = (
            info["lines"] > SKILL_MAX_LINES
            or info["bytes"] > SKILL_MAX_BYTES
            or info["tokens"] > TRAN_TOKEN
        )
        info["over"] = over
        caps.append(info)
        if info["lines"] > SKILL_MAX_LINES:
            loi.append(f"{rel}: {info['lines']} lines > SKILL.md cap of {SKILL_MAX_LINES}")
        if info["bytes"] > SKILL_MAX_BYTES:
            loi.append(f"{rel}: {info['bytes']} B > SKILL.md cap of {SKILL_MAX_BYTES} B")
        if info["tokens"] > TRAN_TOKEN:
            loi.append(f"{rel}: ~{info['tokens']} tokens > cap of {TRAN_TOKEN}")
    return loi, caps


def _build_stage_entry(goc, stage, ref_rel, base_bytes, base_tokens, khoa):
    """Measure one Phase 1 JIT stage bundle."""
    ref = _measure_file(goc, ref_rel, khoa)
    if ref is None:
        return None
    total_b = base_bytes + ref["bytes"]
    total_t = base_tokens + ref["tokens"]
    return {
        "stage": stage,
        "ref": ref_rel,
        "ref_bytes": ref["bytes"],
        "ref_tokens": ref["tokens"],
        "total_bytes": total_b,
        "total_tokens": total_t,
        "within_cap": total_b <= PHASE1_JIT_MAX_BYTES and total_t <= PHASE1_JIT_MAX_TOKENS,
    }


def measure_phase1_jit(goc=ROOT):
    """Measure Phase 1 JIT bundle bytes/tokens against 24 KB / 7,500 tok cap."""
    khoa = _load_lock_fallback(goc)
    base_rels = list(PHASE1_BASE_RULES) + ["skills/tdq-deep/SKILL.md"]
    base_files = [m for r in base_rels for m in (_measure_file(goc, r, khoa),) if m is not None]
    base_b = sum(item["bytes"] for item in base_files)
    base_t = sum(item["tokens"] for item in base_files)
    stages = [
        e for st, ref in PHASE1_JIT_STAGES
        for e in (_build_stage_entry(goc, st, ref, base_b, base_t, khoa),) if e is not None
    ]
    jit_b = max((s["total_bytes"] for s in stages), default=base_b)
    jit_t = max((s["total_tokens"] for s in stages), default=base_t)
    worst = max(stages, key=lambda s: (s["total_bytes"], s["total_tokens"]))["stage"] if stages else "base"
    eager_b = base_b + sum(s["ref_bytes"] for s in stages)
    eager_t = base_t + sum(s["ref_tokens"] for s in stages)
    skill_loi, skill_caps = check_skill_caps(goc)
    over_stages = [s["ref"] for s in stages if not s["within_cap"]]
    needs_trim = sorted(set([c["path"] for c in skill_caps if c["over"]] + over_stages))
    ok = jit_b <= PHASE1_JIT_MAX_BYTES and jit_t <= PHASE1_JIT_MAX_TOKENS and not skill_loi
    return {
        "ok": ok,
        "max_bytes": PHASE1_JIT_MAX_BYTES,
        "max_tokens": PHASE1_JIT_MAX_TOKENS,
        "jit_phase1_bytes": jit_b,
        "jit_phase1_tokens": jit_t,
        "worst_stage": worst,
        "eager_all_refs_bytes": eager_b,
        "eager_all_refs_tokens": eager_t,
        "base_files": base_files,
        "stages": stages,
        "skill_caps": skill_caps,
        "needs_trimming": needs_trim,
        "errors": skill_loi,
    }


def kiem_jit_va_skill(goc=ROOT):
    """Return violations for SKILL.md caps and Phase 1 JIT bundle budget."""
    loi, _ = check_skill_caps(goc)
    jit = measure_phase1_jit(goc)
    if jit["stages"]:
        if jit["jit_phase1_bytes"] > PHASE1_JIT_MAX_BYTES:
            loi.append(
                f"phase1-jit ({jit['worst_stage']}): {jit['jit_phase1_bytes']} B > "
                f"cap of {PHASE1_JIT_MAX_BYTES} B"
            )
        if jit["jit_phase1_tokens"] > PHASE1_JIT_MAX_TOKENS:
            loi.append(
                f"phase1-jit ({jit['worst_stage']}): {jit['jit_phase1_tokens']} tokens > "
                f"cap of {PHASE1_JIT_MAX_TOKENS}"
            )
    return loi


def parse_args(argv):
    ap = argparse.ArgumentParser(description="Lock each rule file's token count so CI can enforce "
                                             "the cap.")
    ap.add_argument("--kiem", "--check", dest="kiem", action="store_true",
                    help="check only, write nothing; exit 1 on findings")
    ap.add_argument("--phase1-jit", dest="phase1_jit", action="store_true",
                    help="emit Phase 1 JIT bundle and SKILL.md budget JSON summary")
    ap.add_argument("--goc", default=ROOT, help="the repo root (default: this repo)")
    return ap.parse_args(argv)


def _run_kiem(goc):
    """Run lockfile check (via Rust when available) plus SKILL/JIT budget checks."""
    res = tdq_rust_cli.try_run_rust_cli("token-budget", ["--kiem", "--goc", str(goc)], single_spawn=True)
    if res is not None:
        sys.stderr.write(res[2])
        sys.stdout.write(res[1])
        if res[0] != 0:
            return res[0]
    else:
        if _resolve_lock_path(goc) is None and file_luat(goc):
            rels = file_luat(goc)
            print(
                f"token_budget.py: missing lockfile ({FILE_KHOA}) for {len(rels)} rule file(s) "
                "— run `token_budget.py`",
                file=sys.stderr,
            )
            return 1
        loi_khoa = kiem_khoa(goc)
        for d in loi_khoa:
            print(d)
        if loi_khoa:
            return 1
    loi_jit = kiem_jit_va_skill(goc)
    for d in loi_jit:
        print(d)
    return 1 if loi_jit else 0


def main(argv):
    args = parse_args(argv)
    if args.phase1_jit:
        summary = measure_phase1_jit(args.goc)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0 if summary["ok"] else 1
    if args.kiem:
        return _run_kiem(args.goc)
    import skill_tokens
    try:
        sinh_khoa(args.goc)
    except skill_tokens.ThieuThuVienDem:
        print("token_budget.py: no token counter — see `scripts/skill_tokens.py` to install one",
              file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
