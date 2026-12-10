# TDQ STATE (generated — do not hand-edit)
Updated: 2026-12-11T00:12:52+07:00 · Project: /Users/tdq/Documents/TDQ-Workflow-Antigravity · schema 6

| Field | Value |
|---|---|
| Request | 2026-12-10-2348-proactive-product-consulting-v25 |
| Work kind | investigate |
| Lane | full |
| Phase | idle |
| Spec | (none) |
| Plan | (none) |
| Quick approval | (not applicable) |
| Doc language | vi |
| Lean level | full |
| QC level | ultra |
| Run mode | (not settled) |

## Where we are
Finished, or no request opened yet. Forbidden: Overwriting an unfinished request without asking the user.

## What comes next
Wait for a new request from the user.
```
tdq state init <YYYY-MM-DD-HHMM-slug> <nhanh|chuyen-sau> [--lang <code>]
```
Done when: A new request is open

> Write state only through `tdq state` (fallback: `python3 scripts/tdq_state.py …`). Unsure where you stand → run `tdq state next`.
