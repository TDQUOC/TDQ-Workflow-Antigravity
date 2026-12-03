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

| Mức | DoD | unit test | smoke test | runtime test | QC độc lập (`tdq-qc-tester`) | <!-- i18n-allow -->
|---|---|---|---|---|---|
| `lite` | CÓ | CÓ (vùng chạm) | KHÔNG | KHÔNG | KHÔNG | <!-- i18n-allow -->
| `full` | CÓ | CÓ (trọn suite) | CÓ (<60s) | KHÔNG | KHÔNG | <!-- i18n-allow -->
| `ultra` | CÓ | CÓ (trọn suite) | CÓ (<60s) | CÓ | CÓ | <!-- i18n-allow -->

- `ultra`: `tdq-qc-tester` runs up to `qc.ultra_max_subagents` parallel shards per `tdq-config.json` (default `5`; `0`/`"unlimited"` = unbounded) plus read-only `tdq-reviewer` Red-Team audit.
- **Swarm QC:** Keep QC and Red-Team roles on `inherit` (per `swarm.role_models`), verify all writer branches are landed and `tdq team sweep --clean` ran before `phase=qc`, and close opted-in Swarm sessions cleanly after `report` with 1 quiet `[done]` post (no `@`).

## Execution steps & What to run

1. Run **one fresh CLI check per DoD line (`Q1..Qn`)** plus fixed items `QC-F1..F4`. Follow the **5-step Fresh Evidence Gate**: identify the exact flow claim, run a fresh check after final edits, inspect exit code and output, cite fresh counts, and record risk.
   - `QC-F1`: Run `tdq test tron-bo` (`lite`: `tdq test vung-cham`) and `tdq test smoke-e2e --changed` (`< 60s` on `full`/`ultra`; run `vung-cham` per fix round and `tron-bo` + `smoke-e2e --changed` after final fix). Also run `py -3 -B -X utf8 scripts/tdq_meta_gate.py`, `cargo test --locked` when Rust changed, `agy plugin validate --strict`, and confirm `0 .pyc`.
   - `QC-F2`: Touched-area regression for every `Chạm:` module (`KHÔNG CÓ TEST: <node>` if uncovered — never count as PASS). <!-- i18n-allow -->
   - `QC-F3`: Verify every architectural constraint line in Spec `§5` holds against final diff. **Archify Master Coverage Gate:** whenever core modules, CLI, hooks, rules, skills, or workflow stages changed, verify `tdq archify status` reports `status=current` with `0` `spine_errors` and `0` `coverage_gaps` (`master_pipeline_flow` as `root_flows[0]`).
   - `QC-F4`: Clean Code & Log audit (`<= 50` LOC/fn, shallow nesting, fail-closed checks, `TDQ_LOG=1/0` stderr vs pure JSON stdout, zero `ANTI-1/2/5/6`, Skill contract `Kiểm` & `Ra` checks). Without source edits: `KHÔNG ÁP DỤNG — không sửa file code`. <!-- i18n-allow -->
   - **UI Accessibility-First & Visual Diff:** Whenever UI or HTML changed, verify Accessibility Tree (`chrome-devtools` `take_snapshot` + `uid`), `list_console_messages` (`0` errors), `list_network_requests` (`0` 4xx/5xx), and desktop/mobile layout (`tdq devtool-mcp`) BEFORE running `py -3 -B -X utf8 "${PLUGIN_ROOT}/scripts/tdq_vision_diff.py" --source <ref.png> --dist <actual.png> --out-dir docs/tdq/artifacts/<slug>` (`<= 3` rounds; stop early on `< 0.2%` improvement plateau; exit `3` triggers `pause --loai dau-vao-user`).
2. FAIL -> append `- [ ] **QCn.1** <work> — Test: <cmd>` under `## QC vòng N — fix` using compact 5-field `R15-Compact` cards (`Chạm:`, `Vị trí neo:`, `Trước → Sau:`, `Logic:`, `Tiêu chí:`) without re-approval (cap **3 rounds**; over cap run `pause --loai tran-qc`). Run `tdq test vung-cham` per fix round, then `tdq test tron-bo` + `smoke-e2e --changed` after the final fix. Missed numeric threshold -> record `tdq state lech add` and mark `PASS (lệch, chờ duyệt)`. <!-- i18n-allow -->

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

## Bằng chứng
### Q1
<output thật, cắt gọn phần dài> <!-- i18n-allow -->

## Lệch spec chờ duyệt <!-- i18n-allow -->
<`tdq state lech list` hoặc "không có"> <!-- i18n-allow -->

## Kết luận <!-- i18n-allow -->
<PASS toàn bộ | FAIL: danh sách mục fail & task fix> <!-- i18n-allow -->
```

Next step: `tdq state set phase=report`.
