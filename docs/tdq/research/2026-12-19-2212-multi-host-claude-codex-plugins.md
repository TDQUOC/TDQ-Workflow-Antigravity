# Research Notes — Full Multi-Host Compatibility (`claude-plugin` & `codex-plugin`)

Date: 2026-12-19 · Request: `2026-12-19-2212-multi-host-claude-codex-plugins` · Phase: `analyze:recon`

## 1. Local Environment Verified
- `claude`: **`2.1.352`** installed (`claude plugin` CLI available with `validate`, `details`, `enable`, `disable`, `configure`, `eval`).
- `agy`: **`1.5.30`** installed.
- `codex`: **MISSING** locally (`codex_cli=MISSING`). Cannot run live `codex plugin` / `codex mcp` CLI smoke tests unless installed or tested on another host; must cover Codex with strict JSON/TOML schema validation + stdin/stdout hook harness.
- Repo baseline: `dev` at `v2.10.0` (`d954c20c`); branch `feat/multi-host-claude-codex-plugins`.

## 2. Official Host Specs Compared Against `tdq-workflow-agy` (`v2.10.0`)

| Surface | Antigravity (`plugins/tdq-workflow-agy/`) | Claude Code (`2.1.x`) | OpenAI Codex CLI (`2026`) |
|---|---|---|---|
| **Manifest** | `plugin.json` at plugin root (`"host": "antigravity"`) | `.claude-plugin/plugin.json` + optional `.claude-plugin/marketplace.json` | Root `plugin.json` (`extensions.com.openai`) + legacy `.codex-plugin/plugin.json` fallback + `.agents/plugins/marketplace.json` |
| **Root Env Var** | `${PLUGIN_ROOT}`, `${PLUGIN_DATA}` | `${CLAUDE_PLUGIN_ROOT}` (plus `CLAUDE_PROJECT_DIR`) | Plugin root relative paths / `$CODEX_HOME` (`~/.codex`) / `CODEX_PLUGIN_ROOT` fallback |
| **Hooks File & Schema** | `hooks.json` top-level keyed groups (`tdq-session-start`, `tdq-pre-tool-guards`, `tdq-stop-deep-only`) | `hooks/hooks.json` under `{"hooks": {"SessionStart": [...], "PreToolUse": [...], "Stop": [...]}}` | `hooks.json` (or `.codex/hooks.json`, `~/.codex/hooks.json`, inline `[hooks]` in `config.toml`) under `{"hooks": {...}}` |
| **Tool Names (`PreToolUse`)** | `run_command`, `edit_file`, `write_file`, `replace_file_content`, `multi_replace_file_content`, `ask_question`, `swarm`, `invoke_subagent`, `define_subagent`, `call_mcp_tool`, `mcp_.*` | `Bash`, `PowerShell`, `Edit`, `Write`, `MultiEdit`, `NotebookEdit`, `Read`, `Grep`, `Glob`, `AskUserQuestion`, `Task`, `Agent`, `mcp__.*` | `shell`, `apply_patch`, `mcp__.*` (plus alias normalization for edits/commands) |
| **Hook Decision Output** | `{"decision":"allow|deny|ask|force_ask|continue","reason":"...","overwrite":{...},"injectSteps":[...]}` | `{"hookSpecificOutput":{"hookEventName":"...","permissionDecision":"allow|deny|ask","permissionDecisionReason":"...","additionalContext":"...","updatedInput":{...}}}` (Stop: `{"decision":"block","reason":"..."}`) | `stdin` JSON -> stdout `hookSpecificOutput` / `permissionDecision` + `updatedInput` (verify exact Codex event contract before coding!) |
| **MCP Config** | `mcp_config.json` (`mcpServers`) | `.mcp.json` (`mcpServers`) | `.mcp.json` (in plugin) and/or `[mcp_servers.<name>]` in `~/.codex/config.toml` / `.codex/config.toml` |
| **Rules / Instructions** | `rules/AGENTS.md` + `domain-*.md` (`trigger: model_decision`) + `lang-*.md` (`trigger: glob`) | `CLAUDE.md` / plugin instructions (no AGY `trigger:` frontmatter; skills + agents + hooks carry dynamic rules) | `AGENTS.md` tree walk (`~/.codex/AGENTS.md` + repo `AGENTS.md`, `<= 32 KiB`; current `AGENTS.md` is `2,121 B`) |
| **Skills** | `skills/<name>/SKILL.md` (5 skills) | `skills/<name>/SKILL.md` (namespaced `/plugin:skill`, portable YAML `name`/`description`) | `skills/<name>/SKILL.md` (also discoverable under `.agents/skills/` / `~/.agents/skills/`, triggered via `/skills` or `$skill-name`) |
| **Subagents** | `agents/*.md` (`read_file`, `edit_file`, `write_file`, `run_command`, `manage_task`, `search_web`, `send_message`, `model: flash|inherit`, `mainAgent`, `subagent`) | `agents/*.md` (`tools: [Read, Edit, Write, MultiEdit, Bash, Grep, Glob, WebSearch]`, `disallowedTools`, `model: haiku|sonnet|opus|inherit`, `permissionMode`, `isolation: worktree`) | `.codex/agents/*.toml` (`name`, `description`, `model`, `sandbox_mode`, `[instructions] prompt`) |

## 3. Existing Codebase Assets & Gaps Discovered
- **Rust core (`hooks/rust/tdq-dispatch/src/`):**
  - `protocol.rs:101-115`: `HostKind` only has `Agy` and `Claude` (no `Codex`; unknown `--host codex` silently falls back to `Agy`!).
  - `protocol.rs:271-374`: `to_claude_json` already outputs Claude `hookSpecificOutput` and maps `CommandLine -> command` in `updatedInput`.
  - `events/pre_tool_use/mod.rs:233-245`: v2 guard handles `Edit`/`Write`/`Bash`/`PowerShell`, **misses `MultiEdit`**, and handles zero Codex tools (`shell`, `apply_patch`). Line `365-374` handles `AskUserQuestion`, `Task`, `Agent`.
  - `events/session_start.rs:342-351`: full `SessionStart` skips Rust fast path when `host != HostKind::Agy` and delegates to retired Python hooks (no longer present). `--silent-on-idle` works for Claude in Rust.
  - `cli/timing_cmd.rs:236,753-758`: already parses `~/.claude/projects/` and `~/.codex/sessions/`.
- **Add-ons inventory (`plugins/tdq-workflow-agy/scripts/`):**
  - 3-tier search: `LSP` (`tdq_lsp.py`, `lsp_module.py`), `Grep` (`rg`), `Graphify` (`tdq_graphify.py`).
  - Optimizers: `RTK` (`rtk_integration.py`, Rust `rtk.rs`), `Caveman` (`caveman_config.py`, Node 1-process proxy inside `tdq_mcp_launcher.mjs`), `CCR` (`tdq_ccr.py`, Rust `ccr_hash.rs`).
  - MCP launcher: `tdq_mcp_launcher.mjs` (`lsp`, `chrome-devtools` w/ `~/.tdq/chrome-devtools.json` + macOS Keychain guard, `tavily-primary`). Currently reads `PLUGIN_ROOT` / `PLUGIN_DATA` only (needs `CLAUDE_PLUGIN_ROOT`, `CLAUDE_PLUGIN_DATA`, `CODEX_PLUGIN_ROOT`, `CODEX_HOME` fallback!).
  - Reports & Visual: `Archify` (`tdq_archify.py`, `archify_*.py`), `Vision Diff` (`tdq_vision_diff.py`), `OS Sandbox` (`tdq_sandbox.py`, Rust `sandbox.rs`).
  - Setup engine: `tdq_setup.py` (3,588 LOC) is locked to `_antigravity_host_context()` and `~/.gemini/config/`; contains stale `~/.claude.json` / `~/.claude/CLAUDE.md` helpers and `tdq_checkportable = None` (`L65`).
- **Symlink trap:** `~/.local/bin/tdq --event ...` fails because argv[0]=`tdq` forces CLI mode; plugin `hooks.json` must invoke `tdq-dispatch` binary directly (with cross-OS launcher or per-OS wrapper handling Windows `.exe` vs macOS/Linux).
- **Maintenance risk (Rabbit Hole):** Duplicating 62 scripts + 4 binaries + 5 skills x 3 folders by hand would immediately cause drift (`K-1`). A single build/sync generator (`tools/build_multi_host_plugins.py` or extending `tools/build_agy_plugin.py`) from shared root source + host-specific templates is strongly preferred.

## 4. Open External Questions (To Resolve Before Spec / Plan)
1. Folder path convention (`claude-plugin/` & `codex-plugin/` at repo root vs inside `plugins/`).
2. Single-source generator vs standalone copies.
3. Exact Codex `hooks.json` + `PreToolUse` response contract + `apply_patch` diff-parsing (`*** Update File: <path>` / `*** Add File:` / `*** Delete File:`) — verify against official Codex GitHub source/docs during `B2`/Spec!
4. How `tdq-setup` detects & installs per host (`--host antigravity|claude|codex|auto`), plus whether `codex` CLI is available on user's Windows/Linux machines for real verification.
5. What to do with legacy leftovers (`claude-export/`, `.claude/settings.json`, `portable_src/`) and `README.md` / `install.py` multi-host flags.

## 5. Live CLI Schema Probes Added After Step 1 (`2026-12-19`)

### Local & Remote Host Probe Results
- **Local macOS:** `codex-cli 0.179.0` installed cleanly via `npm install -g @openai/codex@latest`; `claude 2.1.352` supports `claude plugin validate [--strict] [--profile directory] [--json]`, `claude plugin details`, `claude plugin install`, and `claude plugin marketplace`.
- **Windows Test Host (`$TDQ_REMOTE_TEST_HOST`):** `claude 2.1.353` installed; `codex.cmd` present at NPM global root (`Missing optional dependency @openai/codex-win32-x64` — needs `npm install -g @openai/codex@latest` repair when testing on Windows); 9Router proxy listening on `0.0.0.0:20128` (reachable over Tailscale, API key required — store zero keys in repo files; keep provider tests isolated to env/temp `$CODEX_HOME` configs during test runs).

### Exact `codex-cli 0.179.0` Embedded Wire Contracts
- **Feature Flags:** `hooks = stable (true)`, `plugins = stable (true)`, `plugin_hooks = removed (false — plugin #hooks loader built directly into RawPluginManifest)`, `multi_agent = deprecated (true)`, `multi_agent_v2 = stable (false)`.
- **Plugin Layout & Marketplace:**
  - Accepts `.codex-plugin/plugin.json` (plus `.claude-plugin/plugin.json` and root `plugin.json` compatibility) parsed into `RawPluginManifest` (`name`, `version`, `description`, `skills`, `mcpServers`, `hooks`, `interface`, `extensions["com.openai"]`).
  - Validates local or git marketplaces via `.agents/plugins/marketplace.json` (`codex plugin marketplace add <path>` -> `codex plugin add <plugin>@<marketplace>`).
  - Resolves `${PLUGIN_ROOT}`, `${PLUGIN_DATA}` (`.plugin-data`), `${CLAUDE_PLUGIN_ROOT}`, and `${CLAUDE_PLUGIN_DATA}`.
- **Strict Wire Schemas (`additionalProperties: false` on ALL `.command.output`):**
  - `SessionStart` (`session-start.command.output`): `{"continue": true, "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "..."}}` (optional `systemMessage`, `stopReason`, `suppressOutput`).
  - `PreToolUse` (`pre-tool-use.command.input`): receives `cwd`, `hook_event_name`, `model`, `permission_mode`, `session_id`, `tool_input`, `tool_name`, `tool_use_id`, `transcript_path`, `turn_id`, plus optional `agent_id`, `agent_type`, `parent_tool_use_id`, `workspace_cwd`, `workspace_roots`, `review_only`.
  - `PreToolUse` (`pre-tool-use.command.output`): `hookSpecificOutput` allows `hookEventName: "PreToolUse"`, `permissionDecision` (`allow|deny|ask`), `permissionDecisionReason`, `additionalContext`, `updatedInput` — with strict semantic guards in Codex Rust core:
    1. Rejects `"permissionDecision": "allow"` UNLESS paired with `"updatedInput"`! Pure allow / context injection must omit `permissionDecision` (or return `{}` when allowing silently).
    2. `updatedInput` must be an object containing string `"command"` when rewriting shell inputs.
  - **`apply_patch` interception:** Codex invokes `PreToolUse` for `apply_patch` (even when called via shell, setting `parent_tool_use_id` and `workspace_cwd`). Patch text headers (`*** Update File: <p>`, `*** Add File: <p>`, `*** Delete File: <p>`, `*** Move to: <p>`) must be parsed for `READONLY`/`STATE`/`VUNG`/`APPROVE`/`TICK` checks.
  - `Stop` & `SubagentStop`: accepts `{"decision": "block", "reason": "..."}` (note Codex enforces non-empty `reason` when `decision == "block"`).
