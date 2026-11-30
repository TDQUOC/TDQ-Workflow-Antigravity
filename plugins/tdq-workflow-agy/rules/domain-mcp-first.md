---
trigger: model_decision
description: Activate when choosing MCP tools (LSP, Chrome DevTools, Tavily), web research, browser UI checks, Archify diagrams, or companion add-ons.
---

# Domain Rule: MCP-First & Antigravity Companion Extensions

- Prioritize MCP tools over shell workarounds: `lsp` (agent-lsp semantic navigation), `chrome-devtools` (E2E browser inspection), `tavily-primary` (external web search).
- Check real MCP tool inventory and connectivity before falling back to scripts; trust external write/destructive MCP servers per user via `py -3 scripts/mcp_policy.py approve --server <name>` (`~/.tdq/mcp-policy.json`).
- Companion add-ons bundled in `scripts/`: Archify (`tdq_archify.py`) for Spec/Report HTML, Graphify (`tdq_graphify.py`) for blast-radius graphs, Caveman CCR (`tdq_ccr.py`) for >32 KB data/DOM offload, Vision Diff (`tdq_vision_diff.py`) for pixel comparisons, and RTK auto-compression (`rtk recall <hash>` / `rtk bypass <cmd>`).
