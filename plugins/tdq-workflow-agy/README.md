# TDQ Workflow (`tdq-workflow-agy`) — Google Antigravity Native Plugin (`v2.1.0`)

Spec-driven engineering workflow built exclusively for Google Antigravity (`agy`).

- **Hooks (`O(1)` Rust `tdq-dispatch 2.1.0`):** `hooks.json` at plugin root (`SessionStart --silent-on-idle`, 3 `PreToolUse` guards, `Stop --deep-only`). Zero Node wrapper, zero legacy multi-host events.
- **Rules (`<= 5,000 B` always-on):** `rules/AGENTS.md` + `rules/domain-*.md` (`model_decision`) + 7 `rules/lang-*.md` (`glob`).
- **Skills (5 progressive skills):** `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report`, `tdq-setup`. Includes Plain Chat Turn Approval gates (`0` popup occlusion) and 4-root Antigravity Auto-Skill detection (`skill_inventory.py --match`).
- **Subagents (4 clean agents, `mainAgent: false`):** `tdq-explorer` (`model: flash`), `tdq-implementer`, `tdq-qc-tester`, `tdq-reviewer` (host-enforced read-only).
- **MCP & Add-ons:** `lsp` (`agent-lsp`), `chrome-devtools`, `tavily-primary`, plus Archify, Graphify, RTK, Caveman Node ESM shrink, and Vision Diff.
