# BRIEF — Kiểm toán Sâu & Tự Nâng cấp Kiến trúc Đa Miền TDQ-JARVIS (`TDQ-Workflow v2.5`)

Ngày: 2026-12-11 · Slug: `2026-12-11-0022-tdq-jarvis-multidomain-v25` · Lane: `full` · Work kind: `investigate`
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Nguyên văn
> "okay ổn đấy note vào proejct và commit và mở request deep swarm recheck và seft improve thêm cái này xem có phát hiện thêm lỗ hổng hoặc thêm hướng nâng cấp không và tổng hợp lại thành một đề xuất full hoàn chỉnh"
(Bối cảnh liên tiếp: kế thừa báo cáo `2026-12-10-2348-proactive-product-consulting-v25` và bản thiết kế khởi điểm `docs/tdq/research/2026-12-11-0020-tdq-jarvis-multidomain-initial-proposal.md` đã commit tại `dev@b8c6e042`; mục tiêu biến TDQ-Workflow thành hệ điều phối nhận thức đa năng kiểu J.A.R.V.I.S. — xuất sắc cả Lập trình/Tư vấn Sản phẩm lẫn Thiết kế, Tra cứu sâu, Phân tích Số liệu/Data, Bảo mật, AI/ML, Tài chính định lượng, Phần cứng/IoT, gán vai trò Chuyên gia động và Trí nhớ liên phiên `0 B` Always-On.)

- **Mục tiêu:** Huy động đội hình 5 worker Swarm (`gemini-4-hydrogen-xhigh`) đọc trực tiếp mã nguồn Rust/Python/Tests/Skills, rà soát chéo toàn bộ giả định trong bản đề xuất khởi điểm, vạch trần mọi lỗ hổng kỹ thuật/xung đột hook/vỡ tương thích ngược, tự nâng cấp (self-improve) kiến trúc với 12 gói chuyên gia chuẩn + `custom-persona` + `JARVIS Working Memory` + `Dual-Surface Hologram UI`, stress-test qua 6 kịch bản đa miền `S1`–`S6` và tổng hợp thành bản thiết kế tổng thể `TDQ-JARVIS v2.5` hoàn chỉnh kèm báo cáo Archify HTML.
- **Ràng buộc:** Chế độ `investigate` (`0` chỉnh sửa mã nguồn ngoài `docs/tdq/`; kiểm chứng bằng đọc trực tiếp `file:line`, chạy công cụ đo đạc/test read-only). Điều phối qua Antigravity Swarm (`coordinator` trên `gemini-4-carbon-high`, 5 worker `j1`..`j5` trên `gemini-4-hydrogen-xhigh`, `workspace: "inherit"`).

## Hiểu & kiến thức
- Touch table vùng mã nguồn kiểm toán:

| Vùng file chạm | Phát hiện qua lớp nào (Grep/LSP/Graphify) | Tác động & quan hệ |
|---|---|---|
| `scripts/tdq_domains.py`, `scripts/defaults/domains/*.json`, `hooks/rust/tdq-dispatch/src/cli/scanners.rs`, `tests/*domain*` | `Read` + `Grep` | Domain Engine O(1), schema v2 cho 12 gói chuyên gia + `custom-persona`, khóa `persona_latch`, tương thích ngược `research-rca` |
| `hooks/rust/tdq-dispatch/src/events/{pre_tool_use,session_start,stop}.rs`, `hooks/rust/tdq-dispatch/src/protocol.rs` | `Read` + `Grep` | Guard `edit_guard_v2`, `escalate_on_code_edit`, quyền ghi/chạy script phân tích data & HTML Hologram trong `artifacts/` vs `<appData>/brain/`, tiêm `Two-Hat` + Persona |
| `hooks/rust/tdq-dispatch/src/cli/{state_cmd,doc_lint_cmd,plan_cmd,config_cmd}.rs`, `scripts/{tdq_state,doc_lint,tdq_config}.py` | `Read` + `Grep` | Cô lập `R20-6` cho phần mềm vs Cổng QC thích ứng (`QC-DATA`, `QC-RES`, `QC-DES`, `QC-SEC`, `QC-ARCH`, `QC-QUANT`, `QC-AIML`, `QC-IOT`) & kiểm tra `R14/R16/R18` trên tài liệu phi lập trình |
| `scripts/{tdq_archify,archify_portal,archify_registry}.py`, `skills/{tdq-deep,tdq-spec,tdq-plan,tdq-qc-report}/**` | `Read` + `Grep` | Tích hợp `Dual-Surface Hologram` (`Archify` + `generative_ui` + `Tailscale Serve` standalone theme fallback) |
| `plugins/tdq-workflow-agy/rules/{AGENTS,domain-deep-workflow}.md`, `scripts/{token_budget,skill_tokens,i18n_check}.py`, `tools/{build_agy_plugin.py,patches/*.py}` | `Read` + `Grep` | Kiến trúc `JARVIS Working Memory` (`0 B` Always-On), trần cứng `AGENTS.md <= 2,500 B`, `R13 <= 3,500` tok, chống ghi đè bởi `tools/patches/*` |

- Thiết kế đã chốt để đưa vào phản biện & tự nâng cấp:
  1. Nâng danh mục nhúng tĩnh trong Rust `EMBEDDED_DOMAIN_PACKS` lên **12 gói chuẩn `schema_version: 2`** (`code-build`, `data-analytics`, `deep-research`, `designer`, `security`, `cto`, `devops`, `pm-ba-content`, `ops-checklist`, `ai-ml`, `finance-quant`, `hardware-iot`) + **Bộ tổng hợp Chuyên gia Động (`custom-persona`)** + xử lý tương thích ngược cho `research-rca`.
  2. Bổ sung tầng **`JARVIS Working Memory`** nạp lười (`0 B` Always-On), có cơ chế lọc bí mật (secret redaction), TTL/compaction và tự thu hoạch quyết định ở `tdq finish`.
  3. Giải bài toán xung đột giữa `generative_ui` (iframe CSS variables + `<appData>/brain/`), `Tailscale Serve` (HTML độc lập ngoài host Antigravity) và hook `edit_guard_v2` / `escalate_on_code_edit`.

### Năng lực dùng được
| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `swarm_pane` | `builtin` | DÙNG | Đồng bộ cấu trúc mục tiêu & luồng công việc cho Swarm UI Overview (nếu hook cho phép ghi `.system_generated/swarm/plan.json`) |
| `generative_ui` | `builtin` | DÙNG | Đối tượng kiểm toán kiến trúc tích hợp Hologram UI (`<agent-embed>`, gstatic Tailwind, CSS tokens vs Tailscale standalone HTML) |
| `tdq-deep` | `plugin:tdq-workflow-agy` | NỀN | Điều phối vòng đời `investigate` Deep Path & `swarm-orchestration.md` |
| `tdq-qc-report` | `plugin:tdq-workflow-agy` | NỀN | Thực thi QC mức `ultra` (`QC-I1..I4`), xuất Archify Drill-Down HTML & trình bày chuẩn 2 vùng |
| `tdq-spec`, `tdq-plan`, `tdq-setup` | `plugin:tdq-workflow-agy` | NỀN | Đối tượng rà soát tương thích cổng duyệt, template & cài đặt đa máy |
| Đã xét `20` skill khác (`chrome-devtools`, `a11y-debugging`, `cookie-debugging`, `debug-optimize-lcp`, `memory-leak-debugging`, `troubleshooting`, `automation`, `conversations`, `plugin`, `migrate-*`, `mcp-app-development`, `google-antigravity-sdk`, `agy-customizations`, `antigravity-guide`, `run-workflow`, `swarm_monitor`, `ui-plugin-navigation`) | `builtin` / `plugin` | KHÔNG | `khác lĩnh vực` |

### Phạm vi đã chốt
- **Mặt CHỌN:** Toàn diện 5 trụ cột + mở rộng 12 gói chuyên gia nhúng Rust (`9` cốt lõi + `ai-ml`, `finance-quant`, `hardware-iot`) + `custom-persona` + tầng `JARVIS Working Memory` (`0 B` Always-On) + `Dual-Surface Hologram UI` + kiểm toán lỗ hổng Rust Hooks/QC Gates + Stress-test 6 kịch bản `S1`–`S6`.
- **Mặt LOẠI:** Không chỉnh sửa mã nguồn sản xuất (`hooks/`, `scripts/`, `skills/`, `agents/`, `plugins/`, `tools/`) trong request `investigate` này; mọi tạo tác nằm gọn dưới `docs/tdq/`.
- **Bối cảnh:** Repo `TDQ-Workflow-Antigravity` v2.4.2 (`dev@b8c6e042`, macOS arm64 + đồng bộ Linux x86_64/Windows), `AGENTS.md <= 2,500 B`, `R13 <= 3,500` tokens, chạy đa miền cả `L0` (`0 ms`) lẫn `L1–L3` Swarm.
- **Mức đầu tư suy ra:** `đầy đủ` — vì thay đổi chạm toàn bộ lõi định tuyến nhận thức, cổng cứng Rust `pre_tool_use`/`doc_lint`, 12 miền chuyên môn và trí nhớ liên phiên (`muc_qc=ultra`).

### Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research codebase (Swarm 5 workers `gemini-4-hydrogen-xhigh`) | CÓ | Rà soát thực chứng từng `file:line` trên Rust/Python/Tests/Patches |
| Research web | CÓ | Đối chiếu chuẩn kiến trúc Agentic Working Memory, Data/Quant Sandbox Verification & Cognitive Persona Guardrails |
| Interview | CÓ | Đã hoàn tất 1 vòng gộp chốt 4 quyết định cốt lõi (`A1`–`A4`) |
| QC độc lập (`muc_qc=ultra`) | CÓ | `j5-redteam-architect` phản biện chéo + Coordinator chạy kiểm chứng độc lập trên mã nguồn & bộ cổng `tdq lint` / `archify` / `meta_gate` |

## Hỏi đáp
- **Round 1 (`2026-12-11T00:25+07:00`, `ask_question`):**
  - Trụ cột kiểm toán (`Q1`): Chọn toàn bộ 4 mục — `Toàn diện cả 5 trụ cột` + `Kiến trúc Gán vai trò Chuyên gia Động` + `Năng lực Thực thi Đa Miền phi lập trình` + `Rà soát lỗ hổng Cổng cứng Rust & Hook`.
  - Quy mô Gói Chuyên gia nhúng Rust (`Q2`): `"1+2"` — Kết hợp 9 gói cốt lõi (`code-build`, `data-analytics`, `deep-research`, `designer`, `security`, `cto`, `devops`, `pm-ba-content`, `ops-checklist`) **cộng thêm** 3 gói chuyên sâu (`ai-ml`, `finance-quant`, `hardware-iot`) thành **12 gói chuẩn nhúng trong Rust**, kèm **`custom-persona`** tổng hợp động cho mọi lĩnh vực khác.
  - Trí nhớ Liên phiên (`Q3`): `(Recommended) Có — thiết kế thêm tầng "JARVIS Working Memory" gọn nhẹ (nhớ bối cảnh dự án, gu làm việc & quyết định liên phiên qua nạp lười, tốn 0 byte Always-On)`.
  - Mức QC (`Q4`): `(Recommended) ultra — Đội hình worker Gemini 4 Hydrogen (XHigh) kiểm toán mã nguồn thật + Red-Team bắt lỗ hổng chéo + Stress-test 6 kịch bản đa miền`.
  - Swarm opt-in: Người dùng chỉ định trực tiếp trong yêu cầu (`"mở request deep swarm recheck và seft improve..."`).
