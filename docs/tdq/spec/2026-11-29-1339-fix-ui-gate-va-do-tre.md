# SPEC — Xử lý triệt để lỗi duyệt UI `ask_question`, tối ưu độ trễ và phát hành `0.111.0`

Ngày: 2026-11-29 · Bản: 1.1 · Brief: ../brief/2026-11-29-1339-fix-ui-gate-va-do-tre.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Lane: full · Work kind: build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Antigravity không gửi đáp án vào sự kiện sau công cụ nên nút duyệt hộp thoại bị chặn và hay ép về chat. Bên cạnh đó, hệ thống bị kéo chậm bởi lệnh băm Rust quét thừa thư mục build, RTK và Caveman chạy tràn, Graphify quét trùng bản sao plugin và đồng hồ thiếu số đo máy. Bản đặc tả này dựng cầu nối đọc transcript an toàn để đưa mọi cổng duyệt về hộp thoại và xử lý cả hai đợt tối ưu độ trễ. Sau khi kiểm định toàn phần, hệ thống sẽ nâng phiên bản 0.111.0, build ba hệ điều hành và phát hành lên GitHub.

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

- **Mục tiêu:**
  1. Đưa `100%` điểm hỏi và cổng duyệt trên Antigravity IDE (`lane`, `interview`, `muc_qc`, `spec`, `plan`, `quick`, `mode`, `commit`, `git push`, `escalation`) hoạt động trơn tru trên hộp thoại `ask_question`, giữ nguyên `4` lớp chống giả mạo (`mcp_wrapper`, `subagent`, `turn_closed`, `declared_options`/phủ định/lệch cổng) và khóa an toàn `git push`, đồng thời giữ fallback chat sạch trên các host CLI thuần (`Claude`, `Codex`, `Copilot`, `agy` headless).
  2. Khắc phục đồng bộ `2` lỗi dây chuyền phát hiện sống trong phiên điều tra `2026-11-29-1210`: `extract_spawned_conversation_id` thiếu `result` trên Antigravity làm rỗng `sessions.json`, và `resolve_rel_in_project` không chuẩn hóa tiền tố `.tdq-worktrees/<slug>/<task>/` khiến ghi `docs/` trong worktree bị `P1 Zero-Downgrade Lock` chặn nhầm.
  3. Xử lý triệt để các nút thắt độ trễ Đợt 1 (Nhóm A: `archify-hash` Rust, đường băm `source_paths` lớn, vỏ Node cục bộ, lọc thông minh RTK, tối ưu `SessionStart`, bỏ bọc Caveman cho `lsp`) và Đợt 2 (Nhóm B: bộ đọc Antigravity trong `tdq_transcript.py` để tách giờ máy khỏi giờ chờ duyệt, `--dist=loadgroup` + `xdist_group` cô lập test tranh chấp CPU/file-lock, và `.graphifyignore` loại bỏ bản sao sinh tự động `plugins/tdq-workflow-agy/` cùng `docs/tdq/artifacts/`).
- **Trong phạm vi:**
  - **Nhóm A1 (Cầu nối UI `transcriptPath` & 2 lỗi dây chuyền — Rust + Python parity):**
    - `hooks/rust/tdq-dispatch/src/storage.rs`: mở rộng `TurnMeta` thêm `pending_ui_call` (tương thích ngược `#[serde(default)]`).
    - `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`: stash `pending_ui_call` ở `handle_ask_tool` khi host là Antigravity; chuẩn hóa cắt tiền tố `.tdq-worktrees/<slug>/<task>/` trong `resolve_rel_in_project`; bổ sung lazy-resolve trước khi kiểm `[TDQ:GIT]`/`[TDQ:APPROVE]` khi có `pending_ui_call`.
    - `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs`: đọc bước `GENERIC` từ `transcriptPath` (`transcript_full.jsonl` ưu tiên) khi thiếu `result`/`response`; ghi log chẩn đoán rõ cho `empty_qa`/`pending_deferred`; sửa `extract_spawned_conversation_id` đọc `transcriptPath` cho `invoke_subagent` trên AGY; tách unit test hợp đồng thật Antigravity (`hooks.md:248`, không `result`) khỏi hợp đồng Claude (`tool_response`).
    - `hooks/rust/tdq-dispatch/src/events/pre_invocation.rs`: lazy-resolve `pending_ui_call` từ `transcriptPath` ở đầu lượt kế tiếp và tiêu hủy ticket (anti-replay) khi khớp, đóng lượt, hoặc gặp `USER_INPUT` mới.
    - `hooks/scripts/prompt_context.py`, `hooks/scripts/search_observe.py`, `hooks/scripts/_common.py`: đồng bộ parity Python (đọc `transcriptPath` + quản lý `pending_ui_call` + sửa hint `[TDQ:APPROVE]`).
  - **Nhóm A2 (Thống nhất kênh UI-first 100% trên IDE, giữ CLI fallback):**
    - Cập nhật bộ kiểm thử luật gate chat, `tools/patches/gate_guidance.json`, `hooks/scripts/bash_gate.py`, `tools/patches/agy_hooks.py`, `skills/tdq-conventions/references/approval.md`, các mẫu gate trong `skills/tdq-{intake,spec,plan,build,check-status}/`, và đồng bộ sang `plugins/tdq-workflow-agy/skills/` qua `tools/patches/skills_and_agents.py`.
  - **Nhóm B1 (Tối ưu độ trễ nhanh — Rust & Python):**
    - `hooks/rust/tdq-dispatch/src/cli/ccr_hash.rs`: gắn `WalkBuilder::filter_entry` tỉa sớm `target/`, `.git/`, `.ruff_cache/`, `.pytest_cache/`, `node_modules/`, `.venv/`, `graphify-out/` trước `fs::canonicalize`, đồng thời hỗ trợ tham số danh sách tệp hoặc `--paths-file` cho `archify-hash`.
    - `scripts/archify_artifacts.py`: dùng đường nhanh Rust `archify-hash` (hoặc song song có giới hạn) khi `source_paths` lớn thay vì băm tuần tự Python.
    - `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`: nâng cấp `should_skip_rtk_rewrite` bỏ qua lệnh alias PowerShell không phải binary (`ls`, `dir`, `cat`, `gc`, `gci`, `gl`, `sl`, `select-string`, `sls`) và nhóm lệnh git đầu ra ngắn (`status`, `branch`, `switch`, `checkout`, `add`, `commit`, `merge`, `tag`, `rev-parse`, `remote`, `config`, `ls-remote`), chỉ để RTK rewrite lệnh đầu ra lớn (`pytest`, `cargo`, `git log`, `git diff`, `git show`, `rg`, `ruff`, `npm`, `pip`, ...).
    - `hooks/rust/tdq-dispatch/src/main.rs` & `hooks/rust/tdq-dispatch/src/events/session_start.rs` (hoặc fast-path trong `main.rs`): giảm độ trễ `SessionStart` khi trạng thái sạch/đã sẵn sàng (giữ nguyên đầu ra `HEAD` + `TDQ:GON` hợp đồng với `session_start.py`, fallback Python cho nhánh tự khởi tạo nền).
    - `scripts/caveman_config.py`: cập nhật mặc định `CAVEMAN_MCP_SERVERS = ("chrome-devtools", "tavily-primary")`, bỏ bọc `lsp` theo mặc định (vẫn hỗ trợ chỉ định thủ công `--servers`), kèm cập nhật `tools/install_agy_plugin.py` đảm bảo cài cục bộ luôn trỏ trực tiếp nhị phân `bin/tdq-dispatch.exe` và giữ cấu hình Caveman đã chọn lọc.
  - **Nhóm B2 (Tối ưu độ trễ sâu — Test `xdist`, Timing AGY, Graphify):**
    - `scripts/tdq_transcript.py` & `scripts/tdq_timing.py`: bổ sung parser Antigravity nhận diện phiên qua `_agy_dir_session(path)`, ghép dự án qua dấu vết `.tdq-runtime/turns-<sid>.jsonl` hoặc `turn-meta-<sid>.json` (không từ chối `missing_metadata` khi đã khớp phiên dự án), trích khoảng thời gian `tool` từ cặp `Created At:`/`Completed At:` trong bước `GENERIC` và mốc `api` từ bước `PLANNER_RESPONSE` (`created_at`), cung cấp `observed_union_seconds` thực trên Antigravity.
    - `scripts/tdq_test.py` cùng các nhóm kiểm thử runner, manifest và các ca tranh chấp (`test_setup_bundle_e2e`, `simulate_verify`, `measure_hook_latency`): nâng mặc định xdist từ `--dist=loadfile` sang `--dist=loadgroup`, gắn `@pytest.mark.xdist_group("serial_timing")` cho nhóm ca nhạy tranh chấp CPU/file-lock.
    - `.graphifyignore`: loại trừ `plugins/tdq-workflow-agy/` và `docs/tdq/artifacts/` khỏi `graphify extract . --code-only`, tái tạo `graphify-out/graph.json` gọn hơn và cập nhật kiểm chứng.
  - **Nhóm C (Nâng phiên bản `0.111.0`, Build 3 OS thật, Merge & Phát hành GitHub `origin`):**
    - Nâng đồng bộ `0.110.0` → `0.111.0` trên đủ `8` nguồn (`hooks/rust/tdq-dispatch/Cargo.toml`, `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `docs/tdq/.tdq-phat-hanh.json`, `scripts/tdq_rust_cli.py`, `tools/build_agy_plugin.py`, `tools/patches/__init__.py`, `tools/patches/agy_manifests.py`), cập nhật `CHANGELOG.md` (`<= 500` dòng), `README.md` (badge + số test thực), `README-Antigravity.md`, và làm mới Master Map `docs/architecture/` (`tdq_archify.py sync-master` → `current`).
    - Biên dịch & chạy `cargo test` cho `tdq-dispatch 0.111.0` trên `3` hệ điều hành thật: Windows x64 cục bộ (`bin/tdq-dispatch.exe`), Linux x86_64 musl qua SSH `ubuntu-100-95` (`bin/tdq-dispatch-linux-x86_64`) và macOS arm64 qua SSH `mbair` (`bin/tdq-dispatch-darwin-arm64`), xóa sạch `/tmp/tdq-build-0111*` trên máy SSH; chạy `tools/build_agy_plugin.py --allow-host-only-skew` (giữ bàn giao CI cho riêng `darwin-x64`) và cài đồng bộ vào `~/.gemini/config/plugins/tdq-workflow-agy/` (`tools/install_agy_plugin.py`).
    - Sau khi QC mức `full` đạt PASS và có xác nhận `[TDQ:GIT]` từ người dùng: commit sạch (không `Co-Authored-By:`), merge `--no-ff` nhánh `feat/fix-ui-gate-va-do-tre` vào `dev`, xóa nhánh tạm, xuất `main` và `release/antigravity`, gắn annotated tag `v0.111.0` trỏ `main`, `git push origin dev main release/antigravity v0.111.0` (đối chiếu `git ls-remote origin` khớp `4/4` ref), và tạo GitHub Release `v0.111.0` trên `TDQUOC/TDQ-Workflow-Antigravity` bằng `gh release create`.
- **NGOÀI phạm vi:** Không biên dịch chéo `tdq-dispatch-darwin-x64` cục bộ (giao lại cho CI `build-rust-hooks.yml` qua `--allow-host-only-skew`), tuyệt đối không đẩy nhánh/tag/release sang remote `upstream` ngoài `origin` (`TDQUOC/TDQ-Workflow-Antigravity`), và không thay đổi mã nguồn nội bộ của ứng dụng Google Antigravity IDE.

## 1b. Lộ trình

1. **Giai đoạn 1 — Cầu nối UI `transcriptPath` + 2 lỗi dây chuyền (Rust + Python parity):** Nâng `TurnMeta`, `handle_ask_tool`, `post_tool_use.rs`, `pre_invocation.rs`, `resolve_rel_in_project`, `prompt_context.py`, `search_observe.py` kèm bộ unit test hợp đồng thật Antigravity và parity test.
2. **Giai đoạn 2 — Thống nhất kênh UI-first 100% trên IDE:** Cập nhật bộ kiểm thử luật gate chat, `gate_guidance.json`, `bash_gate.py`, `agy_hooks.py`, `approval.md`, các skill gate trong `skills/` và biên dịch lại `plugins/tdq-workflow-agy/skills/`.
3. **Giai đoạn 3 — Tối ưu độ trễ Nhóm A (Quick wins):** Vá `WalkBuilder::filter_entry` + `--paths-file` trong `ccr_hash.rs`, nâng `archify_artifacts.py`, chọn lọc RTK trong `pre_tool_use.rs`, tối ưu `SessionStart` trong Rust và bỏ bọc `lsp` trong `caveman_config.py`.
4. **Giai đoạn 4 — Tối ưu độ trễ Nhóm B:** Bổ sung parser Antigravity cho `tdq_transcript.py`/`tdq_timing.py`, chuyển `tdq_test.py` sang `--dist=loadgroup` + gắn `xdist_group` cho các ca nhạy tranh chấp (`test_setup_bundle_e2e`, `test_setup_log_service`, `simulate_verify`, `measure_hook_latency`), tạo `.graphifyignore` và tái tạo `graphify-out/graph.json`.
5. **Giai đoạn 5 — Nâng `0.111.0`, Build 3 OS thật, đồng bộ cục bộ & QC mức `full`:** Đồng bộ `8` nguồn phiên bản, `CHANGELOG.md`/`README.md`/`README-Antigravity.md`, build `tdq-dispatch` Windows + Linux SSH + macOS SSH, cập nhật Graphify + Master Map `current`, cài đồng bộ `~/.gemini/config/plugins/tdq-workflow-agy/`, chạy `bench_latency.py --runs 5` đối chứng, `smoke-e2e`, `tron-bo`, `tdq-security-reviewer` và `tdq-qc-tester`.
6. **Giai đoạn 6 — Commit, Merge, Xuất nhánh & Phát hành GitHub (`origin`):** Hợp nhất `--no-ff` về `dev`, xuất `main` + `release/antigravity`, gắn tag `v0.111.0`, xin xác nhận `[TDQ:GIT]`, đẩy `4/4` ref lên `origin` và xuất bản GitHub Release `v0.111.0`.

## 2. Đầu ra cụ thể

- Nhị phân Rust mới `0.111.0` trên `3` hệ điều hành thật (`bin/tdq-dispatch.exe`, `bin/tdq-dispatch-linux-x86_64`, `bin/tdq-dispatch-darwin-arm64`) đều qua `cargo test`, tích hợp cầu nối `transcriptPath` cho `ask_question`, `extract_spawned_conversation_id`, `resolve_rel_in_project` chuẩn hóa worktree, `archify-hash` có `filter_entry`, lọc RTK thông minh và đường nhanh `SessionStart`.
- Đồng bộ phiên bản `0.111.0` tại `8/8` tệp nguồn, `CHANGELOG.md`, `README.md`, `README-Antigravity.md`, Master Map `docs/architecture/` (`current`) và gói biên dịch `plugins/tdq-workflow-agy/`.
- Nhánh Python đồng bộ (`hooks/scripts/{_common,prompt_context,search_observe,bash_gate}.py`), bộ patch (`tools/patches/{gate_guidance.json,agy_hooks.py}`), `skills/` & `plugins/tdq-workflow-agy/skills/`, và bộ kiểm thử luật gate thống nhất UI-first 100% trên IDE (giữ fallback CLI).
- Các tối ưu Python & hạ tầng: `scripts/archify_artifacts.py`, `scripts/caveman_config.py`, `scripts/tdq_transcript.py`, `scripts/tdq_timing.py`, `scripts/tdq_test.py`, đánh dấu `xdist_group` trên các bài test tranh chấp, `.graphifyignore` và `graphify-out/graph.json` mới.
- Plugin Antigravity cài đặt cục bộ tại `~/.gemini/config/plugins/tdq-workflow-agy/` khớp SHA-256 `3` chiều với nhị phân `0.111.0`, chạy trực tiếp `bin\tdq-dispatch.exe` và cấu hình Caveman đã bỏ bọc `lsp`.
- Phát hành đồng bộ trên `origin` (`TDQUOC/TDQ-Workflow-Antigravity`): merge `dev`, xuất `main` + `release/antigravity`, tag `v0.111.0`, `git ls-remote origin` khớp `4/4` ref và GitHub Release `v0.111.0` công khai.
- Báo cáo đo đối chứng trước–sau bằng `bench_latency.py`, biên bản `tdq-security-reviewer`, biên bản `tdq-qc-tester`, báo cáo Markdown và Archify HTML `current`.

## 2b. Ranh giới module

| Thành phần | Đường dẫn sở hữu | Ranh giới & Quy tắc giao tiếp |
|---|---|---|
| Rust Hook Dispatcher & CLI | `hooks/rust/tdq-dispatch/src/{main,storage}.rs`, `src/events/{pre_tool_use,post_tool_use,pre_invocation,session_start}.rs`, `src/cli/ccr_hash.rs` | Đọc `docs/tdq/state.json` (chỉ đọc), đọc `transcriptPath`/`transcript_full.jsonl` (chỉ đọc), chỉ ghi dữ liệu runtime vào `docs/tdq/.tdq-runtime/`; không gọi hay sửa `state.json` trực tiếp |
| Python Hook Fallback & Gate | `hooks/scripts/{_common,prompt_context,search_observe,bash_gate}.py` | Chỉ import `scripts/` (tuân thủ luật `docs/kien-truc.md`); parity 100% với Rust về schema `TurnMeta.pending_ui_call`, 4 anti-spoofing guards và `git push` safety |
| Patch & Sync AGY | `tools/patches/{gate_guidance.json,agy_hooks.py,skills_and_agents.py}`, `tools/build_agy_plugin.py`, `tools/install_agy_plugin.py` | Biên dịch từ nguồn `skills/` sang `plugins/tdq-workflow-agy/skills/`; giữ `hooks.json` nguồn portable đa OS, cài cục bộ ghi trực tiếp binary bản địa |
| Skills & Luật giao tiếp | `skills/tdq-conventions/references/approval.md`, `skills/tdq-{intake,spec,plan,build,check-status}/` | Mọi cổng duyệt ưu tiên `ask_question` / `AskUserQuestion` kèm khối fallback chat cho CLI không có UI |
| Archify, Caveman, Transcript, Test & Graphify | `scripts/{archify_artifacts,caveman_config,tdq_transcript,tdq_timing,tdq_test}.py`, `.graphifyignore` | Không import ngược `hooks/`; đọc-only với transcript ngoài workspace; logging mặc định bật qua `stderr` với ISO-8601 và tắt sạch `0` byte khi `TDQ_LOG=0` |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

Sơ đồ trực quan Trước → Sau được kết xuất tại [truoc-sau preview HTML](2026-11-29-1339-fix-ui-gate-va-do-tre-preview.html) (nguồn: `docs/tdq/artifacts/2026-11-29-1339-fix-ui-gate-va-do-tre/truoc-sau.archify.md`).

- **Luồng duyệt UI trên Antigravity (Sau khi sửa):**
  1. Model gọi `ask_question` → `PreToolUse` (`handle_ask_tool`) kiểm Guard 1–3, lưu `pending_ui_call(step_idx, tool_call_id, questions, pending_gate, captured_at)` vào `turn-meta-<sid>.json`, trả `allow`.
  2. Người dùng bấm nút trên hộp thoại → IDE ghi bước `type="GENERIC", status="DONE", step_index=step_idx` chứa `Created At: ...`, `Completed At: ...` và `\nA1: ...` vào `transcript.jsonl` / `transcript_full.jsonl`, rồi gọi `PostToolUse`.
  3. `PostToolUse` ưu tiên đọc `response`/`tool_response` (nhánh Claude); nếu thiếu trên Antigravity thì mở `transcriptPath` tra đúng `step_index == ticket.step_idx` (và kiểm `PLANNER_RESPONSE.tool_calls` khớp tên `ask_question`).
  4. Nếu tìm thấy bước `GENERIC` hoàn tất, bóc header thời gian, tách `^A(\d+):`, chạy qua `evaluate_ui_tool_approval` (đủ `4` anti-spoofing guards + cấm `--force`/`-f`), cấp `signal(via="ui")` hoặc `git_grants`, ghi log và xóa `pending_ui_call`.
  5. Nếu IDE flush trễ sau `PostToolUse`, `PostToolUse` giữ `pending_ui_call` và ghi log `ui pending_deferred`; ngay đầu `PreInvocation` kế tiếp hoặc đầu `PreToolUse` (`tdq_state.py approve`, `git push`, `edit_file`), bộ lazy-resolve thử đọc lại đúng `step_idx` một lần nữa rồi tiêu hủy ticket (nếu vẫn thiếu/lỗi/hủy → fail-closed `deny` + gợi ý rõ).
- **Luồng tối ưu độ trễ & telemetry:**
  - `archify-hash` tỉa thư mục build ngay trong `WalkBuilder::filter_entry`; `archify_artifacts.py` đẩy tập đường dẫn lớn sang Rust thay vì băm tuần tự Python.
  - `should_skip_rtk_rewrite` bỏ qua lệnh ngắn & alias PowerShell trước khi spawn `rtk.exe`; `caveman_config.py` bỏ bọc `lsp`; `SessionStart` chạy nhánh nhanh trên Rust khi project đã sẵn sàng.
  - `tdq_transcript.py` ghép phiên Antigravity qua thư mục `brain/<sid>/` + `.tdq-runtime/`, trích khoảng thời gian `tool` và `api`, trả `observed_union_seconds` thật cho `tdq_timing.py`.

## 3. Cách tiếp cận & lý do

1. **Chọn Phương án 1 (`transcriptPath` + `step_idx` Lazy-Resolve) thay vì Phương án 2 (`MCP Apps ui://`):** Tái sử dụng trọn vẹn bộ máy Rust/Python và `4` anti-spoofing guards đã kiểm chứng parity, không phải đục ngoại lệ Guard 1 (`mcp_wrapper`), không cần phát sinh thêm server MCP mới hay phá vỡ tính di động trên Claude/CLI.
2. **Neo 1-1 theo `step_index == ticket.step_idx` thay vì quét lỏng `step_index > step_idx`:** Thực nghiệm `QC-I3` ở `2026-11-29-1210` chỉ ra mọi kết quả tool trên Antigravity đều mang `type="GENERIC"`. Neo chặt theo `step_idx` đã ghi ở `PreToolUse` kết hợp xác nhận `PLANNER_RESPONSE.tool_calls` và `status == "DONE"` loại bỏ hoàn toàn nguy cơ nhận nhầm văn bản `\nA1:` từ `read_file` hay `run_command` kế tiếp.
3. **Giữ `hooks.json` nguồn portable đa OS, dùng binary trực tiếp lúc cài cục bộ:** Bộ kiểm định đóng gói plugin đa OS (Windows/Linux/macOS) cần một tệp `plugins/tdq-workflow-agy/hooks.json` chạy được trên cả 3 hệ điều hành; còn `install_agy_plugin.py` đã chuyển hẳn sang binary trực tiếp trên máy đích (tiết kiệm ~60 ms/hook mà không làm gãy bản phân phối Linux/macOS).
4. **Dùng `.graphifyignore` thay vì vá thư viện ngoài `graphify`:** Tận dụng cơ chế đọc `.graphifyignore` gốc của `graphify/detect.py:1253-1280` để loại bỏ bản sao `plugins/tdq-workflow-agy/` và `docs/tdq/artifacts/`, sạch sẽ và bền vững qua các bản nâng cấp `graphify`.
5. **Chuyển `--dist=loadfile` sang `--dist=loadgroup` trong `tdq_test.py`:** `pytest-xdist` chỉ tôn trọng `@pytest.mark.xdist_group(...)` dưới chế độ `loadgroup`, giúp cô lập chính xác các bài test nhạy CPU/file-lock mà vẫn giữ song song tối đa cho hơn `5,100` bài test còn lại.

## 3b. Năng lực & công cụ

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| tdq-intake | plugin:tdq-workflow-agy | NỀN | Mở yêu cầu, khảo sát 3 chiều & phỏng vấn |
| tdq-conventions | plugin:tdq-workflow-agy | NỀN | Quy ước giao tiếp, git, state & workinglog |
| tdq-spec | plugin:tdq-workflow-agy | NỀN | Viết đặc tả & kết xuất Archify preview |
| tdq-plan | plugin:tdq-workflow-agy | NỀN | Lập kế hoạch task Red → Green & hợp đồng |
| tdq-build | plugin:tdq-workflow-agy | NỀN | Thực thi đa wave, QC & báo cáo hoàn tất |
| tdq-setup | plugin:tdq-workflow-agy | NỀN | Kiểm tra LSP & đồng bộ công cụ tìm kiếm |
| agy-customizations | built-in context | DÙNG | Khóa hợp đồng `PostToolUse` (`hooks.md:248`) và cấu hình plugin AGY |
| antigravity-guide | built-in context | DÙNG | Đối chiếu schema `transcript.jsonl`, `ask_question` và CLI `agy` |
| Đã xét 62 skill khác | user/plugin/built-in | KHÔNG | khác lĩnh vực |

- **Công cụ thi hành & kiểm chứng:** Rust `cargo test` / `cargo build --release` (`x86_64-pc-windows-msvc`), `tdq-workflow-agy_lsp` (`rust-analyzer`), `scripts/tdq_test.py` (`vung-cham`, `smoke-e2e`, `tron-bo`), `tools/build_agy_plugin.py --allow-host-only-skew`, `tools/install_agy_plugin.py`, `bench_latency.py --runs 5`, `scripts/i18n_check.py`, `scripts/doc_lint.py`, `scripts/tdq_meta_gate.py`, `scripts/tdq_archify.py`.

## 3c. Giải thuật & Xử lý cốt lõi

### 1. Schema `TurnMeta.pending_ui_call` & Cầu nối đọc `transcriptPath`

```json
{
  "pending_ui_call": {
    "step_idx": 37884,
    "tool_call_id": "call_abc",
    "tool_name": "ask_question",
    "questions": [{"question": "...", "options": ["..."], "is_multi_select": false}],
    "pending_gate": "spec",
    "captured_at": "2026-11-29T05:21:10Z"
  }
}
```

- **Trích bước `GENERIC` an toàn (`read_agy_transcript_step(transcript_path, step_idx, expected_tool)`):**
  1. Ưu tiên mở `transcript_full.jsonl` cùng thư mục với `transcript_path` nếu tồn tại, ngược lại dùng `transcript_path`. Chỉ đọc phần đuôi tối đa `512 KB` (hoặc quét ngược dòng cuối) để đảm bảo độ trễ `< 5 ms` ngay cả khi log dài `40,000` dòng.
  2. Kiểm tra điều kiện khóa: tìm bản ghi có `step_index == step_idx`, `type == "GENERIC"`, `status == "DONE"`, `error` rỗng/không có. Nếu tồn tại bước `PLANNER_RESPONSE` ngay trước `step_idx` có mảng `tool_calls`, đối chiếu có lời gọi `name == "ask_question"` hoặc `"ask_user_question"` (bảo vệ bổ sung chống gắn nhầm step của tool khác; nếu `tool_calls` bị cắt gọn trong bản rút gọn, giữ kiểm chứng chặt `step_index == step_idx` + định dạng `^A(\d+):` + khớp đúng `ticket.questions.len()`).
  3. Cắt bỏ các dòng header đầu `Created At:` và `Completed At:` lặp lại ở đầu `content`; giữ phần thân còn lại làm `raw_answer_text` và yêu cầu khớp `^A1:` (đủ `A1..An` theo số lượng `questions` đã lưu, hoặc fail-closed trả `None` nếu hủy/rỗng).
  4. Chuyển `(ticket.questions, raw_answer_text)` vào đúng chuỗi kiểm định `extract_ui_answer_pairs` → `validate_ui_call_context` → `evaluate_ui_tool_approval` (`4` anti-spoofing guards + `git push` safety).
  5. **Vòng đời chống replay:** Xóa `pending_ui_call = None` ngay khi: (a) đã giải mã xong bước `step_idx` (dù được duyệt hay bị guard từ chối), (b) `Stop` đặt `turn_closed = true`, (c) `PreInvocation` phát hiện `USER_INPUT` chat mới, hoặc (d) ticket quá hạn (`> 30` phút kể từ `captured_at`).
- **Tương tự cho `extract_spawned_conversation_id`:** Khi `PostToolUse(invoke_subagent)` trên Antigravity thiếu `result`/`response`, đọc bước `step_index == step_idx` trong `transcriptPath` (đuôi `512 KB`) để tách `"conversationId": "<uuid>"` và ghi vào `sessions.json`.
- **Chuẩn hóa `resolve_rel_in_project` (`pre_tool_use.rs:138-157`):** Sau khi tính đường dẫn tương đối `rel` so với `workspace_root`, nếu `rel` bắt đầu bằng `.tdq-worktrees/<slug>/<task>/`, tách phần đường dẫn nội bộ sau `<task>/` để đánh giá `in_docs` và các luật theo vị trí tệp mà vẫn giữ ranh giới bên trong repo.

### 2. Bộ lọc RTK thông minh, `SessionStart` nhanh & Caveman chọn lọc

- **Lọc RTK (`should_skip_rtk_rewrite` trong `pre_tool_use.rs`):**
  - Mở rộng `is_non_rtk_builtin` thêm các alias PowerShell phổ biến trên Windows (`ls`, `dir`, `cat`, `gc`, `gci`, `gl`, `sl`, `select-string`, `sls`, `get-content`, `get-childitem`, `where-object`, `foreach-object`).
  - Với nhánh `git <subcmd>`: bỏ qua RTK nếu `<subcmd>` nằm trong tập lệnh đầu ra ngắn hoặc thao tác trạng thái (`status`, `branch`, `switch`, `checkout`, `add`, `commit`, `merge`, `rebase`, `cherry-pick`, `tag`, `rev-parse`, `remote`, `config`, `ls-remote`, `stash`, `restore`, `reset`, `clean`, `push`, `pull`, `fetch`, `worktree`, `init`). Vẫn cho RTK rewrite nhóm lệnh nhiều chữ (`git log`, `git diff`, `git show`, `pytest`, `cargo`, `ruff`, `rg`, `grep`, `find`, `npm`, `pnpm`, `yarn`, `pip`).
- **Tối ưu `archify-hash` (`ccr_hash.rs:381-397` & `archify_artifacts.py:429-435`):**
  - Thêm `.filter_entry(|entry| !is_archify_excluded_dir(entry))` ngay trên `WalkBuilder` để không bao giờ bước chân vào `target/`, `.git/`, `.ruff_cache/`, `.pytest_cache/`, `node_modules/`, `.venv/`, `graphify-out/`, `.tdq-worktrees/`.
  - Hỗ trợ tùy chọn `--paths-file <path>` (hoặc stdin/danh sách đường dẫn) cho `tdq-dispatch cli archify-hash`, để `archify_artifacts.source_fingerprint()` đẩy các manifest lớn (`> 50` đường dẫn explicit như `1,113` tệp của report) sang Rust SHA-256 thay vì băm tuần tự Python.
- **Đường nhanh `SessionStart` (`main.rs` & `events/session_start.rs`):**
  - Kiểm tra điều kiện fast-path trên Rust: project có `.git`, không cần khởi chạy nền `tdq_setup.py --nen` (đọc stamp `.tdq-san-sang.json` còn hạn hoặc không cần sửa), không bị thiếu shim `python3` trên Windows cần cảnh báo đặc biệt. Nếu đủ điều kiện fast-path, Rust trực tiếp xuất khối `HEAD` (`RULE` + `render_next` tương đương + trạng thái `graphify`) và khối `TDQ:GON` (đọc `skills/tdq-build/references/rules/chung.md` lọc theo `muc_gat`) rồi ghi `already_reminded` — giảm từ `~220 ms` xuống `< 40 ms`. Bất kỳ trường hợp ngoại lệ nào (chưa có stamp sẵn sàng, cần spawn `tdq_setup.py --nen`, cấu hình đặc biệt) đều `DelegatePython` nguyên vẹn sang `session_start.py`.
- **Caveman chọn lọc (`scripts/caveman_config.py`):**
  - Đặt `CAVEMAN_MCP_SERVERS = ("chrome-devtools", "tavily-primary")` (loại `"lsp"` khỏi danh sách bọc mặc định). Khi gọi `enable` / `sync`, tháo vỏ bọc Caveman khỏi `lsp` nếu đang bọc mặc định, giữ `chrome-devtools` và `tavily-primary`; hỗ trợ flag tường minh nếu user muốn bọc thêm server khác.

### 3. Telemetry Antigravity (`tdq_transcript.py`), `xdist_group` (`tdq_test.py`) & `.graphifyignore`

- **Parser Antigravity trong `scripts/tdq_transcript.py`:**
  1. Bổ sung `AGY_TYPES` nhận diện `PLANNER_RESPONSE`, `GENERIC`, `USER_INPUT`, `SYSTEM_MESSAGE`, `TOOL_RESPONSE`.
  2. Gán phiên từ `_agy_dir_session(path)` khi dòng JSONL không có `conversation_id`.
  3. Gán `project` từ tập phiên đã ghi nhận trong `<project>/docs/tdq/.tdq-runtime/` (`turn-meta-<sid>.json`, `turns-<sid>.jsonl`, `sessions.json`) hoặc từ `workspace_root` nếu có trong bản ghi; nhờ đó khi phiên thuộc đúng dự án đang xét, `_select_source` không từ chối oan bằng `missing_metadata`.
  4. Bổ sung `_read_antigravity(record, source)`:
     - Với `type == "GENERIC"` và `content` chứa cặp dòng `Created At: <iso>` / `Completed At: <iso>` hợp lệ → ghi 2 mark `("tool", "start", f"step:{step_index}", start_at)` và `("tool", "end", f"step:{step_index}", end_at)` (bỏ qua bước `ask_question` vì đó là thời gian chờ người dùng bấm hộp thoại — phân biệt bằng việc thân đáp án bắt đầu `^A1:` sau header!).
     - Với `type == "PLANNER_RESPONSE"` có `created_at` → ghi mốc `api` nhẹ (hoặc khoảng giữa bước trước và `PLANNER_RESPONSE` hoàn tất nếu có cặp mốc hợp lệ), tính đúng `tool_call_seconds` và `observed_union_seconds` không trộn thời gian người dùng ngồi đọc/duyệt!
- **Cô lập test tranh chấp trong `scripts/tdq_test.py`:**
  - Đổi mặc định `tdq_test.py:1124` và kiểm tra đối chiếu `:1155` sang `--dist=loadgroup` (giữ hỗ trợ cờ CLI `--dist` cho mọi giá trị). Cập nhật đồng bộ các kiểm thử khẳng định cờ dist mặc định ở runner và manifest.
  - Gắn `@pytest.mark.xdist_group("serial_timing")` lên các test hay tranh chấp CPU/IO dưới xdist (`test_setup_bundle_e2e`, `simulate_verify` T4, `measure_hook_latency`) và khai báo marker `xdist_group` chuẩn trong `pytest.ini` để không phát sinh cảnh báo `PytestUnknownMarkWarning`.
- **Thu gọn Graphify (`.graphifyignore`):**
  - Tạo `.graphifyignore` ở gốc repo chứa `plugins/tdq-workflow-agy/` và `docs/tdq/artifacts/`, rồi chạy `graphify update . --force` (hoặc `graphify extract . --code-only`) để cắt bỏ các bản sao sinh tự động khỏi `graphify-out/graph.json`.

## 3d. Mental Model cho Fresher Dev

Hãy hình dung toàn bộ phiên sửa này như **hai việc sửa nhà rõ ràng**:
- **Việc 1 (Nối lại chuông cửa UI):** Trước đây khi bạn bấm nút đồng ý trên hộp thoại `ask_question`, Antigravity vẫn rung chuông báo `PostToolUse` nhưng không đưa tờ giấy ghi đáp án vào phong bì, khiến bảo vệ TDQ tưởng bạn chưa bấm và mời bạn quay lại chat. Nay ta bảo vệ nhớ trước câu hỏi ở bước `PreToolUse` kèm số thứ tự `step_idx`, rồi đọc thẳng đúng dòng `step_idx` mà Antigravity đã ghi vào sổ `transcript.jsonl`, sau đó vẫn soi qua đủ 4 chốt chống giả mạo trước khi mở cửa.
- **Việc 2 (Gỡ 5 cục tạ làm chậm máy):** Cắt lối đi vòng khiến Rust chui vào `target/` và `.git/` khi băm tệp; thôi không gọi RTK dịch lại mấy lệnh git ngắn hay lệnh `ls` trên PowerShell; gỡ lớp bọc proxy khỏi `lsp` vốn đã gọn; bỏ quét trùng bản sao plugin trong Graphify; cho nhóm bài test đo tốc độ chạy tách riêng bằng `loadgroup` để khỏi dẫm chân nhau; và dạy đồng hồ timing đọc giờ làm việc thật từ nhật ký Antigravity để không tính nhầm giờ bạn đi ngủ vào tốc độ máy.

## 4. Yêu cầu bắt buộc

1. **Khi** người dùng chọn lựa chọn hợp lệ trên `ask_question` cho bất kỳ cổng nào (`spec`, `plan`, `quick`, `mode`, `git push`) trên Antigravity IDE (với `PostToolUse` stdin theo chuẩn `hooks.md:248` không có `result`), **hệ thống phải** giải mã đúng bước `GENERIC` khớp `step_idx` từ `transcriptPath` và cấp tín hiệu `signal(via="ui")` hoặc `git_grants=["push"]` qua cả đường `PostToolUse` lẫn Lazy-Resolve tại `PreInvocation`/`PreToolUse`.
2. **Khi** phát hiện bất kỳ điều kiện giả mạo nào trong 4 chốt bảo mật (`mcp_wrapper`/`call_mcp_tool`, `subagent`, `turn_closed`, hoặc chữ tự nhập `Other` chứa phủ định/lệch cổng/cờ `--force`/`-f`) hoặc bước `GENERIC` bị hủy/lỗi/chưa khớp `step_idx`, **hệ thống phải** từ chối fail-closed, tiêu hủy ticket hết hạn/đã dùng và ghi log chẩn đoán có dấu thời gian ISO-8601.
3. **Khi** chạy trên host không có hộp thoại UI (Claude CLI, Codex CLI, Copilot CLI, `agy` headless), **hệ thống phải** giữ nguyên đường xác nhận bằng tin nhắn chat (`UserPromptSubmit`/`PreInvocation`) và đường `tool_response` của Claude không thoái hóa.
4. **Khi** `subagent` chạy trong worktree `.tdq-worktrees/<slug>/<task>/` của request `investigate` và ghi tệp trong `docs/`, **hệ thống phải** ghi nhận đúng ID subagent vào `sessions.json` và nhận diện đúng `in_docs == true` (không chặn nhầm `[TDQ:APPROVE]` `P1 Zero-Downgrade Lock`).
5. **Khi** chạy `tdq-dispatch cli archify-hash` trên repo này, **hệ thống phải** tỉa `target/`, `.git/`, `.ruff_cache/`, `.pytest_cache/`, `node_modules/`, `.venv/`, `graphify-out/` ngay ở `WalkBuilder::filter_entry` và đạt trung vị `< 400 ms` (giảm `>= 85%` so với mốc `3,006.05 ms` đo trước).
6. **Khi** chạy lệnh shell ngắn (`git status`, `git branch`, `git add`, `git commit`, `ls`, `dir`, `cat`) trên Windows, **hệ thống phải** bỏ qua `rtk rewrite` (`0` lần spawn `rtk.exe`, không làm gãy alias PowerShell `ls`), trong khi vẫn giữ RTK cho các lệnh output dài (`pytest`, `cargo`, `git log`, `git diff`).
7. **Khi** kích hoạt `caveman_config.py` mặc định, **hệ thống phải** chỉ bọc `chrome-devtools` và `tavily-primary`, không bọc `lsp`.
8. **Khi** chạy `tdq_timing.py show` trên phiên Antigravity có bước `GENERIC` kèm `Created At:`/`Completed At:`, **hệ thống phải** không trả lỗi `missing_metadata` và tính được `tool_call_seconds` / `observed_union_seconds` thực (không cộng thời gian chờ người dùng ở `ask_question`).
9. **Mọi mã nguồn mới hoặc mở rộng** phải tuân thủ `TDQ:GON` (hàm `<= 50` dòng, UTF-8 I/O, log `stderr` kèm ISO-8601 tắt sạch `0` byte khi `TDQ_LOG=0`, không có `Co-Authored-By:` hay ký tự cấm, `i18n_check.py` `0` lỗi).

## 5. Ràng buộc & rủi ro

- **Ràng buộc kiến trúc phải giữ (nguyên văn từ `docs/kien-truc.md`):**
  - `hooks/` được gọi `scripts/`; `scripts/` **không** được import `hooks/` — áp dụng cho mọi thay đổi ở `hooks/scripts/` và `scripts/`.
  - Chỉ `scripts/tdq_state.py` được ghi `docs/tdq/state.json`; mọi nơi khác chỉ đọc qua CLI hoặc đọc read-only — áp dụng cho Rust `tdq-dispatch` và Python hooks.
  - File code MỚI bắt buộc nằm trong `scripts/` hoặc `hooks/` (trừ `.graphifyignore` cấu hình ở gốc repo và test trong `tests/`).
  - `tests/` gọi được vào mọi tầng; không tầng nào được import `tests/`.
- **Ràng buộc đóng gói Windows (`tools/build_agy_plugin.py`):**
  - Chép `hooks/rust/tdq-dispatch/target/release/tdq-dispatch.exe` sang `bin/tdq-dispatch.exe` trước khi chạy `tools/build_agy_plugin.py --allow-host-only-skew` và `tools/install_agy_plugin.py`.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Đọc nhầm step `GENERIC` của tool khác (`read_file` in chữ `A1:`) | Mở cổng giả mạo nếu kẻ xấu tạo file chứa `A1: duyệt spec` | Bắt buộc khớp chính xác `step_index == ticket.step_idx`, `status == "DONE"`, kiểm tra `PLANNER_RESPONSE.tool_calls` và khóa vùng `.gemini/antigravity/brain/*/logs/**` không cho tool ghi |
| Đọc `transcript.jsonl` dung lượng lớn (`> 30 MB`) làm chậm `PostToolUse`/`PreInvocation` | Tăng độ trễ mỗi lượt vượt `50 ms` | Chỉ seek và đọc cửa sổ đuôi tối đa `512 KB` từ cuối tệp (`SeekFrom::End`), đo kiểm chứng `median < 30 ms` bằng `bench_latency.py` |
| Thay đổi `SessionStart` Rust làm lệch định dạng `HEAD`/`TDQ:GON` so với `session_start.py` | Gãy các kiểm thử khởi đầu phiên hoặc thiếu cảnh báo nền | Giữ nguyên định dạng chuỗi đầu ra, viết parity test so khớp Rust vs Python và fallback `DelegatePython` cho mọi nhánh cần khởi tạo nền |
| Đổi luật kiểm gate chat và các skill gate làm vi phạm `token_budget` hoặc `i18n_check` | Trượt `tdq_meta_gate` / `khoa-token` | Giữ văn phong gọn, chạy `i18n_check.py`, `doc_lint.py` và cập nhật `token_budget` qua `tdq_finish.py` |
| Đổi `tdq_test.py` sang `--dist=loadgroup` làm gãy các kiểm thử cũ assert cứng `--dist=loadfile` | Fail các kiểm thử runner và manifest | Cập nhật đồng bộ các assert liên quan và kiểm chứng `tron-bo` đạt xanh không cần rerun solo |
| Parser Antigravity trong `tdq_transcript.py` cộng nhầm thời gian chờ user ở `ask_question` vào `tool_call_seconds` | Sai lệch số liệu `observed_union_seconds` | Loại trừ các bước `GENERIC` là đáp án `ask_question` (thân bắt đầu `^A1:` sau header `Created At:/Completed At:`) khỏi `tool_call_seconds` |

## 6. QC & Definition of Done

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước (mốc `2026-11-29-1210`) | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Cầu nối `ask_question` qua `transcriptPath` trên Rust & Python parity | Payload `PostToolUse` chuẩn `hooks.md:248` (không `result`) + `transcript.jsonl` bước `GENERIC` mở được cả `5` cổng (`spec`, `plan`, `quick`, `mode`, `git push`) qua cả đường trực tiếp lẫn Lazy-Resolve; `empty_qa`/`pending_deferred` luôn ghi log | `0/5` cổng mở được với payload chuẩn `hooks.md` (`empty_qa` im lặng, `ui_count=0`) | Kiểm lại cửa sổ seek đuôi `512 KB`, khớp `step_index` và cập nhật `lech add` nếu schema IDE khác dự kiến |
| Q2 | Bảo toàn `4` anti-spoofing guards + `git push` safety + chống replay & 2 lỗi dây chuyền | Từ chối `100%` ca spoof (`mcp_wrapper`, `subagent`, `turn_closed`, `Other` phủ định, lệch cổng, `--force`, replay ticket, step `read_file` giả `A1:`); `extract_spawned_conversation_id` ghi đúng `sessions.json` từ `transcriptPath`; `resolve_rel_in_project` nhận đúng `in_docs=true` trong `.tdq-worktrees/` | `0/1` ca `extract_spawned_conversation_id` AGY hoạt động; worktree `T2.1` bị chặn nhầm `P1 Zero-Downgrade` | Siết kiểm tra ở `validate_ui_call_context`, `read_agy_transcript_step`, `resolve_rel_in_project` rồi chạy lại test bảo mật |
| Q3 | Thống nhất `100%` kênh UI-first trên IDE (giữ CLI fallback) | Bộ kiểm thử luật gate chat xanh với chuẩn UI-first; `gate_guidance.json`, `bash_gate.py`, `prompt_context.py`, `agy_hooks.py`, `approval.md` và `plugins/tdq-workflow-agy/skills/` không còn ép quay về chat trên IDE; `i18n_check.py` & `doc_lint.py` `0` lỗi | `DUOC_NHAC` chỉ cho 2 file; `gate_guidance.json` & `bash_gate.py` ép quay về chat | Quét lại bằng `rg` các cụm ép chat cũ, đồng bộ lại qua `skills_and_agents.py` |
| Q4 | Tăng tốc `archify-hash` Rust & `archify_artifacts.py` | `bench_latency.py --runs 5`: `archify_rust_cli_hash` median `< 400 ms` (giảm `>= 85%`) và `archify_verify_report` (`1,113` tệp) giảm rõ rệt so với mốc `833.01 ms`, kết quả băm khớp `100%` | `archify_rust_cli_hash` `3,006.05 ms` (chậm hơn Python `3.61x`); `archify_verify_report` `833.01 ms` | Kiểm tra hàm lọc `filter_entry` còn sót thư mục ẩn nào không, đo lại bằng `bench_latency.py` |
| Q5 | Lọc thông minh RTK, `SessionStart` nhanh & Caveman bỏ bọc `lsp` | `git status` & `ls` không gọi `rtk rewrite` (`hook_rust_pretool_bash_rtk` trên `git status` giảm về `~20 ms`, `pytest`/`git diff` vẫn được RTK rewrite); `SessionStart` fast-path giảm rõ rệt (`< 80 ms` trên sandbox sẵn sàng); `CAVEMAN_MCP_SERVERS` mặc định là `("chrome-devtools", "tavily-primary")` (bỏ `lsp`) | `git status` tốn `72.46 ms` ở hook + `111.77 ms` thực thi; `ls` lỗi trên Windows; `SessionStart` `220.68 ms`; Caveman bọc cả `lsp` (`221.77 ms`) | Giữ nhánh fallback Python ở `SessionStart` nếu parity lệch; điều chỉnh danh sách bỏ qua RTK và ghi `lech add` |
| Q6 | Telemetry Antigravity trong `tdq_transcript.py` & `tdq_timing.py` | Chạy `tdq_timing.py show` trên phiên Antigravity có `transcript.jsonl` thật không bị từ chối `missing_metadata` và trả về `observed_union_seconds > 0` (đã loại trừ thời gian chờ ở `ask_question`) | `47/47` request Antigravity có `observed_union_seconds = null`, log `missing_metadata` | Kiểm lại ánh xạ `sid -> project` từ `.tdq-runtime/` và bổ sung unit test cho trường hợp thiếu `.tdq-runtime/` |
| Q7 | Cô lập test tranh chấp `--dist=loadgroup` & thu gọn Graphify | `tdq_test.py` dùng `--dist=loadgroup`, `tron-bo` chạy xanh `100%` không phải rerun solo vì flake xdist; `.graphifyignore` loại `plugins/tdq-workflow-agy/` & `docs/tdq/artifacts/`, `graphify-out/graph.json` giảm kích thước rõ rệt (`< 9 MB`) và `graphify_query_readonly` giảm độ trễ | `tron-bo` thường flake `1–2` ca cần chạy solo; `graph.json` nặng `14.98 MB` (`10,439` node, query `1,135.40 ms`) | Bổ sung `xdist_group` cho bài test mới phát sinh tranh chấp nếu có, đo lại `graph.json` |
| Q8 | Build 3 OS thật (`0.111.0`), cài đồng bộ cục bộ & kiểm định `muc_qc = full` | `cargo test` xanh `100%` trên Windows, Linux SSH (`ubuntu-100-95`) và macOS SSH (`mbair`); SHA-256 khớp `3` chiều giữa `bin/`, `plugins/tdq-workflow-agy/bin/` và `~/.gemini/config/plugins/tdq-workflow-agy/` (hooks cục bộ trỏ trực tiếp binary, Caveman bỏ bọc `lsp`, `agy plugin validate` `0` lỗi); `smoke-e2e` + `tron-bo` xanh `100%`, `tdq-security-reviewer` CLEAN, `tdq-qc-tester` PASS, `bench_latency.py --runs 5` xác nhận cải thiện thực tế | Nhị phân `v0.110.0` hiện hành còn đủ các lỗi đã nêu | Khắc phục lỗi build/parity phát sinh, dọn `/tmp` trên máy SSH, cài lại bằng `install_agy_plugin.py` và chạy lại QC |
| Q9 | Đồng bộ phiên bản `0.111.0`, Master Map `current` & tài liệu phát hành | Đủ `8/8` nguồn version mang `0.111.0`; `tdq_archify.py status` = `current` (`0` lý do `stale`); `CHANGELOG.md` có mục `0.111.0` (`<= 500` dòng); `README.md` & `README-Antigravity.md` khớp số test thực và phiên bản `0.111.0`; `tdq_meta_gate.py --all --check-cli` PASS | Mốc hiện tại là `0.110.0` | Rà soát lại danh sách `8` tệp version, chạy lại `sync-master` và `doc_lint.py` |
| Q10 | Commit, merge `dev`, xuất nhánh release, push `origin` & GitHub Release `v0.111.0` | Sau xác nhận `[TDQ:GIT]` từ người dùng: `feat/fix-ui-gate-va-do-tre` merge `--no-ff` vào `dev` và xóa nhánh tạm (`0` `Co-Authored-By:`); xuất `main` + `release/antigravity`, gắn annotated tag `v0.111.0` trỏ `main`; `git ls-remote origin` khớp `4/4` ref (`dev`, `main`, `release/antigravity`, `refs/tags/v0.111.0`); tạo công khai GitHub Release `v0.111.0` trên `TDQUOC/TDQ-Workflow-Antigravity` (không chạm `upstream`) | `origin` đang ở `v0.110.0` | Kiểm lại `git remote -v` chỉ trỏ `origin`, dừng chờ xác nhận `[TDQ:GIT]` trước khi push |

- **Definition of Done (`muc_qc = full`):**
  1. Đủ `10` hạng mục kiểm (`Q1`–`Q10`) đều đạt điều kiện PASS.
  2. Toàn bộ `cargo test` trên `3` hệ điều hành thật, `smoke-e2e --changed`, `tron-bo`, `run_full_verification.py`, `i18n_check.py`, `doc_lint.py` và `tdq_meta_gate.py --all --check-cli` đều xanh sau lần sửa mã cuối cùng.
  3. Kiểm toán bảo mật độc lập (`tdq-security-reviewer`) đạt CLEAN và kiểm định độc lập (`tdq-qc-tester`) đạt PASS.
  4. Xuất báo cáo hoàn tất Markdown + Archify HTML (`current`), cập nhật `docs/workinglog/YYYY-MM-DD.md`, đối chứng `bench_latency.py --runs 5`, sau đó xin xác nhận `[TDQ:GIT]` để đẩy `4/4` ref lên `origin` và phát hành GitHub Release `v0.111.0`.

## 7. Câu hỏi còn mở

Không có câu hỏi còn mở.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-29-1339-fix-ui-gate-va-do-tre-preview.manifest.json -->
<!-- manifest_digest: c00fafd63c74d4ef106f3ad05328b5b5d864b48d3c2319e8fd551eb68b1adbfe -->
<!-- tdq-archify-binding:end -->