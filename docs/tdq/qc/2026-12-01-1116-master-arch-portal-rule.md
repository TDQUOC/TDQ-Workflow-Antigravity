# QC — Hoàn thiện Bản đồ Kiến trúc Tổng thể, Full Pipeline TDQ & Luật Khóa Độ phủ
Ngày: 2026-12-01 · Plan: ../plan/2026-12-01-1116-master-arch-portal-rule.md (Vòng 2)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Dev Behavior QC Card
- Luồng đổi: Mở rộng Bản đồ Kiến trúc Tổng thể thành `7` `root_flows` bắt đầu từ `flow_master_pipeline` nối tới đủ `6` phân hệ (`75` nodes), đồng bộ Cổng Độ phủ 2 lớp Python/Rust, và ở Vòng 2 gia cố thêm chốt chặn symlink/junction thư mục trung gian (`resolve_parent_cached`, `confine_leaf_and_parent`, `has_symlink_segment`), truyền đủ lỗi đọc/giải mã tệp con (`had_err -> invalid`) và bắt buộc `subsystem_flows`/`required_globs` không rỗng ở cả Rust và Python (`QC1.1`–`QC1.2`).
- Chạy thử thật (Before → After + Bằng chứng tươi): Trước đó Vòng 1 còn 4 điểm gia cố Red-Team về kiểm tra symlink trung gian, nuốt lỗi đọc manifest con và ép độ dài rỗng ở `coverage_contract`. Sau chỉnh sửa Vòng 2: `cargo clippy --all-targets -- -D warnings` `0` cảnh báo; `cargo test --locked` đạt `113/113` pass (`108` lib + `5` bin); 3 binary OS khớp `100%` SHA-256 (`<= 4,718,592 B`); `agy plugin validate --strict` `exit 0` (`2.1.0`); `pytest` nhóm Archify đạt `142 passed, 86 subtests passed` với `test_archify_master_coverage.py` đạt `8/8` (`0` skipped, gồm ca NTFS junction); trọn bộ `pytest -n 8 --dist=loadgroup --tb=short -q` đạt `2,956 passed, 6 skipped, 657 subtests passed` (`exit 0`); `docs/architecture/index.html = 246,969 B`; `N=5` warm median của `tdq-dispatch.exe cli archify status` trên CPU rảnh = `39.7 ms` (`<= 45 ms`); `0 .pyc` và `0 __pycache__` trong `plugins/tdq-workflow-agy/`.
- Rủi ro còn lại: Khi ép `TDQ_RUST_CLI=0`, lệnh Python `scripts/tdq_archify.py status --json` không nhận cờ `--json` (`exit 2: unrecognized arguments: --json`), dù `scripts/tdq_archify.py status` (không `--json`) và Rust `cli archify status --json` mặc định đều xuất JSON sạch (`exit 0`); giữa `skills/` (CRLF) và `plugins/tdq-workflow-agy/skills/` (LF) khác ký tự xuống dòng dù nội dung văn bản khớp `100%`.

| # | Hạng mục | Lệnh đã chạy | Kết quả | PASS/FAIL |
|---|---|---|---|---|
| Q1 | Full Pipeline + 6 phân hệ (`7` `root_flows`, `>= 42` nodes, `0` richness error) | `py -3 -B -X utf8 -c ... validate_node_richness(live_nodes, strict=True)` | `root_flows[0]="flow_master_pipeline"`, `len=7`, `node_count=75`, nối đủ `6` phân hệ, `0` richness errors | PASS |
| Q2 | Độ phủ `100%` `123` tệp lõi & `status` Python/Rust | `evaluate_master_coverage`, `TDQ_RUST_CLI=0 scripts/tdq_archify.py status`, `TDQ_RUST_CLI=1 tdq-dispatch.exe cli archify status` | `123/123` covered (`coverage_gaps=[]`, `spine_errors=[]`, `excluded_count=0`), cả Python & Rust trả `status="current"`, exit `0` | PASS |
| Q3 | Dung lượng Portal `< 260 KB` & độ trễ Rust `<= 45 ms` | Đo `docs/architecture/index.html` & benchmark `N=5` `tdq-dispatch.exe cli archify status` (CPU rảnh) | `index.html = 246,969 B` (`< 260,000 B`); `N=5` warm runs: `42.22, 39.7, 39.31, 40.58, 38.63 ms`, median `39.7 ms` | PASS |
| Q4 | Parity Python/Rust Cổng 2 lớp, gia cố `QC1.1`/`QC1.2` & `TDQ_LOG=0/1` | `py -3 -B -X utf8 -m pytest tests/test_archify_master_coverage.py tests/test_archify_model.py tests/test_archify_registry.py tests/test_archify_portal.py tests/test_archify_pipeline.py -v` & `TDQ_LOG=0/1` | `142 passed, 86 subtests passed` (`19.25s`, `test_archify_master_coverage.py` `8/8`, `0` skipped); `TDQ_LOG=0` `0 B` stderr, `TDQ_LOG=1` ISO-8601 stderr | PASS |
| Q5 | Khóa luật TDQ, ngân sách token, `doc_lint` & `0` drift | `py -3 -B -X utf8 scripts/token_budget.py --kiem`, `doc_lint.py`, `sync_plugin_scripts.py --check` | `AGENTS.md = 2,437 B` (`<= 2,500 B`), `token_budget` `0` findings, `doc_lint` `0` lỗi, `sync` `0` drift | PASS |
| Q6 | Hàm mới `<= 50` dòng, HTTP 200 & Chrome MCP `7` tab | Kiểm AST/brace LOC, HTTP GET Tailscale & `tdq-workflow-agy_chrome-devtools` duyệt `7` tab + drill-down | `0` hàm sản xuất > `50` LOC; HTTP `200` (`index.html`, `registry-bundle.js`); `7/7` tab + drill-down OK, `0` console error / 404 | PASS |
| Q7 | Clippy, Cargo test `113/113`, 3-OS SHA-256 parity, full pytest, `agy validate`, `0 .pyc` | `cargo clippy -- -D warnings`, `cargo test --locked`, `agy plugin validate --strict`, `i18n_check.py`, `pytest -n 8 --dist=loadgroup --tb=short -q` | Clippy `0` warning; Cargo `113/113` pass; 3-OS SHA-256 parity `<= 4.5 MB`; `agy` exit `0` (`2.1.0`); `i18n` `0` finding; Pytest `2,956 passed, 6 skipped, 657 subtests`; `0 .pyc` | PASS |
| QC-F1 | Trọn bộ test, `cargo test`, `agy validate`, `0 .pyc` | `pytest -n 8 --dist=loadgroup --tb=short -q`, `cargo test --locked`, `agy plugin validate --strict` | `2,956 passed, 6 skipped, 657 subtests` (`158.47s`), Cargo `113/113`, `agy` exit `0`, `0 .pyc` / `__pycache__` trong `plugins/tdq-workflow-agy/` | PASS |
| QC-F2 | Hồi quy mọi module ở `Chạm:` | `pytest` trên `test_archify_*.py`, `test_rust_parity_archify_plan.py`, `test_agy_v2_budget.py`, `test_tdq_archify.py` & Cargo unit tests | `142 passed, 86 subtests` + `50 passed` + `113/113` Cargo; mọi tệp sửa Vòng 1 & Vòng 2 đều có test bao phủ | PASS |
| QC-F3 | Kiểm bất biến kiến trúc `§5` & Master Coverage Gate | Kiểm tra biên dịch/sync & `tdq-dispatch.exe cli archify status` | `0` import chéo `hooks/`; chỉ `tdq_state.py` ghi `state.json`; `status=current`, `coverage_gaps=[]`, `spine_errors=[]` | PASS |
| QC-F4 | Clean Code, Log `TDQ_LOG=0/1`, Contract Skill & UI | Kiểm LOC `<= 50`, scan stub, `TDQ_LOG=0/1`, kiểm `Kiểm`/`Ra` skill & Chrome MCP UI | `0` hàm mới > `50` LOC, `0` stub/TODO, `TDQ_LOG=0` `0 B` stderr, `TDQ_LOG=1` ISO-8601 stderr, Chrome MCP `0` lỗi | PASS |

## Bằng chứng
### Q1
- `docs/tdq/models/registry/index.json`: `root_flows[0] = "flow_master_pipeline"`, `len(root_flows) = 7`, `node_count = 75` (`>= 42`).
- `validate_node_richness(live_nodes, strict=True)` chạy tươi ở Vòng 2 trên `75` node: `nodes=75 errors=0` → `[]`.

### Q2
- `evaluate_master_coverage(model, 'docs/tdq/models/registry', '.')`: `ok=True, total_required=123, covered_count=123, excluded_count=0, coverage_gaps=[], spine_errors=[]`.
- Python (`TDQ_RUST_CLI=0 py -3 -B -X utf8 scripts/tdq_archify.py status`, `exit 0`): `status="current"`, `coverage_gaps=[]`, `spine_errors=[]`.
- Rust (`TDQ_RUST_CLI=1 plugins/tdq-workflow-agy/bin/tdq-dispatch.exe cli archify status`, `exit 0`): `status="current"`, `coverage_gaps=[]`, `spine_errors=[]`.

### Q3
- `docs/architecture/index.html = 246,969 B` (`< 260,000 B`, trần cứng `300,000 B`), `0` tệp `.staging.*`.
- Benchmark `N=5` warm runs trên CPU rảnh (`TDQ_LOG=0 plugins/tdq-workflow-agy/bin/tdq-dispatch.exe cli archify status`): `42.22, 39.7, 39.31, 40.58, 38.63 ms` → `median = 39.7 ms` (`<= 45 ms`). (Lưu ý: nếu đo lúc chạy song song `pytest -n 8` đang chiếm 100% CPU, trung vị tạm thời là `53.46 ms` do tranh chấp CPU nền.)

### Q4
- Chạy `py -3 -B -X utf8 -m pytest tests/test_archify_master_coverage.py tests/test_archify_model.py tests/test_archify_registry.py tests/test_archify_portal.py tests/test_archify_pipeline.py -v`: `142 passed, 86 subtests passed in 19.25s` (`exit 0`), trong đó `tests/test_archify_master_coverage.py` đạt `8/8` (`0` skipped), gồm `test_cycle_backslash_prefix_empty_contract_and_child_escape` và `test_intermediate_symlink_directory_escape_blocked` (Windows NTFS junction).
- Probe gia cố Vòng 2: `_validate_runtime_coverage_contract` từ chối `subsystem_flows=[]`, `required_globs=[]`, và phần tử trùng; `_collect_excluded_files` từ chối `../escape.py`; `_resolve_registry_config` dùng mặc định an toàn `"docs/tdq/models/registry"` và chặn `../outside`.
- Kiểm `TDQ_LOG=0` vs `TDQ_LOG=1`: Rust `TDQ_LOG=0` (`exit 0`, `out=142 B`, `err=0 B`) vs `TDQ_LOG=1` (`exit 0`, `out=142 B`, `err=219 B` với timestamp `[2026-12-01T06:17:39]`); Python `TDQ_RUST_CLI=0` `TDQ_LOG=0` (`exit 0`, `out=142 B`, `err=0 B`) vs `TDQ_LOG=1` (`exit 0`, `out=142 B`, `err=204 B` với timestamp `[2026-12-01T13:17:50]`).

### Q5
- `AGENTS.md = 2,437 B` (`<= 2,500 B`); `token_budget.py --kiem` → `checked=6 findings=0` (`exit 0`); `sync_plugin_scripts.py --check` → `0 drift item(s)` (`exit 0`), SHA-256 của `tdq_archify.py` (`a0c661414fd3db52`), `archify_registry.py` (`1d1bbce4e8628c2f`), `archify_model.py` (`75e36e557406398d`), `archify_portal.py` (`d542241ed6c2dadf`) khớp `100%` giữa `scripts/` và `plugins/tdq-workflow-agy/scripts/`.
- `doc_lint.py` trên `plugins/tdq-workflow-agy/skills` (`11` tệp), `spec` và `plan` đều trả `0 violation(s) total, exit 0`.

### Q6
- Kiểm đếm AST & brace LOC (`<= 50` LOC/hàm) sau Vòng 2 trên `archify_registry.py`, `tdq_archify.py`, `tests/test_archify_master_coverage.py`, `archify_status.rs`: `0` hàm sản xuất > `50` dòng.
- HTTP Tailscale probe: `http://100.70.184.78:18470/docs/architecture/index.html` (`200`, `246,969 B`) và `registry-bundle.js` (`200`, `734,362 B`).
- Chrome DevTools MCP (`tdq-workflow-agy_chrome-devtools`) xác minh lại sau re-publish Vòng 2: `tabCount=7`, `tabsOk=true`, bấm drill-down `flow_system_overview` chuyển đúng `"Toàn Cảnh Kiến Trúc 5 Tầng TDQ-Workflow"`, `0` console error và `0` 404 network request.

### Q7
- `cargo clippy --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --all-targets -- -D warnings` → `exit 0`, `0` cảnh báo.
- `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked` → `108 passed` (`lib`) + `5 passed` (`main`) = `113/113` pass (`exit 0`), gồm `test_contract_rejects_empty_lists_and_cycle_and_child_escape_invalid` và `test_master_coverage_missing_spine_and_spine_constraints`.
- 3 binary OS Vòng 2 (`bin/` == `plugins/tdq-workflow-agy/bin/`):
  - `tdq-dispatch.exe`: `3,569,152 B` (`<= 4,718,592 B`), magic `4d5a9000`, `sha256=88a337490bb34537f92fd1531ef593f15a9776aa36bb7fa6f49401b19e21bac2`, parity `True`.
  - `tdq-dispatch-linux-x86_64`: `4,133,608 B` (`<= 4,718,592 B`), magic `7f454c46`, `sha256=01389398eb92f5bde5d0294ecd27ffa6e1374154926707731be1796e627e634c`, parity `True`.
  - `tdq-dispatch-darwin-arm64`: `3,152,928 B` (`<= 4,718,592 B`), magic `cffaedfe`, `sha256=d953d2cb4b8a027a22834dde1aa95659c6a42cd207def472611409d36c006920`, parity `True`.
- `agy plugin validate --strict plugins/tdq-workflow-agy` → `Validation passed` (`exit 0`), `plugin.json` giữ `"version": "2.1.0"`.
- `i18n_check.py`: `0` finding trên `archify_registry.py`, `tdq_archify.py`, `test_archify_master_coverage.py`, `archify_status.rs`.
- `py -3 -B -X utf8 -m pytest -n 8 --dist=loadgroup --tb=short -q` (môi trường sạch, không `TDQ_LOG=0`) → `2956 passed, 6 skipped, 657 subtests passed in 158.47s (0:02:38)` (`exit 0`).
- `plugins/tdq-workflow-agy/`: `0 .pyc` và `0 __pycache__`.
- `py -3 -B -X utf8 scripts/tdq_state.py lech list` → `no spec deviation recorded`.

### QC-F1..F4
- `QC-F1`: Đầy đủ `pytest` (`2,956 passed`), `cargo test --locked` (`113/113`), `agy plugin validate --strict` (`exit 0`), `0 .pyc`.
- `QC-F2`: Hồi quy vùng chạm (`142 passed` Archify + `50 passed` parity/budget + `113/113` Cargo) bao phủ toàn bộ các file Vòng 1 & Vòng 2.
- `QC-F3`: Bất biến `§5` và Master Coverage Gate (`status=current`, `coverage_gaps=[]`, `spine_errors=[]`) đạt chuẩn.
- `QC-F4`: Clean Code (`<= 50` LOC/fn, `0` stub/TODO, không nuốt lỗi), `TDQ_LOG=0/1` chuẩn, skill contract & Chrome MCP 7 tab sạch `0` lỗi.

## Lệch spec chờ duyệt <!-- i18n-allow -->
không có (`tdq_state.py lech list` → `no spec deviation recorded`)

## Kết luận <!-- i18n-allow -->
PASS toàn bộ Vòng 2 (`Q1`–`Q7`, `QC-F1`–`QC-F4`)
