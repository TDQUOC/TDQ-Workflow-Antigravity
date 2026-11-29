# Brief — Xử lý triệt để lỗi duyệt UI `ask_question`, lệch kênh UI/chat và tối ưu độ trễ (Đợt 1 + Đợt 2)

Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

- Mã yêu cầu: `2026-11-29-1339-fix-ui-gate-va-do-tre`
- Nhánh: `feat/fix-ui-gate-va-do-tre` (từ `dev@3d8ea387`)
- Tuyến: `full` (`work_kind=build`, `domain_id=code-build`, `loai_request=feat`)
- Tham chiếu điều tra nền: `docs/tdq/reports/2026-11-29-1210-loi-duyet-ui-va-cham.md`, `docs/tdq/research/2026-11-29-1210-loi-duyet-ui-va-cham.md`, `docs/tdq/qc/2026-11-29-1210-loi-duyet-ui-va-cham.md`

## Nguyên văn

> đóng request cũ mở 1 request xử lí cả 2 đợt trong cùng 1 request xử lí triệt đẻ giúp tôi

*(Kế thừa toàn bộ bộ đề xuất Gói 1 + Gói 2 Nhóm A + Gói 2 Nhóm B từ cuộc điều tra `2026-11-29-1210-loi-duyet-ui-va-cham` đã đóng và gộp vào `dev`.)*

## Hiểu & kiến thức

### 1. Kiểm kê skill (`B0`)

| Skill | Nguồn | Phán quyết | Ghi chú |
|---|---|---|---|
| `tdq-intake`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-conventions` | `plugin:tdq-workflow-agy` | DÙNG | Pipeline bắt buộc cho request `full` `code-build` |
| `agy-customizations` | built-in context | DÙNG | Khóa hợp đồng hook Antigravity (`hooks.md:248`, `plugins.md`) khi sửa Rust + `hooks.json` |
| `antigravity-guide` | built-in context | DÙNG | Đối chiếu hành vi `ask_question`, `transcript.jsonl`, CLI `agy` fallback |
| `tdq-setup`, `tdq-status`, `tdq-check-status`, `tdq-lean`, `tdq-browser-*`, `chrome-devtools`, `gdocs`/`gdrive`/`gsheets`/`gslides`, `gemini-*`, `frontend-design`, `illustrator-preflight`, `9router-image`, `cdesktop`, `a11y-*`, `cookie-*`, `debug-optimize-lcp`, `memory-leak-*`, `troubleshooting`, `automation`, `conversations`, `generative_ui`, `mcp-app-development`, `migrate-*`, `plugin`, `run-workflow`, `swarm_*`, `ui-plugin-navigation` | disk & built-in | BỎ QUA | Ngoài phạm vi sửa hook Rust/Python, skill gate và tối ưu độ trễ cục bộ |

### 2. Khảo sát 3 chiều (LSP + Grep + Graphify)

| Tầng | Truy vấn thực tế | Phát hiện cốt lõi cho thiết kế |
|---|---|---|
| **LSP (`tdq-workflow-agy_lsp`)** | `start_lsp(rust, hooks/rust/tdq-dispatch)` + `find_symbol("parse_response_value")` + `find_symbol("TurnMeta")` | Xác nhận `src/events.parse_response_value` và `tdq-dispatch/src.TurnMeta` sẵn sàng cho sửa mã an toàn |
| **Grep + Đọc trực tiếp** | `pre_tool_use.rs:138-157,1394-1510,1771,1796-1799,2102-2117`, `post_tool_use.rs:139-164,292-314,809-812`, `storage.rs:278-292`, `main.rs:251`, `session_start.py:1-100`, `tdq_transcript.py:250-520`, `caveman_config.py:20`, `agy_manifests.py:54-60`, `tdq_finish.py:210-230` | (1) `tdq_transcript.py` chưa có bộ đọc `_read_antigravity` và luôn từ chối `missing_metadata` tại `:481-484` vì Antigravity không ghi `workspace_root`/`conversation_id` trên từng dòng; (2) `should_skip_rtk_rewrite` chỉ bỏ builtins, nên `git status`/`branch`/`commit` vẫn spawn `rtk rewrite` (+53 ms) và `rtk exec` (+28 ms); (3) `CAVEMAN_MCP_SERVERS` đang bọc cả `lsp` (+154 ms khởi động); (4) `plugins/tdq-workflow-agy/hooks.json` giữ vỏ Node làm manifest di động đa OS trong khi `install_agy_plugin.py` ghi trực tiếp `bin/tdq-dispatch.exe` khi cài cục bộ |
| **Graphify (`10,439` node)** | `graphify query "UI approval hook PostToolUse transcript caveman archify hash"` | Phát hiện `graphify extract . --code-only` đang quét trùng cả `scripts/` lẫn bản sao sinh tự động `plugins/tdq-workflow-agy/scripts/` (nhân đôi kích thước `graph.json` lên `14.98 MB`) |

### 3. Phạm vi triển khai hợp nhất (Đợt 1 + Đợt 2)

- **Gói 1 — Duyệt UI 100% `ask_question` & đồng bộ kênh hỏi + sửa 2 lỗi dây chuyền:**
  1. Cầu nối đọc `transcriptPath` (`transcript_full.jsonl` ưu tiên) cho `ask_question`: `PreToolUse` (`handle_ask_tool`) lưu `TurnMeta.pending_ui_call` (`step_idx`, `tool_call_id`, `questions`, `pending_gate`, `captured_at`); `PostToolUse` + Lazy-Resolve ở `PreInvocation`/`PreToolUse` (Rust + Python `prompt_context.py`) đối chiếu chặt `step_idx` + `PLANNER_RESPONSE.tool_calls` + bước `GENERIC` `status == "DONE"` + tách `^A(\d+):`, giữ trọn 4 lớp anti-spoofing và guard cấm `--force`/`-f`/`Co-Authored-By:`, fail-closed khi hủy/lỗi/flush trễ và chống replay.
  2. Ghi log `empty_qa`/`pending_deferred` thay vì thoát im lặng; tách unit test hợp đồng thật Antigravity vs Claude.
  3. Thống nhất kênh hỏi UI-first trên IDE (giữ CLI fallback): sửa `tests/test_luat_gate_chat.py`, `tools/patches/gate_guidance.json`, `hooks/scripts/bash_gate.py`, `hooks/scripts/prompt_context.py`, `tools/patches/agy_hooks.py`, `skills/tdq-conventions/references/approval.md`, các skill gate trong `skills/` và biên dịch lại `plugins/tdq-workflow-agy/skills/`.
  4. Vá 2 lỗi dây chuyền: `extract_spawned_conversation_id` (`post_tool_use.rs:139-164`) đọc từ `transcriptPath` trên AGY để `sessions.json` không mất `role_opt`, và `resolve_rel_in_project` (`pre_tool_use.rs:138-157`) chuẩn hóa cắt `.tdq-worktrees/<slug>/<task>/` trước khi tính `in_docs`.
- **Gói 2 — Tối ưu độ trễ Nhóm A + Nhóm B:**
  5. `ccr_hash.rs:381-397`: gắn `WalkBuilder::filter_entry` tỉa sớm `target/`, `.git/`, `.ruff_cache/`, `.pytest_cache/`, `node_modules/`, `.venv/`, `graphify-out/` trước `fs::canonicalize`.
  6. `archify_artifacts.py:429-435`: tận dụng Rust `archify-hash` hoặc băm song song khi danh sách `source_paths` lớn; kiểm chứng `install_agy_plugin.py` giữ trực tiếp binary không qua vỏ Node (giữ tương thích đa OS ở nguồn portable).
  7. Chọn lọc RTK (`should_skip_rtk_rewrite` bỏ lệnh git/shell output ngắn), tối ưu `SessionStart` nhanh ở Rust hoặc giảm khởi tạo thừa, chọn lọc `CAVEMAN_MCP_SERVERS` bỏ bọc `lsp`.
  8. Nhóm B: thêm bộ đọc Antigravity cho `scripts/tdq_transcript.py` + `scripts/tdq_timing.py` (tách thời gian chờ user khỏi `observed_union_seconds`), gắn `xdist_group` cho nhóm test hay tranh chấp trong `tests/` & kỷ luật `scripts/tdq_test.py`, và loại trừ bản sao `plugins/tdq-workflow-agy/` khỏi `graphify extract` nếu được duyệt.

### 4. Điểm cần chốt trước khi viết `spec`

1. Phạm vi build binary Rust: Windows + cài cục bộ trước hay build đủ cả 3 hệ điều hành (Windows + Linux SSH + macOS SSH) ngay trong request này?
2. Chính sách chọn lọc RTK và Caveman MCP (`lsp`).
3. Có loại trừ thư mục sinh tự động `plugins/tdq-workflow-agy/` khi chạy `graphify extract` không?
4. Mức kiểm định `muc_qc` (`full`, `ultra`, hay `lite`).

## Hỏi đáp

- **Q1 (Build binary Rust):** Chọn `(Recommended)` — Build binary Windows + cài đồng bộ plugin cục bộ `~/.gemini/config/plugins/tdq-workflow-agy/` để kiểm chứng sống ngay; chưa cần SSH Linux/macOS cho tới lúc đóng gói phát hành.
- **Q2 (Chính sách RTK & Caveman MCP):** Chọn `(Recommended)` — Chọn lọc thông minh: RTK chỉ rewrite lệnh output dài (`pytest`, `cargo`, `git log/diff`, ...), bỏ qua lệnh ngắn (`git status/branch/add/commit/...`); Caveman chỉ bọc `chrome-devtools` và `tavily-primary`, bỏ bọc `lsp`.
- **Q3 (Tối ưu Đợt 2 — Graphify, xdist, timing AGY):** Chọn `(Recommended)` — Loại trừ bản sao sinh tự động `plugins/tdq-workflow-agy/` khỏi `graphify extract` + gắn `xdist_group` cô lập test hay tranh chấp + bổ sung bộ đọc Antigravity cho `tdq_transcript.py` / `tdq_timing.py`.
- **Q4 (Mức kiểm định QC):** Chọn `(Recommended)` — `full` (`smoke-e2e` + `tron-bo` + `tdq-security-reviewer` + `tdq-qc-tester`).

### Quyết định đã chốt

1. Toàn bộ Gói 1 + Gói 2 (Nhóm A & B) triển khai trong cùng một request `2026-11-29-1339-fix-ui-gate-va-do-tre` trên nhánh `feat/fix-ui-gate-va-do-tre`, `lane=full`, `work_kind=build`, `muc_qc=full`.
2. Đã đọc thực tế `transcript.jsonl` (`L37877–L37886`): mỗi bước `ask_question` mang `step_index` khớp trực tiếp bước `type="GENERIC", status="DONE"` có cặp dòng `Created At:` / `Completed At:` và thân `A1: ...` (vừa làm neo xác thực 1-1 chống khớp nhầm cho `ask_question`, vừa làm nguồn đo `tool_call_seconds` / `observed_union_seconds` cho `tdq_transcript.py` trên Antigravity).
3. Đã kiểm tra `scripts/tdq_test.py:1124`: hiện đang dùng `--dist=loadfile` (bỏ qua `xdist_group`), cần nâng sang `--dist=loadgroup` kèm đánh dấu nhóm cô lập cho các test nhạy CPU/file-lock (`test_setup_bundle_e2e`, `simulate_verify`, `measure_hook_latency`).
4. Nâng phiên bản `0.110.0` → `0.111.0` trên đủ `8` nguồn version (`hooks/rust/tdq-dispatch/Cargo.toml`, `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `docs/tdq/.tdq-phat-hanh.json`, `scripts/tdq_rust_cli.py`, `tools/build_agy_plugin.py`, `tools/patches/__init__.py`, `tools/patches/agy_manifests.py`), cập nhật `CHANGELOG.md` (`<= 500` dòng), `README.md`, `README-Antigravity.md` và làm mới Master Map `docs/architecture/` về `current`; build & chạy `cargo test` `tdq-dispatch 0.111.0` trên `3` OS thật (Windows x64 cục bộ `bin/tdq-dispatch.exe`, Linux x86_64 musl qua SSH `ubuntu-100-95`, macOS arm64 qua SSH `mbair`, dọn `/tmp/tdq-build-0111*` và giữ bàn giao `darwin-x64` qua `--allow-host-only-skew`); đồng bộ `plugins/tdq-workflow-agy/` & `~/.gemini/config/plugins/tdq-workflow-agy/`; sau khi QC `full` PASS và có xác nhận `[TDQ:GIT]` từ người dùng: commit sạch (không `Co-Authored-By:`), merge `--no-ff` `feat/fix-ui-gate-va-do-tre` vào `dev` và xóa nhánh tạm, xuất `main` + `release/antigravity`, gắn annotated tag `v0.111.0` trỏ `main`, đẩy `4/4` ref lên `origin` (`TDQUOC/TDQ-Workflow-Antigravity`, tuyệt đối không chạm `upstream`), kiểm `git ls-remote origin`, và xuất bản GitHub Release `v0.111.0` qua `gh release create`. *(Bổ sung theo góp ý người dùng ở cổng duyệt spec: "và bump version và commit merge và release lên git remte luôn".)*
