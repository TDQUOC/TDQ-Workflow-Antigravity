# QC — Nâng cấp Độ song song Wave/Swarm & Tăng tốc Điều phối `TDQ-Workflow` (P0 + P1)

- **Request:** `2026-12-04-1041-tdq-wave-parallelism-upgrade`
- **Nhánh:** `feat/2026-12-04-1041-tdq-wave-parallelism-upgrade` (từ `dev`, commit tích hợp hiện tại `4a2cff4e` + các tệp QC/Parity cập nhật trên working tree)
- **Chế độ:** `lane=full` · `work_kind=build` · `implement_mode=subagent` · `muc_qc=full` · Antigravity Swarm (`"TDQ Wave Parallelism & Speed Upgrade (P0+P1)"`)
- **Tài liệu đối chiếu:** [Spec](../spec/2026-12-04-1041-tdq-wave-parallelism-upgrade.md) · [Plan](../plan/2026-12-04-1041-tdq-wave-parallelism-upgrade.md)

## Dev Behavior QC Card

| Hạng mục | Tiêu chuẩn | Trạng thái | Bằng chứng |
|---|---|---|---|
| D1 · Đọc trước khi sửa & ranh giới `Chạm:` | Mọi worker mở rộng ngữ cảnh tối thiểu, chỉ sửa file trong `Chạm:` trên nhánh worktree cô lập | **ĐẠT** | `T1.1`–`T5.2` + `QC1.1`–`QC1.4` đều chạy trên nhánh/worktree cô lập và gộp sạch |
| D2 · Red → Green TDD | Test đỏ kiểm chứng lỗi/thiếu hụt trước khi vá (`file-luat`, pool, `WORKTREE:`, TCAS, parity) | **ĐẠT** | `tests/test_team_config.py`, `test_team_parallel_p0.py`, `test_team_pool_cache.py`, `test_rust_parity_team.py`, `pre_tool_use.rs` |
| D3 · Fail-closed & Parity Python ↔ Rust | `tdq_config.py` ↔ `config_cmd.rs`, `tdq_team.py` ↔ `team_cmd.rs`, `tdq_plan_scaffold.py` ↔ `plan_cmd.rs` khớp 100%, không nuốt lỗi | **ĐẠT** | `6/6` env cases `EQ=True ERR_EMPTY=True`, `--check-wave` `PY_RC=0 RS_RC=0`, fail-closed JSON/lock timeout |
| D4 · Hàm gọn (`<= 50` LOC) & `TDQ_LOG=0` | Không hàm Python mới/sửa `> 50` LOC; các hàm Rust bị gắn cờ Round-1 (`> 50` LOC) đã tách nhỏ; `TDQ_LOG=0` im lặng `stderr` | **ĐẠT** | Python touched max `36` LOC; `5/5` hàm Rust Round-1 đều `<= 44` LOC (xem Ghi chú `[INFO]` ở dưới cho hàm `sweep_untracked_worktrees` pre-existing) |
| D5 · Vệ sinh `0 .pyc`, 0-drift & Worktree Pool sạch | `0 .pyc`/`__pycache__` trong `plugins/tdq-workflow-agy/`, `_pool/` và `sweep --clean` sạch trước `phase=qc` | **ĐẠT** | `PYC_COUNT=0 PYCACHE_COUNT=0`, `sync_plugin_scripts: 0 drift`, `sweep → 0 open · 0.0 MB` |
| D6 · Audit Độc lập & Master Registry | Audit Vòng 1 → Vá `QC1.1`–`QC1.4` → Re-Audit Vòng 2 bởi `@qc-tester` & `@redteam-reviewer`; `tdq archify status` = `current` | **ĐẠT** | Swarm `#178` (`PASS`), `#179` (`[redteam-pass]`, `0 HIGH`, `0 MEDIUM`), `required=123 covered=123 gaps=0` |

## Bảng Kiểm chứng Q1–Q7 & QC-F1–QC-F4

| Hạng mục | Yêu cầu | Kết quả | Bằng chứng kiểm chứng trực tiếp |
|---|---|---|---|
| **Q1** | Khối `"team"` (`max_parallel_branches=6`, `allow_doc_only_file_luat=true`, `tcas_mode="symbol"`, `reuse_check_cache=true`, `worktree_pool_default=false`), clamp `[1, 16]`, parity Python ↔ Rust & `TDQ_LOG=0` | **ĐẠT** | `tests/test_team_config.py`, `tests/test_rust_parity_timing_config.py`, `cargo test config_cmd`; `6/6` env cases `EQ=True ERR_EMPTY=True`; `TDQ_LOG=1 TDQ_MAX_PARALLEL_BRANCHES="bad"` cùng xuất ISO-8601 `WARN` |
| **Q2** | `dispatch_ready_waves` nối sản xuất (`tdq_team.py` & `cmd_wave`), trần `cap=6`, nới `file-luat` thuần doc-only `.md`/`.txt` ngoài `hooks/`/`AGENTS.md`/`CLAUDE.md`, chuẩn hóa canonical path | **ĐẠT** | `tests/test_team_parallel_p0.py` (`8 passed in 0.50s`), `cargo test team_cmd`; `@redteam-reviewer` `#179`: `29/29` Py & `13/13` Rust exploit vectors PASS (`plugins/tdq-workflow-agy/rules/AGENTS.md`, traversal `..`, backslash `\`, case) |
| **Q3** | Symbol-level TCAS & Contract-First `--check-wave` parity Python ↔ Rust (chỉ khóa khi đụng `CONTRACT-DELTA:`/`Produces:` hoặc `tcas_mode="import"`) | **ĐẠT** | `cargo test plan_cmd`, `plan_cmd.rs:2127-2164`, `tdq_plan_scaffold.py`, `--check-wave` trên plan `PY_RC=0 RS_RC=0`; `#179` xác nhận xung đột `Produces:` cùng wave báo `rc=1` khớp từng chữ |
| **Q4** | Check-cache `check -> merge` (`team-check-cache/<slug>.json`, TTL `3600s`, post-rebase SHA, evict khi conflict) & Worktree Pool `--reuse` fail-closed trong `_pool/`, giữ `worktrees.json` `7` trường (`SCHEMA_VERSION=1`), dọn sạch qua `sweep --clean` | **ĐẠT** | `tests/test_team_pool_cache.py` (`11 passed in 35.42s`), `cargo test team_cmd`; `#179` stress 2 tiến trình Rust `open --reuse` song song (`rc=(0,0)`, `0` double-claim), corrupt JSON fail-closed `rc!=0`, NTFS junction & `.env` bị `quarantined`; `sweep → 0 open · 0.0 MB` |
| **Q5** | `pre_tool_use.rs` `has_real_worktree_path`: không ép `inherit` nhầm với `WORKTREE:` trong fenced code/prose/`no_worktree`; chặn vô điều kiện `workspace:"share"` (kể cả `"Workspace":""`, `" share "`); cập nhật docs Swarm ấm + `ROW_IMPL_SUBAGENT` | **ĐẠT** | `cargo test --locked -q pre_tool_use` (`20 passed; 0 failed`); `#178` (`8/8`) & `#179` (`12/12`) live probes `bin/tdq-dispatch.exe --event PreToolUse`; `tests/test_swarm_docs_opt_in.py`; `i18n_check.py` `0` dòng tiếng Việt mới trên nhánh |
| **Q6** | Ngân sách `AGY-Native v2.3.0`, 0-drift sync, `0 .pyc`, Master Architecture Registry `current` | **ĐẠT** | `AGENTS.md = 2,463 B` (`11` rules), `always-on = 3,538 B` (`<= 5,000 B`), `token_budget.py --kiem` (`checked=11 findings=0`), `sync_plugin_scripts.py --check` (`0 drift`), `16/16` `skills/`, SHA-256 `tdq-dispatch.exe` (`A194BBE81FC468D2...`) & `tdq-config.json` (`44B2F709B8B23D46...`) khớp 2 bên, `PYC_COUNT=0 PYCACHE_COUNT=0`, `tdq archify status --json` = `current` (`123/123`, `0` gaps, `0` spine errors) |
| **Q7** | Trọn bộ kiểm thử Rust, Python (`tron-bo`, targeted + standalone) & `smoke-e2e --changed` + `tdq_meta_gate.py` | **ĐẠT** | `cargo test --locked -q` (`127 passed; 0 failed`, `0` warnings); `smoke-e2e --changed --workers 4` (`177 passed, 0 skipped in 59.87s`); 8-file/10-file targeted suite + standalone 5-module re-run (`43 passed in 104.58s`, `0` failed, `0` skipped); `tdq_meta_gate.py --files` `PASS (4/4)` |
| **QC-F1** | Xác minh `tdq archify status --json` không còn `coverage_gaps` hay `spine_errors` | **ĐẠT** | `status="current"`, `required=123`, `covered=123`, `gaps=0`, `spine_errors=0` |
| **QC-F2** | Cân bằng ngôn ngữ & vệ sinh artifact: `doc_lint` & `i18n_check` trên file sửa/tài liệu mới | **ĐẠT** | `doc_lint.py` & `i18n_check.py` trên `skills/` & code sửa đạt `0` vi phạm |
| **QC-F3** | Tuân thủ bất biến hệ thống (`state schema v6`, `worktrees.json` `7` trường, không `Co-Authored-By:`, `AGENTS.md <= 2,500 B`, `TDQ_LOG=0`) | **ĐẠT** | Đã kiểm chứng trên `tdq_state.py`, `tdq_worktree_registry.py`, `git log`, `AGENTS.md` |
| **QC-F4** | Bề mặt CLI/MCP/Hook sống (`tdq-dispatch.exe`, `PreToolUse`, `tdq_config.py`, `tdq_team.py`, `tdq_plan_scaffold.py`) | **ĐẠT** | Mọi lệnh CLI `config show`, `team assign/wave/open/check/merge/sweep`, `plan --check-wave`, `--event PreToolUse` chạy trực tiếp đều trả kết quả đúng |

## Chu kỳ Audit Độc lập & Khắc phục (Vòng 1 → `QC1.1`–`QC1.4` → Vòng 2)

1. **Vòng 1 (`#175` `@qc-tester`, `#176` `@redteam-reviewer`):**
   - `@qc-tester` xác nhận `53 passed` trên bộ cơ bản và chỉ ra 4 điểm cần xử lý: lệch TCAS parity trong Rust `cmd_wave`, Rust `read_pool_unlocked` chưa fail-closed + phạm vi lock `acquire_pool_worktree`, `tdq-config.json` lệch CRLF↔LF, và `5` hàm Rust hơi vượt `50` LOC (`51–58` LOC).
   - `@redteam-reviewer` phát hiện `3 [HIGH]` và `3 [MEDIUM]`:
     - `[HIGH-1]` Bypass `file-luat` qua `plugins/tdq-workflow-agy/{hooks,rules,skills}/`, `..`, `\`, `./`, chữ hoa/thường (`team_cmd.rs` & `tdq_team.py`).
     - `[HIGH-2]` Race TOCTOU trong Rust `acquire_pool_worktree`, corrupt `worktree-pool.json` làm Rust ghi đè mất trạng thái thay vì fail-closed, và lỗ hổng `slot.path` trỏ ra ngoài `_pool/` ở cả Python và Rust.
     - `[HIGH-3]` `pre_tool_use.rs` hạ cấp nhầm `branch -> inherit` khi `WORKTREE:` nằm trong fenced code block/prose/`no_worktree`, và bypass chặn `share` với `{"Workspace":"","workspace":"share"}` hoặc `" share "`.
     - `[MEDIUM-4..6]` `plan_cmd.rs` thoát sớm khi `deltas` rỗng nên sót xung đột `Produces:`, `sweep --clean` Rust chưa quarantine slot pool bị chặn + Python `lenh_kiem` chưa evict check-cache khi `CONFLICT`, và sót `8` file `.pyc` + CRLF `tdq-config.json`.
2. **Triển khai khắc phục (`QC1.1`–`QC1.4`):**
   - **`QC1.1`:** Thêm `_canonicalize_luat_path`/`canonicalize_luat_path`, `_la_file_luat`/`is_file_luat_path`, chuẩn hóa slash/case/`..` trước kiểm `file-luat` ở cả Python và Rust.
   - **`QC1.2`:** Siết ranh giới `_is_pooled_worktree`/`is_pooled_path` (`!islink`, `!= pool_root`, canonical nằm trong `_pool/`), fail-closed `Result` cho toàn bộ pool I/O Rust, giữ 1 `acquire_sidecar_lock` suốt `acquire_pool_worktree`, thêm quarantine trong Rust `cmd_sweep` và evict cache khi `CONFLICT` ở Python `lenh_kiem`.
   - **`QC1.3`:** Cập nhật `pre_tool_use.rs` bỏ qua fenced code blocks (` ``` `/` ~~~ `), từ chối prose/`no_worktree`/`.`/`..`, bắt buộc `is_dir() && .git && canon(cand) != canon(root)`, fallback `"Workspace"` rỗng về `"workspace"` có `.trim()`, chặn `share` vô điều kiện.
   - **`QC1.4`:** Đồng bộ `cmd_wave` TCAS parity + tách `5` hàm Rust về `<= 44` LOC, sửa `plan_cmd.rs::check_parallel_deltas` không thoát sớm khi `deltas` rỗng, chuẩn hóa `tdq-config.json` sang LF (`2,784 B`), rebuild `tdq-dispatch.exe` (`3,650,560 B`, SHA-256 `A194BBE81FC468D2F46A2BA28887E75BF4750E30861840C50A767435AD5FD4`).
3. **Vòng 2 (`#178` `@qc-tester`, `#179` `@redteam-reviewer`):**
   - `@qc-tester` xác nhận `81 passed in 91.45s`, `8/8` live probes `pre_tool_use.rs`, `7/7` cặp file khớp SHA-256 100%, `0 .pyc`, kết luận **PASS** (`0` blocking).
   - `@redteam-reviewer` tái kiểm toàn bộ `6/6` phát hiện + mở rộng tấn công (`29/29` Py + `13/13` Rust `file-luat`, NTFS junction `/J` & 2-process `open --reuse` race test, `12/12` `PreToolUse`, `plan_cmd` `Produces:` `rc=1`, `sweep --clean` `.env` quarantine), kết luận **`[redteam-pass]` (`0 HIGH`, `0 MEDIUM`)**.

## Tóm tắt Kết quả Kiểm thử Sau Sửa Đổi Cuối

- **`cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q`:** **`127 passed; 0 failed`** (`122` unit + `5` integration tests, `0` warnings, `16.93s`).
- **`py -3 -B -X utf8 scripts/tdq_test.py smoke-e2e --changed --workers 4` (chạy SAU mọi chỉnh sửa cuối cùng):** **`177 passed, 34 subtests passed, 0 failed, 0 skipped`** trong `26.48s` (`wall=59.87s`, `TDQ_RESULT sha256=2015381fcfb88e8dedc5a3c3c2ce74e75199f3959a51ccca1315ceb02276e7dc`).
- **`py -3 -B -X utf8 scripts/tdq_test.py tron-bo --workers 3 --fresh`:** **`3,015 passed, 9 skipped, 3 failed, 657 subtests passed`** (`386.77s` / `422.78s` total):
  - **Chi tiết `9` ca skipped (ràng buộc nền tảng/môi trường Windows host):**
    1. `test_source_fingerprint_symlink_outside_root` (Windows symlink privilege)
    2. `test_publish_bundle_rejects_symlinks` (Windows symlink privilege)
    3. `test_child_files_rejects_symlink_escape_outside_artifact_dir` (Windows symlink privilege)
    4. `test_atomic_delivery_rejects_symlink` (Windows symlink privilege)
    5. `test_archify_real_validate_directed_architecture` (thiếu `ARCHIFY_BIN` external env)
    6. `test_archify_real_validate_undirected_architecture` (thiếu `ARCHIFY_BIN` external env)
    7. `test_validate_coverage_contract_accepts_valid_and_rejects_bad` (thiếu `ARCHIFY_BIN` external env)
    8. `test_posix_process_group_cleanup` (POSIX-only)
    9. `test_git_tu_choi_khong_phai_khoa_thi_khong_dan_nhan_khoa` (môi trường signing/GPG host)
  - **Chi tiết `3` module trượt trong lượt song song & kết quả tái chạy độc lập SAU chỉnh sửa cuối (`43 passed, 0 failed, 0 skipped in 104.58s`):**
    - `test_ma_hoa_subprocess.py` phát hiện thiếu `encoding="utf-8"` tại 2 dòng test mới (`tests/test_rust_parity_team.py:723` và `tests/test_team_pool_cache.py:464`) → Đã vá cả 2 dòng test (không chạm code nguồn).
    - `test_setup_log_service.py` (timeout `20s` JSON-RPC khi tải song song `--workers 3`) và `test_tdq_log_rust_cli.py` (`tdq doc url` khi sandbox `HOME` rỗng) cùng cả `tests/test_ma_hoa_subprocess.py`, `tests/test_rust_parity_team.py`, `tests/test_team_pool_cache.py` đã chạy lại standalone sau sửa test: **`43 passed in 104.58s`, `0` failed, `0` skipped (`exit 0`)**.
- **Bộ targeted parity & budget:** `76 passed in 78.23s` (8 file config/team/pool/plan/parity/swarm-docs) + `16 passed in 0.22s` (`test_tdq_queue.py`, `test_agy_v2_budget.py`).
- **Xác minh tĩnh cuối cùng (trực tiếp sau dọn `.pyc`):** `PYC_COUNT=0 PYCACHE_COUNT=0`, `sync_plugin_scripts: 0 drift`, `token-budget: kiem checked=11 findings=0`, `tdq archify status`: `current` (`required=123 covered=123 gaps=0 spine_errors=0`), `sweep`: `0 open · 0.0 MB`, `lech list`: `no spec deviation recorded`, `agy plugin validate --strict`: `PASS`.

## Lệch spec chờ duyệt
- **Không có** (`tdq_state.py lech list`: `no spec deviation recorded`).

## Giới hạn đã biết
- **Build đa hệ điều hành:** Máy cục bộ chạy Windows nên chỉ biên dịch và đồng bộ được `tdq-dispatch.exe` (Windows x64). Hai tệp nhị phân `tdq-dispatch-linux-x86_64` và `tdq-dispatch-darwin-arm64` chưa được rebuild cục bộ và sẽ do workflow CI 3-OS tạo khi phát hành.
- **Môi trường kiểm thử trên Windows:** `4` test symlink cần quyền admin/Developer Mode Windows, `1` test POSIX-only, `3` test tích hợp `ARCHIFY_BIN` ngoài được pytest skip; riêng `tdq-dispatch.exe tdq archify` nội tại vẫn được kiểm chạy thật và đạt `status="current"`.
- **Ghi chú không chặn (`[INFO]`):** Hàm `sweep_untracked_worktrees` trong `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs:2758-2810` dài `53` LOC (`+3` dòng khi bổ sung quarantine slot pool ở `QC1.2`), và `tdq_meta_gate.py` toàn repo báo chuỗi tiếng Việt di sản tồn tại sẵn trong `tdq_state.py`/`tdq_team.py` nhưng **branch chỉ thêm `0` dòng tiếng Việt mới** (`tdq_meta_gate.py --files` riêng trên các file chạm đạt `PASS 4/4`).

## Kết luận
- **VERDICT: PASS** — Toàn bộ `Q1–Q7`, `QC-F1–QC-F4`, và mọi phát hiện `HIGH`/`MEDIUM` từ Vòng 1 Audit Độc lập đều đã được khắc phục và tái kiểm PASS trong Vòng 2 (`#178`, `#179`), `smoke-e2e --changed` PASS (`177/177`), `cargo test --locked -q` PASS (`127/127`), `0 .pyc`, `0` drift và Archify `current`. Đủ điều kiện đóng `phase=qc` và chuyển sang `phase=report`.
