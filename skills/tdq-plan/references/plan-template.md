# The plan shape
<!-- muc-luc-dong:
  The minute estimate `(eNm)`=66
-->

Copy into `docs/tdq/plan/<slug>.md`. Keep **Zone 1** (`Tóm tắt dễ hiểu` and `Thiết kế Trước vs Sau`) in natural user-friendly prose (`R18`: `<= 60` words/item, `<= 3` backticks/100w, `0` raw file paths/flags/functions) <!-- i18n-allow --> and keep **Zone 2** tasks `<= 30` lines (cap `35`) with `(eNm)` estimates for `tdq bench mo-phong`.

<!-- i18n-allow: plan template written in the default document language -->
```markdown
# PLAN — <tên việc>

Ngày: YYYY-MM-DD · Spec: ../spec/<slug>.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: <main|subagent> — <lý do & số đo `tdq bench mo-phong`> (ĐỀ XUẤT, user chốt lúc duyệt)
Trạng thái plan: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** <2–3 câu (<= 120 từ, <= 35 từ/câu, 0 bọc code quanh số hay đường dẫn): chia đợt ra sao → kết quả thế nào>.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Ownership Map
- P1 — <tên phase>
- Cụm song song
- Luật file nóng
- Px — Log & test bắt buộc
- Quyền lệnh bảo vệ
- Definition of Done

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> User được quyền đổi `model` hoặc `effort` lúc duyệt plan (`flash` cho explorer, `inherit` cho implementer/QC; khi chạy Swarm mặc định theo `tdq config show` `swarm.role_models`: `gemini-4-hydrogen-*` cho workers/monitor/integrator, `inherit` cho planner/QC/Red-Team).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement / qc / report` | `<vai trò>` | `<flash / inherit>` | `<low..xhigh>` | `<quyền đổi / leo thang>` |

## Quy tắc thi hành (áp cho mọi task)
1. Thứ tự phase là thứ tự phụ thuộc — không đảo.
2. Checkbox: `[ ]` chưa làm · `[~]` đang làm · `[>]` giao subagent (`Workspace: branch`) · `[x]` xong (test đỏ trước → code → test xanh → tick `[x]` ngay).
3. Chạy `tdq_test.py vung-cham` mỗi bước (trọn bộ ở QC); không để sót `.pyc`; test chạm state dùng `TDQ_PROJECT_DIR=<tmp>`.
4. QC FAIL → thêm `- [ ] **QCn.1**` (tối đa 3 vòng); tuân thủ `ANTI-1..ANTI-6`; không tự commit/push.
5. Nếu thêm/sửa module kiến trúc lõi, CLI, hook, rule/skill hoặc luồng workflow: bắt buộc có task cập nhật Master Registry (`tdq archify sync-master`), bảo đảm `0 coverage_gaps` và `0 spine_errors` qua `tdq archify status` trước QC PASS.

## Thiết kế Trước vs Sau
| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Luồng & Thành phần | <luồng & file cũ> | <luồng & file mới> |

*Đối chiếu sơ đồ kiến trúc:* Tham chiếu HTML và manifest `current` của Spec.

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Ngôn ngữ: English comments/CLI · `encoding='utf-8'` · `TDQ_LOG=0` · hàm `<= 50` dòng (`cyc <= 10`, `cog <= 15`) · giữ nguyên chữ ký public trừ khi nêu rõ.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `<symbol_or_schema>` | `<owner_file>` (`T1.1`) | `<consumers>` |

## P1 — <tên phase>
<!-- i18n-allow: mẫu Per-Task Mini-Spec (tối đa 30 dòng/task, cứng 35) -->
- [ ] **T1.1** (e10m) <việc cụ thể> — Test: `<lệnh test đích>`
  - Req: `<§mục spec>` · Ngoài phạm vi: `GIỮ NGUYÊN` `<bất biến>`
  - Chạm: `<src/file.py>`
  - Cần: `<mã task hoặc Không>`
  - Giao tiếp: Consumes: `<input>` | Produces: `<output>`
  - Neo & Công cụ: `Edit` trên `<file>` tại `<hàm()>` (ghi `Write` nếu tạo file mới)
  - Trước → Sau: `<cũ> → <mới>`
  - Tiêu chí chấp nhận (EARS): KHI `<điều kiện>`, HỆ THỐNG PHẢI `<kết quả>`
  - Logic cốt lõi: <1–2 gạch đầu dòng>
  - Ca góc hiểm & Assert: `<biên lỗi>` · `assert <thực_tế> == <kỳ_vọng>`
  - Dùng: `<tên skill>` (thêm 5 dòng này nếu dùng skill `DÙNG` ở Spec §3b; thêm ` (mcp)` ngoài backtick nếu cần MCP)
  - Để: <việc cụ thể, nạp trước bước đỏ>
  - Ra: `<artifact đầu ra>`
  - Kiểm: `<lệnh kiểm PASS>`
  - Không dùng cho: <việc không được lan sang>

**Xong P1 khi**: <điều kiện đo được>

## Cụm song song
(BẮT BUỘC trong mọi plan; ưu tiên DAG theo `Cần:` và tách hợp đồng/interface sớm vào Đợt 1 Contract-First tới trần `team.max_parallel_branches`, ép `Workspace: branch` cho subagent.)

## Luật file nóng (một file, nhiều task chạm)
(File có `>= 2` task khai ở `Chạm:` phải nâng lên đợt sớm hoặc gán một chủ ghi duy nhất.)

## Px — Log & test bắt buộc
(Không có runtime code → bỏ task log, ghi `Log: BỎ — <lý do>`.)

- [ ] **Tx.1** (e6m) Log service bật mặc định (`TDQ_LOG=0` tắt được) — Test: `<lệnh>`
- [ ] **Tx.2** (e8m) Unit test cho từng thành phần — Test: `<lệnh>`

## Quyền lệnh bảo vệ
(Tuỳ chọn — bỏ mục này nếu không cần; cấm wildcard `*` và lệnh Tier-1. Format: `- <op_key> — <lý do>`, ví dụ:)
- git:worktree-clean — Dọn sạch worktree cô lập (`.tdq-worktrees/<active_request>/`, `_pool/`) trước pha QC bằng `tdq team sweep --clean --force-clean`
- git:worktree-reset — Đưa worktree trong phạm vi yêu cầu về trạng thái sạch khi xử lý xung đột
- mcp:<server> — Cho phép gọi công cụ MCP `<server>` (hoặc `mcp:<server>::<tool>`) đã chốt trong Spec §3b

## Definition of Done
Liệt kê từng hạng mục §6 Spec + lệnh kiểm:

- [ ] Q1 <điều kiện đủ> — `<lệnh kiểm>`
```

Mark `[x]` as each item PASSes with evidence in `docs/tdq/qc/<slug>.md`.

## Planning & Mode Notes
- **Pass-1 Scaffolder:** Run `tdq plan --files <targets> --from-spec <spec>` and `tdq plan --emit-cards --files <targets> --from-spec <spec>` before Pass-2 details; answer all 5 Semantic Self-Review questions (`Q1..Q5`) as PASS before presenting.
- **Ready-Queue DAG & Contract-First:** Express true cross-task edges with `Cần:` <!-- i18n-allow --> and extract shared interface/schema changes into Wave 1 (`Contract-First`) so Symbol-TCAS keeps passive readers concurrent up to `team.max_parallel_branches` (default `6`).
- **Hidden `phase="mode"` & Swarm `plan.json`:** If the user approves the plan without specifying `--mode`, run `tdq state modes --json`, present selectable modes (`chon_duoc: true`) in plain chat, STOP, then record `tdq state approve plan --mode <mode> --by "<choice>"`. In opted-in Swarm runs, keep `.system_generated/swarm/plan.json` updated by outcome thread (`swarm_pane`).
- **Chat Presentation Gate:** When presenting the plan in chat, follow `../../tdq-qc-report/references/presentation-standards.md` (`TDQ-PRES-1..6`: BLUF lead, Mermaid wave graph, jargon-free phase summary, `main` vs `subagent` recommendation, and 3–5 numbered expansion topics above Layer 3 links).
- **Protected Operations Pre-Approval (`--exclude-op`, `--no-preapprove`):** List needed closed keys (`git:worktree-clean`, `git:worktree-reset`, `git:repo-clean`, `git:repo-reset`, `git:push`, `mcp:<server>`, `mcp:<server>::<tool>`) in `## Quyền lệnh bảo vệ` <!-- i18n-allow --> (`## Protected Operations` for English plans). At the approval gate, the user can trim keys via `tdq state approve plan --exclude-op <k1,k2>` or skip all via `--no-preapprove`.
