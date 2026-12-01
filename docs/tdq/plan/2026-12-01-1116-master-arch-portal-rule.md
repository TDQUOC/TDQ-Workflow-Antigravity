# PLAN — Hoàn thiện Bản đồ Kiến trúc Tổng thể, Full Pipeline TDQ & Luật Khóa Độ phủ

Ngày: 2026-12-01 · Spec: ../spec/2026-12-01-1116-master-arch-portal-rule.md (bản 1.1, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: subagent — Mô phỏng 9 task qua 5 wave cho 10.2 phút (đội) so với 18.3 phút tuần tự, nhanh hơn 8.1 phút (~44.3%) (ĐỀ XUẤT, user chốt lúc duyệt)
Trạng thái plan: HOÀN THÀNH

> **Tóm tắt dễ hiểu:** Kế hoạch triển khai chín đầu việc qua bốn giai đoạn nối tiếp để xây dựng lại toàn bộ Bản đồ Kiến trúc Tổng thể. Hai bước đầu dựng cổng kiểm tra độ phủ hai lớp và tối ưu trang web gọn nhẹ dưới trần kích thước. Giữa chặng sẽ chạy song song ba nhánh gồm cài đặt đối chiếu bằng Rust, dựng bảy luồng kiến trúc đầy đủ và khóa luật vào quy trình TDQ. Cuối cùng hợp nhất biên dịch ba hệ điều hành và kiểm tra trực tiếp trên trình duyệt thật.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành (áp cho mọi task)
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- P1 — Nền tảng Hợp đồng & Cổng Độ phủ 2 Lớp Python
- P2 — Cụm song song 3 luồng (Rust Parity · 7 Luồng Master · Khóa Luật TDQ)
- P3 — Hợp nhất Xuất bản Portal & Biên dịch 3 OS
- P4 — Log, Kiểm thử Đỏ→Xanh & Xác minh UI 7 Tab
- Cụm song song
- Luật file nóng
- Definition of Done

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> User được quyền đổi `model` hoặc `effort` lúc duyệt plan (`flash` cho explorer, `inherit` cho implementer/QC).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| P1 (`T1.1`–`T1.2`) | Leader / Implementer | `inherit` | `high` | Sửa hợp đồng dùng chung Python trước |
| P2 (`T2.1`–`T2.3`) | `tdq-implementer` (3 luồng) | `inherit` | `high` | Chia 3 cụm tách biệt, `Workspace: branch` |
| P3 (`T3.1`–`T3.2`) | Leader + SSH Build | `inherit` | `high` | Đồng bộ portal, clippy & build 3 OS thật |
| P4 + QC + Report | `tdq-qc-tester` + `tdq-reviewer` | `inherit` | `high` | Full pytest, Chrome MCP 7 tab, Red-Team |

## Quy tắc thi hành (áp cho mọi task)
1. Thứ tự phase là thứ tự phụ thuộc — không đảo.
2. Checkbox: `[ ]` chưa làm · `[~]` đang làm · `[>]` giao subagent (`Workspace: branch`) · `[x]` xong (test đỏ trước → code → test xanh → tick `[x]` ngay).
3. Chạy `py -3 -B -X utf8 scripts/tdq_test.py vung-cham` mỗi bước (trọn bộ ở QC); không để sót `.pyc`; test chạm state dùng `TDQ_PROJECT_DIR=<tmp>`.
4. QC FAIL → thêm `- [ ] **QCn.1**` (tối đa 3 vòng); tuân thủ `ANTI-1..ANTI-6`; không tự commit/push; giữ nguyên version `2.1.0`.

## Thiết kế Trước vs Sau
| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Trang chủ Tổng thể | Chỉ có hai luồng rời về chốt chặn và tìm kiếm, thiếu toàn bộ luồng vận hành TDQ từ đầu đến cuối | Mở đầu bằng luồng tổng thể đầy đủ nối thẳng tới sáu phân hệ chuyên sâu trên bảy tab tương tác |
| Cổng kiểm tra | Chỉ băm hai mươi nút cũ nên vẫn báo hợp lệ dù bỏ trống hàng trăm tệp mã cốt lõi | Cổng hai lớp kiểm tra cả đường nối xương sống lẫn trăm phần trăm tệp nguồn lõi |
| Luật quy trình TDQ | Chưa ép kiểm tra độ phủ bản đồ trước khi hoàn tất kiểm định hay đóng lượt | Khóa cứng điều kiện không sót thành phần vào hướng dẫn, kế hoạch và kiểm định trước khi đóng |

*Đối chiếu sơ đồ kiến trúc:* [Sơ đồ xem trước 1.1](../spec/2026-12-01-1116-master-arch-portal-rule-preview.html) (`status=current`).

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Ngôn ngữ: English comments/CLI · `encoding='utf-8'` · `TDQ_LOG=0` · hàm `<= 50` dòng (`cyc <= 10`, `cog <= 15`) · giữ nguyên `2.1.0` · sync `0` drift sang `plugins/tdq-workflow-agy/scripts/`.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `coverage_contract` schema & `evaluate_master_coverage()` | `scripts/archify_model.py`, `scripts/archify_registry.py` (`T1.1`) | `tdq_archify.py` (`T1.2`), `archify_status.rs` (`T2.1`), `master.model.json` (`T2.2`) |
| `check_master_status()` & `_select_eager_slices()` | `scripts/tdq_archify.py`, `scripts/archify_portal.py` (`T1.2`) | `sync-master` (`T3.1`), `test_archify_master_coverage.py` (`T4.1`) |
| `flow_master_pipeline` + 6 subsystem `root_flows` + 123-file binding | `docs/tdq/models/master.model.json`, `docs/tdq/models/registry/nodes/*.json` (`T2.2`) | `tdq_archify.py sync-master` (`T3.1`), `chrome-devtools` (`T4.2`) |
| Universal Master Coverage Rule Lock | `plugins/tdq-workflow-agy/{rules,skills}/**` (`T2.3`) | `token_budget.py` (`T3.1`), mọi request tương lai |

## P1 — Nền tảng Hợp đồng & Cổng Độ phủ 2 Lớp Python

- [x] **T1.1** (e20m) M3: Thêm `coverage_contract` schema & hàm `evaluate_master_coverage()` kiểm Lớp A (Spine + BFS reachability) & Lớp B (`100%` `required_globs` trừ `excluded`) và đồng bộ plugin — Test: `py -3 -B -X utf8 -m pytest tests/test_archify_model.py tests/test_archify_registry.py -q`
  - Req: `§2#2, §3c#2` · Ngoài phạm vi: `GIỮ NGUYÊN` fixture cũ không khai báo `coverage_contract`
  - Chạm: `scripts/archify_model.py`, `scripts/archify_registry.py`, `plugins/tdq-workflow-agy/scripts/archify_model.py`, `plugins/tdq-workflow-agy/scripts/archify_registry.py`
  - Cần: Không
  - Giao tiếp: Consumes: `master.model.json`, `registry/nodes/*.json` | Produces: `evaluate_master_coverage(model, registry_dir, project_root) -> dict`
  - Neo & Công cụ: `Edit` `scripts/archify_model.py` tại `validate_model()` và `scripts/archify_registry.py` tại `sync_registry_index()`
  - Trước → Sau: Chưa có kiểm độ phủ 2 lớp → Chuẩn hóa `/` khi so khớp glob, BFS có `visited` chống lặp, trả `spine_errors` + `coverage_gaps` + `stale`
  - Tiêu chí chấp nhận (EARS): KHI `coverage_contract` thiếu `master_pipeline_flow`, có phân hệ mồ côi hoặc file chưa map, HỆ THỐNG PHẢI trả `ok=False` kèm danh sách lý do rõ
  - Logic cốt lõi: Lớp A kiểm `root_flows[0] == master_pipeline_flow` và BFS chạm mọi `subsystem_flows`; Lớp B lấy `required - covered - excluded`
  - Ca góc hiểm & Assert: Phân hệ không đường nối từ xương sống hoặc excluded thiếu `reason` phải fail · `assert res["ok"] is False and res["coverage_gaps"]`

- [x] **T1.2** (e18m) M2+M3: Nối `evaluate_master_coverage()` vào `sync_master()`/`check_master_status()` & ưu tiên eager cho `flow_master_pipeline` giữ `< 260 KB` và đồng bộ plugin — Test: `py -3 -B -X utf8 -m pytest tests/test_archify_portal.py tests/test_archify_pipeline.py -q`
  - Req: `§2#2-3, §3c#2-3` · Ngoài phạm vi: `GIỮ NGUYÊN` trần cứng `300_000 B` trong `archify_portal.py`
  - Chạm: `scripts/tdq_archify.py`, `scripts/archify_portal.py`, `plugins/tdq-workflow-agy/scripts/tdq_archify.py`, `plugins/tdq-workflow-agy/scripts/archify_portal.py`
  - Cần: `T1.1`
  - Giao tiếp: Consumes: `evaluate_master_coverage(model, registry_dir, project_root) -> dict` | Produces: `check_master_status()` (`status=stale` + reasons), `build_portal_shell() < 260 KB`
  - Neo & Công cụ: `Edit` `scripts/tdq_archify.py` tại `sync_master()`/`check_master_status()` và `scripts/archify_portal.py` tại `_select_eager_slices()`
  - Trước → Sau: `sync_master` & `status` chỉ băm nút cũ → Fail/trả `stale` khi Lớp A/B đỏ; vỏ portal ưu tiên `flow_master_pipeline` + lát tầng 1 giữ `< 260 KB`
  - Tiêu chí chấp nhận (EARS): KHI mở rộng lên 7 luồng gốc, `build_portal_shell` PHẢI đạt `< 260,000 B` và `check_master_status` phản ánh đủ lỗi coverage
  - Logic cốt lõi: Chặn `sync_master` khi `coverage` đỏ; nâng thứ tự ưu tiên lát `root_flows[0]` trước các lát `depth >= 2`
  - Ca góc hiểm & Assert: `root_flows` rỗng hoặc lát quá nặng fallback gọn giữ metadata · `assert len(shell.encode("utf-8")) < 260_000`

**Xong P1 khi**: Các test `test_archify_model.py`, `test_archify_registry.py`, `test_archify_portal.py`, `test_archify_pipeline.py` đạt `100%` PASS và `sync_plugin_scripts.py --check` `0` drift.

## P2 — Cụm song song 3 luồng (Rust Parity · 7 Luồng Master · Khóa Luật TDQ)

- [x] **T2.1** (e25m) M3: Cài đặt Rust parity cho `Master Coverage Gate` 2 lớp trong `archify_status.rs` khớp 1:1 Python & vá panic biên UTF-8 trong `plan_cmd.rs` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`
  - Req: `§2#2, §3c#2, §5` · Ngoài phạm vi: `GIỮ NGUYÊN` `HashCache` racy-clean `2s` và chữ ký stdout JSON
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/archify_status.rs`, `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs`
  - Cần: `T1.2`
  - Giao tiếp: Consumes: `docs/tdq/models/master.model.json`, `docs/tdq/models/registry/**` | Produces: `check_master_status()` Rust kiểm Lớp A+B (`TDQ_LOG=0/1`) & `scan_py_triple_quote` UTF-8 safe
  - Neo & Công cụ: `Edit` `archify_status.rs` tại `check_master_status()` và `plan_cmd.rs` tại `scan_py_triple_quote()`
  - Trước → Sau: Rust `tdq archify status` chỉ check SHA-256 & `plan_cmd.rs` panic trên docstring UTF-8 → Đủ Lớp A+B parity & an toàn byte UTF-8
  - Tiêu chí chấp nhận (EARS): KHI thiếu xương sống, có phân hệ mồ côi hoặc file chưa map, `tdq archify status` PHẢI trả `stale` + reasons khớp Python
  - Logic cốt lõi: Tái dùng `globset`/`ignore` trong `Cargo.toml`; sửa `bytes[i..].starts_with(...)` ở `plan_cmd.rs`; giữ `<= 50` dòng/hàm
  - Ca góc hiểm & Assert: `master.model.json` thiếu `coverage_contract` giữ pass (legacy safe) · `assert status_json["status"] == "stale"`

- [x] **T2.2** (e35m) M1: Dựng `flow_master_pipeline` (`root_flows[0]`, 3 làn, nối đủ 6 phân hệ) + mở rộng 6 phân hệ phủ `100%` `123` tệp lõi & cập nhật `flow_hooks_gates` khớp Rust — Test: `py -3 -B -X utf8 scripts/tdq_archify.py status --json`
  - Req: `§2#1, §3c#1, §6 Q1-Q2` · Ngoài phạm vi: `GIỮ NGUYÊN` schema node `1..6` steps/slice của `archify_registry`
  - Chạm: `docs/tdq/models/master.model.json`, `docs/tdq/models/registry/index.json`, `docs/tdq/models/registry/nodes/*.json`
  - Cần: `T1.2`
  - Giao tiếp: Consumes: 123 tệp across 7 miền + `coverage_contract` | Produces: `7 root_flows`, `>= 42` nodes, `0` richness errors, `0` coverage gaps
  - Neo & Công cụ: `Write` các node mới và `Edit` `master.model.json` cùng các node cũ (`flow_hooks_gates`, `flow_search_archify`)
  - Trước → Sau: 2 luồng rời (`9/123 = 7.3%`) và nút Hook còn nhắc script cũ → Đủ `7` luồng gốc bắt đầu từ Full Pipeline TDQ nối kín `6` phân hệ (`100%` tệp lõi)
  - Tiêu chí chấp nhận (EARS): KHI chạy `sync_registry_index` và `validate_node_richness strict=True`, HỆ THỐNG PHẢI đạt `errors=0` và `coverage_gaps=[]`
  - Logic cốt lõi: Mỗi slice `sub_flow` tuân thủ `1..6` steps; dùng `cycle_back_to` cho vòng QC/Idle; `excluded` ghi đủ lý do cho helper phụ trợ nếu cần
  - Ca góc hiểm & Assert: Không tạo node rỗng lặp `summary==title`; `span_binding` khớp đúng dòng symbol thật · `assert len(idx["root_flows"]) == 7`

- [x] **T2.3** (e15m) M4: Khóa luật Master Full Pipeline + `0 coverage_gaps` vào Rules, Skills & Templates TDQ, cập nhật `token-budget.json` & giữ `0` drift — Test: `py -3 -B -X utf8 scripts/token_budget.py --kiem`
  - Req: `§2#4, §5, §6 Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` `AGENTS.md <= 2,500 B` và không đụng phiên bản `2.1.0`
  - Chạm: `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-plan/references/plan-template.md`, `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/qc.md`, `skills/tdq-deep/SKILL.md`, `skills/tdq-plan/references/plan-template.md`, `skills/tdq-qc-report/references/qc.md`, `docs/tdq/token-budget.json`, `scripts/defaults/token-budget.json`, `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`
  - Cần: `T1.2`
  - Giao tiếp: Consumes: `evaluate_master_coverage` CLI output | Produces: Quy trình TDQ khóa kiểm xương sống + độ phủ trước QC PASS / `idle`
  - Neo & Công cụ: `Edit` các file rule/skill/template nêu trên và cập nhật SHA-256 trong `token-budget.json`
  - Trước → Sau: Luật mới chỉ nhắc cập nhật bản đồ chung → Ép mọi request đổi kiến trúc/vòng đời phải giữ đủ Master Full Pipeline + `0 coverage_gaps` qua `sync-master`
  - Tiêu chí chấp nhận (EARS): KHI chạy `token_budget.py --kiem` và `doc_lint.py` trên toàn bộ skill/rule, HỆ THỐNG PHẢI đạt `exit 0` (`<= 2,500 B` AGENTS, `<= 5,000 B` always-on)
  - Logic cốt lõi: Đồng bộ 2 chiều bản repo `skills/` và `plugins/tdq-workflow-agy/skills/`; giữ gọn dưới ngưỡng token từng ref
  - Ca góc hiểm & Assert: Không vi phạm `i18n_check.py` hay rule C4 copy code vào `skills/` · `assert len(agents_md.encode("utf-8")) <= 2500`
  - Dùng: `agy-customizations`
  - Để: Bảo đảm cấu trúc rule/skill/template và khóa ngân sách `token-budget.json` hợp chuẩn plugin Antigravity
  - Ra: Bộ rules/skills/templates TDQ đã khóa độ phủ và file `token-budget.json` cập nhật
  - Kiểm: `py -3 -B -X utf8 scripts/token_budget.py --kiem` (`exit 0`) và `py -3 -B -X utf8 scripts/doc_lint.py plugins/tdq-workflow-agy/skills` (`exit 0`)
  - Không dùng cho: Không mở rộng quy tắc sang domain ngoài TDQ Workflow

**Xong P2 khi**: Cả `T2.1` (Rust), `T2.2` (7 luồng Registry), `T2.3` (Luật & Budget) hoàn thành độc lập ở nhánh riêng và gộp sạch vào `feat/master-arch-portal-rule`.

## P3 — Hợp nhất Xuất bản Portal & Biên dịch 3 OS

- [x] **T3.1** (e20m) M1+M2: Chạy `tdq_archify.py sync-master` xuất bản `docs/architecture/index.html` (`< 260 KB`) + `registry-bundle.js`, kiểm `sync_plugin_scripts`, `doc_lint`, `i18n_check` — Test: `py -3 -B -X utf8 scripts/tdq_archify.py sync-master`
  - Req: `§2#1-3, §5, §6 Q1-Q3` · Ngoài phạm vi: `GIỮ NGUYÊN` chế độ standalone BA của các report cũ
  - Chạm: `docs/architecture/index.html`, `docs/architecture/registry-bundle.js`, `docs/architecture/manifest.json`, `docs/architecture/nodes/*.json`, `docs/architecture/slices/*.json`
  - Cần: `T2.1`, `T2.2`, `T2.3`
  - Giao tiếp: Consumes: `docs/tdq/models/master.model.json`, `docs/tdq/models/registry/**` | Produces: Portal 7 luồng `current` (`index.html < 260 KB`, `coverage_gaps = []`)
  - Neo & Công cụ: `Bash` chạy `sync-master`, `status --json`, `sync_plugin_scripts.py --check`, `i18n_check.py`
  - Trước → Sau: Bản `index.html` 2 tab chưa đồng bộ → Xuất bản nguyên tử 7 tab đủ 100% node/slice và manifest `current`
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq_archify.py status --json`, HỆ THỐNG PHẢI trả `"status": "current"`, `"coverage_gaps": []` và `index.html < 260,000 B`
  - Logic cốt lõi: Kiểm tra kích thước `index.html`, nội dung `registry-bundle.js`, và `validate_node_richness` trên mọi node xuất bản
  - Ca góc hiểm & Assert: Không còn file `.staging.*` sót lại trên đĩa · `assert html_bytes < 260_000 and status["status"] == "current"`
  - Dùng: `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report`
  - Để: Bảo đảm cấu trúc rule/skill/template TDQ đồng bộ với cổng độ phủ khi xuất bản bản đồ tổng thể
  - Ra: Bộ tài liệu TDQ Workflow và cổng Master Portal trạng thái `current`
  - Kiểm: `py -3 -B -X utf8 scripts/sync_plugin_scripts.py --check` (`0` drift) & `py -3 -B -X utf8 scripts/doc_lint.py plugins/tdq-workflow-agy/skills` (`exit 0`)
  - Không dùng cho: Không tự động nâng số phiên bản hay mở nhánh mới ngoài quy trình

- [x] **T3.2** (e20m) M3+M5: Kiểm `cargo clippy`, `cargo test --locked`, biên dịch & đồng bộ nhị phân 3 OS thật (`Windows x64`, `Linux musl` trên `ubuntu-100-95`/`nuc`, `macOS arm64` trên `mbair`), chạy `agy plugin validate --strict` — Test: `agy plugin validate --strict plugins/tdq-workflow-agy`
  - Req: `§2#5, §5, §6 Q7` · Ngoài phạm vi: Không bump version (`2.1.0`), xóa sạch tarball & `/tmp/tdq-build*`
  - Chạm: `bin/tdq-dispatch*`, `plugins/tdq-workflow-agy/bin/tdq-dispatch*`
  - Cần: `T3.1`
  - Giao tiếp: Consumes: `hooks/rust/tdq-dispatch/**`, `scripts/defaults/**` | Produces: 3 nhị phân `<= 4.5 MB` khớp `100%` SHA-256 + mode `100755`
  - Neo & Công cụ: `Bash` chạy `cargo clippy --all-targets -- -D warnings`, `cargo test --locked`, `cargo build --release --locked` trên Win/SSH Linux/SSH macOS
  - Trước → Sau: Bản binary 3 OS chưa có Cổng Độ phủ 2 lớp → Cả 3 OS mang logic `Master Coverage Gate` mới và đồng nhất từng byte
  - Tiêu chí chấp nhận (EARS): KHI chạy trên 3 OS thật, `cargo test` PHẢI đạt `100%` pass, kích thước `<= 4,718,592 B` và `agy plugin validate --strict` `exit 0`
  - Logic cốt lõi: Đóng tarball kèm `scripts/defaults` + `tools/patches`; verify magic bytes (`MZ`, `\x7fELF`, `\xcf\xfa\xed\xfe`) & `git update-index --chmod=+x`
  - Ca góc hiểm & Assert: Không chừa file lạc tên như `*-windows-x86_64.exe` · `assert size_bytes <= 4_718_592 and sha_bin == sha_plugin`

**Xong P3 khi**: `docs/architecture/index.html` (`< 260 KB`) ở trạng thái `current`, `3` binary OS khớp 100% SHA-256 và `agy plugin validate --strict` `exit 0`.

## P4 — Log, Kiểm thử Đỏ→Xanh & Xác minh UI 7 Tab

- [x] **T4.1** (e18m) M5: Viết `tests/test_archify_master_coverage.py` kiểm Đỏ→Xanh Lớp A (thiếu xương sống / phân hệ mồ côi → `stale`), Lớp B (file mới chưa map → `stale`), parity Python vs Rust `tdq archify status`, `TDQ_LOG=0/1` & trần `260 KB` — Test: `py -3 -B -X utf8 -m pytest tests/test_archify_master_coverage.py -q`
  - Req: `§2#5, §4, §6 Q2-Q4` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ 2,944 test hiện có
  - Chạm: `tests/test_archify_master_coverage.py`
  - Cần: `T3.2`
  - Giao tiếp: Consumes: `evaluate_master_coverage`, `tdq.exe archify status`, `docs/architecture/index.html` | Produces: Bộ kiểm thử bảo vệ vĩnh viễn không còn `assert True`
  - Neo & Công cụ: `Write` `tests/test_archify_master_coverage.py` dùng `tmp_path` cô lập cho ca giả lập và đọc trực tiếp kho thật cho ca toàn repo
  - Trước → Sau: Chưa có bài test khóa xương sống hay độ phủ file tổng thể → Bao phủ ca thiếu pipeline chính, phân hệ cô lập, thêm file giả chưa map, và parity Python/Rust
  - Tiêu chí chấp nhận (EARS): KHI chạy `pytest tests/test_archify_master_coverage.py -q`, toàn bộ test PHẢI PASS và kiểm chứng thật `TDQ_LOG=0` `0 B` stderr
  - Logic cốt lõi: Dùng `subprocess` gọi cả Python và `plugins/tdq-workflow-agy/bin/tdq-dispatch` thật để xác minh đối xứng JSON + exit code
  - Ca góc hiểm & Assert: Giữ nguyên hàm `<= 50` dòng, không sửa trạng thái thật repo trong test · `assert rust_res["status"] == py_res["status"] == "stale"`

- [x] **T4.2** (e15m) M5: Xác minh giao diện 7 tab trên Chrome DevTools MCP (`http://100.70.184.78:18470/docs/architecture/index.html`), đo tốc độ `tdq archify status`, chạy trọn bộ `pytest -n auto --dist=loadgroup --tb=short -q` & kiểm `0 .pyc` — Test: `py -3 -B -X utf8 -m pytest -n auto --dist=loadgroup --tb=short -q`
  - Req: `§2#5, §6 Q3, Q6-Q7` · Ngoài phạm vi: Không giữ tiến trình Chrome/tmp thừa
  - Chạm: Không (kiểm chứng runtime & trình duyệt)
  - Cần: `T4.1`
  - Giao tiếp: Consumes: `docs/architecture/index.html` qua HTTP Tailscale | Produces: Bằng chứng Chrome MCP 0 lỗi console, benchmark tốc độ Rust & `0` fail toàn repo
  - Neo & Công cụ: `chrome-devtools` MCP (`new_page`, `click`, `list_console_messages`, `list_network_requests`, `take_screenshot`) + `pytest`
  - Trước → Sau: Chưa kiểm duyệt bấm thực tế trên 7 tab → Bấm qua cả 7 tab (mở đầu là Luồng Tổng thể TDQ), bấm đi sâu tới phân hệ & tab Dev, 0 console/404 errors
  - Tiêu chí chấp nhận (EARS): KHI duyệt đủ 7 tab và chạy trọn `pytest`, HỆ THỐNG PHẢI đạt `0` lỗi console/404, `archify status <= 45 ms`, `0` fail toàn suite và `0 .pyc`
  - Logic cốt lõi: Kiểm tab mặc định hiển thị đúng 6 bước chính và 3 làn; kiểm chuyển ngữ User/Dev trong ngăn kéo hoạt động 100%
  - Ca góc hiểm & Assert: Đảm bảo HTTP `/docs/architecture/registry-bundle.js` trả HTTP 200 (không 404) · `assert console_errors == [] and pyc_count == 0`
  - Dùng: `chrome-devtools` (mcp)
  - Để: Kiểm chứng trực quan và đo hành vi trình duyệt thật cho cả 7 luồng trên Master Portal trước khi báo cáo
  - Ra: Bằng chứng console/network clean, ảnh chụp kiểm chứng UI & kết quả trọn bộ `pytest`
  - Kiểm: `chrome-devtools` `list_console_messages` (`0` errors) và `py -3 -B -X utf8 -m pytest -n auto --dist=loadgroup --tb=short -q` (`exit 0`)
  - Không dùng cho: Không thay thế kiểm thử hồi quy CLI/unit bằng kiểm tra UI

**Xong P4 khi**: `test_archify_master_coverage.py` & toàn bộ `pytest` pass `100%`, Chrome DevTools MCP xác nhận `7` tab hoạt động sạch với `0` lỗi, `tdq archify status <= 45 ms`, `0 .pyc`.

## Cụm song song
- **Wave 1 (Tuần tự nền tảng):** `T1.1` → `T1.2` (cả 2 sửa `scripts/archify_*.py`, chạy tuần tự ở Leader để định hình hợp đồng Python trước).
- **Wave 2 (Song song 3 luồng tách biệt — bắt buộc `Workspace: branch` cho subagent):**
  - Nhánh 2A: `T2.1` (chỉ sửa `hooks/rust/tdq-dispatch/src/cli/archify_status.rs`)
  - Nhánh 2B: `T2.2` (chỉ sửa `docs/tdq/models/**`)
  - Nhánh 2C: `T2.3` (chỉ sửa `rules/`, `skills/`, `token-budget.json`)
- **Wave 3 (Hội tụ & Kiểm chứng):** `T3.1` → `T3.2` → `T4.1` → `T4.2`.

## Luật file nóng
- `plugins/tdq-workflow-agy/scripts/archify_*.py` & `scripts/archify_*.py`: khóa trong P1 (`T1.1` sửa schema/registry, `T1.2` nối portal/CLI, luôn chạy `sync_plugin_scripts.py --check`).
- `docs/tdq/models/master.model.json`: đọc/khai báo schema ở `T1.1`, ghi hoàn chỉnh `7 root_flows` + `coverage_contract` duy nhất ở `T2.2` để tránh xung đột ghi.
- `scripts/defaults/token-budget.json` & `docs/tdq/token-budget.json`: chỉ ghi một nơi duy nhất tại `T2.3` ngay sau khi hoàn tất chỉnh `rules/`/`skills/`.

## QC vòng 1 — fix

- [x] **QC1.1** Vá kiểm tra symlink thư mục trung gian (`resolve_parent_cached`), `check_bundle_child_tampering_data` và khóa `subsystem_flows`/`required_globs` không rỗng trong `archify_status.rs` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`
- [x] **QC1.2** Đồng bộ an toàn đường dẫn ở `tdq_archify.py`/`archify_registry.py`, bổ sung ca biên vào `tests/test_archify_master_coverage.py`, biên dịch 3 OS & xác minh độ trễ `<= 45 ms` — Test: `py -3 -B -X utf8 -m pytest tests/test_archify_master_coverage.py -v`

## Definition of Done
- [x] Q1 `docs/tdq/models/registry/index.json` đặt `flow_master_pipeline` làm `root_flows[0]` nối tới đủ `6` luồng phân hệ, `>= 42` nodes, `0` lỗi `validate_node_richness strict=True` — `py -3 -B -X utf8 scripts/tdq_archify.py sync-master`
- [x] Q2 `100%` trong `123` tệp lõi (`rust_cli`, `rust_events`, `rust_core`, `scripts_py`, `rules`, `skills`, `agents`) được map trong `registry/nodes/*.json` hoặc khai báo `excluded` có `reason`; `coverage_gaps = []` — `py -3 -B -X utf8 scripts/tdq_archify.py status --json`
- [x] Q3 `docs/architecture/index.html < 260,000 B` (trần cứng `300,000 B`); `tdq.exe archify status --json` giữ trung vị `<= 45 ms` trên Windows — kiểm kích thước file và benchmark `tdq.exe`
- [x] Q4 `sync-master`, `tdq_archify.py status` và `tdq archify status` đều bắt được thiếu xương sống/phân hệ mồ côi (Lớp A) & file mới chưa map (Lớp B) → trả `stale`, Python & Rust khớp 100%, `0` drift — `py -3 -B -X utf8 -m pytest tests/test_archify_master_coverage.py -q`
- [x] Q5 Khóa luật Master Full Pipeline + `0 coverage_gaps` vào `domain-deep-workflow.md`, `plan-template.md`, `qc.md`, `tdq-deep/SKILL.md`; `AGENTS.md <= 2,500 B`, `always-on <= 5,000 B`, `token_budget.py --kiem` `0` findings — `py -3 -B -X utf8 scripts/token_budget.py --kiem`
- [x] Q6 Chrome DevTools MCP duyệt thật đủ `7` tab (mặc định mở `flow_master_pipeline`) trên URL Tailscale với `0` console error / 404; hàm mới `<= 50` dòng — kiểm trực tiếp qua `chrome-devtools` MCP
- [x] Q7 `cargo clippy --all-targets -- -D warnings` `0` cảnh báo, `cargo test --locked` `100%` pass trên Win/Linux/macOS (`<= 4.5 MB`, SHA-256 parity), trọn bộ `pytest -n auto --dist=loadgroup` `100%` pass, `agy plugin validate --strict` `exit 0`, `0 .pyc` — `py -3 -B -X utf8 -m pytest -n auto --dist=loadgroup --tb=short -q`
