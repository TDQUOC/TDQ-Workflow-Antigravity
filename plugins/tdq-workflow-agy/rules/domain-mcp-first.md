---
trigger: model_decision
description: When choosing MCP tools, web research, browser checks, Archify, or add-ons.
---

# Domain Rule: MCP-First & Add-ons

- Prefer MCP: `lsp`, `chrome-devtools`, `tavily-primary` over shell workarounds.
- **Research (`analyze/spec/plan`):** `LSP -> Grep -> Graphify` + web/docs + `chrome-devtools` snapshots; save heavy notes to `docs/tdq/research/<slug>.md` (`<= 1,500`-char digest).
- Verify MCP connectivity first; trust external servers via `tdq mcp approve --server <name>`.
- Add-ons: `tdq archify`, `tdq graphify`, `tdq ccr` (>32 KB), `tdq_vision_diff.py`, and RTK (`rtk recall`/`rtk bypass`).
