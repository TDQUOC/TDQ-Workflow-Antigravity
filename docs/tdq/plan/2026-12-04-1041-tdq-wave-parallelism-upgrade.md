# PLAN — Nâng cấp Độ song song Wave/Swarm & Tăng tốc Điều phối `TDQ-Workflow` (P0 + P1)

Ngày: 2026-12-04 · Spec: ../spec/2026-12-04-1041-tdq-wave-parallelism-upgrade.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: subagent — đo `tdq bench mo-phong` (`he-so-agent 1.5`): `team = 18.4 phút` vs `main = 26.5 phút` (thắng `đội`, nhanh hơn `8.1 phút`, `7/13` task giao subagent + Swarm `A3` đã bật) (ĐỀ XUẤT, user chốt lúc duyệt)
Trạng thái plan: HOÀN THÀNH

> **Tóm tắt dễ hiểu:** Kế hoạch chia năm pha gối đầu theo đồ thị phụ thuộc để gỡ đồng thời các nút nghẽn điều phối. Nhờ vậy hệ thống đồng bộ cấu hình, hàng đợi sẵn sàng, bộ kiểm tra kế hoạch, kho vùng làm việc và bộ lọc lệnh. Hai đường dẫn Python và Rust được khóa hợp đồng rõ trước khi mở nhánh song song để không lệch kết quả. Đợt cuối đồng bộ trọn gói plugin, nhị phân thực thi, bộ kiểm thử hai ngôn ngữ và sổ kiến trúc tổng.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành (áp cho mọi task)
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- P1 — Hợp đồng Cấu hình Dual-Track & Sửa Hook `WORKTREE:`
- P2 — Lõi Lập lịch Ready-Queue (`cap=6`), Doc-Only `file-luat`, Symbol-TCAS & Tài liệu Swarm
- P3 — Bộ nhớ đệm `check -> merge` & Opt-In Worktree Pool `--reuse`
- P4 — Contract-First Scaffolder Python & Biên dịch Nhị phân Rust Release
- P5 — Đồng bộ Plugin, Log `TDQ_LOG=0`, Test Parity & Master Architecture Registry
- Cụm song song
- Luật file nóng (một file, nhiều task chạm)
- Definition of Done

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> User được quyền đổi `model` hoặc `effort` lúc duyệt plan (`flash` cho explorer, `inherit` cho implementer/QC; khi chạy Swarm mặc định theo `tdq config show` `swarm.role_models`: `gemini-4-hydrogen-*` cho workers/monitor/integrator, `inherit` cho planner/QC/Red-Team).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` (`T1.1`, `T2.4`, `T5.1`, `T5.2`) | Worker chuẩn / Docs / Registry | `gemini-4-hydrogen-high` | `high` | Có thể nâng `xhigh` nếu test parity phát sinh ca góc; chạy trên nhánh riêng |
| `implement` (`T1.2`, `T1.3`, `T2.1`–`T2.3`, `T3.1`, `T3.2`, `T4.1`) | Worker phức tạp (Python/Rust Core & Hook) | `gemini-4-hydrogen-xhigh` | `xhigh` | Dùng cho sửa bộ lập lịch, TCAS AST, pool `--reuse` và hook `PreToolUse` |
| `implement` (`T4.2` & gộp nhánh) | `integrator` | `gemini-4-hydrogen-xhigh` | `xhigh` | Biên dịch Rust release, kiểm xung đột và gộp nhánh sạch |
| `qc / report` | `qc-tester`, `redteam-reviewer`, Coordinator | `inherit` | `high`–`xhigh` | QC độc lập & rà soát bảo mật theo `muc_qc = full`; leo thang chỉ sau `2` lần trượt |

## Quy tắc thi hành (áp cho mọi task)
1. Thứ tự phụ thuộc tuân theo `Cần:` (mở khóa xuyên phase khi đồ thị cho phép); không sửa chéo file ngoài `Chạm:`.
2. Checkbox: `[ ]` chưa làm · `[~]` đang làm · `[>]` giao subagent (`Workspace: branch`, giữ `waiting` tái sử dụng) · `[x]` xong (test đỏ trước → code → test xanh → merge sạch → tick `[x]` ngay).
3. Chạy `tdq_test.py vung-cham` mỗi bước (`tron-bo` + `smoke-e2e --changed` ở QC `full`); `0 .pyc` trong `plugins/tdq-workflow-agy/`; test chạm state dùng `tmp_path`.
4. QC FAIL → thêm `- [ ] **QCn.1**` (tối đa 3 vòng); tuân thủ `ANTI-1..ANTI-6`; không tự commit/push; đóng worktree và `_pool/` trước `phase=qc`.
5. Bắt buộc cập nhật Master Registry (`tdq archify sync-master`), bảo đảm `0 coverage_gaps` và `0 spine_errors` qua `tdq archify status` trước QC PASS (`T5.2`).

## Thiết kế Trước vs Sau
| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Điều phối & nguồn việc | Chặn theo barie từng đợt ở mức bốn luồng, giữ phần lớn việc sửa tài liệu ở người điều phối | Hàng đợi sẵn sàng sáu luồng tự nạp khe trống qua cấu hình chung, giao việc thuần tài liệu an toàn |
| Kiểm tra xung đột & gộp nhánh | Khóa chéo mọi liên kết nhập đọc thụ động và chạy lại kiểm thử y hệt khi gộp | Khóa theo thay đổi ký hiệu công khai, dùng lại kết quả kiểm thử cùng trạng thái và tái sử dụng khe làm việc sạch |
| Bộ lọc lệnh & tác tử bảng tin | Bộ lọc dễ hiểu nhầm làm ép về thư mục gốc và xóa tác tử ngay sau một lượt | Nhận diện chính xác đường dẫn ngoài, giữ tác tử ngủ chờ miễn phí và bàn giao ngang hàng trước khi gộp |

*Đối chiếu sơ đồ kiến trúc:* Xem HTML Trước/Sau và manifest `current` của [Spec đã duyệt](../spec/2026-12-04-1041-tdq-wave-parallelism-upgrade-preview.html).

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Ngôn ngữ: English comments/CLI/docs · `encoding="utf-8"` · `TDQ_LOG=0` tắt sạch log `stderr` · hàm `<= 50` dòng (`cyc <= 10`, `cog <= 15`) · giữ nguyên `state schema v6` (`main|subagent|codex`) và `worktrees.json` `SCHEMA_VERSION=1` (`7` trường `TRUONG`) · `AGENTS.md <= 2,500 B`.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `team` JSON config & `resolve_team_config(cwd)` | `plugins/tdq-workflow-agy/scripts/tdq_config.py` (`T1.1`) | `T2.1` (`tdq_team.py`), `T4.1` (`tdq_plan_scaffold.py`), `T5.1` |
| Rust `team` config & `load_team_config(cfg)` | `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs` (`T1.2`) | `T2.2` (`team_cmd.rs`), `T2.3` (`plan_cmd.rs`), `T4.2` |
| `has_real_worktree_path(prompt)` | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` (`T1.3`) | `T2.4` (`swarm-orchestration.md`), `T4.2` |
| `dispatch_ready_waves`, `_is_doc_only_luat_path`, Symbol `detect_tcas_collision` (Py) | `plugins/tdq-workflow-agy/scripts/tdq_team.py` (`T2.1`) | `T3.1`, `T4.1` (`tdq_plan_scaffold.py`), `T5.1` |
| `cmd_wave` Ready-Queue & Symbol TCAS (Rs) | `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs` (`T2.2`) | `T3.2`, `T4.2` |
| `check_wave` Contract-First (Rs) | `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs` (`T2.3`) | `T4.1`, `T4.2` |
| `team-check-cache/<slug>.json` & `worktree-pool.json` (Py & Rs) | `tdq_team.py` (`T3.1`), `team_cmd.rs` (`T3.2`) | `T4.1`, `T4.2`, `T5.1` |
| Warm Swarm / Cap 6 / `--reuse` Guidance (`0 B` always-on) | `swarm-orchestration.md`, `build-quality.md`, `plan-template.md`, `state_cmd.rs` (`T2.4`) | `T4.2`, `T5.1`, `T5.2` |

## P1 — Hợp đồng Cấu hình Dual-Track & Sửa Hook `WORKTREE:`
- [x] **T1.1** (e12m) Thêm khối cấu hình `"team"`, env overrides & `resolve_team_config(cwd)` (Python) — Test: `python3 -B -m pytest -q tests/test_team_config.py tests/test_swarm_config.py`
  - Req: `§2 #1, §3c B1` · Ngoài phạm vi: `GIỮ NGUYÊN` `qc`, `agents`, `p0`, `p1`, `swarm`
  - Chạm: `tdq-config.json`, `plugins/tdq-workflow-agy/tdq-config.json`, `plugins/tdq-workflow-agy/scripts/tdq_config.py`, `scripts/tdq_config.py`, `tests/test_team_config.py`
  - Sinh ra: `tests/test_team_config.py`
  - Cần: Không
  - Giao tiếp: Consumes: `load_config(cwd)` | Produces: `resolve_team_config(cwd)`
  - CONTRACT-DELTA: `DEFAULT_CONFIG["team"]` và `resolve_team_config(cwd)` xuất 5 khóa `team` chuẩn hóa với kẹp `[1, 16]`
  - Neo & Công cụ: `Edit` trên `plugins/tdq-workflow-agy/scripts/tdq_config.py` tại `load_config` · `Write` trên `tests/test_team_config.py`
  - Trước → Sau: Chưa có mục `team` → Có mục `team` (`max_parallel_branches=6`, `allow_doc_only_file_luat=true`, `tcas_mode="symbol"`, `reuse_check_cache=true`, `worktree_pool_default=false`) + env overrides + clamp `[1, 16]`
  - Tiêu chí chấp nhận (EARS): KHI truyền cấu hình project hoặc `TDQ_MAX_PARALLEL_BRANCHES` hợp lệ hoặc sai kiểu, HỆ THỐNG PHẢI trả giá trị kẹp `[1, 16]` hoặc fallback an toàn kèm cảnh báo ISO-8601 `stderr` tắt được bằng `TDQ_LOG=0`
  - Logic cốt lõi: Mở rộng `DEFAULT_CONFIG` & env overrides (`TDQ_MAX_PARALLEL_BRANCHES`, `TDQ_ALLOW_DOC_ONLY_FILE_LUAT`, `TDQ_TCAS_MODE`, `TDQ_REUSE_CHECK_CACHE`); xuất `resolve_team_config(cwd)` hàm `<= 50` LOC; đồng bộ `tdq-config.json` & `scripts/tdq_config.py`.
  - Ca góc hiểm & Assert: `TDQ_MAX_PARALLEL_BRANCHES=false` hoặc `99` bị xử lý an toàn · `assert cfg["max_parallel_branches"] == 6 and cfg["tcas_mode"] == "symbol"`

- [x] **T1.2** (e12m) Bổ sung khối `"team"` & `load_team_config(cfg)` tương đương trong Rust CLI — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q config_cmd`
  - Req: `§2 #1, §3c B1` · Ngoài phạm vi: `GIỮ NGUYÊN` các lệnh `lease`, `readiness`, `lsp` trong `config_cmd.rs`
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs`
  - Cần: Không
  - Giao tiếp: Consumes: `load_effective_config(cwd, default_root)` | Produces: `load_team_config(cfg)`
  - CONTRACT-DELTA: `default_config_value()["team"]` và `load_team_config(cfg)` trên Rust khớp 100% Python
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs` tại `merge_config_layer` và `apply_env_overrides`
  - Trước → Sau: `default_config_value()` thiếu `"team"` → Hợp nhất đầy đủ `"team"` qua `env > project > plugin > defaults` kèm env override & `load_team_config(cfg)`
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq config show --json` trong Rust CLI, HỆ THỐNG PHẢI xuất JSON mục `team` khớp từng khóa và kiểu với Python `tdq_config.py`
  - Logic cốt lõi: Thêm `"team"` vào `default_config_value()`, `merge_config_layer` (`bool` keys), `apply_env_overrides` (`TDQ_MAX_PARALLEL_BRANCHES`, `TDQ_TCAS_MODE`...) và struct/helper `pub(crate) fn load_team_config(cfg)`.
  - Ca góc hiểm & Assert: `TDQ_TCAS_MODE=invalid` hoặc `TDQ_MAX_PARALLEL_BRANCHES=-5` rơi về mặc định an toàn · `assert team["max_parallel_branches"] == 6`

- [x] **T1.3** (e10m) Sửa parser `WORKTREE:` trong `pre_tool_use.rs` tránh ép `inherit` nhầm — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q pre_tool_use`
  - Req: `§2 #8, §3c B8` · Ngoài phạm vi: `GIỮ NGUYÊN` chặn `implement_mode != "subagent"` khi `swarm add` và chặn `share`
  - Chạm: `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`
  - Cần: Không
  - Giao tiếp: Consumes: `handle_subagent_dispatch(workspace_root, sid, norm, ctx)` | Produces: `has_real_worktree_path(prompt)`
  - CONTRACT-DELTA: `has_real_worktree_path(prompt)` chỉ khớp dòng `WORKTREE: <path>` có đường dẫn thật
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` tại `handle_subagent_dispatch`
  - Trước → Sau: `prompt.contains("WORKTREE:")` khớp giả cả văn bản hoặc `(no_worktree)` → Parser theo từng dòng chỉ ghi đè `"inherit"` khi thật sự có đường dẫn `WORKTREE: <path>` ngoài
  - Tiêu chí chấp nhận (EARS): KHI `swarm add` hoặc `invoke_subagent` dùng `workspace:"branch"` mà không có dòng `WORKTREE: <path>` thực, HỆ THỐNG PHẢI giữ nguyên `"branch"` và chỉ chặn `workspace:"share"` hoặc ghi đè khi có `WORKTREE:` cô lập sẵn
  - Logic cốt lõi: Viết `fn has_real_worktree_path(prompt: &str) -> bool` duyệt dòng bắt đầu bằng `WORKTREE:`, loại bỏ rỗng, `none`, `(no_worktree`, `(none`; đọc cả `"Workspace"` lẫn `"workspace"`.
  - Ca góc hiểm & Assert: Prompt chứa chữ `WORKTREE:` trong chú giải hoặc `WORKTREE: (no_worktree ...)` không bị ép `"inherit"` · `assert not has_real_worktree_path("see WORKTREE: (none)")`

**Xong P1 khi**: Unit test Python `tests/test_team_config.py` & `cargo test --locked -q config_cmd pre_tool_use` PASS 100%, phát hiện chính xác `"team"` và parser `WORKTREE:`.

## P2 — Lõi Lập lịch Ready-Queue (`cap=6`), Doc-Only `file-luat`, Symbol-TCAS & Tài liệu Swarm
- [x] **T2.1** (e18m) Đấu nối `dispatch_ready_waves`, nới doc-only `file-luat` & Symbol-TCAS (Python) — Test: `python3 -B -m pytest -q tests/test_team_parallel_p0.py`
  - Req: `§2 #2, #3, #4, §3c B2–B4` · Ngoài phạm vi: `GIỮ NGUYÊN` `lenh_mo`, `lenh_kiem`, `lenh_hop` (làm ở `T3.1`) và fallback phase-order khi thiếu `Cần:`
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_team.py`, `scripts/tdq_team.py`, `tests/test_team_parallel_p0.py`
  - Sinh ra: `tests/test_team_parallel_p0.py`
  - Cần: T1.1
  - Giao tiếp: Consumes: `resolve_team_config(cwd)` | Produces: `dispatch_ready_waves(tasks, done_ids, project_root, oldest_share)`, `detect_tcas_collision(task_a_files, task_b_files, project_root, symbols_a, symbols_b, mode)`, `quyet_dinh_task(task, tasks, allow_doc_only)`
  - CONTRACT-DELTA: `_is_doc_only_luat_path(rel_path)` và `detect_tcas_collision` mức ký hiệu công khai trong `tdq_team.py`
  - Neo & Công cụ: `Edit` trên `plugins/tdq-workflow-agy/scripts/tdq_team.py` tại `quyet_dinh_task`, `detect_tcas_collision`, `lenh_cum` · `Write` trên `tests/test_team_parallel_p0.py`
  - Trước → Sau: `TRAN_SONG_SONG=4`, `dispatch_ready_waves` bỏ hoang (`0` caller), khóa mọi `TIEN_TO_FILE_LUAT` và mọi import đọc → Cap đọc từ `resolve_team_config` (`6`), `lenh_cum` gọi `dispatch_ready_waves`, nới `file-luat` 100% `.md`/`.txt` ngoài `hooks/`/`AGENTS.md`, và TCAS chỉ khóa khi đụng ký hiệu công khai hoặc `tcas_mode="import"`
  - Tiêu chí chấp nhận (EARS): KHI `tdq team assign`/`wave` chạy trên plan có `Cần:`, HỆ THỐNG PHẢI mở khóa task doc-only thuần `.md`, cho phép chạy song song hai module chỉ import đọc không đụng `CONTRACT-DELTA:`/`Produces:`, và tự nạp slot tới trần `cap`
  - Logic cốt lõi: Thêm `_is_doc_only_luat_path`; cập nhật `quyet_dinh_task`; nối `dispatch_ready_waves` vào `lenh_cum` tôn trọng `cap - in_flight`; nâng cấp `detect_tcas_collision` giữ tương thích 3 tham số mặc định; đồng bộ sang `scripts/tdq_team.py`.
  - Ca góc hiểm & Assert: Task chạm `skills/a.md` + `hooks/b.py` hay `AGENTS.md` vẫn giữ `file-luat`; `from m import *` bảo thủ va chạm · `assert quyet_dinh == ("tu_lam", "file-luat")`

- [x] **T2.2** (e18m) Parity Ready-Queue `cmd_wave` (`cap=6`), doc-only `file-luat` & Symbol-TCAS trong Rust — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q team_cmd`
  - Req: `§2 #2, #3, #4, §3c B2–B4` · Ngoài phạm vi: `GIỮ NGUYÊN` `cmd_open`, `cmd_check`, `cmd_merge` (làm ở `T3.2`)
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs`
  - Cần: T1.2
  - Giao tiếp: Consumes: `load_team_config(cfg)` | Produces: `cmd_wave_rs(project)`
  - CONTRACT-DELTA: `is_doc_only_luat_path_rs`, `cmd_wave_rs` cap động & `team_tcas_symbol_rs` trong `team_cmd.rs`
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs` tại `quyet_dinh_task`, `detect_tcas_collision`, `cmd_wave`
  - Trước → Sau: Hardcode `TRAN_SONG_SONG: usize = 4` và import-level `detect_tcas_collision` → Parity 100% logic doc-only filter, Symbol-TCAS và Ready-Queue `cmd_wave` đọc `load_team_config(cfg)`
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq team assign`/`wave` qua nhị phân Rust, HỆ THỐNG PHẢI xuất map JSON và danh sách `Ready:` khớp hoàn toàn Python `tdq_team.py`
  - Logic cốt lõi: Đồng bộ từng quy tắc `is_doc_only_luat_path`, lọc `wildcard`/`ImportFrom` symbol ở `team_cmd.rs`, và `print_wave_output` dùng trần động `cap` từ `load_team_config`.
  - Ca góc hiểm & Assert: Kế hoạch thiếu `Cần:` giữ nguyên `chia_dot_theo_phase`; path Windows `\` chuẩn hóa `/` trước kiểm prefix · `assert cap == 6`

- [x] **T2.3** (e12m) Parity Symbol-TCAS & Contract-First Validation trong Rust `plan_cmd.rs` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q plan_cmd`
  - Req: `§2 #4, #5, §3c B4–B5` · Ngoài phạm vi: `GIỮ NGUYÊN` `verify_plan` AST span extractor hiện hữu
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs`
  - Cần: T1.2
  - Giao tiếp: Consumes: `load_team_config(cfg)` | Produces: `check_wave_rs(plan_path, root)`
  - CONTRACT-DELTA: `plan_tcas_symbol_rs` và kiểm tra Contract-First nội phase trong `plan_cmd.rs`
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs` tại `detect_tcas_collision` và `chia_dot`
  - Trước → Sau: `plan_cmd.rs` chặn mọi `extract_py_imports` và không kiểm tra `tcas_mode` → Parity Symbol-TCAS từ `load_team_config(cfg)` + kiểm `CONTRACT-DELTA:` đồng bộ Python
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq plan --check-wave`, HỆ THỐNG PHẢI cho qua các cặp chỉ đọc thụ động theo `tcas_mode="symbol"` nhưng chặn ngay xung đột `CONTRACT-DELTA:`/`Produces:`
  - Logic cốt lõi: Nâng cấp `detect_tcas_collision` trong `plan_cmd.rs` đối chiếu ký hiệu công khai + fallback `"import"` và truyền delta/produces metadata trong `check_wave`.
  - Ca góc hiểm & Assert: Lệch số tham số `Produces: f(a,b)` vs `Consumes: f(a)` luôn bị `check_wave` chặn `rc=1` · `assert rc == 1`

- [x] **T2.4** (e12m) Cập nhật tài liệu Swarm ấm, `plan-template.md` & `ROW_IMPL_SUBAGENT` — Test: `python3 -B -X utf8 scripts/i18n_check.py plugins/tdq-workflow-agy/skills/tdq-deep/ plugins/tdq-workflow-agy/skills/tdq-plan/`
  - Req: `§2 #5, #8, §3b` · Ngoài phạm vi: `GIỮ NGUYÊN` `AGENTS.md <= 2,500 B` (`+0 B`), `VALID_MODES` schema `v6`
  - Chạm: `plugins/tdq-workflow-agy/skills/tdq-deep/references/swarm-orchestration.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/build-quality.md`, `plugins/tdq-workflow-agy/skills/tdq-plan/references/plan-template.md`, `skills/tdq-deep/references/swarm-orchestration.md`, `skills/tdq-deep/references/build-quality.md`, `skills/tdq-plan/references/plan-template.md`, `plugins/tdq-workflow-agy/scripts/tdq_state.py`, `scripts/tdq_state.py`, `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs`, `hooks/rust/tdq-dispatch/src/events/session_start.rs`
  - Cần: T1.3
  - Giao tiếp: Consumes: `has_real_worktree_path(prompt)` | Produces: `swarm_warm_guidance`
  - CONTRACT-DELTA: Cập nhật `swarm-orchestration.md`, `build-quality.md`, `plan-template.md` và `ROW_IMPL_SUBAGENT` cho cap 6, giữ `waiting` worker & `--reuse`
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/src/events/session_start.rs` tại `phase_action_and_cmd` · `Edit` trên `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs` tại `phase_row_by_key`
  - Dùng: `swarm` (`native_swarm`)
  - Để: Chuẩn hóa quy trình giữ worker `waiting` không `kill` giữa chặng và bàn giao P2P `@author -> @verifier -> @integrator` qua `#seq`
  - Ra: Hướng dẫn trong `swarm-orchestration.md` và `build-quality.md` đồng bộ plugin <-> `skills/`
  - Kiểm: `python3 -B -X utf8 scripts/i18n_check.py plugins/tdq-workflow-agy/skills/tdq-deep/ plugins/tdq-workflow-agy/skills/tdq-plan/`
  - Không dùng cho: Không mở rộng `AGENTS.md` hoặc nạp `swarm_monitor`/`swarm_narrator`
  - Dùng: `swarm_pane`
  - Để: Cập nhật chuẩn `plan.json` Overview và hướng dẫn Contract-First khi điều phối nhiều wave song song
  - Ra: Mục điều phối Swarm trong `plan-template.md` và `swarm-orchestration.md`
  - Kiểm: `python3 -B -X utf8 scripts/i18n_check.py plugins/tdq-workflow-agy/skills/tdq-deep/ plugins/tdq-workflow-agy/skills/tdq-plan/`
  - Không dùng cho: Không ghi `plan.json` bằng cách tắt hoặc vượt hook `[TDQ:APPROVE]`
  - Trước → Sau: Hướng dẫn cũ giới hạn `4` nhánh, ép `kill` worker xong sớm và `inherit` nhầm → Tài liệu chuẩn hóa `cap=6`, giữ `waiting`, P2P `#seq` + `integrator`, Contract-First và `--reuse`
  - Tiêu chí chấp nhận (EARS): KHI quét `i18n_check.py` và kiểm tra đối chiếu SHA `skills/`, HỆ THỐNG PHẢI đạt `0` dòng lỗi ngôn ngữ và đồng bộ `100%` giữa `plugins/` với gốc
  - Logic cốt lõi: Cập nhật tiếng Anh chuẩn trên 3 file reference + đồng bộ sang `skills/`, cập nhật `IMPLEMENT_SUBAGENT_ROW` / `ROW_IMPL_SUBAGENT` / `session_start.rs` nhắc `cap=6` + `sweep --clean`.
  - Ca góc hiểm & Assert: Giữ nguyên các thẻ `<!-- i18n-allow -->` cho chuỗi canon tiếng Việt trong `plan-template.md` · `assert len(agents_md_bytes) <= 2500`

**Xong P2 khi**: `tests/test_team_parallel_p0.py`, Rust `team_cmd`/`plan_cmd` tests và `i18n_check.py` PASS 100%, giữ nguyên ngân sách `AGENTS.md`.

## P3 — Bộ nhớ đệm `check -> merge` & Opt-In Worktree Pool `--reuse`
- [x] **T3.1** (e18m) Triển khai Check-Cache & Worktree Pool `--reuse` trong Python `tdq_team.py` — Test: `python3 -B -m pytest -q tests/test_team_pool_cache.py`
  - Req: `§2 #6, #7, §3c B6–B7` · Ngoài phạm vi: `GIỮ NGUYÊN` cấu trúc 7 trường `TRUONG` của `tdq_worktree_registry.py` (`SCHEMA_VERSION=1`)
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_team.py`, `scripts/tdq_team.py`, `tests/test_team_pool_cache.py`
  - Sinh ra: `tests/test_team_pool_cache.py`
  - Cần: T2.1
  - Giao tiếp: Consumes: `resolve_team_config(cwd)`, `dispatch_ready_waves(tasks, done_ids, project_root, oldest_share)` | Produces: `team-check-cache`, `worktree-pool`
  - CONTRACT-DELTA: `.tdq-runtime/team-check-cache/<slug>.json` (TTL `3600s`) và `.tdq-runtime/worktree-pool.json` + cờ `--reuse` ở `open`/`merge`/`clean`
  - Neo & Công cụ: `Edit` trên `plugins/tdq-workflow-agy/scripts/tdq_team.py` tại `lenh_mo`, `lenh_kiem`, `lenh_hop`, `lenh_soat`, `lenh_don`, `build_parser` · `Write` trên `tests/test_team_pool_cache.py`
  - Trước → Sau: `lenh_hop` chạy lại `Test:` lần hai và luôn tạo/xóa mới worktree → Ghi nhận cache sau `lenh_kiem` (chỉ hit khi clean + khớp post-rebase SHA, tip, lệnh, TTL); `open/merge --reuse` mượn/trả khe sạch `_pool/`
  - Tiêu chí chấp nhận (EARS): KHI rebase không đổi `task_head_sha` và cache còn hạn trên worktree sạch, HỆ THỐNG PHẢI bỏ chạy lại `Test:` ở `lenh_hop`; nếu SHA đổi hoặc dirty hoặc hết TTL thì phải chạy lại đầy đủ
  - Logic cốt lõi: Viết atomic dưới `_ntfs_lock` cho `team-check-cache` và `worktree-pool`; trong `--reuse`, kiểm `_ly_do_chan_thu_muc` + `_file_bo_qua_dang_ke` nghiêm ngặt trước `reset --hard` + `clean -fd`; `lenh_soat --clean` dọn cả `_pool/`.
  - Ca góc hiểm & Assert: Sót `.env` ignored trong slot pool phải bị chặn thu hồi/tái cấp an toàn; `worktrees.json` giữ nguyên 7 trường · `assert set(row.keys()) <= set(TRUONG)`

- [x] **T3.2** (e18m) Parity Check-Cache & Worktree Pool `--reuse` trong Rust `team_cmd.rs` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q team_cmd`
  - Req: `§2 #6, #7, §3c B6–B7` · Ngoài phạm vi: `GIỮ NGUYÊN` `worktree_registry.rs` 7 trường
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs`
  - Cần: T2.2
  - Giao tiếp: Consumes: `load_team_config(cfg)`, `cmd_wave_rs(project)` | Produces: `cmd_merge_pool(project, task_arg, reuse)`
  - CONTRACT-DELTA: Hỗ trợ `--reuse` trong `validate_allowed_flags`/`cmd_open`/`cmd_merge` và cache check-before-merge trên Rust
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs` tại `cmd_open`, `cmd_check`, `cmd_merge`, `check_merge_gates`, `finish_merge`, `cmd_sweep`, `cmd_clean`, `validate_allowed_flags`
  - Trước → Sau: `cmd_merge` chạy lại `Test:` trùng lặp và không nhận `--reuse` → Đọc/ghi `.tdq-runtime/team-check-cache/<slug>.json` & `.tdq-runtime/worktree-pool.json` tương thích 100% Python
  - Tiêu chí chấp nhận (EARS): KHI dùng xen kẽ Python `check` rồi Rust `merge` hoặc `--reuse`, HỆ THỐNG PHẢI hiểu chung định dạng JSON cache/pool và thực thi đúng kiểm tra sạch trước tái cấp
  - Logic cốt lõi: Chia sẻ schema JSON & sidecar `.lock` qua `acquire_sidecar_lock` / `atomic_write_file`; cho phép `--reuse` trên `open`/`merge`; dọn `_pool/` trong `cmd_sweep --clean` & `cmd_clean`.
  - Ca góc hiểm & Assert: Cache JSON hỏng hoặc lock timeout fail-closed chạy lại `run_task_test` · `assert cache_hit == False`

**Xong P3 khi**: `tests/test_team_pool_cache.py` & Rust `team_cmd` tests PASS 100%, xác minh bỏ qua test trùng khi đúng SHA và vô hiệu hóa ngay khi rebase/commit/bẩn hoặc sót ignored.

## P4 — Contract-First Scaffolder Python & Biên dịch Nhị phân Rust Release
- [x] **T4.1** (e12m) Cập nhật Contract-First & Symbol-TCAS cho Python `tdq_plan_scaffold.py` — Test: `python3 -B -m pytest -q tests/test_plan_scaffold.py`
  - Req: `§2 #4, #5, §3c B4–B5` · Ngoài phạm vi: `GIỮ NGUYÊN` AST symbol span extractor & EARS assert checks của `verify_plan`
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_plan_scaffold.py`, `scripts/tdq_plan_scaffold.py`, `tests/test_plan_scaffold.py`
  - Cần: T3.1, T2.3
  - Giao tiếp: Consumes: `resolve_team_config(cwd)`, `detect_tcas_collision(task_a_files, task_b_files, project_root, symbols_a, symbols_b, mode)` | Produces: `check_wave(plan_path, root_dir)`
  - Neo & Công cụ: `Edit` trên `plugins/tdq-workflow-agy/scripts/tdq_plan_scaffold.py` tại `check_wave` và `_check_producer_consumer_pair`
  - Trước → Sau: `check_wave` gọi `chia_dot` dùng import-level thô và chưa phản ánh rõ cảnh báo Contract-First → Đồng bộ hoàn toàn Symbol-TCAS & `tcas_mode` từ `resolve_team_config(cwd)` với `T2.3`
  - Tiêu chí chấp nhận (EARS): KHI chạy `--check-wave` ở cả Python lẫn Rust trên cùng plan có `CONTRACT-DELTA:` & import đọc thụ động, HỆ THỐNG PHẢI cho cùng phán quyết `0` hay `1` lỗi
  - Logic cốt lõi: Truyền contract metadata sang `chia_dot`/`detect_tcas_collision` trong `check_wave`; kiểm cảnh báo tách hợp đồng sớm; đồng bộ sang `scripts/tdq_plan_scaffold.py` và bổ sung test ở `tests/test_plan_scaffold.py`.
  - Ca góc hiểm & Assert: Plan dùng `tcas_mode="import"` qua cấu hình project vẫn khôi phục hành vi cũ · `assert rc == 0`

- [x] **T4.2** (e12m) Biên dịch Rust release `tdq-dispatch.exe` & Chạy Full Cargo Test Suite — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q`
  - Req: `§2 #9, §4` · Ngoài phạm vi: `GIỮ NGUYÊN` nhị phân Linux/macOS (ghi rõ giới hạn build Windows-local trong báo cáo)
  - Chạm: `bin/tdq-dispatch.exe`, `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`
  - Cần: T1.2, T1.3, T2.3, T2.4, T3.2
  - Giao tiếp: Consumes: `load_team_config(cfg)`, `has_real_worktree_path(prompt)` | Produces: `tdq-dispatch.exe`
  - Neo & Công cụ: `Write` trên `bin/tdq-dispatch.exe` và `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`
  - Trước → Sau: Nhị phân Windows cũ thiếu `"team"`, Symbol-TCAS, `--reuse`, check-cache và sửa `WORKTREE:` → Nhị phân release mới đồng bộ 100% giữa gốc & plugin
  - Tiêu chí chấp nhận (EARS): KHI biên dịch `cargo build --release --locked` và chạy `cargo test --locked`, HỆ THỐNG PHẢI thoát `0` và cả hai bản `.exe` trùng SHA-256
  - Logic cốt lõi: Chạy `cargo build --release --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`, sao chép `target/release/tdq-dispatch.exe` sang `bin/tdq-dispatch.exe` và `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`.
  - Ca góc hiểm & Assert: Đóng tiến trình giữ file `.exe` trước khi ghi đè; kiểm tra SHA-256 khớp hai bản · `assert sha_root == sha_plugin`

**Xong P4 khi**: `tests/test_plan_scaffold.py` và trọn bộ `cargo test --locked -q` PASS, hai bản `tdq-dispatch.exe` khớp byte 100%.

## P5 — Đồng bộ Plugin, Log `TDQ_LOG=0`, Test Parity & Master Architecture Registry
- [x] **T5.1** (e15m) Đồng bộ Plugin 0-Drift, Mở rộng Parity Tests & Kiểm định `TDQ_LOG=0` / Ngân sách — Test: `python3 -B -m pytest -q tests/test_tdq_queue.py tests/test_team_mode.py tests/test_rust_parity_team.py tests/test_rust_parity_timing_config.py tests/test_agy_v2_budget.py`
  - Req: `§2 #9, §4, §5` · Ngoài phạm vi: `GIỮ NGUYÊN` không bỏ qua test thất bại (chỉ cập nhật assertion `TRAN_SONG_SONG==4` cũ sang `6` kèm test khóa `TDQ_MAX_PARALLEL_BRANCHES=4`)
  - Chạm: `tests/test_tdq_queue.py`, `tests/test_team_mode.py`, `tests/test_rust_parity_team.py`, `tests/test_rust_parity_timing_config.py`, `tests/test_agy_v2_budget.py`
  - Cần: T4.1, T4.2
  - Giao tiếp: Consumes: `check_wave(plan_path, root_dir)`, `tdq-dispatch.exe` | Produces: `parity_suite_pass`
  - Neo & Công cụ: `Edit` trên `tests/test_tdq_queue.py` tại `test_constants_preserved`, `tests/test_team_mode.py` tại `test_sua_file_luat_thi_bi_giu_lai` và `test_tran_la_hang_so_co_chu_thich_nguon`
  - Trước → Sau: Test cũ neo cứng `TRAN_SONG_SONG==4` và chưa kiểm parity `"team"`, Symbol-TCAS, `--reuse`, cache, `TDQ_LOG=0` → Bộ parity Python <-> Rust đầy đủ, `sync_plugin_scripts.py --check` `0 drift`, `0 .pyc`
  - Tiêu chí chấp nhận (EARS): KHI chạy bộ test queue, team, parity Rust/Python và budget trên nhánh hợp nhất, HỆ THỐNG PHẢI PASS `100%`, `sync_plugin_scripts.py --check` `0 drift` và `TDQ_LOG=0` sạch `stderr`
  - Logic cốt lõi: Chạy `sync_plugin_scripts.py`; cập nhật 3 assertion cũ (`TRAN_SONG_SONG == 6`, thêm case `hooks/*.py` + `allow_doc_only_file_luat=false` + `TDQ_MAX_PARALLEL_BRANCHES=4`); bổ sung parity end-to-end Rust vs Python cho `team` config, `wave cap=6`, Symbol-TCAS, check-cache và `--reuse`.
  - Ca góc hiểm & Assert: Giữ nguyên không sót `__pycache__`/`.pyc` trong `plugins/tdq-workflow-agy/` · `assert tdq_team.TRAN_SONG_SONG == 6`

- [x] **T5.2** (e10m) Cập nhật Master Architecture Registry & Xác thực Portal `current` — Test: `.\bin\tdq-dispatch.exe tdq archify status --json`
  - Req: `§2 #9, §5, Q6` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ node không chạm ngoài `team`/`plan`/`hooks`
  - Chạm: `docs/tdq/models/registry/index.json`, `docs/tdq/models/registry/nodes/life_multi_agent.json`, `docs/tdq/models/registry/nodes/rust_cli_team_ledger.json`, `docs/tdq/models/registry/nodes/life_plan_scaffold_detail.json`, `docs/tdq/models/registry/nodes/flow_hooks_gates.json`, `docs/architecture/index.html`, `docs/architecture/manifest.json`
  - Cần: T5.1
  - Giao tiếp: Consumes: `parity_suite_pass` | Produces: `master_registry_current`
  - Neo & Công cụ: `Edit` trên `docs/tdq/models/registry/index.json` tại `life_multi_agent`
  - Trước → Sau: Span AST cũ trước nâng cấp → Đồng bộ lại span & logic mới qua `tdq archify sync-master`, giữ `100%` độ phủ kiến trúc
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq archify status --json` sau mọi chỉnh sửa mã nguồn, HỆ THỐNG PHẢI trả `"status": "current"`, `"gaps": 0`, `"spine_errors": 0`
  - Logic cốt lõi: Cập nhật summary/spans của các node chạm nếu đổi dòng đáng kể, chạy `.\bin\tdq-dispatch.exe tdq archify sync-master`, kiểm `tdq archify status --json`.
  - Ca góc hiểm & Assert: Không để tệp mới tạo (`tests/` thuộc test ignore hoặc module mới nếu có) bị sót coverage · `assert status["status"] == "current" and status["gaps"] == 0`

**Xong P5 khi**: Trọn bộ parity, `sync_plugin_scripts.py --check = 0 drift`, `0 .pyc`, `AGENTS.md <= 2,500 B`, và `tdq archify status --json` đạt `current` (`0 gaps`, `0 spine_errors`).

## Cụm song song
(Chạy song song tối đa `cap=6` nhánh cô lập với `Workspace: branch` khi `dispatch_ready_waves` / `tdq team wave` báo sẵn sàng; worker giữ ấm `waiting` giữa các đợt để giảm `kill` churn.)
- **Đợt 1 (`P1`):** `T1.1` (Python `tdq_config` + `test_team_config.py`) || `T1.2` (Rust `config_cmd.rs`) || `T1.3` (Rust `pre_tool_use.rs` `WORKTREE:`) — `3` task hoàn toàn tách biệt tệp, chạy song song ngay từ đầu.
- **Đợt 2 (`P2` — mở ngay theo cạnh `Cần:`):** `T2.1` (Python `tdq_team.py` Ready-Queue/doc-only/TCAS, chờ `T1.1`) || `T2.2` (Rust `team_cmd.rs`, chờ `T1.2`) || `T2.3` (Rust `plan_cmd.rs`, chờ `T1.2`) || `T2.4` (Skills + `tdq_state.py`/`state_cmd.rs` docs, chờ `T1.3`) — tới `4` luồng chạy song song không cần chờ toàn Đợt 1 nếu nhánh nào xong trước.
- **Đợt 3 (`P3`):** `T3.1` (Python `tdq_team.py` cache & `--reuse`, chờ `T2.1`) || `T3.2` (Rust `team_cmd.rs` cache & `--reuse`, chờ `T2.2`) — `2` nhánh độc lập Python/Rust.
- **Đợt 4 (`P4`):** `T4.1` (Python `tdq_plan_scaffold.py`, chờ `T3.1, T2.3`) || `T4.2` (Build release `tdq-dispatch.exe` + full cargo test, chờ toàn bộ Rust `T1.2, T1.3, T2.3, T2.4, T3.2`) — `2` nhánh chạy song song.
- **Đợt 5 (`P5`):** `T5.1` (Sync plugin, `TDQ_LOG=0`, parity & budget suite, chờ `T4.1, T4.2`) → **Đợt 6:** `T5.2` (Master Architecture Registry `sync-master`, chờ `T5.1`).

## Luật file nóng (một file, nhiều task chạm)
- `plugins/tdq-workflow-agy/scripts/tdq_team.py` & `scripts/tdq_team.py` (`T2.1` → `T3.1`): tuần tự hóa nghiêm ngặt bằng `Cần: T2.1` trong `T3.1`, tách rõ lớp phân công/TCAS/Wave ở `T2.1` với lớp `open/check/merge` Cache + `--reuse` Pool ở `T3.1`.
- `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs` (`T2.2` → `T3.2`): tuần tự hóa nghiêm ngặt bằng `Cần: T2.2` trong `T3.2` để không phát sinh xung đột gộp.
- `bin/tdq-dispatch.exe` & `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`: chỉ duy nhất `T4.2` biên dịch và ghi đè sau khi toàn bộ các task sửa `.rs` (`T1.2, T1.3, T2.2, T2.3, T2.4, T3.2`) đã gộp sạch vào nhánh tích hợp.

## QC Remediation (Round 1 — @qc-tester & @redteam-reviewer)
- [x] **QC1.1** Canonical `file-luat` path normalization (`plugins/*/hooks|rules|skills|agents`, `..` traversal, `\`, case, trim) in Python & Rust
- [x] **QC1.2** Worktree Pool `--reuse` full-section lock + fail-closed `read_pool_unlocked` + strict `_pool/` boundary (Python & Rust) + `cmd_sweep` quarantine & `lenh_kiem` conflict cache-evict parity
- [x] **QC1.3** Harden `pre_tool_use.rs` `has_real_worktree_path` (fenced block skip, real `.is_dir()` + `.git` + canonical `!= workspace_root`) & unconditional `swarm add` `share` block + trimmed/non-empty `Workspace`/`workspace` parsing
- [x] **QC1.4** Rust `cmd_wave` TCAS parity + `plan_cmd.rs` `check_parallel_deltas` same-wave `Produces:` parity + `tdq-config.json` LF + 5 touched Rust functions refactored `<= 50` LOC

## Definition of Done
- [x] Q1 Cấu hình `"team"` & Parity Python ↔ Rust (`tdq_config.py` ↔ `config_cmd.rs`) — `tdq config show --json` Python & `tdq-dispatch.exe` khớp 100% khóa `team` (`max_parallel_branches=6`, `allow_doc_only_file_luat=true`, `tcas_mode="symbol"`, `reuse_check_cache=true`, `worktree_pool_default=false`), env override & clamp `[1, 16]` đúng; `TDQ_LOG=0` im lặng `stderr`; unit/parity test PASS
- [x] Q2 Ready-Queue Scheduler (`cap=6`) & Doc-only `file-luat` — `dispatch_ready_waves` có caller sản xuất trong `tdq_team.py` & `cmd_wave` (`team_cmd.rs`) mở khe xuyên phase khi có `Cần:` tối đa `6` nhánh (lấp ngay slot trống); fallback phase-order giữ nguyên khi thiếu `Cần:`; `100%` doc-only `.md`/`.txt` ngoài `hooks/`/`AGENTS.md`/`CLAUDE.md` được `"giao"`, mọi file code/hook/config giữ `tu_lam` (`file-luat`)
- [x] Q3 Symbol-Level TCAS & Contract-First Plan Validation — Hai task không chung file nhưng chỉ import đọc không bị khóa oan; va chạm chỉ nổ khi trùng `CONTRACT-DELTA:`/`Produces:` ký hiệu công khai (gỡ tỷ lệ khóa giả) hoặc `tcas_mode="import"`; `tdq_plan_scaffold.py` & `plan_cmd.rs` `--check-wave` khớp 100%
- [x] Q4 Cache `check -> merge` & Opt-in Worktree Pool (`--reuse`) — `lenh_hop`/`cmd_merge` bỏ chạy lại `Test:` khi đúng `task_head_sha` post-rebase & `integration_tip_sha` trong TTL `3600s` và **chạy lại 100%** khi SHA đổi/bẩn/hết hạn; `open/merge --reuse` mượn/trả khe sạch dưới `_pool/` không phá 7 trường `docs/tdq/worktrees.json` (`SCHEMA_VERSION=1`), không sót file ignored nhạy cảm và `sweep --clean` dọn sạch trước `phase=qc`
- [x] Q5 Hook `pre_tool_use.rs` `WORKTREE:` + Tài liệu Swarm/Team — Prompt `swarm add` có `workspace:"branch"` KHÔNG bị ép về `"inherit"` khi thiếu dòng `WORKTREE: <path>` thật; trường hợp có `WORKTREE:` thực vẫn ghi đè `"inherit"` (hỗ trợ cả `Workspace`/`workspace`); `share` tiếp tục bị chặn; `swarm-orchestration.md`, `build-quality.md`, `plan-template.md`, `ROW_IMPL_SUBAGENT` cập nhật đủ + `i18n_check.py` `0` lỗi
- [x] Q6 Ngân sách `AGY-Native v2.3.0`, Sync 0-Drift & Master Registry — `AGENTS.md <= 2,500 B`, `always-on <= 5,000 B`, `5` skills, `4` agents; `sync_plugin_scripts.py --check` = `0 drift`; `skills/` & `tdq-config.json` & `tdq-dispatch.exe` khớp 100% plugin <-> root; `0 .pyc`; `tdq archify status --json` = `current` (`0 coverage_gaps`, `0 spine_errors`)
- [x] Q7 Trọn bộ Kiểm thử Python, Rust & Smoke E2E (`muc_qc = full`) — `cargo test --locked -q` PASS (`0 failed`); `py -3 -B -m pytest` trọn bộ PASS (`0 failed`, gồm toàn bộ test mới & test cập nhật `cap=6`); `smoke-e2e --changed` PASS (`< 60s`) và `tdq_meta_gate.py` / `doc_lint.py` `0` vi phạm
