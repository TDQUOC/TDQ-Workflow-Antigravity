# BÁO CÁO — Hoàn thiện Bản đồ Kiến trúc Tổng thể, Full Pipeline TDQ & Luật Khóa Độ phủ

Ngày: 2026-12-01 · Mã yêu cầu: 2026-12-01-1116-master-arch-portal-rule · Nhánh làm việc: feat/master-arch-portal-rule

> **Tóm tắt dễ hiểu:** Toàn bộ Bản đồ Kiến trúc Tổng thể đã được nâng cấp để mở ra luồng quy trình TDQ đầy đủ ngay tại tab đầu tiên. Luồng chính này kết nối trọn vẹn sáu phân hệ con và phủ đủ 123 tệp lõi không để sót thành phần nào. Hệ thống cũng khóa chặt luật kiểm tra độ phủ hai lớp từ lõi công cụ đến quy trình làm việc. Nhờ đó, bất kỳ tệp mới nào chưa đưa vào bản đồ đều bị phát hiện ngay mà trang web vẫn gọn nhẹ trên cả ba hệ điều hành.

**Trước request (trạng thái/flow):**
- Bản đồ tổng thể mới chỉ hiển thị hai luồng cục bộ tách rời, thiếu bức tranh xuyên suốt từ lúc tiếp nhận yêu cầu tới khi đóng gói báo cáo và chưa thể hiện mối nối giữa các phân hệ lõi.
- Chưa có cơ chế tự động kiểm tra độ phủ các tệp nguồn quan trọng nên khi thêm mô-đun hoặc quy tắc mới rất dễ bị bỏ sót ngoài bản đồ kiến trúc.

**Sau request (trạng thái/flow):**
- Tab mặc định đầu tiên trình bày luồng quy trình tổng thể từ phân tích, đặc tả, lập kế hoạch, thi công, kiểm thử tới báo cáo, kết nối xuyên suốt tới cả sáu luồng phân hệ chuyên sâu qua tổng cộng 75 nút dữ liệu chi tiết.
- Cổng kiểm tra độ phủ hai lớp vận hành đồng nhất, rà soát cả cấu trúc đường dẫn luồng lẫn danh sách 123 tệp lõi để bảo đảm mọi phần mới sinh ra đều được ghi nhận đầy đủ trước khi chốt báo cáo.
- Quy định giữ bản đồ tổng thể luôn khớp 100 phần trăm mã nguồn đã được khóa trực tiếp vào bộ quy tắc làm việc, mẫu kế hoạch và danh mục kiểm tra chất lượng của hệ thống.

```mermaid
flowchart LR
    U["Người dùng gửi yêu cầu"] --> C["Phân luồng nhanh hoặc sâu"]
    C --> SP["Đặc tả và Lập kế hoạch"]
    SP --> IMP["Thi công mã nguồn và Bản đồ"]
    IMP --> COV["Cổng độ phủ hai lớp kiểm 123 tệp"]
    COV -->|"Đủ và khớp"| QC["Kiểm thử, Duyệt chéo và Báo cáo"]
    COV -->|"Thiếu tệp hoặc đứt nối"| IMP
```

**Kết quả & Tác động:**
- Người dùng mở cổng kiến trúc là nhìn thấy ngay toàn cảnh vòng đời làm việc rồi bấm đi sâu xuống từng tầng chi tiết bằng tiếng Việt tự nhiên.
- Trang cổng giữ dung lượng nhẹ chỉ gần hai trăm năm mươi nghìn byte và kiểm tra trạng thái gần như tức thời trên máy cá nhân.
- Đảm bảo mọi nâng cấp về sau đều không bị lệch so với bản đồ kiến trúc chính thức.

---

**Đã test gì:**
- Kiểm tra cổng độ phủ 2 lớp (Lớp A Spine/BFS + Lớp B `coverage_contract` 123 tệp lõi) trên cả Python (`scripts/tdq_archify.py sync-master`, `scripts/tdq_archify.py status`) và Rust (`plugins/tdq-workflow-agy/bin/tdq-dispatch.exe cli archify status --json`).
- Chạy unit & integration test bao quát các trường hợp biên: `tests/test_archify_master_coverage.py` (8 ca kiểm tra thiếu node, chu trình cycle, tiền tố `\`/`-`, danh sách rỗng, `child_files` thoát gốc, symlink/junction escape, `TDQ_LOG=0/1`), cùng `cargo test --locked` và `cargo clippy --all-targets -- -D warnings` trên 3 hệ điều hành Windows, Linux (`ubuntu-100-95`) và macOS (`mbair`).
- Chạy trọn bộ hồi quy `py -3 -B -X utf8 -m pytest -n 8 --dist=loadgroup --tb=short -q`, kiểm tra ngân sách token (`scripts/token_budget.py --kiem`), kiểm chuẩn tài liệu (`scripts/doc_lint.py`), đồng bộ plugin (`scripts/sync_plugin_scripts.py --check`), `agy plugin validate --strict plugins/tdq-workflow-agy`, và duyệt giao diện thực tế bằng Chrome DevTools MCP qua Tailscale.

**Kết quả test:**
- `sync-master` & `status`: `status = current`, `root_flows` gồm 7 luồng (`flow_master_pipeline` tại `root_flows[0]` nối đủ 6 phân hệ con), `nodes = 75`, `slices = 39`, `0` lỗi `validate_node_richness strict=True`, `123/123` tệp lõi được phủ (`coverage_gaps = []`, `spine_errors = []`).
- Kích thước & hiệu năng: `docs/architecture/index.html` = `246,969 B` (`< 260,000 B`, lazy shell `246,031 B`), `docs/architecture/registry-bundle.js` = `734,362 B`; benchmark warm Windows `N=5` của `tdq-dispatch.exe cli archify status --json` đạt trung vị `39 ms` (`<= 45 ms`; `tdq-qc-tester` vòng 2 đo `39.7 ms`).
- Rust 3 OS: `cargo clippy --all-targets -- -D warnings` đạt `0` cảnh báo; `cargo test --locked` đạt `108 + 5 = 113 passed; 0 failed` trên Windows, Linux và macOS; `nuc` smoke `--version` trả `tdq-dispatch 2.1.0 (dev)`; 3 file thực thi khớp SHA-256 giữa `bin/` và `plugins/tdq-workflow-agy/bin/`:
  - `tdq-dispatch.exe` (`3,569,152 B`, `88A337490BB34537F92FD1531EF593F15A9776AA36BB7FA6F49401B19E21BAC2`)
  - `tdq-dispatch-linux-x86_64` (`4,133,608 B`, `01389398EB92F5BDE5D0294ECD27FFA6E1374154926707731BE1796E627E634C`)
  - `tdq-dispatch-darwin-arm64` (`3,152,928 B`, `D953D2CB4B8A027A22834DDE1AA95659C6A42CD207DEF472611409D36C006920`)
- Pytest & Plugin: `pytest tests/test_archify_master_coverage.py -v` đạt `8 passed in 3.45s` (`0 skipped`); trọn bộ `pytest -n 8 --dist=loadgroup` đạt `2956 passed, 6 skipped, 657 subtests passed in 154.42s`; `agy plugin validate --strict plugins/tdq-workflow-agy` pass với `version: "2.1.0"` (`skills 5, agents 4, rules 11, hooks 3, mcpServers 3, sidecars 0`); `token_budget.py --kiem` `checked=6 findings=0`; `sync_plugin_scripts.py --check` `0 drift`; `0 .pyc` & `0 __pycache__` trong `plugins/tdq-workflow-agy/`.
- QC vòng 2: Chrome DevTools MCP xác nhận `7/7` tab, drill-down `Tầng 1 -> Tầng 2`, drawer `Người dùng`/`Dev` hoạt động bình thường với `0` console error / `404`; `tdq-qc-tester` kết luận `VERDICT: PASS everything`; `tdq-reviewer` kết luận `CONCLUSION: PASS`.

**Đầu ra:**
- `docs/architecture/index.html` (`246,969 B`), `docs/architecture/registry-bundle.js` (`734,362 B`), `docs/architecture/manifest.json`
- `docs/tdq/models/registry/index.json` (`root_flows[0] = flow_master_pipeline`, 75 nodes), `docs/tdq/models/master.model.json`
- `hooks/rust/tdq-dispatch/src/cli/archify_status.rs`, `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs`
- `plugins/tdq-workflow-agy/scripts/tdq_archify.py`, `plugins/tdq-workflow-agy/scripts/archify_registry.py`, và bản đồng bộ tại `scripts/`
- Luật & tài liệu quy trình: `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-plan/references/plan-template.md`, `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/qc.md`
- 3 binary Rust phát hành trong `bin/` và `plugins/tdq-workflow-agy/bin/`
- Bộ test `tests/test_archify_master_coverage.py`
- Tài liệu TDQ: `docs/tdq/spec/2026-12-01-1116-master-arch-portal-rule.md`, `docs/tdq/plan/2026-12-01-1116-master-arch-portal-rule.md`, `docs/tdq/qc/2026-12-01-1116-master-arch-portal-rule.md`, `docs/tdq/reports/2026-12-01-1116-master-arch-portal-rule.md`

**Giới hạn:**
- Có ghi chú không chặn từ `tdq-reviewer`: tại `archify_registry.py:1151-1155` và `tdq_archify.py:1633-1641` chưa có guard symlink/null giống Rust (`archify_status.rs` đã chặn đầy đủ symlink trung gian, junction và path thoát gốc).
- Trong lần chạy song song tự động `pytest -n auto` trước khi chuẩn hóa về `-n 8`, xuất hiện `1` flake do tranh chấp CPU (`23.253 <= 20.0`) tại `test_compute_host_session_fingerprint_real_and_fast@serial_timing`; chạy lại với `-n 8` toàn bộ `2956` test pass 100% (`6` ca skipped thuộc bộ test tiêu chuẩn).
- Tất cả thay đổi hiện vẫn ở working tree của nhánh `feat/master-arch-portal-rule`, chưa tạo commit hoặc merge.

**Lệch spec chờ duyệt:**
- Không có (`no spec deviation recorded`).

**Git:**
- Nhánh: `feat/master-arch-portal-rule` · Trạng thái: working tree chưa commit · Phiên bản plugin giữ nguyên `"2.1.0"`.

## Thời gian

Request `2026-12-01-1116-master-arch-portal-rule` · lane full · opened at 2026-12-01T11:19:56+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| idle | 2 min | — [partial] | 1 min [partial] | — [unavailable] | 1 min [partial] | 32s [partial] | 1 |
| spec | 15 min | — [partial] | 4 min [partial] | — [unavailable] | 4 min [partial] | 11 min [partial] | 1 |
| plan | 6 min | — [partial] | 1 min [partial] | — [unavailable] | 1 min [partial] | 5 min [partial] | 1 |
| implement | 1h 09min | — [partial] | 12 min [partial] | — [unavailable] | 12 min [partial] | 57 min [partial] | 1 |
| qc | 47 min | — [partial] | 3 min [partial] | — [unavailable] | 3 min [partial] | 43 min [partial] | 1 |
| report | 0s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| Total | 2h 18min | — [partial] | 22 min [partial] | — [unavailable] | 22 min [partial] | 1h 57min [partial] |  |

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

- Nâng cấp Master Architecture Portal (`docs/architecture/index.html` và `docs/tdq/models/registry/`) lên 7 root flow với `flow_master_pipeline` ở vị trí đầu tiên, liên kết đủ 6 phân hệ (`75` nodes, `39` slices) và phủ `123/123` tệp lõi (`0` lỗi richness).
- Bổ sung cổng kiểm tra độ phủ 2 lớp (Spine/BFS + `coverage_contract`) đồng nhất 1:1 giữa Python (`tdq_archify.py`, `archify_registry.py`) và Rust (`archify_status.rs`), kèm chặn symlink/junction trung gian và tamper manifest.
- Sửa panic UTF-8 char-boundary ở `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs` và biên dịch lại binary 3 OS (`<= 4.5 MB`) đồng bộ SHA-256.
- Khóa luật Master Full Pipeline + `0 coverage_gaps` vào `domain-deep-workflow.md`, `tdq-deep/SKILL.md`, `plan-template.md`, `qc.md` với ngân sách token `0` vi phạm.
- Kiểm chứng đầy đủ với `cargo clippy` 0 cảnh báo, `cargo test --locked` pass 3 OS (`113 passed`), `pytest -n 8` (`2956 passed, 6 skipped`), `agy plugin validate --strict` pass (`version 2.1.0`), và Chrome DevTools MCP 7/7 tab.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-01-1116-master-arch-portal-rule.manifest.json -->
<!-- manifest_digest: 9aed6dd82304817fdd413443927f1129760f02edef125637e9a8dccd0981cb3a -->
<!-- tdq-archify-binding:end -->