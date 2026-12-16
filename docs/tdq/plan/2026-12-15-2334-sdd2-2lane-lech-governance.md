# PLAN — Nâng cấp SDD 2.0 Quản trị Lệch Spec 2 Làn, Backup Hub Cô lập & Báo Tiến độ Trực tiếp

Ngày: 2026-12-16 · Spec: ../spec/2026-12-15-2334-sdd2-2lane-lech-governance.md (bản 1.1, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: main — Đề xuất chạy trực tiếp luồng chính (`tdq team assign`: `6/9` task chạm `hooks/`/`scripts/`/`mcp` giữ lại cho leader & va chạm wildcard `state_cmd` ở Wave 2; `tdq bench mo-phong`: `main` `103.0m` vs `subagent` `118.5m`, nhanh hơn `15.5m`) (MẶC ĐỊNH lúc duyệt nếu user không đổi; user được đổi qua `--mode`)
Trạng thái plan: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Kế hoạch chia thành bốn đợt từ lõi phân loại phạm vi đến các cổng kiểm soát, công cụ sao lưu cô lập và đóng gói đa hệ điều hành. Đợt đầu xây nền tảng lọc bốn tầng và cơ chế báo tiến độ mỗi khi đánh dấu kế hoạch. Đợt hai chạy song song ba nhánh tách biệt hoàn toàn về tệp nguồn. Hai đợt cuối hoàn thiện quy chuẩn, dựng đủ bốn bản chạy Rust, kiểm chứng trên ba hệ điều hành và chốt toàn bộ bài kiểm thử bắt buộc.

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> User được đổi `model` / `effort` lúc duyệt (`inherit` cho implementer/QC/planner; `flash` nếu mở thêm explorer chỉ đọc; không bật Swarm theo quy tắc người dùng).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `plan` | Planner / Verifier | `inherit` | `xhigh` | Kiểm tra DAG, hợp đồng §3c và đối chiếu 1-1 `§1c` trước khi duyệt |
| `implement` | Luồng chính (`main`, hoặc `subagent` `Workspace: branch` nếu user chọn `--mode subagent`) | `inherit` | `xhigh` | `6/9` task `file-luat`/`mcp` tối ưu nhất khi thi công trực tiếp theo DAG |
| `qc / report` | `tdq-qc-tester`, `tdq-reviewer` | `inherit` | `xhigh` | Kiểm định độc lập `muc_qc=ultra`, đa HĐH và dừng tại nhánh `feat/` (`4A`) |

## Thiết kế Trước vs Sau
Đối chiếu bản xem trước kiến trúc đã duyệt: chuyển từ danh sách lệch chuẩn gom chung sang phân loại bốn tầng có nhật ký cảnh báo riêng, sao lưu cô lập một tệp và phát xung tiến độ tức thì mỗi lần đánh dấu công việc.

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Tuân thủ Hiến chương `K-1..K-5` (`docs/kien-truc.md`: parity Rust/Python, Single-Writer `tdq state` không để `tdq verify` ghi `state.json`, giữ `schema_version = 6` và `hooks.json` 3 events / 5 entries, hàm `<= 50` LOC, `TDQ_LOG=0/1`, `build-quality.md <= 3,500` token, `i18n_check.py`, cập nhật Archify Master Registry).

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `classify_scope_path`, `CORE_HUB_FILES` (`39`), `extract_paths_from_scope_line`, `parse_plan_tick_marks` | `storage.rs`, `scripts/tdq_verify.py` (`T1.1`) | `T1.2`, `T2.1`, `T2.2`, `T2.3` |
| `entry_core_value` & `verify_ledger_against_state_and_plan` (`fallback_cmd_sha256`) | `storage.rs`, `scripts/tdq_verify.py` (`T1.1`) | `T2.1` (`gates.rs`), `T2.3` (`approve.rs`, `verify_cmd.rs`) |
| `is_protected_state_norm`, `segment_mutates_protected_tdq`, `[TDQ:PROGRESS]` `allow_inject` & `inject_steps` `extend` | `guards.rs`, `mod.rs`, `swarm_scope.rs`, `v2_policy.rs` (`T1.2`) | `pre_tool_use/tests.rs`, `T3.1`, `T4.1` |
| `scope-warnings.jsonl` (9 khóa), `check_report_ledger_gate` 4 đk & `format_plan_tick_progress_note` | `gates.rs`, `schema.rs`, `tdq_state_{gates,io,render}.py` (`T2.1`) | `T3.1`, `tests/test_state_plan_v2_gate.py`, `tests/test_plan_tick.py` |
| `cmd_lech_add` (`--kind hub_scope`/`--ledger-id`/`--waiver-kind`), `hub-backup` (`GIT_INDEX_FILE`), `lech bac` | `lifecycle.rs`, `tdq_state_lifecycle.py` (`T2.2`) | `state_cmd/tests.rs`, `tests/test_rust_dispatch_parity.py` |
| `extract_plan_dry_check_entries`, `pub strip_env_and_uv_prefix`, `--waiver` `fallback_receipt` (`K-2`) | `plan_cmd.rs`, `verify_cmd.rs`, `approve.rs`, `tdq_plan_scaffold.py` (`T2.3`) | `tests/test_sdd2_p0_guards.py`, `T3.1` |
| Quy tắc báo tiến độ `build-quality.md`, `token-budget.json`, đồng bộ script/bundle & `4/4` OS binaries | `skills/tdq-deep/references/build-quality.md`, `tools/build_agy_plugin.py` (`T3.1`, `T3.2`) | `T4.1`, `T4.2` |

## P1 — Lõi Phân loại 4 Tầng, 39 Hubs, Chống Giả Mạo & PreToolUse Tiến độ
- [x] **T1.1** (e14m) Chuẩn hóa bộ phân loại 4 tầng, `39` `CORE_HUB_FILES`, 7 lớp chống giả mạo, trích tệp gốc, tách `(id, mark)` & niêm phong `fallback_cmd_sha256` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked storage && .venv/bin/python -B -X utf8 -m pytest -q tests/test_sdd2_2lane_classification.py tests/test_sdd2_p1_ledger.py`
  - Req: `§1c#M1, §1c#M2` · Ngoài phạm vi: `GIỮ NGUYÊN` chữ ký 1 tham số `extract_plan_ledger_spec` và giữ `./src/../src/a.py` -> `allow`
  - Chạm: `hooks/rust/tdq-dispatch/src/storage.rs`, `scripts/tdq_verify.py`, `tests/test_sdd2_p1_ledger.py`
  - Sinh ra: `tests/test_sdd2_2lane_classification.py`
  - Cần: Không
  - Giao tiếp: Consumes: `rel_path`, `plan_text`, `git_ls_files` | Produces: `classify_scope_path`, `CORE_HUB_FILES` (`39`), `SpecLedgerEntry` mở rộng, `extract_paths_from_scope_line`, `parse_plan_tick_marks`
  - Neo & Công cụ: Edit `storage.rs` tại `CORE_HUB_FILES` (`:1760`), `SpecLedgerEntry` (`:1787`), `entry_core_value` (`:2589`), `resolve_rel_within_workspace` (`:2706`), `verify_ledger_against_state_and_plan` (`:2756`), `read_plan_allowed_files_for_guard` (`:2798`), `iter_plan_tasks_and_dod` (`:2462`), `is_core_hub_file` (`:2944`) và `scripts/tdq_verify.py`
  - Trước → Sau: `11` Hubs, thiếu kiểm symlink/`mod.rs` comment/Linux lowercase Tier 2a, bỏ qua `## QC vòng N` và thiếu trường dự phòng → phân loại 4 tầng (`Resolve+Fold -> Tier 0 -> Tier 3 -> Tier 2a -> Tier 1 -> Tier 2b/2c/2d -> Tier 4`) đồng nhất Rust/Python
  - Tiêu chí chấp nhận (EARS): KHI phân loại tệp ở bất kỳ HĐH nào, HỆ THỐNG PHẢI chạy `resolve_rel_within_workspace` trước chặn `..` thoát kho, lọc symlink/comment `mod.rs`/`.LOG`/`.sh`, hợp nhất tối đa `10` tệp phi-Hub `## QC vòng N` ở `read_plan_allowed_files_for_guard` khi `qc` và niêm phong `fallback_cmd_sha256`
  - Logic cốt lõi: Tách `Dự phòng:` khỏi `extract_dod_cmd` (`:2293`); thêm `fallback_cmd`/`fallback_cmd_sha256`/`fallback_receipt` vào `SpecLedgerEntry`; thêm `parse_plan_tick_marks` kế thừa `parse_task_checkbox` (`:1080`)
  - Ca góc hiểm & Assert: `tests/` giữ `./src/../src/a.py` `allow`, cấm `is_test_rel_path` trong Tier 2b · `assert classify("docs/tdq/logs/X.SH") == BLOCKING`

- [x] **T1.2** (e10m) Bảo vệ `scope-warnings.jsonl` trong `PreToolUse`/Shell, khóa pha `implement | qc` & nối xung `[TDQ:PROGRESS]` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked pre_tool_use`
  - Req: `§1c#M1, §1c#M7` · Ngoài phạm vi: `CẤM` gọi tiến trình `git` trong `PreToolUse` (`<= 15 ms`, `K-3`)
  - Chạm: `hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/mod.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/swarm_scope.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/v2_policy.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/tests.rs`
  - Cần: `T1.1`
  - Giao tiếp: Consumes: `classify_scope_path`, `parse_plan_tick_marks` (`T1.1`) | Produces: `HookDecision::allow_inject("[TDQ:PROGRESS] ...")` nối vào `inject_steps`, `DENY` Hub kèm `hub-backup`
  - Neo & Công cụ: Edit `hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs` (cả legacy `handle_edit_tool_with_state` `:1001` -> `:959,994` + shell `:1145` lẫn v2 `apply_doc_code_and_tick_gates` `:1575-1688`), `pre_tool_use/mod.rs` (`:281-322`), `swarm_scope.rs` (`:431-454`), `v2_policy.rs` (`:565-597`)
  - Trước → Sau: Chặn chung `lech add --kind scope`, chưa khóa `scope-warnings.jsonl` ở Edit/Shell (`:1145`), `:292`/`:319` ghi đè `inject_steps` → khóa đa tầng (`v2` + `legacy`), chặn Hub ngoài `Chạm:`, trả `[TDQ:PROGRESS]` sau `record_edit_observations` + `reset_stop_streak`
  - Tiêu chí chấp nhận (EARS): KHI ĐANG ở `implement` hoặc `qc` sửa dấu kiểm task làm đổi `before_marks != after_marks`, `PreToolUse` (v2 & legacy) PHẢI gọi `reset_stop_streak` và nối `[TDQ:PROGRESS]` (`đã xong X/Y task`, `phân/mở thêm N task`) mà không ghi đè Two-Hat
  - Logic cốt lõi: Bỏ `dec.inject_steps.is_none()` ở `mod.rs:292`, đổi `:319` thành `extend` + OR `omit_permission_decision`; kiểm đường dẫn `norm` qua `classify_scope_path` và không phát `[TDQ:PROGRESS]` khi checkbox không đổi
  - Ca góc hiểm & Assert: Redirect `> docs/tdq/artifacts/x/scope-warnings.jsonl` (`:1145`) hoặc sửa code ở `report` · `assert_eq!(out.decision, Deny)` & `assert!(ctx.contains("5/7"))`

## P2 — 3 Nhánh Độc Lập: Cổng State & Cảnh Báo, Backup Hub Cô Lập, Tiền Kiểm Plan & Waiver
- [x] **T2.1** (e12m) Xuất `scope-warnings.jsonl` 9 khóa, giữ `schema_version = 6`, cổng `check_report_ledger_gate` 4 đk & parity `format_plan_tick_progress_note` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked gates && .venv/bin/python -B -X utf8 -m pytest -q tests/test_state_plan_v2_gate.py tests/test_plan_tick.py`
  - Req: `§1c#M2, §1c#M5, §1c#M7` · Ngoài phạm vi: `CẤM` tăng `schema_version` lên `7` hoặc cho `git_diff` dùng khi `PreToolUse` ở pha `report`
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/state_cmd/gates.rs`, `hooks/rust/tdq-dispatch/src/cli/state_cmd/schema.rs`, `scripts/tdq_state_gates.py`, `scripts/tdq_state_io.py`, `scripts/tdq_state_render.py`, `tests/test_state_plan_v2_gate.py`, `tests/test_plan_tick.py`
  - Cần: `T1.1`
  - Giao tiếp: Consumes: `classify_scope_path`, `entry.fallback_receipt` | Produces: `scope-warnings.jsonl` (`9` khóa), `format_plan_tick_progress_note` (`# i18n-allow`), cổng report 4 đk
  - Neo & Công cụ: Edit `gates.rs` (`:421-535`), `schema.rs`, `tdq_state_gates.py` (`:1148-1280`), `tdq_state_io.py`, `tdq_state_render.py` (`:415-462`)
  - Trước → Sau: Gộp mọi phát sinh vào `lech_spec`, bỏ qua miễn trừ `duyet` ở cổng report, thiếu hàm format tiến độ Python → ghi `scope-warnings.jsonl`, `idle` chỉ chặn `cho`, `check_report_ledger_gate` đối soát 4 đk (kể cả `snap.is_none()`)
  - Tiêu chí chấp nhận (EARS): KHI chuyển pha `report` với `lech_spec duyet` (`threshold_delta|scope_filter`), hệ thống PHẢI chạy `verify_ledger_against_state_and_plan` trước và chỉ mở khi `entry.fallback_receipt` đủ 4 điều kiện
  - Logic cốt lõi: Giữ `Chạm:` Hub hợp lệ qua `implement | qc | report` trong `check_git_diff_scope`; thêm `#[serde(default)] scope_audit_warnings_count`; gắn `# i18n-allow` cho chuỗi Việt trong `tdq_state_render.py`
  - Ca góc hiểm & Assert: Kho test thiếu `.git` (`snap.is_none()`) hoặc `waiver_kind` sai (`hub_scope`) · `assert report_gate_ok_on_non_git_with_empty_head is True`

- [x] **T2.2** (e14m) Mở rộng `cmd_lech_add`, triển khai CLI `hub-backup` (`GIT_INDEX_FILE`) & hoàn tác 1 tệp `lech bac` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked state_cmd && .venv/bin/python -B -X utf8 -m pytest -q tests/test_rust_dispatch_parity.py`
  - Req: `§1c#M3` · Ngoài phạm vi: `CẤM` dùng `git add -A`, `git checkout`, `git reset --hard` hoặc chuỗi làm `id`
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/state_cmd/lifecycle.rs`, `hooks/rust/tdq-dispatch/src/cli/state_cmd/tests.rs`, `scripts/tdq_state_lifecycle.py`, `tests/test_rust_dispatch_parity.py`
  - Cần: `T1.1`
  - Giao tiếp: Consumes: `is_core_hub_file`, `is_secret_blocked_path` (`T1.1`) | Produces: `lech_spec` `id` số nguyên + `refs/tdq-backups/<slug>/<id>`, hoàn tác 1 tệp
  - Neo & Công cụ: Edit `lifecycle.rs` (`:418-577`), `scripts/tdq_state_lifecycle.py` (`:863-955`)
  - Trước → Sau: Thiếu `hub-backup`, `lech add` chỉ nhận 3 loại thiếu `--ledger-id`/`--waiver-kind`, `lech bac` chưa hoàn tác tệp → plumbing `GIT_INDEX_FILE` (`0700` không pre-touch) hỗ trợ cả `existed_at_backup=false` & `100755`, hoàn tác nguyên tử 1 tệp + xóa receipt
  - Tiêu chí chấp nhận (EARS): NẾU LỖI người dùng gọi `lech bac <id>`, HỆ THỐNG PHẢI gỡ idempotent tệp mới tạo (`NotFound` -> OK) hoặc ghi đè nguyên tử chỉ `target` (`#[cfg(unix)]`/index mode), xóa toàn bộ `receipt` & `fallback_receipt` nếu là Hub và lùi `qc`/`report` về `implement`
  - Logic cốt lõi: Preflight conflict/`HEAD`/symlink/secret; trả idempotent nếu đã có `hub_scope` `cho` cùng `target`; hoàn tác phi-Hub chỉ xóa receipt entry khớp `target`
  - Ca góc hiểm & Assert: Tệp Hub mới tạo chưa từng có trong `HEAD` hoặc có file khác đang sửa dở · `assert other_dirty_file_intact and head_unchanged`

- [x] **T2.3** (e12m) Tiền kiểm khô `plan --check-all`, đóng băng `fallback_cmd_sha256` lúc `approve plan` & thực thi `tdq verify --waiver` (`K-2`) — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -- plan_cmd verify_cmd approve && .venv/bin/python -B -X utf8 -m pytest -q tests/test_sdd2_p0_guards.py`
  - Req: `§1c#M4, §1c#M5` · Ngoài phạm vi: `CẤM` mở lại `--cmd` tự do trên `tdq verify` hoặc ghi `state.json` từ `verify_cmd` (`K-2`)
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/verify_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/state_cmd/approve.rs`, `scripts/tdq_plan_scaffold.py`, `tests/test_sdd2_p0_guards.py`
  - Cần: `T1.1`
  - Giao tiếp: Consumes: `extract_plan_ledger_spec`, `entry_core_value` (`T1.1`) | Produces: `extract_plan_dry_check_entries`, `pub strip_env_and_uv_prefix`, `fallback_receipt` trong `spec-ledger`
  - Neo & Công cụ: Edit `plan_cmd.rs` (`:3687-3716`), `verify_cmd.rs` (`:59-62`, `:298-357`), `approve.rs` (`:725-850`), `scripts/tdq_plan_scaffold.py`
  - Trước → Sau: `plan --check-all` không kiểm cú pháp/cờ `Test:`, `verify` chặn cứng không có đường chạy ngoại lệ đã duyệt → tiền kiểm khô qua `split_safe_and_subcommands` + cờ Python (`-B/-X/-u/-E/-s/-O`) + `--files` khác rỗng + sàn `R14 < 0.5s`, chạy `--waiver` đúng `fallback_cmd_sha256`
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq verify <entry.id> --waiver <id>`, HỆ THỐNG PHẢI từ chối `100%` `--cmd`, chỉ đọc `state.json`, chạy duy nhất `entry.fallback_cmd` khớp SHA-256 niêm phong và lưu `fallback_receipt` vào `spec-ledger`
  - Logic cốt lõi: Đóng băng `fallback_cmd` + `fallback_cmd_sha256` tại `mint_sdd2_ledger_for_approve`; giữ `plan_cmd::check_all` thu thập toàn bộ danh sách `Sinh ra:` trên toàn Plan (gồm cả cho `Q1..Qn`) khi kiểm đường dẫn script
  - Ca góc hiểm & Assert: `tdq_meta_gate.py --files` rỗng hoặc lệnh `--cmd` lén vượt · `assert verify_with_cmd_rc == 1 and check_all_empty_files_rc != 0`

## P3 — Quy Chuẩn Tiến độ, Đồng Bộ Mirror/Archify & Đóng Gói 4/4 HĐH + Smoke Đa Máy
- [x] **T3.1** (e10m) Bổ sung quy tắc báo tiến độ trực tiếp vào `build-quality.md`, đồng bộ `scripts/ -> plugins/` LF, `token-budget` & Archify Master Registry — Test: `python3 -B -X utf8 scripts/sync_plugin_scripts.py --check && python3 -B -X utf8 scripts/token_budget.py --kiem && python3 -B -X utf8 scripts/i18n_check.py skills/ agents/ && python3 -B -X utf8 scripts/tdq_archify.py status && .venv/bin/python -B -X utf8 -m pytest -q tests/test_plugin_scripts_parity.py tests/test_token_budget_lock.py`
  - Req: `§1c#M6, §1c#M7` · Ngoài phạm vi: `CẤM` vượt trần `3,500` token ở `build-quality.md`, chạy `sync_plugin_scripts.py` không `--check` ghi đè ngược `scripts/`, hoặc để chữ Việt không nhãn ở `skills/` (`K-4`)
  - Chạm: `skills/tdq-deep/references/build-quality.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/build-quality.md`, `docs/tdq/token-budget.json`, `scripts/defaults/token-budget.json`, `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`, `plugins/tdq-workflow-agy/scripts/tdq_verify.py`, `plugins/tdq-workflow-agy/scripts/tdq_state_gates.py`, `plugins/tdq-workflow-agy/scripts/tdq_state_io.py`, `plugins/tdq-workflow-agy/scripts/tdq_state_lifecycle.py`, `plugins/tdq-workflow-agy/scripts/tdq_state_render.py`, `plugins/tdq-workflow-agy/scripts/tdq_plan_scaffold.py`, `docs/architecture/`, `docs/tdq/models/registry/`, `tests/test_plugin_scripts_parity.py`, `tests/test_token_budget_lock.py`
  - Cần: `T1.2`, `T2.1`, `T2.2`, `T2.3`
  - Giao tiếp: Consumes: Toàn bộ `scripts/` và `§2b` từ P1–P2 | Produces: LF parity `scripts/ -> plugins/`, `token-budget.json` cập nhật hai phía, Archify Master `current`
  - Neo & Công cụ: Edit `skills/tdq-deep/references/build-quality.md` (`:11`), chạy không cờ `scripts/token_budget.py` sinh `docs/tdq/token-budget.json`, chép LF sang `plugins/...` & `defaults/`, chạy `tdq archify sync-master`
  - Trước → Sau: Chưa có hướng dẫn chat 1 dòng tiến độ khi tick plan, mirror plugin và Archify Master chưa cập nhật `39` Hubs & `hub-backup` → đồng bộ xuôi `scripts/ -> plugins/` và đạt `current`
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất đồng bộ, `sync_plugin_scripts.py --check`, `token_budget.py --kiem`, `i18n_check.py skills/ agents/` và `tdq_archify.py status` PHẢI cùng thoát `0`
  - Logic cốt lõi: Thêm 1 gạch đầu dòng tiếng Anh dưới `Tick tasks live:`; chạy không cờ `token_budget.py` cập nhật `docs/tdq/token-budget.json` -> `scripts/defaults/` + `plugins/...`; chép các `scripts/tdq_*.py` sửa ở P1–P2 sang `plugins/tdq-workflow-agy/scripts/` (LF) rồi mới chạy `sync_plugin_scripts.py --check`
  - Ca góc hiểm & Assert: Chạy nhầm `sync_plugin_scripts.py` không cờ làm ghi đè `scripts/` hoặc quên sync `docs/tdq/token-budget.json` · `assert token_count <= 3500 and sync_rc == 0`
  - Dùng: `chrome-devtools` (mcp)
    - Để: Kiểm tra hiển thị Archify HTML preview & Master Portal sau `sync-master` không lỗi DOM/console | Ra: Xác nhận render trực quan sạch `0` lỗi mạng | Kiểm: `take_snapshot` + console check `0` error | Không dùng cho: Chỉnh sửa logic backend

- [x] **T3.2** (e15m) Biên dịch và xác thực `4/4` nhị phân Rust, kiểm chứng `build_agy_plugin.py --verify` & chạy smoke thực địa macOS / Linux (`100.67.252.79`) / Windows (`100.70.184.78`) — Test: `python3 -B -X utf8 tools/build_agy_plugin.py --verify && python3 -B -X utf8 scripts/tdq_simulate_verify.py --json && .venv/bin/python -B -X utf8 -m pytest -q tests/test_tdq_simulate_verify.py`
  - Req: `§1c#M6` · Ngoài phạm vi: `CẤM` dùng `--allow-host-only-skew` hoặc lưu thông tin xác thực SSH vào kho/log; giữ dừng trên nhánh `feat/` (`4A`)
  - Chạm: `bin/tdq-dispatch-darwin-arm64`, `bin/tdq-dispatch-darwin-x64`, `bin/tdq-dispatch-linux-x86_64`, `bin/tdq-dispatch.exe`, `bin/bin-versions.json`, `bin/SHA256SUMS`, `hooks/rust/tdq-dispatch/prebuilt/`, `plugins/tdq-workflow-agy/bin/`, `tools/build_agy_plugin.py`, `tests/test_tdq_simulate_verify.py`
  - Cần: `T3.1`
  - Giao tiếp: Consumes: Mã Rust/Python cuối từ P1–P3 (`T3.1`) | Produces: `4/4` binaries + `bin-versions.json` + `SHA256SUMS`, kết quả smoke đa HĐH
  - Neo & Công cụ: Build `darwin-arm64` + `darwin-x64` tại Mac, build `linux-x86_64` tại Tailscale `100.67.252.79`, build `tdq-dispatch.exe` tại Tailscale `100.70.184.78`, chạy `tools/build_agy_plugin.py --verify`
  - Trước → Sau: Bản binary cũ thiếu 2 làn & `[TDQ:PROGRESS]` → nhúng đủ `4/4` nhị phân mới kèm kiểm chứng NTFS `100755` & Linux `.LOG`/`.sh` case
  - Tiêu chí chấp nhận (EARS): KHI đóng gói và kiểm thử thực địa, `build_agy_plugin.py --verify` PHẢI xác nhận đủ `4/4` target; nếu nút Tailscale Windows/Linux offline, hệ thống PHẢI ghi nhận rõ và hoàn tất smoke cục bộ
  - Logic cốt lõi: Build chéo & native sạch trước khi stage `prebuilt/`, `bin/` và `plugins/tdq-workflow-agy/bin/`; kiểm `hub-backup` + `lech bac` giữ `100755` trên Windows và `.LOG` ở Linux
  - Ca góc hiểm & Assert: Node Tailscale offline hoặc biên dịch Windows vướng code Unix-only · `assert targets_verified == 4`

## P4 — Log & Test Bắt Buộc
- [x] **T4.1** (e6m) Kiểm chứng dịch vụ log (`TDQ_LOG=1/0`) qua toàn bộ CLI Rust/Python mới sửa (`hub-backup`, `lech bac`, `verify --waiver`, `[TDQ:PROGRESS]`) — Test: `.venv/bin/python -B -X utf8 -m pytest -q tests/test_tdq_log_rust_cli.py tests/test_tdq_log_v2.py`
  - Req: `§1c#M1, §1c#M3, §1c#M7` · Ngoài phạm vi: `CẤM` lọt ký tự log stderr ra stdout JSON khi `TDQ_LOG=0`
  - Chạm: `tests/test_tdq_log_rust_cli.py`, `tests/test_tdq_log_v2.py`
  - Cần: `T3.2`
  - Giao tiếp: Consumes: Binary & script hoàn chỉnh từ `T3.2` | Produces: Bằng chứng `TDQ_LOG=0` (`0 B` stderr) & ISO-8601 `TDQ_LOG=1`
  - Neo & Công cụ: Edit/verify `tests/test_tdq_log_rust_cli.py` và `tests/test_tdq_log_v2.py`
  - Trước → Sau: Chưa kiểm tra toggle log cho nhánh lệnh mới → xác nhận `0 B` stderr ở mọi CLI mới khi `TDQ_LOG=0`
  - Tiêu chí chấp nhận (EARS): KHI đặt `TDQ_LOG=0`, MỌI lệnh `hub-backup`, `lech bac`, `plan --check-all` và `verify --waiver` PHẢI xuất `0 B` trên `stderr` và JSON chuẩn trên `stdout`
  - Logic cốt lõi: Gắn ca test cho `tdq state lech hub-backup --json` và `tdq verify --waiver --json` ở cả hai chế độ log
  - Ca góc hiểm & Assert: Thông báo `[TDQ:PROGRESS]` đi đúng JSON `injectSteps`, không rò stderr · `assert stderr_when_log_off == b""`

- [x] **T4.2** (e10m) Chạy trọn bộ hồi quy `cargo test --locked`, `tron-bo`, `tdq_meta_gate --files`, `i18n_check`, `token_budget` & kiểm `0 .pyc` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked && python3 -B -X utf8 scripts/tdq_test.py tron-bo && python3 -B -X utf8 scripts/tdq_meta_gate.py --files skills/tdq-deep/references/build-quality.md docs/tdq/spec/2026-12-15-2334-sdd2-2lane-lech-governance.md docs/tdq/plan/2026-12-15-2334-sdd2-2lane-lech-governance.md && python3 -B -X utf8 scripts/i18n_check.py skills/ agents/ && python3 -B -X utf8 scripts/token_budget.py --kiem`
  - Req: `§1c#M1, §1c#M4, §1c#M6` · Ngoài phạm vi: `CẤM` xóa mock hoặc hạ assertion thật để lấy xanh giả
  - Chạm: `tests/test_core_behavior_recovery.py`, `tests/test_rust_parity_team.py`
  - Cần: `T4.1`
  - Giao tiếp: Consumes: Toàn kho mã & 4 nhị phân từ `T4.1` | Produces: Bộ chứng cứ xanh toàn phần sẵn sàng vào `QC Ultra`
  - Neo & Công cụ: Chạy đầy đủ bộ kiểm thử toàn cục và hồi quy hành vi phục hồi tại `tests/test_core_behavior_recovery.py` và `tests/test_rust_parity_team.py`, meta-gate `--files`, kiểm ngôn ngữ, ngân sách token và đếm tệp `.pyc`
  - Trước → Sau: Kiểm định rời rạc từng task → nghiệm thu đồng bộ cả 7 vector chống giả mạo, loopback `hub-backup`/`lech bac`, `--waiver` và `[TDQ:PROGRESS]`
  - Tiêu chí chấp nhận (EARS): KHI chạy toàn bộ bộ kiểm thử tổng kết trước QC, MỌI cổng kiểm chuẩn PHẢI thoát `0` và tồn tại `0` tệp `.pyc`
  - Logic cốt lõi: Thu thập log sạch phục vụ `tdq-qc-tester` & `tdq-reviewer` chạy kiểm định độc lập mức `ultra`
  - Ca góc hiểm & Assert: Sai khác bất kỳ giữa Rust và Python trên `./src/../src/a.py` hoặc `.LOG` Linux · `assert pyc_count == 0`

## Cụm song song
- **Kết luận định cỡ (`tdq team assign` + `tdq bench mo-phong`):** Đề xuất **`main`** (`103.0` phút vs `118.5` phút của `subagent`, nhanh hơn `15.5` phút) do `6/9` task (`T1.1`, `T1.2`, `T2.1`, `T2.2`, `T2.3` thuộc `file-luat` chạm `hooks/`/`scripts/` và `T3.1` dùng `mcp`) đều giữ lại ở leader và cụm `state_cmd` dùng chung wildcard import `super::*`. Nếu user ép `--mode subagent`, chỉ `3/9` task (`T3.2`, `T4.1`, `T4.2`) chạy nhánh cô lập `Workspace: branch`.
- **Trình tự Wave DAG:** **Wave 1** `T1.1` -> **Wave 2** (`T1.2`, `T2.1`, `T2.2`, `T2.3` chạy nối tiếp theo thứ tự hoặc kiểm soát va chạm `state_cmd`) -> **Wave 3** `T3.1` -> `T3.2` -> **Wave 4** `T4.1` -> `T4.2`.

## Luật file nóng (một file, nhiều task chạm)
- `hooks/rust/tdq-dispatch/src/storage.rs` & `scripts/tdq_verify.py`: **chỉ `T1.1`** sở hữu sửa ở Wave 1; các task Wave 2 (`T1.2`, `T2.1`, `T2.2`, `T2.3`) chỉ đọc và gọi hợp đồng công khai.
- `hooks/rust/tdq-dispatch/src/cli/state_cmd/` (`gates.rs`/`schema.rs` vs `lifecycle.rs` vs `approve.rs`): có wildcard `super::*` (`Symbol-TCAS` cảnh báo khi `T2.1`, `T2.2`, `T2.3` đứng cùng đợt) nên thi công tuần tự trong mode `main` là an toàn nhất.
- `plugins/tdq-workflow-agy/`: **chỉ `T3.1`** (mirror script/skill/budget) và **`T3.2`** (nhúng `bin/`) chạm tuần tự ở Wave 3 sau khi Wave 2 đã hội tụ.

## Quyền lệnh bảo vệ
- git:worktree-clean — Dọn worktree cô lập trước pha QC bằng `tdq team sweep --clean --force-clean`
- git:worktree-reset — Đưa worktree trong phạm vi yêu cầu về trạng thái sạch khi xử lý xung đột
- mcp:tdq-workflow-agy_lsp — Tra cứu `find_references`/`list_symbols` trên mã Rust và Python khi thi công
- mcp:tdq-workflow-agy_chrome-devtools — Kiểm tra hiển thị Archify HTML & Master Portal sau `sync-master` không lỗi DOM/console

## Definition of Done
- [x] Q1 Bộ phân loại 4 tầng (`39` `CORE_HUB_FILES` + 7 lớp chống giả mạo + bảo vệ `scope-warnings.jsonl` trong `swarm_scope.rs`/`v2_policy.rs`, `./src/../src/a.py` giữ `allow`, `PreToolUse <= 15 ms`) — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -- storage pre_tool_use && .venv/bin/python -B -X utf8 -m pytest -q tests/test_sdd2_2lane_classification.py tests/test_sdd2_p1_ledger.py`
- [x] Q2 CLI `hub-backup` (`GIT_INDEX_FILE`), `lech add` mở rộng (`hub_scope`, `--ledger-id`, `--waiver-kind`) & hoàn tác 1 tệp `lech bac` (giữ `100755`/tệp mới/idempotent unlink, xóa receipt toàn ledger khi Hub, hạ `implement`) — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked state_cmd && .venv/bin/python -B -X utf8 -m pytest -q tests/test_rust_dispatch_parity.py`
- [x] Q3 Tiền kiểm khô `plan --check-all` (`--files` khác rỗng trên `tdq_meta_gate.py`, cờ Python `-B/-X`, sàn `R14 < 0.5s`) & `extract_paths_from_scope_line` nhận tệp gốc — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked plan_cmd && .venv/bin/python -B -X utf8 -m pytest -q tests/test_sdd2_p0_guards.py`
- [x] Q4 Niêm phong `fallback_cmd_sha256` ở `entry_core_value`/`approve plan`, `tdq verify --waiver` chuẩn `K-2` (cấm `--cmd` `100%`, không ghi `state.json`) & đối soát 4 đk `check_report_ledger_gate` (kể cả `snap.is_none()`) — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -- gates verify_cmd approve && .venv/bin/python -B -X utf8 -m pytest -q tests/test_state_plan_v2_gate.py`
- [x] Q5 Parity Rust/Python, Clean Code `K-3` (`<= 50` LOC/fn, `TDQ_LOG=0/1`), mirror `2` script / `6` bundle & Archify Master Registry `current` với `0 .pyc` — `python3 -B -X utf8 scripts/sync_plugin_scripts.py --check && python3 -B -X utf8 scripts/tdq_archify.py status && python3 -B -c "import pathlib; c=sum(1 for d in ('scripts','plugins','tests','tools','hooks') for _ in pathlib.Path(d).rglob('*.pyc')); assert c==0, c" && .venv/bin/python -B -X utf8 -m pytest -q tests/test_tdq_log_rust_cli.py tests/test_plugin_scripts_parity.py`
- [x] Q6 Đóng gói `4/4` nhị phân Rust (`build_agy_plugin.py --verify` không bỏ lệch) + smoke thực địa macOS, Tailscale Linux (`100.67.252.79`) & Windows (`100.70.184.78`) (hoặc fallback ghi nhận rõ theo `2A`) & dừng trên nhánh `feat/` (`4A`) — `python3 -B -X utf8 tools/build_agy_plugin.py --verify && python3 -B -X utf8 scripts/tdq_simulate_verify.py --json && .venv/bin/python -B -X utf8 -m pytest -q tests/test_tdq_simulate_verify.py`
- [x] Q7 Xung tiến độ `[TDQ:PROGRESS]` khi tick plan (nối `inject_steps` không ghi đè Hai Chiếc Mũ, parity `format_plan_tick_progress_note` `# i18n-allow`, `build-quality.md <= 3,500` tok, `i18n_check` sạch) — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -- storage pre_tool_use && python3 -B -X utf8 scripts/token_budget.py --kiem && python3 -B -X utf8 scripts/i18n_check.py skills/ agents/ && .venv/bin/python -B -X utf8 -m pytest -q tests/test_plan_tick.py tests/test_token_budget_lock.py`

## QC vòng 1 — fix
- [x] **QC1.1** (e15m) Vá bypass symlink tiền thu gọn (`..`), tách nhãn `0_secret`, chặn `.git/` & pre-write Tier 2a, parity `*` checkbox và tách hàm `storage.rs` <= 50 dòng — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -- storage pre_tool_use && .venv/bin/python -B -X utf8 -m pytest -q tests/test_sdd2_2lane_classification.py tests/test_sdd2_p1_ledger.py tests/test_plan_tick.py`
  - Chạm: `hooks/rust/tdq-dispatch/src/storage.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/swarm_scope.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/tests.rs`, `scripts/tdq_verify.py`, `tests/test_sdd2_2lane_classification.py`
  - Vị trí neo: `hooks/rust/tdq-dispatch/src/storage.rs` (`walk_rel_segments_strict`, `classify_scope_path`, `evaluate_git_diff_scope`, `parse_task_checkbox`, `validate_log_or_jsonl_payload`), `hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs` (`check_cham_scope_guard`), `hooks/rust/tdq-dispatch/src/events/pre_tool_use/swarm_scope.rs` (`is_protected_state_norm`), `scripts/tdq_verify.py` (`_walk_rel_segments_strict`, `classify_scope_path`)
  - Trước → Sau: Kiểm symlink chạy sau khi `..` thu gọn đoạn, Python gộp `0_secret` vào `0_protected`, `PreToolUse` chỉ kiểm file log đã có trên đĩa, `parse_task_checkbox` thiếu `*`, hai hàm `storage.rs` dài 69/56 dòng → kiểm symlink từng tiền tố trước khi `..` bật ra, tách nhãn `0_secret`, chặn `.git/` trong `swarm_scope.rs`, kiểm nội dung `Write`/`Edit` trước khi ghi log, nhận `-`/`*` khi tick plan và tách helper đạt `<= 50` dòng vật lý
  - Logic: Khóa kiểm tra symlink ngay trong vòng lặp phân đoạn trước lúc `pop()`, đối soát cả `rel_target` lẫn `raw_target` cùng nội dung đề xuất Tier 2a tại `check_cham_scope_guard`, tách hàm phụ `classify_non_hub_scope_path`/`record_git_diff_decision`, và tách nhánh `0_secret` ở Python
  - Tiêu chí: `docs/tdq/sym/../x` bị chặn trên cả Rust/Python/`PreToolUse` trong khi `./src/../src/a.py` vẫn `allow`; `docs/tdq/memory/.env` bị chặn với nhãn `0_secret`; `.git/config` và `Write`/`Edit` payload `import os`/`{bad` vào `.log`/`.jsonl` bị chặn ngay trước khi ghi; mọi hàm chạm đạt `<= 50` dòng vật lý

- [x] **QC1.2** (e10m) Vá hoàn tác `lech bac` (glob `scope_pattern_matches`, `git update-index --chmod` Windows, `ghi_moc_phase`, `TDQ_LOG=0` không dùng `eprintln!`) trên Rust & Python — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked state_cmd && .venv/bin/python -B -X utf8 -m pytest -q tests/test_rust_dispatch_parity.py tests/test_lech_spec.py tests/test_tdq_log_rust_cli.py`
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/state_cmd/lifecycle.rs`, `hooks/rust/tdq-dispatch/src/cli/state_cmd/tests.rs`, `scripts/tdq_state_lifecycle.py`, `tests/test_rust_dispatch_parity.py`, `tests/test_tdq_log_rust_cli.py`
  - Vị trí neo: `hooks/rust/tdq-dispatch/src/cli/state_cmd/lifecycle.rs` (`restore_backed_up_target_1file`, `invalidate_ledger_on_lech_bac`, `cmd_lech_decide`) & `scripts/tdq_state_lifecycle.py` (`_restore_backed_up_target_1file`, `_invalidate_ledger_on_lech_bac`, `_cli_lech_decide`)
  - Trước → Sau: So khớp `==` bỏ sót `allowed_files` dạng glob, Windows bỏ qua `git update-index --chmod`, hạ pha không gọi `ghi_moc_phase`, và ghi đè quyết định in thẳng `eprintln!` → khớp glob qua `scope_pattern_matches`, đồng bộ git index chmod trên Windows, ghi nhận `ghi_moc_phase("implement")`, và dùng `state_iso_log` giữ `TDQ_LOG=0` sạch `0 B` stderr
  - Logic: Bổ sung `sync_restored_git_exec_mode` / `_sync_restored_git_exec_mode` cho `#[cfg(not(unix))]` / `nt`, thay so sánh chuỗi bằng `scope_pattern_matches`, nối `ghi_moc_phase` khi hoàn tác hạ từ `qc`/`report`, và dẫn thông điệp `overriding` qua kênh log chuẩn hóa
  - Tiêu chí: `lech bac` xóa receipt khi `allowed_files` dùng `src/**`, `phase_history` ghi nhận mốc `"implement"`, `TDQ_LOG=0` trả `0 B` stderr khi quyết định lại còn `TDQ_LOG=1` giữ từ khóa `overriding`

- [x] **QC1.3** (e15m) Đồng bộ mirror LF, dựng lại `4/4` nhị phân Rust (`version_output` thống nhất) + smoke Tailscale Linux/Windows, `archify sync-master`, chạy lại `tron-bo`, `smoke-e2e --changed` & `verify --all --serial` với `0 .pyc` — Test: `python3 -B -X utf8 scripts/sync_plugin_scripts.py --check && python3 -B -X utf8 tools/build_agy_plugin.py --verify && python3 -B -X utf8 scripts/tdq_archify.py status && cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked && python3 -B -X utf8 scripts/tdq_test.py smoke-e2e --changed`
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_verify.py`, `plugins/tdq-workflow-agy/scripts/tdq_state_lifecycle.py`, `bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `plugins/tdq-workflow-agy/bin/`, `docs/architecture/`, `docs/tdq/models/registry/`
  - Vị trí neo: Gương plugin `plugins/tdq-workflow-agy/`, 3 thư mục nhị phân `bin/` + `prebuilt/` + `plugins/tdq-workflow-agy/bin/`, và bộ kiểm chuẩn Archify/Ledger (`scripts/tdq_archify.py`, `tools/build_agy_plugin.py`)
  - Trước → Sau: Bản dựng trước thiếu vá `QC1.1`–`QC1.2` và `bin-versions.json` lệch chuỗi `version_output` trên `darwin-arm64` → đủ `4/4` nhị phân mới (`darwin-arm64`, `darwin-x64`, `linux-x86_64`, `tdq-dispatch.exe`) kèm smoke Tailscale Linux (`100.67.252.79`) & Windows (`100.70.184.78`), Archify `current` (`132/132`) và `verify --all --serial` `14/14` mới
  - Logic: Đóng gói bản release mới với `TDQ_GIT_SHA=a78e5944`, cập nhật đồng bộ `SHA256SUMS` & `bin-versions.json`, dọn `__pycache__`/`*.pyc`, chạy lại toàn bộ hồi quy cứng hậu-sửa và cấp mới toàn bộ biên nhận `M1..M7` + `Q1..Q7`
  - Tiêu chí: `build_agy_plugin.py --verify` trả `targets_verified: 4`, `tron-bo` & `smoke-e2e --changed` thoát `0`, `verify --all --serial --json` trả `ok: true, failed: 0`, và tồn tại `0` tệp `.pyc`

## QC vòng 2 — fix
- [x] **QC2.1** (e12m) Vá parity dấu kiểm `*` trên tầng state/verify Python, chặn khớp `None`/`null` ở đối soát waiver Rust+Python và siết fail-closed `guards.rs` (Tier 2a & `ext_wt` `raw_target`) — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -- storage pre_tool_use gates verify_cmd && .venv/bin/python -B -X utf8 -m pytest -q tests/test_state_plan_v2_gate.py tests/test_sdd2_2lane_classification.py tests/test_plan_tick.py`
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_verify.py`, `plugins/tdq-workflow-agy/scripts/tdq_state_render.py`, `plugins/tdq-workflow-agy/scripts/tdq_state_gates.py`, `scripts/tdq_verify.py`, `scripts/tdq_state_render.py`, `scripts/tdq_state_gates.py`, `hooks/rust/tdq-dispatch/src/cli/state_cmd/gates.rs`, `hooks/rust/tdq-dispatch/src/cli/verify_cmd.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/tests.rs`, `tests/test_state_plan_v2_gate.py`, `tests/test_sdd2_2lane_classification.py`, `tests/test_plan_tick.py`
  - Vị trí neo: `scripts/tdq_verify.py` (`_TASK_RE`, `_DOD_Q_RE`, `_find_approved_waiver_id`), `scripts/tdq_state_render.py` (`_TASK_LINE`, `_DOD_LINE`), `scripts/tdq_state_gates.py` (`_waiver_ids_match`), `hooks/rust/tdq-dispatch/src/cli/state_cmd/gates.rs` (`waiver_id_matches`), `hooks/rust/tdq-dispatch/src/cli/verify_cmd.rs` (`find_approved_waiver_id`), `hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs` (`check_tier2a_proposed_payload`, `raw_check_root`, `check_cham_scope_guard`), `hooks/rust/tdq-dispatch/src/events/pre_tool_use/tests.rs`
  - Trước → Sau: Regex tầng state/verify Python chỉ nhận `-`, Python & Rust cho phép khớp `None`/`null` khi thiếu ID waiver, `guards.rs` bỏ qua `raw_target` ở `ext_wt` và `Ok(())` khi không mô phỏng được Tier 2a → đồng bộ `[-*]` qua `storage.rs`/`tdq_verify.py`/`tdq_state_render.py`/`tdq_state_gates.py`, từ chối mọi `None`/`null`/`bool`/rỗng khi so khớp waiver và bắt buộc fail-closed ở `guards.rs`
  - Logic: Đổi regex dẫn đầu sang `[-*]` ở tầng state/verify Python; thêm `_waiver_ids_match` và siết `waiver_id_matches`/`find_approved_waiver_id`; bắt buộc `Some(Some(_))` ở `check_tier2a_proposed_payload`; và luôn đối soát `raw_target` qua `raw_check_root` ngay cả khi `ext_wt=true`
  - Tiêu chí: Kế hoạch dùng `*` được băm/đếm tiến độ/trích sổ cái khớp 100% với Rust; ID waiver `None`/`null`/rỗng bị từ chối trên cả Rust và Python; ghi `.log`/`.jsonl` không mô phỏng được payload hoặc `raw_target` symlink từ `ext_wt` đều bị `PreToolUse` chặn và mọi hàm sửa đạt `<= 50` LOC

- [x] **QC2.2** (e15m) Đồng bộ mirror LF, dựng lại `4/4` nhị phân Rust (`TDQ_GIT_SHA=a78e5944`, `version_output` thống nhất) + smoke Tailscale Linux/Windows, `archify sync-master`, chạy `cargo test --locked`, `smoke-e2e --changed` & `verify --all --serial` với `0 .pyc` — Test: `python3 -B -X utf8 scripts/sync_plugin_scripts.py --check && python3 -B -X utf8 tools/build_agy_plugin.py --verify && python3 -B -X utf8 scripts/tdq_archify.py status && cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked && python3 -B -X utf8 scripts/tdq_test.py smoke-e2e --changed`
  - Chạm: `bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `plugins/tdq-workflow-agy/bin/`, `docs/architecture/`, `docs/tdq/models/registry/`
  - Vị trí neo: 3 thư mục nhị phân `4/4` target (`bin/`, `prebuilt/`, `plugins/tdq-workflow-agy/bin/`), bộ gương script plugin và sổ Archify/Spec-Ledger
  - Trước → Sau: Nhị phân hiện hành chưa có vá `guards.rs`/`gates.rs`/`verify_cmd.rs` từ `QC2.1` → biên dịch lại đủ `4/4` nhị phân phát hành + bản debug cục bộ kèm kiểm thử thực địa macOS / Linux (`100.67.252.79`) / Windows (`100.70.184.78`), Archify `current` và `verify --all --serial` `14/14` mới
  - Logic: Biên dịch với `TDQ_GIT_SHA=a78e5944`, đồng bộ `SHA256SUMS` & `bin-versions.json` đồng nhất 3 nơi, chạy `sync-master`, dọn `__pycache__`/`*.pyc` và tái cấp biên nhận `14/14` với bộ đếm P0 sạch
  - Tiêu chí: `build_agy_plugin.py --verify` trả `targets_verified: 4`, `smoke-e2e --changed` & `cargo test --locked` PASS, `verify --all --serial --json` trả `ok: true, failed: 0`, và tồn tại `0` tệp `.pyc`

## QC vòng 3 — fix
- [x] **QC3.1** (e10m) Siết chuẩn kiểu vô hướng `(int|str)` cho mọi đối soát ID waiver/cache (`tdq_state_gates`, `tdq_verify`, `verify_cmd`, `lifecycle`) và khóa đường dẫn tuyệt đối tại `raw_check_root` (`guards.rs`) — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -- storage pre_tool_use gates verify_cmd state_cmd && .venv/bin/python -B -X utf8 -m pytest -q tests/test_state_plan_v2_gate.py tests/test_sdd2_2lane_classification.py tests/test_rust_dispatch_parity.py`
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_state_gates.py`, `plugins/tdq-workflow-agy/scripts/tdq_verify.py`, `plugins/tdq-workflow-agy/scripts/tdq_state_lifecycle.py`, `scripts/tdq_state_gates.py`, `scripts/tdq_verify.py`, `scripts/tdq_state_lifecycle.py`, `hooks/rust/tdq-dispatch/src/cli/verify_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/state_cmd/lifecycle.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/tests.rs`, `tests/test_state_plan_v2_gate.py`, `tests/test_sdd2_2lane_classification.py`, `tests/test_rust_dispatch_parity.py`
  - Vị trí neo: `scripts/tdq_state_gates.py` (`_waiver_ids_match`), `scripts/tdq_verify.py` (`_scalar_waiver_id_str`, `_is_waiver_receipt_fresh`, `_find_approved_waiver_id`), `scripts/tdq_state_lifecycle.py` (`_cli_lech_decide`), `hooks/rust/tdq-dispatch/src/cli/verify_cmd.rs` (`scalar_json_id_str`, `json_id_eq`, `find_approved_waiver_id`), `hooks/rust/tdq-dispatch/src/cli/state_cmd/lifecycle.rs` (`lech_item_id_eq`, `cmd_lech_decide`), `hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs` (`is_abs_scope_target`, `raw_check_root`), `hooks/rust/tdq-dispatch/src/events/pre_tool_use/tests.rs`
  - Trước → Sau: Kiểm tra waiver/cache Python chỉ loại `None`/`bool` và `json_id_eq` cắt ngoặc chuỗi khiến `[]`/`{}`/`1.5`/`null` dễ giả mạo; `raw_check_root` lật đường dẫn tương đối chứa symlink của worktree sang `state_root` → ép chuẩn vô hướng `(int|str)` ở cả Rust/Python và chỉ cho phép lật sang `state_root` với đường dẫn tuyệt đối
  - Logic: Thêm `_scalar_waiver_id_str`/`scalar_json_id_str` tách sạch `int`/`str` (cấm `bool`/`float`/`list`/`dict`/`null`), đồng bộ `_waiver_ids_match`/`_is_waiver_receipt_fresh`/`json_id_eq`/`cmd_lech_decide` và kiểm `is_abs_scope_target(raw)` trong `raw_check_root`
  - Tiêu chí: `[]`/`{}`/`1.5`/`True`/`null` bị từ chối ở mọi cổng waiver/cache Rust & Python; đường dẫn tương đối `docs/tdq/sym/../logs/clean.log` từ worktree ngoài bị `PreToolUse` chặn fail-closed và mọi hàm sửa đạt `<= 50` LOC

- [x] **QC3.2** (e15m) Đồng bộ mirror LF, dựng lại `4/4` nhị phân Rust (`TDQ_GIT_SHA=a78e5944`, `version_output` thống nhất) + smoke Tailscale Linux/Windows, `archify sync-master`, chạy `cargo test --locked`, `smoke-e2e --changed` & `verify --all --serial` với `0 .pyc` — Test: `python3 -B -X utf8 scripts/sync_plugin_scripts.py --check && python3 -B -X utf8 tools/build_agy_plugin.py --verify && python3 -B -X utf8 scripts/tdq_archify.py status && cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked && python3 -B -X utf8 scripts/tdq_test.py smoke-e2e --changed`
  - Chạm: `bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `plugins/tdq-workflow-agy/bin/`, `docs/architecture/`, `docs/tdq/models/registry/`
  - Vị trí neo: 3 thư mục nhị phân `4/4` target (`bin/`, `prebuilt/`, `plugins/tdq-workflow-agy/bin/`), bộ gương script plugin và sổ Archify/Spec-Ledger
  - Trước → Sau: Nhị phân hiện hành chưa mang bản vá `QC3.1` → biên dịch mới đủ `4/4` nhị phân phát hành + bản debug cục bộ, kiểm thử thực địa macOS / Linux (`100.67.252.79`) / Windows (`100.70.184.78`), Archify `current` và `verify --all --serial` `14/14` mới
  - Logic: Biên dịch với `TDQ_GIT_SHA=a78e5944`, cập nhật `SHA256SUMS` & `bin-versions.json` đồng nhất 3 nơi, chạy `sync-master`, dọn `.pyc` và tái xác thực đủ `14/14` cổng
  - Tiêu chí: `build_agy_plugin.py --verify` trả `targets_verified: 4`, `cargo test --locked` & `smoke-e2e --changed` PASS, `verify --all --serial --json` trả `ok: true, failed: 0`, và tồn tại `0` tệp `.pyc`
