# BRIEF — Deep Research Kiểm toán Quy trình Spec & Plan hướng tới Chuẩn Spec-Driven Development (SDD)

Ngày: 2026-12-13 · Slug: `2026-12-13-1952-audit-spec-plan` · Lane: `full` · Work kind: `investigate` · Domain: `deep-research` · Persona: `Principal Research & Root-Cause Lead` · QC: `ultra`
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Nguyên văn

1. Yêu cầu gốc: *"Okay, vậy bây giờ hãy mở một deep research swarm để có thể phân tích cái phần spec plan hiện tại, xem có còn những hạn chế gì không và có cách nào đưa nó thành một cái hệ thống spaced repetition ổn hơn. Hãy research và tham khảo các chuẩn phù hợp và đề xuất lại cho tôi."*
2. Làm rõ Vòng 1 (Plain-Chat Interview 2.0 — Widget + Visual Markdown có Đề xuất có căn cứ): *"1A 2A 3A"*

## Hiểu & kiến thức

### Năng lực dùng được

| Skill / Công cụ | Nguồn | Phán quyết | Lý do / Dùng ở đâu |
|---|---|---|---|
| `tdq-deep` | `plugin:tdq-workflow-agy` | NỀN | Khung điều phối pha `analyze` và chuẩn Swarm (`swarm-orchestration.md`) |
| `tdq-qc-report` | `plugin:tdq-workflow-agy` | NỀN | Kiểm định `QC-RES` và xuất báo cáo 2 vùng + Archify HTML |
| `swarm_pane` | `builtin` | DÙNG | Quản trị Swarm Overview (`plan.json`) cho đợt Deep Research Swarm 4 worker |
| `generative_ui` | `builtin` | DÙNG | Thẻ phỏng vấn tương tác Vòng 1 `<agent-embed>` chuẩn v2.6.1 |
| `tdq-workflow-agy_tavily-primary` / `search_web` | MCP / builtin | DÙNG | Nghiên cứu nguồn sơ cấp SOTA 2025–2026 về Spec-Driven Development (SDD) |
| Các skill khác (`tdq-setup`, `chrome-devtools`, `run-workflow`, ...) | `plugin/builtin` | KHÔNG | khác lĩnh vực |

### Phạm vi đã chốt

- **Đích đến (`1A`):** Đưa quy trình `Spec` & `Plan` hiện tại của TDQ (`v2.6.1`) lên hệ thống **Spec-Driven Development (SDD)** chuẩn mực (xác nhận *"spaced repetition"* là nhập nhầm từ *"Spec-Driven"*).
- **Trọng tâm kiểm toán (`2A`):** Toàn diện cả 3 chiều trên toàn bộ kho dữ liệu thật (**221 Spec** + **298 Plan** + `timing.jsonl` + Rust/Python enforcement engine + Prompt/Templates):
  1. **Chất lượng & Độ chặt kỹ thuật** (hợp đồng, EARS, kiểm chứng, tính thực thi).
  2. **Độ gọn & Tốc độ đọc duyệt** (trùng lặp `Brief ↔ Spec ↔ Plan`, chi phí thời gian pha `spec`/`plan`, Review Fatigue).
  3. **Độ khớp thực thi (`Spec ↔ Plan ↔ Code ↔ QC`)** (phát hiện drift, nguyên nhân vòng QC FAIL, khoảng trống máy thực thi).
- **Đầu ra (`3A`):** Báo cáo nghiên cứu kiểm toán đa nguồn (`docs/tdq/research/2026-12-13-1952-audit-spec-plan.md`), Báo cáo tổng hợp 2 vùng + Archify HTML (`docs/tdq/reports/2026-12-13-1952-audit-spec-plan.{md,html}` kèm Tailscale HTTPS), và lộ trình nâng cấp phân tầng `P0 / P1 / P2` hoàn toàn **Read-Only** (không chỉnh sửa mã nguồn sản phẩm khi chưa chốt triển khai).
- **Đội hình Swarm:** Coordinator (nhánh chính) + 4 worker độc lập chạy `gemini-4-hydrogen-xhigh` (`workspace: "inherit"`, đọc thuần 100%).

### Giả định & Bẫy

1. **Rủi ro nhầm chuẩn lý thuyết với thực tế TDQ:** Phải đối chiếu mọi tiêu chuẩn SOTA (`IEEE 29148`, `EARS`, `Spec Kit`, `AWS Kiro`, `OpenSpec`, `Martin Fowler SDD`) trực tiếp với thực tế codebase TDQ `v2.6.1` (đã có `R14–R21`, `§1c`, Archify, Rust hooks) để không đề xuất trùng thứ đã làm hoặc làm nặng quy trình hơn.
2. **Rủi ro thiên lệch mẫu khi khảo sát 221 Spec & 298 Plan:** Phải phân tách dữ liệu lịch sử theo giai đoạn (`pre-v2` vs `v2.0..v2.4` vs `v2.5..v2.6.1`) để thấy chính xác điểm nào đã cải thiện và điểm nào vẫn là hạn chế hiện hữu của `v2.6.1`.
3. **Rủi ro vi phạm ranh giới Read-Only của `work_kind=investigate`:** Tất cả 4 worker Swarm dùng `workspace: "inherit"` và bị cấm sửa bất kỳ tệp mã nguồn, skill, rule hay test nào; mọi sản phẩm phân tích chỉ nằm trong `docs/tdq/{research,artifacts,reports}/`.

## Hỏi đáp

1. **Q1 [Làm rõ đích đến] Cụm *"hệ thống spaced repetition"* là `1A` Spec-Driven (SDD) chuẩn mực (Đề xuất), `1B` Spaced Repetition thật (`SM-2/FSRS`), hay `1C` kết hợp cả hai?**
   - **A (User):** `1A` — Xác nhận đích đến là nâng cấp lên hệ thống **Spec-Driven (SDD)** chuẩn mực (khớp đề xuất).
2. **Q2 [Phản biện giả định] Tập trung mổ xẻ chiều nào trên 221 Spec & 298 Plan (`2A` toàn diện 3 chiều Chất lượng · Độ gọn · Độ khớp [Đề xuất] vs `2B` chỉ cắt rườm rà vs `2C` chỉ siết độ chặt Zero Drift)?**
   - **A (User):** `2A` — Kiểm toán toàn diện cả 3 chiều dựa trên bằng chứng thực tế toàn repo.
3. **Q3 [Phạm vi bàn giao] Đầu ra đợt Deep Research Swarm (`3A` báo cáo kiểm toán + lộ trình `P0/P1/P2` + Archify HTML Read-Only [Đề xuất] vs `3B` kèm sẵn 1 cặp bản mẫu Spec/Plan thử nghiệm)?**
   - **A (User):** `3A` — Chỉ xuất báo cáo kiểm toán đa nguồn + lộ trình phân tầng `P0/P1/P2` + Archify HTML để duyệt trước khi tách request triển khai.
