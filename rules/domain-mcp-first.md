---
trigger: model_decision
description: Activate when choosing MCP tools (LSP, Chrome DevTools, Tavily), web research, browser UI checks, Archify diagrams, or companion add-ons.
---

# Domain Rule: MCP-First & Antigravity Companion Extensions

- Prioritize MCP tools over shell workarounds: `lsp` (agent-lsp semantic navigation), `chrome-devtools` (E2E browser inspection), `tavily-primary` (external web search).
- **Research Anytime (`analyze`, `spec`, `plan`):** Combine 3-tier codebase search (`LSP -> Grep -> Graphify`), external web/docs research (`tavily-primary` / `search_web` / official docs), and `chrome-devtools` MCP (`take_snapshot` / network / console) for dynamic SPAs. Offload heavy findings into `docs/tdq/research/<slug>.md` with a concise digest (`<= 1,500` chars).
- Check real MCP tool inventory and connectivity before falling back to scripts; trust external write/destructive MCP servers per user via `tdq mcp approve --server <name>` (`~/.tdq/mcp-policy.json`).
- Companion add-ons via `tdq` / `scripts/`: Archify (`tdq archify`) for Spec/Report HTML, Graphify (`tdq_graphify.py`) for blast-radius graphs, Caveman CCR (`tdq ccr`) for >32 KB data/DOM offload, Vision Diff (`tdq_vision_diff.py`) for pixel comparisons, and RTK auto-compression (`rtk recall <hash>` / `rtk bypass <cmd>`).
