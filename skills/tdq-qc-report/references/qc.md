# QC — quality control
<!-- muc-luc-dong:
  The QC level=10-28 · Execution steps & What to run=29-62 ·
  120s Cap & Investigate Mode=63-74 · Recording the result=75-110
-->

QC means running things for real and pasting fresh evidence. Never mark "probably fine".

## The QC level — what each level runs

Read `muc_qc` (settled by the user during `analyze` or Express approval; default fallback `full`, never offer `off`):

```sh
tdq state get muc_qc
```

| Mức | DoD | unit test | smoke test | runtime test | QC độc lập (`tdq-qc-tester`) |
|---|---|---|---|---|---|
| `lite` | CÓ | CÓ (vùng chạm) | KHÔNG | KHÔNG | KHÔNG |
| `full` | CÓ | CÓ (trọn suite) | CÓ (<60s) | KHÔNG | KHÔNG |
| `ultra` | CÓ | CÓ (trọn suite) | CÓ (<60s) | CÓ | CÓ |

- `ultra`: `tdq-qc-tester` runs up to `qc.ultra_max_subagents` parallel shards per `tdq-config.json` (default `5`; `0`/`"unlimited"` = unbounded) plus read-only `tdq-reviewer` Red-Team audit.

## Execution steps & What to run

1. Run **one fresh CLI check per DoD line (`Q1..Qn`)** plus fixed items `QC-F1..F4`. Follow the **5-step Fresh Evidence Gate**: identify the exact flow claim, run a fresh check after final edits, inspect exit code and output, cite fresh counts, and record risk.
   - `QC-F1`: Run `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_test.py" tron-bo` (`lite`: `vung-cham`), `cargo test` when Rust changed, `agy plugin validate --strict`, and confirm `0 .pyc`.
   - `QC-F2`: Touched-area regression for every `Chạm:` module (`KHÔNG CÓ TEST: <node>` if uncovered — never count as PASS). <!-- i18n-allow -->
   - `QC-F3`: Verify every architectural constraint line in Spec `§5` holds against final diff. **Archify Master Coverage Gate:** whenever core modules, CLI, hooks, rules, skills, or workflow stages changed, verify `tdq archify status` reports `status=current` with `0` `spine_errors` and `0` `coverage_gaps` (`master_pipeline_flow` as `root_flows[0]`).
   - `QC-F4`: Clean Code & Log audit (`<= 50` LOC/fn, shallow nesting, fail-closed checks, `TDQ_LOG=1/0` stderr vs pure JSON stdout, zero `ANTI-1/2/5/6`, Skill contract `Kiểm` & `Ra` checks, plus `tdq_vision_diff.py` if UI/HTML changed). Without source edits: `KHÔNG ÁP DỤNG — không sửa file code`. <!-- i18n-allow -->
2. FAIL -> append `- [ ] **QCn.1** <work> — Test: <cmd>` under `## QC vòng N — fix` in the plan (no re-approval needed; cap **3 rounds**, over cap run `pause --loai tran-qc`). Missed numeric threshold -> record `tdq state lech add` and mark `PASS (lệch, chờ duyệt)`. <!-- i18n-allow -->

## 120s Cap & Investigate Mode

- Cap every `ultra` smoke/runtime check at **120 seconds** (`timeout=120`). On timeout: kill process, mark **FAIL** (never widen cap without user consent).
- `work_kind=investigate`: run `QC-I1..I4` (shard completeness, merged `evidence.jsonl` traceability, read-only `git diff` clean outside `docs/tdq/`, Red-Team `tdq-reviewer` challenge); any source edit outside `docs/tdq/` re-enables `QC-F1..F4`.

## Recording the result (`docs/tdq/qc/<slug>.md`)

<!-- i18n-allow: qc file template written in the default document language -->
```markdown
# QC — <tên việc>
Ngày: YYYY-MM-DD · Plan: ../plan/<slug>.md (Vòng 1)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Dev Behavior QC Card
- Luồng đổi: <mô tả luồng vừa đổi>
- Chạy thử thật (Before → After + Bằng chứng tươi): <lệnh thật, exit code, số lượng pass/skip/fail>
- Rủi ro còn lại: <vùng ngoài phạm vi hoặc chưa kiểm>

| # | Hạng mục | Lệnh đã chạy | Kết quả | PASS/FAIL |
|---|---|---|---|---|
| Q1 | | | | |

## Bằng chứng
### Q1
<output thật, cắt gọn phần dài> <!-- i18n-allow -->

## Lệch spec chờ duyệt <!-- i18n-allow -->
<`tdq state lech list` hoặc "không có"> <!-- i18n-allow -->

## Kết luận <!-- i18n-allow -->
<PASS toàn bộ | FAIL: danh sách mục fail & task fix> <!-- i18n-allow -->
```

Next step: `tdq state set phase=report`.
