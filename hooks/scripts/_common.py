"""Shared helpers for the TDQ hooks (stdlib only).

Compliance protocol 0.3.0 (spec §2.1): a hook emits a reminder carrying a CODE, and writes
both kinds of event into the turn ledger:
  - remind : which code the hook reminded about
  - observe: what REALLY happened (which file was edited, which state command ran)
At the end of the turn `stop_gate` pairs the two sides up. The evidence of compliance is the
observable EFFECT, never the model's own claim — which is why no hook reads the transcript
and none of them trusts a `✓ [TDQ:...]` line the model printed itself.
"""
import atexit
import contextlib
import json
import os
import re
import sys
import time
import urllib.parse

_SCRIPTS_DIR = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts")
)
sys.path.insert(0, _SCRIPTS_DIR)
# `utf8_io` first: a hook that dies on a cp1252 console takes the whole turn with it, and every
# reminder below carries `✓` plus Vietnamese. Imported for the side effect, not for a name.
import utf8_io  # noqa: E402,F401 — stdout/stderr become UTF-8 the moment this lands
# The import MUST be `from tdq_state import <name>` and then call `f()` directly, NEVER
# through the module attribute: graphify (0.9.28 and 0.9.42) only emits a cross-file `calls`
# edge for the from-import shape. Call through the attribute and the graph goes blind to the
# whole hook → state chain.
import tdq_state  # noqa: E402 — kept so other modules can `from _common import tdq_state`
from tdq_state import (VALID_MODES, mode_label, resolve_project_dir,  # noqa: E402
                       turn_log_append, turn_log_read)
from search_rules import chuan_hoa_cong_cu_mcp  # noqa: E402

# 0.2.0 dropped the hard gate; 0.3.0 dropped the approval slash command too — the user
# approves in plain chat.
# Every invite offers TWO ways to answer: type a sentence, or type a single letter. The letter
# is the way in for a user who does not write English either (`prompt_context.LETTER` accepts a
# bare `a`–`d`), and the recommendation always sits at A, so "A" always means approved.
APPROVE_HINTS = {
    "spec": 'say "approve spec" or type "A"',
    # The plan gate no longer asks about the mode — that is phase `mode`, right after it.
    # Making the user approve and pick a mode in one sentence is what made the block unreadable.
    "plan": 'say "approve plan" or type "A"',
    # {mode} = the mode the plan PROPOSES (its "Mode thực thi:" line), falling back to main.  # i18n-allow
    # Explained on the spot: an end user has no duty to know what "subagent" means.
    # The "the plan proposes {mode}" part comes FIRST: the reminder is cut from the tail at the
    # character cap, and cutting the proposal away leaves the user guessing what to pick.
    "mode": 'the plan proposes {mode} — say "inline" (I do it step by step right here) '
            'or "sub-agent" (several assistants in parallel), or type "A"/"B"; '
            'the old names main/subagent still work',
    # No skip-QC variant here on purpose (2026-09-23): `muc_qc=off` exists but is never
    # OFFERED — putting the opt-out in the most-read line is offering it.
    "quick": 'say "approve quick" or type "A"',
}

# Built from VALID_MODES, never typed by hand: a binary pair hardcoded here means a plan
# naming the third mode reads back as None, and the mode gate silently proposes the wrong
# one. Longest code first, because the regex takes the FIRST matching branch: a short code
# that is the prefix of a longer one would swallow the tail if it came first.
_MODE_NHANH = "|".join(re.escape(m) for m in sorted(VALID_MODES, key=len, reverse=True))
_PLAN_MODE = re.compile(r"Mode thực thi:\s*(%s)" % _MODE_NHANH, re.IGNORECASE)  # i18n-allow


def plan_mode(cwd, state):
    """The mode settled in plan_file (its 'Mode thực thi:' line), None when not written yet."""  # i18n-allow
    rel = (state or {}).get("plan_file")
    if not rel:
        return None
    path = rel if os.path.isabs(rel) else os.path.join(cwd, rel)
    try:
        with open(path, encoding="utf-8") as f:
            match = _PLAN_MODE.search(f.read())
    except OSError:
        return None
    return match.group(1).lower() if match else None

# The CLOSED list of codes (spec §2.1). Adding a new code means editing the spec first.
# 2026-09-17: the sixth code, TDQ:GON — the lean-law channels (SessionStart, SubagentStart
# carry the law body; UserPromptSubmit carries one pointer line). Declared in spec §5 first.
# 2026-10-02: the seventh, TDQ:DOC — `read_gate.py` on a whole-file re-read. Declared in spec
# 2026-09-28-2324 §2 first, and documented in `reminder-codes.md` with the other six.
# 2026-10-03: the eighth, TDQ:SEARCH — `search_gate.py` DENIES a code search that skips the
# concept layer. The second blocking point of the workflow; why, in `docs/kien-truc.md` 2026-10-03
# and spec 2026-10-03-0015 §3.
# 2026-10-03: the ninth, TDQ:ASK — `ask_gate.py` REMINDS (never blocks) when AskUserQuestion is
# called in implement/qc: an unmet spec threshold is recorded with `lech add`, not asked about.
# Why, in `docs/kien-truc.md` 2026-10-03 and spec 2026-10-03-0732 §3.
# 2026-10-08: the tenth, TDQ:LSP — `lsp_gate.py` DENIES `mcp__lsp__start_lsp` sent without a
# `language_id` or with a (root, language) pair no LSP module of the project has. The reason is a
# wrong call, not a missing approval; why, in `docs/kien-truc.md` 2026-10-08 and spec
# 2026-10-07-2225 §3.
AGY_CODES = (
    "EDIT", "TEST", "TICK", "DIRTY", "LOG", "READ", "SEARCH", "NO-PLAN-MODE",
    "LSP", "LSP-WAIT", "COMPACT", "GON", "UNFINISHED", "PAUSE", "LECH",
    "SETUP", "SUBAGENT", "VUNG", "GATE", "ANCHOR", "ASK", "READONLY",
    "SCOPE", "FEEDBACK", "PLAIN",
)
CODES = ("TDQ:NEXT", "TDQ:APPROVE", "TDQ:LOG", "TDQ:STATE", "TDQ:GIT", "TDQ:GON",
         "TDQ:DOC", "TDQ:SEARCH", "TDQ:ASK", "TDQ:LSP", "TDQ:PLAIN")

# The token budget cap (spec §2.7) — measured on the reminder content.
MAX_REMIND_CHARS = 200
MAX_REMIND_LINES = 3

_AGY_TOOLS = frozenset({
    "run_command", "edit_file", "write_file", "write_to_file", "replace_file_content",
    "multi_replace_file_content", "read_file", "view_file", "grep_search",
    "find_by_name", "list_dir", "search_directory", "find_file", "list_directory",
    "invoke_subagent", "swarm", "define_subagent", "ask_question", "ask_user_question",
    "call_mcp_tool", "manage_task", "send_message", "enter_plan_mode", "exit_plan_mode",
})
_AGY_PAYLOAD_KEYS = (
    "conversation_id", "conversationId", "trajectory_id", "transcriptPath",
    "workingDirectory", "user_message", "agent_step_idx", "toolName", "toolInput",
    "workspacePaths", "toolCall", "stepIdx", "invocationNum", "executionNum",
    "terminationReason", "lastUserInput", "continuationActive", "hookEventName",
)
TERMINAL_STOP_REASONS = frozenset({
    "USER_CANCELED", "ERROR", "MAX_INVOCATIONS", "MAX_FORCED_INVOCATIONS",
    "MAX_TOKEN_BUDGET_EXCEEDED", "TERMINAL_CUSTOM_HOOK",
})
_RUNTIME_STATE = {
    "event": None,
    "is_agy": False,
    "deny_reason": None,
    "stop_reason": None,
    "context_lines": [],
    "registered": False,
    "tool_args_present": False,
    "overwrite": {},
    "collapsed_payload": None,
}


def has_tool_args():
    """Return True when the active payload carried a valid tool argument dict."""
    return bool(_RUNTIME_STATE.get("tool_args_present"))


def _parse_event_flag(argv=None):
    args = list(argv if argv is not None else sys.argv[1:])
    for idx, tok in enumerate(args):
        if tok == "--event" and idx + 1 < len(args):
            return args[idx + 1]
    return None


def _is_antigravity_payload(raw, event=None):
    """Detect Antigravity protocol strictly from flag/host/payload markers, never bare env."""
    if event:
        return True
    if os.environ.get("TDQ_HOST") == "antigravity":
        return True
    if not isinstance(raw, dict):
        return False
    if any(k in raw for k in _AGY_PAYLOAD_KEYS):
        return True
    tname = str(raw.get("tool_name") or raw.get("toolName") or "")
    return tname in _AGY_TOOLS or (tname.startswith("mcp_") and not tname.startswith("mcp__"))


def is_agy():
    """Return True when the active hook invocation is running under Antigravity protocol."""
    return bool(_RUNTIME_STATE["is_agy"])


def _agy_active(payload=None):
    return bool(_RUNTIME_STATE["is_agy"] or (payload is not None and _is_antigravity_payload(payload)))


def _unwrap_call_mcp(tool_name, tool_input):
    """Delegate call_mcp_tool and eager AGY unwrapping to scripts/search_rules.py."""
    tname, tinput, _has_args = chuan_hoa_cong_cu_mcp(tool_name, tool_input)
    return tname, tinput


def extract_workspace_path(payload):
    """Return first local workspace path from Antigravity `workspacePaths`, decoding file:// URIs."""
    if not isinstance(payload, dict):
        return None
    wpaths = payload.get("workspacePaths")
    if not isinstance(wpaths, list):
        return None
    for entry in wpaths:
        if not isinstance(entry, str) or not entry.strip():
            continue
        raw = entry.strip()
        if raw.lower().startswith("file://"):
            parsed = urllib.parse.unquote(urllib.parse.urlparse(raw).path or "")
            if os.name == "nt" and len(parsed) >= 3 and parsed[0] == "/" and parsed[2] == ":":
                parsed = parsed[1:]
            raw = parsed or raw
        if raw:
            return raw
    return None


def _flush_agy_stdout():
    """Single-JSON stdout emitter called via atexit for Antigravity hook protocol."""
    if not _RUNTIME_STATE["is_agy"]:
        return
    ev = _RUNTIME_STATE["event"]
    text = "\n".join(line for line in _RUNTIME_STATE["context_lines"] if line)

    if ev == "PreToolUse":
        if _RUNTIME_STATE["deny_reason"]:
            out = {"decision": "deny", "reason": _RUNTIME_STATE["deny_reason"]}
        else:
            out = {"decision": "allow"}
            if _RUNTIME_STATE.get("overwrite"):
                out["overwrite"] = dict(_RUNTIME_STATE["overwrite"])
        sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
        sys.stdout.flush()
        return

    if ev == "PostToolUse":
        sys.stdout.write("{}\n")
        sys.stdout.flush()
        return

    if ev in ("SessionStart", "PreInvocation", "PostInvocation"):
        out = {"injectSteps": [{"systemMessage": {"systemMessage": text}}]} if text else {}
        sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
        sys.stdout.flush()
        return

    if ev == "Stop":
        if _RUNTIME_STATE["stop_reason"]:
            out = {"decision": "continue", "reason": _RUNTIME_STATE["stop_reason"]}
        else:
            out = {"decision": "allow"}
        sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
        sys.stdout.flush()
        return

    # Legacy union fallback when invoked without --event or hookEventName
    if _RUNTIME_STATE["deny_reason"]:
        reason = _RUNTIME_STATE["deny_reason"]
        payload = {
            "allow_tool": False,
            "decision": "deny",
            "reason": reason,
            "message": reason,
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            },
        }
        sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
        sys.stdout.flush()
        return
    if _RUNTIME_STATE["stop_reason"]:
        payload = {"decision": "continue", "reason": _RUNTIME_STATE["stop_reason"]}
        sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
        sys.stdout.flush()
        return
    if text:
        sys.stdout.write(json.dumps({
            "additionalContext": text,
            "injectSteps": [{"systemMessage": {"systemMessage": text}}],
        }, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def _ensure_atexit():
    if not _RUNTIME_STATE["registered"]:
        atexit.register(_flush_agy_stdout)
        _RUNTIME_STATE["registered"] = True


def _extract_raw_tool_container(payload, tool_call):
    """Return (raw_container, container_key_present) across AGY/Claude aliases."""
    for key in ("tool_input", "toolInput"):
        if key in payload and payload[key] is not None:
            return payload[key], True
    if "args" in tool_call and tool_call["args"] is not None:
        return tool_call["args"], True
    for key in ("arguments", "input"):
        if key in payload and payload[key] is not None:
            return payload[key], True
    return None, False


def _normalize_tool_aliases(tname, tinput):
    """Normalize Antigravity/Claude tool argument aliases (paths, commands, read ranges)."""
    out = dict(tinput) if isinstance(tinput, dict) else {}
    if "file_path" not in out:
        for alias in ("TargetFile", "Path", "AbsolutePath", "path", "target_file"):
            if isinstance(out.get(alias), str) and out[alias].strip():
                out["file_path"] = out[alias]
                break
    if "command" not in out:
        for alias in ("CommandLine", "cmd"):
            if isinstance(out.get(alias), str) and out[alias].strip():
                out["command"] = out[alias]
                break
    if tname in ("read_file", "view_file", "Read") or any(k in out for k in ("StartLine", "EndLine", "ByteOffset")):
        if "offset" not in out and "StartLine" in out:
            out["offset"] = out.get("StartLine")
        if "limit" not in out and "StartLine" in out and "EndLine" in out:
            try:
                sl = int(out["StartLine"])
                el = int(out["EndLine"])
                if el >= sl:
                    out["limit"] = (el - sl) + 1
            except (TypeError, ValueError):
                pass
        if "limit" not in out and "ByteOffset" in out and "EndLine" not in out:
            out["limit"] = 150
    return out


def normalize_payload(raw):
    """Normalize Antigravity 2.0 and Claude Code hook payloads into one canonical dict."""
    event = _parse_event_flag()
    if event is None and isinstance(raw, dict) and raw.get("hookEventName"):
        event = str(raw.get("hookEventName"))
    agy = _is_antigravity_payload(raw, event=event)
    _RUNTIME_STATE.update({
        "event": event,
        "is_agy": agy,
        "deny_reason": None,
        "stop_reason": None,
        "context_lines": [],
        "tool_args_present": False,
    })
    if not isinstance(raw, dict):
        return {}
    payload = dict(raw)
    has_args = "tool_input" in payload and isinstance(payload["tool_input"], dict)
    if agy:
        if not payload.get("hook_event_name") and event:
            payload["hook_event_name"] = event
        tool_call = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
        orig_tname = str(payload.get("tool_name") or payload.get("toolName") or tool_call.get("name") or "")
        if orig_tname.startswith("CORTEX_STEP_TYPE_"):
            orig_tname = orig_tname[len("CORTEX_STEP_TYPE_"):].lower()
        raw_container, has_container = _extract_raw_tool_container(payload, tool_call)
        tname, tinput, args_present = chuan_hoa_cong_cu_mcp(orig_tname, raw_container)
        _RUNTIME_STATE["raw_tool_name"] = orig_tname
        has_args = bool(has_container and args_present)
        if not payload.get("hook_event_name") and payload.get("hookEventName"):
            payload["hook_event_name"] = payload.get("hookEventName")
        if orig_tname != "call_mcp_tool" and tname != orig_tname:
            payload["original_tool_name"] = orig_tname
        tinput = _normalize_tool_aliases(tname, tinput)
        if "tool_name" in payload or "toolName" in payload or tname:
            payload["tool_name"] = tname
        if any(k in payload for k in ("tool_input", "toolInput", "toolCall", "arguments", "input")) or tinput:
            payload["tool_input"] = tinput
        if not payload.get("prompt") and isinstance(payload.get("lastUserInput"), str) and payload["lastUserInput"].strip():
            payload["prompt"] = payload["lastUserInput"]
        if "continuationActive" in payload and "stop_hook_active" not in payload:
            payload["stop_hook_active"] = bool(payload["continuationActive"])

    expected = {"cwd": str, "session_id": str, "tool_name": str,
                "hook_event_name": str, "prompt": str, "source": str,
                "agent_type": str, "stop_hook_active": bool, "tool_input": dict}
    for field, kind in expected.items():
        if field in payload and not isinstance(payload[field], kind):
            tdq_state._warn(f"Hook payload field rejected: {field}")
            payload.pop(field)
            if field == "tool_input":
                payload["tool_input"] = {}
                payload.pop("tool_name", None)
                has_args = False
    _RUNTIME_STATE["tool_args_present"] = bool(has_args)
    _sanitize_tool_input(payload)
    if (
        agy
        and str(payload.get("hook_event_name") or "") == "PreToolUse"
        and payload.get("tool_name") in ("ask_question", "ask_user_question")
        and _RUNTIME_STATE.get("raw_tool_name") != "call_mcp_tool"
    ):
        maybe_stash_pending_ui_call_py(payload)
    return payload


def set_overwrite(fields):
    """Merge Antigravity PreToolUse `overwrite` fields (e.g. CommandLine)."""
    if not isinstance(fields, dict) or not fields:
        return
    cur = _RUNTIME_STATE.setdefault("overwrite", {})
    for key, val in fields.items():
        if isinstance(key, str) and val is not None:
            cur[key] = val


def begin_collapsed_session(payload):
    """Normalize once (if needed) and cache payload for in-process gates."""
    raw = dict(payload) if isinstance(payload, dict) else {}
    norm = normalize_payload(raw) if _RUNTIME_STATE.get("event") is None else raw
    _RUNTIME_STATE["collapsed_payload"] = dict(norm)
    _RUNTIME_STATE["overwrite"] = {}
    return dict(norm)


def end_collapsed_session():
    """Clear cached collapsed payload while keeping overwrite/deny state."""
    _RUNTIME_STATE["collapsed_payload"] = None


def read_payload():
    """Read an object payload and discard ill-typed protocol fields."""
    _ensure_atexit()
    cached = _RUNTIME_STATE.get("collapsed_payload")
    if cached is not None:
        return dict(cached)
    _RUNTIME_STATE["overwrite"] = {}
    try:
        payload = json.load(sys.stdin)
    except (ValueError, OSError, UnicodeError):
        tdq_state._warn("Hook payload rejected: invalid JSON or unreadable stdin")
        return normalize_payload({})
    if not isinstance(payload, dict):
        tdq_state._warn("Hook payload rejected: expected an object")
        return normalize_payload({})
    return normalize_payload(payload)


def _sanitize_tool_input(payload):
    tool_input = payload.get("tool_input", {})
    expected = {"command": (str, list), "cmd": str, "file_path": str,
                "notebook_path": str, "path": str, "pattern": str,
                "root_dir": str, "language_id": str}
    for field in tool_input.keys() & expected.keys():
        value = tool_input[field]
        valid = isinstance(value, expected[field])
        if isinstance(value, list):
            valid = isinstance(value, expected[field]) and all(
                isinstance(arg, str) for arg in value)
        if not valid:
            tdq_state._warn(f"Hook payload field rejected: tool_input.{field}")
            tool_input.pop(field)
            payload.pop("tool_name", None)


def payload_cwd(payload):
    """The project root for state — the payload cwd may be a subdirectory or a worktree."""
    if isinstance(payload, dict):
        for key in ("cwd", "workingDirectory", "working_directory", "workspace_root", "project_root", "root"):
            val = payload.get(key)
            if isinstance(val, str) and val.strip():
                return resolve_project_dir(val)
        ws_path = extract_workspace_path(payload)
        if ws_path:
            return resolve_project_dir(ws_path)
    return resolve_project_dir(os.getcwd())


def session_id(payload):
    if not isinstance(payload, dict):
        return "default" if _RUNTIME_STATE["is_agy"] else ""
    if _agy_active(payload):
        for key in ("conversation_id", "conversationId", "session_id", "sessionId", "trajectory_id"):
            val = payload.get(key)
            if isinstance(val, str) and val.strip():
                return re.sub(r"[^A-Za-z0-9._-]", "_", val.strip())[:64]
        return "default"
    return str(payload.get("session_id") or "")


# ------------------------------------------------------------------ NTFS locks & shards

def _runtime_dir(cwd):
    return os.path.join(cwd, "docs", "tdq", ".tdq-runtime")


def _shard_turn_path(cwd, conv_id):
    return os.path.join(_runtime_dir(cwd), f"turns-{conv_id}.jsonl")


@contextlib.contextmanager
def with_ntfs_lock(lock_path, attempts=200):
    """Acquire a non-blocking Windows NTFS byte lock with exponential backoff."""
    parent = os.path.dirname(lock_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    lf = None
    locked = False
    for attempt in range(attempts):
        try:
            if os.name == "nt":
                import msvcrt
                lf = open(lock_path, "a+b")
                lf.seek(0)
                msvcrt.locking(lf.fileno(), msvcrt.LK_NBLCK, 1)
                locked = True
            break
        except OSError:
            if lf is not None:
                try:
                    lf.close()
                except OSError:
                    pass
                lf = None
            if attempt == attempts - 1:
                yield False
                return
            time.sleep(min(0.02, 0.002 * (attempt % 10 + 1)))
    try:
        yield True
    finally:
        if lf is not None:
            if locked and os.name == "nt":
                import msvcrt
                try:
                    lf.seek(0)
                    msvcrt.locking(lf.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
            try:
                lf.close()
            except OSError:
                pass


def _lock_and_append_jsonl(path, row):
    """Append one JSONL record under a dedicated NTFS lockfile for zero contention drops."""
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    raw = (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8")
    with with_ntfs_lock(path + ".lock") as ok:
        if not ok:
            return False
        try:
            with open(path, "ab") as fh:
                fh.write(raw)
                fh.flush()
            return True
        except OSError:
            return False


def _read_jsonl(path):
    rows = []
    if not os.path.isfile(path):
        return rows
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                s = line.strip()
                if not s:
                    continue
                try:
                    rows.append(json.loads(s))
                except ValueError:
                    continue
    except OSError:
        pass
    return rows


# ------------------------------------------------------------------ turn ledger

def observe(cwd, payload, event, **fields):
    """Record one real, observed action.

    Any `path` is written with forward slashes, whatever the host. The ledger is compared
    against git output (which always prints `/`) and against prefixes like `docs/workinglog`,
    so letting a Windows `\\` through would make the same file look like two different ones to
    every reader downstream.
    """
    if isinstance(fields.get("path"), str):
        fields["path"] = fields["path"].replace(os.sep, "/")
    sid = session_id(payload)
    if _agy_active(payload):
        kind = fields.pop("kind", "observe")
        row = {"ts": tdq_state.now_iso(), "kind": kind, "event": event, "session": sid, **fields}
        _lock_and_append_jsonl(_shard_turn_path(cwd, sid), row)
        return
    turn_log_append(cwd, "observe", session=sid, event=event, **fields)


def turn_rows(cwd, payload=None):
    sid = session_id(payload) if payload is not None else None
    rows = turn_log_read(cwd, session=sid)
    if payload is not None and _agy_active(payload) and sid:
        shard = _read_jsonl(_shard_turn_path(cwd, sid))
        if shard:
            return list(rows) + shard
    return rows


def already_reminded(cwd, payload, code, rows=None):
    """Has this code already been reminded in the current turn (dedupe: once per code/turn)?

    `rows`: an already-read turn ledger (P0-3 — avoids re-reading `.tdq-turn.jsonl` when the
    caller got rows from another read inside the same invoke). None → read it here.
    """
    if rows is None:
        rows = turn_rows(cwd, payload)
    return any(
        (r.get("kind") == "remind" or r.get("event") == "remind")
        and r.get("code") == code
        for r in rows
    )


def _fmt_tag(code):
    c = str(code)
    return f"[{c}]" if c.startswith("TDQ:") else f"[TDQ:{c}]"


def emit_context(lines):
    """Queue additionalContext lines for Antigravity or print on stdout for Claude."""
    text = "\n".join(str(l) for l in lines if l) if isinstance(lines, (list, tuple)) else str(lines or "")
    if not text:
        return
    if _RUNTIME_STATE["is_agy"]:
        _ensure_atexit()
        _RUNTIME_STATE["context_lines"].append(text)
    else:
        print(text)


def queue_remind(cwd, payload, code, text):
    """Queue a PreToolUse reminder to flush cleanly at PostInvocation / PreInvocation."""
    sid = session_id(payload)
    qpath = os.path.join(_runtime_dir(cwd), f"pending-reminders-{sid}.jsonl")
    _lock_and_append_jsonl(qpath, {"code": code, "text": text})


def flush_pending_reminders(cwd, conv_id):
    """Pop queued PreToolUse reminders for conv_id so next invocation sees them."""
    qpath = os.path.join(_runtime_dir(cwd), f"pending-reminders-{conv_id}.jsonl")
    with with_ntfs_lock(qpath + ".lock"):
        rows = _read_jsonl(qpath)
        if rows:
            try:
                os.remove(qpath)
            except OSError:
                pass
    return [r.get("text", "") for r in rows if r.get("text")]


def _tuyet_doi(text, cwd):
    """Make every `python3 scripts/X.py` in a reminder runnable from THIS project.

    Applied AFTER `trim`: the 200-character cap measures what the reminder says, while the path
    prefix is mechanical. Rewriting before the cap would cut a command in half, and a command cut
    in half is one the agent cannot run.
    """
    return tdq_state.lenh_cho_project(text, cwd)


def trim(lines):
    """Force it under the cap: <= 3 lines, <= 200 characters."""
    lines = [l for l in lines if l][:MAX_REMIND_LINES]
    text = "\n".join(lines)
    if len(text) > MAX_REMIND_CHARS:
        text = text[:MAX_REMIND_CHARS - 1].rstrip() + "…"
    return text


def _as_lines(lines):
    if isinstance(lines, str):
        return lines.splitlines() or [lines]
    return [str(l) for l in (lines or [])]


def remind(cwd, payload, code, lines, event="PreToolUse", rows=None, decide=True):
    """Remind Claude with a CODE WITHOUT blocking the tool, then exit.

    The 3-line shape (spec §2.1): the job to do · how to do it · the echo line to print.
    A code already reminded this turn stays silent (dedupe) so no tokens are burnt.
    `rows`: an already-read turn ledger — see `already_reminded` (P0-3).
    `decide=False` leaves out `permissionDecision`: for AskUserQuestion the tool IS the question
    to the user, and an "allow" from a hook may answer it (`ask_gate.py`, 2026-10-03).
    """
    if already_reminded(cwd, payload, code, rows=rows):
        if _agy_active(payload):
            return False
        sys.exit(0)
    line_list = _as_lines(lines)
    tag = _fmt_tag(code)
    head = line_list[0] if line_list else ""
    prefixed = head if head.startswith(("[TDQ:", f"[{code}]")) else f"{tag} {head}"
    body = _tuyet_doi(trim([prefixed] + line_list[1:]), cwd)
    sid = session_id(payload)
    if _agy_active(payload):
        _ensure_atexit()
        row = {"ts": tdq_state.now_iso(), "kind": "remind", "event": "remind",
               "session": sid, "code": code, "source_event": event}
        _lock_and_append_jsonl(_shard_turn_path(cwd, sid), row)
        if (_RUNTIME_STATE["event"] or event) == "PreToolUse":
            queue_remind(cwd, payload, code, body)
        else:
            emit_context([body])
        return True
    turn_log_append(cwd, "remind", session=sid, code=code)
    out = {"hookEventName": event}
    if decide:
        out["permissionDecision"] = "allow"
        out["permissionDecisionReason"] = "TDQ: a reminder, not a block."
    out["additionalContext"] = body
    print(json.dumps({"hookSpecificOutput": out}, ensure_ascii=False))
    sys.exit(0)


def format_denial(code, lines, repeat_count=0, day_du=False):
    """Format denial lines according to first vs repeat occurrence in the turn (O07).

    - First occurrence (repeat_count == 0): full remediation instructions.
    - Repeat occurrence (repeat_count > 0): concise message saving context tokens
      while preserving the actionable recovery path.
    """
    line_list = _as_lines(lines)
    tag_full = _fmt_tag(code)
    head = line_list[0] if line_list else ""
    first_line = head if head.startswith(("[TDQ:", f"[{code}]")) else f"{tag_full} {head}"
    dong = [first_line] + list(line_list[1:])
    if repeat_count <= 0:
        return "\n".join(l for l in dong if l) if day_du else trim(dong)

    tag = f"{tag_full} (lặp x{repeat_count + 1})" if repeat_count > 1 else f"{tag_full} (lặp)"  # i18n-allow
    first_summary = head.strip()

    action_summary = []
    for l in line_list[1:]:
        l_s = l.strip()
        if not l_s:
            continue
        action_summary.append(l_s)

    repeat_body = [f"{tag} {first_summary}"]
    if action_summary:
        # Keep only the primary actionable remediation line on repeat
        primary_action = action_summary[0]
        if primary_action.endswith(":") and len(action_summary) > 1:
            primary_action = f"{primary_action} {action_summary[1]}"
        repeat_body.append(f"Gỡ nhanh: {primary_action}")  # i18n-allow

    res = "\n".join(repeat_body)
    return res if day_du else trim(repeat_body)


def block(cwd, payload, code, lines, event="PreToolUse", day_du=False):
    """BLOCK the tool with a CODE, then exit.

    Two deliberate differences from `remind()`:
    - `permissionDecision: "deny"` — the tool does not run.
    - NO dedupe by code: does not turn deny into allow. The blocking condition
      remains active while the job is undone.
    - O07: Repeated denials in the same turn with the same reason/evidence are
      formatted concisely to minimize token consumption while preserving the
      actionable remediation. New reasons or first occurrences emit full remediation.
    Written to the turn ledger under kind `block` with repeat metadata.

    `day_du=True` keeps the whole reason instead of `trim`ming it to 200 characters. Use it only
    when the reason IS the way out — the search gate's denial names the exact query to run
    instead, and a reason cut in half leaves the agent blocked with no instruction.
    """
    rows = turn_rows(cwd, payload)
    line_list = _as_lines(lines)
    reason_key = line_list[0].strip() if line_list else ""
    prev_blocks = [r for r in rows if r.get("kind") == "block" and r.get("code") == code and r.get("reason_key") == reason_key]
    repeat_count = len(prev_blocks)
    sid = session_id(payload)
    ly_do = _tuyet_doi(format_denial(code, line_list, repeat_count=repeat_count, day_du=day_du), cwd)

    if _agy_active(payload):
        _ensure_atexit()
        row = {"ts": tdq_state.now_iso(), "kind": "block", "event": "block",
               "session": sid, "code": code, "reason_key": reason_key,
               "repeat_count": repeat_count, "source_event": event}
        _lock_and_append_jsonl(_shard_turn_path(cwd, sid), row)
        _RUNTIME_STATE["deny_reason"] = ly_do
        sys.exit(0)

    turn_log_append(cwd, "block", session=sid, code=code,
                    reason_key=reason_key, repeat_count=repeat_count)
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": event,
            "permissionDecision": "deny",
            "permissionDecisionReason": ly_do,
        }
    }, ensure_ascii=False))
    sys.exit(0)


def remind_force(cwd, payload, code, lines, event="PreToolUse"):
    """Like `remind()` but WITHOUT dedupe by code — for when another hook (e.g. edit_gate.py)
    already claimed that code this turn and this reminder still has to get out."""
    line_list = _as_lines(lines)
    tag = _fmt_tag(code)
    head = line_list[0] if line_list else ""
    prefixed = head if head.startswith(("[TDQ:", f"[{code}]")) else f"{tag} {head}"
    body = _tuyet_doi(trim([prefixed] + line_list[1:]), cwd)
    sid = session_id(payload)
    if _agy_active(payload):
        _ensure_atexit()
        row = {"ts": tdq_state.now_iso(), "kind": "remind", "event": "remind",
               "session": sid, "code": code, "source_event": event, "force": True}
        _lock_and_append_jsonl(_shard_turn_path(cwd, sid), row)
        if (_RUNTIME_STATE["event"] or event) == "PreToolUse":
            queue_remind(cwd, payload, code, body)
        else:
            emit_context([body])
        return True
    turn_log_append(cwd, "remind", session=sid, code=code)
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": event,
            "permissionDecision": "allow",
            "permissionDecisionReason": "TDQ: a reminder, not a block.",
            "additionalContext": body,
        }
    }, ensure_ascii=False))
    sys.exit(0)


def stop_block(cwd, payload, reason, code="STOP", stop_hook_active=None):
    """Emit Stop block decision: decision='continue' for Antigravity, decision='block' for Claude."""
    sid = session_id(payload)
    if _agy_active(payload):
        _ensure_atexit()
        row = {"ts": tdq_state.now_iso(), "kind": "stop_block", "event": "stop_block",
               "session": sid, "code": code}
        _lock_and_append_jsonl(_shard_turn_path(cwd, sid), row)
        _RUNTIME_STATE["stop_reason"] = reason
        return
    out = {"decision": "block", "reason": reason}
    if stop_hook_active is not None:
        out["stop_hook_active"] = stop_hook_active
    print(json.dumps(out, ensure_ascii=False))


def is_qc_report_target(target_path, cwd):
    """Allow tdq-qc-tester writes ONLY to markdown files strictly inside docs/tdq/qc/."""
    if not isinstance(target_path, str) or not target_path.strip():
        return False
    base = cwd or "."
    qc_root = os.path.realpath(os.path.join(base, "docs", "tdq", "qc"))
    abs_target = os.path.realpath(target_path if os.path.isabs(target_path) else os.path.join(base, target_path))
    try:
        common = os.path.commonpath([abs_target, qc_root])
    except ValueError:
        return False
    if common != qc_root or abs_target == qc_root:
        return False
    return abs_target.lower().endswith(".md")


_SCOPED_ARTIFACT_ROLES = frozenset({
    "tdq-explorer", "explorer", "tdq-debugger", "debugger", "tdq-reviewer", "reviewer",
})
_SCOPED_ARTIFACT_EXTS = frozenset({".md", ".json", ".jsonl"})
_SCOPED_SLUG_RE = re.compile(r"^[A-Za-z0-9._-]+$")
INVESTIGATE_GON_TEXT = (
    "[{ma}] muc_gat={muc} · investigate mode: cite file:line or URL+ts per claim.\n"
    "Write ONLY inside assigned artifact shard; never edit source files.\n"
    "Synthesize via evidence shards."
)


def _canonicalize_with_tail(abs_path):
    """Walk ancestors up to deepest existing dir, canonicalize, and re-append normalized tail."""
    cur = os.path.normpath(abs_path)
    tail = []
    while cur and not os.path.exists(cur):
        parent, seg = os.path.split(cur)
        if parent == cur or not seg:
            return None
        if seg == "..":
            return None
        tail.append(seg)
        cur = parent
    if not cur:
        return None
    real_base = os.path.realpath(cur)
    return os.path.join(real_base, *reversed(tail)) if tail else real_base


def is_investigation_artifact_target(target_path, cwd, role=None, state=None):
    """5-layer scoped-write check for investigation artifact shards."""
    if not isinstance(target_path, str) or not target_path.strip() or "\x00" in target_path:
        return False
    after_drive = target_path[2:] if len(target_path) >= 2 and target_path[1] == ":" else target_path
    if ":" in after_drive or ".." in [seg for seg in re.split(r"[\\/]+", target_path) if seg]:
        return False
    r_low = str(role or "").strip().lower()
    if any(b in r_low for b in ("security-reviewer", "browser", "qc-tester")) or r_low not in _SCOPED_ARTIFACT_ROLES:
        return False
    if state is None:
        state = tdq_state.load(cwd, heal=False) or {}
    slug = str(state.get("active_request") or "").strip() if isinstance(state, dict) else ""
    if not slug or not _SCOPED_SLUG_RE.match(slug) or ".." in slug:
        return False
    base = cwd or "."
    root_real = os.path.realpath(base)
    raw_abs = target_path if os.path.isabs(target_path) else os.path.join(root_real, target_path)
    resolved = _canonicalize_with_tail(raw_abs)
    if not resolved:
        return False
    try:
        if os.path.commonpath([resolved, root_real]) != root_real or resolved == root_real:
            return False
    except ValueError:
        return False
    rel_posix = os.path.relpath(resolved, root_real).replace("\\", "/")
    fname = os.path.basename(rel_posix).lower()
    ext = os.path.splitext(fname)[1]
    if ext not in _SCOPED_ARTIFACT_EXTS:
        return False
    if fname.startswith("evidence") or ((fname.startswith("trial_") or fname.startswith("rec_")) and ext == ".json"):
        return False
    rel_cmp = rel_posix.lower() if sys.platform == "win32" else rel_posix
    slug_cmp = slug.lower() if sys.platform == "win32" else slug
    art_prefix = f"docs/tdq/artifacts/{slug_cmp}/"
    if rel_cmp.startswith(art_prefix) and len(rel_cmp) > len(art_prefix):
        return True
    res_prefix = "docs/tdq/research/"
    if rel_cmp.startswith(res_prefix):
        tail = rel_cmp[len(res_prefix):]
        if "/" not in tail and (tail == f"{slug_cmp}.md" or (tail.startswith(f"{slug_cmp}-") and ext == ".md" and len(tail) > len(slug_cmp) + 4)):
            return True
    return False


def append_agent_telemetry(cwd, record):
    """Append one per-role execution telemetry record to docs/tdq/.tdq-agent-telemetry.jsonl."""
    base = cwd or "."
    path = os.path.join(base, "docs", "tdq", ".tdq-agent-telemetry.jsonl")
    row = {
        "ts": record.get("ts") or tdq_state.now_iso(),
        "session": str(record.get("session") or ""),
        "role": str(record.get("role") or "unknown"),
        "task_id": str(record.get("task_id") or ""),
        "status": str(record.get("status") or "done"),
        "model": str(record.get("model") or ""),
        "effort": str(record.get("effort") or ""),
        "elapsed_s": record.get("elapsed_s"),
        "attempt": int(record.get("attempt") or 1),
        "files_count": int(record.get("files_count") or 0),
        "first_pass": bool(record.get("first_pass", True)),
        "outcome": str(record.get("outcome") or record.get("status") or "done"),
        "handoff_valid": bool(record.get("handoff_valid", False)),
    }
    _lock_and_append_jsonl(path, row)
    tdq_state._info(f"telemetry: role={row['role']} task={row['task_id']} status={row['status']}")
    return path


def register_subagent_role(cwd, conv_id, role, target_task="", model="", effort=""):
    """Persist dispatched subagent role under .tdq-runtime/sessions.json for role-aware gates."""
    path = os.path.join(_runtime_dir(cwd), "sessions.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with with_ntfs_lock(path + ".lock"):
        data = {}
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
            except (OSError, ValueError):
                data = {}
        if not isinstance(data, dict):
            data = {}
        entry = {"role": role, "task": target_task, "at": time.time()}
        if model:
            entry["model"] = str(model)
        if effort:
            entry["effort"] = str(effort)
        data[str(conv_id)] = entry
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, ensure_ascii=False)
        except OSError:
            pass


def detect_subagent(payload, cwd):
    """Detect subagent invocation and resolve role via sessions.json or step-0 transcriptPath."""
    sid = session_id(payload)
    spath = os.path.join(_runtime_dir(cwd), "sessions.json")
    if os.path.isfile(spath):
        try:
            with open(spath, "r", encoding="utf-8") as fh:
                reg = json.load(fh)
            if isinstance(reg, dict) and sid in reg:
                rec = reg[sid]
                return {
                    "is_subagent": True,
                    "role": rec.get("role"),
                    "task": rec.get("task", ""),
                    "model": rec.get("model", ""),
                    "effort": rec.get("effort", ""),
                }
        except (OSError, ValueError):
            pass
    if isinstance(payload, dict):
        explicit_role = payload.get("agent_type") or payload.get("agentType")
        if explicit_role:
            return {"is_subagent": True, "role": str(explicit_role), "task": ""}
    tpath = (payload or {}).get("transcriptPath") if isinstance(payload, dict) else None
    if isinstance(tpath, str) and os.path.isfile(tpath):
        try:
            with open(tpath, "r", encoding="utf-8", errors="replace") as fh:
                first_line = fh.readline()
            if first_line:
                rec = json.loads(first_line)
                txt = str(rec.get("content") or rec)
                for role_name in (
                    "tdq-security-reviewer", "tdq-reviewer", "tdq-qc-tester",
                    "tdq-implementer", "tdq-build-resolver", "tdq-refactor-cleaner",
                    "tdq-explorer", "tdq-debugger",
                ):
                    if role_name in txt:
                        register_subagent_role(cwd, sid, role_name)
                        return {"is_subagent": True, "role": role_name, "task": ""}
        except (OSError, ValueError):
            pass
    return {"is_subagent": False, "role": None, "task": ""}


def echo_line(code, what):
    return f"When done, print: ✓ [{code}] {what}"


def approve_hint(target, mode=None):
    hint = APPROVE_HINTS.get(target, "say approve")
    if target == "mode":
        # Print the READER label, not the machine identifier: a user has no duty to know what
        # "subagent" means when the mode gate already calls it "sub-agent implement".
        return (f"➤ Pick how to run it: {hint.format(mode=mode_label(mode or 'main'))}"
                " · Feedback: just say it")
    return f"➤ Approve: {hint} · Feedback: just say it"


_TRANSCRIPT_TAIL_BYTES = 524288
_UI_TICKET_MAX_AGE_SECS = 1800
_AGY_UI_LINE_ANS_RE = re.compile(r"^\s*a(\d+):\s*(.*)$", re.IGNORECASE)
_AGY_CID_TEXT_RE = re.compile(
    r"""(?i)(?:conversation_?id|agent_?id|conversation://)["':=\s]*([A-Za-z0-9_-]{8,64})"""
)


def _turn_meta_path(cwd, sid):
    return os.path.join(_runtime_dir(cwd), f"turn-meta-{sid}.json")


def read_turn_meta(cwd, sid):
    """Read per-session turn-meta JSON fail-open; returns {} when missing or invalid."""
    path = _turn_meta_path(cwd, sid)
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_turn_meta(cwd, sid, meta):
    """Persist per-session turn-meta JSON safely under NTFS lock."""
    path = _turn_meta_path(cwd, sid)
    data = dict(meta) if isinstance(meta, dict) else {}
    with with_ntfs_lock(path + ".lock"):
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False)
        except OSError:
            pass


def clear_pending_ui_ticket_py(cwd, sid):
    """Remove pending_ui_call from turn-meta-<sid>.json if present."""
    if not sid:
        return
    meta = read_turn_meta(cwd, sid)
    if not isinstance(meta, dict) or "pending_ui_call" not in meta:
        return
    meta.pop("pending_ui_call", None)
    write_turn_meta(cwd, sid, meta)


def extract_step_idx(payload):
    """Return Antigravity integer stepIdx across casing aliases, or None."""
    if not isinstance(payload, dict):
        return None
    for key in ("stepIdx", "step_idx", "stepIndex", "step_index"):
        val = payload.get(key)
        if isinstance(val, int) and not isinstance(val, bool):
            return val
        if isinstance(val, str) and val.strip().lstrip("-").isdigit():
            try:
                return int(val.strip())
            except ValueError:
                pass
    return None


def _resolve_transcript_read_path(tpath):
    if not isinstance(tpath, str) or not tpath.strip():
        return None
    parent = os.path.dirname(tpath)
    if parent:
        full = os.path.join(parent, "transcript_full.jsonl")
        if os.path.isfile(full):
            return full
    return tpath if os.path.isfile(tpath) else None


def _read_tail_jsonl_records(path, max_bytes=_TRANSCRIPT_TAIL_BYTES):
    recs = []
    try:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            start = max(0, fh.tell() - max_bytes)
            fh.seek(start)
            if start > 0:
                fh.readline()
            for raw_line in fh:
                line = raw_line.decode("utf-8", "replace").strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    if isinstance(obj, dict):
                        recs.append(obj)
                except ValueError:
                    continue
    except OSError:
        return []
    return recs


def _planner_calls_match(recs, generic_pos, expected_tools):
    planner = next(
        (r for r in reversed(recs[:generic_pos]) if r.get("type") == "PLANNER_RESPONSE"),
        None,
    )
    if not isinstance(planner, dict):
        return True
    calls = planner.get("tool_calls") or planner.get("toolCalls")
    if not isinstance(calls, list) or not calls:
        return True
    names = []
    for c in calls:
        if not isinstance(c, dict):
            continue
        raw = str(c.get("name") or c.get("tool_name") or c.get("toolName") or "").strip()
        if raw.startswith("CORTEX_STEP_TYPE_"):
            raw = raw[len("CORTEX_STEP_TYPE_"):]
        if raw:
            names.append(raw.lower())
    if not names:
        return True
    exp_set = {t.lower() for t in expected_tools}
    return any(n in exp_set for n in names)


def _strip_agy_header_lines(raw):
    in_header = True
    kept = []
    for line in str(raw or "").splitlines():
        trimmed = line.strip()
        if in_header:
            low = trimmed.lower()
            if not trimmed or low.startswith(("created at:", "completed at:")):
                continue
            in_header = False
        kept.append(line)
    return "\n".join(kept).strip()


def parse_strict_a_answers_py(raw_text, total_questions):
    """Parse strictly ^A<n>: keyed answers without bare single-question fallback."""
    if total_questions <= 0:
        return {}
    out = {}
    cur_idx = None
    for line in str(raw_text or "").splitlines():
        m = _AGY_UI_LINE_ANS_RE.match(line)
        if m:
            idx = int(m.group(1)) - 1
            if idx >= 0:
                cur_idx = idx
                out[idx] = m.group(2).strip()
                continue
        if cur_idx is not None and line.strip():
            out[cur_idx] = (out[cur_idx] + "\n" + line.strip()).strip()
    return out


def read_agy_transcript_step_py(tpath, step_idx, expected_tools, total_questions):
    """Read bounded tail of AGY transcriptPath for exact step_idx GENERIC UI result."""
    real_path = _resolve_transcript_read_path(tpath)
    if not real_path:
        return "pending", ""
    recs = _read_tail_jsonl_records(real_path)
    pos = next(
        (i for i in range(len(recs) - 1, -1, -1)
         if recs[i].get("step_index") == step_idx and recs[i].get("type") == "GENERIC"),
        None,
    )
    if pos is None:
        return "pending", ""
    rec = recs[pos]
    if str(rec.get("error") or "").strip():
        return "cancelled", ""
    status = str(rec.get("status") or "").strip().upper()
    if status in ("CANCELLED", "CANCELED", "ERROR", "FAILED", "REJECTED"):
        return "cancelled", ""
    if status != "DONE":
        return "pending", ""
    if not _planner_calls_match(recs, pos, expected_tools):
        return "cancelled", ""
    raw = str(rec.get("content") or rec.get("text") or "")
    body = _strip_agy_header_lines(raw)
    ans = parse_strict_a_answers_py(body, total_questions)
    if total_questions > 0 and all(str(ans.get(i) or "").strip() for i in range(total_questions)):
        return "ready", body
    return "cancelled", ""


def extract_spawned_cid_transcript_py(payload):
    """Fallback conversationId extractor for AGY PostToolUse(invoke_subagent) via transcriptPath."""
    step_idx = extract_step_idx(payload)
    tpath = (payload or {}).get("transcriptPath") or (payload or {}).get("transcript_path")
    real_path = _resolve_transcript_read_path(tpath) if step_idx is not None else None
    if not real_path:
        return None
    recs = _read_tail_jsonl_records(real_path)
    rec = next(
        (r for r in reversed(recs)
         if r.get("step_index") == step_idx
         and r.get("type") in ("GENERIC", "TOOL_RESPONSE")
         and not str(r.get("error") or "").strip()),
        None,
    )
    if not rec:
        return None
    for key in ("conversationId", "agentId"):
        val = str(rec.get(key) or "").strip()
        if val:
            return val
    content = str(rec.get("content") or rec.get("text") or "")
    if content.strip().startswith("{"):
        try:
            obj = json.loads(content)
            for cand in (
                (obj.get("result") or {}).get("conversationId") if isinstance(obj.get("result"), dict) else None,
                obj.get("conversationId"),
                obj.get("agentId"),
            ):
                if isinstance(cand, str) and cand.strip():
                    return cand.strip()
        except ValueError:
            pass
    m = _AGY_CID_TEXT_RE.search(content)
    return m.group(1).strip() if m else None


def _log_ui_common(msg):
    if os.environ.get("TDQ_LOG", "1") != "0":
        from datetime import datetime
        stamp = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        print(f"[{stamp}] _common: {msg}", file=sys.stderr)


def maybe_stash_pending_ui_call_py(payload, cwd=None):
    """Stash ask_question ticket on AGY PreToolUse for PostToolUse transcriptPath bridge."""
    root = cwd or payload_cwd(payload)
    sid = session_id(payload)
    if not sid or _RUNTIME_STATE.get("raw_tool_name") == "call_mcp_tool":
        return
    if (detect_subagent(payload, root).get("is_subagent") or payload.get("agent_id")
            or payload.get("agentId") or payload.get("agent_type") or payload.get("agentType")):
        return
    tinput = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    questions = tinput.get("questions") if isinstance(tinput.get("questions"), list) else []
    step_idx = extract_step_idx(payload)
    if not questions and step_idx is None:
        return
    meta = read_turn_meta(root, sid)
    if meta.get("turn_closed") is True:
        _log_ui_common(f"ui stash skipped sid={sid} reason=turn_closed")
        return
    tc = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
    call_id = str(tc.get("id") or payload.get("toolCallId") or "")
    st = tdq_state.load(root, heal=False) or {}
    gate = tdq_state.cong_dang_cho(st, cwd=root)
    from datetime import datetime, timezone
    meta["pending_ui_call"] = {
        "step_idx": step_idx,
        "tool_call_id": call_id,
        "tool_name": str(payload.get("tool_name") or "ask_question"),
        "questions": questions,
        "pending_gate": gate,
        "captured_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "transcript_path": payload.get("transcriptPath") or payload.get("transcript_path"),
    }
    write_turn_meta(root, sid, meta)
    _log_ui_common(f"ui ticket_stashed sid={sid} step_idx={step_idx} gate={gate}")
