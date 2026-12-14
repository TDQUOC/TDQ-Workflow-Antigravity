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


def step_lint(project, files, skip=False):
    if skip:
        return Step("lint", "skip", "--skip-lint")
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


def _is_diagnostic_artifact_path(project, raw_path):
    """Return True when raw_path resides inside diagnostic artifacts or bench dirs."""
    root_abs = os.path.abspath(project)
    cand_abs = os.path.abspath(raw_path if os.path.isabs(raw_path) else os.path.join(root_abs, raw_path))
    rel = os.path.relpath(cand_abs, root_abs).replace("\\", "/").lstrip("./")
    if rel.startswith("docs/tdq/artifacts/") or rel == "docs/tdq/artifacts":
        return True
    if rel.startswith("docs/tdq/bench/") or rel == "docs/tdq/bench":
        return True
    root_real = os.path.realpath(project)
    cand_real = os.path.realpath(cand_abs)
    rel_real = os.path.relpath(cand_real, root_real).replace("\\", "/").lstrip("./")
    return (
        rel_real.startswith("docs/tdq/artifacts/")
        or rel_real == "docs/tdq/artifacts"
        or rel_real.startswith("docs/tdq/bench/")
        or rel_real == "docs/tdq/bench"
    )


def step_memory(project, phase):
    """Harvest settled request context into project working memory on report/idle."""
    if phase not in ("report", "idle"):
        return Step("memory", "skip", f"phase={phase or 'none'}")
    try:
        import tdq_config
        import tdq_memory
        from pathlib import Path
    except ImportError as exc:
        return Step("memory", "skip", f"unavailable ({exc})")
    cfg = tdq_config.resolve_memory_config(project)
    if not cfg.get("enabled", True) or not cfg.get("auto_harvest_on_finish", True):
        return Step("memory", "skip", "disabled")
    root = Path(project)
    slug = ""
    state_file = root / "docs" / "tdq" / "state.json"
    if state_file.is_file():
        try:
            st = json.loads(state_file.read_text(encoding="utf-8"))
            if isinstance(st, dict):
                slug = str(st.get("active_request") or "").strip()
        except (OSError, ValueError):
            pass
    if not slug and not (root / "docs" / "kien-truc.md").is_file():
        return Step("memory", "skip", "no settled request")
    res = tdq_memory.harvest_settled_request(root, slug)
    harvested = int(res.get("harvested", 0))
    if harvested == 0:
        return Step("memory", "skip", "no settled items")
    return Step("memory", "ok", f"harvested {harvested} item(s)")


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
    if not any(
        os.path.splitext(f)[1].lower() in CODE_EXT and not _is_diagnostic_artifact_path(project, f)
        for f in files
    ):
        return Step("graphify", "skip", "no code file changed")
    if not shutil.which("graphify"):
        return Step("graphify", "skip", "graphify not installed")
    rc, out = _run(["graphify", "extract", ".", "--code-only"], project, GRAPHIFY_TIMEOUT)
    if rc != 0:
        first = out.splitlines()[-1] if out else "unknown error"
        return Step("graphify", "fail", first[:120])
    return Step("graphify", "ok")


def _has_code_or_master_file(project, files):
    """Return True when any changed file is a code file or under Master architecture."""
    root_abs = os.path.abspath(project)
    for raw in files:
        if _is_diagnostic_artifact_path(project, raw):
            continue
        if os.path.splitext(raw)[1].lower() in CODE_EXT:
            return True
        abs_f = os.path.abspath(raw)
        try:
            rel = os.path.relpath(abs_f, root_abs).replace("\\", "/")
        except ValueError:
            rel = raw.replace("\\", "/")
        if rel.startswith("docs/architecture/") or "/docs/architecture/" in rel:
            return True
        if rel == "docs/tdq/models/master.model.json" or os.path.basename(rel) in (
            "master.model.json",
            "master.candidate.json",
        ):
            return True
    return False


def step_archify(project, phase=None, files=None):
    """Archify freshness check: skips spec/plan without code/master edits; checks manifest otherwise."""
    if phase in ("spec", "plan") and not _has_code_or_master_file(project, files or ()):
        return Step("archify", "skip", f"phase {phase} without code/master changes")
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
    return _archify_step_from_result(res.get("status"), reasons, phase)


def _archify_step_from_result(status_val, reasons, phase):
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


def _doc_no_start_env():
    return os.environ.get("TDQ_DOC_NO_START", "").strip().lower() in ("1", "true", "yes", "on")


def _collect_doc_urls(project, files, ensure=False):
    """Resolve paired file:/// and Tailscale/LAN URLs for changed .html/.md docs."""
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
        return tdq_doc_server.build_doc_urls(root, doc_files, ensure=ensure)
    except (OSError, ValueError, RuntimeError) as exc:
        _log(f"doc-urls error: {exc}")
        return []


def _emit_doc_urls(project, files, *, print_stdout, no_start=False):
    """Emit paired doc URLs to stderr log and optionally print URLs block to stdout."""
    if not print_stdout and not _log_enabled():
        return
    should_ensure = bool(print_stdout and not no_start and not _doc_no_start_env())
    urls = _collect_doc_urls(project, files, ensure=should_ensure)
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


def _pre_qc_clean_pyc(project):
    """Delete .pyc/.pyo files and __pycache__ directories under source/test/plugin trees."""
    files_removed = 0
    dirs_removed = 0
    for rel in ("scripts", "tools", "tests", os.path.join("plugins", "tdq-workflow-agy")):
        base = os.path.join(project, rel)
        if not os.path.isdir(base):
            continue
        for root, dirs, names in os.walk(base, topdown=False, followlinks=False):
            for name in names:
                if name.lower().endswith((".pyc", ".pyo")):
                    try:
                        os.remove(os.path.join(root, name))
                        files_removed += 1
                    except OSError:
                        pass
            if os.path.basename(root) == "__pycache__":
                try:
                    shutil.rmtree(root)
                    dirs_removed += 1
                except OSError:
                    pass
    return files_removed, dirs_removed


def _pre_qc_check_token_budget(project, errors):
    """Verify token-budget.json via token_budget.kiem_khoa and mirror consistency."""
    skills_dir = os.path.join(project, "skills")
    if not os.path.isdir(skills_dir):
        return True
    has_md = any(n.endswith(".md") for _, _, names in os.walk(skills_dir) for n in names)
    if not has_md:
        return True
    import token_budget
    if token_budget._resolve_lock_path(project) is None:
        errors.append("token-budget: missing lockfile docs/tdq/token-budget.json")
        return False
    findings = token_budget.kiem_khoa(project)
    for item in findings:
        errors.append(f"token-budget: {item}")
    primary = os.path.join(project, "docs", "tdq", "token-budget.json")
    if os.path.isfile(primary):
        with open(primary, encoding="utf-8") as fh:
            base_lf = fh.read().replace("\r\n", "\n")
        for mrel in (os.path.join("scripts", "defaults", "token-budget.json"),
                     os.path.join("plugins", "tdq-workflow-agy", "scripts", "defaults", "token-budget.json")):
            mp = os.path.join(project, mrel)
            if os.path.isfile(mp):
                with open(mp, encoding="utf-8") as mfh:
                    if mfh.read().replace("\r\n", "\n") != base_lf:
                        errors.append(f"token-budget mirror mismatch: {mrel.replace(os.sep, '/')} differs")
    return not findings and not any(e.startswith("token-budget") for e in errors)


def _pre_qc_check_r5_r17(project, errors):
    """Verify R5 and R17 via doc_lint over existing skills/ and rules/ trees."""
    import doc_lint
    dirs = [os.path.join(project, d) for d in ("skills", "rules", os.path.join("plugins", "tdq-workflow-agy", "rules"))
            if os.path.isdir(os.path.join(project, d))]
    if not dirs:
        return True
    md_files = doc_lint.collect(dirs)
    if not md_files:
        return True
    ok = True
    for path in md_files:
        for diag in doc_lint.lint_file(path):
            if "[R5]" in diag or "[R17]" in diag:
                errors.append(diag)
                ok = False
    return ok


def _pre_qc_check_i18n(project, errors):
    """Verify i18n_check over skills/ and rules/ directories."""
    import i18n_check
    dirs = [os.path.join(project, d) for d in ("skills", "rules", os.path.join("plugins", "tdq-workflow-agy", "rules"))
            if os.path.isdir(os.path.join(project, d))]
    if not dirs:
        return True
    ok = True
    for path in i18n_check.collect(dirs):
        for f in i18n_check.scan_file(path):
            errors.append(f"i18n: {f['file']}:{f['line']}: [{f['kind']}] {f['text']}")
            ok = False
    return ok


def _pre_qc_check_crlf(project, errors):
    """Ensure zero CRLF line endings in skills/, rules/, and scripts/."""
    before = len(errors)
    for rel in ("skills", "rules", os.path.join("plugins", "tdq-workflow-agy", "rules"), "scripts"):
        base = os.path.join(project, rel)
        if not os.path.isdir(base):
            continue
        for root, dirs, names in os.walk(base, followlinks=False):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", ".git", ".tdq-worktrees")]
            for name in names:
                if not name.endswith((".md", ".py", ".json", ".txt", ".sh")):
                    continue
                fp = os.path.join(root, name)
                try:
                    with open(fp, "rb") as fh:
                        if b"\r\n" in fh.read():
                            errors.append(f"crlf: {fp}")
                except OSError:
                    pass
    return len(errors) == before


def execute_pre_qc(project, want_json=False):
    """Run deterministic pre-QC hygiene sweep: pyc clean, token-budget, R5/R17, i18n, LF."""
    cleaned_pyc, cleaned_dirs = _pre_qc_clean_pyc(project)
    errors = []
    budget_ok = _pre_qc_check_token_budget(project, errors)
    lint_ok = _pre_qc_check_r5_r17(project, errors)
    i18n_ok = _pre_qc_check_i18n(project, errors)
    crlf_ok = _pre_qc_check_crlf(project, errors)
    ok = not errors
    if want_json:
        print(json.dumps({
            "ok": ok, "cleaned_pyc": cleaned_pyc, "cleaned_pycache_dirs": cleaned_dirs,
            "checks": {"pyc": True, "token_budget": budget_ok, "r5_r17": lint_ok,
                       "i18n": i18n_ok, "crlf": crlf_ok},
            "errors": errors,
        }))
    else:
        mark = "✓" if ok else "✗"
        print(f"{mark} pre-qc: pyc_cleaned={cleaned_pyc} "
              f"budget={'ok' if budget_ok else 'fail'} "
              f"r5_r17={'ok' if lint_ok else 'fail'} "
              f"i18n={'ok' if i18n_ok else 'fail'} "
              f"crlf={'ok' if crlf_ok else 'fail'}")
        for err in errors:
            print(f"  - {err}")
    _log(f"pre-qc · ok={ok} · pyc={cleaned_pyc} · errors={len(errors)}")
    return 0 if ok else 1


def parse_args(argv):
    ap = argparse.ArgumentParser(
        description="End-of-turn bookkeeping: token lock → lint → working log → phase → graphify.")
    ap.add_argument("--phase", help="the new phase, written through tdq_state.py")
    ap.add_argument("--log", dest="summary", help="summary appended to today's working log")
    ap.add_argument("--files", nargs="*", default=None,
                    help="the files just edited; left out, they come from `git status --porcelain`")
    ap.add_argument("--dry-run", action="store_true", help="print the 1-line intention, write nothing")
    ap.add_argument("--verbose", action="store_true", help="print the detail of every step")
    ap.add_argument("--skip-lint", action="store_true", help="skip doc_lint step when already verified")
    ap.add_argument("--pre-qc", action="store_true", help="run pre-QC hygiene sweep (.pyc, token-budget, R5/R17, i18n, LF)")
    ap.add_argument("--json", dest="want_json", action="store_true", help="emit JSON output for --pre-qc")
    ap.add_argument("--cwd", "--project", dest="cwd", help="override project root")
    ap.add_argument("--urls", "--print-urls", dest="print_urls", action="store_true",
                    help="print paired file:/// and Tailscale/LAN URLs for changed .html/.md docs")
    ap.add_argument("--no-start", action="store_true",
                    help="do not start doc preview server when generating --urls")
    return ap.parse_args(argv)


def main(argv):
    import tdq_rust_cli
    rust_rc = tdq_rust_cli.try_forward_to_rust_cli("finish", argv)
    if rust_rc is not None:
        return rust_rc
    args = parse_args(argv)
    project = os.path.abspath(args.cwd) if args.cwd else _project_dir()
    if args.pre_qc:
        prev_bc = sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        try:
            return execute_pre_qc(project, want_json=args.want_json)
        finally:
            sys.dont_write_bytecode = prev_bc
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
                     lambda: step_lint(project, files, skip=args.skip_lint),
                     lambda: step_worklog(project, args.summary),
                     lambda: step_dong_so(project, args.phase),
                     lambda: step_phase(project, args.phase),
                     lambda: step_memory(project, args.phase),
                     lambda: step_archify(project, args.phase, files),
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
    _emit_doc_urls(project, files, print_stdout=args.print_urls, no_start=args.no_start)
    _log(f"done · {len(failed)} step(s) failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
