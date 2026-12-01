#!/usr/bin/env python3
"""Fold the end-of-turn bookkeeping of the TDQ workflow into ONE command (stdlib only).

Four steps, always run in this order:
  1. lint     — `doc_lint.py` over the .md files just edited
  2. worklog  — append the summary to docs/workinglog/<today>.md
  3. phase    — `tdq_state.py set phase=<phase>`
  4. khoa-token — regenerate `docs/tdq/token-budget.json` when a `.md` rule file changed
  5. graphify — `graphify extract . --code-only` when a code file changed
  (6. reindex — the per-turn `lumen index` — was removed with lumen in 0.58.0.)

Principles:
- A failing step does NOT block the steps after it; the exit code is the aggregate (0 = nothing failed).
- stdout stays <= 200 characters while every step passes; details print only with `--verbose` or on a failure.
- The log service is on by default to stderr (ISO timestamp + step name + result), off with TDQ_LOG=0.

Env: TDQ_PROJECT_DIR anchors the project; TDQ_LOG=0 silences the log.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import utf8_io  # noqa: F401 — imported for its side effect: stdout/stderr become UTF-8

CODE_EXT = {".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".rb",
            ".php", ".c", ".h", ".cpp", ".swift", ".kt", ".lua", ".sh"}
DOC_URL_EXT = frozenset({".html", ".htm", ".md"})
ROOT_DOC_FILES = frozenset({"README.md", "CHANGELOG.md"})
_ARCHIFY_BINDING_RE = re.compile(
    r"<!--\s*tdq-archify-binding:start\s*-->.*?<!--\s*manifest:\s*([^\s>]+)\s*-->.*?<!--\s*tdq-archify-binding:end\s*-->",
    re.DOTALL,
)
STEP_TIMEOUT = 120
GRAPHIFY_TIMEOUT = 300
MAX_SHORT_OUT = 200
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS_DIR)
import tdq_ten_lenh


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _log_enabled():
    return os.environ.get("TDQ_LOG", "1") != "0"


def _log(message):
    """Log service: one ISO-timestamped line to stderr. Silenced by TDQ_LOG=0."""
    if _log_enabled():
        print(f"[{_now()}] {message}", file=sys.stderr)


def _project_dir():
    """Anchor on the project: TDQ_PROJECT_DIR > git root > cwd."""
    env = os.environ.get("TDQ_PROJECT_DIR")
    if env:
        return env
    start = current = os.getcwd()
    while True:
        if os.path.exists(os.path.join(current, ".git")):
            return current
        parent = os.path.dirname(current)
        if parent == current:
            return start
        current = parent


def _run(cmd, cwd, timeout=STEP_TIMEOUT):
    """Run a child command, return (rc, output). Infrastructure errors become results too, never raised."""
    try:
        p = tdq_ten_lenh.chay_subprocess(cmd, cwd=cwd, capture_output=True,
                                         encoding="utf-8", errors="replace", text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except subprocess.TimeoutExpired:
        return 1, f"over {timeout}s"
    except OSError as exc:
        return 1, str(exc)


def _changed_files(project):
    """The files git reports as changed (absolute paths). Not a git repo → empty."""
    # NEW-01: -c core.quotepath=false + -z avoids \ooo escapes on Vietnamese paths.
    kw = {"cwd": project, "capture_output": True, "timeout": 30}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    try:
        p = subprocess.run(["git", "-c", "core.quotepath=false", "status", "--porcelain", "-z"], check=False, **kw)
    except (OSError, subprocess.TimeoutExpired):
        return []
    if p.returncode != 0:
        return []
    entries = p.stdout.decode("utf-8", errors="replace").split("\0")
    files, i = [], 0
    while i < len(entries):
        rec = entries[i]
        i += 1
        if len(rec) < 4:
            continue
        status_xy, raw = rec[:2], rec[3:]
        if status_xy[0] in ("R", "C") and i < len(entries):
            i += 1  # consume source path record emitted after destination in -z
        if raw:
            files.append(os.path.join(project, raw))
    return files


class Step:
    """One bookkeeping step: name, status (ok|skip|fail), short detail."""

    def __init__(self, name, status, detail=""):
        self.name, self.status, self.detail = name, status, detail

    def line(self):
        return f"{self.name} {self.status}" + (f" ({self.detail})" if self.detail else "")


def step_lint(project, files):
    docs = [f for f in files if f.endswith(".md") and os.path.exists(f)]
    if not docs:
        return Step("lint", "skip", "no .md file")
    rc, out = _run([sys.executable, os.path.join(SCRIPTS_DIR, "doc_lint.py")] + docs, project)
    if rc == 0:
        return Step("lint", "ok", f"{len(docs)} file")
    first = out.splitlines()[0] if out else "unknown error"
    return Step("lint", "fail", first[:120])


def step_worklog(project, summary):
    if not summary:
        return Step("worklog", "skip", "no --log")
    now = datetime.now()
    path = os.path.join(project, "docs", "workinglog", f"{now:%Y-%m-%d}.md")
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        new = not os.path.exists(path)
        with open(path, "a", encoding="utf-8") as fh:
            if new:
                fh.write(f"# Working log {now:%Y-%m-%d}\n")
            fh.write(f"\n## {now:%H:%M}\n\n{summary.strip()}\n")
    except OSError as exc:
        return Step("worklog", "fail", str(exc)[:120])
    return Step("worklog", "ok", f"{now:%Y-%m-%d} {now:%H:%M}")


def step_phase(project, phase):
    if not phase:
        return Step("phase", "skip", "no --phase")
    env = dict(os.environ, TDQ_PROJECT_DIR=project)
    cmd = [sys.executable, os.path.join(SCRIPTS_DIR, "tdq_state.py"), "set", f"phase={phase}"]
    try:
        p = tdq_ten_lenh.chay_subprocess(cmd, cwd=project, capture_output=True,
                                         encoding="utf-8", errors="replace", text=True,
                                         timeout=STEP_TIMEOUT, env=env)
    except (subprocess.TimeoutExpired, OSError) as exc:
        return Step("phase", "fail", str(exc)[:120])
    if p.returncode != 0:
        return Step("phase", "fail", (p.stdout + p.stderr).strip()[:120])
    return Step("phase", "ok", phase)


def step_dong_so(project, phase):
    """Back to `idle` = the request is over → close the timing books into docs/tdq/timing.jsonl.

    Runs BEFORE the phase step: close the books first, then lower the flag, so the last
    phase window shuts at the right moment instead of bleeding into the `idle` stretch after it.
    """
    if phase != "idle":
        return Step("timing", "skip", "books close only on idle")
    env = dict(os.environ, TDQ_PROJECT_DIR=project)
    cmd = [sys.executable, os.path.join(SCRIPTS_DIR, "tdq_timing.py"), "close"]
    try:
        p = tdq_ten_lenh.chay_subprocess(cmd, cwd=project, capture_output=True,
                                         encoding="utf-8", errors="replace", text=True,
                                         timeout=STEP_TIMEOUT, env=env)
    except (subprocess.TimeoutExpired, OSError) as exc:
        return Step("timing", "fail", str(exc)[:120])
    if p.returncode != 0:
        return Step("timing", "fail", (p.stdout + p.stderr).strip()[:120])
    return Step("timing", "ok", "timing.jsonl written")


def step_khoa_token(project, files):
    """Regenerate the token lock when this turn touched a rule file under `skills/`.

    Why it belongs to the end-of-turn command: the lock is only right when it is regenerated after
    every content change, and a number somebody has to remember to refresh by hand is a number
    that goes stale. And why it runs FIRST: `doc_lint` R13 reads the lock, so linting before the
    lock is written reddens the turn over a number this very turn is about to update.
    """
    watched = ("skills/", "agents/", "rules/", "CLAUDE.md", "GEMINI.md", "AGENTS.md")
    normed = [f.replace("\\", "/") for f in files]
    if not any(any(n == w or w in n for w in watched) and n.endswith(".md") for n in normed):
        return Step("khoa-token", "skip", "no rule file changed")
    sys.path.insert(0, SCRIPTS_DIR)
    import skill_tokens
    import token_budget
    try:
        so = token_budget.sinh_khoa(project)
    except skill_tokens.ThieuThuVienDem:
        return Step("khoa-token", "skip", "no token counter on this machine")
    except Exception as exc:  # noqa: BLE001 — see the comment below
        # Catching broadly is DELIBERATE: the contract of this command is that one failing step
        # must not block the steps after it. Generating the lock goes through a venv process, so
        # it can fail in ways other than OSError (garbage JSON -> ValueError, a hung venv ->
        # TimeoutExpired). Letting one of those escape loses the turn's graphify too.
        return Step("khoa-token", "fail", f"{type(exc).__name__}: {str(exc)[:100]}")
    return Step("khoa-token", "ok", f"{so} file")


def step_graphify(project, files):
    """Run Graphify extraction when code files changed.

    T1.3 benchmark & freshness audit:
    - Micro-benchmark: incremental code extraction takes ~0.69s (mean) to ~4.8s (full repo).
    - Asynchronous stale marker without synchronous rebuild creates a window of staleness
      where interactive graph queries / blast-radius checks observe stale code representations.
    - Spec requirement (§3c, §5, §6 Q2): if freshness cannot be mathematically proven across
      query/QC boundaries, maintain synchronous rebuild (fallback per-turn).
    - Therefore, synchronous extraction is retained as the authoritative, fail-safe path.
    """
    if not any(os.path.splitext(f)[1] in CODE_EXT for f in files):
        return Step("graphify", "skip", "no code file changed")
    if not shutil.which("graphify"):
        return Step("graphify", "skip", "graphify not installed")
    rc, out = _run(["graphify", "extract", ".", "--code-only"], project, GRAPHIFY_TIMEOUT)
    if rc != 0:
        first = out.splitlines()[-1] if out else "unknown error"
        return Step("graphify", "fail", first[:120])
    return Step("graphify", "ok")


def step_archify(project, phase=None):
    """Archify freshness check: reads docs/architecture/manifest.json, updates status.json.

    Absent manifest -> skip.
    Current -> ok.
    Stale -> stale (refresh needed: ...).
    Invalid or error -> fail.
    """
    manifest_path = os.path.join(project, "docs", "architecture", "manifest.json")
    if not os.path.isfile(manifest_path):
        return Step("archify", "skip", "no manifest")

    sys.path.insert(0, SCRIPTS_DIR)
    try:
        import archify_artifacts
    except ImportError as exc:
        return Step("archify", "fail", f"archify_artifacts not available: {exc}")

    try:
        res = archify_artifacts.mark_stale(project)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return Step("archify", "fail", f"{type(exc).__name__}: {str(exc)[:100]}")
    except Exception as exc:  # noqa: BLE001
        return Step("archify", "fail", f"{type(exc).__name__}: {str(exc)[:100]}")

    if not isinstance(res, dict):
        return Step("archify", "fail", f"invalid mark_stale result type: {type(res).__name__}")

    raw_reasons = res.get("reasons", [])
    if not isinstance(raw_reasons, (list, tuple)):
        return Step("archify", "fail", f"invalid reasons type in mark_stale: {type(raw_reasons).__name__}")
    reasons = [str(r) for r in raw_reasons]

    status_val = res.get("status")

    if status_val == "skip":
        return Step("archify", "skip", "no manifest")

    if status_val == "invalid":
        detail = reasons[0] if reasons else "manifest invalid"
        return Step("archify", "fail", detail[:120])

    if status_val == "stale":
        reason_txt = reasons[0] if reasons else "source or revision changed"
        prefix = (
            f"refresh needed before {phase} (sync-master + verify or disclose fallback)"
            if phase in ("report", "idle")
            else "refresh needed"
        )
        return Step("archify", "stale", f"{prefix}: {reason_txt}"[:120])

    if status_val == "current":
        return Step("archify", "ok", "current")

    return Step("archify", "fail", f"unknown status: {status_val}")


def _is_allowed_doc_path(root, candidate):
    """Return resolved Path when candidate is an allowed preview doc inside root."""
    if candidate.is_symlink() or not candidate.is_file():
        return None
    if candidate.suffix.lower() not in DOC_URL_EXT:
        return None
    try:
        resolved = candidate.resolve()
        rel = resolved.relative_to(root)
    except (OSError, ValueError):
        return None
    parts = rel.parts
    in_docs = len(parts) > 1 and parts[0] == "docs"
    in_root = len(parts) == 1 and parts[0] in ROOT_DOC_FILES
    return resolved if (in_docs or in_root) else None


def _bound_archify_html(root, md_path):
    """Extract bound Archify HTML path from a Markdown file's binding comment, if present."""
    try:
        text = md_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    match = _ARCHIFY_BINDING_RE.search(text)
    if not match:
        return None
    man_path = (md_path.parent / match.group(1)).resolve()
    try:
        man_path.relative_to(root)
        data = json.loads(man_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    art_rel = data.get("artifact_path") if isinstance(data, dict) else None
    if not isinstance(art_rel, str) or not art_rel.strip():
        return None
    art_path = Path(art_rel)
    if not art_path.is_absolute():
        art_path = root / art_path
    resolved = _is_allowed_doc_path(root, art_path)
    return resolved if resolved and resolved.suffix.lower() in (".html", ".htm") else None


def _collect_doc_urls(project, files):
    """Resolve paired file:/// and Tailscale/LAN URLs for changed .html/.md docs without spawning."""
    root = Path(project).resolve()
    doc_files, seen = [], set()
    for raw in files:
        resolved = _is_allowed_doc_path(root, Path(raw))
        if resolved and resolved not in seen:
            seen.add(resolved)
            doc_files.append(resolved)
    for md_doc in [p for p in doc_files if p.suffix.lower() == ".md"]:
        bound = _bound_archify_html(root, md_doc)
        if bound and bound not in seen:
            seen.add(bound)
            doc_files.append(bound)
    if not doc_files:
        return []
    try:
        import tdq_doc_server
    except ImportError as exc:
        _log(f"doc-urls skipped: tdq_doc_server unavailable ({exc})")
        return []
    try:
        return tdq_doc_server.build_doc_urls(root, doc_files, ensure=False)
    except (OSError, ValueError, RuntimeError) as exc:
        _log(f"doc-urls error: {exc}")
        return []


def _emit_doc_urls(project, files, *, print_stdout):
    """Emit paired doc URLs to stderr log and optionally print URLs block to stdout."""
    if not print_stdout and not _log_enabled():
        return
    urls = _collect_doc_urls(project, files)
    if not urls:
        return
    for item in urls:
        _log(f"url → {item['markdown_pair']} ({item['source']})")
    if print_stdout:
        print("URLs:")
        for item in urls:
            print(f"  - {item['markdown_pair']}")


def summarize(steps):
    """One line of at most 200 characters for the everything-passed case."""
    mark = "✗" if any(s.status == "fail" for s in steps) else "✓"
    body = " · ".join(f"{s.name}={s.status}" for s in steps)
    line = f"{mark} tdq_finish: {body}"
    return line if len(line) <= MAX_SHORT_OUT else line[:MAX_SHORT_OUT - 1] + "…"


def parse_args(argv):
    ap = argparse.ArgumentParser(
        description="End-of-turn bookkeeping: token lock → lint → working log → phase → graphify.")
    ap.add_argument("--phase", help="the new phase, written through tdq_state.py")
    ap.add_argument("--log", dest="summary", help="summary appended to today's working log")
    ap.add_argument("--files", nargs="*", default=None,
                    help="the files just edited; left out, they come from `git status --porcelain`")
    ap.add_argument("--dry-run", action="store_true", help="print the 1-line intention, write nothing")
    ap.add_argument("--verbose", action="store_true", help="print the detail of every step")
    ap.add_argument("--urls", "--print-urls", dest="print_urls", action="store_true",
                    help="print paired file:/// and Tailscale/LAN URLs for changed .html/.md docs")
    return ap.parse_args(argv)


def main(argv):
    import tdq_rust_cli
    rust_rc = tdq_rust_cli.try_forward_to_rust_cli("finish", argv)
    if rust_rc is not None:
        return rust_rc
    args = parse_args(argv)
    project = _project_dir()
    files = args.files if args.files is not None else _changed_files(project)
    files = [os.path.abspath(os.path.join(project, f)) for f in files]

    if args.dry_run:
        docs = sum(1 for f in files if f.endswith(".md"))
        print(f"dry-run: lint {docs} .md file(s) · worklog "
              f"{'yes' if args.summary else 'no'} · phase {args.phase or 'unchanged'} · "
              "archify mark-stale if manifest · graphify if code changed")
        return 0

    _log(f"start · project={project} · {len(files)} file(s) changed")
    steps = []
    # `khoa-token` runs BEFORE `lint` on purpose: `doc_lint` R13 compares a rule file's sha256
    # against the lock, so linting before the lock is regenerated reddens every turn that edited a
    # rule file — red over a number that this same turn is about to update.
    for run_step in (lambda: step_khoa_token(project, files),
                     lambda: step_lint(project, files),
                     lambda: step_worklog(project, args.summary),
                     lambda: step_dong_so(project, args.phase),
                     lambda: step_phase(project, args.phase),
                     lambda: step_archify(project, args.phase),
                     lambda: step_graphify(project, files)):
        step = run_step()
        steps.append(step)
        _log(f"{step.name} → {step.status}" + (f" ({step.detail})" if step.detail else ""))

    failed = [s for s in steps if s.status == "fail"]
    stale = [s for s in steps if s.status == "stale"]
    print(summarize(steps))
    if args.verbose or failed or stale:
        for s in (steps if args.verbose else (failed + stale)):
            print(f"  - {s.line()}")
    _emit_doc_urls(project, files, print_stdout=args.print_urls)
    _log(f"done · {len(failed)} step(s) failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
