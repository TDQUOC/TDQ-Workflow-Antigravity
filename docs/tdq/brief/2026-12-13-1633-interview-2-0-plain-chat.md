# BRIEF — Nâng cấp Quy trình Phân tích & Phỏng vấn Plain-Chat Interview 2.0 (v2.6.0)

Ngày: 2026-12-13 · Request: `2026-12-13-1633-interview-2-0-plain-chat` · Lane: `full` · Work kind: `build` · Domain: `code-build` · QC: `ultra`
Nghiên cứu gốc: [2026-12-13-1611-audit-analyze-interview-workflow.md](../research/2026-12-13-1611-audit-analyze-interview-workflow.md)

## Nguyên văn yêu cầu

1. Ban đầu (audit & research): *"hi tôi đang muốn resreach lại xem quy trình ở chỗ phân tích và phỏng vấn khi có yêu cầu hiện nay có đang có issue đúng không, tôi cso cảm giác phỏng vấn rất sơ sài hãy phân tích và resreach và list ra issue + đề xuất xử lí giúp tôi đi , mở swarm với coordinator là neon xhigh"*
2. Bổ sung kiến trúc: *"bổ sung vào thêm là từ bây giờ disable question interface mà sẽ show câu hỏi trong chat, và self recheck lại và improve lên"*
3. Chọn triển khai: *"1 + 4"* (triển khai trọn gói P0 + P1 + P2 + nâng cấp riêng `/tdq-setup` và toàn bộ luồng ngoài pha phân tích khi tắt `ask_question` UI).
4. Phản hồi phỏng vấn Vòng 1 & Vòng 2:
   - Vòng 1: *"1a 2a 3 đúng 4 hốt thẳng và ghi rõ rủi ro vào bảng Giả định và tôi muốn bạn redesign lại quest tion trong chat sao cho trực quan, đẹp và dễ đọc dễ hiểu thay vì only 1 đống text như hiện tại"*
   - Vòng 2: *"1b2b"*

## Hiểu bài & Phạm vi đã chốt

### Kiểm kê năng lực (B0 — `scripts/skill_inventory.py`)

| Skill / Công cụ | Nguồn | Phán quyết | Lý do / Dùng ở đâu |
|---|---|---|---|
| `tdq-deep` | `plugin:tdq-workflow-agy` | DÙNG | Khung quy trình pha `analyze` và mục tiêu chỉnh sửa trọng tâm (mở rộng từ 30L -> ~78L) |
| `tdq-spec` | `plugin:tdq-workflow-agy` | DÙNG | Lập Spec R14–R20, Archify BA preview và nâng cấp back-edge `§7` sang Plain Chat |
| `tdq-plan` | `plugin:tdq-workflow-agy` | DÙNG | Lập Plan 1-1 `§1c` và chuyển phần làm rõ ẩn số sang Plain Chat |
| `tdq-setup` | `plugin:tdq-workflow-agy` | DÙNG | Rà soát & chuyển 3 cổng xác nhận cài đặt sang Plain Chat |
| `tdq-qc-report` | `plugin:tdq-workflow-agy` | DÙNG | Chạy QC mức `ultra`, sync Master Registry và xuất báo cáo HTML |
| `generative_ui` | `builtin` | DÙNG | Chuẩn thiết kế Inline Interactive Question Card Widget (`<agent-embed>`, `<= 450px`, `bg-transparent`, `0` `:root`) cho Interview 2.0 |
| `tdq-workflow-agy_lsp` (MCP) | MCP server | DÙNG | Đã xác thực sống LSP (`python:.` 4 refs, `rust:hooks/rust/tdq-dispatch` 63 refs) và tra cứu symbol trước khi sửa |
| 21 skill khác (`chrome-devtools`, `swarm`, `automation`, ...) | `plugin/builtin` | KHÔNG | Khác lĩnh vực hoặc không kích hoạt trong phiên không yêu cầu Swarm mới |

### B3 — Tư vấn sản phẩm & 3-Bucket Pitch (Archetype `A3` — CLI / Hook Harness & Workflow Engine)

- **Core Ask (Bắt buộc):** Tắt cứng giao diện `ask_question` UI ở cả Rust `PreToolUse` lẫn toàn bộ rules/skills (`tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-setup`, `R17`); nâng cấp quy trình phỏng vấn lên **Plain-Chat Interview 2.0** (3 nhịp `Recon -> Chat Discovery -> Settle`, tách sạch Meta khỏi Discovery, kết hợp **Thẻ Widget tương tác `<agent-embed>` + Visual Markdown Cards** có 1 dòng Điểm mạnh + 1 dòng Rủi ro + 1 dòng Ví dụ cụ thể); dựng cổng thực thi `Stop` hook `analyze_chat_turns`, bơm JIT `diagnostic_probes`, kiểm tra Brief `R21` + chặn `set phase=spec` có miễn trừ xác thực, nâng `timing` đo chờ chat, viết test/eval, nâng phiên bản `2.6.0` và build/đồng bộ bản macOS `darwin-arm64` lên plugin user-level.
- **MVP+ Recommended (Đã chốt đưa vào đợt này):**
  - Chặn `ask_question` toàn cục mọi workspace/pha (`1A`) kèm override qua `tdq-config.json` hoặc biến môi trường `TDQ_DISABLE_ASK_QUESTION_UI=0`.
  - Cổng `set phase=spec` nghiêm ngặt trên cả `full` và `quick` (`2A`) với Verified Exemption (`--no-ask-reason prd|deterministic|followup` + `<!-- interview-skip -->` + `### Giả định & Bẫy`) và mốc `R21_MOC = "2026-12-13-0000"` tránh lỗi giả trên 268 Brief cũ.
  - Chính sách **High-Risk Echo Lock** khi người dùng trả lời nhanh (`4`): chốt thẳng phương án an toàn nhất và ghi rõ rủi ro vào bảng Giả định.
  - Chuẩn hóa **Thẻ Widget tương tác `<agent-embed>` + Visual Markdown** (`1B` + `2B`) vào `skills/tdq-deep/references/interview.md` và `SKILL.md`.
- **Mặt LOẠI (Ngoài phạm vi đợt này):**
  - Không thêm event mới vào `hooks.json` (giữ nguyên 3 sự kiện `SessionStart`, `PreToolUse`, `Stop`, tối đa 5 mục theo ngân sách).
  - Không thay đổi `schema_version: 6` hay enum `VALID_PHASES` của `state.json`.
  - Không viết lại giao diện IDE gốc của Antigravity; thẻ tương tác dùng cơ chế `<agent-embed>` hợp chuẩn `generative_ui` có sẵn.
  - Không chạy cross-compile Linux `x86_64-unknown-linux-gnu` trên máy macOS hiện tại vì chưa cài toolchain mục tiêu này (sẽ build bản macOS `darwin-arm64`, kiểm thử cross-compile Windows `x86_64-pc-windows-gnu` nếu đủ linker, và ghi rõ giới hạn Linux ở báo cáo).

### Giả định & Bẫy (Pre-mortem Ledger)

1. **Rủi ro deadlock cổng `set phase=spec` nếu đếm qua `ask_question`:** Đã loại trừ bằng cách chuyển bộ đếm sang `analyze_chat_turns` trong `Stop` hook (`stop_streak.rs`), không thể lách trong 1 lượt và không cần `PostToolUse`.
2. **Rủi ro để lại phiếu UI rác (`pending_ui_call`) khi chặn `ask_question`:** Bắt buộc đặt nhánh `disable_ask_question_ui` **trước** lời gọi `stash_pending_ui_call` trong `handle_ask_tool` (`pre_tool_use.rs:2640`).
3. **Rủi ro làm gãy 268 Brief lịch sử khi bật luật `R21`:** Khóa mốc hiệu lực `R21_MOC = "2026-12-13-0000"` (chỉ áp cho Brief từ mốc này trở đi) và kiểm thử thực tế trên toàn bộ cây Brief cũ.
4. **Rủi ro phá ngân sách `AGENTS.md <= 2,500 B` hoặc trần 100 dòng của `tdq-deep/SKILL.md`:** Giữ `AGENTS.md <= 2,500 B` (rút gọn hơn nhờ hợp nhất 1 kênh Plain Chat), mở rộng `tdq-deep/SKILL.md` tối đa `~75–85` dòng (`<= 100`), kiểm chứng qua `tests/test_agy_v2_budget.py` và `tests/test_doc_lint_approval_ux.py`.
5. **Rủi ro thẻ `<agent-embed>` bị cắt trên màn hình hẹp (`360px`) hoặc môi trường không hỗ trợ HTML:** Bắt buộc thẻ tuân thủ trần `<= 450px` (dạng tab từng câu), `bg-transparent`, `0` `:root`, và **luôn đi kèm** bảng Visual Markdown Cards gọn ngay bên dưới trong chat làm bản dự phòng đọc tức thì.

## Hỏi đáp

### Vòng 1 (Phạm vi kỹ thuật, Cổng chặn, Phiên bản & Kịch bản hỏng)
1. **Q1 [Đánh đổi] Phạm vi chặn cứng `ask_question` UI trong Rust `PreToolUse` (`1A` toàn cục mọi workspace/pha có override vs `1B` chỉ trong phiên TDQ)?**
   - **A (User):** `1a` — Chặn toàn cục trên mọi workspace & mọi pha (`interview.disable_ask_question_ui: true` mặc định), chỉ mở lại khi có override config dự án hoặc `TDQ_DISABLE_ASK_QUESTION_UI=0`.
2. **Q2 [Đánh đổi] Độ chặt cổng `set phase=spec` (`2A` nghiêm ngặt trên cả `full` & `quick` kèm miễn trừ xác thực vs `2B` chặt `full` mềm `quick`)?**
   - **A (User):** `2a` — Nghiêm ngặt trên cả `full` và `quick` (`analyze_chat_turns >= 1` + Brief đạt `R21`), cho phép miễn trừ có chứng cứ (`--no-ask-reason prd|deterministic|followup` + `<!-- interview-skip -->` + `>= 2` dòng `### Giả định & Bẫy`).
3. **Q3 [Giả định] Nâng phiên bản lên `2.6.0`, biên dịch Rust macOS `darwin-arm64` và đồng bộ thẳng vào bản cài user-level `~/.gemini/config/plugins/tdq-workflow-agy/`?**
   - **A (User):** `3 đúng` — Xác nhận bump `2.6.0`, build bản macOS & sync trực tiếp user-level (ghi rõ giới hạn OS khác nếu không build được cục bộ).
4. **Q4 [Kịch bản hỏng] Xử lý `/tdq-setup` và phản hồi siêu ngắn (*"làm theo phương án an toàn nhất"*) ở nhánh rủi ro cao + Yêu cầu bổ sung UX:**
   - **A (User):** `4 hốt thẳng và ghi rõ rủi ro vào bảng Giả định và tôi muốn bạn redesign lại quest tion trong chat sao cho trực quan, đẹp và dễ đọc dễ hiểu thay vì only 1 đống text như hiện tại` — Chốt thẳng phương án an toàn nhất và ghi rõ rủi ro vào `### Giả định & Bẫy`, đồng thời yêu cầu thiết kế lại hiển thị câu hỏi trong chat thật trực quan.

### Vòng 2 (Thiết kế Trực quan Câu hỏi trong Chat — sau khi xem bản thử nghiệm trực tiếp)
5. **Q5 [Đánh đổi UX] Kiểu hiển thị mặc định (`1A` thuần Visual Markdown vs `1B` luôn kèm Thẻ Widget tương tác `<agent-embed>` + Markdown gọn vs `1C` Hybrid)?**
   - **A (User):** `1b` — Luôn đính kèm Thẻ Widget tương tác `<agent-embed>` (chuyển tab từng câu, bấm chọn phương án, ô ghi chú, nút copy nhanh 1 chạm) cùng bản Visual Markdown Cards gọn bên dưới.
6. **Q6 [Kiểm chứng giả định] Mật độ chữ mỗi phương án (`2A` siêu gọn 1 dòng Được + 1 dòng Mất vs `2B` thêm 1 dòng ví dụ thực tế ngắn)?**
   - **A (User):** `2b` — Mỗi phương án gồm **1 dòng Điểm mạnh + 1 dòng Rủi ro + 1 dòng Ví dụ thực tế ngắn**, tuyệt đối không viết thành đoạn văn dài.

### Chốt Meta & Kiểm định
- `muc_qc`: **`ultra`** (tự suy theo ma trận rủi ro cho thay đổi lõi Rust hooks + State Machine + Linter + 5 Skills + đồng bộ user-level; đã thông báo ở Vòng 1 và người dùng đồng thuận).
- `Swarm`: Không kích hoạt mặc định (`swarm.ask_on_open: false` theo quy tắc toàn cục).
