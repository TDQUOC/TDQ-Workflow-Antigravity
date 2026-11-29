# Báo cáo điều tra — Lỗi nút duyệt UI bị chặn, lệch kênh UI/chat và độ trễ xử lý gần đây

- Ngày: 2026-11-29 · Mã yêu cầu: `2026-11-29-1210-loi-duyet-ui-va-cham` (`work_kind=investigate`)
- Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

> **Tóm tắt dễ hiểu:** Nút duyệt hộp thoại bị chặn vì Antigravity không gửi câu trả lời người dùng vào sự kiện sau công cụ. Do đó bộ kiểm tra tưởng chưa có xác nhận và ép agent quay lại xin chữ trong khung chat. Về tốc độ, phần lớn thời gian chờ ở các yêu cầu trước là lúc đợi người dùng bấm duyệt. Thời gian máy chạy thật tăng chủ yếu vì bộ kiểm thử hơn năm nghìn ca cùng lỗi quét thừa thư mục và các lớp bọc proxy. Báo cáo tổng hợp nguyên nhân gốc, phương án giữ hộp thoại đồng nhất và gói thiết kế sẵn để chuyển sang sửa mã.

---

## 1. Trước request

Trước đợt điều tra này, người dùng và nhóm phát triển đối mặt với ba hiện tượng gây gián đoạn trên Antigravity IDE:

1. **Bấm nút duyệt ở hộp thoại `ask_question` nhưng vẫn bị hook chặn:** Ở request `2026-11-29-1026`, người dùng đã bấm duyệt `git push` trên `ask_question` lúc `11:58:23` nhưng lệnh đẩy nhánh vẫn bị `[TDQ:GIT]` chặn vì `git_grants` rỗng. Sang request `2026-11-29-1210`, khi bấm/nhập duyệt đặc tả qua `ask_question` lúc `12:25:39`, `tdq_state.py approve spec` vẫn bị `[TDQ:APPROVE]` chặn lúc `12:25:45`. Trong khi đó, các câu hỏi `ask_question` lúc chọn `lane` (`12:12:40`) và phỏng vấn (`12:18:59`) vẫn chạy qua trơn tru.
2. **Kênh hỏi bị lệch giữa hộp thoại UI và khung chat:** Dù `user_global`, `AGENTS.md` và `user-facing-block.md` đều tuyên bố ưu tiên giao diện hộp thoại native (`ask_question`), nhiều cổng như `spec`, `plan`, `quick`, `mode`, `commit` và `git push` vẫn hay rơi về yêu cầu gõ chữ trong chat.
3. **Cảm giác hệ thống chậm đi rõ rệt ở các request gần đây:** Trên bảng thống kê thời gian `timing.jsonl` và nhật ký công việc `workinglog`, nhiều request từ bản `v0.105`–`v0.110` hiển thị thời lượng tổng từ vài trăm đến hơn một nghìn phút (`557.3m` ở `0105`, `1,276.7m` ở `0210`), làm nảy sinh nghi ngờ các lớp mới (`tdq-dispatch` Rust, `rtk`, `caveman` MCP wrapper, Archify manifest, bộ test hơn `5,100` ca) làm chậm toàn bộ luồng.

---

## 2. Sau request

### 2.1. Trục 1 — Nguyên nhân gốc `ask_question` bị chặn `[TDQ:GIT]` và `[TDQ:APPROVE]`

#### Point-of-Commitment vs Manifestation

- **Point-of-Commitment (Điểm phạm lỗi sớm nhất — `Verified` / `Single-source`):**
  1. **Hợp đồng `PostToolUse` của Antigravity IDE không truyền kết quả tool:** Tài liệu chính thức `C:/Users/admin/.gemini/antigravity/builtin/skills/agy-customizations/docs/hooks.md:248` `[EV-103]` (`Verified`) quy định `stdin` của `PostToolUse` chỉ gồm `toolCall` (`id`, `name`, `args`), `stepIdx`, `error` và các trường chung (`conversationId`, `transcriptPath`, …), **không có** `result`, `response`, `tool_response` hay `output`. Phân tích trực tiếp binary `language_server.exe` ở shard T1.1 (`Single-source`) ghi nhận thêm cơ chế kỹ thuật bên trong IDE: trường `result` của `exa.hooks_pb.PostToolHookArgs` mang cờ `internal_only = true` và bị `utils.ScrubInternalFields` xóa sạch khi `useFullHookInterface = false`, đồng thời `hookutils.GetToolOutputFromStep` chỉ đọc `*Step_Generic` mà bỏ qua `*Step_AskQuestion`.
  2. **Giả định sai trong `tdq-dispatch` và Python fallback:** Hàm `parse_response_value` tại `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs:292` `[EV-104]` `[EV-201]` (`Verified`) và `_parse_ui_json_response` tại `hooks/scripts/prompt_context.py:307` `[EV-109]` (`Verified`) tìm đúng bốn khóa `"response"`, `"tool_response"`, `"output"`, `"result"` trong `payload.extra`. Do Antigravity không gửi bất kỳ khóa nào trong bốn khóa này, `parse_response_value` luôn trả `None` → `extract_ui_answer_pairs` (`post_tool_use.rs:419-443`) trả về mảng rỗng `[]` → `validate_ui_call_context` (`post_tool_use.rs:809` `[EV-105]`, `Verified`) trả `Err(rejected_reason: Some("empty_qa"))` **mà không gọi `log_ui_event()`**, khiến lỗi biến mất hoàn toàn khỏi nhật ký (`ui_count=0` trên toàn bộ `97,872` dòng `language_server.log`).
  3. **Điểm mù trong unit test và hàm phụ trợ đồng nguyên (kèm bằng chứng sống tại T2.1):** Bộ unit test của đợt vá `2026-11-29-0105` tại `post_tool_use.rs:959-1036` `[EV-104]` (`Verified`) đều tự dựng payload giả lập có `"result"` hoặc `"response"`, nên test xanh giả tạo khi chạy thật trên Antigravity. Tương tự, `extract_spawned_conversation_id` (`post_tool_use.rs:139-164` `[EV-109]`, `Verified`) cũng phụ thuộc `"response"`/`"output"`/`"tool_response"` nên bị hụt ID subagent trên Antigravity. **Bằng chứng sống ngay trong phiên T2.1 này:** do `extract_spawned_conversation_id` không ghi được phiên subagent `5e7f5a58` vào `sessions.json` nên `role_opt` thành `None`; kết hợp với `resolve_rel_in_project` (`pre_tool_use.rs:138-157`) không chuẩn hóa bỏ tiền tố `.tdq-worktrees/<slug>/<task>/`, file báo cáo đặt trong worktree bị gán `in_docs = false` (`pre_tool_use.rs:1771`) và kích hoạt nhầm `check_p1_zero_downgrade_guard` (`pre_tool_use.rs:1796-1799`) chặn `[TDQ:APPROVE]` (`P1 Zero-Downgrade Lock`).

- **Manifestation (Điểm bộc lộ lỗi hạ nguồn — `Verified`):**
  1. Ở request `2026-11-29-1026`: lúc `11:58:23.863` (`04:58:23Z`), IDE đã gọi `PostToolUse` cho `ask_question` T4.2 push (`language_server.log:93202`, `ms=0.65` `[EV-101]`), nhưng `tdq-dispatch` thoát im lặng ở `empty_qa` và giữ `git_grants = []`. Tới `05:00:53Z` khi chạy lệnh đẩy nhánh, `PreToolUse` (`pre_tool_use.rs:1233`, `verify_turn_git_grants` `[EV-203]`) chặn đứng với `[TDQ:GIT]`.
  2. Ở request `2026-11-29-1210`: lúc `12:25:39.475` (`05:25:39Z`), IDE chạy `PostToolUse` cho `ask_question` spec (`language_server.log:95422`, `ms=0.70` `[EV-102]`), rồi gọi `PreInvocation` (`95424-95425`), nhưng `turns-*.jsonl` không có dòng `approve_pending`. Tới `12:25:45` (`95428`), `bash_gate.py` (được `command_parser.rs:1281` `DelegatePython` chuyển sang `[EV-204]`) từ chối `tdq_state.py approve spec` với `TDQ:APPROVE · target=spec · signal=unmatched`.

#### Giải mã 3 điểm nghi vấn thực tế (`Verified`)

1. **Plugin và `hooks.json` có chạy không?** Có. `C:/Users/admin/.gemini/config/plugins/tdq-workflow-agy/hooks.json:88` và `plugins/tdq-workflow-agy/hooks.json:68-75,88-100` `[EV-107]` đều gắn matcher `ask_question|ask_user_question` ở cả `PreToolUse` và `PostToolUse` trỏ vào cùng binary `tdq-dispatch.exe` (SHA-256 `61d4ba2cfb988209b49320a0546cc2cb1f8e8054dfc54760fcfb52bc031814dc`). Toàn bộ `language_server.log` ghi nhận `ask_count=45`, `post_count=132`, nhưng `ui_count=0`.
2. **Vì sao `turn-meta` từng ghi `"last_user_sig": "ui:37376:2026-11-29T04:42:25Z"`?** Tiền tố `"ui:"` không phải viết tắt của hộp thoại `ask_question`, mà là viết tắt của **`USER_INPUT`** do `format_user_input_sig` tại `hooks/rust/tdq-dispatch/src/events/pre_invocation.rs:28` `[EV-106]` tạo ra từ tin nhắn chat `"tiếp tục"` tại `transcript.jsonl:37372` (`step_index=37376`, `type="USER_INPUT"`, `source="USER_EXPLICIT"`). Trái lại, kết quả người dùng chọn trên `ask_question` được Antigravity ghi vào `transcript.jsonl` dưới dạng bước **`type="GENERIC"`, `source="MODEL"`** chứa dòng `\nA1: ...` (ví dụ dòng `37880` `step_index=37884` cho spec `"A1: duyệt spec"`, và dòng `37673` `step_index=37677` cho T4.2 push `[EV-108]`).
3. **Vì sao `ask_question` chọn `lane` (`12:12:40`) và phỏng vấn (`12:18:59`) vẫn qua trơn?** `PreToolUse` (`handle_ask_tool` tại `pre_tool_use.rs:2102-2117` `[EV-207]`) cho phép `ask_question` chạy (`allow_silent`), IDE đưa thẳng `"A1: ..."` vào ngữ cảnh cho LLM, và các thao tác kế tiếp (`tdq_state.py init`, `edit_file` vào `docs/tdq/brief/` được miễn gate tại `pre_tool_use.rs:1804,1912` `[EV-207]`) **không đòi** `signal` hay `git_grants`. `PostToolUse` vẫn rớt `empty_qa` ngầm nhưng không làm hỏng bước sau.

#### Bảng đối chứng P1–P5 và loại trừ giả thuyết sai (`Verified`)

| Kiểm chứng / Giả thuyết | Cách thử / Nguồn đối chiếu | Kết quả thực tế | Kết luận |
|---|---|---|---|
| **Probe P1** (`spec`, không `result`) | Chạy `tdq-dispatch.exe PostToolUse` trong `tempfile` với payload `hooks.md` | `stdout={}`, `stderr` chỉ có `route=hot ms=0.38`, không tạo `turns-*.jsonl` | Tái lập chính xác lỗi `12:25:39` `[EV-102]` |
| **Probe P2** (`spec`, thêm `"result": "A1: duyệt spec"`) | Y hệt P1, thêm `"result"` giả lập | `stderr` ghi `ui approve_pending target=spec`, `turns-*.jsonl` ghi `matched: true, via: "ui"` | Logic khớp spec chạy đúng nếu có `result` `[EV-104]` |
| **Probe P3** (`git push`, không `result`) | Payload chuẩn `hooks.md` cho câu hỏi `git push`, sau đó thử `git push origin dev` | `PostToolUse` im lặng (`git_grants=[]`) → `PreToolUse` **deny `[TDQ:GIT]`** | Tái lập chính xác lỗi `11:58:23` `[EV-101]` |
| **Probe P4** (`git push`, thêm `"result"`) | Y hệt P3, thêm `"result": "A1: (Recommended) Duyệt push 4 ref"` | `PostToolUse` cấp `git_grants=["push"]` → `PreToolUse` **allow** | Thiếu `result` là nguyên nhân duy nhất `[EV-103]` |
| **Probe P5** (`git push`, có `"result"`, bỏ `args.questions`) | Để `toolCall.args = {}` khi gọi `PostToolUse` | `extract_ui_answer_pairs` trả `[]` → `PreToolUse` **deny `[TDQ:GIT]`** | Giải pháp sửa phải giữ được cả `questions` lẫn đáp án `[EV-105]` |
| Giả thuyết lệch `hooks.json` / chưa reload | So khớp `~/.gemini/.../hooks.json:88` với `language_server.log:93202,95422` | Cả 2 cùng SHA-256 và `PostToolUse` đã chạy mỗi lượt | **Loại trừ** `[EV-107]` |
| Giả thuyết dính spoof guard (`subagent`/`turn_closed`) | Nếu dính 3 guard đầu, `validate_ui_call_context` (`789-808`) đều log `ui rejected` | Toàn bộ log có `ui_count=0`, `P1`/`P3` thoát ở `empty_qa` (`809`) | **Loại trừ** `[EV-105]` |

---

### 2.2. Trục 2 — Ma trận kiểm toán UI vs Chat, 4 Anti-Spoofing Guards & 3 Phương án Kiến trúc

#### Vì sao kênh UI và chat bị lệch nhau? (`Verified`)

Dù `scripts/tdq_setup.py:1222,1290`, `plugins/tdq-workflow-agy/rules/AGENTS.md:9` và `skills/tdq-conventions/references/user-facing-block.md:116-122` đều đặt ưu tiên tuyệt đối cho `ask_question`, vẫn tồn tại ba đứt gãy đồng thời trên đĩa:
1. `PostToolUse(ask_question)` bị `empty_qa` nên mọi gate có enforcement (`spec`, `plan`, `quick`, `mode`, `git push`) không nhận được token UI `[EV-201]`.
2. `tests/test_luat_gate_chat.py:27` `[EV-205]` khóa hằng số `DUOC_NHAC` chỉ cho phép đúng hai file (`user-facing-block.md` và `interview.md`) nhắc tên tool UI `AskUserQuestion`, khiến mọi mẫu gate trong `skills/` và `plugins/tdq-workflow-agy/skills/` tiếp tục cứng câu chữ chat `nhắn "..."`.
3. `tools/patches/gate_guidance.json:67-80` `[EV-206]`, `hooks/scripts/bash_gate.py:117-120` `[EV-204]` và `hooks/scripts/prompt_context.py:976-980` hardcode thông điệp ép agent `"In lại khối lựa chọn trong chat"` / `"Xin người dùng duyệt rõ trong chat"` / `"wait for the user's own approval message"` mỗi khi gặp `[TDQ:APPROVE]` hoặc `[TDQ:GIT]`.

#### Ma trận kiểm toán toàn bộ 11 điểm hỏi / duyệt (`Verified`)

| Điểm dừng / hỏi | Chỉ đạo trong `skills/` & `rules/` | Kiểm soát của Hook (`PreToolUse` / `bash_gate`) | Thực tế trên Antigravity IDE hiện tại |
|---|---|---|---|
| **1. Chọn `lane`** | `lane-decision.md:56-70` mẫu chat; `user-facing-block.md:116` ưu tiên `ask_question` | Không kiểm `signal`; `tdq_state.py init` không qua `APPROVE_CLI` | **Trơn trên `ask_question`** (không gate sau đó) `[EV-207]` |
| **2. `interview` / `scope-round`** | `interview.md:49-63` nói rõ `Prefer the native question UI` | Chỉ ghi `docs/tdq/brief/` (miễn gate ở `pre_tool_use.rs:1804`) | **Trơn trên `ask_question`** `[EV-207]` |
| **3. Chọn `muc_qc`** | `analyze-full.md:96-108` & `quick-lane.md:71-83` giữ mẫu chat | Ở `full`: `set muc_qc` miễn gate; ở `quick`: dính `cross_gate_mismatch` nếu gộp | `full` chạy được nếu nhớ rule; `quick` hay kẹt `[EV-202]` |
| **4. Duyệt `spec`** | `tdq-spec/SKILL.md:73-86` in mẫu chat trước, dòng `:85` mới nhắc native UI | `command_parser.rs:1281` → `bash_gate.py` đòi `signal(spec)` `[EV-204]` | **Lỗi `[TDQ:APPROVE]`** + hint ép về chat `[EV-102]` `[EV-206]` |
| **5. Duyệt `plan`** | `tdq-plan/SKILL.md:94-103` cấu trúc y hệt `spec` | `bash_gate.py` đòi `signal(plan)` hoặc `mode` `[EV-204]` | **Lỗi `[TDQ:APPROVE]`** + hint ép về chat `[EV-206]` |
| **6. Duyệt `quick` (mini-plan)** | `quick-lane.md:74-83`: `"Print this, then STOP"` + mẫu chat | `bash_gate.py` đòi `signal(quick)` `[EV-204]` | **Rơi về chat** hoặc lỗi `empty_qa` `[EV-201]` `[EV-205]` |
| **7. Chọn `mode`** | `mode-gate.md:45-84` chỉ có mẫu chat `"1a"/"inline"` | `post_tool_use.rs:711,834-835` hỗ trợ `mode`, `bash_gate` kiểm khi `approve plan --mode` | **Thường in chat** vì skill không nhắc UI `[EV-205]` |
| **8. `implement_pause` giữa `implement`/`qc`** | `tdq-build/SKILL.md:108-109` | `handle_ask_tool` (`pre_tool_use.rs:2102-2117`) chỉ `allow` + soft-remind `[TDQ:ASK]` | **Trơn trên `ask_question`** `[EV-207]` |
| **9. `commit` cuối `report`** | `report-template.md:46-70` mẫu chat `"commit"` | Không có gate duyệt commit; chỉ chặn `Co-Authored-By:` | Theo template rơi về chat; tự mở UI vẫn chạy được |
| **10. `git push` / `reset --hard` / `clean -f`** | `report-template.md:68` ghi `"không push"`; chưa có mẫu `ask_question` chuẩn | **Khóa cứng `[TDQ:GIT]`** tại `pre_tool_use.rs:1233,1852` (`verify_turn_git_grants`) | **Chắc chắn bị chặn `[TDQ:GIT]`**, `gate_guidance.json:77` ép về chat `[EV-101]` `[EV-203]` |
| **11. `escalation` / `dirty branch` / `check-status`** | `tdq-intake/SKILL.md:87-96`, `tdq-check-status/SKILL.md:49-52` mẫu chat | `escalate-to-build` dùng `--by`; phần khác chưa có gate signal riêng | **Hay rớt về chat** do câu lệnh mẫu cũ `[EV-205]` |

Kiểm tra thực tế toàn bộ `docs/tdq/.tdq-runtime/` cho thấy có `0` bản ghi `turns-*.jsonl` mang `"via":"ui"`, `"git_grant"` hay `"approve_pending"`, khớp với `ui_count=0` trong `language_server.log`.

#### Bảo toàn 4 Lớp Anti-Spoofing Guards & Guard An Toàn `git push` (`Verified`)

Toàn bộ cơ chế bảo vệ hiện nằm trong Rust (`post_tool_use.rs:783-863`, `pre_tool_use.rs:1197-1271, 3184-3312` `[EV-202]` `[EV-203]`) và bản Python parity (`prompt_context.py:486-657`, `tests/test_prompt_context.py:605-657`, `tests/test_rust_dispatch_parity.py:1642-1728`; lưu ý file `tests/hooks/test_ui_approval.py` không tồn tại trên đĩa):

1. **Guard 1 — MCP Wrapper & Native Tool Guard:** `validate_ui_call_context` (`post_tool_use.rs:789-797`) chặn mọi `call_mcp_tool`, `mcp_*`, `is_mcp_wrapper == true`, hoặc tool không thuộc tập native của host (`ask_question`/`ask_user_question` trên Antigravity).
2. **Guard 2 — Subagent Guard:** `validate_ui_call_context` (`post_tool_use.rs:798-804`) và `check_git_command_gate_with_violations` (`pre_tool_use.rs:1262-1268`) chặn subagent tự duyệt UI hoặc chạy `git push`/`reset --hard`/`clean -f` ngay cả khi session chính có `git_grants`.
3. **Guard 3 — Turn-Closed Boundary & Single-Turn Grant Reset:** `post_tool_use.rs:805-808` và `verify_turn_git_grants` (`pre_tool_use.rs:1197-1231`) khóa tuyệt đối khi `turn_closed == true`; lượt mới xóa `git_grants` cũ về `[]` để chống dùng lại quyền lượt trước.
4. **Guard 4 — Declared-Option, Negation/Hedge/Injection & Cross-Gate Guard:** `strip_matched_ui_explanation`, `has_ui_approval_blocker` và `cross_gate_mismatch` (`post_tool_use.rs:250-269, 489-574`) chỉ bóc phần giải thích sau `—` khi khớp option khai báo (`from_declared = true`), giữ nguyên văn chữ tự nhập `Other` để quét phủ định/nghi vấn/nhúng thẻ, và chặn nhầm cổng (`spec` vs `plan`, `mức qc` vs `quick`).
5. **Guard An Toàn `git push`:** `strip_benign_force_note`, `has_force_push_intent` và `extract_ui_git_grants_for_pair` (`post_tool_use.rs:634-695`) chỉ miễn cụm mô tả `(không force-push)` khi `from_declared == true`; ở `PreToolUse` (`pre_tool_use.rs:1233-1257`), `--force`, `-f` (ngoài `clean`), `--force-with-lease`, `+refspec` và `Co-Authored-By:` bị **cấm tuyệt đối không ngoại lệ**.

#### 3 Phương án Kiến trúc đạt 100% `ask_question` UI trên Antigravity IDE

- **Phương án 1 (Khuyến nghị — `Verified` cơ sở dữ liệu thật):** *Cầu nối Transcript-Backed `ask_question` (`PreToolUse`/`PostToolUse` stash `args.questions` + `stepIdx`, `PreInvocation`/`PreToolUse` Lazy-Resolve step `GENERIC` chứa `\nA1:` qua `transcriptPath`) + Unified UI-First Skills/Guidance*.
  - **Cơ chế kỹ thuật (đã chuẩn hóa theo phát hiện thực nghiệm của T1.1):** Tài liệu nghiên cứu T1.2 (`docs/tdq/research/2026-11-29-1210-loi-duyet-ui-va-cham.md:17,105`) từng giả định đáp án nằm ở step `TOOL_RESPONSE`, nhưng bằng chứng thực nghiệm của T1.1 trên `transcript.jsonl:37880` (`step 37884` spec) và `37673` (`step 37677` push `[EV-108]`) chứng minh Antigravity ghi kết quả `ask_question` dưới dạng step **`type="GENERIC"`, `source="MODEL"`** bắt đầu bằng `\nA1: ...`. Vì vậy luồng cầu nối hoạt động 2 nhịp:
    1. **Nhịp lưu ngữ cảnh (`PreToolUse`/`PostToolUse`):** Tại `PreToolUse` (`handle_ask_tool` trong `pre_tool_use.rs:2102-2117`) hoặc `PostToolUse`, khi host là Antigravity (`agy`) và pass Guard 1–3, stash ticket `pending_ui_call` (`step_idx`, `tool_call_id`, `questions`, `pending_gate`, `captured_at`) vào `turn-meta-<sid>.json` (`storage.rs:278-292`, được bảo vệ bởi `mutates_tdq_state`).
    2. **Nhịp giải mã & xác thực (`PostToolUse` + Lazy-Resolve ở `PreInvocation`/`PreToolUse`):** Nếu `PostToolUse` đọc `transcriptPath` (ưu tiên `transcript_full.jsonl` cùng thư mục) chưa thấy step `GENERIC` sau `step_idx` do IDE chưa kịp flush xuống đĩa, giữ ticket pending thay vì rớt im lặng `empty_qa`. Tới đầu `PreInvocation` hoặc ngay trước `PreToolUse` kế tiếp (`tdq_state.py approve`, `git push`, `edit_file`), hook đọc lại `transcriptPath`, đối chiếu chặt `step_idx` + `PLANNER_RESPONSE.tool_calls` (tên `ask_question` khớp `questions`) với step `type == "GENERIC"` có `status == "DONE"`, chỉ xét phần thân sau header `Created At:/Completed At:`, khớp đầu dòng `^A(\d+):` đủ `1..N` câu, rồi đẩy qua đúng hàm `evaluate_ui_tool_approval` / 4 anti-spoofing guards + `git push` safety; tiêu hủy ticket ngay khi khớp/đóng lượt/gặp `USER_INPUT` mới (anti-replay) và giữ **fail-closed** kèm hướng dẫn fallback chat khi hủy, thiếu log hoặc flush trễ.
  - **Bổ sung đồng bộ và dọn sạch kênh chat:**
    - Ghi log `ui rejected reason=empty_qa` (hoặc `ui pending_deferred`) ở `post_tool_use.rs:809-812` để không bao giờ mù log như hiện nay; tách unit test `post_tool_use.rs:959-1036` kiểm thử cả payload thực `hooks.md` (không có `result`) lẫn payload Claude (`tool_response`).
    - Sửa đồng bộ `extract_spawned_conversation_id` (`post_tool_use.rs:139-164` `[EV-109]`) và `resolve_rel_in_project` (`pre_tool_use.rs:138-157,1771,1796-1799`) để subagent trong worktree `docs/` không bị mất `role_opt` và không bị chặn nhầm bởi `check_p1_zero_downgrade_guard`, đồng thời cập nhật `hooks/scripts/prompt_context.py:307-326`.
    - Cập nhật `tests/test_luat_gate_chat.py:27-30,68-85` `[EV-205]` bỏ lệnh cấm nhắc tool UI ở các skill gate; sửa `tools/patches/gate_guidance.json:67-80` `[EV-206]`, `hooks/scripts/bash_gate.py:117-120` `[EV-204]`, `hooks/scripts/prompt_context.py:976-980`, `tools/patches/agy_hooks.py` (`APPROVE_HINTS`, patch `bash_gate`, `prompt_context`), `skills/tdq-conventions/references/approval.md:76` và các file template gate trong `skills/`, rồi chạy `tools/patches/skills_and_agents.py` đồng bộ `plugins/tdq-workflow-agy/skills/`.
  - **An toàn & CLI fallback:** Đường ghi vào `.gemini/antigravity/brain/*/logs/**` và `docs/tdq/.tdq-runtime/**` bị chặn sửa bởi `handle_edit_tool`/`mutates_tdq_state`, ticket chỉ chấp nhận `step_idx` mới sinh từ `PreToolUse` của host, và mọi đáp án vẫn đi qua đủ 4 guard + `git push` safety. Host Claude giữ nguyên `tool_response`; CLI thuần (`Codex`, `Copilot`, `agy` non-GUI) vẫn dùng fallback chat bình thường.

- **Phương án 2:** *Cổng duyệt riêng qua `MCP Apps` (`ui://`) + Challenge-Response Signed Nonce (`tdq-gate` MCP Server)*. Miễn nhiễm thay đổi `transcript.jsonl`, UX thẻ HTML phong phú, nhưng đòi hỏi duy trì thêm server MCP mới, cấu hình `mcp_config.json`, pin `sha256` và phải mở ngoại lệ trong Guard 1 (`mcp_wrapper`) kèm nhánh fallback riêng cho CLI không render được `ui://`.
- **Phương án 3:** *Dùng `PreToolUse` decision `"ask"` cho lệnh shell nguy hiểm + Chat cho cổng nội dung*. Thay được popup shell cho `git push`, nhưng **không đạt mục tiêu 100% UI** vì không hỗ trợ câu hỏi đa lựa chọn cho `spec`, `plan`, `mode`, `quick` và dễ làm mờ cảnh báo `--force`.

| Tiêu chí | Phương án 1 (`PreToolUse` stash + `GENERIC` `\nA1:` Lazy-Resolve) | Phương án 2 (`MCP Apps ui://` + HMAC Nonce) | Phương án 3 (`PreToolUse "ask"` + Chat) |
|---|---|---|---|
| **Đạt 100% `ask_question` UI trên AGY IDE?** | **Đạt 100%** đồng nhất mọi gate | Thay bằng custom MCP App UI | **Không đạt** (thiếu `spec`/`plan`/`mode`/`quick`) |
| **Giữ nguyên 4 Guard + `git push` safety?** | **Giữ nguyên 100%** kiến trúc Rust/Python | Phải đục ngoại lệ Guard 1 + quản lý HMAC | Chỉ giữ ở `run_command` |
| **Độ phức tạp triển khai & bảo trì** | Thấp–Trung bình (thuần code sẵn có) | Rất cao (thêm MCP server & multi-host) | Thấp nhưng chắp vá |
| **Rủi ro gãy CLI host (`Claude`, `agy`, `Codex`)** | **Gần như 0%** (tách host sạch) | Trung bình–Cao | Trung bình |

---

### 2.3. Trục 3 — Tách thời gian chờ User vs Thời gian Máy & Benchmark 26 khâu

#### 1. Tách ảo giác chờ duyệt khỏi thời gian chạy máy thật (`Verified`)

- **Hạn chế của `tdq_timing.py` (`scripts/tdq_timing.py:118` `[EV-301]`):** `treo_tuong_giay` chỉ là `closed_at - started_at`, không trừ thời gian chờ người dùng bấm duyệt hoặc nghỉ qua đêm. Trong `207` bản ghi `docs/tdq/timing.jsonl` (`140` v1, `67` v2), toàn bộ **`47/47`** request trên Antigravity (từ sau `2026-11-11-0035`) đều có `observed_union_seconds = null (unavailable)` và `model_giay = null`. Ở `18` ca outlier có pha chờ `> 30` phút trong Era C–D (`t1-3-latency.json`), **`65%–88%`** tổng wall clock nằm ở các cổng chờ duyệt (`2026-11-26-0210`: `1,276.7m` tổng, riêng `report` chờ commit **`1,122.5m` = `87.9%`**; `2026-11-24-2359`: `880.2m` tổng, chờ `mode`+`report` `92.9%`; `2026-11-27-0157`: `637.1m` tổng, chờ `spec` `493.6m` = `77.5%`; `2026-11-29-0105`: `557.3m` tổng, chờ `report` `374.9m` = `67.3%`).
- **Đối chứng `full_investigate` vs `full_code_release` (`t1-3-latency.json` `[EV-302]`):**

| Giai đoạn (Era) | Số request | Wall median (tất cả) | `full_code_release` `implement` median | `full_code_release` `qc` median | `full_investigate` `implement` median |
|---|---:|---:|---:|---:|---:|
| Era A: Pre-AGY (`<= 2026-11-11`) | 160 | `102.09m` | `19.63m` (`n=105`) | `4.22m` | `0.00m` (`n=3`) |
| Era B: AGY đầu, hook Python (`11-12..20`) | 14 | `355.56m` | `73.27m` (`n=11`) | `29.18m` | — |
| Era C: `v0.102–0.107` Rust + Plan V2 (`11-21..24`) | 18 | `114.35m` | `44.88m` (`n=11`) | `23.98m` | `15.38m` (`n=5`) |
| Era D: `v0.108–0.110` Paperclip + 5.136 test (`11-25..29`) | 15 | `182.36m` | **`74.60m`** (`n=9`, **`+66%`** vs C) | `23.03m` | **`13.53m`** (`n=5`) |

Request điều tra thuần (`full_investigate`) **không hề chậm đi** (`15.38m` → `13.53m`). Mức tăng thời gian chạy máy thật chỉ xảy ra ở **`full_code_release`** (`44.88m` → `74.60m`, **`+66%`** so với Era C và gấp `3.80x` Era A).

#### 2. Bảng Benchmark vi mô 26 khâu (`t1-3-latency.json`, `--runs 5`, Windows `win32`)

*(Số liệu dưới đây trích nguyên bản từ `t1-3-latency.json` đo lúc `2026-11-29T12:59:21+07:00`, `samples=5` mọi khâu; lần chạy đầu ghi trong `t1-3-latency.md` và `[EV-304..309]` chênh lệch vi mô `~0.5%`, ví dụ `3,003.58 ms` vs `3,006.05 ms` ở `archify-hash` và `1,143.97 ms` vs `1,135.40 ms` ở `graphify`.)*

| Nhóm | Khâu đo | `min_ms` | `median_ms` | `p95_ms` | `max_ms` | Ghi chú |
|---|---|---:|---:|---:|---:|---|
| Hooks | `hook_rust_session_start` | 220.33 | **220.68** | 221.96 | 221.98 | Rust luôn `DelegatePython` (`main.rs:251`) `[EV-308]` |
| Hooks | `hook_rust_pre_inv_new_turn` | 161.11 | **166.79** | 182.98 | 186.76 | Cold/`resume` gọi `prompt_context.py` `[EV-308]` |
| Hooks | `hook_rust_pre_inv_mid_turn` | 17.40 | **18.33** | 18.93 | 18.95 | Rust thuần giữa lượt (`pre_invocation.rs:238`) |
| Hooks | `hook_rust_pretool_read` | 17.80 | **18.26** | 18.60 | 18.65 | Rust thuần hot path |
| Hooks | `hook_rust_pretool_bash_builtin` | 19.52 | **19.86** | 20.33 | 20.44 | `echo ok` không spawn RTK |
| Hooks | `hook_rust_pretool_bash_rtk` | 71.16 | **72.46** | 72.82 | 72.90 | `git status` spawn `rtk rewrite` (`+53.27 ms`) `[EV-307]` |
| Hooks | `hook_rust_pretool_bash_rtk_off` | 18.97 | **19.19** | 19.51 | 19.53 | Đối chứng `TDQ_RTK=0` |
| Hooks | `hook_rust_posttool_ask_ui` | 21.98 | **22.33** | 22.48 | 22.50 | Rust thuần `PostToolUse` `ask_question` |
| Hooks | `hook_node_launcher_pretool_read` | 77.48 | **78.22** | 83.95 | 84.46 | Vỏ Node ở repo `hooks.json` (`+59.95 ms`) `[EV-308]` |
| Hooks | `hook_python_dispatch_pretool_read` | 82.27 | **84.28** | 85.74 | 85.98 | Fallback Python `dispatch.py` (`+66.02 ms` vs Rust) |
| MCP/Caveman | `mcp_mock_direct` | 66.84 | **67.83** | 69.06 | 69.19 | Baseline Node MCP trực tiếp (`tools/list`) |
| MCP/Caveman | `mcp_launcher_raw_lsp` | 131.59 | **134.96** | 135.62 | 135.69 | Node launcher không bật Caveman (`+67.13 ms`) |
| MCP/Caveman | `mcp_launcher_caveman` | 220.42 | **221.77** | 229.68 | 230.81 | Node → Python `tdq_mcp_shrink.py` (`+153.94 ms`) `[EV-306]` |
| RTK | `rtk_version` | 24.92 | **25.18** | 26.00 | 26.17 | Binary `rtk.EXE` khởi động |
| RTK | `rtk_rewrite_git_status` | 45.33 | **46.40** | 47.72 | 47.83 | `rtk rewrite -- git status` |
| RTK | `git_status_direct` | 81.75 | **83.68** | 85.48 | 85.50 | Đối chứng `git status --short` trực tiếp |
| RTK | `rtk_exec_git_status` | 109.70 | **111.77** | 114.71 | 115.42 | Chạy qua `rtk git status` (`+28.10 ms`) `[EV-307]` |
| Archify/Graph | `archify_status_master` | 278.21 | **278.98** | 287.96 | 288.10 | `50` `source_paths`, `261` file |
| Archify/Graph | `archify_verify_report` | 816.73 | **833.01** | 858.95 | 865.28 | `1,113` `source_paths` băm tuần tự Python `[EV-305]` |
| Archify/Graph | `archify_rust_cli_hash` | 3,000.73 | **3,006.05** | 3,032.97 | 3,037.17 | **Bất thường:** Rust chậm hơn Python `3.61x` `[EV-304]` |
| Archify/Graph | `graphify_query_readonly` | 1,132.42 | **1,135.40** | 1,144.55 | 1,146.38 | Đọc `graphify-out/graph.json` (`14.98 MB`) `[EV-309]` |
| Bookkeeping | `doc_lint_spec` | 78.59 | **80.21** | 81.39 | 81.49 | Lint 1 file spec `[EV-309]` |
| Bookkeeping | `tdq_meta_gate_spec` | 90.86 | **92.63** | 94.53 | 94.60 | Meta-gate 1 file spec `[EV-309]` |
| Bookkeeping | `tdq_team_wave_sandbox` | 112.42 | **114.64** | 116.12 | 116.31 | Tính wave song song trên sandbox `[EV-309]` |
| Bookkeeping | `tdq_finish_sandbox_turn` | 140.91 | **141.74** | 143.39 | 143.54 | End-of-turn sandbox `[EV-309]` |
| Bookkeeping | `tdq_timing_show_json` | 945.16 | **958.39** | 963.08 | 963.83 | Sau tối ưu `0.109.0` (trước đó `23.68s`) `[EV-309]` |

#### 3. Xếp hạng 5 nút thắt cổ chai ở thời gian chạy máy (`Verified` số đo / `Inferred` tỷ trọng tổng hợp)

| Hạng | Nút thắt cổ chai | % Thời gian máy (`Inferred`) | Bằng chứng định lượng & Vị trí `file:line` |
|---:|---|---:|---|
| 1 | **Bộ test phình (`251` module / `~5,136` ca), chạy lặp `tron-bo`, `smoke-e2e` & `xdist` solo rerun** | **35%–45%** | `.tdq-test.jsonl` (`35` lượt từ `2026-11-26`): `tron-bo` `373.08s` median (max `407.86s`), `smoke-e2e` `183.35s` (max `369.16s`), `vung-cham` full-radius `391.59–398.06s`, cộng flake tranh chấp CPU `xdist` (`docs/workinglog/2026-11-29.md:105`) `[EV-303]` |
| 2 | **Đa wave worktree subagent + vòng Security/QC hardening + Build Rust 3 OS qua SSH** | **30%–40%** | `4–9` subagent/request với worktree git, vòng vá 6 điểm bảo mật (`0105` tốn `32m` tại `docs/workinglog/2026-11-29.md:53-65`), biên dịch Rust Windows/Linux/macOS (`2026-11-29.md:97-105`) |
| 3 | **Chi phí tích lũy per-turn/per-tool (`archify-hash` walk thừa, `graphify`, `Caveman`, `RTK`, `Node wrapper`, `SessionStart`)** | **10%–18%** | `ccr_hash.rs:381-397` (`3.00s` do `WalkBuilder` không gắn `filter_entry` tỉa `target/`/`.git/`/`.ruff_cache/` trước `fs::canonicalize` `[EV-304]`); `archify_artifacts.py:429` (`816–833 ms` băm Python `[EV-305]`); `graphify` `1.14s` (`14.98 MB` `[EV-309]`); `tdq_mcp_launcher.mjs:312` (`+154–156 ms` `[EV-306]`); `pre_tool_use.rs:1467` (`RTK` `+52–53 ms` hook + `+28 ms` exec `[EV-307]`); repo `hooks.json` vỏ Node (`+60–61 ms`); `main.rs:251` (`SessionStart` `220 ms` `[EV-308]`) |
| 4 | **Cổng chặn UI `[TDQ:GIT]`/`[TDQ:APPROVE]` gây mất lượt & chờ người dùng nhập tay** | **5%–12%** | Làm gãy mạch tự động hóa tại `spec`, `plan`, `git push` `[EV-101]` `[EV-102]` |
| 5 | **Các kiểm tra nhẹ (`doc_lint`, `tdq_meta_gate`, `tdq_team wave`, `tdq_finish` nhẹ)** | **< 2%** | Đều ở mức `80–142 ms/lượt`, không phải nguyên nhân gây chậm `[EV-309]` |

---

## 3. Đã test gì

1. **Tái hiện & phản chứng trực tiếp UI Gate (`P1`–`P5`, `Verified`):** Chạy `tdq-dispatch.exe` cài đặt trên thư mục tạm `tempfile` cô lập (`TDQ_PROJECT_DIR`) với `5` kịch bản đối chiếu (`spec` có/không `result`, `git push` có/không `result`, và có `result` nhưng thiếu `args.questions`). Đối chiếu `97,872` dòng `language_server.log`, các dòng `37372`/`37673`/`37880` của `transcript.jsonl`, `docs/tdq/.tdq-runtime/` và mã nguồn `post_tool_use.rs`, `pre_invocation.rs`, `pre_tool_use.rs`. Đồng thời ghi nhận trực tiếp lỗi thực nghiệm ở `T2.1` khi `write_file` vào `.tdq-worktrees/.../docs/tdq/reports/...` bị chặn `[TDQ:APPROVE]` do `[EV-109]` kết hợp `resolve_rel_in_project`.
2. **Kiểm toán 100% điểm hỏi & tài liệu Antigravity (`Verified`):** Quét toàn bộ `11` điểm hỏi/duyệt trong `skills/`, `plugins/tdq-workflow-agy/`, `tools/patches/`, `tests/test_luat_gate_chat.py`, đối chiếu tài liệu nội bộ `agy-customizations`, `antigravity-guide` và tài liệu web `antigravity.google`.
3. **Phân rã lịch sử & benchmark vi mô `bench_latency.py --runs 5` (`Verified`):** Phân tích `207` bản ghi `docs/tdq/timing.jsonl` và `35` lượt test gần nhất trong `docs/tdq/.tdq-test.jsonl`; chạy `bench_latency.py --runs 5` đo `26` khâu trong môi trường cô lập, kiểm tra bật/tắt `TDQ_LOG=1/0`.
4. **Kiểm định hợp nhất, Unit Test & `QC-I1..I4` (`T2.1`, `T3.1`, `T4.1` — `Verified`):** Kiểm tra toàn vẹn `25/25` bằng chứng `[EV-101..309]` trong `evidence.jsonl` (không trùng ID, đủ `7` khóa) và `130/130` khoảng `file:line` trong báo cáo trên đĩa; viết và chạy `test_bench_latency.py` (`13` unit/CLI test cho `summarize_samples`, lỗi đầu vào, `TDQ_LOG=1/0`, schema `--runs 1 --out`); hoàn tất kiểm định độc lập `QC-I1..I4` mức `full` (kèm 3 phản biện Red-Team `QC-I3` và kiểm toán nhãn `QC-I4`), chạy `doc_lint.py`, kết xuất + kiểm chứng `tdq_archify.py verify` và chạy `tdq_meta_gate.py`.

---

## 4. Kết quả test

- **Đối chứng UI Gate (`P1`–`P5`):** `P1`/`P3` tái lập chính xác `empty_qa` ở `PostToolUse` (`0.31–0.38 ms`) và `deny [TDQ:GIT]` ở `PreToolUse` (`2.27 ms`). `P2`/`P4` chứng minh khi có đáp án UI truyền vào, `tdq-dispatch` cấp đúng `approve_pending (via="ui")` và `git_grants=["push"]` rồi **allow** `git push`. `P5` xác nhận thiếu `args.questions` cũng trả `empty_qa` (`0.45 ms`) và bị chặn `[TDQ:GIT]`.
- **Quét log thực tế & tái hiện sống T2.1:** `97,872` dòng `language_server.log` ghi nhận `ask_count=45`, `post_count=132`, `ui_count=0`; toàn bộ `docs/tdq/.tdq-runtime/` có `0` bản ghi `"via":"ui"`. Phiên T2.1 cũng tái hiện sống lỗi `extract_spawned_conversation_id` (`post_tool_use.rs:139-164`) + `resolve_rel_in_project` (`pre_tool_use.rs:138-157,1771,1796-1799`).
- **Benchmark & Logging (`t1-3-latency.json`):** `26/26` khâu đạt `samples == 5` và exit code hợp lệ (`0`, riêng `rtk rewrite` trả `3`); `TDQ_LOG=0` trả đúng `0` bytes `stderr`, `TDQ_LOG=1` trả log ISO-8601 (`2,592` bytes ở `--runs 1`).
- **Kiểm tra T2.1, T3.1 & T4.1 (`QC-I1..I4` mức `full`):** `evidence.jsonl` đạt `25/25` bằng chứng hợp lệ (`EV-101..109`, `EV-201..207`, `EV-301..309`); `130/130` khoảng `file:line` tồn tại thật trên đĩa; `pytest docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/test_bench_latency.py -v` đạt `13 passed`; `tdq_team.py audit` đạt `6/6` task giao subagent (`100%`), `0` worktree còn hở; `doc_lint.py`, `tdq_archify.py verify` (`current`) và `tdq_meta_gate.py` đều PASS với `git diff --name-only dev` chỉ nằm trong `docs/`.

---

## Gói thiết kế sẵn cho escalate-to-build

Khi người dùng đồng ý chuyển sang pha sửa mã và tối ưu, chạy đúng lệnh sau để nâng request `investigate` lên `build`:

```text
py -3 -X utf8 scripts/tdq_state.py escalate-to-build --by "<lời người dùng duyệt chuyển sang sửa mã>"
```

### Bảng `Chạm:` chi tiết từng `file:line` và hàm mục tiêu

| Nhóm | Tệp mục tiêu (`Chạm:`) | Vị trí / Hàm | Thay đổi dự kiến khi `build` |
|---|---|---|---|
| **A (UI 100%)** | `hooks/rust/tdq-dispatch/src/storage.rs` | `278-292` (`TurnMeta`) | Thêm `pending_ui_call` (`step_idx`, `tool_call_id`, `questions`, `pending_gate`, `captured_at`) lưu trong `turn-meta-<sid>.json` |
| **A (UI 100%)** | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` | `2102-2117` (`handle_ask_tool`), `138-157` (`resolve_rel_in_project`), `1771` (`in_docs`), `1796-1799` (`check_p1_zero_downgrade_guard`) | Khi host là `agy` gọi `ask_question`, stash `args.questions` + `stepIdx` vào `TurnMeta.pending_ui_call`; đồng thời chuẩn hóa bỏ tiền tố `.tdq-worktrees/<slug>/<task>/` trong `resolve_rel_in_project` để không gán nhầm `in_docs = false` và kích nhầm `check_p1_zero_downgrade_guard` |
| **A (UI 100%)** | `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs` | `292-314` (`parse_response_value`), `419-443` (`extract_ui_answer_pairs`), `783-814` (`validate_ui_call_context`), `848-863`, `139-164` (`extract_spawned_conversation_id`), `959-1036` (tests) | Đọc bước `GENERIC` chứa `\nA1:` từ `transcriptPath`/`transcript_full.jsonl` nếu thiếu `result`/`response`; ghi log `empty_qa`/`pending_deferred` không im lặng; sửa `extract_spawned_conversation_id` trên AGY để `sessions.json` không thiếu `role_opt`; tách test contract thực tế AGY vs Claude |
| **A (UI 100%)** | `hooks/rust/tdq-dispatch/src/events/pre_invocation.rs` | `56-125` (`scan_tail_user_input`, `compute_user_turn_sig`), `189-239` (`handle_pre_invocation_with_flag`) | Lazy-Resolve `pending_ui_call` từ step `GENERIC` chứa `\nA1:` sau `step_idx` trong `transcriptPath` khi IDE flush trễ sau `PostToolUse`, chạy qua đủ 4 guard rồi tiêu hủy ticket |
| **A (UI 100%)** | `hooks/scripts/prompt_context.py` | `307-326` (`_parse_ui_json_response`), `614-638` (`_ui_precheck_call`), `976-980` | Đồng bộ nhánh Python đọc step `GENERIC` trong `transcriptPath` và đổi hint `[TDQ:APPROVE]` sang hướng dẫn mở `ask_question` |
| **A (UI 100%)** | `hooks/scripts/bash_gate.py`, `tools/patches/gate_guidance.json`, `tools/patches/agy_hooks.py` | `bash_gate.py:117-120`, `gate_guidance.json:67-80`, `agy_hooks.py:67-76,1205-1212,2650-2665` | Bỏ thông điệp ép quay về chat ở `APPROVE`/`GIT`, ưu tiên hướng dẫn `ask_question` trên IDE (giữ fallback chat cho CLI) |
| **A (UI 100%)** | `tests/test_luat_gate_chat.py`, `skills/tdq-conventions/references/approval.md`, các mẫu gate trong `skills/` + `tools/patches/skills_and_agents.py` | `test_luat_gate_chat.py:27-30,68-85`, `approval.md:76`, `lane-decision.md:56-70`, `analyze-full.md:96-108`, `quick-lane.md:74-83`, `tdq-spec/SKILL.md:73-86`, `tdq-plan/SKILL.md:94-103`, `mode-gate.md:45-84`, `report-template.md:46-70`, `tdq-check-status/SKILL.md:49-52` | Mở khóa nhắc native UI cho mọi file gate, hợp lệ hóa đáp án chữ cái/option từ UI đã xác thực, thống nhất mẫu gate ưu tiên `ask_question` và compile lại `plugins/tdq-workflow-agy/skills/` |
| **B (Độ trễ)** | `hooks/rust/tdq-dispatch/src/cli/ccr_hash.rs` | `381-397` (`cli_archify_hash`) | Gắn `WalkBuilder::filter_entry` tỉa sớm `target/`, `.git/`, `.ruff_cache/`, `.pytest_cache/`, `node_modules/`, `.venv/`, `graphify-out/` trước `fs::canonicalize` |
| **B (Độ trễ)** | `scripts/archify_artifacts.py` | `429-435` (`source_fingerprint`) | Cho phép tận dụng Rust `archify-hash` hoặc băm song song khi danh sách `paths` lớn (`> 200` file) |
| **B (Độ trễ)** | `tools/patches/agy_manifests.py`, `plugins/tdq-workflow-agy/hooks.json` | `agy_manifests.py:54-60`, `hooks.json:7,16,28,37,...` | Loại bỏ lớp vỏ `node scripts/tdq_hook_launcher.mjs` trỏ thẳng `bin/tdq-dispatch.exe` (tiết kiệm `~60 ms`/hook) |
| **B (Độ trễ)** | `scripts/tdq_timing.py`, `scripts/tdq_test.py` | `tdq_timing.py:118-132` (`cua_so_phase`) | Ghi nhận mốc chờ gate vs thời gian máy chạy trên Antigravity (giảm `observed_union_seconds = null`), và giảm tranh chấp `xdist` phải rerun solo ở bộ `5,136` ca test |

---

## Giới hạn & Ghi chú kiểm chứng

- **Trích nguyên văn `lsp_bo_qua` trong `docs/tdq/state.json`:**
  - `at`: `2026-11-29T12:13:06+07:00`
  - `ly_do`: `LSP check dat 5/8 bac (thieu jsconfig/Cargo o root va python:. CHUA_KIEM); dung Tam giac 3 chieu cho investigate`
  - `module`: `python:. → CHUA_KIEM (chưa chạy kịch bản)`, `rust:hooks/rust/tdq-dispatch → HET_HAN (file mốc hoặc dòng MCP của ngôn ngữ đã đổi)`
- **Độ tin cậy & phạm vi kiểm chứng:**
  - `tests/hooks/test_ui_approval.py` **không tồn tại trên đĩa**; toàn bộ kiểm thử UI approval thực tế nằm tại `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs:931-1111`, `pre_tool_use.rs:3184-3312`, `tests/test_prompt_context.py:605-657`, và `tests/test_rust_dispatch_parity.py:1642-1728`.
  - Cơ chế `GENERIC` chứa `\nA1:` đã được đối chiếu trực tiếp trên `transcript.jsonl` thật (`37880` `step 37884`, `37673` `step 37677` `[EV-108]`), sửa chính xác giả định `TOOL_RESPONSE` ở ghi chép T1.2 trước khi đưa vào Phương án 1.
  - Phần giải mã symbol trong binary đóng `language_server.exe` (`ScrubInternalFields`, `GetToolOutputFromStep`) do T1.1 ghi nhận được xếp mức `Single-source`, trong khi hợp đồng `hooks.md:248`, `language_server.log`, `transcript.jsonl`, `P1`–`P5`, `timing.jsonl` và `bench_latency.py` đều đạt `Verified`.
  - Hoàn tất toàn bộ pipeline `investigate` mức `full` (`T1.1`–`T4.1`, `Q1`–`Q4`), giữ nguyên `0` sửa đổi mã nguồn sản phẩm ngoài `docs/`; biên bản kiểm định độc lập lưu tại `docs/tdq/qc/2026-11-29-1210-loi-duyet-ui-va-cham.md`.

---

## Đầu ra

- Sổ bằng chứng hợp nhất: `docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/evidence.jsonl` (`25` dòng `[EV-101..309]`)
- Các shard & kiểm thử nền: `docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/t1-1-ui-gate.md`, `docs/tdq/research/2026-11-29-1210-loi-duyet-ui-va-cham.md`, `docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/t1-3-latency.md`, `docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/t1-3-latency.json`, `docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/bench_latency.py`, `docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/test_bench_latency.py`
- Biên bản kiểm định độc lập QC: `docs/tdq/qc/2026-11-29-1210-loi-duyet-ui-va-cham.md`
- Báo cáo điều tra & sơ đồ Archify HTML: `docs/tdq/reports/2026-11-29-1210-loi-duyet-ui-va-cham.md`, `docs/tdq/reports/2026-11-29-1210-loi-duyet-ui-va-cham.html` (`docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/bao-cao.archify.md`)

---

## Thống kê timing

*(Bản chụp `tdq_timing.py show` tại pha `report` sau khi hoàn tất `QC-I1..I4`.)*

```text
Request `2026-11-29-1210-loi-duyet-ui-va-cham` · lane full · opened at 2026-11-29T12:13:07+07:00

| Phase | Wall clock | Times entered |
|---|---|---|
| idle | 0s | 1 |
| analyze | 7 min | 1 |
| spec | 6 min | 1 |
| plan | 5 min | 1 |
| mode | 10 min | 1 |
| implement | 32 min | 1 |
| qc | 7 min | 1 |
| report | 1s | 1 |
| Total | 1h 06min |  |

Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
Host metrics unavailable (5 hidden: api_request_seconds, tool_call_seconds, background_job_seconds, observed_union_seconds, unattributed_seconds): no_usable_source, no_usable_observations, wall_minus_observed_union;no_usable_observations

## Agent Role Telemetry

| Role | Runs | First pass | Rate | Retries | Avg elapsed | Models |
|---|---|---|---|---|---|---|
| self | 7 | 7 | 100% | 0 | — | — |
| tdq-qc-tester | 6 | 6 | 100% | 0 | — | — |
| tdq-implementer | 2 | 2 | 100% | 0 | — | — |
```
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-29-1210-loi-duyet-ui-va-cham.manifest.json -->
<!-- manifest_digest: 774df0f70d0f287d3b4878b655999e37d6277f066b0d88e796e3976ca2a39a0a -->
<!-- tdq-archify-binding:end -->