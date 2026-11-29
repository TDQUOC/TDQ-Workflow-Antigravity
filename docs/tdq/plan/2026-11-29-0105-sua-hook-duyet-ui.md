# PLAN — Triển khai Phương án A sửa lỗi hook chặn duyệt trên giao diện câu hỏi

Ngày: 2026-11-29 · Spec: ../spec/2026-11-29-0105-sua-hook-duyet-ui.md (bản 1.1, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Mode thực thi: subagent — đo simulate đạt winner: đội (6.1 phút so với 8.1 phút của main, chênh 2.0 phút ở hệ số 1.5) (ĐỀ XUẤT, user chốt lúc duyệt)
Trạng thái plan: HOÀN THÀNH

> **Tóm tắt dễ hiểu:** Kế hoạch chia thành hai đợt thực thi độc lập vùng tệp. Đợt một mở cấu hình thu nhận hộp thoại giao diện và xây dựng cầu nối xử lý trên cả Rust lẫn Python dự phòng kèm bốn chốt chống giả mạo. Đợt hai biên dịch lại nhị phân Windows, đóng gói và cài đồng bộ thẳng vào máy kèm bộ kiểm thử đối xứng toàn trình.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành (áp cho mọi task)
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)
- P1 — Khai mở cấu hình PostToolUse và cầu nối Rust + Python song song
- P2 — Biên dịch nhị phân, đóng gói plugin Antigravity, đồng bộ local và kiểm thử parity E2E
- Cụm song song
- Luật file nóng
- P3 — Log & test bắt buộc
- Definition of Done

## Phân bổ Model & Effort

> User được quyền đổi `type model` hoặc `effort` lúc duyệt plan. Thang model: [subagent-tuning.md](../../plugins/tdq-workflow-agy/skills/tdq-conventions/references/subagent-tuning.md).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` | `tdq-implementer` | `inherit` (`gemini-4-neon`) | `high` | Sửa Rust, Python và test đối xứng độc lập từng task |
| `qc` | `tdq-qc-tester`, `tdq-security-reviewer` | `inherit` (`gemini-4-carbon`) | `high` | Chạy trọn suite mức `full` và soi `4` chốt chống giả mạo |
| `report` | `leader` | `inherit` | `high` | Đối chiếu kết quả DoD, xuất báo cáo MD + Archify HTML |

## Quy tắc thi hành (áp cho mọi task)

1. Thứ tự phase là thứ tự phụ thuộc — không đảo.
2. Mỗi task: đánh `[~]` khi bắt đầu → viết test trước (đỏ) → code → test xanh → đổi sang `[x]` NGAY vào file này. Trạng thái checkbox: `[ ]` chưa làm · `[~]` đang làm · `[x]` xong.
3. Mỗi bước: `tdq_test.py vung-cham`; trọn bộ chỉ ở QC.
4. Lệnh nào chạm state của workflow phải có `TDQ_PROJECT_DIR=<thư mục tạm>` ngay trên chính lệnh đó.
5. QC FAIL → thêm task fix vào mục QC của file này (không cần duyệt lại), loop đến khi pass.
6. Không commit/push cho đến khi user yêu cầu.
7. Tuân thủ 6 mã cấm cơ học (ANTI-1 Fake Red, ANTI-2 Blind Assertion, ANTI-3 Dirty State Git, ANTI-4 Late Tick, ANTI-5 Raw Dump, ANTI-6 Broad Area).

## Thiết kế Trước vs Sau

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Luồng thực thi | `PostToolUse` bỏ sót công cụ hỏi UI; `PreInvocation` giữa lượt ghi đè `matched=False`; `Stop` kẹt vòng lặp `[TDQ:LOG]` với đường dẫn ngoài repo | `PostToolUse` xử lý lựa chọn UI theo `options` khai báo, ghi `signal` + `git_grants` và làm mới `turn-meta`; `PreInvocation` giữa lượt bảo toàn tín hiệu; `Stop` miễn đường dẫn `../` và tin `workinglog` trên đĩa |
| Thành phần chạm | `hooks.json` thiếu matcher UI; `prompt_context.py` dòng `485`/`671` gán đè `prompt`; `stop_streak.rs` lặp vô hạn khi thiếu `turn_start` | Cầu nối thống nhất trên `post_tool_use.rs`, `search_observe.py`, `dispatch.py`, `agy_hooks.py`, `edit_gate.py`, `stop_gate.py` và `stop_streak.rs` cùng bản cài đặt `~/.gemini/config/plugins/tdq-workflow-agy` |

*Đối chiếu sơ đồ kiến trúc:* Xem bản vẽ Trước/Sau đã duyệt tại [2026-11-29-0105-sua-hook-duyet-ui-preview.html](../spec/2026-11-29-0105-sua-hook-duyet-ui-preview.html) và manifest `docs/tdq/spec/2026-11-29-0105-sua-hook-duyet-ui-preview.manifest.json`. WBS bên dưới ánh xạ trực tiếp từ 5 module ở Spec `§2b`.

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)

- Ngôn ngữ: English comments/CLI · `utf8_io` · `TDQ_LOG=0` tắt log stderr · hàm `<= 50` dòng (`cyc <= 10`, `cog <= 15`) · `GIỮ NGUYÊN` chữ ký cũ trừ khi task nêu rõ.
- Tuyệt đối không tạo tệp ngoài thư mục gốc dự án trong quá trình chạy nếu không cần, và chỉ dùng `Edit` trên tệp mã đã tồn tại.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `evaluate_ui_tool_approval(payload, norm, host, workspace_root)` | `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs` (`T1.2`) | `hooks/rust/tdq-dispatch/src/main.rs` (`T1.2`), `tests/test_rust_dispatch_parity.py` (`T2.1`) |
| `extract_ui_answer_pairs(payload, norm)` | `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs` (`T1.2`) | `T1.2` unit tests, `T2.1` |
| `strip_matched_ui_explanation(answer_text, declared_options)` | `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs` (`T1.2`) | `T1.2` unit tests, `T2.1` |
| `is_exempt_edit_path(raw)` | `hooks/rust/tdq-dispatch/src/events/stop_streak.rs` (`T1.2`) | `tests/test_rust_dispatch_parity.py` (`T2.1`) |
| `evaluate_ui_tool_approval_py(payload, cwd, is_agy_host)` | `hooks/scripts/prompt_context.py` & `hooks/scripts/search_observe.py` (`T1.3`) | `tools/patches/agy_dispatch.py` (`T1.3`), `tests/test_rust_dispatch_parity.py` (`T2.1`) |
| `extract_ui_answer_pairs_py(payload)` | `hooks/scripts/prompt_context.py` (`T1.3`) | `hooks/scripts/search_observe.py` (`T1.3`), `tests/test_prompt_context.py` (`T1.3`) |
| `strip_matched_ui_explanation_py(answer_text, declared_options)` | `hooks/scripts/prompt_context.py` (`T1.3`) | `hooks/scripts/prompt_context.py` (`T1.3`), `tests/test_prompt_context.py` (`T1.3`) |

## P1 — Khai mở cấu hình PostToolUse và cầu nối Rust + Python song song

- [x] **T1.1** (e5m) Mở matcher `PostToolUse` cho `AskUserQuestion` trên Claude Code và `ask_question|ask_user_question` trên Antigravity — Test: `py -3 -X utf8 -m pytest tests/test_agy_plugin_validate.py -q -k post_tool_ask`
  - Req: `§1, §2(#1), §6(Q1)` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ matcher `PreToolUse`, `SessionStart`, `PreInvocation`, `Stop`
  - Chạm: `hooks/hooks.json`, `tools/patches/agy_manifests.py`, `tests/test_agy_plugin_validate.py`
  - Cần: `Không`
  - Giao tiếp: Consumes: `Không` | Produces: `PostToolUse matcher cho AskUserQuestion và ask_question|ask_user_question`
  - Neo & Công cụ: `Edit` trên `hooks/hooks.json:L103-L122`, `tools/patches/agy_manifests.py` tại `generate_hooks_json`, `tests/test_agy_plugin_validate.py` tại `test_v1_hooks_json_windows_cmd_c_no_quotes_and_protojson`
  - Trước → Sau: `PostToolUse bỏ sót công cụ hỏi UI (EV-002)` → `cả hai manifest định tuyến kết thúc hộp thoại UI về search_observe / dispatch.py`
  - Tiêu chí chấp nhận (EARS): KHI công cụ hỏi UI gốc kết thúc, HỆ THỐNG PHẢI khớp `AskUserQuestion` ở Claude `PostToolUse` và `ask_question|ask_user_question` ở `tdq-post-tool-observe`.
  - Logic cốt lõi: thêm `|AskUserQuestion` vào matcher dòng `105` của `hooks/hooks.json`; thêm `|ask_question|ask_user_question` vào matcher `tdq-post-tool-observe` trong `generate_hooks_json`; thêm test `test_post_tool_ask_matchers` kiểm tra cả từ khóa trúng lẫn từ khóa loại trừ.
  - Ca góc hiểm & Assert: công cụ tên gần giống như `ask_other` không bị khớp nhầm · `assert claude_ok is True and agy_ok is True and decoy_ok is False`

- [x] **T1.2** (e14m) Xây dựng cầu nối `PostToolUse` UI approval + `git_grants`, làm mới `turn-meta` (`EV-007`) và miễn đường dẫn ngoài repo / thoát lặp `Stop` (`EV-008`) trong Rust — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml`
  - Req: `§1, §2(#2), §3c, §4, §6(Q2,Q3,Q5,Q6,Q8,Q9)` · Ngoài phạm vi: `GIỮ NGUYÊN` cổng `PreToolUse`, `search_grace`, CCR và đăng ký `sessions.jsonl`
  - Chạm: `hooks/rust/tdq-dispatch/src/main.rs`, `hooks/rust/tdq-dispatch/src/storage.rs`, `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs`, `hooks/rust/tdq-dispatch/src/events/stop_streak.rs`
  - Cần: `Không`
  - Giao tiếp: Consumes: `HookPayload, NormalizedToolCall, HostKind` | Produces: `evaluate_ui_tool_approval(payload, norm, host, workspace_root), extract_ui_answer_pairs(payload, norm), strip_matched_ui_explanation(answer_text, declared_options), is_exempt_edit_path(raw)`
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/src/main.rs` tại `route_event`, `hooks/rust/tdq-dispatch/src/storage.rs` tại `TdqState`, `cong_dang_cho`, `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs` tại `route_post_tool_use`, `handle_post_tool_use`, `hooks/rust/tdq-dispatch/src/events/stop_streak.rs` tại `is_exempt_edit_path`, `handle_stop_streak`
  - Trước → Sau: `PostToolUse bỏ qua UI và stop_streak lặp vô hạn khi sửa ../ hoặc thiếu turn_start` → `ghi signal(via="ui") + git_grants kèm log TDQ_LOG, làm mới mtime meta, miễn ../ và ủy quyền stop_gate`
  - Tiêu chí chấp nhận (EARS): KHI nhận `PostToolUse` từ tool hỏi UI gốc ở phiên chính, HỆ THỐNG PHẢI áp dụng `4` chốt nguồn, ghi đúng cổng `cong_dang_cho` hoặc `git_grants`, làm mới `turn-meta` và trả `{}`.
  - Logic cốt lõi: truyền `host` từ `route_event` vào `route_post_tool_use`; thêm `spec_file`/`plan_file` vào `TdqState` và trả cổng `mode` trong `cong_dang_cho`; cài `extract_ui_answer_pairs`, `strip_matched_ui_explanation`, `evaluate_ui_tool_approval` có log ISO stderr (`TDQ_LOG=0` tắt); ở `stop_streak.rs` miễn `../` tại `is_exempt_edit_path` và ủy quyền khi `workinglog` tồn tại hoặc `stop_hook_active` bật.
  - Ca góc hiểm & Assert: chặn `call_mcp_tool`, subagent, `Other` phủ định (`"không duyệt"`) và thoát sạch `Stop` khi có `../` · `assert ui_res["matched"] is True and spoof_res["matched"] is False and exempt_parent is True`

- [x] **T1.3** (e14m) Đồng bộ cầu nối `PostToolUse` Python fallback, vá gán đè `prompt` (`EV-006`), giữ tín hiệu giữa lượt (`EV-007`) và miễn đường dẫn ngoài repo (`EV-008`) — Test: `py -3 -X utf8 -m pytest tests/test_prompt_context.py -q`
  - Req: `§1, §2(#3), §3c, §4, §6(Q2,Q3,Q4,Q5,Q6,Q9)` · Ngoài phạm vi: `GIỮ NGUYÊN` trích xuất token `.tdq-search.jsonl` và nhắc `TDQ:GON` / `TDQ:PLAIN`
  - Chạm: `hooks/scripts/prompt_context.py`, `hooks/scripts/search_observe.py`, `hooks/scripts/edit_gate.py`, `hooks/scripts/stop_gate.py`, `tools/patches/agy_hooks.py`, `tools/patches/agy_dispatch.py`, `tests/test_prompt_context.py`
  - Cần: `Không`
  - Giao tiếp: Consumes: `payload, cwd, is_agy_host` | Produces: `evaluate_ui_tool_approval_py(payload, cwd, is_agy_host), extract_ui_answer_pairs_py(payload), strip_matched_ui_explanation_py(answer_text, declared_options)`
  - Neo & Công cụ: `Edit` trên `hooks/scripts/prompt_context.py` tại `looks_like_approval`, `extract_git_grants`, `main`, `hooks/scripts/search_observe.py` tại `main`, `hooks/scripts/edit_gate.py` tại `main`, `hooks/scripts/stop_gate.py` tại `main`, `tools/patches/agy_hooks.py` tại `_patch_prompt_context`, `_patch_search_observe`, `_patch_stop_gate`, `tools/patches/agy_dispatch.py` tại `apply_dispatch`, `tests/test_prompt_context.py` tại `TestSignalWritten`
  - Trước → Sau: `dòng 485/671 xóa trắng user_message, LETTER trượt A1:, PreInvocation giữa lượt ghi đè matched=False` → `giữ nguyên prompt đã phân giải, hỗ trợ A1: + tách gạch nối theo options, giữ nguyên signal UI giữa lượt và miễn đường dẫn ../`
  - Tiêu chí chấp nhận (EARS): KHI xử lý `user_message`, `PostToolUse` UI hay `PreInvocation` giữa lượt, HỆ THỐNG PHẢI giữ `matched=True` nếu đã duyệt và không ghi `observe: edit` cho tệp ngoài repo.
  - Logic cốt lõi: bỏ gán đè `prompt` tại `prompt_context.py:485` và `_patch_prompt_context`; thêm `extract_ui_answer_pairs_py`, `strip_matched_ui_explanation_py`, `evaluate_ui_tool_approval_py` có log ISO stderr (`TDQ_LOG=0` tắt) và gắn vào `search_observe.py` + `agy_dispatch.py`; tại `_patch_prompt_context` khi `agy_mode and not is_new_turn` đọc `_latest_signal` để phát lệnh thay vì ghi đè `matched=False` và làm mới `write_turn_meta` trong `_agy_phase_anchor`; kiểm `trong_project` trước khi ghi `observe: edit` trong `edit_gate.py` và miễn `../` trong `stop_gate.py`.
  - Ca góc hiểm & Assert: `user_message="duyệt nhanh"` ra `matched=True`; `Other` tự gõ `"không push"` trả `[]` · `assert sig["matched"] is True and neg_grants == []`

**Xong P1 khi**: Cả `3` lệnh test của `T1.1`, `T1.2` và `T1.3` đều thoát `0`.

## P2 — Biên dịch nhị phân, đóng gói plugin Antigravity, đồng bộ local và kiểm thử parity E2E

- [x] **T2.1** (e10m) Biên dịch `tdq-dispatch.exe`, cập nhật `bin/`, đóng gói `plugins/tdq-workflow-agy/`, đồng bộ vào `~/.gemini/config/plugins/tdq-workflow-agy` và khóa test parity E2E `EV-001`..`EV-008` — Test: `py -3 -X utf8 -m pytest tests/test_rust_dispatch_parity.py -q -k ui_approval`
  - Req: `§1, §2(#4,#5), §4, §5, §6(Q1..Q9)` · Ngoài phạm vi: `GIỮ NGUYÊN` phiên bản `0.109.0`, không chạy `git push` và không biên dịch chéo Linux/macOS
  - Chạm: `bin/tdq-dispatch.exe`, `plugins/tdq-workflow-agy/hooks.json`, `plugins/tdq-workflow-agy/hooks/scripts/dispatch.py`, `plugins/tdq-workflow-agy/hooks/scripts/prompt_context.py`, `tests/test_rust_dispatch_parity.py`
  - Cần: `T1.1, T1.2, T1.3`
  - Giao tiếp: Consumes: `evaluate_ui_tool_approval(payload, norm, host, workspace_root), evaluate_ui_tool_approval_py(payload, cwd, is_agy_host), is_exempt_edit_path(raw)` | Produces: `bin/tdq-dispatch.exe, plugins/tdq-workflow-agy/hooks.json`
  - Neo & Công cụ: `Edit` trên `tests/test_rust_dispatch_parity.py` tại `run_rust_hook`, `run_python_hook`, `test_git_approval_default_and_single_turn_push_grant_parity`; `Bash` biên dịch và đóng gói `bin/tdq-dispatch.exe`, `plugins/tdq-workflow-agy/hooks.json`
  - Trước → Sau: `nhị phân và gói cài đặt v0.109.0 chặn bấm nút UI và lặp Stop ngoài repo` → `repo lẫn thư mục cài đặt máy đồng bộ nhị phân và script mới vượt trọn bộ parity test`
  - Tiêu chí chấp nhận (EARS): KHI chạy đối xứng Rust và Python trên kịch bản `EV-001`..`EV-008` cùng `4` ca giả mạo, HỆ THỐNG PHẢI trả quyết định trùng khớp, độ trễ `PostToolUse` `<= 50 ms`, tắt log sạch khi `TDQ_LOG=0` và khớp SHA-256 ở bản cài local.
  - Logic cốt lõi: viết `test_ui_approval_ev001_to_ev008_and_spoof_guards_parity` đỏ trước trên nhị phân cũ; chạy `cargo build --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --release`, chép `target/release/tdq-dispatch.exe` sang `bin/tdq-dispatch.exe`; chạy `tools/build_agy_plugin.py --allow-host-only-skew` và `tools/install_agy_plugin.py --sync-local-mcp` đồng bộ `~/.gemini/config/plugins/tdq-workflow-agy`; chạy test parity E2E, `i18n_check.py` và kiểm tra SHA-256 nhị phân cài local.
  - Ca góc hiểm & Assert: quên cập nhật `bin/tdq-dispatch.exe` làm đóng gói lấy nhị phân cũ, hoặc `TDQ_LOG=0` vẫn rò stderr · `assert local_sha == repo_sha and median_ms <= 50.0 and muted_stderr == ""`

**Xong P2 khi**: Bộ test parity E2E `EV-001`..`EV-008` xanh, `i18n_check.py` thoát `0`, và SHA-256 của `~/.gemini/config/plugins/tdq-workflow-agy/bin/tdq-dispatch.exe` khớp `bin/tdq-dispatch.exe`.

## Cụm song song

- **Đợt 1 (chạy đồng thời được):** `T1.1` (manifests + validate test), `T1.2` (Rust `tdq-dispatch`), `T1.3` (Python hooks + `agy_hooks`/`agy_dispatch` patches + Python unit test) — `3` task có tập đường dẫn `Chạm:` hoàn toàn tách rời nhau.
- **Đợt 2 (nối tiếp sau Đợt 1):** `T2.1` (`Cần: T1.1, T1.2, T1.3`) tổng hợp build nhị phân Rust, đóng gói plugin AGY, cài đồng bộ ra local và chạy parity E2E.

## Luật file nóng

Không có file nóng (`0` tệp xuất hiện từ `2` lần trở lên ở dòng `Chạm:`); mọi tệp nguồn, tệp bản vá, nhị phân và tệp test đều thuộc quyền ghi duy nhất của một task.

## P3 — Log & test bắt buộc

Nghĩa vụ dịch vụ log ISO stderr mặc định bật (`TDQ_LOG=0` để tắt) và unit test một lệnh cho từng thành phần được tích hợp trực tiếp ngay trong `T1.2`, `T1.3` và kiểm chứng toàn trình ở `T2.1` để giữ nguyên trạng thái `0` file nóng.

## Definition of Done

- [x] Q1 Đăng ký `PostToolUse` khớp `AskUserQuestion` và `ask_question|ask_user_question` ở 2 host — `py -3 -X utf8 -m pytest tests/test_agy_plugin_validate.py -q -k post_tool_ask`
- [x] Q2 `PostToolUse` mở khóa `[TDQ:APPROVE]` cho `quick`, `spec`, `plan`, `mode` trên Rust lẫn Python (`EV-001`, `EV-002`) — `py -3 -X utf8 -m pytest tests/test_rust_dispatch_parity.py -q -k "ui_approval"`
- [x] Q3 Duyệt nối tiếp `spec -> plan -> mode` và bảo toàn tín hiệu qua `PreInvocation` giữa lượt (`EV-003`, `EV-007`) — `py -3 -X utf8 -m pytest tests/test_rust_dispatch_parity.py -q -k "ui_approval"`
- [x] Q4 Bộ phân loại nhận đúng định dạng `"A1: (Recommended) ..."` và giữ nguyên `user_message` / `lastUserInput` / `transcriptPath` (`EV-004`, `EV-006`) — `py -3 -X utf8 -m pytest tests/test_prompt_context.py -q`
- [x] Q5 Cổng `[TDQ:GIT]` cấp `"push"` khi xác nhận UI hợp lệ (kể cả mô tả `(không force-push)`) và chặn `--force` (`EV-005`) — `py -3 -X utf8 -m pytest tests/test_rust_dispatch_parity.py -q -k "ui_approval"`
- [x] Q6 Bốn chốt chống giả mạo từ chối `100%` ca `call_mcp_tool`, subagent, `Other` phủ định và sai cổng — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml`
- [x] Q7 Đóng gói `plugins/tdq-workflow-agy/` và đồng bộ `~/.gemini/config/plugins/tdq-workflow-agy` khớp SHA-256 cùng toàn bộ test xanh mức `full` — `py -3 -X utf8 -m pytest -q`
- [x] Q8 Độ trễ trung vị gọi `tdq-dispatch.exe --event PostToolUse --host agy` không quá `50 ms` và `TDQ_LOG=0` tắt log sạch — `py -3 -X utf8 -m pytest tests/test_rust_dispatch_parity.py -q -k "ui_approval"`
- [x] Q9 Tệp ngoài repo `../` và chạy `tdq_finish.py` khi thiếu `turn_start` không gây vòng lặp `[TDQ:LOG]` ở `Stop` (`EV-008`) — `py -3 -X utf8 -m pytest tests/test_rust_dispatch_parity.py -q -k "ui_approval or sh2_log"`
