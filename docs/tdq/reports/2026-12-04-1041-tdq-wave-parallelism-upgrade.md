# REPORT — Nâng cấp Độ song song Wave/Swarm & Tăng tốc Điều phối TDQ-Workflow (P0 + P1)

- **Ngày:** 2026-12-04
- **Request:** 2026-12-04-1041-tdq-wave-parallelism-upgrade
- **Nhánh:** feat/2026-12-04-1041-tdq-wave-parallelism-upgrade (từ gốc dev)
- **Tài liệu liên quan:** [Spec](../spec/2026-12-04-1041-tdq-wave-parallelism-upgrade.md), [Plan](../plan/2026-12-04-1041-tdq-wave-parallelism-upgrade.md), [Báo cáo QC](../qc/2026-12-04-1041-tdq-wave-parallelism-upgrade.md), [RCA gốc](./2026-12-03-2228-swarm-wave-parallelism-rca.md), [Sơ đồ kiến trúc tương tác](./2026-12-04-1041-tdq-wave-parallelism-upgrade.html)

> **Tóm tắt dễ hiểu:** Hệ thống điều phối đã tháo tám điểm nghẽn để chạy song song tối đa 6 nhánh liên tục thay vì kẹt ở mức 4. Cả 13 hạng mục nâng cấp và 4 đợt vá bảo mật đã vượt qua hai vòng kiểm định độc lập với 177 bài kiểm tra tự động đạt.

## 1. Trước request

- Mỗi đợt điều phối bị chặn cứng ở mức bốn luồng và phải đợi xong cả đợt mới được mở tiếp.
- Phần lớn tác vụ thuần tài liệu vẫn bị giữ lại cho người điều phối tự sửa, khiến tổng độ song song thực tế sụt giảm mạnh.
- Chỉ cần hai module có nhập đọc lẫn nhau là bị khóa tuần tự dù không hề sửa chung hợp đồng công khai.
- Khi kiểm tra rồi gộp nhánh phải chạy lại y hệt bài kiểm thử vừa xong, đồng thời tạo rồi xóa thư mục làm việc mới liên tục.
- Bộ lọc kiểm soát lệnh dễ hiểu nhầm chữ khóa trong chú thích, còn quy trình bảng tin thường xóa tác tử quá sớm thay vì giữ ngủ chờ.

## 2. Sau request và Kết quả

- Bộ lập lịch hàng đợi sẵn sàng đã được đấu nối đồng bộ trên cả Python lẫn Rust với trần cấu hình động ở mức sáu luồng tự lấp khe trống.
- Tác vụ thuần tài liệu ngoài các thư mục nhạy cảm được mở khóa giao cho tác tử, kèm chuẩn hóa đường dẫn chống vượt rào tuyệt đối.
- Bộ phát hiện xung đột chuyển sang mức ký hiệu công khai và kiểm hợp đồng sớm ngay khi dựng kế hoạch để gỡ toàn bộ khóa giả.
- Lệnh gộp tái sử dụng kết quả kiểm thử cùng trạng thái sau rebase trong một giờ và hỗ trợ mượn trả khe làm việc sạch tùy chọn.
- Bộ lọc lệnh chỉ chuyển về thư mục gốc khi thật sự thấy thư mục nhánh hợp lệ trên đĩa, chặn tuyệt đối chế độ chia sẻ gây nhiễu.

```mermaid
flowchart LR
  C["Cau hinh 6 luong & Doc-only"] --> R["Hang doi san sang"]
  T["TCAS ky hieu & Hop dong"] --> R
  R --> W["Thu muc lam viec & Pool"]
  W --> K["Bo nho dem sau rebase"]
  K --> M["Gop nhanh & Swarm am"]
```

**Kết quả nổi bật:**

- Hoàn tất toàn bộ 13 đầu việc kỹ thuật và 4 đầu việc vá an toàn qua hai vòng đánh giá độc lập mà không phát sinh sai lệch thiết kế.
- Bộ kiểm tra Rust đạt 127 trường hợp, bộ thay đổi đầu cuối đạt 177 trường hợp với 0 lỗi và chỉ mục kiến trúc giữ trạng thái khớp 100 phần trăm.
- Hai bên Python và Rust khớp hoàn toàn từ cấu hình, hàng đợi, kiểm định kế hoạch đến tệp tin nhị phân phát hành trên Windows.

---

## 3. Đã test gì

- **Kiểm thử Rust trọn bộ (`cargo test --locked -q`):** `hooks/rust/tdq-dispatch/Cargo.toml` — bao gồm `config_cmd`, `pre_tool_use`, `team_cmd`, `plan_cmd`, `state_cmd` và integration tests.
- **Kiểm thử Smoke E2E trên vùng thay đổi (`smoke-e2e --changed --workers 4`):** `py -3 -B -X utf8 scripts/tdq_test.py smoke-e2e --changed --workers 4` chạy sau chỉnh sửa cuối cùng.
- **Kiểm thử Python trọn bộ & tái chạy standalone (`tron-bo --workers 3 --fresh` + standalone 5 module):** `py -3 -B -X utf8 scripts/tdq_test.py tron-bo --workers 3 --fresh` và chạy độc lập 5 module (`tests/test_ma_hoa_subprocess.py`, `tests/test_setup_log_service.py`, `tests/test_tdq_log_rust_cli.py`, `tests/test_rust_parity_team.py`, `tests/test_team_pool_cache.py`) sau khi bổ sung `encoding="utf-8"` ở 2 dòng test.
- **Bộ parity, cấu hình, P0/P1 & ngân sách:** `tests/test_team_config.py`, `tests/test_team_parallel_p0.py`, `tests/test_team_pool_cache.py`, `tests/test_plan_scaffold.py`, `tests/test_rust_parity_team.py`, `tests/test_rust_parity_timing_config.py`, `tests/test_rust_parity_archify_plan.py`, `tests/test_swarm_docs_opt_in.py`, `tests/test_tdq_queue.py`, `tests/test_agy_v2_budget.py`.
- **Audit độc lập Round 1 & Round 2 (`@qc-tester` `#175`/`#178`, `@redteam-reviewer` `#176`/`#179`):** Kiểm tra `29` vector Python & `13` vector Rust `file-luat`, tấn công symlink/NTFS junction & race condition 2 tiến trình `open --reuse`, `12` live probes `bin/tdq-dispatch.exe --event PreToolUse`, corrupt JSON fail-closed, `.env` preservation trong `_pool/`.
- **Parity CLI sống, ngân sách, sync & Archify:** So khớp `6/6` biến môi trường `tdq_config.py` ↔ `tdq-dispatch.exe tdq config show --json` (`TDQ_LOG=0` vs `TDQ_LOG=1`), `tdq_plan_scaffold.py --check-wave` ↔ `tdq-dispatch.exe tdq plan --check-wave`, `sync_plugin_scripts.py --check`, `token_budget.py --kiem`, `i18n_check.py`, `tdq_meta_gate.py --files`, `agy plugin validate --strict`, `tdq archify sync-master` + `status --json`, `tdq_team.py sweep --clean`, kiểm tra `0 .pyc`.

## 4. Kết quả test

- **`cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q`:** **127 passed; 0 failed** (`122` unit + `5` integration, `0` warnings, `16.93s`).
- **`smoke-e2e --changed --workers 4` (sau mọi chỉnh sửa cuối):** **177 passed, 34 subtests passed, 0 failed, 0 skipped** trong `26.48s` (`wall=59.87s`, `TDQ_RESULT sha256=2015381fcfb88e8dedc5a3c3c2ce74e75199f3959a51ccca1315ceb02276e7dc`).
- **Tái chạy standalone 5 module sau sửa cuối (`encoding="utf-8"` trong test):** **43 passed in 104.58s, 0 failed, 0 skipped**.
- **Chạy trọn bộ `tron-bo --workers 3 --fresh` (trước sửa 2 dòng test `encoding="utf-8"`):** `3,015 passed, 9 skipped, 3 failed, 657 subtests passed` (`386.77s` / `422.78s`):
  - `9` ca skipped do môi trường Windows host (`4` symlink privilege: `test_source_fingerprint_symlink_outside_root`, `test_publish_bundle_rejects_symlinks`, `test_child_files_rejects_symlink_escape_outside_artifact_dir`, `test_atomic_delivery_rejects_symlink`; `3` thiếu `ARCHIFY_BIN`: `test_archify_real_validate_directed_architecture`, `test_archify_real_validate_undirected_architecture`, `test_validate_coverage_contract_accepts_valid_and_rejects_bad`; `1` POSIX-only: `test_posix_process_group_cleanup`; `1` signing/GPG: `test_git_tu_choi_khong_phai_khoa_thi_khong_dan_nhan_khoa`).
  - `3` module trượt ở lượt song song (`test_ma_hoa_subprocess.py` phát hiện thiếu `encoding="utf-8"` tại `tests/test_rust_parity_team.py:723` và `tests/test_team_pool_cache.py:464`; `test_setup_log_service.py` timeout `20s` khi tải song song `--workers 3`; `test_tdq_log_rust_cli.py` do sandbox `HOME` rỗng) đều đã PASS trong lần tái chạy standalone `43 passed` trên.
- **Bộ parity/unit đích & ngân sách:** `76 passed in 78.23s` + `16 passed in 0.22s`.
- **Parity sống & kiểm tĩnh cuối:** `6/6` env cases `EQ=True ERR_EMPTY=True`; `--check-wave` `PY_RC=0 RS_RC=0`; `7/7` cặp root↔plugin khớp SHA-256 (`tdq-dispatch.exe` `3,650,560 B`, `A194BBE81FC468D2F46A2BA28887E75BF4750E30861840C50A767435AD5FD4`; `tdq-config.json` LF `2,784 B`, `44B2F709B8B23D463195E99A8D9C431411D8A31AED228F2DC1C3AA35C4EBA12A`); `sync_plugin_scripts: 0 drift`; `token-budget: kiem checked=11 findings=0`; `AGENTS.md = 2,463 B` (`always-on = 3,538 B`); `PYC_COUNT=0 PYCACHE_COUNT=0`; `tdq archify status`: `current` (`required=123 covered=123 gaps=0 spine_errors=0`); `sweep`: `0 open · 0.0 MB`.

### Giới hạn
- **Biên dịch Rust đa nền tảng:** Nhị phân phát hành chỉ mới biên dịch và kiểm chứng trên Windows (`tdq-dispatch.exe`); hai nhị phân `tdq-dispatch-linux-x86_64` và `tdq-dispatch-darwin-arm64` giữ nguyên để quy trình CI 3-OS tạo lại khi phát hành.
- **Lưu ý bảo trì (`[INFO]`):** Hàm `sweep_untracked_worktrees` (`hooks/rust/tdq-dispatch/src/cli/team_cmd.rs:2758-2810`) dài `53` dòng (`+3` dòng từ quarantine slot pool ở `QC1.2`), không chặn QC vì `5/5` hàm bị gắn cờ Round-1 đã thu gọn về `<= 44` LOC.

### Lệch spec chờ duyệt
- **Không có** (`tdq_state.py lech list`: `no spec deviation recorded`).

### Tình trạng Git
- **Chưa commit:** Toàn bộ thay đổi đang nằm sạch trên nhánh `feat/2026-12-04-1041-tdq-wave-parallelism-upgrade` tách từ `dev` (`80 files changed, 6025 insertions(+), 1514 deletions(-)` so với `dev`), sẵn sàng chờ người dùng xác nhận ở Cổng Commit.

## Chi tiết kỹ thuật

### Bảng Kiến trúc Trước vs Sau (8 Trụ cột P0 + P1)

| Hạng mục | Trước nâng cấp | Sau nâng cấp | Tệp tin chính |
|---|---|---|---|
| **1. Khối `"team"` & Env Overrides** | `TRAN_SONG_SONG=4` hardcode, thiếu mục `"team"` | Khối `"team"` (`cap=6`, `allow_doc_only_file_luat=true`, `tcas_mode="symbol"`, `reuse_check_cache=true`, `worktree_pool_default=false`), clamp `[1, 16]` + parity Rust `load_team_config` | `tdq-config.json`, `tdq_config.py`, `config_cmd.rs` |
| **2. Ready-Queue Scheduler (`cap=6`)** | `dispatch_ready_waves` bỏ hoang `0` caller; barrier đợi hết cả phase | Nối `dispatch_ready_waves` vào `tdq_team.py::lenh_cum` & `team_cmd.rs::cmd_wave`, tự nạp khe trống tới `cap`; giữ fallback phase-order khi thiếu `Cần:` | `tdq_team.py`, `team_cmd.rs` |
| **3. Doc-Only `file-luat` & Canonical Guard** | Chặn mọi tiền tố `TIEN_TO_FILE_LUAT`, `61.3%` task bị giữ `tu_lam` | Mở khóa `.md`/`.txt` thuần tài liệu ngoài `hooks/`/`AGENTS.md`/`CLAUDE.md`/`hooks.json`; chuẩn hóa `canonicalize_luat_path` chống `..`/`\`/case/plugin-path (`QC1.1`) | `tdq_team.py`, `team_cmd.rs` |
| **4. Symbol-Level TCAS & Contract-First** | Khóa mọi cặp có import đọc thụ động (`27.9%` khóa giả) | Mặc định `tcas_mode="symbol"` chỉ khóa khi chạm `CONTRACT-DELTA:`/`Produces:` hoặc `import *`; `plan_cmd.rs` & `tdq_plan_scaffold.py --check-wave` kiểm trùng `Produces:` ngay cả khi `deltas` rỗng (`QC1.4`) | `tdq_team.py`, `team_cmd.rs`, `tdq_plan_scaffold.py`, `plan_cmd.rs` |
| **5. Check-Cache (`check -> merge`)** | `lenh_hop`/`cmd_merge` chạy lại `Test:` giống hệt sau `lenh_kiem`/`cmd_check` | Ghi `.tdq-runtime/team-check-cache/<slug>.json` (TTL `3600s`, post-rebase SHA + tip + trimmed `test_cmd_sha`), evict ngay khi `CONFLICT`/dirty (`QC1.2`) | `tdq_team.py`, `team_cmd.rs` |
| **6. Opt-In Worktree Pool (`--reuse`)** | Tạo mới & xóa worktree liên tục (`79.6%–96.7%` churn) | Mượn/trả khe sạch dưới `_pool/` via `--reuse`; fail-closed JSON/lock, chặn symlink escape/NTFS junction, giữ 7 trường `worktrees.json`, dọn sạch trong `sweep --clean` (`QC1.2`) | `tdq_team.py`, `team_cmd.rs` |
| **7. Hook `pre_tool_use.rs` & Chặn `share`** | `prompt.contains("WORKTREE:")` khớp giả ép `branch -> inherit`; kẽ hở `"Workspace":""` bypass `share` | Bỏ qua fenced blocks (` ``` `/` ~~~ `), prose/`no_worktree`; đòi `is_dir() && .git && canon(cand) != canon(root)`; fallback `"Workspace"` rỗng về `"workspace"` và chặn `share` vô điều kiện (`QC1.3`) | `pre_tool_use.rs` |
| **8. Swarm ấm, Đồng bộ Plugin & Master Registry** | Chưa chuẩn hóa giữ `waiting` + P2P `#seq` & `cap=6` trong hướng dẫn | Cập nhật `swarm-orchestration.md`, `build-quality.md`, `plan-template.md`, `ROW_IMPL_SUBAGENT`, `session_start.rs`; đồng bộ `0` drift & `tdq archify status` = `current` (`123/123`) | `skills/*`, `state_cmd.rs`, `session_start.rs`, `docs/architecture/*` |

### Tài liệu & Chỉ mục Kiến trúc
- **Spec:** [docs/tdq/spec/2026-12-04-1041-tdq-wave-parallelism-upgrade.md](../spec/2026-12-04-1041-tdq-wave-parallelism-upgrade.md)
- **Plan (HOÀN THÀNH `Q1–Q7`):** [docs/tdq/plan/2026-12-04-1041-tdq-wave-parallelism-upgrade.md](../plan/2026-12-04-1041-tdq-wave-parallelism-upgrade.md)
- **QC Report (`PASS`):** [docs/tdq/qc/2026-12-04-1041-tdq-wave-parallelism-upgrade.md](../qc/2026-12-04-1041-tdq-wave-parallelism-upgrade.md)
- **Archify Drilldown JSON & HTML:** [report-drilldown.json](../artifacts/2026-12-04-1041-tdq-wave-parallelism-upgrade/report-drilldown.json) · [HTML Drilldown](./2026-12-04-1041-tdq-wave-parallelism-upgrade.html) · [Master Architecture Portal](../../architecture/index.html)

## Thời gian

Request `2026-12-04-1041-tdq-wave-parallelism-upgrade` · lane full · opened at 2026-12-04T10:41:29+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| idle | 1s | — [partial] | 1s [partial] | — [unavailable] | 1s [partial] | 0s [partial] | 1 |
| analyze | 16 min | — [partial] | 3 min [partial] | — [unavailable] | 3 min [partial] | 13 min [partial] | 1 |
| spec | 15 min | — [partial] | 3 min [partial] | — [unavailable] | 3 min [partial] | 12 min [partial] | 1 |
| plan | 6 min | — [partial] | 2 min [partial] | — [unavailable] | 2 min [partial] | 4 min [partial] | 1 |
| implement | 43 min | — [partial] | 15 min [partial] | — [unavailable] | 15 min [partial] | 27 min [partial] | 1 |
| qc | 42 min | — [partial] | 14 min [partial] | — [unavailable] | 14 min [partial] | 28 min [partial] | 1 |
| report | 1s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| Total | 2h 02min | — [partial] | 38 min [partial] | — [unavailable] | 38 min [partial] | 1h 24min [partial] |  |

Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
- api_request_seconds: missing_pairs,unreadable_or_uncertain_source;no_confirmed_span_in_window
- tool_call_seconds: unreadable_or_uncertain_source
- background_job_seconds: schema_has_no_confirmed_lifecycle
- observed_union_seconds: missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
- unattributed_seconds: wall_minus_observed_union;missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source

## Agent Role Telemetry

| Role | Runs | First pass | Rate | Retries | Avg elapsed | Models |
|---|---|---|---|---|---|---|
| self | 7 | 7 | 100% | 0 | — | — |
| tdq-qc-tester | 6 | 6 | 100% | 0 | — | — |
| tdq-implementer | 2 | 2 | 100% | 0 | — | — |

## Thân PR (soạn sẵn)

- **Tiêu đề PR:** `feat(team): upgrade wave parallelism P0+P1 (ready-queue cap=6, symbol-TCAS, check-cache, --reuse pool, hook fix)`
- **Nhánh:** `feat/2026-12-04-1041-tdq-wave-parallelism-upgrade` → `dev`
- **Tóm tắt thay đổi:**
  - Nâng cấp cấu hình `"team"` đồng bộ Python ↔ Rust (`max_parallel_branches=6`, `allow_doc_only_file_luat=true`, `tcas_mode="symbol"`, `reuse_check_cache=true`, `worktree_pool_default=false`) kèm clamp `[1, 16]` và `TDQ_LOG=0` sạch `stderr`.
  - Đấu nối Ready-Queue scheduler (`dispatch_ready_waves` / `cmd_wave`) tối đa `6` nhánh tự nạp khe trống, nới doc-only `file-luat` có chuẩn hóa canonical chống bypass, chuyển TCAS mặc định sang ký hiệu công khai & Contract-First `--check-wave`.
  - Thêm check-cache `check -> merge` hậu rebase (TTL `3600s`, fail-closed) và Worktree Pool `--reuse` giới hạn chặt trong `_pool/` với `acquire_sidecar_lock`.
  - Vá parser `WORKTREE:` và chặn vô điều kiện `workspace:"share"` trong `pre_tool_use.rs`; cập nhật hướng dẫn Swarm ấm, đồng bộ 0-drift `plugins/tdq-workflow-agy/`, rebuild `tdq-dispatch.exe` và cập nhật Master Architecture Registry (`123/123` `current`).
- **Xác minh:** `cargo test --locked -q` (`127/127`), `smoke-e2e --changed --workers 4` (`177/177`), standalone 5-module suite (`43/43`), Round-2 `@qc-tester` & `@redteam-reviewer` (`PASS`, `0 HIGH`/`0 MEDIUM`), `sync_plugin_scripts --check` (`0 drift`), `token_budget --kiem` (`0 findings`), `0 .pyc`, `tdq archify status` (`current`).
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-04-1041-tdq-wave-parallelism-upgrade.manifest.json -->
<!-- manifest_digest: a902b9dc852d10d4c13772d6f7016d52d1eeb07784c7338edb00dec4e0604332 -->
<!-- tdq-archify-binding:end -->