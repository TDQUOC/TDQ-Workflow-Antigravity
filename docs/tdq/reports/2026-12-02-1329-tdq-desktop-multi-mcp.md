# BÁO CÁO — Thiết kế Tích hợp `agent-desktop` Add-on (`tdq setup`) và Định tuyến Kết hợp Đa MCP/Tools

Ngày: 2026-12-02 · Mã yêu cầu: 2026-12-02-1329-tdq-desktop-multi-mcp (7 task + 1 vòng fix Red-Team tick đủ)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Trước đây công cụ điều khiển màn hình bị chặn trong trạm cách ly và thiếu quy tắc tự động phối hợp đa công cụ. Nghiên cứu đã đo thực nghiệm trên hệ thống thật, chạy kiểm định phản biện hai lớp và chốt lộ trình cài đặt hai nhịp kèm sơ đồ năm tầng. Nhờ đó tác tử điều khiển được giao diện thật, giữ nguyên ngân sách nền gọn nhẹ và bảo vệ an toàn các lệnh phá hủy.

**Trước request (trạng thái/flow):**
- Phiên chạy lệnh thông thường trên Windows bị cô lập khỏi màn hình thật nên không thấy được hộp thoại ứng dụng của người dùng.
- Bật thẳng máy chủ điều khiển màn hình sẽ đẩy đủ bảy mươi lăm tên lệnh vào danh sách ngữ cảnh và làm sai lệch phân loại quyền đọc hay ghi.
- Chỉ dẫn phối hợp giữa đọc mã, trình duyệt, giao diện desktop, đối chiếu ảnh và tra cứu mạng còn phân mảnh và thiếu kiểm soát chuyển tầng.

**Sau request (trạng thái/flow):**
- Chốt lộ trình cài đặt phụ trợ hai nhịp không chạm quy tắc nền: khởi đầu bằng kết nối bản địa tùy chọn rồi chuyển sang cổng gom bốn lệnh giúp cắt hơn tám mươi tám phần trăm dung lượng mô tả.
- Thống nhất kiến trúc điều phối năm tầng kèm hợp đồng bàn giao từ trình duyệt sang hộp thoại hệ điều hành và quay lại kiểm chứng kết quả web tự động.
- Hoàn thiện bản thiết kế vá đồng bộ mười chín tệp nguồn nhằm vá lỗi thứ tự tìm mã, khóa đủ mười hành động phá hủy, kiểm đệ quy lệnh gộp và khớp mẫu lọc lúc đóng gói gói mở rộng.

```mermaid
flowchart LR
    Y["Yêu cầu thiết kế tích hợp và định tuyến"] --> R["Đánh giá bốn phương án cài đặt phụ trợ"]
    Y --> S["Mô phỏng thực nghiệm đo dung lượng và quyền"]
    Y --> M["Kiến trúc điều phối năm tầng tự động"]
    Y --> B["Bản vá đồng bộ mười chín tệp nguồn"]
    R --> K["Kiểm định hai lớp phản biện và độc lập"]
    S --> K
    M --> K
    B --> K
    K --> X["Chốt phương án tối ưu hai nhịp không phình bộ nhớ"]
```

**Kết quả & Tác động:**
- Giữ nguyên dung lượng tệp quy tắc nền, tổng phần luôn nạp, số lượng kỹ năng và giới hạn điểm hook đúng chuẩn gói mở rộng hiện tại.
- Cung cấp sẵn ma trận mười chín tệp vá đồng bộ, quy trình kiểm thử bảy lớp và kế hoạch hoàn tác một bước cho đợt triển khai mã nguồn tiếp theo.

---

**Đã test gì:**
- Chạy tươi bộ mô phỏng không xâm lấn `docs/tdq/artifacts/2026-12-02-1329-tdq-desktop-multi-mcp/sim/bench_sim.py` (`45` hàm, tối đa `39` dòng/hàm `<= 50` LOC) trong thư mục tạm với `TDQ_LOG=0` và `TDQ_KHONG_CHAM_MAY=1`: đo `Sim-A` (`tools/list` JSON-RPC trên binary `agent-desktop 1.4.0`, `tdq_mcp_shrink.py`, `context_surface.py`, schema 4-tool Facade), `Sim-B` (`ctypes` `WinSta0`, `tdq_mcp_launcher.mjs`, audit đủ `75` tool trên `mcp_policy.py` & Rust v2 + gọi live binary `tdq-dispatch.exe --event PreToolUse --mcp-guard --profile strict` trên `8` tool), `Sim-C` (`tdq_setup.py --scan-json`, slot `tdq_simulate_verify.py`, probe BM25 `10` prompt), và mô hình 3D `Sim-D`.
- Kiểm định ngân sách `AGY-Native v2.2.0` bằng `py -3 -B -X utf8 -m pytest tests/test_agy_v2_budget.py -q`.
- Kiểm định mức **`ultra` 2 lớp**: phản biện Red-Team độc lập `tdq-reviewer` (Vòng 1 `5 HIGH`, `3 MEDIUM`, `3 LOW` -> vòng vá `QC1.1` -> Vòng 2 **`VERDICT: PASS`** `0 HIGH`/`0 MEDIUM`), kiểm định viên độc lập `tdq-qc-tester` (`QC-I1..I4` & `Q1`–`Q5`), `scripts/doc_lint.py` trên cả Rust mặc định lẫn `TDQ_RUST_CLI=0`, `tdq archify verify`, `scripts/tdq_meta_gate.py`, rà PII / `exebox-` ID thô, và `0 .pyc` / `0` diff mã sản phẩm.

**Kết quả test:**
- **Phản biện Red-Team (`T3.1`) & QC độc lập (`T3.2`) đều đạt `VERDICT: PASS`**, đóng trọn `11/11` phát hiện từ Vòng 1 qua `QC1.1` (`Q1`–`Q5` và `QC-I1..I4` PASS `100%`):
  - **Chấm điểm trọng số 4 phương án (`Inferred`):** `Option 2 Facade/Gateway 75->4` **`8.30/10`** (#1 mục tiêu Nhịp B) > `Option 1 Native MCP opt-in` **`8.10/10`** (#2 nền Nhịp A ít rủi ro nhất) > `Option 3 Hybrid WinSta0` **`7.65/10`** (#3 bổ trợ chẩn đoán) > `Option 4 Sandbox toggle` **`6.15/10`** (**LOẠI**).
  - **`Sim-A` (`Measured`, `Verified`):** `raw_75_tools = 42,609 B` (`name list = 1,510 B`) -> `caveman_shrunk_75_tools = 42,111 B` (**`-1.17%`**, đối chiếu `-26.53%` trên `108` TDQ MCP tools `100,876 B -> 74,118 B`) -> **`facade_4_tools = 5,063 B` (`-88.12%` payload, `name list = 60 B` `-96.03%`)** (chuẩn hóa câu chữ 2 ghi chú `LOW` từ `shard-4:41`/`shard-1:118` theo đúng **`88.12%` payload / `96.03%` name list**).
  - **`Sim-B` (`Measured`, `Verified`):** `WinSta0\exebox-<REDACTED_ID>` (`EnumWindows = 0`); `75` tool ground truth (`22` read, `43` write, `10` destructive gồm `desktop_launch`): v1 trusted `53/75` FN (`100%` write/destructive thành `read`), v1 untrusted hạ `10/10` destructive thành `write`, v2 `classify_mcp_v2_tier` đạt `22/22` FP (`Write`) + lọt `9/10` destructive; **live `tdq-dispatch.exe`** khớp **`8/8` (`all_match_mirror = True`)** (`7` tool -> `Write`/`ask`, chỉ `desktop_sandbox_exec` -> `Destructive`/`deny`).
  - **`Sim-C` (`Measured`, `Verified`):** `tdq_setup.py --scan-json` trả `exit 0` (`0 B` stderr, `agent_desktop_present = false`); `tdq_simulate_verify.py` đã có `T1..T6` nên mở rộng `T3` + thêm **`T7`** (giữ nguyên `T6`); probe `10` prompt có **`5/10` hụt năng lực** ở BM25 live (`36` skills).
  - **`Sim-D` (`Modeled`, `Inferred`, có dao động `ms` tường bình thường giữa các lượt chạy tươi):** Workflow #3 (`Hybrid Web Upload + Win32 Open Dialog`) đã cộng đủ `1,266` tok Facade + `launcher_ms`: **`94.1 Q` (`+64.9`), `7,593.5 ms` trên đĩa / `7,599.1 ms` ở lượt QC (`1.92x`), `4,325` tok (`-59.95%`)**.
  - **Sổ chứng cứ, Ngân sách & Blueprint `19` file:** `evidence.jsonl` đạt **`66/66`** (`53 Verified`, `9 Inferred`, `2 Single-source`, `2 Unverified`), truy vết `1-1` (`missing=[]`, `uncited=[]`) trong `research/*.md` (`165` dòng `<= 500`); bổ sung **`#19` `tools/patches/agy_manifests.py:90`** (matcher `"mcp_.*|call_mcp_tool"`), `test_agy_v2_budget.py` **`5 passed in 0.07s`** (`AGENTS.md = 2,463 / 2,500 B` +`0 B`, `always-on = 3,538 / 5,000 B` +`0 B`, `5` skills, `5` hooks entries).
  - **Cổng đóng gói (`Q6`):** `doc_lint.py` (Rust + `TDQ_RUST_CLI=0`) trên `research`, `qc`, `reports`, `plan` đạt `0 violation(s), exit 0`; `tdq archify verify` = `status=current` (`binding.valid=true`); `tdq_meta_gate.py` `PASS`; `0` PII; `0` raw `exebox-` ID; `0 .pyc`; `0` sửa mã sản phẩm.

**Đầu ra:**
- Hồ sơ nghiên cứu & mô phỏng: `docs/tdq/research/2026-12-02-1329-tdq-desktop-multi-mcp.md` (`165` dòng), `docs/tdq/artifacts/2026-12-02-1329-tdq-desktop-multi-mcp/{evidence.jsonl,shard-1..4.md,shard-1..4.ev.jsonl,redteam-audit.md,sim/bench_sim.py,sim/sim-results.json,report-drilldown.json}`.
- QC, Plan & Báo cáo: `docs/tdq/qc/2026-12-02-1329-tdq-desktop-multi-mcp.md` (`VERDICT: PASS`), `docs/tdq/plan/2026-12-02-1329-tdq-desktop-multi-mcp.md` (`HOÀN THÀNH`), `docs/tdq/reports/2026-12-02-1329-tdq-desktop-multi-mcp.md` · **Archify HTML:** `docs/tdq/reports/2026-12-02-1329-tdq-desktop-multi-mcp.html`.

**Giới hạn:**
- `EV-M-01` (`Unverified`): Hành vi và độ trễ runtime của `agent-desktop 1.4.0` (`--headed`) cùng Facade trên macOS (`AX`/`TCC`) và Linux (`AT-SPI`/`Wayland`) chưa đo thực nghiệm trong chu kỳ Windows này.
- `EV-M-02` (`Unverified`): Độ trễ stdio thực tế và ca góc của proxy `scripts/tdq_desktop_facade_mcp.mjs` (Phase C) chưa đo thực tế vì `Work kind: investigate` cấm sửa mã sản phẩm trước khi duyệt `build`.
- Suy luận `stdio MCP -> WinSta0\Default` giữ nhãn `Inferred` (`EV-S1-15`, cần chạy live MCP `WinSta0` probe ở Phase B); `agent-desktop 1.4.0` không có cờ `--since` và vẫn chịu giới hạn UIPI với tiến trình quyền Admin cao hơn.

**Lệch spec chờ duyệt:**
- không có (`tdq_state.py lech list` -> `no spec deviation recorded`).

**Git:**
- Nhánh: `research/tdq-desktop-multi-mcp` (tạo từ `dev`) · Hiện trạng: chưa commit (`0` thay đổi ở `plugins/`, `hooks/`, `scripts/`, `skills/`, `tests/`, `.github/`, giữ nguyên `.agents/` untracked sẵn, không `Co-Authored-By:`, chưa push).

## Thời gian

Request `2026-12-02-1329-tdq-desktop-multi-mcp` · lane full · opened at 2026-12-02T13:29:32+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| idle | 0s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| analyze | 7 min | — [partial] | 2 min [partial] | — [unavailable] | 2 min [partial] | 5 min [partial] | 1 |
| spec | 5 min | — [partial] | 1 min [partial] | — [unavailable] | 1 min [partial] | 3 min [partial] | 1 |
| plan | 10 min | — [partial] | 3 min [partial] | — [unavailable] | 3 min [partial] | 6 min [partial] | 1 |
| implement | 24 min | — [partial] | 12 min [partial] | — [unavailable] | 12 min [partial] | 12 min [partial] | 1 |
| qc | 26 min | — [partial] | 3 min [partial] | — [unavailable] | 3 min [partial] | 23 min [partial] | 1 |
| report | 1 min | — [partial] | 28s [partial] | — [unavailable] | 28s [partial] | 53s [partial] | 1 |
| Total | 1h 13min | — [partial] | 23 min [partial] | — [unavailable] | 23 min [partial] | 51 min [partial] |  |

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

- **Tóm tắt:** Hoàn tất điều tra mã nguồn + mô phỏng thực nghiệm không xâm lấn `Sim-A..D` cho `2026-12-02-1329-tdq-desktop-multi-mcp`: chốt lộ trình 2 nhịp `Option 1 Native MCP opt-in (8.10/10)` -> `Option 2 Facade 4-tool (8.30/10, 5,063 B, -88.12% payload / -96.03% name list)`, Kiến trúc Điều phối Đa MCP/Tools 5 Tầng tự động, và bản thiết kế vá đồng bộ `19` file Dual-Track Python/Rust (gồm `tools/patches/agy_manifests.py:90`, đủ `10/10` destructive + kiểm đệ quy `batch.commands_json` + khóa `output_path`) bảo toàn `AGENTS.md = 2,463 B (+0 B)` và `5` plugin skills. · **Trước/Sau:** [docs/tdq/reports/2026-12-02-1329-tdq-desktop-multi-mcp.html](docs/tdq/reports/2026-12-02-1329-tdq-desktop-multi-mcp.html) · **Đã kiểm:** Red-Team Vòng 2 `VERDICT: PASS`, QC độc lập `ultra` `Q1`–`Q6` & `QC-I1..I4` `VERDICT: PASS` (`66/66` evidence, `rust_binary_v2_live 8/8`, `test_agy_v2_budget.py` `5 passed`), `doc_lint` (Rust & Python `0` lỗi), `tdq archify verify` `current`, `tdq_meta_gate` `PASS`, `0` PII, `0` raw `exebox-` ID, `0 .pyc`, `0` thay đổi mã sản phẩm. · **Rủi ro hồi quy:** Không có thay đổi runtime hay mã sản phẩm (`Work kind: investigate`, `0` lệch spec).
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-02-1329-tdq-desktop-multi-mcp.manifest.json -->
<!-- manifest_digest: e66fe2c9e746af6a8290d3e048d571798809191f5bd449d6952c350471ee1e89 -->
<!-- tdq-archify-binding:end -->