# BIÊN BẢN KIỂM ĐỊNH ĐỘC LẬP (`ultra`) — Phân tích Gốc rễ Nhiễu `lech_spec` & Kiến trúc Lọc 2 Làn

Ngày: 2026-12-15 · Mã yêu cầu: `2026-12-15-2216-lech-spec-noise-rca` · Vòng: 2 (`QC1.1`) · Mức QC: `ultra` · Work kind: `investigate`
Hồ sơ kiểm định: `QC-RES` + DoD `Q1..Q5` · Đội kiểm định: `tdq-qc-tester` (`ee00b6e6`) & `tdq-reviewer` (`2210c670`)
**Phán quyết tổng: `PASS` (`0 CRIT` · `0 HIGH` · `0 MED` · `Q1..Q4` ĐẠT, `Q5` chờ xuất Báo cáo `T3.2`)**

---

## 1. Bảng Tổng hợp Kiểm định `Q1..Q5` & Chuẩn `QC-RES`

| Hạng mục | Tiêu chí kiểm định (`Spec §6` / `Plan DoD`) | Bằng chứng xác thực độc lập | Phán quyết |
|---|---|---|---|
| **Q1** | Thống kê thực nghiệm trên `24` báo cáo tháng 12 (`19` trọng tâm, `239` lịch sử), `0/21` tiền-SDD2 có `--kind scope`, `39/41` (`95.1%`) vs `2/41` (`4.9%`), cùng `>= 10` bằng chứng `[Verified]` cho `5` cơ chế | `tdq-qc-tester` (`ee00b6e6`) đối soát đủ `239` báo cáo (`07:11..12:24`), `21` tiền-SDD2 (`Q2` ở `0029:47`, `Q8` ở `0127:44`), `3` hậu-SDD2 (`16+5+20=41`), `36/36` bằng chứng `[Verified]` (`Q1_POST_FIX_PASS 36`) và `25+` tham chiếu `file:line` chính xác `100%`. | **PASS** |
| **Q2** | Kiến trúc phân loại 4 tầng, `CORE_HUB_FILES` mở rộng, chống giả mạo (`symlink`/`..`/case/`*test*`/`*/tests.rs` `#[cfg(test)]`/log/SSOT), bảo toàn `K-1..K-5` | `tdq-reviewer` (`2210c670`) Vòng 2 xác nhận fix sạch `CRIT #1..#3`, `HIGH #5`, `MED #7`: miễn `Chạm:` Hub qua `implement\|qc\|report`, gộp `resolve+fold_scope_case`+chữ thường Linux trước Tier 0/2a, giữ `./src/../src/a.py` (`test_sdd2_p1_ledger.py:502-503`), `34` mục `CORE_HUB_FILES`, bỏ comment `mod.rs` & kiểm export `tests.rs`. | **PASS** |
| **Q3** | Giao thức ngoài hook `hub-backup` (`GIT_INDEX_FILE` + `refs/tdq-backups/...`), `lech bac` 1 tệp, tiền kiểm `split_safe_and_subcommands` + `R14`, `fallback_cmd_sha256` & `check_report_ledger_gate` | Xác nhận `id` số nguyên tương thích `tdq_state_lifecycle.py:909`, hỗ trợ tệp Hub mới (`pre_edit_blob_sha=null`) & `pre_edit_mode` `100755`/`100644`, xóa toàn bộ `ledger.entries` (`allowed_files`/`related_tests`, bỏ `cone_files`) khi `is_core_hub_file`, đóng băng `fallback_cmd_sha256` tại `approve plan` giữ lệnh cấm `--cmd` (`verify_cmd.rs:59-62`), xử lý `snap.is_none()` (`gates.rs:432-440`), giữ `extract_plan_ledger_spec(&raw)` 1 tham số. | **PASS** |
| **Q4** | Triangulation đa nguồn (`>= 9` web `HTTP 200`, `>= 2` nguồn độc lập/luận điểm), `100%` `[Verified/Inferred/Disputed]`, Bảng Mâu thuẫn giữ `K-1..K-5`, sẵn sàng `escalate-to-build` | `sources.jsonl` có `22` mục (`8` mã nguồn + `14` web kiểm sống `curl -sIL` đạt `14/14` `HTTP 200`, đã thay URL `nhimg.org` `403` bằng `conftest.dev`/`openpolicyagent.org`/`safeguard.sh`), `6` hàng mâu thuẫn `C1..C6` và lộ trình `Chạm:` `3` đợt xác thực tồn tại trên đĩa (`MISSING: []`). | **PASS** |
| **Q5** | Ranh giới chỉ đọc (`0` diff mã sản phẩm, `0 .pyc`), biên bản `QC-RES` đạt `PASS`, `cli lint` + `archify verify` + `tdq_meta_gate --files` + Tailscale `HTTP 200` | `git status` sạch ngoài `docs/tdq/`/`docs/workinglog/`, `PYC_SCRIPTS_PLUGINS=0`, `sync_plugin_scripts --check` `0` lệch; `research.md`, `blueprint-2lane-architecture.md` & `qc/*.md` pass `cli lint` `exit 0`; bước xuất Báo cáo & HTML chuyển sang `T3.2` (`phase=report`). | **IN_PROGRESS (`T3.2`)** |

---

## 2. Kết quả Kiểm định Độc lập Hai Vòng (`ultra`)

1. **Vòng 1 (`NEEDS_REVISION` từ `tdq-reviewer` + `PASS (4 LOW)` từ `tdq-qc-tester`):**
   - `tdq-qc-tester` (`ee00b6e6`) xác thực `25+` `file:line`, `14/14` web URL `HTTP 200`, kiểm chứng sống `tdq_meta_gate.py` trần (trả `FAIL 2/4`, `1,235` `doc_lint` & `632` dòng Việt trong `96` file `scripts/`) và `i18n_check.py` trần (`exit 2`), đồng thời nêu `4` lưu ý `LOW` (`cone_files` -> `allowed_files`/`related_tests`, thiếu `verify_cmd.rs` ở `§7`, `:2297` -> `validate_child_rel_path` `:626-641`, `read_plan_allowed_files_for_guard` khi `qc`).
   - `tdq-reviewer` (`2210c670`) phát hiện `4` `CRIT`, `2` `HIGH`, `1` `MED`, `1` `LOW`: (1) Tier 3 vô tình chặn `Chạm:` Hub tại `qc|report`; (2) thiếu `docs/tdq/.tdq-runtime/**`, `docs/tdq/memory/**`, `.git/**` ở Tier 0 & kẽ hở `.LOG`/`.sh` trên Linux; (3) từ chối `..` trước chuẩn hóa làm gãy `test_sdd2_p1_ledger.py:502-503` + `"L-12"` gây sập `tdq_state_lifecycle.py:909`; (4) `tdq verify --waiver` đụng lệnh cấm `--cmd` (`verify_cmd.rs:59-62`) + thiếu `snap.is_none()`; (5) thiếu các mô-đun chia tách trong `CORE_HUB_FILES` & lỗi `§7`; (6) `hub-backup` thiếu nhánh file mới (`pre_edit_blob_sha=null`), giữ mode `100755` và xóa đủ receipt khi rollback Hub; (7) bỏ comment `mod.rs`, cờ Python `-B/-X`, `--files` rỗng (`:484`), giữ 1-arg `extract_plan_ledger_spec`; (8) chuẩn hóa `validate_child_rel_path` `:626-641` & schema `scope-warnings.jsonl`.
2. **Vòng `QC1.1` (Đã vá & Tái kiểm định `PASS`):**
   - Toàn bộ `8` phát hiện của `tdq-reviewer` và `4` lưu ý của `tdq-qc-tester` đã được vá vào `plan`, `blueprint-2lane-architecture.md`, `research.md`, `sources.jsonl`, `evidence.jsonl`, `shards/shard-2..3*.md`.
   - `tdq-qc-tester` (`ee00b6e6`) tái kiểm: **`FRESH VERDICT: PASS`** (`0 CRIT`, `0 HIGH`, `0 MED`, `0 LOW` tồn đọng; `Q1..Q4` `PASS`, `0` drift mã sản phẩm, `0 .pyc`, `cli lint` `exit 0`).
   - `tdq-reviewer` (`2210c670`) tái kiểm: **`CONCLUSION: PASS`** (`0 CRIT`, `0 HIGH`, `0 MED`; đồng bộ nốt chi tiết nhỏ ở `shard-3:21` cho tệp Hub mới `existed_at_backup: false`).
   - Toàn bộ quy trình giữ `0` chỉnh sửa mã nguồn sản phẩm, `0` mocking, `0` `.pyc`.
