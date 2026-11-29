---
name: tdq-setup
description: Verify Antigravity 3-tier search (LSP, Graphify, Grep), MCP connectivity, and user-level MCP server trust.
---

# TDQ Setup & MCP Trust (Antigravity)

## Diagnostics
1. Check 3-tier search rungs: `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_lsp.py" check`
2. Run 6-layer sandboxed verification:
   `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_simulate_verify.py" --plugin-root "${PLUGIN_ROOT}" --json`
3. Trust external write/destructive MCP servers once per user (`~/.tdq/mcp-policy.json`):
   `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/mcp_policy.py" approve --server <server_name>`

## Rules
- Inspect existing tools and permissions before proposing installs.
- Missing OS packages or language servers: research official docs, propose user-level install + verify + uninstall commands, and wait for user approval via `ask_question`.
- Never inject legacy `<!-- TDQ:TOOLS -->` blocks into `~/.gemini/GEMINI.md`.

Done when: `tdq_lsp.py check` and `tdq_simulate_verify.py` confirm `core_gate=PASS`.
Next step: return to the user's request via Fast Path or `tdq-deep`.
