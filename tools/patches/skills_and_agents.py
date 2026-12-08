"""Transform the 5 AGY-Native skills, 4 clean subagents (strictly read-only reviewer), and relock token budgets."""
import os
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Tuple

from .common_utils import read_utf8, write_utf8


# Compact M01-M20 terminology replacements preserving token caps (notably qc.md <= 3500 tokens).
M01_M20_REPLACEMENTS: Tuple[Tuple[str, str], ...] = (
    ("~/.claude/CLAUDE.md", "rules/AGENTS.md"),
    ("${CLAUDE_PLUGIN_ROOT}", "${PLUGIN_ROOT}"),
    ("$CLAUDE_PLUGIN_ROOT", "${PLUGIN_ROOT}"),
    ("CLAUDE.md", "AGENTS.md"),
    ("EnterPlanMode", "enter_plan_mode"),
    ("ExitPlanMode", "exit_plan_mode"),
    ("AskUserQuestion", "ask_question"),
    ("mcp__lsp__", "mcp_tdq-workflow-agy_lsp_"),
    ("mcp__plugin_tdq-workflow_lsp__", "mcp_tdq-workflow-agy_lsp_"),
    ("mcp__chrome-devtools__", "mcp_tdq-workflow-agy_chrome-devtools_"),
    ("mcp__tavily-primary__", "mcp_tdq-workflow-agy_tavily-primary_"),
)

_EXPLORER_TOOLS: List[str] = [
    "read_file",
    "write_file",
    "run_command",
    "manage_task",
    "search_web",
    "send_message",
]
_WRITER_TOOLS: List[str] = [
    "read_file",
    "edit_file",
    "write_file",
    "run_command",
    "manage_task",
    "search_web",
    "send_message",
]
_REVIEWER_TOOLS: List[str] = [
    "read_file",
    "search_web",
    "send_message",
]
_STRICT_READONLY_AGENTS = frozenset({
    "tdq-reviewer.md",
})

# Strictly verified AGY-Native v2 subagent specs (4 clean agents; tdq-reviewer strictly read-only).
AGENT_FRONTMATTERS: Dict[str, Dict[str, object]] = {
    "tdq-explorer.md": {
        "name": "tdq-explorer",
        "description": "3-tier explorer, read-only web researcher, and RCA agent returning <= 1,500-char digests and scoped shards.",
        "tools": _EXPLORER_TOOLS,
        "model": "flash",
    },
    "tdq-implementer.md": {
        "name": "tdq-implementer",
        "description": "Implements an assigned plan task with red-green tests, clean code invariants, and Workspace branch isolation.",
        "tools": _WRITER_TOOLS,
        "model": "inherit",
    },
    "tdq-qc-tester.md": {
        "name": "tdq-qc-tester",
        "description": "Independently verifies an implemented plan against its Definition of Done and writes evidence to docs/tdq/qc/.",
        "tools": _WRITER_TOOLS,
        "model": "inherit",
    },
    "tdq-reviewer.md": {
        "name": "tdq-reviewer",
        "description": "Read-only adversarial reviewer auditing specs (R19), plans, diffs, RCA, reports, and security risks.",
        "tools": _REVIEWER_TOOLS,
        "model": "inherit",
    },
}


def _rewrite_skill_text(text: str) -> str:
    """Apply M01-M20 replacements carefully without inflating qc.md above 3,500 tokens."""
    out = text
    for old, new in M01_M20_REPLACEMENTS:
        out = out.replace(old, new)
    tool_subs = (
        ("`Bash`", "`run_command`"),
        ("`Read`", "`read_file`"),
        ("`Edit`", "`edit_file`"),
        ("`Write`", "`write_file`"),
        ("`Grep`", "`grep_search`"),
        ("`Glob`", "`find_by_name`"),
        ("`Task`", "`invoke_subagent`"),
    )
    for old, new in tool_subs:
        out = out.replace(old, new)
    return out


def transform_skills(plugin_root: Path) -> int:
    """Transform all markdown files across the 5 AGY-Native skills cleanly."""
    skills_dir = plugin_root / "skills"
    changed = 0
    for md in sorted(skills_dir.rglob("*.md")):
        raw = read_utf8(md)
        updated = _rewrite_skill_text(raw)
        if updated != raw:
            write_utf8(md, updated)
            changed += 1
    return changed


def _format_agent_frontmatter(meta: Dict[str, object]) -> str:
    """Render Antigravity YAML frontmatter block for one v2 subagent."""
    tools_yaml = ", ".join(meta["tools"])  # type: ignore[arg-type]
    return (
        "---\n"
        f"name: {meta['name']}\n"
        f"description: {meta['description']}\n"
        f"tools: [{tools_yaml}]\n"
        f"model: {meta['model']}\n"
        "mainAgent: false\n"
        "subagent: true\n"
        "---\n\n"
    )


def _strip_frontmatter(raw: str) -> str:
    """Return markdown body without leading YAML frontmatter."""
    if raw.startswith("---\n"):
        end = raw.find("\n---\n", 4)
        if end > 0:
            return raw[end + 5:]
    return raw


def transform_agents(plugin_root: Path) -> int:
    """Rewrite all 4 AGY-Native agents/tdq-*.md with valid frontmatter and read-only reviewer."""
    agents_dir = plugin_root / "agents"
    converted = 0
    for md in sorted(agents_dir.glob("tdq-*.md")):
        meta = AGENT_FRONTMATTERS.get(md.name)
        if not meta:
            continue
        body = _rewrite_skill_text(_strip_frontmatter(read_utf8(md))).lstrip()
        if md.name in _STRICT_READONLY_AGENTS and "NO edit_file|write_file|run_command" not in body:
            body += (
                "\n> **Host Enforcement:** Strictly read-only (`NO edit_file|write_file|run_command`).\n"
            )
        write_utf8(md, _format_agent_frontmatter(meta) + body)
        converted += 1
    return converted


def relock_token_budget(plugin_root: Path) -> int:
    """Run token_budget.py against plugin_root so docs/tdq/token-budget.json is exact."""
    tb_script = plugin_root / "scripts" / "token_budget.py"
    env = dict(os.environ)
    up_venv = Path(r"C:\Users\admin\Documents\Projects\ForAgentCode\TDQ-Workflow\.venv-tokens\Scripts\python.exe")
    if up_venv.is_file() and "TDQ_TOKENS_VENV" not in env:
        env["TDQ_TOKENS_VENV"] = str(up_venv)
    kw = {"capture_output": True, "text": True, "encoding": "utf-8", "timeout": 60, "env": env}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    res = subprocess.run([sys.executable, "-X", "utf8", str(tb_script), "--goc", str(plugin_root)], **kw)
    if res.returncode != 0:
        raise RuntimeError(f"token_budget.py failed ({res.returncode}): {res.stderr or res.stdout}")
    check = subprocess.run([sys.executable, "-X", "utf8", str(tb_script), "--kiem", "--goc", str(plugin_root)], **kw)
    if check.returncode != 0:
        raise RuntimeError(f"token_budget --kiem failed:\n{check.stdout}\n{check.stderr}")
    return 0
