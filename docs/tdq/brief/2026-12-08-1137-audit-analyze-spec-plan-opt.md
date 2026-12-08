# BRIEF — Đánh giá & Tối ưu chất lượng, tốc độ Phase Analyze, Spec và Plan

Ngày: 2026-12-08 · Slug: `2026-12-08-1137-audit-analyze-spec-plan-opt` · Lane: `full` · Work kind: `investigate`
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Nguyên văn
> "okay bây giờ mở reqeust swarm để check giúp tôi phase analysis và spec/plan của tdq-workflow đã tối ưu về chất lượng và tốc độ nhất chưa? có những cách nào để tối ưu thêm không?"

- **Mục tiêu:** Kiểm định toàn diện chất lượng đầu ra, độ trễ thời gian thực, chi phí context/token và ma sát vận hành của pha `analyze` (`quick_analyze` + Deep), `spec` và `plan` trong TDQ-Workflow v2.4.0; tổng hợp các điểm nghẽn có bằng chứng đo đạc và đề xuất lộ trình tối ưu cụ thể.
- **Ràng buộc:** Chế độ `investigate` (chỉ đọc mã nguồn, dữ liệu `timing.jsonl`, chạy bench/lint đo đạc; không chỉnh sửa mã nguồn repo). Điều phối qua Antigravity Swarm (5 worker `gemini-4-hydrogen-xhigh`, `workspace: "inherit"`).

## Hiểu & kiến thức
- Touch table: (đang tổng hợp từ 5 worker Swarm vào `docs/tdq/artifacts/2026-12-08-1137-audit-analyze-spec-plan-opt/`)
- Kiến trúc tham chiếu: `docs/kien-truc.md` (cảnh báo: phần đầu tài liệu vẫn còn mô tả cũ thời Claude Code/hooks Python trước bản AGY-Native v2.0/v2.4).

### Năng lực dùng được
| Skill | Nguồn | Quyết định | Lý do / Vai trò |
|---|---|---|---|
| `tdq-deep` | `plugin:tdq-workflow-agy` | `NỀN` | Điều phối luồng `investigate` + `swarm-orchestration.md` |
| `tdq-spec` | `plugin:tdq-workflow-agy` | `NỀN` | Đối tượng được rà soát & chuẩn Spec `investigate` |
| `tdq-plan` | `plugin:tdq-workflow-agy` | `NỀN` | Đối tượng được rà soát |
| `tdq-qc-report` | `plugin:tdq-workflow-agy` | `NỀN` | Đóng gói báo cáo QC + Archify cuối luồng |
| `swarm_pane` | `builtin` | `DÙNG` | Ghi `swarm/plan.json` hiển thị Overview cho Swarm UI |
| `debug-optimize-lcp` | `plugin:chrome-devtools-plugin` | `KHÔNG` | `khác lĩnh vực` (tối ưu web LCP/Core Web Vitals, không phải CLI/workflow audit) |

### Phạm vi đã chốt
- Mặt CHỌN: Rà soát cả Deep Path (`analyze`, `spec`, `plan`) và Express (`quick_analyze`); đo thực tế từ `docs/tdq/timing.jsonl` + benchmark CLI/hook + kiểm tra chéo mã nguồn Python/Rust/Skills; xuất báo cáo đánh giá + roadmap tối ưu (`investigate`, chưa sửa code).
- Mặt LOẠI: Không sửa mã nguồn `scripts/`, `hooks/`, `skills/` trong request này (chỉ `investigate`); không đánh giá sâu pha `implement` / `qc` / `report` trừ phần giao tiếp đầu vào từ `plan`.
- Bối cảnh: Repo `TDQ-Workflow-Antigravity` bản `v2.4.0` trên macOS arm64; kiểm định mức `full`.
- Mức đầu tư suy ra: `đầy đủ` — vì rà soát toàn bộ pipeline đầu vào của cả Deep Path và Express dựa trên số liệu thực chứng.

### Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research codebase (Swarm 5 workers) | CÓ | Đo `timing.jsonl`, bench CLI, rà soát `analyze`/`spec`/`plan` & kiểm chứng chéo |
| Research web | BỎ | Toàn bộ đối tượng kiểm định là kiến trúc nội bộ TDQ-Workflow trong repo |
| Interview | CÓ | Đã chốt phạm vi, đầu ra và `muc_qc=full` qua 1 vòng `ask_question` |

## Hỏi đáp
- **2026-12-08T11:38:21+07:00 (`ask_question`):**
  - Phạm vi: `Cả hai: Deep Path (analyze, spec, plan) và Express (quick_analyze)`
  - Mục tiêu đầu ra: `Báo cáo đánh giá + đề xuất roadmap tối ưu (chỉ investigate, chưa sửa code)`
  - Mức QC (`muc_qc`): `full — kiểm chứng chéo số liệu thực tế (timing.jsonl, CLI bench) và mã nguồn`
  - Swarm opt-in: User yêu cầu mở Swarm trực tiếp ngay trong prompt gốc (`"mở reqeust swarm..."`).
