# TDQ Workflow (`tdq-workflow`) — OpenAI Codex CLI Plugin (`v2.11.0`)

Spec-driven multi-agent engineering workflow packaged for OpenAI Codex CLI.

- **Manifest:** `.codex-plugin/plugin.json` (`RawPluginManifest` compatible).
- **Hooks:** `hooks.json` via `scripts/tdq_hook_exec.mjs --host codex` (`apply_patch` & `shell` guards).
- **MCP:** `.mcp.json` + `config.toml.template` (`lsp`, `chrome-devtools`, `tavily-primary`).
- **Skills (5):** tdq-deep, tdq-plan, tdq-qc-report, tdq-setup, tdq-spec.
- **Subagents (4):** `codex-agents/*.toml` (`tdq-reviewer.toml` enforced `sandbox_mode = "read-only"`).
