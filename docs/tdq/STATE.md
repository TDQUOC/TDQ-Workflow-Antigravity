# TDQ STATE (generated — do not hand-edit)
Updated: 2026-12-24T01:31:16+07:00 · Project: /Users/tdq/Documents/TDQ-Workflow-Antigravity · schema 6

| Field | Value |
|---|---|
| Request | (none) |
| Work kind | build |
| Lane | (not chosen) |
| Phase | idle |
| Spec | (none) |
| Plan | (none) |
| Quick approval | (not applicable) |
| Doc language | vi |
| Lean level | full |
| QC level | full |
| Run mode | (not settled) |

## Where we are
No TDQ request is open. Forbidden: Editing code before a request is open.

## What comes next
Ask the user to pick a lane, then open a new request.
```
tdq state init <YYYY-MM-DD-HHMM-slug> <nhanh|chuyen-sau> [--lang <code>]
```
Done when: state.json has active_request and lane

> Write state only through `tdq state` (fallback: `python3 scripts/tdq_state.py …`). Unsure where you stand → run `tdq state next`.
