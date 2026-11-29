# SPEC — Triển khai Phương án A sửa lỗi hook chặn duyệt trên giao diện câu hỏi

Ngày: 2026-11-29 · Bản: 1.1 · Brief: ../brief/2026-11-29-0105-sua-hook-duyet-ui.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Lane: full · Work kind: build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Hiện tại bạn bấm đồng ý trên hộp thoại câu hỏi giao diện nhưng hook vẫn chặn lệnh ghi nhận duyệt và lệnh đẩy git. Bản đặc tả này nối sự kiện đóng hộp thoại vào bộ xử lý Rust và Python dự phòng với bốn chốt chống giả mạo. Ngoài ra hệ thống sẽ giữ nguyên tin nhắn người dùng, ngăn lượt trung gian ghi đè tín hiệu và tránh kẹt vòng lặp cuối lượt. Nhờ vậy bạn có thể duyệt mượt qua cả hộp thoại lẫn ô chat.

## Mục lục

- 1. Mục tiêu & phạm vi
- 1b. Lộ trình
- 2. Đầu ra cụ thể
- 2b. Ranh giới module
- 2c. Luồng hoạt động & Sơ đồ kiến trúc
- 3. Cách tiếp cận & lý do
- 3b. Năng lực & công cụ
- 3c. Giải thuật & Xử lý cốt lõi
- 3d. Mental Model cho Fresher Dev
- 4. Yêu cầu bắt buộc
- 5. Ràng buộc & rủi ro
- 6. QC & Definition of Done
- 7. Câu hỏi còn mở

## 1. Mục tiêu & phạm vi

- **Mục tiêu:** Khắc phục triệt để `8` điểm gãy (`EV-001`..`EV-008`) để thao tác duyệt qua hộp thoại UI (`ask_question` trên Antigravity, `AskUserQuestion` trên Claude Code) và thao tác gõ chat (`user_message` / `lastUserInput` / `transcriptPath`) đều cấp đúng tín hiệu `approve_pending` hoặc `git_grants` một lần cho đúng cổng đang chờ, giữ vững `4` chốt chống giả mạo trên cả nhị phân Rust lẫn Python fallback, tránh vòng lặp `[TDQ:LOG]` ở cuối lượt, và đồng bộ plugin Antigravity cục bộ.
- **Trong phạm vi:**
  - Cập nhật matcher `PostToolUse` trong `hooks/hooks.json` và `tools/patches/agy_manifests.py` để thu nhận kết thúc công cụ hỏi UI.
  - Xây dựng bộ xử lý chuẩn hóa UI approval và `git_grants` trong Rust (`hooks/rust/tdq-dispatch/src/events/post_tool_use.rs`) và Python fallback (`hooks/scripts/search_observe.py`, `tools/patches/agy_dispatch.py`).
  - Chuẩn hóa bộ phân tích định dạng `"A1: (Recommended) ..."` kèm tách chú thích giải thích theo `options` khai báo, và bỏ dòng gán đè `prompt` tại `hooks/scripts/prompt_context.py` cùng `tools/patches/agy_hooks.py`.
  - Bảo toàn tín hiệu UI qua pha `PreInvocation` giữa lượt (`EV-007`) bằng cách cập nhật `turn-meta-<sid>.json` trong `PostToolUse` và không ghi đè tín hiệu khi `agy_mode and not is_new_turn`.
  - Chặn vòng lặp `[TDQ:LOG]` (`EV-008`) bằng cách miễn trừ đường dẫn ngoài repo (`../`) khỏi `observe: edit` / `first_culprit` trong `hooks/scripts/edit_gate.py`, `hooks/scripts/stop_gate.py` và `hooks/rust/tdq-dispatch/src/events/stop_streak.rs`, đồng thời ủy quyền `stop_streak.rs:207` cho `stop_gate.py` (hoặc kiểm trực tiếp tệp `workinglog`) bất kể `turns-<sid>.jsonl` có dòng `turn_start` hay chưa.
  - Viết test Red → Green cho cả Rust và Python bao phủ `EV-001`..`EV-008` cùng `4` chốt bảo mật; biên dịch nhị phân Windows, đóng gói `plugins/tdq-workflow-agy/` và cài đồng bộ vào `~/.gemini/config/plugins/tdq-workflow-agy`.
- **NGOÀI phạm vi:** Không bump version (`v0.109.0` giữ nguyên), không `git push` hoặc phát hành release lên GitHub, không biên dịch chéo nhị phân Linux/macOS (máy Windows hiện không cài `cargo zigbuild`), và không thay đổi giao diện hiển thị của hộp thoại `ask_question`. Không yêu cầu tải model hay gói cài đặt ngoài mới.

## 1b. Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Toàn bộ luồng hook, schema payload và test đều là mã nội bộ đã đọc trực tiếp |
| Interview | CÓ | Chốt đồng bộ cài đặt local và chọn mức QC trước khi khóa đặc tả |
| Spec & Archify BA | CÓ | Bắt buộc ở chế độ deep để khóa ranh giới 5 module, 4 chốt bảo mật và điều kiện QC |
| Plan | CÓ | Chia task kèm test Red → Green tách bạch giữa Rust, Python fallback và build plugin |
| Implement (TDD Red -> Green) | CÓ | Viết test phản chứng `EV-001`..`EV-008` đỏ trước rồi vá mã nguồn cho xanh toàn bộ |
| QC | CÓ | Bắt buộc kiểm chứng trọn điều kiện Đạt ở mục 6 theo mức QC đã chọn (`full`) |
| QC độc lập (agent) | BỎ | Theo lựa chọn `muc_qc = full` của người dùng ở câu hỏi phỏng vấn số 3 |
| Report | CÓ | Bắt buộc xuất cặp báo cáo hoàn tất Markdown + Archify HTML trước khi đóng nhánh |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Cấu hình `PostToolUse` bắt UI question tools trên 2 host | `hooks/hooks.json`, `tools/patches/agy_manifests.py` | Matcher `PostToolUse` khớp `AskUserQuestion` (Claude) và `ask_question\|ask_user_question` (AGY) |
| 2 | Cầu nối `PostToolUse`, làm mới `turn-meta` và vá `stop_streak` `EV-008` trong Rust | `hooks/rust/tdq-dispatch/src/` | Unit test Rust + nhị phân `target/release/tdq-dispatch.exe` ghi đúng `signal` / `git_grants`, giữ `4` chốt an toàn và thoát vòng lặp `EV-008` |
| 3 | Fallback Python `PostToolUse`, bộ phân tích `A1:`, bỏ ghi đè `prompt`, giữ tín hiệu `EV-007` và miễn đường dẫn ngoài repo `EV-008` | `hooks/scripts/`, `tools/patches/agy_hooks.py`, `tools/patches/agy_dispatch.py` | Chạy `TDQ_HOOK_ENGINE=python` cho kết quả tương đương Rust 100%, không xóa rỗng `user_message` và không kẹt `[TDQ:LOG]` với tệp ngoài repo |
| 4 | Gói plugin Antigravity biên dịch lại và bản cài đồng bộ cục bộ | `bin/`, `plugins/tdq-workflow-agy/`, `~/.gemini/config/plugins/tdq-workflow-agy/` | Build đóng gói thoát `0`, `install_agy_plugin.py` đồng bộ sạch `hooks.json`, script và `tdq-dispatch.exe` ra local |
| 5 | Bộ test Red → Green khóa vĩnh viễn `EV-001`..`EV-008` và chốt chống giả mạo | `tests/` | Toàn bộ unit test mới và bộ kiểm thử hiện có đạt 100% ở cổng QC `full` |

## 2b. Ranh giới module

| Module | Vùng file | Phụ thuộc module | Đầu ra §2 |
|---|---|---|---|
| `hook-manifests` | `hooks/hooks.json`, `tools/patches/agy_manifests.py` | không | 1 |
| `rust-ui-bridge` | `hooks/rust/tdq-dispatch/src/` | `hook-manifests` | 2 |
| `python-ui-bridge` | `hooks/scripts/`, `tools/patches/agy_hooks.py`, `tools/patches/agy_dispatch.py` | `hook-manifests`, `rust-ui-bridge` | 3 |
| `agy-packaging` | `bin/`, `plugins/tdq-workflow-agy/`, `~/.gemini/config/plugins/tdq-workflow-agy/` | `rust-ui-bridge`, `python-ui-bridge` | 4 |
| `regression-tests` | `tests/` | `hook-manifests`, `rust-ui-bridge`, `python-ui-bridge`, `agy-packaging` | 5 |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

- **Xem trước trực quan Trước/Sau (Archify BA):** [truoc-sau-preview.html](2026-11-29-0105-sua-hook-duyet-ui-preview.html)

```mermaid
sequenceDiagram
    autonumber
    actor User as Người dùng
    participant UI as Hộp thoại UI / Chat
    participant Post as PostToolUse (Rust & Python)
    participant PreInv as PreInvocation (AGY mid-turn)
    participant Ledger as turns-<sid>.jsonl & turn-meta
    participant Gate as bash_gate / PreToolUse / Stop

    User->>UI: Bấm "A1: (Recommended) Duyệt..." hoặc gõ chat
    UI-->>Post: Hoàn tất tool gốc (!is_mcp_wrapper, !is_subagent)
    Post->>Post: Khớp option trong tool_input.questions, tách chú thích sau " — "
    Post->>Ledger: Ghi signal(matched=true, via="ui") hoặc git_grants + làm mới mtime meta
    PreInv->>Ledger: Kiểm is_new_turn=false -> giữ nguyên signal mới, không ghi đè matched=false
    Gate->>Ledger: Kiểm signal / git_grants cho phép chạy; Stop bỏ qua path "../" và tin log trên đĩa
```

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Luồng thực thi | `PostToolUse` không bắt tool hỏi UI; `PreInvocation` giữa lượt ghi đè `signal`; `Stop` kẹt `[TDQ:LOG]` khi thiếu `turn_start` (`EV-008`) | `PostToolUse` xử lý lựa chọn UI trong `< 1 ms` Rust (và Python fallback), làm mới `turn-meta`; `PreInvocation` giữ nguyên `signal`; `Stop` ủy quyền đúng khi có log |
| Thành phần chạm | Chỉ `UserPromptSubmit`/`PreInvocation` ghi `signal`; `prompt_context.py:485,671` gán đè `prompt`; `stop_streak.rs` đếm nhầm đường dẫn ngoài repo | `post_tool_use.rs`, `search_observe.py`, `dispatch.py`, `prompt_context.py`, `edit_gate.py`, `stop_gate.py` và `stop_streak.rs` đồng bộ quy tắc UI và miễn đường dẫn `../` |
| Điểm nghẽn giải quyết | Chặn `[TDQ:APPROVE]`/`[TDQ:GIT]` trên bấm UI, duyệt nối tiếp, nút có chữ phủ định, tin nhắn `user_message` và vòng lặp Stop ngoài repo | Duyệt bằng cả giao diện UI và ô chat thông suốt trên Antigravity và Claude Code, kết thúc lượt sạch sau `tdq_finish.py`, khóa chặt `call_mcp_tool` và subagent |

## 3. Cách tiếp cận & lý do

- **Chọn:** Phương án A — Cầu nối `PostToolUse` chuẩn hóa song hành trên Rust `tdq-dispatch` và Python fallback, đồng bộ vá `prompt_context.py`, bảo toàn tín hiệu `EV-007` và sửa bẫy `stop_streak.rs` / `edit_gate.py` (`EV-008`).
- **Vì:** Sự kiện `PostToolUse` được host kích hoạt ngay khi công cụ native kết thúc với đầy đủ `tool_input.questions`, `response`/`tool_response`, cờ `is_mcp_wrapper` và danh tính `agent_id` — không phụ thuộc độ trễ ghi `transcript.jsonl`, hỗ trợ tức thời duyệt nối tiếp nhiều cổng trong cùng lượt và chống được LLM tự thêm cờ lệnh; đồng thời xử lý gọn `EV-008` nằm chung vòng đời `ask_question` không mở lượt chat mới.
- **Đã loại:**
  - Phương án B (`--via-ui` hoặc quét ngược `transcript.jsonl` trong `bash_gate.py`) — vì LLM có thể tự gắn cờ `--via-ui` để vượt cổng, còn quét transcript dễ đọc nhầm câu trả lời của vòng trước khi file ghi chậm.
  - Phương án C (cấm dùng hộp thoại UI ở cổng duyệt) — vì đánh mất trải nghiệm hộp thoại tương tác mà người dùng mong muốn dùng song song với ô chat.

## 3b. Năng lực & công cụ

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| tdq-intake | plugin:tdq-workflow-agy | NỀN | Khung mở yêu cầu, khảo sát & phỏng vấn |
| tdq-conventions | plugin:tdq-workflow-agy | NỀN | Khung quy ước chung & git |
| tdq-spec | plugin:tdq-workflow-agy | NỀN | Khung viết đặc tả & dựng Archify BA |
| tdq-plan | plugin:tdq-workflow-agy | NỀN | Khung tách task TDD & contract |
| tdq-build | plugin:tdq-workflow-agy | NỀN | Khung thực thi Red → Green & QC |
| tdq-setup | plugin:tdq-workflow-agy | NỀN | Khung kiểm tra LSP & công cụ tìm kiếm |
| tdq-status | plugin:tdq-workflow-agy | NỀN | Khung báo cáo trạng thái |
| tdq-check-status | plugin:tdq-workflow-agy | NỀN | Khung khôi phục trạng thái trên đĩa |
| tdq-checkportable | plugin:tdq-workflow-agy | NỀN | Khung kiểm tra gói portable |
| tdq-lean | plugin:tdq-workflow-agy | NỀN | Khung rà soát tinh gọn mã sau khi sửa |
| Đã xét 59 skill khác | user/plugin/built-in | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi

- **Từng bước giải thuật (Step-by-step Execution Logic):**
  1. **Bước 1 — Bốn chốt kiểm nguồn (`PostToolUse` Guard):** Khi nhận sự kiện `PostToolUse`, kiểm tra: (a) `!norm.is_mcp_wrapper` và `norm.server_name.is_none()`; (b) tool gốc đúng theo host (`ask_question` hoặc `ask_user_question` trên Antigravity, `AskUserQuestion` trên Claude Code); (c) phiên không phải subagent (`!is_subagent` theo `agent_id`, `agent_type` và `sessions.jsonl`); (d) câu hỏi không rỗng trong `tool_input.questions` và câu trả lời không rỗng trong `response`/`tool_response`. Trượt bất kỳ điều kiện nào → kết thúc không ghi tín hiệu.
  2. **Bước 2 — Ghép cặp Câu hỏi–Tùy chọn–Trả lời & Tách chú thích:** Phân tích `response` Antigravity (các dòng `"A1: ..."`, `"A2: ..."`, bóc tiền tố `A<n>:\s*(?:\(Recommended\)\s*)?`) hoặc `tool_response.answers` Claude Code. Ghép mỗi câu trả lời $a_i$ với câu hỏi $q_i$ và danh sách `options` tương ứng. Nếu $a_i$ khớp đúng một `option` hợp lệ trong $q_i$, đánh dấu `from_declared_option = true` và trích **nhãn chính** trước dấu ` — ` / ` - ` để phân loại; nếu là câu tự do (`Other`), đặt `from_declared_option = false` và giữ nguyên toàn văn cho bộ lọc phủ định (`QUESTION`, `_GIT_GRANT_NEG_RE`).
  3. **Bước 3 — Xác định cổng và cấp quyền (`state.json` & `turn-meta`):** Đọc `pending = cong_dang_cho(state)` tại thời điểm đóng hộp thoại.
     - Nếu `pending` là `quick`, `spec`, `plan`, hoặc `mode` (kèm xử lý cặp 2 câu hỏi `quick` + `muc_qc` khi hộp thoại đầu chỉ có 1 hoặc 2 câu): kiểm tra câu trả lời chính bằng logic tương đương `looks_like_approval` (hỗ trợ tiêu đề nút `Chế độ nhanh (express)`, `full`, `Duyệt ...`). Nếu khớp → đảm bảo `turns-<sid>.jsonl` có `turn_start`, ghi `signal(event="approve_pending", target=pending, matched=true, via="ui", mode_conflict=...)`, và gọi `write_turn_meta` làm mới `mtime`.
     - Nếu bất kỳ câu hỏi nào đề cập xác nhận thao tác git (`git push`, `reset --hard`, `clean -f`) và câu trả lời khớp lựa chọn đồng ý (bỏ qua phần mô tả trong ngoặc kiểu `(không force-push)` chỉ khi `from_declared_option == true` và phần nhãn chính khẳng định push/reset/clean), cập nhật `meta.git_grants` (bật `turn_closed = false`), ghi `write_turn_meta` và ghi `signal(event="git_grant")`.
  4. **Bước 4 — Sửa lỗi đọc `prompt` & Bảo toàn tín hiệu giữa lượt (`EV-006`, `EV-007`):** Trong `hooks/scripts/prompt_context.py` (dòng `485`) và `tools/patches/agy_hooks.py` (sinh dòng `671`), xóa dòng gán đè `prompt = payload.get("prompt") or ""` để giữ nguyên văn bản đã lấy từ `user_message`/`lastUserInput`/`transcriptPath`. Khi `agy_mode and not is_new_turn`, không đánh giá lại `looks_like_approval` trên prompt cũ để ghi đè `signal(matched=false)`; nếu `turns-<sid>.jsonl` đã có `signal(matched=true, target=pending)`, phát thẳng lệnh `[TDQ:APPROVE] ... run NOW` và làm mới `phase_anchor` / `turn-meta`.
  5. **Bước 5 — Miễn đường dẫn ngoài repo & Ngăn lặp `[TDQ:LOG]` (`EV-008`):** Tại `edit_gate.py:202` chỉ ghi `observe: edit` khi `trong_project` đúng (`within(abs_target, os.path.realpath(cwd))`); tại `stop_gate.py:301-304` và `stop_streak.rs:is_exempt_edit_path`, bỏ qua đường dẫn bắt đầu bằng `../` hoặc đường dẫn tuyệt đối ngoài workspace; tại `stop_streak.rs:207`, khi thấy `workspace_root.join(&log_rel).is_file()` và `payload.stop_hook_active` hoặc `has_turn_start` hoặc `turns-<sid>.jsonl` không có chỉnh sửa nội bộ repo chưa ghi log (hoặc `tdq_finish.py` vừa cập nhật `workinglog` sau mốc sửa cuối), ủy quyền cho `stop_gate.py` hoặc cho phép kết thúc lượt mà không lặp vô hạn.
- **Chữ ký hợp đồng (`Contract Signatures`):**
  - Rust (`hooks/rust/tdq-dispatch/src/events/post_tool_use.rs`, `stop_streak.rs`):
    - `pub fn evaluate_ui_tool_approval(payload: &HookPayload, norm: &NormalizedToolCall, host: HostKind, workspace_root: &Path) -> UiApprovalOutcome`
    - `pub fn extract_ui_answer_pairs(payload: &HookPayload, norm: &NormalizedToolCall) -> Vec<UiAnswerPair>`
    - `pub fn strip_matched_ui_explanation(answer_text: &str, declared_options: &[String]) -> (String, bool)`
    - `fn is_exempt_edit_path(raw: &str) -> bool`
  - Python (`hooks/scripts/prompt_context.py`, `search_observe.py`, `stop_gate.py`, hoặc helper dùng chung trong `hooks/scripts/`):
    - `def extract_ui_answer_pairs(payload: dict) -> list[dict]`
    - `def evaluate_ui_tool_approval(payload: dict, cwd: str, is_agy_host: bool) -> dict`
    - `def strip_matched_ui_explanation(answer_text: str, declared_options: list[str]) -> tuple[str, bool]`
- **Độ phức tạp tính toán:**
  - Thời gian: $O(Q \cdot M + L)$ với $Q \le 4$ câu hỏi trong một hộp thoại, $M \le 8$ tùy chọn mỗi câu, và $L$ là độ dài nhỏ hơn `4 KB` của chuỗi câu trả lời + dòng cuối `turns-<sid>.jsonl`.
  - Không gian: $O(Q + M + L)$ cho mảng cặp câu hỏi–đáp án trong bộ nhớ stack/heap đơn lượt.
- **Các ca góc hiểm (Edge Cases & Defensive Handling):**
  - *Giả mạo công cụ MCP trùng tên:* `call_mcp_tool` trỏ server ngoài có `ToolName="ask_question"` bị loại ngay ở Bước 1 nhờ kiểm `!norm.is_mcp_wrapper`.
  - *Subagent tự duyệt hoặc tự cấp quyền git:* Mọi lời gọi có `agent_id` / `agent_type` hoặc nằm trong `sessions.jsonl` bị chặn ghi `signal` và `git_grants`.
  - *Người dùng gõ tự do vào mục `Other`:* Khi chuỗi trả về không khớp `options` khai báo (`from_declared_option == false`), giữ nguyên toàn bộ từ khóa phủ định (`không`, `chưa`, `xác nhận`, `?`) để từ chối kích hoạt duyệt.
  - *Duyệt nối tiếp hai cổng trong một lượt (`spec` → `plan` → `mode`) & `PreInvocation` giữa lượt (`EV-007`):* Cổng sau đọc trực tiếp `cong_dang_cho(state)` mới nhất tại thời điểm `PostToolUse`, ghi `signal` mới cho đúng cổng kế tiếp, cập nhật `mtime` của `turn-meta-<sid>.json`, và `PreInvocation` không được phép ghi đè `matched=false` khi `not is_new_turn`.
  - *Tệp tạm ngoài thư mục gốc & lượt đóng mở bằng `ask_question` (`EV-008`):* Ghi tệp ở `<appDataDir>/brain/.../scratch/` tạo `rel_target` dạng `../...`; cả `edit_gate.py`, `stop_gate.py` và `stop_streak.rs` đều miễn đường dẫn ngoài repo, đồng thời `stop_streak.rs` không kẹt `[TDQ:LOG]` khi `tdq_finish.py` đã ghi `workinglog` qua Python mà thiếu `turn_start`.

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ trực quan:** Cơ chế cũ giống tòa nhà chỉ có quầy phát "phiếu vào cửa" ở cổng chính (ô chat), còn cửa thang máy bên hông (hộp thoại UI) lại không có bảo vệ ghi phiếu, nên người đi thang máy vừa lên tầng trên đã bị nhân viên an ninh chặn lại vì không thấy phiếu. Ngoài ra lính gác cổng ra thấy khách cầm hóa đơn quán bên đường (`scratch/`) lại đòi phải ghi sổ ở sảnh chính mới cho về. Phương án A đặt máy quét thẻ chính hãng ngay cửa thang máy UI, dặn quầy chính không xé nhầm phiếu đang còn hạn và chỉ kiểm sổ đối với việc sửa trong nội bộ tòa nhà.
- **Thuật ngữ dự án:**
  - `signal` (`turns-<sid>.jsonl`): Dòng sự kiện đơn lượt ghi nhận người dùng vừa xác nhận đồng ý một cổng duyệt hoặc thao tác git.
  - `turn-meta-<sid>.json`: Thẻ trạng thái lượt chứa dấu hiệu nhận diện lượt chat mới (`last_user_sig`, `turn_closed`) và danh sách `git_grants`.
  - `cong_dang_cho(state)`: Hàm xác định cổng đang chờ duyệt kế tiếp (`quick`, `spec`, `plan` hoặc `mode`) theo trạng thái hiện tại trong `state.json`.
  - `is_mcp_wrapper`: Cờ phân biệt công cụ gốc của IDE với công cụ đi vòng qua cầu `call_mcp_tool` của server MCP ngoài.

## 4. Yêu cầu bắt buộc

- Log service bật mặc định ở mọi đoạn mã xử lý mới (đóng dấu thời gian ISO, in ra stderr khi cấp `signal`, `git_grants`, bảo toàn `EV-007`, miễn đường dẫn `EV-008`, hoặc từ chối nguồn không tin cậy; tắt bằng `TDQ_LOG=0`).
- Không dùng placeholder, không `TODO` stub; mọi hàm Rust và Python mới viết đủ logic thực.
- Mỗi thành phần đều có unit test tự động chạy bằng một lệnh (`cargo test` và `pytest`), khóa chặt cặp test Red → Green cho `EV-001`..`EV-008`.
- Tuân thủ quy tắc sạch code: hàm ngắn `<= 50` dòng, không lặp logic phân tích chuỗi UI giữa các nơi gọi, chia sẻ chuẩn chung cho cả nhánh Rust và Python.

## 5. Ràng buộc & rủi ro

- **Ràng buộc kiến trúc phải giữ (nguyên văn từ `docs/kien-truc.md`):**
  - `hooks/` được gọi `scripts/`; `scripts/` **không** được import `hooks/` — chạm ở `hooks/scripts/` và chia sẻ tiện ích dùng chung.
  - Chỉ `scripts/tdq_state.py` được ghi `docs/tdq/state.json`; mọi nơi khác chỉ đọc qua CLI — chạm ở `post_tool_use.rs` và `search_observe.py` (chỉ đọc `state.json`, chỉ ghi file runtime trong `docs/tdq/.tdq-runtime/`).
  - File code MỚI bắt buộc nằm trong `scripts/` hoặc `hooks/` — chạm nếu tách helper chung ở `hooks/scripts/`.
  - `tests/` gọi được vào mọi tầng; không tầng nào được import `tests/` — chạm ở test mới.
- **Ràng buộc đóng gói trên Windows (`tools/build_agy_plugin.py`):**
  - Hàm `_resolve_binary_source` kiểm `bin/tdq-dispatch.exe` trước `target/release/tdq-dispatch.exe`, nên sau khi biên dịch Cargo bắt buộc chép nhị phân mới sang `bin/tdq-dispatch.exe` và chạy `build_agy_plugin.py --allow-host-only-skew` (do trên Windows không có `cargo zigbuild` cho 2 nhị phân Linux/macOS).

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Chú thích UI chứa từ phủ định làm mở nhầm cổng khi user tự gõ | Mở lỗ hổng bảo mật nếu user chọn `Other` rồi gõ `"không duyệt spec"` | Chỉ bỏ phần mô tả sau ` — ` khi câu trả lời khớp chính xác phần tử trong `tool_input.questions[i].options`; câu trả lời `Other` giữ nguyên toàn bộ bộ lọc phủ định |
| Bản Python fallback và Rust lệch hành vi xử lý UI | Chạy `TDQ_HOOK_ENGINE=python` hoặc OS thiếu nhị phân mới bị kẹt lại | Viết bộ test parity chạy cùng bộ fixture JSON trên cả nhị phân Rust `tdq-dispatch.exe` lẫn Python `dispatch.py` / `search_observe.py` |
| Quên chép `target/release/tdq-dispatch.exe` sang `bin/` trước khi đóng gói AGY | Plugin cài ra máy vẫn chạy nhị phân `v0.109.0` cũ chưa có cầu nối UI | Đưa bước copy sang `bin/` + kiểm hash và chạy tích hợp nhị phân cài ở `~/.gemini/config/plugins/tdq-workflow-agy/bin/` vào DoD |
| Bổ sung logic vào `prompt_context.py` làm gãy regex vá của `tools/patches/agy_hooks.py` | Quá trình `build_agy_plugin.py` báo lỗi không tìm thấy chuỗi mẫu khi vá | Thiết kế `agy_hooks.py` cập nhật song song với `hooks/scripts/prompt_context.py` và kiểm chứng bằng lệnh build đầy đủ |
| Miễn đường dẫn `../` làm lọt sửa tệp trong repo qua symlink hoặc path traversal | Có thể bỏ sót `[TDQ:LOG]` với tệp thật trong repo | Đối chiếu `within(abs_target, realpath(cwd))` ở Python `edit_gate.py` trước khi ghi `observe: edit`, chỉ miễn `../` sau khi chuẩn hóa ở `stop_streak.rs` |

## 6. QC & Definition of Done

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Đăng ký sự kiện `PostToolUse` ở 2 host | `hooks/hooks.json` khớp `AskUserQuestion` và bản manifest Antigravity khớp `ask_question\|ask_user_question` | `0/2` cấu hình đăng ký công cụ hỏi UI (kiểm tra `2026-11-29`) | Sửa trực tiếp matcher ở `hooks/hooks.json` và `tools/patches/agy_manifests.py`, ghi nhận `lech add` nếu đổi tên matcher |
| Q2 | `PostToolUse` mở cổng `[TDQ:APPROVE]` khi bấm UI (`EV-001`, `EV-002`) | Mô phỏng `ask_question` (AGY) và `AskUserQuestion` (Claude) ghi `signal(matched=true, via="ui")` để `bash_gate` cho phép `tdq_state.py approve` qua trên cả Rust và Python (`100%` đạt qua `4` cổng `quick`, `spec`, `plan`, `mode`) | `0/4` cổng qua trên bản `v0.109.0` (`EV-001`, `EV-002` đều bị chặn) | Sửa nhánh phân tích JSON `response`/`tool_response` còn sót rồi chạy lại parity test + `lech add` |
| Q3 | Duyệt nối tiếp nhiều cổng cùng lượt & bảo toàn qua `PreInvocation` (`EV-003`, `EV-007`) | Sau `approve spec`, bấm UI duyệt `plan` rồi chọn `mode` qua hộp thoại không bị `PreInvocation` ghi đè `matched=false` và qua trọn chuỗi `spec -> plan -> mode` (`3/3` bước nối tiếp đạt) | `0/3` bước chuỗi nối tiếp tự thông khi thiếu lượt chat mới (`EV-003`) | Bảo toàn dòng `signal(matched=true)` mới nhất khi `not is_new_turn` và nâng cấp đồng bộ `write_turn_meta` + `lech add` |
| Q4 | Nhận diện chuẩn định dạng `"A1: (Recommended) ..."` và đầu vào `user_message` (`EV-004`, `EV-006`) | Chuỗi lựa chọn UI có mô tả chứa `xác nhận`, `express`, `(không force-push)` đều khớp đúng tùy chọn khai báo, và tin nhắn nằm ở `user_message` / `lastUserInput` / `transcriptPath` không bị xóa rỗng (`100%` đạt trên bộ mẫu kiểm thử) | `3/5` chuỗi `"A1: ..."` và `1/1` chuỗi `user_message` bị đánh rớt ở `repro_rca.py` | Điều chỉnh parser nhãn `A1:` hoặc bảng tách chú thích cho nhãn mới phát hiện và ghi `lech add` |
| Q5 | Cổng `[TDQ:GIT]` qua hộp thoại UI (`EV-005`) | Xác nhận `git push` hợp lệ (kể cả khi tùy chọn có mô tả `"(không force-push)"`) cấp `"push"` vào `git_grants`, giúp Rust `PreToolUse` cho phép chạy `git push`, đồng thời từ chối mọi lựa chọn hủy hoặc `--force` | `0/1` trường hợp UI `git push` được cấp `git_grants` ở `repro_rca.py` (`EV-005`) | Điều chỉnh bộ đối chiếu tiêu đề câu hỏi git và danh sách `options` rồi kiểm chứng lại + `lech add` |
| Q6 | `4` chốt an toàn chống giả mạo (`Security Invariants`) | Từ chối `100%` ca giả mạo: công cụ qua `call_mcp_tool`, công cụ gọi từ subagent, câu tự do `Other` chứa từ phủ định (`"không duyệt"`), và câu hỏi khác cổng hiện hành | Hiện chưa có `4` chốt bảo vệ tại tầng `PostToolUse` (`0/4` chốt được gài) | Siết điều kiện chặn cứng fail-closed tại đầu `evaluate_ui_tool_approval` và thêm ca test kiểm chứng + `lech add` |
| Q7 | Đóng gói và đồng bộ plugin Antigravity ra máy cục bộ | Đóng gói bản plugin kèm nhị phân `tdq-dispatch.exe` mới thoát `0` và bản cài tại `~/.gemini/config/plugins/tdq-workflow-agy` khớp hash với repo; toàn bộ unit test Rust và Python đều xanh | Nhị phân `v0.109.0` đang chạy ở repo và máy đều chưa chứa cầu nối UI | Kiểm tra đường dẫn `bin/` trước khi build, chạy lại `install_agy_plugin.py --sync-local-mcp` và ghi `lech add` |
| Q8 | Hiệu năng xử lý `PostToolUse` khi gọi nhị phân Rust | Độ trễ trung vị gọi `tdq-dispatch.exe --event PostToolUse --host agy` qua tiến trình con trên Windows không vượt ngưỡng `50 ms` | `median 8.2 ms, max 9.77 ms` trên `bin/tdq-dispatch.exe` hiện tại (đo `5` lần ngày `2026-11-29`, còn biên độ `41.8 ms`) | Tránh gọi subprocess/lock dư thừa trong `post_tool_use.rs`, tối giản thao tác đĩa và ghi `lech add` khi vượt `50 ms` |
| Q9 | Vòng lặp Stop `[TDQ:LOG]` với tệp ngoài repo và `tdq_finish.py` khi thiếu `turn_start` (`EV-008`) | Sửa tệp ngoài thư mục gốc hoặc chạy `tdq_finish.py` ghi `workinglog` khi thiếu `turn_start` đều cho phép `Stop` kết thúc sạch (`100%` không lặp `[TDQ:LOG]`) | `0/1` lượt chứa chỉnh sửa thư mục scratch thoát được `Stop` trên bản `v0.109.0` (chặn lặp `2` lần ở phiên `2026-11-29`) | Kiểm tra trực tiếp `mtime` `workinglog` trên đĩa trong `stop_streak.rs` trước khi chặn và ghi nhận `lech add` |

- **Definition of Done (`muc_qc = full`):**
  1. Đủ `9` nhóm kiểm (`Q1`–`Q9`) đều đạt điều kiện PASS.
  2. Toàn bộ unit test Rust (`cargo test`) và trọn bộ kiểm thử Python (không chỉ lọc vùng chạm, theo yêu cầu QC mức `full`) chạy xanh sau lần sửa mã nguồn cuối cùng.
  3. Quy tắc mã sạch (`TDQ:GON`), `i18n_check.py`, `tdq-security-reviewer` và kiểm tra tính đồng nhất gói Antigravity + bản cài `~/.gemini/config/plugins/tdq-workflow-agy` đều đạt; không có dòng `TODO`/placeholder hay biến chứng giả.
  4. Xuất cặp báo cáo hoàn tất Markdown và Archify HTML kèm nhật ký phiên `docs/workinglog/YYYY-MM-DD.md` trước khi chốt merge về `dev`.

## 7. Câu hỏi còn mở

Không có câu hỏi còn mở.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-29-0105-sua-hook-duyet-ui-preview.manifest.json -->
<!-- manifest_digest: 5b78fb33004031096654f09caac3b16f7c13898d9e35e6e4474439e6c2390a57 -->
<!-- tdq-archify-binding:end -->