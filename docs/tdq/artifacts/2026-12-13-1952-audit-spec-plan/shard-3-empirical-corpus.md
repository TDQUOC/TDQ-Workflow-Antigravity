# Shard 3 — Empirical Corpus, Redundancy, Timing & Fidelity Audit (TDQ v2.6.1)

**Auditor:** `corpus-data-auditor` (Read-Only Empirical Audit)
**Date:** `2026-12-13` · **Baseline Repo:** `TDQ-Workflow-Antigravity` (`ff64d588`, v2.6.1)
**Datasets Audited (`[Verified]`):**
- `docs/tdq/spec/*.md`: **N = 221** Specs (`2026-07` through `2026-12-13`)
- `docs/tdq/plan/*.md`: **N = 298** Plans (`2026-07` through `2026-12-13`; **220** paired with a Spec, **78** without paired Spec [mostly `quick` lane])
- `docs/tdq/brief/*.md`: **N = 271** Briefs (`2026-08` through `2026-12-13`)
- `docs/tdq/qc/*.md`: **N = 217** QC Reports (`2026-07` through `2026-12-13`)
- `docs/tdq/reports/*.md`: **N = 232** Final Reports (`2026-07` through `2026-12-13`)
- `docs/tdq/timing.jsonl`: **N = 233** telemetry records (`230` unique slugs, `3` duplicate slugs; `140` `schema_version=1`, `93` `schema_version=2`; `172` `full`, `61` `quick`)
- `docs/tdq/STATE.md` & `git log --oneline -n 80`

> **Methodology Note:** Every count, median, p75, p90, and case-study citation below comes directly from read-only `python3 -B` corpus scripts and direct inspection of the `.md` / `.jsonl` artifacts. In `2026-07` (`10` Specs, `11` Plans), bootstrap files exist prior to `2026-08`; Section 1 reports `2026-07` separately alongside `2026-08..10` AND combined `2026-07..10` so no files are silently dropped.

---

## Executive Summary (Key Empirical Findings)

1. **The "Prose Bloat Paradox" (`[Verified]`):** Between `2026-08..10` (`pre-v2`) and `2026-12-08..13` (`v2.4.2–v2.6.1`), median **Spec word count grew +151%** (`2,018.5 -> 5,074.5` words) and **Full-lane Plan word count grew +194%** (`1,645.0 -> 4,833.0` words), while **task counts actually dropped/stabilized** (`15.0 -> 12.0` tasks/plan) and **lines-per-task doubled** (`9.9 -> 20.0` lines/task). Yet as Specs & Plans got 2.5x–3x wordier with 100% Ownership Maps and 100% EARS, **QC Round 1 failures climbed rather than fell**: Plan `QC vòng 1 — fix` presence rose from `23.3%` (`2026-08..10`) → `33.8%` (`2026-11`) → `66.7%` (`2026-12-01..07`) → `75.0%` (`2026-12-08..13`), and **manual audit of QC reports shows `14 / 15` (`93.3%`) of the most recent Deep requests failed QC Round 1**.
2. **Severe 2x–3x Paraphrased Redundancy (`[Verified]`):** Across the 15 most recent paired Deep requests (`Brief + Spec + Plan`), the pre-code triad totals a median of **`9,867` words** (`p75=11,351.5`, `p90=12,161.6`, max `13,576`). **`56.9%`** of unique content tokens appear in `>= 2` documents and **`26.7%`** appear in all 3 (`B->S` token containment **`86.4%`**, `S->P` **`65.5%`**, `J(S,P)=0.510`). Exact 4-gram overlap is only `6.7%` (`>= 2` docs), proving the LLM wastes massive generation budget **paraphrasing** the same scope, skill tables, Before/After tables, risks, and DoD checklists 2–3 times across Zone-1/Zone-2 prose.
3. **Pre-Code Overhead Dominates Build Time (`[Verified]`):** Across `N = 143` complete `full`-lane builds in `timing.jsonl`, pre-code wall-clock time (`analyze + spec + plan + mode`) consumes a median of **`37.2 min`** (`p75=76.8m`, `p90=216.0m`) — **more time than `implement` itself** (median `28.4 min`). Pre-code accounts for **`32.5%`** (med; `p75=50.9%`, `p90=75.7%`) of non-idle wall-clock time, **`45.2%`** (med; `p75=68.0%`) of active `(Pre + Implement + QC)` time, and **`35.1%`** (med; `N=42`) of pure active model seconds (`model_giay`).
4. **QC Failures Are Overwhelmingly Edge-Case / Security / Mirror-Hygiene Bugs, Not Missing Prose (`[Verified]`):** Across the `14` failed QC Round 1 Deep requests, **`85.7%` (`12/14`)** failed due to missed security/parity/runtime edge cases caught by Red-Team or tests, **`64.3%` (`9/14`)** due to mirror/packaging/lint hygiene (`token-budget.json`, `.pyc`, `R5`/`R13`/`R17`/`i18n`), **`50.0%` (`7/14`)** due to Plan grounding/test-update misses, and **`28.6%` (`4/14`)** due to direct Spec omissions. Meanwhile, `lech_spec` was recorded in only **`2/15` (`13.3%`)** recent Deep runs (`8/217 = 3.7%` corpus QC files), while **`5/13` (`38.5%`)** of `"0 deviation"` runs exhibited concrete silent drift between Spec and Final Report/QC.

---

## 1. Size & Bloat Trend Across Eras (`N = 221` Specs, `N = 298` Plans, `N = 271` Briefs)

### 1.1 Spec Corpus Evolution (`docs/tdq/spec/*.md`, `N = 221`) `[Verified]`

Note: `10` bootstrap Specs exist in `2026-07` (`1` Spec `2026-10-14-1242-nghien-cuu-vision-test-loop` has no paired Plan). Words are whitespace-delimited (`len(txt.split())`).

| Era | N | Lines `med / p75 / p90` (min–max) | Words `med / p75 / p90` (min–max) | `§1c` | `§2b` | `§2c` | `§3c` | `§3d` | `EARS` in Spec |
|---|---|---|---|---|---|---|---|---|---|
| `2026-07` (bootstrap) | 10 | `136.5 / 173.2 / 212.2` (`87–394`) | `1,725.5 / 2,319.5 / 2,835.1` (`1,201–5,158`) | 0% (0) | 0% (0) | 0% (0) | 0% (0) | 0% (0) | 0% (0) |
| `2026-08..10` (pre-v2) | 130 | `151.0 / 179.8 / 213.7` (`70–465`) | `2,018.5 / 2,478.2 / 3,250.2` (`902–9,358`) | 0% (0) | 63.8% (83) | 7.7% (10) | 7.7% (10) | 7.7% (10) | 0% (0) |
| *Combined `2026-07..10`* | *140* | *`150.0 / 179.2 / 213.7`* | *`1,989.5 / 2,474.8 / 3,250.2`* | *0%* | *59.3%* | *7.1%* | *7.1%* | *7.1%* | *0%* |
| `2026-11` (v2.0) | 68 | `188.5 / 218.2 / 238.0` (`104–265`) | `3,459.0 / 4,243.0 / 4,803.2` (`1,151–5,594`) | 0% (0) | 100% (68) | 100% (68) | 100% (68) | 100% (68) | 4.4% (3) |
| `2026-12-01..07` (v2.1–v2.4) | 9 | `186.0 / 192.0 / 198.4` (`154–224`) | `3,748.0 / 3,963.0 / 4,597.4` (`2,944–5,823`) | 0% (0) | 100% (9) | 100% (9) | 100% (9) | 100% (9) | 0% (0) |
| `2026-12-08..13` (v2.4.2–v2.6.1) | 4 | `199.5 / 229.8 / 241.9` (`167–250`) | `5,074.5 / 5,527.8 / 5,813.5` (`3,657–6,004`) | 25.0% (1) | 100% (4) | 100% (4) | 100% (4) | 100% (4) | 0% (0) |
| **ALL Specs** | **221** | **`165.0 / 199.0 / 233.0`** (`70–465`) | **`2,446.0 / 3,532.0 / 4,521.0`** (`902–9,358`) | **0.5% (1)** | **74.2% (164)** | **41.2% (91)** | **41.2% (91)** | **41.2% (91)** | **1.4% (3)** |

**Key Observations (`[Verified]`):**
- **Density Inflation (`Words/Line`):** Spec line count increased only `+32%` from `2026-08..10` (`151.0`) to `2026-12-08..13` (`199.5`), but **words per Spec jumped `+151%` (`2,018.5 -> 5,074.5`)** — average words/line nearly doubled (`~13.4` to `~25.4` words/line) after `§2c`, `§3c`, `§3d`, and dense Zone-1 + `R14` tables became mandatory in late Oct/Nov 2026 (`2026-10-18` onward).
- **`§1c` Adoption:** Only **`1 / 221` (`0.5%`)** Specs (`2026-12-13-1633-interview-2-0-plain-chat.md`) contains `§1c. Hoàn chỉnh MVP` because `§1c` + `R20` (`A1..A5`) shipped inside `2026-12-11-0127-tdq-jarvis-v25-build` (`v2.5.0`).
- **EARS in Spec vs Plan:** Only `3 / 221` (`1.4%`) Specs ever contained EARS clauses (all 3 in `2026-11-20..25`); EARS moved into Plan per-task blocks instead (`54` Plans), leaving Spec `§1`/`§4`/`§6` without formal EARS stimulus-response syntax.

### 1.2 Plan Corpus Evolution (`docs/tdq/plan/*.md`, `N = 298`) `[Verified]`

Because `78` Plans (`26.2%`) have no paired Spec (mostly `quick`-lane plans from `2026-08..11` plus `2026-12-13-1817-grounded-rec-v261`), Table 1.2a reports **ALL `N = 298` Plans** and Table 1.2b isolates **Full-lane Spec-paired Plans (`N = 220`)** to avoid Simpson's paradox. Task counts exclude `Definition of Done` / rules / boilerplate checkboxes and count phase + `QC*` tasks.

**Table 1.2a — All Plans (`N = 298`, including Quick/No-Spec plans) `[Verified]`:**

| Era | N (Paired) | Lines `med / p75 / p90` | Words `med / p75 / p90` | Tasks `med / p75 / p90` | Lines/Task `med / p75 / p90` | `Ownership Map` | `EARS` | Plan `QC vòng 1` / `QC1.1` | Plan `QC2.1` |
|---|---|---|---|---|---|---|---|---|---|
| `2026-07` (boot) | 11 (10) | `106.0 / 137.0 / 152.0` | `1,478.0 / 1,845.0 / 2,115.0` | `23.0 / 26.0 / 33.0` | `3.8 / 5.5 / 6.1` | 0% (0) | 0% (0) | 36.4% (4) | 9.1% (1) |
| `2026-08..10` | 194 (129) | `92.0 / 149.8 / 203.8` | `1,194.0 / 1,917.2 / 2,498.4` | `9.0 / 18.0 / 25.0` | `10.1 / 13.4 / 18.6` | 0% (0) | 0% (0) | 17.5% (34) | 5.2% (10) |
| *Comb. `2026-07..10`* | *205 (139)* | *`93.0 / 149.0 / 200.2`* | *`1,199.0 / 1,919.0 / 2,479.4`* | *`10.0 / 18.0 / 25.0`* | *`9.9 / 13.3 / 18.4`* | *0%* | *0%* | *18.5% (38)* | *5.4% (11)* |
| `2026-11` (v2.0) | 79 (68) | `172.0 / 217.5 / 272.4` | `3,032.0 / 3,929.0 / 4,895.6` | `8.0 / 11.5 / 15.0` | `19.9 / 23.8 / 28.2` | 54.4% (43) | 50.6% (40) | 31.6% (25) | 11.4% (9) |
| `2026-12-01..07` | 9 (9) | `218.0 / 266.0 / 275.0` | `4,738.0 / 4,910.0 / 5,146.2` | `11.0 / 14.0 / 16.2` | `19.8 / 22.8 / 24.7` | 100% (9) | 100% (9) | 66.7% (6) | 11.1% (1) |
| `2026-12-08..13` | 5 (4) | `227.0 / 251.0 / 264.8` | `4,161.0 / 5,505.0 / 5,578.2` | `11.0 / 13.0 / 15.4` | `19.3 / 20.6 / 21.8` | 80.0% (4) | 100% (5) | 60.0% (3) | 20.0% (1) |
| **ALL Plans** | **298 (220)** | **`119.0 / 181.8 / 243.2`** | **`1,482.0 / 2,595.2 / 4,167.3`** | **`9.0 / 16.0 / 23.0`** | **`12.0 / 18.4 / 23.6`** | **18.8% (56)** | **18.1% (54)** | **24.2% (72)** | **7.4% (22)** |

**Table 1.2b — Full-Lane Spec-Paired Plans Only (`N = 220`) `[Verified]`:**

| Era | N | Lines `med / p75 / p90` | Words `med / p75 / p90` | Tasks `med / p75 / p90` | Lines/Task `med / p75 / p90` | `Ownership Map` | `EARS` | Plan `QC vòng 1` / `QC1.1` | Plan `QC2.1` |
|---|---|---|---|---|---|---|---|---|---|
| `2026-07` (boot) | 10 | `109.0 / 137.0 / 154.5` | `1,540.5 / 1,909.0 / 2,116.0` | `23.5 / 26.5 / 35.7` | `4.1 / 5.7 / 6.3` | 0% (0) | 0% (0) | 40.0% (4) | 10.0% (1) |
| `2026-08..10` | 129 | `130.0 / 170.0 / 236.4` | `1,645.0 / 2,284.0 / 2,904.2` | `15.0 / 20.0 / 26.4` | `9.9 / 12.9 / 16.9` | 0% (0) | 0% (0) | 23.3% (30) | 5.4% (7) |
| `2026-11` (v2.0) | 68 | `183.5 / 227.0 / 274.9` | `3,293.0 / 4,095.8 / 5,032.5` | `9.0 / 13.0 / 15.0` | `20.6 / 24.1 / 28.4` | 63.2% (43) | 58.8% (40) | 33.8% (23) | 13.2% (9) |
| `2026-12-01..07` | 9 | `218.0 / 266.0 / 275.0` | `4,738.0 / 4,910.0 / 5,146.2` | `11.0 / 14.0 / 16.2` | `19.8 / 22.8 / 24.7` | 100% (9) | 100% (9) | 66.7% (6) | 11.1% (1) |
| `2026-12-08..13` | 4 | `239.0 / 256.8 / 267.1` | `4,833.0 / 5,535.5 / 5,590.4` | `12.0 / 14.0 / 15.8` | `20.0 / 21.1 / 22.0` | 100% (4) | 100% (4) | 75.0% (3) | 25.0% (1) |
| **ALL Paired** | **220** | **`149.5 / 202.0 / 260.3`** | **`2,008.0 / 3,174.5 / 4,468.8`** | **`13.0 / 19.0 / 25.0`** | **`12.6 / 19.7 / 24.2`** | **25.5% (56)** | **24.1% (53)** | **30.0% (66)** | **8.6% (19)** |

*(Context: Brief sizes across `N = 271` actually **shrank in lines** from `med=97.0` in `2026-07..10` [N=176] → `75.0` in `2026-11` [N=77] → `61.0` in `2026-12-01..07` [N=9] → `57.0` in `2026-12-08..13` [N=9], with word count median `1,191.0` overall and `1,043.0` in `12-08..13`. Brief stayed compact while Spec & Plan bloated 2.5x–3x.)*

**Key Observations (`[Verified]`):**
- **Per-Task Mini-Spec Bloat (`2026-11-20` Inflection):** `Ownership Map` and `EARS` first appeared in `2026-11-20-0015-trien-khai-plan-v2-planner-spec.md`. Immediately, median `lines_per_task` jumped from `9.9` (`2026-08..10`) to `20.6` (`2026-11`) and stayed `19.8–20.0` in `2026-12`. Median Full-lane Plan words nearly tripled (`1,645 -> 4,833`).
- **False-Negative Caution on `QC vòng 1` in Plans:** As shown in Section 4, `3` failed Round 1 runs in `2026-12` (`2026-12-01-0029`, `2026-12-02-0129`, `2026-12-08-1231`) omitted `QC1.1` from the Plan despite failing QC Round 1. True Round 1 failure in `2026-12` is **`88.9%` (8/9)** in `12-01..07` and **`100%` (4/4)** in `12-08..13`! (Also `2026-08-19-1544-doc-ma-task-co-chu.md` was excluded from `qc1_fix` because its `**QC1.1**` reference was an inline prose example, not a fix task.)

---

## 2. Brief <-> Spec <-> Plan Redundancy (`N = 15` Most Recent Deep Requests) `[Verified]`

**Sample (`N = 15`):** All 15 most recent Deep requests possessing paired Brief + Spec + Plan (`2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2` through `2026-12-13-1633-interview-2-0-plain-chat`; all 15 also have QC & Final Reports). Content tokens are alphanumeric Unicode tokens `>= 2` chars after removing comments and 60 Vietnamese/English structural stopwords.

### 2.1 Aggregate Lexical Overlap & Volume (`N = 15`) `[Verified]`

| Metric | Median | p75 | p90 | Min – Max | Interpretation |
|---|---:|---:|---:|---:|---|
| **Combined Words (`Brief + Spec + Plan`)** | **`9,867`** | `11,351.5` | `12,161.6` | `7,235 – 13,576` | ~13k–18k tokens generated/read before coding |
| Brief Words / Spec Words / Plan Words | `1,316 / 3,963 / 4,738` | `1,494 / 5,194 / 5,187` | `1,818 / 5,660 / 5,497` | `457–2,067 / 2,944–6,004 / 2,858–5,627` | Spec+Plan = `~87%` of pre-code words |
| Token Jaccard `J(Brief, Spec)` | **`0.405`** | `0.445` | `0.480` | `0.222 – 0.505` | High vocabulary overlap despite Zone-1 rewrite |
| Token Jaccard `J(Spec, Plan)` | **`0.510`** | `0.540` | `0.564` | `0.468 – 0.589` | Over half of unique vocab shared |
| Token Jaccard `J(Brief, Plan)` | **`0.354`** | `0.382` | `0.412` | `0.188 – 0.439` | Direct Brief->Plan bleed |
| Containment `Brief -> Spec` (`\|B∩S\|/\|B\|`) | **`86.4%`** | `90.0%` | `90.8%` | `71.9% – 92.9%` | Nearly all Brief concepts are re-stated in Spec |
| Containment `Brief -> Plan` (`\|B∩P\|/\|B\|`) | **`73.7%`** | `77.5%` | `79.6%` | `62.9% – 83.5%` | 3/4 of Brief concepts reappear a 3rd time in Plan |
| Containment `Spec -> Plan` (`\|S∩P\|/\|S\|`) | **`65.5%`** | `70.0%` | `71.2%` | `58.7% – 74.3%` | 2/3 of Spec vocab is restated inside Plan |
| Union Tokens in `>= 2` Docs (`2x+`) | **`56.9%`** | `59.8%` | `60.2%` | `51.4% – 64.4%` | **Over half of all unique concepts appear 2x–3x** |
| Union Tokens in All `3` Docs (`3x`) | **`26.7%`** | `28.1%` | `31.9%` | `14.5% – 35.9%` | Over a quarter appear in Brief, Spec, AND Plan |
| 4-gram Shingles in `>= 2` Docs | **`6.7%`** | `8.3%` | `9.3%` | `4.3% – 9.8%` | Low verbatim copy; **redundancy is paraphrased** |
| Plan 4-grams already in Brief/Spec | **`10.4%`** | `12.1%` | `14.9%` | `7.0% – 15.0%` | ~10% exact 4-word phrase duplication into Plan |

### 2.2 Per-Request Redundancy Table (`N = 15`) `[Verified]`

| # | Slug | Words (`B / S / P = Total`) | `J(B,S)` | `J(S,P)` | `B→S` Tok | `S→P` Tok | Union `>=2x` | Union `3x` |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | `2026-12-13-1633-interview-2-0-plain-chat` | `1,539 / 5,369 / 4,161 = 11,069` | `0.41` | `0.54` | `85.0%` | `65.1%` | `59.8%` | `27.2%` |
| 2 | `2026-12-11-0127-tdq-jarvis-v25-build` | `1,227 / 4,780 / 5,627 = 11,634` | `0.39` | `0.58` | `86.4%` | `74.3%` | `60.1%` | `27.8%` |
| 3 | `2026-12-08-2113-optimize-analyze-spec-plan-p0-p2` | `2,067 / 6,004 / 5,505 = 13,576` | `0.51` | `0.59` | `89.7%` | `69.9%` | `64.4%` | `35.9%` |
| 4 | `2026-12-08-1231-natural-chat-presentation-standards` | `1,043 / 3,657 / 2,858 = 7,558` | `0.40` | `0.48` | `85.0%` | `58.7%` | `56.1%` | `25.4%` |
| 5 | `2026-12-05-2236-plan-preapprove-protected-ops` | `1,447 / 3,963 / 5,119 = 10,529` | `0.46` | `0.50` | `82.7%` | `70.3%` | `56.9%` | `28.3%` |
| 6 | `2026-12-04-1041-tdq-wave-parallelism-upgrade` | `1,462 / 5,823 / 4,738 = 12,023` | `0.41` | `0.50` | `86.6%` | `59.8%` | `57.3%` | `27.8%` |
| 7 | `2026-12-03-2228-swarm-wave-parallelism-rca` | `2,004 / 4,291 / 4,305 = 10,600` | `0.49` | `0.53` | `77.2%` | `65.4%` | `60.3%` | `32.0%` |
| 8 | `2026-12-03-1818-tdq-swarm-integration` | `796 / 3,865 / 3,926 = 8,587` | `0.39` | `0.51` | `90.1%` | `65.7%` | `56.7%` | `24.3%` |
| 9 | `2026-12-02-1329-tdq-desktop-multi-mcp` | `1,525 / 2,944 / 5,255 = 9,724` | `0.43` | `0.50` | `73.4%` | `71.9%` | `54.2%` | `26.5%` |
| 10 | `2026-12-02-0129-research-agent-desktop-computer-use` | `1,237 / 3,748 / 4,064 = 9,049` | `0.40` | `0.47` | `76.1%` | `63.9%` | `54.6%` | `24.0%` |
| 11 | `2026-12-01-1546-restore-tdq-core-behavior` | `1,316 / 3,641 / 4,910 = 9,867` | `0.41` | `0.50` | `71.9%` | `68.4%` | `56.4%` | `26.7%` |
| 12 | `2026-12-01-1116-master-arch-portal-rule` | `495 / 3,166 / 3,574 = 7,235` | `0.29` | `0.47` | `90.7%` | `61.3%` | `51.4%` | `18.4%` |
| 13 | `2026-12-01-0029-chuyen-lenh-sang-rust` | `457 / 3,618 / 4,847 = 8,922` | `0.22` | `0.54` | `89.8%` | `70.2%` | `56.7%` | `14.5%` |
| 14 | `2026-11-30-1607-trinh-bay-tu-nhien-archify` | `600 / 5,018 / 4,192 = 9,810` | `0.25` | `0.55` | `92.9%` | `65.5%` | `57.0%` | `18.6%` |
| 15 | `2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2` | `1,354 / 5,415 / 5,485 = 12,254` | `0.46` | `0.54` | `90.9%` | `65.2%` | `59.8%` | `31.8%` |

### 2.3 Structural Section-Mirror & Ceremony Breakdown (`N = 15`) `[Verified]`

Why do Spec & Plan weigh ~8,700 words combined? Structural decomposition across all 15 pairs reveals exact 2x–3x section mirroring:

1. **Exact Section Pairs Rewritten 2x–3x (Token Jaccard across `N=15`):**
   - **Skill Inventory (`Brief B0/Năng lực <-> Spec §3b`):** `N=10` paired sections, Jaccard **`0.477` med** (`p75=0.560`, `p90=0.670`) — AND then expanded a **3rd time** into Plan `Dùng: / Để: / Ra: / Kiểm: / Không dùng cho:` 5-line task cards (`190` words med = `3.9%` of Plan; e.g., `2026-12-13-1633` had `7` rows in Brief B0 → `7` rows in Spec `§3b` → `7` 5-line `Dùng:` blocks in Plan).
   - **DoD Table (`Spec §6 <-> Plan Definition of Done`):** `N=15`, Jaccard **`0.439` med** (`p75=0.489`, `p90=0.622`; backtick test commands Jaccard `0.204` med / `0.493` p90). Every `Q1..Qn` row in Spec `§6` (`6/6`, `8/8`, `11/11`) is rewritten verbatim/near-verbatim in Plan `## Definition of Done` (`349` words med = `7.3%` of Plan).
   - **Before vs After (`Spec §2c <-> Plan Thiết kế Trước vs Sau`):** `N=15`, Jaccard **`0.407` med** (`p75=0.433`, `p90=0.462`; `213` words med = `4.5%` of Plan) — AND then restated a **3rd time** inside every Plan task's `Trước → Sau:` sub-bullet!
   - **Roadmap (`Brief Lộ trình <-> Spec §1b`):** `N=10`, Jaccard **`0.319` med** (`p75=0.681`, `p90=0.790`). Notice normalized headings `Mục lục` (`15/15`) and `Lộ trình` (`10/15`) repeat across docs.
   - **Scope (`Brief Phạm vi/B3 <-> Spec §1`):** `N=14`, Jaccard **`0.290` med** (`p75=0.327`) — lower raw Jaccard solely because Spec `§1` translates Brief's technical scope into jargon-free Zone-1 prose (`R18`).
2. **Where the `3,963` Spec Words & `4,738` Plan Words Go (`[Verified]`):**
   - **Spec word budget (`N=15` median shares):** `§3c+§3d` (Algorithms + Fresher Dev Metaphor/Glossary) = **`24.5%` (`1,018w`)** · `§6+§7` (DoD/Baselines + Empty Open Qs) = **`15.5%` (`613w`)** · `§1+§1b+§1c` = **`13.1%` (`528w`)** · `§2+§2b` = **`11.2%` (`486w`)** · `§4+§5` = **`10.9%` (`500w`)** · `§3+§3b` = **`9.6%` (`382w`)** · `§2c` = **`8.4%` (`362w`)** · `Header/Zone1 Summary/ToC` = **`5.8%` (`240w`)**.
   - **Plan word budget (`N=15` median shares):** `P1..Px` Tasks = **`60.7%` (`2,782w`, of which `190w` / `3.9%` is `Dùng:` skill cards)** · `Definition of Done` = **`7.3%` (`349w`)** · `Model/Rules/Protected Ops Ceremony` = **`6.9%` (`318w`)** · `Header/Summary/ToC` = **`6.6%` (`286w`)** · `Thiết kế Trước vs Sau` = **`4.5%` (`213w`)** · `Cụm song song + Luật file nóng` = **`4.2%` (`203w`)** · `Ràng buộc + Ownership Map` = **`4.2%` (`191w`)**.
   - **Takeaway (`[Inferred]` from `[Verified]` breakdown):** **`~29.2%`** of a Full-lane Plan (`header/ToC + model/rules + Before/After + DoD + Dùng: cards`, before task-level `Trước → Sau` / `Ngoài phạm vi`) and **`~40%+`** of a Spec (`Zone-1 summary + §1/§1b + §2c + §3b + §3d + §6`) duplicate upstream facts or static template ceremony rather than introducing executable verification criteria.

---

## 3. Phase Timing & Bottleneck Economics (`docs/tdq/timing.jsonl`, `N = 233`) `[Verified]`

`timing.jsonl` records phase wall-clock durations (`treo_tuong_giay`, from phase transition to transition), `v1` active model time (`model_giay`, `N=140`), and `v2` host log metrics (`metrics.api_request_seconds`, `quality="partial"` in all 18 populated v2 entries due to transcript attribution gaps). Because `idle` spans frequently capture multi-day gaps between sessions (up to `3,085.9 min` = 51.4h on `2026-12-11-0127`), we analyze **non-idle wall-clock time (`sum(phases != 'idle')`)**, **active build window (`Pre + Implement + QC`)** (isolating post-QC `report` idle waits), and **pure model/API time** where recorded.

### 3.1 Full-Lane Complete Builds (`N = 143` records with `spec|plan` and `implement > 0`) `[Verified]`

| Cohort (N) | Phase / Metric | Share of Non-Idle Wall (`med / p75 / p90`) | Duration in Minutes (`med / p75 / p90`) | Pooled Share |
|---|---|---:|---:|---:|
| **ALL Full Builds (`N=143`)** | `analyze` | `7.5% / 15.1% / 25.2%` | `11.4m / 16.8m / 46.4m` | `8.0%` |
| | `spec` | `5.7% / 12.0% / 24.2%` | `8.1m / 18.8m / 40.8m` | `9.2%` |
| | `plan` | `5.2% / 12.0% / 29.4%` | `7.0m / 19.7m / 49.9m` | `11.1%` |
| | `mode` | `0.0% / 0.0% / 2.4%` | `0.0m / 0.0m / 4.5m` | `2.6%` |
| | **Pre-Code (`A+S+P+M`)** | **`32.5% / 50.9% / 75.7%`** | **`37.2m / 76.8m / 216.0m`** | **`30.9%`** |
| | `Pre / (Pre + Imp + QC)` | **`45.2% / 68.0% / 85.9%`** | — | — |
| | `implement` | `19.5% / 39.5% / 60.3%` | `28.4m / 79.5m / 155.9m` | `26.8%` |
| | `qc` | `3.8% / 15.2% / 27.0%` | `9.0m / 24.1m / 49.5m` | `11.9%` |
| | `report` | `14.9% / 39.9% / 67.3%` | `18.0m / 56.8m / 311.9m` | `30.4%` |
| **Era `2026-08..10` (`N=78`)** | Pre-Code (`A+S+P+M`) | `35.3% / 58.3% / 79.6%` | `40.0m / 75.7m / 214.7m` | `28.7%` |
| | `Pre / (Pre + Imp + QC)` | `48.0% / 71.8% / 86.0%` | `Imp med=24.5m · QC med=6.6m` | `Imp 35.4% · QC 18.8%` |
| **Era `2026-11` (`N=53`)** | Pre-Code (`A+S+P+M`) | `32.3% / 49.9% / 60.8%` | `36.5m / 76.9m / 207.0m` | `31.5%` |
| | `Pre / (Pre + Imp + QC)` | `41.8% / 59.4% / 80.4%` | `Imp med=45.1m · QC med=11.2m` | `Imp 22.4% · QC 9.0%` |
| **Era `2026-12` (`N=12`)** | Pre-Code (`A+S+P+M`) | `26.5% / 40.0% / 71.4%` | **`47.8m / 99.4m / 357.7m`** | **`31.3%`** |
| | `Pre / (Pre + Imp + QC)` | **`48.0% / 69.4% / 91.6%`** | `Imp med=38.5m · QC med=25.3m` | `Imp 22.3% · QC 6.9% · Rep 39.5%` |
| **Recent 15 Full Builds (`N=15`)** | `A / S / P` non-idle % | `1.9% / 9.4% / 4.9%` (med) | `8.3m / 14.5m / 6.8m` (med) | `A 2.8% · S 8.2% · P 16.3%` |
| | **Pre-Code (`A+S+P+M`)** | `24.8% / 37.7% / 62.7%` | `37.1m / 75.8m / 299.0m` | `27.3%` |
| | `Pre / (Pre + Imp + QC)` | **`42.4% / 60.6% / 87.5%`** | `Imp med=38.8m · QC med=24.5m` | `Rep med=32.7m (44.7% pooled)` |
| **V1 Active Model (`N=42`, `model_giay`)** | `A / S / P / Imp / QC / Rep` | `14.3% / 7.3% / 8.4% / 43.4% / 5.8% / 5.6%` | `6.1m / 4.2m / 4.0m / 20.6m / 4.5m / 3.4m` | — |
| | **Pre-Code Model Time** | **`35.1% / 42.1% / 51.4%`** | **`15.8m / 22.7m` (p75)** | — |

### 3.2 Bottleneck Economics & V2 API Telemetry (`[Verified]`)

- **Wait-Gate Tax & Pre-Code Inversion:** Across all `143` full builds, median wall-clock time before writing line 1 of code (`37.2m`, rising to **`47.8m` in `2026-12`**) **exceeds median implementation time (`28.4m`, `38.5m` in `2026-12`)**! Even in `v1` pure active model computation (`model_giay`, `N=42`), pre-code phases consume **`35.1%`** (`p90=51.4%`) of total LLM compute seconds (`analyze 14.3% + spec 7.3% + plan 8.4%`).
- **Latest Single-Sitting Build (`2026-12-13-1633-interview-2-0-plain-chat`, `idle=1.1m`):** Total non-idle wall = `101.6m` (`api_request_seconds=4,621s` non-idle / `4,659s` total, `quality="partial"`):
  - `analyze`: `11.8m` wall (`184s` API) · `spec`: `11.6m` wall (**`577s` API = `9.6m` pure LLM time**) · `plan`: `5.3m` wall (`165s` API) → **Pre-code = `28.7m` (`28.2%` of non-idle wall, `33.0%` of `Pre+Imp+QC`, and `926s / 4,621s = 20.0%` of non-idle API compute)**, vs `implement`: `38.1m` (`2,286s` API), `qc`: `20.0m` (`1,202s` API), `report`: `14.8m` (`207s` API).
  - Notice `Spec` alone consumed `577s` of pure API generation — **3.5x longer than `Plan` (`165s`) and 3.1x longer than `analyze` (`184s`)**!
- **Human-Approval Stall Outliers (`[Verified]`):** In `2026-12-01-1546`, `plan` sat `303.6m` (5.1h) and `spec` `73.1m`; in `2026-12-02-0129`, `plan` sat `419.4m` (7.0h); in `2026-12-03-2228`, `spec` sat `137.2m` (2.3h). Every extra synchronous approval gate between `analyze -> spec -> plan` exposes the workflow to multi-hour human turnaround pauses. Likewise, `report` phase tail (`closed_at` delay) inflated `2026-12` pooled non-idle time to **`39.5%`** (`502m–537m` outliers).
- **Contrast — Quick Lane (`N=61`, `44` with `non-idle > 0`) & Lean Investigate (`N=3`):**
  - `Quick` lane non-idle median = **`18.0m`** (`p75=32.1m`), pre-code share median = **`16.2%`**.
  - In `2026-12-08..11`, `3` Swarm `investigate` requests (`2026-12-08-1137`, `12-10-2348`, `12-11-0022`) skipped `spec`/`plan`/`implement` (`analyze -> qc -> report`), finishing `analyze` in **`11.8m–19.1m`**, compared to `181.4m` and `442.3m` pre-code wall-clock when `investigate` went through full `Spec + Plan` (`2026-12-03-2228`, `2026-12-02-0129`).

---

## 4. Spec <-> Plan <-> QC Fidelity & Defect Root Causes (`N = 15` Most Recent Deep Requests) `[Verified]`

### 4.1 QC Round 1 Failure Rate (`14 / 15` = `93.3%`) `[Verified]`

Deep inspection of **every QC Report, Plan, Spec, and Final Report** across the 15 most recent Deep requests (`2026-11-29-2353` .. `2026-12-13-1633`) reveals a stark reality hidden by regex-only Plan checks:

- **QC Round 1 FAIL Rate:** **`14 / 15` (`93.3%`)** failed QC Round 1 and required rework (`12 / 13 = 92.3%` in `2026-12`; **`4 / 4 = 100.0%`** in `2026-12-08..13`; **`100%` [`12/12`]** of all `build` requests failed Round 1!). Only **1 / 15** (`2026-12-03-2228`, `investigate`) passed Round 1 cleanly.
- **Multi-Round Rework:** `2 / 15` (`13.3%`) required **2+ fix rounds** (`2026-12-11-0127` needed `QC1.1` + `QC2.1`; `2026-12-05-2236` failed **3 consecutive QC/Red-Team rounds** `QC1.1/1.2 -> QC2.1 -> QC3.1` before passing Round 4!).
- **Unlogged Plan Rework (`Plan-vs-QC Drift`):** **`3 / 14` (`21.4%`)** failed Round 1 runs (`2026-12-08-1231`, `2026-12-02-0129`, `2026-12-01-0029`) executed `QC1.1` fixes recorded in their QC/Final Reports **without ever updating the Plan file with `QC1.1` checkboxes**.

### 4.2 Case-by-Case Fidelity, Root Causes & Drift Table (`N = 15`) `[Verified]`

*(Root Cause Codes: **S** = Spec omission/wrong threshold; **P** = Plan grounding/anchor/test-update miss; **M** = Mirror/packaging/lint hygiene drift; **E** = Missed edge case / Red-Team security / Rust-Python parity / runtime bug not captured in Spec/Plan.)*

| # | Slug (`work_kind`, `muc_qc`) | R1 Verdict (Rounds) | Plan `QC*` Logged? | Root Cause(s) | Exact QC Round 1 Defects | `lech_spec` vs Spec↔Report Drift |
|---:|---|---|---|---|---|---|
| 1 | `2026-12-13-1633-interview-2-0-plain-chat` (`build`, `ultra`) | **FAIL** (2) | Yes (`QC1.1`) | **S, P, M, E** | `gate_guidance.{json,py}` in Rust still urged `ask_question` (**S/P**); `SKILL.md`/`PHASE_TABLE` broke 3 existing tests (**P/E**); 3x `token-budget.json` drift + 14 `.pyc` (**M**); 7 Red-Team defects (`allow R21` bypass, fenced/meta Q&A bypass, old-Brief replay, 68 LOC fn, `flush_analyze_chat_wait` miss, `active_persona` drop, non-atomic `scanners.rs`, `quick_analyze`, `bool` as `int`) (**E**) | **Silent Drift:** Spec `§5` instructed recording `lech_spec` if Linux binary wasn't built locally — Report noted Linux limit but `lech_spec = none`; `SKILL.md` ended `54L` vs Spec `~75-85L`, `AGENTS.md` `2,452B` vs Spec `§5` `<=2,400B` (within `2,500B` Q2 cap) |
| 2 | `2026-12-11-0127-tdq-jarvis-v25-build` (`build`, `ultra`) | **FAIL** (3: `QC1.1`+`QC2.1`) | Yes (`QC1.1`, `QC2.1`) | **P, M, E** | `CHANGELOG.md` 2 R5 sentences + 64 historical `i18n` lines in `tdq_state.py` (**M**); relative `TDQ_RUST_BIN` `.resolve()` + 6 missing `protocol.rs` tests (**P/E**); 4 Red-Team defects (`[TDQ:SYSTEM]` injection bypass in `tdq_memory.py`, non-UUID `<brain>` path bypass, `<iframe/<object/<embed>` XSS, 3 fns `51–91` LOC) (**E**) | **Recorded `#1` (`Q8`):** `ubuntu@100.87.73.108` offline (`tdq_meta_gate --all` historical note also flagged in `lech #1`) |
| 3 | `2026-12-08-2113-optimize-analyze-spec-plan-p0-p2` (`build`, `ultra`) | **FAIL** (2) | Yes (`QC1.1..1.5`) | **M, E** | `_norm` `.lstrip("./")` broke leading `/` parity in Python (`QC1.1`), `except: pass` in `tdq_archify.py` (`QC1.2`), `handle_pre_tool_use_with_options` 57 LOC (`QC1.4`) (**E**); `hooks/scripts/__pycache__` + 24 `.pyc` (`QC1.3`), `kien-truc.md` 2 R5 sentences >40w (`QC1.5`) (**M**) | None (macOS-only binary & `--bo-qua-lsp` init limit aligned with Spec) |
| 4 | `2026-12-08-1231-natural-chat-presentation-standards` (`build`, `full`) | **FAIL** (2) | **No** (omitted!) | **M** | `tdq_meta_gate.py` failed R1 on `3` `[R5]` long sentences (`>40` words) in `domain-deep-workflow.md:28` (`45w`) and `report-template.md:14` (`57w` + mirror) (**M**) | None (`0` drift; though Plan omitted `QC1.1` task) |
| 5 | `2026-12-05-2236-plan-preapprove-protected-ops` (`build`, `ultra`) | **FAIL** (4: `QC1..3`) | Yes (`QC1.1..3.1`) | **S, P, M, E** | Missed updating `test_agy_v2_budget.py` & skill sync tests (**P**); `8` `.pyc` in plugin (**M**); 3 waves of Red-Team shell/PS bypasses (`(...)`, `&{...}`/`.{...}`, `GIT_WORK_TREE`/`-c`/`cd`/`mklink`/loop-var/`env -C`/`.NET`, `mcp-policy`) (**E**); Spec `§3c` mis-scoped `sweep --clean` (**S**) | **Silent Drift:** `lech_spec = none`, yet QC noted Spec `§3c` specified `<active_request>/` while implementation cleaned `<worktree_root>/`, plus `_cli_approve` hit `133 > 50` LOC |
| 6 | `2026-12-04-1041-tdq-wave-parallelism-upgrade` (`build`, `full`) | **FAIL** (2) | Yes (`QC1.1..1.4`) | **M, E** | 4 QC-Tester + 6 Red-Team findings: `file-luat` canonical bypass (`..`, `\`, case), Rust `acquire_pool_worktree` TOCTOU/fail-open + `_pool/` escape, `pre_tool_use.rs` false `WORKTREE:` match in fences + `"Workspace":""` `share` bypass, Rust `cmd_wave` TCAS / empty-delta exit, 5 Rust fns `51–58` LOC (**E**); 8 `.pyc` + CRLF `tdq-config.json` (**M**) | None (`0` drift; Spec scoped Windows binary) |
| 7 | `2026-12-03-2228-swarm-wave-parallelism-rca` (`investigate`, `full`) | **PASS** (1) | N/A | — | Passed R1 cleanly (`60/60` evidence IDs, `59 Verified, 1 Single-source`, `0` code changes) | None (`5` study limits transparently disclosed in `§3`) |
| 8 | `2026-12-03-1818-tdq-swarm-integration` (`build`, `full`) | **FAIL** (2) | Yes (`QC1.1..1.2`) | **P, M** | `6` `[R17]` warnings near `ask_question` in `SKILL.md`/`interview.md`/`swarm-orchestration.md` + `6` `[R13]` stale hashes across `token-budget.json` copies (**M/P**) | None (`0` drift; Spec scoped Windows binary) |
| 9 | `2026-12-02-1329-tdq-desktop-multi-mcp` (`investigate`, `ultra`) | **FAIL** (2) | Yes (`QC1.1`) | **S, P, E** | `5 HIGH, 3 MEDIUM, 3 LOW`: Spec/Plan missed `agy_manifests.py:90` across 19 items & used `4,096 B` vs `5,063 B` (**S/P**); `bench_sim.py` missed `launch`, live `tdq-dispatch.exe` probe, `Sim-D` Facade tokens/latency, `EV-S3-12` error, raw `exebox-` IDs (**E**) | None (`0` drift after `QC1.1`) |
| 10 | `2026-12-02-0129-research-agent-desktop-computer-use` (`investigate`, `full`) | **FAIL** (2) | **No** (omitted!) | **P, E** | `shard-4` omitted DoD oracle `'Native A11y'` (`Q4` FAIL) (**P**); `65/65` evidence rows over-tagged `"Verified"` for unrun/secondary web claims (`QC-I4` FAIL) (**E**) | **Minor Drift:** QC Report Vòng 2 left `Q6` (`Report & Archify HTML`) as `CHỜ T3.2`; Plan lacked `QC1.1..1.2` |
| 11 | `2026-12-01-1546-restore-tdq-core-behavior` (`build`, `ultra`) | **FAIL** (2) | Yes (`QC1.1..1.2`) | **S, P, M, E** | `tdq_meta_gate` `97` `i18n` errors on `soul.md`/`spec-template.md`/`archify_model.py` (**M/P**); `smoke-e2e` fail (`HOME` isolation), missing `--profile guided` in `hooks.json` & `tdq_bench.py` in `manifest.json` (**P/E**); Red-Team `protocol.rs` duplicate-field fail-open `serde`, `[TDQ:ASK]` dead-letter on `Agy`, `52` LOC fn (**E**) | **Silent Drift:** `lech_spec = none`, yet Report noted `123/123` files *"thay vì 124/124 như ghi chú văn bản spec"* (**S** baseline error) and `archify-ba.md:32` left 1 Vietnamese word failing full-plugin `i18n_check` |
| 12 | `2026-12-01-1116-master-arch-portal-rule` (`build`, `ultra`) | **FAIL** (2) | Yes (`QC1.1..1.2`) | **E** | 4 Red-Team hardening gaps in `archify_status.rs` / Python (`resolve_parent_cached` intermediate symlinks, silent read error on bundle child, empty `subsystem_flows`/`required_globs`, `../escape.py` traversal) (**E**) | **Silent Drift:** `lech_spec = none`, yet QC noted Python `tdq_archify.py status --json` exits `2` (`unrecognized arguments`) and Python lacked Rust's symlink/null path guards despite Spec `§2#2` `100%` parity |
| 13 | `2026-12-01-0029-chuyen-lenh-sang-rust` (`build`, `ultra`) | **FAIL** (2) | **No** (omitted!) | **S, E** | `test_tdq_frontdoor.py` read live `docs/tdq/state.json` at `qc` (`Q5/Q7` FAIL) + 5 fns `>50` LOC in `finish_cmd.rs` (**E**); `tdq archify status` took `34.49ms > 25ms` Spec `Q2` threshold without `lech` (**S**) | **Recorded `#1` (`Q2`):** `archify_status = 34.49ms > 25ms` (kept group med `23.90ms`); 3 out-of-scope fns `54–57` LOC; Plan lacked `QC1.1` |
| 14 | `2026-11-30-1607-trinh-bay-tu-nhien-archify` (`build`, `ultra`) | **FAIL** (2) | Yes (`QC1.1`) | **M, E** | `defaults/token-budget.json` signature mismatch (`P1`) (**M**); 2 UTF-8 encoding bugs (`test_archify_drilldown_ui.py:273`, `tdq_doc_server.py`) + 4 Red-Team `P2` items (PID safety, R18 multi-line, duplicate `tdq-arrow`, `gate_guidance.py` fallback) (**E**) | None (`0` drift; QC noted Plan `T2.2` referenced non-existent `test_doc_lint_r17.py`) |
| 15 | `2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2` (`build`, `ultra`) | **FAIL** (2) | Yes (`QC1.1`) | **P, E** | 3 Red-Team `P1`s (`mcp-policy` shell bypass via `py -3 -c` / `&&`, untrusted project `approved_tools`, dead refs to removed `hooks/scripts/dispatch.py`), 3 fns `>50` LOC, wrong binary precedence in `tdq_rust_cli.py` (**E/P**) | **Silent Drift:** `lech_spec = none`, yet Report noted 2 modified/checked fns (`78` LOC and `53` LOC) exceeded Spec `§4` `<= 50` LOC rule |

### 4.3 Root Cause Distribution & Spec-Deviation Summary (`[Verified]`)

Across the **`N = 14`** failed Round 1 Deep requests (a request can have defects in multiple categories):

| Root Cause Category | Requests Affected (`N = 14`) | Share | Typical Failure Pattern |
|---|---:|---:|---|
| **Missed Edge Cases / Security & Parity Bugs (`E`)** | **12 / 14** | **85.7%** | Shell/PS/symlink/injection bypasses caught by `tdq-reviewer` Red-Team; Rust↔Python edge drift (`lstrip`, `bool` as `int`, atomic writes); test isolation & UTF-8 |
| **Mirror / Packaging / Lint Hygiene Drift (`M`)** | **9 / 14** | **64.3%** | `token-budget.json` 3-copy hash drift, `.pyc`/`__pycache__` leftovers, `R5` (>40w sentences), `R17`, `i18n_check`, CRLF/LF drift |
| **Plan Grounding / Anchor / Test Misses (`P`)** | **7 / 14** | **50.0%** | Missed file/surface (`gate_guidance`, `hooks.json`, `manifest.json`, `agy_manifests.py:90`), stale test assertions not planned for update |
| **Spec Omissions / Ungrounded Thresholds (`S`)** | **4 / 14** *(5 w/ baseline)* | **28.6%** *(35.7%)* | Omitted `gate_guidance` surface, mis-scoped `sweep --clean`, unmeasured `<= 25ms` Windows threshold (`34.49ms`), `4,096 vs 5,063 B`, wrong `124 vs 123` file count |

**`lech_spec` vs Silent Spec-to-Report Drift (`[Verified]`):**
- **Corpus-wide (`N = 217` QC / `N = 232` Reports):** Formal `lech_spec` entries were recorded in only **`8 / 217` (`3.7%`)** QC files (`2 / 232 = 0.9%` Final Reports).
- **Recent Deep Sample (`N = 15`):** Formal `lech_spec` was recorded in **`2 / 15` (`13.3%`)** runs (`2026-12-11-0127` `#1`, `2026-12-01-0029` `#1`). Of the **`13 / 15` (`86.7%`)** runs that declared *"no spec deviation recorded"*, **`5 / 13` (`38.5%`)** exhibited **concrete silent/unlogged drift** between Spec promises and QC/Final Report actuals (`#1 2026-12-13-1633`, `#5 2026-12-05-2236`, `#11 2026-12-01-1546`, `#12 2026-12-01-1116`, `#15 2026-11-29-2353`), plus `#10 2026-12-02-0129` (`Q6` left `CHỜ T3.2`) and `3/14` failed R1 plans omitting `QC1.1`.

---

## 5. Diagnostic Synthesis: Why Ceremony Rose While First-Pass Quality Fell (`[Inferred]` from `[Verified]` Data)

1. **Specification Theater vs Executable Verification:** Adding `§3c`, `§3d`, `Ownership Map`, `EARS`, and `Dùng:` skill cards inflated the sum of median Spec+Plan words from `3,663.5` (`2,018.5 + 1,645.0` in `2026-08..10`) to `9,907.5` (`5,074.5 + 4,833.0` in `2026-12-08..13`), burning `37–48m` of pre-code time (`~45%` of `Pre+Imp+QC`). Yet `85.7%` of QC Round 1 failures came from **adversarial edge cases, Rust/Python behavioral drift, and boundary checks**, which natural-language EARS and Fresher Dev metaphors do not prevent.
2. **Duplication Tax Without Single Source of Truth (SSOT):** With `56.9%` of unique tokens appearing `>= 2x` and `26.7%` `3x` across Brief, Spec, and Plan, the LLM spends ~40% of Spec/Plan generation re-paraphrasing scope, skills (`B0 -> §3b -> Dùng:`), Before/After tables, and DoD tables (`§6 -> Plan DoD`). That prose density creates review fatigue — even `Spec §3c`'s own path claim (`<active_request>/` vs `<worktree_root>/`) drifted silently without being caught until QC.
3. **Mechanical Mirror & Packaging Debt:** **`64.3%`** of recent R1 failures included mechanical hygiene/mirror failures (`.pyc` leaks, `token-budget.json` 3-copy drift, `R5`/`R17`/`i18n` lint, CRLF/LF) that happen *after* coding — showing that `implement` lacks a fast deterministic pre-QC hygiene sweep rather than lacking more pre-code markdown.
4. **Silent `Plan` & `lech_spec` Desync:** `21.4%` (`3/14`) of QC R1 failures didn't backfill `QC1.1` into Plan, and `38.5%` (`5/13`) of `"no deviation"` runs silently violated minor Spec promises (`sweep` scope, Python `--json` parity, `<= 50` LOC, Linux `lech_spec`). Without automated post-implement reconciliation, Spec acts as a **Spec-First throwaway artifact** (`Fowler` taxonomy) rather than a living truth.
