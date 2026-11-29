# QC — Kiểm kê cơ chế chặn cứng TDQ Workflow và đề xuất chuyển sang nhắc nhở & hướng dẫn

Ngày: 2026-11-29 · Plan: ../plan/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md (Vòng 1)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Mức QC: full · Work kind: investigate

## Dev Behavior QC Card

- **Luồng mục tiêu:** Kiểm kê 100% điểm chặn cứng trên toàn hệ thống TDQ Workflow (`Rust tdq-dispatch`, `hooks/scripts/*.py`, `scripts/mcp_policy.py`, cổng CLI và giao thức 3 host), so sánh 3 phương án và đề xuất 1 phương án khuyến nghị, không sửa mã nguồn ngoài `docs/`.
- **Kết quả tổng thể:** **PASS (4/4 hạng mục DoD + QC-I1..I4 + QC-F3)** · `QC-F1` / `QC-F4`: `KHÔNG ÁP DỤNG — không sửa file code` (đã xác minh `git diff --name-only dev` và `git status --porcelain` có `0` file ngoài `docs/`).

## Bảng kết quả QC & DoD

| # | Hạng mục | Lệnh / Phương thức kiểm chứng | Kết quả thực tế | Trạng thái |
|---|---|---|---|---|
| Q1 (`QC-I1`) | Toàn vẹn bằng chứng & ranh giới không chạm code | Script kiểm `evidence.jsonl` + regex `[EV-\d{3}]` + `git diff --name-only dev` + `git status --porcelain` | `total_ev=94`, `cited=70`, `missing_ids=0`, `bad_bounds=0`, `placeholders=0`, `non_docs=[]` | **PASS** |
| Q2 (`QC-I2`) | Đối chiếu nguồn trực tiếp (`Claim <-> path:line`) | Đọc đối chiếu trực tiếp 16 mẫu đại diện trải đều 3 trục (`EV-005, 014, 020, 030, 032, 033, 034, 050, 051, 072, 081, 083, 084, 085, 092, 093`) | 16/16 dòng mã trên đĩa khớp chính xác từng khẳng định trong báo cáo (0 suy diễn vô căn cứ) | **PASS** |
| Q3 (`QC-I3`) | Phản biện rủi ro & khác biệt 3 host | Kiểm tra mục §3 và §4.2 trong báo cáo Markdown | Đủ ma trận giao thức 3 host (AGY `PreToolUse` không có sync `additionalContext`, lỗ hổng `queue_remind_once` trên Claude, Codex `.codex/hooks.json`) và 4 mục phản biện rủi ro cho từng nhóm đề xuất hạ cấp | **PASS** |
| Q4 (`QC-I4` & `doc_lint`) | Nhãn độ tin cậy & chuẩn tài liệu | `py -3 -X utf8 scripts/doc_lint.py` trên brief, spec, plan, report + render Archify HTML | `doc_lint` thoát 0 (`0 violation(s) total`, `R14=0`, `R16=0`); mọi phát hiện chính gắn nhãn `Verified`; Archify HTML xác minh ở phase `report` | **PASS** |
| `QC-F3` | Ràng buộc kiến trúc `docs/kien-truc.md` (§5 spec) | Đối chiếu nhánh `docs/chuyen-chan-sang-nhac-nho` từ `dev`, 0 thay đổi trong `scripts/`/`hooks/`/`main` | Giữ nguyên luật gọi tầng, ghi rõ mốc `2026-07-29` & `soul.md` cần user duyệt trước khi triển khai ở request sau | **PASS** |
| `QC-F4` | Clean code | Kiểm tra thay đổi mã nguồn | `KHÔNG ÁP DỤNG — không sửa file code` | **PASS** |

## Bằng chứng đối chiếu trực tiếp `QC-I2` (trích đoạn đĩa)

- `EV-005` `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:1112` → `deny_with_block(`
- `EV-014` `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:1335` → `return Err(deny_with_block(`
- `EV-020` `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:1808` → `return deny_with_block(`
- `EV-030` `hooks/rust/tdq-dispatch/src/events/stop_streak.rs:165` → `HookDecision::continue_run(GuidanceRepo::format_4part_card("UNFINISHED", detail))`
- `EV-032` `hooks/rust/tdq-dispatch/src/protocol.rs:59` → `pub enum DecisionKind {`
- `EV-033` `hooks/rust/tdq-dispatch/src/protocol.rs:256` → `if let Some(steps) = &self.inject_steps {`
- `EV-034` `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:101` → `fn queue_remind_once(workspace_root: &Path, sid: &str, code: &str, detail: &str) {`
- `EV-050` `hooks/scripts/edit_gate.py:416` → `block(cwd, payload, "TDQ:TICK", [`
- `EV-051` `hooks/scripts/bash_gate.py:128` → `block(cwd, payload, "TDQ:APPROVE", lines, day_du=True)`
- `EV-072` `scripts/tdq_state.py:3131` → `_fail(lenh_cho_project(`
- `EV-081` `scripts/tdq_config.py:122` → `"mcp_quarantine_enabled": True,`
- `EV-083` `scripts/mcp_policy.py:467` → `full_trusted = baseline_trusted & trusted`
- `EV-084` `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:1147` → `trusted.iter().any(|t| t == &srv_low) && baseline_trusted.iter().any(|b| b == &srv_low);`
- `EV-085` `scripts/mcp_policy.py:806` → `app_cmd = subparsers.add_parser("approve", help="Approve an MCP tool schema hash.")`
- `EV-092` `docs/kien-truc.md:47` → `- 2026-07-29: hook chỉ nhắc và kiểm bằng hiệu ứng thật, không trả deny vì lý do "chưa duyệt".`
- `EV-093` `skills/tdq-conventions/references/reminder-codes.md:50` → `Every other code only reminds, never blocks.`

## Kết luận

**PASS** — đủ điều kiện chuyển sang phase `report` để xuất Archify HTML, đóng sổ và trình bày kết quả cho người dùng.
