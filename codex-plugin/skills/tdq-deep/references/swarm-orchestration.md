# Swarm Orchestration Reference (`tdq-deep`)

> Goal: coordinate on-demand `/swarm` execution across `analyze -> implement -> qc -> report` without breaking TDQ state schema v6, hook guards, or workspace isolation.

## 1. Strict Opt-In Trigger Contract

Swarm is **strictly opt-in**. Never call `swarm` tools (`add`, `status`, `models`, `title`, `model`, `kill`) unprompted.

1. **Strict explicit-only trigger (`swarm.ask_on_open = false` default):** Never prompt for Swarm during discovery rounds unless `swarm.ask_on_open == true` is explicitly overridden in `docs/tdq/config.json`, on `full` (`analyze`) only, and when no Swarm is active yet. Never call `ask_question` — present any opt-in only in plain chat.
2. **When NEVER to prompt:**
   - Default configuration (`swarm.ask_on_open == false`) without an explicit user `/swarm` request.
   - `/swarm` is already active or the user explicitly asked for Swarm in chat (proceed directly).
   - Fast Path (`<= 2` files / `<= 30` LOC) or Express (`quick`) — never prompt for Swarm.
3. **If declined:** Record the decision and never touch `swarm` tools; run standard single-agent or `invoke_subagent` execution.
4. **Traceability & schema v6 compatibility:**
   - Record the user's verbatim Swarm answer in Brief `## Hỏi đáp` <!-- i18n-allow: canonical Brief section -->.
   - When accepted, run Swarm across `analyze -> implement -> qc -> report` while keeping `implement_mode = "subagent"` in `docs/tdq/state.json`. Do NOT invent a fourth `VALID_MODES` enum value; `pre_tool_use` hooks enforce `implement_mode == "subagent"` before `swarm{action:"add"}` in `phase="implement"`, preserving 100% schema v6 compatibility.

## 2. Core Coordination Patterns (1–5)

### Pattern 1 — Coordinator Delegates & Zero-Poll `swarm_wait`

- Coordinator frames scope, decomposes independent slices, spawns/directs workers, lands branches, and verifies integration instead of doing heavy inline coding.
- Sleep with `swarm_wait{since}` (0 tokens) whenever waiting on workers; never poll `read_board` or `swarm{action:"status"}` in a loop.
- Always pass the **highest `seq` you have actually read** as `since` (never pass the board head unread, or you can sleep past concurrent posts). Use `mentions_only: true` (default) when waiting on a reply, or `mentions_only: false` when free and monitoring all traffic. Ending a turn to answer the user parks automatically without `swarm_wait`.

### Pattern 2 — `#seq` Board References (Anti-Copy-Paste)

- Refer to prior board messages by sequence number (`#14`, `#27`) and pull exact messages with `read_board{seqs:[14, 27]}` instead of re-quoting or pasting huge digests into worker briefs.
- Keep board posts terse and actionable; every active agent pays context cost for every message posted.

### Pattern 3 — `@name` Doorbell & Peer-to-Peer `author <-> verifier` Handoffs

- `@name` is a **wakeup doorbell**, never a CC. Each `@mention` wakes that agent and spends a turn. Reserve `@all` for swarm-wide rules, shared contracts, or plan changes.
- Pair **1 read-only verifier** (`workspace:"inherit"`) per **2–4 authors** (`workspace:"branch"`).
- Route `author <-> verifier -> integrator` loops peer-to-peer:
  - Author finishes a slice -> posts `@verifier` with branch/commit/checks `#seq` (do NOT tag `@coordinator`).
  - Verifier inspects diff/tests -> posts defects directly to `@author` (author fixes only its own files; **0 file overlap** across concurrent authors) or hands verified branch `#seq` to `@integrator` if one is active.
  - Tag `@coordinator` only when the verified deliverable is ready to land, a blocker requires coordinator action, or no next peer exists.

### Pattern 4 — Warm `fork`, `waiting` Reuse & Homogeneous `tasks` / `n` Shards

- **Warm `fork`:** Pass `swarm{action:"add", name:"<worker>", fork:"<member>", brief:"..."}` (or `fork:"coordinator"`) when a follow-up or split task benefits from an existing member's warm conversation history instead of starting cold.
- **Warm `waiting` reuse:** Keep finished workers idle (`waiting` costs 0 tokens) across waves or phases instead of calling `kill` between waves; reuse them via `@worker` `#seq` and call `swarm{action:"kill"}` only after their final track lands.
- **Sharded groups:**
  - `tasks: ["slice-a", "slice-b", ...]` spawns `<name>-1`..`<name>-<len(tasks)>`, pairing each worker with its slice target and shared brief.
  - `n: <count>` spawns `<name>-1`..`<name>-<n>` homogeneous copies sharing one role and brief when parallel identical capacity is needed.

### Pattern 5 — In-Place Quota / Model Switch

- On quota exhaustion, capacity error, `[quota]` low-quota warning, or explicit user request, switch a `waiting` worker (or yourself when `name` is omitted or your own name) **in place**:
  ```text
  swarm{action:"model", name:"<worker>", model:"<model-id>"}
  ```
- **Never** `kill` + `add` as a substitute for switching models — `swarm{action:"model"}` preserves the worker's full conversation and resumes unfinished work.
- Always state why to the user; never switch models silently.

## 3. Role-Based Model Config & Workspace Isolation (Patterns 6–7)

### Pattern 6 — Role-Based Model Config (`tdq-config.json` `swarm.role_models`)

Inspect effective settings via `tdq config show --json` (backed by `tdq-config.json` `swarm.role_models` and `agents.model_ladder`).

| Role key | Default `swarm` model policy | Notes |
|---|---|---|
| `worker`, `worker_complex`, `integrator` | `gemini-4-hydrogen-xhigh` | Primary Swarm workers (research, architecture, coding, deep QC) always default to `gemini-4-hydrogen-xhigh` |
| `explorer`, `monitor` | `gemini-4-hydrogen-high` | Scale `low`/`medium` adaptively for light recon or `monitor` pings |
| `planner`, `plan_verifier`, `qc_tester`, `redteam_reviewer` | `inherit` (omit `model`) | Inherits coordinator model; escalate (`neon` -> `carbon`) only after 2 consecutive failures or user approval |

- **Precedence:** Explicit user model choices and Plan `## Phân bổ Model & Effort` <!-- i18n-allow: canonical Plan section --> override defaults.

### Pattern 7 — Workspace Isolation (`branch` vs `inherit`) & Untracked `docs/tdq/` Caveat

| Worker kind | `workspace` arg | Rule |
|---|---|---|
| Concurrent code/doc authors | `"branch"` (**never** `"share"`) | Isolated git clone; coordinator lands (`check`/`merge`/verify) **before** `kill` |
| Readers, explorers, verifiers, `monitor`, single `integrator` | `"inherit"` | Read-only or single-writer inspection against coordinator workspace |

- **Untracked `docs/tdq/` caveat:** `workspace:"branch"` creates an isolated git clone from tracked repository state, so **untracked files — including `docs/tdq/state.json` and active `docs/tdq/{brief,spec,plan}/` documents — do NOT exist inside branch worktrees**.
- **Real `WORKTREE:` path guard (`pre_tool_use`):** Hooks block `workspace:"share"` whenever no external `^WORKTREE:` packet path exists, and auto-rewrite `"inherit"` to `"branch"` ONLY when the brief contains a real `^WORKTREE:` path outside the coordinator workspace (plain-text mentions without real packet paths remain `"inherit"`).
- **Ready-Queue & opt-in `--reuse` pool:** Default `team.max_parallel_branches = 6` (`tdq config show --json`); land finished `[done]` branches as they arrive and backfill ready tasks immediately instead of waiting for global wave barriers. If `open`/`merge --reuse` is enabled, reclaim `_pool/` slots via `tdq team sweep --clean` (add `--force-clean` if ignored caches block removal; prefer it over hand-written `git clean -fdx` shell loops) before `phase=qc`.
- **Plan pre-approval for uninterrupted Swarm E2E:** Declare `git:worktree-clean`, `git:worktree-reset`, and any needed `mcp:<server>` (`mcp:<server>::<tool>`) keys upfront in Plan `## Quyền lệnh bảo vệ` <!-- i18n-allow --> (`## Protected Operations`). Grants stay bound to `implement|qc` and `ops_section_sha256` on the coordinator, while branch subagents remain blocked from Tier-2 Git ops.
- **Brief rule:** Every branch worker's brief MUST be self-contained: include exact target file paths, interfaces/contracts, verification commands, or `#seq` board references. Never instruct a `branch` worker to read `docs/tdq/spec/...` or `docs/tdq/plan/...` from disk.
- **Cleanup rule:** `kill` is permanent and deletes `branch` workspaces. Keep reusable workers `waiting` across waves, land and verify every worker's commit before calling `kill`, and kill all helpers before closing the session.

## 4. Swarm UI Overview, Quiet Close & Safety Rules (Pattern 8)

### `swarm_pane` Overview (`plan.json`)

After spawning the initial workers, write `<appData>/brain/<conversation-id>/.system_generated/swarm/plan.json`:

```json
{
  "goal": {"title": "Ship TDQ Swarm integration docs", "line": "Author orchestration guide, verify i18n, and land."},
  "tasks": {"w1-doc": "Author swarm orchestration reference"},
  "threads": [
    {
      "id": "t-docs",
      "title": "Swarm orchestration guide",
      "goal": "Self-contained reference synced across plugin and skills.",
      "tasks": ["w1-doc"]
    }
  ]
}
```

- `goal.title`: 4–8 words; `goal.line`: at most 12 words.
- `tasks`: map each worker name to a few-word description.
- `threads`: 1–6 groups organized by **delivered outcome** (never by agent); every worker belongs to a thread.
- Update `plan.json` **only** when adding workers, moving work, or changing the goal — never put status, blockers, or asks here (those live on the board).
- **Hook safety (`[TDQ:APPROVE]`):** In `analyze` or `investigate`, TDQ write hooks (`[TDQ:APPROVE]`) may block external writes outside `docs/`. If writing `plan.json` is blocked by a hook, **skip it gracefully** — NEVER bypass hooks or disable guards.

### Visual Timeline (`Screenshot:`)

Only for requests with visible UI/layout/visual changes (skip for backend, infra, data, or docs):
- Instruct screenshot-taking workers to save full-window captures (consistent screen, size, and theme; no crops or diffs) inside the **worker's own** `<appData>/brain/<conversation-id>/` directory.
- Flag each milestone screenshot on its own line in the board post:

```text
Screenshot: <absolute path> | <what changed, <= 10 words>
```

### Monitor Hygiene, Quiet `[done]`, & Swarm Board Link

- **Watchdog hygiene:** Pair opted-in Swarm runs with `swarm_monitor` (adaptive light model) or a self-canceling `schedule` watchdog (`180-240s`, `TimerCondition: "any"`) before `swarm_wait` to prevent silent stalls; do not spawn a `swarm_narrator` unless the user explicitly asks (`swarm_pane` Overview replaces it).
- **Do NOT reply to `monitor` nudges** unless resuming stuck work; replying wakes unnecessary turns.
- **Quiet close:** Close completed work with **one plain line** `[done] <summary>` (no `@` ping when closing quietly so idle agents are not woken).
- **User-facing board link:** End user replies during/after a `/swarm` run with the board link on its own line:

```markdown
[Open the Swarm UI](sidecar://swarm/swarm_board/?auto_open=false)
```

## 5. Self-Check

- [ ] Swarm stayed strictly opt-in (no unprompted `swarm` calls; never asked on Fast Path).
- [ ] `state.json` kept `implement_mode = "subagent"` (no new `VALID_MODES` value).
- [ ] Concurrent authors used `workspace:"branch"` with self-contained briefs (no reliance on untracked `docs/tdq/`).
- [ ] All branches landed/verified before `kill`; `i18n_check.py` exits `0` on reference doc edits.
