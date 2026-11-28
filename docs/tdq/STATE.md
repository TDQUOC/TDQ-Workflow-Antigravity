# TDQ STATE (generated — do not hand-edit)
Updated: 2026-11-29T00:10:03+07:00 · Project: C:\Users\admin\Documents\Projects\TDQ-Workflow-Antigravity · schema 3

| Field | Value |
|---|---|
| Request | 2026-11-28-2141-bump-version-release-push-local |
| Work kind | build |
| Lane | full |
| Phase | idle |
| Spec | docs/tdq/spec/2026-11-28-2141-bump-version-release-push-local.md — ✔ approved |
| Plan | docs/tdq/plan/2026-11-28-2141-bump-version-release-push-local.md — ✔ approved |
| Quick approval | (not applicable) |
| Doc language | vi |
| Lean level | full |
| QC level | full |
| Run mode | subagent |

## Where we are
Finished, or no request opened yet. Forbidden: Overwriting an unfinished request without asking the user.

## What comes next
Wait for a new request from the user.
```
python3 scripts/tdq_state.py init <YYYY-MM-DD-HHMM-slug> <nhanh|chuyen-sau> [--lang <code>]
```
Done when: A new request is open

> Write state only through `python3 scripts/tdq_state.py …`. Unsure where you stand → run `tdq_state.py next`.
