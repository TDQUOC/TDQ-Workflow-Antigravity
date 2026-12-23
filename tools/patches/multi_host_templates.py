"""Host-specific manifest, hook, MCP, skill, instruction, and agent templates for Claude & Codex."""

from __future__ import annotations

import json
import re
from typing import Mapping

PLUGIN_REPO_URL = "https://github.com/TDQUOC/TDQ-Workflow-Antigravity"

_CLAUDE_STR_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ("${PLUGIN_ROOT}", "${CLAUDE_PLUGIN_ROOT}"),
    ("${PLUGIN_DATA}", "${CLAUDE_PLUGIN_DATA}"),
    ("rules/AGENTS.md", "CLAUDE.md"),
    ("mcp_tdq-workflow-agy_lsp_", "mcp__plugin_tdq-workflow_lsp__"),
    ("mcp_tdq-workflow-agy_chrome-devtools_", "mcp__plugin_tdq-workflow_chrome-devtools__"),
    ("mcp_tdq-workflow-agy_tavily-primary_", "mcp__plugin_tdq-workflow_tavily-primary__"),
)

_CLAUDE_WORD_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ("read_file", "Read"),
    ("edit_file", "Edit"),
    ("write_file", "Write"),
    ("run_command", "Bash"),
    ("search_web", "WebSearch"),
    ("invoke_subagent", "Agent"),
    ("enter_plan_mode", "EnterPlanMode"),
    ("exit_plan_mode", "ExitPlanMode"),
    ("ask_question", "blocking UI prompt widgets"),
)

_CODEX_STR_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ("rules/AGENTS.md", "AGENTS.md"),
    ("mcp_tdq-workflow-agy_lsp_", "mcp__lsp__"),
    ("mcp_tdq-workflow-agy_chrome-devtools_", "mcp__chrome-devtools__"),
    ("mcp_tdq-workflow-agy_tavily-primary_", "mcp__tavily-primary__"),
)

_CODEX_WORD_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ("read_file", "shell"),
    ("edit_file", "apply_patch"),
    ("write_file", "apply_patch"),
    ("run_command", "shell"),
    ("invoke_subagent", "spawn_agent"),
)

_CLAUDE_AGENT_PROFILES: dict[str, dict[str, str]] = {
    "tdq-reviewer.md": {
        "tools": "Read, Grep, Glob, WebSearch, WebFetch",
        "disallowedTools": "Edit, Write, MultiEdit, Bash, NotebookEdit",
        "permissionMode": "plan",
        "model": "inherit",
    },
    "tdq-explorer.md": {
        "tools": "Read, Grep, Glob, Bash, Write, WebSearch, WebFetch",
        "model": "haiku",
    },
    "tdq-implementer.md": {
        "tools": "Read, Edit, Write, MultiEdit, Grep, Glob, Bash, WebSearch, WebFetch",
        "model": "inherit",
    },
    "tdq-qc-tester.md": {
        "tools": "Read, Edit, Write, MultiEdit, Grep, Glob, Bash, WebSearch, WebFetch",
        "model": "inherit",
    },
}


def _dump_json(payload: object) -> str:
    """Serialize payload to deterministic UTF-8 JSON with trailing LF."""
    return json.dumps(payload, indent=2, ensure_ascii=False).replace("\r\n", "\n") + "\n"


def _apply_replacements(
    text: str,
    str_pairs: tuple[tuple[str, str], ...],
    word_pairs: tuple[tuple[str, str], ...],
) -> str:
    """Apply exact string then word-boundary replacements without corrupting identifiers."""
    out = text.replace("\r\n", "\n")
    for src, dst in str_pairs:
        out = out.replace(src, dst)
    for src, dst in word_pairs:
        out = re.sub(rf"(?<![\w-]){re.escape(src)}(?![\w-])", dst, out)
    return out


def adapt_skill_markdown(src_text: str, host: str) -> str:
    """Adapt root AGY SKILL.md tool references for `claude` or `codex` without touching references/."""
    normalized = src_text.replace("\r\n", "\n")
    if host == "claude":
        return _apply_replacements(normalized, _CLAUDE_STR_REPLACEMENTS, _CLAUDE_WORD_REPLACEMENTS)
    if host == "codex":
        return _apply_replacements(normalized, _CODEX_STR_REPLACEMENTS, _CODEX_WORD_REPLACEMENTS)
    return normalized


def parse_frontmatter_and_body(md_text: str) -> tuple[dict[str, str], str]:
    """Extract simple YAML frontmatter key/value pairs and markdown body."""
    normalized = md_text.replace("\r\n", "\n")
    if not normalized.startswith("---\n"):
        return {}, normalized
    end = normalized.find("\n---\n", 4)
    if end == -1:
        return {}, normalized
    meta: dict[str, str] = {}
    for line in normalized[4:end].splitlines():
        if ":" not in line or line.startswith((" ", "\t")):
            continue
        key, val = line.split(":", 1)
        meta[key.strip()] = val.strip().strip('"').strip("'")
    body = normalized[end + 5 :].lstrip("\n")
    return meta, body


def render_claude_agent_markdown(src_text: str, agent_filename: str) -> str:
    """Render Claude Code subagent markdown with strict tool allowlists/denylists."""
    meta, body = parse_frontmatter_and_body(src_text)
    name = meta.get("name") or agent_filename.removesuffix(".md")
    desc = meta.get("description") or f"TDQ workflow subagent {name}."
    profile = _CLAUDE_AGENT_PROFILES.get(agent_filename, _CLAUDE_AGENT_PROFILES["tdq-implementer.md"])
    fm_lines = [
        "---",
        f"name: {name}",
        f"description: {json.dumps(desc, ensure_ascii=False)}",
        f"tools: {profile['tools']}",
    ]
    if "disallowedTools" in profile:
        fm_lines.append(f"disallowedTools: {profile['disallowedTools']}")
    if "permissionMode" in profile:
        fm_lines.append(f"permissionMode: {profile['permissionMode']}")
    fm_lines.extend([f"model: {profile['model']}", "---", ""])
    adapted_body = adapt_skill_markdown(body, "claude").rstrip() + "\n"
    return "\n".join(fm_lines) + adapted_body


def _toml_multiline(text: str) -> str:
    """Encode multiline instruction text safely inside TOML triple-quoted string."""
    escaped = text.replace("\\", "\\\\").replace('"""', '""\\"')
    return f'"""\n{escaped.rstrip()}\n"""'


def render_codex_agent_toml(src_text: str, agent_filename: str) -> str:
    """Render Codex subagent `.toml` definition with read-only sandbox for reviewer."""
    meta, body = parse_frontmatter_and_body(src_text)
    stem = agent_filename.removesuffix(".md")
    name = meta.get("name") or stem
    desc = meta.get("description") or f"TDQ workflow subagent {name}."
    sandbox_mode = "read-only" if stem == "tdq-reviewer" else "workspace-write"
    adapted_body = adapt_skill_markdown(body, "codex")
    lines = [
        f"name = {json.dumps(name, ensure_ascii=False)}",
        f"description = {json.dumps(desc, ensure_ascii=False)}",
        f'sandbox_mode = "{sandbox_mode}"',
        f"developer_instructions = {_toml_multiline(adapted_body)}",
        "",
    ]
    return "\n".join(lines)


def build_claude_plugin_json(version: str) -> str:
    """Generate `.claude-plugin/plugin.json` matching Claude Code CLI strict validation."""
    payload = {
        "name": "tdq-workflow",
        "version": version,
        "description": (
            "TDQ Workflow engineering harness for Claude Code: 2-axis router, SDD 2.0, "
            "O(1) Rust safety hooks, 3-tier LSP/Grep/Graphify search, RTK, Caveman, CCR, and Archify."
        ),
        "author": {"name": "TDQ"},
        "repository": PLUGIN_REPO_URL,
        "license": "MIT",
        "keywords": ["tdq-workflow", "claude-code", "spec-driven", "sdd", "lsp", "qc", "hooks"],
    }
    return _dump_json(payload)


def _hook_command_entry(command: str, timeout: int) -> dict[str, object]:
    """Return standard hook execution object."""
    return {"type": "command", "command": command, "timeout": timeout}


def build_claude_hooks_json() -> str:
    """Generate `claude-plugin/hooks/hooks.json` invoking `tdq_hook_exec.mjs --host claude`."""
    runner = 'node "${CLAUDE_PLUGIN_ROOT}/scripts/tdq_hook_exec.mjs" --host claude --event'
    payload = {
        "description": "TDQ Workflow O(1) Rust dispatch hooks for Claude Code",
        "hooks": {
            "SessionStart": [
                {"hooks": [_hook_command_entry(f"{runner} SessionStart --silent-on-idle", 10)]}
            ],
            "PreToolUse": [
                {
                    "matcher": "Edit|Write|MultiEdit|NotebookEdit|AskUserQuestion|EnterPlanMode|ExitPlanMode|Agent",
                    "hooks": [_hook_command_entry(f"{runner} PreToolUse --profile guided --edit-guard", 10)],
                },
                {
                    "matcher": "Bash|PowerShell",
                    "hooks": [_hook_command_entry(f"{runner} PreToolUse --profile guided --shell-guard", 10)],
                },
                {
                    "matcher": "mcp__.*",
                    "hooks": [_hook_command_entry(f"{runner} PreToolUse --profile guided --mcp-guard", 10)],
                },
            ],
            "Stop": [
                {"hooks": [_hook_command_entry(f"{runner} Stop --deep-only", 15)]}
            ],
        },
    }
    return _dump_json(payload)


def _build_mcp_servers(root_var: str, data_var: str) -> dict[str, object]:
    """Build portable MCP server entries parameterized by host env var names."""
    launcher = f"${{{root_var}}}/scripts/tdq_mcp_launcher.mjs"
    return {
        "mcpServers": {
            "lsp": {"command": "node", "args": [launcher, "lsp"]},
            "chrome-devtools": {
                "command": "node",
                "args": [
                    launcher,
                    "npx",
                    "-y",
                    "chrome-devtools-mcp@latest",
                    f"--userDataDir=${{{data_var}}}/chrome-devtools-profile",
                ],
            },
            "tavily-primary": {
                "command": "node",
                "args": [launcher, "npx", "-y", "tavily-mcp@latest"],
            },
        }
    }


def build_claude_mcp_json() -> str:
    """Generate `claude-plugin/.mcp.json` using Claude plugin environment variables."""
    return _dump_json(_build_mcp_servers("CLAUDE_PLUGIN_ROOT", "CLAUDE_PLUGIN_DATA"))


def build_claude_readme(version: str, skills: list[str], agents: list[str]) -> str:
    """Generate `claude-plugin/README.md` with install command and concise host rules."""
    return (
        f"# TDQ Workflow (`tdq-workflow`) — Claude Code Plugin (`v{version}`)\n\n"
        "Spec-driven multi-agent engineering workflow packaged for Claude Code.\n\n"
        "Install: `/plugin install tdq-workflow --marketplace TDQUOC/TDQ-Workflow-Antigravity`\n\n"
        "- **Hooks:** `hooks/hooks.json` via cross-OS Node wrapper `scripts/tdq_hook_exec.mjs --host claude` (or `~/.claude/settings.json` via `tdq-setup --host claude --apply-manifest`).\n"
        "- **MCP:** `.mcp.json` (`lsp`, `chrome-devtools`, `tavily-primary`) via `scripts/tdq_mcp_launcher.mjs`.\n"
        f"- **Skills ({len(skills)}):** {', '.join(skills)}.\n"
        f"- **Subagents ({len(agents)}):** {', '.join(agents)} (`tdq-reviewer` locked `plan` mode & `disallowedTools`).\n\n"
        "## Host Invariants\n"
        "- **Lanes:** `L0` fast path (`<= 2` files / `<= 30` LOC); `L1` Express; `L2-L3` Deep (`analyze -> spec -> plan -> implement -> qc -> report`).\n"
        "- **Safety:** Never mutate `docs/tdq/state.json` directly (use `tdq state`); run `analyze` and gates as plain Markdown tables & STOP.\n"
        "- **Code & Search:** `<= 50` LOC/fn, `TDQ_LOG=0` quiet stderr, red->green tests, LSP -> Grep -> Graphify.\n"
    )


def build_codex_plugin_json(version: str) -> str:
    """Generate `codex-plugin/.codex-plugin/plugin.json` matching RawPluginManifest (NO agents key)."""
    payload = {
        "name": "tdq-workflow",
        "version": version,
        "description": (
            "TDQ Workflow engineering harness for OpenAI Codex CLI: 2-axis router, SDD 2.0, "
            "O(1) Rust hooks (`apply_patch` & `shell`), LSP/Grep/Graphify, RTK, Caveman, and Archify."
        ),
        "author": {"name": "TDQ"},
        "repository": PLUGIN_REPO_URL,
        "license": "MIT",
        "keywords": ["tdq-workflow", "codex", "spec-driven", "sdd", "lsp", "qc", "hooks"],
        "skills": "./skills/",
        "hooks": "./hooks.json",
        "mcpServers": "./.mcp.json",
    }
    return _dump_json(payload)


def build_codex_hooks_json() -> str:
    """Generate `codex-plugin/hooks.json` invoking `tdq_hook_exec.mjs --host codex`."""
    runner = 'node "${PLUGIN_ROOT}/scripts/tdq_hook_exec.mjs" --host codex --event'
    payload = {
        "hooks": {
            "SessionStart": [
                {"hooks": [_hook_command_entry(f"{runner} SessionStart --silent-on-idle", 10)]}
            ],
            "PreToolUse": [
                {
                    "matcher": "apply_patch|edit_file|write_file|Edit|Write",
                    "hooks": [_hook_command_entry(f"{runner} PreToolUse --profile guided --edit-guard", 10)],
                },
                {
                    "matcher": "shell|Bash|exec_command|run_command",
                    "hooks": [_hook_command_entry(f"{runner} PreToolUse --profile guided --shell-guard", 10)],
                },
                {
                    "matcher": "mcp__.*",
                    "hooks": [_hook_command_entry(f"{runner} PreToolUse --profile guided --mcp-guard", 10)],
                },
            ],
            "Stop": [
                {"hooks": [_hook_command_entry(f"{runner} Stop --deep-only", 15)]}
            ],
        }
    }
    return _dump_json(payload)


def build_codex_mcp_json() -> str:
    """Generate `codex-plugin/.mcp.json` using Codex plugin environment variables."""
    return _dump_json(_build_mcp_servers("PLUGIN_ROOT", "PLUGIN_DATA"))


def build_codex_agents_md(version: str) -> str:
    """Generate `codex-plugin/AGENTS.md` strictly under 32 KiB."""
    return (
        f"# TDQ-JARVIS — OpenAI Codex CLI v{version}\n\n"
        "> Soul: **quality > runtime > context cost** · Ref: `skills/tdq-deep/references/soul.md`\n\n"
        "## 1. 2-Axis Dispatcher & Lanes\n"
        "- **L0 Fast Path:** Ops, Q&A, or `<= 2` files / `<= 30` LOC fix with `0` design choices.\n"
        "  - Escalate ambiguity, auth, billing, DB/API, multi-module, non-code, or `investigate` to Express/Deep.\n"
        "- **L1 Express (`quick`):** `quick_analyze` (`>= 2` gaps -> `full`) -> `# QUICK` -> chat approve -> implement -> QC -> report.\n"
        "- **L2-L3 Deep (`full`):** `analyze -> spec -> approve -> plan -> approve -> implement -> qc -> report`.\n\n"
        "## 2. Core Invariants\n"
        "1. Run `analyze` interviews and approval gates as plain Markdown tables and STOP for user review.\n"
        "2. Mutate state/memory ONLY via `tdq state` / `tdq memory`; never edit `docs/tdq/state.json`, `STATE.md`, or `memory/*.json`.\n"
        "3. `apply_patch` and `shell` calls pass `PreToolUse` safety guards (`--host codex`); never bypass READONLY/STATE/APPROVE gates.\n"
        "4. Never `--force` push, AI branches (`claude/gemini/antigravity/codex`), or `Co-Authored-By:` trailers.\n"
        "5. Clean code (`<= 50` LOC/fn, fail closed, `TDQ_LOG=0`, red->green tests) & LSP -> Grep -> Graphify search.\n"
        "6. Use `codex-agents/*.toml` profiles (`tdq-reviewer` runs under `sandbox_mode = \"read-only\"`).\n"
    )


def build_codex_config_template() -> str:
    """Generate zero-secret `codex-plugin/config.toml.template` snippet."""
    return (
        "# TDQ Workflow Reference Snippet for ~/.codex/config.toml (no secrets or machine paths)\n\n"
        "[features]\n"
        "hooks = true\n"
        "multi_agent_v2 = true\n\n"
        "[mcp_servers.lsp]\n"
        'command = "node"\n'
        'args = ["${CODEX_PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs", "lsp"]\n\n'
        "[mcp_servers.chrome-devtools]\n"
        'command = "node"\n'
        'args = ["${CODEX_PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs", "npx", "-y", "chrome-devtools-mcp@latest", "--userDataDir=${CODEX_PLUGIN_DATA}/chrome-devtools-profile"]\n\n'
        "[mcp_servers.tavily-primary]\n"
        'command = "node"\n'
        'args = ["${CODEX_PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs", "npx", "-y", "tavily-mcp@latest"]\n\n'
        "[agents.tdq_reviewer]\n"
        'description = "Read-only adversarial TDQ reviewer"\n'
        'config_file = "codex-agents/tdq-reviewer.toml"\n'
    )


def build_codex_readme(version: str, skills: list[str], agents: list[str]) -> str:
    """Generate `codex-plugin/README.md` documentation."""
    return (
        f"# TDQ Workflow (`tdq-workflow`) — OpenAI Codex CLI Plugin (`v{version}`)\n\n"
        "Spec-driven multi-agent engineering workflow packaged for OpenAI Codex CLI.\n\n"
        "- **Manifest:** `.codex-plugin/plugin.json` (`RawPluginManifest` compatible).\n"
        "- **Hooks:** `hooks.json` via `scripts/tdq_hook_exec.mjs --host codex` (`apply_patch` & `shell` guards).\n"
        "- **MCP:** `.mcp.json` + `config.toml.template` (`lsp`, `chrome-devtools`, `tavily-primary`).\n"
        f"- **Skills ({len(skills)}):** {', '.join(skills)}.\n"
        f"- **Subagents ({len(agents)}):** `codex-agents/*.toml` (`tdq-reviewer.toml` enforced `sandbox_mode = \"read-only\"`).\n"
    )


def build_codex_marketplace_json(version: str) -> str:
    """Generate root `.agents/plugins/marketplace.json` pointing to `./codex-plugin`."""
    payload = {
        "name": "tdq-workflow-local",
        "interface": {"displayName": f"TDQ Workflow Local Marketplace (v{version})"},
        "plugins": [
            {
                "name": "tdq-workflow",
                "source": {"source": "local", "path": "./codex-plugin"},
                "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
                "category": "Development",
            }
        ],
    }
    return _dump_json(payload)
