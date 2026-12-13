# LIVING SPEC — qc-report

Updated: 2026-12-13
Source Specs: [2026-12-13-2031-tdq-sdd-2-0]

## Behavioral Contracts (EARS & Oracles)
| ID | Requirement (EARS) | Oracle | Invariant/Scope |
|---|---|---|---|
| QCR-1 | **13 Domain QC Profiles & Universal Gates:** WHEN entering `phase=qc`, SYSTEM SHALL apply active checks from the 13 domain QC profiles (`QC-CODE`, `QC-DATA`, `QC-QUANT`, `QC-AIML`, `QC-IOT`, `QC-RES`, `QC-DES`, `QC-SEC`, `QC-ARCH`, `QC-OPS`, `QC-DOC`, `QC-RUN`, `QC-CUSTOM`) plus `QC-F1..F5`, enforcing `120s` timeout on `ultra` checks and `<= 3` fix rounds. | Example-GWT | `skills/tdq-qc-report/references/qc.md` (`2026-12-13-2031-tdq-sdd-2-0`) |
| QCR-2 | **Pre-QC Hygiene Sweep (`tdq finish --pre-qc`):** WHEN `tdq finish --pre-qc [--json]` runs before `qc`, SYSTEM SHALL remove `.pyc` / `__pycache__`, verify `token-budget.json` parity across all 3 lockfiles, run `doc_lint` `R5`/`R17`, check `i18n_check.py`, and fail on CRLF line endings in `skills/`/`rules/`/`scripts/`. | Example-GWT | `finish_cmd.rs`, `tdq_finish.py` (`2026-12-13-2031-tdq-sdd-2-0`) |
| QCR-3 | **Spec `§1c` Traceability in QC Reports:** WHEN recording QC results in `docs/tdq/qc/<slug>.md`, SYSTEM SHALL trace every included `M<k>` slice via `## Truy vết Spec §1c (M1..Mn)` (`M<k> \| Plan Task(s) \| Changed File(s) \| Verified By Command + Result`) alongside `Q1..Qn` fresh evidence. | Example-GWT | `skills/tdq-qc-report/references/qc.md` (`2026-12-13-2031-tdq-sdd-2-0`) |
| QCR-4 | **Two-Zone Report Contract (`R16`/`R18`):** WHEN authoring `docs/tdq/reports/<slug>.md`, SYSTEM SHALL keep Zone 1 (`> **Tóm tắt dễ hiểu:**`, `Trước request`, `Sau request`, Mermaid flow) free of raw file paths, CLI flags, `snake_case()` names, and `<= 3` backticks/100w (`<= 60` words/bullet), isolating technical artifacts to Zone 2. | Metric | `doc_lint.py`, `doc_lint_cmd.rs`, `report-template.md` (`2026-12-13-2031-tdq-sdd-2-0`) |
| QCR-5 | **Archify Report Gate & Waiver Scoping:** IF `archify_bo_qua.cong == "spec"`, `check_report_before_idle` SHALL NOT waive the Report Archify gate; `tdq state set phase=idle` SHALL require verified report sections plus `current` `docs/tdq/reports/<slug>.manifest.json` (via `tdq archify verify`) unless waived via `set phase=idle --bo-qua-archify "<reason>"` (`cong="report"`). | Example-GWT | `state_cmd.rs`, `tdq_state.py`, `archify_status.rs` (`2026-12-13-2031-tdq-sdd-2-0`) |
| QCR-6 | **Archify Master & Living Spec Sync:** WHEN core code, CLI, hooks, rules, or skills change, `tdq archify sync-master` SHALL yield `status="current"` with `0` `spine_errors` and `0` `coverage_gaps`; at `report` closeout, `tdq spec sync --from <spec>` SHALL atomically merge `§1c` deltas into `docs/tdq/specs/<cap>.md`, promote `§3` ADR candidates to `docs/kien-truc.md`, and mark the source Spec `MERGED`. | Example-GWT | `tdq_archify.py`, `spec_cmd.rs`, `tdq_spec_sync.py` (`2026-12-13-2031-tdq-sdd-2-0`) |

## Approved Decisions & Deviations
- `2026-12-13-2031-tdq-sdd-2-0`: Scoped `archify_bo_qua` by gate (`cong == "spec" | "report"`), standardized `M<k> -> Plan -> Diff -> Test` tracing in `qc.md`, and added `tdq spec sync` closeout to maintain Living Behavioral Specs in `docs/tdq/specs/`.
