# Build Execution, Quality Ladder & Team Doctrine

> Goal: run approved plans end-to-end (`implement -> qc -> report`) in one continuous turn with clean code and verified TDD.

## 1. Continuous One-Turn E2E Law (`implement -> qc -> report`)

- Enter `implement` in the same turn plan and mode settle. Never end a turn while plan tasks or QC items remain open.
- Run **`implement -> qc -> fix (<= 3 rounds) -> report`** continuously without stopping to ask `"shall I continue?"` or `"proceed to QC?"`.
- Rust `Stop --deep-only` enforces continuation up to `streak <= 2` across `implement` and `qc` (including `- [ ] Q...` DoD boxes).
- **Plan Pre-Approved Protected Ops:** Declare `git:worktree-clean`, `git:worktree-reset`, or `mcp:<server>` (`mcp:<server>::<tool>`) upfront in Plan `## Quyền lệnh bảo vệ` <!-- i18n-allow --> so `implement -> qc` runs uninterrupted. Approval binds to the active request, `implement|qc` phases, and `ops_section_sha256` (auto-expires at `report`; editing the ops section revokes the grant fail-closed).
- Tick tasks live: `[ ]` -> `[~]` (only 1 leader task `[~]` at once, before editing) -> red test -> code -> green -> `[x]` immediately. Never batch ticks (`ANTI-4`).
- Report live progress pulse on every plan tick or task split (`[TDQ:PROGRESS]`): state exact `done/total` tasks, newly split/added tasks (if any), and remaining tasks in 1 concise line to chat.

### The 4 Closed `pause --loai` Kinds (Sole Legal Mid-Run Stops)

Run `tdq state pause --loai <kind> --ly-do "<why>"` ONLY for these 4 kinds, explain to the user, and clear via `tdq state resume`:

| Kind | Exact activation condition |
|---|---|
| `mat-truy-cap` | Lost access, network, permission, or broken tool/machine with no safe agent workaround |
| `pha-huy` | Destructive or hard-to-undo action beyond a local commit (data deletion, DB schema, breaking public API, push/publish) |
| `dau-vao-user` | Secret, credential, payment input, or adding/dropping a Spec `§2` deliverable that only the user holds |
| `tran-qc` | QC fix loop exhausted its 3-round ceiling (`QC3.x` failed) |

- **Numeric threshold slips (`lech add`):** Unreachable Spec `§6` thresholds are NEVER pauses. Apply the `§6` fallback, run `tdq state lech add --q Qn --nguong "..." --do "..." --chon "..." --ly-do "..."`, mark `PASS (lệch, chờ duyệt)` <!-- i18n-allow -->, and continue to `report`.
- **Technical blockers:** When a reversible technical option exists within Spec `§2`, take it, log 1 decision line in `docs/workinglog/<today>.md`, and proceed. Only blocker-clearing local commits are allowed mid-run (never push; list them in Report).
- **`tdq-implementer` `STATUS: blocked`:** After 2 failed retries, workers stop with `STATUS: blocked` and `file:line` diagnostics. Never ask the user or resend the same prompt: diagnose via `tdq-explorer`/diff/logs, adjust `Chạm:` <!-- i18n-allow --> or contracts, escalate model tier, or finish inline.

## 2. 7-Rung `TDQ:GON` Ladder, Intentionality & 5 SOLID Checks

Apply two ordered passes: **Pass 1 (`TDQ:GON` existence)** first, then **Pass 2 (SOLID shape)** on surviving code. **"Make it run first, refactor after."**

### 7-Rung `TDQ:GON` Ladder ("Build Less Than Asked")

Climb top-down and stop at the first rung holding without breaking the complexity floor:

1. **Need to exist?** Skip speculative/inferred wrappers or abstractions and state why in 1 line.
2. **Already in codebase? (Search Before Creating):** Call `LSP` `find_symbol` (name + 2 synonyms), then Graphify graph query or `Grep`. Creating near a match requires `Tạo mới thay vì dùng <path> vì <reason>` <!-- i18n-allow --> in the plan.
3. **Standard library:** Use stdlib instead of custom helpers.
4. **Native platform feature:** Prefer DB constraints, CSS, or shell builtins over custom glue.
5. **Installed dependency:** Reuse existing dependencies; never add a package for a few lines.
6. **Readable one-liner:** Keep inline only when readable and within the complexity floor.
7. **Minimal new code:** Write the smallest clean code (`<= 50` LOC/function) that passes tests.

### Complexity Floor, 3 Intentionality & 5 SOLID Checks

- **Complexity Floor (no escape hatch):** `Cyclomatic <= 10`, `Cognitive <= 15` (`<= 25` for C/C++/Obj-C). Split exceeding functions rather than widening limits.
- **3 Intentionality Checks:** (1) Names state exact work; (2) Logic is complete (no `TODO`, no empty branches, no swallowed errors, UTF-8 I/O, ISO-8601 stderr `TDQ_LOG=0` toggle); (3) Delete dead code your change created; trace every diff line to the task.
- **5 SOLID Checks (YAGNI-first — no single-use interfaces/strategies):**

| Principle | Actionable check for functions & modules |
|---|---|
| **SRP** | One function/module has one reason to change; separate disk reads from scoring/decisions |
| **OCP** | Add new variants via data tables/constants (`SKILL_LINE_LIMITS`) instead of growing `if/elif` chains |
| **LSP** | Every `return` branch returns the same type and error contract |
| **ISP** | Pass only the exact path or fields needed, never whole config/state blobs |
| **DIP** | Route writes through one shared entry point (`tdq state`), never raw `state.json` edits |

- **Never Simplify Away:** Trust-boundary input validation, data-loss error handling, OWASP checks, accessibility basics, default-on `TDQ_LOG` stderr service, red->green unit test per task, and explicit architectural refactoring (`Chủ đích Refactor & Mở rộng Kiến trúc` <!-- i18n-allow -->).

## 3. Anti-Batch TDD, One-Batch & 5 Mandatory Re-Read Cases

- **Anti-Batch TDD:** NEVER batch `red -> edit -> green` into one turn or shell chain. Observe failing test (`red`) -> edit code -> observe passing test (`green`) -> tick `[x]`. Never batch failure-isolation, destructive git, dependent, or state-lock commands.
- **One-Batch Read-Only Calls:** Batch 2–5 independent read-only calls (`read_file` with targeted `StartLine`/`EndLine`, `rg`, LSP calls) concurrently and inspect every output. Shell `&&` or `;` is sequential, not parallel.
- **5 Mandatory Re-Read Cases:** Always re-read before reasoning or editing if ANY holds:
  1. Context was compacted into a summary.
  2. Previous read used a partial `StartLine`/`EndLine` slice.
  3. File may have changed (edited, regenerated by script/build, touched by subagent/user).
  4. Immediately before editing that file.
  5. Uncertain recall or need an omitted detail.

## 4. `tdq team` Leader Doctrine & Test Scope

Run `tdq team` wave discipline in all modes; in `subagent` mode the leader assigns, audits, merges, and ticks (`[>]` for dispatched tasks; default cap `6` concurrent branches via `team.max_parallel_branches`, `Workspace: branch` only, never `share`):

1. **Assign & Audit (`Step 0`):** Run `tdq team assign` then `tdq team audit`. Default decision is `giao` (delegate), including doc-only `.md`/`.txt` tasks outside `hooks/` and `AGENTS.md`/`CLAUDE.md` when `team.allow_doc_only_file_luat` is `true`. Keeping a task (`tu_lam`) MUST match one closed **`LY_DO_GIU`** group: `phu-thuoc` (blocked by unfinished task), `vung-khoa` (no `Chạm:` <!-- i18n-allow --> paths), `mcp` (`(mcp)` label), `file-luat` (`hooks/`, executable skill scripts, `agents/`, `rules/`, `AGENTS.md`), `hop-dong` (shared contract). Resolve **`HOT FILE`** warnings (`>= 2` tasks editing one path) early by extracting shared interfaces into Wave 1 (`Contract-First`) or serializing shared edits.
2. **Ready-Queue Wave Dispatch:** Run `tdq team wave`, `tdq team open <task>` (add `--reuse` to opt into `_pool/` slots), and `tdq team packet <task>` (injects `TASK`, `CỤM`, `BASE`, `WORKTREE`, `VÙNG FILE`, `TEST`, AST spans, and invariants) <!-- i18n-allow -->. Pipeline ready tasks up to `cap - in_flight` while leader executes `tu_lam` tasks; Symbol-TCAS (`team.tcas_mode = "symbol"`) keeps passive readers in parallel unless mutated symbols overlap.
3. **Check Before Merge (with Check-Cache):** When a worker finishes, run `tdq team check <branch>` (conflict probe + task `Test:`, writing clean SHA/cmd cache) BEFORE `tdq team merge <branch>` (`merge` skips duplicate `Test:` on clean TTL cache hit with matching post-rebase SHAs and `--reuse` returns pooled slots cleanly). On conflict, inspect via `tdq team resolve <task>` without losing edits. Tick `[x]` right after merge and backfill newly unblocked ready tasks.
4. **Pre-QC Cleanup:** Run `tdq team sweep --clean` (or `tdq team sweep --clean --force-clean` when ignored build/venv artifacts block cleanup; prefer `--force-clean` over hand-written `git clean -fdx` shell loops) BEFORE `tdq state set phase=qc` (`tdq state` blocks `phase=qc` while worktrees remain open and reclaims `_pool/` slots; `--force-clean` enforces a secret denylist).
5. **Investigation Shards:** For `work_kind=investigate` (`no_worktree`), workers run `tdq team evidence add --slug <slug> --shard <id> --claim "..." --source "file:line"` and leader merges via `tdq team evidence merge`.
6. **Test Scope:** Run `tdq test vung-cham` (touched module + blast radius) per task during `implement` and individual fix rounds. Run `tdq test tron-bo` (full suite) and `tdq test smoke-e2e --changed` (`< 60s`) at `QC-F1` and after the final fix round.

### Opted-in Antigravity Swarm Sessions (`references/swarm-orchestration.md`)

- **Schema & Worktree Discipline:** Keep `implement_mode = "subagent"` in `state.json` (zero schema change), spawn concurrent writers with `workspace:"branch"` (never `"share"`; `"inherit"` is rewritten to `"branch"` only for real `WORKTREE:` packet paths), coordinate via `#seq` board refs, and pair `author <-> verifier` (`-> integrator`) peers with `workspace:"inherit"`.
- **Warm Reuse, Land Before Kill & Pre-QC Sweep:** Keep idle workers `waiting` across waves instead of premature `kill`; verify and land all worker branch commits before calling `swarm{action:"kill"}`, and run `tdq team sweep --clean` (add `--force-clean` if ignored files remain, rather than raw `git clean -fdx` loops) before transitioning to `phase=qc`.
