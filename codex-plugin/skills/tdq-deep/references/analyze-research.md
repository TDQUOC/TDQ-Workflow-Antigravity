# Analyze, Resource Audit & Research Anytime

> Goal: leave `analyze` (and any `spec`/`plan` unknown) with zero guesswork and verified codebase evidence.

## 1. Prompt Decomposition & Existing Resource Audit

1. Decompose the user's prompt first: extract exact goal, hard constraints, affected domains, and open unknowns.
2. **Working Memory & Axis-2 Routing:** Load lazy memory on `init`/`analyze` via `tdq memory show --digest [--domain <id>]` (`<= 400` chars; `0 B` idle; `Prompt > kien-truc > Spec > Memory`). Route domain/persona via `tdq domains route --prompt "<ask>" [--persona "<role>"] --json` across 12 packs (`tdq domains synthesize` for `custom-persona`; [expert-personas.md](expert-personas.md)), persisting `<= 3` `diagnostic_probes` in `.tdq-runtime/domain-probes.json`. Run `B3` discovery ([product-discovery.md](product-discovery.md)) after `B0`/`B1` and surface the B3 Mirror before plain-chat discovery (never call `ask_question`).
3. Classify work kind: feature/refactor (`build`), multi-module/non-code (`investigate`), or broken behavior (`bug` -> Section 4). Non-code analytical scripts run inside `docs/tdq/artifacts/<slug>/` while `src/` stays locked.
4. Audit existing project resources before proposing any design:
   - Read `docs/kien-truc.md` completely if present. If missing, draft 4 sections from directory layout, `graphify god-nodes`, and build configs:
     `## Tầng` (layers), `## Luật gọi` (forbidden edges), `## Hub` (top 5 connected nodes), `## Đã chốt` (settled decisions). <!-- i18n-allow -->
   - Mark draft architecture lines as suggestions until user-settled. Modifying any `Hub` node requires explicit declaration in plan `Chạm:` <!-- i18n-allow: canonical plan field -->.
   - Read recent `docs/tdq/{brief,spec,reports}/` touching the same module, plus build/lint configs (`Cargo.toml`, `pyproject.toml`, `package.json`, `tdq-config.json`).

### Step B0: Capability Inventory (`tdq skill --match`)

Run `tdq skill --match "<task>" --files <paths> --json` (fallback: `py -3 -B -X utf8 "${PLUGIN_ROOT}/scripts/skill_inventory.py" --loc "<keywords>"`).
Suspect a missing match -> re-run with `--tat-ca`, then sweep visible built-in skills in context.

Record results in the brief under `### Năng lực dùng được` <!-- i18n-allow: canonical brief subsection --> using only 3 verdicts:

| Verdict | When to assign | Downstream effect |
|---|---|---|
| `DÙNG` | Domain fits or verdict is uncertain ("in doubt -> USE") | Copied to Spec `§3b` + 5-field plan contract (`Dùng/Để/Ra/Kiểm/Không dùng cho`) + QC `Kiểm` <!-- i18n-allow --> |
| `NỀN` | Running TDQ framework skill itself (`tdq-*`) | Copied verbatim to Spec `§3b`, no plan contract needed <!-- i18n-allow --> |
| `KHÔNG` | Matches 1 of 4 closed rejection reasons below | Copied verbatim to Spec `§3b` (merge identical reasons into summary row) <!-- i18n-allow --> |

Closed rejection reasons (inventing a 5th reason fails `doc_lint` R8):
1. `khác lĩnh vực` — outside the request's domain. <!-- i18n-allow -->
2. `spec §3 đã chọn cách khác tốt hơn` — name the chosen alternative. <!-- i18n-allow -->
3. `thiếu quyền/công cụ skill đó cần` — host lacks required tool/permission. <!-- i18n-allow -->
4. `user đã cấm` — user explicitly forbade it. <!-- i18n-allow -->

## 2. 3-Dimension Survey Triangle

Select the first search layer by query type instead of blind sequential scanning. Read targeted wide ranges (`100–300` lines) per `soul.md`.

| Dimension & Layer | When to use first | Exact tools & guardrails |
|---|---|---|
| **1. Structural Depth (`LSP`)** | Callers, safe renames, definitions, types, file AST outlines | `start_lsp` (explicit `root_dir` + `language_id`; open 1 file first for TS/JS), `list_symbols`, `find_references`, `go_to_definition` |
| **2. Targeted Sweep (`Grep`)** | Exact tokens, literals, UI text, routes, config keys, `tests/`, `docs/` | Targeted `grep_search` / `rg` on candidate directories or after `LSP` symbol lookup |
| **3. Blast Radius (`Graphify`)** | Cross-module impact, vague concepts, 2-hop dependents | Run `tdq graphify query "<term>"` or `tdq graphify status` (`.graphifyignore` skips `tests/` and `docs/`) |

Guardrail on `blast_radius`: prefer `find_references` or targeted `Grep` / Graphify graph queries. Call `blast_radius` only on `<= 3` files with `scope="exported"` and `include_transitive=false`.

Record discovered files in the brief touch table:

<!-- i18n-allow: canonical brief touch table template -->
```markdown
| Vùng file chạm | Phát hiện qua lớp nào (Grep/LSP/Graphify) | Tác động & quan hệ |
|---|---|---|
| `path/to/file` | `LSP` `find_references` + `Grep` + `Graphify` | Caller/contract impact summary |
```

## 3. Research Anytime (`analyze`, `spec`, `plan`)

Research is valid across `analyze`, `spec`, and `plan`. Whenever an unknown library, API, spec detail, or multi-module question appears, investigate immediately before guessing.

- **Codebase 3-tier + read-only `tdq-explorer` in any phase:** Launch read-only `tdq-explorer` subagents (`analyze`, `spec`, `plan`) for parallel reconnaissance. Workers never edit source, tests, specs, plans, or state. They write detailed findings to `docs/tdq/artifacts/<slug>/` or `docs/tdq/research/<slug>.md` and return a `<= 1,500`-char digest (`path:line — symbol — note`).
- **Multi-route external web search:** Use `tavily-primary` (`tavily_search` -> `tavily_extract` -> `tavily_map`/`crawl`) first. If Tavily MCP is unavailable or fails, fall back directly to `search_web` or official documentation fetches.
- **Query discipline:** Fire 2–4 angled queries (`official docs`, `best practices`, `known issues`, `recent changes`) with `search_depth: "advanced"`. Extract top hits instead of trusting snippets.
- **Dynamic SPAs via Chrome DevTools MCP:** For JS-rendered docs, client apps, or visual DOM inspection, use `chrome-devtools` (`take_snapshot`, console, network; check readiness with `tdq devtool-mcp`).
- **Output contract:** Save synthesized notes (`query -> source URL -> actionable conclusion`) to `docs/tdq/research/<slug>.md` and return a `<= 1,500`-char digest to main context.

## 4. Compact Bug Triage

Apply when the request reports broken behavior, hangs, or unexpected output:

1. **Read logs first:** Check service stderr logs, `docs/workinglog/<today>.md`, and latest test output before forming any hypothesis.
2. **Reproduce:** Run the exact failing command or input. Cannot reproduce -> clarify command, inputs, version, and environment directly in plain chat (never call `ask_question`) before proceeding.
3. **Capture UI state:** For browser bugs, save snapshots/captures inside `docs/tdq/artifacts/<slug>/` until the issue is resolved.
4. **Frame the symptom:** Record exact `symptom`, `file:line`, `trigger condition`, and `blast radius`. Trace Point-of-Commitment vs Manifestation (5 Whys).
5. **Choose lane/kind:** Localized bug (`<= 2` suspect modules, clear repro) -> `work_kind=build` with a failing red test first. Ambiguous multi-layer failure -> short `work_kind=investigate` spike (`<= 10m`), then `tdq state escalate-to-build --by "<user words>"`.

## 5. Express `quick_analyze` Contract

Express (`tdq state init <slug> quick`) merges brief + `# QUICK` mini-plan into `docs/tdq/plan/<slug>.md` (`<= 60` lines) and `1` plain-chat approval gate, never cutting thinking steps.
Keep `phase=analyze` during `quick_analyze`; `tdq state approve quick --by "<choice>"` checks lightweight `R14` (skipping `--type flow` render) and advances to `implement`. Never run `set phase=implement` prematurely.

| Step | Express rule | Skip condition & required trace |
|---|---|---|
| **B1 (Read code)** | **ALWAYS runs** (`LSP -> Grep -> Graphify`, wide reads) | Never skipped; missing B1 fails QC |
| **B0 (Capability inventory)** | Run when touching a directory with no prior report | Skip -> write 1 reason line under `## Phạm vi` (`Bỏ B0: <reason>`) <!-- i18n-allow -->; add `Ước tính sẽ dùng skill: <...>` <!-- i18n-allow --> |
| **B2 (External research)** | Run when external API/library/version unknowns exist | Skip -> write 1 reason line under `## Phạm vi` (`Bỏ B2: <reason>`) <!-- i18n-allow -->; digest `<= 1,500` chars |
| **B3 (L1 Archetype Check)** | Silent 1-pass inline sanity check (`0` extra reads) | Skip `L0`/`A5`; upgrade `full` if `>= 2` missing safety/lifecycle slices or `A2`/`A4` hazard |

Run discovery probes directly in plain chat (never call `ask_question`) whenever any ambiguity or risk branch exists before drafting the mini-plan; auto-upgrade to `full` if `>= 2` open uncertainty branches appear. Only skip interviewing via a verified exemption (`<!-- interview-skip: prd|deterministic|followup — <reason >= 20 chars> -->` + `>= 2` entries under `### Giả định & Bẫy` <!-- i18n-allow -->).

## 6. Canonical 3-Section Brief Template

Write `docs/tdq/brief/<slug>.md` after analysis and interview settle (in `analyze`, before `set phase=spec`):

<!-- i18n-allow: canonical 3-section brief template -->
```markdown
# BRIEF — <Request title>

Ngày: YYYY-MM-DD · Slug: <YYYY-MM-DD-HHMM-slug> · Lane: <full|quick> · Work kind: <build|investigate> · Domain: <id> · Persona: <title>
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Nguyên văn
<User's request verbatim + initial breakdown: goal, explicit constraints, unknowns>

## Hiểu & kiến thức
- Touch table: `| Vùng file chạm | Phát hiện qua lớp nào (Grep/LSP/Graphify) | Tác động & quan hệ |`
- Settled design: chosen approach + why, rejected alternatives + why, research links (`docs/tdq/research/<slug>.md`)

### Năng lực dùng được
<B0 verdict table: DÙNG / NỀN / KHÔNG + 4 closed reasons>

### Phạm vi đã chốt
- B3 & Archetype (<L0..L3, A1..A5>): Core Ask / MVP+ Recommended [Impact|Effort|Risk] / Deferred & Rabbit Holes
- Mặt CHỌN: <picked quality/scope areas>
- Mặt LOẠI: <excluded areas — summarize naturally in Spec §1 NGOÀI phạm vi; move raw paths/flags to §3>
- Bối cảnh: <concrete numbers, target runtime, scale, stage>
- Mức đầu tư suy ra: <lõi|vừa|đầy đủ> — vì <context reason>
(Or: `Vòng scope: BỎ — <reason>` when all 4 Tier-1 triggers are absent)

### Giả định & Bẫy
- <Verified assumption or pre-mortem failure trap checked against codebase>

### Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ/BỎ | <reason> |
| Interview | CÓ/BỎ | <reason> |
| QC độc lập (agent) | CÓ/BỎ | <reason> |

## Hỏi đáp
- Round N (<ISO timestamp>): Substantive question · Options · User's verbatim choice · Settled consequence
(Or verified exemption: `<!-- interview-skip: prd|deterministic|followup — <reason >= 20 chars> -->`)
```
