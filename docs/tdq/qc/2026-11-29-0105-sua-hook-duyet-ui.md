# QC Request: Sửa dứt điểm hook duyệt UI & ngoại lệ ngoài repo (Phương án A)

- Request: `2026-11-29-0105-sua-hook-duyet-ui`
- Spec: [2026-11-29-0105-sua-hook-duyet-ui.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/spec/2026-11-29-0105-sua-hook-duyet-ui.md)
- Plan: [2026-11-29-0105-sua-hook-duyet-ui.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/plan/2026-11-29-0105-sua-hook-duyet-ui.md)
- Nhánh: `bugfix/sua-hook-duyet-ui` (nhánh gốc `dev`)
- Mức QC: `full`

> **Tóm tắt dễ hiểu:** Đợt kiểm thử mức `full` xác nhận cả hai luồng duyệt bằng hộp thoại giao diện và duyệt trực tiếp qua chat đều thông suốt trên cả engine Rust lẫn Python fallback, không còn tự chặn `[TDQ:APPROVE]` hoặc `[TDQ:GIT]`. Toàn bộ bốn chốt chống giả mạo từ chối `100%` trường hợp bọc MCP, subagent, phủ định và sai cổng; ghi chú ngoài repo không còn kích hoạt vòng lặp `[TDQ:LOG]`; kiểm toán bảo mật đạt `STATUS: CLEAN` với `0` lỗ hổng còn tồn đọng.

## 1. Dev Behavior QC Card

- **Hạng mục kiểm tra:** Đáp ứng đầy đủ 8 điều kiện biên `EV-001`..`EV-008` và 9 tiêu chí DoD `Q1`–`Q9` trên đồng thời Antigravity 2.0, Claude Code fallback, `tdq-dispatch.exe` và gói cài đặt cục bộ `~/.gemini/config/plugins/tdq-workflow-agy`.
- **Trạng thái cổng:** Đạt toàn bộ `Q1`–`Q9`, `QC-F1`–`QC-F4`, và `tdq-security-reviewer = STATUS: CLEAN`.

### Bảng đối chiếu 5 câu hỏi SOLID & QC-F1–QC-F4

| Kiểm tra | Hạng mục & Phạm vi | Kết quả | Bằng chứng đo thực tế |
|---|---|---|---|
| **SRP** | Tách trách nhiệm phân tích câu trả lời UI, tiền kiểm ngữ cảnh, ghi `approve_pending` / `git_grants`, lọc path ngoài repo | Đạt | `post_tool_use.rs`, `stop_streak.rs`, `prompt_context.py`, `stop_gate.py` đều tách hàm chuyên biệt không gộp trách nhiệm |
| **OCP** | Mở rộng nhận diện tool UI và biến thể cổng (`quick`/`spec`/`plan`/`mode`) qua bảng ánh xạ thay vì nhánh lặp | Đạt | Khớp `ask_question|ask_user_question|AskUserQuestion` qua bảng ánh xạ cổng và `via="ui"` trong cả Rust & Python |
| **LSP** | Hành vi đồng nhất giữa bản trả về giao thức Antigravity (`injectSteps`/empty JSON) và Claude (`hookSpecificOutput`/standalone exit `0`) | Đạt | Suite `test_rust_dispatch_parity.py` & `_verify_claude_turn_reset` xác nhận 100% đồng nhất |
| **ISP** | Không ép module phụ thuộc vào interface thừa; bản sửa `agy_hooks.py` chỉ chèn đúng nhánh lọc `via == "ui"` | Đạt | `prompt_context_preserve_ui_signal_midturn` chỉ thêm kiểm tra `_r.get("via") == "ui"` không rò rỉ dữ liệu ngoài cổng UI |
| **DIP** | Hook giao thức tách khỏi logic phân loại cốt lõi (`command_parser.rs` & `tdq_state.py`) | Đạt | Biên phụ thuộc sạch; không có import chéo từ `scripts/` sang `hooks/` hay `tests/` |
| **QC-F1** | Giới hạn độ dài hàm `<= 50` dòng | Đạt | Kiểm AST Python (`prompt_context.py`, `stop_gate.py`) & parser Rust (`post_tool_use.rs`, `stop_streak.rs`): `over=[]` |
| **QC-F2** | Zero dead code, mọi nhánh vá `via == "ui"` đều có test thật | Đạt | Xóa bỏ hoàn toàn fake `turn_start`, loại import thừa `turn_log_read`, thêm `test_ev008` + `test_r1` + parity |
| **QC-F3** | Tuân thủ biên kiến trúc lớp (`docs/kien-truc.md`) | Đạt | Quét AST toàn bộ `scripts/` và `hooks/scripts/`: `QC_F3_AST_BOUNDARY_OK` (`0` vi phạm) |
| **QC-F4** | Bao phủ kiểm thử hành vi thật + benchmark/logging | Đạt | Rust `57/57`, `smoke-e2e` `430/430`, `tron-bo` `5135 passed` (ca contention solo `9/9`), `Q8 = 7.61 ms`, `TDQ_LOG=0/1` |

## 2. Kết quả 9 tiêu chí DoD (`Q1`–`Q9`)

| Tiêu chí | Mô tả & Lệnh kiểm chứng | Kết quả | Chi tiết quan sát |
|---|---|---|---|
| `Q1` | Đăng ký `PostToolUse` khớp `AskUserQuestion` & `ask_question\|ask_user_question` (`tests/test_agy_plugin_validate.py -q -k post_tool_ask`) | PASS | `1 passed, 11 deselected in 0.11s`; `agy.EXE plugin validate --strict` -> `findings: []` |
| `Q2` | `PostToolUse` mở khóa `[TDQ:APPROVE]` cho `quick`, `spec`, `plan`, `mode` (`EV-001`, `EV-002`) (`tests/test_rust_dispatch_parity.py -q -k "ui_approval"`) | PASS | `1 passed, 59 deselected in 19.46s` (parity 1-1 Rust & Python) |
| `Q3` | Duyệt nối tiếp `spec -> plan -> mode` & bảo toàn giữa lượt `via == "ui"` (`EV-003`, `EV-007`) | PASS | `test_ui_approval_ev001_to_ev008_and_spoof_guards_parity` & `test_r1_turn_detection_repeated_1a_and_no_midturn_git` xanh |
| `Q4` | Phân loại `"A1: (Recommended) ..."` và giữ nguyên `user_message` / `lastUserInput` / `transcriptPath` (`EV-004`, `EV-006`) (`tests/test_prompt_context.py -q`) | PASS | `50 passed, 128 subtests passed in 19.83s` |
| `Q5` | Cổng `[TDQ:GIT]` cấp `"push"` kể cả mô tả `(không force-push)`, reset sang lượt mới, chặn `--force`/`-f`/`clean + push` (`EV-005`) | PASS | `test_ui_approval_ev001_to_ev008_and_spoof_guards_parity` (`c-ev5-*`, `c-ev5-claude-reset`) xanh trên cả Rust & Python |
| `Q6` | Bốn chốt chống giả mạo (`call_mcp_tool`, subagent, `Other` phủ định, sai cổng/`turn_closed`) (`cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --quiet`) | PASS | `53 passed` (lib) + `4 passed` (main) = `57 passed, 0 failed` |
| `Q7` | Đóng gói `plugins/tdq-workflow-agy/` & đồng bộ `~/.gemini/config/plugins/tdq-workflow-agy` + kiểm thử `full` | PASS | SHA-256 `bin/tdq-dispatch.exe` = `09725C82...1A2`; `prompt_context.py` = `E379650D...CA4F`; `smoke-e2e` `430/430`; `tron-bo` `5135/5136` + solo `9/9` |
| `Q8` | Độ trễ trung vị `tdq-dispatch.exe --event PostToolUse --host agy <= 50 ms` & `TDQ_LOG=0/1` | PASS | Đo trực tiếp `Q8_MEDIAN_MS=7.61 ms` (`[8.85, 7.08, 7.8, 7.02, 7.61]`), `TDQ_LOG=0` `stderr=''`, `TDQ_LOG=1` log ISO |
| `Q9` | Ngoại lệ tệp ngoài repo `../` & thiếu `turn_start` không gây lặp `[TDQ:LOG]` (`EV-008`) (`tests/test_rust_dispatch_parity.py -q -k "ui_approval or sh2_log"`) | PASS | `2 passed, 58 deselected in 24.12s`; `tests/test_stop_gate.py` xanh và bán kính `stop_gate.py` giữ nguyên `<= 20` (`test_tdq_test.py`) |

## 3. Bằng chứng & Chuỗi chạy tổng hợp

- **Độ dài hàm & Biên kiến trúc (sau lần sửa cuối):**
  - `prompt_context.py`, `stop_gate.py`, `post_tool_use.rs`, `stop_streak.rs`: `0` hàm nghiệp vụ vượt `50` dòng (`over=[]`).
  - Rà AST lớp (`scripts/` và `hooks/scripts/`): `QC_F3_AST_BOUNDARY_OK` (`0` vi phạm).
- **Biên lai `tdq_test.py` (lần chạy cuối sau cùng bản vá `via == "ui"`):**
  - `smoke-e2e --changed --workers auto`: `430 passed, 239 subtests passed in 163.85s (0:02:43)` — `status=PASS` — `sha256: 500defbbf480d2a7be45fad705a91f965e3efccc71c035db13c7f5048128cf46`.
  - `tron-bo --workers auto --fresh --reuse off` (lượt 2/ngân sách 3, 251 module): `5135 passed, 1 failed, 37 skipped, 3137 subtests passed in 356.30s (0:05:56)` — `sha256: 0d60a7c5e67d42286a95c100a46f65fee0f717121a6b7645694ad86e713369c3`. Điểm `1 failed` duy nhất là `tests/test_tdq_simulate_verify.py::test_full_six_layer_verify_compiled_plugin_and_snapshot_invariant` bị tranh chấp CPU ở lớp `T4` khi chạy song song `-n auto`; chạy solo ngay sau đó: `py -3 -X utf8 -m pytest tests/test_tdq_simulate_verify.py -vv` -> **9 passed in 44.22s** (`0` thất bại, `0` nới lỏng assertion).
  - `tdq_test.py so`: `tron_bo=2 · bo_sot=0 · budget=3 · radius misses: 0`.
- **Kiểm toán bảo mật (`tdq-security-reviewer`, agent `a9e8a425`):** Xác nhận liên tiếp cả vòng hardening (6 phát hiện `[HIGH]`/`[MED]`/`[LOW]`) và bản vá sau `tron-bo` (`via == "ui"` trong `tools/patches/agy_hooks.py:2642` & đồng bộ `plugins/tdq-workflow-agy/hooks/scripts/prompt_context.py:1124`) -> **STATUS: CLEAN (0 security finding)**.

## 4. Lệch spec chờ duyệt

`tdq_state.py lech list`: `0 item(s), 0 pending` (không có sai lệch so với spec đã niêm phong `b56252bd...`).

## 5. Kết luận

Đạt toàn bộ điều kiện QC mức `full` và sẵn sàng chuyển sang pha `report` để xuất cặp báo cáo Markdown + Archify HTML và xin xác nhận commit.
