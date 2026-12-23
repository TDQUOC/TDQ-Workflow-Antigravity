---
name: tdq-setup
description: Check and configure multi-host 3-tier search (LSP, Grep, Graphify), MCP connectivity, and user-level trust across Antigravity, Claude Code, and Codex CLI.
---

# TDQ Multi-Host Setup & MCP Trust

## 1. Consent Rule & Host Selection
- Inspect existing tools and host configs before proposing installs.
- Never install packages or mutate configs before explicit user approval in plain chat (never call `blocking UI prompt widgets`).
- Target hosts: `--host antigravity|claude|codex|all|auto` (explicit `--host` always overrides auto-detection).
- Keep setup pure user-space (`0 sudo`) with automatic `.truoc-tdq.bak` snapshots and atomic rollback on failure.

Supported entry flows (`install.py` and `scripts/tdq_setup.py`):
1. **Read-only manifest scan (first step):**
   - `python3 -X utf8 "${CLAUDE_PLUGIN_ROOT}/scripts/tdq_setup.py" --host auto --scan-json` (Windows: `py -3 -X utf8 ...`).
   - Show one concise manifest table (core 7-rung search, add-ons, optional companions).
   - Ask ONCE in plain chat (numbered table: install all / pick items / skip), STOP for user reply, then apply with `--apply-manifest --backup --json`.
2. **Direct Antigravity `"setupfully tdq-workflow"` trigger:**
   - Run `py -3 -X utf8 "${CLAUDE_PLUGIN_ROOT}/scripts/tdq_setup.py" --host antigravity --setupfully --json`.
   - Prompt IDE restart, then run `--post-restart-verify --json`.
3. **Claude Code (`~/.claude.json`, `~/.claude/settings.json`, `~/.claude/plugins/`):**
   - Writes resolved absolute native `tdq-dispatch` binary path for hooks and `mcp__lsp__*` allow rules without touching `~/.gemini` or `~/.codex`.
4. **Codex CLI (`~/.codex/config.toml`, `~/.codex/hooks.json`, `~/.codex/agents/*.toml`):**
   - Enables `[features] multi_agent_v2 = true`, registers `[mcp_servers.lsp]`, copies `codex-agents/*.toml`, and writes absolute binary paths into `hooks.json`.
5. **Gate-0 bootstrap (no Python/Node yet):** Run `scripts/bootstrap.ps1` (Windows) or `scripts/bootstrap.sh` (POSIX).

## 2. Core 7-Rung Search Ladder
Run `tdq lsp check` (or `--host <host>`) to verify all seven search rungs:

| Rung | Checks | Fix when missing |
|---|---|---|
| 1 | `agent-lsp` binary on `PATH` | Install user-level `agent-lsp` binary |
| 2 | `lsp` MCP entry in host config | Register `agent-lsp` via `tdq_mcp_launcher.mjs` |
| 3 | Language server per active language (`>= 3` files) | Propose official user-level install & STOP for consent |
| 4 | Non-interactive MCP launcher / host permission | Configure `permissions.allow` / Codex `[mcp_servers]` |
| 5 | Conflicting outside `PreToolUse` plugin hook | Report path and ask user before editing |
| 6 | Import-root config (`pyrightconfig.json`, `tsconfig.json`, `luarc.json`, `compile_commands.json`) | Blocking for Python/TS/Lua/C++; warning for build manifests |
| 7 | `graphify` graph freshness vs source files | Run `graphify extract . --code-only` (warning only) |

- Exit `3` means Rungs 1–4 or blocking Rung 6 gaps remain; exit `4` means live smoke failed.

## 3. Add-ons, Optional Companions & Trust
- **RTK + ripgrep (`rg`):** Check with `--check-rtk --json`; install SHA-256 verified binary with `--with-rtk --json`.
- **Caveman MCP schema shrink:** Check with `--check-caveman`; enable JSON/TOML wrapping with `--with-caveman`; restore cleanly with `--without-caveman`.
- **Archify visual reports:** Verify Node `>= 18` and `~/.local/share/archify` with `--kiem-archify --json`.
- **Optional companions (`Optional Add-on Gate` — missing never blocks `Core Gate`):**
  - Save Tavily key without echo: `--set-tavily-key "<key>"`.
  - Chrome DevTools MCP (`--with-full-mcp`): configures host JSON/TOML with stale-lock cleanup and mock-keychain flags on macOS.
- **User-level MCP trust (`~/.tdq/mcp-policy.json`):** `tdq mcp approve --server <server_name>`.

## 4. Verification & Completion
- Re-run `--post-restart-verify --json` or `tdq_simulate_verify.py --plugin-root "${CLAUDE_PLUGIN_ROOT}" --json`.
- Confirm 1 live `find_symbol` or `find_references` LSP call succeeds before reporting readiness.

Done when: `tdq lsp check` exits `0` and target host config + smoke checks pass cleanly.
Next step: return to the user's request via Fast Path or `tdq-deep`.
