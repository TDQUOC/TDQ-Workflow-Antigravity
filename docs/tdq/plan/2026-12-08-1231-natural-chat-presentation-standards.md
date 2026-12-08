# PLAN — Chuẩn Trình bày Tự nhiên Tự động & Mở rộng Theo Mục cho TDQ-Workflow

Ngày: 2026-12-08 · Spec: ../spec/2026-12-08-1231-natural-chat-presentation-standards.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: main — tdq bench mo-phong: main 14.3 phút vs team 15.3 phút (main nhanh hơn 1.1 phút trên 7 task / 5 đợt) (ĐỀ XUẤT, user chốt lúc duyệt)
Trạng thái plan: HOÀN THÀNH

> **Tóm tắt dễ hiểu:** Kế hoạch chia làm hai đợt rõ ràng để bổ sung bộ chuẩn trình bày tự nhiên và khối gợi ý mở rộng vào toàn bộ quy trình mà không đụng mã bộ kiểm lỗi. Đợt một tạo tài liệu chuẩn gốc rồi nối vào hai tệp luật nền, bốn kỹ năng và ba mẫu tài liệu. Đợt hai cập nhật khóa ngân sách, viết kiểm thử hợp đồng mới và đồng bộ Bản đồ Kiến trúc Tổng thể.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- P1 — Tạo chuẩn trình bày gốc và nối vào Luật, Skill, Template
- P2 — Khóa ngân sách token, Kiểm thử hợp đồng và Master Registry
- Cụm song song
- Luật file nóng
- P3 — Log & test bắt buộc
- Definition of Done

## Phân bổ Model & Effort
> User được quyền đổi `model` hoặc `effort` lúc duyệt plan (`flash` cho explorer, `inherit` cho implementer/QC).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement / qc / report` | `main` (hoặc `tdq-implementer` nếu user chọn `subagent`) | `inherit` | `high` | 6 task nhỏ tập trung tài liệu luật, khóa token, test hợp đồng và registry |

## Quy tắc thi hành (áp cho mọi task)
1. Thứ tự phase là thứ tự phụ thuộc — không đảo.
2. Checkbox: `[ ]` chưa làm · `[~]` đang làm · `[>]` giao subagent (`Workspace: branch`) · `[x]` xong (test đỏ trước → sửa/tạo tệp → test xanh → tick `[x]` ngay).
3. Chạy kiểm thử đích mỗi bước (`uv run --with pytest python3 -m pytest ...` + `i18n_check.py` + `token_budget.py --kiem`); không để sót `.pyc`.
4. QC FAIL → thêm `- [ ] **QCn.1**` (tối đa 3 vòng); tuân thủ `ANTI-1..ANTI-6`; không tự commit/push.
5. Do thay đổi rule/skill lõi, bắt buộc cập nhật Master Registry (`tdq archify sync-master`) và xác minh `tdq archify status --json` đạt `status=current`, `0` `coverage_gaps`, `0` `spine_errors` trước QC PASS.

## Thiết kế Trước vs Sau
| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Cách viết trong khung chat | Chỉ có một câu nhắc chung nên AI hay chép thẳng tên tệp, mã cờ và mã luật vào tin nhắn. | Tự động đi qua quy trình bốn bước từ kết luận lên đầu, dịch thuật ngữ sang tác động thực tế kèm sơ đồ. |
| Hỏi sâu theo nhu cầu | Không có danh mục gợi mở ở cuối nên người dùng phải tự nhắn yêu cầu giải thích lại dễ hiểu hơn. | Luôn đính kèm ba đến năm mục đánh số ở cuối; nhắn số mục để giải thích dễ hiểu trước, hỏi kỹ thuật mới mở chi tiết mã nguồn. |
| Kiểm soát đồng bộ | Chưa có bài kiểm thử hợp đồng riêng cho chuẩn trình bày chat và khối mở rộng. | Khóa chặt bằng bộ kiểm thử hợp đồng, khóa ngân sách token và đồng bộ Bản đồ Kiến trúc Tổng thể. |

*Đối chiếu sơ đồ kiến trúc:* Tham chiếu bản HTML xem trước và manifest hiện hành của bản đặc tả.

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Ngôn ngữ: Thân luật/skill/reference viết tiếng Anh (`i18n_check.py = 0`, chỉ gắn `<!-- i18n-allow -->` cho chuỗi mẫu tiếng Việt hiển thị user) · `encoding='utf-8'` (LF) · `AGENTS.md <= 2,500 B` · `always-on <= 5,000 B` · mọi `SKILL.md <= 100` dòng · mỗi `references/*.md <= 3,500` tokens · `0` drift giữa `skills/` và `plugins/tdq-workflow-agy/skills/`.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `TDQ-PRES-1..6` (`presentation-standards.md`) | `skills/tdq-qc-report/references/presentation-standards.md` (`T1.1`) | `T1.2` (`rules/`), `T1.3` (4 skills + 3 templates), `T2.1` (token lock), `T2.2` (contract tests), `T2.3` (registry) |
| `AGENTS.md` Invariant 6 & `domain-deep-workflow.md` §3 | `plugins/tdq-workflow-agy/rules/{AGENTS,domain-deep-workflow}.md` (`T1.2`) | `T2.2` (`test_presentation_standards.py`, `test_agy_v2_budget.py`), `T2.3` (`sys_rules_core.json`) |
| 5-context gate wiring (`quick`/`spec`/`plan`/`report`/`investigate`) | `skills/{tdq-deep,tdq-spec,tdq-plan,tdq-qc-report}/SKILL.md` + 3 templates (`T1.3`) | `T2.1` (`token-budget.json`), `T2.2` (contract tests), `T2.3` (`sys_skills_qc_setup.json`) |
| `token-budget.json` (12 ref files lock) | `docs/tdq/token-budget.json` (`T2.1`) | `T2.2` (`token_budget.py --kiem`), `sync_plugin_scripts.py --check` |

## P1 — Tạo chuẩn trình bày gốc và nối vào Luật, Skill, Template

- [x] **T1.1** (e10m) Tạo tài liệu chuẩn trình bày gốc `presentation-standards.md` và bản sao plugin — Test: `python3 -B -X utf8 scripts/i18n_check.py skills/tdq-qc-report/references/presentation-standards.md && diff -u skills/tdq-qc-report/references/presentation-standards.md plugins/tdq-workflow-agy/skills/tdq-qc-report/references/presentation-standards.md`
  - Req: `§2 #1`, `§3c`, `Q1`, `Q3` · Ngoài phạm vi: `GIỮ NGUYÊN` `skills/tdq-deep/references/soul.md` và mã nguồn `scripts/doc_lint.py`
  - Chạm: `skills/tdq-qc-report/references/presentation-standards.md`, `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/presentation-standards.md`
  - Cần: Không
  - Giao tiếp: Consumes: `docs/tdq/research/2026-12-08-1231-natural-chat-presentation-standards.md` | Produces: `presentation-standards.md` (`TDQ-PRES-1..6`, 4-step pipeline, jargon table, 3–5 numbered expansion footer, 2-layer drill-down, 5-context templates, RIGHT/WRONG)
  - Neo & Công cụ: `Write` tạo mới `skills/tdq-qc-report/references/presentation-standards.md` rồi sao chép y nguyên (LF) sang `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/presentation-standards.md`
  - Trước → Sau: Chưa có tài liệu chuẩn chuyển đổi báo cáo → Có 1 nguồn chân lý duy nhất theo `soul.md` Principle 3 (`<= 3,500` tokens)
  - Tiêu chí chấp nhận (EARS): KHI chạy `i18n_check.py` và `diff` hai cây, HỆ THỐNG PHẢI trả 0 vi phạm i18n, 0 byte khác biệt, đủ 3 mục `When it applies` / `What to do` / `Self-check`, đủ 6 chuẩn `TDQ-PRES-1..6` và cặp `RIGHT`/`WRONG`
  - Logic cốt lõi: Viết thân tiếng Anh chuẩn Layer 1; chỉ gắn `<!-- i18n-allow -->` cho nhãn/ví dụ tiếng Việt hiển thị user (`Muốn hiểu sâu thêm?`, ví dụ Đúng/Sai); giữ gọn khoảng 1,800–2,400 tokens
  - Ca góc hiểm & Assert: Tránh rò tiếng Việt ngoài dòng `i18n-allow` và tránh vượt trần 3,500 tokens · `assert "## When it applies" in text and "## Self-check" in text and "TDQ-PRES-6" in text`

- [x] **T1.2** (e8m) Cập nhật 2 tệp luật nền `AGENTS.md` và `domain-deep-workflow.md` — Test: `uv run --with pytest python3 -m pytest tests/test_agy_v2_budget.py -q && python3 -B -X utf8 scripts/i18n_check.py plugins/tdq-workflow-agy/rules/AGENTS.md plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`
  - Req: `§2 #2`, `§4`, `Q2`, `Q3` · Ngoài phạm vi: `GIỮ NGUYÊN` `domain-git-safety.md`, `domain-mcp-first.md`, `hooks.json`
  - Chạm: `plugins/tdq-workflow-agy/rules/AGENTS.md`, `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`
  - Cần: `T1.1`
  - Giao tiếp: Consumes: `presentation_standards_ssot` | Produces: `rules_invariants_updated` (`AGENTS_invariant_6`, `domain_deep_workflow_sec3`)
  - Neo & Công cụ: `Edit` trên `plugins/tdq-workflow-agy/rules/AGENTS.md` dòng 22 và `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md` dòng 27–32
  - Trước → Sau: Chỉ nhắc ngắn `Keep chat & Zone-1 natural` → Bắt buộc chuyển đổi tự nhiên (BLUF, dịch thuật ngữ) + khối `3–5` mục mở rộng đánh số dẫn tới `skills/tdq-qc-report/references/presentation-standards.md`
  - Tiêu chí chấp nhận (EARS): KHI chạy `test_agy_v2_budget.py` và `i18n_check.py`, HỆ THỐNG PHẢI giữ `AGENTS.md <= 2,500 B`, tổng `always-on <= 5,000 B`, 0 lỗi i18n và chứa đủ con trỏ chuẩn trình bày mới
  - Logic cốt lõi: Rút gọn cụm từ thừa trong Invariant 6 của `AGENTS.md` để chèn từ khóa BLUF + 3–5 numbered expand topics mà không phá trần 2,500 B; mở rộng §3 `domain-deep-workflow.md` chỉ rõ quy trình 4 bước và 2 lớp mở rộng
  - Ca góc hiểm & Assert: Biên trần 2,500 byte của `AGENTS.md` (hiện 2,463 B) · `assert len(agents_bytes) <= 2500 and "presentation-standards.md" in deep_rule_text`

- [x] **T1.3** (e10m) Gắn chuẩn trình bày và khối mở rộng vào 4 skill + 3 template (đồng bộ 2 cây) — Test: `diff -rq skills plugins/tdq-workflow-agy/skills && python3 -B -X utf8 scripts/i18n_check.py skills/tdq-deep/SKILL.md skills/tdq-spec/SKILL.md skills/tdq-plan/SKILL.md skills/tdq-qc-report/SKILL.md skills/tdq-qc-report/references/report-template.md skills/tdq-spec/references/spec-template.md skills/tdq-plan/references/plan-template.md`
  - Req: `§2 #3`, `§3c`, `Q2`, `Q3` · Ngoài phạm vi: `GIỮ NGUYÊN` `skills/tdq-setup/SKILL.md` và hợp đồng Plain-Chat Gate (cấm `ask_question` ở 4 cổng duyệt)
  - Chạm: `skills/tdq-deep/SKILL.md`, `skills/tdq-spec/SKILL.md`, `skills/tdq-plan/SKILL.md`, `skills/tdq-qc-report/SKILL.md`, `skills/tdq-qc-report/references/report-template.md`, `skills/tdq-spec/references/spec-template.md`, `skills/tdq-plan/references/plan-template.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-spec/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-plan/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-qc-report/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/report-template.md`, `plugins/tdq-workflow-agy/skills/tdq-spec/references/spec-template.md`, `plugins/tdq-workflow-agy/skills/tdq-plan/references/plan-template.md`
  - Cần: `T1.1`
  - Giao tiếp: Consumes: `presentation_standards_ssot` | Produces: `skills_and_templates_wired` (4 synced skills + 3 synced templates for 5 contexts)
  - Neo & Công cụ: `Edit` trên bước trình bày chat của từng `SKILL.md` và mục hướng dẫn trình bày của 3 template, đồng bộ 1-1 sang `plugins/tdq-workflow-agy/skills/**`
  - Trước → Sau: 4 skill chỉ ghi chung chung `User-First natural summary` → Cả 5 ngữ cảnh đều bắt buộc áp `presentation-standards.md` + khối `3–5` mục đánh số trước câu hỏi duyệt/commit
  - Tiêu chí chấp nhận (EARS): KHI kiểm tra 2 cây `skills/` và `plugins/tdq-workflow-agy/skills/`, HỆ THỐNG PHẢI đạt 0 khác biệt, mọi `SKILL.md <= 100` dòng và 0 vi phạm `i18n_check.py`
  - Logic cốt lõi: Thêm 1–2 dòng súc tích tại mỗi điểm trình bày (Step 2 `tdq-deep`, Step 6 `tdq-spec`, Step 6 `tdq-plan`, Step 2 `tdq-qc-report`, Step 4 `report-template`, Mode/Planning notes ở `spec-template` & `plan-template`)
  - Ca góc hiểm & Assert: Không sửa YAML `description` dài quá trần `always-on <= 5,000 B` và không đổi đường dẫn tương đối · `assert all(len(p.read_text().splitlines()) <= 100 for p in skill_mds)`

**Xong P1 khi**: `T1.1`, `T1.2`, `T1.3` đạt `0` drift giữa 2 cây skill, `0` lỗi `i18n_check.py` và `test_agy_v2_budget.py` PASS.

## P2 — Khóa ngân sách token, Kiểm thử hợp đồng và Master Registry

- [x] **T2.1** (e6m) Tạo lại khóa `token-budget.json`, đồng bộ defaults và validate plugin — Test: `python3 -B -X utf8 scripts/token_budget.py --kiem && python3 -B -X utf8 scripts/sync_plugin_scripts.py --check && agy plugin validate plugins/tdq-workflow-agy --strict --json`
  - Req: `§2 #4`, `Q1`, `Q4` · Ngoài phạm vi: `GIỮ NGUYÊN` `scripts/token_budget.py`, không để lại `.venv-tokens/` trong repo
  - Chạm: `docs/tdq/token-budget.json`, `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`, `scripts/defaults/token-budget.json`
  - Cần: `T1.1`, `T1.2`, `T1.3`
  - Giao tiếp: Consumes: 12 reference files under `skills/*/references/**/*.md` | Produces: Updated SHA-256 + token counts in all 3 `token-budget.json` lockfiles
  - Neo & Công cụ: Chạy `uv run --with anthropic-tokenizer==0.1.0 python3 -B -X utf8 scripts/token_budget.py`, sao chép khóa mới vào `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json` và chạy `scripts/sync_plugin_scripts.py`
  - Trước → Sau: Khóa token 11 file cũ → Khóa 12 file (gồm `presentation-standards.md`), mọi file `<= 3,500` tokens và đồng bộ 0 drift
  - Tiêu chí chấp nhận (EARS): KHI chạy `token_budget.py --kiem`, `sync_plugin_scripts.py --check` và `agy plugin validate --strict`, HỆ THỐNG PHẢI trả `exit 0` với `0` findings và `0` drift
  - Logic cốt lõi: Đo token chuẩn bằng `anthropic-tokenizer==0.1.0` qua `uv run` (không tạo `.venv*` trong workspace), đồng bộ khóa mặc định plugin → root
  - Ca góc hiểm & Assert: Mọi file reference mới/sửa đều phải `<= 3,500` tokens · `assert data["skills/tdq-qc-report/references/presentation-standards.md"]["token"] <= 3500`

- [x] **T2.2** (e10m) Viết bộ kiểm thử hợp đồng `tests/test_presentation_standards.py` (Red → Green) — Test: `uv run --with pytest python3 -m pytest tests/test_presentation_standards.py tests/test_agy_v2_budget.py -q`
  - Req: `§2 #5`, `Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ các bộ test hiện có không liên quan
  - Chạm: `tests/test_presentation_standards.py`
  - Cần: `T1.1`, `T1.2`, `T1.3`, `T2.1`
  - Giao tiếp: Consumes: `presentation-standards.md`, 2 rules, 4 skills, 3 templates, `token-budget.json` | Produces: Automated contract test suite verifying structure, 6 standards, 0 drift, budgets, and i18n
  - Neo & Công cụ: `Write` tạo `tests/test_presentation_standards.py` (theo mẫu `tests/test_agy_v2_budget.py`, giữ hàm `<= 50` LOC)
  - Trước → Sau: Chưa có kiểm thử tự động cho chuẩn trình bày chat → Có bộ test hợp đồng khóa chặt mọi yêu cầu Spec `Q1–Q4`
  - Tiêu chí chấp nhận (EARS): KHI chạy `pytest tests/test_presentation_standards.py tests/test_agy_v2_budget.py`, HỆ THỐNG PHẢI đạt `100%` PASS (`0` failed, `0` skipped, `0` `assert True`)
  - Logic cốt lõi: Kiểm tra tồn tại & byte-parity 2 cây skill; cấu trúc 3 phần `soul.md` + `RIGHT`/`WRONG`; đủ 6 chuẩn `TDQ-PRES-1..6` & 5 ngữ cảnh & 3–5 mục mở rộng & 2 lớp trả lời; liên kết trong 2 rules + 4 skills + 3 templates; gọi thật `token_budget.kiem_khoa()` và `i18n_check`
  - Ca góc hiểm & Assert: Test kiểm tra thật nội dung trên đĩa và hàm thật thay vì mock · `assert kiem_khoa(ROOT) == [] and plugin_text == root_text`

- [x] **T2.3** (e6m) Cập nhật Master Architecture Registry và chạy `tdq archify sync-master` — Test: `tdq archify status --json`
  - Req: `§2 #6`, `Q6` · Ngoài phạm vi: `GIỮ NGUYÊN` `root_flows` spine và 73 node registry không liên quan
  - Chạm: `docs/tdq/models/registry/nodes/sys_skills_qc_setup.json`, `docs/tdq/models/registry/nodes/sys_rules_core.json`, `docs/tdq/models/registry/index.json`, `docs/architecture/index.html`, `docs/architecture/manifest.json`
  - Cần: `T1.1`, `T1.2`, `T1.3`
  - Giao tiếp: Consumes: Updated `presentation-standards.md`, `AGENTS.md`, `domain-deep-workflow.md`, `tdq-qc-report/SKILL.md` | Produces: Synced Master Registry (`0 coverage_gaps`, `0 spine_errors`, `status=current`)
  - Neo & Công cụ: `Edit` bổ sung nguồn `presentation-standards.md` và mô tả chuẩn trình bày vào `sys_skills_qc_setup.json` & `sys_rules_core.json`, sau đó chạy `tdq archify sync-master`
  - Trước → Sau: Node registry chưa phản ánh chuẩn trình bày mới và manifest đang lệch CRLF trên macOS → Master Portal `current`, `0` gaps, `0` spine_errors
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq archify status --json`, HỆ THỐNG PHẢI trả `status == "current"`, `coverage_gaps == []`, `spine_errors == []`
  - Logic cốt lõi: Bổ sung `sources` và cập nhật `natural_explanation` cho 2 node registry rồi đồng bộ lại cổng kiến trúc bằng lệnh `tdq archify sync-master`
  - Ca góc hiểm & Assert: Bảo toàn toàn bộ `required_globs` và `root_flows[0] == "flow_master_pipeline"` · `assert status["status"] == "current" and status["coverage_gaps"] == []`

**Xong P2 khi**: `T2.1`, `T2.2`, `T2.3` đều PASS, `tdq archify status --json` = `current`, `0 .pyc`.

## Cụm song song
- **Đợt 1 (Contract-First):** `T1.1` (tạo nguồn chuẩn gốc `presentation-standards.md` + bản sao plugin).
- **Đợt 2 (Tách tệp không trùng):** `T1.2` (`rules/`) và `T1.3` (`skills/` + 3 templates) không đụng chung tệp nên chạy song song an toàn nếu chọn `subagent`.
- **Đợt 3 (Khóa & Đồng bộ):** `T2.1` (`token-budget.json`) và `T2.3` (`registry/nodes/`) không đụng chung tệp; tiếp theo `T2.2` (`tests/test_presentation_standards.py`) chạy kiểm định toàn diện sau `T2.1`.

## Luật file nóng (một file, nhiều task chạm)
- Không có tệp nào bị 2 task cùng ghi; `presentation-standards.md` chỉ do `T1.1` tạo và các task sau chỉ đọc hoặc tham chiếu; 3 tệp `token-budget.json` chỉ do `T2.1` ghi.

## P3 — Log & test bắt buộc
Log: BỎ — Chỉ bổ sung tài liệu Luật, Skill, Template, khóa ngân sách token, test hợp đồng và Master Registry; không thêm hay sửa mã nguồn runtime Python/Rust.

- [x] **T3.1** (e6m) Chạy kiểm định hồi quy đầy đủ (`muc_qc = full`), `tdq_meta_gate.py` và kiểm tra `0 .pyc` — Test: `uv run --with pytest python3 -m pytest tests/test_presentation_standards.py tests/test_agy_v2_budget.py tests/test_doc_lint_r17.py tests/test_doc_lint_r18.py tests/test_doc_lint_r16.py -q && python3 -B -X utf8 scripts/tdq_meta_gate.py`
  - Req: `Q1–Q6` · Ngoài phạm vi: `GIỮ NGUYÊN` mã nguồn `scripts/` và `hooks/rust/`
  - Chạm: `docs/tdq/qc/2026-12-08-1231-natural-chat-presentation-standards.md`
  - Cần: `T2.1`, `T2.2`, `T2.3`
  - Giao tiếp: Consumes: All outputs from `T1.1..T2.3` | Produces: QC PASS report (`docs/tdq/qc/2026-12-08-1231-natural-chat-presentation-standards.md`)
  - Neo & Công cụ: `Write` tạo mới `docs/tdq/qc/2026-12-08-1231-natural-chat-presentation-standards.md` sau khi chạy bộ kiểm thử hợp đồng + hồi quy qua `uv run --with pytest` và `scripts/tdq_meta_gate.py`, đếm `.pyc` trên toàn cây plugin
  - Trước → Sau: Chưa có bằng chứng QC mức `full` → Có biên bản QC PASS đầy đủ `Q1–Q6` với `0` failed và `0 .pyc`
  - Tiêu chí chấp nhận (EARS): KHI chạy xong bộ kiểm thử và cổng meta-gate, HỆ THỐNG PHẢI đạt `exit 0` (`0` failed, `0` vi phạm, `0 .pyc`)
  - Logic cốt lõi: Thực thi trọn vẹn các lệnh xác minh từ `Q1` đến `Q6` sau chỉnh sửa cuối và ghi nhận số đo thực tế vào tệp QC
  - Ca góc hiểm & Assert: Không sửa lại mã nguồn sau bước QC; nếu FAIL thì tạo task `QC1.1` sửa dứt điểm · `assert failed == 0 and pyc_count == 0`

## Definition of Done
- [x] Q1 Tài liệu chuẩn gốc `presentation-standards.md` (+ bản sao plugin) đạt `0` byte khác biệt (LF), đủ 3 phần `soul.md`, 6 chuẩn `TDQ-PRES-1..6`, bảng dịch thuật ngữ, khuôn 5 ngữ cảnh, khối mở rộng `3–5` mục, `RIGHT`/`WRONG`, `<= 3,500` tokens — `diff -u skills/tdq-qc-report/references/presentation-standards.md plugins/tdq-workflow-agy/skills/tdq-qc-report/references/presentation-standards.md && python3 -B -X utf8 scripts/token_budget.py --kiem`
- [x] Q2 Tích hợp đủ 2 tệp luật, 4 skill, 3 template (+ bản sao plugin) cho 5 ngữ cảnh (`quick`/`spec`/`plan`/`report`/`investigate`), `AGENTS.md <= 2,500 B`, `always-on <= 5,000 B`, mọi `SKILL.md <= 100` dòng, `0` drift — `diff -rq skills plugins/tdq-workflow-agy/skills && uv run --with pytest python3 -m pytest tests/test_agy_v2_budget.py -q`
- [x] Q3 `i18n_check.py` đạt `0` vi phạm trên toàn bộ tệp rule, skill, template và reference thêm/sửa — `python3 -B -X utf8 scripts/i18n_check.py skills/tdq-qc-report/references/presentation-standards.md skills/tdq-deep/SKILL.md skills/tdq-spec/SKILL.md skills/tdq-plan/SKILL.md skills/tdq-qc-report/SKILL.md skills/tdq-qc-report/references/report-template.md skills/tdq-spec/references/spec-template.md skills/tdq-plan/references/plan-template.md plugins/tdq-workflow-agy/rules/AGENTS.md plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`
- [x] Q4 Khóa ngân sách token (`12/12` tệp PASS), đồng bộ script (`0` drift), `agy plugin validate --strict` (`0` findings), `0 .pyc` — `python3 -B -X utf8 scripts/token_budget.py --kiem && python3 -B -X utf8 scripts/sync_plugin_scripts.py --check && agy plugin validate plugins/tdq-workflow-agy --strict --json`
- [x] Q5 Bộ kiểm thử hợp đồng mới và hồi quy (`muc_qc = full`) PASS `0` failed, `tdq_meta_gate.py` PASS — `uv run --with pytest python3 -m pytest tests/test_presentation_standards.py tests/test_agy_v2_budget.py tests/test_doc_lint_r16.py tests/test_doc_lint_r17.py tests/test_doc_lint_r18.py -q && python3 -B -X utf8 scripts/tdq_meta_gate.py`
- [x] Q6 Master Architecture Registry (`tdq archify sync-master` + `tdq archify status --json`) đạt `status=current`, `0` `coverage_gaps`, `0` `spine_errors` — `tdq archify status --json`
