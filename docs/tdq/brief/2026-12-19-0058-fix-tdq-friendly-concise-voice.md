# BRIEF — Triệt tiêu giọng văn điện tín & áp dụng Gói A cho TDQ-Workflow

Ngày: 2026-12-19 · Slug: `2026-12-19-0058-fix-tdq-friendly-concise-voice`
Lane: `full` · Work kind: `build` · Domain: `code-build` · Mức QC: `ultra` · Lang: `vi`
Archetype: `A3 pipeline-cli` · Rủi ro: `L3 (hooks, rules, linter, 4-OS binaries)`

## Nguyên văn

> okay mở request gói A (`1a 2a 3a 4a`), triển khai đề xuất áp dụng Gói A để xử lý triệt để giọng văn điện tín, thô cứng và cụm dịch gượng trong TDQ-Workflow giúp ngắn gọn, thân thiện, dễ hiểu cho cả người mới lẫn chuyên gia.

## Bối cảnh & Yêu cầu đã chốt

### Phạm vi đã chốt

- **Bucket 1 — Yêu cầu cốt lõi (Làm ngay đợt này — Gói A 4 tầng):**
  1. **Tầng 1 (Luật nền `domain-chat-voice.md` & tinh gọn `AGENTS.md` / `_DOMAIN_RULE_SPECS` trong `tools/patches/agy_manifests.py`):** Bổ sung luật giọng văn giao tiếp 2 đối tượng (thân thiện với Newbie, sắc nét với Master) bằng tiếng Anh chuẩn `K-4` (`0` vi phạm `i18n_check.py`), đồng thời tinh gọn phần lặp ở `domain-deep-workflow.md` / `domain-mcp-first.md` / `AGENTS.md` để tổng dung lượng `rules/*.md` giữ `<= 9,200 B` và `AGENTS.md <= 2,150 B`.
  2. **Tầng 2 (Kỹ năng, Phỏng vấn, Chuẩn trình bày & 4 Agent phụ):** Cập nhật `skills/tdq-deep/references/interview.md` & `product-discovery.md` bỏ nén cột `<= 15 từ/ô` và bỏ xả thẻ nội bộ (`B3 Mirror`, `Bucket`, `Mặt CHỌN`) ra chat; mở rộng `skills/tdq-qc-report/references/presentation-standards.md` (+ tài liệu mẫu `voice-and-examples-vi.md` nếu cần giữ trần `3,500` tokens) cho phép tên công nghệ phổ biến và ví dụ `Trước -> Sau` 2 đối tượng; bổ sung quy tắc viết Tóm tắt thân thiện vào `agents/tdq-{explorer,implementer,qc-tester,reviewer}.md` trong ngân sách `always_on <= 5,000 B`.
  3. **Tầng 3 (Từ điển `gate_guidance.py` / `.json` & Rust Hooks / Render):** Làm mềm lời thoại trong `tools/patches/gate_guidance.py` + `tools/patches/gate_guidance.json`, `storage.rs`, `scripts/tdq_state_render.py`, `session_start.rs`, `pre_tool_use/mod.rs` để xóa văn phong hành chính cứng và chặn rò rỉ thẻ `[TDQ:...]` ra màn hình chat, đồng thời vẫn giữ nguyên mã khóa nội bộ trong JSON hệ thống để không phá các test contract.
  4. **Tầng 4 (Bộ kiểm tra `R16`/`R18` Rust + Python & Phân phối đa nền tảng):** Nới danh sách miễn trừ cho danh từ công nghệ phổ biến (`Chrome`, `Git`, `Rust`, `Python`, `Node`, `Hook`, `Keychain`, `mock keychain`, `Tailscale`, `MCP`, `API`, `HTTP`, `JSON`, `HTML`, ...) khỏi ngưỡng `<= 3` backtick/`100` từ ở cả `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd/vi_prose.rs` lẫn `scripts/doc_lint.py` (vẫn khóa chặt đường dẫn thô `/`, `hàm()`, `--flag`); phát cảnh báo mềm (`WARN`, thoát `exit 0`, không chặn báo cáo cũ) khi phát hiện cụm dịch gượng (`calque`); build nhúng đủ `4/4` nhị phân Rust (`darwin-arm64`, `darwin-x64`, `linux-x64`, `win32-x64`), kiểm thử trên Mac + Windows (`100.70.184.78`) + Linux (`100.67.252.79`, có dự phòng an toàn nếu offline), đồng bộ 6 bề mặt và cài đặt plugin local qua `tools/install_agy_plugin.py`.

- **Bucket 2 — Mặc định im lặng (Chuẩn kế thừa):**
  - Kế thừa nguyên trạng kết quả nghiên cứu & 5 bộ mẫu `Trước -> Sau` tại `docs/tdq/research/2026-12-18-0500-research-friendly-concise-ai-presentation.md` và `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/reference-templates-vi.md`.
  - Mọi tệp nguồn quy tắc sinh qua `tools/patches/agy_manifests.py` & `scripts/sync_plugin_scripts.py` bảo đảm parity LF byte-for-byte trên cả `skills/`, `agents/`, `scripts/` và `plugins/tdq-workflow-agy/`.
  - Kiểm định sau sửa phải chạy cả Python (`pytest`) lẫn Rust (`cargo test`), cập nhật khóa token `token-budget.json` & `scripts/defaults/token-budget.json`, kiểm `i18n_check.py = 0`.

- **Bucket 3 — Ngoài phạm vi (`Mặt LOẠI`):**
  - Không sửa cấu hình công cụ bên ngoài (`rtk`, `caveman`) hoặc hạ ngưỡng an toàn `K-4` (`AGENTS.md <= 2,150 B`, `rules/*.md <= 9,200 B`, `references/*.md <= 3,500` tokens).
  - Không làm hỏng các báo cáo lịch sử hay thay đổi danh sách `24` mã `ALL_AGY_CODES` và các test contract hiện hành.
  - Không tự động `commit`, `merge`, `bump version`, `tag`, `release` hay `push` sau khi `QC` đạt (`4A`).

- **Mặt CHỌN (đã chốt):** `1A 2A 3A 4A` — Thêm rule mới + tinh gọn rule cũ (`1A`), miễn trừ thuật ngữ quen thuộc ở cả Rust + Python kèm cảnh báo mềm calque (`2A`), build `4/4` target + mô phỏng Windows/Linux + cài plugin local (`3A`), dừng tại nhánh `feat/fix-tdq-friendly-concise-voice` chờ duyệt sau `QC` (`4A`).
- **Tóm tắt B0 & Memory:** `tdq skill --match` trả 5/32 skill khác lĩnh vực (`agy-customizations`, `plugin`, `theme`, `gdrive`, `generative_ui` — loại khác lĩnh vực/trùng); `tdq memory` nạp `[TDQ:MEM] perf-2026-12-15-v281-baseline`.

### Giả định & Bẫy

1. **Ràng buộc ngân sách byte & test chữ ký trong `rules/`:** Hiện `plugins/tdq-workflow-agy/rules/*.md` đạt `8,775 B / 9,200 B` (chỉ dư `425 B`), `AGENTS.md` đạt `2,120 B / 2,150 B`, `domain-deep-workflow.md` đạt `2,142 B / 2,200 B`. Nếu thêm `domain-chat-voice.md` mà không rút gọn câu trùng ở `_DOMAIN_RULE_SPECS` trong `tools/patches/agy_manifests.py`, `test_agy_v2_budget.py` sẽ rớt; ngược lại nếu rút nhầm chuỗi bắt buộc (`Strict Explicit-Only Swarm`, `presentation-standards.md`, `3-5`, `BLUF`, `expand`, `RIGHT`, `WRONG`, ...) sẽ làm rớt `test_swarm_docs_opt_in.py` hoặc `test_presentation_standards.py`.
2. **Ràng buộc trần `3,500` tokens & công cụ khóa `token-budget.json`:** `skills/tdq-qc-report/references/presentation-standards.md` đang ở mức `3,301` tokens (chỉ còn `199` tokens). Thêm ví dụ lớn trực tiếp vào tệp này sẽ vượt trần `3,500` tokens; tách ví dụ chi tiết sang `skills/tdq-qc-report/references/voice-and-examples-vi.md` và chèn liên kết tham chiếu ngắn giữ `presentation-standards.md <= 3,500` tokens. Đồng thời máy hiện tại chưa có `.venv-tokens` (`anthropic-tokenizer==0.1.0`) — cần kiểm tra/cài `.venv-tokens` (hoặc dự phòng theo chuẩn `relock_token_budget`) khi cập nhật khóa SHA-256 trong `scripts/defaults/token-budget.json`.
3. **Bẫy gãy Contract Test cho Hook Tags, `gate_guidance` & `R16`/`R18`:** Nhiều test Rust/Python (`test_core_behavior_recovery.py`, `test_gate_guidance.py`, `test_plan_tick.py`, `pre_tool_use/tests.rs`, `doc_lint_cmd/mod.rs`) bắt buộc giữ nguyên các khóa `[TDQ:NEXT]`, `[TDQ:GON]`, `[TDQ:ASK]`, `[TDQ:PROGRESS]`, `[TDQ:CHAT-INTERVIEW]`, chữ `"duyệt"` + `"chat"` trong `GIT["lam_gi"]`, `"đợt này phân/mở thêm"`, và phép kiểm density generic như `` `a` `b` `c` `d` `` (`mod.rs:822`). Giải pháp phải giữ nguyên mã khóa JSON & generic placeholder detection, chỉ làm mềm câu tự nhiên + thêm chỉ thị không rò rỉ thẻ `[TDQ:*]` ra chat và chỉ miễn trừ danh từ công nghệ phổ thông xác định rõ.
4. **Rủi ro môi trường đa hệ điều hành (`3A`):** Nếu host Tailscale Windows (`100.70.184.78`) hoặc Linux (`100.67.252.79`) ngoại tuyến hoặc thiếu target `rustup`, bước mô phỏng liên máy phải chuyển mượt sang chế độ dự phòng offline/Mac mà vẫn xác minh build `4/4` nhị phân nhúng trong plugin trước khi `tools/install_agy_plugin.py`.

## Hỏi đáp

- **Q1 (Kiến trúc Rule & Token `K-4`):** Chọn **1A** (`domain-chat-voice.md` + tinh gọn câu lặp ở `domain-deep-workflow.md` / `domain-mcp-first.md` / `AGENTS.md` để giữ `total_rules_bytes <= 9,200 B` và `AGENTS.md <= 2,150 B`) — thay vì nhồi hết vào `domain-deep-workflow.md` vốn đã chạm `2,142/2,200 B` hay cắt cứng chữ ở mức dễ sót ngữ cảnh.
- **Q2 (Nới `doc_lint` & Rust-Python Parity):** Chọn **2A** (Miễn trừ danh từ công nghệ phổ biến khỏi ngưỡng `<= 3` backtick/`100` từ ở cả `vi_prose.rs` lẫn `doc_lint.py`, vẫn chặn đường dẫn thô/`snake_case()`/`--flag`, và phát cảnh báo mềm `exit 0` cho cụm dịch gượng `calque`) — đảm bảo báo cáo lịch sử xanh `100%` và người mới lẫn chuyên gia đều đọc tự nhiên.
- **Q3 (Build `4/4` Target, Mô phỏng OS & Cài Plugin Local):** Chọn **3A** (Biên dịch nhúng đủ `4/4` nhị phân `darwin-arm64`, `darwin-x64`, `linux-x64`, `win32-x64` vào plugin, chạy kiểm chứng thực tế trên Mac + Windows `100.70.184.78` + Linux `100.67.252.79` với dự phòng offline an toàn, rồi cài plugin local qua `install_agy_plugin.py`).
- **Q4 (Điểm dừng Bàn giao sau QC Ultra):** Chọn **4A** (Dừng tại nhánh `feat/fix-tdq-friendly-concise-voice` sau khi QC đạt để người dùng rà soát diff & báo cáo trước khi commit/merge/release).
