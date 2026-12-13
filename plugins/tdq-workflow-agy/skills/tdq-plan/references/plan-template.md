# The plan shape
<!-- muc-luc-dong:
  Planning & Mode Notes=103
-->

Copy into `docs/tdq/plan/<slug>.md`. Keep **Zone 1** (`Tóm tắt dễ hiểu` and `Thiết kế Trước vs Sau`) in natural user-friendly prose (`R18`: `<= 60` words/item, `<= 3` backticks/100w, `0` raw paths/flags/functions) <!-- i18n-allow --> and keep **Zone 2** tasks `<= 30` lines (cap `35`) with `(eNm)` estimates for `tdq bench mo-phong`.

<!-- i18n-allow: plan template written in the default document language -->
```markdown
# PLAN — <tên việc>

Ngày: YYYY-MM-DD · Spec: ../spec/<slug>.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: <main|subagent> — <lý do & số đo `tdq bench mo-phong`> (MẶC ĐỊNH lúc duyệt nếu user không đổi)
Trạng thái plan: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** <2–3 câu (<= 120 từ, <= 35 từ/câu, 0 bọc code quanh số hay đường dẫn): chia đợt ra sao → kết quả thế nào>.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- P1 — <tên phase>
- Cụm song song
- Luật file nóng
- Px — Log & test bắt buộc
- Quyền lệnh bảo vệ
- Definition of Done

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> User được đổi `model` / `effort` lúc duyệt (`flash` cho explorer, `inherit` cho implementer/QC; Swarm dùng `tdq config show` `swarm.role_models`: `gemini-4-hydrogen-*` cho workers/monitor/integrator, `inherit` cho planner/QC).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement / qc / report` | `<vai trò>` | `<flash / inherit>` | `<low..xhigh>` | `<quyền đổi / leo thang>` |

## Quy tắc thi hành (áp cho mọi task)
1. Đúng thứ tự phụ thuộc `Cần:`; tick `[~]` đang làm · `[>]` giao subagent (`Workspace: branch`) · `[x]` xong ngay sau test đỏ → code → test xanh.
2. Chạy `tdq test vung-cham` mỗi task (nếu sửa code sản phẩm; phi lập trình chạy lệnh kiểm script/URL); không sót `.pyc`; QC FAIL thêm `QCn.1` (tối đa 3 vòng).
3. Đổi module lõi/CLI/hook/rule/skill bắt buộc có task `tdq archify sync-master` (`0 coverage_gaps`, `0 spine_errors` trước QC PASS).

## Thiết kế Trước vs Sau
| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Luồng & Thành phần | <tóm tắt ngắn không lặp lại toàn văn Spec §2c> | <luồng mới gọn; đối chiếu HTML Archify `current` của Spec> |

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Ngôn ngữ: English comments/CLI · UTF-8 · `TDQ_LOG=0` · hàm `<= 50` dòng (`cyc <= 10`, `cog <= 15`) · giữ nguyên chữ ký public trừ khi nêu rõ.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `<symbol_or_schema>` | `<owner_file>` (`T1.1`) | `<consumers>` |

## P1 — <tên phase>
<!-- i18n-allow: mẫu Per-Task Mini-Spec (tối đa 30 dòng/task, cứng 35) -->
- [ ] **T1.1** (e10m) <việc cụ thể> — Test: `<lệnh test thật, cấm true/:/echo/exit 0>`
  - Req: `<§1c#M1 | §mục spec>` · Ngoài phạm vi: `GIỮ NGUYÊN` `<bất biến>`
  - Chạm: `<src/file.py | docs/tdq/artifacts/<slug>/...>` (chỉ thêm dòng `- Sinh ra:` riêng cho tệp tạo mới)
  - Cần: `<mã task hoặc Không>`
  - Giao tiếp: Consumes: `<input>` | Produces: `<output>`
  - Neo & Công cụ: Edit/Write trên `<file>` tại `<hàm()>` (hoặc Run/Browser phi code)
  - Trước → Sau: `<cũ> → <mới>`
  - Tiêu chí chấp nhận (EARS): KHI `<điều kiện>`, HỆ THỐNG PHẢI `<kết quả>`
  - Logic cốt lõi: <1–2 gạch đầu dòng>
  - Ca góc hiểm & Assert: `<biên lỗi>` · `assert <thực_tế> == <kỳ_vọng>`
  - Dùng: `<tên skill>` (thêm 5 dòng này nếu Spec §3b chọn `DÙNG`; thêm ` (mcp)` ngoài backtick nếu cần MCP)
  - Để: <việc cụ thể, nạp trước bước đỏ>
  - Ra: `<artifact đầu ra>`
  - Kiểm: `<lệnh kiểm PASS>`
  - Không dùng cho: <việc không được lan sang>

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
(Tuỳ chọn — bỏ nếu không cần; cấm `*` và lệnh Tier-1. Format: `- <op_key> — <lý do>`)
- git:worktree-clean — Dọn worktree cô lập trước pha QC bằng `tdq team sweep --clean --force-clean`
- git:worktree-reset — Đưa worktree trong phạm vi yêu cầu về trạng thái sạch khi xử lý xung đột
- mcp:<server> — Cho phép gọi công cụ MCP `<server>` (hoặc `mcp:<server>::<tool>`) đã chốt trong Spec §3b

## Definition of Done
Liệt kê từng hạng mục §6 Spec + lệnh kiểm:

- [ ] Q1 <điều kiện đủ> — `<lệnh kiểm>`
```

Mark `[x]` as each item PASSes with evidence in `docs/tdq/qc/<slug>.md`.

## Planning & Mode Notes
- **Pass-1 Scaffolder & Unified Check:** Run `tdq plan --emit-cards --summary --files <targets> --from-spec <spec>` (`Interface:`/`Giao tiếp:` and `§1c#M1..Mn` hints) before Pass-2. Verify via `tdq plan --check-all <plan> --from-spec <spec>` (`--verify-plan` + `--check-wave` + `--pair` `§1c` `1-1` trace), rejecting dummy `Test:` commands and unmapped `M<k>`/`Ownership Map` IDs. <!-- i18n-allow -->
- **Ready-Queue DAG & Mode Settlement:** Express true dependencies with `Cần:` <!-- i18n-allow --> (cycles exit `1` in `--check-wave`) and isolate shared interfaces in Wave 1 up to `team.max_parallel_branches` (`6`). Run `tdq team assign`/`wave` only when `subagent` is selected or under evaluation; `approve plan --by "<choice>"` uses Plan's `Mode thực thi:` automatically unless overridden by `--mode`, entering `phase="mode"` (`tdq state modes --json`) only if omitted everywhere.
- **Chat Presentation & Protected Ops:** Follow `../../tdq-qc-report/references/presentation-standards.md` (`TDQ-PRES-1..6`) in plain chat. List closed keys (`git:worktree-clean`, `git:worktree-reset`, `git:repo-clean`, `git:repo-reset`, `git:push`, `mcp:<server>`) in `## Quyền lệnh bảo vệ` <!-- i18n-allow --> (`## Protected Operations` in English); users can trim via `--exclude-op` or `--no-preapprove`. In Swarm runs, keep `.system_generated/swarm/plan.json` updated via `swarm_pane`.
