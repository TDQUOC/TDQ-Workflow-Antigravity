# T1.1 — RCA lỗi nút duyệt `ask_question` bị hook chặn

> **Tóm tắt dễ hiểu**
> - **Trước / Hiện tượng:** Khi người dùng bấm nút hoặc nhập vào `ask_question` cho cổng `[TDQ:GIT]` (lúc `11:58:23`, `2026-11-29-1026`) và `[TDQ:APPROVE]` spec (lúc `12:25:39`, `2026-11-29-1210`), LLM nhận được `"A1: ..."` nhưng hook vẫn chặn ngay sau đó (`[TDQ:GIT]`, `[TDQ:APPROVE]`). Trong khi đó, các câu hỏi `ask_question` không gắn cổng (`12:12:40` chọn lane, `12:18:59` phỏng vấn) chạy trơn tru.
> - **Nguyên nhân gốc (`Point-of-Commitment`):** Antigravity IDE **có** nạp `hooks.json` và **có** phát `PostToolUse` cho `ask_question` (`ms=0.65–0.71`), nhưng theo hợp đồng hook của Antigravity (`hooks.md:248-266`) và cơ chế scrub field nội bộ trong `language_server.exe`, payload `PostToolUse` gửi qua stdin cho hook lệnh ngoài **bị tước bỏ hoàn toàn trường kết quả** (`result`/`response`/`output`). Phía TDQ (`post_tool_use.rs:292-314`, `419-443`, `809-812`; `prompt_context.py:307-326`) lại giả định `PostToolUse` mang cả `args.questions` lẫn `response`/`result`, nên trả về `empty_qa` một cách **im lặng** (không ghi log `ui rejected`, không ghi `approve_pending` hay `git_grants`).
> - **Hệ quả (`Manifestation`):** Tới bước gọi `git push` hoặc `tdq_state.py approve spec`, `PreToolUse`/`bash_gate` không thấy tín hiệu duyệt nào trong `turns-*.jsonl` hoặc `turn-meta-*.json`, dẫn đến chặn lệnh.

---

## Kết quả agy-customizations (Ra & Kiểm)

Nguồn tham chiếu đã đọc: `C:/Users/admin/.gemini/antigravity/builtin/skills/agy-customizations/SKILL.md` (1-109), `docs/hooks.md` (1-429), `docs/plugins.md` (1-112), `docs/json_configs.md` (1-118).

### Ra: Bảng capability hook của Antigravity IDE

| Hạng mục | Quy cách chính thức (`agy-customizations/docs/hooks.md`, `plugins.md`) | Ý nghĩa thực tế với `ask_question` |
|---|---|---|
| Nạp plugin & precedence | Plugin trong `~/.gemini/config/plugins/<name>/` bật qua `config.json` (`plugins.<name>.enabled = true`); `hooks.json` đặt ở root plugin | Plugin TDQ được nạp trực tiếp từ `~/.gemini/config/plugins/tdq-workflow-agy/hooks.json` |
| Tập sự kiện hỗ trợ | `SessionStart`, `PreToolUse`, `PostToolUse`, `PreInvocation`, `PostInvocation`, `Stop` (`hooks.md:87-106`) | Có đủ `PreToolUse`, `PostToolUse`, `PreInvocation` |
| `PreToolUse` stdin/stdout | Stdin có `toolCall` (`id`, `name`, `args`), `stepIdx` và common fields; stdout hỗ trợ chặn (`decision: deny`) | Nhận đầy đủ `toolCall.args.questions` của `ask_question` |
| `PostToolUse` stdin contract | `hooks.md:244-266`: stdin chỉ nêu `toolCall` (`id`, `name`, `args`), `stepIdx`, `error` và common fields — **không có** `result`/`response`/`output` | Hook `PostToolUse` chạy được cho `ask_question`, nhưng **mù kết quả trả lời của user** |
| `PostToolUse` stdout contract | `hooks.md:262`: chỉ kỳ vọng `{}` | Chỉ hợp lệ để quan sát side-effect từ dữ liệu đã có trong stdin/disk |
| Cơ chế `language_server.exe` | `exa.hooks_pb.PostToolHookArgs` (descriptor offset `71285692`) đánh dấu field `result` (tag 4) là `internal_only = true` (`536869996`). Khi `NewCallerFromHooks` khởi tạo với `useFullHookInterface = false` (`eoff=0x24de074`), `jsonhook.marshalHookArgs` (`0x1e58100`) gọi `utils.ScrubInternalFields` (`0x1e28720`) + `utils.GetInternalFieldsJSONNames` (`0x19ecca0`) để xóa `result`. Ngoài ra `hookutils.GetToolOutputFromStep` (`0x1e2b2a0`) chỉ đọc `*Step_Generic` (`0xa9e6470`), bỏ qua `*Step_AskQuestion` (`0xa9f4e20`) | Cả tầng proto-to-JSON lẫn tầng đọc output từ step đều không đưa câu trả lời `ask_question` vào `PostToolUse` stdin |

### Kiểm: Đối chiếu thực tế `hooks.json` và runtime logs

| Thành phần kiểm chứng | Kết quả kiểm thực tế | Kết luận |
|---|---|---|
| `C:/Users/admin/.gemini/config/config.json:52-54` | `"tdq-workflow-agy": {"enabled": true}` | Plugin đã bật |
| `C:/Users/admin/.gemini/config/plugins/tdq-workflow-agy/hooks.json` vs `plugins/tdq-workflow-agy/hooks.json` | Cả 2 đều khai báo `matcher: "ask_question|ask_user_question"` ở `PreToolUse` (`68-75`) và `PostToolUse` (`88-100`); bản cài chạy `bin\tdq-dispatch.exe` cùng SHA-256 `61d4ba2cfb988209b49320a0546cc2cb1f8e8054dfc54760fcfb52bc031814dc` | Không có lệch manifest hoặc binary cũ |
| `language_server.log` `L93181-93182`, `L93202` (`2026-11-29-1026`, `11:58:16`–`11:58:23`) | `ask_gate` (`PreToolUse`, `ms=0.64`) và `tdq-dispatch: event=PostToolUse route=hot sid=abe6cf12-94b6-46ba-83f6-eef084b8cc15 ms=0.65` đều đã chạy cho `ask_question` T4.2 push | IDE **đã bắn `PostToolUse`** cho `ask_question` |
| `language_server.log` `L95415-95416`, `L95422` (`2026-11-29-1210`, `12:21:11`–`12:25:39`) | `ask_gate: phase=spec` (`PreToolUse`, `ms=0.77`) và `PostToolUse route=hot ms=0.70` đều chạy, ngay sau đó `PostInvocation` (`L95423`) và `PreInvocation` (`L95424-95425`), rồi `bash_gate: block TDQ:APPROVE · target=spec · signal=unmatched` (`L95428`) | `PostToolUse` chạy nhưng kết thúc trong 0.70ms mà không tạo tín hiệu UI |
| Quét toàn bộ 97.872 dòng `language_server.log` | `ask_count=45`, `post_count=132`, nhưng `ui_count=0` (không có bất kỳ dòng `ui approve_pending`, `ui git_grant`, hay `ui rejected` nào) | Mọi lần `ask_question` đều rơi vào nhánh thoát im lặng trước khi tới logic ghi log `ui` |

---

## Point-of-Commitment vs Manifestation

1. **Point-of-Commitment (Điểm phạm lỗi sớm nhất):**
   - **Tầng hợp đồng Antigravity (`hooks.md:248-266` & `language_server.exe`):** `PostToolUse` chỉ chuyển `toolCall`, `stepIdx`, `error` và không cung cấp nội dung kết quả tool (`result` bị `ScrubInternalFields` lược bỏ; `GetToolOutputFromStep` không trích xuất `*Step_AskQuestion`).
   - **Tầng thiết kế TDQ (`hooks/rust/tdq-dispatch/src/events/post_tool_use.rs:292-314, 419-443, 809-812` & `hooks/scripts/prompt_context.py:307-326`):** `parse_response_value` tìm các key `"response"`, `"tool_response"`, `"output"`, `"result"` trong `payload.extra`. Vì Antigravity không bao giờ gửi các key này, `parse_response_value` trả về `None` → `extract_ui_answer_pairs` trả mảng rỗng `[]` → `validate_ui_call_context` (`809-812`) trả `Err(rejected_reason: Some("empty_qa"))` **mà không gọi `log_ui_event()`** (khác với các nhánh `mcp_wrapper` ở `789-793`, `subagent` ở `799-804`, `turn_closed` ở `805-808` vốn có ghi `ui rejected`).
   - Lưu ý **lỗi đồng nguyên trong unit test (`post_tool_use.rs:959-1036`):** Toàn bộ test của đợt sửa `2026-11-29-0105` tự bơm payload giả lập có trường `"result"` hoặc `"response"`, nên test pass giả tạo dù sai hợp đồng thực tế của Antigravity.
   - Tương tự, `extract_spawned_conversation_id` (`post_tool_use.rs:139-164`) cũng chỉ đọc `"response"`, `"output"`, `"tool_response"` nên không ghi được `sessions.json` trên Antigravity.

2. **Manifestation (Triệu chứng hạ nguồn):**
   - Ở `2026-11-29-1026`: lúc `11:58:23`, `PostToolUse` chạy trong `0.65ms` rồi im lặng, khiến `git_grants` giữ nguyên `[]` trong `turn-meta`. Tới `05:00:53Z` khi agent chạy lệnh push, `PreToolUse` không thấy `git_grant` hợp lệ và chặn với `[TDQ:GIT]`.
   - Ở `2026-11-29-1210`: lúc `12:25:39`, `PostToolUse` chạy trong `0.70ms` rồi im lặng, không ghi `approve_pending` vào `turns-*.jsonl`. Tới `12:25:45` (`L95428`) khi chạy `tdq_state.py approve spec`, `bash_gate` báo `TDQ:APPROVE · target=spec · signal=unmatched` và từ chối cho tới khi user chat lại `"duyệt spec"` lúc `05:25:58Z` (`TF L37884 idx=37888`).

---

## Phân tích chi tiết PostToolUse, last_user_sig và luồng non-gate

### 1. Nguồn gốc `"last_user_sig": "ui:37376:2026-11-29T04:42:25Z"` lúc `04:42:25Z`

Tiền tố `"ui:"` trong `last_user_sig` **không phải viết tắt của UI dialog (`ask_question`)**, mà là chữ viết tắt của **`USER_INPUT`** trong `PreInvocation`:
- `hooks/rust/tdq-dispatch/src/events/pre_invocation.rs:28-45` (`format_user_input_sig`) tạo chuỗi đúng theo mẫu `format!("ui:{}:{}", step_idx, created)`.
- `pre_invocation.rs:56-97` (`scan_tail_user_input`) đọc `transcriptPath` từ `PreInvocation`, tìm bước mới nhất có `type == "USER_INPUT"` và `source` rỗng hoặc `"USER_EXPLICIT"`.
- Kiểm chứng thực tế trong `transcript.jsonl` dòng `37372` (`step_index=37376`, `created_at="2026-11-29T04:42:25Z"`, `type="USER_INPUT"`, `source="USER_EXPLICIT"`): nội dung là tin nhắn chat `"tiếp tục"` của request `2026-11-29-1026`.
- Ngược lại, câu trả lời `ask_question` được Antigravity ghi vào `transcript.jsonl` dưới dạng bước `type="GENERIC"`, `source="MODEL"` (`L37673 idx=37677` cho T4.2 push và `L37880 idx=37884` cho spec `"A1: duyệt spec"`), nên `scan_tail_user_input` hoàn toàn bỏ qua.
- Ghi chú hiện trạng disk tại thời điểm kết thúc điều tra (`13:00`): `turn-meta-abe6cf12-94b6-46ba-83f6-eef084b8cc15.json` đã cập nhật sang lượt mới (`phase_anchor: "2026-11-29-1210-loi-duyet-ui-va-cham:implement"`, `last_user_sig: "prompt:3e943651c826200e"`, `git_grants: []`), còn `turns-abe6cf12-94b6-46ba-83f6-eef084b8cc15.jsonl` không còn tồn tại trong `docs/tdq/.tdq-runtime/`.

### 2. Vì sao `ask_question` non-gate (`12:12:40`, `12:18:59`) vẫn hoạt động trơn tru?

1. `PreToolUse` (`ask_gate`) cho phép gọi `ask_question` (`allow_silent`, `L94549`, `L95085`).
2. Antigravity hiển thị UI cho user và trả thẳng chuỗi `"A1: ..."` vào context cho LLM (`transcript.jsonl` `L37814 idx=37818`, `L37855 idx=37859`).
3. `PostToolUse` vẫn lỗi im lặng (`L94554 ms=0.65`, `L95267 ms=0.71`), **nhưng** bước tiếp theo của luồng non-gate (`tdq_state.py init`, `edit_file` vào `docs/`) không hề kiểm tra `approve_pending` hay `git_grants`. Hook không đòi chứng cứ UI ở pha đó nên người dùng không thấy bị chặn.

---

## Thí nghiệm phản chứng (Counterfactual Tests)

Tất cả 5 probe dưới đây được chạy trực tiếp bằng binary đang cài `C:/Users/admin/.gemini/config/plugins/tdq-workflow-agy/bin/tdq-dispatch.exe` trong thư mục tạm `tempfile.TemporaryDirectory()` trỏ qua `TDQ_PROJECT_DIR` (không đụng repo hay runtime thật):

| Probe | Đầu vào `PostToolUse` (`ask_question`) | Kết quả `PostToolUse` | Kết quả `PreToolUse` kế tiếp | Kết luận phản chứng |
|---|---|---|---|---|
| **P1 (`spec`, không `result`)** | Payload chuẩn `hooks.md` (`toolCall` + `stepIdx`, không `result`) ở `phase=spec` | `rc=0`, stdout `{}`, stderr chỉ có `route=hot ms=0.38` (không `ui approve_pending`, không tạo `turns-*.jsonl`) | (Không chạy `approve` ở ngoài để giữ read-only) | Tái lập chính xác hành vi thật lúc `12:25:39` (`L95422 ms=0.70`) |
| **P2 (`spec`, +`"result": "A1: duyệt spec"`)** | Giống hệt P1, chỉ thêm `"result": "A1: duyệt spec"` | `rc=0`, stdout `{}`, stderr ghi `ui approve_pending sid=probe-P2_spec_with_result target=spec conflict=false` (`ms=7.73`); ghi `turns-*.jsonl` có `approve_pending` (`matched: true, via: "ui"`) | — | Chứng minh logic khớp spec ở TDQ **đã chạy đúng** nếu trường `result` tồn tại trong payload |
| **P3 (`git push`, không `result`)** | Payload chuẩn `hooks.md` (không `result`) cho câu hỏi `git push` (`37677`) | `rc=0`, stdout `{}`, stderr chỉ có `route=hot ms=0.31`, không có `turn-meta` hay `git_grant` | `git push origin dev` → **`deny`** với `[TDQ:GIT]` (`ms=2.27`), ghi `block` vào `turns-*.jsonl` | Tái lập trọn vẹn chuỗi chặn `[TDQ:GIT]` lúc `11:58:23` → `05:00:53Z` |
| **P4 (`git push`, +`"result": "A1: (Recommended) Duyệt push 4 ref"`)** | Giống hệt P3, thêm `"result"` | `rc=0`, stderr ghi `ui git_grant minted sid=probe-P4_git_with_result grants=["push"]` (`ms=9.49`); `turn-meta` ghi `"git_grants":["push"]` | `git push origin dev` → **`allow`** (`git_grant allowed grants=["push"]`) | Khẳng định nguyên nhân duy nhất giữa pass và fail là sự vắng mặt của `result` từ IDE |
| **P5 (`git push`, +`"result"`, bỏ `args.questions`)** | Có `"result"`, nhưng `toolCall.args = {}` | `rc=0`, stdout `{}`, stderr không ghi `ui` (`ms=0.45`) | `git push origin dev` → **`deny`** với `[TDQ:GIT]` | Xác nhận ràng buộc kép tại `extract_ui_answer_pairs` (`423-425`): giải pháp sửa phải giữ được cả `questions` lẫn câu trả lời |

### Bảng loại trừ giả thuyết sai

| Giả thuyết từng nghi ngờ | Bằng chứng bác bỏ | Trạng thái |
|---|---|---|
| `hooks.json` thiếu `ask_question` hoặc Antigravity chưa reload plugin | `config.json:52-54` bật plugin; `hooks.json:88-100` có `ask_question`; `language_server.log:93202,95422` xác nhận `tdq-dispatch.exe` bản mới nhất đã chạy cho `PostToolUse` | Đã loại trừ |
| Antigravity không bao giờ bắn `PostToolUse` cho `ask_question` | `language_server.log` ghi nhận `PostToolUse` chạy sau mọi `ask_question` (`L93202`, `L94554`, `L95267`, `L95422`) | Đã loại trừ |
| Hook chặn do spoof guard (`mcp_wrapper`, `subagent`, `turn_closed`) | Nếu rớt ở 3 nhánh này, `validate_ui_call_context` (`789-808`) đều gọi `log_ui_event("ui rejected ...")`; nhưng toàn bộ `language_server.log` có `ui_count=0`, và P1/P3 xác nhận nhánh thoát im lặng là `empty_qa` (`809-812`) | Đã loại trừ |
| `last_user_sig: "ui:37376:..."` chứng tỏ `PostToolUse` UI từng chạy ở `04:42:25Z` | `pre_invocation.rs:28-45,56-97` + `transcript.jsonl:37372` chứng minh `ui:` là `USER_INPUT` (`"tiếp tục"`), không liên quan `ask_question` | Đã loại trừ |

---

## Bảng tham chiếu file:line

| Nguồn | Vị trí | Bằng chứng quan sát được |
|---|---|---|
| `C:/Users/admin/.gemini/antigravity/builtin/skills/agy-customizations/docs/hooks.md` | `87-106`, `244-266` | Danh sách 6 hook event và contract `PostToolUse` stdin chỉ có `toolCall`, `stepIdx`, `error` (không có `result`/`response`/`output`) |
| `C:/Users/admin/.gemini/config/config.json` | `52-54` | Bật `tdq-workflow-agy` trong cấu hình plugin của Antigravity |
| `C:/Users/admin/.gemini/config/plugins/tdq-workflow-agy/hooks.json` & `plugins/tdq-workflow-agy/hooks.json` | `68-75`, `88-100` | Đã khớp `ask_question|ask_user_question` cho `PreToolUse` và `PostToolUse` (`tools/patches/agy_manifests.py:71,94`) |
| `C:/Users/admin/AppData/Roaming/Antigravity/logs/language_server.log` | `93181-93182`, `93202` | `ask_question` T4.2 push lúc `11:58:16`–`11:58:23` có cả `PreToolUse` và `PostToolUse` (`ms=0.65`) |
| `C:/Users/admin/AppData/Roaming/Antigravity/logs/language_server.log` | `94549`, `94554`, `95085`, `95267` | Hai lượt `ask_question` non-gate (`12:12:40`, `12:18:59`) đều có `PostToolUse` chạy nhưng qua vì lệnh sau không kiểm gate |
| `C:/Users/admin/AppData/Roaming/Antigravity/logs/language_server.log` | `95415-95433` | Lượt spec lúc `12:25:39`: `PostToolUse` (`95422`) → `PostInvocation` (`95423`) → `PreInvocation` (`95424-95425`) → `bash_gate` chặn `[TDQ:APPROVE]` (`95428`) |
| `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs` | `292-314`, `419-443` | `parse_response_value` + `extract_ui_answer_pairs` kỳ vọng `response`/`tool_response`/`output`/`result` |
| `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs` | `783-814` | `validate_ui_call_context` thoát im lặng ở `809-812` (`empty_qa`) không ghi `log_ui_event` |
| `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs` | `139-164`, `959-1036` | `extract_spawned_conversation_id` dùng chung giả định sai; test `959-1036` chỉ test payload giả lập có `"result"`/`"response"` |
| `hooks/scripts/prompt_context.py` | `307-326` | Nhánh Python fallback cũng đọc câu trả lời UI từ payload `PostToolUse` |
| `hooks/rust/tdq-dispatch/src/events/pre_invocation.rs` | `28-45`, `56-97` | `format_user_input_sig` + `scan_tail_user_input` sinh `"ui:<step>:<ts>"` từ `USER_INPUT` trong `transcriptPath` |
| `C:/Users/admin/.gemini/antigravity/brain/abe6cf12-94b6-46ba-83f6-eef084b8cc15/.system_generated/logs/transcript.jsonl` | `37372`, `37673`, `37880` | `37372` là `USER_INPUT` `"tiếp tục"` lúc `04:42:25Z`; `37673` (`37677`) và `37880` (`37884`) là `GENERIC` chứa `\nA1: ...` |

---

## FIX_TARGET đề xuất

Vì `PostToolUse` trên Antigravity **không nhận `result`**, còn `PreToolUse` (`L95415`) nhận đầy đủ `args.questions` + `stepIdx`, và `PreInvocation` chạy ngay sau `ask_question` (`12:25:39.937`, `L95424-95425`) với `transcriptPath` (nơi `transcript.jsonl` đã ghi `step_index=37884`, `type=GENERIC` chứa `"A1: ..."`):

1. **Vùng lưu câu hỏi pending ở `PreToolUse`:**
   - `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` (`handle_ask_tool`, `2102-2117`) + `hooks/rust/tdq-dispatch/src/storage.rs`: Khi `ask_question` qua `ask_gate` trên host `agy`, stash ngữ cảnh câu hỏi pending (`tool_use_id`, `step_idx`, `questions`, gate target) vào `turn-meta` hoặc file pending UI theo session.
2. **Vùng khớp câu trả lời & chẩn đoán ở `PreInvocation` / `PostToolUse`:**
   - `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs` (`parse_response_value`, `validate_ui_call_context` `809-812`): Ghi log chẩn đoán rõ khi `empty_qa` xảy ra (`log_ui_event`), không thất bại im lặng; sửa unit test `959-1036` để tách test contract thực tế của `agy` (không có `result`) khỏi test host có `tool_response`.
   - `hooks/rust/tdq-dispatch/src/events/pre_invocation.rs` (`scan_tail_user_input`, `56-97`) & `hooks/scripts/prompt_context.py` (`307-326`): Khi host là `agy` và có pending `ask_question`, kiểm tra bước `GENERIC` mới sau `step_idx` đã stash trong `transcriptPath` (nếu IDE đã flush trước `PreInvocation`) để trích `"A1: ..."` đối chiếu với `questions` đã lưu và mint `approve_pending` / `git_grants`; nếu `transcriptPath` chưa có câu trả lời hoặc bị ẩn, phải fallback minh bạch (nhắc xác nhận chat hoặc mở cổng rõ ràng thay vì im lặng chặn).
3. **Vùng đồng bộ thêm:** kiểm tra tương tự cho `extract_spawned_conversation_id` (`post_tool_use.rs:139-164`) vì cũng bị Antigravity cắt `result`/`response` trong `PostToolUse`.
