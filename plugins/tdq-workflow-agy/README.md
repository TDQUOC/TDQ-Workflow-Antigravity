# TDQ Workflow (`tdq-workflow-agy`) — Google Antigravity Native Plugin (`v2.10.0`)

Spec-driven engineering workflow compiled exclusively for Google Antigravity (`agy`).
Forked and improved from upstream [TDQ-Workflow](https://github.com/TDQUOC/TDQ-Workflow.git). Details: `UPSTREAM-TRACE.md`.

- **Hooks (`O(1)` Rust `tdq-dispatch`):** `hooks.json` at plugin root (`SessionStart`, `PreToolUse`, `Stop`).
- **Rules:** 2-tier `rules/AGENTS.md` (`<= 2,500 B`) + `rules/lang-*.md` (`glob`) + `rules/domain-*.md` (`model_decision`).
- **Skills (5):** tdq-deep, tdq-plan, tdq-qc-report, tdq-setup, tdq-spec.
- **Subagents (4):** tdq-explorer.md, tdq-implementer.md, tdq-qc-tester.md, tdq-reviewer.md.
- **MCP:** `lsp` (`agent-lsp`), `chrome-devtools`, `tavily-primary`.
