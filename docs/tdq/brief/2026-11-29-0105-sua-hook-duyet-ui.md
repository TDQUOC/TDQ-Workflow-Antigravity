# BRIEF — Triển khai Phương án A sửa triệt để lỗi hook chặn duyệt trên giao diện câu hỏi
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

## Nguyên văn

> 1 và mở request handle phương án A giúp tôi

- **Mục tiêu:** Triển khai trọn vẹn Phương án A từ báo cáo điều tra `2026-11-29-0018-loi-hook-chan-duyet-ui` để cho phép người dùng duyệt song song trên cả giao diện câu hỏi (`ask_question` / `AskUserQuestion`) lẫn ô chat mà không bị chặn sai bởi `[TDQ:APPROVE]` hay `[TDQ:GIT]`, vẫn giữ đủ 4 chốt chống giả mạo.
- **Phạm vi ban đầu:** Cập nhật `hooks/hooks.json`, `tools/patches/agy_manifests.py`, `tools/patches/agy_hooks.py`, Rust `hooks/rust/tdq-dispatch/` (`protocol.rs`, `post_tool_use.rs`), Python `hooks/scripts/` (`prompt_context.py`, `search_observe.py`, `bash_gate.py`) + plugin Antigravity, viết bộ test Red → Green cho `EV-001`..`EV-006` và các ca chống giả mạo, build lại nhị phân và đồng bộ plugin.
- **Điểm cần làm rõ:** Chọn pipeline thực thi (`chuyên sâu / deep` hay `nhanh / express`) và xác nhận loại request (`bugfix`).

## Hiểu & kiến thức

- **Chuỗi công cụ & LSP nền:** `rustc 1.99.0 (b940084d7 2026-09-28)`, `cargo 1.99.0 (5f94df478 2026-08-27)`, máy Windows hiện không có `cargo zigbuild` (`NO_ZIGBUILD`) nên biên dịch native `tdq-dispatch.exe` và đóng gói qua `tools/build_agy_plugin.py --allow-host-only-skew` sau khi chép nhị phân mới vào `bin/tdq-dispatch.exe`. Rust LSP bậc 8 đạt (`14` tham chiếu so với `12`); Python module `python:.` áp dụng `--bo-qua-lsp` có lý do xác thực do server MCP `tdq-workflow-agy_lsp` chưa cấu hình Python.
- **Lý do bỏ qua vòng chọn vùng (scope round):** Phạm vi kỹ thuật đã được khóa từ báo cáo điều tra `2026-11-29-0018-loi-hook-chan-duyet-ui` theo Phương án A (cầu nối `PostToolUse` + vá `prompt_context.py`), chỉ còn chốt đồng bộ local và mức QC.
- **Số đo nền độ trễ:** Đo 5 lần gọi `bin/tdq-dispatch.exe --event PostToolUse --host agy` qua subprocess Python trên Windows cho `median_ms = 8.2`, `max_ms = 9.77` ms (bao gồm chi phí khởi tạo tiến trình).

### Khảo sát mã nguồn 3 chiều

| Vùng file chạm | Phát hiện qua lớp nào (Grep/LSP/Graphify) | Tác động & quan hệ |
|---|---|---|
| `hooks/hooks.json`, `tools/patches/agy_manifests.py`, `plugins/tdq-workflow-agy/hooks.json` | Grep (`tdq-post-tool-observe`, `AskUserQuestion`) | Bổ sung `AskUserQuestion` (Claude) và `ask_question\|ask_user_question` (Antigravity) vào `PostToolUse` |
| `hooks/rust/tdq-dispatch/src/protocol.rs`, `command_parser.rs`, `storage.rs`, `events/post_tool_use.rs`, `pre_invocation.rs`, `stop_streak.rs` | LSP (`find_references`: `handle_pre_tool_use_for_host` 14 refs, `route_post_tool_use` 4 refs) + đọc mã nguồn | Xử lý `PostToolUse` UI approval & `git_grants`, làm mới `mtime` `turn-meta-<sid>.json`, miễn trừ đường dẫn ngoài repo `../` và fallback `stop_streak.rs` (`EV-008`) |
| `hooks/scripts/prompt_context.py`, `search_observe.py`, `bash_gate.py`, `edit_gate.py`, `stop_gate.py` | Grep + Graphify (`search_observe` ảnh hưởng `search_gate.py`, `lsp_gate.py`) | Đồng bộ fallback Python `PostToolUse`, bỏ ghi đè `prompt` tại dòng `485`, hỗ trợ `"A1: (Recommended) ..."`, tách chú thích sau ` — `, miễn `../` ngoài repo ở `edit_gate`/`stop_gate` |
| `tools/patches/agy_hooks.py`, `tools/patches/agy_dispatch.py` | Grep (`_patch_prompt_context`, `_route_post_tool_use`) + Graphify (`tdq-workflow-agy/hooks/scripts/lsp_gate.py`) | Vá dòng `671` của plugin AGY và bảo toàn `signal` UI khi `PreInvocation` chạy giữa lượt (`EV-007`) |
| `tools/build_agy_plugin.py`, `tools/install_agy_plugin.py`, `bin/tdq-dispatch.exe`, `tests/`, `hooks/rust/tdq-dispatch/` | Grep (`_resolve_binary_source`, test hooks) | Chép nhị phân Windows vừa build vào `bin/tdq-dispatch.exe` trước khi chạy `build_agy_plugin.py`; thêm test Red → Green khóa đủ `EV-001`..`EV-007` và `4` chốt chống giả mạo |

### Phân tích gốc rễ & Chốt thiết kế

- **Các điểm gãy đã kiểm chứng (`EV-001`..`EV-006`) cộng phát hiện mới `EV-007`:**
  1. `EV-002` — `hooks/hooks.json:103-122` và `tools/patches/agy_manifests.py:90-98` thiếu `AskUserQuestion` / `ask_question|ask_user_question` trong `PostToolUse`.
  2. `EV-001` — `post_tool_use.rs:165-191`, `search_observe.py:180-220` và `dispatch.py:177-183` bỏ qua phản hồi UI, không ghi `signal` `approve_pending(matched=true)`.
  3. `EV-003` — Duyệt nối tiếp `spec` → `plan` → `mode` trong cùng lượt bị `bash_gate.py:96-129` chặn vì thiếu `signal` cho cổng kế tiếp.
  4. `EV-004` — `LETTER` và `QUESTION`/`_GIT_GRANT_NEG_RE` trong `prompt_context.py` đánh trượt định dạng `"A1: (Recommended) ..."` và nút có chú thích như `xác nhận` hoặc `(không force-push)`.
  5. `EV-005` — Xác nhận `git push` qua hộp thoại UI không cấp `git_grants` vào `turn-meta-<sid>.json`, khiến `pre_tool_use.rs:1197-1271` chặn `[TDQ:GIT]`.
  6. `EV-006` — `hooks/scripts/prompt_context.py:485` và bản plugin dòng `671` gán đè `prompt = payload.get("prompt") or ""`, làm rớt đầu vào ở `user_message`/`lastUserInput`/transcript.
  7. `EV-007` (phát hiện mới khi đọc sâu `pre_invocation.rs:221-223` & `agy_hooks.py:2581-2612`) — Sau `set spec_file=...` hoặc `approve spec`, `state.json` mới hơn `turn-meta-<sid>.json` khiến `PreInvocation` kế tiếp không tạo lượt mới (`is_new_turn=False`) nhưng vẫn chạy nhánh `if pending:` ở dòng `666` trên prompt cũ đầu lượt và ghi đè `signal(matched=False)` lên tín hiệu `PostToolUse` vừa tạo.
  8. `EV-008` (phát hiện thực tế khi trình duyệt Spec ở `phase=spec` ngày `2026-11-29T01:23`) — Ghi tệp ngoài repo (`../../../.gemini/antigravity/brain/.../scratch/commit_msg.txt`) tạo dòng `observe: edit` qua `edit_gate.py:202`; khi `turns-<sid>.jsonl` thiếu `turn_start` và `tdq_finish.py` ghi `workinglog` qua Python I/O (không sinh `observe: log_written`), `stop_streak.rs:34-51,204-218` không miễn trừ `../` và không ủy quyền `stop_gate.py`, gây vòng lặp chặn cứng `[TDQ:LOG]`.
- **Hướng chọn — Phương án A:** Cầu nối `PostToolUse` chuẩn hóa cả Rust lẫn Python fallback với `4` chốt an toàn (`!is_mcp_wrapper`, `!is_subagent`, đối chiếu chặt với `tool_input.questions` trước khi tách chú thích sau ` — `, khóa đúng cổng `pending` / lượt đang mở `turn_closed == false`), cộng làm mới `mtime` `turn-meta` và bảo toàn tín hiệu khi `agy_mode and not is_new_turn`.
- **Đã loại:** Phương án B (`--via-ui` hoặc quét ngược transcript ở `PreToolUse` — dễ bị model tự truyền cờ hoặc trễ ghi transcript); Phương án C (cấm dùng UI ở cổng duyệt — làm hỏng trải nghiệm).
- **Quyết định triển khai đã chốt:** `sync_local = true` (sau khi sửa code và test xanh sẽ chạy `build_agy_plugin.py --allow-host-only-skew` + `install_agy_plugin.py --sync-local-mcp` cập nhật thẳng vào `~/.gemini/config/plugins/tdq-workflow-agy`, không bump version, không `git push`); mức QC = `full`.

### Năng lực dùng được

Phân vân → DÙNG. Kiểm kê ngày 2026-11-29: 42 skill trên đĩa, cộng 27 skill built-in trong context (tổng 69; trừ 10 skill khung TDQ còn 59). Không xoá bảng này kể cả khi không có dòng DÙNG nào.

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| tdq-intake | plugin:tdq-workflow-agy | NỀN | Khung quy trình pha mở yêu cầu & phân tích |
| tdq-conventions | plugin:tdq-workflow-agy | NỀN | Khung quy tắc dùng chung & git/log |
| tdq-spec | plugin:tdq-workflow-agy | NỀN | Khung viết đặc tả & Archify BA |
| tdq-plan | plugin:tdq-workflow-agy | NỀN | Khung tách task TDD & contract |
| tdq-build | plugin:tdq-workflow-agy | NỀN | Khung thực thi Red → Green & QC |
| tdq-setup | plugin:tdq-workflow-agy | NỀN | Khung kiểm tra công cụ tìm kiếm |
| tdq-status | plugin:tdq-workflow-agy | NỀN | Khung báo cáo trạng thái state |
| tdq-check-status | plugin:tdq-workflow-agy | NỀN | Khung khôi phục trạng thái trên đĩa |
| tdq-checkportable | plugin:tdq-workflow-agy | NỀN | Khung kiểm tra gói portable |
| tdq-lean | plugin:tdq-workflow-agy | NỀN | Khung rà soát tinh gọn sau sửa |
| Đã xét 59 skill khác | user/plugin/built-in | KHÔNG | khác lĩnh vực |

### Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Toàn bộ luồng hook, schema payload và test đều là mã nội bộ đã đọc trực tiếp |
| Interview | CÓ | Chốt đồng bộ cài đặt local và chọn mức QC trước khi khóa đặc tả |
| Spec & Archify BA | CÓ | Bắt buộc ở chế độ deep để khóa ranh giới 5 module, 4 chốt bảo mật và điều kiện QC |
| Plan | CÓ | Chia task kèm test Red → Green tách bạch giữa Rust, Python fallback và build plugin |
| Implement (TDD Red -> Green) | CÓ | Viết test phản chứng `EV-001`..`EV-007` đỏ trước rồi vá mã nguồn cho xanh toàn bộ |
| QC | CÓ | Bắt buộc kiểm chứng trọn điều kiện Đạt ở mục 6 theo mức QC đã chọn |
| QC độc lập (agent) | BỎ | Mặc định theo `muc_qc=full`; chỉ bật thành CÓ nếu người dùng chọn `ultra` ở vòng phỏng vấn |
| Report | CÓ | Bắt buộc xuất cặp báo cáo đề xuất/hoàn tất Markdown + Archify HTML trước khi đóng nhánh |

## Hỏi đáp

- **Câu 1 (2026-11-29T01:10:41+07:00):** Bạn muốn chạy pipeline nào cho yêu cầu triển khai Phương án A sửa lỗi hook chặn duyệt UI (loại request: bugfix)?
  - Tùy chọn: `A (đề xuất): Chế độ chuyên sâu (deep)` · `B: Chế độ nhanh (express)`
  - Người dùng chọn: `A1: (Recommended) Chế độ chuyên sâu (deep) — Chạm nhiều tầng an ninh cốt lõi (hooks.json, Rust tdq-dispatch, Python fallback, đóng gói AGY) nên khóa chặt đặc tả và kế hoạch test trước khi sửa`
- **Câu 2 (2026-11-29T01:19:49+07:00):** Sau khi sửa code và chạy test xanh trong repo, bạn có muốn đồng bộ luôn bản sửa vào thư mục cài đặt local trên máy hiện tại không?
  - Tùy chọn: `A (đề xuất): Có — build lại plugin và cài đồng bộ luôn vào ~/.gemini/config/plugins/tdq-workflow-agy` · `B: Không — chỉ sửa mã nguồn trong repo`
  - Người dùng chọn: `A1: (Recommended) Có — build lại plugin và cài đồng bộ luôn vào ~/.gemini/config/plugins/tdq-workflow-agy (không bump version, không git push)`
- **Câu 3 (2026-11-29T01:19:49+07:00):** Request này bạn muốn QC tới mức nào?
  - Tùy chọn: `A (đề xuất): full` · `B: lite` · `C: ultra`
  - Người dùng chọn: `A2: (Recommended) full — DoD + trọn unit test + hồi quy vùng chạm + ràng buộc kiến trúc + clean code. Không chạy runtime test`
- **Câu 4 (2026-11-29T01:19:49+07:00):** Bạn muốn bổ sung thêm gì không?
  - Người dùng chọn: `A3: (Recommended) Không, đủ rồi — làm tiếp đi`
