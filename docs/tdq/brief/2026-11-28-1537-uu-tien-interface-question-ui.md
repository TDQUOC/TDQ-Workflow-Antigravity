# BRIEF — Ưu tiên mở interface question UI của Antigravity/agent thay vì chat

Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

Ngày mở: 2026-11-28 15:37 · Slug: `2026-11-28-1537-uu-tien-interface-question-ui` · Nhánh: `feature/uu-tien-interface-question-ui` (từ `dev`)

## Nguyên văn

> okay bây giờ mở request handle là các câu hỏi trong tdq-workflow sẽ ưu tiên mở interface question của antigravity hoặc agent thay vì show chat và chờ rep

**Đọc hiểu bước đầu:**
- **Mục tiêu:** Đảo ngược chính sách "cấm popup UI (`ask_question` / `AskUserQuestion`)" sang **ưu tiên mở giao diện câu hỏi native** của Antigravity (`ask_question`) hoặc agent host (`AskUserQuestion`) thay vì in câu hỏi ra chat và chờ gõ tay (`1a 2b 3c`), đồng thời giữ fallback tự động qua chat đánh số trên các host không có tool câu hỏi native.
- **LSP check:** Rust LSP (`hooks/rust/tdq-dispatch`) đã khởi động và xác minh `find_references` (`symbols=6`, ĐẠT bậc 8); Python LSP trong phiên runtime báo chưa cấu hình server `"python"` nên đã mở qua `--bo-qua-lsp` có lý do rõ ràng và khảo sát đối chiếu 3 chiều qua Grep + Rust LSP + Graphify.

## Hiểu & kiến thức

### Năng lực dùng được

Phân vân → DÙNG. Kiểm kê ngày 2026-11-28: 42 skill trên đĩa (23 khớp lọc, 19 ẩn khác lĩnh vực), cộng các skill built-in trong context. Không xoá bảng này kể cả khi không có dòng DÙNG nào.

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-intake`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-conventions`, `tdq-setup`, `tdq-status`, `tdq-check-status`, `tdq-lean`, `tdq-checkportable` | plugin:tdq-workflow / plugin:tdq-workflow-agy | NỀN | Luồng vận hành TDQ Workflow hiện hành và cũng là đối tượng cập nhật luật |
| `tdq-browser-research`, `tdq-browser-test` | plugin:tdq-workflow | KHÔNG | khác lĩnh vực |
| Đã xét 40+ skill khác (built-in & plugin ngoài) | built-in / plugin | KHÔNG | khác lĩnh vực |

### Khảo sát đối chiếu 3 chiều (Triangulation Code Exploration)

Hồ sơ kiến trúc `docs/kien-truc.md` đã đọc đầy đủ. Bảng vùng chạm phát hiện qua 3 lớp:

| Vùng file chạm | Phát hiện qua lớp nào (Grep/LSP/Graphify) | Tác động & quan hệ |
|---|---|---|
| `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` (L2077–2087), `protocol.rs` (L245–268) | Grep + Rust LSP (`find_references` `handle_pre_tool_use_for_host`, 6 refs) | Hiện chặn cứng mọi `ask_question` / `ask_user_question` / `AskUserQuestion` bằng mã `ZERO-POPUP` ở cả 2 host AGY & Claude; `to_claude_json` cần hỗ trợ bỏ `permissionDecision` cho lời nhắc mềm `[TDQ:ASK]` |
| `hooks/scripts/ask_gate.py`, `hooks/scripts/_common.py`, `hooks/hooks.json` | Grep + Graphify (`ask_gate.py` community 11, 52 nodes) | `ask_gate.py` đang chặn `ZERO-POPUP` khi có `active_request` trên AGY và nhắc mềm `[TDQ:ASK]` (không chặn, `decide=False`) khi ở `implement`/`qc` không có `pause` |
| `tools/patches/agy_hooks.py`, `agy_dispatch.py`, `agy_manifests.py`, `gate_guidance.json`, `gate_guidance.py` | Grep + Graphify (`_patch_ask_gate`, `apply_all`) | Patch `_patch_ask_gate` bơm chặn `ZERO-POPUP` và bỏ `TDQ:ASK` trên AGY; `agy_manifests.py` sinh `rules/AGENTS.md` (Zero-Popup Policy); `gate_guidance.json` giữ danh sách 23 mã `all_agy_codes` |
| `scripts/tdq_setup.py` (L1222, L1290), `docs/claude-md-mau.md` (L33, L76), `plugins/tdq-workflow-agy/rules/AGENTS.md` | Grep | Sinh khối luật toàn cục `<!-- TDQ:TOOLS -->` ghi vào `~/.gemini/GEMINI.md` / `~/.claude/CLAUDE.md` hiện đang cấm tuyệt đối popup UI |
| `skills/tdq-conventions/{SKILL.md,references/user-facing-block.md,references/approval.md,references/reminder-codes.md}`, `skills/tdq-intake/references/interview.md`, `skills/tdq-spec/SKILL.md`, `skills/tdq-plan/SKILL.md`, `skills/tdq-build/SKILL.md` | Grep | Chứa luật "Chat only; popup tool banned" cần đảo sang ưu tiên giao diện câu hỏi native + fallback chat cho CLI host không có popup |
| `tests/test_luat_gate_chat.py`, `test_ask_gate.py`, `test_rust_dispatch_parity.py`, `test_gate_guidance.py`, `test_hooks_dual_protocol.py`, `test_hook_dispatch_r1_r3.py`, `test_agy_host_setup.py`, `test_claude_md_core.py`, `test_hook_windows.py` | Grep | 9 bộ test đang khóa hành vi cấm popup / mã `ZERO-POPUP` cần cập nhật song hành với hành vi mới |

Vòng scope: BỎ — yêu cầu chỉ định rõ một thay đổi hành vi xuyên suốt đã khoanh vùng đầy đủ từ mã nguồn (giao diện hỏi người dùng native + fallback chat, không phát sinh hệ thống mới, dữ liệu tài chính hay API công khai ngoài).

### Quyết định đã chốt sau phỏng vấn (2026-11-28 15:48)

- **Phạm vi ưu tiên native UI (`1a`):** Áp dụng cho **tất cả câu hỏi và cổng duyệt** trong TDQ (chọn pipeline, interview, mức QC, chế độ chạy, duyệt spec/plan/quick, duyệt lệch, commit/merge). Với cổng có tóm tắt dài hoặc link tài liệu (brief, spec, plan, report), in tóm tắt dễ hiểu kèm `Xem đầy đủ tại:` trong chat ngay trước khi mở khung câu hỏi native. Các host không có tool UI native (Gemini CLI, Copilot CLI, Codex CLI, Aider) tự động fallback sang danh sách đánh số trong chat (`1.` + `- A (đề xuất): ...` + `➤`). Đã loại phương án chỉ dùng UI cho interview hoặc không fallback.
- **Chính sách hook (`2a`):** Gỡ bỏ hoàn toàn chặn cứng `ZERO-POPUP` ở cả Python (`ask_gate.py`, `agy_hooks.py`) lẫn Rust (`pre_tool_use.rs`) — không bao giờ trả `deny` cho `ask_question` / `ask_user_question` / `AskUserQuestion`. Giữ và thống nhất cảnh báo mềm `[TDQ:ASK]` (không chặn, `decide=False` không trả `permissionDecision` trên Claude; đẩy `queue_remind_once` sang `PostInvocation` trên AGY) khi gọi giữa `implement`/`qc` mà chưa có `implement_pause`, giữ đúng tinh thần `docs/kien-truc.md` 2026-10-03. Chuyển `ZERO-POPUP` sang `lean_removed_codes` và đưa `ASK` vào `guidance_codes` để giữ đúng hợp đồng 23 mã `all_agy_codes`. Đã loại phương án bỏ hẳn `[TDQ:ASK]`.
- **Luật toàn cục & đồng bộ máy cục bộ (`3a`):** Cập nhật mẫu nguồn (`scripts/tdq_setup.py` cả `KHOI_HUONG_DAN` lẫn `KHOI_HUONG_DAN_AGY`, `docs/claude-md-mau.md`, `tools/patches/agy_manifests.py`) VÀ sau khi build + test xanh, đồng bộ khối `<!-- TDQ:TOOLS -->` vào `C:\Users\admin\.gemini\GEMINI.md`, `C:\Users\admin\.claude\CLAUDE.md` và cài lại plugin cục bộ `C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy\` (có sao lưu trước khi ghi) để có hiệu lực ngay phiên tiếp theo.
- **Build binary Rust đa OS (`4a`):** Biên dịch và chạy `cargo test --locked` trên 3 hệ điều hành thật: Windows x64 tại chỗ, Linux `x86_64-unknown-linux-musl` qua SSH `ubuntu-100-95`, macOS `aarch64-apple-darwin` qua SSH `mbair`; đồng bộ cả 3 binary vào `bin/` và `plugins/tdq-workflow-agy/bin/` (`--allow-host-only-skew` cho `darwin-x64` giao CI).
- **Mức QC (`5a`):** `muc_qc = full` (đã ghi vào `docs/tdq/state.json`).

### Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Toàn bộ thay đổi nằm nội bộ trong mã nguồn, hook Rust/Python và bộ skill của repo TDQ-Workflow, đã xác minh trực tiếp qua LSP, Grep và Graphify |
| Interview | CÓ | Đã hoàn tất 1 vòng chốt đủ 6 quyết định (phạm vi UI, chính sách hook `[TDQ:ASK]`, đồng bộ cấu hình cục bộ, build 3 OS, mức QC `full`) |
| Spec + Archify BA preview | CÓ | Lane `full` bắt buộc có đặc tả kỹ thuật kèm sơ đồ HTML Trước/Sau để duyệt trước khi lập kế hoạch |
| Plan + chọn chế độ chạy | CÓ | Chia đợt rõ ràng theo 5 module độc lập, gắn lệnh kiểm chứng từng task, chờ user duyệt plan và chọn mode |
| Implement (Red → Green) | CÓ | Sửa mã Rust/Python/Skills/Rules, viết test đỏ trước, biên dịch 3 OS, đóng gói plugin AGY và đồng bộ máy cục bộ sau khi test xanh |
| QC độc lập (agent) | CÓ | User chốt `muc_qc = full`: chạy trọn bộ `cargo test --locked`, parity Rust/Python, `tdq_test.py tron-bo`, `smoke-e2e --changed`, `tdq_meta_gate.py` |
| Report (MD + Archify HTML) | CÓ | Xuất báo cáo đủ 4 phần Trước → Sau → Đã test gì → Kết quả test kèm HTML trực quan, rồi hỏi commit/merge |

## Hỏi đáp

**Vòng 1 (2026-11-28 15:48):**
1. **Phạm vi ưu tiên giao diện câu hỏi native (`ask_question` / `AskUserQuestion`):**
   - A (đề xuất): Áp dụng cho tất cả câu hỏi và cổng duyệt; cổng có tài liệu dài in tóm tắt + link trong chat trước khi mở UI; host không có UI tự fallback chat đánh số.
   - B: Chỉ dùng UI cho vòng interview/câu hỏi trắc nghiệm; các cổng duyệt spec/plan giữ nguyên chat.
   - **Trả lời:** `1a`
2. **Chính sách hook với công cụ gọi câu hỏi (`ask_gate.py` & `tdq-dispatch`):**
   - A (đề xuất): Gỡ hoàn toàn chặn cứng `ZERO-POPUP`; giữ và thống nhất nhắc mềm `[TDQ:ASK]` (không chặn) khi gọi giữa `implement`/`qc` mà chưa có `pause --loai`.
   - B: Gỡ cả `ZERO-POPUP` lẫn `[TDQ:ASK]`, cho phép gọi im lặng ở mọi phase.
   - **Trả lời:** `2a`
3. **Cập nhật luật toàn cục và đồng bộ máy cục bộ sau build:**
   - A (đề xuất): Cập nhật mẫu nguồn trong repo VÀ sau khi build + test xanh, tự động đồng bộ `<!-- TDQ:TOOLS -->` trong `~/.gemini/GEMINI.md`, `~/.claude/CLAUDE.md` và cài lại plugin AGY cục bộ để dùng được ngay phiên sau.
   - B: Chỉ sửa file trong repo, không chạm cấu hình user cục bộ.
   - **Trả lời:** `3a`
4. **Biên dịch binary Rust `tdq-dispatch` đa nền tảng:**
   - A (đề xuất): Biên dịch & test `cargo test --locked` trên đủ 3 OS thật (Windows tại chỗ + SSH Linux `ubuntu-100-95` + SSH macOS `mbair`), đồng bộ vào `bin/` và plugin AGY.
   - B: Chỉ biên dịch Windows tại chỗ, các OS khác để CI.
   - **Trả lời:** `4a`
5. **Mức QC cuối cho request này:**
   - A (đề xuất): `full` — chạy đầy đủ unit test, parity Rust/Python, smoke-e2e và meta-gate.
   - B: `lite` — chỉ chạy kiểm nhanh vùng chạm.
   - C: `ultra` — toàn bộ kiểm chứng cộng thêm vòng đánh giá sâu.
   - **Trả lời:** `5a`
6. **Bổ sung / ngoại lệ nào khác trước khi viết spec:**
   - A (đề xuất): Không bổ sung, chuyển thẳng sang viết spec.
   - **Trả lời:** `6a`

**Nguyên văn trả lời người dùng:** `1a 2a 3a 4a 5a 6a`
