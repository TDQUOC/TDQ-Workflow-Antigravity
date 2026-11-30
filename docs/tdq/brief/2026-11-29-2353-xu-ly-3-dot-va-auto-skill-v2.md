# BRIEF — Xử lý 3 Đợt Audit v2.0.0, Approval UX & Auto-Skill Antigravity

Ngày: 2026-11-29 · Mã yêu cầu: `2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2`
Loại: `build` · Nhánh: `feature/xu-ly-3-dot-va-auto-skill-v2` (từ `dev`)

## 1. Mục tiêu

Triển khai toàn bộ **3 Đợt khắc phục và tối ưu** từ báo cáo kiểm toán [2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/reports/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.md) (`29` Quality Issues + `11` Optimization Opportunities), xử lý triệt để lỗi UX khi gọi `ask_question` khiến nội dung Spec/Plan/Report không hiển thị trong chat trước khi bật hộp thoại duyệt, và nâng cấp cơ chế **tự động phát hiện & kích hoạt skill liên quan (Auto-Skill Detection & Activation)** cho Antigravity 2.0.

## 2. Kết quả khảo sát nhanh (Analyze)

- **LSP Verification:** Đạt cả `python:.` (`3` tham chiếu `evaluate_ui_tool_approval_py`) và `rust:hooks/rust/tdq-dispatch` (`23` tham chiếu `handle_pre_tool_use_with_options`), không cần `--bo-qua-lsp`.
- **Thực trạng Auto-Skill trên máy hiện tại:** Hệ thống đang cài `16` skill built-in (`~/.gemini/antigravity/builtin/skills/`) và `20` skill từ `8` plugin bật sẵn (`~/.gemini/config/plugins/*/skills/`, qua `agy plugin list --json`) = **`36` skill thực tế**. Tuy nhiên `plugins/tdq-workflow-agy/scripts/skill_inventory.py` vẫn còn logic cũ quét `~/.claude/skills` và `~/.claude/settings.json`, bỏ sót 16 built-in skills, `~/.gemini/config/skills`, workspace `.agents/skills`, không lọc trạng thái `enabled` của AGY plugins, và chưa có chế độ `--match` gợi ý skill theo ngữ cảnh tác vụ.
- **Hiện trạng UX cổng duyệt:** Khi agent vừa gọi `ask_question` vừa trả lời trong cùng 1 turn (hoặc chỉ viết câu đệm *"Let me present..."*), giao diện popup `ask_question` bật lên trước khi người dùng kịp đọc nội dung Spec/Plan/Report trên khung chat.
- **Ngân sách `always-on`:** `AGENTS.md` + 5 skill descriptions + 4 agent descriptions đang ở mức ~`3,128 B` (trần `5,000 B`), còn dư ~`1,870 B` để nâng chất `description:` kích hoạt skill và quy chuẩn Approval UX mà vẫn giữ tải siêu nhẹ.

## 3. Phạm vi 5 Khối Công Việc

- **Khối A — Đợt 1 (P0 & An toàn Runtime / Stop Hook):**
  - `ISS-01`: Xử lý binary macOS/Linux (`tdq-dispatch-darwin-arm64`, `tdq-dispatch-linux-x86_64`) + `install.py` kiểm `--version` / fallback biên dịch `cargo` tại chỗ nếu thiếu binary hợp lệ + gate kiểm version ở `.github/workflows/build-rust-hooks.yml`.
  - `ISS-02`: Xóa fallback chết (`tdq_hook_launcher.mjs`, `hooks/scripts/dispatch.py`) khỏi `install.py:181-186`.
  - `ISS-03`: Sửa `try_rtk_rewrite` (`pre_tool_use.rs`, `command_parser.rs`) không tách `&` trong redirect (`2>&1`, `>&2`, `&>`) và skip các lệnh có `$env:` / pipeline PowerShell phức tạp.
  - `ISS-06`: Sửa `Stop --deep-only` (`stop_streak.rs`, `storage.rs`) bỏ qua subagent (`detect_subagent_role`) và xử lý đúng tác vụ async `[~]` / `[>]`.
- **Khối B — Zero-Occlusion Approval UX (`ISS-04` nâng cấp):**
  - Sửa tận gốc lỗi Spec/Plan/Report không thấy trong chat khi bật giao diện `ask_question`: áp dụng cơ chế hiển thị trước rõ ràng (theo lựa chọn chốt của user) trên `AGENTS.md`, `domain-deep-workflow.md`, 4 `SKILL.md` (`tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report`), `report-template.md`, và thêm rule kiểm cơ học trong `doc_lint.py` (cấm `AskUserQuestion`, ép hướng dẫn show trước khi duyệt).
- **Khối C — Auto-Skill Detection & Activation:**
  - Nâng cấp `skill_inventory.py` quét đủ 4 gốc Antigravity (`~/.gemini/antigravity/builtin/skills`, `~/.gemini/config/plugins/*/skills` đã enabled, `~/.gemini/config/skills`, `<project>/.agents|.agent/skills`), giữ tương thích test cũ và bổ sung `--match "<intent/files>" --json` để tự chấm điểm & đề xuất skill liên quan (`chrome-devtools`, `a11y-debugging`, `gemini-api-dev`, `run-workflow`, `gdocs`, `gsheets`, `gdrive`, ...).
  - Tinh chỉnh YAML `description:` (mô tả rõ *làm gì + khi nào tự động kích hoạt*) cho 5 `SKILL.md` và 3 `domain-*.md`, nối quy tắc auto-check & kích hoạt skill liên quan vào `AGENTS.md` / `tdq-deep` mà vẫn đảm bảo `always-on <= 5,000 B`.
- **Khối D — Đợt 2 (Đồng bộ 3 lớp, Policy & CI Parity):**
  - `ISS-05`, `ISS-07`..`ISS-15`, `ISS-17`, `ISS-18`: đồng bộ `bin/`, bỏ `--profile guided` hardcode trong `hooks.json` + mở rộng MCP Write-tier matcher, sửa split-brain `handle_mcp_guard_v2` (`docs/tdq/mcp-policy.json`, tách `type_text` thành `Write`, bundle `mcp-policy.default.json`, dọn `quarantined_tools`), thêm approval gate & fix `# tdq_state.py` bypass ở `handle_shell_guard_v2`, cho phép `.txt` + `\\?\` ở `edit_guard_v2` và `quick` ở `SessionStart`, fix `cmd.exe` injection ở `tdq_mcp_launcher.mjs`, cập nhật `docs/architecture/manifest.json` & default `--model` ở `tdq_archify.py`, sửa 17 link gãy + dead refs v0.111.0 trong `skills/` & Python scripts, thống nhất mâu thuẫn prompt (`LSP -> Grep -> Graphify`, tiêu đề báo cáo, tên Ladder), sửa `pytest.ini` (`testpaths = tests`) + thêm `cargo test` & `clippy` vào CI `test.yml`, sửa `install.py` smoke-test sang `SessionStart` + thêm test Caveman/`lang-*.md`.
- **Khối E — Đợt 3 (Tối ưu Hiệu năng, Context Budget & Tech Debt):**
  - `OPT-01`..`OPT-11` & `ISS-16`, `ISS-19`..`ISS-29`: bỏ spawn `rtk.exe` cho `py -c` & rewrite trực tiếp lệnh `git`/`cargo` đơn thuần, rút chuỗi 5–6 process Caveman xuống Node ESM, xử lý trùng lặp 52 script + xóa 14 `hooks/scripts/*.py` & `skills/tdq-conventions/references/soul.md`, tỉa 4 `references/*.md` sát trần xuống `<75%` + đóng gói khóa `token-budget` cho plugin, đặt `model: flash` + `mainAgent: false` cho agent, tối ưu `tdq_timing.py` incremental byte-offset, bỏ phạt `+94 ms` `rc=20` ở `tdq_state.py next`, `--expect-version`, chạy song song `T3/T4/T5` ở `tdq_simulate_verify.py`, khóa LF `.gitattributes` & dời `.bak`, cache `config.json` qua `InvocationContext` & miễn đọc `.tdq-runtime`, đồng bộ `tdq_setup_probe.mjs`, cập nhật `manifest.json`/`README`/`doc_lint`/`[TDQ:DOD]`, `state_cmd` cap 32, `init --kind investigate` auto-waive LSP & `lsp_module` path, cập nhật `lang-*.md`, dọn test cũ & dead skip.

### Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Kiến thức Antigravity 2.0 đã có sẵn qua built-in `antigravity-guide` & `agy-customizations` |
| Interview | CÓ | Chốt 4 quyết định kiến trúc (UX cổng duyệt, build binary non-Win, xử lý 52 script trùng, mức QC) |
| QC độc lập (`tdq-qc-tester` + `tdq-reviewer`) | CÓ | Tùy chọn mức `ultra` khuyến nghị sau khi hoàn tất 3 đợt |

### Năng lực dùng được

| Skill / Agent | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report` | plugin:tdq-workflow-agy | NỀN | Khung quy trình Deep Path |
| `agy-customizations` | built-in | DÙNG | Chuẩn YAML frontmatter skills/rules/agents AGY 2.0 |
| `antigravity-guide` | built-in | DÙNG | Chuẩn hooks, CLI `agy`, progressive disclosure |
| `tdq-explorer` | plugin:tdq-workflow-agy | DÙNG | Khảo sát song song vùng chạm sâu khi lập Plan |
| `tdq-implementer` | plugin:tdq-workflow-agy | DÙNG | Thực thi các module độc lập qua `Workspace: branch` |
| `tdq-qc-tester`, `tdq-reviewer` | plugin:tdq-workflow-agy | DÙNG | Kiểm thử độc lập + Red-Team review khi QC (`ultra`) |
| Các skill khác | user/plugin/built-in | KHÔNG | khác lĩnh vực |

### Phạm vi đã chốt
- **A1 (Approval UX — áp dụng ngay từ Spec này):** **Plain Chat Turn Approval (0 popup ở cổng duyệt)** — tại mọi cổng duyệt (`spec`, `plan`, `quick`, `commit`/Report), agent in đầy đủ tóm tắt có cấu trúc + link `file:///` + lựa chọn duyệt trực tiếp trong tin nhắn chat cuối turn rồi DỪNG (tuyệt đối KHÔNG gọi `ask_question` cho cổng duyệt). Người dùng duyệt hoặc góp ý thẳng trong chat; `ask_question` chỉ dùng cho câu hỏi interview / làm rõ ngắn khi không cần trình bày tài liệu dài.
- **A2 (`ISS-01` binary macOS & Linux):** Build & simulate test qua máy SSH đã đo thực tế:
  - **Linux (`linux-x86_64`):** Build & `cargo test`/`clippy` trên `ubuntu-100-95` (`Ubuntu GLIBC 2.39`, `cargo 1.100.0`, `rustc 1.100.0`, `Python 3.12.3`), sau đó chạy full `tdq_simulate_verify.py` (có Node) trên `nuc` (`Ubuntu GLIBC 2.43 >= 2.39`, `Python 3.14.4`, `Node v22.22.1`) với binary vừa build.
  - **macOS (`darwin-arm64`):** Build & `cargo test`/`clippy` + chạy full `tdq_simulate_verify.py` trên `mbair` (`Darwin arm64`, `cargo 1.100.0`, `rustc 1.100.0`, `Python 3.12.16`, `Node v26.13.1`).
- **A3 (`OPT-03` 52 script trùng):** Xóa 14 file chết ở `hooks/scripts/*.py` và bản sao `skills/tdq-conventions/references/soul.md`; chọn `plugins/tdq-workflow-agy/scripts/` làm nguồn chuẩn duy nhất (Single Source of Truth) + bổ sung script tự đồng bộ (`sync_plugin_scripts.py`) và test parity 0-drift (`tests/test_plugin_scripts_parity.py`) sang `scripts/` (giữ nguyên toàn bộ test hiện hành).
- **A4 (Mức QC):** `ultra` — chạy full `cargo test` + `cargo clippy` + full `pytest` + `tdq_simulate_verify.py` + cài local + SSH simulate test + vòng kiểm độc lập `tdq-qc-tester` & `tdq-reviewer`.
- **Ngoại lệ & cấm tuyệt đối:** Không `git push` lên `origin`; không chạm nhánh `main`; không đụng các máy SSH ngoài danh sách đã chốt (`haolt`, `tunglt`, `q507`, `ollama`, `vps`, `superserver`); giữ nguyên luật cá nhân tiếng Việt tại `C:\Users\admin\.gemini\GEMINI.md` và nguyên văn `soul.md`; không chạy bộ eval opt-in.
