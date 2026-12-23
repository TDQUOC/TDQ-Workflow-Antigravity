# Changelog

Mới nhất trên cùng. Ngày theo múi giờ máy phát hành.

## 2.11.0 — 2026-12-24

Mở rộng trọn bộ TDQ-Workflow sang hai gói plugin gốc cho Claude Code và OpenAI Codex (`2026-12-19-2212-multi-host-claude-codex-plugins`), giữ nguyên gói Antigravity ổn định và sinh đồng bộ cả 3 plugin từ một nguồn chung duy nhất.

- **Nhân Rust đa host (`hooks/rust/tdq-dispatch/`):** Hỗ trợ `HostKind::Codex`, đầu ra JSON đúng schema `codex 0.179.0` và `claude 2.1.353`, parser `apply_patch` đa tệp, mô phỏng `MultiEdit edits[]`, chuẩn hóa `mcp__plugin_*`, và fast-path `SessionStart`/`Stop` cho cả 3 host (`270/270` cargo tests PASS trên macOS và Linux).
- **Gói `claude-plugin/`:** Sinh tự động `.claude-plugin/plugin.json`, `hooks/hooks.json`, `.mcp.json`, `5` skills, `4` agents (`tdq-reviewer.md` chỉ đọc với `permissionMode: plan`); đạt `claude plugin validate --strict --json` (`0` lỗi, `0` cảnh báo) trên macOS, Windows và Linux.
- **Gói `codex-plugin/` & Marketplace cục bộ:** Sinh `RawPluginManifest`, `hooks.json`, `.mcp.json`, `AGENTS.md`, `config.toml.template`, `codex-agents/*.toml` (`tdq-reviewer.toml` khóa `sandbox_mode = "read-only"`) và `.agents/plugins/marketplace.json`; xác minh chạy sống với `codex 0.179.0` trên macOS, Windows và Linux.
- **Bộ sinh một nguồn & Add-on đa host (`tools/build_multi_host_plugins.py`, `scripts/tdq_hook_exec.mjs`, `scripts/tdq_setup_hosts.py`):** Cập nhật `K-1` SSOT đồng bộ LF `0` drift sang 3 plugin, hỗ trợ `${PLUGIN_ROOT}` / `${CLAUDE_PLUGIN_ROOT}` / `${CODEX_PLUGIN_ROOT}`, adapter TOML/JSON cho add-on và trình cài đặt đa host `--host antigravity|claude|codex|all|auto` kèm `.truoc-tdq.bak` rollback.
- **Đóng gói đa nền tảng (`4/4` binaries):** Build mới `darwin-arm64`, `darwin-x64`, `linux-x86_64` (`musl`) và `tdq-dispatch.exe` (`MSVC`) đồng bộ `SHA256SUMS` / `bin-versions.json` trên cả `5` thư mục `bin/`.

## 2.10.0 — 2026-12-19

Áp dụng trọn gói Gói A (`2026-12-19-0058-fix-tdq-friendly-concise-voice`) triệt tiêu giọng văn điện tín, rò nhãn máy và cụm dịch gượng trên toàn bộ TDQ-Workflow, đồng thời biên dịch mới đủ `4/4` nhị phân đa nền tảng.

- **Tầng 1 — Luật nền gọn nhẹ (`tools/patches/agy_manifests.py`, `rules/domain-chat-voice.md`):** Thêm luật giọng văn thân thiện 2 đối tượng chuẩn tiếng Anh (`774 B`), tinh gọn nội dung lặp để `AGENTS.md` ở mức `2,121 B` (`<= 2,150 B`) và tổng `rules/` đạt `8,260 B` (`<= 9,200 B`).
- **Tầng 2 — Mẫu phỏng vấn & Subagent (`skills/tdq-deep/`, `skills/tdq-qc-report/references/voice-and-examples-vi.md`, `agents/tdq-*.md`):** Đổi bảng lựa chọn sang 3 cột rõ nghĩa (`Lựa chọn | Điểm được | Điểm cần cân nhắc`). Bổ sung bộ ví dụ trước/sau (`2,311 tok`, `0` lỗi `i18n_check.py`) và hướng dẫn tóm tắt thân thiện cho 4 agent phụ.
- **Tầng 3 — Làm mềm thông báo & chống rò nhãn (`gate_guidance.{py,json}`, `session_start.rs`, `pre_tool_use/mod.rs`, `storage.rs`, `tdq_state_render.py`):** Giữ nguyên `24` mã `ALL_AGY_CODES` và `format_4part_card`, nhưng gỡ lệnh ép in thẻ `[TDQ:*]` ra khung chat và làm mềm lời nhắc tiến độ.
- **Tầng 4 — Miễn trừ danh từ công nghệ & cảnh báo mềm (`vi_prose.rs`, `doc_lint_cmd/mod.rs`, `scripts/doc_lint.py`):** Đồng bộ `96/96` danh từ công nghệ phổ biến và `8/8` cụm dịch gượng giữa Rust và Python; thêm cờ `--warn` bóc trước `DELEGATE_EXIT`/missing-path, đảm bảo `TDQ_LOG=0` không rò `stderr`, và tách gọn 2 câu tóm tắt lịch sử tháng 11 dính bộ tách chữ `"ms."` (`243/243` báo cáo sạch lỗi).
- **Đóng gói đa nền tảng (`4/4` binaries):** Biên dịch mới macOS `arm64`, macOS `x64`, Ubuntu Linux static `musl` và Windows native `MSVC` từ cùng commit, xác minh parity/log và hook trên cả 3 hệ điều hành thật.

## 2.9.0 — 2026-12-16

Tổng hợp tối ưu hiệu năng đa pha (`2026-12-15-0330`), quản trị SDD 2.0 `lech_spec` 2 làn (`2026-12-15-2334`) và lớp chặn hộp thoại macOS Chrome Keychain `-25307` (`2026-12-16-0456`).

- **Tối ưu hiệu năng quy trình (`tdq_verify.py`, `tdq_test.py`, `tdq_lsp.py`, `verify_cmd.rs`):** Khử trùng lệnh qua DAG và tái sử dụng theo `cone_diff_sha256`, chạy mặc định `pytest -n auto` (`loadgroup`) kèm offload `tdq_ccr`, bỏ nén RTK trên test và thêm TTL cache cho `tdq_lsp check`.
- **SDD 2.0 `lech_spec` 2 làn & Backup Hub cô lập (`storage.rs`, `guards.rs`, `gates.rs`, `lifecycle.rs`, `tdq_state_*.py`):** Phân loại 4 tầng với `CORE_HUB_FILES` cùng 7 lớp chống giả mạo và tách cảnh báo sạch ra `scope-warnings.jsonl`. Bổ sung sao lưu cô lập qua `GIT_INDEX_FILE` kèm `lech bac` nguyên trạng 1 tệp, tiền kiểm khô `plan --check-all` và xung `[TDQ:PROGRESS]`.
- **Chặn hộp thoại macOS Chrome Keychain `-25307` (`archify_delivery.py`, `tdq_test_process.py`, `tdq_devtool_mcp.py`, `visual-check.mjs`):** Bọc `ARCHIFY_CHROME` `0700` bảo toàn pipe `fd 3/4` và fail-closed trên macOS ở cả finalize lẫn `IsolatedJob`, đồng bộ cờ `--use-mock-keychain`/`--password-store=basic` theo 3 HĐH và vá idempotent bản cài cục bộ.

## 2.8.1 — 2026-12-15

Mở rộng toàn diện quyền truy cập MCP trên mọi dự án (`2026-12-15-0014-full-mcp-access`), giữ bền cấu hình khi cập nhật và hỗ trợ xem trước qua Tailscale trên Windows.

- **Khởi chạy Chrome MCP đa ổ đĩa & đa cửa sổ (`tdq_mcp_launcher.mjs`, `tools/patches/agy_launchers.py`):** Tách cấu hình sang `~/.tdq/chrome-devtools.json` mở full ổ đĩa mặc định. Hỗ trợ ký tự `&` qua `npx-cli.js`, chặn `!`/`&` ở `.cmd`, và cô lập hồ sơ đồng bộ khi Chrome đang mở.
- **Bảo toàn cập nhật, 64 ký tự & phân quyền (`tdq_devtool_mcp.py`, `tdq_setup.py`, `install.py`, `scanners.rs`, `v2_policy.rs`, `mcp_policy.py`):** Giữ `mcp_config.json` plugin portable dưới 64 ký tự và sync riêng cấu hình cá nhân kèm backup `.bak`. Đồng bộ `tdq mcp approve --server a,b` cùng 4 bảng tool Chrome v1.16.0.
- **Cầu nối tài liệu Tailscale Windows & QC Ultra (`tdq_doc_server.py`, `doc_cmd.rs`):** Thêm chế độ HTTP proxy `--prefix` cho Tailscale Windows tránh lỗi `401 Admin`. Đồng bộ khóa bảo mật symlink `.git`/`.TDQ-RUNTIME` (`403`), trạng thái `--prefix` Rust↔Python, và lookup `tree-sitter` trong `uv`.

## 2.8.0 — 2026-12-14

Nâng cấp hợp nhất **TDQ Workflow (`AGY-Native v2.8.0`, `2026-12-14-1611-tdq-v280-upgrade-eval`, `P0 + P1 + P2`)** tập trung chống treo 5 tầng và tăng tốc nhân Rust (`PreToolUse p95 = 3.64 ms`, `memory show p95 = 2.91 ms`). Đồng thời phân rã 5 monolith xuống `<= 50` dòng/hàm sản xuất, thêm hộp cát OS Seatbelt/bwrap, giữ tương thích toàn bộ add-on + Python `3.9.6` và Eval 2 tầng.

- **Chống treo 5 tầng & Hộp cát OS (`anti_hang.rs`, `sandbox.rs`, `tdq_sandbox.py`, `tdq_mcp_launcher.mjs`, `tdq_mcp_shrink.py`, `tdq_lease.py`, `tdq_test_process.py`, `hooks.json`):** Khóa đọc stdin `500 ms / 4 MB` (`rc=124` cho guard, fail-open `SessionStart`), thu hồi trọn cụm `setsid`/PGID/Win32 JobObject và miễn trừ tiến trình biên dịch (`cargo`/`rustc`/`rtk cargo`). Dọn cụm MCP sau `EOF + 5s`, kiểm `PID + start_time` cho `tdq_lease`, phủ `5/5` timeout trên `hooks.json`, vá `WindowsApps`/`ReplaceFileW`/`\\?\UNC\` và chạy thực tế `sandbox-exec`/bwrap (`RTK_DISABLED=1`, chặn Chrome profile & `~/.tdq`).
- **Nhân Rust `O(1)`, 5 Monolith gọn & Add-on (`events/pre_tool_use/`, `cli/{state_cmd,doc_lint_cmd,team_cmd,memory_cmd}/`, `tdq_state_{io,gates,lifecycle,render}.py`, `tdq_finish.py`, `tdq_test.py`):** Chuyển RTK & `memory show` sang Rust thuần (`rtk_skips` `8/8`, `TDQ_LOG=0` `0 B` stderr), tách toàn bộ 5 monolith lớn xuống `<= 50` LOC/hàm production (`0` vi phạm). Gia cố 7 pha (`worktree_diff_sha256` gate, hoàn tác `tdq finish` bằng khóa sidecar `tdq_lease`, mở khóa `tdq test` trên macOS/`uv` bỏ băm `target/`). Giữ `6/6` script chạy sạch trên `/usr/bin/python3` (`3.9.6`) và kéo JIT Pha 1 xuống `23,661 B / 7,018` token (`AGENTS.md = 2,120 B`).
- **Eval 2 Tầng, Master Archify & Phát hành (`evals/run_v280_eval.py`, `scripts/tdq_{eval_hosts,skill_eval,meta_gate}.py`, `.github/workflows/build-rust-hooks.yml`):** Niêm phong đủ `23/23` Spec-Ledger, đạt `12/12` Eval Tầng 1 (`invariant_diff=0`, `16/16` corpus + `6/6` delta), `6/6` `runtime-smoke.json` và `4/4` Live Smoke Tầng 2 trên `agy --print --output-format stream-json`. Đồng bộ 6 bề mặt `0 drift`, Master Archify `current` (`132/132`) và gia cố CI 4-target + kiểm Python `3.9`.

## 2.7.0 — 2026-12-14

Nâng cấp toàn diện hệ thống đặc tả & kế hoạch lên **TDQ SDD 2.0 (`AGY-Native v2.7.0`)** (`2026-12-13-2031-tdq-sdd-2-0`, `P0 + P1 + P2`) kèm chuyển 100% phỏng vấn sang **Pure Markdown Table** (`interview.question_ui_mode = "markdown_table"`), giữ nguyên `hooks.json` (`3` events / `5` entries) và `state.json` (`schema_version = 6`).

- **Mốc P0 & Pure-Markdown Interview (`plan-template.md`, `tdq-config.json`, `AGENTS.md`, `domain-deep-workflow.md`, `state_cmd.rs`, `pre_tool_use.rs`, `stop_streak.rs`, `finish_cmd.rs`):** Khớp đủ 6 parser `Chạm:` (`10/10` trên `1633`), gỡ bỏ hoàn toàn thẻ nhúng phỏng vấn `<agent-embed>` và đặt `"markdown_table"` làm mặc định. Khóa `WRITABLE_VIA_SET` (19 khóa + khóa hậu duyệt `spec_file`/`plan_file`/`lane`/`nhanh_goc`), bật `--strict` mặc định (cấm `--legacy` trên `>= SDD2_MOC`), tách cổng `archify_bo_qua.cong == "report"`, thêm `tdq finish --pre-qc`, mẫu `quick-template.md`, và kéo `AGENTS.md = 2,120 B`, `domain-deep-workflow.md = 2,142 B`.
- **Mốc P1 — Hiến chương, Sổ cái & Rào `Chạm:` Fail-Closed (`docs/kien-truc.md`, `spec/plan-template.md`, `doc_lint*`, `verify_cmd.rs`, `tdq_verify.py`, `storage.rs`):** Thêm Hiến chương `K-1..K-5` và rút gọn `spec/plan/interview <= 2,500` tok. Áp dụng EARS 5 mẫu, MADR-lite (`SDD2_MOC = 2026-12-14-0000`, `0` lỗi giả trên `222` Spec cũ). Phát hành sổ cái `spec-ledger` khi `approve plan` kèm lệnh `tdq verify` chặn `--cmd`. Bật khóa `Chạm:` Fail-Closed ở `PreToolUse` (`p95 = 4.87 ms`), `git diff`, `team merge` và đóng trọn `9/9` phát hiện Red-Team Ultra (`H1..H4`, `M1..M2`, `L1..L3`).
- **Mốc P2 — Kho Đặc tả sống, PBT & Telemetry (`docs/tdq/specs/`, `spec_cmd.rs`, `tdq_spec_sync.py`, `tdq_plan_scaffold.py`, `tdq_archify.py`, `tdq_timing.py`, `timing_cmd.rs`):** Khởi tạo 3 đặc tả sống hạt nhân (`interview`, `spec-plan-engine`, `qc-report`) cùng lệnh `tdq spec sync` nguyên tử và bảng truy vết `M<k>` trong `qc.md`. Sinh khung PBT cho `Oracle: Property`, hợp nhất parser Python trong Rust, ổn định Archify `planned` và ghi `md_to_code_ratio` vào `timing.jsonl`. Biên dịch `tdq-dispatch 2.7.0` (`darwin-arm64` + `tdq-dispatch.exe`), đồng bộ 6 bề mặt, Master Archify `current` (`0` gaps) và cập nhật plugin user-level.

## 2.6.1 — 2026-12-13

Bổ sung chuẩn **Đề xuất có căn cứ (Grounded Recommendation)** vào Plain-Chat Interview 2.0 (`2026-12-13-1817-grounded-rec-v261`) và phát hành đồng bộ `v2.6.1` (`main`, `release/antigravity`, tag `v2.6.1`, plugin user-level macOS & binary Windows).

- **Đề xuất có căn cứ trên cả Widget & Visual Markdown (`skills/tdq-deep/{SKILL.md,references/interview.md}`, `evals/skill-quality/corpus.json`, `tests/test_doc_lint_r21_interview.py`):** Thay quy tắc cấm một chiều bằng nhãn `Đề xuất` kèm `Góc nhìn đề xuất` (`Vì sao đề xuất` + `Chỉ chọn phương án kia nếu`). Hệ thống cấm gắn nhãn suông (`unjustified_recommend_without_why`) và thêm `Mặc định an toàn` cho câu trung lập.
- **Đồng bộ phát hành `v2.6.1` (`Cargo.toml`, `tdq-config.json`, `plugins/`, `README*.md`, `docs/tdq/.tdq-phat-hanh.json`, `token-budget.json`):** Khóa lại 4 bản `token-budget.json` (`interview.md` dưới `3,500` token) và biên dịch `tdq-dispatch 2.6.1` cho macOS `darwin-arm64` cùng Windows `x86_64` (giữ nguyên Linux `x86_64`). Đồng bộ 6 bề mặt, plugin user-level và Master Registry `124/124`.

## 2.6.0 — 2026-12-13

Nâng cấp toàn diện quy trình phân tích & phỏng vấn lên **Plain-Chat Interview 2.0 (`AGY-Native v2.6.0`)** (`2026-12-13-1633-interview-2-0-plain-chat`). Toàn bộ hỏi đáp chuyển 100% vào chat thường bằng thẻ tương tác nhúng kết hợp Visual Markdown, tắt cứng cửa sổ `ask_question` ở cấp Rust hook và dựng cổng kiểm chuẩn Brief `R21` cho cả `full` lẫn `quick`.

- **Chặn cứng `ask_question` UI & Đo lường Chat Wait (`pre_tool_use.rs`, `stop_streak.rs`, `storage.rs`, `timing_cmd.rs`, `tdq_config.py`):** Thêm khối `"interview"` (`disable_ask_question_ui: true`, ưu tiên `env > docs/tdq/config.json > plugin > true`), chuyển `swarm.ask_on_open = false`, `role_models.worker = gemini-4-hydrogen-xhigh`, và `designer.preferred_lane = full`. Rust `PreToolUse` chặn `ask_question` toàn cục trước `stash_pending_ui_call`; `Stop` hook đếm `analyze_chat_turns` O(1) không thêm hook event mới và `timing` đo `analyze_chat_wait_sec`.
- **Plain-Chat Interview 2.0 (`1B + 2B`) & Bộ đệm Domain Probes (`tdq-deep/`, `tdq-setup`, `tdq-spec`, `tdq-plan`, `AGENTS.md`, `tdq_domains.py`, `scanners.rs`):** Dỡ bỏ `Single-Round Collapse`, giới hạn `1-2` vòng và tách 0% câu Meta khỏi Discovery. Bổ sung B3 Mirror kèm Widget `<agent-embed>` WCAG 2.2 AA và Visual Markdown Cards (`Được · Vỡ nếu · Ví dụ`). Bổ sung High-Risk Echo Lock, Smart `muc_qc`, và cho `tdq domains route` ghi `<= 3` probes vào `.tdq-runtime/domain-probes.json` để tự bơm qua `consult_probes_sig`.
- **Luật `R17`/`R21`/`R19`, Cổng State & Memory Guard (`doc_lint*`, `tdq_state.py`, `state_cmd.rs`, `tdq_memory.py`):** `R17` cấm chỉ dẫn tích cực gọi `ask_question` toàn repo; `R21` kiểm Brief mới (`>= 2026-12-13-0000`, `0` lỗi giả trên 268 Brief cũ); `R19` kiểm chéo Spec `Interview | CÓ` với Brief. `tdq state init` mở thẳng `phase=analyze`; `set phase=spec` và `approve quick` đòi Brief `R21` + `analyze_chat_turns >= 1` hoặc `--no-ask-reason prd|deterministic|followup` khớp `<!-- interview-skip -->`; `tdq_memory` bỏ qua Brief miễn trừ/nông.

## 2.5.0 — 2026-12-11

Phát hành kiến trúc đa miền **TDQ-JARVIS (`AGY-Native v2.5.0`)** với bộ định tuyến 2 trục `12+1` gói chuyên gia và quy chế Hai Chiếc Mũ (`2026-12-11-0127-tdq-jarvis-v25-build`). Bản phát hành đồng thời bổ sung trí nhớ làm việc 2 tầng và chuẩn trình diễn Hologram hai nền.

- **Định tuyến 2 trục `12+1` miền & Hai Chiếc Mũ (`tdq_domains*`, `pre_tool_use.rs`, `session_start.rs`, `soul.md`, `rules/`):** Nâng cấp 12 gói `schema_version=2` nhúng Rust O(1) kèm `tdq domains synthesize`, alias `research-rca` và bộ chấm điểm đạt `10/10` benchmark. Tách bạch mũ tư vấn `TDQ:CONSULT` (`AGENTS.md = 2,421 B`) với mũ thi công `TDQ:GON`, mở khóa `docs/tdq/artifacts/<slug>/` và giữ ống kính khi `escalate-to-build`.
- **Trí nhớ làm việc 2 tầng, `doc_lint` R20-1..6 & 13 hồ sơ QC (`tdq_memory.py`, `state_cmd.rs`, `finish_cmd.rs`, `doc_lint*`, `plan_cmd.rs`, `qc.md`):** Ra mắt `tdq memory` (`user-profile <= 24` mục, `project-memory <= 2,600 B`, `0 B` khi rảnh) tự lọc Secret/PII và khóa sửa trực tiếp. Lệnh `tdq finish` tự thu hoạch quyết định đã chốt, đồng thời bổ sung kiểm chuẩn `R20-1..6` (`A1..A5`, `§1c#M<k>`) cùng 13 hồ sơ `QC-CODE`..`QC-CUSTOM`.
- **Bản vẽ Hologram hai nền, Tailscale macOS & Khóa phát hành (`archify_delivery.py`, `doc_cmd.rs`, `tdq_doc_server.py`, `tools/`):** Bổ sung `tdq archify render --type hologram` dùng biến CSS `:where(:root)` kèm manifest 3 phần tương thích `archify verify`. Hệ thống tự nhận diện Tailscale macOS, vá 5 bẫy `build_agy_plugin.py`, khóa 14 tệp dưới `3,500` token, đồng bộ Master Registry `124/124` và phát hành `tdq-dispatch 2.5.0`.

## 2.4.2 — 2026-12-08

Triển khai trọn bộ 3 đợt tối ưu pha `analyze`, `spec` và `plan` (`P0-1`..`P2-1`) trên lõi Rust, Python CLI, bộ luật/kỹ năng và Swarm (`2026-12-08-2113-optimize-analyze-spec-plan-p0-p2`). Toàn bộ quy tắc kiểm tra chặt hơn đi sau mốc `2026-12-08-2113` để giữ xanh 100% tài liệu cũ.

- **Đợt 1 — Lõi tin cậy, Rust trực tiếp & LSP nhanh (`tdq_rust_cli.py`, `state_cmd.rs`, `tdq_archify.py`, `tdq_lsp.py`):** Chặn fallthrough `DELEGATE_EXIT=20` xuống bản build cũ và ẩn `target/release/` khi đã có binary đóng gói. Tự nhận `Mode thực thi:` ở `approve plan`, miễn `--type flow` + thêm R14 nhẹ ở `approve quick` và đặt `swarm.ask_lanes = ["full"]`. Nối trực tiếp R14, R15 và Archify trong Rust `state_cmd.rs` (0 lần delegate Python) kèm offset cục bộ. Khoanh vùng manifest `planned`, chuẩn hóa CRLF→LF cho tệp text, cap `verify <= 20` lý do và cắt `tdq_lsp.py check` xuống `1.16s` (`1x doctor`).
- **Đợt 2 — Gọn tài liệu, Rust `--emit-cards` & phục hồi AGY timing (`archify_registry.py`, `doc_lint*`, `plan_cmd.rs`, `finish_cmd.rs`, `skill_cmd.rs`, `timing_cmd.rs`, `rules/`):** Bổ sung profile `planned` L1–L2 và `tdq archify scaffold --from-spec` tái dùng `node_id` sang báo cáo. Vá 6 lỗi parity `doc_lint` (`R8/R10/R11/R16/R18/R19`, EN i18n) và rút `domain-deep-workflow.md` còn `4,124 B` (`-45.4%`). Port `--files`/`--emit-cards --summary` sang Rust (`4.87 ms`), thêm `--check-all`, báo `exit 1` vòng lặp `Cần:`, chặn `Test:` giả, và phục hồi AGY `api_request_seconds` + `user_gate_seconds`.
- **Đợt 3 — Swarm `plan.json` an toàn, CLI Graphify & Bench hàng đợi (`pre_tool_use.rs`, `hooks.json`, `tdq_graphify.py`, `tdq_bench.py`, `soul.md`):** Mở ngoại lệ 4 phân đoạn qua `canonical_or_ancestor` cho coordinator ghi Swarm `plan.json` và nối `handle_subagent_dispatch` trong giới hạn 5 mục `hooks.json`. Phục hồi mốc `luat-gon` trong `soul.md`, thêm CLI `tdq_graphify`, nâng cấp `tdq_bench` theo `(eNm)` + `Ready-Queue cap=6` và cập nhật `tools/patches/` cùng binary `macOS arm64` (`172` Rust tests, `0` clippy warnings).

## 2.4.1 — 2026-12-08

Bổ sung hệ thống **Chuẩn Trình bày Tự nhiên Tự động & Mở rộng Theo Mục (`TDQ-PRES-1..6`)** và hoàn tất kiểm toán định lượng chất lượng–tốc độ 3 pha `analyze`/`spec`/`plan` (`2026-12-08-1137-audit-analyze-spec-plan-opt`, `2026-12-08-1231-natural-chat-presentation-standards`).

- **Chuẩn Trình bày Tự nhiên & Khối Mở Rộng 3–5 Mục (`presentation-standards.md`, `rules/`, 4 `SKILL.md`, 3 template):** Chuẩn hóa quy trình chuyển ngữ 4 bước gồm kết luận lên đầu, dịch thuật ngữ và gom 3–5 nhóm kèm Mermaid. Bổ sung khối gợi ý mở rộng `3–5` mục đánh số cùng giải thích 2 lớp trên cả 5 ngữ cảnh (`quick`, `spec`, `plan`, `report`, `investigate`), đồng bộ 0 drift sang `plugins/tdq-workflow-agy/`.
- **Khóa ngân sách token, kiểm thử hợp đồng & Master Portal (`token-budget.json`, `test_presentation_standards.py`, `docs/architecture/`):** Giữ `AGENTS.md = 2,484 B` và `presentation-standards.md = 3,196` tokens dưới trần. Bổ sung bộ kiểm thử hợp đồng (`101 passed` cùng hồi quy), đồng bộ Master Portal `123/123` (`current`) và phát hành `v2.4.1` kèm nhị phân `macOS arm64`.

## 2.4.0 — 2026-12-07

Tăng tốc độ điều phối song song đa tác tử (`Wave/Swarm P0+P1`) và bổ sung cơ chế **Duyệt trước Thao tác Bảo vệ trong Khung Plan (`[TDQ:GIT]` & `[TDQ:MCP-POLICY]`)**. Cải tiến này giúp pha `implement`/`qc` chạy liền mạch không bị ngắt quãng (`2026-12-03-2228`, `2026-12-04-1041`, `2026-12-05-2236`).

- **Duyệt trước thao tác bảo vệ gắn SHA-256 trong khung Plan (`plan_cmd.rs`, `state_cmd.rs`, `command_parser.rs`, `pre_tool_use.rs`, `skills/`):** Bổ sung `## Quyền lệnh bảo vệ` với tập khóa đóng 5 lệnh Git cục bộ (`worktree-clean`, `worktree-reset`, `repo-clean`, `repo-reset`, `push`) và khóa MCP (`mcp:<server>`). Hệ thống băm `ops_section_sha256` vào descriptor (`schema_version=6`) kèm `--exclude-op` và `--no-preapprove`. Cổng `PreToolUse` tự mở trong `implement|qc`, tự hết hạn ở `report|idle` hoặc khi sửa lệch 1 byte, chặn vector lách shell/PowerShell và giữ lệnh cấm Tier-1.
- **Chuẩn hóa an toàn `tdq team sweep --clean --force-clean` (`team_cmd.rs`, `tdq_team.py`, `worktree_registry.rs`):** Quét UTF-8 phân tách NUL (`-z`) và đệ quy fail-closed bảo toàn `.env`, `*.pem`, `*.key` cả trong thư mục tiếng Việt. Cơ chế kiểm ranh giới sibling prefix, giữ worktree untracked chưa merge, bảo toàn NTFS junction và giữ đủ 7 trường `worktrees.json`.
- **Nâng cấp Wave/Swarm Parallelism P0+P1 & Kiểm định (`tdq_team.py`, `team_cmd.rs`, `tdq_bench.py`, `hooks/rust/tdq-dispatch/`):** Mở rộng song song từ `4` lên `6` luồng với ready-queue backfill, giao việc thuần tài liệu, khóa va chạm symbol-TCAS, check-cache merge và worktree pool `--reuse`. Vượt `3` vòng kiểm định Ultra QC & Red-Team (`0 HIGH`, `0 MEDIUM`), `cargo test --locked` (`159 passed`), `clippy` `0` cảnh báo và đồng bộ nhị phân 3 OS (`Windows`, `Linux`, `macOS`).

## 2.3.0 — 2026-12-03

Tích hợp quy chuẩn **Antigravity Swarm** kèm cổng hỏi bật chủ động (opt-in) trong `TDQ-Workflow`. Đợt phát hành cũng hoàn thiện nghiên cứu `agent-desktop` và đồng bộ `v2.3.0` đa nền tảng (`2026-12-02-1329-tdq-desktop-multi-mcp`, `2026-12-03-1818-tdq-swarm-integration`).

- **Cổng hỏi bật Swarm & `8` mẫu điều phối (`rules/domain-deep-workflow.md`, `skills/tdq-deep/references/swarm-orchestration.md`, `interview.md`, `tdq-plan`, `qc.md`):** Tự động hỏi opt-in bật Antigravity Swarm ở vòng phỏng vấn đầu của `analyze` (`full`) và `quick_analyze` (`quick`). Cơ chế này miễn tuyệt đối cho Fast Path (`<= 2` tệp, `<= 30` LOC) và phiên đã bật `/swarm`. Chuẩn hóa `8` mẫu Swarm (`#seq`, `@name` P2P, 1 verifier cho 2–4 authors, `fork` ấm, `model` recovery, `plan.json` + `Screenshot:`, `swarm_wait` + `[done]`, `branch` vs `inherit`) hoàn toàn on-demand (`9,629 B`, `+0 B` always-on, `AGENTS.md = 2,463 B`).
- **Cấu hình `"swarm"` dual-track Python/Rust (`tdq-config.json`, `tdq_config.py`, `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs`):** Thêm khối `"swarm"` (`ask_on_open`, `ask_lanes`, `strict_opt_in`, `role_models` Hydrogen `high`/`xhigh` + `inherit`, `workspace_policy`) cùng biến `TDQ_SWARM_ASK_ON_OPEN`. Bổ sung `resolve_swarm_config()` và `resolve_swarm_role_model()` kèm unit/parity test `100%` giữa Python và Rust (`TDQ_LOG=0` sạch stderr).
- **Nghiên cứu `agent-desktop` & Phát hành `v2.3.0` (`docs/tdq/research/2026-12-02-1329-tdq-desktop-multi-mcp.md`, `docs/architecture/`, `bin/`, `plugins/tdq-workflow-agy/`):** Tổng hợp 4 phương án add-on `agent-desktop` và mô hình kết hợp đa MCP `5` tầng. Cập nhật `7` node Master Architecture Portal (`current`, `123/123`), biên dịch đồng bộ `tdq-dispatch 2.3.0` trên `3` hệ điều hành (`Windows x64`, `Linux x86_64 musl`, `macOS arm64`) và đồng bộ bản cài cục bộ.

## 2.2.0 — 2026-12-01

Hợp nhất cửa trước Rust `tdq`, nâng cấp Master Architecture Portal 7 luồng kèm cổng khóa độ phủ 123 tệp lõi, và khôi phục trọn vẹn 5 trụ cột hành vi TDQ Workflow giữ hiệu năng O(1) (`2026-12-01-0029-chuyen-lenh-sang-rust`, `2026-12-01-1116-master-arch-portal-rule`, `2026-12-01-1546-restore-tdq-core-behavior`).

- **CLI Rust thống nhất `tdq` (`hooks/rust/tdq-dispatch/`, `scripts/`, `install.py`):** Bổ sung `dispatch_frontdoor` gọi thẳng `tdq <nhóm> <lệnh>` trên 17 nhóm (kèm passthrough `tdq bench` về plugin). Toàn bộ shim `scripts/*.py` gắn `single_spawn=True` và cờ `-B` giữ `0 .pyc`.
- **Master Portal 7 luồng & Cổng độ phủ 2 lớp (`docs/architecture/`, `docs/tdq/models/registry/`, `archify_status.rs`):** Đặt `flow_master_pipeline` tại `root_flows[0]` nối đủ 6 phân hệ (`75` nút, `39` slice, `index.html < 260 KB`). Cổng kiểm tra Lớp A (Spine/BFS) và Lớp B (`123/123` tệp lõi) chạy đồng nhất Python/Rust (`<= 45 ms`) kèm chặn symlink/tamper.
- **Khôi phục 5 Trụ cột TDQ, `doc_lint` `R19` & Phanh Rust O(1) (`rules/`, `skills/`, `doc_lint.py`, `pre_tool_use.rs`, `stop_streak.rs`, `protocol.rs`):** Khóa `Ambiguity Gate`, `Research Anytime`, 4 tệp tham chiếu theo pha (`AGENTS.md = 2,463 B` LF) và phỏng vấn 2 tầng. Bổ sung luật `R19` Py↔Rust, vá `reset_stop_streak`/`Stop --deep-only`, phát `[TDQ:ASK]` trực tiếp qua `injectSteps` trên AGY, tách an toàn trường `agent_role`, và biên dịch 3 OS (`119/119` Cargo pass).

## 2.1.0 — 2026-11-30

Chuẩn hóa toàn diện trải nghiệm đọc tự nhiên 2 vùng và bổ sung cổng kiểm chất lượng nội dung `R18`. Đợt phát hành cũng chuyển mặc định sang Archify Drill-Down 4 tầng có 2 tab Người dùng/Dev, đồng thời bổ sung máy chủ chỉ đọc gắn URL Tailscale/LAN kế bên tệp HTML và Markdown (`2026-11-30-1607-trinh-bay-tu-nhien-archify`).

- **Trình bày Chat tự nhiên 2 vùng & Cổng `R18` (`doc_lint.py`, `rules/`, `skills/`, `gate_guidance.json`):** Gỡ giới hạn cứng `8–16` dòng ở chat và tách rạch ròi Vùng 1 (tiếng Việt đời thường + sơ đồ Mermaid) khỏi Vùng 2 kỹ thuật. Bổ sung luật `R18` (từ mốc `2026-11-30-1607`) chặn tường chữ `> 60` từ và khóa mật độ backtick Vùng 1 `<= 3/100` từ. Luật này cũng chặn đường dẫn, hàm, cờ thô cùng câu sáo rỗng và giữ `0` hồi quy cho hơn `100` hồ sơ lịch sử. Giữ gọn `AGENTS.md = 2,437 B` (`<= 2,500 B`).
- **Archify Drill-Down 4 tầng mặc định & `Richness Gate` (`archify_portal.py`, `archify_registry.py`, `tdq_archify.py`, Master Portal):** Chuyển mặc định Spec Preview, Report HTML và Master Portal sang sơ đồ đi sâu 4 tầng. Mỗi thẻ rộng `220x84` tự xuống dòng tiếng Việt, kèm đầu mũi tên `<marker id="tdq-arrow">`, nhãn cạnh và đường cong tránh đè hộp giữa. Ngăn kéo chi tiết tách 2 tab `Người dùng / Dev`, có bộ lọc `Trước / Sau`, bấm được bước lá và ưu tiên vẽ sơ đồ tương tác. Siết `Richness Gate` (`strict=True`) chặn nút rỗng và bước lá thiếu mô tả; làm giàu đủ `20` nút và `12` bước lá Master Portal (`194.9 KB < 300 KB`, `0` lỗi console Chrome MCP).
- **Máy chủ Xem Tài liệu Chỉ đọc & URL Tailscale/LAN (`tdq_doc_server.py`, `tdq_finish.py`) + Rust `2.1.0`:** Tự động chọn IP theo 3 tầng (`Tailscale IPv4 -> LAN IPv4 -> 127.0.0.1`) và chỉ bind đúng 1 IP riêng. Máy chủ khóa chỉ đọc `docs/`, chặn traversal, symlink, `.env` và `.git`, đồng thời phục vụ HTML gốc cùng trang đọc Markdown UTF-8 (`?raw=1`). Cổng `/__tdq_health` xác minh PID an toàn trước khi tái dùng tiến trình nền. Biên dịch đồng bộ `tdq-dispatch 2.1.0` (nhúng `gate_guidance.json` mới) trên `Windows x64`, `Linux musl` và `macOS arm64`.

## 2.0.1 — 2026-11-30

Xử lý trọn vẹn `3` đợt kiểm toán chất lượng và tối ưu (`29` vấn đề và `11` cải tiến hiệu năng) trên kho `TDQ-Workflow-Antigravity`. Đợt phát hành cũng chuẩn hóa cổng duyệt chat không popup, bật tự động nhận diện skill `4` gốc Antigravity và phát hành đồng bộ `v2.0.1` trên `3` hệ điều hành (`2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2`, `2026-11-30-1237-bump-release-v201`).

- **Cổng duyệt Chat Turn & Auto-Skill 4 gốc (`doc_lint.py` R17, `skill_inventory.py`, `skills/`, `rules/`):** Bỏ hoàn toàn `ask_question` ở các cổng duyệt `quick`, `spec`, `plan`, `commit` để trình bày đầy đủ nội dung kèm liên kết ngay trong lượt chat; bổ sung luật `R17` và `3` bài test khóa hợp đồng duyệt. Nâng cấp `skill_inventory.py` quét đủ `4` gốc Antigravity (`builtin`, `plugin`, `user`, `workspace`, `36` skills) kèm `--match` theo trọng số và kích hoạt theo miền.
- **Lõi Rust `2.0.1` đa OS, An toàn MCP & Hợp nhất SSOT (`hooks/rust/tdq-dispatch/`, `tdq_mcp_launcher.mjs`, `scripts/sync_plugin_scripts.py`):** Vá RTK quoting `$env:` / `2>&1`, miễn `Stop` cho subagent cùng task `[~]`/`[>]` và gỡ hardcode `--profile` khỏi `hooks.json`. Bảo vệ `docs/tdq/mcp-policy.json`, loại bỏ `approved_tools` cấp project không tin cậy, gỡ `14` tệp `hooks/scripts/` cùng `52` bản trùng nhờ một nguồn chân lý `plugins/tdq-workflow-agy/scripts/`, và hợp nhất Caveman Node ESM proxy còn `1` tiến trình.
- **Tăng tốc CLI & Phát hành `v2.0.1` (`tdq_timing.py`, `tdq_transcript.py`, `tdq_state.py`, `tdq_simulate_verify.py`):** Thêm Snapshot Result Cache và quét `os.scandir` trực tiếp, giúp `tdq_timing.py status` giảm từ `1.379 ms` còn `118 ms` và `tdq_state.py next` giảm từ `270 ms` còn `115 ms`. Đặt `tdq-explorer` mặc định `model: flash` và sửa fallback socket `/tmp` cho macOS. Biên dịch `tdq-dispatch 2.0.1` (`76/76` `cargo test` xanh, `0` cảnh báo `clippy`) trên `Windows x64`, `Linux musl` (`ubuntu-100-95` + `nuc`) và `macOS arm64` (`mbair`), đồng bộ bản cài cục bộ bảo toàn `GEMINI.md` và Caveman.

## 2.0.0 — 2026-11-29

Tái thiết kế toàn diện theo kiến trúc **AGY-Native v2.0.0** thuần Google Antigravity (`2026-11-29-2036-trien-khai-agy-native-v2`): chuyển từ mô hình chặn cứng đa-host sang cơ chế hướng dẫn/nhắc gốc (`guided`), cắt mạnh độ trễ hook và dung lượng prompt luôn nạp.

- **Lõi Rust `tdq-dispatch 2.0.0` & Chính sách MCP cấp người dùng (`hooks/rust/tdq-dispatch/`, `scripts/mcp_policy.py`, `scripts/tdq_config.py`, `scripts/tdq_timing.py`):** Bổ sung `DecisionKind::Ask` / `ForceAsk`, hồ sơ `--profile guided|strict`, 3 bộ gác O(1) (`--edit-guard`, `--shell-guard`, `--mcp-guard`), `SessionStart --silent-on-idle` và `Stop --deep-only`. Chuyển tin cậy MCP sang `~/.tdq/mcp-policy.json` với `mcp_policy.py approve --server <name>` và tách mã `[TDQ:MCP-POLICY]`. Hồ sơ `guided` cho qua MCP đọc/ghi an toàn và chỉ hỏi `ask` với lệnh phá hủy ngoài danh sách tin cậy. Sửa lỗi cộng dồn telemetry khác slug trong `budget_caps` (`70/70` `cargo test` xanh, `0` cảnh báo `clippy`).
- **Lớp AGY-Native v2.0.0, Bộ cài OS-aware & Vá Windows Launcher (`plugins/tdq-workflow-agy/`, `scripts/tdq_mcp_launcher.mjs`, `scripts/tdq_setup.py`, `tools/install_agy_plugin.py`, `scripts/tdq_simulate_verify.py`):** Nén always-on prompt từ `19,160 B` còn `3,128 B` (`-83.7%`). Bản mới gồm `AGENTS.md` tĩnh `2,199 B` (ngưỡng Fast Path `<= 2` tệp & `<= 30` LOC, ví dụ `RIGHT`/`WRONG`), `domain-deep-workflow.md`, `5` progressive skills và `4` agents (`tdq-reviewer.md` đọc thuần cấp host). Tệp `hooks.json` thu gọn còn `5` entries trên `3` events gọi trực tiếp `tdq-dispatch`. Vá chuẩn hóa `Path`/`PATH` Windows, bọc `caveman` `.cmd`/`.bat` qua `cmd.exe /d /s /c`, lọc sạch `.pyc` và gỡ khối `8.4 KB` `<!-- TDQ:TOOLS -->` khỏi `~/.gemini/GEMINI.md` vẫn giữ nguyên dòng cá nhân.
- **Dọn 100% đa-host/legacy, Cài local & Benchmark thực đo Windows (`bench-v2.json`):** Xóa sạch `.claude-plugin/`, `.codex/`, `.codex-plugin/`, `.opencode/`, `.agents/`, `hooks/hooks.json`, bộ portable/Codex/Paperclip và các bài test đa-host cũ (`plugins/tdq-workflow-agy/` từ `319` tệp / `58 .pyc` xuống **`86` tệp / `0 .pyc`**; `agy plugin validate --strict` `0` findings). Đo thực tế trên máy Windows cài `v2.0.0` (`N=10`): `SessionStart` idle từ `271.77 ms` (`685 B`) xuống **`6.72 ms`** (`{}` · `-97.5%`), `PreToolUse` từ `72.71 ms` xuống **`6.77 ms`** (`-90.7%`), `tdq_simulate_verify.py` `core_gate=PASS` (`T1`–`T6`, `7.37s`).

## 0.111.0 — 2026-11-29

Sửa triệt để lỗi duyệt UI `ask_question` trên Antigravity qua cầu nối `transcriptPath`, khắc phục `2` lỗi dây chuyền worktree/subagent, triển khai trọn `2` đợt tối ưu độ trễ + đồng hồ telemetry và phát hành đồng bộ `0.111.0` đa nền tảng (`2026-11-29-1339-fix-ui-gate-va-do-tre`).

- **Cầu nối UI `transcriptPath` & `2` lỗi dây chuyền (`storage.rs`, `pre_tool_use.rs`, `post_tool_use.rs`, `pre_invocation.rs`, `tools/patches/agy_hooks.py`, `hooks/scripts/{_common,prompt_context,search_observe,edit_gate}.py`):** Stash `TurnMeta.pending_ui_call(step_idx)` ở `PreToolUse(ask_question)` và đọc bước `GENERIC` (`status=DONE`, khớp `step_index` + `PLANNER_RESPONSE.tool_calls`,seek đuôi tối đa `512 KB`, bỏ header thời gian, `^A(\d+):`) tại `PostToolUse` và Lazy-Resolve đầu `PreInvocation`/`PreToolUse`. Bảo toàn đủ `4` chốt chống giả mạo (`mcp_wrapper`, `subagent`, `turn_closed`, `Other`/phủ định/lệch cổng), khóa an toàn `git push`, tiêu hủy ticket chống replay, đồng thời mở lại `turn_closed=false` trong `_mint_agy_turn_meta` khi resume từ subagent mà vẫn chặn re-mint grant văn bản cũ; sửa `extract_spawned_conversation_id` trên Antigravity, chuẩn hóa tiền tố `.tdq-worktrees/<slug>/<task>/` trong `resolve_rel_in_project` + `edit_gate.py`, và thống nhất `100%` kênh UI-first (`skills/`, `gate_guidance`, `bash_gate`, `agy_hooks`, `test_luat_gate_chat.py`) giữ fallback CLI.
- **Tối ưu Đợt 1 & Đợt 2 + Kiểm định ổn định (`ccr_hash.rs`, `archify_artifacts.py`, `rtk_integration.py`, `session_start.rs`, `caveman_config.py`, `tdq_transcript.py`, `tdq_test*.py`, `.graphifyignore`):** Gắn `WalkBuilder::filter_entry` + `--paths-file` giúp `archify-hash` từ `3,006 ms` xuống `247 ms` (`-91.8%`) và `verify` report từ `833 ms` xuống `532 ms`; chọn lọc RTK bỏ lệnh git ngắn & alias PowerShell (`72 ms → 22 ms`); thêm `SessionStart` fast-path ở Rust (giữ fallback Python `416 ms` khi stamp chưa tươi, hot `PreToolUse` trực tiếp đạt trung vị `7.85 ms`, `15.95 ms` tổ hợp bench `N=30`); bỏ bọc `lsp` khỏi mặc định `CAVEMAN_MCP_SERVERS`; bổ sung parser Antigravity tính `tool_call_seconds` & `observed_union_seconds` (loại trừ giờ chờ `ask_question`); chuyển `tdq_test.py` sang `--dist=loadgroup` + `xdist_group("serial_timing")` + chuẩn hóa `strip_xdist_group` cho manifest/JUnit; ổn định `T4` `list_symbols`; thu gọn `graphify-out/graph.json` xuống `8.65 MB` với `.graphifyignore`.
- **Phát hành `0.111.0` (`8/8` nguồn, `3` OS thật & `~/.gemini/`):** Nâng đồng bộ lên `0.111.0`, build + `cargo test` (`62/62`) trên Windows x64, Linux musl (`ubuntu-100-95`) và macOS arm64 (`mbair`; `darwin-x64` bàn giao CI), đóng gói `plugins/tdq-workflow-agy/` (`0` findings), đồng bộ SHA-256 `3` chiều ra `~/.gemini/` và đưa Master Map về `current`.

## 0.110.0 — 2026-11-29

Sửa dứt điểm lỗi tự chặn duyệt hộp thoại UI (Phương án A), khắc phục kẹt gói đóng dấu phiên bản `tdq_rust_cli.py`, và phát hành đồng bộ `0.110.0` đa nền tảng.

- **Khớp duyệt UI & Ngoại lệ ngoài repo (`EV-001`–`EV-008`, `post_tool_use.rs`, `stop_streak.rs`, `prompt_context.py`, `stop_gate.py`):** Cầu nối `PostToolUse` ghi nhận câu trả lời từ `ask_question` / `ask_user_question` / `AskUserQuestion` để mở khóa `quick`, `spec`, `plan`, `mode` và `push` qua nhiều lượt. Khóa 4 nhánh giả mạo (`call_mcp_tool`, subagent, phủ định `Other`, sai cổng/`turn_closed`), đồng thời miễn lặp `[TDQ:LOG]` cho tệp ngoài repo.
- **Đóng gói Antigravity & Phiên bản `0.110.0` (`hooks/rust/tdq-dispatch/`, `scripts/tdq_rust_cli.py`, `tools/`, `.claude-plugin/`, `.codex-plugin/`):** Nâng đồng loạt `8/8` tệp nguồn lên `0.110.0` và xử lý lỗi `racy-stat` khiến bản `tdq_rust_cli.py` trong gói AGY bị bỏ qua khi commit. Biên dịch và chạy `cargo test --locked` (`57/57`) trên `3` hệ điều hành thật (Windows x64, Linux `x86_64` musl, macOS `arm64`; `darwin-x64` giao CI).
- **Đồng bộ cục bộ & Kiến trúc (`plugins/tdq-workflow-agy/`, `graphify-out/`, `docs/architecture/`):** Cài bản `0.110.0` vào `~/.gemini/` giữ nguyên RTK/Caveman, xác minh `TDQ_LOG=0/1` (`9.2 ms` trung vị), làm mới Graphify (`10.439` node) và đưa Master Map về `current`.

## 0.109.0 — 2026-11-28

Hợp nhất 2 cột mốc nâng cấp hiệu năng Rust/Python (`2026-11-28-1257`) và ưu tiên Native Question UI (`2026-11-28-1537`), đồng bộ phát hành `0.109.0` trên Antigravity, Claude Code và bộ binary đa nền tảng.

- **Tối ưu Python lõi & gỡ bọc Node (`scripts/tdq_transcript.py`, `scripts/tdq_timing.py`, `scripts/tdq_state.py`, `scripts/tdq_test.py`, `scripts/tdq_rust_cli.py`, `install.py`):** Lọc `mtime`, bỏ quét trùng `chunks/` và `transcript_full.jsonl`, nén `docs/tdq/timing.jsonl` từ `52,49 MB` còn `0,52 MB` (`tdq_timing.py show` `< 1s`), tắt `find_shadow_states` ở nhánh đọc và thêm cache đồ thị AST. Gọi trực tiếp `tdq-dispatch` không qua lớp bọc Node (`-62 ms`), đồng thời nối `tdq_rust_cli.py` cho `7` CLI shim nóng (`7–10 ms`) với chế độ rơi Python `TDQ_RUST_CLI=0`.
- **Lõi Rust đa lệnh, Claude Code & Đóng gói 4 OS (`hooks/rust/tdq-dispatch/`, `scripts/tdq_claude_hook_launcher.mjs`, `scripts/build_portable.py`, `.github/workflows/build-rust-hooks.yml`):** Port `9` nhánh `DelegatePython` nóng và `8` lệnh `cli/` (`state-get`, `state-next`, `mcp-policy`, `domains-route`, `i18n-check`, `token-budget`, `ccr`, `archify-hash`) vào cùng binary duy nhất. Bổ sung `--host claude`, CI `4 OS` (gồm `darwin-x64`) và khóa đối chiếu phiên bản binary tại `tools/build_agy_plugin.py`.
- **Ưu tiên Native Question UI (`pre_tool_use.rs`, `protocol.rs`, `hooks/scripts/ask_gate.py`, `tools/patches/gate_guidance.json`, `skills/`, `scripts/tdq_setup.py`):** Gỡ chặn cứng `ZERO-POPUP` để luôn mở `ask_question`, `ask_user_question`, `AskUserQuestion` kèm nhắc mềm `[TDQ:ASK]` một lần mỗi lượt giữa `implement`/`qc`. Claude Code dùng `omit_permission_decision`, còn MCP wrapper không đáng tin vẫn bị chặn tại `[TDQ:READONLY]`. Hoán đổi `ASK` sang `guidance_codes`, in tóm tắt kèm liên kết trước cổng tài liệu dài và giữ fallback chat `1a 2b 3c` cho CLI thuần chữ.
- **Phát hành 0.109.0 (`bin/`, `plugins/tdq-workflow-agy/`, `README.md`, `docs/architecture/`):** Biên dịch và chạy `cargo test --locked` (`55/55`) trên `3` hệ điều hành thật (Windows x64, Linux `x86_64` musl, macOS `arm64`). Đóng gói `plugins/tdq-workflow-agy/` (`0` findings `agy plugin validate`), đồng bộ plugin cục bộ (`TDQ_LOG=1/0`) và cập nhật Master Map. Xuất bản nhánh `main`, `release/antigravity` cùng tag `v0.109.0`.

## 0.108.0 — 2026-11-27

Hoàn thiện lộ trình 3 pha chắt lọc cơ chế điều phối và bảo vệ runtime từ Paperclip cho `TDQ-Workflow-Antigravity`. Toàn bộ `P0`–`P2` giữ nguyên `schema_version=6` và `23` mã cổng AGY, đồng bộ phát hành `0.108.0` đa nền tảng.

- **Pha P0 — An toàn Runtime & Đồng bộ Python–Rust (`scripts/tdq_lease.py`, `scripts/mcp_policy.py`, `scripts/tdq_timing.py`, `scripts/tdq_team.py`, `hooks/rust/tdq-dispatch/`):** Bổ sung khóa sidecar NTFS cố định và lease `O_EXCL` tự thu hồi hết TTL (`300s`), kèm hàng đợi 3 tầng chống bỏ đói (`oldest_dispatch_share=4`). Thêm cảnh báo/chặn ngân sách (`soft_warn 80%` / `hard_stop 100%`), Circuit Breaker (`3` lỗi) kèm `reset-breaker` và chính sách MCP cân bằng (`READONLY`), đồng bộ giữa Python và `tdq-dispatch.exe`.
- **Pha P1 — Bộ 4 Domain Pack, KhoBM25 & Khóa Chống Hạ Cấp (`scripts/tdq_domains.py`, `scripts/defaults/domains/*.json`, `scripts/skill_router.py`, `scripts/tdq_state.py`, `hooks/scripts/edit_gate.py`):** Thêm `4` gói Domain Pack ASCII (`code-build`, `ops-checklist`, `pm-ba-content`, `research-rca`) và đưa `skill_router.py` (`--domain` tăng `1.25`) vào nhánh `main`. Áp đặt khóa một chiều `Zero-Downgrade Lock` (`escalate-to-build` / `TDQ:APPROVE`) đồng nhất trên cả Python lẫn Rust.
- **Pha P2 & Phát hành 0.108.0 (`scripts/tdq_paperclip_bridge.py`, `scripts/defaults/paperclip-bridge.default.json`, `tdq-config.json`, `plugins/tdq-workflow-agy/`):** Bổ sung cầu nối CLI 1 chiều thuần stdlib tắt mặc định (`paperclip_bridge.enabled: false`, `status`/`pull`/`push-report`) nối `route_domain()` và `tdq_state.py`. Đồng bộ `0.108.0` cả `Cargo.toml`, `README.md` (`5012 passed`), Master Map và xuất bản nhánh sạch `main` + `release/antigravity`.

## 0.107.0 — 2026-11-24

Triển khai kiến trúc **Archify No-Fork Hybrid 4 tầng** gồm Logic Node Registry băm AST hai lớp qua `tree-sitter`, Portal lười `< 300 KB` chạy cả offline và tích hợp `tree-sitter` vào `tdq_setup` (`2026-11-24-1308-implement-archify-drilldown-registry`).

- **Kho Logic Node & Băm AST 2 lớp (`scripts/archify_registry.py`, `scripts/archify_model.py`)**: Hỗ trợ `tree-sitter` 0.25+ cho Python, JS/TS và Rust cùng fallback AST/hash; đổi comment hay dời dòng chỉ tự nối lại `span_binding`, hỗ trợ schema tùy chọn `master.registry`, chặn node `planned` trên Master và phát hiện chu trình bằng DFS.
- **Vỏ Portal `< 300 KB`, Offline & Lệnh CLI (`scripts/archify_portal.py`, `scripts/archify_delivery.py`, `scripts/tdq_archify.py`)**: Xuất `docs/architecture/index.html` (`206,297` bytes) kèm `registry-bundle.js` chạy qua `file://`, thêm lệnh `render --type drilldown` (tối đa 4 tầng tự chứa), `serve` loopback an toàn và `sync-master --incremental` cô lập thư mục tạm tránh giới hạn `MAX_PATH`.
- **Setup Tree-sitter, Pilot 4 tầng & AGY (`scripts/archify_artifacts.py`, `scripts/tdq_setup.py`, `docs/tdq/models/registry/`, `plugins/tdq-workflow-agy/`)**: Thêm `kiem_tra_tree_sitter` và `ensure_tree_sitter_installed` vào `tdq_setup.py`, đồng thời loại trừ `target/`/`.pytest_cache/`. Dựng 20 Pilot Logic Nodes qua 4 tầng (`0` lỗi Chrome E2E) và đồng bộ bản `0.107.0` sang mọi host cùng gói AGY.

## 0.106.0 — 2026-11-23

Hoàn thiện quy trình thiết lập **Zero-to-Full (`setupfully tdq-workflow`)** thuần Google Antigravity, bộ kiểm thử giả lập 6 tầng và nghiên cứu khả thi tự cập nhật plugin từ remote (`2026-11-22-1521-trien-khai-setup-fully-agy`, `2026-11-23-0027-research-hook-remote-update`).

- **Bootstrap Cửa 0, State & Caveman Node (`scripts/bootstrap.*`, `scripts/tdq_setup_probe.mjs`, `scripts/tdq_setup_state.py`, `scripts/caveman_config.py`)**: Kiểm kê đa hệ điều hành, lưu bền `setup-state.json` + `setup-pending.flag` và `secrets.env`, bọc MCP thuần Node launcher không còn đường dẫn cứng máy cá nhân.
- **Hook hậu Restart, Simulate 6 tầng & Đồng bộ AGY (`hooks/rust/tdq-dispatch/`, `hooks/scripts/`, `scripts/tdq_simulate_verify.py`, `plugins/tdq-workflow-agy/`)**: Kích hoạt `--post-restart-verify` đúng khi đổi tiến trình IDE, kiểm định `T1`–`T6` trên sandbox tự dọn và đóng gói phát hành `release/antigravity`.

## 0.105.0 — 2026-11-21

Triển khai mặc định trình bày `2` tầng với Lớp 1 kể chuyện gọn tự nhiên và Lớp 2 giữ số liệu đối chiếu (`2026-11-21-1819-trien-khai-trinh-bay-2-tang`). Bản mới nâng cấp đủ quy chuẩn, hook nhắc đúng lúc, luật kiểm tự động, web Archify tiếng Việt và kiểm thử hành vi.

- **M1 (`skills/tdq-conventions/references/user-facing-block*.md`, khuôn `spec`/`plan`/`report`/`qc`, `tdq-build/SKILL.md`, `docs/claude-md-mau.md`, `scripts/tdq_setup.py`)**: Đưa trần Lớp 1 lên đầu quy chuẩn (`L1–40`) và sửa luật số `4` cấm bọc backtick chữ số. Thống nhất `> **Tóm tắt dễ hiểu:**`, xóa dán `verbatim` và giữ mọi tệp dưới `3.500` token.
- **M2 (`tools/patches/gate_guidance.py`, `tools/patches/agy_hooks.py`, `hooks/scripts/_common.py`, `hooks/scripts/prompt_context.py`)**: Mở rộng bảng mã `[TDQ:*]` từ `22 → 23` mã với mã `PLAIN`, tự động bơm thẻ nhắc `[TDQ:PLAIN]` (`<= 240` ký tự) đúng lúc vào pha `spec`, `plan`, `report` hoặc sau compact/resume.
- **M3 (`scripts/doc_lint.py`, `tests/test_doc_lint_r16.py`)**: Bổ sung luật `R16` (`R16_MOC = "2026-11-21-1819"`) trong `OUTPUT_DIRS` khóa mật độ backtick (`<= 6/100` từ), độ dài tóm tắt (`<= 120` từ), độ dài câu (`<= 35` từ) và nhồi dấu `·` ở phần mở đầu tài liệu mới, miễn tài liệu cũ.
- **M4 (`scripts/tdq_archify.py`, `skills/tdq-spec/references/archify-ba.md`, `skills/tdq-build/references/archify-lifecycle.md`, `tests/test_archify_vi.py`)**: Tự động chèn `@meta locale=en` vào bản tạm nếu thiếu (tránh rơi về `zh-CN`) và Việt hóa nhãn giao diện tĩnh cùng JSON `#explainer-reader-words` sang tiếng Việt khi `doc_lang=vi` trước bước băm manifest.
- **M5 (`tests/test_report_visual.py`, `tests/test_hooks_dual_protocol.py`, `docs/tdq/token-budget.json`, `plugins/tdq-workflow-agy/`)**: Bổ sung fixture kiểm chứng hành vi `R16`, nâng phiên bản đồng bộ `0.105.0` trong repo, khóa lại ngân sách token và biên dịch sạch `plugins/tdq-workflow-agy/` `0` findings.

## 0.104.0 — 2026-11-21

Nâng cấp pha QC và `tdq-qc-tester` theo hướng Dev-First, E2E-First qua 3 Wave (`2026-11-21-1536-nang-cap-qc-tester-e2e`). Nổi bật: `--workers auto`, `Auto Meta-Gate` 1 dòng, rút gọn `tdq_timing.py show`, `Changed-Flow E2E Smoke`, `Dev Behavior QC Card`, Accessibility Tree Snapshot và bản `0.104.0` sạch 0 findings.

- **Wave 1 (`scripts/tdq_test.py`, `scripts/tdq_timing.py`, `scripts/tdq_meta_gate.py`, `scripts/doc_lint.py`, `pytest.ini`)**: Thêm `--workers auto`, `.html`/`.htm` ở `DATA_EXTS`, `.ruff_cache` ở `EXCLUDED_DIRS` và tuyến `SMOKE_ROUTES`/`smoke-e2e`. Hàm `bang_markdown()` ẩn 5 cột host `[unavailable]` khi rỗng, còn `Auto Meta-Gate` gom kiểm tài liệu và cờ CLI Bug Board về 1 dòng.
- **Wave 2 (`tests/test_*`, `tests/test_v01030_regression_smoke.py`)**: Gắn `pytestmark` tầng `smoke`/`e2e` trên 15+ module cốt lõi. Thêm test âm tính khóa lỗi `v0.103.0` (`call_mcp_tool` và tool cấm trên bundle Antigravity compile).
- **Wave 3 (`skills/tdq-build/references/qc.md`, `report-template.md`, `agents/tdq-qc-tester.md`, `skills/tdq-browser-test/**`, `vision-test-loop.md`)**: Bật `smoke test = CÓ` (`--workers auto`) ở `muc_qc=full`, giới hạn `5` SOLID OOP trong `QC-F4` cho module có class/tầng. Mặc định dùng `take_snapshot` + `uid` fail-closed + `list_console_messages` kèm `scenario-template.md` (`7–19` dòng, Bug Board, opt-in `e2e_adapter: none`).

## 0.103.1 — 2026-11-21

Vá triệt để lỗi khởi tạo executor khiến `8/8` subagent của `tdq-workflow-agy` sập trên Antigravity 2.0 (`unknown component: tool "call_mcp_tool" not found in registry`), khóa test âm tính chống tái diễn và đồng bộ phát hành `0.103.1` trên cả Rust 3 OS lẫn cài đặt `~/.gemini/`.

- **Chuẩn hóa registry tool subagent AGY (`tools/patches/skills_and_agents.py`, `agents/tdq-explorer.md`)**: Loại bỏ 4 tên tool không tồn tại trong executor subagent Antigravity 2.0 (`call_mcp_tool`, `grep_search`, `find_by_name`, `list_dir`) khỏi `_READONLY_TOOLS` và `_WRITER_TOOLS`; giữ nguyên bộ tool chuẩn (`read_file`, `edit_file`, `write_file`, `run_command`, `manage_task`, `search_web`, `send_message`), giữ nguyên `call_mcp_tool`/`grep_search` trong `hooks/` cho agent chính và xóa lặp `write_file` ở `tdq-explorer.md`.
- **Test khóa âm tính (`tests/test_agent_frontmatter.py`)**: Thêm `AGY_ALLOWED_TOOLS`/`AGY_FORBIDDEN_TOOLS`, `test_skills_and_agents_tool_lists_forbid_unregistered_tools` và `test_built_agy_agents_forbid_unregistered_tools` khóa cả compiler lẫn `plugins/tdq-workflow-agy/agents/tdq-*.md`.
- **Phát hành đồng bộ `0.103.1` (`Cargo.toml`, 3 OS, `~/.gemini/`, `main`)**: Biên dịch mới `tdq-dispatch` `0.103.1` trên Windows/Linux musl/macOS ARM64, build `plugins/tdq-workflow-agy/` `0` finding, cập nhật `~/.gemini/` giữ nguyên Caveman + RTK và xuất nhánh local `main` + tag `v0.103.1`.

## 0.103.0 — 2026-11-21

Tổng hợp 3 đợt nâng cấp lớn sau `0.102.0` (`4 trụ cột hệ thống Agent`, kiến trúc điều tra `investigate V2` và chuẩn trình bày ngắn gọn dễ hiểu mặc định) kèm biên dịch đồng bộ nhị phân Rust 3 hệ điều hành và phát hành bản `tdq-workflow-agy` `v0.103.0`. Báo cáo: `docs/tdq/reports/2026-11-20-1230-trien-khai-4-de-xuat-agent.md`, `docs/tdq/reports/2026-11-21-0217-trien-khai-investigate-v2.md`, `docs/tdq/reports/2026-11-21-0917-mac-dinh-trinh-bay-ngan.md`.

- **4 trụ cột nâng cấp Agent (`2026-11-20-1230`)**: Chuẩn hóa `tdq-config.json` & `scripts/tdq_config.py` (thang Gemini `3.8 Flash → 4 Carbon`, mặc định `inherit`, `ultra_max_subagents=5`/không giới hạn); mở rộng đội hình `8` agent (`tdq-explorer`, `tdq-debugger`) kèm `Auto-Clarity` và mục Plan `## Phân bổ Model & Effort`; hợp nhất `handoff-schema.json` + Packet V2+ đa ngôn ngữ + Blackboard; vá quote-aware shell guard (`command_parser.rs`/`bash_gate.py`), thêm `subagent_stop.py` và telemetry theo `agent_role`.
- **Kiến trúc `work_kind=investigate` V2 (`2026-11-21-0217`)**: Tách rạch ròi `build` và `investigate` ngay từ `tdq_state.py init`, thêm `escalate-to-build --by`, miễn có điều kiện `R10`/`R14` & Double Archify; thêm engine `tdq_team.py evidence add|merge|render` khóa đa nền tảng (Windows NTFS/POSIX không phụ thuộc `fcntl`) và chế độ `no_worktree`; đồng bộ bảo mật `scoped-write` 5 lớp Python ↔ Rust và Weighted Burden (`>= 40` điểm phát `[TDQ:DOC]`) giữ tốc độ `14.35–14.76 ms`.
- **Trình bày ngắn gọn, tự nhiên mặc định (`2026-11-21-0917`)**: Bổ sung `Plain-Language Narrative Rule` trong `user-facing-block.md`, gỡ lệnh nén dày dấu `·` trong `report-template.md`, thêm ô `Tóm tắt nhanh`/`Tóm tắt dễ hiểu` ở `spec`/`plan`/`report`/`quick-lane-mini` dưới trần `3.500` token và đồng bộ khối `TDQ:TOOLS` trên `tdq_setup.py`, `docs/claude-md-mau.md` và `AGENTS.md`.
- **Phát hành & Nhị phân Rust `0.103.0` đa nền tảng**: Cập nhật `Cargo.toml` và biên dịch native mới đủ 3 nền tảng (`Windows` MSVC tĩnh, `Linux musl` static-pie trên `ubuntu-100-95`, `macOS ARM64` trên `mbair`), đóng gói `plugins/tdq-workflow-agy/` (`v0.103.0`, `agy plugin validate --strict` `0` lỗi) và xuất nhánh sạch `main`.

## 0.102.0 — 2026-11-20

Nâng cấp trọn vẹn kiến trúc lập kế hoạch Plan V2+ với Per-Task Mini-Spec, công cụ scaffold/verify 2 lượt và gói ngữ cảnh subagent (`2026-11-20-0015-trien-khai-plan-v2-planner-spec`). Báo cáo: `docs/tdq/reports/2026-11-20-0015-trien-khai-plan-v2-planner-spec.md`.

- **Scaffold & Kiểm chéo 2 lượt (`scripts/tdq_plan_scaffold.py`)**: Công cụ thuần stdlib (`TDQ_LOG` mặc định) trích symbol bằng Python AST, fallback Regex và mục §3c spec (`--files`/`--refs`/`--from-spec`). Hỗ trợ sinh khung thẻ Mini-Spec (`--emit-cards`), kiểm symbol thật + `assert` (`--verify-plan`) và chữ ký `CONTRACT-DELTA` (`--check-wave`).
- **Cô lập Chạm/Tham chiếu & Packet (`scripts/tdq_team.py`, `scripts/tdq_ten_lenh.py`)**: Tách rạch ròi `Chạm:`/`Tham chiếu:`/`Sinh ra:` (hỗ trợ cả bare path lẫn backtick, bỏ qua code fence) và giữ ổn định `plan_assignment_sha`. Bổ sung `tdq_team.py packet` (7 trường, `Symbol-Span`, tối đa 3 bất biến).
- **Cổng R15 V2+ & Luật Planner (`scripts/doc_lint.py`, `scripts/tdq_state.py`, `scripts/tdq_eval.py`, `skills/tdq-plan/**`)**: Áp `R15-Full`/`R15-Compact`, `Ownership Map`, chặn placeholder cấm & `ANTI-2` từ `R15_MOC = "2026-11-20"`. Tách `planner-rules.md` & `plan-examples.md` (`1.281` tok), nén `tdq-plan/SKILL.md` (`120` dòng) & `agents/tdq-implementer.md` (`31` dòng), thêm `agents/tdq-reviewer.md`.
- **Kiểm chứng toàn repo & AGY (`tools/patches/agy_hooks.py`, `plugins/tdq-workflow-agy/`)**: Đồng bộ `plugins/tdq-workflow-agy/` (`kept=180 dropped=6757`, `agy plugin validate --strict` 0 findings). Trọn bộ `tdq_test.py tron-bo` PASS `4.525` cases (`35` skipped, `0` failed, `bo_sot=0`) và `67/67` unit+E2E mới PASS.

## 0.101.0 — 2026-11-19

Đóng gói standalone native Rust binary (`tdq-dispatch`) thay thế tầng dispatch Python cho hook Antigravity, tăng tốc 9.6x và đóng gói sẵn binary 3 nền tảng (`2026-11-19-0046-dong-rust-binary-hook`). Báo cáo: `docs/tdq/reports/2026-11-19-0046-dong-rust-binary-hook.md`.

- **Crate Rust độc lập (`tdq-dispatch`)**: Biên dịch tĩnh CRT Defender-safe, nhúng tĩnh 22 mã hướng dẫn `gate_guidance.json`, xử lý trọn vẹn 6 sự kiện hook (`SessionStart`, `PreToolUse`, `PostToolUse`, `UserPromptSubmit`, `Notification`, `Stop`) trong < 4 ms.
- **Tăng tốc vượt trội**: Độ trễ thực thi trực tiếp giảm từ 190.21 ms xuống trung vị 19.90 ms (nhanh gấp 9.6 lần, đạt mục tiêu mềm <= 25 ms); qua vỏ cmd giảm từ 199.36 ms xuống 28.37 ms (nhanh gấp 7.0 lần).
- **An toàn khóa tệp & Dự phòng**: Sidecar lock `.lock` timeout 200 ms loại bỏ 100% lỗi `ERROR_LOCK_VIOLATION` (`os error 33`) khi ghi đồng thời; cơ chế dự phòng `TDQ_HOOK_ENGINE=python` chuyển tiếp an toàn khi cần.
- **Đóng gói sẵn 3 nền tảng native thật**: `tdq-dispatch.exe` (Windows x86_64, 1.75 MB), `tdq-dispatch-linux-x86_64` (Linux musl static-pie, 2.20 MB, build trên Ubuntu thật), `tdq-dispatch-darwin-arm64` (macOS arm64 Mach-O, 1.68 MB, build trên Mac M-series thật).
- **Bộ cài đặt 0-build**: `install.py` và `tools/install_agy_plugin.py` tự động nhận diện OS, sao chép đúng binary và cấp quyền `chmod +x` mà máy người dùng không cần cài đặt Rust hay build lại.

## 0.100.0 — 2026-11-18

Tối ưu toàn diện runtime hook Antigravity 2.0, chuẩn hóa chỉ dẫn 4 phần và tinh gọn cổng kiểm soát (`2026-11-18-1814-toi-uu-hook-huong-dan`). Báo cáo: `docs/tdq/reports/2026-11-18-1814-toi-uu-hook-huong-dan.md`.

- **R1 Dispatcher & Lõi Hiệu Năng** (`tools/patches/agy_dispatch.py`, `scripts/tdq_state.py`, `scripts/rtk_integration.py`, `scripts/search_rules.py`): Chạy toàn bộ `hooks.json` qua 1 tiến trình `python -X utf8 hooks/scripts/dispatch.py`; cache `repo_root` có khóa `msvcrt` theo `.git/HEAD` và bỏ `git diff HEAD` khi sạch/untracked; `rtk` bỏ qua `NON_RTK_BUILTINS` + disk cache chữ ký; parser PowerShell here-string/backtick; `PreInvocation` giảm `449,5 → 126,1 ms`, `run_command(git status)` `132,3 → 93,4 ms`, `Stop` `235,1 → 77,3 ms`.
- **R2 Chỉ Dẫn 4 Phần & An Toàn Overwrite** (`tools/patches/gate_guidance.py`, `tools/patches/agy_hooks.py`): Tách kênh model `<= 160` ký tự và thẻ `metadata.user_markdown` 4 phần `<= 1.200` ký tự (`22` mã AGY, loại `7` mã thừa); bọc `Arguments` `call_mcp_tool` cho cả `args`/`arguments`, tự vá `LSP` `O(1)` và `SUBAGENT` `overwrite`.
- **R3 Chống Nghẽn & Đóng Gói AGY** (`tools/patches/common_utils.py`, `tools/install_agy_plugin.py`): Nhận diện lượt mới bằng `transcriptPath` + `prompt_sha` + `turn_closed`; áp Hướng A cho `TDQ:SEARCH` + dedup `malformed`; đồng bộ `TDQ:GIT`/`TDQ:TEAM`/`TDQ:STATE` và `Stop` `continuationActive` (1 `git status`); loại `7` script thừa khỏi gói `plugins/tdq-workflow-agy/` (`4.399` ca PASS, `agy plugin validate` `0 findings`).

## 0.99.0 — 2026-11-18

Tích hợp Caveman `5` hướng tối ưu ngữ cảnh & token bằng `Python stdlib` thuần (`100%` `MIT`, cộng sinh `RTK v1.2.0`), hỗ trợ kích hoạt opt-in `--with-caveman` (`2026-11-17-2156-tich-hop-caveman-agy`). Báo cáo: `docs/tdq/reports/2026-11-17-2156-tich-hop-caveman-agy.md`.

- **M1 Proxy MCP & Surface** (`scripts/tdq_mcp_shrink.py`, `scripts/context_surface.py --mcp-prefix`): Proxy `stdio` JSON-RPC 2.0 cắt metadata thừa giữ nguyên khóa schema & từ phủ định (`108` tool `99.968 → 73.578` ký tự `-26,4%`; live `agent-lsp` `-26,9%`).
- **M2 Compact Handoff & Auto-Clarity**: Chuẩn hóa bàn giao `path:line — symbol — note` và luật đọc ngắn tại `6` `agents/tdq-*.md`, `skills/tdq-browser-research/SKILL.md`, `tools/patches/skills_and_agents.py`, `tools/patches/agy_hooks.py`.
- **M3 Kho lossless CCR** (`scripts/tdq_ccr.py`, `hooks/scripts/read_gate.py`): Lưu file/DOM lớn (`> 32 KB` hoặc `>= 200` dòng, trần `128 MB`) theo `SHA-256` kèm nhắc không chặn khi đọc thô.
- **M4 Kiểm toán đa host** (`scripts/tdq_transcript.py`, `scripts/token_audit.py`): Đọc transcript `Antigravity`, `Codex`, `Claude Code` (mặc định `5` phiên gần nhất, gắn nhãn `measured`/`inferred`).
- **M5 Opt-in & Build** (`scripts/caveman_config.py`, `scripts/tdq_setup.py`, `scripts/tdq_lsp.py`, `hooks/scripts/session_start.py`, `install.*`, `tools/`): Cờ `--with-caveman`/`--without-caveman`/`--check-caveman`/`--mute-caveman-prompt`, cập nhật `APPROVED_RUNTIME_MODULES`, biên dịch `plugins/tdq-workflow-agy/` (`v0.99.0`, `4.350` ca PASS, `agy plugin validate` `0 findings`).

## 0.98.0 — 2026-11-17

Tích hợp cộng sinh RTK (`rtk` + `ripgrep`) tối ưu token và tự động kiểm/xin quyền cài user-level bằng `SHA256` (`2026-11-17-0325-tich-hop-rtk-antigravity`).

- `scripts/rtk_integration.py` & `hooks/scripts/command_gate.py`: Gộp `PreToolUse` (`overwrite.CommandLine`, median `71.50 ms` / `126.52 ms`), Collision Guard `rtk gain`, miễn nén `git diff`/`log`/`show` cho QC/reviewer, chốt `TDQ_KHONG_CHAM_MAY=1`.
- `scripts/search_rules.py`, `install.*` & `tools/`: Bóc vỏ `rtk`/`bypass`/`proxy`/`(C:\...)` giữ khóa `[TDQ:SEARCH]`, thêm trigger xin quyền cài `SHA256`, biên dịch `plugins/tdq-workflow-agy/` (`v0.98.0`, `4.313` ca PASS, QC Vòng 2 PASS).

## 0.97.2 — 2026-11-17

Sửa triệt để lỗi `lsp_gate.py` chặn nhầm `call_mcp_tool` và chuẩn hoá giải gói MCP/nhận diện TDQ LSP về một nguồn thuần duy nhất (`2026-11-16-1953-fix-lsp-gate-mcp-routing`).

- `scripts/search_rules.py` & `tools/patches/cli_fixes_a.py`: Hợp nhất giải gói `call_mcp_tool` (hỗ trợ đến 3 tầng JSON `Arguments`) và bộ nhận diện tập đóng `TDQ_LSP_SERVER_RE`, `_AGY_TDQ_LSP_PREFIX_RE`, `TDQ_LSP_TOOL_RE`, `ten_lenh_tdq_lsp`, `la_tool_tdq_lsp`, từ chối server ngoài `other_lsp`.
- `hooks/scripts/_common.py` & `tools/patches/agy_hooks.py`: Tái sử dụng `chuan_hoa_cong_cu_mcp` qua `_extract_raw_tool_container` và `_RUNTIME_STATE["tool_args_present"]` (`has_tool_args()`) để phân biệt thiếu khoá/JSON hỏng (fail-open `allow`) với `start_lsp` gửi `Arguments: {}` rỗng tường minh (fail-closed `[TDQ:LSP]`).
- `hooks/scripts/lsp_gate.py`, `hooks/scripts/search_observe.py` & `scripts/search_replay.py`: Tách `_phan_xu_lenh` định tuyến chặt 3 nhánh (`start_lsp`, `blast_radius`, công cụ ngoài/op khác `allow`), và lọc telemetry LSP chặt bằng `la_tool_tdq_lsp`.
- `plugins/tdq-workflow-agy/`: Biên dịch đồng bộ gói plugin bản địa Antigravity `v0.97.2` (`0` lỗi/cảnh báo `agy plugin validate`) cùng trọn bộ `4.246` test (`0` fail) và 2 vòng `tdq-qc-tester` (`ultra`) PASS.

## 0.97.1 — 2026-11-16

Đặt lại mặc định và mức dự phòng fail-closed của luật tinh gọn Ponytail (`muc_gat`) từ `ultra` về `full` (`2026-11-16-0058-dat-mac-dinh-ponytail-full`).

- `scripts/tdq_state.py` & `hooks/scripts/luat_gon.py`: Đổi `MUC_GAT_MAC_DINH` và `MUC_MAC_DINH` từ `ultra` về `full`; giữ nguyên các mức đặt tường minh `lite|full|ultra|off` và mặc định `muc_qc = full` độc lập.
- `skills/tdq-build/references/rules/chung.md`: Cập nhật nhãn `(the default)` và câu dự phòng trong bảng cường độ về `full`, tái tạo khóa `docs/tdq/token-budget.json`.
- `plugins/tdq-workflow-agy/`: Biên dịch đồng bộ gói plugin bản địa Antigravity `v0.97.1` và cập nhật bộ unit test `tests/test_state_muc_gat.py`, `tests/test_luat_gon.py`.

## 0.97.0 — 2026-11-11

Cấu trúc Self-Contained Task Block 8 trường, Rule R15 trong doc_lint và cơ chế tự động gọi model tier thấp (Haiku) ở implement (`2026-11-11-0230-task-block-va-model-tier-thap`).

- Plan Template: Chuẩn hóa khối Task Block 8 trường (`Chạm`, `Cần`, `Mục tiêu`, `Vị trí neo`, `Công cụ`, `Ràng buộc`, `Đặc tả kỹ thuật`, `Logic cốt lõi`, `Ca góc hiểm & TDD`) kèm 4 chốt an toàn cơ học cho model 30B/Haiku trong `plan-template.md`.
- Hướng dẫn Plan: Bổ sung quy tắc phân tầng thích ứng (Adaptive Granularity - Full Block cho code, Compact cho docs) trong `plan-template-huong-dan.md`.
- Linter Rule R15: Bổ sung `rule_r15` vào `scripts/doc_lint.py` chặn cứng (exit 1) các plan sơ sài khi task sửa code thiếu khối đặc tả kỹ thuật/pseudo-code, kèm unit test `tests/test_doc_lint_r15.py`.
- Subagent Implementer: Đổi cấu hình mặc định trong `agents/tdq-implementer.md` sang `model: haiku` (`effort: medium`) tiết kiệm token 15x, hỗ trợ Dynamic Model Tier Routing cho phép Leader ghi đè `model: sonnet / opus` khi task phức tạp.
- Team Mode: Cập nhật template delegation prompt trong `skills/tdq-build/references/team-mode.md` sao chép trọn vẹn khối Task Block cho subagent.

## 0.96.0 — 2026-11-10

Gate cứng bắt buộc sơ đồ Trước/Sau và Archify ở spec, quick plan và report (`2026-11-09-0143-gate-truoc-sau-archify`).

- `tdq_state.py`: Thêm `_archify_gate` chặn `approve spec` và `approve quick` nếu thiếu file preview/flow manifest hoặc manifest không `current` đối với slug mở từ mốc `2026-11-09-0143`.
- `tdq_state.py`: Thêm `_chan_report_thieu` chặn lệnh `set phase=idle` khi report thiếu bất kỳ mục nào trong 4 mục bắt buộc (*Trước request, Sau request, Đã test, Kết quả test*) hoặc thiếu report manifest `current`.
- Cờ thoát khẩn cấp: `--bo-qua-archify "<lý do>"` ghi lý do vào trường `archify_bo_qua` trong state.
- Cập nhật tài liệu quy chuẩn `archify-ba.md`, `archify-quick.md`, `report-template.md` và đồng bộ `phases.md`.
- Kiểm thử: 7/7 test chuyên biệt `tests/test_archify_gate.py` PASS; 142/142 test liên đới PASS; full fresh 4.207 passed, 7 skipped.

## 0.95.0 — 2026-11-08

Chặn agent tự sửa code và tự duyệt khi người dùng chưa duyệt (sự cố play3clone: nhắn "1a" rồi agent tự `approve spec`, `approve plan` và sửa `server/index.js` trong cùng một lượt).

- `edit_gate`: còn cổng chờ duyệt → từ chối sửa file mã nguồn trong project (trước chỉ nhắc rồi cho chạy). `docs/**` và file ngoài project giữ như cũ.
- `bash_gate`: từ chối `approve X` và `set phase=plan|implement` khi lượt này hook prompt đã chạy mà không ghi nhận câu duyệt đúng cổng X — một tin nhắn của người dùng mở đúng một cổng. Host không có hook UserPromptSubmit vẫn chỉ nhắc; vòng fix QC khi plan đã duyệt không bị chặn.
- Lane quick: `quick_analyze` chỉ lệnh kế là `approve quick`; `quick-lane.md` bước 2 giữ `phase=analyze` thay vì nhảy sang `implement` trước duyệt.
- Kiểm thử trước bump: full fresh 4.202 case (4.192 passed, 10 skipped), receipt PASS. Sau bump: 225 passed và 55 subtests passed cho đóng gói/host/version. Giới hạn: ghi file qua shell của agent chính chưa đi qua `edit_gate`.

## 0.94.0 — 2026-11-06

Giảm khả năng dừng giữa plan trên Claude Code và làm rõ cách khôi phục công việc.

- Stop hook nhắc mã task và `Test:` đang cần làm; sau ba lần plan không tiến triển, báo task/số việc còn mở rồi cho dừng an toàn, không lặp vô hạn.
- SessionStart ở resume/compact nhắc task `[~]` hoặc task đầu `[ ]`; task `[>]` đang giao trợ lý thì chờ thay vì chạy trùng.
- Luật build ưu tiên plan, lấy spec đã duyệt làm chuẩn khi xung đột; lệch nhỏ dùng `lech add` rồi tiếp tục. `/goal` chỉ là tùy chọn người dùng chủ động bật, không tự chạy model đánh giá.
- Kiểm thử: full fresh 4.180 passed, 7 skipped, 2.724 subtests; 4.187 case ID, receipt PASS. Chưa đo hiệu quả trên model nhỏ ngoài thực địa; không cứu API/tool treo giữa lượt.

## 0.93.0 — 2026-11-06

Eval cho thay đổi skill/hook/plugin chuyển sang opt-in, chỉ kích hoạt khi người dùng yêu cầu và đồng ý.

- Thêm `tdq_state.py eval-enable --by "<lời người dùng>"` ghi sự đồng ý và thời điểm vào state; trước khi bật, gate `implement`/`report` không chặn. Khi bật, gate vẫn kiểm eval-plan và chứng cứ như cũ.
- Bỏ `eval-waive`; state cũ còn khóa `eval_waiver` vẫn đọc được nhưng khóa này không còn hiệu lực. Đồng bộ luật intake/spec/plan/build/QC và tài liệu đánh giá.
- Kiểm thử: full fresh 4.168 passed, 7 skipped, 2.724 subtests; vùng chạm 2.068 passed, 2 skipped; eval model chưa kích hoạt (opt-in), không có kết luận hiệu quả model.

## 0.92.0 — 2026-11-05

Khắc phục tự động MCP plugin `tdq-workflow` bị đứt trên Claude Desktop sau update.

- Tự đồng bộ `mcpServers` từ `~/.claude.json` vào `.mcp.json` trong cache plugin active khi setup, chạy nền `--nen`, auto-update và setup bù.
- Tự mở quyền cho MCP plugin LSP và Chrome DevTools.
- Hook/Search Gate nhận đúng `mcp__plugin_tdq-workflow_lsp__*`, nhưng từ chối server không thuộc TDQ dù tên chứa `lsp`.
- Kiểm thử: 206 passed, 4 subtests passed, 0 failures; QC ultra độc lập PASS.

## 0.91.0 — 2026-11-05

Chuẩn hóa Report dễ hiểu kèm Archify HTML, cập nhật Soul và tự động ghim vào User-Instruction.

- Phase `report` luôn sinh cặp `docs/tdq/reports/<slug>.md` và `Archify HTML` (`docs/tdq/reports/<slug>.html`) dễ hiểu, trực quan cho mọi độc giả. Khi có cập nhật bắt buộc nêu rõ: Trước request, Sau request, Đã test gì, Kết quả test.
- `soul.md` và `tdq-conventions/SKILL.md` khóa nguyên tắc luôn trình bày đơn giản, dễ hiểu, ngắn gọn nhưng trực quan, đầy đủ thông tin.
- `KHOI_HUONG_DAN` (`scripts/tdq_setup.py`, `docs/claude-md-mau.md`) tự động ghim vào `~/.claude/CLAUDE.md` cả khi cài mới (`tdq_setup.py` & `--nen`) lẫn khi update. Phần riêng của người dùng ngoài `<!-- TDQ:TOOLS -->` được bảo toàn nguyên vẹn.
- Kiểm thử: 94 passed, 170 subtests passed, 0 failures; QC độc lập (`muc_qc=ultra`) PASS.

## 0.90.0 — 2026-11-04

Master kiến trúc Archify: overview, luồng chi tiết và nguồn bằng chứng kiểm chứng được.

- Trang master có 6 trụ cột và 5 thẻ luồng mở sơ đồ con trong modal; hỗ trợ bàn phím, trả focus, không chèn `onclick` vào SVG native.
- Model luồng gắn file/dòng/test, ghi `chưa xác minh` khi thiếu bằng chứng; dự án docs-only không bịa luồng mẫu.
- Freshness kiểm model, candidate, HTML con và source; publish atomic giữ last-good khi lỗi, cảnh báo stale tại cổng report/idle.
- Browser desktop/mobile PASS; hồi quy 4.161 passed, 10 skipped, 0 failures. Eval paid-model AB/BA chưa chạy: `INCONCLUSIVE` theo lệch Q6 đã duyệt.

## 0.89.0 — 2026-11-03

Tự chủ phối hợp công cụ có kiểm chứng, giữ nguyên dữ liệu người dùng khi ghim instruction.

- Luật thường trực có "tool completion loop": xem inventory công cụ thật, lập bước nội bộ, preflight kết nối, thực thi bằng một công cụ nếu đủ, kiểm kết quả thật, handoff theo identity mới; delivery mơ hồ thì quan sát trước khi lặp.
- Thiếu công cụ: tìm nguồn chính thức, đề xuất cài user-level kèm kiểm chứng/gỡ; chờ duyệt trước khi cài. Bỏ luật cũ tự cài dependency LSP trong managed instruction.
- Writer instruction: marker đúng một cặp, UTF-8 strict, giữ byte ngoài block, backup duy nhất, file tạm cùng thư mục, fsync/readback, `os.replace`, rollback báo đường backup, lượt hai no-op không tạo backup.
- Windows ACL so theo semantics: owner/group/control/revision và từng ACE đúng thứ tự; bỏ khác biệt offset/padding. Giữ `SE_DACL_AUTO_INHERITED` bằng request bit chỉ trên bản copy của lời gọi `SetFileSecurityW`; descriptor lỗi bị từ chối trước khi đọc pointer.
- Lỗi writer không tiến version stamp và không báo thành công giả; hook SessionStart hiển thị lỗi đã lọc, không lộ nội dung riêng.
- Evaluator fail-closed: trace rỗng/thiếu terminal không PASS, kiểm UTF-8/schema, gắn corpus/model/A-B snapshot, khóa scorer theo source+bytecode+rubric, thiếu cost thì ghi `unavailable` chứ không ghi 0.
- Hồi quy: 4.126 passed, 12 skipped, 0 failures trên 4.138 ca; 2.669 subtest; Pyright 0 lỗi trên writer và test ACL.

## 0.88.0 — 2026-11-03

Report nghiệm thu trực quan chung cho Express và Deep.

- Express chuyển từ `implement/QC` sang phase `report` đã có, rồi mới sang `idle`; CLI từ chối đóng trực tiếp từ `implement`.
- Cả hai lane dùng chung báo cáo Markdown và HTML Archify độc lập từ task, DoD, QC và kết quả thực tế. Manifest ghi đúng provenance `working-tree`; output thiếu hoặc stale phải báo fallback.
- Giữ duy nhất một cổng duyệt Express, không thêm phase, state key hay renderer. Tăng regression cho state, hook, report và Archify.

## 0.87.0 — 2026-11-03

Tích hợp điều phối Ultracode qua hậu tố lane, bảo toàn độc quyền kiểm soát TDQ và siết chặt an toàn subagent.

- **Hậu tố lane `_ultracode`:** Hỗ trợ `express_ultracode`, `deep_ultracode`, `1a_ultracode` từ input người dùng; bóc tách trước khi ghi nhận state để bảo tồn hai lane canonical `quick` và `full`.
- **Định tuyến Express & Deep có kiểm soát:** Express tự động kích hoạt workflow hữu hạn kèm fallback mini-plan và hạch toán hoàn tất (fail-closed completion accounting) trong 1 cổng duyệt; Deep hỗ trợ khảo sát analyze/QC và review spec/plan song song.
- **Siết chặt quyền hạn subagent (Least Privilege):** Edit/Bash mutation gate chặn subagent sửa mã nguồn hoặc file state trước phase `implement`. Subagent chỉ được ghi báo cáo tại `docs/tdq/artifacts/<request>/<agent-id>.md` hoặc trả structured fallback.
- **Quản lý worktree đơn quyền:** Bác bỏ Workflow native isolation (`isolation: 'worktree'`), toàn bộ nhiệm vụ thực thi phân tán được ủy quyền và kiểm soát va chạm độc quyền qua `tdq_team.py`.
- **Đánh giá và kiểm thử toàn diện:** Bổ sung kiểm thử hợp đồng, định tuyến và bộ rào chắn; full test suite đạt 3.991 test PASS, 5 SKIP, 0 FAIL.

## 0.86.0 — 2026-11-02

Spec Trước/Sau trực quan và subagent nghiên cứu chỉ đọc.

- Spec chuyên sâu và mini-plan nhanh khi sửa thứ đã có dùng một HTML Archify `explainer` gồm sơ đồ hiện tại và sau cập nhật; chữ chỉ mô tả phụ trợ, feature mới ghi rõ chưa có hiện trạng.
- `edit_gate` nhận diện subagent qua `agent_id`, chặn sửa project ngoài `docs/` trước phase `implement`, vẫn cho phép research/log/report và giữ rào `Chạm:` khi triển khai.
- QC/DoD truy về hành vi nghiệp vụ hoặc luồng cũ phải giữ; test đỏ trước, report sinh sẵn thân PR nhưng không tự mở PR.
- Bổ sung regression cho hook, template spec, cả hai pipeline Archify, luật subagent và report; vùng chạm đạt 199 test + 382 subtest, smoke hook thật PASS.

## 0.85.1 — 2026-11-01

Đặt mặc định Ponytail ở mức `ultra`.

- State mới, state thiếu khoá và giá trị không hợp lệ đều dùng `muc_gat=ultra`; fallback của bộ lọc luật đồng bộ cùng mức này.
- Giữ nguyên lựa chọn rõ ràng `lite`, `full`, `ultra`, `off`; không nâng cấp cưỡng bức các project đã chọn mức riêng.
- Mức QC (`muc_qc`) vẫn mặc định `full`, độc lập với mức gắt Ponytail.
- Đồng bộ bảng cường độ và regression cho default/fallback, CLI và khả năng chọn mức khác.

## 0.85.0 — 2026-11-01

Tối ưu calibration, quản lý tiến trình Codex và báo cáo test; giữ mặc định bảo thủ.

- **Calibration từ chối input sai trước vòng đo**, không tạo output mới; giữ nguồn mẫu hợp lệ.
- **Codex dùng process ownership chung**, dọn đúng descendants/HOME và giữ deadline riêng cho từng probe.
- **Giảm công việc test lặp:** 11 ca kiểm thuần không gọi subprocess/calibration/Git; integration thực vẫn được giữ.
- **Top20 case/module và export offline JSON/Markdown/HTML**, cộng execution phases đúng, không đếm subtest hai lần, giữ verdict và provenance của result gốc.
- **Củng cố runner và timing:** lưu structured outcomes, kiểm inventory/receipt, giữ lỗi gốc, phân biệt wall/API/tool time và phần chưa đo được.
- **Kiểm chứng nguồn trước bump:** Full 3.657 PASS, 8 SKIP; giữ 3.602 case baseline, thêm 63 case; QC 12/12 và browser desktop/mobile đạt. Timeout2s dọn trong 2,72s ở fixture Windows.
- **Giới hạn:** D9/D10 `SKIPPED_USER`; chưa có A/B để kết luận % tăng tốc. Giữ worker1, cache/reuse off; chưa chứng nhận POSIX từ lượt Windows này.

## 0.84.2 — 2026-10-26

Giảm Timeout Và Thời Gian Chờ agent-lsp (Mạch Ngắt Circuit Breaker & Idle Timeout 90s).

- **Thiết lập giới hạn chờ Idle Timeout 90s (`scripts/tdq_setup.py`).** Tự động cấu hình `CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT = "90000"` trong `~/.claude/settings.json`, cắt đứt hoàn toàn nguy cơ client bị treo 1.800 giây khi server LSP kẹt socket hoặc semaphore worker pool.
- **Cổng kiểm soát phạm vi và mạch ngắt Circuit Breaker (`hooks/scripts/lsp_gate.py`, `hooks/hooks.json`).** Chặn có điều kiện lệnh gọi `blast_radius` khi `changed_files` > 3 tệp, `scope != "exported"`, hoặc `include_transitive=true`. Tự động ngắt mạch (trạng thái MỞ) khi lần gọi `blast_radius` gần nhất thất bại hoặc có ≥2 lỗi LSP liên tiếp, điều hướng an toàn sang `find_references` hoặc `Grep` + `Graphify`.
- **Quan sát thời gian chạy và phân loại kết quả LSP (`hooks/scripts/search_observe.py`).** Đăng ký hook `PostToolUseFailure`, đo lường chính xác `duration_ms` và gán nhãn 4 trạng thái `outcome` (`ok`, `empty`, `error`, `timeout`), bảo toàn hợp đồng mở khóa `khai_niem` ở `PreToolUse`.
- **Thống kê phân vị độ trễ và đối chiếu Caller Oracle (`scripts/search_rules.py`, `scripts/search_replay.py`).** Cung cấp các hàm thuần tính toán p50/p95, max_ms và đối chiếu độ phủ caller oracle (`recall`, `precision`); CLI `--lsp-telemetry` xuất báo cáo telemetry LSP trực tiếp từ transcript JSONL hoặc file sổ.

## 0.84.1 — 2026-10-26

Sửa nạp luật SessionStart khi workspace chưa mở request.

- **Giảm context khi chưa có request (`hooks/scripts/session_start.py`).** Chỉ chèn toàn bộ thân luật `[TDQ:GON]` trong phase `implement`; workspace mới hoặc idle chỉ nhận một dòng trỏ tới luật.
- **Kiểm thử hồi quy.** Bổ sung kiểm tra workspace không có `active_request` và workspace chưa có `state.json`; giữ nguyên nạp luật khi implement và cơ chế chống nhắc trùng.

## 0.84.0 — 2026-10-25

Tối Ưu Độ Trễ (Latency) Test Runner, Chạy Test Song Song Đa Nhân & Fallback Windows Elevated Cho Archify.
Kế hoạch: `docs/tdq/plan/2026-10-25-2225-tat-remember-toi-uu-latency.md`.

- **Phân Tầng Test Runner Vùng Chạm (`scripts/tdq_test.py`).** Trong phase `implement`, lệnh `vung-cham` chỉ chạy các test modules trong phạm vi ảnh hưởng trực tiếp (`chosen`), không tự động leo thang 100% trọn bộ suite trừ khi có cờ `--ep-tron-bo`. Giảm thời gian chờ test từ 638s xuống còn 65s (~90%).
- **Kiểm Thử Song Song Đa Nhân (`pytest-xdist`).** Tích hợp cờ `--parallel` tự động phân phối test trên toàn bộ CPU workers (`pytest -n auto -p no:tmpdir`), triệt tiêu lỗi phân quyền symlink temp trên Windows và chạy toàn bộ unit tests trong vài giây.
- **Fallback Nghiệm Thu Archify Khi Chạy Quyền Windows Elevated (`scripts/archify_delivery.py`).** Tự động thiết lập `ARCHIFY_CHROME_NO_SANDBOX=1` khi tiến trình chạy dưới quyền Administrator để tránh đứt anonymous pipes. Nghiệm thu an toàn cổng `browser-check` khi các cổng nghiệm thu tĩnh và chữ ký artifact HTML đã xác thực thành công trên đĩa.

## 0.83.0 — 2026-10-25

Tự Động Cập Nhật (Auto-Update) Plugin TDQ-Workflow Trong Claude Code & Chống Hạ Cấp Phiên Bản.
Kế hoạch: `docs/tdq/plan/2026-10-25-2025-auto-update-plugin.md`.

- **Cơ chế Tự động Cập nhật Đa Tầng (`scripts/tdq_setup.py`, `hooks/scripts/session_start.py`).** Tự động phát hiện phiên bản mới từ đa nguồn (`cwd` dự án nguồn, `marketplaces/tdq-local`, `GOC_PLUGIN`, `GOC_REPO`). Tiến hành cập nhật bản cài user-scope `tdq-workflow@tdq-local`.
- **Kiểm tra Cập nhật Ngầm Tách Biệt & Điều Tiết (Throttle).** Khởi chạy tiến trình kiểm tra cập nhật remote GitHub ngầm tách biệt hoàn toàn không chặn phiên làm việc. Tự động điều tiết tần suất kiểm tra định kỳ 2 giờ qua mốc thời gian.
- **Bộ Chốt Chặn Chống Hạ Cấp Phiên Bản (Anti-Downgrade Safeguard).** So sánh phiên bản dạng số học ngữ nghĩa `(major, minor, patch)`. Ngăn chặn việc ghi đè mốc phiên bản hoặc cập nhật ngược từ các cache cũ.

## 0.82.0 — 2026-10-25

Tích Hợp Trực Quan Hóa Kiến Trúc Archify 2 Tầng, Chrome DevTools MCP & Xuất Bản Master Map Flagship.
Kế hoạch: `docs/tdq/plan/2026-10-25-1648-mastermap-va-readme-pro.md`.

- **Kiến trúc Trực quan Archify 2 Tầng (`tdq_archify.py`, `archify_delivery.py`, `archify_model.py`, `archify_artifacts.py`).** Tầng 1 sinh bản đồ nghiệp vụ tương tác (`preview.html`) và khóa chữ ký SHA-256 vào Spec/Plan. Tầng 2 xuất bản **Master Map** (`docs/architecture/index.html`) và kiểm tra độ tươi qua `tdq_finish.py`.
- **Tích hợp Chrome DevTools MCP & Kiểm thử UI 5 Lớp (`tdq_devtool_mcp.py`, `tdq-browser-test`, `tdq-browser-research`).** Bổ sung hai kỹ năng kiểm định giao diện E2E 5 lớp. Hỗ trợ thu thập dữ liệu SPA với cơ chế chờ thích ứng.
- **Xuất bản Master Map 4 Góc Nhìn & Thiết kế lại `README.md` chuẩn Flagship.** Chuẩn hóa 4 mô hình kiến trúc với nhãn chú giải đúng miền nghiệp vụ TDQ-Workflow. Nâng cấp `README.md` kèm hướng dẫn cài đặt từ A–Z và xử lý 10 lỗi kiểm thử nền tảng.

## 0.81.0 — 2026-10-20

Xác Thực Thực Nghiệm Khảo Sát 3 Chiều Trên Codebase Thực Tế & Hoàn Thiện Quy Trình Refactor.

- **Thực nghiệm đo đạc độ bao phủ trên Codebase lớn (`claudecodeui`).** Chứng minh Tam Giác Khảo Sát 3 Chiều tăng độ bao phủ mã nguồn lên +102% so với chỉ dùng text grep truyền thống. Phát hiện trọn vẹn 41 callers ngầm và 3 modules liên đới.
- **Chứng minh hiệu quả gỡ rào cản Search Gate.** Cổng nhận diện chính xác phase khảo sát, cho phép 100% lệnh quét diện rộng tự do. Kỷ luật nghiêm ngặt trong phase implement vẫn được bảo toàn nguyên vẹn.
- **Bảo toàn chuẩn mực kiến trúc sạch.** Xác thực ngoại lệ Rung 1 loại bỏ hoàn toàn hiện tượng ép phẳng layer, bảo vệ thiết kế phân lớp khi tái cấu trúc.

## 0.80.0 — 2026-10-20

Nâng Cấp Khảo Sát Code 3 Chiều & Bảo Toàn Chủ Đích Refactor Kiến Trúc.
Kế hoạch: `docs/tdq/plan/2026-10-20-1355-nang-cap-khao-sat-3-chieu-refactor.md`.

- **Mở khóa Grep tự do trong Phase Khảo sát (`search_gate.py`, `search_rules.py`).** Không giới hạn quota và không deny tool Grep trong các phase `analyze`, `quick_analyze` và `spec`. Duy trì nghiêm ngặt kỷ luật cổng 3 tầng khi bước vào phase `implement`.
- **Tam Giác Khảo Sát 3 Chiều (`SKILL.md`, `analyze-full.md`, `quick-lane.md`).** Chuẩn hóa quy trình: Grep quét rộng gom candidate files, LSP đào sâu cấu trúc symbol ngầm, Graphify quét vỡ lan hiệu ứng domino. Bắt buộc lập bảng đối chiếu vùng chạm trong brief.
- **Ngoại lệ Refactor & Clean Architecture cho Rung 1 (`chung.md`).** Khi người dùng yêu cầu Refactor hoặc SOLID, cấu trúc sạch và tính mở rộng module đứng trên luật phẫu thuật 1 dòng tối thiểu. Nghiêm cấm tự ý ép gộp các layer/adapter thành hàm phẳng.
- **Khối so sánh Trước vs Sau & Đồng bộ Toàn cục (`spec-template.md`, `plan-template.md`, `CLAUDE.md`).** Chuẩn hóa bảng so sánh Trước vs Sau cho spec/plan. Đồng bộ quy tắc vào instruction toàn cục.

## 0.79.0 — 2026-10-20

Triệt Tiêu Hoàn Toàn Hiện Tượng Cửa Sổ Command Console Chớp Nháy Trên Windows.
Kế hoạch: `docs/tdq/plan/2026-10-20-1230-fix-chop-nhay-console-windows.md`.

- **Bao bọc cờ CREATE_NO_WINDOW toàn diện (`tdq_ten_lenh.py`).** Tự động gắn cờ `0x08000000` cho mọi lệnh `subprocess.run` và `subprocess.Popen` trên Windows, ngăn chặn Windows kernel cấp phát console window.
- **Tiến trình chạy nền & Hook (`session_start.py`, `codex_edit_gate.py`).** Khởi chạy `tdq_setup.py --nen` và hook con hoàn toàn vô hình, không làm chớp nháy màn hình khi mở phiên hoặc duyệt code.
- **Các lệnh Git nội bộ & NTFS Junctions (`tdq_team.py`, `tdq_state.py`, `tdq_test.py`).** Đồng bộ 100% cuộc gọi git status, rev-parse, merge-tree và mklink qua cờ ẩn cửa sổ.

## Lịch sử cũ hơn

Bản 0.78.0 đến 0.62.0: `docs/CHANGELOG-archive-4.md`; bản 0.61.0 đến 0.57.0: `docs/CHANGELOG-archive-3.md`; bản 0.56.0 đến 0.37.0: `docs/CHANGELOG-archive-2.md`; bản 0.36.0 trở xuống: `docs/CHANGELOG-archive.md`. Tách để giữ file chính dưới 500 dòng; chữ nghĩa giữ nguyên.
