# TDQ Workflow (`tdq-workflow`) — Claude Code Plugin (`v2.10.0`)

Spec-driven multi-agent engineering workflow packaged for Claude Code.

Install: `/plugin install tdq-workflow --marketplace TDQUOC/TDQ-Workflow-Antigravity`

- **Hooks:** `hooks/hooks.json` via cross-OS Node wrapper `scripts/tdq_hook_exec.mjs --host claude` (or `~/.claude/settings.json` via `tdq-setup --host claude --apply-manifest`).
- **MCP:** `.mcp.json` (`lsp`, `chrome-devtools`, `tavily-primary`) via `scripts/tdq_mcp_launcher.mjs`.
- **Skills (5):** tdq-deep, tdq-plan, tdq-qc-report, tdq-setup, tdq-spec.
- **Subagents (4):** tdq-explorer.md, tdq-implementer.md, tdq-qc-tester.md, tdq-reviewer.md (`tdq-reviewer` locked `plan` mode & `disallowedTools`).

## Host Invariants
- **Lanes:** `L0` fast path (`<= 2` files / `<= 30` LOC); `L1` Express; `L2-L3` Deep (`analyze -> spec -> plan -> implement -> qc -> report`).
- **Safety:** Never mutate `docs/tdq/state.json` directly (use `tdq state`); run `analyze` and gates as plain Markdown tables & STOP.
- **Code & Search:** `<= 50` LOC/fn, `TDQ_LOG=0` quiet stderr, red->green tests, LSP -> Grep -> Graphify.
