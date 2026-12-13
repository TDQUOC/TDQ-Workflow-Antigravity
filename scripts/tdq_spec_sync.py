#!/usr/bin/env python3
"""Living Behavioral Spec delta sync CLI (`tdq spec sync --from <spec>`).

Parses `Delta: NEW|MODIFIES <cap>`, `§1c` rows tagged `ADDED`/`MODIFIED`/`REMOVED`
(or `INCLUDED` when `Delta: NEW`), `§3` MADR-lite `Outcome`, and read-only approved
`lech_spec` entries from `docs/tdq/state.json`. Atomically updates `docs/tdq/specs/<cap>.md`,
promotes ADR candidates to `docs/kien-truc.md`, and marks the source Spec header `MERGED`.

Env:
    TDQ_PROJECT_DIR  Override workspace root.
    TDQ_RUST_CLI=0   Force pure-Python execution instead of Rust forwarding.
    TDQ_LOG=0        Silence ISO-8601 stderr diagnostics.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
import utf8_io  # noqa: E402,F401

_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_CAP_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_DELTA_RE = re.compile(
    r"(?i)(?:^|[·|]\s*|^\s*[-*]\s*\*{0,2})delta\*{0,2}\s*:\s*\*{0,2}\s*[`*\"']*(NEW|MODIFIES)\s+([^\s|`*\"',;>]+)"
)
_ORACLE_RE = re.compile(r"(?i)(?:Oracle\s*:\s*)?(Example[-_\s]?GWT|Property|Metric)\b")
_OUTCOME_RE = re.compile(
    r"(?i)^(?:options\s*&\s*outcome(?:\s*\(madr-lite\))?|outcome(?:\s*\(madr-lite\))?|kết\s+quả\s+chọn)\s*:\s*(.*)$"  # i18n-allow
)
_CHOSEN_RE = re.compile(r"(?i)^chọn(?:\s*\(madr-lite\))?\s*:\s*(.*)$")  # i18n-allow
_HDR_STATUS_RE = re.compile(r"(?i)(trạng\s+thái|status)(\*{0,2}\s*:\s*\*{0,2}\s*)([^·\n]+)")  # i18n-allow
_LIST_PFX_RE = re.compile(r"^(?:[-*]|\d+\.)\s*")
_PLACEHOLDER_RE = re.compile(r"^(?:<[^>]+>|tbd|todo|\.\.\.|—|-)$", re.IGNORECASE)
_TRANG_THAI_KEY = "Trạng thái"  # i18n-allow
_DA_CHOT_HDR = "## Đã chốt"  # i18n-allow
_NGAY_KEY = "Ngày:"  # i18n-allow


@dataclass
class DeltaRow:
    """One parsed delta row from Spec §1c."""

    row_id: str
    op: str
    requirement: str
    oracle: str
    invariant_scope: str


@dataclass
class LivingSpecDoc:
    """Parsed structure of an existing `docs/tdq/specs/<cap>.md` file."""

    updated: str
    source_specs: list[str]
    contracts: list[tuple[str, str, str, str]]
    decisions: list[str]
    extra_sections: list[tuple[str, list[str]]]


def _log(msg: str) -> None:
    if os.environ.get("TDQ_LOG", "1") != "0":
        stamp = datetime.now().replace(microsecond=0).isoformat()
        print(f"[{stamp}] tdq_spec_sync: {msg}", file=sys.stderr)


def _today_ymd() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _usage_text() -> str:
    return (
        "Usage: tdq spec sync --from <spec_path> [--cap <cap>] "
        "[--dry-run] [--json] [--no-adr] [--cwd <dir>]"
    )


def _atomic_write_text(target: Path, text: str) -> None:
    """Atomically write UTF-8 LF text to target using temp file + os.replace."""
    target.parent.mkdir(parents=True, exist_ok=True)
    norm = text.replace("\r\n", "\n")
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".tmp.{os.getpid()}.", suffix=".dat", dir=str(target.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(norm)
            fh.flush()
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _step_fence(marker: str | None, line: str) -> tuple[str | None, bool]:
    m = _FENCE_RE.match(line)
    if not m:
        return marker, marker is not None
    tok = m.group(1)
    if marker is None:
        return tok, True
    if tok == marker:
        return None, True
    return marker, True


def _sanitize_cap(raw: str) -> str | None:
    cleaned = raw.strip().strip("`*_\"'<>").lower()
    if not cleaned or ".." in cleaned or "/" in cleaned or "\\" in cleaned:
        return None
    return cleaned if _CAP_RE.match(cleaned) else None


def _split_md_table_row(line: str) -> list[str]:
    """Split a Markdown pipe table row while respecting escaped pipes and backticks."""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    cells: list[str] = []
    buf: list[str] = []
    in_bt, esc = False, False
    for ch in s:
        if esc:
            buf.append(ch)
            esc = False
        elif ch == "\\":
            buf.append(ch)
            esc = True
        elif ch == "`":
            in_bt = not in_bt
            buf.append(ch)
        elif ch == "|" and not in_bt:
            cells.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    cells.append("".join(buf).strip())
    return cells


def _clean_cell_text(raw: str) -> str:
    txt = " ".join(str(raw or "").replace("\r", " ").replace("\n", " ").split())
    return txt.replace("\\|", "|")


def _escape_table_cell(raw: str) -> str:
    txt = " ".join(str(raw or "").replace("\r", " ").replace("\n", " ").split())
    out: list[str] = []
    for idx, ch in enumerate(txt):
        if ch == "|" and (idx == 0 or txt[idx - 1] != "\\"):
            out.append("\\|")
        else:
            out.append(ch)
    return "".join(out)


def _is_separator_row(cells: list[str]) -> bool:
    return bool(cells) and all(c and set(c) <= set("-: ") for c in cells)


def _extract_oracle(text: str) -> str:
    m = _ORACLE_RE.search(text)
    if not m:
        return "—"
    tok = m.group(1)
    low = tok.lower().replace("_", "-").replace(" ", "-")
    if "example" in low:
        return "Example-GWT"
    if low == "property":
        return "Property"
    if low == "metric":
        return "Metric"
    return tok


def _classify_delta_op(status_raw: str, delta_mode: str) -> str | None:
    up = status_raw.strip().strip("`*_ ").upper()
    if "REMOVED" in up:
        return "removed"
    if "MODIFIED" in up:
        return "modified"
    if "ADDED" in up:
        return "added"
    if delta_mode == "NEW" and (up.startswith("INCLUDED") or up in ("CÓ", "CO", "YES")):  # i18n-allow
        return "added"
    return None


def _parse_delta_marker(lines: list[str], cap_fallback: str | None, living_exists: bool) -> tuple[str, str] | tuple[None, str]:
    fence: str | None = None
    for ln in lines:
        fence, in_f = _step_fence(fence, ln)
        if in_f:
            continue
        m = _DELTA_RE.search(ln)
        if not m:
            continue
        mode = m.group(1).upper()
        raw_cap = m.group(2)
        if raw_cap.startswith("<"):
            continue
        cap = _sanitize_cap(raw_cap)
        if cap is None:
            return None, f"Invalid capability name in Delta marker: {raw_cap!r}"
        return mode, cap
    if cap_fallback:
        cap = _sanitize_cap(cap_fallback)
        if cap is None:
            return None, f"Invalid --cap value: {cap_fallback!r}"
        return ("MODIFIES" if living_exists else "NEW"), cap
    return None, "Missing `Delta: NEW|MODIFIES <cap>` marker in spec and --cap fallback not provided."


def _extract_section_lines(lines: list[str], h2_prefix_re: re.Pattern[str]) -> list[str]:
    out: list[str] = []
    fence: str | None = None
    in_sec = False
    for ln in lines:
        fence, in_f = _step_fence(fence, ln)
        if not in_f and ln.startswith("## "):
            if in_sec:
                break
            if h2_prefix_re.match(ln):
                in_sec = True
                continue
        if in_sec and not in_f:
            out.append(ln)
    return out


def _parse_spec_1c_deltas(lines: list[str], delta_mode: str, slug: str) -> list[DeltaRow]:
    sec = _extract_section_lines(lines, re.compile(r"(?i)^##\s+1c(?:\.|\s|$)"))
    rows: list[DeltaRow] = []
    for ln in sec:
        if not ln.strip().startswith("|"):
            continue
        cells = _split_md_table_row(ln)
        if len(cells) < 3 or _is_separator_row(cells):
            continue
        rid = _clean_cell_text(cells[0]).strip("`*_ ")
        if not rid or rid.lower() in ("id", "#", "mã"):  # i18n-allow
            continue
        op = _classify_delta_op(_clean_cell_text(cells[2]), delta_mode)
        if op is None:
            continue
        title = _clean_cell_text(cells[1])
        criteria, oracle, scope_ref = _extract_1c_cols(cells, title)
        req = _build_requirement_text(title, criteria)
        inv = _build_invariant_text(scope_ref, slug)
        rows.append(DeltaRow(row_id=rid, op=op, requirement=req, oracle=oracle, invariant_scope=inv))
    return rows


def _extract_1c_cols(cells: list[str], title: str) -> tuple[str, str, str]:
    if len(cells) >= 6:
        crit = _clean_cell_text(cells[3])
        ora = _clean_cell_text(cells[4]) or _extract_oracle(crit)
        ref = _clean_cell_text(cells[5]) or "—"
        return crit, ora, ref
    if len(cells) == 5:
        crit = _clean_cell_text(cells[3])
        return crit, _extract_oracle(crit), _clean_cell_text(cells[4]) or "—"
    if len(cells) == 4:
        crit = _clean_cell_text(cells[3])
        return crit, _extract_oracle(crit), "—"
    return title, "—", "—"


def _build_requirement_text(title: str, criteria: str) -> str:
    if not criteria or criteria == "—":
        return title
    if not title or title.lower() in criteria.lower():
        return criteria
    return f"**{title}:** {criteria}"


def _build_invariant_text(scope_ref: str, slug: str) -> str:
    if not scope_ref or scope_ref in ("—", "-"):
        return f"`{slug}`"
    if slug in scope_ref:
        return scope_ref
    return f"{scope_ref} (`{slug}`)"


def _strip_md_label(line: str) -> str:
    s = _LIST_PFX_RE.sub("", line.strip())
    return s.replace("**", "").strip()


def _collect_outcome_continuation(sec: list[str], start_idx: int, base_indent: int) -> list[str]:
    parts: list[str] = []
    for ln in sec[start_idx + 1:]:
        if not ln.strip():
            break
        indent = len(ln) - len(ln.lstrip(" \t"))
        clean = _strip_md_label(ln)
        if indent <= base_indent or clean.lower().startswith(("consequences:", "drivers:", "đã loại:")):  # i18n-allow
            break
        parts.append(clean)
    return parts


def _parse_spec_outcome(lines: list[str]) -> str | None:
    sec = _extract_section_lines(lines, re.compile(r"(?i)^##\s+3(?:\.|\s|$)"))
    chosen_fallback: str | None = None
    for idx, ln in enumerate(sec):
        indent = len(ln) - len(ln.lstrip(" \t"))
        clean = _strip_md_label(ln)
        m = _OUTCOME_RE.match(clean)
        if m:
            head = m.group(1).strip()
            parts = [head] if head and not _PLACEHOLDER_RE.match(head) else []
            parts.extend(_collect_outcome_continuation(sec, idx, indent))
            joined = " ".join(" ".join(parts).split())
            if joined and not _PLACEHOLDER_RE.match(joined):
                return joined[:237] + "..." if len(joined) > 240 else joined
        mc = _CHOSEN_RE.match(clean)
        if mc and mc.group(1).strip() and chosen_fallback is None:
            cand = mc.group(1).strip()
            if not _PLACEHOLDER_RE.match(cand):
                chosen_fallback = cand[:237] + "..." if len(cand) > 240 else cand
    return chosen_fallback


def _read_approved_lech(cwd: Path, slug: str) -> list[tuple[str, str]]:
    """Read approved (`trang_thai == 'duyet'`) lech_spec entries without mutating state.json."""
    st_path = cwd / "docs" / "tdq" / "state.json"
    if not st_path.is_file():
        return []
    try:
        data = json.loads(st_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(data, dict):
        return []
    active = str(data.get("active_request") or "").strip()
    if active and active != slug:
        return []
    out: list[tuple[str, str]] = []
    for item in data.get("lech_spec") or []:
        if not isinstance(item, dict) or item.get("trang_thai") != "duyet":
            continue
        lid = item.get("id")
        kind = str(item.get("kind") or "metric").strip()
        target = str(item.get("target") or item.get("q") or "").strip()
        nguong = str(item.get("nguong") or "").strip()
        do_val = str(item.get("do") or "").strip()
        chon = str(item.get("chon") or "").strip()
        ly_do = str(item.get("ly_do") or "").strip()
        quyet_by = str(item.get("quyet_by") or "").strip()
        marker = f"[lech #{lid} ·"
        line = (
            f"- `{slug}` [lech #{lid} · {kind}] `{target}`: {nguong} -> {do_val} "
            f"| chosen: `{chon}` | reason: {ly_do} | approved: {quyet_by}"
        )
        out.append((marker, line))
    return out


def _parse_source_specs_val(raw: str) -> list[str]:
    inner = raw.strip()
    if inner.startswith("[") and inner.endswith("]"):
        inner = inner[1:-1]
    out: list[str] = []
    for tok in inner.split(","):
        cleaned = tok.strip().strip("`\"' ")
        if cleaned and cleaned not in out:
            out.append(cleaned)
    return out


def _parse_living_spec(path: Path) -> LivingSpecDoc | None:
    if not path.is_file():
        return None
    lines = path.read_text(encoding="utf-8").replace("\r\n", "\n").splitlines()
    updated, sources = "", []
    contracts: list[tuple[str, str, str, str]] = []
    decisions: list[str] = []
    extra: list[tuple[str, list[str]]] = []
    sec_name: str | None = None
    extra_buf: list[str] = []
    fence: str | None = None
    for ln in lines:
        fence, in_f = _step_fence(fence, ln)
        if not in_f and ln.startswith("## "):
            if sec_name and sec_name not in ("behavioral contracts", "approved decisions"):
                extra.append((sec_name, extra_buf))
            extra_buf = []
            low = ln[3:].strip().lower()
            if low.startswith("behavioral contracts"):
                sec_name = "behavioral contracts"
            elif low.startswith("approved decisions"):
                sec_name = "approved decisions"
            else:
                sec_name = ln[3:].strip()
            continue
        if sec_name is None:
            if not in_f and ln.lower().startswith("updated:"):
                updated = ln.split(":", 1)[1].strip()
            elif not in_f and ln.lower().startswith("source specs:"):
                sources = _parse_source_specs_val(ln.split(":", 1)[1])
        elif sec_name == "behavioral contracts":
            _maybe_append_contract_row(ln, contracts, in_f)
        elif sec_name == "approved decisions":
            if ln.strip() and ln.strip() != "- None recorded yet.":
                decisions.append(ln)
        else:
            extra_buf.append(ln)
    if sec_name and sec_name not in ("behavioral contracts", "approved decisions"):
        extra.append((sec_name, extra_buf))
    return LivingSpecDoc(updated, sources, contracts, decisions, extra)


def _maybe_append_contract_row(ln: str, contracts: list[tuple[str, str, str, str]], in_f: bool) -> None:
    if in_f or not ln.strip().startswith("|"):
        return
    cells = _split_md_table_row(ln)
    if len(cells) < 4 or _is_separator_row(cells):
        return
    rid = _clean_cell_text(cells[0]).strip("`*_ ")
    if not rid or rid.lower() == "id":
        return
    contracts.append((
        rid, _clean_cell_text(cells[1]), _clean_cell_text(cells[2]), _clean_cell_text(cells[3])
    ))


def _apply_delta_to_doc(
    existing: LivingSpecDoc | None,
    deltas: list[DeltaRow],
    slug: str,
    outcome: str | None,
    lech_entries: list[tuple[str, str]],
    today: str,
) -> tuple[LivingSpecDoc, dict[str, Any]]:
    sources = list(existing.source_specs) if existing else []
    contracts = list(existing.contracts) if existing else []
    decisions = list(existing.decisions) if existing else []
    extra = list(existing.extra_sections) if existing else []
    added, modified, removed = _merge_contract_rows(contracts, deltas)
    slug_added = slug not in sources
    if slug_added:
        sources.append(slug)
    dev_synced = _merge_decisions(decisions, slug, outcome, lech_entries)
    changed = bool(added or modified or removed or slug_added or dev_synced or existing is None)
    upd = today if changed else (existing.updated if existing and existing.updated else today)
    doc = LivingSpecDoc(upd, sources, contracts, decisions, extra)
    meta = {
        "added": added, "modified": modified, "removed": removed,
        "deviations_synced": dev_synced, "changed": changed,
    }
    return doc, meta


def _merge_contract_rows(
    contracts: list[tuple[str, str, str, str]], deltas: list[DeltaRow]
) -> tuple[list[str], list[str], list[str]]:
    added: list[str] = []
    modified: list[str] = []
    removed: list[str] = []
    for d in deltas:
        idx = next((i for i, row in enumerate(contracts) if row[0].lower() == d.row_id.lower()), None)
        new_tuple = (d.row_id, d.requirement, d.oracle, d.invariant_scope)
        if d.op == "removed":
            if idx is not None:
                contracts.pop(idx)
                removed.append(d.row_id)
        elif d.op == "modified":
            if idx is None:
                contracts.append(new_tuple)
                modified.append(d.row_id)
            elif contracts[idx] != new_tuple:
                contracts[idx] = new_tuple
                modified.append(d.row_id)
        elif d.op == "added":
            if idx is None:
                contracts.append(new_tuple)
                added.append(d.row_id)
            elif contracts[idx] != new_tuple:
                contracts[idx] = new_tuple
                modified.append(d.row_id)
    return added, modified, removed


def _merge_decisions(
    decisions: list[str], slug: str, outcome: str | None, lech_entries: list[tuple[str, str]]
) -> int:
    added = 0
    if outcome:
        prefix = f"- `{slug}`:"
        if not any(ln.strip().startswith(prefix) for ln in decisions):
            decisions.append(f"{prefix} {outcome}")
            added += 1
    for marker, line in lech_entries:
        if not any(f"`{slug}`" in ln and marker in ln for ln in decisions):
            decisions.append(line)
            added += 1
    if added > 0:
        decisions[:] = [ln for ln in decisions if ln.strip() != "- None recorded yet."]
    return added


def _render_living_spec(cap: str, doc: LivingSpecDoc) -> str:
    lines = [
        f"# LIVING SPEC — {cap}",
        "",
        f"Updated: {doc.updated}",
        f"Source Specs: [{', '.join(doc.source_specs)}]",
        "",
        "## Behavioral Contracts (EARS & Oracles)",
        "| ID | Requirement (EARS) | Oracle | Invariant/Scope |",
        "|---|---|---|---|",
    ]
    for rid, req, ora, inv in doc.contracts:
        lines.append(
            f"| {_escape_table_cell(rid)} | {_escape_table_cell(req)} "
            f"| {_escape_table_cell(ora)} | {_escape_table_cell(inv)} |"
        )
    for title, body in doc.extra_sections:
        lines.extend(["", f"## {title}", *body])
    lines.extend(["", "## Approved Decisions & Deviations"])
    if doc.decisions:
        lines.extend(doc.decisions)
    else:
        lines.append("- None recorded yet.")
    lines.append("")
    return "\n".join(lines)


def _plan_adr_promotion(
    cwd: Path, slug: str, outcome: str | None, no_adr: bool, today: str
) -> tuple[str | None, str | None]:
    """Return `(adr_candidate, updated_kien_truc_text)` when promotion is needed."""
    if no_adr or not outcome:
        return None, None
    adr_line = f"- {today} (candidate from {slug}): {outcome}"
    kt_path = cwd / "docs" / "kien-truc.md"
    if not kt_path.is_file():
        return adr_line, None
    raw = kt_path.read_text(encoding="utf-8").replace("\r\n", "\n")
    if f"(candidate from {slug})" in raw or slug in raw:
        return None, None
    lines = raw.splitlines()
    sec_idx = next((i for i, ln in enumerate(lines) if ln.strip().lower() == _DA_CHOT_HDR.lower()), None)
    if sec_idx is None:
        new_lines = lines + (["", _DA_CHOT_HDR, "", adr_line] if lines else [_DA_CHOT_HDR, "", adr_line])
        return adr_line, "\n".join(new_lines) + "\n"
    insert_at = len(lines)
    for i in range(sec_idx + 1, len(lines)):
        if lines[i].startswith("## "):
            insert_at = i
            break
    while insert_at > sec_idx + 1 and not lines[insert_at - 1].strip():
        insert_at -= 1
    new_lines = lines[:insert_at] + [adr_line] + lines[insert_at:]
    return adr_line, "\n".join(new_lines) + "\n"


def _mark_spec_merged(lines: list[str]) -> tuple[str, bool]:
    """Update request spec header status to MERGED above the first `## ` heading."""
    out = list(lines)
    hdr_end = next((i for i, ln in enumerate(out) if ln.startswith("## ")), len(out))
    fence: str | None = None
    for i in range(hdr_end):
        fence, in_f = _step_fence(fence, out[i])
        if in_f:
            continue
        m = _HDR_STATUS_RE.search(out[i])
        if m:
            val_trimmed = m.group(3).rstrip()
            if val_trimmed.upper() == "MERGED":
                return "\n".join(out) + "\n", False
            trail_ws = m.group(3)[len(val_trimmed):]
            sep = ":** " if "*" in m.group(2) else ": "
            out[i] = f"{out[i][:m.start()]}{m.group(1)}{sep}MERGED{trail_ws}{out[i][m.end():]}"
            return "\n".join(out) + "\n", True
    label = f"{_TRANG_THAI_KEY}: MERGED" if any(_NGAY_KEY in ln for ln in out[:hdr_end]) else "Status: MERGED"
    for i in range(hdr_end):
        if out[i].lstrip().lower().startswith("lane:"):
            out[i] = f"{out[i].rstrip()} · {label}"
            return "\n".join(out) + "\n", True
    ins_at = 1 if out and out[0].startswith("# ") else 0
    out.insert(ins_at, label)
    return "\n".join(out) + "\n", True


def _parse_cli_args(argv: list[str]) -> tuple[dict[str, Any] | None, int]:
    if not argv or argv[0] in ("-h", "--help"):
        print(_usage_text())
        return None, 0
    if argv[0] != "sync":
        print(f"Unknown subcommand: {argv[0]!r}. {_usage_text()}", file=sys.stderr)
        return None, 2
    opts: dict[str, Any] = {
        "from_path": None, "cap": None, "dry_run": False, "want_json": False, "no_adr": False, "cwd": None
    }
    i = 1
    while i < len(argv):
        a = argv[i]
        if a in ("-h", "--help"):
            print(_usage_text())
            return None, 0
        if a == "--dry-run":
            opts["dry_run"] = True
        elif a == "--json":
            opts["want_json"] = True
        elif a == "--no-adr":
            opts["no_adr"] = True
        elif a in ("--from", "--cap", "--cwd"):
            if i + 1 >= len(argv):
                print(f"Missing value after {a}.", file=sys.stderr)
                return None, 2
            key = {"--from": "from_path", "--cap": "cap", "--cwd": "cwd"}[a]
            opts[key] = argv[i + 1]
            i += 1
        elif a.startswith(("--from=", "--cap=", "--cwd=")):
            flag, val = a.split("=", 1)
            key = {"--from": "from_path", "--cap": "cap", "--cwd": "cwd"}[flag]
            opts[key] = val
        else:
            print(f"Unknown argument: {a}. {_usage_text()}", file=sys.stderr)
            return None, 2
        i += 1
    if not opts["from_path"]:
        print(f"Missing required --from <spec_path>. {_usage_text()}", file=sys.stderr)
        return None, 2
    return opts, -1


def _resolve_cwd(cwd_opt: str | None) -> Path:
    if cwd_opt and cwd_opt.strip():
        return Path(cwd_opt.strip())
    env_dir = os.environ.get("TDQ_PROJECT_DIR", "").strip()
    return Path(env_dir) if env_dir else Path.cwd()


def _build_sync_payload(
    opts: dict[str, Any],
    cap: str,
    delta_mode: str,
    slug: str,
    target_rel: str,
    meta: dict[str, Any],
    adr_cand: str | None,
    adr_promoted: bool,
    spec_changed: bool,
) -> dict[str, Any]:
    dry = bool(opts["dry_run"])
    return {
        "ok": True,
        "dry_run": dry,
        "already_merged": not meta["changed"] and not adr_promoted and not spec_changed,
        "capability": cap,
        "delta_mode": delta_mode,
        "source_slug": slug,
        "target_living_spec": target_rel,
        "added": meta["added"],
        "modified": meta["modified"],
        "removed": meta["removed"],
        "deviations_synced": meta["deviations_synced"],
        "adr_candidate": adr_cand,
        "adr_promoted": adr_promoted and not dry,
        "source_marked_merged": spec_changed and not dry,
    }


def _execute_sync(opts: dict[str, Any]) -> int:
    cwd = _resolve_cwd(opts["cwd"])
    raw_from = Path(opts["from_path"])
    spec_path = raw_from if raw_from.is_absolute() else cwd / raw_from
    if not spec_path.is_file():
        print(f"Spec file not found: {spec_path}", file=sys.stderr)
        return 1
    if opts["cap"] is not None and _sanitize_cap(opts["cap"]) is None:
        print(f"Invalid --cap value: {opts['cap']!r}", file=sys.stderr)
        return 1
    lines = spec_path.read_text(encoding="utf-8").replace("\r\n", "\n").splitlines()
    slug = spec_path.stem
    cap_fb = _sanitize_cap(opts["cap"]) if opts["cap"] else None
    fb_exists = bool(cap_fb and (cwd / "docs" / "tdq" / "specs" / f"{cap_fb}.md").is_file())
    delta_mode, cap_or_err = _parse_delta_marker(lines, opts["cap"], fb_exists)
    if delta_mode is None:
        print(cap_or_err, file=sys.stderr)
        return 1
    cap = cap_or_err
    target_rel = f"docs/tdq/specs/{cap}.md"
    target_path, today, outcome = cwd / target_rel, _today_ymd(), _parse_spec_outcome(lines)
    merged_doc, meta = _apply_delta_to_doc(
        _parse_living_spec(target_path), _parse_spec_1c_deltas(lines, delta_mode, slug),
        slug, outcome, _read_approved_lech(cwd, slug), today,
    )
    adr_cand, new_kt = _plan_adr_promotion(cwd, slug, outcome, opts["no_adr"], today)
    new_spec, spec_changed = _mark_spec_merged(lines)
    if not opts["dry_run"]:
        if meta["changed"]:
            _atomic_write_text(target_path, _render_living_spec(cap, merged_doc))
        if new_kt is not None:
            _atomic_write_text(cwd / "docs" / "kien-truc.md", new_kt)
        if spec_changed:
            _atomic_write_text(spec_path, new_spec)
    payload = _build_sync_payload(opts, cap, delta_mode, slug, target_rel, meta, adr_cand, new_kt is not None, spec_changed)
    _log(f"sync {cap} ({delta_mode}) dry_run={opts['dry_run']} +{len(meta['added'])} ~{len(meta['modified'])} -{len(meta['removed'])}")
    _emit_sync_output(payload, opts["want_json"])
    return 0


def _emit_sync_output(payload: dict[str, Any], want_json: bool) -> None:
    if want_json:
        print(json.dumps(payload, ensure_ascii=False))
        return
    a, m, r = len(payload["added"]), len(payload["modified"]), len(payload["removed"])
    if payload["dry_run"]:
        print(f"dry-run spec sync {payload['capability']} ({payload['delta_mode']}): +{a} ~{m} -{r} -> {payload['target_living_spec']}")
    elif payload["already_merged"]:
        print(f"ℹ️ spec sync {payload['capability']}: already up to date ({payload['target_living_spec']})")
    else:
        print(f"✅ spec sync {payload['capability']} ({payload['delta_mode']}): +{a} ~{m} -{r} -> {payload['target_living_spec']}")


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    import tdq_rust_cli
    rust_rc = tdq_rust_cli.try_forward_to_rust_cli("spec", raw)
    if rust_rc is not None:
        return rust_rc
    opts, rc = _parse_cli_args(raw)
    if rc >= 0:
        return rc
    assert opts is not None
    return _execute_sync(opts)


if __name__ == "__main__":
    sys.exit(main())
