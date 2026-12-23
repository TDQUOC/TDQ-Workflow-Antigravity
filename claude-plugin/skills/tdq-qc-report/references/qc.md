# QC — quality control
<!-- muc-luc-dong:
  The QC level — what each level runs=10-29 · Execution steps & What to run=30-40 ·
  Domain QC Matrix (13 Profiles)=41-60 · 120s Cap & Investigate Mode=61-65 ·
  Recording the result (`docs/tdq/qc/<slug>.md`)=66
-->

QC means running things for real and pasting fresh evidence. Never mark "probably fine".

## The QC level — what each level runs

Read `muc_qc` (settled by the user during `analyze` or Express approval; default fallback `full`, never offer `off`):

```sh
tdq state get muc_qc
```

| Mức | DoD | unit test | smoke test | runtime test | QC độc lập (`tdq-qc-tester`) | <!-- i18n-allow -->
|---|---|---|---|---|---|
| `lite` | CÓ | CÓ (vùng chạm) | KHÔNG | KHÔNG | KHÔNG | <!-- i18n-allow -->
| `full` | CÓ | CÓ (trọn suite) | CÓ (<60s) | KHÔNG | KHÔNG | <!-- i18n-allow -->
| `ultra` | CÓ | CÓ (trọn suite) | CÓ (<60s) | CÓ | CÓ | <!-- i18n-allow -->

- `ultra`: `tdq-qc-tester` runs up to `qc.ultra_max_subagents` parallel shards per `tdq-config.json` (default `5`; `0`/`"unlimited"` = unbounded) plus read-only `tdq-reviewer` Red-Team audit.
- **Batch `ultra` QC receipts:** When `git_head` and global `worktree_diff_sha256` match the end of `implement`, pass verified `tdq verify` and `tdq_test` (`tron-bo` / `smoke-e2e`) receipt digests directly to parallel `tdq-qc-tester` and `tdq-reviewer`. Focus shards on independent adversarial probing, edge cases, multi-OS checks, and `Q<n>` audit instead of re-running identical suites.
- **Hard reset on QC edit:** Any code edit during `qc` invalidates the digest. It REQUIRES a fresh `tdq test tron-bo`, `tdq test smoke-e2e --changed`, and `tdq verify Q<n>` (`--all`) run after the final edit.
- **Adaptive QC risk-tiering:** Match QC depth to blast radius (`lite` for leaf/doc-only fixes, `full` for standard multi-file features, `ultra` for core hooks, state machine, security, auth, concurrency, or sandbox changes).
- **Swarm QC:** Keep QC and Red-Team roles on `inherit` (per `swarm.role_models`), verify all writer branches are landed and `tdq team sweep --clean` ran before `phase=qc`, and close opted-in Swarm sessions cleanly after `report` with 1 quiet `[done]` post (no `@`).

## Execution steps & What to run

1. Run **one fresh CLI or script check per DoD line (`Q1..Qn`)** plus universal gates `QC-F1..F5` and active domain profile(s). Follow the **5-step Fresh Evidence Gate**: identify the exact claim, run a fresh check after final edits, inspect exit code and output, cite fresh counts, and record risk.
   - `QC-F1`: Run `tdq finish --pre-qc` first, then `tdq test tron-bo` (`lite`: `tdq test vung-cham`) and `tdq test smoke-e2e --changed` (`< 60s` on `full`/`ultra`; run `vung-cham` per fix round and `tron-bo` + `smoke-e2e --changed` after final fix), plus `python3 -B -X utf8 scripts/tdq_meta_gate.py` (Windows: `py -3`), `cargo test --locked` when Rust changed, `agy plugin validate --strict`, and confirm `0 .pyc`.
   - `QC-F2`: Touched-area regression for every `Chạm:` module (`KHÔNG CÓ TEST: <node>` if uncovered — never count as PASS). <!-- i18n-allow -->
   - `QC-F3`: Verify every architectural constraint line in Spec `§5` holds against final diff. **Archify Master Coverage Gate:** whenever core modules, CLI, hooks, rules, skills, or workflow stages changed, verify `tdq archify status` reports `status=current` with `0` `spine_errors` and `0` `coverage_gaps` (`master_pipeline_flow` as `root_flows[0]`).
   - `QC-F4`: Clean Code & Log audit (`<= 50` LOC/fn, shallow nesting, fail-closed checks, `TDQ_LOG=1/0` stderr vs pure JSON stdout, zero `ANTI-1/2/5/6`, Skill contract `Kiểm` & `Ra` checks). Without source edits: `KHÔNG ÁP DỤNG — không sửa file code`. <!-- i18n-allow -->
   - `QC-F5`: Verify Spec `§1c` `INCLUDED` rows (`M1..Mn`, `tdq plan --check-all`, `tdq verify`) and active persona / `secondary_lenses` deliverable contracts end-to-end (`R20-1..6`; never force CRUDL onto `A2..A5` or non-code specs), recording the `M<k>` trace table below.
   - **UI Accessibility-First & Visual Diff:** Whenever UI/HTML changed, check WCAG 2.2 AA (`take_snapshot`, `0` console/network errors, `360px` + `1280px` via `tdq devtool-mcp`) BEFORE `tdq_vision_diff.py --source <ref.png> --dist <actual.png> --out-dir docs/tdq/artifacts/<slug>` (`<= 3` rounds, `< 0.2%` plateau, exit `3` pause).
2. FAIL -> append `- [ ] **QCn.1** <work> — Test: <cmd>` under `## QC vòng N — fix` using compact 5-field `R15-Compact` cards (`Chạm:`, `Vị trí neo:`, `Trước → Sau:`, `Logic:`, `Tiêu chí:`) without re-approval (cap **3 rounds**; over cap run `pause --loai tran-qc`). Missed numeric threshold -> `tdq state lech add` and mark `PASS (lệch, chờ duyệt)`. <!-- i18n-allow -->

## Domain QC Matrix (13 Profiles)

Select by `domain_id` union `active_persona` union `secondary_lenses` (`escalate-to-build` runs `QC-CODE` plus the origin domain checks):

| Profile | Domain(s) | Mandatory Machine-Verifiable Checks & Thresholds |
|---|---|---|
| **`QC-CODE`** | `code-build` | `R20-1..6` (`§1c` <-> Plan `1-1`), TDD red->green, `<= 50` LOC/fn, `tron-bo` + `smoke-e2e` exit `0`, Archify `current` |
| **`QC-DATA`** | `data-analytics` | `analytical-contract.json`, `profile.json`, reproducible `.py`/`.sql` exit `0`, JOIN row/sum conservation, `metrics.json` (`N`, 95% CI, BH/FDR if `k>=2`), Hologram HTTP `200` |
| **`QC-QUANT`** | `finance-quant` | All `QC-DATA` + `metrics.json` (`gross_return`, `net_return`, non-zero `fee_bps`+`slippage_bps`, Sharpe, Sortino/Calmar, MaxDD%, `N`, Win%, Expectancy, `Decimal` ledger `<= 1e-8`, `+1` bar Shift Test, `2x` friction stress, `>= 3` sensitivity grid, audit `OOS Sharpe > 2.5`, PIT/survivorship note) |
| **`QC-AIML`** | `ai-ml` | `eval-contract.json`, `leakage_report.json` (`train & val == empty`, temporal split), `eval_harness.py` -> `eval_report.json` (`>= 20` stratified cases, baseline delta, `p95`, cost/1k, `>= 3` error slices, injection guardrail + fallback) |
| **`QC-IOT`** | `hardware-iot` | Safety FSM (`BOOT..ESTOP/FAULT` latch across reconnect), Watchdog+Dead-Man+Hard Clamps, Bus/CRC timing (`<= 70%`), 5-fault Mock HIL (`hil_sim.py` -> `hil_report.json`); **PCB Addendum** (ONLY if PCB/GPIO/power in scope: `3.3V`/`5V` match, `I_peak`/`I_sleep`/battery math, `0` pin conflicts) |
| **`QC-RES`** | `deep-research` | `sources.jsonl` (title/url/origin/dates), `>= 2` Tier-1/2 independent origins per external claim, Contradiction Table, `100%` claims tagged `[Verified/Inferred/Disputed]`, `0` dead links |
| **`QC-DES`** | `designer` | Breadboard `0` dead ends, 5 UI states (`Empty/Loading/Populated/Degraded/Error`), WCAG 2.2 AA (`4.5:1` text, `3.0:1` UI, `>= 24x24px`/`44x44px` mobile, `:focus-visible`, `360px`), `chrome-devtools` `0` console/network errors, HTTP `200` prototype |
| **`QC-SEC`** | `security` | `STRIDE`/`OWASP` mapping, `[Severity + CVSS/CWE]`, verified `file:line` or safe PoC, `0` leaked secrets; union `QC-CODE` + attack regression test if escalated |
| **`QC-ARCH`** | `cto` | `>= 2` options trade-off matrix, NFR/capacity math, valid Mermaid + verified repo paths (`0` phantom symbols), SPOF/rollback modes |
| **`QC-OPS`** | `devops` | Static/dry-run validation (`validate`/`lint`) exit `0`, executable rollback + RTO/RPO, `0` plaintext secrets, idempotency + health probes |
| **`QC-DOC`** | `pm-ba-content` | `doc_lint` exit `0`, every CLI flag/endpoint/symbol verified in repo, `0` dead links, prerequisites + quickstart + troubleshooting |
| **`QC-RUN`** | `ops-checklist` | Observed stdout receipts per step, clean git tree (`0` `.pyc`), cross-OS parity verified, backup/rollback triggers |
| **`QC-CUSTOM`** | `custom-persona` | `>= 3` confirmed criteria + `1:1` Evidence Matrix, `[Verified/Inferred/Disputed]` tags, `0` PII/secret leaks, unioned with `secondary_lenses` (never CRUDL) |

## 120s Cap & Investigate Mode

- Cap every `ultra` smoke/runtime check at **120 seconds** (`timeout=120`). On timeout: kill process, mark **FAIL** (never widen cap without user consent).
- `work_kind=investigate`: run `QC-I1..I4` (shard completeness, merged `evidence.jsonl` traceability, read-only `git diff` clean outside `docs/tdq/`, Red-Team `tdq-reviewer` challenge); any source edit outside `docs/tdq/` re-enables `QC-F1..F4` (requires `tdq state escalate-to-build --by "<user words>"`).

## Recording the result (`docs/tdq/qc/<slug>.md`)

<!-- i18n-allow: qc file template written in the default document language -->
```markdown
# QC — <tên việc>
Ngày: YYYY-MM-DD · Plan: ../plan/<slug>.md (Vòng 1)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Dev Behavior QC Card
- Luồng đổi: <mô tả luồng vừa đổi>
- Chạy thử thật (Before → After + Bằng chứng tươi): <lệnh thật, exit code, số lượng pass/skip/fail>
- Auto Meta-Gate & Smoke E2E: <`tdq_meta_gate.py` + `tdq test vung-cham`/`tron-bo` + `smoke-e2e --changed`>
- Rủi ro còn lại: <vùng ngoài phạm vi hoặc chưa kiểm>

| # | Hạng mục | Lệnh đã chạy | Kết quả | PASS/FAIL |
|---|---|---|---|---|
| Q1 | | | | |

## Truy vết Spec §1c (M1..Mn)
| M<k> | Plan Task(s) | Changed File(s) | Verified By Command + Result |
|---|---|---|---|
| M1 | | | |

## Bằng chứng
### Q1
<output thật, cắt gọn phần dài> <!-- i18n-allow -->

## Lệch spec chờ duyệt <!-- i18n-allow -->
<`tdq state lech list` hoặc "không có"> <!-- i18n-allow -->

## Kết luận <!-- i18n-allow -->
<PASS toàn bộ | FAIL: danh sách mục fail & task fix> <!-- i18n-allow -->
```

Next step: `tdq state set phase=report` (and `tdq spec sync --from <spec>` at report closeout).
