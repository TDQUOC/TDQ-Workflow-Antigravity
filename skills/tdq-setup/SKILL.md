---
name: tdq-setup
description: Check and configure Antigravity 3-tier search (LSP, Grep, Graphify), MCP connectivity, and user-level server trust when setting up TDQ.
---

# TDQ Setup & MCP Trust (Antigravity)

## 1. Consent Rule & Dual-Entry Setup Modes
- Inspect existing tools and host configuration before proposing installs.
- Never install packages or edit outside files before explicit user approval in plain chat (never call `ask_question`).
- Keep setup pure user-space (`0 sudo`). Never inject legacy `<!-- TDQ:TOOLS -->` blocks into `~/.gemini/GEMINI.md`.

Two supported Antigravity setup modes exist:

1. **Direct `"setupfully tdq-workflow"` trigger:** Explicit user command acts as upfront user-space consent.
   - Run `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_setup.py" --setupfully --json` (Unix: `python3 -X utf8 ...`).
   - Instruct the user to restart Antigravity IDE, then run `--post-restart-verify --json` after restart.
2. **Standard `/tdq-setup`:** Scan first, approve once, then apply.
   - Run `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_setup.py" --scan-json`.
   - Print one concise manifest table (core rungs, add-ons, optional Tavily/Chrome).
   - Ask ONCE in plain chat (numbered table: install all / pick item numbers / skip; never call `ask_question`), STOP for the user's reply, then run `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_setup.py" --apply-manifest --json`.
3. **Gate-0 on a fresh machine (no Python or Node yet):**
   - Clone or open the repository root and run `scripts/bootstrap.ps1` (Windows) or `scripts/bootstrap.sh` (macOS/Linux) first.

## 2. Core 7-Rung Search Ladder
Run `tdq lsp check` to verify all seven search rungs:

| Rung | Checks | Fix when missing |
|---|---|---|
| 1 | `agent-lsp` binary on `PATH` | Install user-level `agent-lsp` binary |
| 2 | `lsp` MCP entry in Antigravity config | Register `agent-lsp` with language args |
| 3 | Language server per active language (`>= 3` files) | Propose official user-level install in plain chat & STOP for approval |
| 4 | Non-interactive MCP launcher / allowlist | Verify `tdq_mcp_launcher.mjs` in host config |
| 5 | Conflicting outside `PreToolUse` plugin hook | Report path and ask user before editing |
| 6 | Import-root config (`pyrightconfig.json`, `tsconfig.json`, `luarc.json`, `compile_commands.json`) | Blocking for Python/TS/Lua/C++; warning for build manifests |
| 7 | `graphify` graph newer than source files | Run `graphify extract . --code-only` (warning only) |

- Rung 3 checks servers matching active files (`pyright-langserver`, `typescript-language-server`, `rust-analyzer`, `gopls`, `lua-language-server`, `clangd`).
- Exit codes: exit `3` means Rungs 1–4 or blocking Rung 6 gaps exist; exit `4` means full smoke failed.
- Run `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_setup.py" --nen --json` to warm Graphify/readiness cache.
- Pass `--readiness-cache auto` to cache static probes only; live connection and freshness checks always run fresh.

## 3. Add-ons, Optional Companions & User-Level MCP Trust
- **RTK + ripgrep (`rg`):**
  - Check status read-only: `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_setup.py" --check-rtk --json`
  - Install with SHA-256 verification and Collision Guard (needs approval): `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_setup.py" --with-rtk --json`
  - Mute or unmute session reminders: `--mute-rtk-prompt` or `--unmute-rtk-prompt`.
- **Caveman MCP schema shrink:**
  - Check status: `--check-caveman`. Mute or unmute reminders: `--mute-caveman-prompt` or `--unmute-caveman-prompt`.
  - Enable wrapper on `mcp_config.json` via `tdq_mcp_launcher.mjs`: `--with-caveman`. Restore backup cleanly: `--without-caveman`.
- **Archify visual reports:** Verify Node `>= 18` and `~/.local/share/archify` with `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_setup.py" --kiem-archify --json`.
- **Optional companions (`Optional Add-on Gate` — missing logs `SKIPPED` and NEVER blocks `Core Gate`):**
  - Save Tavily key to private `secrets.env` without echoing: `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_setup.py" --set-tavily-key "<key>"`.
  - Chrome DevTools MCP (`chrome-devtools-plugin` / `chrome-devtools`): optional browser inspection and `tdq_vision_diff.py` visual diffing.
- **Plugin update:** Check and update from remote marketplace via `--update-plugin`.
- **User-level MCP trust (`~/.tdq/mcp-policy.json`):** Approve external write or destructive MCP servers once per user:
  `tdq mcp approve --server <server_name>`

## 4. Post-Restart Verification & Live Smoke
- After IDE restart or on `[TDQ:SETUP]` resume, run:
  `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_setup.py" --post-restart-verify --json`
- Pass `--confirm-restarted` only when verifying inside the same uninterrupted process.
- Run the standalone 6-layer sandboxed verification (`T1`–`T6`):
  `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_simulate_verify.py" --plugin-root "${PLUGIN_ROOT}" --json`
- Close the loop with 1 live `find_symbol` or `find_references` LSP call before claiming full readiness.

Done when: `tdq lsp check` exits `0` and `--post-restart-verify` or `tdq_simulate_verify.py` confirms `core_gate=PASS`.
Next step: return to the user's request via Fast Path or `tdq-deep`.
