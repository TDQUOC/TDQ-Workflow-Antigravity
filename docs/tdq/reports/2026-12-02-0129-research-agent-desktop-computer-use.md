# BÁO CÁO — Nghiên cứu Chi tiết agent-desktop và So sánh Hệ sinh thái Computer Use Plugins

Ngày: 2026-12-02 · Mã yêu cầu: 2026-12-02-0129-research-agent-desktop-computer-use (7 task tick đủ)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Nghiên cứu đã bóc tách trọn vẹn kiến trúc, giới hạn ba hệ điều hành và tốc độ thực tế của công cụ điều khiển máy tính bằng cây giao diện. So sánh sáu mươi lăm bằng chứng qua bốn nhóm đối thủ giúp chọn hướng gắn kỹ năng theo ngữ cảnh kèm công cụ dòng lệnh riêng. Nhờ vậy hệ thống giữ nguyên tốc độ nhanh, không phình bộ nhớ nền và chặn rò rỉ dữ liệu màn hình.

**Trước request (trạng thái/flow):**
- Nhóm mới nắm công cụ điều khiển máy tính ở mức tổng quan sơ bộ, chưa có bản đồ kiến trúc nội tại hay luồng xử lý năm chặng hoàn chỉnh.
- Chưa có số liệu đo tốc độ thực tế trên máy Windows, bảng biến động ba phiên bản hay khung so sánh ngang hàng với các công cụ nhìn màn hình và trình duyệt.
- Chưa chốt được cách tích hợp vào quy trình làm việc mà vẫn giữ trần bộ nhớ luôn nạp gọn nhẹ và tránh rò rỉ dữ liệu nhạy cảm.

**Sau request (trạng thái/flow):**
- Có trọn bộ hồ sơ điều tra chỉ đọc gồm bốn nhánh chuyên sâu và sổ sáu mươi lăm bằng chứng truy vết nguồn mã hay liên kết rõ ràng.
- Xác định rõ mười bảy số đo tốc độ trên Windows không xâm lấn cùng danh mục bẫy Chromium, Wayland, quyền nâng cao Windows và quyền riêng tư macOS.
- Hoàn thiện ma trận tám tiêu chí qua bốn nhóm công cụ thay thế, từ đó chọn phương án kỹ năng theo ngữ cảnh phối hợp ba tầng tiết kiệm ngân sách nhất.

```mermaid
flowchart LR
    Y["Yêu cầu điều tra công cụ"] --> N1["Phân tích kiến trúc lõi"]
    Y --> N2["Tổng hợp bẫy ba hệ điều hành"]
    Y --> N3["Đo tốc độ chỉ đọc trên Windows"]
    Y --> N4["So sánh bốn nhóm đối thủ"]
    N1 --> H["Hợp nhất sáu mươi lăm bằng chứng"]
    N2 --> H
    N3 --> H
    N4 --> H
    H --> K["Kiểm định hai vòng và xuất báo cáo"]
```

**Kết quả & Tác động:**
- Chốt hướng tích hợp tối ưu không làm tăng dung lượng quy tắc nền và giữ nguyên quy mô gói công cụ hiện tại.
- Tạo bộ hồ sơ và sơ đồ tương tác bốn tầng sẵn sàng làm cơ sở cho bước thiết kế kỹ năng ở chặng tiếp theo nếu được phê duyệt.

---

**Đã test gì:**
- Kiểm định toàn bộ `DoD Q1`–`Q5` trên PowerShell 5.1 (`PYTHONDONTWRITEBYTECODE="1"`, `py -3 -B -X utf8`): kiểm đủ `4/4` shard + `evidence.jsonl` (`0` trùng ID, `confidence` hợp lệ), cấu trúc `shard-1` & `shard-2` (`PlatformAdapter`, `1.0.2`/`1.1.0`/`1.3.1`), benchmark chỉ-đọc Windows `win-bench.json`, đối chiếu 4 nhóm/8 trục trên `shard-4` (`Native A11y`), và toàn vẹn chỉ-đọc trên `TDQ-Workflow-Antigravity` lẫn kho `agent-desktop`.
- Kiểm định chuyên sâu 2 vòng (`QC-I1..I4`): mở rộng truy vết `122` cụm `[EV-S*]` trong `docs/tdq/research/2026-12-02-0129-research-agent-desktop-computer-use.md` <-> `evidence.jsonl`, đọc chéo trực tiếp `path:line` trong `agent-desktop` và mã `TDQ-Workflow v2.2.0`, rà quét PII trên `11/11` tệp nghiên cứu/artifact, và chạy `doc_lint.py` trên cả Rust mặc định lẫn `TDQ_RUST_CLI=0` + kiểm `0 .pyc`.

**Kết quả test:**
- **QC Vòng 2 (`T3.1`) đạt `VERDICT: PASS`** sau vòng vá `QC1.1`–`QC1.2` (khắc phục dứt điểm lỗi thiếu cụm `Native A11y` ở `shard-4` và phân loại lại `confidence` từ Vòng 1):
  - `Q1` **PASS** (`Q1_OK 65`, `0` trùng ID); `Q2` **PASS** (`Q2_OK`); `Q3` **PASS** (`Q3_OK 17`, `mutating_commands_run = 0`, `pii_redacted = True`); `Q4` **PASS** (`Q4_OK`, đủ `Native A11y` và 6 từ khóa DoD); `Q5` **PASS** (`Q5_OK ['?? .codex/', '?? graphify-out/']`, `0` sửa đổi ở `plugins/`, `hooks/`, `scripts/`, `skills/`, `tests/`, `.github/`).
  - `QC-I1` **PASS**: `TRACE_EXPANDED` `65/65` bản ghi khớp `1-1` (`missing=[]`, `uncited=[]`) trong `research/*.md` (`141` dòng `<= 500`).
  - `QC-I2` & `QC-I3` **PASS**: Đối chiếu khớp trực tiếp `Cargo.toml`, `src/cli/mod.rs` (`60` lệnh), `crates/ffi`, `crates/linux`, `probes/*/FINDINGS.md`, `win-bench.json` (`17` bài đo: `.exe` `16.57 ms` vs `.cmd` `34.87 ms` vs Node `74.63 ms` vs `.ps1` `138.56–150.46 ms`, non-UIA `15.69–18.00 ms` vs UIA floor `45.53–48.32 ms`), đủ caveat (`Cache.GetItems`, `shard-2:11` cạnh `~84%`) và `0` PII (đường dẫn tài khoản đã che kín trên `11/11` tệp).
  - `QC-I4` **PASS**: `SHARD_PARITY_EXACT True 65 65`, `FLAG_MISMATCH=[]`, phân bố **`53 Verified`** (`verified: true`), **`11 Single-source`** (`verified: false`), **`1 Unverified`** (`verified: false`).
  - `doc_lint.py` (Rust + `TDQ_RUST_CLI=0`) trên `research/*.md`, `qc/*.md` & `reports/*.md`: `0 violation(s) total, exit 0`; `0 .pyc` & `0 __pycache__`.

**Đầu ra:**
- Hồ sơ shard & bằng chứng: `docs/tdq/artifacts/2026-12-02-0129-research-agent-desktop-computer-use/{shard-1-arch-pipeline.md,shard-2-pros-cons-os-limits.md,shard-3-windows-empirical-bench.md,win-bench.json,shard-4-competitors-integration.md,shard-1..4.ev.jsonl,evidence.jsonl,report-drilldown.json}`.
- Tài liệu TDQ chính thức: `docs/tdq/research/2026-12-02-0129-research-agent-desktop-computer-use.md` (`141` dòng), `docs/tdq/qc/2026-12-02-0129-research-agent-desktop-computer-use.md`, `docs/tdq/plan/2026-12-02-0129-research-agent-desktop-computer-use.md`, `docs/tdq/reports/2026-12-02-0129-research-agent-desktop-computer-use.md` · **Archify HTML:** `docs/tdq/reports/2026-12-02-0129-research-agent-desktop-computer-use.html`.

**Giới hạn:**
- Phiên đo thực nghiệm Windows chạy trong sandbox desktop cô lập `WinSta0\exebox-<REDACTED_ID>` (`EnumWindows` trả `hwnd_count = 0`), nên các lệnh liệt kê cửa sổ và `snapshot` trả lỗi an toàn `INTERNAL` / `WINDOW_NOT_FOUND` (trong khi `version`, `permissions`, `list-displays`, `skills get desktop`, `status` với `AGENT_DESKTOP_HOME` chạy thông suốt `15.69–48.11 ms`).
- Phiên bản `v1.3.1` & `1.4.0` chưa build/chạy binary cục bộ (`Single-source` từ changelog/tag upstream), và mốc `"frontier 2026 72.6%–74.2% OSWorld"` của OpenAI được giữ ở mức `Unverified`.
- Toàn bộ tệp hiện đang ở trạng thái uncommitted trên nhánh `research/agent-desktop-computer-use`; thư mục `.agents/` untracked sẵn được giữ nguyên.

**Lệch spec chờ duyệt:**
- Không có (`no spec deviation recorded`).

**Git:**
- Nhánh: `research/agent-desktop-computer-use` (tạo từ `dev` @ `a909fe36`) · Hiện trạng: chưa commit, `.agents/` giữ nguyên.
- Giữ `0` thay đổi ở mã sản phẩm `TDQ-Workflow-Antigravity` lẫn kho `agent-desktop`, không `Co-Authored-By:`, chưa push.

## Thời gian

Request `2026-12-02-0129-research-agent-desktop-computer-use` · lane full · opened at 2026-12-02T01:34:32+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| idle | 0s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| analyze | 8 min | — [partial] | 1 min [partial] | — [unavailable] | 1 min [partial] | 7 min [partial] | 1 |
| spec | 15 min | — [partial] | 58s [partial] | — [unavailable] | 58s [partial] | 14 min [partial] | 1 |
| plan | 6h 59min | — [partial] | 2 min [partial] | — [unavailable] | 2 min [partial] | 6h 57min [partial] | 1 |
| implement | 10 min | — [partial] | 3 min [partial] | — [unavailable] | 3 min [partial] | 8 min [partial] | 1 |
| qc | 12 min | — [partial] | 49s [partial] | — [unavailable] | 49s [partial] | 12 min [partial] | 1 |
| report | 1s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| Total | 7h 44min | — [partial] | 7 min [partial] | — [unavailable] | 7 min [partial] | 7h 37min [partial] |  |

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

- **Tóm tắt:** Hoàn tất điều tra chuyên sâu `vercel-labs/agent-desktop` (`6` crate, `PlatformAdapter` `4` subtrait, FFI `v6`, pipeline `5` chặng / `60` lệnh), tổng hợp bẫy 3 OS + bảng delta `1.0.2`/`1.1.0`/`v1.3.1` (`1.4.0` note), đo thực nghiệm chỉ-đọc Windows (`17` benchmarks), đối chiếu `4` nhóm Computer Use × `8` trục và thiết kế phương án tích hợp **Option 1 (`4.90/5.00`)** cho Antigravity/`TDQ-Workflow v2.2.0` (`0 B` bloat `AGENTS.md`). · **Trước/Sau:** [docs/tdq/reports/2026-12-02-0129-research-agent-desktop-computer-use.html](docs/tdq/reports/2026-12-02-0129-research-agent-desktop-computer-use.html) · **Đã kiểm:** `Q1`–`Q5` PASS, `QC-I1..I4` Vòng 2 PASS (`65` bản ghi: `53 Verified` / `11 Single-source` / `1 Unverified`), `0` lộ đường dẫn tài khoản PII, `doc_lint` `0` vi phạm (Rust & Python), `0` thay đổi mã sản phẩm/`agent-desktop`, `0 .pyc`. · **Rủi ro hồi quy:** Không có sửa đổi runtime hay mã nguồn sản phẩm (`Work kind: investigate`, `0` lệch spec).
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-02-0129-research-agent-desktop-computer-use.manifest.json -->
<!-- manifest_digest: e5f7fd3b97c6815ac7c040906d2f4a3e65a6fb8daaa8db4c8f6711fb9c7a2cba -->
<!-- tdq-archify-binding:end -->