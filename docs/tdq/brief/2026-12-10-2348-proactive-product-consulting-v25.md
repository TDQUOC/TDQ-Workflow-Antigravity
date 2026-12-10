# BRIEF — Kiểm toán & Cải tiến Kiến trúc Tư vấn Sản phẩm Chủ động (TDQ-Workflow v2.5)

Ngày: 2026-12-10 · Slug: `2026-12-10-2348-proactive-product-consulting-v25` · Lane: `full` · Work kind: `investigate`
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Nguyên văn
> "nghe ổn đấy nhưng hãy mở request swarm deep lane để phân tích sâu hơn và improve ý tưởng của bạn đi"
(Bối cảnh liên tiếp: khách hàng đóng vai bên thuê tư vấn/outsourcing nêu ý tưởng chính, muốn TDQ-Workflow chủ động hỏi, research, phát hiện lỗ hổng sản phẩm như thiếu màn quản lý/xóa session, hoàn thiện MVP E2E ổn định; chỉ dùng `TDQ:GON` / Build Less Than Asked khi lập trình để tránh over-engineer code.)

- **Mục tiêu:** Dùng 5 worker Swarm đọc mã nguồn thật, đo đạc ngân sách byte/token và telemetry, phản biện Red-Team đề xuất v2.5 ban đầu, chạy stress-test qua 4 kịch bản khách hàng thực tế (Media CRUDL, SaaS/Billing, Robotics/Streaming Non-CRUD, Fast-Path L0), và chốt bản thiết kế kiến trúc `TDQ-Workflow v2.5` hoàn chỉnh kèm lộ trình P0–P2.
- **Ràng buộc:** Chế độ `investigate` (chỉ đọc mã nguồn, đo đạc, thử kịch bản trên lý thuyết & test lệnh read-only; 0 sửa file code ngoài `docs/tdq/`). Điều phối qua Antigravity Swarm (5 worker `gemini-4-hydrogen-xhigh`, `workspace: "inherit"`).

## Hiểu & kiến thức
- Giả thuyết ban đầu cần kiểm chứng & phản biện:
  1. `SessionStart` (`hooks/rust/tdq-dispatch`) có thể đang tiêm `TDQ:GON` ("Build Less Than Asked") vô điều kiện vào ngữ cảnh ngay từ lúc mở phiên, làm lệch tư duy ở `analyze`/`spec` và chat tự do.
  2. Mô hình CRUDL thô trong đề xuất ban đầu có thể gãy với các domain Non-CRUD (streaming, robotics/hardware như `Tron2_Control`, CLI/SDK, AI pipeline).
  3. Ngưỡng trần `AGENTS.md <= 2,500 B` (`R13`), `references/*.md < 24,000 B` (`build_agy_plugin.py`), và `tools/patches/*` (6 bề mặt LF) đòi hỏi thiết kế lại cấu trúc rule/template nếu không muốn vỡ build hoặc kéo chậm lại thời gian pre-code (~30 phút đã đo ở request `2026-12-08-1137`).
  4. Rule `R20` và đối chiếu Spec `§1c` ↔ Plan cần chống đối phó ("KHÔNG ÁP DỤNG" bừa) và hỗ trợ song ngữ `vi|en` mà không làm gãy spec cũ.

- Touch table phạm vi khảo sát:
| Vùng file khảo sát | Phát hiện qua lớp nào | Trọng tâm phân tích |
|---|---|---|
| `skills/tdq-deep/references/{soul,interview,analyze-research,build-quality}.md`, `skills/tdq-deep/SKILL.md` | `Read` + `LSP` | Hai mũ Tư vấn vs Thực thi, Discovery `L0–L3`, `B3` |
| `skills/tdq-spec/{SKILL.md,references/{spec-template,archify-ba}.md}`, `skills/tdq-plan/{SKILL.md,references/plan-template.md}`, `skills/tdq-qc-report/references/{qc,presentation-standards}.md` | `Read` | `§1c`, Archify Pitch preview, Walking Skeleton, QC E2E Journey |
| `plugins/tdq-workflow-agy/rules/{AGENTS,domain-deep-workflow}.md`, `agents/{tdq-reviewer,tdq-explorer}.md`, `tdq-config.json` | `Read` + `Grep` | Đóng lỗ hổng chat tự do & Express, Pre-Spec Client Skeptic |
| `hooks/rust/tdq-dispatch/src/{events/session_start.rs,events/pre_tool_use.rs,cli/{doc_lint_cmd,plan_cmd,state_cmd,config_cmd}.rs}`, `scripts/{doc_lint,tdq_plan_scaffold,tdq_state,token_budget,skill_tokens,i18n_check}.py` | `LSP` + `Grep` | Phase-aware injection, R13/byte caps, R20, `--check-all` |
| `tools/build_agy_plugin.py`, `tools/patches/*.py`, `docs/tdq/timing.jsonl` | `Read` + `Grep` | Rủi ro ghi đè patch 6 bề mặt, baseline độ trễ ASP & token |

### Năng lực dùng được
| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `swarm_pane` | `builtin` | DÙNG | Ghi `.system_generated/swarm/plan.json` đồng bộ Overview cho Swarm UI |
| `tdq-deep` | `plugin:tdq-workflow-agy` | NỀN | Điều phối `investigate` Deep Path & `swarm-orchestration.md` |
| `tdq-qc-report` | `plugin:tdq-workflow-agy` | NỀN | Thực thi QC `ultra` (`QC-I1..I4`), Archify drilldown & trình bày chat |
| `tdq-spec`, `tdq-plan`, `tdq-setup` | `plugin:tdq-workflow-agy` | NỀN | Đối tượng rà soát kiến trúc (không tạo spec/plan build trong pha investigate) |
| Đã xét `24` skill khác | `builtin` / `plugin` | KHÔNG | `khác lĩnh vực` (`chrome-devtools` UI/LCP/a11y/cookie/memory, `plugin`, `automation`, `conversations`, `google-antigravity-sdk`, v.v. không phục vụ kiểm toán kiến trúc nội bộ TDQ-Workflow) |

### Phạm vi đã chốt
- **Mặt CHỌN:** Toàn diện 4 trụ: (1) Phương pháp Discovery chuẩn Agency cho CRUD & Non-CRUD; (2) Ngân sách token R13, `tools/patches/*` & độ trễ ASP; (3) Kiến trúc cổng cứng Rust (`SessionStart` two-hat, `R20`, Spec `§1c` ↔ Plan 1-1, QC E2E); (4) Giao tiếp Khách hàng – Agency trên mọi luồng (`tdq-deep`, `quick`, chat tự do, Archify BA preview, Pre-Spec Skeptic). Stress-test 4 kịch bản `S1`–`S4`.
- **Mặt LOẠI:** Không sửa mã nguồn `hooks/`, `scripts/`, `skills/`, `agents/`, `rules/` trong request này (giữ sạch `investigate`, mọi ghi nhận nằm dưới `docs/tdq/`).
- **Bối cảnh:** Repo `TDQ-Workflow-Antigravity` v2.4.2 (`dev@10017968`, macOS arm64); mức đầu tư `đầy đủ` (`muc_qc=ultra`).
- **Mức đầu tư suy ra:** `đầy đủ` — kiểm chứng chéo mã nguồn, đo thật ngân sách byte/token & telemetry, Red-Team stress-test 4 kịch bản thực tế.

### Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research codebase (Swarm 5 workers) | CÓ | Chia 4 mũi chuyên sâu + 1 Red-Team Critic phản biện chéo & tổng hợp |
| Research web | CÓ | Chuẩn Product Discovery cho Non-CRUD (streaming/robotics/CLI) & Client Consulting UX |
| Interview | CÓ | Đã chốt toàn diện 4 trụ, đầu ra v2.5 blueprint + Archify HTML, `muc_qc=ultra` |
| QC độc lập (`muc_qc=ultra`) | CÓ | Kiểm chứng chéo 100% trích dẫn `file:line`, số đo byte/token, `tdq lint` & Archify |

## Hỏi đáp
- **2026-12-10T23:54+07:00 (`ask_question` — Mở Swarm Deep Lane):**
  - Trọng tâm phân tích: `Toàn diện cả 4 trụ: (1) Phương pháp Discovery chuẩn Agency cho cả CRUD & Non-CRUD (streaming/robotics/CLI), (2) Đo đạc ngân sách token R13 & chống chậm trễ/rườm rà, (3) Kiến trúc cổng cứng Rust R20 + đối chiếu Spec-Plan-QC chống đối phó, (4) Trải nghiệm giao tiếp Khách hàng - Agency (cả trong tdq-deep, quick, lẫn chat tự do)`
  - Đầu ra mong muốn: `Báo cáo nghiên cứu & phản biện sâu + Bản thiết kế kiến trúc v2.5 hoàn chỉnh (kèm Archify HTML & lộ trình P0-P2 chi tiết để bạn duyệt trước khi bắt tay code)`
  - Mức QC (`muc_qc`): `ultra — Kiểm chứng chéo toàn bộ mã nguồn/token/số đo + Red-Team giả lập thử trên 4 bài toán khách hàng thực tế (Record Session, SaaS/Billing, Robotics/Streaming Non-CRUD, Fast-Path fix nhỏ)`
  - Swarm opt-in: User yêu cầu trực tiếp trong prompt (`"hãy mở request swarm deep lane..."`).
