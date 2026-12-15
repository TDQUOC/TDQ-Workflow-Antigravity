# The plan shape

Copy into `docs/tdq/plan/<slug>.md`. Keep **Zone 1** (`Tóm tắt dễ hiểu`, `Thiết kế Trước vs Sau`) in plain prose (`R18`: `<= 60` words/item, `<= 3` backticks/100w, `0` raw paths/flags/functions) <!-- i18n-allow --> and keep **Zone 2** tasks `<= 30` lines (cap `35`) with `(eNm)` estimates for `tdq bench mo-phong`.

<!-- i18n-allow: plan template written in the default document language -->
```markdown
# PLAN — <tên việc>

Ngày: YYYY-MM-DD · Spec: ../spec/<slug>.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: <subagent|main — điền sẵn giá trị cụ thể theo số đợt song song / ngữ cảnh Swarm & `tdq bench mo-phong`; ghi `subagent — Swarm ...` khi bật Swarm> (MẶC ĐỊNH lúc duyệt nếu user không đổi; user được đổi qua `--mode`)
Trạng thái plan: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** <2–3 câu (<= 120 từ, <= 35 từ/câu, <= 3/100w backtick, 0 đường dẫn/hàm/cờ thô): chia đợt ra sao → kết quả thế nào>.

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> User được đổi `model` / `effort` lúc duyệt (`flash` cho explorer, `inherit` cho implementer/QC; Swarm dùng `tdq config show` `swarm.role_models`: `gemini-4-hydrogen-*` cho workers/monitor/integrator, `inherit` cho planner/QC).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement / qc / report` | `<vai trò>` | `<flash / inherit>` | `<low..xhigh>` | `<quyền đổi / leo thang>` |

## Thiết kế Trước vs Sau
Đối chiếu `Spec §2c` và bản xem trước Archify HTML `current` (không lặp lại văn xuôi dài).

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Tuân thủ Hiến chương `K-1..K-4` (`docs/kien-truc.md`: parity, single-writer, `<= 50` LOC/fn, `TDQ_LOG=0`, giữ `hooks.json` 3/5 và `schema_version=6`).

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `<symbol_or_schema>` | `<owner_file>` (`T1.1`) | `<consumers>` |

## P1 — <tên phase>
- [ ] **T1.1** (e10m) <việc cụ thể> — Test: `<lệnh test thật, cấm true/:/echo/exit 0>`
  - Req: `<§1c#M1>` · Ngoài phạm vi: `GIỮ NGUYÊN` `<bất biến>`
  - Chạm: `<src/file.py>` (chỉ thêm `- Sinh ra:` riêng cho tệp tạo mới)
  - Cần: `<mã task hoặc Không>`
  - Giao tiếp: Consumes: `<input>` | Produces: `<output>`
  - Neo & Công cụ: Edit/Write `<file>` tại `<hàm()>`
  - Trước → Sau: `<cũ> → <mới>`
  - Tiêu chí chấp nhận (EARS): <NẾU/KHI ĐANG/KHI> `<điều kiện>`, HỆ THỐNG PHẢI `<kết quả>`
  - Logic cốt lõi: <1–2 gạch đầu dòng>
  - Ca góc hiểm & Assert: `<biên lỗi>` · `assert <thực_tế> == <kỳ_vọng>`
  - Dùng: `<tên skill>` (thêm ` (mcp)` nếu cần MCP; bỏ 2 dòng nếu Spec §3b không có `DÙNG`)
    - Để: <việc, nạp trước bước đỏ> | Ra: `<output>` | Kiểm: `<lệnh kiểm PASS>` | Không dùng cho: <ngoài phạm vi>

**Xong P1 khi**: <điều kiện đo được>

## Cụm song song
(BẮT BUỘC; ép `Workspace: branch` cho writer song song; dùng `no_worktree + evidence` cho `investigate` chỉ đọc.)

## Luật file nóng (một file, nhiều task chạm)
(File có `>= 2` task ở `Chạm:` phải lên đợt sớm hoặc gán một chủ ghi duy nhất.)

## Px — Log & test bắt buộc
(Không có code sản phẩm → ghi `Log & Unit test: BỎ — <lý do>`.)

- [ ] **Tx.1** (e6m) Log service bật mặc định (`TDQ_LOG=0` tắt được) — Test: `<lệnh>`
- [ ] **Tx.2** (e8m) Unit test cho từng thành phần — Test: `<lệnh>`

## Quyền lệnh bảo vệ
(Tuỳ chọn — bỏ nếu không cần; cấm `*` và Tier-1. Format: `- <op_key> — <lý do>`)
- git:worktree-clean — Dọn worktree cô lập trước pha QC bằng `tdq team sweep --clean --force-clean`
- git:worktree-reset — Đưa worktree trong phạm vi yêu cầu về trạng thái sạch khi xử lý xung đột
- mcp:tdq-workflow-agy_lsp — Cho phép gọi máy chủ MCP cụ thể đã chốt trong Spec §3b (thay bằng tên server thật; cấm `<server>` hay `*`)

## Definition of Done
- [ ] Q1 <điều kiện đủ §6 Spec> — `<lệnh kiểm>`
```

Mark `[x]` as each item PASSes with evidence in `docs/tdq/qc/<slug>.md`.

## Planning & Mode Notes
- **Pass-1 & Unified Check:** Run `tdq plan --emit-cards --summary --files <targets> --from-spec <spec>`, then verify via `tdq plan --check-all <plan> --from-spec <spec>` (`--verify-plan`, `--check-wave`, `--pair` `§1c` `1-1` trace).
- **DAG & Mode pre-fill:** Express dependencies with `Cần:` <!-- i18n-allow --> up to `team.max_parallel_branches` (`6`). Pre-fill a concrete `Mode thực thi:` <!-- i18n-allow --> (`subagent` / `swarm` / `main`) from parallelizable wave count, Swarm context (`swarm.role_models` + `--mode subagent` + `swarm_pane`), and `tdq bench mo-phong`, preserving explicit user override at approval gate (`--mode <main|subagent>`).
- **Chat Gate & Protected Ops:** Follow `../../tdq-qc-report/references/presentation-standards.md` (`TDQ-PRES-1..6`) in plain chat (`0` popup); users can trim `## Quyền lệnh bảo vệ` <!-- i18n-allow --> via `--exclude-op` or `--no-preapprove`.
