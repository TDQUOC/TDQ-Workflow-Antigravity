# Báo cáo Request: Sửa dứt điểm hook duyệt UI & ngoại lệ ngoài repo (Phương án A)

- Request: `2026-11-29-0105-sua-hook-duyet-ui`
- Nhánh làm việc: `bugfix/sua-hook-duyet-ui` (từ `dev`) · Ngày hoàn thành: `2026-11-29`
- Gói phát hành cục bộ: `tdq-workflow-agy` v`0.109.0`

> **Tóm tắt dễ hiểu:** Người dùng giờ có thể bấm duyệt ở hộp thoại giao diện hoặc gõ duyệt trong chat trên Antigravity và Claude Code. Hook không còn tự chặn nhầm `[TDQ:APPROVE]` hay `[TDQ:GIT]`. Bốn lớp chống giả mạo kiểm soát chặt từng lượt hỏi đang mở, còn tệp ngoài repo được miễn trừ khỏi vòng lặp `[TDQ:LOG]`.

- [Xem sơ đồ tương tác (Archify HTML)](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/reports/2026-11-29-0105-sua-hook-duyet-ui.html)
- Spec: [2026-11-29-0105-sua-hook-duyet-ui.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/spec/2026-11-29-0105-sua-hook-duyet-ui.md) · Plan: [2026-11-29-0105-sua-hook-duyet-ui.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/plan/2026-11-29-0105-sua-hook-duyet-ui.md) · QC: [2026-11-29-0105-sua-hook-duyet-ui.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/qc/2026-11-29-0105-sua-hook-duyet-ui.md)

## 1. Trước request

Trước khi triển khai Phương án A, luồng xác nhận giữa lượt bị gãy ở cả giao diện hộp thoại lẫn chat dài trên Antigravity:

- Sự kiện `PostToolUse` trong `hooks/hooks.json` và bản đóng gói Antigravity không đăng ký matcher cho `ask_question`, `ask_user_question` hay `AskUserQuestion`, nên câu trả lời bấm trên UI không bao giờ tạo tín hiệu `approve_pending` hay `git_grants`.
- Bộ phân loại câu trả lời ở `PreInvocation` chỉ đọc `prompt` và `transcriptPath` tail, bỏ sót `user_message`/`lastUserInput` khi Antigravity gửi câu trả lời trực tiếp, và không hiểu tiền tố `"A1: (Recommended) ..."` từ giao diện.
- Khi người dùng xác nhận `git push` trên UI (hoặc mô tả có cụm `"không force-push"`), hook `[TDQ:GIT]` ở `PreToolUse` vẫn chặn do thiếu grant hoặc hiểu nhầm cụm `"force-push"` phủ định.
- Khi agent sửa tệp nháp bên ngoài repo (`../` hoặc đường dẫn tuyệt đối ngoài workspace), `edit_gate` và `stop_gate`/`stop_streak.rs` vẫn ghi nhận vết sửa khiến `Stop` kích hoạt `[TDQ:LOG]` vô tận; ngược lại, khi chỉ có UI signal mà không phát sinh `turn_start` có `repo_sha`, `Stop` không phát hiện được thay đổi mã nguồn chưa ghi workinglog.

## 2. Sau request

Phương án A hoàn thiện luồng duyệt hai kênh đồng nhất giữa Rust (`tdq-dispatch.exe`) và Python fallback (`prompt_context.py`, `search_observe.py`, `edit_gate.py`, `stop_gate.py`):

- **Đăng ký & giải mã UI ở `PostToolUse` (`EV-001`, `EV-002`, `EV-004`):** Mở rộng matcher `ask_question|ask_user_question` (Antigravity) và `AskUserQuestion` (Claude Code), giải mã đầy đủ đáp án dạng `"A1: (Recommended) ..."` trên cả hai biến thể cổng `quick`, `spec`, `plan`, `mode` (kể cả khi `phase == "mode"` và `implement_mode` còn trống).
- **Bảo toàn kênh chat & giữa lượt (`EV-003`, `EV-006`, `EV-007`):** Đọc trọn vẹn `user_message` và `lastUserInput` song song `transcriptPath`; giữ tín hiệu `via == "ui"` qua `PreInvocation` giữa lượt nhờ vá `tools/patches/agy_hooks.py` (`prompt_context_preserve_ui_signal_midturn`) và chặn hoàn toàn việc tái phát hiện sai chat `"1a"` thành `"user via ui"`.
- **Mở khóa `[TDQ:GIT]` an toàn (`EV-005`):** Cấp `git_grants = ["push"]` khi người dùng bấm đồng ý push thường (miễn nhiễm cụm mô tả `(không force-push)`), đồng thời chặn tuyệt đối `--force`, `-f`, `+refspec`, `clean -fd` kèm `push`, và các câu trả lời phủ định (`không`, `đừng`, `hủy`, `từ chối`, `bỏ qua`, `reject`, `avoid`, `skip`). Trên Claude Code, `UserPromptSubmit` luôn reset `turn_closed = false` và làm sạch `git_grants` cũ sang lượt mới (`_ui_reset_turn_meta_open` / `reset_turn_meta_open`).
- **4 chốt chống giả mạo & ranh giới lượt mở:** Từ chối `100%` ca đến từ `call_mcp_tool`, subagent (`agent_type`/`agent_id`), câu trả lời `Other` mang phủ định hoặc sai cổng (`mức qc` vs `quick`), và lượt đã đóng (`turn_closed == true`).
- **Ngoại lệ ngoài repo & bảo toàn snapshot (`EV-008`):** Loại trừ đường dẫn `../` và ngoài root repo ở `edit_gate.py`, `stop_gate.py` và `stop_streak.rs` (chỉ áp dụng tiền tố `docs/tdq/` ở gốc repo, giữ kiểm soát đường dẫn lồng như `src/docs/tdq/x.py`); ưu tiên đọc `turn_start` mang `repo_sha` ở sổ chính khi shard chưa có `turn_start` để không bỏ lọt `[TDQ:LOG]`.
- **Tái cấu trúc & đồng bộ gói `0.109.0`:** Chia nhỏ toàn bộ hàm mới trên cả Rust (`post_tool_use.rs`, `stop_streak.rs`) và Python (`prompt_context.py`, `stop_gate.py`) xuống `<= 50` dòng, biên dịch `tdq-dispatch.exe` (`09725C82...1A2`) và cài đồng bộ vào `~/.gemini/config/plugins/tdq-workflow-agy`.

## 3. Đã test gì

Toàn bộ kiểm thử được chạy lại sau lần chỉnh sửa cuối cùng ở nhánh `bugfix/sua-hook-duyet-ui`:

- Rust static & unit tests (`cargo clippy -- -D warnings`, `cargo test --quiet`): bao gồm toàn bộ parity parser lệnh git, spoof guard 1–4, `turn_closed`, và `EV-008`.
- Parity hai engine Rust vs Python (`tests/test_rust_dispatch_parity.py`, `tests/test_prompt_context.py`, `tests/test_stop_gate.py`, `tests/test_agy_plugin_validate.py`, `tests/test_hook_dispatch_r1_r3.py`, `tests/test_tdq_test.py`): kiểm tra luồng Antigravity & Claude fallback (`EV-001`..`EV-008`, `c-ev5-*`, `c-ev5-claude-reset`, `test_r1_turn_detection_repeated_1a_and_no_midturn_git`, `test_ban_kinh_ca_da_do_stop_gate`).
- Bộ `tdq_test.py` mức `full`: `smoke-e2e --changed --workers auto`, `tron-bo --workers auto --fresh --reuse off` (251 module), và chạy solo `tests/test_tdq_simulate_verify.py -vv`.
- Đo hiệu năng trực tiếp `tdq-dispatch.exe --event PostToolUse --host agy` (5 mẫu trung vị), kiểm tra cờ tắt/bật `TDQ_LOG=0/1`, kiểm tra `agy.EXE plugin validate --strict`, AST giới hạn `<= 50` dòng và biên lớp (`scripts/` vs `hooks/` vs `tests/`).
- Kiểm toán bảo mật độc lập bằng `tdq-security-reviewer` (`a9e8a425`, chế độ chỉ đọc) cho cả 6 điểm hardening và bản vá `via == "ui"`.

## 4. Kết quả test

- `cargo clippy --manifest-path hooks/rust/tdq-dispatch/Cargo.toml -- -D warnings`: đạt `0` cảnh báo; `cargo test --quiet`: **57 passed, 0 failed** (`53` lib + `4` main).
- `tests/test_agy_plugin_validate.py -q -k post_tool_ask`: **1 passed** (`11 deselected`, `0.11s`); `agy.EXE plugin validate plugins/tdq-workflow-agy --strict --json`: **0 findings** (`8 agents, 6 hooks, 3 mcpServers, 10 rules, 12 skills`).
- `tests/test_prompt_context.py -q`: **50 passed, 128 subtests passed** (`19.83s`); `tests/test_rust_dispatch_parity.py -q -k "ui_approval or sh2_log"`: **2 passed** (`58 deselected`, `24.12s`); tổ hợp module đích danh sau vá (`test_r1_turn_detection_repeated_1a_and_no_midturn_git`, `test_ban_kinh_ca_da_do_stop_gate`, `test_full_six_layer_verify_compiled_plugin_and_snapshot_invariant`, `test_prompt_context.py`, `test_stop_gate.py`): **170 passed, 151 subtests passed** (`48.07s`).
- `smoke-e2e --changed --workers auto`: **430 passed, 239 subtests passed** (`163.85s`, `status=PASS`, `sha256: 500defbbf480d2a7be45fad705a91f965e3efccc71c035db13c7f5048128cf46`).
- `tron-bo --workers auto --fresh --reuse off` (lượt `2/3`, `251` module): **5135 passed, 1 failed, 37 skipped, 3137 subtests passed** (`356.30s`, `sha256: 0d60a7c5e67d42286a95c100a46f65fee0f717121a6b7645694ad86e713369c3`). Ca `1 failed` duy nhất do tranh chấp CPU song song ở `T4` của `tests/test_tdq_simulate_verify.py::test_full_six_layer_verify_compiled_plugin_and_snapshot_invariant`; khi chạy solo không tranh chấp CPU: `py -3 -X utf8 -m pytest tests/test_tdq_simulate_verify.py -vv` -> **9 passed in 44.22s**.
- Hiệu năng & Log: trung vị `tdq-dispatch.exe --event PostToolUse --host agy` đạt **`7.61 ms`** (ngưỡng `<= 50 ms`; 5 mẫu `[8.85, 7.08, 7.8, 7.02, 7.61]`), `TDQ_LOG=0` tắt log sạch (`stderr=''`), `TDQ_LOG=1` xuất ISO timestamp chuẩn; AST `<= 50` dòng (`over=[]`) và biên lớp AST `QC_F3_AST_BOUNDARY_OK`.
- Kiểm toán bảo mật `tdq-security-reviewer`: **STATUS: CLEAN (`0 security finding`)**.

## Đầu ra

- Mã nguồn & patch: `hooks/hooks.json`, `hooks/rust/tdq-dispatch/src/command_parser.rs`, `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs`, `hooks/rust/tdq-dispatch/src/events/stop_streak.rs`, `hooks/rust/tdq-dispatch/src/main.rs`, `hooks/rust/tdq-dispatch/src/storage.rs`, `hooks/scripts/edit_gate.py`, `hooks/scripts/prompt_context.py`, `hooks/scripts/search_observe.py`, `hooks/scripts/stop_gate.py`, `tools/patches/agy_dispatch.py`, `tools/patches/agy_hooks.py`, `tools/patches/agy_manifests.py`.
- Kiểm thử: `tests/test_agy_plugin_validate.py`, `tests/test_prompt_context.py`, `tests/test_rust_dispatch_parity.py`, `tests/test_stop_gate.py`.
- Gói phát hành & đồng bộ: `bin/tdq-dispatch.exe`, `plugins/tdq-workflow-agy/` (`SHA-256` `tdq-dispatch.exe` = `09725C82824D2968DDACB6E89B06A96DF608F82D661677D92799943366B501A2`; `prompt_context.py` = `E379650DA8B114FF2D95E8FA69D9A1191B72CE903327DAFF64B4891BAA73CA4F`, khớp byte-for-byte tại `C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy`).
- Tài liệu TDQ: [QC](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/qc/2026-11-29-0105-sua-hook-duyet-ui.md), [Báo cáo Archify HTML](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/reports/2026-11-29-0105-sua-hook-duyet-ui.html), và [nhật ký 2026-11-29](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/workinglog/2026-11-29.md).

## Giới hạn

- **Trích nguyên văn `lsp_bo_qua` trong `docs/tdq/state.json`:**
  - `ly_do`: `Rust LSP dat 14/12 tham chieu; Python LSP trong tdq-workflow-agy_lsp bao no server configured for language python va thieu Rung 6 file goc import, se doi chieu 3 chieu LSP+Grep+Graphify`
  - `at`: `2026-11-29T01:11:00+07:00`
  - `module`: `python:. → CHUA_KIEM (chưa chạy kịch bản)` (đã đối chiếu 3 chiều Rust LSP + Grep + Graphify trong `analyze`).
- Đóng gói trên Windows host với `--allow-host-only-skew`: chỉ biên dịch lại `bin/tdq-dispatch.exe` (Windows x64); các binary cross-OS Linux/macOS cần chạy CI 4-OS trước khi publish release chính thức.
- Bộ `tron-bo` chạy song song `-n auto` ghi nhận `1` ca tranh chấp CPU ở lớp `T4` của `test_tdq_simulate_verify.py`, đã xác nhận chạy solo đạt `9/9` không lỗi.

## Lệch spec chờ duyệt

- `tdq_state.py lech list`: `0 item(s), 0 pending` (bám sát spec niêm phong `b56252bd72a2c67e9780ae35abd5708d8ae4ab12319377b0175c215c91c38715`).

## Git

- Nhánh hiện tại: `bugfix/sua-hook-duyet-ui` (từ `nhanh_goc = dev`), sẵn sàng commit tại local (chưa chạy `git push`, không tự phát hành).

### Thời gian thực hiện (`tdq_timing.py show`)

Request `2026-11-29-0105-sua-hook-duyet-ui` · lane full · opened at 2026-11-29T01:11:01+07:00

| Phase | Wall clock | Times entered |
|---|---|---|
| idle | 0s | 1 |
| analyze | 9 min | 1 |
| spec | 18 min | 1 |
| plan | 5 min | 1 |
| mode | 18 min | 1 |
| implement | 1h 11min | 1 |
| qc | 59 min | 1 |
| report | 1s | 1 |
| Total | 2h 59min |  |

Chú thích nguyên văn từ công cụ `tdq_timing.py show`:

```text
Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
Host metrics unavailable (5 hidden: api_request_seconds, tool_call_seconds, background_job_seconds, observed_union_seconds, unattributed_seconds): no_usable_source, no_usable_observations, wall_minus_observed_union;no_usable_observations
```

## Agent Role Telemetry

| Role | Runs | First pass | Rate | Retries | Avg elapsed | Models |
|---|---|---|---|---|---|---|
| self | 7 | 7 | 100% | 0 | — | — |
| tdq-qc-tester | 6 | 6 | 100% | 0 | — | — |
| tdq-implementer | 2 | 2 | 100% | 0 | — | — |

## Thân PR (soạn sẵn)

```markdown
## Tóm tắt thay đổi
- Hỗ trợ duyệt đồng thời qua hộp thoại UI (`ask_question`, `ask_user_question`, `AskUserQuestion`) và chat (`user_message`, `lastUserInput`, `transcriptPath`) ở `PostToolUse` và `PreInvocation` trên Antigravity + Claude Code fallback.
- Hoàn thiện giải mã đáp án UI (`A1: (Recommended) ...`) cho 4 cổng (`quick`, `spec`, `plan`, `mode`), bảo toàn tín hiệu `via == "ui"` qua `PreInvocation` giữa lượt, và vá nhầm lẫn chat `"1a"` trong `tools/patches/agy_hooks.py`.
- Mở rộng cổng `[TDQ:GIT]` cho xác nhận UI (`push`, `clean -fd`) với 4 lớp chống giả mạo (`!call_mcp_tool`, `!subagent`, lọc phủ định `Other` & `force-push`/`clean+push`, ranh giới `turn_closed`/sai cổng) và reset `git_grants` mỗi lượt mới trên Claude.
- Miễn trừ tệp ngoài repo (`../`, đường dẫn ngoài root) khỏi vòng lặp `[TDQ:LOG]` và giữ ưu tiên snapshot `turn_start` mang `repo_sha`.
- Chia nhỏ hàm `<= 50` dòng trên Rust & Python, biên dịch lại `tdq-dispatch.exe` và đồng bộ gói `plugins/tdq-workflow-agy/` (`0.109.0`) với cài đặt cục bộ.

## Kiểm chứng
- `cargo clippy -- -D warnings` (0 cảnh báo) & `cargo test --quiet` (`57/57` pass)
- `smoke-e2e --changed --workers auto`: `430/430` pass (`239` subtests)
- `tron-bo --workers auto --fresh --reuse off`: `5135/5136` pass (`37` skipped, `3137` subtests; ca T4 contention chạy solo `9/9` pass)
- `tdq-security-reviewer`: `STATUS: CLEAN` (`0` findings)
```
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-29-0105-sua-hook-duyet-ui.manifest.json -->
<!-- manifest_digest: c43e95f9563b1516de1fd1cb74fbf6a7766402a5c17a658a278a0dd7c2a4f6d7 -->
<!-- tdq-archify-binding:end -->