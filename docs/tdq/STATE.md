# TDQ STATE (generated — do not hand-edit)
Updated: 2026-12-08T05:30:47+00:00 · Project: /Users/tdq/Documents/TDQ-Workflow-Antigravity · schema 3

| Field | Value |
|---|---|
| Request | 2026-12-08-1137-audit-analyze-spec-plan-opt |
| Work kind | investigate |
| Lane | full |
| Phase | idle |
| Spec | (none) |
| Plan | (none) |
| Quick approval | (not applicable) |
| Doc language | vi |
| Lean level | full |
| QC level | full |
| Run mode | (not settled) |

## Where we are
Finished, or no request opened yet. Forbidden: Overwriting an unfinished request without asking the user.

## What comes next
Wait for a new request from the user.
```
python3 scripts/tdq_state.py init <YYYY-MM-DD-HHMM-slug> <nhanh|chuyen-sau> [--lang <code>]
```
Done when: A new request is open

> Write state only through `python3 scripts/tdq_state.py …`. Unsure where you stand → run `tdq_state.py next`.
