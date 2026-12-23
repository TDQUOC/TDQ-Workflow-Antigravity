#!/usr/bin/env python3
"""Static AST/spec scaffolder, card emitter, plan verifier, and wave checker (stdlib only).

Sub-modes (CLI):
    --files <path...> [--refs <path...>] [--from-spec <spec.md>] [--summary] [--allow-empty-3c]
    --emit-cards [<plan.md>] [--files ...] [--refs ...] [--from-spec <spec.md>] [--emit-pbt] [--summary] [--allow-empty-3c]
    --emit-pbt [<plan.md>] [--files ...] [--from-spec <spec.md>] [--summary]
    --verify-plan <plan.md> [--from-spec <spec.md>] [--root <dir>]
    --check-wave <plan.md> [--root <dir>]
    --check-all <plan.md> [--from-spec <spec.md>] [--root <dir>]

Env: TDQ_LOG=0 disables ISO-timestamped stderr logs (enabled by default).
"""
from __future__ import annotations

import argparse
import ast
import contextlib
import hashlib
import io
import json
import os
import re
import sys
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import utf8_io  # noqa: E402,F401 — imported for UTF-8 stdout/stderr setup
import tdq_config  # noqa: E402
import tdq_team  # noqa: E402
import tdq_ten_lenh  # noqa: E402

_NON_PY_EXTS = frozenset({".rs", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts"})
_CODE_EXTS = frozenset({".py"}) | _NON_PY_EXTS
_TOOL_TOKENS = frozenset({"Edit", "Write", "Read", "MultiEdit", "Bash", "Grep", "Glob"})
_BUILTIN_TYPES = frozenset({
    "str", "int", "float", "bool", "dict", "list", "set", "tuple", "bytes",
    "None", "Any", "Optional", "List", "Dict", "Set", "Tuple", "Sequence",
})
_NONE_VALUES = frozenset({"", "none", "n/a", "na", "-", "empty", "không"})  # i18n-allow
_DOC_EXTS = frozenset({".md", ".json", ".yaml", ".yml", ".toml", ".html", ".txt"})

_PATH_RE = re.compile(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+)")
_BACKTICK_RE = re.compile(r"`([^`]+)`")
_SIG_CALL_RE = re.compile(
    r"^(?:(?:async\s+)?def\s+|(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+|"
    r"(?:export\s+(?:default\s+)?)?(?:async\s+)?function\*?\s+)?([A-Za-z_$][A-Za-z0-9_.$]*)\s*\(([^)]*)\)"
)
_TYPE_DECL_RE = re.compile(r"^(?:class|struct|enum|trait|interface|type)\s+([A-Za-z_$][A-Za-z0-9_$]*)")
_IDENT_RE = re.compile(r"^[A-Za-z_$][A-Za-z0-9_.$]*$")
_LINE_ONLY_RE = re.compile(r"^L?\d+(?:-L?\d+)?$")
_RS_DECL_RE = re.compile(
    r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?"
    r"(?:extern\s+\"[^\"]*\"\s+)?(fn|struct|enum|trait|type|mod)\s+([A-Za-z_][A-Za-z0-9_]*)"
)
_RS_IMPL_RE = re.compile(
    r"^\s*(?:unsafe\s+)?impl(?:<[^>]+>)?\s+(?:[A-Za-z_][A-Za-z0-9_:<>]*\s+for\s+)?([A-Za-z_][A-Za-z0-9_]*)"
)
_JS_DECL_RE = re.compile(
    r"^\s*(?:export\s+(?:default\s+)?)?(?:declare\s+)?(?:abstract\s+)?(?:async\s+)?"
    r"(function\*?|class|interface|type|enum)\s+([A-Za-z_$][A-Za-z0-9_$]*)"
)
_JS_ARROW_RE = re.compile(
    r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*(?::[^=]+)?=\s*"
    r"(?:async\s+)?(?:\([^)]*\)\s*(?::[^=]+)?=>|[A-Za-z_$][A-Za-z0-9_$]*\s*=>|function\b)"
)
_NON_PY_METHOD_RE = re.compile(
    r"^\s+(?:public|private|protected|static|async|readonly|\*|\s)*"
    r"([A-Za-z_$][A-Za-z0-9_$]*)\s*\([^)]*\)\s*(?::\s*[^\{;]+)?\{"
)
_CTRL_KEYWORDS = frozenset({"if", "for", "while", "switch", "catch", "match", "return", "else"})
_PROTECTED_OPS_HEADING_RE = re.compile(
    r"^##\s+(?:Quyền\s+lệnh\s+bảo\s+vệ|Protected\s+Operations)\b", re.I  # i18n-allow
)
_PROTECTED_OPS_DELIM_RE = re.compile(r"\s*—\s*|\s*–\s*|\s+-\s+|:\s+")
_ALLOWED_GIT_PROTECTED_OPS = frozenset({
    "git:worktree-clean",
    "git:worktree-reset",
    "git:repo-clean",
    "git:repo-reset",
    "git:push",
})
_MCP_PROTECTED_OP_RE = re.compile(
    r"mcp:([a-z0-9][a-z0-9._-]*)(?:::([a-z0-9][a-z0-9._-]*))?"
)
_TIER1_FORBIDDEN_RE = re.compile(
    r"(?:^|[^a-z0-9])(?:force|co-author|co_author|delete-main|delete-branch|curl)(?:$|[^a-z0-9])"
)
_PROTECTED_EMPTY_INDICATORS = frozenset({"không có", "(không có)", "none", "(none)"})  # i18n-allow
OPT_V242_MOC = "2026-12-08-2113"
SDD2_MOC = "2026-12-14-0000"
SUMMARY_MAX_SYMS = 8
SUMMARY_MAX_SIG_LEN = 100
_H2_3B_RE = re.compile(r"^##\s+3\s*b\b", re.IGNORECASE)
_SHELL_ENV_PREFIX_RE = re.compile(r"^(?:[A-Za-z_][A-Za-z0-9_]*=(?:'[^']*'|\"[^\"]*\"|\S*)\s+)+")
_SHELL_C_RE = re.compile(r"^(?:(?:ba|z)?sh)\s+-c\s+(['\"])(.*)\1$", re.DOTALL)
_PY_NOOP_RE = re.compile(r"^(?:python3?|py\s+-3)\s+-c\s+(['\"])\s*(?:pass|exit\(0\))?\s*\1$")
_OWN_TASK_ID_RE = re.compile(r"(?:T|QC)\d+(?:\.\d+[A-Za-z]?|[A-Za-z])?")
_PRODUCES_CI_RE = re.compile(r"\bproduces\s*:", re.IGNORECASE)
_CONSUMES_CI_RE = re.compile(r"\bconsumes\s*:", re.IGNORECASE)


class ScaffoldError(Exception):
    """Raised when scaffolding or verification fails closed."""


def _log_enabled() -> bool:
    return os.environ.get("TDQ_LOG", "1") != "0"


def _log(message: str) -> None:
    """Emit one ISO-timestamped debug line on stderr unless TDQ_LOG=0."""
    if _log_enabled():
        stamp = datetime.now().isoformat(timespec="seconds")
        print(f"[{stamp}] tdq_plan_scaffold: {message}", file=sys.stderr)


def _err(message: str) -> None:
    """Always emit fatal/validation errors on stderr regardless of TDQ_LOG."""
    print(message, file=sys.stderr)


def _norm(path: str) -> str:
    s = path.replace("\\", "/")
    while s.startswith("./"):
        s = s[2:]
    return s


def _is_file_like(token: str) -> bool:
    clean = token.split(":", 1)[0]
    if clean in tdq_team.ROOT_FILES:
        return True
    if "/" in clean:
        return "." in clean.rsplit("/", 1)[-1]
    ext = os.path.splitext(clean)[1].lower()
    return ext in _CODE_EXTS or ext in _DOC_EXTS


def _is_test_path(path: str) -> bool:
    norm = "/" + _norm(path).lower()
    base = os.path.basename(norm)
    suffixes = ("_test.py", ".test.ts", ".spec.ts", ".test.js", ".spec.js", "_test.rs")
    return "/tests/" in norm or "/test/" in norm or base.startswith("test_") or base.endswith(suffixes)


def _find_root_from_anchor(anchor: str) -> Optional[str]:
    abs_a = os.path.abspath(anchor)
    norm_a = abs_a.replace("\\", "/")
    idx = norm_a.find("/docs/tdq/")
    if idx > 0:
        return os.path.abspath(norm_a[:idx])
    cur = os.path.dirname(abs_a)
    while True:
        has_git = os.path.exists(os.path.join(cur, ".git"))
        has_tdq = os.path.isdir(os.path.join(cur, "docs", "tdq"))
        if has_git or has_tdq:
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            return None
        cur = parent


def _resolve_root_dir(
    plan_path: Optional[str], spec_path: Optional[str], root_dir: Optional[str]
) -> str:
    if root_dir:
        return os.path.abspath(root_dir)
    for anchor in (plan_path, spec_path):
        found = _find_root_from_anchor(anchor) if anchor else None
        if found:
            return found
    env_dir = os.environ.get("TDQ_PROJECT_DIR")
    return os.path.abspath(env_dir) if env_dir else os.getcwd()


def _resolve_path(path_str: str, root_dir: str) -> str:
    if os.path.isabs(path_str):
        return path_str
    candidate = os.path.join(root_dir, path_str)
    if os.path.exists(candidate):
        return candidate
    cwd_candidate = os.path.abspath(path_str)
    return cwd_candidate if os.path.exists(cwd_candidate) else candidate


def _slug_at_least_v242(path: str) -> bool:
    """Return True when the document basename starts with YYYY-MM-DD-HHMM >= OPT_V242_MOC."""
    ten = os.path.basename(path)
    return bool(re.match(r"^\d{4}-\d{2}-\d{2}-\d{4}", ten)) and ten[:15] >= OPT_V242_MOC


def _read_doc_lang(root: str) -> str:
    """Read `doc_lang` from enclosing `docs/tdq/state.json`, defaulting to 'vi'."""
    cur = os.path.abspath(os.environ.get("TDQ_PROJECT_DIR") or root or ".")
    while True:
        state_path = os.path.join(cur, "docs", "tdq", "state.json")
        if os.path.isfile(state_path):
            try:
                with open(state_path, encoding="utf-8") as fh:
                    lang = (json.load(fh).get("doc_lang") or "vi").strip().lower()
                return lang or "vi"
            except (OSError, ValueError, AttributeError):
                return "vi"
        parent = os.path.dirname(cur)
        if parent == cur:
            return "vi"
        cur = parent


def _extract_plan_spec_link(plan_lines: Sequence[str]) -> Optional[str]:
    for line in plan_lines[:15]:
        m_spec = re.search(r"Spec:\s*([^\s·]+)", line)
        if m_spec:
            clean = m_spec.group(1).strip("`").strip()
            if clean:
                return clean
    return None


def _resolve_plan_spec_link_path(raw_link: str, abs_plan: str, root: str) -> Optional[str]:
    cand_plan = os.path.normpath(os.path.join(os.path.dirname(abs_plan), raw_link))
    if os.path.isfile(cand_plan):
        return cand_plan
    cand_root = _resolve_path(raw_link, root)
    if os.path.isfile(cand_root):
        return cand_root
    return None


def _resolve_plan_spec_path(
    plan_lines: Sequence[str], abs_plan: str, root: str, spec_path: Optional[str]
) -> Optional[str]:
    """Resolve spec path from explicit `--from-spec` or plan header `Spec:` link."""
    if spec_path:
        return _resolve_path(spec_path, root)
    raw_link = _extract_plan_spec_link(plan_lines)
    return _resolve_plan_spec_link_path(raw_link, abs_plan, root) if raw_link else None


# ------------------------------------------------------------------ symbol extraction

def _strip_line_for_braces(line: str) -> str:
    in_quote: Optional[str] = None
    out: List[str] = []
    i = 0
    while i < len(line):
        ch = line[i]
        if in_quote:
            step = 2 if ch == "\\" and i + 1 < len(line) else 1
            if step == 1 and ch == in_quote:
                in_quote = None
            i += step
            continue
        if line[i : i + 2] == "//":
            break
        if ch in ("'", '"', "`"):
            in_quote = ch
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _find_block_end(lines: Sequence[str], start_idx: int) -> int:
    depth = 0
    opened = False
    for idx in range(start_idx, len(lines)):
        clean = _strip_line_for_braces(lines[idx])
        opens, closes = clean.count("{"), clean.count("}")
        opened = opened or bool(opens)
        depth += opens - closes
        if opened and depth <= 0:
            return idx + 1
        if not opened and ";" in clean:
            return idx + 1
    return start_idx + 1


def _clean_sig(raw: str) -> str:
    text = " ".join(raw.strip().split())
    return text[:-1].rstrip() if text.endswith("{") else text


def _match_non_py_decl(
    line: str, ext: str, inside_container: bool
) -> Optional[Tuple[str, str, bool]]:
    if ext == ".rs":
        m_impl = _RS_IMPL_RE.match(line)
        if m_impl:
            return m_impl.group(1), _clean_sig(line), True
        m_rs = _RS_DECL_RE.match(line)
        if m_rs:
            return m_rs.group(2), _clean_sig(line), m_rs.group(1) in ("struct", "enum", "trait")
        return None
    m_js = _JS_DECL_RE.match(line)
    if m_js:
        return m_js.group(2), _clean_sig(line), m_js.group(1) in ("class", "interface")
    m_arr = _JS_ARROW_RE.match(line)
    if m_arr:
        return m_arr.group(1), _clean_sig(line), False
    m_meth = _NON_PY_METHOD_RE.match(line) if inside_container else None
    if m_meth and m_meth.group(1) not in _CTRL_KEYWORDS:
        return m_meth.group(1), _clean_sig(line), False
    return None


def _extract_non_py_symbols(lines: Sequence[str], ext: str) -> List[Dict[str, Any]]:
    symbols: List[Dict[str, Any]] = []
    container_name = ""
    container_end = 0
    for idx, line in enumerate(lines):
        lineno = idx + 1
        if container_name and lineno > container_end:
            container_name, container_end = "", 0
        matched = _match_non_py_decl(line, ext, bool(container_name))
        if not matched:
            continue
        name, sig, is_container = matched
        end_line = _find_block_end(lines, idx)
        qual = f"{container_name}.{name}" if (container_name and not is_container) else name
        symbols.append({
            "name": name, "qual": qual, "start": lineno,
            "end": end_line, "sig": sig, "anchor_confidence": "LOW",
        })
        if is_container and end_line > lineno:
            container_name, container_end = name, end_line
    return symbols


def extract_symbols(path: str, root_dir: Optional[str] = None) -> List[Dict[str, Any]]:
    """Extract symbols and line spans from Python (HIGH) or .rs/.ts/.tsx/.js/.jsx (LOW)."""
    target = _resolve_path(path, root_dir) if root_dir else path
    if not os.path.isfile(target):
        _log(f"extract_symbols skipped missing file: {target}")
        return []
    ext = os.path.splitext(target)[1].lower()
    with open(target, encoding="utf-8", errors="replace") as fh:
        lines = fh.read().splitlines()
    if ext == ".py":
        nodes = tdq_team._parse_py_nodes(target, lines)
        return [
            {
                "name": n["name"], "qual": n["qual"], "start": n["start"],
                "end": n["end"], "sig": n["sig"], "anchor_confidence": "HIGH",
            }
            for n in nodes
        ]
    return _extract_non_py_symbols(lines, ext) if ext in _NON_PY_EXTS else []


def _assign_names_from_stmt(node: ast.AST) -> List[str]:
    if isinstance(node, ast.Assign):
        return [t.id for t in node.targets if isinstance(t, ast.Name)]
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return [node.target.id]
    return []


def _py_top_level_assigns(target: str) -> Set[str]:
    if not os.path.isfile(target) or not target.endswith(".py"):
        return set()
    try:
        with open(target, encoding="utf-8", errors="replace") as fh:
            tree = ast.parse(fh.read(), filename=target)
    except SyntaxError:
        return set()
    names: Set[str] = set()
    for node in tree.body:
        names.update(_assign_names_from_stmt(node))
    return names


# ------------------------------------------------------------------ spec §3c parser

def _extract_3c_lines(lines: Sequence[str]) -> List[Tuple[int, str]]:
    collecting = False
    section: List[Tuple[int, str]] = []
    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if re.match(r"^##\s+3c\b", stripped, re.I):
            collecting = True
            continue
        if collecting and re.match(r"^##\s+", stripped):
            break
        if collecting:
            section.append((idx, line))
    return section


def _skip_sig_token(clean: str) -> bool:
    return not clean or clean[0] in ("-", "§") or _is_file_like(clean)


def _parse_sig_token(token: str, has_file_ctx: bool) -> Optional[Tuple[str, str]]:
    clean = token.strip()
    if _skip_sig_token(clean):
        return None
    m_call = _SIG_CALL_RE.match(clean)
    if m_call:
        sym = m_call.group(1)
        return None if sym == "O" else (sym.split(".")[-1], clean)
    m_type = _TYPE_DECL_RE.match(clean)
    if m_type:
        return m_type.group(1), clean
    if "=" in clean:
        lhs = clean.split("=", 1)[0].strip()
        if _IDENT_RE.match(lhs):
            return lhs, clean
    if has_file_ctx and clean not in _TOOL_TOKENS and _IDENT_RE.match(clean):
        return clean.split(".")[-1], clean
    return None


def _parse_fence_contracts(
    fence_lines: Sequence[str], start_line: int, current_file: str
) -> List[Dict[str, Any]]:
    ext = os.path.splitext(current_file)[1].lower() if current_file else ".py"
    norm_f = _norm(current_file)
    if ext == ".py":
        nodes = tdq_team._parse_py_nodes(current_file or "<spec>", list(fence_lines))
        return [{"file": norm_f, "symbol": n["name"], "sig": n["sig"], "line": start_line + n["start"] - 1} for n in nodes]
    if ext in _NON_PY_EXTS:
        syms = _extract_non_py_symbols(fence_lines, ext)
        return [{"file": norm_f, "symbol": s["name"], "sig": s["sig"], "line": start_line + s["start"] - 1} for s in syms]
    return []


def _extract_row_file(first_cell: str) -> str:
    m_path = _PATH_RE.search(first_cell)
    if m_path and _is_file_like(m_path.group(1)):
        return _norm(m_path.group(1))
    return ""


def _parse_table_row(line: str, lineno: int) -> List[Dict[str, Any]]:
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    if len(cells) < 2 or all(set(c) <= {"-", ":"} for c in cells if c):
        return []
    row_file = _extract_row_file(cells[0])
    found: List[Dict[str, Any]] = []
    for cell in cells:
        for bt in _BACKTICK_RE.findall(cell):
            if _is_file_like(bt):
                row_file = row_file or _norm(bt)
                continue
            parsed = _parse_sig_token(bt, bool(row_file))
            if parsed:
                found.append({"file": row_file, "symbol": parsed[0], "sig": parsed[1], "line": lineno})
    return found


def _process_3c_line(
    line: str, lineno: int, state: Dict[str, Any], out: List[Dict[str, Any]]
) -> None:
    stripped = line.strip()
    if stripped.startswith("|"):
        out.extend(_parse_table_row(line, lineno))
        return
    indent = tdq_team._line_indent(line)
    if stripped.startswith("#"):
        state["file_indent"] = -1
    elif indent <= state["file_indent"]:
        state["file"], state["file_indent"] = "", -1
    for bt in _BACKTICK_RE.findall(line):
        if _is_file_like(bt):
            state["file"] = _norm(bt)
            state["file_indent"] = -1 if stripped.startswith("#") else indent
            continue
        parsed = _parse_sig_token(bt, bool(state["file"]))
        if parsed:
            out.append({"file": state["file"], "symbol": parsed[0], "sig": parsed[1], "line": lineno})


def _scan_3c_bullets_and_fences(section: Sequence[Tuple[int, str]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    state: Dict[str, Any] = {"file": "", "file_indent": -1, "fence": None, "buf": [], "start": 0}
    for lineno, line in section:
        fence, toggled = tdq_team._update_fence(state["fence"], line)
        state["fence"] = fence
        if toggled and fence is not None:
            state["buf"], state["start"] = [], lineno + 1
            continue
        if toggled and fence is None:
            out.extend(_parse_fence_contracts(state["buf"], state["start"], state["file"]))
            continue
        if fence is not None:
            state["buf"].append(line)
            continue
        _process_3c_line(line, lineno, state, out)
    return out


def parse_spec_contracts(spec_path: str) -> List[Dict[str, Any]]:
    """Parse section 3c contracts (file, symbol, sig, line) from a spec markdown file."""
    if not os.path.isfile(spec_path):
        raise FileNotFoundError(f"Spec file not found: {spec_path}")
    with open(spec_path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    raw = _scan_3c_bullets_and_fences(_extract_3c_lines(lines))
    dedup: List[Dict[str, Any]] = []
    seen: Set[Tuple[str, str, str]] = set()
    for item in raw:
        key = (item["file"], item["symbol"], item["sig"])
        if key not in seen:
            seen.add(key)
            dedup.append(item)
    return dedup


# ------------------------------------------------------------------ card emission

def _match_contracts_for_file(rel_path: str, contracts: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    norm_rel = _norm(rel_path)
    base = os.path.basename(norm_rel)
    exact = [c for c in contracts if _norm(c["file"]) == norm_rel]
    if exact:
        return exact
    by_base = [c for c in contracts if c["file"] and os.path.basename(_norm(c["file"])) == base]
    return by_base or [c for c in contracts if not c["file"]]


def _parse_3b_table_row(line: str) -> Optional[Dict[str, Any]]:
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    if len(cells) < 4 or set(cells[0]) <= {"-", ":", " "}:
        return None
    vhdr = cells[2].replace("*", "").strip().lower()
    if vhdr in ("phán quyết", "verdict"):  # i18n-allow
        return None
    verdict = cells[2].replace("*", "").strip().upper()
    if verdict not in ("DÙNG", "USE"):  # i18n-allow
        return None
    skill = cells[0].replace("*", "").strip().strip("`")
    if not skill:
        return None
    source = cells[1].strip()
    where = " ".join(cells[3].strip().split())
    is_mcp = "mcp" in source.lower() or "(mcp)" in cells[0].lower()
    return {"skill": skill, "source": source, "where": where, "is_mcp": is_mcp}


def parse_spec_3b_use_rows(spec_path: str) -> List[Dict[str, Any]]:
    """Extract §3b DÙNG/USE capability rows from a spec markdown file."""  # i18n-allow
    if not os.path.isfile(spec_path):
        return []
    with open(spec_path, encoding="utf-8", errors="replace") as fh:
        lines = fh.read().splitlines()
    collecting, fence = False, None
    rows: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    for line in lines:
        fence, toggled = tdq_team._update_fence(fence, line)
        if toggled or fence is not None:
            continue
        stripped = line.strip()
        if not collecting:
            collecting = bool(_H2_3B_RE.match(stripped))
            continue
        if re.match(r"^##\s+", stripped):
            break
        if stripped.startswith("|"):
            parsed = _parse_3b_table_row(stripped)
            if parsed and parsed["skill"] not in seen:
                seen.add(parsed["skill"])
                rows.append(parsed)
    return rows


def _all_targets_existing_or_test(target_files: Sequence[str], root: str) -> bool:
    if not target_files:
        return True
    return all(os.path.isfile(_resolve_path(f, root)) or _is_test_path(f) for f in target_files)


def _load_contracts_or_fail(
    spec_path: Optional[str],
    root: str,
    target_files: Sequence[str] = (),
    allow_empty_3c: bool = False,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    if not spec_path:
        return [], []
    abs_spec = _resolve_path(spec_path, root)
    if not os.path.isfile(abs_spec):
        raise ScaffoldError(f"Spec file not found for --from-spec (§3c): {spec_path}")
    contracts = parse_spec_contracts(abs_spec)
    use_skills = parse_spec_3b_use_rows(abs_spec)
    if not contracts:
        post_cutoff = _slug_at_least_v242(abs_spec)
        if allow_empty_3c or (post_cutoff and _all_targets_existing_or_test(target_files, root)):
            _log(f"WARN: Spec §3c has 0 parsed AST/interface contracts in {spec_path}; continuing")
        elif post_cutoff:
            raise ScaffoldError(
                f"Spec §3c has no interface/signature contracts for missing Greenfield file(s) "
                f"in --from-spec: {spec_path} (pass --allow-empty-3c to override)"
            )
        else:
            raise ScaffoldError(f"Spec §3c has no interface/signature contracts in --from-spec: {spec_path}")
    return contracts, use_skills


def _inspect_target_file(
    rel: str, root: str, spec_path: Optional[str], contracts: Sequence[Dict[str, Any]]
) -> Dict[str, Any]:
    abs_p = _resolve_path(rel, root)
    ext = os.path.splitext(rel)[1].lower()
    if os.path.isfile(abs_p):
        syms = extract_symbols(abs_p, root)
        low_conf = ext in _NON_PY_EXTS or any(s["anchor_confidence"] == "LOW" for s in syms)
        return {"path": _norm(rel), "mode": "Edit", "confidence": "LOW" if low_conf else "HIGH", "symbols": syms, "contracts": []}
    if not spec_path:
        if _is_test_path(rel):
            return {"path": _norm(rel), "mode": "Write", "confidence": "HIGH", "symbols": [], "contracts": []}
        raise ScaffoldError(f"Greenfield file `{rel}` not found on disk; pass --from-spec with §3c contracts.")
    matched = _match_contracts_for_file(rel, contracts)
    return {"path": _norm(rel), "mode": "Write", "confidence": "LOW" if ext in _NON_PY_EXTS else "HIGH", "symbols": [], "contracts": matched}


def _inspect_ref_file(rel: str, root: str, contracts: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    abs_r = _resolve_path(rel, root)
    ext = os.path.splitext(rel)[1].lower()
    if os.path.isfile(abs_r):
        syms = extract_symbols(abs_r, root)
        return {"path": _norm(rel), "confidence": "LOW" if ext in _NON_PY_EXTS else "HIGH", "sigs": [s["sig"] for s in syms[:3]]}
    matched = _match_contracts_for_file(rel, contracts)
    return {"path": _norm(rel), "confidence": "HIGH", "sigs": [c["sig"] for c in matched[:3]]}


def _extract_dep_text(task: tdq_team.Task, doc_lang: str = "vi") -> str:
    default_none = "Không" if doc_lang.startswith("vi") else "None"  # i18n-allow
    for line in task.text[1:]:
        if line.strip().startswith(tdq_team.NHAN_CAN):
            return line.split(":", 1)[1].strip() or default_none
    return default_none


def _truncate_sig(sig: str, max_len: int = SUMMARY_MAX_SIG_LEN) -> str:
    clean = " ".join(sig.split())
    return clean if len(clean) <= max_len else clean[: max_len - 3].rstrip() + "..."


def _select_summary_symbols(syms: Sequence[Dict[str, Any]], cap: int = SUMMARY_MAX_SYMS) -> List[Dict[str, Any]]:
    if len(syms) <= cap:
        return list(syms)
    pub_idx = [i for i, s in enumerate(syms) if not s["name"].startswith("_")]
    priv_idx = [i for i, s in enumerate(syms) if s["name"].startswith("_")]
    chosen = sorted((pub_idx + priv_idx)[:cap])
    return [syms[i] for i in chosen]


def _skills_for_task(
    task: tdq_team.Task, idx: int, use_skills: Sequence[Dict[str, Any]], all_tasks: Sequence[tdq_team.Task]
) -> List[Dict[str, Any]]:
    if not use_skills:
        return []
    targets = [_norm(p) for p in task.vung_file]
    bases = [os.path.basename(p) for p in targets]
    matched: List[Dict[str, Any]] = []
    for sk in use_skills:
        w = sk["where"].lower()
        hits_this = task.ma.lower() in w or any(p.lower() in w or b.lower() in w for p, b in zip(targets, bases))
        hits_any = any(
            t.ma.lower() in w or any(_norm(f).lower() in w or os.path.basename(f).lower() in w for f in t.vung_file)
            for t in all_tasks
        )
        if hits_this or (not hits_any and idx == 0):
            matched.append(sk)
    return matched


def _append_skill_stubs(lines: List[str], task_skills: Sequence[Dict[str, Any]], summary: bool) -> None:
    for sk in task_skills:
        mcp_sfx = " (mcp)" if sk.get("is_mcp") else ""
        where_txt = _truncate_sig(sk["where"], 90) if sk.get("where") else "<purpose from §3b>"
        if summary:
            lines.append(f"  - Dùng: `{sk['skill']}`{mcp_sfx} — {where_txt}")  # i18n-allow
            continue
        lines.extend([
            f"  - Dùng: `{sk['skill']}`{mcp_sfx}",  # i18n-allow
            f"    - Để: {where_txt}",  # i18n-allow
            "    - Ra: <artifact output>",  # i18n-allow
            "    - Kiểm: <verification command>",  # i18n-allow
            "    - Không dùng cho: <out-of-scope boundary>",  # i18n-allow
        ])


def _render_card_body(
    lines: List[str], doc_lang: str, anchor_line: str, detail_line: str, conf: str, summary: bool
) -> None:
    is_vi = doc_lang.startswith("vi")
    iface = "Giao tiếp" if is_vi else "Interface"  # i18n-allow
    lines.extend([
        f"  - {iface}: Consumes: <input type/contract> | Produces: <output signature>",
        f"  - Neo & Công cụ: {anchor_line} · ANCHOR_CONFIDENCE: {conf}",  # i18n-allow
    ])
    if summary:
        return
    if detail_line:
        lines.append(f"    - {detail_line}")
    if is_vi:
        lines.extend([
            "  - Trước → Sau: <current behavior> -> <target behavior>",  # i18n-allow
            "  - Tiêu chí chấp nhận (EARS): WHEN <condition>, SYSTEM MUST <measurable outcome>",  # i18n-allow
            "  - Logic cốt lõi:",  # i18n-allow
            "    1. <step one>",
            "    2. <step two>",
            "  - Ca góc hiểm & Assert:",  # i18n-allow
            "    - Ca hiểm: <edge case and defensive guard>",  # i18n-allow
            "    - Tiêu chí: `<concrete assertion or command>`",  # i18n-allow
        ])
    else:
        lines.extend([
            "  - Before -> After: <current behavior> -> <target behavior>",
            "  - Acceptance (EARS): WHEN <condition>, SYSTEM MUST <measurable outcome>",
            "  - Logic:",
            "    1. <step one>",
            "    2. <step two>",
            "  - Edge cases & Assert:",
            "    - Edge case: <edge case and defensive guard>",
            "    - Assert: `<concrete assertion or command>`",
        ])


def _format_anchor_summary(inspected: Sequence[Dict[str, Any]]) -> Tuple[str, str]:
    parts: List[str] = []
    details: List[str] = []
    for item in inspected:
        if item["symbols"]:
            top_syms = ", ".join(f"`{s['name']}` (L{s['start']}-{s['end']})" for s in item["symbols"][:3])
            parts.append(f"`{item['mode']}` on `{item['path']}` ({top_syms})")
            details.append(f"`{item['path']}`: `{item['symbols'][0]['sig']}`")
        elif item["contracts"]:
            sigs = ", ".join(f"`{c['sig']}`" for c in item["contracts"][:3])
            parts.append(f"`{item['mode']}` new `{item['path']}` (§3c: {sigs})")
        else:
            parts.append(f"`{item['mode']}` `{item['path']}`")
    return "; ".join(parts) or "`Edit` <target>", "; ".join(details[:2])


def _load_spec_1c_hints(spec_path: Optional[str], root: str) -> List[Tuple[str, str, str]]:
    """Load Spec §1c INCLUDED (id, title, ref_col) hints when `spec_path` exists."""
    if not spec_path:
        return []
    abs_spec = _resolve_path(spec_path, root)
    if not os.path.isfile(abs_spec):
        return []
    import doc_lint
    with open(abs_spec, encoding="utf-8") as fh:
        return doc_lint.spec_1c_included_hints(fh.read().splitlines())


def _is_property_oracle(oracle: str, reason: str, title: str) -> bool:
    o_low = oracle.strip().lower()
    if o_low:
        is_placeholder = "/" in o_low and "example-gwt" in o_low and "property" in o_low and "metric" in o_low
        if not is_placeholder and re.search(r"\bproperty\b", o_low):
            return True
    return bool(re.search(r"\boracle\s*:\s*property\b", f"{reason} {title}", re.IGNORECASE))


def _load_spec_1c_property_ids(spec_path: Optional[str], root: str) -> Set[str]:
    """Return Spec §1c INCLUDED `M<k>` IDs tagged with `Oracle: Property`."""
    if not spec_path:
        return set()
    abs_spec = _resolve_path(spec_path, root)
    if not os.path.isfile(abs_spec):
        return set()
    import doc_lint
    with open(abs_spec, encoding="utf-8") as fh:
        summary = doc_lint._parse_spec_1c_slices(fh.read().splitlines())
    if not summary:
        return set()
    return {
        s["id"]
        for s in summary["slices"]
        if s["status"] == "included"
        and re.match(r"^M\d+$", s["id"])
        and _is_property_oracle(s.get("oracle", ""), s.get("reason", ""), s.get("title", ""))
    }


def _matching_property_ids(
    task: tdq_team.Task, req_line: str, property_ids: Set[str]
) -> List[str]:
    if not property_ids:
        return []
    found: List[str] = []
    sources = [req_line] + [
        ln for ln in task.text[1:] if re.match(r"^\s*(?:[-*]\s*)?(?:\*\*)?req(?:\*\*)?\s*:", ln, re.I)
    ]
    for src in sources:
        for m in re.finditer(r"\b(M\d+)\b", src, re.IGNORECASE):
            mid = m.group(1).upper()
            if mid in property_ids and mid not in found:
                found.append(mid)
    return found


def _pbt_framework_for_ext(ext: str) -> Optional[Tuple[str, str]]:
    if ext == ".py":
        return ("Hypothesis", "python")
    if ext == ".rs":
        return ("proptest", "rust")
    if ext in (".ts", ".tsx", ".mts", ".cts"):
        return ("fast-check", "ts")
    if ext in (".js", ".jsx", ".mjs", ".cjs"):
        return ("fast-check", "js")
    return None


def _select_pbt_targets(targets: Sequence[str]) -> List[Tuple[str, str, str]]:
    chosen: Dict[str, Tuple[str, str, str]] = {}
    order: List[str] = []
    for raw in targets:
        norm = _norm(raw)
        info = _pbt_framework_for_ext(os.path.splitext(norm)[1].lower())
        if not info:
            continue
        fw, lang = info
        if fw not in chosen:
            chosen[fw] = (fw, lang, norm)
            order.append(fw)
        elif _is_test_path(chosen[fw][2]) and not _is_test_path(norm):
            chosen[fw] = (fw, lang, norm)
    return [chosen[fw] for fw in order]


def _sanitize_prop_ident(rel_path: str) -> str:
    stem = os.path.splitext(os.path.basename(rel_path))[0].lower()
    cleaned = re.sub(r"[^a-z0-9_]+", "_", stem).strip("_")
    return cleaned or "target"


def _pbt_stub_lines(fw: str, lang: str, norm_path: str, tag: str, summary: bool) -> List[str]:
    ident = _sanitize_prop_ident(norm_path)
    if fw == "Hypothesis":
        head = f"  - PBT (Hypothesis){tag}: `@given(...)` + `@settings(max_examples=100)` on `{norm_path}`"
        if summary:
            return [head]
        return [
            head, "    ```python",
            "    from hypothesis import given, settings, strategies as st", "",
            "    @given(x=st.integers())", "    @settings(max_examples=100)",
            f"    def test_prop_{ident}(x: int) -> None:",
            f"        assert prop_{ident}(x) == prop_{ident}(x)", "    ```",
        ]
    if fw == "proptest":
        head = f"  - PBT (proptest){tag}: `proptest! {{ #[test] fn prop_{ident}(...) }}` on `{norm_path}`"
        if summary:
            return [head]
        return [
            head, "    ```rust", "    proptest! {", "        #[test]",
            f"        fn prop_{ident}(x in any::<i64>()) {{",
            f"            prop_assert_eq!(prop_{ident}(x), prop_{ident}(x));",
            "        }", "    }", "    ```",
        ]
    head = f"  - PBT (fast-check){tag}: `fc.assert(fc.property(...), {{ numRuns: 100 }})` on `{norm_path}`"
    if summary:
        return [head]
    return [
        head, f"    ```{lang}", '    import fc from "fast-check";', "",
        "    fc.assert(", f"      fc.property(fc.integer(), (x) => prop_{ident}(x) === prop_{ident}(x)),",
        "      { numRuns: 100 }", "    );", "    ```",
    ]


def _append_pbt_stubs(
    lines: List[str],
    targets: Sequence[str],
    matched_prop_ids: Sequence[str],
    emit_pbt: bool,
    summary: bool,
) -> None:
    if not emit_pbt and not matched_prop_ids:
        return
    selected = _select_pbt_targets(targets)
    if not selected:
        return
    tag = (" (" + ", ".join(f"\u00a71c#{pid}" for pid in matched_prop_ids) + ")") if matched_prop_ids else ""
    for fw, lang, norm_path in selected:
        lines.extend(_pbt_stub_lines(fw, lang, norm_path, tag, summary))


def _prefill_1c_req(
    task_idx: int, total_tasks: int, targets: Sequence[str], hints: Sequence[Tuple[str, str, str]]
) -> str:
    """Build `Req:` line pre-filled with matching Spec §1c#M<k> IDs when available."""
    if not hints:
        return "  - Req: <spec \u00a7req>"
    needles = []
    for p in targets:
        norm_p = _norm(p).lower()
        base = os.path.basename(norm_p)
        needles.append(norm_p)
        if len(base) >= 3 and base != norm_p:
            needles.append(base)
    chosen = [sid for sid, title, ref_col in hints if any(n in f"{ref_col} {title}".lower() for n in needles)]
    if not chosen:
        if total_tasks <= 1:
            chosen = [sid for sid, _, _ in hints]
        else:
            if task_idx < len(hints):
                chosen.append(hints[task_idx][0])
            if task_idx + 1 == total_tasks and len(hints) > total_tasks:
                chosen.extend(h[0] for h in hints[total_tasks:])
            if not chosen:
                chosen.append(hints[task_idx % len(hints)][0])
    return "  - Req: " + ", ".join(f"\u00a71c#{sid}" for sid in chosen)


def _render_task_card(
    task: tdq_team.Task,
    ref_list: Sequence[str],
    root: str,
    spec_path: Optional[str],
    contracts: Sequence[Dict[str, Any]],
    doc_lang: str = "vi",
    summary: bool = False,
    task_skills: Sequence[Dict[str, Any]] = (),
    req_line: str = "  - Req: <spec \u00a7req>",
    property_ids: Set[str] = frozenset(),
    emit_pbt: bool = False,
) -> str:
    targets = list(task.vung_file)
    if not targets:
        raise ScaffoldError(f"Task {task.ma} has no target files (Chạm:) and no --files provided.")  # i18n-allow
    inspected = [_inspect_target_file(p, root, spec_path, contracts) for p in targets]
    if not spec_path and all(item["mode"] == "Write" for item in inspected):
        raise ScaffoldError(f"Greenfield file `{targets[0]}` requires --from-spec with §3c contracts.")
    ref_info = [_inspect_ref_file(r, root, contracts) for r in ref_list]
    conf = "LOW" if any(x["confidence"] == "LOW" for x in inspected + ref_info) else "HIGH"
    anchor_line, detail_line = _format_anchor_summary(inspected)
    header_rest = task.text[0] if task.text else f"(e10m) Scaffold {task.ma} — Test: `{tdq_ten_lenh.ten_lenh_python()} -m unittest -v`"
    cham_str = ", ".join(f"`{_norm(p)}`" for p in targets)
    oos_label = "Ngoài phạm vi" if doc_lang.startswith("vi") else "Out of scope"  # i18n-allow
    lines = [
        f"- [{task.trang_thai}] **{task.ma}** {header_rest}",
        req_line,
        f"  - {oos_label}: <keep existing behavior unchanged>",
        f"  - Chạm: {cham_str}",  # i18n-allow
    ]
    if ref_info:
        ref_str = ", ".join(f"`{r['path']}` (`{r['sigs'][0]}`)" if r["sigs"] else f"`{r['path']}`" for r in ref_info)
        lines.append(f"  - Tham chiếu: {ref_str}")  # i18n-allow
    lines.append(f"  - Cần: {_extract_dep_text(task, doc_lang)}")  # i18n-allow
    _render_card_body(lines, doc_lang, anchor_line, detail_line, conf, summary)
    _append_skill_stubs(lines, task_skills, summary)
    matched_prop = _matching_property_ids(task, req_line, property_ids)
    _append_pbt_stubs(lines, targets, matched_prop, emit_pbt, summary)
    return "\n".join(lines)


def _merge_unique(first: Sequence[str], second: Sequence[str]) -> List[str]:
    out: List[str] = []
    for item in list(first) + list(second):
        norm = _norm(item)
        if norm and norm not in out:
            out.append(norm)
    return out


def _apply_extra_files(tasks: List[tdq_team.Task], files: Sequence[str]) -> None:
    if not files:
        return
    if len(tasks) == 1:
        tasks[0].vung_file = _merge_unique(tasks[0].vung_file, files)
        return
    for t in tasks:
        if not t.vung_file:
            t.vung_file = list(files)


def _make_synthetic_task(file_path: str, idx: int = 1) -> tdq_team.Task:
    norm_f = _norm(file_path)
    t = tdq_team.Task(f"T1.{idx}", " ", "P1")
    t.vung_file = [norm_f]
    t.text = [f"(e10m) Implement {norm_f} — Test: `{tdq_ten_lenh.ten_lenh_python()} -m unittest -v`"]
    return t


def _spec_target_files_for_cards(abs_spec: str) -> List[str]:
    import doc_lint
    out: List[str] = []
    for c in parse_spec_contracts(abs_spec):
        nf = _norm(c.get("file") or "")
        if nf and "*" not in nf and "?" not in nf and nf not in out:
            out.append(nf)
    try:
        with open(abs_spec, encoding="utf-8", errors="replace") as fh:
            spec_lines = fh.read().splitlines()
    except OSError:
        return out
    for _sid, title, ref_col in doc_lint.spec_1c_included_hints(spec_lines):
        for cand in tdq_team._extract_paths(f"{title} {ref_col}", allow_bare=True):
            nf = _norm(cand)
            ext = os.path.splitext(nf)[1].lower()
            if "*" not in nf and "?" not in nf and (ext == ".py" or ext in _NON_PY_EXTS) and nf not in out:
                out.append(nf)
    if not out:
        for pat in _extract_spec_2b_patterns(spec_lines):
            nf = _norm(pat)
            ext = os.path.splitext(nf)[1].lower()
            if "*" not in nf and "?" not in nf and _is_file_like(nf) and ext not in _DOC_EXTS and nf not in out:
                out.append(nf)
    return out


def _collect_cards_tasks(
    plan_path: Optional[str],
    files: Sequence[str],
    root: str,
    spec_path: Optional[str] = None,
) -> List[tdq_team.Task]:
    if plan_path:
        abs_plan = _resolve_path(plan_path, root)
        if not os.path.isfile(abs_plan):
            raise ScaffoldError(f"Plan file not found: {plan_path}")
        tasks = tdq_team.doc_plan(abs_plan)
        if tasks:
            _apply_extra_files(tasks, files)
            return tasks
        if not files:
            raise ScaffoldError(f"Plan contains no tasks: {plan_path}")
    if files:
        return [_make_synthetic_task(f, idx) for idx, f in enumerate(files, start=1)]
    if spec_path:
        abs_spec = _resolve_path(spec_path, root)
        if not os.path.isfile(abs_spec):
            raise ScaffoldError(f"Spec file not found for --from-spec (§3c): {spec_path}")
        inferred = _spec_target_files_for_cards(abs_spec)
        if inferred:
            return [_make_synthetic_task(f, idx) for idx, f in enumerate(inferred, start=1)]
    raise ScaffoldError("Provide a plan path, --files, or --from-spec with target files to emit cards.")


def emit_cards(
    plan_path: Optional[str] = None,
    refs: Sequence[str] = (),
    spec_path: Optional[str] = None,
    files: Sequence[str] = (),
    root_dir: Optional[str] = None,
    summary: bool = False,
    allow_empty_3c: bool = False,
    emit_pbt: bool = False,
) -> str:
    """Emit Per-Task Mini-Spec cards with verified anchors, §3b stubs, and §3c contracts."""
    root = _resolve_root_dir(plan_path, spec_path, root_dir)
    tasks = _collect_cards_tasks(plan_path, files, root, spec_path=spec_path)
    target_files = [f for t in tasks for f in t.vung_file]
    contracts, use_skills = _load_contracts_or_fail(spec_path, root, target_files, allow_empty_3c)
    hints_1c = _load_spec_1c_hints(spec_path, root)
    property_ids = _load_spec_1c_property_ids(spec_path, root)
    doc_lang = _read_doc_lang(root)
    cards = []
    for idx, t in enumerate(tasks):
        req_line = _prefill_1c_req(idx, len(tasks), t.vung_file, hints_1c)
        cards.append(
            _render_task_card(
                t,
                _merge_unique(t.tham_chieu, refs),
                root,
                spec_path,
                contracts,
                doc_lang=doc_lang,
                summary=summary,
                task_skills=_skills_for_task(t, idx, use_skills, tasks),
                req_line=req_line,
                property_ids=property_ids,
                emit_pbt=emit_pbt,
            )
        )
    _log(f"emit_cards -> {len(cards)} card(s), contracts={len(contracts)}")
    return "\n\n".join(cards) + "\n"


def emit_pbt_only(
    plan_path: Optional[str] = None,
    spec_path: Optional[str] = None,
    files: Sequence[str] = (),
    root_dir: Optional[str] = None,
    summary: bool = False,
) -> str:
    """Emit standalone property-based test scaffolding stubs for plan tasks or files."""
    root = _resolve_root_dir(plan_path, spec_path, root_dir)
    if spec_path and not os.path.isfile(_resolve_path(spec_path, root)):
        raise ScaffoldError(f"Spec file not found for --from-spec: {spec_path}")
    tasks = _collect_cards_tasks(plan_path, files, root, spec_path=spec_path)
    hints_1c = _load_spec_1c_hints(spec_path, root)
    property_ids = _load_spec_1c_property_ids(spec_path, root)
    out: List[str] = []
    for idx, t in enumerate(tasks):
        req_line = _prefill_1c_req(idx, len(tasks), t.vung_file, hints_1c)
        matched = _matching_property_ids(t, req_line, property_ids)
        _append_pbt_stubs(out, t.vung_file, matched, True, summary)
    _log(f"emit_pbt -> {len(tasks)} task(s)")
    return ("\n".join(out) + "\n") if out else ""


def _format_file_anchors(
    files: Sequence[str],
    refs: Sequence[str],
    spec_path: Optional[str],
    root: str,
    summary: bool = False,
    allow_empty_3c: bool = False,
) -> str:
    if not files and not refs:
        raise ScaffoldError("Pass --files or --refs when not using --emit-cards.")
    contracts, _ = _load_contracts_or_fail(spec_path, root, files, allow_empty_3c)
    out: List[str] = []
    for rel in files:
        info = _inspect_target_file(rel, root, spec_path, contracts)
        out.append(f"## `{info['path']}` (ANCHOR_CONFIDENCE: {info['confidence']})")
        syms = _select_summary_symbols(info["symbols"]) if summary else info["symbols"]
        for s in syms:
            sig = _truncate_sig(s["sig"]) if summary else s["sig"]
            out.append(f"- `{s['qual']}` L{s['start']}-{s['end']}: `{sig}`")
        if summary and len(info["symbols"]) > len(syms):
            out.append(f"- ... (+{len(info['symbols']) - len(syms)} more; total={len(info['symbols'])})")
        cs = info["contracts"][:SUMMARY_MAX_SYMS] if summary else info["contracts"]
        for c in cs:
            sig = _truncate_sig(c["sig"]) if summary else c["sig"]
            out.append(f"- [§3c] `{c['symbol']}`: `{sig}`")
        if summary and len(info["contracts"]) > len(cs):
            out.append(f"- ... (+{len(info['contracts']) - len(cs)} more §3c contracts)")
    for rel in refs:
        r_info = _inspect_ref_file(rel, root, contracts)
        out.append(f"## REF `{r_info['path']}` (ANCHOR_CONFIDENCE: {r_info['confidence']})")
        for sig in r_info["sigs"]:
            out.append(f"- `{_truncate_sig(sig) if summary else sig}`")
    _log(f"files_anchors -> files={len(files)} refs={len(refs)}")
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------ protected operations

def validate_protected_op_key(key: str) -> Optional[str]:
    """Validate a normalized protected operation key against the closed allowlist."""
    if not isinstance(key, str) or not key:
        return "Protected operation key must not be empty."
    if any(ch in key for ch in ("*", "?", "/", "\\")) or any(ch.isspace() for ch in key):
        return f"Protected operation key contains disallowed characters or whitespace: {key!r}"
    if _TIER1_FORBIDDEN_RE.search(key.lower()):
        return f"Tier-1 forbidden term is not allowed in protected operations: {key!r}"
    if key in _ALLOWED_GIT_PROTECTED_OPS:
        return None
    match = _MCP_PROTECTED_OP_RE.fullmatch(key)
    if match:
        server, tool = match.group(1), match.group(2)
        if server in ("all", "any") or tool in ("all", "any"):
            return f"Wildcard MCP server or tool ('all'/'any') is not allowed: {key!r}"
        return None
    return f"Protected operation key is not in the closed allowlist: {key!r}"


def _strip_html_comments(line: str, in_comment: bool) -> Tuple[str, bool]:
    """Remove single-line and multi-line HTML comments from a markdown line."""
    if in_comment:
        if "-->" not in line:
            return "", True
        line = line.split("-->", 1)[1]
        in_comment = False
    cleaned = re.sub(r"<!--.*?-->", "", line)
    if "<!--" in cleaned:
        return cleaned.split("<!--", 1)[0], True
    return cleaned, False


def _extract_protected_ops_lines(text: str) -> List[Tuple[int, str]]:
    """Return (lineno, cleaned_line) pairs inside the Protected Operations section."""
    text = text.lstrip("\ufeff")
    collecting = False
    fence: Optional[str] = None
    in_comment = False
    section: List[Tuple[int, str]] = []
    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        fence, toggled = tdq_team._update_fence(fence, raw_line)
        if toggled or fence is not None:
            continue
        cleaned, in_comment = _strip_html_comments(raw_line, in_comment)
        stripped = cleaned.strip()
        if not collecting:
            if _PROTECTED_OPS_HEADING_RE.match(stripped):
                collecting = True
            continue
        if re.match(r"^##\s+", stripped):
            break
        section.append((lineno, cleaned))
    return section


def _is_empty_ops_indicator(stripped: str) -> bool:
    low = stripped.lower()
    if low in _PROTECTED_EMPTY_INDICATORS:
        return True
    if low.startswith(("- ", "* ")):
        return low[2:].strip() in _PROTECTED_EMPTY_INDICATORS
    return False


def _parse_protected_op_item(
    lineno: int, line: str
) -> Tuple[Optional[Tuple[str, str]], Optional[str]]:
    """Parse one bullet item in Protected Operations into (op_key, reason) or an error."""
    stripped = line.strip()
    if not stripped.startswith(("- ", "* ")):
        return None, f"L{lineno}: Protected operation item must start with '- ' or '* ': {stripped}"
    body = stripped[2:].strip()
    match = _PROTECTED_OPS_DELIM_RE.search(body)
    if not match:
        return None, f"L{lineno}: Missing delimiter ('—', '–', '-', or ': ') in protected op item: {stripped}"
    raw_key = body[:match.start()].strip()
    reason = body[match.end():].strip()
    if len(raw_key) >= 2 and raw_key[0] == "`" and raw_key[-1] == "`":
        raw_key = raw_key[1:-1].strip()
    op_key = raw_key.lower()
    if not reason or len(reason) < 3:
        return None, f"L{lineno}: Protected operation reason must be at least 3 characters: {stripped}"
    key_err = validate_protected_op_key(op_key)
    if key_err:
        return None, f"L{lineno}: {key_err}"
    return (op_key, reason), None


def parse_protected_ops_section(text: str) -> Tuple[List[str], Optional[str], List[str]]:
    """Parse Protected Operations section into (ops_keys, ops_section_sha256, errors)."""
    items: List[Tuple[str, str]] = []
    errors: List[str] = []
    seen: Set[str] = set()
    for lineno, line in _extract_protected_ops_lines(text):
        stripped = line.strip()
        if not stripped or _is_empty_ops_indicator(stripped):
            continue
        parsed, err = _parse_protected_op_item(lineno, line)
        if err:
            errors.append(err)
        elif parsed and parsed[0] not in seen:
            seen.add(parsed[0])
            items.append(parsed)
    if errors or not items:
        return [], None, errors
    canonical = "\n".join(f"{key} | {' '.join(reason.split())}" for key, reason in items)
    sha = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return [key for key, _reason in items], sha, []


# ------------------------------------------------------------------ plan verification

def _step_task_map(lineno: int, line: str, state: Dict[str, Any], task_lines: Dict[str, List[Tuple[int, str, str]]]) -> None:
    if tdq_team._PHASE.match(line):
        state["id"] = None
        return
    m_task = tdq_team._TASK.match(line)
    if m_task:
        state["id"] = m_task.group(3)
        state["indent"] = tdq_team._line_indent(line)
        state["sec"] = "header"
        task_lines[state["id"]] = [(lineno, line, "header")]
        return
    cur_id = state["id"]
    if cur_id is None or not line.strip():
        return
    if tdq_team._line_indent(line) <= state["indent"]:
        state["id"] = None
        return
    stripped = line.strip()
    if stripped.startswith("- "):
        state["sec"] = tdq_team._classify_section(stripped[2:])
    task_lines[cur_id].append((lineno, line, state["sec"]))


def _map_task_lines(plan_lines: Sequence[str]) -> Dict[str, List[Tuple[int, str, str]]]:
    task_lines: Dict[str, List[Tuple[int, str, str]]] = {}
    state: Dict[str, Any] = {"fence": None, "id": None, "indent": 0, "sec": "header"}
    for lineno, line in enumerate(plan_lines, start=1):
        fence, toggled = tdq_team._update_fence(state["fence"], line)
        state["fence"] = fence
        if not toggled and fence is None:
            _step_task_map(lineno, line, state, task_lines)
    return task_lines


def _is_new_file_in_task(task_lines: Sequence[Tuple[int, str, str]], rel_path: str) -> bool:
    norm = _norm(rel_path)
    base = os.path.basename(norm)
    write_kw = re.compile(r"(`Write`|\bWrite\b|tạo mới|new file|\[NEW\]|sinh mới)", re.I)  # i18n-allow
    edit_kw = re.compile(r"(`Edit`|\bEdit\b)", re.I)
    has_unscoped_write = False
    for _ln, line, sec in task_lines:
        if sec == "sinh_ra" and any(_norm(p) == norm for p in tdq_team._extract_paths(line, allow_bare=True)):
            return True
        for clause in line.split(";"):
            if not write_kw.search(clause):
                continue
            if norm in clause or base in clause:
                return True
            if not tdq_team._extract_paths(clause, allow_bare=True):
                has_unscoped_write = True
    joined = "\n".join(line for _ln, line, _sec in task_lines)
    return bool(has_unscoped_write and not edit_kw.search(joined))


def _known_symbols_for_file(rel_path: str, root: str, spec_syms: Dict[str, Set[str]]) -> Optional[Set[str]]:
    norm = _norm(rel_path)
    abs_p = _resolve_path(rel_path, root)
    if os.path.isfile(abs_p):
        syms = extract_symbols(abs_p, root)
        known = {s["name"] for s in syms} | {s["qual"] for s in syms}
        return known | _py_top_level_assigns(abs_p) | spec_syms.get(norm, set())
    return set(spec_syms[norm]) if norm in spec_syms else None


def _is_non_symbol_token(clean: str) -> bool:
    return (
        not clean or clean in _TOOL_TOKENS or clean.startswith("-")
        or bool(_LINE_ONLY_RE.match(clean)) or _is_file_like(clean) or not _IDENT_RE.match(clean)
    )


def _strip_anchor_sym(token: str) -> Optional[str]:
    clean = token.strip().strip("`")
    clean = clean[:-2] if clean.endswith("()") else clean
    if ":" in clean and not clean.startswith("http"):
        head, tail = clean.split(":", 1)
        clean = head if _LINE_ONLY_RE.match(tail) else clean
    return None if _is_non_symbol_token(clean) else clean


def _check_anchor_line_bounds(
    token: str, active_file: Optional[str], root: str, lineno: int, task_id: str, errs: List[str]
) -> None:
    if not active_file:
        return
    abs_p = _resolve_path(active_file, root)
    m_line = re.match(r"^L?(\d+)(?:-L?(\d+))?$", token.strip())
    if not os.path.isfile(abs_p) or not m_line:
        return
    start_ln = int(m_line.group(1))
    with open(abs_p, encoding="utf-8", errors="replace") as fh:
        total = sum(1 for _ in fh)
    if total and start_ln > total:
        errs.append(f"L{lineno} [{task_id}]: anchor line L{start_ln} exceeds {active_file} ({total} lines)")


def _check_neo_symbol(
    sym: str, active_file: Optional[str], task: tdq_team.Task, lineno: int,
    root: str, spec_syms: Dict[str, Set[str]], errs: List[str]
) -> None:
    candidates = [active_file] if active_file else list(task.vung_file)
    code_files = [f for f in candidates if os.path.splitext(f)[1].lower() in _CODE_EXTS]
    if not code_files:
        return
    available = [ks for ks in (_known_symbols_for_file(f, root, spec_syms) for f in code_files) if ks is not None]
    if not available:
        return
    tail = sym.split(".")[-1]
    if not any(sym in ks or tail in ks for ks in available):
        errs.append(f"L{lineno} [{task.ma}]: missing symbol `{sym}` in `{', '.join(code_files)}`")


def _scan_neo_line(
    lineno: int, line: str, task: tdq_team.Task,
    root: str, spec_syms: Dict[str, Set[str]], errs: List[str]
) -> None:
    active_file: Optional[str] = None
    for bt in _BACKTICK_RE.findall(line):
        base_bt = bt.split(":", 1)[0]
        if _is_file_like(base_bt):
            active_file = _norm(base_bt)
            if ":" in bt:
                _check_anchor_line_bounds(bt.split(":", 1)[1], active_file, root, lineno, task.ma, errs)
            continue
        if _LINE_ONLY_RE.match(bt.strip()):
            _check_anchor_line_bounds(bt, active_file, root, lineno, task.ma, errs)
            continue
        sym = _strip_anchor_sym(bt)
        if sym:
            _check_neo_symbol(sym, active_file, task, lineno, root, spec_syms, errs)


def _verify_neo_lines(
    task: tdq_team.Task, t_lines: Sequence[Tuple[int, str, str]],
    root: str, spec_syms: Dict[str, Set[str]], errs: List[str]
) -> None:
    for lineno, line, sec in t_lines:
        if sec == "neo":
            _scan_neo_line(lineno, line, task, root, spec_syms, errs)


def _is_const_expr(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return all(_is_const_expr(el) for el in node.elts)
    if isinstance(node, ast.Dict):
        return all(_is_const_expr(k) and _is_const_expr(v) for k, v in zip(node.keys, node.values) if k is not None)
    return False


def _is_len_call(node: ast.AST) -> bool:
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "len"


def _const_val(node: ast.AST) -> Any:
    return node.value if isinstance(node, ast.Constant) else None


def _is_len_nonneg(test: ast.Compare) -> bool:
    if len(test.ops) != 1 or len(test.comparators) != 1:
        return False
    left, op, right = test.left, test.ops[0], test.comparators[0]
    if _is_len_call(left):
        return (type(op), _const_val(right)) in ((ast.GtE, 0), (ast.Gt, -1))
    return _is_len_call(right) and (type(op), _const_val(left)) == (ast.LtE, 0)


def _compare_anti2_reason(test: ast.Compare) -> Optional[str]:
    if _is_const_expr(test.left) and all(_is_const_expr(c) for c in test.comparators):
        return "constant-only comparison"
    if _is_len_nonneg(test):
        return "len(...) >= 0 always true"
    if len(test.ops) == 1 and isinstance(test.ops[0], (ast.Eq, ast.Is, ast.GtE, ast.LtE)):
        if ast.dump(test.left) == ast.dump(test.comparators[0]):
            return "reflexive self-comparison"
    return None


def _boolop_anti2_reason(test: ast.BoolOp) -> Optional[str]:
    if isinstance(test.op, ast.Or) and any(_anti2_reason(v) for v in test.values):
        return "boolean OR tautology"
    if isinstance(test.op, ast.And) and all(_anti2_reason(v) for v in test.values):
        return "boolean AND tautology"
    return None


def _anti2_reason(test: ast.AST) -> Optional[str]:
    if isinstance(test, ast.Constant) and bool(test.value):
        return "constant truthy literal"
    if isinstance(test, (ast.List, ast.Tuple, ast.Set)) and test.elts and _is_const_expr(test):
        return "constant non-empty container"
    if isinstance(test, ast.Compare):
        return _compare_anti2_reason(test)
    if isinstance(test, ast.BoolOp):
        return _boolop_anti2_reason(test)
    return None


def _extract_assert_snippets(line: str) -> List[str]:
    snippets = [bt.strip() for bt in _BACKTICK_RE.findall(line) if bt.strip().startswith("assert ")]
    if snippets:
        return snippets
    stripped = line.strip().lstrip("-").strip()
    if stripped.startswith("assert "):
        return [stripped]
    after = stripped.split(":", 1)[1].strip() if ":" in stripped else ""
    return [after] if after.startswith("assert ") else []


def _is_assert_check_line(line: str, in_assert_block: bool) -> bool:
    low = line.strip().lower()
    if low.startswith(("- tiêu chí:", "tiêu chí:", "- assert:", "assert:", "- assert ", "assert ")):  # i18n-allow
        return True
    return in_assert_block and low.startswith("- `assert ")


def _check_assert_snippet(snip: str, lineno: int, task_id: str, errs: List[str]) -> None:
    try:
        tree = ast.parse(snip)
    except SyntaxError as exc:
        errs.append(f"L{lineno} [{task_id}]: invalid Python assert syntax ({exc.msg}): {snip}")
        return
    for stmt in tree.body:
        if isinstance(stmt, ast.Assert):
            reason = _anti2_reason(stmt.test)
            if reason:
                errs.append(f"L{lineno} [{task_id}]: ANTI-2 blind assertion ({reason}): {snip}")


def _verify_task_asserts(task_id: str, t_lines: Sequence[Tuple[int, str, str]], errs: List[str]) -> None:
    in_assert_block = False
    for lineno, line, _sec in t_lines:
        low = line.strip().lower()
        if low.startswith(("- ca góc hiểm", "ca góc hiểm")):  # i18n-allow
            in_assert_block = True
        elif line.strip().startswith("- ") and not low.startswith(("- ca hiểm", "- tiêu chí", "- assert", "- `assert ")):  # i18n-allow
            in_assert_block = False
        if not _is_assert_check_line(line, in_assert_block):
            continue
        for snip in _extract_assert_snippets(line):
            _check_assert_snippet(snip, lineno, task_id, errs)


def _load_plan_spec_syms(
    plan_lines: Sequence[str], abs_plan: str, root: str, spec_path: Optional[str]
) -> Tuple[Optional[str], Dict[str, Set[str]]]:
    abs_spec = _resolve_plan_spec_path(plan_lines, abs_plan, root, spec_path)
    if not abs_spec:
        return None, {}
    if not os.path.isfile(abs_spec):
        return f"Spec file not found: {spec_path or abs_spec}", {}
    by_file: Dict[str, Set[str]] = {}
    for c in parse_spec_contracts(abs_spec):
        if c["file"]:
            by_file.setdefault(_norm(c["file"]), set()).add(c["symbol"])
    return None, by_file


def _unwrap_outer_backticks(text: str) -> str:
    s = text.strip()
    if len(s) >= 2 and s.startswith("`") and s.endswith("`") and "`" not in s[1:-1]:
        return s[1:-1].strip()
    return s


def _split_shell_segments(cmd: str) -> List[str]:
    parts, start, quote, esc, i, n = [], 0, None, False, 0, len(cmd)
    while i < n:
        ch = cmd[i]
        if esc:
            esc = False
        elif ch == "\\" and quote != "'":
            esc = True
        elif quote is not None:
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
        elif ch == ";" or (ch in ("&", "|") and i + 1 < n and cmd[i + 1] == ch) or ch == "|":
            seg = cmd[start:i].strip()
            if seg:
                parts.append(seg)
            step = 2 if ch in ("&", "|") and i + 1 < n and cmd[i + 1] == ch else 1
            i += step
            start = i
            continue
        i += 1
    tail = cmd[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def _classify_trivial_segment(seg: str) -> Optional[str]:
    cur = _unwrap_outer_backticks(seg)
    for _ in range(2):
        if len(cur) >= 2 and cur.startswith("(") and cur.endswith(")"):
            cur = cur[1:-1].strip()
        cur = _unwrap_outer_backticks(cur)
    cur = _SHELL_ENV_PREFIX_RE.sub("", cur).strip()
    if not cur:
        return "empty command"
    if cur == ":" or cur.startswith(": "):
        return ":"
    if re.fullmatch(r"(?:/usr/bin/|/bin/)?true", cur):
        return "true"
    if re.fullmatch(r"exit\s+0", cur, re.IGNORECASE):
        return "exit 0"
    if re.match(r"^(?:echo|printf)(?:\s|$)", cur, re.IGNORECASE):
        return "bare echo"
    if _PY_NOOP_RE.fullmatch(cur):
        return "no-op python"
    return None


def _dummy_test_clause(raw_clause: str) -> Optional[str]:
    cmd = _unwrap_outer_backticks(raw_clause)
    sh_m = _SHELL_C_RE.match(cmd)
    if sh_m:
        cmd = sh_m.group(2).strip()
    parts = _split_shell_segments(cmd)
    if not parts:
        return "empty command"
    labels = [_classify_trivial_segment(p) for p in parts]
    return labels[0] if all(lbl is not None for lbl in labels) else None


def _verify_dummy_test_header(
    task: tdq_team.Task, head_ln: int, head_line: str, errs: List[str]
) -> None:
    m = re.search(r"\bTest:\s*(.+)$", head_line)
    if not m:
        return
    dummy = _dummy_test_clause(m.group(1))
    if dummy:
        errs.append(
            f"L{head_ln} [{task.ma}]: trivial dummy Test command ({dummy}) — replace with a real test runner or assertion"
        )


def _extract_owner_task_ids(cell: str) -> List[str]:
    ids: List[str] = []
    for m in _OWN_TASK_ID_RE.finditer(cell):
        st, en = m.start(), m.end()
        if st > 0 and (cell[st - 1].isalnum() or cell[st - 1] == "_"):
            continue
        if en < len(cell) and (cell[en].isalnum() or cell[en] in ("_", "/")):
            continue
        if en + 1 < len(cell) and cell[en] == "." and cell[en + 1].isalpha():
            continue
        ids.append(m.group(0))
    return ids


def _ownership_map_rows(plan_lines: Sequence[str]) -> Optional[Tuple[int, List[Tuple[int, str]]]]:
    start_idx, h_level, fence = None, None, None
    for i, raw in enumerate(plan_lines):
        fence, toggled = tdq_team._update_fence(fence, raw)
        if toggled or fence is not None:
            continue
        s = raw.strip()
        low = s.lower()
        m = re.match(r"^(#{1,6})\s+", s)
        if (m or s.startswith(("|", "**"))) and ("sở hữu hợp đồng" in low or "ownership map" in low):  # i18n-allow
            start_idx, h_level = i, (len(m.group(1)) if m else None)
            break
    if start_idx is None:
        return None
    end_idx, fence = len(plan_lines), None
    for i in range(start_idx + 1, len(plan_lines)):
        fence, toggled = tdq_team._update_fence(fence, plan_lines[i])
        if toggled or fence is not None:
            continue
        m = re.match(r"^(#{1,6})\s+", plan_lines[i].strip())
        if m and (h_level is None or len(m.group(1)) <= h_level):
            end_idx = i
            break
    rows = [(i + 1, plan_lines[i]) for i in range(start_idx, end_idx) if plan_lines[i].strip().startswith("|")]
    return start_idx + 1, rows


def _verify_ownership_map_v242(
    plan_lines: Sequence[str], tasks: Sequence[tdq_team.Task], errs: List[str]
) -> None:
    found = _ownership_map_rows(plan_lines)
    if found is None:
        return
    anchor_ln, raw_rows = found
    sep_idx = next((pos for pos, (_, ln) in enumerate(raw_rows) if re.match(r"^\s*\|?\s*:?-{3,}", ln)), None)
    data_start = sep_idx + 1 if sep_idx is not None else 0
    data_rows = [(ln_no, [c.strip() for c in ln.strip().strip("|").split("|")]) for ln_no, ln in raw_rows[data_start:]]
    if sep_idx is None and data_rows:
        hdr = " ".join(data_rows[0][1]).lower()
        if any(k in hdr for k in ("hợp đồng", "contract", "sở hữu", "owner")):  # i18n-allow
            data_rows = data_rows[1:]
    if not data_rows:
        errs.append(f"L{anchor_ln}: Ownership Map section has no table data rows")
        return
    actual_ids = {t.ma for t in tasks}
    empty_vals = {"", "tbd", "todo", "n/a", "..."}
    for ln_no, cells in data_rows:
        c0 = cells[0].strip("`* -—–").strip() if len(cells) >= 1 else ""
        c1 = cells[1].strip("`* -—–").strip() if len(cells) >= 2 else ""
        if c0.lower() in empty_vals or c1.lower() in empty_vals:
            errs.append(f"L{ln_no}: Ownership Map row has empty contract or owner cell")
            continue
        owner_ids = _extract_owner_task_ids(cells[1])
        if not owner_ids:
            errs.append(f"L{ln_no}: Ownership Map row is missing an owner task ID")
            continue
        for tid in owner_ids:
            if tid not in actual_ids:
                errs.append(f"L{ln_no}: Ownership Map references unknown owner task `{tid}` not in plan")


def _build_created_files_by_task(
    tasks: Sequence[tdq_team.Task], line_map: Dict[str, List[Tuple[int, str, str]]]
) -> Dict[str, Set[str]]:
    created: Dict[str, Set[str]] = {}
    for t in tasks:
        t_lines = line_map.get(t.ma, [])
        files = {_norm(f) for f in t.vung_file if _is_new_file_in_task(t_lines, f)}
        files |= {_norm(f) for f in t.sinh_ra}
        created[t.ma] = files
    return created


def _verify_task_refs(
    task: tdq_team.Task, head_ln: int, upstream_created: Set[str],
    root: str, spec_syms: Dict[str, Set[str]], errs: List[str]
) -> None:
    for ref_rel in task.tham_chieu:
        known = _known_symbols_for_file(ref_rel, root, spec_syms)
        if known is None and _norm(ref_rel) in upstream_created:
            continue
        if known is None:
            errs.append(f"L{head_ln} [{task.ma}]: reference file not found: {ref_rel}")
            continue
        for sym in task._tham_chieu_syms.get(ref_rel, []):
            if sym not in known and sym.split(".")[-1] not in known:
                errs.append(f"L{head_ln} [{task.ma}]: missing symbol `{sym}` in reference `{ref_rel}`")


def _verify_single_task(
    task: tdq_team.Task, t_lines: Sequence[Tuple[int, str, str]], upstream_created: Set[str],
    root: str, spec_syms: Dict[str, Set[str]], errs: List[str]
) -> None:
    head_ln = t_lines[0][0]
    created_paths = set(upstream_created) | {_norm(f) for f in task.sinh_ra}
    for rel in task.vung_file:
        is_created = _norm(rel) in created_paths or _is_new_file_in_task(t_lines, rel)
        if not is_created and not os.path.isfile(_resolve_path(rel, root)):
            errs.append(f"L{head_ln} [{task.ma}]: Chạm file not found on disk: {rel}")  # i18n-allow
    _verify_task_refs(task, head_ln, upstream_created, root, spec_syms, errs)
    _verify_neo_lines(task, t_lines, root, spec_syms, errs)
    _verify_task_asserts(task.ma, t_lines, errs)


def verify_plan(
    plan_path: str, root_dir: Optional[str] = None, spec_path: Optional[str] = None
) -> Tuple[int, List[str]]:
    """Verify Chạm: files, Neo/Tham chiếu: symbols, Python assert AST/ANTI-2, and post-v242 gates."""  # i18n-allow
    root = _resolve_root_dir(plan_path, spec_path, root_dir)
    abs_plan = _resolve_path(plan_path, root)
    if not os.path.isfile(abs_plan):
        return 1, [f"Plan file not found: {plan_path}"]
    with open(abs_plan, encoding="utf-8") as fh:
        plan_lines = fh.read().splitlines()
    spec_err, spec_syms = _load_plan_spec_syms(plan_lines, abs_plan, root, spec_path)
    if spec_err:
        return 1, [spec_err]
    tasks = tdq_team.doc_plan(abs_plan)
    if not tasks:
        return 1, [f"Plan contains no tasks: {plan_path}"]
    line_map = _map_task_lines(plan_lines)
    created_map = _build_created_files_by_task(tasks, line_map)
    ancestors = _ancestor_map(tdq_team.doc_phu_thuoc(tasks))
    errs: List[str] = []
    _ops_keys, _ops_sha, ops_errs = parse_protected_ops_section("\n".join(plan_lines))
    errs.extend(ops_errs)
    is_v242 = _slug_at_least_v242(abs_plan)
    for task in tasks:
        t_lines = line_map.get(task.ma, [(1, "", "header")])
        up_files = {f for anc in ancestors.get(task.ma, set()) for f in created_map.get(anc, set())}
        _verify_single_task(task, t_lines, up_files, root, spec_syms, errs)
        if is_v242:
            _verify_dummy_test_header(task, t_lines[0][0], t_lines[0][1], errs)
    if is_v242:
        _verify_ownership_map_v242(plan_lines, tasks, errs)
    _log(f"verify_plan -> tasks={len(tasks)} errors={len(errs)}")
    return (0 if not errs else 1), errs


# ------------------------------------------------------------------ wave checker

def _split_params(raw_args: str) -> List[str]:
    parts = [p.strip() for p in raw_args.split(",") if p.strip()]
    return [p for p in parts if p not in ("self", "cls")]


def _extract_sigs_from_text(text: str) -> Dict[str, Tuple[int, str]]:
    sigs: Dict[str, Tuple[int, str]] = {}
    for bt in _BACKTICK_RE.findall(text):
        m = _SIG_CALL_RE.match(bt.strip())
        if m and m.group(1) not in _BUILTIN_TYPES:
            sigs[m.group(1).split(".")[-1]] = (len(_split_params(m.group(2))), bt.strip())
    if not sigs:
        for m in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*)\)", text):
            if m.group(1) not in _BUILTIN_TYPES:
                sigs[m.group(1)] = (len(_split_params(m.group(2))), m.group(0))
    return sigs


def _parse_delta_line(val: str) -> Optional[Dict[str, Any]]:
    if val.lower() in _NONE_VALUES:
        return None
    action = "remove" if re.search(r"\b(removes?|drops?|deletes?|deprecates?|renames?)\b", val, re.I) else "change"
    sigs = _extract_sigs_from_text(val)
    names = set(sigs) | {bt.strip() for bt in _BACKTICK_RE.findall(val) if _IDENT_RE.match(bt.strip())}
    return {"action": action, "sigs": sigs, "paths": tdq_team._extract_paths(val), "names": names, "raw": val}


def _extract_contract_part(
    part: str, sigs: Dict[str, Tuple[int, str]], syms: Set[str]
) -> None:
    extracted = _extract_sigs_from_text(part)
    sigs.update(extracted)
    syms.update(extracted)
    for bt in _BACKTICK_RE.findall(part):
        clean = bt.strip().rstrip("()")
        if _IDENT_RE.match(clean) and clean not in _BUILTIN_TYPES and clean.lower() not in _NONE_VALUES:
            syms.add(clean.split(".")[-1])


def _slice_until_pipe_outside_bt(text: str) -> str:
    in_bt = False
    for idx, ch in enumerate(text):
        if ch == "`":
            in_bt = not in_bt
        elif ch == "|" and not in_bt:
            return text[:idx]
    return text


def _parse_giao_tiep(
    body: str,
    produces: Dict[str, Tuple[int, str]],
    produces_syms: Set[str],
    csigs: Dict[str, Tuple[int, str]],
    csyms: Set[str],
) -> None:
    m_prod = _PRODUCES_CI_RE.search(body)
    if m_prod:
        part = _slice_until_pipe_outside_bt(body[m_prod.end():])
        m_other = _CONSUMES_CI_RE.search(part)
        if m_other:
            part = part[:m_other.start()]
        _extract_contract_part(part, produces, produces_syms)
    m_cons = _CONSUMES_CI_RE.search(body)
    if m_cons:
        part = _slice_until_pipe_outside_bt(body[m_cons.end():])
        m_other = _PRODUCES_CI_RE.search(part)
        if m_other:
            part = part[:m_other.start()]
        _extract_contract_part(part, csigs, csyms)


def _parse_task_wave_contracts(task: tdq_team.Task) -> Dict[str, Any]:
    deltas: List[Dict[str, Any]] = []
    produces: Dict[str, Tuple[int, str]] = {}
    produces_syms: Set[str] = set()
    csigs: Dict[str, Tuple[int, str]] = {}
    csyms: Set[str] = set()
    for line in task.text[1:]:
        low = line.strip().lower()
        if low.startswith("contract-delta:"):
            parsed = _parse_delta_line(line.split(":", 1)[1].strip())
            if parsed:
                deltas.append(parsed)
                if parsed["action"] == "change":
                    produces.update(parsed["sigs"])
                    produces_syms.update(parsed["names"])
        elif low.startswith(("giao tiếp:", "giao tiep:", "interface:")):  # i18n-allow
            _parse_giao_tiep(line.split(":", 1)[1], produces, produces_syms, csigs, csyms)
    for syms in task._tham_chieu_syms.values():
        csyms.update(s.split(".")[-1] for s in syms)
    return {
        "deltas": deltas,
        "produces": produces,
        "produces_syms": produces_syms,
        "consumes_sigs": csigs,
        "consumes_syms": csyms,
    }


def _ancestor_map(deps: Dict[str, Set[str]]) -> Dict[str, Set[str]]:
    anc: Dict[str, Set[str]] = {}
    for ma in deps:
        seen: Set[str] = set()
        stack = list(deps.get(ma, ()))
        while stack:
            cur = stack.pop()
            if cur not in seen:
                seen.add(cur)
                stack.extend(deps.get(cur, ()))
        anc[ma] = seen
    return anc


def _delta_terms(contracts: Dict[str, Any]) -> Tuple[Set[str], Set[str]]:
    names = {n for d in contracts["deltas"] for n in d["names"]}
    paths = {p for d in contracts["deltas"] for p in d["paths"]}
    return names, paths


def _check_parallel_deltas(
    t1: tdq_team.Task, c1: Dict[str, Any], w1: int,
    tasks: Sequence[tdq_team.Task], info: Dict[str, Dict[str, Any]], waves: Dict[str, int], errs: List[str]
) -> None:
    n1, p1 = _delta_terms(c1)
    prod1 = n1 | set(c1["produces_syms"])
    if not (prod1 or p1):
        return
    for t2 in tasks:
        if waves.get(t2.ma, 1) != w1:
            continue
        c2 = info[t2.ma]
        n2, p2 = _delta_terms(c2)
        delta_overlap = sorted((n1 & n2) | (p1 & p2))
        if delta_overlap:
            errs.append(f"Wave {w1}: parallel CONTRACT-DELTA conflict between {t1.ma} and {t2.ma} on {', '.join(delta_overlap)}")
        prod_overlap = sorted((prod1 & (n2 | set(c2["produces_syms"]))) - set(delta_overlap))
        if prod_overlap:
            errs.append(f"Wave {w1}: parallel Produces conflict between {t1.ma} and {t2.ma} on {', '.join(prod_overlap)}")


def _check_producer_consumer_pair(
    cons: tdq_team.Task, cc: Dict[str, Any], wc: int,
    prod_id: str, cp: Dict[str, Any], wp: int, anc: Set[str], errs: List[str]
) -> None:
    for d in cp["deltas"]:
        dead = sorted(d["names"] & cc["consumes_syms"]) if d["action"] == "remove" else []
        if dead and wc >= wp:
            errs.append(f"Wave {wc}: {cons.ma} uses {', '.join(dead)} removed by {prod_id} CONTRACT-DELTA")
    for sym in sorted(set(cp["produces"]) & cc["consumes_syms"]):
        if wc <= wp or prod_id not in anc:
            errs.append(f"Wave {wc}: {cons.ma} consumes `{sym}` produced by {prod_id} (wave {wp}) without upstream Cần: {prod_id}")  # i18n-allow
    for sym in sorted(set(cp["produces"]) & set(cc["consumes_sigs"])):
        p_arity, p_sig = cp["produces"][sym]
        c_arity, c_sig = cc["consumes_sigs"][sym]
        if p_arity != c_arity:
            errs.append(f"Signature mismatch for `{sym}`: {prod_id} produces `{p_sig}` while {cons.ma} consumes `{c_sig}`")


def _detect_dep_cycles(tasks: Sequence[tdq_team.Task], deps: Dict[str, Set[str]]) -> List[str]:
    """Detect Cần: dependency cycles via 3-color DFS (and self-loops) without mutating chia_dot."""  # i18n-allow
    errs: List[str] = []
    for t in tasks:
        for dong in t.text:
            if dong.strip().startswith(tdq_team.NHAN_CAN):
                part = dong.split(":", 1)[1] if ":" in dong else ""
                if t.ma in tdq_team._TASK_REF.findall(part):
                    errs.append(f"Dependency cycle detected in Cần: {t.ma} -> {t.ma}")  # i18n-allow
                    break
    color: Dict[str, int] = {}
    stack: List[str] = []
    seen_msgs: Set[str] = set()

    def _dfs(node: str) -> None:
        color[node] = 1
        stack.append(node)
        for nxt in sorted(deps.get(node, ())):
            st = color.get(nxt, 0)
            if st == 1:
                chain = stack[stack.index(nxt):] + [nxt]
                msg = f"Dependency cycle detected in Cần: {' -> '.join(chain)}"  # i18n-allow
                if msg not in seen_msgs:
                    seen_msgs.add(msg)
                    errs.append(msg)
            elif st == 0:
                _dfs(nxt)
        stack.pop()
        color[node] = 2

    for t in tasks:
        if color.get(t.ma, 0) == 0:
            _dfs(t.ma)
    return errs


def check_wave(plan_path: str, root_dir: Optional[str] = None) -> Tuple[int, List[str]]:
    """Verify DAG acyclicity, CONTRACT-DELTA, and producer/consumer symbol consistency across waves."""
    root = _resolve_root_dir(plan_path, None, root_dir)
    abs_plan = _resolve_path(plan_path, root)
    if not os.path.isfile(abs_plan):
        return 1, [f"Plan file not found: {plan_path}"]
    tasks = tdq_team.doc_plan(abs_plan)
    if not tasks:
        return 1, [f"Plan contains no tasks: {plan_path}"]
    deps = tdq_team.doc_phu_thuoc(tasks)
    cycle_errs = _detect_dep_cycles(tasks, deps)
    if cycle_errs:
        _log(f"check_wave -> tasks={len(tasks)} errors={len(cycle_errs)} (cycle)")
        return 1, cycle_errs
    team_cfg = tdq_config.resolve_team_config(root)
    tcas_mode = team_cfg.get("tcas_mode", "symbol")
    waves = tdq_team.chia_dot(
        tasks, {t.ma: ("giao", "") for t in tasks}, project_root=root, tcas_mode=tcas_mode
    )
    ancestors = _ancestor_map(deps)
    info = {t.ma: _parse_task_wave_contracts(t) for t in tasks}
    errs: List[str] = []
    for idx, t1 in enumerate(tasks):
        c1, w1 = info[t1.ma], waves.get(t1.ma, 1)
        _check_parallel_deltas(t1, c1, w1, tasks[idx + 1:], info, waves, errs)
        for prod_id, cp in info.items():
            if prod_id != t1.ma:
                _check_producer_consumer_pair(t1, c1, w1, prod_id, cp, waves.get(prod_id, 1), ancestors.get(t1.ma, set()), errs)
    _log(f"check_wave -> tasks={len(tasks)} errors={len(errs)}")
    return (0 if not errs else 1), errs


def _run_pair_for_check_all(abs_spec: str, abs_plan: str) -> List[str]:
    import doc_lint
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = doc_lint.pair(abs_spec, abs_plan)
    return [ln for ln in buf.getvalue().splitlines() if ln.strip()] if rc != 0 else []


def check_spec_2b_covers_plan_cham(spec_path: str, plan_path: str) -> List[str]:
    """Verify Spec §2b module boundaries cover all Plan Chạm:/Sinh ra: targets."""  # i18n-allow
    import tdq_verify
    return tdq_verify.check_spec_2b_covers_plan_cham(spec_path, plan_path)


def _push_unique_errs(dst: List[str], src: Sequence[str]) -> None:
    for msg in src:
        if msg not in dst:
            dst.append(msg)


def _path_at_least_sdd2(path: str) -> bool:
    ten = os.path.basename(path.replace("\\", "/"))
    return bool(re.match(r"^\d{4}-\d{2}-\d{2}-\d{4}", ten)) and ten[:15] >= SDD2_MOC


def _header_declares_investigate(lines: Sequence[str]) -> bool:
    return any(
        re.match(r"^#\s+(?:KHẢO\s+SÁT|INVESTIGATE)\b", ln.strip(), re.I)
        or re.match(r"^(?:Loại|Work\s+kind)\s*:\s*investigate\b", ln.strip(), re.I)
        for ln in lines[:15]
    )


def _header_declares_quick(lines: Sequence[str]) -> bool:
    return any(
        re.match(r"^#\s+QUICK\b", ln.strip(), re.I) or re.match(r"^Lane\s*:\s*quick\b", ln.strip(), re.I)
        for ln in lines[:15]
    )


def _read_state_field(root: str, key: str) -> str:
    sp = os.path.join(root, "docs", "tdq", "state.json")
    if not os.path.isfile(sp):
        return ""
    try:
        with open(sp, encoding="utf-8") as fh:
            val = json.load(fh).get(key)
        return val.strip().lower() if isinstance(val, str) else ""
    except (OSError, ValueError):
        return ""


def _spec_has_2b_section(spec_path: str) -> bool:
    try:
        with open(spec_path, encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return False
    fence: Optional[str] = None
    for line in lines:
        fence, toggled = tdq_team._update_fence(fence, line)
        if not toggled and fence is None and re.match(r"^##\s+2b(?:$|[.\s])", line.strip(), re.I):
            return True
    return False


def _extract_spec_2b_patterns(spec_lines: Sequence[str]) -> List[str]:
    import tdq_verify
    body: List[str] = []
    fence: Optional[str] = None
    in_2b = False
    for ln in spec_lines:
        fence, toggled = tdq_team._update_fence(fence, ln)
        if toggled or fence is not None:
            continue
        s = ln.strip()
        if s.startswith("## "):
            if re.match(r"^##\s+2b(?:$|[.\s])", s, re.I):
                in_2b = True
                continue
            if in_2b:
                break
        elif in_2b:
            body.append(ln)
    pats: List[str] = []
    for ln in body:
        s = ln.strip()
        if s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if len(cells) >= 2 and not cells[0].lstrip(":").startswith("--") and cells[0].lower() not in ("module", "mô-đun"):
                pats.extend(tdq_team._extract_paths(cells[1], allow_bare=True))
        elif s.startswith(("- ", "* ")):
            pats.extend(tdq_team._extract_paths(s[2:], allow_bare=True))
    return [exp for pat in pats for exp in tdq_verify._expand_brace_globs(pat, 256)]


def _run_r15_for_check_all(abs_plan: str) -> List[str]:
    import doc_lint
    if hasattr(doc_lint, "_plan_sau_moc") and not doc_lint._plan_sau_moc(abs_plan):
        return []
    return list(doc_lint.r15_loi(doc_lint.Doc(abs_plan), check_dir=False))


def _collect_plan_created_files(abs_plan: str, plan_lines: Sequence[str]) -> Set[str]:
    tasks = tdq_team.doc_plan(abs_plan)
    line_map = _map_task_lines(plan_lines)
    created: Set[str] = set()
    for t in tasks:
        tl = line_map.get(t.ma, [])
        created |= {_norm(f) for f in t.sinh_ra}
        created |= {_norm(f) for f in t.vung_file if _is_new_file_in_task(tl, f)}
    return created


def _dry_path_exists(root: str, created: Set[str], raw_tok: str) -> bool:
    base = raw_tok.strip().strip("'\"").split("::", 1)[0]
    norm = _norm(base)
    if not norm:
        return False
    full = _resolve_path(norm, root)
    if os.path.exists(full) or norm in created:
        return True
    pfx = norm if norm.endswith("/") else f"{norm}/"
    return any(c.startswith(pfx) for c in created)


def _dry_check_uv_run(words: List[str]) -> Optional[str]:
    i = 0
    while i < len(words) and "=" in words[i] and not words[i].startswith("-"):
        i += 1
    if i < len(words) and words[i] == "env":
        i += 1
        while i < len(words) and "=" in words[i] and not words[i].startswith("-"):
            i += 1
    if not (i + 1 < len(words) and words[i] == "uv" and words[i + 1] == "run"):
        return None
    i += 2
    while i < len(words) and words[i].startswith("-"):
        if words[i] in ("--with", "--python", "-p", "--directory"):
            if i + 1 >= len(words) or not words[i + 1].strip():
                return f"uv run flag {words[i]} missing value"
            i += 2
        else:
            i += 1
    return "uv run has no target command" if i >= len(words) else None


def _dry_check_tdq_meta_gate(args: List[str], root: str, created: Set[str]) -> Optional[str]:
    has_sel, saw_files, files, i = False, False, [], 0
    while i < len(args):
        a = args[i]
        if a in ("--all", "--changed", "--staged", "-h", "--help"):
            has_sel = True
        elif a == "--files":
            saw_files, j = True, i + 1
            while j < len(args) and not args[j].startswith("-"):
                files.append(args[j])
                j += 1
            i = j
            continue
        elif a.startswith("--files="):
            saw_files = True
            files.extend(p.strip() for p in a.split("=", 1)[1].split(",") if p.strip())
        i += 1
    if saw_files and not files:
        return "tdq_meta_gate.py --files requires >= 1 non-empty file path"
    if not has_sel and not files:
        return "tdq_meta_gate.py requires --files <non-empty>, --changed, --staged, or --all"
    for f in files:
        if not _dry_path_exists(root, created, f):
            return f"tdq_meta_gate.py target not found on disk or Sinh ra: {f}"
    return None


def _dry_check_i18n(args: List[str], root: str, created: Set[str]) -> Optional[str]:
    paths, i = [], 0
    while i < len(args):
        a = args[i]
        if a == "--kind":
            if i + 1 >= len(args):
                return "i18n_check.py --kind missing value"
            i += 2
            continue
        if not a.startswith("-"):
            paths.append(a)
        i += 1
    if not paths:
        return "i18n_check.py requires >= 1 positional <path> argument"
    for p in paths:
        if not _dry_path_exists(root, created, p):
            return f"i18n_check.py path not found on disk or Sinh ra: {p}"
    return None


def _dry_check_pytest_args(args: List[str], root: str, created: Set[str]) -> Optional[str]:
    skip_vals = {"-k", "-m", "-o", "-c", "--rootdir", "--junitxml", "--tb", "--maxfail", "--confcutdir", "-W"}
    i = 0
    while i < len(args):
        a = args[i]
        if a in skip_vals:
            i += 2
            continue
        if not a.startswith("-"):
            base = a.split("::", 1)[0]
            if (base.endswith(".py") or "/" in base) and not _dry_path_exists(root, created, a):
                return f"pytest target path not found on disk or Sinh ra: {a}"
        i += 1
    return None


def _dry_check_python_target(rest: List[str], root: str, created: Set[str], tdq_verify_mod: Any) -> Optional[str]:
    tail, err = tdq_verify_mod.strip_python_interp_flags(rest)
    if err:
        return err
    if not tail:
        return "python invocation has no script, -m, or -c target"
    first = tail[0]
    if first == "-c":
        return None if len(tail) > 1 and tail[1].strip() else "python -c missing inline code"
    if first == "-m":
        if len(tail) < 2:
            return "python -m missing module name"
        return _dry_check_pytest_args(tail[2:], root, created) if tail[1] == "pytest" else None
    if not _dry_path_exists(root, created, first):
        return f"python script not found on disk or Sinh ra: {first}"
    base = _norm(first).rsplit("/", 1)[-1]
    if base == "tdq_meta_gate.py":
        return _dry_check_tdq_meta_gate(tail[1:], root, created)
    if base == "i18n_check.py":
        return _dry_check_i18n(tail[1:], root, created)
    return None


def _dry_check_cargo_or_script(pname: str, rest: List[str], root: str, created: Set[str]) -> Optional[str]:
    if pname == "cargo":
        if not rest:
            return "cargo missing subcommand"
        if rest[0].startswith("-"):
            return f"cargo unexpected flag before subcommand: {rest[0]}"
        for idx, tok in enumerate(rest):
            mf = rest[idx + 1] if tok == "--manifest-path" and idx + 1 < len(rest) else (tok.split("=", 1)[1] if tok.startswith("--manifest-path=") else None)
            if mf is not None and not _dry_path_exists(root, created, mf):
                return f"cargo manifest not found: {mf}"
        return None
    if pname in ("sh", "bash", "zsh", "node") and rest and not rest[0].startswith("-"):
        if not _dry_path_exists(root, created, rest[0]):
            return f"{pname} script not found on disk or Sinh ra: {rest[0]}"
    return None


def _dry_check_subcommand(sub: str, root: str, created: Set[str], tdq_verify_mod: Any) -> Optional[str]:
    words = tdq_verify_mod.split_shell_words(sub)
    uv_err = _dry_check_uv_run(words)
    if uv_err:
        return uv_err
    toks = tdq_verify_mod.strip_env_and_uv_prefix(words)
    if not toks:
        return "empty subcommand"
    pname = toks[0].replace("\\", "/").rsplit("/", 1)[-1].lower()
    rest = toks[1:]
    if pname == "py":
        return _dry_check_python_target(rest[1:] if rest[:1] == ["-3"] else rest, root, created, tdq_verify_mod)
    if pname == "python" or pname.startswith("python3") or pname == "python.exe":
        return _dry_check_python_target(rest, root, created, tdq_verify_mod)
    if pname in ("pytest", "py.test"):
        return _dry_check_pytest_args(rest, root, created)
    return _dry_check_cargo_or_script(pname, rest, root, created)


_COLD_SMOKE_RE = re.compile(r"(?:cold[-_ ]?spawn|cold[-_ ]?start|no[-_ ]?cache|uncached|\bsmoke\b|tdq_lsp|tdq_graphify|lsp check|khởi chạy|không cache)", re.I)  # i18n-allow
_SLA_LT_RE = re.compile(r"(?:<=|<)\s*(\d+(?:[.,]\d+)?)\s*(ms|s|sec|seconds?|giây)\b", re.I)  # i18n-allow


def _row_violates_r14_cold_smoke(line: str) -> bool:
    if not _COLD_SMOKE_RE.search(line):
        return False
    for m in _SLA_LT_RE.finditer(line):
        val = float(m.group(1).replace(",", "."))
        ms = val if m.group(2).lower() == "ms" else val * 1000.0
        if val > 0 and ms < 500.0:
            return True
    return False


def _check_r14_cold_smoke_floor(abs_spec: Optional[str], plan_lines: Sequence[str], errs: List[str]) -> None:
    if abs_spec and os.path.isfile(abs_spec):
        with open(abs_spec, encoding="utf-8") as fh:
            in_6, fence = False, None
            for idx, ln in enumerate(fh.read().splitlines(), 1):
                fence, toggled = tdq_team._update_fence(fence, ln)
                if toggled or fence is not None:
                    continue
                t = ln.strip()
                if t.startswith("## "):
                    in_6 = t[3:].lstrip().startswith("6")
                elif in_6 and t.startswith("|") and _row_violates_r14_cold_smoke(t):
                    errs.append(f"{abs_spec} L{idx}: [R14] cold-smoke SLA (< 0.5s / < 500ms) violates Python/CLI floor.")
    for idx, ln in enumerate(plan_lines, 1):
        t = ln.strip()
        if t.startswith("- [") and " Q" in t and _row_violates_r14_cold_smoke(t):
            errs.append(f"L{idx}: [R14] plan Q-check cold-smoke SLA (< 0.5s / < 500ms) violates Python/CLI floor.")


def _check_plan_dry_commands(raw: str, abs_plan: str, plan_lines: Sequence[str], abs_spec: Optional[str], root: str, errs: List[str], tdq_verify_mod: Any) -> None:
    created = _collect_plan_created_files(abs_plan, plan_lines)
    for lbl, cmd in tdq_verify_mod.extract_plan_dry_check_entries(raw):
        for sub in tdq_verify_mod.split_safe_and_subcommands(cmd):
            msg = _dry_check_subcommand(sub, root, created, tdq_verify_mod)
            if msg:
                errs.append(f"[{lbl}] dry-check `{sub}` failed: {msg}")
    _check_r14_cold_smoke_floor(abs_spec, plan_lines, errs)


def check_all(
    plan_path: str, root_dir: Optional[str] = None, spec_path: Optional[str] = None
) -> Tuple[int, List[str]]:
    """Run --verify-plan, --check-wave, lint --pair, and all approve-plan gates in one pass."""
    import tdq_verify
    root = _resolve_root_dir(plan_path, spec_path, root_dir)
    abs_plan = _resolve_path(plan_path, root)
    if not os.path.isfile(abs_plan):
        return 1, [f"Plan file not found: {plan_path}"]
    with open(abs_plan, encoding="utf-8") as fh:
        raw = fh.read()
    plan_lines = raw.splitlines()
    v_rc, v_errs = verify_plan(plan_path, root_dir=root_dir, spec_path=spec_path)
    w_rc, w_errs = check_wave(plan_path, root_dir=root_dir)
    errs: List[str] = []
    _push_unique_errs(errs, v_errs)
    _push_unique_errs(errs, w_errs)
    _ops_keys, _ops_sha, ops_errs = parse_protected_ops_section(raw)
    _push_unique_errs(errs, ops_errs)
    _push_unique_errs(errs, _run_r15_for_check_all(abs_plan))
    is_inv = _header_declares_investigate(plan_lines) or _read_state_field(root, "work_kind") == "investigate"
    is_quick = _header_declares_quick(plan_lines) or _read_state_field(root, "lane") == "quick"
    plan_spec_link = _extract_plan_spec_link(plan_lines)
    if plan_spec_link and not _resolve_plan_spec_link_path(plan_spec_link, abs_plan, root):
        _push_unique_errs(errs, [f"Plan Spec: link target not found: {plan_spec_link}"])
    abs_spec = _resolve_plan_spec_path(plan_lines, abs_plan, root, spec_path)
    is_sdd2 = _path_at_least_sdd2(abs_plan) or bool(abs_spec and _path_at_least_sdd2(abs_spec))
    if is_sdd2 and not is_quick and not plan_spec_link:
        _push_unique_errs(errs, [f"Plan {plan_path} (>= SDD2_MOC) is missing a `Spec:` link in its header."])
    if not abs_spec:
        _push_unique_errs(errs, ["--check-all requires --from-spec <spec> (or a Spec: link in plan) for lint --pair."])
    elif not os.path.isfile(abs_spec):
        _push_unique_errs(errs, [f"Spec file not found: {spec_path or abs_spec}"])
    else:
        _push_unique_errs(errs, _run_pair_for_check_all(abs_spec, abs_plan))
        if not is_inv and (is_sdd2 or _spec_has_2b_section(abs_spec)):
            _push_unique_errs(errs, check_spec_2b_covers_plan_cham(abs_spec, abs_plan))
    if is_sdd2 and not is_inv and not is_quick and not tdq_verify.extract_plan_ledger_spec(raw)["entries"]:
        _push_unique_errs(
            errs,
            [f"Plan {plan_path} (>= SDD2_MOC) has 0 verification entries (`Req: M<k>` + `Test:` or DoD `Q<n>`)."],
        )
    if is_sdd2 and not is_inv:
        dry_errs: List[str] = []
        _check_plan_dry_commands(raw, abs_plan, plan_lines, abs_spec, root, dry_errs, tdq_verify)
        _push_unique_errs(errs, dry_errs)
    _log(f"check_all -> errors={len(errs)}")
    return (0 if not errs and v_rc == 0 and w_rc == 0 else 1), errs


# ------------------------------------------------------------------ CLI

def _flatten_list_args(groups: Optional[Sequence[Sequence[str]]]) -> List[str]:
    out: List[str] = []
    for grp in groups or ():
        for item in grp:
            for part in item.split(","):
                clean = part.strip()
                if clean and clean not in out:
                    out.append(clean)
    return out


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tdq_plan_scaffold.py",
        description="Static AST/spec scaffolder, card emitter, plan verifier, and wave checker.",
    )
    parser.add_argument("plan_pos", nargs="?", default=None, help="optional path to plan markdown")
    parser.add_argument("--plan", default=None, help="path to plan markdown")
    parser.add_argument("--files", action="append", nargs="+", help="target source files")
    parser.add_argument("--refs", action="append", nargs="+", help="reference source files")
    parser.add_argument("--from-spec", default=None, help="path to approved spec markdown (§3c)")
    parser.add_argument("--root", "--root-dir", dest="root_dir", default=None, help="project root dir")
    parser.add_argument("--emit-cards", nargs="?", const="__FLAG__", default=None, help="emit Per-Task Mini-Spec cards")
    parser.add_argument("--emit-pbt", action="store_true", help="emit property-based test scaffolding stubs")
    parser.add_argument("--verify-plan", nargs="?", const="__FLAG__", default=None, help="verify symbols and asserts in plan")
    parser.add_argument("--check-wave", nargs="?", const="__FLAG__", default=None, help="verify CONTRACT-DELTA across waves")
    parser.add_argument("--check-all", nargs="?", const="__FLAG__", default=None, help="run --verify-plan, --check-wave, and lint --pair")
    parser.add_argument("--summary", action="store_true", help="emit compact symbol/signature summary")
    parser.add_argument("--allow-empty-3c", action="store_true", help="allow empty §3c with soft warning")
    return parser


def _pick_plan(flag_val: Optional[str], args: argparse.Namespace) -> Optional[str]:
    return flag_val if (flag_val and flag_val != "__FLAG__") else (args.plan or args.plan_pos)


def _run_check_cmd(mode: str, plan: Optional[str], args: argparse.Namespace) -> int:
    if not plan:
        _err(f"Usage error: --{mode} requires a plan file path.")
        return 2
    if mode == "check-all":
        rc, errs = check_all(plan, root_dir=args.root_dir, spec_path=args.from_spec)
        ok_msg = f"OK: check-all passed for `{plan}`."
    elif mode == "verify-plan":
        rc, errs = verify_plan(plan, root_dir=args.root_dir, spec_path=args.from_spec)
        ok_msg = f"OK: verified `{plan}` with 0 errors."
    else:
        rc, errs = check_wave(plan, root_dir=args.root_dir)
        ok_msg = f"OK: wave check passed for `{plan}`."
    for msg in errs:
        _err(msg)
    if rc == 0:
        print(ok_msg)
    return rc


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entrypoint."""
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    import tdq_rust_cli
    rust_rc = tdq_rust_cli.try_forward_to_rust_cli("plan", raw_argv)
    if rust_rc is not None:
        return rust_rc
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    files, refs = _flatten_list_args(args.files), _flatten_list_args(args.refs)
    try:
        if args.check_all is not None:
            return _run_check_cmd("check-all", _pick_plan(args.check_all, args), args)
        if args.verify_plan is not None:
            return _run_check_cmd("verify-plan", _pick_plan(args.verify_plan, args), args)
        if args.check_wave is not None:
            return _run_check_cmd("check-wave", _pick_plan(args.check_wave, args), args)
        if args.emit_cards is not None:
            plan = _pick_plan(args.emit_cards, args)
            out = emit_cards(
                plan, refs=refs, spec_path=args.from_spec, files=files,
                root_dir=args.root_dir, summary=args.summary,
                allow_empty_3c=args.allow_empty_3c, emit_pbt=args.emit_pbt,
            )
            print(out, end="")
            return 0
        if args.emit_pbt:
            plan = args.plan or args.plan_pos
            out = emit_pbt_only(
                plan, spec_path=args.from_spec, files=files,
                root_dir=args.root_dir, summary=args.summary,
            )
            print(out, end="")
            return 0
        if files or refs:
            root = _resolve_root_dir(args.plan or args.plan_pos, args.from_spec, args.root_dir)
            out = _format_file_anchors(
                files, refs, args.from_spec, root, summary=args.summary, allow_empty_3c=args.allow_empty_3c
            )
            print(out, end="")
            return 0
        parser.print_usage(sys.stderr)
        return 2
    except (ScaffoldError, FileNotFoundError) as exc:
        _err(f"Error: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
