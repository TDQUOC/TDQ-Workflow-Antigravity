#!/usr/bin/env python3
"""Measure request wall time and the union of verified host timing spans.

Schema v2 never estimates model compute time from assistant-message gaps.
API latency includes network/provider time; tool time is the host's wait.
Unattributed wall time is not assumed to be user idle or model compute time.
Only tdq_state writes state. This module appends historical timing records.

Usage:
        python3 scripts/tdq_timing.py show              # markdown table of the open request
        python3 scripts/tdq_timing.py show --json       # the same data as JSON
        python3 scripts/tdq_timing.py close             # close the books: append 1 line to timing.jsonl

Env: TDQ_PROJECT_DIR picks the project · TDQ_LOG=0 turns the progress log off (log to stderr).
Exit: 0 even with no open request or no transcript found. 2 = bad syntax.
"""

import datetime
import hashlib
import importlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import utf8_io  # noqa: E402,F401 — configure UTF-8 stdio
import tdq_transcript  # noqa: E402
import tdq_transcript_cache  # noqa: E402
from tdq_transcript import (  # noqa: E402
    claude_transcript_dir as default_transcript_dir,  # noqa: F401 - legacy callers
    parse_timestamp,
    read_transcripts,
)

_ORIG_READ_TRANSCRIPTS = read_transcripts


class _LazyTdqState:
    """Fast proxy avoiding eager `tdq_state` import unless fallback attributes are accessed."""

    def resolve_project_dir(self, start=None):
        env = os.environ.get("TDQ_PROJECT_DIR")
        if env and env.strip():
            return os.path.abspath(os.path.expanduser(env.strip()))
        cur = os.path.abspath(start or os.getcwd())
        while True:
            if (os.path.isfile(os.path.join(cur, "docs", "tdq", "state.json"))
                    or os.path.exists(os.path.join(cur, ".git"))):
                return cur
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
        return os.path.abspath(start or os.getcwd())

    def load(self, cwd):
        path = os.path.join(os.fspath(cwd), "docs", "tdq", "state.json")
        if not os.path.isfile(path):
            return None
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict):
            return None
        if data.get("phase") == "diagram":
            data["phase"] = "spec"
        return data

    def __getattr__(self, name):
        return getattr(importlib.import_module("tdq_state"), name)


tdq_state = _LazyTdqState()
_ORIG_STATE_LOAD = tdq_state.load

TIMING_REL = os.path.join("docs", "tdq", "timing.jsonl")
TELEMETRY_REL = os.path.join("docs", "tdq", ".tdq-agent-telemetry.jsonl")
EXIT_SYNTAX = 2
METRIC_NAMES = {"api": "api_request_seconds", "tool": "tool_call_seconds",
                "job": "background_job_seconds", "observed": "observed_union_seconds"}
METRIC_LABELS = ("API request", "Tool wait", "Background job", "Observed union", "Unattributed")
METRIC_KEYS = tuple(METRIC_NAMES.values()) + ("unattributed_seconds",)
MAX_COMPACT_SOURCES = 16
MD_BLOAT_THRESHOLD = 2.5
_MD_CODE_EXTS = frozenset({
    ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts",
    ".go", ".rs", ".c", ".cc", ".cpp", ".h", ".hpp", ".cs", ".rb", ".php",
    ".java", ".sh", ".ps1", ".sql", ".html", ".css", ".scss", ".svelte",
    ".vue", ".kt", ".swift",
})
_MD_SKIP_PREFIXES = (
    "docs/tdq/", "docs/workinglog/", "docs/architecture/",
    ".venv/", "target/", "node_modules/", ".tdq-worktrees/", ".tdq-runtime/",
)


# ----------------------------------------------------------------- log service

def _log_enabled():
    return os.environ.get("TDQ_LOG", "1") != "0"


def _log(message):
    """Log progress to stderr with a timestamp. Turn it off with TDQ_LOG=0."""
    if _log_enabled():
        stamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        print(f"[{stamp}] {message}", file=sys.stderr)


# ------------------------------------------------------------------- formatting

def dinh_dang(giay):
    """Seconds → a human string. `None` → '—' (not measurable, different from 0)."""
    if giay is None:
        return "—"
    giay = int(round(giay))
    if giay < 60:
        return f"{giay}s"
    phut, du = divmod(giay, 60)
    if phut < 60:
        return f"{phut} min" if du < 30 else f"{phut + 1} min"
    gio, phut = divmod(phut, 60)
    return f"{gio}h" if phut == 0 else f"{gio}h {phut:02d}min"


# ------------------------------------------------------------------ phase windows

def _aware_time(value):
    if isinstance(value, datetime.datetime):
        return value.astimezone(datetime.timezone.utc) if value.utcoffset() is not None else None
    return parse_timestamp(value)


def _phase_mark(item):
    if not isinstance(item, dict):
        return None
    phase = item.get("phase")
    at = parse_timestamp(item.get("at"))
    return (phase, at) if isinstance(phase, str) and phase and at is not None else None


def _phase_marks(history, diagnostics):
    if not isinstance(history, list):
        diagnostics.append("invalid_phase_history")
        return []
    marks = []
    for item in history:
        mark = _phase_mark(item)
        if mark is None:
            diagnostics.append("invalid_phase_mark")
        elif marks and mark[1] < marks[-1][1]:
            diagnostics.append("phase_out_of_order")
        elif marks and mark == marks[-1]:
            diagnostics.append("duplicate_phase_mark")
        else:
            marks.append(mark)
    return marks


def _phase_window(phase, at, stop, start, end):
    left, right = max(start, at), min(end, stop)
    # Retain instantaneous transitions inside the window, not old entries
    # that only touch its boundary. Ordering resolves equal timestamps.
    if left < right or (left == right and start <= at < end):
        return phase, left, right
    return None


def cua_so_phase(state, ket_thuc, diagnostics=None):
    """Return ordered, disjoint phase windows clipped to the request [start,end)."""
    issues = diagnostics if diagnostics is not None else []
    start, end = _aware_time(state.get("started_at")), _aware_time(ket_thuc)
    if start is None or end is None or end < start:
        issues.append("invalid_request_window")
        return []
    marks = _phase_marks(state.get("phase_history", []), issues)
    windows = []
    for index, (phase, at) in enumerate(marks):
        stop = marks[index + 1][1] if index + 1 < len(marks) else end
        window = _phase_window(phase, at, stop, start, end)
        if window is not None:
            windows.append(window)
    return windows


def _merge_intervals(intervals):
    merged = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def _clip_intervals(intervals, start, end):
    return [(max(left, start), min(right, end)) for left, right in intervals
            if right > start and left < end]


def _phase_intersections(intervals, windows):
    """Sweep two sorted lists in O(intervals + windows + intersections)."""
    parts = [[] for _ in windows]
    i = j = 0
    while i < len(intervals) and j < len(windows):
        start, end = intervals[i]
        _, left, right = windows[j]
        if max(start, left) < min(end, right):
            parts[j].append((max(start, left), min(end, right)))
        if end <= right:
            i += 1
        else:
            j += 1
    return parts


def _prepared_intervals(spans, user_gate_spans=()):
    intervals = {kind: [] for kind in ("api", "tool", "job")}
    for span in spans:
        intervals[span["kind"]].append((span["start"], span["end"]))
    merged = {kind: _merge_intervals(values) for kind, values in intervals.items()}
    merged["observed"] = _merge_intervals(pair for values in merged.values() for pair in values)
    merged["user_gate"] = _merge_intervals(
        (item["start"], item["end"]) for item in (user_gate_spans or ())
    )
    return merged


def _observation_quality(qualities):
    supported = [value for value in qualities.values() if value["quality"] != "unavailable"]
    if not supported:
        return {"quality": "unavailable", "reason": "no_usable_observations"}
    partial = [value["reason"] for value in supported if value["quality"] == "partial"]
    return {"quality": "partial" if partial else "complete",
            "reason": ";".join(sorted(set(partial))) if partial else "union_of_supported_observations"}


def _metric(intervals, quality, diagnostics):
    level, reason = quality["quality"], quality["reason"]
    if level == "unavailable":
        return {"seconds": None, "quality": level, "reason": reason}
    if diagnostics:
        level, reason = "partial", reason + ";" + ",".join(sorted(set(diagnostics)))
    seconds = sum((end - start).total_seconds() for start, end in intervals)
    if level == "partial" and not intervals:
        seconds = None
        reason += ";no_confirmed_span_in_window"
    return {"seconds": seconds, "quality": level, "reason": reason}


def _metrics(intervals, wall, qualities, diagnostics=()):
    if wall is None:
        return {key: {"seconds": None, "quality": "unavailable", "reason": "invalid_request_window"}
                for key in METRIC_KEYS}
    coverage = dict(qualities, observed=_observation_quality(qualities))
    metrics = {name: _metric(intervals[kind], coverage[kind], diagnostics)
               for kind, name in METRIC_NAMES.items()}
    observed = metrics["observed_union_seconds"]
    seconds = None if observed["seconds"] is None else max(0.0, wall - observed["seconds"])
    metrics["unattributed_seconds"] = {"seconds": seconds, "quality": observed["quality"],
                                       "reason": "wall_minus_observed_union;" + observed["reason"]}
    return metrics


def _phase_totals(windows, intervals, qualities, diagnostics):
    intersections = {kind: _phase_intersections(values, windows) for kind, values in intervals.items()}
    groups = {}
    for index, (phase, start, end) in enumerate(windows):
        row = groups.setdefault(phase, {"phase": phase, "treo_tuong_giay": 0.0,
                                       "model_giay": None, "so_lan": 0,
                                       "_intervals": {kind: [] for kind in intervals}})
        row["treo_tuong_giay"] += (end - start).total_seconds()
        row["so_lan"] += 1
        for kind in intervals:
            row["_intervals"][kind].extend(intersections[kind][index])
    for row in groups.values():
        row["metrics"] = _metrics(row.pop("_intervals"), row["treo_tuong_giay"], qualities, diagnostics)
    return list(groups.values())


def _telemetry_path(project_dir):
    base = os.fspath(project_dir) if project_dir is not None else tdq_state.resolve_project_dir()
    return os.path.join(base, TELEMETRY_REL)


def _parse_telemetry_line(line):
    try:
        record = json.loads(line)
    except (ValueError, TypeError):
        return None
    return record if isinstance(record, dict) else None


def _matches_slug(record, slug):
    if not isinstance(slug, str) or not slug.strip():
        return True
    rec_slug = record.get("slug")
    return isinstance(rec_slug, str) and rec_slug.strip() == slug.strip()


def _read_telemetry_records(project_dir, slug=None, log_fn=None):
    path = _telemetry_path(project_dir)
    if not os.path.isfile(path):
        return []
    emit = log_fn or _log
    records, bad = [], 0
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                line = raw.strip()
                if not line:
                    continue
                rec = _parse_telemetry_line(line)
                if rec is None:
                    bad += 1
                    continue
                if _matches_slug(rec, slug):
                    records.append(rec)
    except OSError as exc:
        emit(f"telemetry: failed to read {TELEMETRY_REL}: {exc}")
        return []
    if bad:
        emit(f"telemetry: skipped {bad} corrupt line(s) in {TELEMETRY_REL}")
    return records


def _positive_int(value, default):
    if isinstance(value, int) and not isinstance(value, bool) and value >= 1:
        return value
    return default


def _nonneg_number(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0:
        return float(value)
    return None


def _extract_telemetry_entry(rec):
    raw_role = rec.get("agent_role") or rec.get("role")
    role = raw_role.strip() if isinstance(raw_role, str) and raw_role.strip() else "unknown"
    raw_task = rec.get("task_id")
    task_id = raw_task.strip() if isinstance(raw_task, str) and raw_task.strip() else ""
    attempt = _positive_int(rec.get("attempt"), 1)
    status = str(rec.get("status") or rec.get("outcome") or "").strip().lower()
    raw_fp = rec.get("first_pass")
    if attempt > 1:
        is_first_pass = False
    elif isinstance(raw_fp, bool):
        is_first_pass = raw_fp
    else:
        is_first_pass = status in ("done", "completed", "pass", "ok")
    raw_retries = rec.get("retries")
    explicit_retries = (
        raw_retries
        if isinstance(raw_retries, int) and not isinstance(raw_retries, bool) and raw_retries >= 0
        else None
    )
    raw_model = rec.get("model")
    model = raw_model.strip() if isinstance(raw_model, str) and raw_model.strip() else ""
    return {
        "role": role,
        "task_id": task_id,
        "attempt": attempt,
        "is_first_pass": is_first_pass,
        "explicit_retries": explicit_retries,
        "elapsed_s": _nonneg_number(rec.get("elapsed_s")),
        "model": model,
    }


def _count_role_retries(entries):
    retries, by_task, untagged = 0, {}, []
    for item in entries:
        if item["explicit_retries"] is not None:
            retries += item["explicit_retries"]
        elif item["task_id"]:
            by_task.setdefault(item["task_id"], []).append(item)
        else:
            untagged.append(item)
    for group in by_task.values():
        max_att = max(e["attempt"] for e in group) - 1
        dup_fail = (len(group) - 1) if any(not e["is_first_pass"] for e in group) else 0
        retries += max(max_att, dup_fail)
    if len(untagged) == 1 and untagged[0]["attempt"] > 1:
        retries += untagged[0]["attempt"] - 1
    else:
        retries += sum(1 for e in untagged if e["attempt"] > 1)
    return retries


def role_summary(project_dir, slug=None, *, log_fn=None):
    """Aggregate docs/tdq/.tdq-agent-telemetry.jsonl per agent role."""
    records = _read_telemetry_records(project_dir, slug=slug, log_fn=log_fn)
    if not records:
        return []
    grouped = {}
    for rec in records:
        entry = _extract_telemetry_entry(rec)
        grouped.setdefault(entry["role"], []).append(entry)
    rows = []
    for role, entries in grouped.items():
        runs = len(entries)
        fp_count = sum(1 for e in entries if e["is_first_pass"])
        elapsed_vals = [e["elapsed_s"] for e in entries if e["elapsed_s"] is not None]
        avg_elapsed = round(sum(elapsed_vals) / len(elapsed_vals), 2) if elapsed_vals else None
        rows.append({
            "role": role,
            "runs": runs,
            "first_pass_count": fp_count,
            "first_pass_rate": round(fp_count / runs, 4),
            "retries": _count_role_retries(entries),
            "avg_elapsed_s": avg_elapsed,
            "models": sorted({e["model"] for e in entries if e["model"]}),
        })
    (log_fn or _log)(f"telemetry: summarized {len(records)} record(s) across {len(rows)} role(s)")
    return sorted(rows, key=lambda item: (-item["runs"], item["role"]))


def _role_telemetry_markdown(roles):
    lines = ["", "## Agent Role Telemetry", ""]
    if not roles:
        lines.append("No agent role telemetry recorded yet.")
        return lines
    lines.extend([
        "| Role | Runs | First pass | Rate | Retries | Avg elapsed | Models |",
        "|---|---|---|---|---|---|---|",
    ])
    for row in roles:
        rate = f"{row['first_pass_rate'] * 100:.0f}%"
        avg = f"{row['avg_elapsed_s']:.1f}s" if row["avg_elapsed_s"] is not None else "—"
        models = ", ".join(row["models"]) if row["models"] else "—"
        lines.append(
            f"| {row['role']} | {row['runs']} | {row['first_pass_count']} | "
            f"{rate} | {row['retries']} | {avg} | {models} |"
        )
    return lines


def _finite_nonneg(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    num = float(value)
    return num if math.isfinite(num) and num >= 0 else None


def _positive_cap(value):
    num = _finite_nonneg(value)
    return num if num is not None and num > 0 else None


def _extract_budget_caps(cfg):
    if not isinstance(cfg, dict):
        return {}
    if "p0" in cfg:
        p0 = cfg.get("p0")
        raw = p0.get("budget_caps") if isinstance(p0, dict) else None
    else:
        raw = cfg.get("budget_caps")
    return raw if isinstance(raw, dict) else {}


def _load_budget_caps(cwd, config):
    cfg = config
    if cfg is None:
        try:
            import tdq_config

            cfg = tdq_config.load_config(cwd)
        except (ImportError, OSError, ValueError, TypeError, RuntimeError):
            cfg = {}
    caps = _extract_budget_caps(cfg)
    ratio = _positive_cap(caps.get("soft_warn_ratio"))
    soft_warn = ratio if ratio is not None and ratio <= 1.0 else 0.8
    return (
        soft_warn,
        _positive_cap(caps.get("hard_stop_tokens")),
        _positive_cap(caps.get("hard_stop_usd")),
    )


def _row_tokens(row):
    for key in ("tokens", "total_tokens"):
        val = _finite_nonneg(row.get(key))
        if val is not None:
            return val
    inp = _finite_nonneg(row.get("input_tokens")) or 0.0
    out = _finite_nonneg(row.get("output_tokens")) or 0.0
    return inp + out


def _row_cost_usd(row):
    for key in ("cost_usd", "usd"):
        val = _finite_nonneg(row.get(key))
        if val is not None:
            return val
    return 0.0


def _active_request_slug(cwd, active_slug=None):
    if isinstance(active_slug, str) and active_slug.strip():
        return active_slug.strip()
    if cwd is None:
        return None
    state_path = os.path.join(os.fspath(cwd), "docs", "tdq", "state.json")
    if not os.path.isfile(state_path):
        return None
    try:
        with open(state_path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    raw = data.get("active_request")
    return raw.strip() if isinstance(raw, str) and raw.strip() else None


def _row_slug(row):
    for key in ("slug", "request_id", "active_request"):
        val = row.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


def _row_matches_budget_slug(row, active_slug):
    if not active_slug:
        return True
    return _row_slug(row) == active_slug


def _sum_telemetry_usage(path, active_slug=None):
    if not os.path.isfile(path):
        return 0.0, 0.0
    total_tokens = 0.0
    total_usd = 0.0
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                line = raw.strip()
                if not line:
                    continue
                row = _parse_telemetry_line(line)
                if row is None or not _row_matches_budget_slug(row, active_slug):
                    continue
                total_tokens += _row_tokens(row)
                total_usd += _row_cost_usd(row)
    except OSError:
        return 0.0, 0.0
    return total_tokens, total_usd


def check_budget_status(cwd, config=None, active_slug=None):
    """Evaluate token and USD usage in telemetry against configured P0 caps."""
    soft_warn, token_cap, usd_cap = _load_budget_caps(cwd, config)
    if token_cap is None and usd_cap is None:
        return {"state": "ok", "ratio": 0.0, "tokens": 0, "cost_usd": 0.0}

    slug = _active_request_slug(cwd, active_slug)
    total_tokens, total_usd = _sum_telemetry_usage(_telemetry_path(cwd), active_slug=slug)
    total_usd = round(total_usd, 9)
    ratios = []
    if token_cap is not None:
        ratios.append(total_tokens / token_cap)
    if usd_cap is not None:
        ratios.append(total_usd / usd_cap)

    ratio = round(max(ratios, default=0.0), 9)
    if ratio >= 1.0:
        state = "hard_stop"
    elif ratio >= soft_warn:
        state = "soft_warn"
    else:
        state = "ok"

    out_ratio = round(ratio, 6)
    out_usd = round(total_usd, 6)
    if state != "ok":
        _log(
            f"budget {state}: ratio={out_ratio} "
            f"tokens={int(total_tokens)} cost_usd={out_usd}"
        )
    return {
        "state": state,
        "ratio": out_ratio,
        "tokens": int(total_tokens),
        "cost_usd": out_usd,
    }


def _source_rejection_reason(item):
    if not isinstance(item, dict):
        return "unknown"
    return item.get("reason") or item.get("status") or "unknown"


def _existing_rejected_counts(record):
    raw = record.get("rejected_counts")
    if not isinstance(raw, dict):
        return {}
    return {
        key: val for key, val in raw.items()
        if isinstance(key, str) and isinstance(val, int) and not isinstance(val, bool)
    }


def _compact_sources_fields(record, max_accepted=MAX_COMPACT_SOURCES):
    raw_sources = record.get("sources")
    if not isinstance(raw_sources, list):
        return record
    accepted = []
    rejected_counts = _existing_rejected_counts(record)
    for item in raw_sources:
        if isinstance(item, dict) and item.get("status") == "accepted":
            accepted.append(item)
        else:
            reason = _source_rejection_reason(item)
            rejected_counts[reason] = rejected_counts.get(reason, 0) + 1
    out = dict(record)
    if len(accepted) > max_accepted:
        prev_total = record.get("accepted_total")
        prior = prev_total if isinstance(prev_total, int) and not isinstance(prev_total, bool) else 0
        out["accepted_total"] = max(len(accepted), prior)
        out["sources"] = accepted[:max_accepted]
    else:
        out["sources"] = accepted
    out["rejected_counts"] = rejected_counts
    return out


def _agy_header_project(path):
    """Return normalized project declared in the header lines of an AGY brain transcript, or None."""
    try:
        with open(path, "rb") as fh:
            lines = [fh.readline(262144) for _ in range(8)]
    except OSError:
        return None
    for raw in lines:
        text = raw.decode("utf-8-sig", errors="replace").strip()
        if not text:
            continue
        try:
            obj = json.loads(text)
        except ValueError:
            continue
        if not isinstance(obj, dict):
            continue
        proj = obj.get("workspace_root") or obj.get("workspace") or obj.get("cwd") or obj.get("project")
        if isinstance(proj, str) and proj:
            norm = tdq_transcript._normalize_project_uri(proj)
            if tdq_transcript._windows_path(norm) or norm.startswith("/"):
                return tdq_transcript.normalize_project(norm)
    return None


def _is_unrelated_agy_brain(path, norm_project, rt_sids, session_ids):
    """Return True when an AGY brain transcript clearly belongs to another project or session."""
    agy_sid = tdq_transcript._agy_dir_session(path)
    if agy_sid is None:
        return False
    header_proj = _agy_header_project(path)
    if header_proj is not None:
        return header_proj != norm_project
    return agy_sid not in rt_sids and agy_sid not in session_ids


def _snap_fingerprints(paths, *, project=None, rt_sids=(), session_ids=(), check_agy=False):
    fps = []
    for path in paths:
        if check_agy and project and _is_unrelated_agy_brain(path, project, rt_sids, session_ids):
            continue
        try:
            st = path.stat()
        except OSError:
            return None
        fps.append([os.path.normcase(str(path)), st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns])
    return fps


def _snap_context(resolved_dir, state, transcript_dir, host, session_ids, cache):
    if cache not in ("auto", "incremental") or read_transcripts is not _ORIG_READ_TRANSCRIPTS:
        return None
    cache_dir = tdq_transcript_cache._request_directory(resolved_dir, state["active_request"], "auto")
    if cache_dir is None:
        return None
    norm_host = "antigravity" if host == "agy" else host
    min_mtime = tdq_transcript._min_mtime_from_started(state.get("started_at"))
    paths = tdq_transcript._candidate_paths(resolved_dir, transcript_dir, norm_host, None, min_mtime=min_mtime)
    if not paths:
        return None
    norm_proj = tdq_transcript.normalize_project(resolved_dir)
    rt_sids = tdq_transcript._runtime_agy_sessions(resolved_dir) if norm_host in ("auto", "antigravity") else set()
    sids = [session_ids] if isinstance(session_ids, str) else list(session_ids or ())
    fps = _snap_fingerprints(
        paths, project=norm_proj, rt_sids=rt_sids, session_ids=set(sids),
        check_agy=(transcript_dir is None),
    )
    if fps is None:
        return None
    key = {
        "project": norm_proj,
        "host": norm_host,
        "sessions": sorted(sids),
        "transcript_dir": str(Path(transcript_dir).resolve()) if transcript_dir else None,
        "started_at": state.get("started_at"),
        "runtime_sessions": sorted(rt_sids),
        "parser": tdq_transcript.PARSER_VERSION,
        "files": fps,
        "schema": 5,
    }
    return cache_dir, key, cache_dir / f"snap-{tdq_transcript_cache._digest(key)[:24]}.json"


def _snap_local(entry, cache_dir):
    try:
        return entry.parent.resolve() == cache_dir.resolve() and not entry.is_symlink()
    except OSError:
        return False


def _load_snap(ctx):
    if ctx is None:
        return None
    cache_dir, key, entry = ctx
    if not _snap_local(entry, cache_dir):
        return None
    try:
        st = entry.stat()
        if (st.st_size > tdq_transcript_cache.DEFAULT_MAX_BYTES
                or time.time() - st.st_mtime > tdq_transcript_cache.DEFAULT_MAX_AGE):
            return None
        env = json.loads(entry.read_bytes())
        payload_raw = env["payload_raw"]
        if (env.get("key") != key
                or env.get("digest") != hashlib.sha256(payload_raw.encode("utf-8")).hexdigest()):
            return None
        payload = json.loads(payload_raw)
        utc = datetime.timezone.utc
        ts_to_dt = datetime.datetime.fromtimestamp
        raw_iv = payload["intervals"]
        intervals = {
            kind: [(ts_to_dt(a, utc), ts_to_dt(b, utc)) for a, b in raw_iv.get(kind, ())]
            for kind in ("api", "tool", "job", "user_gate")
        }
        obs = raw_iv["observed"]
        intervals["observed"] = (
            intervals[obs[5:]]
            if isinstance(obs, str) and obs.startswith("same:")
            else [(ts_to_dt(a, utc), ts_to_dt(b, utc)) for a, b in obs]
        )
        return intervals, payload["quality"], payload["attribution"], payload["compacted"]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _write_snap(ctx, intervals, quality, attribution, compacted, start):
    if ctx is None:
        return
    cache_dir, key, entry = ctx
    if not _snap_local(entry, cache_dir):
        return
    clipped = {
        kind: [[a.timestamp(), b.timestamp()] for a, b in intervals.get(kind, ()) if start is None or b >= start]
        for kind in ("api", "tool", "job", "user_gate", "observed")
    }
    if clipped["observed"] == clipped["tool"]:
        clipped["observed"] = "same:tool"
    payload_raw = json.dumps(
        {"intervals": clipped, "quality": quality, "attribution": attribution, "compacted": compacted},
        ensure_ascii=True, separators=(",", ":"),
    )
    digest = hashlib.sha256(payload_raw.encode("utf-8")).hexdigest()
    temp = entry.parent / (".ts-" + uuid.uuid4().hex + ".tmp")
    try:
        raw = json.dumps({"key": key, "digest": digest, "payload_raw": payload_raw},
                         ensure_ascii=True, separators=(",", ":")).encode("utf-8")
        if len(raw) > tdq_transcript_cache.DEFAULT_MAX_BYTES:
            return
        cache_dir.mkdir(parents=True, exist_ok=True)
        if not _snap_local(entry, cache_dir):
            return
        with temp.open("xb") as fh:
            fh.write(raw)
        temp.replace(entry)
    except OSError:
        _log("timing-snap: write-unavailable")
    finally:
        try:
            if _snap_local(temp, cache_dir):
                temp.unlink(missing_ok=True)
        except OSError:
            pass


def _resolve_timing_intervals(resolved_dir, state, transcript_dir, host, session_ids, cache, cache_stats, start):
    ctx = _snap_context(resolved_dir, state, transcript_dir, host, session_ids, cache)
    hit = _load_snap(ctx)
    if hit is not None:
        if cache_stats is not None:
            cache_stats["hits"] = cache_stats.get("hits", 0) + 1
        _log("timing-snap: hit")
        return hit
    source = read_transcripts(resolved_dir, transcript_dir,
                              host=host, session_ids=session_ids, cache=cache,
                              request_id=state["active_request"], cache_stats=cache_stats,
                              started_at=state.get("started_at"))
    intervals = _prepared_intervals(source["spans"], source.get("user_gate_spans", ()))
    qualities, attribution = source["quality"], source["attribution"]
    compacted = _compact_sources_fields({"sources": source["sources"]})
    _write_snap(ctx, intervals, qualities, attribution, compacted, start)
    return intervals, qualities, attribution, compacted


def tong_hop(state, ket_thuc, transcript_dir=None, *, project_dir=None, host="auto", session_ids=None,
             cache="off", cache_stats=None):
    """Return timing v2; retain the legacy positional caller and never write state."""
    if not state.get("active_request"):
        return None
    start, end = _aware_time(state.get("started_at")), _aware_time(ket_thuc)
    diagnostics = []
    windows = cua_so_phase(state, ket_thuc, diagnostics)
    resolved_dir = project_dir or tdq_state.resolve_project_dir()
    intervals, qualities, attribution, compacted = _resolve_timing_intervals(
        resolved_dir, state, transcript_dir, host, session_ids, cache, cache_stats, start
    )
    wall = None
    if start is not None and end is not None and end >= start:
        wall = (end - start).total_seconds()
        intervals = {kind: _clip_intervals(values, start, end) for kind, values in intervals.items()}
    user_gate_sec = None if wall is None else sum(((e - s).total_seconds() for s, e in intervals.get("user_gate", ())), 0.0)
    phases = _phase_totals(windows, intervals, qualities, diagnostics)
    roles = role_summary(resolved_dir, slug=state["active_request"])
    for reason in sorted(set(diagnostics)):
        _log(f"timing diagnostics: {reason}")
    chat_turns, chat_wait = _read_analyze_chat_stats(resolved_dir, state["active_request"])
    payload = {
        "schema_version": 2, "slug": state["active_request"], "lane": state.get("lane"),
        "started_at": state.get("started_at"),
        "closed_at": ket_thuc.isoformat() if isinstance(ket_thuc, datetime.datetime) else ket_thuc,
        "treo_tuong_giay": wall, "model_giay": None, "user_gate_seconds": user_gate_sec,
        "analyze_chat_turns": chat_turns, "analyze_chat_wait_sec": chat_wait, "phases": phases,
        "metrics": _metrics(intervals, wall, qualities), "sources": compacted["sources"],
        "rejected_counts": compacted["rejected_counts"], "attribution": attribution,
        "current_phase": windows[-1][0] if windows else None,
        "diagnostics": sorted(set(diagnostics)), "role_telemetry": roles,
        "md_to_code": collect_md_to_code(resolved_dir, state),
    }
    if "accepted_total" in compacted:
        payload["accepted_total"] = compacted["accepted_total"]
    return payload


def compute_md_ratio(spec_lines, plan_lines, changed_code_lines):
    """Return rounded (spec+plan)/changed_code ratio, or None when changed_code_lines <= 0."""
    if changed_code_lines is None or changed_code_lines <= 0:
        return None
    total_md = max(0, int(spec_lines or 0)) + max(0, int(plan_lines or 0))
    return round(total_md / int(changed_code_lines), 2)


md_to_code_ratio = compute_md_ratio


def build_md_to_code_telemetry(spec_lines, plan_lines, changed_code_lines):
    """Build additive md_to_code telemetry payload matching Rust timing_cmd."""
    s_n = max(0, int(spec_lines or 0))
    p_n = max(0, int(plan_lines or 0))
    c_n = max(0, int(changed_code_lines or 0))
    ratio = compute_md_ratio(s_n, p_n, c_n)
    return {
        "spec_lines": s_n,
        "plan_lines": p_n,
        "changed_code_lines": c_n,
        "ratio": ratio,
        "bloat_warning": bool(ratio is not None and ratio > MD_BLOAT_THRESHOLD),
    }


def _is_code_rel_path(rel_path):
    norm = str(rel_path or "").replace("\\", "/").strip()
    while norm.startswith("./"):
        norm = norm[2:]
    if not norm or any(norm.startswith(pfx) for pfx in _MD_SKIP_PREFIXES):
        return False
    _, ext = os.path.splitext(norm)
    return ext.lower() in _MD_CODE_EXTS


def _normalize_numstat_path(raw_path):
    cleaned = raw_path.strip()
    if " => " not in cleaned:
        return cleaned
    m_brace = re.sub(r"\{[^{}]*? => ([^{}]*)\}", r"\1", cleaned)
    if " => " not in m_brace:
        return m_brace
    return m_brace.split(" => ", 1)[1].strip()


def _count_doc_lines(project_dir, raw_path, fallback_rel):
    rel_or_abs = str(raw_path).strip() if isinstance(raw_path, str) and raw_path.strip() else fallback_rel
    if not rel_or_abs:
        return 0
    root_res = Path(project_dir).resolve()
    cand = Path(rel_or_abs)
    target = cand if cand.is_absolute() else (root_res / cand)
    try:
        resolved = target.resolve()
        resolved.relative_to(root_res)
    except (OSError, ValueError):
        return 0
    if not resolved.is_file():
        return 0
    try:
        return len(resolved.read_text(encoding="utf-8", errors="replace").splitlines())
    except OSError:
        return 0


def _run_git_stdout(project_dir, args):
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=os.fspath(project_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout if proc.returncode == 0 else None


def _resolve_git_diff_base(project_dir, state):
    head_sha = _run_git_stdout(project_dir, ["rev-parse", "--verify", "HEAD"])
    if head_sha is None:
        return None
    head_sha = head_sha.strip()
    base_branch = state.get("nhanh_goc") if isinstance(state, dict) else None
    if isinstance(base_branch, str) and base_branch.strip() and not base_branch.strip().startswith("-"):
        mb = _run_git_stdout(project_dir, ["merge-base", base_branch.strip(), "HEAD"])
        if mb is not None and mb.strip() and mb.strip() != head_sha:
            return mb.strip()
    return "HEAD"


def _parse_numstat_code_lines(raw_numstat):
    total = 0
    seen = set()
    for line in (raw_numstat or "").splitlines():
        parts = line.split("\t", 2)
        if len(parts) != 3 or parts[0] == "-" or parts[1] == "-":
            continue
        path = _normalize_numstat_path(parts[2])
        if not _is_code_rel_path(path):
            continue
        try:
            total += int(parts[0]) + int(parts[1])
            seen.add(path.replace("\\", "/"))
        except ValueError:
            continue
    return total, seen


def _changed_code_lines_git(project_dir, state):
    root = Path(project_dir)
    if not (root / ".git").exists():
        return 0
    diff_base = _resolve_git_diff_base(root, state)
    diff_args = (
        ["-c", "core.quotePath=false", "diff", "--numstat", diff_base]
        if diff_base is not None
        else ["-c", "core.quotePath=false", "diff", "--cached", "--numstat"]
    )
    total, seen = _parse_numstat_code_lines(_run_git_stdout(root, diff_args))
    untracked = _run_git_stdout(root, ["-c", "core.quotePath=false", "ls-files", "--others", "--exclude-standard"])
    root_res = root.resolve()
    for rel in (untracked or "").splitlines():
        norm_rel = rel.strip().replace("\\", "/")
        if not _is_code_rel_path(norm_rel) or norm_rel in seen:
            continue
        fp = root_res / norm_rel
        try:
            resolved = fp.resolve()
            resolved.relative_to(root_res)
            if resolved.is_file() and resolved.stat().st_size <= 2_000_000:
                total += len(resolved.read_text(encoding="utf-8", errors="replace").splitlines())
        except (OSError, ValueError):
            continue
    return total


def collect_md_to_code(project_dir, state):
    """Collect Spec/Plan markdown lines vs git changed code lines and compute ratio."""
    slug = state.get("active_request") or ""
    spec_fb = f"docs/tdq/spec/{slug}.md" if slug else None
    plan_fb = f"docs/tdq/plan/{slug}.md" if slug else None
    spec_lines = _count_doc_lines(project_dir, state.get("spec_file"), spec_fb)
    plan_lines = _count_doc_lines(project_dir, state.get("plan_file"), plan_fb)
    changed_code = _changed_code_lines_git(project_dir, state)
    return build_md_to_code_telemetry(spec_lines, plan_lines, changed_code)


def _read_analyze_chat_stats(project_dir, slug):
    """Aggregate plain-chat interview turns and wait seconds from .tdq-runtime/turn-meta-*.json."""
    rt_dir = os.path.join(project_dir, "docs", "tdq", ".tdq-runtime")
    if not slug or not os.path.isdir(rt_dir):
        return 0, 0.0
    turns, wait_sec = 0, 0.0
    try:
        names = sorted(os.listdir(rt_dir))
    except OSError:
        return 0, 0.0
    for name in names:
        if not (name.startswith("turn-meta-") and name.endswith(".json")):
            continue
        try:
            with open(os.path.join(rt_dir, name), encoding="utf-8") as fh:
                meta = json.load(fh)
        except (OSError, ValueError):
            continue
        if isinstance(meta, dict) and meta.get("analyze_request_slug") == slug:
            t_val = meta.get("analyze_chat_turns", 0)
            w_val = meta.get("analyze_chat_wait_sec", 0.0)
            if isinstance(t_val, int) and not isinstance(t_val, bool) and t_val > 0:
                turns += t_val
            if isinstance(w_val, (int, float)) and not isinstance(w_val, bool) and w_val > 0:
                wait_sec += float(w_val)
    return turns, wait_sec


def _legacy_markdown(data):
    lines = ["| Phase | Wall clock | legacy assistant-gap estimate | Times entered |",
             "|---|---|---|---|"]
    rows = data["phases"] + [dict(data, phase="Total", so_lan="")]
    for row in rows:
        lines.append(f"| {row['phase']} | {dinh_dang(row['treo_tuong_giay'])} | "
                     f"{dinh_dang(row.get('model_giay'))} | {row['so_lan']} |")
    return lines


def _metric_text(metric):
    return f"{dinh_dang(metric['seconds'])} [{metric['quality']}]"


def _all_metrics_unavailable(rows):
    """Return True when every host metric across all rows is unavailable."""
    return all(
        (row.get("metrics") or {}).get(key, {}).get("quality") == "unavailable"
        for row in rows
        for key in METRIC_KEYS
    )


def _v2_table_lines(rows, all_unavailable):
    """Render the v2 timing table, hiding host metric columns when all are empty."""
    labels, keys = ((), ()) if all_unavailable else (METRIC_LABELS, METRIC_KEYS)
    columns = ("Phase", "Wall clock", *labels, "Times entered")
    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    for row in rows:
        cells = [row["phase"], dinh_dang(row["treo_tuong_giay"])]
        cells.extend(_metric_text(row["metrics"][key]) for key in keys)
        lines.append("| " + " | ".join(cells + [str(row["so_lan"])]) + " |")
    return lines


def _metric_reason_lines(so_lieu, all_unavailable):
    """Render per-metric reasons, or collapse them to one line when hidden."""
    metrics = so_lieu["metrics"]
    if not all_unavailable:
        return [f"- {key}: {metrics[key]['reason']}" for key in METRIC_KEYS]
    reasons = list(dict.fromkeys(
        metrics[key].get("reason", "")
        for key in METRIC_KEYS
        if metrics[key].get("reason")
    ))
    hidden = ", ".join(METRIC_KEYS)
    summary = ", ".join(reasons) or "unavailable"
    return [
        f"Host metrics unavailable ({len(METRIC_KEYS)} hidden: {hidden}): {summary}"
    ]


def _md_to_code_markdown(md_code):
    if not isinstance(md_code, dict) or md_code.get("ratio") is None:
        return []
    ratio = float(md_code["ratio"])
    warn = " [BLOAT > 2.5x]" if (md_code.get("bloat_warning") or ratio > MD_BLOAT_THRESHOLD) else ""
    return [
        f"MD/Code ratio: {ratio:.2f}x "
        f"(spec {md_code.get('spec_lines', 0)}L + plan {md_code.get('plan_lines', 0)}L "
        f"/ code {md_code.get('changed_code_lines', 0)}L){warn}"
    ]


def bang_markdown(so_lieu):
    """Present the same measured values and quality as JSON, including v1 labels."""
    lines = [
        (
            f"Request `{so_lieu['slug']}` · lane {so_lieu['lane'] or '—'} · "
            f"opened at {so_lieu['started_at'] or '—'}"
        ),
        "",
    ]
    if so_lieu.get("schema_version", 1) != 2:
        return "\n".join(lines + _legacy_markdown(so_lieu))
    rows = so_lieu["phases"] + [dict(so_lieu, phase="Total", so_lan="")]
    all_unavailable = _all_metrics_unavailable(rows)
    if all_unavailable:
        _log(f"timing: hid {len(METRIC_KEYS)} unavailable host metric columns for {so_lieu['slug']}")
    lines.extend(_v2_table_lines(rows, all_unavailable))
    lines.extend([
        "",
        (
            "Model compute time is unavailable (`model_giay=null`). "
            "API includes network/provider latency; tool time is host wait. "
            "Observed metrics may overlap; unattributed time is not assumed user/model time."
        ),
        (
            f"Transcript attribution: {so_lieu['attribution']}. "
            "Complete covers selected supported observations only."
        ),
    ])
    lines.extend(_metric_reason_lines(so_lieu, all_unavailable))
    user_gate = so_lieu.get("user_gate_seconds")
    if isinstance(user_gate, (int, float)) and not isinstance(user_gate, bool) and user_gate > 0:
        lines.append(f"User gate wait (`ask_question`): {dinh_dang(user_gate)}")
    chat_turns = so_lieu.get("analyze_chat_turns") or 0
    chat_wait = so_lieu.get("analyze_chat_wait_sec") or 0.0
    if chat_turns > 0 or (isinstance(chat_wait, (int, float)) and chat_wait > 0):
        lines.append(f"Chat interview wait: {dinh_dang(chat_wait)} ({chat_turns} turn(s))")
    if so_lieu["diagnostics"]:
        lines.append("Phase diagnostics: " + ", ".join(so_lieu["diagnostics"]))
    lines.extend(_md_to_code_markdown(so_lieu.get("md_to_code")))
    lines.extend(_role_telemetry_markdown(so_lieu.get("role_telemetry") or []))
    return "\n".join(lines)


def _current_phase_clock(data):
    current = data.get("current_phase")
    row = next((item for item in data["phases"] if item["phase"] == current), None)
    if row is None:
        return data["slug"]
    observed = _metric_text(row["metrics"]["observed_union_seconds"])
    return f"{current} (all entries) wall {dinh_dang(row['treo_tuong_giay'])} · phase observed {observed}"


def dong_ho_ngan(so_lieu):
    """Return a single-line status using the same values and completeness labels."""
    wall = dinh_dang(so_lieu["treo_tuong_giay"])
    if so_lieu.get("schema_version", 1) != 2:
        return f"⏱ {so_lieu['slug']}: {wall} · legacy assistant-gap estimate {dinh_dang(so_lieu.get('model_giay'))}"
    current = _current_phase_clock(so_lieu)
    metrics = " · ".join(f"{label} {_metric_text(so_lieu['metrics'][key])}"
                         for label, key in zip(METRIC_LABELS, METRIC_KEYS))
    diagnostics = " · phase diagnostics: " + ",".join(so_lieu["diagnostics"]) if so_lieu["diagnostics"] else ""
    return f"⏱ {current} · whole request {wall} · {metrics}{diagnostics}"


# --------------------------------------------------------------------- close the books

def da_dong_so(cwd, slug, started_at):
    """Does this request already have a line in timing.jsonl — guards against double counting.

    `init` and `tdq_finish --phase idle` both call the close step; without the guard one request
    appears twice and every statistic after it is wrong.
    """
    path = os.path.join(cwd, TIMING_REL)
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    ban_ghi = json.loads(line)
                except ValueError:
                    continue
                if isinstance(ban_ghi, dict) and ban_ghi.get("slug") == slug and ban_ghi.get("started_at") == started_at:
                    return True
    except OSError:
        return False
    return False


def dong_so(cwd, so_lieu):
    """Append exactly one JSON line to timing.jsonl. Returns False if it was closed before."""
    if da_dong_so(cwd, so_lieu["slug"], so_lieu["started_at"]):
        _log(f"request {so_lieu['slug']} already in {TIMING_REL} — not written again")
        return False
    compacted = _compact_sources_fields(so_lieu) if isinstance(so_lieu, dict) else so_lieu
    path = os.path.join(cwd, TIMING_REL)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(compacted, ensure_ascii=False, separators=(",", ":")) + "\n")
    _log(f"closed the books on {so_lieu['slug']} into {TIMING_REL}")
    return True


def _compact_jsonl_line(raw_line):
    stripped = raw_line.strip()
    if not stripped:
        return raw_line, False
    try:
        record = json.loads(stripped)
    except ValueError:
        return stripped, False
    if not isinstance(record, dict):
        return stripped, False
    compacted = _compact_sources_fields(record)
    encoded = json.dumps(compacted, ensure_ascii=False, separators=(",", ":"))
    return encoded, encoded != stripped


def _atomic_replace_text(target: Path, content: str) -> None:
    tmp_path = target.parent / f".{target.name}.{uuid.uuid4().hex}.tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        os.replace(tmp_path, target)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def compact_timing_jsonl(path: Path) -> dict[str, int]:
    """Compact source lists in historical timing.jsonl without dropping records."""
    target = Path(path)
    if not target.is_file():
        return {"lines_total": 0, "lines_compacted": 0, "bytes_before": 0, "bytes_after": 0}
    bytes_before = target.stat().st_size
    raw_text = target.read_text(encoding="utf-8")
    out_lines, lines_total, lines_compacted = [], 0, 0
    for raw_line in raw_text.splitlines():
        if not raw_line.strip():
            continue
        lines_total += 1
        encoded, changed = _compact_jsonl_line(raw_line)
        out_lines.append(encoded)
        if changed:
            lines_compacted += 1
    output = ("\n".join(out_lines) + "\n") if out_lines else ""
    bytes_after = len(output.encode("utf-8"))
    if lines_compacted or bytes_after != bytes_before:
        _atomic_replace_text(target, output)
    _log(f"compacted {target.name}: {lines_total} lines ({bytes_before} -> {bytes_after} bytes)")
    return {
        "lines_total": lines_total,
        "lines_compacted": lines_compacted,
        "bytes_before": bytes_before,
        "bytes_after": bytes_after,
    }


# -------------------------------------------------------------------------- CLI

def _cli_time(value):
    if value is None:
        return datetime.datetime.now().astimezone()
    if parse_timestamp(value) is None:
        raise ValueError("--now must be an ISO timestamp with an explicit timezone")
    return datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))


def _build_parser():
    import argparse
    parser = argparse.ArgumentParser(
        prog="tdq_timing.py",
        description="Time a TDQ request: wall clock, observed spans and data quality.")
    parser.add_argument("cmd", choices=("show", "close", "status", "roles"),
                        help="show = print the table · close = close the books into timing.jsonl · "
                             "status = a one-line clock · roles = summarize per-agent telemetry")
    parser.add_argument("--json", action="store_true", dest="want_json",
                        help="print the raw data as JSON")
    parser.add_argument("--now", help="the 'now' mark in ISO form (so tests are reproducible)")
    parser.add_argument("--transcript-dir", help="transcript folder, defaults to the project one")
    parser.add_argument("--project", help="project folder, defaults to TDQ_PROJECT_DIR/git root")
    parser.add_argument("--slug", help="optional request slug filter for `roles`")
    parser.add_argument("--host", choices=("auto", "claude", "codex", "antigravity", "agy"), default="auto")
    parser.add_argument("--session-id", action="append", default=[], help="select a session; repeatable")
    parser.add_argument("--transcript-cache", choices=("off", "auto", "incremental"),
                        default="incremental",
                        help="request-local normalized parse cache (default: incremental)")
    return parser


def main(argv=None):
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if tdq_state.load is _ORIG_STATE_LOAD and read_transcripts is _ORIG_READ_TRANSCRIPTS:
        import tdq_rust_cli
        rust_rc = tdq_rust_cli.try_forward_to_rust_cli("timing", raw_argv)
        if rust_rc is not None:
            return rust_rc
    args = _build_parser().parse_args(argv)
    cwd = args.project or tdq_state.resolve_project_dir()
    try:
        ket_thuc = _cli_time(args.now)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_SYNTAX

    if args.cmd == "roles":
        roles = role_summary(cwd, slug=args.slug)
        if args.want_json:
            print(json.dumps({"role_telemetry": roles}, ensure_ascii=False))
        else:
            print("\n".join(_role_telemetry_markdown(roles)).lstrip())
        return 0

    state = tdq_state.load(cwd)
    if not state or not state.get("active_request"):
        # Having no open request is NOT an error: hooks and the report call this unconditionally.
        print("null" if args.want_json else "No open request yet — nothing to time.")
        return 0

    so_lieu = tong_hop(state, ket_thuc, args.transcript_dir, project_dir=cwd,
                       host=args.host, session_ids=args.session_id, cache=args.transcript_cache)

    if args.cmd == "close":
        dong_so(cwd, so_lieu)
    if args.want_json:
        print(json.dumps(so_lieu, ensure_ascii=False))
    elif args.cmd == "status":
        print(dong_ho_ngan(so_lieu))
    else:
        print(bang_markdown(so_lieu))
    return 0


if __name__ == "__main__":
    sys.exit(main())
