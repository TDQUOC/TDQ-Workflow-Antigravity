---
trigger: glob
globs: "**/*.sql"
description: SQL and database migration guardrails preventing unconfirmed destructive DDL operations.
---

# SQL & Migration Safety

- Wrap DDL/data migrations cleanly; never emit destructive `DROP`/`TRUNCATE`/table rebuild without explicit destructive-change confirmation.
