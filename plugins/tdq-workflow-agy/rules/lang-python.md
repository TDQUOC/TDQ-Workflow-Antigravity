---
trigger: glob
globs: "**/*.py"
description: Python coding conventions for UTF-8 I/O, Windows subprocess hygiene, type annotations, and atomic writes.
---

# Python Rules (PEP 8 / UTF-8 / Stdlib & Logging)

- Pass `encoding='utf-8'` on every text file open (and import `utf8_io` in TDQ CLI scripts).
- Set `creationflags=subprocess.CREATE_NO_WINDOW` on Windows subprocess calls; never use `shell=True` with untrusted inputs.
- Annotate boundary functions, keep functions <= 50 lines, wrap atomic writes cleanly with retry on Windows `PermissionError`.
