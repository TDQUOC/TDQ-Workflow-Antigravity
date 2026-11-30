# PLAN — Kiểm toán CLI & Hợp nhất đa số lệnh sang Rust (`tdq`)

Ngày: 2026-12-01 · Spec: ../spec/2026-12-01-0029-chuyen-lenh-sang-rust.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: subagent — Mô phỏng `tdq_bench.py simulate` trên 14 task (kiến trúc Rust tách 8 task song song qua 3 đợt P2/P3/P4; theo bộ lọc rule tự động giữ 10 task `hooks/` về leader): đội đạt `20.4 phút` so với `28.5 phút` tuần tự (`nhanh hơn 8.1 phút, ~28.4%`; nếu user duyệt mở giao 8 task Rust P2–P4 bằng `Workspace: branch` thì nhanh hơn nữa — user chốt lúc duyệt)
Trạng thái plan: ĐÃ DUYỆT (đang thi công)

> **Tóm tắt dễ hiểu:** Kế hoạch chia toàn bộ công việc thành sáu giai đoạn với tám luồng chạy song song trên các nhóm tệp tách biệt. Đầu tiên dựng cửa trước thống nhất, rồi ba nhóm triển khai đồng loạt lệnh lõi, tiện ích ngày thường và điều phối nhiều agent. Cuối cùng bọc lớp tương thích cũ, biên dịch ba hệ điều hành và kiểm định tốc độ lẫn độ chính xác.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- P1 — Nền tảng Cửa trước đa năng & Hợp đồng Module
- P2 — Wave 1: Vòng lặp lõi
- P3 — Wave 2: Tiện ích nóng hằng ngày
- P4 — Chốt lượt nội bộ & Wave 3 Điều phối đa Agent
- P5 — Lớp tương thích ngược Python, Chuyển chỉ dẫn & Build 3 OS
- Cụm song song
- Luật file nóng
- P6 — Log & test bắt buộc
- Definition of Done

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> User được quyền đổi `model` hoặc `effort` lúc duyệt plan (`flash` cho explorer, `inherit` cho implementer/QC).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement (P1)` | `main` (Leader dựng cửa trước `tdq` & bộ khung module) | `inherit` | `high` | Tạo ranh giới file mới cho P2, P3, P4 chạy song song |
| `implement (P2, P3, P4)` | `tdq-implementer` (Wave 2: 3 luồng, Wave 3: 3 luồng, Wave 4: 2 luồng) | `inherit` | `high` | Mỗi luồng chạy `Workspace: branch` tách biệt hoàn toàn |
| `implement (P5, P6)` | `main` (Hợp nhất nhánh, cập nhật chỉ dẫn, SSH build 3 OS) | `inherit` | `high` | Đồng bộ 0-drift, cập nhật token budget & build Windows/Linux/macOS |
| `qc (full)` | `tdq-qc-tester` + `tdq-reviewer` (độc lập, chỉ đọc) | `inherit` | `xhigh` | Kiểm tra parity byte-for-byte, đo độ trễ `Q1–Q3`, rà soát `Q1–Q7` |
| `report` | `main` (Leader) | `inherit` | `medium` | Soạn báo cáo thân thiện chuẩn R18 kèm Archify Drill-Down và URL web |

## Quy tắc thi hành (áp cho mọi task)
1. Thứ tự phase là thứ tự phụ thuộc — không đảo.
2. Checkbox: `[ ]` chưa làm · `[~]` đang làm · `[>]` giao subagent (`Workspace: branch`) · `[x]` xong (test đỏ trước → code → test xanh → tick `[x]` ngay).
3. Chạy `tdq_test.py vung-cham` mỗi bước (trọn bộ ở QC); không để sót `.pyc`; test chạm state dùng `TDQ_PROJECT_DIR=<tmp>`.
4. QC FAIL → thêm `- [ ] **QCn.1**` (tối đa 3 vòng); tuân thủ `ANTI-1..ANTI-6`; không tự commit/push.

## Thiết kế Trước vs Sau
| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Cách gọi lệnh hằng ngày | Phân tán qua hơn năm mươi tệp Python rời rạc, nhiều lệnh đọc phải mở Python rồi mới gọi vòng sang Rust | Một cửa trước Rust thống nhất tự xử lý trực tiếp phần lớn lệnh nóng và chuyển tiếp ngầm phần nặng về Python hoặc Node |
| Tốc độ xử lý & chốt lượt | Lệnh đọc tốn hơn một trăm mili-giây, quét kỹ năng mất gần bốn trăm mili-giây, chốt lượt mở tới sáu tiến trình con mất khoảng một giây | Lệnh lõi xuống dưới mười lăm mili-giây, tiện ích nóng xuống dưới hai mươi lăm mili-giây, chốt lượt gói gọn trong một tiến trình dưới năm mươi mili-giây |
| Độ phủ sóng & tương thích | Mới có tám lệnh đọc nhẹ trong Rust, chưa có nhánh ghi; định tuyến tiếng Việt có dấu vẫn rơi về Python | Phủ hơn chín mươi lăm phần trăm lời gọi thật hằng ngày sau ba đợt, vẫn giữ lớp vỏ tương thích cũ và khóa dự phòng quay về Python |

*Đối chiếu sơ đồ kiến trúc:* Xem [2026-12-01-0029-chuyen-lenh-sang-rust-preview.html](../spec/2026-12-01-0029-chuyen-lenh-sang-rust-preview.html) (`status=current`, đã gắn manifest với Spec bản 1.0).

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Ngôn ngữ: English comments/CLI · `encoding='utf-8'` · `TDQ_LOG=0` · hàm `<= 50` dòng (`cyc <= 10`, `cog <= 15`) · binary `<= 4.5 MB` · giữ nguyên chữ ký public và giữ tương thích `scripts/*.py`.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `dispatch_frontdoor()`, `run_passthrough_group_c()`, 10 module stub `cli/*.rs` | `main.rs`, `src/cli/{mod,passthrough}.rs`, `install.py` (`T1.1`) | `T2.1`–`T4.2`, `T5.1`, `T6.2` |
| `run_state_cmd()`, `render_state_md()`, fix `state-next` idle, `lock.rs` | `src/cli/state_cmd.rs`, `src/lock.rs` (`T2.1`) | `T3.1`, `T3.3`, `T4.1`, `T4.2` |
| `run_doc_lint_cmd()`, `lint_files_in_memory()`, R10 `tdq` rule | `src/cli/doc_lint_cmd.rs` (`T2.2`) | `T4.1`, `T5.1`, `T5.2` |
| `run_mcp_cmd()`, `run_budget_cmd()`, `fold_vietnamese_ascii()` | `src/cli/scanners.rs` (`T2.3`) | `T4.1`, `T5.1` |
| `verify_archify_docs()`, `run_plan_cmd()`, `run_skill_cmd()`, `run_doc_cmd()`, `run_timing_cmd()`, `run_config_cmd()` | `src/cli/{archify_status,plan_cmd,skill_cmd,doc_cmd,timing_cmd,config_cmd}.rs` (`T3.1`, `T3.2`, `T3.3`) | `T4.1`, `T5.1` |
| `run_finish_cmd()`, `run_team_cmd()` & `worktree_registry` | `src/cli/{finish_cmd,team_cmd,worktree_registry}.rs` (`T4.1`, `T4.2`) | `T5.1`, `T6.1`, `T6.2` |

## P1 — Nền tảng Cửa trước đa năng & Hợp đồng Module
<!-- i18n-allow: mẫu Per-Task Mini-Spec (tối đa 30 dòng/task, cứng 35) -->
- [x] **T1.1** (e25m) M1: Dựng cửa trước `tdq`, passthrough Group C, khung 10 module CLI & alias trong `install.py` — Test: `py -3 -B -X utf8 -m pytest tests/test_tdq_frontdoor.py -q`
  - Req: `§2 #1, §3c, §6 Q7` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ 5 event hook `v2` trong `hooks.json`
  - Chạm: `hooks/rust/tdq-dispatch/src/main.rs`, `hooks/rust/tdq-dispatch/src/cli/mod.rs`, `hooks/rust/tdq-dispatch/src/cli/passthrough.rs`, `install.py`, `tests/test_tdq_frontdoor.py`
  - Cần: `Không`
  - Giao tiếp: Consumes: `argv[0]`, `TDQ_RUST_CLI`, `TDQ_PROJECT_DIR` | Produces: `dispatch_frontdoor(args, root)`, `run_passthrough_group_c(script, args, root)`, 10 module stubs
  - Neo & Công cụ: `Edit` `hooks/rust/tdq-dispatch/src/main.rs` tại `main()`, `hooks/rust/tdq-dispatch/src/cli/mod.rs` tại `dispatch_cli()`, `install.py` tại `main()`; `Write` `hooks/rust/tdq-dispatch/src/cli/passthrough.rs`, `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/finish_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/archify_status.rs`, `hooks/rust/tdq-dispatch/src/cli/skill_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/timing_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/worktree_registry.rs`, `tests/test_tdq_frontdoor.py`
  - Trước → Sau: Gọi thẳng `tdq` chưa tồn tại, chỉ có `tdq-dispatch cli <8 subcmd>` → Nhận diện `argv[0] == tdq`, tách Group A+B vs passthrough Group C (`exit 20` về Python)
  - Tiêu chí chấp nhận (EARS): KHI gọi qua `tdq` hoặc `tdq-dispatch cli`, HỆ THỐNG PHẢI định tuyến O(1) sang nhóm lệnh Rust, chuyển tiếp ngầm Group C sang `<PLUGIN_ROOT>/scripts/` và trả quyền Python khi `TDQ_RUST_CLI=0`
  - Logic cốt lõi: Kiểm tra stem `argv[0]` (`tdq`), ánh xạ bảng lệnh, dựng `passthrough.rs` kế thừa `stdin/stdout/stderr/rc`, cài alias `~/.local/bin/tdq` trong `install.py`
  - Ca góc hiểm & Assert: Tệp `tdq.exe` đang khóa khi nâng cấp được xoay tên cùng `tdq-dispatch.exe` · `assert res.returncode == 0 and "tdq-dispatch" in res.stdout`
  - Dùng: `tdq-deep`
  - Để: Bảo đảm khung module chia ranh giới sạch cho 8 subagent ở P2–P4 không đụng `cli/mod.rs`
  - Ra: `hooks/rust/tdq-dispatch/src/cli/mod.rs`, `hooks/rust/tdq-dispatch/src/cli/passthrough.rs`, `install.py`
  - Kiểm: `py -3 -B -X utf8 -m pytest tests/test_tdq_frontdoor.py -q`
  - Không dùng cho: Không viết logic nghiệp vụ chi tiết của state/lint/skill/team vào `mod.rs`

**Xong P1 khi**: `cargo test` và `tests/test_tdq_frontdoor.py` PASS, khung 10 module CLI sẵn sàng để P2–P4 chạy song song không xung đột `cli/mod.rs`.

## P2 — Wave 1: Vòng lặp lõi (~54% tổng lời gọi)
- [x] **T2.1** (e35m) M2: Hoàn thiện `tdq state` (đủ nhánh ghi, render `STATE.md`, sửa lỗi `idle` ở `state-next`) — Test: `py -3 -B -X utf8 -m pytest tests/test_rust_parity_state.py tests/test_wave2_python_cli.py -q`
  - Req: `§2 #2, §3c, §5, §6 Q1 & Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` lược đồ `state.json` v6 và khóa file nguyên tử
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs`, `hooks/rust/tdq-dispatch/src/lock.rs`, `tests/test_rust_parity_state.py`
  - Cần: `T1.1`
  - Giao tiếp: Consumes: `dispatch_frontdoor(args, root)` | Produces: `run_state_cmd(args, root)`, `render_state_md(state_val)`
  - Neo & Công cụ: `Edit` `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs` tại `run_state_next()`, `hooks/rust/tdq-dispatch/src/lock.rs`; `Write` `tests/test_rust_parity_state.py`
  - Trước → Sau: Chỉ có `state-get` và `state-next --brief` lỗi `idle` → Đủ `get/next/set/init/approve/pause/resume/lech/modes/reset/phases-doc/escalate-to-build/eval-enable/hotfix`
  - Tiêu chí chấp nhận (EARS): KHI chạy mọi lệnh `tdq state`, HỆ THỐNG PHẢI trả đầu ra + `state.json` + `STATE.md` khớp 100% `tdq_state.py` trong `<= 15 ms` và giữ `[TDQ:NEXT]` khi `phase=idle`
  - Logic cốt lõi: Port đủ cổng kiểm `approve spec`/`init` (dùng `tdq_archify`/`tdq_lsp`), ghi tạm + rename nguyên tử trong `lock.rs`, render bảng `STATE.md` UTF-8 LF
  - Ca góc hiểm & Assert: `phase=idle` kèm `active_request` vẫn ra `[TDQ:NEXT] ...` với `rc=0` · `assert rust_out == py_out and rust_rc == py_rc`
- [x] **T2.2** (e35m) M2: Chuyển trọn `doc_lint` (`R1–R18`, `--pair`, `skills`, kiểm cờ R10 cho `tdq`) vào Rust — Test: `py -3 -B -X utf8 -m pytest tests/test_rust_parity_doc_lint.py tests/test_doc_lint_r18.py -q`
  - Req: `§2 #2, §5, §6 Q2 & Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` quy tắc `R18_MOC = "2026-11-30-1607"` và 0 vi phạm trên hồ sơ cũ
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs`, `tests/test_rust_parity_doc_lint.py`
  - Cần: `T1.1`
  - Giao tiếp: Consumes: `dispatch_frontdoor(args, root)` | Produces: `run_doc_lint_cmd(args, root)`, `lint_files_in_memory(files, root)`
  - Neo & Công cụ: `Write` `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs`, `tests/test_rust_parity_doc_lint.py`
  - Trước → Sau: `doc_lint.py` chạy Python mất `102 ms` (1 file) đến `~2s` (quét `skills/`) → `tdq lint` chạy Rust trong RAM với hàm nội bộ tái dùng cho `tdq finish`
  - Tiêu chí chấp nhận (EARS): KHI kiểm định `.md`, `--pair` hoặc `skills/`, HỆ THỐNG PHẢI phát hiện đúng mọi vi phạm `R1–R18` khớp 100% Python, nhận diện cờ `tdq` hợp lệ cho R10
  - Logic cốt lõi: Port parser section/bảng Markdown, bộ lọc Vùng 1 (`R16`/`R18`), kiểm cặp `§3b <-> Dùng:` (`--pair`) và kiểm flag R10 cho lệnh `tdq` + `.py`
  - Ca góc hiểm & Assert: Link `[nhãn](http://...)` trong Vùng 1 và URL Tailscale không bị tính làm mã thô R18 · `assert rust_codes == py_codes`
- [x] **T2.3** (e25m) M2: Hoàn thiện `tdq mcp`, `tdq budget` và gấp dấu tiếng Việt Unicode cho `tdq domains` — Test: `py -3 -B -X utf8 -m pytest tests/test_rust_parity_mcp_budget.py tests/test_mcp_policy.py -q`
  - Req: `§2 #2 & #3, §6 Q1 & Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` đường dẫn chính sách `~/.tdq/mcp-policy.json` và 3 tier quyết định
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/scanners.rs`, `tests/test_rust_parity_mcp_budget.py`
  - Cần: `T1.1`
  - Giao tiếp: Consumes: `dispatch_frontdoor(args, root)` | Produces: `run_mcp_cmd(args, root)`, `run_budget_cmd(args, root)`, `fold_vietnamese_ascii(text)`
  - Neo & Công cụ: `Edit` `hooks/rust/tdq-dispatch/src/cli/scanners.rs` tại `run_mcp_policy()`, `run_domains_route()`, `run_token_budget()`; `Write` `tests/test_rust_parity_mcp_budget.py`
  - Trước → Sau: `mcp-policy` chỉ có `check`, `domains-route` rớt `rc=20` với chữ có dấu, `token-budget` thiếu chế độ ghi SHA-256 → Hoàn chỉnh 100%
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq mcp approve|list|reset|preset|apply|policy`, `tdq budget`, hay `tdq domains route` có dấu tiếng Việt, HỆ THỐNG PHẢI xử lý trong Rust `<= 15 ms` khớp Python
  - Logic cốt lõi: Bổ sung bảng tra 134 ký tự tiếng Việt gấp về ASCII (đ/Đ -> d), đọc/ghi nguyên tử `~/.tdq/mcp-policy.json`, tính SHA-256 khóa token
  - Ca góc hiểm & Assert: `approve` chỉ cho phép sửa `~/.tdq/mcp-policy.json` cấp user, từ chối ghi policy project không tin cậy · `assert folded == "duyet tieng viet"`

**Xong P2 khi**: Cả 3 test parity `T2.1`–`T2.3` đều PASS, đạt tốc độ `<= 15 ms` cho `state`/`mcp`/`budget`.

## P3 — Wave 2: Tiện ích nóng hằng ngày (Lũy kế ~85% lời gọi)
- [x] **T3.1** (e25m) M3: Chuyển `tdq archify verify|status` và `tdq plan --verify-plan|--check-wave` sang Rust — Test: `py -3 -B -X utf8 -m pytest tests/test_rust_parity_archify_plan.py tests/test_tdq_plan_scaffold.py -q`
  - Req: `§2 #3, §6 Q2 & Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` `archify render/sync-master/bridge` ở Group C Python/Node
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/archify_status.rs`, `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs`, `tests/test_rust_parity_archify_plan.py`
  - Cần: `T1.1, T2.1`
  - Giao tiếp: Consumes: `dispatch_frontdoor(args, root)`, `run_state_cmd(args, root)` | Produces: `verify_archify_docs(root, args)`, `run_plan_cmd(args, root)`
  - Neo & Công cụ: `Write` `hooks/rust/tdq-dispatch/src/cli/archify_status.rs`, `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs`, `tests/test_rust_parity_archify_plan.py`
  - Trước → Sau: `tdq_archify.py verify|status` (385x, `313 ms`) và `tdq_plan_scaffold.py` (296x, `205 ms`) chạy Python → Xử lý hoàn toàn trong Rust `<= 25 ms`
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq archify verify|status` hoặc `tdq plan --verify-plan|--check-wave`, HỆ THỐNG PHẢI xác minh SHA-256, đồ thị DAG wave và trả mã `0`/`1` khớp Python
  - Logic cốt lõi: Đối chiếu SHA-256 chuẩn cho `document_digest`/`manifest_digest`, phân tích checkbox task + arity hàm trong `plan_cmd.rs`; `render/sync-master` gọi `run_passthrough_group_c`
  - Ca góc hiểm & Assert: Sửa 1 byte trong Spec `.md` phải báo `status=stale` ngay lập tức · `assert status_json["status"] == "stale" and rc == 1`
- [x] **T3.2** (e30m) M3: Chuyển `tdq skill` (`--match`, `--loc`) và `tdq doc url|status|stop|ensure` sang Rust — Test: `py -3 -B -X utf8 -m pytest tests/test_rust_parity_skill_doc.py tests/test_skill_inventory.py tests/test_tdq_doc_server.py -q`
  - Req: `§2 #3, §6 Q2 & Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` tiến trình nền HTTP `serve` có sẵn nếu đang chạy và hỗ trợ mở qua Group C khi cần bật server mới
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/skill_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs`, `tests/test_rust_parity_skill_doc.py`
  - Cần: `T1.1`
  - Giao tiếp: Consumes: `dispatch_frontdoor(args, root)` | Produces: `run_skill_cmd(args, root)`, `run_doc_cmd(args, root)`
  - Neo & Công cụ: `Write` `hooks/rust/tdq-dispatch/src/cli/skill_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs`, `tests/test_rust_parity_skill_doc.py`
  - Trước → Sau: `skill_inventory.py` chậm nhất kho (`375.5 ms`) và `tdq_doc_server.py url/status` tốn `162.6 ms` → Rust quét trực tiếp xuống `<= 25 ms`
  - Tiêu chí chấp nhận (EARS): KHI gọi `tdq skill --match` hay `tdq doc url|status|stop`, HỆ THỐNG PHẢI quét đủ 4 gốc Antigravity, ưu tiên `Tailscale IPv4 -> LAN -> 127.0.0.1` và kiểm `/__tdq_health` bằng `std::net` trong `<= 25 ms`
  - Logic cốt lõi: Dùng `ignore::WalkBuilder` + cache `agy plugin list` theo `mtime_ns` ở `.tdq-runtime/`, kết nối TCP socket kiểm PID + URL cho `doc_cmd.rs`, fallback `ensure` khi server chưa bật
  - Ca góc hiểm & Assert: Server chết đột ngột hoặc PID sai chủ sở hữu phải được dọn state an toàn trước khi bật lại · `assert url_line.startswith("[") and "http://" in url_line`
- [x] **T3.3** (e30m) M3: Chuyển `tdq timing` (`show/status/close/roles`) và nhóm nhỏ `config`/`lease`/`readiness`/`lsp check` sang Rust — Test: `py -3 -B -X utf8 -m pytest tests/test_rust_parity_timing_config.py tests/test_tdq_timing.py -q`
  - Req: `§2 #3, §6 Q2 & Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` định dạng bảng Markdown của `tdq_timing.py show` và cache tăng dần
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/timing_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs`, `tests/test_rust_parity_timing_config.py`
  - Cần: `T1.1, T2.1`
  - Giao tiếp: Consumes: `dispatch_frontdoor(args, root)`, `run_state_cmd(args, root)` | Produces: `run_timing_cmd(args, root)`, `run_config_cmd(args, root)`
  - Neo & Công cụ: `Write` `hooks/rust/tdq-dispatch/src/cli/timing_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs`, `tests/test_rust_parity_timing_config.py`
  - Trước → Sau: `tdq_timing.py` (`124.1 ms`), `tdq_config.py`, `tdq_lease.py`, `tdq_readiness.py` chạy Python rời → Toàn bộ chạy trong Rust `<= 25 ms`
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq timing show|status|close|roles` hoặc `tdq config|lease|readiness`, HỆ THỐNG PHẢI đọc transcript JSONL / cache hợp lệ và trả đúng từng cột số liệu
  - Logic cốt lõi: Port trình tính `observed_union_seconds` + đọc `.tdq-runtime/transcript-cache/` theo offset, hỗ trợ `tdq lsp check|kich-ban|ghi-kiem`
  - Ca góc hiểm & Assert: Không mở request vẫn trảExit `0` kèm đúng câu thông báo chuẩn của `tdq_timing.py` · `assert rc == 0 and rust_table == py_table`

**Xong P3 khi**: Toàn bộ test parity Wave 2 (`T3.1`–`T3.3`) PASS và nhóm tiện ích nóng đạt `<= 25 ms`.

## P4 — Chốt lượt nội bộ `tdq finish` & Wave 3: Điều phối đa Agent (>95% lời gọi)
- [x] **T4.1** (e25m) M2: Hợp nhất `tdq finish` gọi nội bộ hàm Rust (xóa bỏ 4–6 Python subprocess con cuối lượt) — Test: `py -3 -B -X utf8 -m pytest tests/test_rust_parity_finish.py tests/test_tdq_finish.py -q`
  - Req: `§2 #2, §3c, §6 Q3 & Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` bước tùy chọn `graphify extract` khi có tệp code thay đổi và tìm thấy binary `graphify`
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/finish_cmd.rs`, `tests/test_rust_parity_finish.py`
  - Cần: `T2.1, T2.2, T2.3, T3.1, T3.2, T3.3`
  - Giao tiếp: Consumes: `run_state_cmd(args, root)`, `lint_files_in_memory(files, root)`, `run_budget_cmd(args, root)`, `verify_archify_docs(root, args)`, `run_timing_cmd(args, root)`, `run_doc_cmd(args, root)` | Produces: `run_finish_cmd(args, root)`
  - Neo & Công cụ: `Write` `hooks/rust/tdq-dispatch/src/cli/finish_cmd.rs`, `tests/test_rust_parity_finish.py`
  - Trước → Sau: `tdq_finish.py` gọi nối tiếp 4–6 subprocess Python mất `600–1,200 ms` → Gọi trực tiếp hàm nội bộ trong RAM hết `<= 50 ms`, `0` Python con
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq finish --files ... --log ... --phase ...`, HỆ THỐNG PHẢI hoàn thành đủ các bước worklog, lint, token, timing, phase, archify, URL trong `1` tiến trình và `stdout <= 200` ký tự
  - Logic cốt lõi: Dùng `git status --porcelain -z -c core.quotepath=false` lấy tệp đổi nếu thiếu `--files`, gọi tuần tự 6 hàm nội bộ Rust không dừng khi một bước lỗi
  - Ca góc hiểm & Assert: Bước `lint` fail không được chặn ghi `worklog` hay đổi `phase`; `--dry-run` không ghi đĩa · `assert len(out.strip()) <= 200 and child_py_count == 0`
- [x] **T4.2** (e35m) M4: Chuyển trọn `tdq team` & sổ worktree (`worktree_registry`) sang Rust — Test: `py -3 -B -X utf8 -m pytest tests/test_rust_parity_team.py tests/test_tdq_team.py -q`
  - Req: `§2 #4, §6 Q4 & Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` lệnh cấm tiền tố nhánh AI và cờ `-c core.longpaths=true` trên Windows
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/worktree_registry.rs`, `tests/test_rust_parity_team.py`
  - Cần: `T1.1, T2.1`
  - Giao tiếp: Consumes: `dispatch_frontdoor(args, root)`, `run_state_cmd(args, root)` | Produces: `run_team_cmd(args, root)`
  - Neo & Công cụ: `Write` `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/worktree_registry.rs`, `tests/test_rust_parity_team.py`
  - Trước → Sau: `tdq_team.py` (`1,258x`, `170.7 ms+`) chạy Python 3,298 dòng → Toàn bộ chia wave, worktree, blackboard, evidence và validate-handoff chạy Rust
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq team assign|audit|wave|open|check|merge|clean|sweep|packet|blackboard|evidence|validate-handoff`, HỆ THỐNG PHẢI khớp 100% logic chặn file nóng & ghép shard JSONL
  - Logic cốt lõi: Port parser phụ thuộc task trong plan, thao tác nguyên tử `docs/tdq/worktrees.json`, khóa bảo vệ nhánh cấm `claude/antigravity/gemini/codex` và gọi `git worktree` trực tiếp
  - Ca góc hiểm & Assert: Nhánh bắt đầu bằng `gemini/` bị từ chối trước khi gọi `git`; `sweep --clean` giữ đúng 3 điều kiện an toàn · `assert rc != 0 and "forbidden" in err.lower()`

**Xong P4 khi**: `tdq finish` và toàn bộ bộ điều phối `tdq team` đạt `100%` parity với Python.

## P5 — Lớp tương thích ngược Python, Chuyển chỉ dẫn `tdq` & Build 3 OS
- [x] **T5.1** (e20m) M5: Gắn shim `single_spawn=True` cho `scripts/*.py`, nâng R10 kiểm cờ `tdq` & đồng bộ `0` drift — Test: `py -3 -B -X utf8 scripts/sync_plugin_scripts.py --check; py -3 -B -X utf8 -m pytest tests/test_plugin_scripts_parity.py -q`
  - Req: `§2 #5, §4, §6 Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ chữ ký CLI và hành vi fallback khi đặt `TDQ_RUST_CLI=0`
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_rust_cli.py`, `plugins/tdq-workflow-agy/scripts/tdq_state.py`, `plugins/tdq-workflow-agy/scripts/tdq_finish.py`, `plugins/tdq-workflow-agy/scripts/doc_lint.py`, `plugins/tdq-workflow-agy/scripts/mcp_policy.py`, `plugins/tdq-workflow-agy/scripts/skill_inventory.py`, `plugins/tdq-workflow-agy/scripts/tdq_doc_server.py`, `plugins/tdq-workflow-agy/scripts/tdq_timing.py`, `plugins/tdq-workflow-agy/scripts/tdq_plan_scaffold.py`, `plugins/tdq-workflow-agy/scripts/tdq_team.py`, `plugins/tdq-workflow-agy/scripts/tdq_archify.py`, `plugins/tdq-workflow-agy/scripts/tdq_domains.py`, `plugins/tdq-workflow-agy/scripts/tdq_config.py`, `scripts/`
  - Cần: `T4.1, T4.2`
  - Giao tiếp: Consumes: `run_doc_lint_cmd(args, root)`, `run_finish_cmd(args, root)`, `run_team_cmd(args, root)` | Produces: shim `single_spawn=True` trên 12 script và đồng bộ `scripts/` `0` drift
  - Neo & Công cụ: `Edit` 13 script trong `plugins/tdq-workflow-agy/scripts/` ở đầu `main()`, cập nhật R10 trong `doc_lint.py`, chạy `scripts/sync_plugin_scripts.py` đồng bộ ra `scripts/`
  - Trước → Sau: Chỉ 4 script dùng `tdq_rust_cli` (`single_spawn=False`) và R10 chỉ hiểu `.py` → Đủ 12 script ủy quyền `single_spawn=True` và R10 nhận diện hợp đồng cờ của `tdq`
  - Tiêu chí chấp nhận (EARS): KHI chạy script `.py` cũ khi không đặt `TDQ_RUST_CLI=0`, HỆ THỐNG PHẢI chuyển qua `tdq-dispatch cli --expect-version` bằng 1 spawn, đồng bộ `sync_plugin_scripts.py --check` `0` drift
  - Logic cốt lõi: Đặt dispatch đầu `main()` trước khi import module nặng; giữ nguyên nhánh Python phía dưới cho Group C và test đối chứng
  - Ca góc hiểm & Assert: `sync_plugin_scripts.py --check` thoát `0`; không tạo bất kỳ tệp `.pyc` nào · `assert drift_count == 0`
  - Dùng: `tdq-plan`
  - Để: Bảo đảm lớp vỏ tương thích `scripts/*.py` không phá vỡ hợp đồng sóng kiểm định ở `tdq_plan_scaffold.py` và `doc_lint.py`
  - Ra: `plugins/tdq-workflow-agy/scripts/doc_lint.py`, `plugins/tdq-workflow-agy/scripts/tdq_plan_scaffold.py`
  - Kiểm: `py -3 -B -X utf8 scripts/sync_plugin_scripts.py --check`
  - Không dùng cho: Không sửa nội dung các file Markdown hướng dẫn ở task này (thuộc `T5.2`)
- [~] **T5.2** (e20m) M5: Chuyển chỉ dẫn trong `rules/`, `skills/`, `agents/` sang dùng `tdq`, cập nhật ngân sách token & `CHANGELOG.md` — Test: `py -3 -B -X utf8 scripts/token_budget.py --kiem; py -3 -B -X utf8 scripts/doc_lint.py plugins/tdq-workflow-agy/skills; py -3 -B -X utf8 scripts/i18n_check.py`
  - Req: `§2 #5, §4, §5, §6 Q6` · Ngoài phạm vi: `GIỮ NGUYÊN` `AGENTS.md <= 2,500 B`, tổng `always-on <= 5,000 B` và nội dung tiếng Anh cố định trong `rules/`/`skills/`
  - Chạm: `plugins/tdq-workflow-agy/rules/AGENTS.md`, `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `plugins/tdq-workflow-agy/rules/domain-mcp-first.md`, `plugins/tdq-workflow-agy/skills/**`, `plugins/tdq-workflow-agy/agents/*.md`, `skills/**`, `docs/tdq/token-budget.json`, `CHANGELOG.md`
  - Cần: `T5.1`
  - Giao tiếp: Consumes: `run_doc_lint_cmd(args, root)` | Produces: bộ rule/skill gọi thẳng `tdq` không qua Double-Spawn và `docs/tdq/token-budget.json` cập nhật
  - Neo & Công cụ: `Edit` các file trong `plugins/tdq-workflow-agy/{rules,skills,agents}/`, đồng bộ `skills/`, chạy `scripts/token_budget.py`
  - Trước → Sau: Toàn bộ skill/rule hướng dẫn gọi `py -3 ${PLUGIN_ROOT}/scripts/tdq_*.py` → Gọi gọn `tdq <nhóm> <lệnh>` giúp bỏ hoàn toàn Double-Spawn
  - Tiêu chí chấp nhận (EARS): KHI chạy `token_budget.py --kiem`, `doc_lint.py` và `i18n_check.py`, HỆ THỐNG PHẢI đạt `0` lỗi, `AGENTS.md <= 2,500 B`, `always-on <= 5,000 B`
  - Logic cốt lõi: Đổi cú pháp lệnh mẫu sang `tdq` kèm ghi chú fallback `tdq_rust_cli.py`, cập nhật chữ ký SHA-256 ở `token-budget.json`
  - Ca góc hiểm & Assert: Kiểm tra mọi flag `tdq ...` viết trong skill đều hợp lệ qua R10 · `assert len(agents_md_bytes) <= 2500`
  - Dùng: `tdq-spec`
  - Để: Bảo đảm mọi cập nhật trong skill/template giữ đúng chuẩn 2 vùng và ngân sách prompt của Spec đã duyệt
  - Ra: `plugins/tdq-workflow-agy/skills/tdq-spec/SKILL.md`, `docs/tdq/token-budget.json`
  - Kiểm: `py -3 -B -X utf8 scripts/token_budget.py --kiem`
  - Không dùng cho: Không tự động cài đè bản local hay đẩy nhánh git ở bước này
- [ ] **T5.3** (e25m) M5: Build Rust 3 OS thật, đồng bộ `bin/`, kiểm kích thước `<= 4.5 MB`, làm mới Master Portal & `agy plugin validate` — Test: `agy plugin validate --strict plugins/tdq-workflow-agy; py -3 -B -X utf8 scripts/tdq_simulate_verify.py; py -3 -B -X utf8 scripts/tdq_archify.py status --json`
  - Req: `§2 #5, §6 Q5 & Q6` · Ngoài phạm vi: `GIỮ NGUYÊN` `0 .pyc` và không chạm file cấu hình cá nhân ngoài repo
  - Chạm: `plugins/tdq-workflow-agy/bin/**`, `bin/**`, `docs/architecture/**`
  - Cần: `T5.2`
  - Giao tiếp: Consumes: `dispatch_frontdoor(args, root)` | Produces: 3 binary `Windows x64`, `Linux musl` (`ubuntu-100-95` + verify `nuc`), `macOS arm64` (`mbair`), Master Portal `current`
  - Neo & Công cụ: `Edit` qua build script trên 3 OS thật, đặt `+x` cho binary POSIX, chạy `scripts/tdq_archify.py sync-master`
  - Trước → Sau: Nhị phân `2.1.0` mới có 8 lệnh đọc nhẹ → Bộ nhị phân 3 OS chứa đủ Wave 1–3 cùng `tdq` dưới trần `4.5 MB`
  - Tiêu chí chấp nhận (EARS): KHI đóng gói và mô phỏng xong, HỆ THỐNG PHẢI đạt `cargo clippy` `0` cảnh báo và `cargo test` `100%` trên cả 3 OS, `tdq-dispatch.exe <= 4,718,592 B`, Master Portal `current` và `agy plugin validate --strict` `0` lỗi
  - Logic cốt lõi: Build `--release --locked` trên Windows, Linux (`ubuntu-100-95`), macOS (`mbair`), kiểm tra magic bytes & SHA-256 parity giữa `plugins/tdq-workflow-agy/bin/` và `bin/`
  - Ca góc hiểm & Assert: Dọn sạch thư mục tạm `/tmp/tdq-build*` trên máy từ xa; cấp quyền git mode `100755` cho Linux/macOS · `assert exe_path.stat().st_size <= 4718592`

**Xong P5 khi**: Đủ `3` binary OS thật vượt `cargo test`, `tdq_simulate_verify.py` `PASS`, `sync_plugin_scripts.py` `0` drift và `agy plugin validate --strict` `0` lỗi.

## Cụm song song
- **Wave 1 (tuần tự trên nhánh chính):** `T1.1` (dựng `tdq` frontdoor + `passthrough.rs` + khung 10 module + `install.py`).
- **Wave 2 (3 luồng song song, `Workspace: branch`):** `T2.1` (`state_cmd.rs` + `lock.rs`) || `T2.2` (`doc_lint_cmd.rs`) || `T2.3` (`scanners.rs`: MCP + budget + domains Unicode) — 0 tệp trùng.
- **Wave 3 (3 luồng song song, `Workspace: branch`):** `T3.1` (`archify_status.rs` + `plan_cmd.rs`) || `T3.2` (`skill_cmd.rs` + `doc_cmd.rs`) || `T3.3` (`timing_cmd.rs` + `config_cmd.rs`) — 0 tệp trùng.
- **Wave 4 (2 luồng song song, `Workspace: branch`):** `T4.1` (`finish_cmd.rs` gộp nội bộ) || `T4.2` (`team_cmd.rs` + `worktree_registry.rs`) — 0 tệp trùng.
- **Wave 5–8 (tuần tự trên nhánh chính sau khi hợp nhất):** `T5.1` (Python shims + sync `0` drift) → `T5.2` (cập nhật `rules/`/`skills/`/`token-budget.json`) → `T5.3` (Build 3 OS + Master Portal + `agy validate`) → `T6.1` (`TDQ_LOG=0`) → `T6.2` (Benchmark `Q1–Q3` + Full `pytest` + Cargo + QC `full`).

## Luật file nóng (một file, nhiều task chạm)
Mọi điểm chạm dùng chung (`hooks/rust/tdq-dispatch/src/main.rs` và `hooks/rust/tdq-dispatch/src/cli/mod.rs` kèm stub chữ ký của 10 module mới) được khóa tập trung tại `T1.1` (Wave 1) trước khi tách sang 3 wave song song; các task ở P2, P3, P4 chỉ chỉnh đúng cặp module `.rs` và test parity riêng của mình (`0` xung đột merge).

## P6 — Log & test bắt buộc

- [ ] **T6.1** (e10m) Log service Rust CLI bật mặc định (`TDQ_LOG=0` tắt hoàn toàn stderr) — Test: `py -3 -B -X utf8 -m pytest tests/test_tdq_log_rust_cli.py -q`
  - Req: `§4, §6 Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` format log ISO-8601 chuẩn `[YYYY-MM-DDTHH:MM:SSZ]`
  - Chạm: `tests/test_tdq_log_rust_cli.py`
  - Cần: `T5.3`
  - Giao tiếp: Consumes: `dispatch_frontdoor(args, root)`, `run_finish_cmd(args, root)`, `run_team_cmd(args, root)` | Produces: bộ test xác minh ISO log bật khi mặc định/TDQ_LOG=1 và rỗng 0 byte khi `TDQ_LOG=0`
  - Neo & Công cụ: `Write` `tests/test_tdq_log_rust_cli.py`
  - Trước → Sau: Chưa có kiểm định log cho các subcommand CLI mới → Kiểm phủ cả mặc định bật và `TDQ_LOG=0` im lặng
  - Tiêu chí chấp nhận (EARS): KHI chạy mọi lệnh `tdq` với `TDQ_LOG=0`, HỆ THỐNG PHẢI không ghi bất kỳ dòng nào ra `stderr`; khi `TDQ_LOG=1`, phải có log ISO-8601
  - Logic cốt lõi: Thực thi từng nhóm lệnh `tdq` trong tiến trình con với 3 cấu hình `TDQ_LOG` (unset, `1`, `0`) và kiểm `stderr`
  - Ca góc hiểm & Assert: Cả trường hợp passthrough Group C cũng tôn trọng `TDQ_LOG=0` · `assert proc_muted.stderr == ""`
- [ ] **T6.2** (e15m) Benchmark thực đo tốc độ `Q1–Q3`, Group C passthrough `Q7` và trọn bộ `pytest` + `cargo` — Test: `py -3 -B -X utf8 -m pytest -n auto --dist=loadgroup --tb=short -q`
  - Req: `§6 Q1–Q7` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ `2,874+` test cũ không bỏ qua
  - Chạm: `docs/tdq/artifacts/2026-12-01-0029-chuyen-lenh-sang-rust/bench-rust-cli.json`
  - Cần: `T5.3`
  - Giao tiếp: Consumes: `dispatch_frontdoor(args, root)`, `run_finish_cmd(args, root)`, `run_skill_cmd(args, root)`, `run_doc_cmd(args, root)` | Produces: số liệu đo `N=5` median cho `Q1–Q3` và kết quả QC toàn repo
  - Neo & Công cụ: `Write` `docs/tdq/artifacts/2026-12-01-0029-chuyen-lenh-sang-rust/bench-rust-cli.json`
  - Trước → Sau: Mới có số liệu đo nền ban đầu (Python `96–375 ms`, finish ~1s) → Ghi lại kết quả đo thực tế sau khi gộp vào Rust (`<= 15 ms` / `<= 25 ms` / `<= 50 ms`)
  - Tiêu chí chấp nhận (EARS): KHI đo trên Windows thật (`N=5`), HỆ THỐNG PHẢI đạt `Q1 <= 15 ms`, `Q2 <= 25 ms`, `Q3 <= 50 ms`, Group C passthrough `100%` PASS và `0` test fail toàn repo
  - Logic cốt lõi: Đo 1 warmup + 5 lần thật bằng `tdq.exe` trực tiếp, chạy `cargo clippy --all-targets -- -D warnings`, `cargo test --locked`, `pytest -n auto --dist=loadgroup`, đếm `.pyc`
  - Ca góc hiểm & Assert: Không tự đánh dấu PASS nếu có bất kỳ assertion skip hay timeout · `assert q1_ms <= 15.0 and q2_ms <= 25.0 and q3_ms <= 50.0`
  - Dùng: `tdq-qc-report`
  - Để: Đối chiếu toàn bộ bằng chứng đo tốc độ, parity và kết quả kiểm định độc lập vào báo cáo cuối cùng
  - Ra: `docs/tdq/qc/2026-12-01-0029-chuyen-lenh-sang-rust.md`, `docs/tdq/reports/2026-12-01-0029-chuyen-lenh-sang-rust.md`
  - Kiểm: `py -3 -B -X utf8 -m pytest -n auto --dist=loadgroup --tb=short -q`
  - Không dùng cho: Không bỏ qua bước chạy `tdq-qc-tester` và `tdq-reviewer` độc lập

## Definition of Done
- [ ] Q1 Độ trễ nhóm lệnh lõi (`tdq state get/next`, `tdq mcp check`, `tdq budget --kiem`) đạt trung vị `<= 15 ms` — `tdq.exe bench` (`bench-rust-cli.json`)
- [ ] Q2 Độ trễ nhóm tiện ích nóng (`tdq skill match`, `tdq archify status`, `tdq doc url`, `tdq lint`, `tdq timing status`) đạt trung vị `<= 25 ms` — `tdq.exe bench` (`bench-rust-cli.json`)
- [ ] Q3 Độ trễ chốt cuối lượt (`tdq finish --files ... --phase ...`) đạt trung vị `<= 50 ms` với `0` tiến trình Python con — `tests/test_rust_parity_finish.py`
- [ ] Q4 Độ phủ lời gọi hằng ngày chạy thuần trong Rust đạt `>= 85%` sau Wave 1+2 và `>= 95%` sau Wave 3 trên tập 5,431 lời gọi mẫu — đối chiếu bảng kiểm toán
- [ ] Q5 Đối sánh 1:1 giữa Rust và Python trên Golden Parity Tests đạt `100%` khớp; `cargo clippy` `0` cảnh báo, `cargo test --locked` `100%` PASS, trọn bộ `pytest -n auto --dist=loadgroup` `100%` PASS — `py -3 -B -X utf8 -m pytest -n auto --dist=loadgroup --tb=short -q`
- [ ] Q6 Ngân sách kích thước & chất lượng gói: `tdq-dispatch.exe <= 4.5 MB`, `AGENTS.md <= 2500 B`, `always-on <= 5000 B`, `0 .pyc`, `agy plugin validate --strict` `0` lỗi trên `3` OS thật — `py -3 -B -X utf8 scripts/token_budget.py --kiem` & `agy plugin validate --strict plugins/tdq-workflow-agy`
- [ ] Q7 Chuyển tiếp ngầm Group C & khóa thoát `TDQ_RUST_CLI=0`: `100%` lệnh Group C (`tdq test`, `tdq archify render`, `tdq setup`, `tdq vision-diff`) chạy đúng qua `tdq` trên Windows/Linux/macOS — `py -3 -B -X utf8 -m pytest tests/test_tdq_frontdoor.py -q`
