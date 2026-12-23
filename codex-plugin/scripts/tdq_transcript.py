"""Read host transcripts into verified timing spans, without writing state.

Only identities, timestamps and diagnostic counters leave this module. API
time is host-observed request latency, never model compute time. The supported
Claude/Codex schemas do not establish a background job's complete lifecycle.
"""

import collections
import datetime
import functools
import io
import json
import ntpath
import os
import posixpath
import re
import sys
import urllib.parse
from pathlib import Path

import tdq_transcript_cache

KINDS = ("api", "tool", "job")
PARSER_VERSION = "normalized-trace-2"
UTC = datetime.timezone.utc
CLAUDE_TYPES = {"api-request", "assistant", "user", "system", "progress"}
CODEX_TYPES = {"session_meta", "response_item", "event_msg", "turn_context"}
AGY_TYPES = {"USER_INPUT", "PLANNER_RESPONSE", "SYSTEM", "TOOL_RESPONSE"}
AGY_EXTRA_TYPES = {"GENERIC", "SYSTEM_MESSAGE", "CHECKPOINT", "ERROR_MESSAGE"}
UNTIMED_TYPES = {"api-request-shape", "api-request-blob", "last-prompt", "cost-state",
                 "file-history-snapshot", "queue-operation", "summary", "custom-title",
                 "agent-name", "agent-color", "tag", "saved_hook_context", "pr-link",
                 "token_usage_record", "compacted", "world_state",
                 "GENERIC", "SYSTEM_MESSAGE", "CHECKPOINT", "ERROR_MESSAGE"}

_AGY_HEADER_RE = re.compile(r"^(Created At|Completed At):\s*(.+)$", re.IGNORECASE)
_AGY_ASK_BODY_RE = re.compile(r"^A\d+:", re.IGNORECASE)
_AGY_ASK_TOOLS = frozenset({"ask_question", "ask_user_question"})


def _log(message):
    if os.environ.get("TDQ_LOG", "1") != "0":
        stamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        print(f"[{stamp}] transcript: {message}", file=sys.stderr)


def _windows_path(path):
    return bool(re.match(r"^[A-Za-z]:[/\\]", path) or path.startswith("\\\\"))


def _absolute_project(project_dir):
    project = os.path.expanduser(os.fspath(project_dir or os.getcwd()))
    if _windows_path(project):
        return ntpath.normpath(project)
    if project.startswith("/"):
        return posixpath.normpath(project)
    return os.path.abspath(project)


def normalize_project(project_dir):
    """Normalize an absolute project identity using its own path dialect."""
    project = _absolute_project(project_dir)
    return ntpath.normcase(project) if _windows_path(project) else project


def claude_transcript_dir(project_dir=None, home=None):
    """Return the Claude-only project directory, including Windows drive."""
    project = _absolute_project(project_dir)
    slug = re.sub(r"[^A-Za-z0-9]", "-", project)
    return str(Path(home or Path.home()) / ".claude" / "projects" / slug)


def parse_timestamp(value):
    """Parse an explicitly zoned timestamp as UTC; never assume a timezone."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(UTC) if parsed.utcoffset() is not None else None
    except (ValueError, OverflowError):
        return None


def _mtime_at_least(path, min_mtime):
    try:
        return path.stat().st_mtime >= min_mtime
    except OSError:
        return True


def _entry_mtime_at_least(entry, min_mtime):
    try:
        return entry.stat().st_mtime >= min_mtime
    except OSError:
        return True


def _walk_jsonl(directory, min_mtime=None):
    files, errors = [], []
    root = Path(directory)
    try:
        root.stat()
    except FileNotFoundError:
        return files, errors
    except OSError:
        return files, [root]
    stack = [os.fspath(root)]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                entries = list(it)
        except OSError as exc:
            errors.append(Path(exc.filename or current))
            continue
        has_compact = False
        jsonl_entries = []
        for entry in entries:
            name = entry.name
            if name.endswith(".jsonl") and entry.is_file():
                jsonl_entries.append(entry)
                if name == "transcript.jsonl":
                    has_compact = True
            elif name != "chunks" and entry.is_dir():
                stack.append(entry.path)
        for entry in jsonl_entries:
            if has_compact and entry.name == "transcript_full.jsonl":
                continue
            if min_mtime is None or _entry_mtime_at_least(entry, min_mtime):
                files.append(Path(entry.path))
    return files, errors


def _min_mtime_from_started(started_at):
    if started_at is None:
        return None
    if isinstance(started_at, datetime.datetime):
        parsed = started_at.astimezone(UTC) if started_at.utcoffset() is not None else None
    else:
        parsed = parse_timestamp(started_at)
    return parsed.timestamp() - 60.0 if parsed is not None else None


def _claude_directories(project_dir, home):
    expected = Path(claude_transcript_dir(project_dir, home))
    if not _windows_path(_absolute_project(project_dir)) or not expected.parent.is_dir():
        return [expected]
    # Windows project identity is case-insensitive, including the directory slug.
    try:
        return [path for path in expected.parent.iterdir()
                if path.name.casefold() == expected.name.casefold()] or [expected]
    except OSError:
        return [expected]


def _agy_jsonl_candidates(home=None, min_mtime=None):
    """Return Antigravity transcript.jsonl (or fallback transcript_full.jsonl) via direct stat."""
    base = Path(home or Path.home()) / ".gemini" / "antigravity" / "brain"
    if not base.is_dir():
        return []
    found = []
    try:
        with os.scandir(base) as it:
            for entry in it:
                if not entry.is_dir(follow_symlinks=False):
                    continue
                logs_dir = os.path.join(entry.path, ".system_generated", "logs")
                for fname in ("transcript.jsonl", "transcript_full.jsonl"):
                    fpath = os.path.join(logs_dir, fname)
                    try:
                        st = os.stat(fpath)
                    except OSError:
                        continue
                    if min_mtime is None or st.st_mtime >= min_mtime:
                        found.append(Path(fpath))
                    break
    except OSError:
        return []
    return found


def _candidate_paths(project_dir, transcript_dir, host, home, min_mtime=None):
    candidates = []
    if transcript_dir is not None:
        explicit = Path(transcript_dir)
        if not explicit.is_dir():
            return [explicit]
        roots = [explicit]
    else:
        roots = _claude_directories(project_dir, home) if host in ("auto", "claude") else []
        if host in ("auto", "codex"):
            roots.append(Path(home or Path.home()) / ".codex" / "sessions")
        if host in ("auto", "antigravity", "agy"):
            candidates.extend(_agy_jsonl_candidates(home, min_mtime=min_mtime))
    for root in roots:
        files, errors = _walk_jsonl(root, min_mtime=min_mtime)
        candidates.extend(files + errors)
    return sorted(set(candidates), key=str)


def _new_source(path):
    return {"path": str(path), "host": None, "session_id": None,
            "status": "unavailable", "reason": "unrecognized_schema",
            "counters": collections.Counter(), "_hosts": set(),
            "_projects": set(), "_sessions": set(), "_marks": [],
            "_user_gates": [],
            "_issues": {kind: set() for kind in KINDS}, "_general": set(),
            "_capabilities": set()}


def _issue(source, reason, kind=None):
    source["counters"][reason] += 1
    target = source["_issues"][kind] if kind else source["_general"]
    target.add(reason)


def _normalized_delta(source):
    delta = {key: sorted(source[key]) for key in
             ("_hosts", "_projects", "_sessions", "_general", "_capabilities")
             if source[key]}
    if source["counters"]:
        delta["counters"] = dict(source["counters"])
    if any(source["_issues"].values()):
        delta["_issues"] = {key: sorted(value) for key, value in source["_issues"].items() if value}
    if source["_marks"]:
        delta["_marks"] = [{**mark, "at": mark["at"].isoformat()} for mark in source["_marks"]]
    if source["_user_gates"]:
        delta["_user_gates"] = [[s.isoformat(), e.isoformat()] for s, e in source["_user_gates"]]
    return delta


def _normalize_line(line):
    metadata, events = _new_source(""), _new_source("")
    try:
        record = json.loads(line.decode("utf-8-sig"))
    except (ValueError, UnicodeError):
        _issue(metadata, "malformed_lines")
        return [_normalized_delta(metadata), {}]
    if not isinstance(record, dict):
        _issue(metadata, "non_object_lines")
    elif not isinstance(record.get("type"), str):
        _issue(metadata, "invalid_records")
    else:
        _read_metadata(record, metadata)
        _read_claude(record, events)
        _read_codex(record, events)
        _read_antigravity(record, events)
    return [_normalized_delta(metadata), _normalized_delta(events)]


def _parse_snapshot(content):
    return [_normalize_line(line) for line in io.BytesIO(content) if line.strip()]


_ORIGINAL_NORMALIZE_LINE = _normalize_line


def _ingest_line(line, source, project, host, session_ids):
    try:
        record = json.loads(line.decode("utf-8-sig"))
    except (ValueError, UnicodeError):
        _issue(source, "malformed_lines")
        return False
    if not isinstance(record, dict):
        _issue(source, "non_object_lines")
        return False
    if not isinstance(record.get("type"), str):
        _issue(source, "invalid_records")
        return False
    _read_metadata(record, source)
    if _selection_rejection(source, project, host, session_ids):
        return True
    _read_claude(record, source)
    _read_codex(record, source)
    _read_antigravity(record, source)
    return False


def _parse_selected_stream(stream, source, project, host, session_ids):
    """Stream-parse uncached logs and stop immediately on selection rejection."""
    use_fast = _normalize_line is _ORIGINAL_NORMALIZE_LINE
    for line in stream:
        if not line.strip():
            continue
        if use_fast:
            if _ingest_line(line, source, project, host, session_ids):
                break
        else:
            metadata, events = _normalize_line(line)
            _apply_delta(source, metadata)
            if _selection_rejection(source, project, host, session_ids):
                break
            _apply_delta(source, events)
    return []


def _valid_delta(delta):
    sets = {"_hosts", "_projects", "_sessions", "_general", "_capabilities"}
    if not isinstance(delta, dict) or set(delta).difference(sets | {"counters", "_issues", "_marks", "_user_gates"}):
        return False
    for key in sets.intersection(delta):
        if not isinstance(delta[key], list) or not all(isinstance(item, str) for item in delta[key]):
            return False
    return _valid_delta_details(delta)


def _valid_user_gate(pair):
    if not isinstance(pair, list) or len(pair) != 2:
        return False
    start, end = parse_timestamp(pair[0]), parse_timestamp(pair[1])
    return start is not None and end is not None and end >= start


def _valid_delta_details(delta):
    counters = delta.get("counters", {})
    if not isinstance(counters, dict) or not all(
            isinstance(key, str) and isinstance(value, int) and value >= 0
            for key, value in counters.items()):
        return False
    marks = delta.get("_marks", [])
    gates = delta.get("_user_gates", [])
    return (_valid_issues(delta.get("_issues", {})) and isinstance(marks, list)
            and all(_valid_mark(mark) for mark in marks)
            and isinstance(gates, list) and all(_valid_user_gate(gate) for gate in gates))


def _valid_issues(issues):
    if not isinstance(issues, dict) or any(key not in KINDS for key in issues):
        return False
    return all(isinstance(value, list) and all(isinstance(item, str) for item in value)
               for value in issues.values())


def _valid_mark(mark):
    if not isinstance(mark, dict) or set(mark) != {"kind", "phase", "id", "at", "event_id"}:
        return False
    return (mark["kind"] in KINDS and mark["phase"] in ("start", "end", "progress")
            and isinstance(mark["id"], str) and bool(mark["id"])
            and parse_timestamp(mark["at"]) is not None
            and (mark["event_id"] is None or isinstance(mark["event_id"], (str, int))))


def _valid_trace(trace):
    return isinstance(trace, list) and all(
        isinstance(row, list) and len(row) == 2 and all(_valid_delta(delta) for delta in row)
        for row in trace)


def _apply_delta(source, delta):
    for key in ("_hosts", "_projects", "_sessions", "_general", "_capabilities"):
        source[key].update(delta.get(key, []))
    source["counters"].update(delta.get("counters", {}))
    for key, values in delta.get("_issues", {}).items():
        source["_issues"][key].update(values)
    source["_marks"].extend({**mark, "at": parse_timestamp(mark["at"])}
                             for mark in delta.get("_marks", []))
    source["_user_gates"].extend(
        (parse_timestamp(s), parse_timestamp(e)) for s, e in delta.get("_user_gates", ())
    )


def _identity_value(source, value, target):
    if value is None:
        return
    if not isinstance(value, str) or not value:
        _issue(source, "invalid_metadata")
    elif target == "_projects":
        if not (_windows_path(value) or value.startswith("/")):
            _issue(source, "invalid_metadata")
        else:
            source[target].add(normalize_project(value))
    else:
        source[target].add(value)


def _normalize_project_uri(value):
    if not isinstance(value, str) or not value.startswith("file://"):
        return value
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme != "file":
        return value
    path = urllib.parse.unquote(parsed.path)
    if re.match(r"^[A-Za-z]:$", parsed.netloc):
        return parsed.netloc + path
    if parsed.netloc and parsed.netloc.lower() != "localhost":
        return "\\\\" + parsed.netloc + path.replace("/", "\\")
    if re.match(r"^/[A-Za-z]:[/\\]", path):
        return path[1:]
    return path


def _read_codex_metadata(event_type, record, source):
    source["_hosts"].add("codex")
    payload = record.get("payload")
    if not isinstance(payload, dict):
        _issue(source, "invalid_records")
        return
    if event_type in ("session_meta", "turn_context"):
        _identity_value(source, payload.get("cwd"), "_projects")
    if event_type == "session_meta":
        _identity_value(source, payload.get("id", payload.get("session_id")), "_sessions")


def _read_agy_metadata(record, source):
    source["_hosts"].add("antigravity")
    proj = (record.get("workspace_root") or record.get("workspace")
            or record.get("cwd") or record.get("project"))
    _identity_value(source, _normalize_project_uri(proj), "_projects")
    _identity_value(source, record.get("conversation_id") or record.get("conversationId"), "_sessions")


def _read_metadata(record, source):
    event_type = record.get("type")
    if event_type in CLAUDE_TYPES:
        source["_hosts"].add("claude")
        _identity_value(source, record.get("cwd"), "_projects")
        _identity_value(source, record.get("sessionId"), "_sessions")
    elif event_type in CODEX_TYPES:
        _read_codex_metadata(event_type, record, source)
    elif event_type in AGY_TYPES or event_type in AGY_EXTRA_TYPES:
        _read_agy_metadata(record, source)
    elif event_type not in UNTIMED_TYPES:
        _issue(source, "unknown_events")


def _mark(source, record, kind, phase, identity, event_id=None):
    source["_capabilities"].add(kind)
    if event_id is not None and not isinstance(event_id, (str, int)):
        _issue(source, "invalid_records", kind)
        return
    if not isinstance(identity, str) or not identity:
        _issue(source, "missing_ids", kind)
        return
    at = parse_timestamp(record.get("timestamp"))
    if at is None:
        _issue(source, "invalid_timestamps", kind)
        return
    source["_marks"].append({"kind": kind, "phase": phase, "id": identity,
                             "at": at, "event_id": event_id})


def _claude_blocks(record, source):
    message = record.get("message")
    if not isinstance(message, dict):
        _issue(source, "invalid_records")
        return []
    blocks = message.get("content", [])
    if isinstance(blocks, str):
        return []
    if not isinstance(blocks, list):
        _issue(source, "invalid_records")
        return []
    result = []
    for block in blocks:
        if isinstance(block, dict):
            result.append(block)
        else:
            _issue(source, "invalid_records")
    return result


def _claude_response(record, source):
    message = record.get("message")
    if not isinstance(message, dict) or not record.get("requestRef"):
        return
    stop_reason = message.get("stop_reason")
    if stop_reason is not None and not isinstance(stop_reason, str):
        _issue(source, "invalid_records", "api")
        return
    phase = "end" if stop_reason else "progress"
    event_id = record.get("uuid")
    if event_id is None and "apiBlockIndex" in record:
        event_id = f"{message.get('id')}:{record['apiBlockIndex']}"
    _mark(source, record, "api", phase, record["requestRef"], event_id)


def _read_claude(record, source):
    event_type = record.get("type")
    if event_type == "api-request":
        _mark(source, record, "api", "start", record.get("id"))
    elif event_type in ("assistant", "user"):
        source["_capabilities"].add("tool")
        if event_type == "assistant":
            _claude_response(record, source)
        for block in _claude_blocks(record, source):
            if block.get("type") == "tool_use":
                _mark(source, record, "tool", "start", block.get("id"))
            elif block.get("type") == "tool_result":
                _mark(source, record, "tool", "end", block.get("tool_use_id"))


def _read_codex(record, source):
    payload = record.get("payload")
    if not isinstance(payload, dict):
        return
    if record.get("type") == "session_meta":
        source["_capabilities"].add("tool")
    if record.get("type") != "response_item":
        return
    event_type = payload.get("type")
    if event_type in ("function_call", "custom_tool_call"):
        _mark(source, record, "tool", "start", payload.get("call_id"))
    elif event_type in ("function_call_output", "custom_tool_call_output"):
        _mark(source, record, "tool", "end", payload.get("call_id"))


def _agy_dir_session(path):
    parts = path.parts
    if len(parts) >= 4 and parts[-2] == "logs" and parts[-3] == ".system_generated":
        return parts[-4]
    return None


def _fallback_session(path, session_ids):
    agy_sid = _agy_dir_session(path)
    matches = [identity for identity in session_ids
               if path.stem == identity or path.stem.endswith("-" + identity)
               or (agy_sid is not None and agy_sid == identity)]
    return matches[0] if len(matches) == 1 else None


def _metadata_conflicts(source):
    keys = ("_hosts", "_projects", "_sessions")
    return any(len(source[key]) > 1 for key in keys) or source["counters"]["invalid_metadata"]


def _selection_rejection(source, project, host, session_ids):
    if _metadata_conflicts(source):
        return "conflicting_metadata"
    hosts, projects, sessions = (source[key] for key in ("_hosts", "_projects", "_sessions"))
    if host != "auto" and hosts.difference({host}):
        return "host_filtered"
    if projects.difference({project}):
        return "project_mismatch"
    if session_ids and sessions.difference(session_ids):
        return "session_filtered"
    return None


def _select_session(source, path, sessions, session_ids):
    identity = next(iter(sessions), None) or _fallback_session(path, session_ids)
    if session_ids and identity not in session_ids:
        return "session_filtered"
    source["session_id"] = identity or "file:" + str(path.absolute())
    return None


def _select_source(source, path, project, host, session_ids, explicit):
    hosts, projects, sessions = (source[key] for key in ("_hosts", "_projects", "_sessions"))
    source["host"] = next(iter(hosts), None)
    rejection = _selection_rejection(source, project, host, session_ids)
    if rejection:
        return rejection
    if not hosts:
        return "unreadable_source" if source["counters"]["unreadable_files"] else "unrecognized_schema"
    if not projects or not sessions:
        _issue(source, "missing_metadata")
        if not explicit and not session_ids:
            return "missing_metadata"
    return _select_session(source, path, sessions, session_ids)


def _read_runtime_sessions_json(sess_path, sids):
    if not sess_path.is_file():
        return
    try:
        with open(sess_path, encoding="utf-8", errors="replace") as fh:
            data = json.load(fh)
    except (OSError, ValueError, TypeError):
        return
    if isinstance(data, dict):
        sids.update(key for key in data if isinstance(key, str) and key)


def _runtime_agy_sessions(project_dir):
    """Collect Antigravity session IDs recorded under <project>/docs/tdq/.tdq-runtime/."""
    rt_dir = Path(_absolute_project(project_dir)) / "docs" / "tdq" / ".tdq-runtime"
    if not rt_dir.is_dir():
        return set()
    sids = set()
    patterns = (
        ("turn-meta-", ".json"),
        ("turns-", ".jsonl"),
        ("pending-reminders-", ".jsonl"),
        ("checkpoint-", ".json"),
    )
    try:
        for entry in os.scandir(rt_dir):
            name = entry.name
            for prefix, suffix in patterns:
                if name.startswith(prefix) and name.endswith(suffix):
                    sid = name[len(prefix):-len(suffix)]
                    if sid:
                        sids.add(sid)
                    break
    except OSError:
        pass
    _read_runtime_sessions_json(rt_dir / "sessions.json", sids)
    return sids


def _apply_agy_runtime_attribution(source, path, project, runtime_sessions):
    if "antigravity" not in source["_hosts"]:
        return
    agy_sid = _agy_dir_session(path)
    if agy_sid is None:
        return
    if not source["_sessions"]:
        source["_sessions"].add(agy_sid)
    if not source["_projects"] and agy_sid in runtime_sessions:
        source["_projects"].add(project)


def _parse_incremental_chunk(path, project, host, session_ids, chunk_bytes, base_state):
    """Parse a newly appended byte slice onto an optional cached source state."""
    tmp = _new_source(path)
    if base_state is not None:
        _apply_delta(tmp, base_state)
    rejected = _selection_rejection(tmp, project, host, session_ids)
    if rejected is None and chunk_bytes:
        _parse_selected_stream(io.BytesIO(chunk_bytes), tmp, project, host, session_ids)
        rejected = _selection_rejection(tmp, project, host, session_ids)
    return _normalized_delta(tmp), rejected


def _read_source(path, project, host, session_ids, explicit, *, cache, runtime_sessions=()):
    source = _new_source(path)
    if cache.directory is None:
        _, issue = cache.read(
            path, host=host, parser_version=PARSER_VERSION,
            parse=_parse_snapshot, validate=_valid_trace,
            parse_stream=functools.partial(
                _parse_selected_stream, source=source, project=project,
                host=host, session_ids=session_ids))
        if issue:
            _issue(source, issue)
    elif getattr(cache, "mode", "auto") == "incremental":
        state_dict, _, issue = cache.read_incremental(
            path, host=host, project=project, session_ids=session_ids,
            parser_version=PARSER_VERSION,
            parse_chunk=functools.partial(_parse_incremental_chunk, path, project, host, session_ids),
            validate_state=_valid_delta,
        )
        if issue:
            _issue(source, issue)
        if state_dict is not None:
            _apply_delta(source, state_dict)
    else:
        trace, issue = cache.read(path, host=host, parser_version=PARSER_VERSION,
                                  parse=_parse_snapshot, validate=_valid_trace)
        if issue:
            _issue(source, issue)
        for metadata, events in trace:
            _apply_delta(source, metadata)
            if _selection_rejection(source, project, host, session_ids):
                break
            _apply_delta(source, events)
    _apply_agy_runtime_attribution(source, path, project, runtime_sessions)
    reason = _select_source(source, path, project, host, session_ids, explicit)
    if reason is None:
        reason = "metadata_partial" if "missing_metadata" in source["_general"] else "metadata_matched"
        source.update(status="accepted", reason=reason)
    else:
        source["reason"] = reason
        source["status"] = "rejected" if source["_hosts"] else "unavailable"
    return source


def _resolve_agy_api_marks(source):
    """Pair sequential AGY USER_INPUT -> PLANNER_RESPONSE marks via `turn:{k}` when step_index differs."""
    marks = source["_marks"]
    if "antigravity" not in source["_hosts"]:
        return marks
    starts = {m["id"] for m in marks if m["kind"] == "api" and m["phase"] == "start" and m["id"].startswith("step:")}
    ends = {m["id"] for m in marks if m["kind"] == "api" and m["phase"] == "end" and m["id"].startswith("step:")}
    same_step = starts & ends
    gates = source.get("_user_gates", ())
    out, turn_seq, active_turn, turn_start = [], 0, None, None
    for mark in marks:
        if mark["kind"] != "api":
            out.append(mark)
            continue
        mid = mark["id"]
        if mid.startswith("api:"):
            out.append(mark)
            if mark["phase"] == "end":
                active_turn, turn_start = None, None
        elif mid in same_step:
            out.append(mark)
            if mark["phase"] == "start":
                active_turn, turn_start = mid, mark["at"]
        elif mark["phase"] == "start":
            turn_seq += 1
            active_turn, turn_start = f"turn:{turn_seq}", mark["at"]
            out.append({**mark, "id": active_turn})
        else:
            if active_turn and any(turn_start <= gs and mark["at"] >= ge for gs, ge in gates):
                active_turn, turn_start = None, None
            out.append({**mark, "id": active_turn} if active_turn else mark)
    return out


def _collect_marks(sources):
    buckets, seen = {}, {}
    for index, source in enumerate(sources):
        if source["status"] != "accepted":
            continue
        for mark in _resolve_agy_api_marks(source):
            key = (source["host"], source["session_id"], mark["kind"], mark["id"])
            bucket = buckets.setdefault(key, {"start": set(), "end": set(),
                                             "progress": set(), "sources": set(),
                                             "conflict": False})
            bucket["sources"].add(index)
            _collect_mark(key, mark, bucket, seen, source)
    return buckets


def _collect_mark(key, mark, bucket, seen, source):
    phase = mark["phase"]
    streaming = mark["kind"] == "api" and phase != "start"
    identity = (mark["event_id"] or mark["at"]) if streaming else None
    event_key = key + (("stream" if streaming else phase), identity)
    signature = (phase, mark["at"])
    previous = seen.get(event_key)
    if previous is not None:
        if previous == signature:
            source["counters"]["duplicates"] += 1
        else:
            bucket["conflict"] = True
        return
    seen[event_key] = signature
    bucket[phase].add(mark["at"])


def _bucket_span(key, bucket):
    host, session, kind, identity = key
    if bucket["conflict"] or len(bucket["start"]) > 1:
        return None, "conflicts"
    if kind != "api" and len(bucket["end"]) > 1:
        return None, "conflicts"
    if not bucket["start"] or not bucket["end"]:
        return None, "missing_pairs"
    start, end = min(bucket["start"]), max(bucket["end"])
    if bucket["progress"] and max(bucket["progress"]) > end:
        return None, "missing_pairs"
    if end < start:
        return None, "invalid_spans"
    return {"kind": kind, "start": start, "end": end, "host": host,
            "session_id": session, "id": identity}, None


def _pair_spans(sources):
    spans = []
    for key, bucket in _collect_marks(sources).items():
        span, reason = _bucket_span(key, bucket)
        if span is not None:
            spans.append(span)
        else:
            for index in bucket["sources"]:
                _issue(sources[index], reason, key[2])
    return sorted(spans, key=lambda span: (span["start"], span["end"], span["id"]))


def _coverage_issues(sources, accepted, kind):
    issues = set()
    for source in accepted:
        issues.update(source["_general"] | source["_issues"][kind])
        if kind not in source["_capabilities"]:
            issues.add("unsupported_source_schema")
    uncertain = {"missing_metadata", "conflicting_metadata"}
    if any(source["status"] == "unavailable" or source["reason"] in uncertain for source in sources):
        issues.add("unreadable_or_uncertain_source")
    return issues


def _quality(sources, kind):
    accepted = [source for source in sources if source["status"] == "accepted"]
    if not any(kind in source["_capabilities"] for source in accepted):
        reason = "schema_has_no_confirmed_lifecycle" if accepted else "no_usable_source"
        return {"quality": "unavailable", "reason": reason}
    issues = _coverage_issues(sources, accepted, kind)
    return {"quality": "partial" if issues else "complete",
            "reason": ",".join(sorted(issues)) if issues else "selected_logs_complete"}


def _public_sources(sources):
    result = [{key: value for key, value in source.items() if not key.startswith("_")}
              for source in sources]
    for source in result:
        source["counters"] = dict(source["counters"])
        _log(f"{source['host'] or 'unknown'} {source['status']}: {source['reason']}; "
             f"counters={source['counters']}")
    return result


def _merge_gate_pairs(pairs):
    """Merge overlapping `(start, end)` user-gate intervals."""
    merged = []
    for start, end in sorted(pairs):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def read_transcripts(project_dir, transcript_dir=None, host="auto", session_ids=None, home=None,
                     *, cache="off", request_id=None, cache_stats=None,
                     cache_max_bytes=tdq_transcript_cache.DEFAULT_MAX_BYTES,
                     cache_max_age_seconds=tdq_transcript_cache.DEFAULT_MAX_AGE,
                     started_at=None):
    """Resolve Claude/Codex files and return spans, sources, quality, attribution.

    Spans contain UTC datetime objects. No time-window filter is applied here:
    callers clip spans, so sessions crossing midnight remain measurable. Only
    explicit sources/session IDs permit missing metadata, marked partial. The
    optional home argument isolates discovery in tests without changing env.
    Cache is off by default; auto requires a request_id. Optional cache_stats is
    filled with lookup/timing counters without altering the business result.
    """
    if host not in ("auto", "claude", "codex", "antigravity", "agy"):
        raise ValueError("host must be auto, claude, codex or antigravity")
    if host == "agy":
        host = "antigravity"
    if isinstance(session_ids, str):
        session_ids = [session_ids]
    selected = set(session_ids or [])
    project = normalize_project(project_dir)
    min_mtime = _min_mtime_from_started(started_at)
    paths = _candidate_paths(project_dir, transcript_dir, host, home, min_mtime=min_mtime)
    runtime_sessions = _runtime_agy_sessions(project_dir) if host in ("auto", "antigravity") else set()
    reader = tdq_transcript_cache.TranscriptCache(
        project, request_id, mode=cache, stats=cache_stats,
        max_bytes=cache_max_bytes, max_age_seconds=cache_max_age_seconds)
    sources = [
        _read_source(
            path, project, host, selected, transcript_dir is not None,
            cache=reader, runtime_sessions=runtime_sessions,
        )
        for path in paths
    ]
    spans = _pair_spans(sources)
    qualities = {kind: _quality(sources, kind) for kind in KINDS}
    merged_gates = _merge_gate_pairs(
        pair for src in sources if src["status"] == "accepted" for pair in src["_user_gates"]
    )
    user_gate_spans = [{"start": s, "end": e} for s, e in merged_gates]
    user_gate_seconds = sum(((e - s).total_seconds() for s, e in merged_gates), 0.0)
    if not paths:
        _log("no transcript source found; timing unavailable")
    result = {"spans": spans, "sources": _public_sources(sources), "quality": qualities,
              "attribution": "session" if selected else "project_window",
              "user_gate_spans": user_gate_spans, "user_gate_seconds": user_gate_seconds}
    reader.finish()
    return result


def _agy_directories(home=None):
    """Return Antigravity brain log directories under ~/.gemini/antigravity/brain/*/.system_generated/logs."""
    base = Path(home or Path.home()) / ".gemini" / "antigravity" / "brain"
    if not base.is_dir():
        return []
    dirs = []
    try:
        with os.scandir(base) as it:
            for entry in it:
                if entry.is_dir(follow_symlinks=False):
                    logs_dir = os.path.join(entry.path, ".system_generated", "logs")
                    if os.path.isdir(logs_dir):
                        dirs.append(Path(logs_dir))
    except OSError:
        return []
    return sorted(dirs)


def _decode_double_json(raw_args):
    """Unwrap Double-JSON stringified args in Antigravity PLANNER_RESPONSE tool_calls."""
    val = raw_args
    for _ in range(2):
        if isinstance(val, str):
            try:
                val = json.loads(val)
            except ValueError:
                break
    return val


def _generic_text(record):
    text = record.get("content")
    if not isinstance(text, str):
        text = record.get("text")
    return text if isinstance(text, str) and text else ""


def _extract_agy_generic_span(record):
    """Extract `(created_at, completed_at, is_ask)` from AGY GENERIC headers."""
    text = _generic_text(record)
    if not text:
        return None
    headers = {"created at": None, "completed at": None}
    lines = text.splitlines()
    idx = 0
    for idx, raw in enumerate(lines):
        stripped = raw.strip()
        if not stripped:
            continue
        match = _AGY_HEADER_RE.match(stripped)
        if not match:
            break
        headers[match.group(1).lower()] = match.group(2).strip()
    else:
        idx = len(lines)
    if not headers["created at"] or not headers["completed at"]:
        return None
    body = "\n".join(lines[idx:]).lstrip()
    return headers["created at"], headers["completed at"], bool(_AGY_ASK_BODY_RE.match(body))


def _extract_agy_generic_times(record):
    """Extract `(created_at, completed_at)` from AGY GENERIC headers, skipping ask_question."""
    span = _extract_agy_generic_span(record)
    if span is None or span[2]:
        return None
    return span[0], span[1]


def _read_antigravity_planner(record, source, step_id, at_val):
    """Emit safe API and non-ask tool timing marks from AGY PLANNER_RESPONSE."""
    end_val = record.get("completed_at") or record.get("ended_at")
    if end_val:
        _mark(source, {"timestamp": at_val}, "api", "start", f"api:{step_id}", step_id)
        _mark(source, {"timestamp": end_val}, "api", "end", f"api:{step_id}", step_id)
    else:
        _mark(source, {"timestamp": at_val}, "api", "end", f"step:{step_id}", step_id)
    tcalls = record.get("tool_calls") or []
    if not isinstance(tcalls, list) or not tcalls:
        return
    for idx, call in enumerate(tcalls):
        if not isinstance(call, dict) or call.get("name") in _AGY_ASK_TOOLS:
            continue
        source["_capabilities"].add("tool")
        cid = str(call.get("id") or f"agy:{step_id}:{idx}")
        _mark(source, {"timestamp": at_val}, "tool", "start", cid, step_id)
        _mark(source, {"timestamp": at_val}, "tool", "end", cid, step_id)


def _read_antigravity(record, source):
    """Extract API and tool timing marks from Antigravity transcript.jsonl records."""
    event_type = record.get("type")
    if event_type not in AGY_TYPES and event_type not in AGY_EXTRA_TYPES:
        return
    step_id = str(record.get("step_index") if record.get("step_index") is not None else "0")
    if event_type == "GENERIC":
        span = _extract_agy_generic_span(record)
        if span is None:
            return
        start_val, end_val, is_ask = span
        if is_ask:
            s_dt, e_dt = parse_timestamp(start_val), parse_timestamp(end_val)
            if s_dt is not None and e_dt is not None and e_dt >= s_dt:
                source["_user_gates"].append((s_dt, e_dt))
            return
        source["_capabilities"].add("tool")
        _mark(source, {"timestamp": start_val}, "tool", "start", f"step:{step_id}", step_id)
        _mark(source, {"timestamp": end_val}, "tool", "end", f"step:{step_id}", step_id)
        return
    at_val = record.get("created_at") or record.get("timestamp")
    if event_type == "USER_INPUT":
        source["_capabilities"].add("api")
        _mark(source, {"timestamp": at_val}, "api", "start", f"step:{step_id}", step_id)
    elif event_type == "PLANNER_RESPONSE":
        _read_antigravity_planner(record, source, step_id, at_val)


_read_agy = _read_antigravity


def _safe_mtime(path):
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def _sort_newest_paths(paths, limit):
    ordered = sorted(set(paths), key=lambda p: (_safe_mtime(p), str(p)), reverse=True)
    return ordered[:limit] if limit and limit > 0 else ordered


def _host_session_files(target_host, project_dir, home):
    if target_host == "claude":
        files = []
        for directory in _claude_directories(project_dir, home):
            if directory.is_dir():
                files.extend(directory.glob("*.jsonl"))
        return files
    if target_host == "agy":
        files = []
        for directory in _agy_directories(home):
            primary = directory / "transcript.jsonl"
            if primary.is_file():
                files.append(primary)
            else:
                extra = sorted(directory.glob("*.jsonl"))
                if extra:
                    files.append(extra[0])
        return files
    base = Path(home or Path.home()) / ".codex" / "sessions"
    if not base.is_dir():
        return []
    rollouts = list(base.rglob("rollout-*.jsonl"))
    return rollouts if rollouts else list(base.rglob("*.jsonl"))


def discover_host_sessions(host="all", project_dir=None, limit=5, home=None):
    """Discover up to `limit` newest transcript files per host (`claude`, `agy`, `codex`)."""
    valid = ("all", "agy", "antigravity", "codex", "claude")
    if host not in valid:
        raise ValueError("host must be all, agy, codex, or claude")
    norm = "agy" if host == "antigravity" else host
    targets = ("claude", "agy", "codex") if norm == "all" else (norm,)
    found = []
    for item in targets:
        files = _host_session_files(item, project_dir, home)
        for path in _sort_newest_paths(files, limit):
            found.append((item, str(path)))
    _log(f"discovered {len(found)} session(s) for host={norm}")
    return found


def detect_host_from_events(events):
    """Infer transcript host (`claude`, `agy`, or `codex`) from parsed records."""
    agy_markers = AGY_TYPES | {"GENERIC", "SYSTEM_MESSAGE", "CHECKPOINT", "ERROR_MESSAGE"}
    for ev in events:
        if not isinstance(ev, dict):
            continue
        etype = ev.get("type")
        if etype in agy_markers:
            return "agy"
        if etype in CODEX_TYPES or etype == "token_usage_record":
            return "codex"
        if etype in CLAUDE_TYPES:
            return "claude"
    return "claude"


def _stringify_payload(payload):
    if payload is None:
        return ""
    if isinstance(payload, str):
        return payload
    return json.dumps(payload, ensure_ascii=False)


def _unwrap_agy_args(raw_args):
    decoded = _decode_double_json(raw_args)
    if isinstance(decoded, dict):
        return {
            key: _decode_double_json(val) if isinstance(val, str) else val
            for key, val in decoded.items()
        }
    return {"raw": decoded} if decoded is not None else {}


def _agy_usage_from_record(ev, totals):
    fields = (
        ("input", ("input_tokens",)),
        ("output", ("output_tokens",)),
        ("cache_read", ("cache_read_tokens", "cache_read_input_tokens")),
        ("cache_write", ("cache_creation_tokens", "cache_write_tokens", "cache_creation_input_tokens")),
    )
    found = False
    for dest, keys in fields:
        for key in keys:
            val = ev.get(key)
            if isinstance(val, int) and not isinstance(val, bool):
                totals[dest] += val
                found = True
                break
    return found


def _agy_register_calls(ev, idx, totals, calls_by_id, pending, tool_calls):
    tcalls = ev.get("tool_calls")
    if not isinstance(tcalls, list):
        return
    for j, call in enumerate(tcalls):
        if not isinstance(call, dict):
            continue
        name = call.get("name") or "unknown"
        raw = call.get("args") if "args" in call else call.get("arguments")
        args = _unwrap_agy_args(raw)
        cid = str(call.get("id") or f"agy:{idx}:{j}")
        totals["tool_calls"] += 1
        calls_by_id[cid] = (name, args)
        pending.append((cid, name, args))
        tool_calls.append((name, args))


def _agy_resolve_call(ev, calls_by_id, pending):
    cid = ev.get("tool_call_id") or ev.get("call_id")
    if cid and cid in calls_by_id:
        return calls_by_id[cid]
    if pending:
        _, name, args = pending.popleft()
        return name, args
    return ev.get("tool_name") or ev.get("name") or "generic_output", {}


def _agy_result_payload(ev):
    for key in ("content", "output", "result", "error"):
        if ev.get(key) is not None:
            return _stringify_payload(ev.get(key))
    return ""


def extract_agy_audit_data(events):
    """Normalize Antigravity transcript records into audit structures."""
    totals = collections.Counter(
        {"api_calls": 0, "tool_calls": 0, "output": 0, "input": 0, "cache_read": 0, "cache_write": 0}
    )
    call_idx, results, tool_calls = [], [], []
    calls_by_id, pending = {}, collections.deque()
    has_real_usage = False
    for i, ev in enumerate(events):
        if not isinstance(ev, dict):
            continue
        etype = ev.get("type")
        if etype == "PLANNER_RESPONSE":
            pending.clear()
            call_idx.append(i)
            totals["api_calls"] += 1
            if _agy_usage_from_record(ev, totals):
                has_real_usage = True
            _agy_register_calls(ev, i, totals, calls_by_id, pending, tool_calls)
        elif etype in ("TOOL_RESPONSE", "GENERIC", "ERROR_MESSAGE"):
            if etype == "ERROR_MESSAGE" and not pending:
                continue
            name, args = _agy_resolve_call(ev, calls_by_id, pending)
            media = ev.get("media")
            results.append({
                "index": i,
                "tool_name": name,
                "args": args,
                "text": _agy_result_payload(ev),
                "media_count": len(media) if isinstance(media, list) else 0,
            })
    return {
        "totals": totals,
        "call_idx": call_idx,
        "results": results,
        "tool_calls": tool_calls,
        "has_real_usage": has_real_usage,
    }


def _codex_parse_args(payload, name):
    raw = payload.get("arguments") if "arguments" in payload else payload.get("input")
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
        except ValueError:
            pass
        key = "command" if name in ("exec", "shell", "exec_command") else "raw"
        return {key: raw}
    return {}


def _codex_output_text_and_media(output):
    if isinstance(output, str):
        return output, 0
    if not isinstance(output, list):
        return _stringify_payload(output), 0
    parts, media_count = [], 0
    for block in output:
        if isinstance(block, dict) and block.get("type") in ("input_text", "output_text", "text"):
            parts.append(str(block.get("text") or ""))
        elif isinstance(block, dict) and "image" in str(block.get("type") or ""):
            media_count += 1
        else:
            parts.append(_stringify_payload(block))
    return "\n".join(part for part in parts if part), media_count


def _codex_delta_usage(tot_u, prev_u):
    fields = ("input_tokens", "cached_input_tokens", "cache_write_input_tokens", "output_tokens")
    delta = {}
    for key in fields:
        cur = int(tot_u.get(key) or 0)
        old = int(prev_u.get(key) or 0)
        delta[key] = cur - old if cur >= old else cur
    return delta


def _codex_apply_token_count(payload, totals, state):
    info = payload.get("info")
    if not isinstance(info, dict):
        return False
    tot_u = info.get("total_token_usage")
    last_u = info.get("last_token_usage")
    if isinstance(tot_u, dict):
        sig = tuple(sorted((k, int(v)) for k, v in tot_u.items() if isinstance(v, (int, float))))
        if sig == state["sig"]:
            return False
        state["sig"] = sig
    if isinstance(last_u, dict) and last_u:
        usage = last_u
    elif isinstance(tot_u, dict) and tot_u:
        usage = _codex_delta_usage(tot_u, state["prev"])
        state["prev"] = tot_u
    else:
        return False
    inp = int(usage.get("input_tokens") or 0)
    cached = int(usage.get("cached_input_tokens") or 0)
    totals["api_calls"] += 1
    totals["input"] += max(0, inp - cached)
    totals["cache_read"] += cached
    totals["cache_write"] += int(usage.get("cache_write_input_tokens") or 0)
    totals["output"] += int(usage.get("output_tokens") or 0)
    return True


def extract_codex_audit_data(events):
    """Normalize Codex rollout records into audit structures."""
    totals = collections.Counter(
        {"api_calls": 0, "tool_calls": 0, "output": 0, "input": 0, "cache_read": 0, "cache_write": 0}
    )
    call_idx, fallback_idx, results, tool_calls = [], [], [], []
    calls_by_id = {}
    tc_state = {"sig": None, "prev": {}}
    has_real_usage = False
    for i, ev in enumerate(events):
        if not isinstance(ev, dict):
            continue
        etype, payload = ev.get("type"), ev.get("payload")
        if not isinstance(payload, dict):
            continue
        ptype = payload.get("type")
        if etype == "event_msg" and ptype == "token_count":
            if _codex_apply_token_count(payload, totals, tc_state):
                call_idx.append(i)
                has_real_usage = True
        elif etype == "response_item" and ptype in ("function_call", "custom_tool_call"):
            cid = payload.get("call_id") or payload.get("id") or f"codex:{i}"
            name = payload.get("name") or ptype
            args = _codex_parse_args(payload, name)
            if cid not in calls_by_id:
                totals["tool_calls"] += 1
            calls_by_id[cid] = (name, args)
            tool_calls.append((name, args))
            fallback_idx.append(i)
        elif etype == "response_item" and ptype in ("function_call_output", "custom_tool_call_output"):
            cid = payload.get("call_id") or payload.get("id")
            name, args = calls_by_id.get(cid, (ptype, {}))
            text, media_count = _codex_output_text_and_media(payload.get("output"))
            results.append({"index": i, "tool_name": name, "args": args, "text": text, "media_count": media_count})
    return {
        "totals": totals,
        "call_idx": call_idx or fallback_idx,
        "results": results,
        "tool_calls": tool_calls,
        "has_real_usage": has_real_usage,
    }
