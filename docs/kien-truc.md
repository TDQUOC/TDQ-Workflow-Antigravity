# Hồ sơ kiến trúc — TDQ Workflow (`AGY-Native v2.11.0`)

Trạng thái: **Đã chốt — kiến trúc AGY-Native v2.11.0** (cập nhật từ gốc 2026-08-15 lên đa host AGY/Claude/Codex v2.11.0 ngày 2026-12-24).

Nguồn sinh: cây thư mục repo · `plugins/tdq-workflow-agy/` · `hooks/rust/tdq-dispatch/` · `tdq-config.json`.

## Tầng

| Tầng | Thư mục | Trách nhiệm |
|---|---|---|
| Luật & Skills | `skills/`, `plugins/tdq-workflow-agy/{rules,skills}/`, `claude-plugin/skills/`, `codex-plugin/skills/` | Luật 2 tầng cho AGY (`AGENTS.md <= 2,500 B` + `lang-*.md` + `domain-*.md`), `CLAUDE.md`/`AGENTS.md` cho Claude/Codex và 5 progressive skills đồng bộ từ `skills/` |
| Subagents | `agents/`, `plugins/tdq-workflow-agy/agents/`, `claude-plugin/agents/`, `codex-plugin/codex-agents/` | 4 subagent đồng bộ theo host (AGY `.md`, Claude `.md` kèm `disallowedTools`/`permissionMode: plan`, Codex `.toml` `sandbox_mode = "read-only"` cho `tdq-reviewer`) |
| Hook & CLI Rust | `hooks/rust/tdq-dispatch/`, `bin/`, `{plugins/tdq-workflow-agy,claude-plugin,codex-plugin}/bin/` | Binary Rust `tdq-dispatch` 4/4 nền tảng chạy O(1) hooks (`SessionStart`, `PreToolUse`, `Stop`) qua `--host antigravity|claude|codex` và `tdq <group>` CLI |
| Script & Build | `scripts/`, `{plugins/tdq-workflow-agy,claude-plugin,codex-plugin}/scripts/`, `tools/` | `scripts/` là nguồn chân lý duy nhất lọc theo `manifest.json`; `tools/build_multi_host_plugins.py` và `scripts/sync_plugin_scripts.py` giữ 0 drift LF trên cả 3 plugin (`cli_fixes_a/b` sau `--legacy-upstream` ở `tools/build_agy_plugin.py`) |
| Test | `tests/` | Khóa parity Rust/Python, hooks đa host, linter (`doc_lint`), Archify, ngân sách token và contract `tdq-workflow-agy`, `claude-plugin/`, `codex-plugin/` |
| Dữ liệu request | `docs/tdq/` | `brief`, `spec`, `specs` (đặc tả sống), `plan`, `qc`, `reports`, `research`, `artifacts`, `models/registry`, `state.json`, `STATE.md` |

## Hiến chương (K-1..Kn)

Mọi Spec trích dẫn mã `K-x` tại `§5` thay cho chép lại nguyên văn:

| Mã | Tên ngắn | Bất biến bắt buộc |
|---|---|---|
| `K-1` | SSOT 3 Plugin | Rust (`hooks/rust/tdq-dispatch/`) ↔ Python (`scripts/`) giữ 100% parity CLI; `scripts/` lọc theo `manifest.json` đồng bộ LF 0-drift tới `plugins/tdq-workflow-agy/`, `claude-plugin/`, `codex-plugin/` qua `tools/build_multi_host_plugins.py` và `scripts/sync_plugin_scripts.py`; `skills/` chỉ nhắc `tdq <group>`. |
| `K-2` | Single-writer & Hooks | Chỉ `tdq state` (`state_cmd.rs`/`tdq_state.py`) ghi `docs/tdq/state.json` & `STATE.md` (`schema_version = 6`); giữ nguyên `hooks.json` ở `3` events / `5` entries. |
| `K-3` | Clean Code & TDD | Hàm `<= 50` dòng (`cyc <= 10`, `cog <= 15`); `TDQ_LOG=0` tắt log stderr (stdout JSON/text tinh khiết); fail-closed trên đường rẽ bảo mật; không stub; red→green TDD. |
| `K-4` | Ngân sách & Ngôn ngữ | `AGENTS.md <= 2,500 B` (mục tiêu `<= 2,150 B`), `rules/*.md <= 2,200 B`, `references/*.md <= 3,500` token (`token_budget.py`); tầng 1–2 tiếng Anh (`i18n_check.py`), tài liệu user theo `doc_lang`. |
| `K-5` | Archify & Hai Vùng | Đổi module lõi/CLI/hook/skill cập nhật `docs/tdq/models/registry/` (`tdq archify sync-master`); tài liệu giữ Zone 1 văn xuôi (`R16`/`R18` `<= 3/100w` backtick) tách biệt Zone 2. |

## Luật gọi

- `hooks/rust/tdq-dispatch/` và `scripts/` giữ 100% parity hành vi CLI; `scripts/` là nguồn chân lý duy nhất (lọc theo `plugins/tdq-workflow-agy/manifest.json`) được `tools/build_multi_host_plugins.py` và `scripts/sync_plugin_scripts.py` đồng bộ 0 drift LF tới `plugins/tdq-workflow-agy/scripts/`, `claude-plugin/scripts/` và `codex-plugin/scripts/`.
- `skills/` và `agents/` gốc biên dịch có kiểm chứng sang `plugins/tdq-workflow-agy/`, `claude-plugin/` và `codex-plugin/` (bảo toàn 100% byte LF `references/*.md` cho `token_budget.py`, giữ `plugins/tdq-workflow-agy/` đạt chuẩn `K-4`); `skills/` chỉ nhắc `tdq <group>`, cấm chép code script vào skill; `cli_fixes_a/b` trong `tools/build_agy_plugin.py` chỉ chạy khi truyền `--legacy-upstream`.
- Chỉ `tdq state` (`hooks/rust/tdq-dispatch/src/cli/state_cmd.rs` và `scripts/tdq_state.py`) được ghi `docs/tdq/state.json` và `docs/tdq/STATE.md` (schema 6); mọi nơi khác chỉ đọc qua CLI.
- File code mới bắt buộc nằm trong `hooks/rust/tdq-dispatch/`, `scripts/` (kèm đồng bộ tới 3 gói plugin theo `manifest.json`), hoặc `tools/`; đổi module kiến trúc lõi, CLI, hook, rule/skill phải cập nhật `docs/tdq/models/registry/` (`tdq archify sync-master`).
- `tests/` gọi được vào mọi tầng; không tầng runtime nào được import `tests/`.

## Hub

Các điểm nút liên kết nhiều nhất trong kiến trúc AGY-Native v2.11.0 — sửa các module này phải khai báo ở `Chạm:` và kiểm parity Rust/Python:

| # | Module / Ký hiệu | Vai trò trung tâm |
|---|---|---|
| 1 | `state_cmd.rs` / `tdq_state.py` | Máy trạng thái schema 6 (`init=analyze`), allowlist `WRITABLE_VIA_SET`, cổng duyệt `--strict`, sổ cái `spec-ledger` & `lech --kind` |
| 2 | `doc_lint_cmd.rs` / `doc_lint.py` | Kiểm chuẩn R1–R21 (`brief`, `spec` EARS/MADR-lite/SDD2, `plan`, `report`, `SKILL.md`, `rules/`) |
| 3 | `pre_tool_use.rs` / `stop_streak.rs` | Guard O(1) cho edit, khóa `Chạm:` Fail-Closed (`implement`/`qc`), chặn `ask_question` UI, MCP policy & đếm lượt `analyze_chat_turns` |
| 4 | `team_cmd.rs` / `tdq_team.py` | Chia đợt Ready-Queue, Symbol-TCAS, worktree isolation, packet & parser `Chạm:` hợp nhất |
| 5 | `archify_status.rs` / `tdq_archify.py` | Master Registry, Spec BA scaffold/preview (`planned` băm gốc ổn định), Report drilldown & richness gate |
| 6 | `verify_cmd.rs` / `tdq_verify.py` | Xác minh `tdq verify <M<k>|Q<n>>` từ sổ cái `spec-ledger` (khóa `--cmd`, không tự bịa lệnh) |
| 7 | `spec_cmd.rs` / `tdq_spec_sync.py` | Gộp delta `ADDED`/`MODIFIED`/`REMOVED` nguyên tử vào kho đặc tả sống `docs/tdq/specs/<cap>.md` và đề cử ADR |

## Đã chốt

- 2026-07-29: bỏ hẳn skill duyệt, duyệt tài liệu bằng chat thường; hook chỉ nhắc và kiểm chứng hiệu ứng thật.
- 2026-08-13: `CHANGELOG.md` giữ dưới trần 500 dòng (`doc_lint` R6); phần cũ xoay vào `docs/archive/CHANGELOG-*.md`.
- 2026-08-14: `soul.md` (nay tại `skills/tdq-deep/references/soul.md`) là luật gốc đứng trên mọi luật; đổi soul phải có user duyệt.
- 2026-08-22: ngôn ngữ chia 3 tầng — luật trong `skills/`, `agents/`, chú thích/docstring và chuỗi máy viết TIẾNG ANH; tài liệu user đọc viết theo `doc_lang` (mặc định `vi`). `scripts/i18n_check.py` gác tầng 1–2 (`i18n-allow` miễn cho chuỗi user giữ nguyên).
- 2026-09-17: nội hoá luật `TDQ:GON` ("build less than asked") — nay tích hợp khối `<!-- luat-gon:bat-dau -->` trong `skills/tdq-deep/references/soul.md` để `SessionStart` của Rust `tdq-dispatch` đọc–lọc theo `muc_gat` (`off|lite|full|ultra`).
- 2026-09-23: mức QC (`lite|full|ultra|off`, mặc định `full`, không bày `off`) do USER chọn ở cuối `analyze` hoặc cổng duyệt `quick`; bảng đối chiếu chuẩn nằm tại `skills/tdq-qc-report/references/qc.md`.
- 2026-10-03 (yêu cầu 1907): trọn bộ test (`tdq test tron-bo`) chỉ chạy ở `QC-F1` và sau vòng sửa QC cuối; giữa các bước chạy `tdq test vung-cham`.
- 2026-10-03 (yêu cầu 0732): cổng `R14` ở `approve spec` (`Đo trước` + `Dự phòng nếu trượt`, thoát khẩn bằng `--bo-qua-do`); dừng giữa chừng chỉ qua 4 loại `pause --loai` (`mat-truy-cap`, `pha-huy`, `dau-vao-user`, `tran-qc`); trượt ngưỡng chạy `lech add` rồi đi tiếp.
- 2026-10-08 (yêu cầu 2225): cổng LSP ở `init` (`lsp_module.py` / `tdq_lsp.py`, thoát `--bo-qua-lsp`), hook `[TDQ:LSP]` kiểm `language_id` và `blast_radius <= 3` file (`scope="exported"`).
- 2026-10-14 (yêu cầu 1713): mô hình 2 nhánh `dev` (phát triển đầy đủ `docs/`, `tests/`) và `main` (release sạch).
- 2026-11-29 (yêu cầu 2036): chuyển sang kiến trúc thuần Antigravity **`AGY-Native v2.0.0`** và gỡ bỏ 100% adapter đa-host (`.claude-plugin/`, `.codex-plugin/`, `.opencode/`, `.agents/`, `hooks/scripts/*.py`, `build_portable.py`, `tdq-conventions`). Toàn bộ đóng gói gọn trong `plugins/tdq-workflow-agy/` với 5 skills, 4 agents (`tdq-reviewer.md` chỉ đọc) và 5 hook entries chạy Rust `tdq-dispatch`.
- 2026-12-08 (v2.4.1 → v2.4.2): bổ sung chuẩn trình bày tự nhiên (`presentation-standards.md`, `TDQ-PRES-1..6`, 3–5 chủ đề mở rộng 2 tầng) và thống nhất tìm kiếm `LSP -> Grep -> Graphify`. Gộp mặc định `Mode thực thi:` ở `approve plan`, miễn `--type flow` cho `approve quick` (kèm `R14` nhẹ), và thêm `tdq archify scaffold --from-spec` cùng `tdq plan --check-all`.
- 2026-12-11 (v2.4.2 → v2.5.0): nâng cấp kiến trúc TDQ-JARVIS đa miền 12+1 gói với quy chế Hai Chiếc Mũ (`TDQ:CONSULT` / `TDQ:GON`) và luật khám phá `R20-1..6`. Bổ sung trí nhớ làm việc 2 tầng (`tdq memory`, `0 B` khi rảnh), 13 hồ sơ QC và bản vẽ Hologram hai nền.
- 2026-12-13 (v2.5.0 → v2.6.1): triển khai **Plain-Chat Interview 2.0**, tắt cứng `ask_question` UI toàn cục ở Rust `PreToolUse` (`interview.disable_ask_question_ui=true`, ghi đè qua `TDQ_DISABLE_ASK_QUESTION_UI=0` hoặc `docs/tdq/config.json`). Chuẩn hóa thẻ phỏng vấn trong chat (`1B+2B` Widget `<agent-embed>` + Visual Markdown có Ví dụ kèm **Đề xuất có căn cứ**: nhãn `Đề xuất` + `Vì sao đề xuất` + `Chỉ chọn phương án kia nếu...` + `Mặc định an toàn`), bộ đệm `.tdq-runtime/domain-probes.json`, luật `R17`/`R21`/`R19` và cổng `set phase=spec` / `approve quick` (`analyze_chat_turns >= 1` hoặc `--no-ask-reason`).
- 2026-12-13 (v2.6.1 → v2.7.0, **TDQ SDD 2.0**): chuyển mặc định phỏng vấn sang bảng Markdown thuần (`interview.question_ui_mode="markdown_table"`, bỏ widget phỏng vấn `<agent-embed>`). Khóa máy trạng thái qua allowlist `WRITABLE_VIA_SET`, `--strict` mặc định, sổ cái `spec-ledger` + `tdq verify`, và gác phạm vi `Chạm:` Fail-Closed ở `implement`/`qc`. Bổ sung Hiến chương `K-1..K-5`, EARS 5 mẫu, MADR-lite (`SDD2_MOC=2026-12-14-0000`), kho đặc tả sống `docs/tdq/specs/` + `tdq spec sync`, stub PBT và telemetry `md_to_code_ratio`.
- 2026-12-14 (v2.7.0 → v2.8.0, **Anti-Hang 5 Tầng, Monolith Split, Rust RTK/Memory, OS Sandbox & 2-Tier Eval**): khóa chống treo 5 tầng (`anti_hang.rs`, `tdq_test_process.py`, `tdq_mcp_launcher.mjs` + `tdq_mcp_shrink.py` EOF+`5s`, `tdq_lease.py` live-PID, `hooks.json` `5/5` timeout). Chuyển RTK (`p95=3.64ms`) & `tdq memory show` (`p95=2.91ms`) sang Rust thuần, và tách 5 monolith (`pre_tool_use/`, `state_cmd/`, `doc_lint_cmd/`, `team_cmd/`, `tdq_state*.py`) về `<= 50` LOC/hàm production. Gia cố 7 pha (`worktree_diff_sha256` gate, `finish` sidecar rollback, `127.0.0.1:18470-18490`, tiếng Việt `R16`/`R18`) kèm hộp cát OS Seatbelt/bwrap hai phía Rust-Python (`RTK_DISABLED=1`). Đảm bảo tương thích Caveman/RTK/LSP/Graphify/Python 3.9.6 và kiểm chứng Eval 2 tầng (`2026-12-14-1611-tdq-v280-upgrade-eval`).
- 2026-12-15 (v2.8.0 → v2.8.1, **Full Chrome DevTools MCP Access & Windows Tailscale Proxy**): tách cấu hình động `~/.tdq/chrome-devtools.json` mở full ổ đĩa qua cập nhật, hỗ trợ `&` ở `npx-cli.js` và chặn `!`/`&` ở `.cmd`. Khóa đa cửa sổ `isolated_when_locked` đồng bộ + SSOT `agy_launchers.py`. Giữ plugin `mcp_config.json` dưới 64 ký tự và sync riêng user `~/.gemini/config/mcp_config.json`, parity `tdq mcp approve --server a,b` + 4 bảng tool Chrome v1.16.0. Thêm HTTP proxy `--prefix` & chẩn đoán Windows Tailscale (`doc_cmd.rs` + `tdq_doc_server.py`, `2026-12-15-0014-full-mcp-access`).
- 2026-12-16 (v2.8.1 → v2.9.0, **Perf Optimization, SDD 2.0 2-Lane `lech_spec` & macOS Chrome Keychain Guard**): tối ưu DAG `tdq verify` + `pytest -n auto` + cache TTL `tdq_lsp` (`2026-12-15-0330`); tách `lech_spec` 2 làn (`CORE_HUB_FILES` + `scope-warnings.jsonl` + sao lưu Hub `GIT_INDEX_FILE` kèm `lech bac` + tiền kiểm `plan --check-all` + `[TDQ:PROGRESS]`, `2026-12-15-2334`); và chặn hộp thoại macOS Keychain `-25307` bằng vỏ bọc `ARCHIFY_CHROME` giữ pipe `fd 3/4`, cờ `_chrome_launch_args` 3 HĐH và vá cục bộ `visual-check.mjs` (`2026-12-16-0456`).
- 2026-12-19 (v2.9.0 → v2.10.0, **Friendly Concise Voice — Package A & 4/4 Cross-OS Rebuild**): bổ sung luật giọng văn 2 đối tượng `domain-chat-voice.md` (`AGENTS=2,121 B`, tổng `rules <= 9,200 B`) và đổi bảng phỏng vấn sang 3 cột kèm `voice-and-examples-vi.md` (`2,311 tok`). Làm mềm `gate_guidance.{py,json}`, gỡ lệnh ép in `[TDQ:*]` ở `session_start.rs`/`pre_tool_use/mod.rs`, và đồng bộ 96 danh từ công nghệ miễn trừ cùng 8 cụm `calque` giữa Rust/Python (`2026-12-19-0058`).
- 2026-12-24 (v2.10.0 → v2.11.0, **Multi-Host Claude Code & Codex Plugins**): mở rộng `tdq-dispatch` hỗ trợ `HostKind::Codex`, bóc tách `apply_patch` đa tệp và `MultiEdit edits[]`, dựng hai gói `claude-plugin/` (đạt `claude plugin validate --strict`) và `codex-plugin/` (kèm `.agents/plugins/marketplace.json`, `codex-agents/*.toml`), tách trình cài đặt đa host `tdq_setup_hosts.py` kèm add-on TOML/JSON và bộ sinh SSOT `tools/build_multi_host_plugins.py` (`2026-12-19-2212`).
