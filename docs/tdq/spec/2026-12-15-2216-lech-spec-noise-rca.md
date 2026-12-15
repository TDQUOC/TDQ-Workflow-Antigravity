# SPEC — Phân tích gốc rễ nhiễu `lech_spec` & Thiết kế cơ chế lọc 2 làn SDD 2.0

Ngày: 2026-12-15 · Bản: 1.1 · Brief: ../brief/2026-12-15-2216-lech-spec-noise-rca.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: investigate · Domain: deep-research · Secondary lenses: security, code-build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Đợt điều tra này tìm tận gốc lý do cơ chế khóa phạm vi liên tục báo hàng chục mục cần duyệt dù phần lớn chỉ là sửa kiểm thử hoặc tệp đồng bộ phụ. Từ bằng chứng mã nguồn và đối chiếu chuẩn công nghiệp, nhóm sẽ thiết kế bộ lọc hai làn rõ ràng. Tệp nhật ký và bài kiểm thử chất lượng chỉ phát cảnh báo nhẹ, không gây tắc phiên. Sai lệch đặc tả thật hoặc sửa tệp lõi bất ngờ vẫn bị chặn chờ bạn duyệt cùng bước sao lưu tự động an toàn.

## 1. Mục tiêu & phạm vi
- Mục tiêu: Thực hiện phân tích nguyên nhân gốc rễ (`RCA`) bằng bằng chứng thực nghiệm đối với hiện tượng nhiễu `lech_spec` hậu `SDD 2.0` (`39/41 = 95.1%` mục chỉ là `--kind scope`), đối chiếu đa nguồn chuẩn SOTA bên ngoài (`>= 2` nguồn độc lập/luận điểm), và hoàn thiện bản thiết kế kiến trúc 2 làn + giao thức `auto-commit backup` + tiền kiểm `Test:` sẵn sàng nâng cấp sang pha `build` (`escalate-to-build`).
- Trong phạm vi: Kiểm toán đọc-chỉ mã nguồn Rust (`storage.rs`, `gates.rs`, `lifecycle.rs`, `guards.rs`, `plan_cmd.rs`, `verify_cmd.rs`) và Python parity (`tdq_verify.py`, `tdq_state_gates.py`, `tdq_meta_gate.py`, cùng module kiểm tra readiness hiện hành); thống kê thực nghiệm `19` báo cáo trọng tâm (`16` tiền-SDD2 và `3` hậu-SDD2) đối chiếu cùng `24` báo cáo tháng 12 / `239` tổng lịch sử; nghiên cứu đa nguồn Policy-as-Code (`warn` vs `deny`), `CODEOWNERS`, `linguist-generated`, `NIST SP 800-204D`, chống mỏi cảnh báo và snapshot git tạm qua `GIT_INDEX_FILE`/`update-ref`; thiết kế chi tiết kiến trúc sửa lỗi kèm phương án chống giả mạo và khôi phục an toàn lưu tại `docs/tdq/{research,artifacts,plan,qc,reports}/`.
- NGOÀI phạm vi: Giữ `0` chỉnh sửa đối với mã nguồn sản phẩm (`hooks/`, `scripts/`, `plugins/`, `tests/`, `bin/`) trong toàn bộ request `investigate` này; chỉ thực thi sửa code sau khi người dùng đọc báo cáo thiết kế cuối cùng và chủ động yêu cầu `escalate-to-build`. Không bật `/swarm` mới trong phiên này.

## 1b. Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ | Đối chiếu đa nguồn chuẩn Policy-as-Code (`warn` vs `deny`), quản trị monorepo (`CODEOWNERS`, `linguist-generated`), và cơ chế giảm mỏi duyệt |
| Interview | CÓ | Đã hoàn tất Vòng 1 bằng bảng Markdown thuần, chốt tách 2 làn, giữ `log`/`test file QC` ở mức `warning`, và `auto-commit backup` trước khi sửa `Hub` |
| PRE-SPEC-UX-AUDIT | CÓ | PASS (`v1.1` đã xử lý đủ 2 CRIT, 2 HIGH, 1 MED + 2 LOW từ `tdq-reviewer`) |
| QC độc lập (agent) | CÓ | Bắt buộc kích hoạt `muc_qc=ultra` (`QC-RES`), chạy `tdq-qc-tester` và `tdq-reviewer` đối chiếu chứng cứ, chống giả mạo và kiểm định URL trước báo cáo |

## 1c. Hoàn chỉnh MVP
Archetype: non-code: deep-research
| ID | Hạng mục | Trạng thái | Tiêu chí EARS (5 mẫu: Luôn/KHI/KHI ĐANG/NẾU LỖI/NƠI -> PHẢI) | Oracle (Example-GWT/Property/Metric) | Đối chiếu |
|---|---|---|---|---|---|
| M1 | Thống kê thực nghiệm & Xác minh 5 Nguyên nhân gốc (`RCA`) | INCLUDED | KHI kiểm toán bộ báo cáo `docs/tdq/reports/*.md` (`19` báo cáo trọng tâm đối chiếu cùng `24` báo cáo tháng 12 / `239` lịch sử) và mã nguồn Rust/Python (`storage.rs`, `gates.rs`, `lifecycle.rs`, `guards.rs`, `plan_cmd.rs`, `verify_cmd.rs`, `tdq_verify.py`, `tdq_state_gates.py`, `tdq_meta_gate.py`, kiểm tra readiness), HỆ THỐNG PHẢI định lượng chính xác tỷ lệ nhiễu vs lệch thật (`39/41` vs `2/41`) và chứng minh cả 5 cơ chế sinh nhiễu kèm trích dẫn `file:line` thật; NẾU LỖI thiếu trích dẫn nguồn hoặc phát hiện mâu thuẫn số liệu giữa các báo cáo, PHẢI đối soát lại trực tiếp từng tệp báo cáo và ghi vào Bảng Mâu thuẫn | Metric | §2#1, §2#2 |
| M2 | Thiết kế Lọc 2 Làn (`blocking` vs `scope_audit_warnings`), `CORE_HUB_FILES` & Chống giả mạo | INCLUDED | NƠI nào phát sinh sửa tệp thuộc nhóm `log` (`docs/tdq/logs/**`, `docs/tdq/artifacts/**`), `test file QC` (chỉ Python `tests/**`, Rust `hooks/rust/**/tests/**`, hoặc `*/tests.rs` có chứa `#[cfg(test)]`), tệp dẫn xuất SSOT xác thực (`docs/architecture/`, `scripts/defaults/token-budget.json` kèm dấu vết lệnh SSOT hợp lệ), hoặc thay đổi không-chạm-Hub khai báo hợp lệ trong `## QC vòng N`, HỆ THỐNG PHẢI thiết kế làn `scope_audit_warnings` chỉ ghi cảnh báo không chặn `phase=idle`; LUÔN mở rộng `CORE_HUB_FILES` (thêm `plan_cmd.rs`, `lifecycle.rs`, `approve.rs`, `verify_cmd.rs`, `tdq_state_lifecycle.py`, `tdq_plan_scaffold.py`, `tdq_meta_gate.py`, `doc_lint.py`, `bin/*`, `prebuilt/**`, `tools/patches/agy_*`) và giữ chặn cứng `lech_spec` cho đổi `metric`, đổi `behavior`/`gate`, sửa runtime ngoài `Chạm:` và chạm `CORE_HUB_FILES`; NẾU LỖI `is_test_rel_path` gặp `*test*` trong `scripts/`/`src/`, `*/tests.rs` thiếu `#[cfg(test)]`, phát hiện symlink hoặc `..`/lệch chữ hoa-thường thoát kho, PHẢI từ chối hạ mức cảnh báo và giữ chặn Fail-Closed | Property | §2#2, §2#3 |
| M3 | Thiết kế Giao thức `auto-commit backup` qua `GIT_INDEX_FILE` & Rollback 1 tệp `lech bac` | INCLUDED | KHI pha `qc` (hoặc vá nóng `implement`) chạm tệp `CORE_HUB_FILES` ngoài `Chạm:`, HỆ THỐNG PHẢI giữ `PreToolUse <= 15 ms` (từ chối sửa thô kèm 1 lệnh gọi CLI trước khi chạm thay vì chạy `git` trong hook) và thiết kế CLI `hub-backup` dùng temporary `GIT_INDEX_FILE` + `commit-tree` + `update-ref` lưu snapshot 1 tệp vào `refs/tdq-backups/<slug>/<id>` (đã lọc `is_secret_blocked_path`, giữ nguyên `git_head` để không làm gãy `entry_receipt_valid` và không gộp sửa đổi bẩn khác), đồng thời đẩy mục chặn `lech_spec` (`cho`) chờ duyệt cuối hoặc hoàn tác đúng 1 tệp qua `cmd_lech_decide`/`lech bac`; NẾU LỖI kho git đang xung đột merge/rebase, kẹt symlink hoặc dính tệp bí mật, PHẢI từ chối sao lưu mù quáng và báo lỗi tường minh | Example-GWT | §2#2, §2#3 |
| M4 | Thiết kế Tiền kiểm `Test:` (`split_safe_and_subcommands`) & Khớp cổng `spec-ledger` | INCLUDED | KHI hoàn tất thiết kế pha `Plan` và `Report`, HỆ THỐNG PHẢI chỉ rõ cơ chế tiền kiểm khô lệnh `Test:` trong `plan_cmd.rs` tái sử dụng bộ tách `split_safe_and_subcommands` (`verify_cmd.rs:298`, kiểm tồn tại tệp kịch bản, cờ bắt buộc như `--files`, và kiểm sàn phần cứng `R14` trước khi khóa `cmd_sha256`), khóa tìm tệp gốc không gạch chéo của `extract_paths_from_text` vào đúng dòng `Chạm:` có tệp tồn tại thực (tránh nhận nhầm chuỗi như `related_tests`), gắn `ledger_entry_id` (`entry.id`) + `target` vào `build_lech_item`, và sửa `check_report_ledger_gate` sao cho `duyet` chỉ mở khóa phần lệch đã duyệt khi vẫn còn đủ `git_head` tươi + `worktree_diff_sha256` tươi + receipt dự phòng `exit == 0`; NẾU LỖI thiếu bằng chứng chạy lại hoặc sai `git_head`/`diff_sha256`, PHẢI giữ cổng chặn cứng | Example-GWT | §2#2, §2#3 |
| M5 | Đối chiếu Đa nguồn SOTA & Bảo toàn Hiến chương `K-1..K-5` | INCLUDED | LUÔN bảo đảm mỗi luận điểm thiết kế cốt lõi (`warn` vs `deny`, chống mỏi duyệt, `generated/CODEOWNERS` scoping, atomic `GIT_INDEX_FILE`/`update-ref` rollback) PHẢI được đối chiếu từ `>= 2` nguồn độc lập trong `sources.jsonl` (`0` dead link, `100%` gắn `[Verified]`/`[Inferred]`/`[Disputed]`), lập Bảng Mâu thuẫn và kiểm chứng bảo toàn toàn bộ `K-1..K-5` (`schema_version=6`, `hooks.json 3/5`, `PreToolUse <= 15 ms`, `AGENTS <= 2,500 B`, tách Zone 1/2); NẾU LỖI có bước ghi thêm dữ liệu làm phình `state.json` hoặc tăng độ trễ `PreToolUse > 15 ms`, PHẢI chuyển telemetry cảnh báo sang `artifacts/` hoặc ghi đồng bộ tối thiểu | Metric | §2#1, §2#4 |
| M6 | Hồ sơ Kiến trúc Sẵn sàng Nâng cấp `build`, QC Ultra & Báo cáo Archify Drilldown | INCLUDED | KHI đóng pha điều tra (`report`), HỆ THỐNG PHẢI hoàn tất `docs/tdq/research/`, `docs/tdq/artifacts/<slug>/sources.jsonl` + sơ đồ thành phần, biên bản kiểm định `ultra` `QC-RES` của `tdq-qc-tester` và `tdq-reviewer`, cùng `docs/tdq/reports/<slug>.{md,html,manifest.json}` đạt `tdq lint` exit `0`, `archify verify` `current` và phục vụ HTTP `200` qua Tailscale Serve kèm bản đồ `Chạm:` sẵn sàng cho người dùng bật `escalate-to-build` | Metric | §2#3, §2#4, §2#5 |

## 2. Đầu ra cụ thể
| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Hồ sơ Nguồn & Bằng chứng Triangulation | `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/sources.jsonl` | Đủ `>= 2` nguồn độc lập/luận điểm cốt lõi, `0` liên kết chết (`HTTP 200`), phân rõ `primary`/`secondary` |
| 2 | Báo cáo Nghiên cứu & RCA Thực nghiệm Mở rộng | `docs/tdq/research/2026-12-15-2216-lech-spec-noise-rca.md` | Bao phủ `100%` kiểm kê lịch sử (`19` trọng tâm / `24` tháng 12 / `239` lịch sử), 5 cơ chế Rust/Python + đường dẫn giả mạo, gắn đủ `[Verified/Inferred/Disputed]` & Bảng Mâu thuẫn |
| 3 | Bản Thiết kế Kiến trúc Lọc 2 Làn & Rollback Hub (Blueprint sẵn sàng `build`) | `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/blueprint-2lane-architecture.md` | Đặc tả rõ phân loại đường dẫn, ma trận `warning` vs `blocking`, giao thức `auto-commit backup` + `lech bac`, tiền kiểm `Test:`, tương thích `K-1..K-5` & parity Rust/Python |
| 4 | Biên bản Kiểm định Độc lập & Phản biện `ultra` (`QC-RES`) | `docs/tdq/qc/2026-12-15-2216-lech-spec-noise-rca.md` | `tdq-qc-tester` & `tdq-reviewer` ký đạt `PASS` (`0 CRIT`, `0 HIGH`, `0 MED`) cho cả tính đúng dữ liệu, bảo mật chống giả mạo và quy trình rollback |
| 5 | Báo cáo Tổng hợp Cuối & Archify Drilldown HTML | `docs/tdq/reports/2026-12-15-2216-lech-spec-noise-rca.{md,html,manifest.json}` | `tdq lint` exit `0`, `archify verify` `current`, URL Tailscale Serve trả HTTP `200` kèm hướng dẫn chuyển pha `escalate-to-build` |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc
```mermaid
flowchart LR
    Edit["Tác nhân sửa tệp hoặc lệch chỉ tiêu"] --> Tier{"Phân loại rủi ro"}
    Tier -->|"Log, test QC, dẫn xuất, vá QC ngoài tệp lõi"| Warn["Làn cảnh báo không chặn đóng phiên"]
    Tier -->|"Lệch chỉ tiêu, đổi tiêu chí, sửa tệp sản phẩm ngoài kế hoạch"| Block["Làn lệch thật chặn đóng phiên chờ duyệt"]
    Tier -->|"Vá QC chạm tệp lõi chưa khai báo"| Backup["Sao lưu tự động rồi đẩy vào làn chặn chờ duyệt"]
    Warn --> Gate["Tổng kết cuối phiên minh bạch"]
    Block --> Gate
    Backup --> Gate
```

Luồng thiết kế tách biệt rõ việc phát hiện lệch đặc tả thực chất khỏi các cập nhật vận hành tất yếu trong kiểm thử và sinh mã phụ trợ:

| Khía cạnh | Trước | Sau |
|---|---|---|
| Danh sách lệch chờ duyệt | Trộn chung lỗi phạm vi kiểm thử, đồng bộ tự động và lệch chỉ tiêu vào một hàng đợi chặn đóng phiên | Tách hai làn riêng: cảnh báo vận hành không chặn đóng phiên và hàng đợi lệch thật bắt buộc duyệt |
| Xử lý tệp kiểm thử và nhật ký | Mọi sửa đổi tệp kiểm thử mới hoặc nhật ký trong vòng kiểm định đều bắt mở ngoại lệ chặn | Chỉ ghi cảnh báo minh bạch khi nằm đúng vùng kiểm thử hoặc thư mục nhật ký quy chuẩn |
| Khi kiểm định phải sửa tệp lõi | Bị chặn ngang hoặc bắt khai báo thủ công dễ trôi lịch sử | Tự động tạo bản sao lưu trước khi sửa rồi đẩy thẳng vào danh sách lệch thật chờ duyệt cuối phiên |
| Khóa lệnh kiểm thử lúc lập kế hoạch | Chưa chạy thử cú pháp nên dễ hỏng lệnh rồi kẹt cổng báo cáo | Tiền kiểm cú pháp và nối kết quả ngoại lệ đã duyệt vào cổng đối soát cuối |

## 3. Cách tiếp cận & lý do
- **Delta:** `NEW tdq-lech-spec-2lane-rca` (thiết kế kiến trúc tách 2 làn cho bộ máy `SDD 2.0` v2.8.1+).
- **Drivers:** Số liệu thực nghiệm cho thấy trước `SDD 2.0`, `15/16` đợt làm việc có `0` `lech_spec`, nhưng ngay sau khi bật khóa `Chạm:` (`SDD2_MOC`), `39/41` (`95.1%`) mục `lech_spec` qua `3` đợt build chỉ là thủ tục mở đường dẫn `--kind scope` (tệp dẫn xuất/mirror, `## QC vòng N`, test phụ trợ, lệnh `Test:` gõ thiếu cờ) trong khi chỉ `2/41` (`4.9%`) là lệch ngưỡng/tiêu chí thật. Hiện tượng này gây mệt mỏi duyệt ("approval fatigue") và che mờ các lệch đặc tả thật.
- **Options & Outcome (MADR-lite):**
  - *Lựa chọn A (Chọn):* Phân **2 làn rạch ròi** (`scope_audit_warnings` phi-chặn cho `log`, `test file QC`, tệp dẫn xuất/mirror xác thực, vá `QC vòng N` không chạm Hub vs `lech_spec` chặn cứng cho lệch `metric`/`behavior`/`gate` và sửa tệp lõi/runtime ngoài `Chạm:`), kèm **`auto-commit backup` trước khi vá `Hub` ngoài `Chạm:`** và tiền kiểm `Test:` ở `plan --check-all`.
  - *Lựa chọn B (Loại):* Tự động miễn mọi sửa đổi ở pha QC kể cả tệp lõi (`Hub`) hoặc cho phép sửa đổi toàn bộ phạm vi xuống mức cảnh báo — bị loại vì phá vỡ hoàn toàn tính Fail-Closed của `SDD 2.0` và mở lỗ hổng bỏ qua kiểm soát trên `guards.rs`/`gates.rs`/`hooks.json`.
  - *Lựa chọn C (Loại):* Giữ nguyên 1 hàng đợi chặn duy nhất và chỉ mở rộng tĩnh danh sách `is_exempt_scope_path` — bị loại vì không giải quyết được `## QC vòng N` trên tệp thông thường, thiếu tiền kiểm `Test:`, và không có ranh giới chống giả mạo đường dẫn `.log`/`*test*`.
- **Consequences:** Giữ thiết kế tuân thủ chặt Hiến chương `K-1..K-5` (độ trễ `PreToolUse <= 15 ms`, tương thích `schema_version=6`), giảm mạnh tỷ lệ nhiễu duyệt hàng ngày nhưng vẫn giữ khóa cứng cho `CORE_HUB_FILES` và sai lệch đặc tả thật.

## 3b. Năng lực & công cụ
Phán quyết: `DÙNG` / `KHÔNG` (4 lý do đóng) / `NỀN`; giữ nhất quán bảng `B0` của Brief và bổ sung tác nhân kiểm định độc lập.
| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-deep` | plugin:`tdq-workflow-agy` | NỀN | Điều phối phân tích, phỏng vấn bảng thuần và memory `deep-research` |
| `tdq-spec` | plugin:`tdq-workflow-agy` | NỀN | Soạn Spec `investigate` theo chuẩn `R16`/`R18`/`R19` và `QC-RES` |
| `tdq-qc-report` | plugin:`tdq-workflow-agy` | NỀN | Kiểm định `QC-RES`, xuất báo cáo HTML `archify-drilldown` và trình bày `TDQ-PRES` |
| `tdq-workflow-agy_lsp` & `Grep` | MCP / tool | DÙNG | Truy vết cấu trúc `storage.rs`, `gates.rs`, `lifecycle.rs`, `guards.rs`, `plan_cmd.rs` và parity Python |
| `tdq-workflow-agy_tavily-primary` | MCP | DÙNG | Thu thập và kiểm tra URL `HTTP 200` cho chuẩn SOTA đa nguồn trong `sources.jsonl` |
| `tdq-qc-tester` & `tdq-reviewer` | agents | DÙNG | Chạy `PRE-SPEC-UX-AUDIT` và kiểm định độc lập mức `ultra` (`QC-RES`) trước khi xuất báo cáo |
| `26 skills khác` (`chrome-devtools`, `a11y-debugging`, `swarm`, `plugin`, v.v.) | built-in / plugin | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi
- **Bước thiết kế & đối soát:**
  1. **Kiểm toán sâu mã nguồn & thực nghiệm (Chỉ đọc):** Hoàn chỉnh đối chiếu dòng lệnh trên Rust (`hooks/rust/tdq-dispatch/src/`) và Python (`scripts/`), kiểm tra cả `extract_paths_from_text`, `is_exempt_scope_path`, `is_test_rel_path`, `iter_plan_tasks_and_dod`, `build_lech_item`, `cmd_lech_decide`, `check_report_ledger_gate`, `split_safe_and_subcommands` và `tdq_meta_gate.py`.
  2. **Thiết kế Bộ phân loại Phạm vi 4 Nhóm, Mở rộng `CORE_HUB_FILES` & Chống giả mạo:**
     - *Nhóm 1 (Free Exempt — chỉ chứng cứ/tài liệu quy trình nội bộ):* `docs/tdq/`, `docs/workinglog/`; chặn **symlink** (`symlink_metadata`) và duyệt thoát kho `..` trong cả Rust (`check_git_diff_scope`) và Python (`tdq_verify.py`).
     - *Nhóm 2 (`Warning-Only` — ghi `scope_audit_warnings`, không chặn `idle`):* Tệp `log` hợp lệ trong `docs/tdq/logs/**` hoặc `docs/tdq/artifacts/**`; bài kiểm thử `QC` đặt đúng chuẩn (`tests/**` của Python, `hooks/rust/**/tests/**`, hoặc `*/tests.rs` bắt buộc có `#[cfg(test)]`); tệp dẫn xuất SSOT xác thực (`docs/architecture/`, `scripts/defaults/token-budget.json`) chỉ khi đi kèm dấu vết lệnh SSOT hợp lệ; và sửa đổi không-chạm-Hub khai báo hợp lệ trong `## QC vòng N` trên tệp đã phân tách ranh giới. **Chống giả mạo Fail-Closed:** Thu hẹp `is_test_rel_path` (`storage.rs:2964`), cấm hạ `warning` cho `*test*` trong `scripts/`, `plugins/**/scripts/`, `*/tests.rs` thiếu `#[cfg(test)]`, hay mã runtime `src/**/*.rs` ngoài test; **thêm vào `CORE_HUB_FILES`** cả `plan_cmd.rs`, `lifecycle.rs`, `approve.rs`, `verify_cmd.rs`, `tdq_state_lifecycle.py`, `tdq_plan_scaffold.py`, `tdq_meta_gate.py`, `doc_lint.py`, `bin/*`, `hooks/rust/tdq-dispatch/prebuilt/**` và `tools/patches/agy_*` để không bao giờ bị miễn ở `Free Exempt` hay `Warning-Only` khi sửa tay ngoài `Chạm:`.
     - *Nhóm 3 (`Hub-Auto-Backup` Ngoài Hook & Blocking):* Giữ `PreToolUse` (`guards.rs`) thuần tra cứu `<= 15 ms` (`K-3`): nếu `qc` chạm `CORE_HUB_FILES` ngoài `Chạm:`, hook từ chối kèm 1 lệnh gọi CLI `tdq state lech hub-backup --file <path> --reason "..."`. CLI chạy preflight (không vướng merge/rebase, không symlink thoát kho, lọc `is_secret_blocked_path`), sau đó tạo snapshot 1 tệp bằng **temporary `GIT_INDEX_FILE` + `git commit-tree` + `git update-ref refs/tdq-backups/<slug>/<id>`** (giữ nguyên `git_head` tránh gãy `entry_receipt_valid` ở `gates.rs:434`, không trộn thay đổi bẩn khác), rồi tự động chèn bản ghi `lech_spec` trạng thái `cho` (`ledger_entry_id`/`target`/`backup_ref`) để ép user duyệt ở cuối hoặc hoàn tác đúng 1 tệp qua `cmd_lech_decide`/`lech bac`.
     - *Nhóm 4 (`Hard-Blocking lech_spec`):* Mọi thay đổi ngưỡng `metric`, tiêu chí `behavior`/`gate`, sửa tệp runtime ngoài `Chạm:` ở `implement`, và `CORE_HUB_FILES` ngoài `Chạm:`.
  3. **Thiết kế Tiền kiểm `plan --check-all` & Cổng `spec-ledger` <-> `lech_spec`:** Tái sử dụng `split_safe_and_subcommands` (`verify_cmd.rs:298`) để rà khô từng đoạn lệnh `&&`, kiểm tồn tại tệp + cờ bắt buộc + sàn vật lý `R14` trước khi khóa `cmd_sha256`; giới hạn tìm tệp gốc không gạch chéo của `extract_paths_from_text` chỉ trên dòng `Chạm:` trỏ tới tệp thật trong kho; thiết kế `build_lech_item` mang `entry.id` + `target` và sửa `check_report_ledger_gate` yêu cầu đồng thời `duyet` + `git_head` tươi + `worktree_diff_sha256` tươi + receipt chạy lại (`exit == 0`).
  4. **Đối chiếu SOTA & Kiểm định Ultra:** Xác thực `HTTP 200` cho cả `>= 9` nguồn (gồm `>= 2` nguồn về `GIT_INDEX_FILE`/`update-ref` snapshot), lập Bảng Mâu thuẫn giữ `K-1..K-5`, chạy kiểm định độc lập `tdq-qc-tester` + `tdq-reviewer` (`QC-RES`), rồi xuất Báo cáo + Archify HTML `HTTP 200` qua Tailscale Serve.
- **Hợp đồng bất biến:** Tuyệt đối giữ `0` chỉnh sửa ngoài `docs/tdq/`; giữ `K-3` (`PreToolUse <= 15 ms` vì git snapshot tách sang CLI ngoài hook); giữ nguyên `git_head` & working tree sạch bẩn ban đầu; không làm phình `state.json` phá `K-1` (`schema_version = 6`, telemetry cảnh báo dùng JSONL cô lập hoặc trường tùy chọn `#[serde(default)]`).

| Trạng thái/Đầu vào | Điều kiện (Guard) | Kết quả | Xử lý an toàn |
|---|---|---|---|
| Đường dẫn có `.log` hoặc `test` nằm trong `scripts/` / `src/` | Không thuộc `tests/**` hay `#[cfg(test)]` hoặc dính symlink/`..` | Từ chối hạ mức cảnh báo | Ép giữ chặn Fail-Closed (`CORE_HUB_FILES` hoặc `Chạm:`) |
| Vá `QC` chạm `CORE_HUB_FILES` ngoài `Chạm:` | `PreToolUse` chặn ghi thô giữ `K-3 <= 15ms` | Trả về đúng 1 lệnh CLI `hub-backup` | CLI snapshot 1 tệp qua temporary `GIT_INDEX_FILE` vào `refs/tdq-backups/...`, giữ `git_head` cố định và đẩy mục chặn `cho` |
| Lệnh hoàn tác `cmd_lech_decide` / `lech bac` | Người dùng từ chối mục `Hub` ở cuối | Hoàn tác cô lập đúng `1` tệp từ `backup_ref` | Giữ nguyên các tệp bẩn/chỉnh sửa hợp lệ khác, giữ sạch `worktree_diff_sha256` trước khi re-verify |
| Lệnh `Test:` ghép `&&` hoặc thiếu `--files` (như `tdq_meta_gate.py`) | Tiền kiểm `split_safe_and_subcommands` phát hiện lỗi | Chặn trước lúc khóa `spec-ledger` | Buộc sửa ngay dòng `Test:` ở bước lập Plan trước khi đóng băng |
| Mục `lech_spec` (`metric`/`behavior`) gắn `entry.id` được `duyet` | Kèm `git_head` tươi, `worktree_diff_sha256` tươi & receipt dự phòng `exit == 0` | Cổng `check_report_ledger_gate` mở khóa có điều kiện | Từ chối mở khóa nếu thiếu receipt chạy lại hoặc `git_head`/`diff` đã cũ |

## 3d. Mental Model cho Fresher Dev
- **Ẩn dụ:** Hãy coi kiểm soát phạm vi như cửa an ninh sân bay. Nếu giữ chung khách quên tháo đồng hồ vào phòng thẩm vấn với người mang vật cấm, thanh tra viên sẽ quá tải. Thiết kế hai làn mới giữ cổng cứng cho rủi ro thật và chỉ nhắc nhẹ thao tác kiểm thử hợp lệ.
- **Thuật ngữ:** Làm mòn cảnh báo xảy ra khi người duyệt phải bấm thông qua quá nhiều báo động giả mỗi ngày, dễ sinh thói quen bỏ qua cả sai lệch thật sự nguy hiểm.

## 4. Yêu cầu bắt buộc
- Tuân thủ nghiêm ranh giới `investigate`: `0` chỉnh sửa đối với mã nguồn sản phẩm, cấu hình hook, bài test hay nhị phân ngoài `docs/tdq/`.
- Giữ vững sự tách bạch từ phản hồi Vòng 1 của người dùng: `log` và `test file QC` chỉ cảnh báo `warning` (không báo lỗi `lech_spec`), lệch spec thật vẫn báo chặn đầy đủ, và vá QC chạm `Hub` ngoài `Chạm:` bắt buộc có `auto-commit backup` trước khi đẩy mục đó lên danh sách lệch thật chờ duyệt cuối.
- Toàn bộ tài liệu đầu ra phải đồng bộ tuyệt đối giữa `research`, `blueprint`, `qc` và `reports`; giữ nguyên các ràng buộc Hiến chương `K-1..K-5`.

## 5. Ràng buộc & rủi ro
Trích Hiến chương `docs/kien-truc.md`:
- `K-1..K-5`: `schema_version = 6`, `hooks.json` giữ đúng 3/5 sự kiện chuẩn, `PreToolUse <= 15 ms`, `AGENTS <= 2,500 B`, Zone 1 tự nhiên tách biệt Zone 2.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Nới lỏng `warning` sai cách tạo lỗ hổng vượt rào `Chạm:` | Tác nhân có thể đặt code sản phẩm vào file tên `*test*` hoặc `.log` | Khóa chặt theo cấu trúc thư mục test/log chuẩn + kiểm tra AST/thực thi + cấm mọi `CORE_HUB_FILES` |
| `auto-commit backup` làm sai `git_head` hoặc trộn rác dirty tree | Hỏng `entry_receipt_valid` hoặc lọt tệp bí mật vào git | Dùng CLI ngoài hook, temporary `GIT_INDEX_FILE` + `refs/tdq-backups/...` + lọc `is_secret_blocked_path`, khôi phục 1 tệp qua `lech bac` |
| Thiết kế sửa ở Rust nhưng bỏ sót Python parity (`tdq_verify.py`, `tdq_state_gates.py`) | Lệch hành vi giữa CLI Rust với fallback/tests Python | Lập bảng đối chiếu song song từng hàm Rust <-> Python ngay trong Blueprint |
| Đề xuất cấu hình `plan --check-all` chạy thật test nặng làm chậm pha `Plan` | Mất trải nghiệm tốc độ khi duyệt Plan | Chỉ chạy dry-check / kiểm tồn tại tệp + cờ CLI + rà sàn `R14` ở `plan --check-all`, không chạy full suite |

## 6. QC & Definition of Done
Miễn ngưỡng số `Đo trước` / `Dự phòng` cho kiểm toán nghiên cứu (`Work kind: investigate`); kiểm chuẩn theo `QC-RES` (`muc_qc=ultra`):

| # | Hạng mục | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Độ chính xác RCA Thực nghiệm (`39/41` vs `2/41`) | Xác thực `100%` số liệu trên `19` báo cáo trọng tâm & `24` báo cáo tháng 12 (`docs/tdq/reports/`) và toàn bộ trích dẫn `file:line` của 5 cơ chế Rust/Python không sai lệch dòng/tên hàm | `INV (reports + src)` | Đối soát lại từng tệp bị sai lệch trước khi đóng QC |
| Q2 | Thiết kế Lọc 2 Làn, `CORE_HUB_FILES` & Chống giả mạo | Bao phủ rõ `log`, `test file QC` (chỉ `tests/**` & Rust `**/tests/**` / `*/tests.rs` có `#[cfg(test)]`), SSOT-verified derived outputs vào `scope_audit_warnings`, mở rộng `CORE_HUB_FILES` (`plan_cmd`/`lifecycle`/`approve`/`verify_cmd`/`tdq_state_lifecycle`/`tdq_plan_scaffold`/`tdq_meta_gate`/`doc_lint`/`bin/*`/`prebuilt/**`/`agy_*`) và chặn symlink/`..`/case/runtime `*test*` | `INV (K-1..K-5)` | Bịt mọi ca góc bị `tdq-reviewer` chỉ ra rồi phản biện lại |
| Q3 | Thiết kế `GIT_INDEX_FILE` Backup, Tiền kiểm `Test:` & `spec-ledger` | Chứng minh CLI ngoài `PreToolUse` (`<= 15 ms`), `backup_ref` cô lập giữ nguyên `git_head` + dirty tree, `lech bac` khôi phục 1 tệp, tiền kiểm `split_safe_and_subcommands` không làm chậm pha Plan, và `check_report_ledger_gate` kiểm `entry.id` + `git_head`/`diff_sha256` + fallback receipt | `INV (git + gates)` | Điều chỉnh thiết kế giao thức backup/gate và rà lại parity Python |
| Q4 | Triangulation Đa nguồn & Tính Sẵn sàng `escalate-to-build` (`QC-RES`) | `>= 2` nguồn độc lập cho mỗi luận điểm cốt lõi trong `sources.jsonl` (gồm cả `GIT_INDEX_FILE`/`update-ref` snapshot), `0` dead URL (`HTTP 200`), `100%` thẻ `[Verified/Inferred/Disputed]`, Bảng Mâu thuẫn giữ `K-1..K-5`, Blueprint đủ chi tiết `Chạm:` để nâng cấp `build` | `INV (web + codebase)` | Bổ sung nguồn độc lập hoặc hạ nhãn `[Disputed]` |
| Q5 | Ranh giới Chỉ đọc, QC Ultra & Báo cáo Archify HTML | `git status` có `0` thay đổi ngoài `docs/tdq/`, `0 .pyc`, `tdq-qc-tester` & `tdq-reviewer` ký `PASS` (`0 CRIT/HIGH/MED`), `tdq lint` exit `0`, `archify verify` `current`, URL Tailscale Serve trả `HTTP 200` | `INV (read-only + ultra)` | Sửa sạch phạm vi/tài liệu và chạy lại đủ bộ kiểm định trước khi chốt |

DoD: Toàn bộ `Q1..Q5` đạt `PASS` bởi kiểm định độc lập `ultra`, trình bày đầy đủ Báo cáo RCA + Blueprint Kiến trúc + Archify Drilldown HTML `HTTP 200` chờ người dùng xem xét và quyết định có nâng cấp sang pha `build` (`escalate-to-build`) hay không.

## 7. Câu hỏi còn mở
(RỖNG — còn câu hỏi thì quay lại `analyze`.)
