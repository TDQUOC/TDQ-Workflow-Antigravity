---
trigger: model_decision
description: When choosing tools for web research, browser testing, code navigation, AST architecture diagrams, or external MCP integrations.
---

# Domain Rule: MCP-First & Antigravity Companion Extensions

- Prioritize MCP tools over shell workarounds: `lsp` (agent-lsp semantic navigation), `chrome-devtools` (E2E browser inspection), `tavily-primary` (external web search).
- Check real MCP tool inventory and connectivity before falling back to scripts; trust external write/destructive MCP servers per user via `py -3 scripts/mcp_policy.py approve --server <name>` (`~/.tdq/mcp-policy.json`).
- Use Archify (`tdq_archify.py`) for Spec preview & Report HTML deliverables and Graphify (`graphify query`) for cross-module blast-radius mapping.
