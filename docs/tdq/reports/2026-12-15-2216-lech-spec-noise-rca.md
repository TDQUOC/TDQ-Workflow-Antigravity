# BÁO CÁO — Phân tích Gốc rễ Nhiễu `lech_spec` & Thiết kế Cơ chế Lọc 2 Làn SDD 2.0

Ngày: 2026-12-15 · Mã yêu cầu: 2026-12-15-2216-lech-spec-noise-rca (6 task + 1 vòng QC tick đủ) · Domain: deep-research · Persona: Principal Research & Root-Cause Lead · Secondary lenses: security, code-build · Confidence: High
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Đợt điều tra đã tìm ra nguyên nhân khiến hệ thống liên tục báo hàng chục mục lệch đặc tả dù phần lớn chỉ là sửa kiểm thử hoặc tệp đồng bộ phụ. Số liệu thực tế cho thấy gần như toàn bộ mục phát sinh sau nâng cấp là nhiễu mở đường dẫn. Thiết kế hai làn mới tách cảnh báo kiểm thử và nhật ký khỏi danh sách lệch thật, kèm cơ chế sao lưu tự động an toàn khi kiểm định cần chạm tệp lõi.

```mermaid
flowchart LR
    Src["Kiểm kê 24 báo cáo & Mã nguồn 2 lớp"] --> RCA["5 Nguyên nhân sinh nhiễu phạm vi"]
    RCA --> Tier{"Phân loại rủi ro 2 làn"}
    Tier -->|"Nhật ký, kiểm thử chất lượng, dẫn xuất xác thực"| Warn["Làn cảnh báo nhẹ không chặn đóng phiên"]
    Tier -->|"Sai lệch chỉ tiêu, tiêu chí, sửa lõi ngoài kế hoạch"| Block["Làn lệch thật chặn chờ duyệt"]
    Tier -->|"Kiểm định buộc chạm tệp lõi ngoài phạm vi"| Backup["Sao lưu chỉ mục tạm rồi đẩy vào làn chặn"]
    Warn --> Ready["Bản thiết kế sẵn sàng thi công"]
    Block --> Ready
    Backup --> Ready
```

**Trước request (trạng thái/flow):** Các đợt nâng cấp sau khi bật khóa phạm vi liên tục phát sinh nhiều mục chờ duyệt dù phần lớn chỉ là sửa kiểm thử hoặc tệp phụ.
**Sau request (trạng thái/flow):** Đã xác thực đủ năm cơ chế sinh nhiễu và đóng gói bản thiết kế lọc hai làn sẵn sàng thi công:
- **Tách rạch ròi cảnh báo vận hành khỏi lệch đặc tả:** Nhật ký và bài kiểm thử chất lượng hợp lệ chỉ ghi nhận cảnh báo nhẹ không chặn kết thúc phiên, còn sai lệch chỉ tiêu hoặc tiêu chí bắt buộc phải giữ chặn chờ duyệt.
- **Khóa chặt rào chống giả mạo và mở rộng danh mục bảo vệ:** Chỉ nhận bài kiểm thử đúng cấu trúc thư mục và khối kiểm thử chuẩn, chặn đường dẫn liên kết tắt vượt kho và đưa thêm nhóm tệp điều phối, bộ kiểm tra cùng nhị phân vào vùng lõi được bảo vệ nghiêm ngặt.
- **Sao lưu cô lập từng tệp lõi và kiểm tra sớm lúc lập kế hoạch:** Tách thao tác chụp ảnh git ra lệnh ngoài móc kiểm tra để giữ độ trễ thấp và không làm bẩn lịch sử nhánh, đồng thời tiền kiểm lệnh ghép và khóa phương án dự phòng ngay khi duyệt kế hoạch.

**Đã test gì / Phương pháp kiểm chứng:**
- Kiểm toán đọc-chỉ toàn kho (`0` thay đổi mã nguồn sản phẩm, `0 .pyc`) đối chiếu `239` báo cáo lịch sử (`24` báo cáo tháng `2026-12`: `21` tiền-`SDD2_MOC` + `3` hậu-`SDD2_MOC`, xác nhận `19` báo cáo trọng tâm).
- Truy vết `36` bằng chứng `[Verified]` trên `14+` tệp Rust (`storage.rs`, `gates.rs`, `lifecycle.rs`, `approve.rs`, `guards.rs`, `plan_cmd.rs`, `verify_cmd.rs`, `archify_status.rs`, `worktree.rs`, `*/mod.rs`) và Python (`tdq_verify.py`, `tdq_state_gates.py`, `tdq_state_lifecycle.py`, `tdq_plan_scaffold.py`, `tdq_meta_gate.py`, `i18n_check.py`, `tests/test_tdq_readiness.py`, `tests/test_sdd2_p1_ledger.py`).
- Kiểm chứng sống `curl -sIL` cho toàn bộ `14/14` nguồn web trong `sources.jsonl` (`HTTP 200`), kiểm định hai vòng độc lập mức `ultra` (`tdq-qc-tester` + `tdq-reviewer` Red-Team qua `QC1.1`), kiểm tra `cli lint`, `cli archify verify`, và `scripts/tdq_meta_gate.py --files`.

**Kết quả test / Kết quả kiểm chứng:**
- **Toàn bộ `5/5` cổng DoD (`Q1..Q5`) và hồ sơ `QC-RES` đạt `PASS` sau vòng sửa `QC1.1` (`0 CRIT`, `0 HIGH`, `0 MED`, `0 LOW` tồn đọng):**
  - `39/41` (`95.1%`) mục `lech_spec` hậu-`SDD2_MOC` là nhiễu mở phạm vi `--kind scope`, chỉ `2/41` (`4.9%`) là lệch chỉ tiêu/cổng thật (`#18 Q4`, `#19 Q6` trong `0330`), trong khi tiền-SDD2 có `0/21` mục `--kind scope` (`19/21` có `0` lệch, `2/21` miễn trừ metric `Q2`, `Q8`).
  - `14/14` URL web trả `HTTP 200` (đã thay thế URL `403` phát hiện lúc kiểm sống bằng `conftest.dev`, `openpolicyagent.org`, `safeguard.sh`), `36/36` bằng chứng `[Verified]` khớp đĩa, `git status` sạch ngoài `docs/tdq/`/`docs/workinglog/`, `0 .pyc`.

---

### Phần 1 — Kiểm kê Thực nghiệm & 5 Cơ chế Gốc rễ (`EV-RCA-01..15`)

| Giai đoạn / Nhóm | Số báo cáo | Tổng `lech_spec` | `--kind scope` (Nhiễu đường dẫn) | Lệch thật (`metric`/`criteria`) | Ghi chú xác thực (`docs/tdq/reports/`) |
|---|---:|---:|---:|---:|---|
| Kho lịch sử (`2026-07`..`2026-12`) | `239` | — | — | — | `07:11`, `08:66`, `09:15`, `10:42`, `11:81`, `12:24` |
| Tiền-`SDD2_MOC` tháng 12 (`#1..#21`) | `21` | `2` | `0` (`0.0%`) | `2` (`Q2`, `Q8`) | `19/21` có `0` lệch; `0/21` `--kind scope`; `16` báo cáo nền trọng tâm `12-03..12-14` có `15/16` bằng `0` |
| Hậu-`SDD2_MOC`: `2026-12-14-1611` | `1` | `16` | `16` (`100%`) | `0` (`0%`) | Chia mô-đun `M10`, `docs/architecture/`, `token-budget.json`, `install.ps1`, `graphify-out/` |
| Hậu-`SDD2_MOC`: `2026-12-15-0014` | `1` | `5` | `5` (`100%`) | `0` (`0%`) | `docs/architecture/`, `2` test file, `install.py` (đã ghi ở `Plan T2.1:114` nhưng bị rơi), `graphify-out/` |
| Hậu-`SDD2_MOC`: `2026-12-15-0330` | `1` | `20` | `18` (`90.0%`) | `2` (`10.0%`) | `8` dẫn xuất/mirror/doc + `7` QC vòng 1-2/OS + `3` Rust `tests.rs` vs chỉ `#18 Q4` & `#19 Q6` |
| **Tổng hậu-`SDD2_MOC` (`3` đợt)** | **`3`** | **`41`** | **`39/41` (`95.1%`)** | **`2/41` (`4.9%`)** | Xác nhận `95.1%` hàng đợi duyệt là nhiễu phạm vi hành chính |

1. **Hàng đợi đơn kênh & chặn `idle` vô điều kiện:** `cmd_lech_add` (`lifecycle.rs:463-507`, `tdq_state_lifecycle.py:900-917`) gom chung `metric`, `scope`, `behavior` vào một danh sách `cho`; `gates.rs:610-622` chặn đóng phiên trên mọi mục `cho`, còn `guards.rs:1575-1617` và `gates.rs:444-479` chỉ có 2 mức Cho/Chặn, thiếu làn cảnh báo.
2. **`is_exempt_scope_path` hẹp, `is_test_rel_path` lỏng lẻo & `CORE_HUB_FILES` thiếu:** `is_exempt_scope_path` (`storage.rs:1962-1969`) bỏ sót `*/tests.rs` và chưa tách `logs/**` hay dẫn xuất SSOT; `is_test_rel_path` (`storage.rs:2964-2986`) mở `*test*` khắp kho; `CORE_HUB_FILES` (`storage.rs:1759-1771`) thiếu `plan_cmd.rs`, `lifecycle.rs`, `approve.rs`, `verify_cmd.rs`, `tdq_meta_gate.py`, `bin/*`, `prebuilt/**`, `tools/patches/agy_*` kèm mô-đun chia tách; `resolve_rel_within_workspace` (`storage.rs:2706`) lệch case-folding giữa Windows và macOS `darwin` (`tdq_verify.py:678`).
3. **`iter_plan_tasks_and_dod` bỏ qua `## QC vòng N`:** `storage.rs:2462-2503` (`L2480-2483`) và `tdq_verify.py:503-534` gạt sạch đường dẫn trong `## QC vòng N`, buộc mọi file vá QC ngoài `Chạm:` đầu đều phải xin `lech_spec --kind scope`.
4. **Thiếu tiền kiểm `Test:` (`split_safe_and_subcommands`) ở `plan --check-all` & `R14`:** `split_safe_and_subcommands` (`verify_cmd.rs:298`) không được gọi ở `plan_cmd.rs:3687-3716` hay `approve.rs:725-850`, khiến lệnh gãy (`tdq_meta_gate.py` trần đụng `632` dòng Việt cũ & `1,235` `doc_lint`, `i18n_check.py` trần exit `2`, `uv run` thiếu `pyproject.toml`, SLA `< 0.4s` đụng `test_live_rungs_and_smoke_always_run_even_warm`) bị băm cứng vào `cmd_sha256`.
5. **Lệch cổng `check_report_ledger_gate` <-> `lech_spec` & bỏ rơi tệp gốc:** `build_lech_item` thiếu `ledger_entry_id`/`backup_ref`, `cmd_lech_decide` thiếu hoàn tác, `check_report_ledger_gate` (`gates.rs:493-535`) bỏ qua ngoại lệ `duyet`, còn `extract_paths_from_text` (`storage.rs:2247-2268`) rớt tệp gốc không `/` như `install.py` (`0014` `#4`).

---

### Phần 2 — Kiến trúc Thiết kế Mới & Hóa giải Hiến chương `K-1..K-5`

| Thành phần kiến trúc | Thiết kế đã chốt trong `blueprint-2lane-architecture.md` | Ràng buộc an toàn & Parity |
|---|---|---|
| **Bộ phân loại 4 Tầng tuần tự** (`Resolve+Fold -> Tier 0 -> Tier 3 -> Tier 2a -> Tier 1 -> Tier 2b/c/d -> Tier 4`) | Tier 0 chặn symlink/`..` thoát kho/bí mật/nội bộ (`docs/tdq/{.tdq-runtime,memory}/**`, `.git/**`); Tier 1 `docs/tdq/**`+`docs/workinglog/**`; Tier 2 (`scope_audit_warnings` phi-chặn) cho `logs/**`/`artifacts/*.{log,jsonl}`, `tests/**/*.py`, `hooks/rust/**/tests/**`, `*/tests.rs` đạt `#[cfg(test)]`, SSOT `docs/architecture/`+`token-budget.json` khi `check_master_status == "current"`, và vá `## QC vòng N` không chạm Hub (`<= 10` tệp); Tier 3/4 chặn cứng `lech_spec`. | `resolve_rel_within_workspace` chạy trước giữ `./src/../src/a.py` (`test_sdd2_p1_ledger.py:502-503`); ép `.to_ascii_lowercase()` ở Tier 2a trên cả Linux; `read_plan_allowed_files_for_guard` hợp nhất `## QC vòng N` khi `qc`. |
| **`CORE_HUB_FILES` (`34` mục) & 7 lớp chống giả mạo** | Mở rộng từ `11` lên `34` mục (thêm `plan_cmd`, `lifecycle`, `approve`, `schema`, `verify_cmd`, `finish_cmd`, `archify_status`, `doc_lint_cmd/**`, `team_cmd/**`, `swarm_scope`, `v2_policy`, `plan_grants`, `tdq_state_lifecycle`, `tdq_state_io`, `tdq_plan_scaffold`, `tdq_meta_gate`, `doc_lint`, `tdq_finish`, `tdq_archify`, `build_agy_plugin`, `tools/patches/agy_*`, `bin/*`, `plugins/.../bin/*`, `prebuilt/**`). | Miễn `Chạm:` Hub hợp lệ qua suốt `implement \| qc \| report` (`gates.rs:470`); bỏ comment `//`/`/* */` trong `mod.rs` anh em khi kiểm `#[cfg(test)]` & cấm `pub` export thô trong `tests.rs`; nâng `is_core_hub_file` hỗ trợ glob `*` / `**`. |
| **CLI `hub-backup` (`GIT_INDEX_FILE`) & `lech bac` 1 tệp** | `PreToolUse` tra cứu `<= 15 ms` (`K-3`), từ chối Hub ngoài `Chạm:` kèm 1 lệnh `tdq state lech hub-backup`. CLI lọc `is_secret_blocked_path`, tạo commit qua `GIT_INDEX_FILE` tạm + `refs/tdq-backups/<slug>/<id>` (`id` số nguyên `u64/int`), hỗ trợ tệp Hub mới (`pre_edit_blob_sha=null`) và giữ bit `100755`/`100644`. `lech bac` hoàn tác đúng 1 tệp qua `git cat-file blob` + xóa sạch receipt toàn bộ ledger khi chạm Hub. | Không chạm `.git/index`, giữ nguyên `git_head` (`gates.rs:434`) & các dirty edit khác; lưu cảnh báo tách biệt vào `docs/tdq/artifacts/<slug>/scope-warnings.jsonl` bảo toàn `schema_version = 6` (`K-2`). |
| **`plan --check-all` & `--waiver` (`fallback_cmd_sha256`)** | Bổ sung `extract_plan_dry_check_entries` (giữ nguyên 1-arg `extract_plan_ledger_spec`), tái sử dụng `split_safe_and_subcommands` (`verify_cmd.rs:298`), bỏ qua cờ Python (`-B/-X/-u/-E/-s`), bắt `--files` khác rỗng (`tdq_meta_gate.py:484`), kiểm `R14`, mở rộng `extract_paths_from_scope_line` trên `Chạm:`. Đóng băng `fallback_cmd_sha256` ở `approve plan` cho `tdq verify --waiver`, đối soát 4 điều kiện ở `check_report_ledger_gate` (kể cả `snap.is_none()`). | Giữ nguyên lệnh cấm `--cmd` tự do ở `verify_cmd.rs:59-62`; 100% tương thích xuôi ngược Rust <-> Python (`K-1`). |

---

### Phần 3 — Hướng dẫn Chuyển Pha Nâng cấp `build` (`escalate-to-build`)

Vì yêu cầu hiện tại có `work_kind = investigate`, toàn bộ mã nguồn sản phẩm được giữ nguyên tuyệt đối. Khi bạn xem xong báo cáo và muốn triển khai sửa mã nguồn theo `blueprint-2lane-architecture.md`, có thể gọi lệnh chuyển pha trực tiếp sang đợt build với 3 đợt `Chạm:` đã chốt sẵn:
- **Lệnh kích hoạt đề xuất (khi bạn yêu cầu):** `tdq state escalate-to-build --by "<lời duyệt của bạn>"`
- **Đợt 1 (`Storage + Guard Parity`):** `hooks/rust/tdq-dispatch/src/storage.rs`, `scripts/tdq_verify.py`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs`.
- **Đợt 2 (`Backup + Ledger + Gates`):** `hooks/rust/tdq-dispatch/src/cli/state_cmd/{lifecycle,gates,schema,approve}.rs`, `scripts/tdq_{state_lifecycle,state_gates,state_io,plan_scaffold}.py`, `hooks/rust/tdq-dispatch/src/cli/{plan_cmd,verify_cmd}.rs`.
- **Đợt 3 (`Tests + Build/Mirror 4 OS`):** `tests/test_sdd2_2lane_classification.py`, `tests/test_sdd2_p1_ledger.py`, `hooks/rust/tdq-dispatch/src/cli/state_cmd/tests.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/tests.rs`, `cargo test --locked` và `tools/build_agy_plugin.py --verify`.

**Đầu ra:** [blueprint-2lane-architecture.md](file:///Users/tdq/Documents/TDQ-Workflow-Antigravity/docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/blueprint-2lane-architecture.md), [research/2026-12-15-2216-lech-spec-noise-rca.md](file:///Users/tdq/Documents/TDQ-Workflow-Antigravity/docs/tdq/research/2026-12-15-2216-lech-spec-noise-rca.md), [qc/2026-12-15-2216-lech-spec-noise-rca.md](file:///Users/tdq/Documents/TDQ-Workflow-Antigravity/docs/tdq/qc/2026-12-15-2216-lech-spec-noise-rca.md) · **Tạo tác:** `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/` (`sources.jsonl` `22` mục với `14/14` web `HTTP 200`, `evidence.jsonl` `36/36` `[Verified]`, `shards/shard-1..3*.md`) · **Archify HTML:** `docs/tdq/reports/2026-12-15-2216-lech-spec-noise-rca.html`
**Giới hạn:** (`lsp_bo_qua`: tự miễn cho `work_kind=investigate`); `0` chỉnh sửa mã nguồn sản phẩm nên chưa biên dịch `cargo test` trên thiết kế mới; các hành vi Windows (`100755` NTFS index fallback) và Linux (`.LOG` casing tại `storage.rs:1990`) được kiểm chứng từ mã nguồn tĩnh kèm test hiện hành trên macOS (`darwin-arm64`), sẽ được kiểm định chạy thật khi nâng cấp `escalate-to-build`.
**Lệch spec chờ duyệt:** không có
**Git:** chưa commit (`0` thay đổi mã sản phẩm ngoài `docs/tdq/`/`docs/workinglog/`)

## Thời gian
Request `2026-12-15-2216-lech-spec-noise-rca` · lane full · opened at 2026-12-15T22:17:56+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| analyze | 8 min | 4 min [partial] | 39s [partial] | — [unavailable] | 4 min [partial] | 4 min [partial] | 1 |
| spec | 37 min | 11 min [partial] | 2 min [partial] | — [unavailable] | 11 min [partial] | 25 min [partial] | 1 |
| plan | 4 min | 4 min [partial] | 1 min [partial] | — [unavailable] | 4 min [partial] | 19s [partial] | 1 |
| implement | 11 min | 11 min [partial] | 5 min [partial] | — [unavailable] | 11 min [partial] | 0s [partial] | 1 |
| qc | 10 min | 9 min [partial] | 3 min [partial] | — [unavailable] | 10 min [partial] | 16s [partial] | 1 |
| report | 0s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| Total | 1h 09min | 40 min [partial] | 11 min [partial] | — [unavailable] | 40 min [partial] | 30 min [partial] |  |

Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
- api_request_seconds: missing_pairs,unreadable_or_uncertain_source
- tool_call_seconds: unreadable_or_uncertain_source
- background_job_seconds: schema_has_no_confirmed_lifecycle
- observed_union_seconds: missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
- unattributed_seconds: wall_minus_observed_union;missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
Chat interview wait: 4 min (1 turn(s))

## Thân PR (soạn sẵn)
KHÔNG ÁP DỤNG (phi lập trình — `Work kind: investigate`)
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-15-2216-lech-spec-noise-rca.manifest.json -->
<!-- manifest_digest: e4922592bc2e2c516e5e0cd3213be4ceb79bb62cc315afa095c8bf1561299d63 -->
<!-- tdq-archify-binding:end -->