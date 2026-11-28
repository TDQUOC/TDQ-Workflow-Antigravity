# SPEC — Ưu tiên mở interface question UI của Antigravity và agent thay vì chat

Ngày: 2026-11-28 · Bản: 1.0 · Brief: ../brief/2026-11-28-1537-uu-tien-interface-question-ui.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Chế độ: full · Loại: build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Trước đây TDQ Workflow chặn cứng khung câu hỏi trên Antigravity và Claude Code, buộc người dùng gõ tay từng mã lựa chọn trong chat. Bản nâng cấp này gỡ chặn cứng ở cả hook Rust lẫn Python và đảo luật toàn hệ thống sang ưu tiên giao diện câu hỏi native cho mọi câu hỏi và cổng duyệt. Cổng tài liệu dài sẽ in tóm tắt kèm đường dẫn trước khi mở khung, còn công cụ dòng lệnh tự dùng lại chat đánh số. Sau khi đồng bộ cục bộ, người dùng bấm chọn trực tiếp mà vẫn giữ cảnh báo mềm khi hỏi giữa lúc đang lập trình.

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
- **Mục tiêu:** Chuyển đổi toàn bộ cơ chế hỏi đáp và cổng duyệt trong TDQ Workflow từ "cấm tuyệt đối popup UI (`ZERO-POPUP`)" sang **ưu tiên mở giao diện câu hỏi native** (`ask_question` trên Antigravity, `AskUserQuestion` trên Claude Code và các agent host hỗ trợ), tự động dự phòng qua chat đánh số ở host dòng lệnh không có UI, đồng thời thống nhất cảnh báo mềm `[TDQ:ASK]` (không chặn) ở cả Rust và Python khi hỏi giữa phase `implement`/`qc` mà chưa khai báo `pause --loai`.
- **Trong phạm vi:**
  - Gỡ bỏ hoàn toàn nhánh chặn cứng `ZERO-POPUP` trong hook Rust (`hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `protocol.rs`) và hook Python (`hooks/scripts/ask_gate.py`, `tools/patches/agy_hooks.py`).
  - Thống nhất nhắc mềm `[TDQ:ASK]` (không bao giờ trả `deny`; trên Claude giữ nguyên `decide=False` không gắn `permissionDecision`, trên Antigravity xếp hàng `queue_remind_once` trả qua `PostInvocation`) khi gọi công cụ hỏi trong phase `implement` hoặc `qc` lúc `implement_pause` trống.
  - Cập nhật bảng mã hướng dẫn (`tools/patches/gate_guidance.json`, `tools/patches/gate_guidance.py`, `hooks/scripts/_common.py`, `tools/patches/agy_hooks.py`): chuyển `ZERO-POPUP` vào `lean_removed_codes`, đưa `ASK` vào `guidance_codes` (giữ đúng hợp đồng 23 mã `all_agy_codes`).
  - Đảo luật trong các skill TDQ (`skills/tdq-conventions/`, `tdq-intake`, `tdq-spec`, `tdq-plan`, `tdq-build`), cập nhật `docs/tdq/token-budget.json`, mẫu khối ghim toàn cục (`scripts/tdq_setup.py`, `docs/claude-md-mau.md`) và manifest Antigravity (`tools/patches/agy_manifests.py`).
  - Cập nhật 9 bộ test khóa hành vi mới và parity Rust/Python trên cả 2 host AGY và Claude.
  - Biên dịch và kiểm thử `cargo test --locked` cho `tdq-dispatch` trên 3 hệ điều hành thật (Windows x64 tại chỗ, Linux `x86_64-unknown-linux-musl` qua SSH `ubuntu-100-95`, macOS `aarch64-apple-darwin` qua SSH `mbair`), đóng gói lại `plugins/tdq-workflow-agy/`.
  - Sau khi kiểm thử xanh, đồng bộ khối `<!-- TDQ:TOOLS -->` trong `C:\Users\admin\.gemini\GEMINI.md`, `C:\Users\admin\.claude\CLAUDE.md` và cài lại plugin cục bộ `C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy\` (kèm sao lưu trước khi ghi) theo xác nhận `3a` của người dùng.
- **NGOÀI phạm vi:**
  - Không thay đổi giao diện hay mã nguồn ứng dụng Antigravity IDE / Claude Code harness.
  - Không biên dịch `darwin-x64` tại chỗ (không có máy Intel Mac; giao GitHub Actions CI qua `--allow-host-only-skew`).
  - Không sửa `skills/tdq-conventions/references/soul.md` hay thay đổi hợp đồng 4 loại `pause --loai` (`mat-truy-cap`, `pha-huy`, `dau-vao-user`, `tran-qc`).
  - Không tự động `git push` hoặc xuất bản nhánh `main` ngoài lệnh người dùng yêu cầu.

## 1b. Lộ trình
Chép từ brief mục `### Lộ trình`. User duyệt spec là duyệt luôn lộ trình này.

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Toàn bộ thay đổi nằm nội bộ trong mã nguồn, hook Rust/Python và bộ skill của repo TDQ-Workflow, đã xác minh trực tiếp qua LSP, Grep và Graphify |
| Interview | CÓ | Đã hoàn tất 1 vòng chốt đủ 6 quyết định (phạm vi UI, chính sách hook `[TDQ:ASK]`, đồng bộ cấu hình cục bộ, build 3 OS, mức QC `full`) |
| Spec + Archify BA preview | CÓ | Lane `full` bắt buộc có đặc tả kỹ thuật kèm sơ đồ HTML Trước/Sau để duyệt trước khi lập kế hoạch |
| Plan + chọn chế độ chạy | CÓ | Chia đợt rõ ràng theo 5 module độc lập, gắn lệnh kiểm chứng từng task, chờ user duyệt plan và chọn mode |
| Implement (Red → Green) | CÓ | Sửa mã Rust/Python/Skills/Rules, viết test đỏ trước, biên dịch 3 OS, đóng gói plugin AGY và đồng bộ máy cục bộ sau khi test xanh |
| QC độc lập (agent) | CÓ | User chốt `muc_qc = full`: chạy trọn bộ `cargo test --locked`, parity Rust/Python, `tdq_test.py tron-bo`, `smoke-e2e --changed`, `tdq_meta_gate.py` |
| Report (MD + Archify HTML) | CÓ | Xuất báo cáo đủ 4 phần Trước → Sau → Đã test gì → Kết quả test kèm HTML trực quan, rồi hỏi commit/merge |

## 2. Đầu ra cụ thể
| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Hook Rust `tdq-dispatch` gỡ chặn `ZERO-POPUP`, nhắc mềm `[TDQ:ASK]` đúng chuẩn 2 host + binary 3 OS | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `hooks/rust/tdq-dispatch/src/protocol.rs`, `bin/tdq-dispatch.exe`, `bin/tdq-dispatch-linux-x86_64`, `bin/tdq-dispatch-darwin-arm64` | `PreToolUse` với `ask_question`/`AskUserQuestion` trả `allow` im lặng ở `analyze`/`spec`/`plan`/`report`/`idle` hoặc khi có `implement_pause`; nhắc mềm `[TDQ:ASK]` (không `deny`, Claude không gắn `permissionDecision`) ở `implement`/`qc`; `cargo test --locked` xanh trên 3 OS |
| 2 | Hook Python, bảng mã 23 gate guidance và gói plugin Antigravity đồng bộ | `hooks/scripts/ask_gate.py`, `hooks/scripts/_common.py`, `tools/patches/agy_hooks.py`, `tools/patches/gate_guidance.json`, `tools/patches/gate_guidance.py`, `tools/patches/agy_manifests.py`, `plugins/tdq-workflow-agy/` | Python và Rust đồng nhất 100% đầu ra; `all_agy_codes` giữ đúng 23 mã (`hard_deny_codes` 8 mã bỏ `ZERO-POPUP`, `guidance_codes_list` 14 mã gồm `ASK`, `lean_removed_codes` 7 mã gồm `ZERO-POPUP`); gói AGY dựng lại sạch và vượt `tdq_meta_gate.py` |
| 3 | Luật ưu tiên giao diện câu hỏi native + dự phòng chat ở tầng skill | `skills/tdq-conventions/{SKILL.md,references/user-facing-block.md,references/approval.md,references/reminder-codes.md}`, `skills/tdq-intake/references/interview.md`, `skills/tdq-spec/SKILL.md`, `skills/tdq-plan/SKILL.md`, `skills/tdq-build/SKILL.md`, `docs/tdq/token-budget.json` | 0 dòng còn cấm popup UI; nêu rõ thứ tự ưu tiên native UI → in tóm tắt kèm link trước cổng tài liệu → fallback chat đánh số ở CLI host; vượt `i18n_check.py` và `token_budget.py` dưới trần 3.500 token |
| 4 | Khối ghim luật toàn cục cập nhật + đồng bộ cấu hình cục bộ trên máy | `scripts/tdq_setup.py`, `docs/claude-md-mau.md` và đồng bộ sau build vào `~/.gemini/GEMINI.md`, `~/.claude/CLAUDE.md`, `~/.gemini/config/plugins/tdq-workflow-agy/` | `KHOI_HUONG_DAN` (Claude) và `KHOI_HUONG_DAN_AGY` (AGY) tách bạch tên tool từng host; `docs/claude-md-mau.md` <= 12.500 byte; 3 tệp cục bộ cập nhật sạch, có bản sao lưu và không còn cụm cấm popup |
| 5 | Bộ kiểm thử tự động khóa hành vi mới và parity 2 host | 9 bộ kiểm thử hành vi cổng hỏi, bảng mã guidance, đồng bộ khối ghim và parity Rust/Python trong thư mục kiểm thử của repo | Trọn bộ test Python, Rust và smoke-e2e xanh hoàn toàn, khóa cứng cả hành vi cho phép mở UI lẫn cảnh báo mềm `[TDQ:ASK]` |

## 2b. Ranh giới module
Xác định từ khảo sát 3 chiều: Rust LSP (`find_references` trên `handle_pre_tool_use_for_host`, 6 tham chiếu), Graphify (`ask_gate.py` community 11 — 52 nodes, `_patch_ask_gate`) và Grep toàn repo. Không có hai module nào khai chung đường dẫn:

| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào |
|---|---|---|---|
| M1 — Lõi Hook Rust & Binary 3 OS | `hooks/rust/tdq-dispatch/src/`, `bin/` | M2 (`tools/patches/gate_guidance.json` nhúng lúc biên dịch) | 1 |
| M2 — Hook Python, Bảng Mã & Gói AGY | `hooks/scripts/`, `tools/patches/`, `plugins/tdq-workflow-agy/` | M1 (binary nhúng vào plugin), M3 (skill nguồn), M4 (manifest/setup) | 2 |
| M3 — Tầng Luật Skill & Ngân Sách Token | `skills/`, `docs/tdq/token-budget.json` | không | 3 |
| M4 — Khối Ghim Toàn Cục & Đồng Bộ Cục Bộ | `scripts/tdq_setup.py`, `docs/claude-md-mau.md` | M2 (cài gói plugin AGY đã build) | 4 |
| M5 — Bộ Kiểm Thử Hành Vi & Parity | `tests/` | M1, M2, M3, M4 | 5 |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

Trực quan luồng gọi công cụ hỏi đáp sau nâng cấp (Mermaid dự phòng bên cạnh bản HTML Archify đã gắn kết):

```mermaid
sequenceDiagram
    autonumber
    actor User as Người dùng
    participant Agent as Agent (AGY / Claude / CLI)
    participant Hook as PreToolUse (Rust / Python)
    participant HostUI as Giao diện hỏi Native

    alt Host hỗ trợ native UI (AGY / Claude)
        Note over Agent: Cổng có tài liệu dài (brief/spec/plan/report) -> in tóm tắt + link trước
        Agent->>Hook: PreToolUse(ask_question | AskUserQuestion)
        alt Phase ngoài implement/qc HOẶC đã khai pause --loai
            Hook-->>Agent: allow (im lặng)
        else Phase implement/qc và chưa khai pause
            Hook-->>Agent: allow + nhắc mềm [TDQ:ASK] (không deny, không chặn)
        end
        Agent->>HostUI: Mở khung câu hỏi chọn phương án
        HostUI->>User: Hiển thị lựa chọn bấm trực tiếp
        User-->>Agent: Trả về phương án đã chọn
    else Host CLI không có UI (Gemini CLI / Codex / Copilot / Aider)
        Agent->>User: In khối câu hỏi đánh số (1. - A (đề xuất): ... + ➤) trong chat
        User-->>Agent: Gõ mã lựa chọn (1a 2b) hoặc câu duyệt tự nhiên
    end
```

Bản HTML Trước/Sau trực quan (Archify BA preview): `docs/tdq/spec/2026-11-28-1537-uu-tien-interface-question-ui-preview.html` (kèm manifest xác thực băm `docs/tdq/spec/2026-11-28-1537-uu-tien-interface-question-ui-preview.manifest.json`).

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Luồng thực thi `PreToolUse` | Cả Rust (`pre_tool_use.rs`) lẫn Python (`ask_gate.py`, `_patch_ask_gate`) đều trả `deny` với mã `ZERO-POPUP` khi gọi `ask_question` / `AskUserQuestion` lúc có request mở | Luôn cho phép mở công cụ hỏi (`allow`); chỉ phát nhắc mềm `[TDQ:ASK]` (không chặn, Claude không gắn `permissionDecision`, AGY xếp hàng `PostInvocation`) khi gọi giữa `implement`/`qc` mà thiếu `implement_pause` |
| Bảng mã hướng dẫn (`gate_guidance.json`) | 9 mã `hard_deny` (chứa `ZERO-POPUP`), 13 mã `guidance`, 7 mã `lean_removed` (chứa `ASK`), tổng 23 mã `all_agy_codes` | 8 mã `hard_deny` (bỏ `ZERO-POPUP`), 14 mã `guidance` (thêm `ASK`), 7 mã `lean_removed` (chứa `ZERO-POPUP`), giữ đúng 23 mã `all_agy_codes` |
| Luật toàn cục & trải nghiệm hỏi đáp | 8 tệp `skills/`, `AGENTS.md`, `tdq_setup.py`, `docs/claude-md-mau.md` và `~/.gemini/GEMINI.md` / `~/.claude/CLAUDE.md` cấm popup, ép người dùng gõ tay `1a 2b 3c` | Ưu tiên mở giao diện câu hỏi native cho mọi câu hỏi và cổng duyệt; cổng tài liệu dài in tóm tắt + link trước khi mở UI; CLI host không có UI tự động fallback sang chat đánh số |

## 3. Cách tiếp cận & lý do
- **Chọn:**
  1. Gỡ hoàn toàn nhánh chặn cứng `ZERO-POPUP` ở cả Rust và Python; hoán đổi vị trí `ZERO-POPUP` ↔ `ASK` trong `gate_guidance.json` để bảo toàn hợp đồng 23 mã `all_agy_codes` và giữ trọn triết lý không chặn giữa chừng của `docs/kien-truc.md` (2026-10-03).
  2. Trên `HostKind::Claude`, bổ sung cờ `omit_permission_decision` (`HookDecision::inject_no_decide`) trong `protocol.rs` để lời nhắc mềm `[TDQ:ASK]` trả `hookSpecificOutput` chỉ gồm `hookEventName` và `additionalContext`, tuyệt đối không gửi `permissionDecision: "allow"` (tránh tự động nhấn qua hộp thoại `AskUserQuestion`).
  3. Trên `HostKind::Agy`, `PreToolUse` gọi `queue_remind_once(workspace_root, &sid, "ASK", ...)` rồi trả `HookDecision::allow()` để `ask_question` mở bình thường, còn lời nhắc `[TDQ:ASK]` được bơm gọn ở `PostInvocation`.
  4. Áp dụng nguyên tắc "Tóm tắt trước, UI hỏi sau" tại mọi cổng có tài liệu dài (brief, spec, plan, report) và quy định rõ fallback chat đánh số cho host không có tool UI, giữ tách bạch tên tool (`ask_question` cho AGY, `AskUserQuestion` cho Claude) nhằm không làm vỡ bài test cách ly host.
- **Vì:** Cách tiếp cận này đồng bộ 100% giữa Rust và Python, giữ nguyên hợp đồng 23 mã AGY tránh làm vỡ hạ tầng telemetry/meta-gate, tương thích với mọi host (IDE có popup lẫn CLI thuần) và phát huy hiệu lực ngay sau khi đồng bộ cấu hình cục bộ.
- **Đã loại:**
  - *Chỉ dùng UI cho interview, giữ chat cho cổng duyệt spec/plan:* bị loại vì trải nghiệm bị đứt gãy (người dùng phải chuyển qua lại giữa bấm chọn và gõ tay).
  - *Xóa hẳn nhắc mềm `[TDQ:ASK]`:* bị loại vì làm mất hàng rào nhắc agent không tự ý dừng giữa `implement`/`qc` hỏi vặt khi chưa khai báo `pause --loai`.
  - *Chỉ sửa trong repo mà không đồng bộ `~/.gemini/` và `~/.claude/`:* bị loại vì phiên kế tiếp trên máy vẫn nạp luật cấm popup cũ và binary cũ.

## 3b. Năng lực & công cụ
Chép từ brief mục `### Năng lực dùng được`.

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-intake`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-conventions`, `tdq-setup`, `tdq-status`, `tdq-check-status`, `tdq-lean`, `tdq-checkportable` | plugin:tdq-workflow / plugin:tdq-workflow-agy | NỀN | Luồng vận hành TDQ Workflow hiện hành và cũng là đối tượng cập nhật luật |
| `tdq-browser-research`, `tdq-browser-test` | plugin:tdq-workflow | KHÔNG | khác lĩnh vực |
| Đã xét 40+ skill khác (built-in & plugin ngoài) | built-in / plugin | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi

Luồng quyết định tại `PreToolUse` cho mọi lời gọi công cụ hỏi (`ask_question`, `ask_user_question`, `AskUserQuestion`) trên cả Rust và Python:

- **Từng bước giải thuật (Step-by-step Execution Logic):**
  1. **Bước 1 (Nhận diện công cụ hỏi):** Kiểm tra tên tool chuẩn hóa khớp một trong 3 tên `ask_question`, `ask_user_question`, `AskUserQuestion`. Nếu không khớp, chuyển tiếp sang các cổng `PreToolUse` tiếp theo.
  2. **Bước 2 (Đọc trạng thái nhẹ từ `InvocationContext`):** Đọc `state` từ `docs/tdq/state.json` (tối đa 1 lần đọc/phiên gọi, chỉ đọc). Tính `phase = effective_phase(state)` và kiểm tra `has_pause = state.implement_pause` khác rỗng (`None`/`null`/`{}`).
  3. **Bước 3 (Phân nhánh không chặn):**
     - Nếu `state` không tồn tại, hoặc `active_request` rỗng, hoặc `phase` không thuộc `{"implement", "qc"}`, hoặc `has_pause == true` → trả ngay `allow` im lặng (`{}` ở Claude Python / `{"decision":"allow"}` ở AGY, không phát nhắc).
     - Nếu `phase` thuộc `{"implement", "qc"}` và `has_pause == false`:
       - Nếu phiên hiện tại đã nhắc mã `ASK` trong lượt này (`already_reminded`) → trả `allow` im lặng để không đốt token lặp lại.
       - Nếu chưa nhắc:
         - Với `HostKind::Agy`: ghi hàng đợi `queue_remind_once(workspace_root, sid, "ASK", detail)` (xuất ở `PostInvocation`), trả `HookDecision::allow()`.
         - Với `HostKind::Claude`: đánh dấu đã nhắc trong lượt, trả `HookDecision::inject_no_decide(ask_context)` xuất JSON `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": "[TDQ:ASK] ..."}}` **không** có `permissionDecision`.
  4. **Bước 4 (Ghi log chuẩn có timestamp):** Khi `TDQ_LOG != 0`, ghi một dòng stderr/log chứa timestamp ISO-8601, tên sự kiện `ask_gate` / `PreToolUse`, `phase`, `host` và hành động (`allow_silent` | `remind_ask`); khi `TDQ_LOG=0`, im lặng hoàn toàn trên stderr.

- **Hợp đồng chữ ký cốt lõi (Contract Signatures):**
  - Rust (`hooks/rust/tdq-dispatch/src/protocol.rs`): `pub fn inject_no_decide(model_text: impl Into<String>) -> Self` (gắn `omit_permission_decision = true` để `to_claude_json` bỏ `permissionDecision` trên `PreToolUse`).
  - Rust (`hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`): `fn handle_ask_tool(ctx: &InvocationContext, host: HostKind, sid: &str) -> RouteOutcome`.
  - Python (`hooks/scripts/ask_gate.py`): `def can_nhac(state: dict, phase: str) -> bool` và `def xu_ly_ask(payload: dict, state: dict | None, host: str) -> dict | None`.

- **Độ phức tạp tính toán:**
  - Thời gian (Time Complexity): $O(1)$ — so khớp tên công cụ trên tập hằng 3 phần tử, đọc 1 đối tượng JSON `state.json` (từ bộ đệm `InvocationContext`) và kiểm tra 2 trường cố định `phase`, `implement_pause`.
  - Không gian (Space Complexity): $O(1)$ — không cấp phát cấu trúc tăng theo kích thước repo hay lịch sử hội thoại.

- **Các ca góc hiểm (Edge Cases & Defensive Handling):**
  - *Thiếu `docs/tdq/state.json` hoặc JSON lỗi:* Fail-open an toàn cho công cụ hỏi (trả `allow` im lặng, ghi log lỗi phân tích khi `TDQ_LOG=1`) để không làm treo hộp thoại giao tiếp với người dùng.
  - *Gọi nhiều lần `ask_question` / `AskUserQuestion` liên tiếp trong cùng một lượt `implement`:* Cơ chế chống lặp theo phiên (`already_reminded` / dấu lượt) đảm bảo `[TDQ:ASK]` chỉ nhắc đúng 1 lần mỗi lượt.
  - *`implement_pause` có giá trị rỗng `{}` hoặc `""`:* Xử lý phòng thủ coi như chưa khai pause (chỉ coi là đã pause khi đối tượng non-empty có khóa `loai`).
  - *Rò rỉ token đặc thù giữa hai host:* Tách rõ `KHOI_HUONG_DAN` (Claude dùng `AskUserQuestion`) và `KHOI_HUONG_DAN_AGY` (Antigravity dùng `ask_question`, không nhắc `AskUserQuestion`) để tránh lỗi test cách ly host và tránh agent gọi nhầm tên tool không tồn tại.
  - *Cổng tài liệu dài trên giao diện popup chật:* Quy định rõ agent phải in tóm tắt dễ hiểu kèm đường dẫn `Xem đầy đủ tại:` trong chat ngay trước khi gọi `ask_question` / `AskUserQuestion`, chỉ đặt câu hỏi ngắn và danh sách lựa chọn vào khung UI.

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ trực quan (Analogy):** Hãy tưởng tượng trước đây bảo vệ cổng tòa nhà (`ZERO-POPUP`) khóa chặt cửa thang máy (`ask_question`) và bắt mọi vị khách phải viết giấy gửi qua khe cửa (`chat 1a 2b 3c`). Sau khi nâng cấp, thang máy luôn mở cửa đón khách bấm tầng trực tiếp; nhân viên lễ tân (`TDQ:ASK`) chỉ nhắc nhẹ bằng lời nếu thấy thợ thi công tự ý bỏ dở việc ra bấm thang máy hỏi lặt vặt khi chưa báo tạm dừng (`pause --loai`), còn ở những tòa nhà cũ không có thang máy (CLI host) thì vẫn có cầu thang bộ đánh số sẵn sàng.
- **Thuật ngữ dự án (Glossary):**
  - `Native Question UI`: Công cụ giao diện câu hỏi tích hợp sẵn của host (`ask_question` trên Antigravity, `AskUserQuestion` trên Claude Code) cho phép người dùng bấm chọn phương án trực tiếp thay vì gõ mã tay.
  - `ZERO-POPUP`: Mã chặn cứng cũ trong `pre_tool_use.rs` và `ask_gate.py` từng trả `deny` mọi lần gọi công cụ hỏi; nay được đưa vào danh sách `lean_removed_codes`.
  - `TDQ:ASK`: Mã nhắc mềm không chặn khi agent gọi công cụ hỏi giữa phase `implement` hoặc `qc` lúc chưa khai báo `pause --loai`.
  - `decide=False` / `omit_permission_decision`: Quy ước của Claude Code hook yêu cầu trả `additionalContext` mà không kèm `permissionDecision`, tránh việc hệ thống tự động bấm chấp thuận thay người dùng trên hộp thoại hỏi.
  - `all_agy_codes`: Danh sách cố định 23 mã hướng dẫn 4 phần của plugin Antigravity (`hard_deny_codes` + `overwrite_codes` + `guidance_codes_list` sau khi trừ phần giao).

## 4. Yêu cầu bắt buộc
- Log service bật mặc định: mọi thay đổi ở hook Rust (`tdq-dispatch`) và Python (`ask_gate.py`, `agy_hooks.py`) giữ nguyên ghi log có timestamp ISO-8601 khi `TDQ_LOG=1` (mặc định bật), im lặng hoàn toàn khi `TDQ_LOG=0`.
- Không placeholder, không TODO stub; eval chỉ chạy khi người dùng yêu cầu và đồng ý.
- Mỗi thành phần (Rust hook, Python hook, bảng mã guidance, luật skill/setup, gói plugin AGY) có unit test riêng, chạy được bằng một lệnh.
- Bám 5 nguyên tắc SOLID và rule ngôn ngữ trong `skills/tdq-build/references/rules/` (hàm nhỏ gọn <= 50 dòng, không lặp mã, tuân thủ `i18n_check.py` giữ tiếng Anh ở tầng `skills/`).

## 5. Ràng buộc & rủi ro
Ràng buộc kiến trúc phải giữ (chép nguyên văn từ `docs/kien-truc.md`):
- "`hooks/` được gọi `scripts/`; `scripts/` **không** được import `hooks/` — hook chạy trong tiến trình của Claude Code, kéo ngược sẽ buộc CLI phụ thuộc môi trường hook." — chạm ở `scripts/tdq_setup.py` và `hooks/scripts/ask_gate.py`.
- "Chỉ `scripts/tdq_state.py` được ghi `docs/tdq/state.json`; mọi nơi khác chỉ đọc qua CLI." — chạm ở `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` và `hooks/scripts/ask_gate.py` (chỉ đọc `state.json`).
- "ngôn ngữ chia 3 tầng — luật trong `skills/`, `agents/`, chú thích/docstring của `hooks/` + `scripts/` và chuỗi máy in ra đều viết TIẾNG ANH cố định (không bảng tra i18n); tài liệu sinh cho user và lời thoại viết theo `doc_lang`" — chạm ở 8 tệp `skills/`, `hooks/scripts/ask_gate.py`, `tools/patches/`.
- "Hook `ask_gate.py` (`TDQ:ASK`) chỉ NHẮC khi gọi `AskUserQuestion` ở implement/qc — user chọn không chặn — và không trả `permissionDecision`." — chạm ở `hooks/scripts/ask_gate.py`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `protocol.rs`.
- "Nhánh `dev` là nhánh phát triển chính lưu giữ đầy đủ `docs/`, `tests/`, `evals/`, `graphify-out/` và công cụ nội bộ; các nhánh request mở từ `dev` và gộp về `dev`." — chạm ở quy trình nhánh hiện tại `feature/uu-tien-interface-question-ui`.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Tràn ngưỡng `12.500` byte của `docs/claude-md-mau.md` hoặc trần `3.500` token của từng `SKILL.md` | Bài kiểm tra kích thước bản mẫu hoặc `token_budget.py` báo đỏ | Đo kích thước thực tế trước và sau khi sửa (dư sẵn 361 byte ở `docs/claude-md-mau.md`), viết súc tích thay thế tương đương câu chữ cũ và chạy `token_budget.py` cập nhật hash |
| Rò rỉ tên tool `AskUserQuestion` vào khối `GEMINI.md` của Antigravity | Vi phạm cách ly host (`test_agy_host_setup.py`) và khiến agent AGY gọi sai tên tool | Tách riêng chuỗi mẫu `KHOI_HUONG_DAN_AGY` chỉ dùng `ask_question` và `KHOI_HUONG_DAN` chỉ dùng `AskUserQuestion` |
| Đổi `ZERO-POPUP` ↔ `ASK` làm lệch số lượng 23 mã `all_agy_codes` giữa JSON, Python và Rust | Vỡ `test_gate_guidance.py`, `test_hooks_dual_protocol.py` hoặc lệch parity Rust/Python | Cập nhật đồng bộ 4 nơi (`gate_guidance.json`, `gate_guidance.py`, `_common.py`, `agy_hooks.py`), giữ đúng tổng 23 mã và biên dịch lại Rust nhúng JSON mới |
| Máy SSH Linux hoặc macOS tạm gián đoạn khi biên dịch 3 OS | Binary `bin/tdq-dispatch-linux-x86_64` hoặc `bin/tdq-dispatch-darwin-arm64` lệch bản với nguồn Rust | Kiểm tra SSH và chạy `cargo test --locked` trên từng máy qua script sẵn có; nếu mất kết nối SSH không thể khôi phục thì áp dụng dự phòng ở §6 (ghi `lech add` và giao CI 4-OS biên dịch bản OS đó) |
| Trong chính phiên đang mở này, plugin AGY đã cài trên máy vẫn còn luật `ZERO-POPUP` cũ cho tới khi cài lại | Gọi `ask_question` giữa phiên trước khi cài lại sẽ bị hook cũ chặn | Trong phiên làm việc này giữ trao đổi duyệt spec/plan/mode bằng chat; chỉ cài lại plugin cục bộ ở cuối bước `implement` sau khi toàn bộ test xanh |

## 6. QC & Definition of Done
Mức QC người dùng chốt: **`full`**.

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Hành vi `PreToolUse` không chặn công cụ hỏi và nhắc mềm `[TDQ:ASK]` nhất quán giữa Rust và Python trên 2 host | Cả Rust lẫn Python trả `allow` im lặng cho `ask_question` / `ask_user_question` / `AskUserQuestion` ở mọi phase ngoài `implement`/`qc` hoặc khi có `implement_pause`; ở `implement`/`qc` thiếu `pause`, cả hai chỉ nhắc mềm `[TDQ:ASK]` đúng 1 lần mỗi lượt (không trả `deny`; Claude không gắn `permissionDecision`, AGY xếp hàng `PostInvocation`) và ghi log đúng chuẩn `TDQ_LOG=1/0` | Đo 2026-11-28: Rust AGY, Rust Claude và Python `ask_gate.py` đều trả `decision=deny` với mã `[TDQ:ZERO-POPUP]` | — |
| Q2 | Hợp đồng bảng mã hướng dẫn 23 mã và parity gói plugin Antigravity | `all_agy_codes` giữ đúng 23 mã (`hard_deny_codes` 8 mã không còn `ZERO-POPUP`, `overwrite_codes` 2 mã, `guidance_codes_list` 14 mã gồm `ASK`, `lean_removed_codes` 7 mã gồm `ZERO-POPUP`); thẻ 4 phần của `ASK` đạt độ dài chuẩn và gói `plugins/tdq-workflow-agy/` vượt kiểm tra tính toàn vẹn meta-gate | Đo 2026-11-28: `all_agy_codes` = 23 mã (`hard_deny_codes` = 9 có `ZERO-POPUP`, `guidance_codes_list` = 13, `lean_removed_codes` = 7 có `ASK`) | Nếu một test cũ phụ thuộc số lượng 9 mã `hard_deny` cứng nhắc ngoài phạm vi 9 tệp đã rà, cập nhật đồng bộ theo hợp đồng 8 `hard_deny` / 14 `guidance` và ghi vào báo cáo QC |
| Q3 | Tầng luật skill, ngân sách token và quy tắc đa ngôn ngữ | Toàn bộ các tệp skill và reference liên quan đảo sang ưu tiên native question UI (kèm in tóm tắt + link trước cổng tài liệu và dự phòng chat đánh số cho host không có UI), không còn lệnh cấm popup; vượt kiểm tra tiếng Anh chuẩn tầng luật và mọi `SKILL.md` <= 3.500 token với hash ngân sách cập nhật | Đo 2026-11-28: 8 tệp `skills/` hiện mang câu chữ cấm popup UI (`Chat only; popup tool banned`), toàn bộ đang dưới trần 3.500 token | Nếu một tệp `SKILL.md` tiệm cận trần 3.500 token, tách chi tiết ví dụ sang tệp `references/` anh em thay vì cắt bớt quy tắc (theo luật `soul.md`) |
| Q4 | Khối ghim toàn cục, bản mẫu `CLAUDE.md` và đồng bộ cấu hình cục bộ | `KHOI_HUONG_DAN` (Claude) và `KHOI_HUONG_DAN_AGY` (AGY) đảo sang ưu tiên native UI và giữ tách biệt tên tool từng host; bản mẫu `docs/claude-md-mau.md` <= 12.500 byte; sau build + test xanh, 3 tệp cục bộ `~/.gemini/GEMINI.md`, `~/.claude/CLAUDE.md` và plugin `~/.gemini/config/plugins/tdq-workflow-agy/` được cập nhật sạch, có bản sao lưu trước ghi và không còn cụm cấm popup | Đo 2026-11-28: `docs/claude-md-mau.md` = 12.139 byte (dư 361 byte so với trần 12.500 byte); 3 tệp cục bộ đều đang chứa câu chữ cấm popup UI | Nếu `docs/claude-md-mau.md` vượt 12.500 byte sau khi cập nhật, cô đọng câu chữ trong khối ghim (giữ đủ luật); nếu vẫn vượt thì áp dụng tiền lệ `soul.md` nâng trần và ghi `lech add` |
| Q5 | Biên dịch và kiểm thử Rust trên 3 hệ điều hành thật | Bộ kiểm thử đơn vị Rust xanh 100% và sinh đủ 3 binary khớp phiên bản mới cho Windows x64 (tại chỗ), Linux x86_64 musl (SSH `ubuntu-100-95`) và macOS arm64 (SSH `mbair`), đồng bộ vào `bin/` và `plugins/tdq-workflow-agy/bin/` | Đo 2026-11-28: `bin/` đang chứa 3 binary bản trước (`tdq-dispatch.exe`, `tdq-dispatch-linux-x86_64`, `tdq-dispatch-darwin-arm64`) đều trả `ZERO-POPUP` deny | Nếu một máy SSH tạm không truy cập được, biên dịch phần còn lại, ghi `lech add` rõ nền tảng thiếu và bàn giao CI 4-OS biên dịch bổ sung trước khi phát hành |
| Q6 | Hồi quy toàn hệ thống mức `full` | Trọn bộ test đơn vị Python, kiểm tra parity Rust/Python, smoke-e2e trên nhánh thay đổi và cổng kiểm meta-gate đều xanh 100% không phát sinh hồi quy | Đo 2026-11-28: 5 bộ test lõi hiện hành đang xanh 95/95 ca theo chính sách `ZERO-POPUP` cũ | Nếu phát sinh ca kiểm thử lỗi thời phụ thuộc `ZERO-POPUP` ngoài phạm vi 9 bộ đã rà, phân tích nguyên nhân gốc, sửa đúng hợp đồng mới rồi chạy lại trọn bộ đến khi xanh 100% |

Mỗi dòng truy về hành vi nghiệp vụ hoặc luồng cũ phải giữ; test đỏ trước.

**DoD:** Đủ 5 đầu ra ở §2 hoàn tất; Q1–Q6 đạt PASS toàn bộ; bản HTML xem trước Trước/Sau đã xác thực khớp băm với spec; sổ làm việc `docs/workinglog/2026-11-28.md` ghi đủ dấu vết; báo cáo cuối xuất đủ cặp Markdown 4 phần và Archify HTML; working tree sạch khỏi tệp rác tạm.

## 7. Câu hỏi còn mở

<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-28-1537-uu-tien-interface-question-ui-preview.manifest.json -->
<!-- manifest_digest: 2ef306c44afa5c179071769e22030395ede054b976b047abe3cb8d35f2036b9f -->
<!-- tdq-archify-binding:end -->