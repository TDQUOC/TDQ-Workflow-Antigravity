# BÁO CÁO — Kiểm toán Hệ thống Spec & Plan (TDQ v2.6.1) và Đề xuất TDQ SDD 2.0

Ngày: 2026-12-13 · Mã yêu cầu: 2026-12-13-1952-audit-spec-plan (4 shard nghiên cứu + 2 vòng kiểm định Red-Team) · Work kind: investigate · Domain: deep-research · Persona: Principal Research & Root-Cause Lead · Confidence: High
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Hệ thống Spec và Plan hiện nay phình chữ gấp gần ba lần nhưng 14 trên 15 yêu cầu lớn gần nhất vẫn rớt kiểm định vòng một. Đợt kiểm toán chỉ đọc đã tìm ra bốn lỗ hổng cưỡng chế nghiêm trọng, bảy mâu thuẫn nội bộ và đề xuất kiến trúc SDD 2.0 gọn nhẹ hơn. Toàn bộ đề xuất đã vượt qua hai vòng phản biện độc lập mà không sửa bất kỳ tệp mã nguồn nào.

**Trước request (trạng thái/flow):**
- **Tài liệu phình chữ và lặp lại:** Bộ hồ sơ trước khi lập trình dài gần 10 nghìn từ với hơn một nửa khái niệm bị diễn giải lặp lại, ngốn trung vị 37 phút — nhiều hơn cả thời gian lập trình 28 phút.
- **Cưỡng chế hở và rớt kiểm định cao:** Lỗi lệch nhãn giữa mẫu kế hoạch và bộ đọc đã âm thầm tắt kiểm tra chi tiết, đồng thời các cổng chuyển pha bị hở khiến 14 trên 15 yêu cầu lớn gần nhất rớt vòng một.

**Sau request (trạng thái/flow):** Đã hoàn thiện hồ sơ kiểm toán bốn trụ cột cùng bản thiết kế kiến trúc SDD 2.0 gọn nhẹ theo hướng hợp đồng sống.
- **Vá lỗi vỡ mẫu và khóa hổng ở đợt P0:** Khớp lại nhãn danh sách tệp tác động, khóa đường tự gán trạng thái đã duyệt, vá lỗi bỏ qua sơ đồ báo cáo và thêm lượt quét vệ sinh tự động trước kiểm định.
- **Cắt lặp 35 phần trăm và sổ cái máy kiểm ở đợt P1:** Dùng mã tham chiếu quy tắc chung thay vì chép tay, đưa năm mẫu tiêu chí hành vi kèm nhánh lỗi lên đặc tả, và khóa kết quả bằng sổ cái chạy thử thật.
- **Đặc tả sống đồng bộ tự động ở đợt P2:** Tách riêng đặc tả hành vi sống của dự án để tự gộp thay đổi sau mỗi lần bàn giao theo chuẩn năm 2026, kết hợp kiểm thử bất biến và chỉ số chống phình chữ.

```mermaid
flowchart LR
  A["Trước: Tài liệu lặp 2 đến 3 lần (9.9 nghìn từ)"] --> B["Lỗi lệch nhãn và hổng khóa chuyển pha"]
  B --> C["Rớt kiểm định vòng một 14/15 lần"]
  D["Sau (SDD 2.0): Hiến chương và Đặc tả sống dùng chung"] --> E["Đặc tả gọn kèm tiêu chí lỗi và Sổ cái máy kiểm"]
  E --> F["Khóa phạm vi khi viết mã và tự đồng bộ sau bàn giao"]
```

**Phương pháp kiểm chứng:** Chạy Deep Research Swarm gồm 4 worker đọc độc lập (`prompt-spec-auditor`, `engine-sdd-auditor`, `corpus-data-auditor`, `sota-sdd-architect` trên `gemini-4-hydrogen-xhigh`) quét 20 tệp quy tắc/mẫu (`1,612` dòng), toàn bộ mã nguồn cưỡng chế Rust `tdq-dispatch` + Python `scripts/`, toàn bộ kho lịch sử (`221` Specs, `298` Plans trong đó `220` cặp full-lane, `271` Briefs, `217` QCs, `232` Reports, `233` bản ghi `timing.jsonl`) và đối chứng `24` nguồn SOTA 2025–2026 (`sources.jsonl`). Điều phối viên trực tiếp đối chứng mã nguồn các lỗi trọng yếu (`plan-template.md:61`, `doc_lint.py:842`, `tdq_team.py:194`, `pre_tool_use.rs:3355-3399`, `state_cmd.rs:2291-2316, 2467-2503, 2614-2659`, `stop_streak.rs:278-306`), sau đó chạy kiểm định phản biện độc lập 2 vòng bởi `tdq-reviewer` theo bộ cổng `QC-RES` và `QC-I1..I4`.

**Kết quả kiểm chứng:** Đạt `PASS 5/5` hạng mục `QC-RES` + `QC-I1..I4` ở Vòng 2 Ultra Red-Team (`tdq-reviewer` Vòng 1 phát hiện `3 HIGH, 1 MEDIUM` về nguồn Tessl 2026/Adzic, 3 chỗ gắn nhãn `[Verified]` quá tay, điều kiện biên lộ trình `P0.2`/`P1.1`/`P1.3` và số dòng `stop_streak.rs` + `tdq_team.py:194` → đã khắc phục toàn bộ cộng cả 2 lưu ý `LOW` → Vòng 2 `PASS`, `0 HIGH, 0 MEDIUM`). Đã kiểm chứng `24/24` bản ghi `sources.jsonl` và `15/15` bản ghi `evidence.jsonl` hợp lệ, `0` tệp mã nguồn ngoài `docs/tdq/` bị thay đổi (`git status --short` + LSP `detect_changes`), và `tdq lint` trên Brief + Report trả `exit 0`.

**Đầu ra:** `docs/tdq/research/2026-12-13-1952-audit-spec-plan.md`, `docs/tdq/qc/2026-12-13-1952-audit-spec-plan.md`, `docs/tdq/reports/2026-12-13-1952-audit-spec-plan.md` · **Tạo tác:** `docs/tdq/artifacts/2026-12-13-1952-audit-spec-plan/` (`shard-1..4`, `sources.jsonl`, `evidence.jsonl`, `report-drilldown.json`) · **Archify / Hologram HTML:** `docs/tdq/reports/2026-12-13-1952-audit-spec-plan.html`

**Giới hạn:** (1) 18 bản ghi telemetry `v2` trong `docs/tdq/timing.jsonl` có cờ `quality="partial"` do giới hạn gán transcript cửa sổ dự án nên đã đối chứng chéo qua thời gian treo tường không idle (`N=143`) và `model_giay` v1 (`N=42`); (2) giai đoạn `2026-12-08..13` mới có `N=4` cặp Spec/Plan full-lane nên luôn đọc kèm mẫu toàn tháng 12 (`N=13`) và mẫu sâu `N=15`; (3) toàn bộ phiên tuân thủ chế độ chỉ đọc (`3A`) nên chưa áp dụng thay đổi vào mã nguồn cho tới khi người dùng chọn đợt triển khai (`P0`, `P0+P1`, hoặc `P0+P1+P2`); (4) phiên `work_kind=investigate` miễn kiểm tra LSP chỉnh sửa mã theo cấu hình mặc định (`lsp_bo_qua`).

**Lệch spec chờ duyệt:** không có

**Git:** chưa commit (chỉ đọc 100% — chỉ ghi tài liệu nghiên cứu và báo cáo trong `docs/tdq/`)

## Thời gian
Request `2026-12-13-1952-audit-spec-plan` · lane full · opened at 2026-12-13T19:52:43+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| analyze | 27 min | 25 min [partial] | 7 min [partial] | — [unavailable] | 25 min [partial] | 2 min [partial] | 1 |
| Total | 27 min | 25 min [partial] | 7 min [partial] | — [unavailable] | 25 min [partial] | 2 min [partial] |  |

Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
- api_request_seconds: missing_pairs,unreadable_or_uncertain_source
- tool_call_seconds: unreadable_or_uncertain_source
- background_job_seconds: schema_has_no_confirmed_lifecycle
- observed_union_seconds: missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
- unattributed_seconds: wall_minus_observed_union;missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
Chat interview wait: 20 min (8 turn(s))

## Agent Role Telemetry

No agent role telemetry recorded yet.

## Thân PR
KHÔNG ÁP DỤNG (phi lập trình — kiểm toán nghiên cứu chỉ đọc)
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-13-1952-audit-spec-plan.manifest.json -->
<!-- manifest_digest: 3bacddcd9528decb15ad14702e5f6dd14338af8f87daa1987d16a6e6ca26b29f -->
<!-- tdq-archify-binding:end -->