"""Generate Antigravity-native plugin manifests, hooks.json, mcp_config.json, and 2-tier rules."""
import json
import os
from pathlib import Path

from .common_utils import EXCLUDED_SCRIPTS, make_rule_markdown, write_utf8

PLUGIN_VERSION = "2.8.1"


def generate_plugin_json(plugin_root: Path) -> None:
    """Write Antigravity-native plugin.json at plugin root (AGY-Native v2.8.1)."""
    payload = {
        "name": "tdq-workflow-agy",
        "displayName": "TDQ Workflow (Antigravity)",
        "version": PLUGIN_VERSION,
        "repository": "https://github.com/TDQUOC/TDQ-Workflow-Antigravity",
        "description": (
            "AGY-Native v2.8.1 engineering workflow for Google Antigravity: zero-ceremony Fast Path, "
            "Pure-Markdown Interview, TDQ SDD 2.0 (Constitution, EARS, Spec Ledger, Living Specs), "
            "5-layer anti-hang, O(1) Rust RTK/memory/hooks, OS sandbox, LSP-first search, and Archify deliverables."
        ),
        "logo": "assets/logo.svg",
        "suggestedPrompts": [
            "/tdq-deep Open or resume a TDQ Deep Path / Express engineering request",
            "/tdq-spec Draft a specification with Archify BA preview for approval",
            "/tdq-setup Verify 3-tier search (LSP, Graphify, MCP) and trust external MCP servers",
        ],
        "author": {"name": "TDQ"},
        "license": "MIT",
        "keywords": [
            "tdq-workflow-agy",
            "tdq-workflow",
            "antigravity",
            "spec-driven",
            "sdd",
            "lsp",
            "qc",
            "hooks",
        ],
    }
    write_utf8(plugin_root / "plugin.json", json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


def generate_logo_svg(plugin_root: Path) -> None:
    """Create crisp SVG icon at assets/logo.svg."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96" fill="none">\n'
        '  <defs>\n'
        '    <linearGradient id="tdqGrad" x1="8" y1="8" x2="88" y2="88" gradientUnits="userSpaceOnUse">\n'
        '      <stop offset="0%" stop-color="#0F172A"/>\n'
        '      <stop offset="100%" stop-color="#1E3A8A"/>\n'
        '    </linearGradient>\n'
        '  </defs>\n'
        '  <rect x="4" y="4" width="88" height="88" rx="20" fill="url(#tdqGrad)" stroke="#38BDF8" stroke-width="2.5"/>\n'
        '  <path d="M22 30h52M48 30v38" stroke="#38BDF8" stroke-width="6" stroke-linecap="round"/>\n'
        '  <path d="M26 52l8 8 14-16" stroke="#22C55E" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>\n'
        '  <circle cx="70" cy="60" r="8" fill="#F59E0B"/>\n'
        '</svg>\n'
    )
    write_utf8(plugin_root / "assets" / "logo.svg", svg)


def _default_dispatch_bin() -> str:
    """Return OS-specific relative tdq-dispatch binary path for hooks.json."""
    return "bin\\tdq-dispatch.exe" if os.name == "nt" else "./bin/tdq-dispatch"


def _hook_cmd(bin_cmd: str, event_args: str, timeout: int = 10) -> dict[str, object]:
    """Return direct Rust dispatch command entry with timeout for Antigravity hooks.json."""
    return {
        "type": "command",
        "command": f"{bin_cmd} --event {event_args}",
        "timeout": timeout,
    }


def generate_hooks_json(plugin_root: Path, bin_cmd: str | None = None) -> None:
    """Write top-level Antigravity v2.5.0 hooks.json (5 entries across 3 O(1) Rust events)."""
    resolved_bin = bin_cmd if bin_cmd else _default_dispatch_bin()
    pre_tool_entries = (
        (
            "edit_file|write_file|write_to_file|replace_file_content|multi_replace_file_content|ask_question|swarm|invoke_subagent|define_subagent",
            "PreToolUse --profile guided --edit-guard",
        ),
        (
            "run_command",
            "PreToolUse --profile guided --shell-guard",
        ),
        (
            "mcp_.*|call_mcp_tool",
            "PreToolUse --profile guided --mcp-guard",
        ),
    )
    spec = {
        "tdq-session-start": {
            "enabled": True,
            "SessionStart": [_hook_cmd(resolved_bin, "SessionStart --silent-on-idle", 10)],
        },
        "tdq-pre-tool-guards": {
            "enabled": True,
            "PreToolUse": [
                {"matcher": matcher, "hooks": [_hook_cmd(resolved_bin, event_args, 10)]}
                for matcher, event_args in pre_tool_entries
            ],
        },
        "tdq-stop-deep-only": {
            "enabled": True,
            "Stop": [_hook_cmd(resolved_bin, "Stop --deep-only", 15)],
        },
    }
    write_utf8(plugin_root / "hooks.json", json.dumps(spec, indent=2, ensure_ascii=False) + "\n")


def generate_mcp_config(plugin_root: Path) -> None:
    """Write portable multi-OS mcp_config.json without personal machine paths."""
    cfg = {
        "mcpServers": {
            "lsp": {
                "command": "node",
                "args": ["${PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs", "lsp"],
            },
            "chrome-devtools": {
                "command": "node",
                "args": [
                    "${PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs",
                    "npx",
                    "-y",
                    "chrome-devtools-mcp@latest",
                    "--userDataDir=${PLUGIN_DATA}/chrome-devtools-profile",
                ],
            },
            "tavily-primary": {
                "command": "node",
                "args": [
                    "${PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs",
                    "npx",
                    "-y",
                    "tavily-mcp@latest",
                ],
            },
        }
    }
    write_utf8(plugin_root / "mcp_config.json", json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")


_AGENTS_MD_V2 = """# TDQ-JARVIS — AGY v2.8.1

> Soul: **chất lượng > runtime > context cost** <!-- i18n-allow --> · Ref: `skills/tdq-deep/references/soul.md`

## 1. 2-Axis Dispatcher & Lanes
- **L0 Fast Path (0ms, no `init`/pitch):** Ops, Q&A, or `<= 2` files / `<= 30` LOC fix, `0` choices.
  - **Exclusions & Escape:** Ambiguity/user choices, feature/plan asks, auth, billing, DB/API, multi-module, non-code, or `investigate` MUST open Express/Deep (stop & escalate mid-edit).
- **L1 Express (`quick`, >2f/>30L):** `quick_analyze` (`>=2` gaps -> `full`) -> `# QUICK` -> `[chat approve]` -> implement -> QC -> report.
- **L2-L3 Deep (`full`):** `analyze -> spec -> [chat approve] -> plan -> [chat approve] -> implement -> qc -> report`.
- **Two-Hat & Domains:** `CONSULT` (3-bucket pitch) in `analyze`/feature asks/`/plan` (not `L0`); `TDQ:GON` in `plan`/`implement`; adaptive QC (`CODE` vs `QC-*`). Role/`--persona` latches pack, else `tdq domains route` (12 packs)/council. `tdq memory`: `0 B` idle, lazy on `init`/`analyze` (`Prompt > kien-truc > Memory`).
- **RIGHT:** `"ssh status"`/`"8L typo"` -> `L0`; `"act as quant"` -> `finance-quant`. **WRONG:** `"improve auth"` -> `L0`, or pitch on `"git push"`.

## 2. Core Invariants
1. Never self-invoke `/plan`; on `/plan`, consult first. Never call `ask_question` (blocked by `PreToolUse`); run `analyze` (pure Markdown tables, `0` widgets), `/tdq-setup`, & gates in plain chat & STOP. Run `implement`/`qc` E2E 1-turn; pause only via `pause --loai`.
2. Mutate state/memory ONLY via `tdq state`/`tdq memory`; never edit `state.json`, `STATE.md`, `.tdq-runtime/**`, `memory/*.json`.
3. Never `--force` push, AI branches (`claude/gemini/antigravity/codex`), or `Co-Authored-By:`.
4. Clean code (`<= 50` LOC/fn, no swallowed errors, `TDQ_LOG=0`, `red->green` tests, Clean Arch).
5. **Research anytime (`analyze`/`spec`/`plan`):** `LSP -> Grep -> Graphify` + MCP (`tdq mcp approve`); run `tdq skill --match` first.
6. Parallel writers: `Workspace: branch` (not `share`). Chat/Zone-1 stay plain (BLUF, Before->After, Mermaid, 3-5 expand topics, `tdq doc url` + `file://`; `0` emojis).
"""

_DOMAIN_DEEP_WORKFLOW_BODY = """# Domain Rule: TDQ Deep Path Invariants

## 1. Routing, Lanes & Discovery Invariants
- **Routing & Lanes:** Route Axis-2 via `tdq domains route` (12 packs/`custom-persona`; `expert-personas.md`). `full`: `analyze -> spec -> plan -> implement -> qc -> report`; `quick`: `# QUICK` (`<= 60`L, light `R14`).
- **Two-Hat & `R20`:** `CONSULT` (`product-discovery.md`) governs `analyze/spec//plan`; `TDQ:GON` (`soul.md`) governs `plan/implement/qc`. Enforce `R20-1..6` (`§1c` `A1..A5`; never CRUDL on `A2..A4`) on `build` Specs only; `investigate` keeps scripts in `artifacts/<slug>/` (`src/` locked until `escalate-to-build`) under `QC-*`.
- **Memory:** `0 B` idle; load `[TDQ:MEM]` (`<= 400` chars) on `init/analyze` (`Prompt > kien-truc > Spec > memory > profile`). Never edit `memory/*.json` or harvest `[Disputed]`/`interview-skip`.
- **Plain-Chat Interviews (0 `ask_question`, 0 Widgets):** NEVER call `ask_question` (blocked by `PreToolUse`). Read `interview.md` & `product-discovery.md` first. Run discovery in plain chat via **100% Pure Markdown Tables** (`2B`, `0` `<agent-embed>`, `0` Meta Qs), then STOP (`analyze_chat_turns >= 1` or `--no-ask-reason` + `R21`).
- **Strict Explicit-Only Swarm (`swarm.ask_on_open = false`):** NEVER call `swarm` or ask for Swarm unless user invokes `/swarm` or sets `swarm.ask_on_open: true` (`full` only, plain chat only); see `tdq-deep/references/swarm-orchestration.md`.

## 2. Quality, Presentation & Reports
- **Code & Presentation:** Target reads, `<= 50` LOC/fn, fail closed, `TDQ_LOG=0`, `red->green` tests. Follow `presentation-standards.md` (BLUF, Before->After, Mermaid, `0` raw paths/flags, `3–5` expand topics, `tdq doc url`).
- **Interview vs Hologram:** Interviews use pure Markdown tables (`0` `<agent-embed>`). Reports (`docs/tdq/reports/<slug>.html`: `--type drilldown`, or `--type hologram` on reports/UI prototypes only, never `investigate` specs) MUST use inline CSS (`0` CDN Tailwind) and state Before/After, What Was Tested, and Test Result."""

_LANG_RULE_SPECS = (
    ("lang-python.md", "**/*.py",
     "Python coding conventions for UTF-8 I/O, Windows subprocess hygiene, type annotations, and atomic writes.",
     "Python Rules (PEP 8 / UTF-8 / Stdlib & Logging)",
     "- Import `utf8_io` or pass `encoding='utf-8'` on every file open.\n"
     "- Set `creationflags=subprocess.CREATE_NO_WINDOW` on Windows subprocess calls; never use `shell=True` with untrusted inputs.\n"
     "- Annotate boundary functions, keep functions <= 50 lines, wrap atomic writes cleanly with retry on Windows `PermissionError`."),
    ("lang-typescript.md", "**/*.ts, **/*.tsx, **/*.js, **/*.jsx",
     "TypeScript and JavaScript rules for LSP symbol queries, strict boundary typing, and resource disposal.",
     "TypeScript & JS Rules",
     "- Call `open_document` via LSP before symbol queries on TS/JS projects.\n"
     "- Keep strict types (`no any` in new contracts), validate runtime JSON schemas at module boundaries, dispose listeners cleanly."),
    ("lang-go.md", "**/*.go",
     "Go engineering rules requiring explicit error handling and cohesive race-tested packages.",
     "Go Rules",
     "- Handle all returned errors explicitly (`if err != nil`); never discard errors silently with `_`.\n"
     "- Run `go test ./...` per task; keep packages cohesive and race-clean (`-race` in QC)."),
    ("lang-rust.md", "**/*.rs",
     "Rust production safety rules enforcing Result error propagation and cargo check/test verification.",
     "Rust Rules",
     "- Avoid `.unwrap()` / `.expect()` in library or production paths; propagate `Result<T, E>` with clear context.\n"
     "- Run `cargo check` and targeted `cargo test` on every task transition."),
    ("lang-csharp.md", "**/*.cs",
     "C#/.NET safety conventions (nullable types, CancellationToken async patterns, IDisposable cleanup).",
     "C# / .NET Rules",
     "- Respect nullable reference types, `async`/`await` with `CancellationToken` propagation, and `using` disposal for unmanaged handles."),
    ("lang-sql-migration.md", "**/*.sql",
     "SQL and database migration guardrails preventing unconfirmed destructive DDL operations.",
     "SQL & Migration Safety",
     "- Wrap DDL/data migrations cleanly; never emit destructive `DROP`/`TRUNCATE` without explicit `pha-huy` pause confirmation."),
    ("lang-shell-powershell.md", "**/*.ps1, **/*.sh",
     "Windows PowerShell 5.1 and POSIX shell compatibility rules preferring UTF-8 and Python CLIs.",
     "Windows PowerShell 5.1 & Shell Rules",
     "- Prefer PowerShell 5.1 compatible syntax (`;` separators, `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8`, no `&&` assumptions in PS 5.1) or Python stdlib CLIs (`py -3`)."),
)

_DOMAIN_RULE_SPECS = (
    ("domain-deep-workflow.md",
     "When opening, specifying, planning, implementing, or reporting TDQ Express/Deep requests.",
     _DOMAIN_DEEP_WORKFLOW_BODY),
    ("domain-mcp-first.md",
     "Activate when choosing MCP tools (LSP, Chrome DevTools, Tavily), web research, browser UI checks, Archify diagrams, or companion add-ons.",
     "# Domain Rule: MCP-First & Antigravity Companion Extensions\n\n"
     "- Prioritize MCP tools over shell workarounds: `lsp` (agent-lsp semantic navigation), `chrome-devtools` (E2E browser inspection), `tavily-primary` (external web search).\n"
     "- **Research Anytime (`analyze`, `spec`, `plan`):** Combine 3-tier codebase search (`LSP -> Grep -> Graphify`), external web/docs research (`tavily-primary` / `search_web` / official docs), and `chrome-devtools` MCP (`take_snapshot` / network / console) for dynamic SPAs. Offload heavy findings into `docs/tdq/research/<slug>.md` with a concise digest (`<= 1,500` chars).\n"
     "- Check real MCP tool inventory and connectivity before falling back to scripts; trust external write/destructive MCP servers per user via `tdq mcp approve --server <name>` (`~/.tdq/mcp-policy.json`).\n"
     "- Companion add-ons via `tdq` / `scripts/`: Archify (`tdq archify`) for Spec/Report HTML, Graphify (`tdq graphify`) for blast-radius graphs, Caveman CCR (`tdq ccr`) for >32 KB data/DOM offload, Vision Diff (`tdq_vision_diff.py`) for pixel comparisons, and RTK auto-compression (`rtk recall <hash>` / `rtk bypass <cmd>`)."),
    ("domain-git-safety.md",
     "Always check when creating git branches, worktrees, commits, merges, or cleanup commands in TDQ Workflow.",
     "# Domain Rule: Git Isolation & Forbidden Prefixes\n\n"
     "- NEVER start branch or worktree names with `claude`, `antigravity`, `gemini`, or `codex`.\n"
     "- NEVER include `Co-Authored-By:` or AI attribution trailers in commit messages.\n"
     "- On Windows, pass `-c core.longpaths=true` when creating deep worktrees under `.tdq-worktrees/`. Only auto-carry clean docs (`docs/**`, `*.md`, `logs/**`, `graphify-out/**`)."),
)


def _write_lang_rules(rules_dir: Path) -> None:
    """Write the 7 glob-triggered language rules with YAML descriptions."""
    for fname, globs, desc, title, body in _LANG_RULE_SPECS:
        content = make_rule_markdown(fname, {"trigger": "glob", "globs": globs, "description": desc}, f"# {title}\n\n{body}")
        write_utf8(rules_dir / fname, content)


def _write_domain_rules(rules_dir: Path) -> None:
    """Write model-decision domain rules including slimmed domain-deep-workflow.md."""
    for fname, desc, body in _DOMAIN_RULE_SPECS:
        content = make_rule_markdown(fname, {"trigger": "model_decision", "description": desc}, body)
        write_utf8(rules_dir / fname, content)


def generate_two_tier_rules(plugin_root: Path) -> None:
    """Generate Tier-1 AGENTS.md (<= 2,500 B) and Tier-2 glob/model_decision rules/."""
    rules_dir = plugin_root / "rules"
    rules_dir.mkdir(parents=True, exist_ok=True)
    write_utf8(rules_dir / "AGENTS.md", _AGENTS_MD_V2)
    _write_lang_rules(rules_dir)
    _write_domain_rules(rules_dir)


def generate_manifest_and_readme(plugin_root: Path, upstream_sha: str) -> None:
    """Write standalone manifest.json and plugin README.md."""
    scripts = sorted(
        f.name for f in (plugin_root / "scripts").glob("*.py")
        if f.name not in EXCLUDED_SCRIPTS
    )
    skills = sorted(d.name for d in (plugin_root / "skills").iterdir() if d.is_dir())
    agents = sorted(f.name for f in (plugin_root / "agents").glob("*.md"))
    manifest = {
        "name": "tdq-workflow-agy",
        "version": PLUGIN_VERSION,
        "host": "antigravity",
        "upstream_commit": upstream_sha,
        "scripts": scripts,
        "skills": skills,
        "agents": agents,
        "mcp_servers": ["lsp", "chrome-devtools", "tavily-primary"],
    }
    write_utf8(plugin_root / "manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    readme = (
        f"# TDQ Workflow (`tdq-workflow-agy`) — Google Antigravity Native Plugin (`v{PLUGIN_VERSION}`)\n\n"
        "Spec-driven engineering workflow compiled exclusively for Google Antigravity (`agy`).\n"
        "Forked and improved from upstream [TDQ-Workflow](https://github.com/TDQUOC/TDQ-Workflow.git). Details: `UPSTREAM-TRACE.md`.\n\n"
        "- **Hooks (`O(1)` Rust `tdq-dispatch`):** `hooks.json` at plugin root (`SessionStart`, `PreToolUse`, `Stop`).\n"
        "- **Rules:** 2-tier `rules/AGENTS.md` (`<= 2,500 B`) + `rules/lang-*.md` (`glob`) + `rules/domain-*.md` (`model_decision`).\n"
        f"- **Skills ({len(skills)}):** {', '.join(skills)}.\n"
        f"- **Subagents ({len(agents)}):** {', '.join(agents)}.\n"
        "- **MCP:** `lsp` (`agent-lsp`), `chrome-devtools`, `tavily-primary`.\n"
    )
    write_utf8(plugin_root / "README.md", readme)
