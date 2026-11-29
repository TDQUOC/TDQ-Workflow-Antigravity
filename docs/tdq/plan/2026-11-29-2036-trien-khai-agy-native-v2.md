# PLAN — Triển khai kiến trúc TDQ-AGY Native v2.0.0 siêu nhanh dành riêng cho Antigravity

Ngày: 2026-11-29 · Spec: ../spec/2026-11-29-2036-trien-khai-agy-native-v2.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Mode thực thi: subagent — tdq_bench đo Winner: đội (21.5 phút vs main 22.4 phút, nhanh hơn 0.9 phút trên 11 task / 7 đợt, hệ số 1.5x; ĐÃ CHỐT)
Trạng thái plan: HOÀN THÀNH

> **Tóm tắt dễ hiểu:** Kế hoạch chia năm đợt từ lõi lên bề mặt. Đợt đầu nâng cấp Rust tdq-dispatch cùng lớp MCP và launcher, sau đó dựng mới lớp rules/skills/agents/hooks của AGY-Native v2. Tiếp theo xóa sạch phần đa-host, tinh gọn bộ test, rồi cài bản v2.0.0 lên Antigravity local để đo tốc độ thực tế và chạy QC độc lập mức ultra.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành (áp cho mọi task)
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- P1 — Nâng cấp lõi Rust tdq-dispatch v2.0.0 & Tầng MCP/Config/Launcher (M1 + M2)
- P2 — Dựng lớp AGY-Native v2.0.0 & Bộ cài OS-aware (M3 + M4)
- P3 — Dọn sạch 100% đa-host/legacy & Tinh gọn bộ test AGY-v2 (M5)
- P4 — Cài Antigravity local v2.0.0, Benchmark thực đo & Cập nhật tài liệu (M6)
- P5 — Log & Test bắt buộc
- Cụm song song
- Luật file nóng (một file, nhiều task chạm)
- Definition of Done

## Phân bổ Model & Effort

> User được quyền đổi `type model` hoặc `effort` lúc duyệt plan. Thang model: `skills/tdq-conventions/references/subagent-tuning.md`.

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` (P1–P4) | `tdq-implementer` (song song P1) + Leader hợp nhất P2–P4 | `inherit` | `high` | Rust `tdq-dispatch` + Python/JS + AGY content + test cleanup |
| `qc` (`ultra`) | `tdq-qc-tester` độc lập + Leader live runtime | `inherit` | `high` | Mức `ultra`: `cargo test` + `pytest` trọn bộ + `tdq_simulate_verify` + benchmark + QC độc lập |
| `report` | Leader tổng hợp báo cáo 4 phần & Archify HTML | `inherit` | `medium` | Render Archify HTML + đối chiếu benchmark Trước → Sau |

## Quy tắc thi hành (áp cho mọi task)

1. Thứ tự phase là thứ tự phụ thuộc — không đảo.
2. Mỗi task: đánh `[~]` (hoặc `[>]`) khi bắt đầu → chạy test đỏ trước → sửa/code → test xanh → đánh `[x]` NGAY vào file này.
3. Không đụng máy `haolt`, không push, không chạm nhánh `main`.
4. Mọi lệnh chạm `tdq_state.py` trong test bắt buộc đặt `TDQ_PROJECT_DIR=<thư mục tạm>` ngay trên lệnh.
5. QC FAIL → thêm task fix `QCn.x` vào file này và chạy lại cho tới khi PASS.
6. Tuân thủ 6 mã cấm cơ học (`ANTI-1..ANTI-6`), hàm `<= 50` dòng, `TDQ_LOG=0` tắt log.

## Thiết kế Trước vs Sau

| Khía cạnh | Hiện trạng v0.111.0 (Trước) | Thiết kế mới AGY-Native v2.0.0 (Sau) |
|---|---|---|
| Always-on prompt (`idle`) | `19,160 B` (`GEMINI.md` 8.4 KB + `AGENTS.md` 4.1 KB + 12 skills + 8 agents + `SessionStart` 706 B) | `<= 5,000 B` (`GEMINI.md` TDQ `0 B`, `AGENTS.md` ~1.8 KB tĩnh, 5 skills, 4 agents, `SessionStart` `idle` `0 B`) |
| `hooks.json` & đường chạy | 12 entries (6 events, 7 `PreToolUse`, `PostToolUse`, `Pre/PostInvocation`) qua `node.exe` (+53–60 ms) | `<= 5` entries (3 events: `SessionStart`, 3 `PreToolUse` O(1)/regex hẹp, `Stop --deep-only`) gọi thẳng `<INSTALLER_BIN>` (~18 ms) |
| Xử lý MCP ngoài & đa-host | Chặn cứng `[TDQ:READONLY]` từng tool; gánh Claude/Codex/OpenCode/Aider/Paperclip (278 tệp plugin) | MCP đọc = 0 hook, `write` = cho qua (`guided`), `destructive` ngoài `~/.tdq/mcp-policy.json` = native `ask`; 100% AGY-only (`<= 90` tệp, 0 `.pyc`) |

*Đối chiếu sơ đồ kiến trúc:* Đã đối chiếu bản xem trước `docs/tdq/spec/2026-11-29-2036-trien-khai-agy-native-v2-preview.html` và manifest `current` `docs/tdq/spec/2026-11-29-2036-trien-khai-agy-native-v2-preview.manifest.json`.

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)

- Ngôn ngữ: English comments/CLI · `utf8_io` · `TDQ_LOG=0` tắt log · hàm `<= 50` dòng (`cyc <= 10`, `cog <= 15`) · không import ngược `scripts/` → `hooks/`.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `DecisionKind::Ask / ForceAsk` & `--profile guided\|strict` | `hooks/rust/tdq-dispatch/src/protocol.rs`, `pre_tool_use.rs` (`T1.1`) | `T2.1`, `T2.2`, `T4.1` |
| User trust `~/.tdq/mcp-policy.json` & `approve --server` | `scripts/mcp_policy.py`, `scripts/tdq_config.py` (`T1.2`) | `T1.1`, `T2.2`, `T3.2` |
| Windows `Path`/`PATH` & `caveman` `.cmd` guard + `GEMINI.md` cleanup | `scripts/tdq_mcp_launcher.mjs`, `scripts/tdq_setup.py` (`T1.3`) | `T2.2`, `T4.1` |
| AGY-v2 `AGENTS.md`, 5 skills, 4 agents, `hooks.json` O(1) | `plugins/tdq-workflow-agy/` (`T2.1`) | `T2.2`, `T3.2`, `T4.1` |
| Installer OS-aware `<INSTALLER_BIN>` & `tdq_simulate_verify.py` v2 | `tools/install_agy_plugin.py`, `scripts/tdq_simulate_verify.py` (`T2.2`) | `T3.2`, `T4.1` |

## P1 — Nâng cấp lõi Rust tdq-dispatch v2.0.0 & Tầng MCP/Config/Launcher (M1 + M2)

- [x] **T1.1** (e18m) Nâng cấp Rust `tdq-dispatch` lên `v2.0.0`: thêm `DecisionKind::Ask` & `ForceAsk` (`protocol.rs`), `--profile guided|strict`, `--edit-guard` O(1), `--mcp-guard` (`overwrite` `start_lsp`/`blast_radius` + `ask` MCP `destructive` ngoài `~/.tdq/mcp-policy.json`, tách `[TDQ:MCP-POLICY]`), `Stop --deep-only` O(1), `SessionStart --silent-on-idle`, đọc config plugin + env + lọc slug `budget_caps`, build release `tdq-dispatch.exe` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml && plugins\tdq-workflow-agy\bin\tdq-dispatch.exe --version`
  - Req: `§1 M1, §2 #1, §3c, §6 Q1` · Ngoài phạm vi: `GIỮ NGUYÊN` các chốt bảo mật Tầng 1 (`--force` push, `Co-Authored-By`, nhánh AI, `curl|sh`, `-ep bypass`, `state.json`/`.tdq-runtime/`)
  - Chạm: `hooks/rust/tdq-dispatch/Cargo.toml`, `hooks/rust/tdq-dispatch/src/protocol.rs`, `hooks/rust/tdq-dispatch/src/main.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `hooks/rust/tdq-dispatch/src/events/session_start.rs`, `hooks/rust/tdq-dispatch/src/events/stop_streak.rs`, `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`
  - Cần: Không
  - Giao tiếp: Consumes: `docs/tdq/state.json`, `~/.tdq/mcp-policy.json`, `tdq-config.json` | Produces: `tdq-dispatch.exe` `2.0.0` JSON `ask`/`force_ask`/`overwrite`/`allow`/`deny`
  - Neo & Công cụ: Sửa trực tiếp `protocol.rs` (`DecisionKind`), `main.rs`, `pre_tool_use.rs`, `session_start.rs`, `stop_streak.rs` rồi biên dịch `cargo build --release`
  - Trước → Sau: `v0.111.0` chỉ có `Allow/Deny/Continue`, chặn cứng mọi MCP write & `PreInvocation` động → `v2.0.0` có `Ask/ForceAsk`, O(1) `idle` fast-allow (`0 B`), `--profile guided` mặc định
  - Tiêu chí chấp nhận (EARS): KHI chạy `SessionStart --silent-on-idle` ở `idle`, HỆ THỐNG PHẢI trả `{}`; KHI gọi MCP `destructive` chưa tin cậy hoặc `git push` ở `guided`, PHẢI trả `ask`/`force_ask`; KHI gọi `start_lsp`/`blast_radius`, PHẢI `overwrite` an toàn
  - Logic cốt lõi: Mở rộng `DecisionKind` + `HookDecision::ask/force_ask`; đọc user trust `~/.tdq/mcp-policy.json`; thêm nhánh O(1) `stat(state.json)` đầu `edit_guard`, `stop_deep_only`, `session_start_silent`
  - Ca góc hiểm & Assert: `state.json` vắng/hỏng vẫn chặn sửa tay `state.json`; `~/.tdq/mcp-policy.json` vắng coi như rỗng · `assert_eq!(d.decision, DecisionKind::ForceAsk)` · Tiến độ: đã xong `Cargo.toml`/`protocol`/`session_start`/`stop_streak`/`pre_tool_use`, hoàn tất `main.rs` + build release

- [x] **T1.2** (e10m) Nâng cấp `scripts/mcp_policy.py`, `scripts/tdq_config.py` và `scripts/tdq_timing.py`: hỗ trợ tệp tin cậy cấp user `~/.tdq/mcp-policy.json`, lệnh `mcp_policy.py approve --server <name>`, tách mã `[TDQ:MCP-POLICY]`, biến env `TDQ_ENFORCEMENT_PROFILE`/`TDQ_MCP_QUARANTINE_ENABLED`, và lọc slug `active_request` ở `check_budget_status` — Test: `py -3 -X utf8 -m pytest tests/test_mcp_policy_v2.py -v`
  - Req: `§1 M2, §2 #2, §3c` · Ngoài phạm vi: `GIỮ NGUYÊN` `scripts/tdq_state.py` và `scripts/tdq_lease.py`
  - Chạm: `scripts/mcp_policy.py`, `scripts/tdq_config.py`, `scripts/tdq_timing.py`, `tests/test_mcp_policy_v2.py` (tạo mới)
  - Cần: Không
  - Giao tiếp: Consumes: `~/.tdq/mcp-policy.json`, `tdq-config.json`, `docs/tdq/config.json` | Produces: `load_user_trusted_servers`, `approve_server`, `enforcement_profile`, slug-scoped budget check
  - Neo & Công cụ: Sửa `scripts/mcp_policy.py` (`evaluate_tool_call`), `scripts/tdq_config.py`, `scripts/tdq_timing.py` và tạo mới `tests/test_mcp_policy_v2.py`
  - Trước → Sau: Phép giao `baseline & trusted` khóa cứng 7 server, duyệt từng tool lẻ, `budget` cộng dồn toàn file → User trust theo server `~/.tdq/mcp-policy.json`, `approve --server`, `guided` mặc định, `budget` lọc đúng slug
  - Tiêu chí chấp nhận (EARS): KHI chạy `mcp_policy.py approve --server robloxstudio`, HỆ THỐNG PHẢI ghi `robloxstudio` vào `~/.tdq/mcp-policy.json` và `evaluate_tool_call` cho qua không chặn; KHI đọc telemetry có 2 slug khác nhau, `check_budget_status` CHỈ cộng đúng slug hiện tại
  - Logic cốt lõi: Thêm `_load_user_policy()` đọc `~/.tdq/mcp-policy.json` (hợp nhất vào `full_trusted` độc lập với workspace); thêm `--server` ở `approve`; thêm `enforcement_profile` vào `DEFAULT_CONFIG["p0"]`
  - Ca góc hiểm & Assert: Workspace `docs/tdq/mcp-policy.json` không thể tự chèn `trusted_servers` bỏ qua user trust · `assert res["decision"] == "allow"` và `assert res_untrusted["code"] == "MCP-POLICY"`

- [x] **T1.3** (e8m) Vá `scripts/tdq_mcp_launcher.mjs` (chuẩn hóa khóa `Path`/`PATH` trên Windows + bọc `caveman` `.cmd`/`.bat` qua `cmd.exe /d /s /c`) và cập nhật `scripts/tdq_setup.py` gỡ tự động bơm khối `8.4 KB` `<!-- TDQ:TOOLS -->` vào `~/.gemini/GEMINI.md` (thêm hàm dọn sạch khối cũ khi cài v2.0.0) — Test: `node --check scripts/tdq_mcp_launcher.mjs && py -3 -X utf8 -m pytest tests/test_agy_launcher_v2.py -v`
  - Req: `§1 M2, §2 #2, §6 Q2, Q4` · Ngoài phạm vi: `GIỮ NGUYÊN` nội dung cá nhân ngoài khối `<!-- TDQ:TOOLS -->...<!-- /TDQ:TOOLS -->` của `~/.gemini/GEMINI.md`
  - Chạm: `scripts/tdq_mcp_launcher.mjs`, `scripts/tdq_setup.py`, `tests/test_agy_launcher_v2.py` (tạo mới)
  - Cần: Không
  - Giao tiếp: Consumes: `process.env` Windows, `~/.gemini/GEMINI.md` | Produces: `buildChildEnv` case-insensitive `PATH`, `buildSpawnSpec` `.cmd` guard, `strip_tdq_block_from_gemini_md`
  - Neo & Công cụ: Sửa hàm buildChildEnv và buildSpawnSpec trong `scripts/tdq_mcp_launcher.mjs`, cập nhật pin `GEMINI.md` trong `scripts/tdq_setup.py` và tạo `tests/test_agy_launcher_v2.py`
  - Trước → Sau: Windows `Path` viết thường làm rơi `PATH` của `agent-lsp`, `python3.cmd` ném `EINVAL`, và `tdq_setup.py` bơm 8.4 KB trùng lặp vào `GEMINI.md` → `PATH` nguyên vẹn, `caveman` `.cmd` chạy sạch, `GEMINI.md` có `0 B` khối TDQ thừa
  - Tiêu chí chấp nhận (EARS): KHI truyền `baseEnv = { Path: "C:\\Windows;C:\\npm" }` trên `win32`, `buildChildEnv` PHẢI giữ nguyên đầy đủ các thư mục trong `env.PATH`; KHI chạy dọn `GEMINI.md`, PHẢI xóa sạch khối `<!-- TDQ:TOOLS -->` nhưng giữ nguyên dòng cá nhân bên ngoài
  - Logic cốt lõi: Quét case-insensitive khóa `path` trong `buildChildEnv`; bọc `/\.(cmd|bat)$/i` qua `cmd.exe /d /s /c` ở `mode === "caveman"`; thay pin 8.4 KB bằng strip-clean trong `tdq_setup.py`
  - Ca góc hiểm & Assert: `GEMINI.md` chỉ có dòng ngôn ngữ cá nhân phải còn nguyên sau dọn · `assert "<!-- TDQ:TOOLS -->" not in cleaned and "tiếng Việt" in cleaned`

**Xong P1 khi**: `cargo test` PASS 100%, `tdq-dispatch.exe --version` in `2.0.0`, `test_mcp_policy_v2.py` và `test_agy_launcher_v2.py` PASS 100%.

## P2 — Dựng lớp AGY-Native v2.0.0 & Bộ cài OS-aware (M3 + M4)

- [x] **T2.1** (e14m) Viết mới lớp nội dung `AGY-Native v2.0.0`: `rules/AGENTS.md` (~1.8 KB tĩnh 100%, 3 làn có ngưỡng số + RIGHT/WRONG + <= 6 bất biến), `rules/domain-deep-workflow.md` (`model_decision`), hợp nhất 12 skills → 5 progressive skills (`tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report`, `tdq-setup`, đồng bộ `skills/` & `plugins/tdq-workflow-agy/skills/`), thu gọn 8 agents → 4 agents (`tdq-explorer`, `tdq-implementer`, `tdq-qc-tester`, `tdq-reviewer` khóa `tools:` đọc thuần), `hooks.json` O(1) (5 entries), `plugin.json` `2.0.0`, `tdq-config.json` `2.0.0`, và `tools/patches/gate_guidance.json` (thêm `[TDQ:MCP-POLICY]`) — Test: `py -3 -X utf8 -m pytest tests/test_agy_v2_budget.py -v`
  - Req: `§1 M3, §2 #3, §6 Q2` · Ngoài phạm vi: `GIỮ NGUYÊN` `skills/tdq-conventions/references/soul.md` (chuyển thành tài liệu tham chiếu dưới `skills/tdq-deep/references/soul.md` và giữ bản gốc nếu được tham chiếu)
  - Chạm: `plugins/tdq-workflow-agy/plugin.json`, `plugins/tdq-workflow-agy/hooks.json`, `plugins/tdq-workflow-agy/tdq-config.json`, `plugins/tdq-workflow-agy/rules/AGENTS.md`, `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md` (tạo mới), `plugins/tdq-workflow-agy/rules/domain-mcp-first.md`, `plugins/tdq-workflow-agy/agents/tdq-reviewer.md`, `plugins/tdq-workflow-agy/agents/tdq-explorer.md`, `plugins/tdq-workflow-agy/agents/tdq-implementer.md`, `plugins/tdq-workflow-agy/agents/tdq-qc-tester.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/SKILL.md` (tạo mới), `plugins/tdq-workflow-agy/skills/tdq-spec/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-plan/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-qc-report/SKILL.md` (tạo mới), `plugins/tdq-workflow-agy/skills/tdq-setup/SKILL.md`, `skills/tdq-deep/SKILL.md` (tạo mới), `skills/tdq-spec/SKILL.md`, `skills/tdq-plan/SKILL.md`, `skills/tdq-qc-report/SKILL.md` (tạo mới), `skills/tdq-setup/SKILL.md`, `agents/tdq-reviewer.md`, `agents/tdq-explorer.md`, `agents/tdq-implementer.md`, `agents/tdq-qc-tester.md`, `tools/patches/gate_guidance.json`, `tdq-config.json`, `tests/test_agy_v2_budget.py` (tạo mới)
  - Cần: `T1.1`, `T1.2`, `T1.3`
  - Giao tiếp: Consumes: Rust CLI flags từ `T1.1`, `[TDQ:MCP-POLICY]` từ `T1.2` | Produces: bộ rules/5 skills/4 agents/`hooks.json` O(1) đạt chuẩn `<= 5,000 B` always-on
  - Neo & Công cụ: `write_file`/`edit_file` dựng 5 skills, 4 agents, rules, `hooks.json`, `plugin.json` + đồng bộ `skills/` & `plugins/tdq-workflow-agy/`
  - Trước → Sau: 19.16 KB always-on, 12 skills, 8 agents, 12 hook entries → `<= 5,000 B` always-on, 5 progressive skills, 4 agents (`tdq-reviewer` đọc thuần), `<= 5` hook entries
  - Tiêu chí chấp nhận (EARS): KHI đo tổng `AGENTS.md` + mô tả 5 skill + tóm tắt 4 agent, TỔNG PHẢI `<= 5,000 B`; `hooks.json` PHẢI có `<= 5` entries và `0` `PostToolUse`/`PreInvocation`/`PostInvocation`; `tdq-reviewer.md` PHẢI không chứa `edit_file`/`write_file`/`run_command`
  - Logic cốt lõi: Xóa skill/agent cũ trùng lặp trong `plugins/tdq-workflow-agy/` & `skills/`; giữ đủ khuôn Spec/Plan/QC/Archify trong 5 skill mới; cập nhật `plugin.json` & `tdq-config.json` lên `2.0.0`
  - Ca góc hiểm & Assert: Giữ `Soul: chất lượng > runtime > context cost` ở `AGENTS.md` và `tdq-deep` · `assert always_on_bytes <= 5000 and len(hook_entries) <= 5` · Tiến độ: xong rules/plugin.json/hooks.json/tdq-config, tiếp tục agents + 5 skills

- [x] **T2.2** (e10m) Cập nhật `tools/install_agy_plugin.py`, `tools/patches/agy_manifests.py`, và `scripts/tdq_simulate_verify.py` cho `AGY-Native v2.0.0`: sinh đường dẫn `<INSTALLER_BIN>` đúng theo OS (`bin\tdq-dispatch.exe` Win / `./bin/tdq-dispatch` Unix), tự động lọc bỏ `.pyc` & script đa-host thừa (`<= 90` tệp plugin), gỡ khối `<!-- TDQ:TOOLS -->` cũ khỏi `GEMINI.md` khi cài, và cập nhật `tdq_simulate_verify.py` xác minh đủ 6 tầng v2.0.0 — Test: `py -3 -X utf8 -m pytest tests/test_install_agy_v2.py -v`
  - Req: `§1 M4, §2 #3, #5, §6 Q4, Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` cơ chế `--backup` an toàn và không sửa file ngoài target plugin/`GEMINI.md`
  - Chạm: `tools/install_agy_plugin.py`, `tools/patches/agy_manifests.py`, `tools/patches/common_utils.py`, `scripts/tdq_simulate_verify.py`, `plugins/tdq-workflow-agy/scripts/tdq_simulate_verify.py`, `tests/test_install_agy_v2.py` (tạo mới)
  - Cần: `T1.1`, `T1.3`, `T2.1`
  - Giao tiếp: Consumes: `plugins/tdq-workflow-agy/` (`T2.1`) | Produces: bộ cài v2.0.0 sạch `.pyc`, `<INSTALLER_BIN>` đúng OS, và verifier 6 tầng v2.0.0
  - Neo & Công cụ: Sửa `tools/install_agy_plugin.py`, `tools/patches/agy_manifests.py`, `scripts/tdq_simulate_verify.py`, đồng bộ vào `plugins/tdq-workflow-agy/scripts/` và tạo `tests/test_install_agy_v2.py`
  - Trước → Sau: Installer cũ giữ 278 tệp (56 `.pyc`), giữ 12 hook entries cũ và pin 8.4 KB `GEMINI.md` → Installer v2.0.0 cài `<= 90` tệp (0 `.pyc`), sinh lệnh binary theo OS cho 5 entries O(1), dọn khối TDQ thừa khỏi `GEMINI.md`
  - Tiêu chí chấp nhận (EARS): KHI chạy `install_agy_plugin.py` vào thư mục tạm, HỆ THỐNG PHẢI cài `<= 90` tệp với `0` `.pyc`, `hooks.json` đích chứa `bin\tdq-dispatch.exe` (Windows), và `tdq_simulate_verify.py` trả `core_gate == "PASS"`
  - Logic cốt lõi: Thay `<INSTALLER_BIN>` khi chuyên biệt hóa `hooks.json`; lọc `__pycache__`/`*.pyc` khi copy; đồng bộ các script lõi đã sửa vào `plugins/tdq-workflow-agy/scripts/`; cập nhật `T2`/`T6` của `tdq_simulate_verify.py` khớp 3 events & 4 agents v2.0.0
  - Ca góc hiểm & Assert: Chạy test trong thư mục tạm không chạm `~/.gemini/` thật (`TDQ_KHONG_CHAM_MAY=1`) · `assert pyc_count == 0 and file_count <= 90`

**Xong P2 khi**: `test_agy_v2_budget.py` và `test_install_agy_v2.py` PASS 100%, `plugins/tdq-workflow-agy/` có `<= 90` tệp (0 `.pyc`) và always-on `<= 5,000 B`.

## P3 — Dọn sạch 100% đa-host/legacy & Tinh gọn bộ test AGY-v2 (M5)

- [x] **T3.1** (e10m) Xóa sạch 100% tệp đa-host/legacy khỏi repo: `.claude-plugin/`, `.codex/`, `.codex-plugin/`, `.opencode/`, `.agents/`, `hooks/hooks.json`, các script/hook non-AGY (`scripts/build_portable.py`, `scripts/tdq_portable.py`, `scripts/tdq_claude_hook_launcher.mjs`, `scripts/tdq_codex.py`, `scripts/paperclip_*.py`, `hooks/scripts/codex_edit_gate.py`, `hooks/scripts/agy_pretooluse_gate.py`, `hooks/scripts/agy_stop_gate.py`, `hooks/scripts/doc_file_gate.py`, `hooks/scripts/stop_batch_checker.py`, …) và toàn bộ `__pycache__/*.pyc` trong `plugins/tdq-workflow-agy/` — Test: `py -3 -X utf8 -c "import pathlib; banned=['.claude-plugin','.codex','.codex-plugin','.opencode','.agents','hooks/hooks.json']; assert all(not pathlib.Path(b).exists() for b in banned); pycs=list(pathlib.Path('plugins/tdq-workflow-agy').rglob('*.pyc')); files=[f for f in pathlib.Path('plugins/tdq-workflow-agy').rglob('*') if f.is_file()]; assert len(pycs)==0 and len(files)<=90; print(f'CLEAN_OK files={len(files)} pycs=0')"`
  - Req: `§1 M5, §2 #4, §6 Q4` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ script lõi Deep Path (`tdq_state.py`, `tdq_archify.py`, `tdq_lsp.py`, `tdq_setup.py`, `tdq_finish.py`, `mcp_policy.py`, `doc_lint.py`, `tdq_simulate_verify.py`, `tdq_mcp_launcher.mjs`, `tdq_timing.py`, `tdq_config.py`, `tdq_lease.py`, `tdq_test.py`)
  - Chạm: `.claude-plugin/plugin.json`, `hooks/hooks.json`, `plugins/tdq-workflow-agy/plugin.json`
  - Cần: `T2.1`, `T2.2`
  - Giao tiếp: Consumes: danh sách Nhóm A từ `t1-1-overhead-multihost.md` | Produces: cây repo 100% Antigravity-only sạch `.pyc`
  - Neo & Công cụ: `run_command` xóa các thư mục/tệp đa-host & legacy đã kiểm kê + kiểm tra lại không còn import gãy trong script lõi
  - Trước → Sau: 278 tệp plugin + 5 adapter host khác + 52 script legacy → 0 adapter host khác, `<= 90` tệp plugin (0 `.pyc`)
  - Tiêu chí chấp nhận (EARS): KHI kiểm kê sau xóa, HỆ THỐNG PHẢI có `0` thư mục đa-host, `0` tệp `.pyc` trong `plugins/tdq-workflow-agy/`, tổng số tệp plugin `<= 90`, và mọi script lõi Deep Path vẫn import bình thường
  - Logic cốt lõi: Xóa theo đúng danh sách Nhóm A đã kiểm chứng; kiểm `py_compile` toàn bộ script còn lại trong `scripts/` và `plugins/tdq-workflow-agy/scripts/`
  - Ca góc hiểm & Assert: Không xóa nhầm bất kỳ script nào được `tdq_state.py`/`tdq_finish.py`/`tdq_setup.py`/`tdq_archify.py` import · `py_compile` exit 0

- [x] **T3.2** (e14m) Dọn các tệp test cũ chỉ kiểm hành vi đa-host/legacy đã xóa, cập nhật các bài test lõi AGY bị lệch sang hợp đồng `v2.0.0`, và chạy trọn bộ `pytest` AGY-v2 + `cargo test` đạt 100% PASS (`0 failed`) — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml && py -3 -X utf8 -m pytest tests/ -q`
  - Req: `§1 M5, §2 #4, §6 Q1, Q4` · Ngoài phạm vi: `GIỮ NGUYÊN` chuẩn test hành vi thật (cấm `ANTI-2` `assert True`)
  - Chạm: `tests/test_mcp_policy_v2.py`, `tests/test_agy_launcher_v2.py`, `tests/test_agy_v2_budget.py`, `tests/test_install_agy_v2.py`
  - Cần: `T3.1`
  - Giao tiếp: Consumes: toàn bộ `tests/test_*.py` | Produces: bộ test AGY-v2 xanh 100% (0 failed)
  - Neo & Công cụ: Chạy `pytest --collect-only` / `pytest -q` phân loại test gãy do xóa đa-host (xóa đồng bộ) vs test lõi cần cập nhật khớp v2.0.0 → chạy lại trọn bộ tới khi `0 failed`
  - Trước → Sau: 251 module test cũ chứa hàng chục test Claude/Codex/OpenCode/Paperclip/portable/12-hook cũ → Bộ test AGY-v2 tinh gọn, phản ánh đúng hành vi v2.0.0 và xanh 100%
  - Tiêu chí chấp nhận (EARS): KHI chạy trọn bộ `pytest tests/ -q` và `cargo test`, HỆ THỐNG PHẢI đạt `0 failed` và `0 collection errors`
  - Logic cốt lõi: Lọc bỏ các test file của module đã xóa ở `T3.1` (Codex, Claude, OpenCode, Paperclip, portable, 12-skill/8-agent cũ); cập nhật assertion hợp lệ trên test lõi còn lại
  - Ca góc hiểm & Assert: Tuyệt đối không dùng `skip` hàng loạt để che lỗi thật trên tính năng còn tồn tại · `pytest` exit 0

**Xong P3 khi**: 0 thư mục đa-host, `plugins/tdq-workflow-agy/` `<= 90` tệp (0 `.pyc`), và trọn bộ `cargo test` + `pytest tests/ -q` PASS 100% (`0 failed`).

## P4 — Cài Antigravity local v2.0.0, Benchmark thực đo & Cập nhật tài liệu (M6)

- [x] **T4.1** (e10m) Cài thực tế `tdq-workflow-agy` `v2.0.0` lên Antigravity local (`C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy`, dùng `--backup`, KHÔNG đụng máy `haolt`), xác minh `~/.gemini/GEMINI.md` sạch khối `<!-- TDQ:TOOLS -->`, chạy live `tdq_simulate_verify.py --json` (`core_gate=PASS`), và chạy benchmark đo tốc độ thực tế `PreToolUse` + `SessionStart --silent-on-idle` + always-on bytes (lưu vào `docs/tdq/artifacts/2026-11-29-2036-trien-khai-agy-native-v2/bench-v2.json`) — Test: `py -3 -X utf8 C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy\scripts\tdq_simulate_verify.py --plugin-root C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy --json`
  - Req: `§1 M6, §2 #5, §6 Q2, Q3, Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` máy `haolt` và các dòng cá nhân ngoài khối TDQ trong `~/.gemini/GEMINI.md`
  - Chạm: `docs/tdq/artifacts/2026-11-29-2036-trien-khai-agy-native-v2/bench-v2.json` (tạo mới)
  - Cần: `T3.2`
  - Giao tiếp: Consumes: `plugins/tdq-workflow-agy/`, `tools/install_agy_plugin.py` | Produces: plugin local v2.0.0 hoạt động sống + số đo benchmark `bench-v2.json`
  - Neo & Công cụ: `run_command` chạy `install_agy_plugin.py --backup`, `tdq_simulate_verify.py`, và script benchmark `N=10` lần đo median/p95
  - Trước → Sau: Local đang cài `v0.111.0` (230 tệp, `GEMINI.md` có 8.4 KB TDQ, `SessionStart` 234–416 ms) → Local chạy `v2.0.0` (`<= 90` tệp, `GEMINI.md` 0 B TDQ, `PreToolUse` `<= 30 ms`, `SessionStart` `idle` `0 B` `<= 35 ms`)
  - Tiêu chí chấp nhận (EARS): KHI chạy xong cài đặt local và `tdq_simulate_verify.py`, HỆ THỐNG PHẢI trả `core_gate == "PASS"`, `tdq-dispatch.exe --version` in `2.0.0`, và `bench-v2.json` ghi đủ số đo thực tế
  - Logic cốt lõi: Cài với `--backup` an toàn; đo `N=10` lần `SessionStart --silent-on-idle`, `PreToolUse run_command`, `PreToolUse --edit-guard`, `PreToolUse --mcp-guard`, `Stop --deep-only` bằng Python `perf_counter`
  - Ca góc hiểm & Assert: Nếu file `.exe` cũ đang bị lock trên Windows thì đổi tên `.old` trước khi ghi mới · `core_gate == "PASS"`

- [x] **T4.2** (e6m) Cập nhật `docs/kien-truc.md` (ghi mốc `## Đã chốt` cho kiến trúc `AGY-Native v2.0.0`) và `CHANGELOG.md` (mục `2.0.0` tóm tắt breaking changes, tốc độ đo được và danh mục gỡ bỏ đa-host), chạy `doc_lint.py` exit 0 — Test: `py -3 -X utf8 scripts/doc_lint.py docs/kien-truc.md CHANGELOG.md`
  - Req: `§1 M6, §5` · Ngoài phạm vi: `GIỮ NGUYÊN` trần `<= 500` dòng của `CHANGELOG.md` (xoay phần cũ vào `docs/archive/` nếu vượt)
  - Chạm: `docs/kien-truc.md`, `CHANGELOG.md`
  - Cần: `T4.1`
  - Giao tiếp: Consumes: `bench-v2.json` (`T4.1`) | Produces: tài liệu kiến trúc và changelog chuẩn `v2.0.0`
  - Neo & Công cụ: `edit_file` trên `docs/kien-truc.md` và `CHANGELOG.md`
  - Trước → Sau: `docs/kien-truc.md` và `CHANGELOG.md` đang dừng ở `0.111.0` đa-host → Cập nhật khớp kiến trúc `AGY-Native v2.0.0` và số đo thực tế
  - Tiêu chí chấp nhận (EARS): KHI kiểm tra `CHANGELOG.md` và `docs/kien-truc.md`, HỆ THỐNG PHẢI có mục `2.0.0` khớp số đo `bench-v2.json` và `CHANGELOG.md` `<= 500` dòng
  - Logic cốt lõi: Ghi tóm tắt `v2.0.0` ở đầu `CHANGELOG.md` (xoay bản cũ nếu > 480 dòng); thêm quyết định `2026-11-29` vào `docs/kien-truc.md`
  - Ca góc hiểm & Assert: Không vượt trần R6 500 dòng · `doc_lint.py` exit 0

**Xong P4 khi**: Antigravity local chạy `v2.0.0` `core_gate=PASS`, `bench-v2.json` hợp lệ, và `docs/kien-truc.md` + `CHANGELOG.md` cập nhật sạch.

## P5 — Log & Test bắt buộc

- [x] **T5.1** (e4m) Kiểm chứng log service bật mặc định có timestamp ISO-8601 và tắt được qua `TDQ_LOG=0` cho `tdq-dispatch.exe` v2.0.0, `scripts/mcp_policy.py` và `scripts/tdq_mcp_launcher.mjs` — Test: `py -3 -X utf8 -m pytest tests/test_tdq_log_v2.py -v`
  - Req: `§4 Yêu cầu bắt buộc` · Ngoài phạm vi: `GIỮ NGUYÊN` format stdout JSON thuần (log chỉ ghi `stderr`)
  - Chạm: `tests/test_tdq_log_v2.py` (tạo mới)
  - Cần: `T1.1`, `T1.2`, `T1.3`
  - Giao tiếp: Consumes: `tdq-dispatch.exe`, `mcp_policy.py`, `tdq_mcp_launcher.mjs` | Produces: bằng chứng test `TDQ_LOG=1` vs `TDQ_LOG=0`
  - Neo & Công cụ: `write_file` tạo mới `tests/test_tdq_log_v2.py` kiểm `stderr` ở cả `TDQ_LOG=1` và `TDQ_LOG=0`
  - Trước → Sau: Chưa có bài kiểm riêng cho log service trên bản v2.0.0 → Có test khóa chắc không rò log ra `stdout` và tắt sạch khi `TDQ_LOG=0`
  - Tiêu chí chấp nhận (EARS): KHI đặt `TDQ_LOG=0`, `stderr` PHẢI rỗng và `stdout` PHẢI là JSON hợp lệ; KHI `TDQ_LOG=1`, `stderr` PHẢI có timestamp ISO-8601
  - Logic cốt lõi: Chạy subprocess `tdq-dispatch.exe` và `mcp_policy.py` với `TDQ_LOG=1` và `TDQ_LOG=0`, assert `stderr` & `stdout`
  - Ca góc hiểm & Assert: Cấm `ANTI-2` · `assert proc_off.stderr.strip() == ""`

- [x] **T5.2** (e4m) Chạy kiểm tra 1 lệnh chốt toàn bộ unit test Rust + Python + JS (`cargo test` + `pytest tests/ -q` + `node --check`) trước khi chuyển phase `qc` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml && py -3 -X utf8 -m pytest tests/ -q && node --check scripts/tdq_mcp_launcher.mjs`
  - Req: `§4 Yêu cầu bắt buộc, §6 Q1, Q4` · Ngoài phạm vi: Không chạy `eval` (opt-in)
  - Chạm: `docs/tdq/plan/2026-11-29-2036-trien-khai-agy-native-v2.md`
  - Cần: `T4.2`, `T5.1`
  - Giao tiếp: Consumes: toàn bộ repo sau P1–P4 | Produces: kết quả 0 failed sẵn sàng sang QC `ultra`
  - Neo & Công cụ: `run_command` chạy 1 chuỗi lệnh xác nhận 3 tầng Rust/Python/JS
  - Trước → Sau: Chưa kiểm hợp nhất cuối → Xác nhận xanh 100% toàn bộ trước khi vào QC độc lập `ultra`
  - Tiêu chí chấp nhận (EARS): KHI chạy xong chuỗi lệnh, cả `cargo test`, `pytest` và `node --check` PHẢI thoát mã 0
  - Logic cốt lõi: Chạy tuần tự 3 suite và ghi số ca PASS vào working log qua `tdq_finish.py --phase qc`
  - Ca góc hiểm & Assert: Không bỏ qua bất kỳ test thất bại nào · `exit 0`

- [x] **QC1.1** (e3m) Sửa triệt để lỗi rò `.pyc` lúc chạy thực tế từ phát hiện QC độc lập `Q4`: thêm `PYTHONDONTWRITEBYTECODE="1"` vào `buildChildEnv` trong `scripts/tdq_mcp_launcher.mjs` (đồng bộ sang plugin), bật `sys.dont_write_bytecode = True` khi nạp module plugin trong `tests/test_ntfs_concurrency.py`, gắn `serial_timing` cho `tests/test_bench.py`, cài lại local plugin và xác nhận `0 .pyc` cả trước và sau `tdq_simulate_verify.py` — Test: `py -3 -B -X utf8 -m pytest tests/test_ntfs_concurrency.py tests/test_agy_launcher_v2.py -q`
- [x] **QC2.1** (e5m) Bổ sung theo yêu cầu user trước khi gộp `dev`: nối lại `try_rtk_rewrite` chọn lọc vào `handle_shell_guard_v2` (build lại `tdq-dispatch.exe` `2.0.0`), đóng gói thêm 3 add-on CLI (`tdq_graphify.py`, `tdq_ccr.py`, `tdq_vision_diff.py`) vào `plugins/tdq-workflow-agy/scripts/` (giữ `<= 90` tệp, `0 .pyc`), cài lại local plugin và xác minh đủ `cargo test`, `tdq_simulate_verify.py`, `bench-v2.json` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml && py -3 -B -X utf8 -m pytest tests/test_agy_v2_budget.py tests/test_install_agy_v2.py tests/test_tdq_log_v2.py -q`

**Xong P5 khi**: `T5.1` và `T5.2` đều PASS 100%, sẵn sàng chạy `tdq_finish.py --phase qc` và cử subagent `tdq-qc-tester` độc lập (`ultra`).

## Cụm song song

- **Cụm 1 (song song, 3 task độc lập):** `T1.1` (Rust `tdq-dispatch`) · `T1.2` (`mcp_policy.py`/`tdq_config.py`/`tdq_timing.py`) · `T1.3` (`tdq_mcp_launcher.mjs`/`tdq_setup.py`) — không trùng bất kỳ tệp nào ở `Chạm:`.
- **Cụm 2 (tuần tự phụ thuộc):** `T2.1` → `T2.2` → `T3.1` → `T3.2` → `T4.1` → `T4.2` → `T5.1` (có thể chạy song song với `T4.2`) → `T5.2`.

## Luật file nóng (một file, nhiều task chạm)

Không có file nóng ở Cụm 1 (3 task chạm 3 vùng tệp rời nhau hoàn toàn: Rust `hooks/rust/` · Python `mcp_policy/tdq_config/tdq_timing` · JS `tdq_mcp_launcher.mjs` + `tdq_setup.py`). Ở Cụm 2 các task chạy tuần tự theo chuỗi phụ thuộc, mỗi file chỉ có 1 chủ ghi tại một thời điểm.

## Definition of Done

Trỏ về §6 của spec (`muc_qc=ultra`). Đánh `[x]` ngay khi đạt PASS kèm bằng chứng trong `docs/tdq/qc/2026-11-29-2036-trien-khai-agy-native-v2.md`:

- [x] Q1 Rust `tdq-dispatch` v2.0.0 & `cargo test` PASS 100% (`Ask`/`ForceAsk`, `--profile guided|strict`, O(1) guards, `tdq-dispatch.exe --version` in `2.0.0`) — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml && plugins\tdq-workflow-agy\bin\tdq-dispatch.exe --version`
- [x] Q2 Ngân sách Prompt Always-On `<= 5,000 B` (`idle`, `GEMINI.md` TDQ `0 B`) và `hooks.json` `<= 5` entries (0 `PostToolUse`/`PreInvocation`/`PostInvocation`) — `py -3 -X utf8 -m pytest tests/test_agy_v2_budget.py -v`
- [x] Q3 Tốc độ hook thực đo Windows (`PreToolUse` direct Rust `<= 30 ms` median, `SessionStart --silent-on-idle` `idle` `0 B` `<= 35 ms` median) — `py -3 -X utf8 -c "import json,pathlib; d=json.loads(pathlib.Path('docs/tdq/artifacts/2026-11-29-2036-trien-khai-agy-native-v2/bench-v2.json').read_text(encoding='utf-8')); print(d)"`
- [x] Q4 Dọn sạch đa-host (0 adapter host khác, `plugins/tdq-workflow-agy/` `<= 90` tệp, 0 `.pyc`) & trọn bộ `pytest` AGY-v2 PASS 100% (`0 failed`) + Windows `Path`/`caveman` launcher PASS — `py -3 -X utf8 -m pytest tests/ -q`
- [x] Q5 Cài thực tế `v2.0.0` lên Antigravity local (không đụng `haolt`) + live `tdq_simulate_verify.py` `core_gate=PASS` (`< 120s`) + subagent `tdq-qc-tester` độc lập xác nhận PASS (`ultra`) — `py -3 -X utf8 C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy\scripts\tdq_simulate_verify.py --plugin-root C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy --json`
