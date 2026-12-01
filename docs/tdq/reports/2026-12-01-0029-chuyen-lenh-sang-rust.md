# BÁO CÁO — Kiểm toán CLI & Hợp nhất đa số lệnh sang Rust

Ngày: 2026-12-01 · Mã yêu cầu: 2026-12-01-0029-chuyen-lenh-sang-rust (14 task, 7/7 DoD tick đủ)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Trước đây các lệnh quy trình phải gọi trình thông dịch ngoài khiến mỗi lượt tốn khoảng 100 mili-giây đến hơn một giây. Nay nhóm lệnh hằng ngày chạy trực tiếp trong chương trình Rust hợp nhất, đưa nhóm lõi về 7 đến 15 mili-giây và không tạo tiến trình con khi chốt lượt. Các công cụ nặng hoặc đặc thù vẫn được chuyển tiếp ngầm để giữ tương thích đầy đủ trên cả ba hệ điều hành.

**Trước request (trạng thái/flow):**
- Hầu hết lệnh cập nhật trạng thái, kiểm tra tài liệu, rà khóa công cụ, đối chiếu ngân sách ký tự và chốt cuối lượt đều khởi động một tiến trình thông dịch độc lập, lặp lại trên hàng nghìn lượt gọi mỗi ngày.
- Riêng bước chốt cuối lượt phải gọi tuần tự nhiều công cụ rời khác nhau, tổng thời gian chờ từ hơn nửa giây đến hơn một giây cho mỗi lần đóng lượt.

**Sau request (trạng thái/flow):**
- Mọi lệnh hằng ngày quy về một cửa trước thống nhất bằng Rust chạy trực tiếp tại chỗ, đồng thời các tệp gọi kiểu cũ vẫn hoạt động bình thường nhờ lớp chuyển tiếp ngầm để không làm gãy thói quen hay bài kiểm hiện có.

```mermaid
flowchart LR
    U[Người dùng / Tác vụ TDQ] --> FD[Cửa trước hợp nhất bằng Rust]
    FD -->|Nhóm lệnh lõi & tiện ích nóng| NAT[Xử lý trực tiếp tại chỗ · 7–34 ms]
    FD -->|Lệnh chốt cuối lượt| FIN[Chuỗi nội bộ không tạo tiến trình con · ~14 ms]
    FD -->|Công cụ đồ thị / render / kiểm thử nặng| PT[Chuyển tiếp ngầm về công cụ gốc]
    NAT --> OUT[Kết quả JSON / văn bản chuẩn 1:1]
    FIN --> OUT
    PT --> OUT
```

- **Nhóm lệnh lõi phản hồi tức thì:** Đọc và chuyển trạng thái, kiểm tra quyền công cụ và đo ngân sách tệp cấu hình đạt trung vị khoảng 7 đến 15 mili-giây, giảm hơn mười lần độ trễ khởi động.
- **Tiện ích hằng ngày và điều phối nhóm chạy tại chỗ:** Khớp kỹ năng tự động, tạo liên kết xem web, kiểm tra chuẩn tài liệu, thống kê thời gian, chốt lượt nội bộ và quản lý nhánh làm việc song song đều xử lý trong một chương trình duy nhất.
- **Đóng gói sẵn ba hệ điều hành và giữ tương thích cũ:** Các tệp thực thi gọn nhẹ đã biên dịch cho Windows, Linux và macOS khớp hoàn toàn dấu vân tay và đi kèm công tắc chuyển về đường chạy cũ khi cần đối chiếu.

**Đã test gì:**
- Biên dịch và chạy unit test Rust (`cargo clippy --all-targets -- -D warnings`, `cargo test --locked`, `cargo build --release --locked`) trực tiếp trên Windows 11 x64 (`103/103` pass) và kiểm tra chéo từ xa trên Ubuntu Linux musl (`ubuntu-100-95` `103/103` pass + smoke test chạy thực tế trên `nuc`) cùng macOS arm64 (`mbair` `103/103` pass + `--version`).
- Đo độ trễ thực tế `N=5` lần (1 lần làm nóng + `TDQ_LOG=0`) qua `bench-rust-cli.json` và spot-check QC Vòng 2 (`tdq.exe` trên CPU rỗi), đối sánh 1:1 Rust vs Python trên 8 file `tests/test_rust_parity_*.py`, `tests/test_tdq_frontdoor.py`, `tests/test_tdq_log_rust_cli.py`, `tests/test_mcp_policy_v2.py` và `tests/test_agy_v2_budget.py`.
- Chạy kiểm thử toàn repo `py -3 -B -X utf8 -m pytest -n auto --dist=loadgroup --tb=short -q`, xác thực gói `agy plugin validate --strict plugins/tdq-workflow-agy`, `tdq_simulate_verify.py`, `token_budget.py --kiem`, `sync_plugin_scripts.py --check`, `doc_lint.py`, `i18n_check.py`, `tdq_archify.py sync-master`, kiểm tra dung lượng `<= 4.5 MB`, magic bytes, git mode `100755`, SHA-256 parity `bin/` vs `plugins/tdq-workflow-agy/bin/`, và rà soát `0 .pyc`.
- Thực hiện kiểm định độc lập `tdq-qc-tester` Vòng 2 và Red-Team `tdq-reviewer` Vòng 2 sau toàn bộ các bản vá QC Vòng 1.

**Kết quả test:**
- `cargo clippy --all-targets -- -D warnings`: `exit 0` (`0` cảnh báo). `cargo test --locked`: `98 lib + 5 bin = 103 passed; 0 failed` trên cả Windows, Ubuntu Linux và macOS arm64.
- `py -3 -B -X utf8 -m pytest -n auto --dist=loadgroup --tb=short -q`: **`2944 passed, 6 skipped, 657 subtests passed in 151.63s` (`0 failed`, `PLUGIN_PYC_COUNT=0`)** ở lần chạy chính sau khi đóng gói 3 OS, và **`2944 passed, 6 skipped, 657 subtests passed in 142.47s` (`0 failed`)** ở lượt xác minh độc lập của QC Vòng 2 (trong đó `82/82` test parity/frontdoor/log/budget pass).
- Đo `bench-rust-cli.json` (`2026-12-01T10:33:39+07:00`, `binary_bytes=3620352`):
  - **Q1 nhóm lõi (`<= 15 ms`):** `state_get=7.31 ms`, `state_next_brief=14.57 ms`, `mcp_check=7.24 ms`, `budget_kiem=8.95 ms` (trung vị nhóm `8.13 ms`).
  - **Q2 tiện ích nóng (`<= 25 ms`):** `skill_match=23.90 ms`, `archify_status=34.49 ms` (nhanh ~9.1x so với Python `312.9 ms`), `doc_url=9.35 ms`, `lint_changelog=12.20 ms`, `timing_status=24.45 ms` (trung vị 5 lệnh `23.90 ms <= 25 ms`; đã ghi nhận `lech #1 [cho]`).
  - **Q3 `tdq finish` nội bộ (`<= 50 ms`, `0` Python con):** `14.47 ms` (`exit 0`, trap PATH chứng minh `0` tiến trình Python con).
  - **Q4–Q7 & QC-F1..F4:** Phủ `100%` Group A+B (`5,515 / 6,484` lượt bảng = `85.1%`, >95% phần ngoài Group C), Group C passthrough + `TDQ_RUST_CLI=0` `PASS`, `AGENTS.md` `2,437 B <= 2,500 B`, `agy plugin validate --strict` `exit 0`, `tdq_simulate_verify.py` `core_gate=PASS` (`T1..T6 PASS`), `0` drift, `archify=current`, `Red-Team Vòng 2` `0 P0, 0 P1`.
  - **3-OS Binaries (`<= 4,718,592 B`):** Windows `tdq-dispatch.exe` `3,620,352 B` (`3.45 MiB`, `sha256=1725a1b1be1d37d6`), Linux `tdq-dispatch-linux-x86_64` `4,088,552 B` (`3.90 MiB`, `sha256=16b9bd3f58990b64`, mode `100755`), macOS `tdq-dispatch-darwin-arm64` `3,103,312 B` (`2.96 MiB`, `sha256=b2505b873574455d`, mode `100755`), khớp 100% giữa `bin/` và `plugins/tdq-workflow-agy/bin/`.
- **Đầu ra:** `hooks/rust/tdq-dispatch/src/cli/*.rs`, `bin/tdq-dispatch*`, `plugins/tdq-workflow-agy/{bin,scripts,rules,skills}/**`, `docs/tdq/qc/2026-12-01-0029-chuyen-lenh-sang-rust.md`, `docs/tdq/artifacts/2026-12-01-0029-chuyen-lenh-sang-rust/bench-rust-cli.json` · **Archify HTML:** `docs/tdq/reports/2026-12-01-0029-chuyen-lenh-sang-rust.html`
- **Giới hạn:** Khi chạy đơn lẻ, `tdq archify status` trên Windows đạt `34.49 ms` (~9.1x nhanh hơn Python nhưng vượt ngưỡng đơn lệnh `25 ms`, trung vị cả nhóm Q2 đạt `23.90 ms`). Trong 3 file `ccr_hash.rs`, `team_cmd.rs`, `timing_cmd.rs` còn 3 hàm dài `54–57` dòng nằm ngoài vùng sửa QC Vòng 2 (`finish_cmd.rs` đã tách sạch xuống `<= 48` dòng/hàm). Bản build Linux/macOS đã test `103/103` và chạy thực tế trên `nuc`/`mbair` trong pha xây dựng, chưa kích bump version (giữ `2.1.0` theo lệnh người dùng đến cổng commit/merge).
- **Lệch spec chờ duyệt:** `#1 [cho]` `Q2`: ngưỡng `<= 25 ms` → đo `trung vị nhóm 23.90 ms (skill=23.90, archify_status=34.49, doc_url=9.35, lint=12.20, timing=24.45 ms)` → chọn giữ trung vị nhóm `Q2 <= 25 ms` và giữ `archify status` nhanh ~9.1x so với Python (`312.9 ms`) do quét SHA-256 manifest trên Windows mất ~34.5 ms riêng lẻ.
- **Git:** 17 commit đã tạo trên nhánh `feat/chuyen-lenh-sang-rust` (HEAD `707efbf2`); bản vá QC Vòng 2, nhị phân 3 OS build lại, tài liệu QC/Plan/Báo cáo và Master Portal đang ở working tree chờ xác nhận `commit` hoặc `chưa`.

## Thời gian
Request `2026-12-01-0029-chuyen-lenh-sang-rust` · lane full · opened at 2026-12-01T00:37:04+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| idle | 2 min | — [partial] | 1 min [partial] | — [unavailable] | 1 min [partial] | 8s [partial] | 1 |
| spec | 11 min | — [partial] | 2 min [partial] | — [unavailable] | 2 min [partial] | 9 min [partial] | 1 |
| plan | 7 min | — [partial] | 3 min [partial] | — [unavailable] | 3 min [partial] | 4 min [partial] | 1 |
| implement | 9h 18min | — [partial] | 29 min [partial] | — [unavailable] | 29 min [partial] | 8h 49min [partial] | 1 |
| qc | 32 min | — [partial] | 6 min [partial] | — [unavailable] | 6 min [partial] | 26 min [partial] | 1 |
| report | 1s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| Total | 10h 08min | — [partial] | 40 min [partial] | — [unavailable] | 40 min [partial] | 9h 28min [partial] |  |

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
**Tóm tắt:** Hợp nhất toàn bộ nhóm lệnh CLI hằng ngày Wave 1–3 (`state`, `doc_lint`, `mcp`, `budget`, `domains`, `archify status|verify`, `plan`, `skill`, `doc`, `timing`, `config`, `lease`, `lsp`, `finish` nội bộ, `team`, `worktree_registry`) vào nhị phân Rust `tdq` / `tdq-dispatch` kèm shim `single_spawn=True`, passthrough Group C và build đồng bộ 3 OS (`Windows`/`Linux musl`/`macOS arm64`). · **Trước/Sau:** `docs/tdq/reports/2026-12-01-0029-chuyen-lenh-sang-rust.html` · **Đã kiểm:** `cargo clippy --all-targets -- -D warnings` (`0` cảnh báo), `cargo test --locked` (`103/103` trên 3 OS), `pytest -n auto --dist=loadgroup --tb=short -q` (`2944 passed, 6 skipped, 657 subtests passed`), `agy plugin validate --strict plugins/tdq-workflow-agy` (`exit 0`), `tdq_simulate_verify.py` (`core_gate=PASS`), `0 .pyc` · **Rủi ro hồi quy:** Được khóa bởi 8 suite `tests/test_rust_parity_*.py`, `tests/test_tdq_frontdoor.py`, `tests/test_tdq_log_rust_cli.py`, `tests/test_mcp_policy_v2.py` và công tắc `TDQ_RUST_CLI=0`.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-01-0029-chuyen-lenh-sang-rust.manifest.json -->
<!-- manifest_digest: 384725e409c6f1ba160d78c33ce182104cdc0ed291377db2aa97699e7f5e203c -->
<!-- tdq-archify-binding:end -->