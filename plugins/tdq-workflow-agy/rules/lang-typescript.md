---
trigger: glob
globs: "**/*.ts, **/*.tsx, **/*.js, **/*.jsx"
description: TypeScript and JavaScript rules for LSP symbol queries, strict boundary typing, and resource disposal.
---

# TypeScript & JS Rules

- Call `open_document` via LSP before symbol queries on TS/JS projects.
- Keep strict types (`no any` in new contracts), validate runtime JSON schemas at module boundaries, dispose listeners cleanly.
