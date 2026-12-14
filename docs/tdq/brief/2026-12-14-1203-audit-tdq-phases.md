# BRIEF — Kiểm toán Toàn Pha TDQ Workflow v2.7.0 (Chất lượng · Hiệu năng · Chuẩn SOTA)

Ngày: 2026-12-14 · Mã yêu cầu: `2026-12-14-1203-audit-tdq-phases` · Lane: `full` · Work kind: `investigate` · Domain: `deep-research` (+ `cto`, `code-build`, `security`) · Persona: Principal Systems & AI Workflow Researcher · Chế độ: Swarm (`gemini-4-hydrogen-xhigh` cho các worker chính)
Soul: chất lượng > runtime > context cost · luật gốc: `skills/tdq-deep/references/soul.md`

## Nguyên văn
- Lượt yêu cầu 1: `"okay bây giờ mở request swarm scan lại từng phase của tdq workflow và chỉ ra cho tôi những tất cả issue mà bạn tìm ra được ảnh hưởng tới chất lượng và performance khi dùng tdq-workflow làm việc, và hãy resreach có những chuẩn gì có thể áp dụng cho từng phase và toàn bộ workflow để cải thiện và trình nó trong report cho tôi"`
- Lượt trả lời phỏng vấn Vòng 1: `"1a 2a 3 đúng 4 tự quét hết"`

## Hiểu & kiến thức
- **Hiện trạng hệ thống (`v2.7.0`, `dev@fef3b905`):** Sau đợt nâng cấp TDQ SDD 2.0 (`v2.7.0`), kho mã hiện gồm `11` luật (`plugins/tdq-workflow-agy/rules/`), `20` tài liệu kỹ năng/tham chiếu (`skills/`), `4` subagents (`agents/`), `32` tệp nguồn Rust (`hooks/rust/tdq-dispatch/src/`), `76` kịch bản Python (`scripts/`), `3` đặc tả sống (`docs/tdq/specs/`), `235` bản ghi thời gian lịch sử (`docs/tdq/timing.jsonl`) và bản cài user-level (`~/.gemini/config/plugins/tdq-workflow-agy/`).
- **Tín hiệu sơ bộ khi mở yêu cầu (`analyze:recon`):**
  1. `tdq domains route` rơi về `code-build` khi prompt tiếng Việt gõ lệch chính tả (`resreach`) hoặc dùng từ khóa `"scan lại từng phase ... issue ... performance"`.
  2. Tồn tại các file monolith Rust rất lớn (`pre_tool_use.rs` `7,898L`, `team_cmd.rs` `5,259L`, `state_cmd.rs` `5,023L`, `doc_lint_cmd.rs` `4,764L`), tiêu đề `skills/tdq-deep/SKILL.md` vẫn ghi `(v2.6.1)`.
  3. Trong đợt vận hành `v2.7.0` thực tế đã bộc lộ ma sát liên pha: `Stop` hook chặn `swarm_wait` trong pha `qc` khi `- [ ] Q1..Qn` còn mở; khóa `nhanh_goc` từ chối `set nhanh_goc=null` ngay cả sau khi đã về `phase=idle`; `tdq_test_receipt.py:66` báo `ValueError` khi `sys.executable` là symlink `uv`; `tdq test tron-bo` dừng trên máy macOS thiếu `pytest` ngoài `uv`; và nhiều bản ghi `timing.jsonl` thiếu `wall_giay`/`md_to_code_ratio`.
- **Phân biệt với đợt kiểm toán trước (`2026-12-13-1952-audit-spec-plan`):** Đợt trước chỉ mổ xẻ riêng phần `Spec/Plan` trên nền `v2.6.1`. Đợt này quét **toàn bộ 7 pha vòng đời trên `v2.7.0`** (`Phase 0: L0/Init/Routing/Memory -> Phase 1: Analyze/Interview -> Phase 2: Spec/Archify -> Phase 3: Plan/Scaffold/Mode/Ledger -> Phase 4: Implement/Hooks/Team/Swarm -> Phase 5: QC/Test/Meta-Gate/Verify -> Phase 6: Report/Spec-Sync/Finish/Idle`) cộng **3 trục xuyên pha** (Hook/CLI Rust↔Python & Runtime Performance, Prompt/Context/Skill Token Budget, và Trải nghiệm cài đặt/dùng trên dự án bên ngoài) kèm nghiên cứu chuẩn quốc tế & SOTA 2025–2026.

### Năng lực dùng được (`B0`)
| Công cụ / Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do |
|---|---|---|---|
| `swarm` (`gemini-4-hydrogen-xhigh`) | host | DÙNG | Chạy các shard kiểm toán đọc-chỉ song song theo từng cụm pha, benchmark và nghiên cứu chuẩn SOTA |
| `tdq-workflow-agy_tavily-primary` + `search_web` | MCP / host | DÙNG | Nghiên cứu chuẩn SOTA 2025–2026 có `>= 2` nguồn Tier-1/2 độc lập cho từng pha và toàn workflow |
| `tdq-workflow-agy_lsp` (`find_references`, `get_diagnostics`) | MCP | DÙNG | Xác minh ký hiệu thật, đường gọi nóng và kiểm chứng chéo trong mã nguồn Rust/Python |
| `tdq-qc-tester` + `tdq-reviewer` | agents | DÙNG | Kiểm định độc lập `QC-RES` + `QC-I1..I4` và Red-Team phản biện bằng chứng trước khi chốt báo cáo |
| `run-workflow`, `chrome-devtools`, `debug-optimize-lcp`, `automation` | builtin/plugin | KHÔNG | Khác lĩnh vực (không chạy trình duyệt web UI hay thay thế Swarm đã được người dùng chỉ định) |

### Phạm vi đã chốt (`B3`)
- **Bucket 1 — Core Ask (Bắt buộc):**
  1. Quét toàn bộ **7 pha vòng đời `v2.7.0`** (`Phase 0` → `Phase 6`) — liệt kê **đầy đủ mọi issue** ảnh hưởng tới **Chất lượng** và **Hiệu năng** kèm `file:line`, mức nghiêm trọng (`CRITICAL/HIGH/MEDIUM/LOW`), bằng chứng tái hiện/số đo thật.
  2. Quét **3 trục xuyên pha**: (a) Kiến trúc & Hiệu năng Runtime Rust/Python (`PreToolUse`, `SessionStart`, `Stop`, CLI startup, `DELEGATE_EXIT=20` passthrough, `tdq_test` runner, lock contention, monolith maintainability); (b) Ngân sách Ngữ cảnh, Token Overhead & Prompt Quality (tổng tải `SessionStart` + rules + skills + references + `AGENTS.md` + `docs/tdq/` trên mỗi pha); (c) Trải nghiệm thực tế trên **dự án bên ngoài** (onboarding, cài plugin, chạy trên dự án web/backend/đa hệ điều hành ngoài repo TDQ).
  3. **Thực nghiệm đo đạc & Khai phá dữ liệu lịch sử (`2A`):** Chạy bộ benchmark cô lập trong `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/` đo độ trễ từng hook/CLI (`n >= 20`, min/med/p95/max), tổng chi phí token tải theo từng pha, và khai phá toàn bộ `235` bản ghi `docs/tdq/timing.jsonl` + kho `docs/tdq/qc/` để rút số liệu thực nghiệm (tỷ lệ lỗi QC vòng 1, phân bố thời gian theo pha, các lệnh gây nghẽn).
  4. **Nghiên cứu chuẩn áp dụng cho từng pha & toàn workflow:** Đối chiếu chuẩn quốc tế & SOTA 2025–2026 (`>= 2` nguồn độc lập Tier-1/2 mỗi claim ngoài, ghi `sources.jsonl` + bảng phản biện mâu thuẫn + nhãn `[Verified/Inferred/Disputed]`): ISO/IEC 25010 / 29148 / 42001, OpenTelemetry GenAI Semantic Conventions, NIST AI RMF / SSDF / OWASP Agentic AI, DORA / SPACE metrics, SWE-bench / Anthropic Effective Harnesses & Context Engineering, OpenSpec / Kiro / MCP — ánh xạ thành **Bản đồ Chuẩn theo 7 Pha + Toàn Workflow** và **Lộ trình cải tiến `P0 / P1 / P2`** chấm `[Impact | Effort | Risk]`.
- **Bucket 2 — MVP+ Recommended (Đã chốt theo `1A + 2A + 3 đúng`):** Kiểm thử giả lập 1 kịch bản dự án ngoài cô lập trong `/tmp` (không đụng repo) bằng plugin `v2.7.0` đã cài để ghi nhận bằng chứng thật về ma sát external-project onboarding/hooks/tests, cùng Interactive Archify HTML Report (`--evidence-kind working-tree`) kiểm chứng HTTP `200` trên Tailscale Serve.
- **Bucket 3 — Ngoài phạm vi (`Mặt LOẠI`):**
  - Thuần kiểm toán & nghiên cứu chỉ đọc (`Work kind: investigate`) — **không sửa mã nguồn sản phẩm** (`hooks/`, `scripts/`, `plugins/`, `skills/`, `agents/`, `tests/`), `git diff` sạch 100% ngoài `docs/tdq/`.
  - Không tự động mở đợt triển khai sửa lỗi cho tới khi người dùng đọc báo cáo và chọn hạng mục cụ thể.

## Hỏi đáp
- **Swarm opt-in (từ lượt yêu cầu gốc):** User chỉ định rõ `"mở request swarm"` → kích hoạt chế độ **Swarm** (`implement_mode = "subagent"`, tất cả worker nghiên cứu/kiểm toán/QC chính chạy `gemini-4-hydrogen-xhigh`, cô lập chỉ đọc `workspace: "inherit"`).
- **Q1 (Phạm vi pha & trục quét — 7 pha + 3 trục xuyên pha vs chỉ 4 pha cuối):** User chốt **`1A`** → quét trọn 7 pha vòng đời `v2.7.0` cộng 3 trục xuyên pha (Runtime/Hooks, Context/Token Overhead, External-Project UX).
- **Q2 (Mức kiểm chứng hiệu năng — Mã nguồn + Benchmark thật + 235 lượt lịch sử + SOTA vs Kiểm toán tĩnh):** User chốt **`2A`** → chạy script benchmark đo thực nghiệm cô lập + khai phá 235 bản ghi `timing.jsonl` / `docs/tdq/qc/` + đối chiếu chuẩn SOTA 2025–2026.
- **Q3 (Giả định đầu ra chỉ đọc + góc nhìn nội bộ & dự án bên ngoài):** User chốt **`3 đúng`** → giữ thuần chỉ đọc (`0` sửa mã nguồn), xuất báo cáo + lộ trình `P0/P1/P2`, đánh giá cả góc nhìn tự chạy trên repo TDQ lẫn cài plugin chạy trên dự án ngoài.
- **Q4 (Kịch bản ưu tiên từ trải nghiệm thực tế):** User chốt **`4 tự quét hết`** → đội Swarm tự động quét toàn diện không thiên lệch mọi pha dựa trên bằng chứng mã nguồn, đo đạc thực nghiệm và dữ liệu lịch sử.

### Giả định & Bẫy
- **Bẫy 1 — Lặp lại phát hiện cũ của `v2.6.1` đã được vá trong `v2.7.0`:** Phải kiểm chứng 100% vấn đề trên mã nguồn `v2.7.0` hiện tại (`HEAD dev@fef3b905`), ghi rõ điểm nào đã vá và điểm nào mới phát sinh hoặc còn sót.
- **Bẫy 2 — Khuyến nghị chuẩn "nặng lễ" làm tăng ma sát vận hành:** Mọi chuẩn quốc tế đề xuất (ISO, NIST, OWASP, OpenTelemetry, DORA) phải kèm quy tắc "tinh gọn hóa cho agentic IDE" (không tăng trần `AGENTS.md <= 2,500 B`, không làm chậm `PreToolUse` > `15 ms`, không tăng số hook event quá 3).
- **Bẫy 3 — Thiên lệch repo TDQ (self-hosting bias):** TDQ tự chạy trên chính kho TDQ có đầy đủ `docs/tdq/` & `tests/`; cần kiểm chứng riêng kịch bản dự án ngoài sạch (Greenfield / non-Python / không có `uv` hay `cargo`) để bắt các lỗi thực chiến mà unit test nội bộ bỏ sót.
- **Bẫy 4 — Số đo benchmark nhiễu do tải nền hoặc quên cô lập:** Mọi script đo hiệu năng đặt trong `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/`, chạy với `n >= 20` lượt (ghi `min/med/p95/max`), cô lập `/tmp` khi tạo repo thử nghiệm và dọn sạch sau khi đo.
- **Giả định `muc_qc`:** Do đây là kiểm toán nghiên cứu toàn hệ thống `L3` đa miền (`deep-research` + `cto` + `code-build` + `security`) làm đầu vào cho lộ trình kiến trúc kế tiếp, tự động chốt **`muc_qc = ultra`** (`QC-RES` + `QC-I1..I4` có kiểm định độc lập và Red-Team; bạn có thể điều chỉnh khi duyệt Spec).

### Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ | Nghiên cứu chuẩn quốc tế & SOTA 2025–2026 cho từng pha và toàn workflow (`>= 2` nguồn độc lập Tier-1/2 mỗi claim) |
| Interview | CÓ | Đã hoàn tất Vòng 1 bằng bảng Markdown thuần (`1a 2a 3 đúng 4 tự quét hết`) |
| PRE-SPEC-UX-AUDIT | CÓ | Bắt buộc mức `L3`/`ultra` — phản biện phạm vi kiểm toán, chỉ số đo và tiêu chí falsifiable trước khi chốt Spec |
| QC độc lập (`ultra`) | CÓ | Kiểm định độc lập `QC-RES` + `QC-I1..I4` + Red-Team đối chiếu mọi `file:line`, benchmark và nguồn trích dẫn trước khi trình báo cáo |
