# PLAN — Xử lý 3 Đợt Audit v2.0.0, Cổng Duyệt Chat Turn và Tự Động Kích Hoạt Skill Antigravity

Ngày: 2026-11-30 · Spec: ../spec/2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: subagent — `tdq_bench.py simulate` đo Winner: đội (`14.3` phút vs `main 24.4` phút, nhanh hơn `10.1` phút trên `12` task / `7` wave; `ĐÃ CHỐT`)
Trạng thái plan: HOÀN THÀNH

> **Tóm tắt dễ hiểu:** Kế hoạch chia thành năm đợt từ lõi hệ thống lên giao diện chữ và bộ kiểm thử. Các mô đun độc lập chạy song song trên nhánh riêng để rút ngắn thời gian nhưng vẫn đảm bảo không xung đột tệp. Mọi thay đổi đều viết test đỏ trước khi sửa, đồng bộ qua máy ảo từ xa rồi kiểm toán lại ở mức cao nhất.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành (áp cho mọi task)
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- P1 — Lõi Rust `tdq-dispatch 2.0.0`, Launcher/Installer & Auto-Skill Engine
- P2 — Python CLI/Policy/Timing/Linter & AGY Prompts/Rules/Skills/Agents
- P3 — SSOT Sync, Dọn Di Sản A3, Archify Manifest, Test Fixes & CI Parity
- P4 — Build & Simulate Cross-Platform qua SSH & Cài Local Bảo Toàn Caveman
- P5 — Log, Test Bắt Buộc & QC Độc Lập Mức `ultra`
- Cụm song song
- Luật file nóng (một file, nhiều task chạm)
- Definition of Done

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> User được quyền đổi `type model` hoặc `effort` lúc duyệt plan. Thang model: `skills/tdq-plan/references/plan-template-huong-dan.md`.

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` (P1–P2) | `tdq-implementer` song song 3 cụm (`Workspace: branch`) | `inherit` | `high` | Chia `T1.1`\|\|`T1.2`\|\|`T1.3` và `T2.1`\|\|`T2.2`\|\|`T2.3` không đè tệp |
| `implement` (P3–P4) | Leader hợp nhất SSOT Sync, SSH 3-OS & Local Install | `inherit` | `high` | Dùng `ubuntu-100-95`/`nuc` và `mbair`; cấm đụng host ngoài danh sách |
| `qc` (`ultra`) | `tdq-qc-tester` + `tdq-reviewer` (đọc thuần) | `inherit` | `high` | Full `cargo test` + `clippy` + `pytest` ở root + 3-OS simulate + Red-Team |
| `report` | Leader tổng hợp báo cáo 4 phần & Archify HTML | `inherit` | `medium` | Xuất qua Chat Turn Duyệt (`0` popup) trước khi hỏi commit/merge |

## Quy tắc thi hành (áp cho mọi task)

1. Thứ tự phase là thứ tự phụ thuộc — không đảo.
2. Mỗi task: đánh `[~]` khi bắt đầu → viết test đỏ trước → code → test xanh → đánh `[x]` NGAY vào file này.
3. Mỗi bước chạy `py -3 -B -X utf8 plugins/tdq-workflow-agy/scripts/tdq_test.py vung-cham`; trọn bộ chạy ở QC; cấm để sót file `.pyc` dưới `plugins/tdq-workflow-agy/`.
4. Lệnh nào chạm state của workflow phải có `TDQ_PROJECT_DIR=<thư mục tạm>` ngay trên chính lệnh đó.
5. QC FAIL → thêm task fix vào mục QC của file này, lặp đến khi PASS; không tự ý `git push`, không đụng `main`, không đụng các máy SSH ngoài `ubuntu-100-95`, `nuc`, `mbair`.
6. Mọi agent sửa mã song song BẮT BUỘC dùng `Workspace: branch` (không dùng `share`).
7. Tuân thủ 6 mã cấm cơ học (`ANTI-1` Fake Red, `ANTI-2` Blind Assertion, `ANTI-3` Dirty State Git, `ANTI-4` Late Tick, `ANTI-5` Raw Dump, `ANTI-6` Broad Area).

## Thiết kế Trước vs Sau

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Cổng duyệt Spec/Plan/Report | Popup `ask_question` bật trước hoặc che nội dung chat; `report-template` còn `AskUserQuestion` | **Plain Chat Turn Approval**: in đủ tóm tắt + link `file:///` + lựa chọn ra chat rồi dừng (`0` popup ở cổng duyệt), khóa cơ học bằng `doc_lint.py` |
| Auto-Skill & Ngân sách Prompt | `skill_inventory.py` quét `~/.claude/*`, thiếu 16 built-in & `--match`; 4 refs `95–99%` trần `3,500` | Quét đủ 4 gốc AGY (lọc enabled), `--match` có trọng số; 5 skills & 3 rules tối ưu `description:`, 4 refs `< 75%` trần, `always-on <= 5,000 B` |
| Hook Runtime, SSOT & 3-OS | Binary Linux/macOS `0.111.0`, RTK gãy `$env:`/`2>&1`, `Stop` chặn subagent, 52 script nhân bản, `tdq_timing` `2.1s–3.5s` | Binary `2.0.0` đủ 3 OS (test SSH), Rust direct RTK & Unified Guard, 1-process Caveman ESM, SSOT `plugins/.../scripts/` + parity 0-drift, `tdq_timing <= 150 ms` |

*Đối chiếu sơ đồ kiến trúc:* Đã đối chiếu trực tiếp với `docs/tdq/spec/2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2-preview.html` và manifest `current` `docs/tdq/spec/2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2-preview.manifest.json`. WBS dưới đây ánh xạ thẳng 6 mô đun `M1`–`M6` của Spec §2b.

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)

- Ngôn ngữ: English comments/CLI, `encoding='utf-8'`, `TDQ_LOG=0` tắt stderr log, hàm `<= 50` dòng (`cyc <= 10`, `cog <= 15`), giữ nguyên chữ ký public cũ trừ khi task nêu rõ.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `try_rtk_rewrite`, `Stop` subagent exemption, `mcp_guard_v2` / `shell_guard_v2` / `edit_guard_v2`, `--expect-version` | `hooks/rust/tdq-dispatch/**`, `plugins/tdq-workflow-agy/hooks.json` (`T1.1`) | `T2.1`, `T4.1`, `T5.2` |
| `install.py` `--version` gate, 1-process Caveman JSON-RPC ESM, `~/.tdq/` `.bak` | `install.py`, `caveman_config.py`, `tdq_mcp_launcher.mjs`, `tdq_setup_probe.mjs` (`T1.2`) | `T3.1`, `T4.2` |
| 4-root AGY discovery & weighted `--match` CLI schema | `plugins/tdq-workflow-agy/scripts/skill_inventory.py` (`T1.3`) | `T2.3`, `T4.2` |
| Unified `mcp-policy.default.json`, `tdq_transcript` byte-offset cache, parallel `tdq_simulate_verify` | `plugins/tdq-workflow-agy/scripts/*.py` (`T2.1`) | `T3.1`, `T4.1`, `T4.2` |
| Mechanical Plain-Chat UX lint rule & `SKILL_LINE_LIMITS` | `plugins/tdq-workflow-agy/scripts/doc_lint.py` (`T2.2`) | `T2.3`, `T3.1`, `T5.2` |
| SSOT sync (`plugins/.../scripts/` → `scripts/`), 0-drift parity, LF `.gitattributes`, `manifest.json` | `scripts/sync_plugin_scripts.py`, `tests/test_plugin_scripts_parity.py` (`T3.1`, `T3.2`) | `T4.1`, `T5.2` |

## P1 — Lõi Rust `tdq-dispatch 2.0.0`, Launcher/Installer & Auto-Skill Engine

- [x] **T1.1** (e20m) Nâng cấp lõi Rust `tdq-dispatch 2.0.0` + `hooks.json` (`ISS-03`, `ISS-05` Windows `.exe`, `ISS-06`..`ISS-10`, `ISS-24`, `ISS-28`, `OPT-01`, `OPT-07`, `OPT-08`, `OPT-11`) — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml && cargo clippy --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --all-targets -- -D warnings`
  - Req: `§1 Khối A,D,E · §2 #1 · §6 Q1..Q3,Q9` · Ngoài phạm vi: `GIỮ NGUYÊN` các chốt bảo mật Tầng 1 (`--force` push, `Co-Authored-By`, nhánh AI)
  - Chạm: `hooks/rust/tdq-dispatch/src/command_parser.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `hooks/rust/tdq-dispatch/src/events/session_start.rs`, `hooks/rust/tdq-dispatch/src/events/stop_streak.rs`, `hooks/rust/tdq-dispatch/src/storage.rs`, `hooks/rust/tdq-dispatch/src/cli/mod.rs`, `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs`, `hooks/rust/tdq-dispatch/src/main.rs`, `plugins/tdq-workflow-agy/hooks.json`, `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`, `bin/tdq-dispatch.exe`
  - Cần: Không
  - Giao tiếp: Consumes: `docs/tdq/state.json`, `docs/tdq/mcp-policy.json`, `~/.tdq/mcp-policy.json` | Produces: `tdq-dispatch.exe` `2.0.0` JSON + `hooks.json` không hardcode `--profile guided`
  - Neo & Công cụ: `Edit` trên `command_parser.rs`, `pre_tool_use.rs`, `stop_streak.rs`, `session_start.rs`, `storage.rs`, `cli/mod.rs`, `state_cmd.rs`, `hooks.json` rồi build release chép sang `bin/`
  - Trước → Sau: RTK làm hỏng `$env:`/`2>&1` & spawn `py -c`, `Stop` chặn subagent, `type_text` xếp `Read`, `rc=20` `+94 ms` → giữ nguyên redirect/quoting, direct rewrite `git`/`cargo`, miễn subagent & `[~]`/`[>]`, hợp nhất guard & `--expect-version`
  - Tiêu chí chấp nhận (EARS): KHI chạy RTK trên `$env:FOO="a b"; git diff` hoặc `ls -Force 2>&1`, PHẢI giữ nguyên cú pháp; KHI `Stop --deep-only` chạy trên `tdq-reviewer`, PHẢI allow; KHI gọi `type_text`, PHẢI xếp tier `Write`
  - Logic cốt lõi: Sửa parser giữ redirect `&` và skip `$env:`/`py -c`; thêm lookup rewrite trực tiếp; đọc `detect_subagent_role` + `[~]`/`[>]`; đọc `docs/tdq/mcp-policy.json` + tách `"type_hierarchy"`; fix `# tdq_state.py` bằng token đầu lệnh; cache `config.json` qua `InvocationContext`; thêm `--expect-version` và bỏ fallback `rc=20` không cần thiết
  - Ca góc hiểm & Assert: `# tdq_state.py` trong comment shell mutator vẫn bị chặn · `assert!(out.contains("deny")) && assert_eq!(tier("type_text"), Tier::Write)`
  - Dùng: `tdq-implementer`
  - Để: Triển khai an toàn toàn bộ nâng cấp Rust `tdq-dispatch 2.0.0` cùng unit test đỏ-xanh nội bộ
  - Ra: Nhị phân Windows `tdq-dispatch.exe` (`2.0.0`) tại `plugins/tdq-workflow-agy/bin/` và `bin/`
  - Kiểm: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml && plugins\tdq-workflow-agy\bin\tdq-dispatch.exe --version`
  - Không dùng cho: Không tự động chạm file Python ngoài phạm vi `M1` hay biên dịch chéo SSH

- [x] **T1.2** (e15m) Nâng cấp `install.py`, 1-Process Caveman Node ESM & Setup Probe (`ISS-01` installer guard, `ISS-02`, `ISS-11`, `ISS-18`, `ISS-19`, `ISS-23`, `OPT-02`, `OPT-10`) — Test: `node --check plugins/tdq-workflow-agy/scripts/tdq_mcp_launcher.mjs && node --check plugins/tdq-workflow-agy/scripts/tdq_setup_probe.mjs && py -3 -B -X utf8 -m pytest tests/test_install_caveman.py tests/test_agy_launcher_v2.py -v`
  - Req: `§1 Khối A,D,E · §2 #2 · §6 Q8,Q10` · Ngoài phạm vi: `GIỮ NGUYÊN` dữ liệu người dùng ngoài khối TDQ ở `mcp_config.json`
  - Chạm: `install.py`, `plugins/tdq-workflow-agy/scripts/caveman_config.py`, `plugins/tdq-workflow-agy/scripts/tdq_mcp_launcher.mjs`, `plugins/tdq-workflow-agy/scripts/tdq_setup_probe.mjs`, `tests/test_install_caveman.py`
  - Cần: Không
  - Giao tiếp: Consumes: `hooks.json`, `mcp_config.json`, `archify_delivery` candidate paths | Produces: `install.py` `--version`/cargo fallback + `SessionStart` smoke test, Node ESM Caveman shrink, safe spawn & `~/.tdq/caveman-mcp-config.bak.json`
  - Neo & Công cụ: `Edit` trên `install.py`, `caveman_config.py`, `tdq_mcp_launcher.mjs`, `tdq_setup_probe.mjs` và `Write` tạo `tests/test_install_caveman.py`
  - Trước → Sau: `install.py` rơi về `tdq_hook_launcher.mjs`/`PostInvocation` đã xóa & `_copy_tree` xóa `.bak`, Caveman qua 5–6 process & `cmd.exe` hở metacharacter → `SessionStart` + cargo fallback, dời `.bak` sang `~/.tdq/`, Node ESM Caveman 1 tiến trình
  - Tiêu chí chấp nhận (EARS): KHI binary sai version hoặc lỗi, `install.py` PHẢI kiểm `--version` hoặc cargo fallback (không bao giờ ghi file đã xóa); KHI `wrapBatchSpawn` gặp `& | < > ^ %`, PHẢI reject rõ ràng
  - Logic cốt lõi: Đổi smoke test sang `--event SessionStart --silent-on-idle`; di chuyển backup `mcp_config` sang `~/.tdq/`; tích hợp JSON-RPC Caveman shrink & `npx-cli.js` direct exec vào `tdq_mcp_launcher.mjs`; đồng bộ tìm `archify` ở `tdq_setup_probe.mjs`
  - Ca góc hiểm & Assert: Chạy `install.py --skip-caveman` trên config đang bọc Caveman không làm mất backup · `assert "tdq_hook_launcher.mjs" not in hooks_txt and caveman_bak.exists()`
  - Dùng: `antigravity-guide`
  - Để: Bảo đảm chuẩn `mcp_config.json`, plugin layout và CLI kiểm tra khi nâng cấp `install.py` & `tdq_mcp_launcher.mjs`
  - Ra: `install.py`, `tdq_mcp_launcher.mjs`, `tdq_setup_probe.mjs`, `caveman_config.py` và `tests/test_install_caveman.py`
  - Kiểm: `py -3 -B -X utf8 -m pytest tests/test_install_caveman.py tests/test_agy_launcher_v2.py -v`
  - Không dùng cho: Không chỉnh sửa trực tiếp các file skill markdown thuộc `T2.3`

- [x] **T1.3** (e16m) Nâng cấp Auto-Skill Discovery 4 Gốc Antigravity & Weighted `--match` (`Khối C`) — Test: `py -3 -B -X utf8 -m pytest tests/test_skill_auto_detect.py -v`
  - Req: `§1 Khối C · §2 #3 · §3c #2 · §6 Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` tham số legacy `--claude-dir` khi bài test cũ truyền tường minh
  - Chạm: `plugins/tdq-workflow-agy/scripts/skill_inventory.py`, `tests/test_skill_auto_detect.py`
  - Cần: Không
  - Giao tiếp: Consumes: `~/.gemini/antigravity/builtin/skills`, `agy plugin list --json` / `~/.gemini/config/plugins`, `~/.gemini/config/skills`, `<project>/.agents|.agent/skills` | Produces: JSON inventory đa gốc + Top-N `--match "<query>" [--files ...]`
  - Neo & Công cụ: `Edit` trên `plugins/tdq-workflow-agy/scripts/skill_inventory.py` và `Write` tạo `tests/test_skill_auto_detect.py`
  - Trước → Sau: `skill_inventory.py` chỉ quét `~/.claude/*`, thiếu 16 built-in và không lọc enabled hay chấm điểm gợi ý → quét đủ 4 gốc AGY & `--match` có trọng số (hỗ trợ tiếng Việt không dấu + file extensions)
  - Tiêu chí chấp nhận (EARS): KHI chạy `--json`, PHẢI liệt kê đủ `builtin` + `enabled plugins` + `user` + `workspace`; KHI chạy `--match "tối ưu LCP trang web html" --files app.html`, PHẢI xếp `debug-optimize-lcp` / `chrome-devtools` vào Top-3
  - Logic cốt lõi: Dò trạng thái plugin enabled qua `agy plugin list --json` với fallback JSON config; chuẩn hóa Unicode NFD bỏ dấu tiếng Việt; tính điểm $3 \cdot Name + 2 \cdot Trigger + 1 \cdot Desc + FileBonus$; lọc skill `disabled` và `NỀN` mặc định
  - Ca góc hiểm & Assert: `agy` CLI vắng mặt vẫn fallback đọc manifest JSON sạch · `assert len(res["skills"]) >= 36 and "chrome-devtools" in top3_names`
  - Dùng: `agy-customizations`
  - Để: Khớp chuẩn discovery root và cấu trúc frontmatter của Antigravity 2.0 trước khi viết code
  - Ra: `plugins/tdq-workflow-agy/scripts/skill_inventory.py` và `tests/test_skill_auto_detect.py`
  - Kiểm: `py -3 -B -X utf8 -m pytest tests/test_skill_auto_detect.py -v`
  - Không dùng cho: Không tự ý sửa `SKILL.md` của các skill (phần đó do `T2.3` làm)

**Xong P1 khi**: `T1.1`, `T1.2`, `T1.3` đều xanh unit test riêng và không xung đột tệp nào.

## P2 — Python CLI/Policy/Timing/Linter & AGY Prompts/Rules/Skills/Agents

- [x] **T2.1** (e18m) Nâng cấp Python CLI/Policy/Timing/Archify/Simulate & Dọn Dead-Refs v0.111.0 (`ISS-05`, `ISS-08`, `ISS-12` code, `ISS-14`, `ISS-16`, `ISS-25`, `ISS-26`, `OPT-06`..`OPT-09`) — Test: `py -3 -B -X utf8 -m pytest tests/test_mcp_policy_v2.py tests/test_timing.py tests/test_archify_model.py -v`
  - Req: `§1 Khối D,E · §2 #3 · §3c #4 · §6 Q6..Q10` · Ngoài phạm vi: `GIỮ NGUYÊN` chữ ký `tdq_state.py` CLI ngoài các cờ tối ưu `next`/`init` đã chốt
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_rust_cli.py`, `plugins/tdq-workflow-agy/scripts/mcp_policy.py`, `plugins/tdq-workflow-agy/scripts/defaults/mcp-policy.default.json`, `plugins/tdq-workflow-agy/scripts/tdq_state.py`, `plugins/tdq-workflow-agy/scripts/tdq_transcript.py`, `plugins/tdq-workflow-agy/scripts/tdq_transcript_cache.py`, `plugins/tdq-workflow-agy/scripts/tdq_timing.py`, `plugins/tdq-workflow-agy/scripts/tdq_archify.py`, `plugins/tdq-workflow-agy/scripts/token_budget.py`, `plugins/tdq-workflow-agy/scripts/tdq_simulate_verify.py`, `plugins/tdq-workflow-agy/scripts/lsp_module.py`, `plugins/tdq-workflow-agy/scripts/tdq_team.py`, `plugins/tdq-workflow-agy/scripts/tdq_config.py`, `plugins/tdq-workflow-agy/scripts/tdq_setup.py`, `plugins/tdq-workflow-agy/scripts/tdq_ten_lenh.py`, `plugins/tdq-workflow-agy/scripts/plugin_tiers.py`, `plugins/tdq-workflow-agy/scripts/tdq_devtool_mcp.py`, `plugins/tdq-workflow-agy/scripts/tdq_lsp.py`, `plugins/tdq-workflow-agy/scripts/tdq_test.py`
  - Cần: `T1.1`
  - Giao tiếp: Consumes: `--expect-version` từ `T1.1` | Produces: `mcp-policy.default.json`, incremental `tdq_transcript` cache, parallel `tdq_simulate_verify`, sạch 100% ref v0.111.0
  - Neo & Công cụ: `Write` tạo `plugins/tdq-workflow-agy/scripts/defaults/mcp-policy.default.json` và `Edit` 18 script Python trong `plugins/tdq-workflow-agy/scripts/`
  - Trước → Sau: Fallback Rust lỗi ngay tại `bin/` cũ, `tdq_timing` đọc lại 84 MB mất 2.1s, `state.py` còn ref `codex`/`CLAUDE_PLUGIN_ROOT`, `simulate_verify` chạy tuần tự 7.86s → ưu tiên `plugins/.../bin/` + `--expect-version`, byte-offset cache `<= 150 ms`, parallel `T3/T4/T5`
  - Tiêu chí chấp nhận (EARS): KHI chạy warm `tdq_transcript` trên JSONL append-only, CHỈ parse phần byte mới tăng thêm; KHI `init --kind investigate`, tự miễn gate LSP và chỉ ghi cảnh báo; KHI chạy `token_budget.py --kiem` trong plugin thiếu lockfile ngoài, báo lỗi hoặc đọc default lockfile đã gói
  - Logic cốt lõi: Thêm candidate loop + `--expect-version` ở `tdq_rust_cli.py`; bundle `mcp-policy.default.json` & dọn `quarantined_tools`; sửa `tdq_archify.py` default `--model` sang `docs/tdq/models/master.model.json`; lưu byte-offset & reset khi truncate ở `tdq_transcript_cache.py`; song song hóa `T3/T4/T5` bằng `ThreadPoolExecutor`; xóa mọi dead ref Claude/Codex/OpenCode
  - Ca góc hiểm & Assert: File log JSONL bị cắt ngắn (`size < cached_offset`) phải reset đọc từ `0` · `assert parse_incremental(truncated_file).offset == new_size`

- [x] **T2.2** (e12m) Nâng cấp `doc_lint.py` Kiểm Cơ Học Plain Chat Turn Approval UX & Line Caps v2.0.0 (`ISS-04` A1, `ISS-20`) — Test: `py -3 -B -X utf8 -m pytest tests/test_doc_lint_approval_ux.py tests/test_doc_lint.py -v`
  - Req: `§1 Khối B · §2 #3 · §3c #1 · §6 Q4` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ quy tắc R1–R16 cũ trên tài liệu lịch sử
  - Chạm: `plugins/tdq-workflow-agy/scripts/doc_lint.py`, `tests/test_doc_lint_approval_ux.py`
  - Cần: Không
  - Giao tiếp: Consumes: `skills/*/SKILL.md`, `rules/*.md` | Produces: rule kiểm cơ học Approval UX (cấm `AskUserQuestion`, cấm `ask_question` tại cổng duyệt, ép in tóm tắt + link) & `SKILL_LINE_LIMITS` cho 5 skill v2.0.0
  - Neo & Công cụ: `Edit` trên `plugins/tdq-workflow-agy/scripts/doc_lint.py` và `Write` tạo `tests/test_doc_lint_approval_ux.py`
  - Trước → Sau: `SKILL_LINE_LIMITS` thiếu `tdq-deep`/`tdq-qc-report`, còn `[TDQ:DOD]` chết, và chưa bắt được lỗi gọi `AskUserQuestion`/`ask_question` ở cổng duyệt → khóa cơ học 100% và có bộ test đỏ-xanh riêng
  - Tiêu chí chấp nhận (EARS): KHI file `SKILL.md` hoặc `rule` chứa `AskUserQuestion` hoặc ép gọi `ask_question` ở bước duyệt Spec/Plan/Quick/Report, `doc_lint.py` PHẢI báo lỗi exit `1`; KHI tuân thủ Chat Turn Approval + link, PHẢI exit `0`
  - Logic cốt lõi: Bổ sung rule `rule_approval_ux` kiểm văn bản cổng duyệt trong `SKILL.md` và `domain-deep-workflow.md`/`AGENTS.md`; cập nhật `SKILL_LINE_LIMITS` theo 5 skill v2.0.0; xóa `[TDQ:DOD]` chết
  - Ca góc hiểm & Assert: Vẫn cho phép nhắc `ask_question` trong ngữ cảnh câu hỏi interview ngắn ở `analyze` · `assert lint_approval_ux(bad_spec_skill) != 0 and lint_approval_ux(good_spec_skill) == 0`

- [x] **T2.3** (e18m) Nâng cấp Prompts, Rules, 5 Skills, 4 Agents, Tỉa 4 References `<75%` & Sửa 17 Link Gãy (`ISS-04` A1, `Khối C`, `ISS-06` `[>]`, `ISS-13`, `ISS-15`, `ISS-16`, `ISS-20`..`ISS-22`, `ISS-27`, `OPT-04`, `OPT-05`) — Test: `py -3 -B -X utf8 -m pytest tests/test_agy_v2_budget.py tests/test_doc_lint.py tests/test_doc_lint_approval_ux.py -v`
  - Req: `§1 Khối B,C,D,E · §2 #4 · §5 · §6 Q4..Q6` · Ngoài phạm vi: `GIỮ NGUYÊN` nguyên văn `soul.md`, cụm `"tdq_timing.py status"` trong `tdq-deep`, cụm `"tdq-qc-tester"` trong `tdq-qc-report`, và quyền chỉ đọc của `tdq-reviewer.md`
  - Chạm: `plugins/tdq-workflow-agy/rules/AGENTS.md`, `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `plugins/tdq-workflow-agy/rules/domain-git-safety.md`, `plugins/tdq-workflow-agy/rules/domain-mcp-first.md`, `plugins/tdq-workflow-agy/rules/lang-python.md`, `plugins/tdq-workflow-agy/rules/lang-sql-migration.md`, `plugins/tdq-workflow-agy/rules/lang-csharp.md`, `plugins/tdq-workflow-agy/rules/lang-go.md`, `plugins/tdq-workflow-agy/rules/lang-rust.md`, `plugins/tdq-workflow-agy/rules/lang-shell-powershell.md`, `plugins/tdq-workflow-agy/rules/lang-typescript.md`, `plugins/tdq-workflow-agy/agents/tdq-explorer.md`, `plugins/tdq-workflow-agy/agents/tdq-implementer.md`, `plugins/tdq-workflow-agy/agents/tdq-qc-tester.md`, `plugins/tdq-workflow-agy/agents/tdq-reviewer.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-spec/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-spec/references/spec-template.md`, `plugins/tdq-workflow-agy/skills/tdq-spec/references/archify-ba.md`, `plugins/tdq-workflow-agy/skills/tdq-plan/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-plan/references/plan-template.md`, `plugins/tdq-workflow-agy/skills/tdq-qc-report/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/qc.md`, `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/report-template.md`, `plugins/tdq-workflow-agy/skills/tdq-setup/SKILL.md`, `plugins/tdq-workflow-agy/manifest.json`, `plugins/tdq-workflow-agy/README.md`, `README.md`, `agents/tdq-explorer.md`, `agents/tdq-implementer.md`, `agents/tdq-qc-tester.md`, `agents/tdq-reviewer.md`, `skills/tdq-deep/SKILL.md`, `skills/tdq-spec/SKILL.md`, `skills/tdq-spec/references/spec-template.md`, `skills/tdq-spec/references/archify-ba.md`, `skills/tdq-plan/SKILL.md`, `skills/tdq-plan/references/plan-template.md`, `skills/tdq-qc-report/SKILL.md`, `skills/tdq-qc-report/references/qc.md`, `skills/tdq-qc-report/references/report-template.md`, `skills/tdq-setup/SKILL.md`
  - Cần: `T1.3`
  - Giao tiếp: Consumes: `skill_inventory.py --match` CLI từ `T1.3` | Produces: hệ prompt sạch 0 link gãy, Chat Turn Approval, Auto-Skill triggers, 4 refs `< 75%` trần, `always-on <= 5,000 B`
  - Neo & Công cụ: `Edit` nhóm file trong `plugins/tdq-workflow-agy/{rules,skills,agents}` + `manifest.json`/`README.md` rồi copy đồng bộ sang `{rules,skills,agents}/` ở root
  - Trước → Sau: 17 link gãy, `${CLAUDE_PLUGIN_ROOT}` sót, `always-on` chưa gắn Auto-Skill/Chat Approval, 4 refs `95–99%` trần, `tdq-explorer` model `inherit` & dư quyền ghi → sửa sạch link, `always-on <= 5,000 B`, 4 refs `<= 2,625` tok, `tdq-explorer` `model: flash` + `mainAgent: false`
  - Tiêu chí chấp nhận (EARS): KHI đo `AGENTS.md <= 2,500 B` và `always-on <= 5,000 B`; KHI đếm token 4 ref (`spec-template`, `plan-template`, `report-template`, `qc`), MỖI file PHẢI `<= 2,625` token; KHI quét toàn bộ markdown trong `skills/`, PHẢI có `0` link gãy và `0` `${CLAUDE_PLUGIN_ROOT}`
  - Logic cốt lõi: Đưa luật Chat Turn Approval (0 popup tại cổng duyệt) & lệnh `skill_inventory.py --match` vào `AGENTS.md`/`domain-deep-workflow.md`/skills; tối ưu `description:` của 5 skills & 3 domain rules + 7 `lang-*.md`; tỉa lặp ở 4 references; sửa 17 link & mâu thuẫn (`LSP -> Grep -> Graphify`, tên mục report theo `doc_lang`); đặt `model: flash` & `mainAgent: false` cho agents; đồng bộ 2 lớp plugin <-> root
  - Ca góc hiểm & Assert: Giữ nguyên LF cho toàn bộ file ở `plugins/` & `skills/` · `assert max_ref_tokens <= 2625 and always_on_bytes <= 5000`

**Xong P2 khi**: `T2.1`, `T2.2`, `T2.3` xanh sạch mọi bài test đích và không còn link gãy hay mâu thuẫn prompt nào.

## P3 — SSOT Sync, Dọn Di Sản A3, Archify Manifest, Test Fixes & CI Parity

- [x] **T3.1** (e14m) Đồng bộ SSOT `plugins/.../scripts/` → `scripts/`, Xóa Di Sản A3 (`hooks/scripts/`, `skills/tdq-conventions/`), Khóa LF `.gitattributes`, Cập nhật `token-budget.json` & `docs/architecture/manifest.json` (`OPT-03` A3, `OPT-10`, `ISS-12`, `ISS-16`) — Test: `py -3 -B -X utf8 scripts/sync_plugin_scripts.py --check && py -3 -B -X utf8 scripts/token_budget.py --kiem && py -3 -B -X utf8 plugins/tdq-workflow-agy/scripts/token_budget.py --kiem && py -3 -B -X utf8 plugins/tdq-workflow-agy/scripts/tdq_archify.py verify`
  - Req: `§1 Khối D,E · §2 #5,#6 · §6 Q6,Q7,Q10` · Ngoài phạm vi: `GIỮ NGUYÊN` 23 script thuần dev đang ở `scripts/` ngoài tập 52 script plugin
  - Chạm: `scripts/sync_plugin_scripts.py`, `.gitattributes`, `docs/tdq/token-budget.json`, `docs/architecture/manifest.json`, `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`
  - Cần: `T1.2`, `T1.3`, `T2.1`, `T2.2`, `T2.3`
  - Giao tiếp: Consumes: `plugins/tdq-workflow-agy/scripts/*` (`T1.2`–`T2.2`) & `skills/*/references/*.md` (`T2.3`) | Produces: `sync_plugin_scripts.py`, `scripts/` đồng bộ 0-drift, xóa 14 `hooks/scripts/*.py` + `skills/tdq-conventions/`, khóa `token-budget` & `manifest.json` `current`
  - Neo & Công cụ: Dùng `tdq-explorer` kiểm lần cuối tham chiếu tới `hooks/scripts` và `skills/tdq-conventions`; `Write` tạo `scripts/sync_plugin_scripts.py` và `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`; chạy xóa di sản & `tdq_archify.py sync-master`
  - Trước → Sau: 52 script lệch/nhân bản tay, 14 file chết `hooks/scripts/`, `soul.md` trùng, 11 file CRLF, `manifest.json` giữ 99 file đã xóa → 1 nguồn chuẩn SSOT đồng bộ tự động LF, `manifest.json` `0` file mất
  - Tiêu chí chấp nhận (EARS): KHI chạy `sync_plugin_scripts.py --check`, PHẢI exit `0`; KHI chạy `token_budget.py --kiem` ở cả `scripts/` và `plugins/tdq-workflow-agy/scripts/`, CẢ HAI PHẢI exit `0`; KHI chạy `tdq_archify.py verify`, `manifest.json` PHẢI đạt `current`
  - Logic cốt lõi: Ghi `sync_plugin_scripts.py` hỗ trợ `--check` và đồng bộ LF 0-drift cho 52 tệp plugin; xóa `hooks/scripts/` và `skills/tdq-conventions/`; thêm rule LF vào `.gitattributes`; tái tạo `docs/tdq/token-budget.json` + copy bản default vào plugin; chạy `tdq_archify.py sync-master`
  - Ca góc hiểm & Assert: Không xóa nhầm `scripts/bootstrap.*` hay 23 script thuần dev ở root `scripts/` · `assert not (root / "hooks" / "scripts").exists() and sync_check_rc == 0`
  - Dùng: `tdq-explorer`
  - Để: Rà soát chéo toàn repo bảo đảm không còn import/link ẩn trỏ vào `hooks/scripts/` hay `skills/tdq-conventions/` trước khi xóa
  - Ra: Báo cáo tham chiếu rỗng trước khi `T3.1` xóa tệp thừa
  - Kiểm: `py -3 -B -X utf8 scripts/sync_plugin_scripts.py --check`
  - Không dùng cho: Không chỉnh sửa mã nguồn Rust hay test (do `T3.2` xử lý ở bước kế tiếp)

- [x] **T3.2** (e14m) Khóa Parity Tests, Vá `pytest.ini`, Bổ sung Rust Gate vào CI & Dọn Legacy Tests (`ISS-17`, `ISS-18`, `ISS-28`, `ISS-29`, `OPT-03` A3) — Test: `py -3 -B -X utf8 -m pytest`
  - Req: `§1 Khối D,E · §2 #6,#7 · §6 Q7,Q11` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ invariant bị khóa bởi `tests/test_ci_matrix.py` (không thêm `pip install`, `uses:` luôn ghim `@v\d+`, giữ `PYTHONUTF8` tắt)
  - Chạm: `pytest.ini`, `.github/workflows/test.yml`, `.github/workflows/build-rust-hooks.yml`, `tests/test_plugin_scripts_parity.py`, `tests/test_tdq_test.py`, `tests/test_utf8_io.py`, `tests/test_doc_lint_r16.py`, `tests/test_team_packet_v2.py`, `tests/test_archify_model.py`, `tests/test_team_chong_conflict.py`
  - Cần: `T3.1`
  - Giao tiếp: Consumes: `scripts/sync_plugin_scripts.py` (`T3.1`) | Produces: `tests/test_plugin_scripts_parity.py`, `pytest` ở root `0` collection error, `test.yml` có `cargo test`/`clippy`, `build-rust-hooks.yml` có `--version` gate
  - Neo & Công cụ: `Write` tạo `tests/test_plugin_scripts_parity.py` và `Edit` `pytest.ini`, 2 workflow `.yml`, cùng 6 test legacy
  - Trước → Sau: Chạy `pytest` ở root bị `20` collection errors, `test.yml` thiếu Rust gate, 6 test trỏ path cũ/hardcode Windows → `pytest` root chạy sạch 100%, CI có job Rust, zero test dead skip hay hardcode path cá nhân
  - Tiêu chí chấp nhận (EARS): KHI chạy `py -3 -B -X utf8 -m pytest` trực tiếp ở repo root, HỆ THỐNG PHẢI đạt `0` collection error và 100% pass; KHI có 1 dòng lệch giữa `plugins/.../scripts/` và `scripts/`, `test_plugin_scripts_parity.py` PHẢI đỏ ngay
  - Logic cốt lõi: Thêm `testpaths = tests` + `norecursedirs` vào `pytest.ini`; thêm job `rust` (`actions/checkout@v4` + `cargo test` & `clippy`) vào `test.yml` vẫn giữ nguyên job `suite` qua `test_ci_matrix.py`; thêm version gate vào `build-rust-hooks.yml`; cập nhật 6 test trỏ về đường dẫn v2.0.0 & viết `test_plugin_scripts_parity.py`
  - Ca góc hiểm & Assert: `tests/test_ci_matrix.py` phải vẫn PASS khi `test.yml` có thêm job `rust` · `assert pytest_root_rc == 0 and collection_errors == 0`

**Xong P3 khi**: `pytest` ở repo root đạt `0` lỗi thu thập & xanh 100%, `sync_plugin_scripts.py --check` exit `0`, và `docs/architecture/manifest.json` đạt `current`.

## P4 — Build & Simulate Cross-Platform qua SSH & Cài Local Bảo Toàn Caveman

- [x] **T4.1** (e18m) Build & Simulate Test Cross-Platform qua SSH cho Linux (`ubuntu-100-95` → `nuc`) và macOS (`mbair`) (`ISS-01` theo A2) — Test: `py -3 -B -X utf8 plugins/tdq-workflow-agy/scripts/tdq_simulate_verify.py`
  - Req: `§1 Khối A · §2 #1,#7 · §6 Q1,Q11` · Ngoài phạm vi: Tuyệt đối KHÔNG chạm các host ngoài danh sách (`haolt`, `tunglt`, `q507`, `ollama`, `vps`, `superserver`)
  - Chạm: `plugins/tdq-workflow-agy/bin/tdq-dispatch-linux-x86_64`, `plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64`, `bin/tdq-dispatch-linux-x86_64`, `bin/tdq-dispatch-darwin-arm64`
  - Cần: `T1.1`, `T3.1`, `T3.2`
  - Giao tiếp: Consumes: mã nguồn Rust (`T1.1`) & plugin (`T3.1`–`T3.2`) | Produces: nhị phân `2.0.0` cho `linux-x86_64` & `darwin-arm64` và kết quả simulate 6 tầng PASS trên cả `nuc` và `mbair`
  - Neo & Công cụ: Chạy `scp`/`ssh` tới `ubuntu-100-95` (build Rust Linux + `cargo test`/`clippy`), chép sang `nuc` chạy `tdq_simulate_verify.py`, chạy trên `mbair` (build + `cargo test`/`clippy` + `tdq_simulate_verify.py`), chép 2 binary về repo & dọn thư mục tạm trên remote
  - Trước → Sau: `darwin-arm64` và `linux-x86_64` kẹt `0.111.0` chưa từng chạy verify trên OS thật → cả 2 nhị phân lên `2.0.0`, chạy trọn `tdq_simulate_verify.py` (`core_gate=PASS`) trên Linux (`nuc`) và macOS (`mbair`)
  - Tiêu chí chấp nhận (EARS): KHI kiểm tra version metadata và chạy trực tiếp trên `nuc`/`mbair`, CẢ HAI binary PHẢI in `tdq-dispatch 2.0.0` và `tdq_simulate_verify.py` trên cả 2 OS PHẢI đạt `core_gate=PASS`
  - Logic cốt lõi: Đồng bộ thư mục build tạm lên `/tmp/tdq-build-v2` ở `ubuntu-100-95` và `mbair`; chạy `cargo test`, `cargo clippy`, `cargo build --release`; kiểm bằng `tdq_simulate_verify.py` trên `nuc` (dùng binary từ `ubuntu-100-95`) và `mbair`; lấy 2 binary `2.0.0` về `plugins/tdq-workflow-agy/bin/` và `bin/`; xóa `/tmp/tdq-build-v2` trên cả 3 máy
  - Ca góc hiểm & Assert: Giữ quyền thực thi `+x` cho binary Unix và không để lại tiến trình/tệp rác trên remote · `assert linux_ver.startswith("tdq-dispatch 2.0.0") and mac_ver.startswith("tdq-dispatch 2.0.0")`

- [x] **T4.2** (e10m) Cài Đặt Local Bảo Toàn Caveman, Kiểm `agy plugin validate --strict` & Đo Benchmark Thực Địa (`OPT-01`, `OPT-06`..`OPT-09`, `Q5`, `Q7`, `Q9`) — Test: `agy plugin validate --strict plugins/tdq-workflow-agy && py -3 -B -X utf8 plugins/tdq-workflow-agy/scripts/tdq_simulate_verify.py`
  - Req: `§1 Khối C,E · §2 #8 · §6 Q2,Q5,Q7..Q9` · Ngoài phạm vi: `GIỮ NGUYÊN` luật cá nhân tiếng Việt tại `C:\Users\admin\.gemini\GEMINI.md` và cấu hình Caveman của người dùng
  - Chạm: `docs/workinglog/2026-11-30.md`
  - Cần: `T4.1`
  - Giao tiếp: Consumes: toàn bộ plugin đã hoàn thiện + 3 binary `2.0.0` (`T4.1`) | Produces: bản cài local sạch `0 .pyc`, số đo benchmark thực tế Windows
  - Neo & Công cụ: Chạy `install.py` cập nhật `~/.gemini/config/plugins/tdq-workflow-agy`, chạy `agy plugin validate --strict`, đo `tdq_timing.py status`, `tdq_state.py next`, RTK `py -3 -c` / `git diff`, parallel `tdq_simulate_verify.py`, `skill_inventory.py --match` và kiểm `0 .pyc`
  - Trước → Sau: Chưa cài bản sau vá lên máy local và chưa đo đạt trần hiệu năng (`2.1s` timing, `55 ms` RTK, `7.86s` simulate) → bản local mới `2.0.0` giữ nguyên Caveman + đo thực địa đạt mọi ngưỡng Spec §6
  - Tiêu chí chấp nhận (EARS): KHI chạy `agy plugin validate --strict`, PHẢI `0` findings; KHI đo warm `tdq_timing.py status`, PHẢI `<= 150 ms`; KHI quét `.pyc` trong repo plugin và bản cài local, PHẢI bằng `0`
  - Logic cốt lõi: Backup cấu hình cục bộ an toàn qua `install.py`; chạy `agy plugin validate --strict`; chạy các phép đo thời gian thực trên workspace; xác minh `~/.tdq/caveman-mcp-config.bak.json` & `mcp_config.json` nguyên vẹn; dọn sạch `__pycache__`
  - Ca góc hiểm & Assert: Nếu lệnh `agy` không có trong PATH sandbox Python, vẫn verify bằng script chuẩn và chạy `agy` trực tiếp trên PowerShell · `assert local_pyc == 0 and validate_rc == 0`

**Xong P4 khi**: cả 3 OS (`Windows`, `Linux nuc`, `macOS mbair`) đạt `core_gate=PASS`, bản cài local an toàn Caveman, `0 .pyc`, và mọi số đo hiệu năng đạt trần Spec §6.

## P5 — Log, Test Bắt Buộc & QC Độc Lập Mức `ultra`

- [x] **T5.1** (e8m) Khóa Dịch Vụ Log (`TDQ_LOG=0`) qua Toàn Bộ Runtime Mới ở Rust, Python và Node (`§4`) — Test: `py -3 -B -X utf8 -m pytest tests/test_tdq_log_v2.py -v`
  - Req: `§4` · Ngoài phạm vi: `GIỮ NGUYÊN` hành vi `stdout` sạch JSON của mọi hook và CLI
  - Chạm: `tests/test_tdq_log_v2.py`
  - Cần: `T4.2`
  - Giao tiếp: Consumes: Rust/Python/Node modules từ `T1.1`–`T2.2` | Produces: test xác minh log ISO-8601 mặc định bật & tắt sạch khi `TDQ_LOG=0`
  - Neo & Công cụ: `Edit` / `Write` cập nhật `tests/test_tdq_log_v2.py` phủ thêm `skill_inventory.py`, `sync_plugin_scripts.py`, `tdq_mcp_launcher.mjs`
  - Trước → Sau: Chưa có kiểm chứng `TDQ_LOG=0` trên các nhánh mã mới (incremental cache, Auto-Skill `--match`, ESM Caveman) → khóa tự động toàn bộ đường log mới
  - Tiêu chí chấp nhận (EARS): KHI chạy `TDQ_LOG=1`, `stderr` PHẢI có log ISO-8601; KHI chạy `TDQ_LOG=0`, `stderr` log TDQ PHẢI tắt sạch và `stdout` JSON nguyên vẹn
  - Logic cốt lõi: Chạy subprocess `skill_inventory.py`, `tdq_timing.py`, `tdq-dispatch.exe`, `tdq_mcp_launcher.mjs` dưới 2 chế độ `TDQ_LOG=1` và `TDQ_LOG=0` rồi assert trực tiếp output `stderr`/`stdout`
  - Ca góc hiểm & Assert: Không để log rò vào `stdout` JSON trong bất kỳ trường hợp nào · `assert "20" in err_on and "[tdq" not in err_off_lower`

- [x] **T5.2** (e12m) Chạy QC Độc Lập Mức `ultra` (`tdq-qc-tester` + Red-Team `tdq-reviewer`) và Lập Bằng Chứng `docs/tdq/qc/2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2.md` (`A4`, `Q1`–`Q12`) — Test: `py -3 -B -X utf8 -m pytest && cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml`
  - Req: `§1 · §2 #8 · §6 Q1..Q12` · Ngoài phạm vi: Không tự sửa code trong vai trò `tdq-reviewer`; nếu phát hiện P0/P1 phải mở task fix `QCn.x` và chạy lại QC
  - Chạm: `docs/tdq/qc/2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2.md`
  - Cần: `T5.1`
  - Giao tiếp: Consumes: diff toàn bộ request & kết quả P1–P4 | Produces: báo cáo kiểm toán `docs/tdq/qc/2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2.md` đạt `0` P0/P1
  - Neo & Công cụ: Chạy trọn bộ `cargo test`, `cargo clippy`, bare `pytest` ở repo root; gọi `tdq-qc-tester` kiểm độc lập kết quả + bản cài local; gọi `tdq-reviewer` Red-Team toàn bộ diff; `Write` lưu báo cáo QC
  - Trước → Sau: Chưa qua kiểm chứng độc lập hai vòng sau khi sửa 3 đợt → xác nhận toàn bộ `Q1`–`Q12` PASS mức `ultra` với bằng chứng đầy đủ
  - Tiêu chí chấp nhận (EARS): KHI chạy trọn `pytest` ở repo root và `cargo test`/`clippy`, TẤT CẢ PHẢI PASS; `tdq-qc-tester` và `tdq-reviewer` PHẢI báo `PASS` với `0` lỗi P0/P1 còn mở
  - Logic cốt lõi: Thu thập log thực thi `Q1`–`Q12`; ủy quyền `tdq-qc-tester` xác minh độc lập 3-OS & local install; ủy quyền `tdq-reviewer` (chỉ đọc) đối chiếu Spec vs Diff; tổng hợp vào `docs/tdq/qc/2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2.md`
  - Ca góc hiểm & Assert: Không đánh `[x]` bất kỳ mục `Q1`–`Q12` nào nếu thiếu bằng chứng chạy sau lần sửa cuối · `assert qc_verdict == "PASS" and open_p0_p1 == 0`
  - Dùng: `tdq-qc-tester`, `tdq-reviewer`
  - Để: Thực hiện kiểm thử hành vi độc lập và phản biện Red-Team bảo mật/chất lượng cho mức `ultra`
  - Ra: `docs/tdq/qc/2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2.md`
  - Kiểm: `py -3 -B -X utf8 plugins/tdq-workflow-agy/scripts/doc_lint.py docs/tdq/qc/2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2.md`
  - Không dùng cho: Không tự ý sửa code khi review (chỉ trả kết quả để Leader mở task fix nếu có lỗi)

- [x] **QC1.1** Vá 3 lỗi P1 + 1 P2 từ Red-Team `tdq-reviewer` & `tdq-qc-tester` (`mcp-policy` shell bypass, untrusted workspace MCP approve, dead refs Rust & hàm `<= 50` LOC) + rebuild 3-OS Rust — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml && cargo clippy --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --all-targets -- -D warnings && py -3 -B -X utf8 -m pytest -n auto --dist=loadgroup --tb=short -q`

**Xong P5 khi**: Trọn bộ `pytest`, `cargo test`, `clippy` PASS, `docs/tdq/qc/2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2.md` ghi đủ bằng chứng `Q1`–`Q12` PASS và Red-Team không còn lỗi P0/P1.

## Cụm song song

- **Đợt 1 (P1 — 3 cụm song song hoàn toàn tách rời tệp):** `T1.1` (M1 Rust/Hooks) || `T1.2` (M2 Node/Installer/Caveman) || `T1.3` (M3a `skill_inventory.py`) — bắt buộc dùng `Workspace: branch` cho các subagent ghi mã nguồn, merge tuần tự không xung đột tệp.
- **Đợt 2 (P2 — 3 cụm song song hoàn toàn tách rời tệp):** `T2.1` (M3b Python CLI/Policy/Timing) || `T2.2` (M3c `doc_lint.py`) || `T2.3` (M4 Rules/Skills/Agents/References) — `Workspace: branch`.
- **Đợt 3–6 (Tuần tự theo phụ thuộc):** `T3.1` (M5 SSOT Sync & Xóa di sản) → `T3.2` (M6 Parity/CI/Legacy Tests) → `T4.1` (SSH Linux/macOS Build & Simulate) → `T4.2` (Local Install + Benchmark Windows) → `T5.1` (Log `TDQ_LOG=0`) → `T5.2` (QC `ultra`).

## Luật file nóng (một file, nhiều task chạm)

- Không có bất kỳ file nóng nào bị từ 2 task trở lên chạm song song: toàn bộ đường dẫn ở `T1.1`, `T1.2`, `T1.3` thuộc 3 phân vùng tách biệt; toàn bộ đường dẫn ở `T2.1`, `T2.2`, `T2.3` cũng tách biệt hoàn toàn.
- Riêng nhóm file `scripts/*.py` ở root thuộc quyền ghi duy nhất của `T3.1` thông qua `sync_plugin_scripts.py` (chạy sau khi `T1.2`–`T2.2` kết thúc), bảo đảm không bao giờ sửa nhầm hai đầu cùng lúc.

## Definition of Done

- [x] Q1 Rust `tdq-dispatch 2.0.0` build sạch & `cargo test` + `cargo clippy --all-targets -- -D warnings` pass ở Win, Linux (`ubuntu-100-95`), macOS (`mbair`); cả 3 binary in `2.0.0` — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml && plugins\tdq-workflow-agy\bin\tdq-dispatch.exe --version`
- [x] Q2 RTK an toàn & nhanh (`$env:FOO="a b"; git diff` giữ nguyên ngoặc kép, `ls -Force 2>&1` không đổi, `py -3 -c <= 15 ms`, `git diff <= 15 ms`) — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml`
- [x] Q3 Runtime hooks parity (`Stop` miễn subagent & `[~]`/`[>]`, `hooks.json` không hardcode `--profile guided` & phủ MCP Write-tier, `mcp_guard_v2` đọc `docs/tdq/mcp-policy.json` & `type_text`=Write, `shell_guard_v2` chặn `# tdq_state.py`, `edit_guard_v2` mở `.txt`+`\\?\`, `SessionStart` nhận `quick`) — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml && py -3 -B -X utf8 -m pytest tests/test_rust_dispatch_parity.py -v`
- [x] Q4 Plain Chat Turn Approval UX (`AGENTS.md`, `domain-deep-workflow.md`, 4 `SKILL.md`, `report-template.md` dùng chat turn 0 popup ở cổng duyệt; `0` chữ `AskUserQuestion`; `doc_lint.py` bắt cơ học & exit `0`) — `py -3 -B -X utf8 -m pytest tests/test_doc_lint_approval_ux.py tests/test_doc_lint.py -v`
- [x] Q5 Auto-Skill Detection & Activation (`skill_inventory.py --json` liệt kê `>= 36` skill AGY, `--match` trúng Top-3 trên benchmark tiếng Việt/Anh & đuôi tệp, `description:` chuẩn ở 5 skills + 3 rules) — `py -3 -B -X utf8 -m pytest tests/test_skill_auto_detect.py -v`
- [x] Q6 Prompt, Reference & Token Budget (`AGENTS.md <= 2,500 B`, `always-on <= 5,000 B`, 4 refs `<= 2,625` tok, `token_budget.py --kiem` exit `0` ở cả repo & plugin, `0` link gãy) — `py -3 -B -X utf8 -m pytest tests/test_agy_v2_budget.py -v && py -3 -B -X utf8 plugins/tdq-workflow-agy/scripts/token_budget.py --kiem`
- [x] Q7 Canonical Scripts & 0-Drift (`0` file ở `hooks/scripts/` & `skills/tdq-conventions/`, parity PASS giữa `plugins/.../scripts/` & `scripts/`, LF khóa, `0 .pyc`) — `py -3 -B -X utf8 -m pytest tests/test_plugin_scripts_parity.py -v && py -3 -B -X utf8 scripts/sync_plugin_scripts.py --check`
- [x] Q8 Installer, Node Launcher & Caveman ESM (`install.py` không có fallback chết, `SessionStart` smoke-test PASS, `.bak` an toàn ở `~/.tdq/`, `tdq_mcp_launcher.mjs` 1 tiến trình ESM lọc metacharacter) — `py -3 -B -X utf8 -m pytest tests/test_install_caveman.py tests/test_agy_launcher_v2.py -v`
- [x] Q9 Hiệu năng CLI & Tooling (warm `tdq_timing.py status <= 150 ms` trên transcript sống, `tdq_state.py next <= 210 ms`, `--expect-version` 1 lần spawn, parallel `tdq_simulate_verify.py <= 5.0 s`) — `py -3 -B -X utf8 plugins/tdq-workflow-agy/scripts/tdq_simulate_verify.py`
- [x] Q10 Archify Manifest & Setup Probe (`docs/architecture/manifest.json` `0` file mất & `verify` `current`; `tdq_setup_probe.mjs` khớp `archify_delivery.py`) — `py -3 -B -X utf8 plugins/tdq-workflow-agy/scripts/tdq_archify.py verify`
- [x] Q11 Full Suite, CI Parity & 3-OS Simulate (chạy `pytest` ở root `0` collection error & 100% pass; `agy plugin validate --strict` `0` lỗi; `tdq_simulate_verify.py` PASS trên Win + `nuc` + `mbair`; `test.yml` thêm job Rust giữ sạch `test_ci_matrix.py`) — `py -3 -B -X utf8 -m pytest && agy plugin validate --strict plugins/tdq-workflow-agy`
- [x] Q12 QC Độc lập mức `ultra` (`tdq-qc-tester` + Red-Team `tdq-reviewer` PASS `0` lỗi P0/P1, log `TDQ_LOG=0` pass) — `py -3 -B -X utf8 -m pytest tests/test_tdq_log_v2.py -v`
