# BÁO CÁO — Chuẩn hóa Trình bày Tự nhiên, Chất lượng Nội dung, Archify Drill-Down & URL Tailscale/LAN

Ngày: 2026-11-30 · Mã yêu cầu: 2026-11-30-1607-trinh-bay-tu-nhien-archify (10/10 hạng mục đã chốt đủ)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Trước đây các bản thiết kế, kế hoạch và báo cáo hay bị nén câu chữ và trộn nhiều mã kỹ thuật. Sơ đồ Archify mặc định cũng chỉ phẳng một tầng và thiếu đường dẫn web. Đợt nâng cấp này tách rõ hai vùng đọc, bổ sung cổng kiểm chất lượng nội dung mới và chuyển mặc định sang sơ đồ tương tác bốn tầng hai chế độ. Mọi tệp HTML và Markdown nay đều kèm sẵn URL Tailscale hoặc mạng nội bộ ngay kế bên.

**Trước request (trạng thái và luồng):**
- Trình bày trong chat bị bó trần ngắn 8 đến 16 dòng nên dễ nén nhiều tên tệp và cờ lệnh vào một câu dài, ít có sơ đồ minh họa luồng xử lý.
- Bộ kiểm cũ chỉ quét một đoạn tóm tắt đầu trang, bỏ lọt những đoạn tường chữ dài hơn một trăm từ nối bằng dấu chấm phẩy và dày đặc ký hiệu kỹ thuật.
- Sơ đồ Archify mặc định là bản phẳng một tầng; ngay ở chế độ đi sâu thì hộp hiển thị nhỏ bị cắt chữ, bỏ nhãn mũi tên, thiếu ngăn kéo hai chế độ và tự lấy tiêu đề làm mô tả.
- Mọi tệp tài liệu và sơ đồ chỉ dẫn liên kết cục bộ trên máy nên không bấm mở trực tiếp được từ điện thoại hay thiết bị khác trong mạng.

**Sau request (trạng thái và luồng):**
- **Trình bày chat và tài liệu hai vùng thân thiện:** Gỡ bỏ trần ngắn gượng ép, tách rõ Vùng 1 bằng tiếng Việt đời thường kèm sơ đồ Mermaid cho quy trình và thuật toán, đồng thời chuyển toàn bộ chi tiết mã nguồn và lệnh kiểm thử xuống Vùng 2.
- **Cổng kiểm chất lượng nội dung thế hệ mới:** Tự động chặn tường chữ quá 60 từ kể cả khi ngắt nhiều dòng hay nối bằng dấu chấm phẩy, khóa mật độ ký hiệu kỹ thuật ở Vùng 1, chặn câu tóm tắt sáo rỗng và giữ nguyên an toàn cho hơn một trăm hồ sơ lịch sử.
- **Sơ đồ tương tác Archify bốn tầng mặc định:** Áp dụng cho bản xem trước thiết kế, báo cáo và Bản đồ Kiến trúc Tổng thể với hộp rộng dễ đọc, mũi tên có nhãn, ngăn kéo hai chế độ Người dùng/Dev, nút so sánh Trước/Sau và cổng kiểm độ giàu.
- **URL web Tailscale hoặc mạng nội bộ kế bên mọi tệp HTML và Markdown:** Tự ưu tiên địa chỉ Tailscale nếu đang bật, dự phòng sang mạng nội bộ LAN, kèm máy chủ chỉ đọc khóa chặt thư mục tài liệu để mở đẹp trên mọi thiết bị.

```mermaid
flowchart LR
    user["Người dùng"]
    zone1["Vùng 1: Ngôn ngữ tự nhiên & Sơ đồ Mermaid<br/>(Qua bộ kiểm chất lượng R18)"]
    archify["Sơ đồ tương tác Archify 4 tầng<br/>(Richness Gate · Tab Người dùng/Dev · Trước/Sau)"]
    url_srv["Máy chủ chỉ đọc & URL web kế bên<br/>(Ưu tiên Tailscale → IP LAN → 127.0.0.1)"]
    zone2["Vùng 2: Chi tiết Dev, Thuật toán & Kiểm thử"]

    user --> zone1
    zone1 --> archify
    zone1 --> url_srv
    archify --> url_srv
    url_srv -->|"Mở trực tiếp trên máy tính & điện thoại"| user
    zone1 -.->|"Cần kiểm soát sâu"| zone2
```

**Đã test gì:**
- Chạy trọn bộ kiểm thử tự động Python (`py -3 -B -X utf8 -m pytest -n auto --dist=loadgroup --tb=short -q`), gồm 5 bộ kiểm thử hành vi mới: `tests/test_doc_lint_r18.py`, `tests/test_archify_richness.py`, `tests/test_tdq_doc_server.py`, `tests/test_archify_drilldown_ui.py`, `tests/test_tdq_log_v21_trinh_bay.py` cùng toàn bộ test hồi quy `doc_lint`, `archify_*`, `test_agy_v2_budget.py`, `test_gate_guidance.py`, `test_ma_hoa_subprocess.py`, `test_utf8_io.py`.
- Chạy kiểm thử Rust nhúng `gate_guidance.json` (`cargo test --locked --quiet` tại `hooks/rust/tdq-dispatch`).
- Kiểm thử ngân sách prompt & đồng bộ plugin: `scripts/token_budget.py --kiem`, `scripts/sync_plugin_scripts.py --check`, `scripts/i18n_check.py`, `scripts/tdq_archify.py sync-master` + `status`, `agy plugin validate --strict plugins/tdq-workflow-agy`.
- Kiểm thử bấm thao tác thật (E2E) trên trình duyệt qua Chrome DevTools MCP trên cả 3 URL Tailscale sống (`http://100.70.184.78:18470`): Preview HTML, Master Architecture Portal (đi sâu đủ 4 tầng `flow_hooks_gates -> gate_command_rtk -> rtk_probe_rewrite -> detail_rtk_collision_guard`) và trình đọc Spec `.md` (+ `?raw=1`).
- Thực hiện kiểm định độc lập mức `ultra` với `tdq-qc-tester` và `tdq-reviewer` (đã xử lý triệt để vòng sửa `QC1.1` gồm 2 lỗi UTF-8, 1 P1 chữ ký `defaults/token-budget.json` và toàn bộ góp ý P2).

**Kết quả test:**
- Full Python suite: **2,872 passed, 6 skipped, 0 failed, 657 subtests passed** (sau vá cleanup test `test_tdq_doc_server.py`: `44 passed in 5.30s`).
- Rust `tdq-dispatch`: **76 passed, 0 failed** (`71` unit + `5` integration).
- Ngân sách & Đồng bộ: `AGENTS.md = 2,437 B` (`<= 2,500 B`), 6 file reference `1,115–2,669` token (`<= 3,500` token), `docs/architecture/index.html = 229,313 B` (`< 300,000 B`, `status = current`), `0` drift giữa `plugins/tdq-workflow-agy/scripts/` và `scripts/`, `0` tệp `.pyc`, `agy plugin validate --strict` PASS (`5` skills, `4` agents, `11` rules, `3` hooks, `3` mcpServers).
- Chrome DevTools MCP E2E: **0 lỗi console** trên cả 3 trang, xác nhận đủ 2 tab Người dùng/Dev, đi sâu 4 tầng, bước lá bấm được, nút quay lại breadcrumb, chuyển Trước/Sau và trình đọc Markdown UTF-8 (`?raw=1` HTTP `200`, `/../.env` HTTP `403`, `POST` HTTP `405`).
- QC độc lập `ultra`: **PASS 7/7 DoD (`Q1`–`Q7`)** — cả `tdq-qc-tester` và `tdq-reviewer` đều chốt `VERDICT: PASS` (`0` P0, `0` P1). Biên bản chi tiết tại `docs/tdq/qc/2026-11-30-1607-trinh-bay-tu-nhien-archify.md`.

**Đầu ra:**
- Kiểm định nội dung & Richness Gate: `plugins/tdq-workflow-agy/scripts/doc_lint.py` (`R18`), `plugins/tdq-workflow-agy/scripts/archify_registry.py` (`validate_node_richness`), đồng bộ 0-drift sang `scripts/`.
- Giao diện Archify Drill-Down & Finish: `plugins/tdq-workflow-agy/scripts/archify_portal.py`, `plugins/tdq-workflow-agy/scripts/tdq_archify.py`, `plugins/tdq-workflow-agy/scripts/tdq_finish.py`.
- Máy chủ xem tài liệu & URL Tailscale/LAN: `plugins/tdq-workflow-agy/scripts/tdq_doc_server.py` (đồng bộ sang `scripts/tdq_doc_server.py`).
- Rules, Skills, Templates & Guidance: `plugins/tdq-workflow-agy/rules/{AGENTS,domain-deep-workflow}.md`, 4 cặp skill/template (`plugins/tdq-workflow-agy/skills/**` & `skills/**`), `tools/patches/gate_guidance.{json,py}`, `docs/tdq/token-budget.json`, `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`.
- Master Architecture Portal: 20 node tại `docs/tdq/models/registry/nodes/*.json`, `docs/architecture/index.html`, `docs/architecture/manifest.json`.
- **Archify HTML:** `docs/tdq/reports/2026-11-30-1607-trinh-bay-tu-nhien-archify.html`

**Giới hạn:**
- Chưa cài đè bản cập nhật lên thư mục plugin đã cài ở máy cá nhân (`~/.gemini/config/plugins/tdq-workflow-agy`) và chưa đẩy lên kho từ xa vì nằm ngoài phạm vi yêu cầu này.
- Hơn một trăm hồ sơ lịch sử tạo trước mốc `2026-11-30-1607` được giữ nguyên không viết lại.

**Lệch spec chờ duyệt:** không có (`0` độ lệch).

**Git:** chưa commit (đang ở nhánh `feature/trinh-bay-tu-nhien-archify`, chờ người dùng duyệt `"commit"` hoặc `"chưa"`).

## Thời gian
Request `2026-11-30-1607-trinh-bay-tu-nhien-archify` · lane full · opened at 2026-11-30T16:09:43+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| idle | 34s | — [partial] | 14s [partial] | — [unavailable] | 14s [partial] | 20s [partial] | 1 |
| analyze | 2 min | — [partial] | 27s [partial] | — [unavailable] | 27s [partial] | 2 min [partial] | 1 |
| spec | 1h 10min | — [partial] | 4 min [partial] | — [unavailable] | 4 min [partial] | 1h 06min [partial] | 1 |
| plan | 7 min | — [partial] | 3 min [partial] | — [unavailable] | 3 min [partial] | 5 min [partial] | 1 |
| implement | 48 min | — [partial] | 14 min [partial] | — [unavailable] | 14 min [partial] | 34 min [partial] | 1 |
| qc | 24 min | — [partial] | 6 min [partial] | — [unavailable] | 6 min [partial] | 19 min [partial] | 1 |
| report | 0s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| Total | 2h 32min | — [partial] | 27 min [partial] | — [unavailable] | 27 min [partial] | 2h 05min [partial] |  |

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
**Tóm tắt:** Chuẩn hóa trình bày tự nhiên hai vùng (`R18`), chuyển mặc định sang Archify Drill-Down 4 tầng có ngăn kéo Người dùng/Dev + Trước/Sau + Richness Gate, làm giàu 20 nút Master Portal và bổ sung máy chủ chỉ đọc sinh URL Tailscale/LAN kế bên mọi tệp `.html`/`.md`. · **Trước/Sau:** [Báo cáo Archify Drill-Down](2026-11-30-1607-trinh-bay-tu-nhien-archify.html) · **Đã kiểm:** `pytest -n auto --dist=loadgroup` (`2,872 passed, 6 skipped, 657 subtests`), `cargo test --locked` (`76 passed`), Chrome DevTools MCP E2E (`0` console errors trên 3 trang), `agy plugin validate --strict` PASS, QC độc lập `tdq-qc-tester` & `tdq-reviewer` PASS `7/7` DoD · **Rủi ro hồi quy:** Bảo vệ bởi 5 bộ kiểm thử mới (`78` hàm test), `test_doc_lint_r16.py` (`0` lỗi hồ sơ cũ), `test_archify_delivery.py` (giữ nguyên loopback), `test_agy_v2_budget.py`, `test_utf8_io.py` và `test_ma_hoa_subprocess.py`.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-30-1607-trinh-bay-tu-nhien-archify.manifest.json -->
<!-- manifest_digest: 08f0465b73050dda362701b8ad943d5fbbc8f05a88de797704711354c9562ba9 -->
<!-- tdq-archify-binding:end -->