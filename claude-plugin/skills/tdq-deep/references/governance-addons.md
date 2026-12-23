# Governance Add-ons, Recovery & Companion CLIs

> Goal: cover optional lean audits, knowledge curation, opt-in eval, crash recovery, companion CLIs, and AGY 2.0 model routing.

## 1. `tdq-lean` — Over-Engineering & Technical Debt

One discipline, three read-only modes (`review` on current diff, `audit` across the repo, `debt` for `ponytail:` ledger). Report over-engineering only, never correctness bugs. If nothing applies, output `Lean already. Ship.`.

### The 5 Closed Tags (Mandatory on Every Finding)

| Tag | Meaning |
|---|---|
| `delete` | Dead code or feature built for an unasked use case |
| `stdlib` | Standard library already implements it |
| `native` | Dependency duplicating a platform, DB, CSS, or shell builtin |
| `yagni` | Single-implementation abstraction, interface, or wrapper |
| `shrink` | Identical logic expressed in fewer, clearer lines passing complexity floor |

- **Mode `review`:** Inspect `git diff` (or `git diff <nhanh_goc>...HEAD`), list `L<line>: <tag> <cut>. <replacement>.`, and state net removable lines.
- **Mode `audit`:** Scan whole repo (not diff), rank largest cuts first (`<tag> <cut>. <replacement>. [<path>]`), plus removable dependencies.
- **Mode `debt` (`ponytail:` & `tdq_no.py`):** Record intentional simplifications as `# ponytail: <what>, ceiling: <limit>, upgrade: <trigger>`. Scan markers with targeted Grep; tag entries lacking ceiling or trigger as `no-trigger` (output `No ponytail: debt. Clean ledger.` if clean). Unresolved dependency/install debt is logged idempotently to `docs/tdq/no-phu-thuoc.md` by `scripts/tdq_no.py` (`ghi_no`).

## 2. Knowledge Lifecycle (`knowledge-template`)

Store operational lessons in `docs/tdq/knowledge/<slug>.md` using 4 strict states and mandatory secret screening:

| State | Rules & required metadata |
|---|---|
| `candidate` | Newly harvested or observed lesson; MUST set `auto_policy: false` (never auto-promoted to active rules/prompts) |
| `reviewed` | Human-approved lesson; MUST include `nguoi_duyet`, `ngay_duyet`, and `nguon.evidence` |
| `rejected` | Rejected for inaccuracy or side effects; kept as negative record only |
| `superseded` | Obsolete lesson; MUST set `thay_the` pointing to replacement (effective immediately) |

Legacy files missing YAML frontmatter classify as `legacy_unverified` and never promote automatically.

<!-- i18n-allow: canonical knowledge entry frontmatter and sections -->
```markdown
---
tieu_de: <Short title>
trang_thai: candidate | reviewed | rejected | superseded
nguon:
  request: <slug>
  commit: <sha>
  evidence: <path/to/qc-or-test>
pham_vi: <target files or scope>
nguoi_duyet: <reviewer if reviewed>
ngay_duyet: <ISO timestamp if reviewed>
thay_the: <replacement path if superseded>
auto_policy: false
---
# <Title>
## Ngữ cảnh và vấn đề · ## Nguyên nhân gốc rễ · ## Quy tắc áp dụng · ## Bằng chứng kiểm chứng
```

Repo-level governance helpers (available under repo `scripts/`):

```bash
py -3 -B -X utf8 scripts/tdq_knowledge.py check docs/tdq/knowledge/
py -3 -B -X utf8 scripts/tdq_harvest.py scan|list|approve|reject
```

Secret screening rejects API keys, private keys, bearer tokens, and generic secrets without echoing raw values.

## 3. Opt-In Eval (`eval-enable`, `tdq_eval.py`, `tdq_skill_eval.py`)

- **Strictly opt-in:** Never launch or propose eval unsolicited. Report `eval: chưa kích hoạt (opt-in)` <!-- i18n-allow --> unless the user requests eval.
- Activate only after explicit user consent: `tdq state eval-enable --by "<user words>"`.
- Run isolated evaluations via repo-only `scripts/tdq_skill_eval.py {plan|check|run|report}` or `scripts/tdq_eval.py {setup|run|score|preflight|report}`: isolated temp `workspace`/`home`, balanced `AB`/`BA` repetitions, streaming SHA-256 transcripts, per-`(host, model)` cell metrics (`trigger_accuracy`, `outcome_quality`, `efficiency_metrics`), and deterministic verdicts (`KEEP`, `TRIM`, `DROP`, `INCONCLUSIVE`).

## 4. Crash & Drift Recovery (`tdq_checkstatus.py`)

Use when a session crashed, context compacted/lost, machines switched, or another worker left state out of sync:

- **Disk is truth; `state.json` is only the claim.** Never run `tdq state init` or `reset`, and never delete/overwrite existing `brief`/`spec`/`plan`/`qc`/`report` files.
- **Case `D1` protection:** If `state.json` is missing, corrupt, or `idle` while `docs/tdq/{spec,plan}/` holds an unfinished request, STOP and ask the user to rebuild state — never treat `D1` as a fresh project.
- **3-step recovery:**
  1. Run read-only repo check `py -3 -B -X utf8 scripts/tdq_checkstatus.py report` (add `--json` for machine output) to inspect drift codes `D1..D12` (`ok`, `canh-bao`, `chan`).
  2. Print the 6-section output verbatim and ask the user for **one nod** before running any fix (`CẦN USER QUYẾT` <!-- i18n-allow --> -> STOP without guessing).
  3. After user approval in chat, execute only `tdq state set|approve` commands in order, re-run `report` until `TIẾP TỤC ĐƯỢC` <!-- i18n-allow -->, and resume the exact phase (`[>]` merges, `[~]` task).

## 5. Companion CLI Pointers & AGY 2.0 Model/Effort Ladder

| Command | Purpose & exact usage |
|---|---|
| `tdq memory` | `show [--scope project\|user\|all] [--domain <id>] [--digest]`, `remember --key <k> --summary "<text>" [--pin]`, `forget <k>`, `compact` (`0 B` idle, PII/secret sanitizer, settled-only harvest on `tdq finish`) |
| `tdq domains` | `list`, `route --prompt "<ask>" [--persona "<role>"]`, `synthesize --role "<role>"`, `check-transition`, `check-edit`, `validate`, `init-pack` (12 domain packs + `custom-persona` + P1 lock) |
| `tdq devtool-mcp` | Check Chrome DevTools MCP (`port 9222`); `py -3 -B -X utf8 "${PLUGIN_ROOT}/scripts/tdq_devtool_mcp.py" setup\|launch` |
| `tdq bench` | `gen-plan`, `calibrate`, `simulate --plan <plan> --thuc-do <json> --he-so-agent 1.5`, `scan` (`T_main` vs `T_team`) |
| `tdq config` | `show [--json]`, `max-qc [--json]` (effective `p0`/`p1`, `ultra_max_subagents`, `model_ladder`, `swarm.ask_on_open`, `swarm.role_models`) |
| `tdq lease` | `status [--lease-id <id>]`, `reclaim` (manage sidecar locks in `docs/tdq/leases`) |
| `tdq_readiness` | Library module (`scripts/tdq_readiness.py`) for input-digest static probe cache (`mode=off\|auto`; `tdq readiness` CLI is a no-op stub) |

### AGY 2.0 4-Tier Model & Effort Ladder (`tdq-config.json`)

Agents keep `model: inherit` as baseline. Override per task complexity (`invoke_subagent` `Model` or `swarm` IDs) while honoring user overrides in Plan `## Phân bổ Model & Effort` <!-- i18n-allow -->:

| Tier | Family | `invoke_subagent` | `swarm` Model + Effort IDs | Best suited for |
|---|---|---|---|---|
| **1** | `gemini-3.8-flash` | `flash` / `flash_lite` | `gemini-3.8-flash-{low,medium,high}` | Fast read-only reconnaissance (`tdq-explorer`), simple file reads |
| **2** | `gemini-4-hydrogen` | `inherit` | `gemini-4-hydrogen-{low,medium,high,xhigh}` | Standard implementation (`tdq-implementer`), build/refactor fixes |
| **3** | `gemini-4-neon` | `inherit` / `pro` | `gemini-4-neon-{low,medium,high,xhigh}` | Deep reasoning: Rust/hooks, `tdq-reviewer`, `tdq-qc-tester` (`ultra`), RCA |
| **4** | `gemini-4-carbon` | `pro` | `gemini-4-carbon-{low,medium,high}` | Security audits and auto-escalation after 2 consecutive failures |

- **Opted-in Swarm Defaults:** Opted-in Swarm sessions resolve role defaults from `tdq-config.json` `swarm.role_models` (`gemini-4-hydrogen-high`/`xhigh` for `worker`, `worker_complex`, `explorer`, `integrator`, `monitor`; `inherit` for `planner`, `plan_verifier`, `qc_tester`, `redteam_reviewer`) and follow `references/swarm-orchestration.md`.
