# PLAN — Khôi phục Bộ lõi Hành vi TDQ Workflow (5 Trụ cột) Giữ Hiệu năng Cao

Ngày: 2026-12-01 · Spec: ../spec/2026-12-01-1546-restore-tdq-core-behavior.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: subagent — mô phỏng trên 9 đầu việc qua 5 đợt (hệ số 1.5, phân công 6 việc và giữ 3 việc chạm tệp luật gốc) cho 15.3 phút theo đội so với 18.3 phút tuần tự, nhanh hơn 3.0 phút (~16.4%), kết hợp chạy song song các đợt tách biệt qua swarm trên Workspace branch (ĐỀ XUẤT, user chốt lúc duyệt)
Trạng thái plan: HOÀN THÀNH <!-- i18n-allow -->

> **Tóm tắt dễ hiểu:** Kế hoạch chia thành bốn giai đoạn để phục hồi quy trình phân tích, tra cứu, phỏng vấn và thi công liên tục. Kiến trúc mới giữ nguyên tốc độ xử lý nhanh. Đợt đầu sửa đồng loạt ba nhánh độc lập gồm quy tắc gốc, bốn tài liệu chuyên sâu theo pha và bộ kiểm tra đặc tả bằng Python. Đợt hai chạy song song nhánh cập nhật kỹ năng cùng mẫu giao diện với nhánh khóa phanh cơ học trong Rust. Cuối cùng hợp nhất khóa ngân sách, đồng bộ bản đồ tổng thể, biên dịch ba hệ điều hành và kiểm chứng toàn diện mức cao nhất.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- P1 — Wave 1: Luật Lõi, Tài liệu Chuyên sâu theo Pha & R19/Bench Python
- P2 — Wave 2: Kỹ năng, Template, Manifest & Phanh Cơ học Rust + R19
- P3 — Wave 3: Ngân sách Token, Master Portal & Build 3 OS
- Cụm song song
- Luật file nóng
- P4 — Log & test bắt buộc
- Definition of Done

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> Chạy theo chế độ `/swarm` đã chốt: điều phối viên giữ `inherit`, toàn bộ worker chuyên trách dùng **Hydrogen** (`gemini-4-hydrogen-xhigh` cho implement/test/review, `gemini-4-hydrogen-high` cho lightweight/monitor).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement (P1, P2)` | `tdq-implementer` (Wave 1: 3 worker, Wave 2: 2 worker) | `gemini-4-hydrogen-xhigh` | `xhigh` | `Workspace: branch` cô lập 100% file giữa các worker |
| `implement (P3, P4)` | Coordinator + helper lightweight/monitor | `inherit` / `gemini-4-hydrogen-high` | `high` | Coordinator hợp nhất, sync dual-tree, build 3 OS; monitor dùng `high` |
| `qc (ultra)` | `tdq-qc-tester` + Red-Team `tdq-reviewer` | `gemini-4-hydrogen-xhigh` | `xhigh` | Kiểm tra độc lập toàn bộ `Q1–Q10` và rà lỗi bảo mật/parity |
| `report` | Coordinator | `inherit` | `high` | Xuất báo cáo 2 vùng, Archify Drill-Down HTML và link web song song |

## Quy tắc thi hành (áp cho mọi task)
1. Thứ tự phase là thứ tự phụ thuộc — không đảo.
2. Checkbox: `[ ]` chưa làm · `[~]` đang làm · `[>]` giao subagent (`Workspace: branch`) · `[x]` xong (test đỏ trước → code → test xanh → tick `[x]` ngay).
3. Chạy `tdq_test.py vung-cham` mỗi bước (trọn bộ ở QC); không để sót `.pyc` hay `__pycache__` trong plugin; test chạm state dùng `TDQ_PROJECT_DIR=<tmp>`.
4. QC FAIL → thêm `- [ ] **QCn.1**` (tối đa 3 vòng); tuân thủ `ANTI-1..ANTI-6`; không tự commit/push; giữ nguyên `version == "2.1.0"`.
5. Sửa module kiến trúc lõi, CLI, hook, rule/skill hoặc luồng workflow: bắt buộc cập nhật Master Registry (`tdq archify sync-master`), đạt `0 coverage_gaps` và `0 spine_errors` qua `tdq archify status` trước QC PASS.

## Thiết kế Trước vs Sau
| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Tiếp nhận, tra cứu & phỏng vấn | Quy tắc rút gọn làm rơi bước phân tích tài nguyên, thiếu tuyên ngôn tra cứu mọi lúc và làm tắt phỏng vấn | Bắt buộc phân tích tài nguyên ngay sau khởi tạo, mở quyền tra cứu xuyên suốt và phỏng vấn hai tầng tới hết câu hỏi mở |
| Thi công & phanh tự động | Mất luật chạy một mạch; cảnh báo hỏi trái pha bị bỏ qua; bộ đếm dừng không tự đặt lại khi tiếp tục làm | Khôi phục luật chạy một mạch bốn ngoại lệ; vá tự động đặt lại bộ đếm và kích hoạt lại cảnh báo mềm trong năm điểm móc |
| Kiểm chuẩn đặc tả & công cụ | Thiếu tệp ước lượng tiến độ trong gói phân phối; mẫu gộp nhánh bị thụt nhầm dòng; thiếu kiểm tra mục câu hỏi mở | Đóng gói đủ công cụ ước lượng tiến độ, sửa mẫu gộp nhánh và đồng bộ kiểm tra bảng lộ trình lẫn mục bảy trên Python và Rust |

*Đối chiếu sơ đồ kiến trúc:* Xem [2026-12-01-1546-restore-tdq-core-behavior-preview.html](../spec/2026-12-01-1546-restore-tdq-core-behavior-preview.html) (trạng thái current, gắn manifest với Spec bản 1.0).

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Ngôn ngữ: English trong `rules/`, `skills/`, `agents/`, comments & CLI (`<!-- i18n-allow -->` cho tiêu đề mẫu tiếng Việt) · `encoding='utf-8'` · `TDQ_LOG=0` · hàm mới `<= 50` dòng (`cyc <= 10`, `cog <= 15`) · giữ `version == "2.1.0"`, `5` skills, `4` agents, `<= 5` hook entries / `3` events, `AGENTS.md <= 2,500 B` LF, always-on `<= 5,000 B`, `0 .pyc`.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `AGENTS.md` Ambiguity Gate, Research Anytime, E2E 1-turn rule | `plugins/tdq-workflow-agy/rules/{AGENTS,domain-deep-workflow,domain-mcp-first}.md` (`T1.1`) | `T2.1`, `T3.1`, `test_agy_v2_budget.py` |
| 4 progressive refs (`analyze-research`, `interview`, `build-quality`, `governance-addons`) | `plugins/tdq-workflow-agy/skills/tdq-deep/references/*.md` + mirror LF (`T1.2`) | `T2.1`, `T3.1`, `token_budget.py` |
| `rule_r19(doc, out)`, `R19_MOC`, `tdq_bench.py` plugin parity | `plugins/tdq-workflow-agy/scripts/{doc_lint,tdq_bench}.py`, `scripts/` (`T1.3`) | `T2.1`, `T2.2`, `T3.1` |
| Skills/templates/agents/manifests sync + `\|ask_question` matcher | `plugins/tdq-workflow-agy/{skills,agents,plugin.json,hooks.json}`, `tools/patches/agy_manifests.py` (`T2.1`) | `T3.1`, `T3.2`, `test_install_agy_v2.py` |
| Rust O(1) hooks (`handle_ask_tool`, `reset_stop_streak`, `handle_stop_deep_only`) + `rule_r19` + `bench` passthrough | `hooks/rust/tdq-dispatch/src/{cli,events,storage}.rs` (`T2.2`) | `T3.1`, `T3.2`, `T4.1`, `T4.2` |
| Token lock, Master Registry `100%` coverage & 3-OS binary parity | `token-budget.json`, `docs/tdq/models/registry/`, `docs/architecture/`, `bin/` (`T3.1`, `T3.2`) | `T4.1`, `T4.2` |

## P1 — Wave 1: Luật Lõi, Tài liệu Chuyên sâu theo Pha & R19/Bench Python
<!-- i18n-allow: Per-Task Mini-Spec (<= 30 lines/task) -->
- [x] **T1.1** (e18m) Cập nhật 3 luật lõi (`AGENTS.md <= 2,500 B` LF, `domain-deep-workflow.md` fix R5 L25 & `i18n-allow` L26, `domain-mcp-first.md`) — Test: `py -3 -B -X utf8 -m pytest tests/test_agy_v2_budget.py -q && py -3 -B -X utf8 scripts/doc_lint.py plugins/tdq-workflow-agy/rules && py -3 -B -X utf8 scripts/i18n_check.py plugins/tdq-workflow-agy/rules`
  - Req: `§2#1, §5, §6 Q1 & Q3` · Ngoài phạm vi: `GIỮ NGUYÊN` `AGENTS.md` LF `<= 2,500 B`, chuỗi neo (`chất lượng > runtime > context cost`, `<= 2`, `<= 30`, `RIGHT`, `WRONG`)
  - Chạm: `plugins/tdq-workflow-agy/rules/AGENTS.md`, `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `plugins/tdq-workflow-agy/rules/domain-mcp-first.md`
  - Cần: Không
  - Giao tiếp: Consumes: Spec `§1`–`§5` | Produces: `always_on_rules_contract()` (Ambiguity Gate, Research Anytime, E2E 1-turn + 4 `pause --loai`)
  - Neo & Công cụ: `Edit` `plugins/tdq-workflow-agy/rules/AGENTS.md`, `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `plugins/tdq-workflow-agy/rules/domain-mcp-first.md`
  - Trước → Sau: Fast Path thiếu chốt mơ hồ, `ask_question` bị bó hẹp, thiếu Research Anytime & E2E 1 mạch, L25 R5/L26 i18n đỏ → Đủ rào chắn, đúng pha `analyze`, sạch `doc_lint` & `i18n_check`
  - Tiêu chí chấp nhận (EARS): KHI kiểm định ngân sách và lint trên `rules/`, HỆ THỐNG PHẢI giữ `AGENTS.md <= 2,500 B` LF, always-on `<= 5,000 B` và `0` lỗi R5/R17/i18n
  - Logic cốt lõi: Loại prompt mơ hồ khỏi Fast Path + Escape rule; cho phép phỏng vấn đa vòng qua `ask_question` (cấm tại 4 cổng duyệt & mid-implement/qc); tách rõ câu L25 dưới 40 từ & gắn `i18n-allow` L26
  - Ca góc hiểm & Assert: Không để CRLF làm phình quá `2,500 B` hoặc dính từ `confirm`/`approve` cùng `ask_question` (R17) · `assert len(agents_bytes) <= 2500 and b"\r\n" not in agents_bytes`
  - Dùng: `tdq-deep`
  - Để: Bảo đảm luật điều phối luôn-nạp phân tách đúng Fast Path, pha `analyze`, phỏng vấn làm rõ và thực thi E2E một mạch
  - Ra: `plugins/tdq-workflow-agy/rules/AGENTS.md`, `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `plugins/tdq-workflow-agy/rules/domain-mcp-first.md`
  - Kiểm: `py -3 -B -X utf8 -m pytest tests/test_agy_v2_budget.py -q && py -3 -B -X utf8 scripts/doc_lint.py plugins/tdq-workflow-agy/rules`
  - Không dùng cho: Không thêm luật ngôn ngữ mới hay thay đổi 7 tệp `lang-*.md`

- [x] **T1.2** (e25m) Tạo 4 tệp tham chiếu chuyên sâu (`analyze-research`, `interview`, `build-quality`, `governance-addons`) + mirror LF sang `skills/tdq-deep/references/` — Test: `py -3 -B -X utf8 scripts/doc_lint.py plugins/tdq-workflow-agy/skills/tdq-deep/references && py -3 -B -X utf8 scripts/i18n_check.py plugins/tdq-workflow-agy/skills/tdq-deep/references`
  - Req: `§2#2, §3c#1, §5, §6 Q2 & Q3` · Ngoài phạm vi: `GIỮ NGUYÊN` tổng số `5` skills, không đặt tệp dưới `references/rules/` (tránh R9)
  - Chạm: `plugins/tdq-workflow-agy/skills/tdq-deep/references/analyze-research.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/interview.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/build-quality.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/governance-addons.md`, `skills/tdq-deep/references/analyze-research.md`, `skills/tdq-deep/references/interview.md`, `skills/tdq-deep/references/build-quality.md`, `skills/tdq-deep/references/governance-addons.md`
  - Cần: Không
  - Giao tiếp: Consumes: Audit findings & Spec `§3c#1` | Produces: `phase_reference_guides()` (4 tài liệu theo pha `<= 3,500` tok/tệp, LF 1-1)
  - Neo & Công cụ: `Write` `plugins/tdq-workflow-agy/skills/tdq-deep/references/analyze-research.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/interview.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/build-quality.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/governance-addons.md`; `Write` `skills/tdq-deep/references/analyze-research.md`, `skills/tdq-deep/references/interview.md`, `skills/tdq-deep/references/build-quality.md`, `skills/tdq-deep/references/governance-addons.md`
  - Trước → Sau: Toàn bộ hướng dẫn B0/Research/Interview 2 tầng/TDQ:GON/SOLID/Anti-Batch TDD/tdq-lean/knowledge/eval-enable bị xóa → Nạp đúng pha qua 4 tệp gọn
  - Tiêu chí chấp nhận (EARS): KHI kiểm định R5/R9/R17 và i18n, mỗi tệp PHẢI `<= 500` dòng, câu `<= 40` từ, khớp LF 1-1 và ước lượng `<= 3,500` token
  - Logic cốt lõi: `analyze-research.md` (B0 4 lý do đóng, Tam giác 3 tầng, Research Anytime `<= 1,500` chars, mẫu Brief 3 mục, `quick_analyze`); `interview.md` (2 tầng + Karpathy + `muc_qc` + `pause --loai`/`mode`/`reset-breaker`); `build-quality.md` (`TDQ:GON`, SOLID, Anti-Batch, `tdq team`); `governance-addons.md` (`tdq-lean`, `knowledge-template`, `eval-enable`, AGY 2.0 Model/Effort)
  - Ca góc hiểm & Assert: Gắn `<!-- i18n-allow -->` cho nhãn mẫu tiếng Việt; không dùng `confirm`/`approve` cùng `ask_question` · `assert all(p.read_bytes() == m.read_bytes() and b"\r\n" not in p.read_bytes() for p, m in pairs)`

- [x] **T1.3** (e22m) Thêm luật `doc_lint` `R19` trong Python (`doc_lint.py`), ship `tdq_bench.py` vào plugin + sync `scripts/`, viết unit test `tests/test_doc_lint_r19.py` — Test: `py -3 -B -X utf8 -m pytest tests/test_doc_lint_r19.py tests/test_bench.py -q`
  - Req: `§2#4-5, §3c#4-5, §4, §6 Q4-Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ spec cũ trước `2026-12-01-1546` không báo đỏ R19
  - Chạm: `plugins/tdq-workflow-agy/scripts/doc_lint.py`, `scripts/doc_lint.py`, `plugins/tdq-workflow-agy/scripts/tdq_bench.py`, `scripts/tdq_bench.py`, `tests/test_doc_lint_r19.py`
  - Cần: Không
  - Giao tiếp: Consumes: `scripts/tdq_bench.py`, `plugins/tdq-workflow-agy/scripts/doc_lint.py` | Produces: `r19_loi(text, ten_file)`, `rule_r19(doc, out)`, `_TDQ_GROUP_SCRIPTS["bench"]`, plugin `tdq_bench.py`
  - Neo & Công cụ: `Edit` `plugins/tdq-workflow-agy/scripts/doc_lint.py` tại `lint_file()`, `rule_r18()`; `Edit` `scripts/doc_lint.py` tại `lint_file()`; `Write` `plugins/tdq-workflow-agy/scripts/tdq_bench.py`, `tests/test_doc_lint_r19.py`
  - Trước → Sau: Chưa có `R19` kiểm `§1b`/`§7`, plugin thiếu `tdq_bench.py` (`0` hit) và R16 chưa biết nhóm `bench` → Có `rule_r19` (`R19_MOC = "2026-12-01-1546"`), plugin `tdq_bench.py` chạy được ở dự án ngoài (`TDQ_PLUGIN_ROOT`)
  - Tiêu chí chấp nhận (EARS): KHI kiểm spec `>= R19_MOC` thiếu dòng `Research`/`Interview` `CÓ|BỎ` ở `§1b` hoặc còn câu hỏi mở ở `§7`, HỆ THỐNG PHẢI báo `[R19]`; spec cũ pass và `tdq_bench.py` chạy độc lập từ plugin
  - Logic cốt lõi: Tách hàm thuần `r19_loi(text, ten_file)` (`<= 50` dòng/hàm), tôn trọng `<!-- doc-lint: allow R19 -->`/`<!-- spec-skip-r19 -->`, thêm `"bench": "tdq_bench.py"` ở `_TDQ_GROUP_SCRIPTS`, chạy `TDQ_RUST_CLI=0` test R19 + `tmp_path` test `tdq_bench.py` + `TDQ_LOG=1/0`
  - Ca góc hiểm & Assert: `§7` ghi `(Không có ...)` không bị coi là câu hỏi mở; `tdq_bench.py` giải đúng `tdq_team`/`tdq_ten_lenh` cùng thư mục plugin · `assert any("[R19]" in x for x in r19_findings)`
  - Dùng: `tdq-spec`
  - Để: Bảo đảm luật `R19` trong `doc_lint.py` khóa đúng cấu trúc `§1b` (`Research`/`Interview`) và `§7` rỗng của Spec chuẩn
  - Ra: `plugins/tdq-workflow-agy/scripts/doc_lint.py`, `plugins/tdq-workflow-agy/scripts/tdq_bench.py`, `tests/test_doc_lint_r19.py`
  - Kiểm: `py -3 -B -X utf8 -m pytest tests/test_doc_lint_r19.py tests/test_bench.py -q`
  - Không dùng cho: Không sửa file Rust (thuộc `T2.2`) hoặc sửa tay `docs/tdq/spec/*.md`

**Xong P1 khi**: Cả 3 nhánh `T1.1` (`rules/`), `T1.2` (`4` references + mirror), `T1.3` (`doc_lint` R19 + `tdq_bench.py` + test) pass kiểm đơn vị độc lập trên nhánh riêng và hợp nhất sạch không xung đột.

## P2 — Wave 2: Kỹ năng, Template, Manifest & Phanh Cơ học Rust + R19

- [x] **T2.1** (e30m) Cập nhật 4 skill/template, `soul.md:65`, 2 agent (`tdq-explorer`/`tdq-reviewer`) + mirror LF, `plugin.json:6`, `hooks.json` (`|ask_question`) & `tools/patches/agy_manifests.py` — Test: `py -3 -B -X utf8 scripts/doc_lint.py plugins/tdq-workflow-agy/skills && py -3 -B -X utf8 scripts/i18n_check.py plugins/tdq-workflow-agy/skills plugins/tdq-workflow-agy/agents && py -3 -B -X utf8 -m pytest tests/test_doc_lint_approval_ux.py tests/test_install_agy_v2.py -q`
  - Req: `§2#3 & #6, §3c#1, §5, §6 Q1, Q3 & Q6` · Ngoài phạm vi: `GIỮ NGUYÊN` `version == "2.1.0"`, `SKILL_LINE_LIMITS`, `5` entries / `3` events của `hooks.json` và `tdq-reviewer` read-only
  - Chạm: `plugins/tdq-workflow-agy/skills/tdq-deep/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/soul.md`, `plugins/tdq-workflow-agy/skills/tdq-spec/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-spec/references/spec-template.md`, `plugins/tdq-workflow-agy/skills/tdq-plan/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-plan/references/plan-template.md`, `plugins/tdq-workflow-agy/skills/tdq-qc-report/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/qc.md`, `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/report-template.md`, `plugins/tdq-workflow-agy/agents/tdq-explorer.md`, `plugins/tdq-workflow-agy/agents/tdq-reviewer.md`, `plugins/tdq-workflow-agy/plugin.json`, `plugins/tdq-workflow-agy/hooks.json`, `tools/patches/agy_manifests.py`, `skills/tdq-deep/SKILL.md`, `skills/tdq-deep/references/soul.md`, `skills/tdq-spec/SKILL.md`, `skills/tdq-spec/references/spec-template.md`, `skills/tdq-plan/SKILL.md`, `skills/tdq-plan/references/plan-template.md`, `skills/tdq-qc-report/SKILL.md`, `skills/tdq-qc-report/references/qc.md`, `skills/tdq-qc-report/references/report-template.md`, `agents/tdq-explorer.md`, `agents/tdq-reviewer.md`
  - Cần: `T1.1, T1.2, T1.3`
  - Giao tiếp: Consumes: `always_on_rules_contract()`, `phase_reference_guides()`, plugin `tdq_bench.py` | Produces: `generate_plugin_json(plugin_root)`, `generate_hooks_json(plugin_root, bin_cmd)`, `skills_agents_templates_sync()`
  - Neo & Công cụ: `Edit` `plugins/tdq-workflow-agy/skills/tdq-deep/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/soul.md`, `plugins/tdq-workflow-agy/skills/tdq-spec/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-plan/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-qc-report/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/qc.md`, `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/report-template.md`, `plugins/tdq-workflow-agy/agents/tdq-explorer.md`, `plugins/tdq-workflow-agy/agents/tdq-reviewer.md`, `plugins/tdq-workflow-agy/plugin.json`, `plugins/tdq-workflow-agy/hooks.json`, `tools/patches/agy_manifests.py` tại `generate_plugin_json()`, `generate_hooks_json()`
  - Trước → Sau: `tdq-deep` quên `set phase=analyze` & bỏ E2E 1-turn, `tdq-spec`/`tdq-plan` thiếu Grounding/Pass-1/5Q, `qc.md` thiếu Accessibility-first & `meta_gate`, `report-template.md:16-21` thụt nhầm merge vào `"chưa"`, `hooks.json` thiếu `|ask_question`, `agy_manifests.py` lệch `plugin.json`/`AGENTS.md` → Sửa đủ lỗi và mirror LF 1-1
  - Tiêu chí chấp nhận (EARS): KHI chạy `doc_lint.py`, `i18n_check.py` và `test_install_agy_v2.py`, HỆ THỐNG PHẢI giữ đúng trần dòng `SKILL_LINE_LIMITS`, `5` entries / `3` events và khớp `generate_plugin_json` với `plugin.json`
  - Logic cốt lõi: Thêm `set phase=analyze` + đảo brief sau Interview ở `tdq-deep`; nối `tdq bench simulate`, Pass-1 scaffolder & 5-Question Self-Review ở `tdq-plan`; sửa thụt dòng `report-template.md:16-21` + `lech_spec`/Master Gate; gộp `|ask_question` vào matcher đầu `PreToolUse` trong `hooks.json` & `agy_manifests.py`; cập nhật `tdq-explorer` (`search_web` + Debug-RCA) & `tdq-reviewer`
  - Ca góc hiểm & Assert: Giữ `--profile guided --edit-guard` theo hợp đồng `test_install_agy_v2.py`; không xóa `soul.md` ngoài L65 · `assert len(deep_lines) <= 100 and hooks_entries == 5`
  - Dùng: `tdq-plan`
  - Để: Khôi phục `Ground Before Drafting`, `Pass-1` scaffolder, `5-Question Self-Review` và nối `tdq bench` trong `tdq-plan` cùng bộ skill/template liên quan
  - Ra: Bộ skill/template/agent/manifest đồng bộ 2 cây (`plugins/` + gốc)
  - Kiểm: `py -3 -B -X utf8 scripts/doc_lint.py plugins/tdq-workflow-agy/skills && py -3 -B -X utf8 -m pytest tests/test_doc_lint_approval_ux.py tests/test_install_agy_v2.py -q`
  - Không dùng cho: Không sửa `token-budget.json` hay mã nguồn Rust trong task này

- [x] **T2.2** (e30m) Cài đặt Rust O(1) Hooks (`reset_stop_streak`, `Stop --deep-only`, `[TDQ:ASK]` `handle_ask_tool`, Q-box), `doc_lint_cmd.rs` `R19` và passthrough `tdq bench` — Test: `cargo clippy --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --all-targets -- -D warnings && cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`
  - Req: `§2#4-6, §3c#2-5, §4, §6 Q4-Q7` · Ngoài phạm vi: `GIỮ NGUYÊN` `<= 5` hook entries và hành vi legacy non-v2 khi tắt `--deep-only`
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/passthrough.rs`, `hooks/rust/tdq-dispatch/src/cli/mod.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `hooks/rust/tdq-dispatch/src/events/session_start.rs`, `hooks/rust/tdq-dispatch/src/events/stop_streak.rs`, `hooks/rust/tdq-dispatch/src/storage.rs`
  - Cần: `T1.3`
  - Giao tiếp: Consumes: `r19_loi(text, ten_file)`, `rule_r19(doc, out)`, plugin `tdq_bench.py` | Produces: Rust `rule_r19()`, `script_for_group("bench")`, `handle_pre_tool_use_with_options()` ask route, `handle_stop_deep_only()` hardened
  - Neo & Công cụ: `Edit` `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs` tại `lint_doc()`, `rule_r18()`; `Edit` `hooks/rust/tdq-dispatch/src/cli/passthrough.rs` tại `script_for_group()`; `Edit` `hooks/rust/tdq-dispatch/src/cli/mod.rs` tại `frontdoor_help_text()`; `Edit` `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` tại `handle_pre_tool_use_with_options()`, `handle_edit_guard_v2()`, `handle_ask_tool()`; `Edit` `hooks/rust/tdq-dispatch/src/events/session_start.rs` tại `handle_session_start_silent_on_idle()`; `Edit` `hooks/rust/tdq-dispatch/src/events/stop_streak.rs` tại `handle_stop_deep_only()`; `Edit` `hooks/rust/tdq-dispatch/src/storage.rs` tại `read_plan_tick_state()`, `reset_stop_streak()`
  - Trước → Sau: `[TDQ:ASK]` là mã chết ở v2, `reset_stop_streak` không được gọi, `Stop --deep-only` thả `continuation_active`/`subagent [~]`/`qc` Q-box & `streak > 1`, thiếu `R19` & `bench` → Sửa đủ 3 lớp + unit test Rust (`<= 50` dòng/hàm)
  - Tiêu chí chấp nhận (EARS): KHI chạy `cargo clippy --all-targets -- -D warnings` và `cargo test --locked`, HỆ THỐNG PHẢI pass 100%, phát hiện `[R19]` khớp Python, `tdq bench` ánh xạ `tdq_bench.py`, `[TDQ:ASK]` nhắc ở `implement`/`qc` & im lặng ở `analyze`/`spec`/`plan`, và `Stop` chặn đến `streak <= 2`
  - Logic cốt lõi: Kiểm `ask_question` đầu `handle_pre_tool_use_with_options` trước `opts.edit_guard`; gọi `reset_stop_streak` ở `handle_edit_guard_v2` (ghi ngoài `idle`) & `handle_session_start_silent_on_idle` (khác `idle`); ở `handle_stop_deep_only` bỏ thả sớm `continuation_active`, nâng `streak <= 2`, nhận diện `- [ ] Q...`/`- [ ] **Q...**` khi `phase == "qc"`, chỉ miễn `tick.dispatched_count > 0`
  - Ca góc hiểm & Assert: Giữ nguyên `parse_task_checkbox("- [ ] plain bullet") == None` (tạo helper riêng cho DoD Q-box ở `phase == "qc"`); spec `< R19_MOC` pass · `assert_eq!(script_for_group("bench"), Some("tdq_bench.py"))`

**Xong P2 khi**: Cả `T2.1` và `T2.2` pass sạch test cục bộ (`doc_lint`, `i18n_check`, `cargo clippy`, `cargo test --locked`) và hợp nhất sạch về nhánh request.

## P3 — Wave 3: Ngân sách Token, Master Portal & Build 3 OS

- [x] **T3.1** (e22m) Khóa ngân sách token 3 bản `token-budget.json`, đồng bộ `sync_plugin_scripts.py`, cập nhật Master Registry (`100%` tệp lõi + `tdq_bench.py` plugin) và chạy `tdq archify sync-master` — Test: `py -3 -B -X utf8 scripts/token_budget.py --kiem && py -3 -B -X utf8 scripts/sync_plugin_scripts.py --check && py -3 -B -X utf8 scripts/tdq_archify.py status --json`
  - Req: `§2#2, #4 & #8, §5, §6 Q2 & Q8` · Ngoài phạm vi: `GIỮ NGUYÊN` trần `<= 3,500` token/tệp ref và `index.html < 260,000 B`
  - Chạm: `docs/tdq/token-budget.json`, `scripts/defaults/token-budget.json`, `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`, `docs/tdq/models/registry/nodes/life_multi_agent.json`, `docs/tdq/models/registry/index.json`, `docs/architecture/index.html`, `docs/architecture/manifest.json`, `docs/architecture/registry-bundle.js`
  - Cần: `T2.1, T2.2`
  - Giao tiếp: Consumes: `phase_reference_guides()`, `skills_agents_templates_sync()`, Rust AST spans mới | Produces: 3 bản `token-budget.json` (`<= 3,500` tok/file), Master Portal `status=current` (`coverage_gaps = []`)
  - Neo & Công cụ: `Edit` `docs/tdq/models/registry/nodes/life_multi_agent.json`, `docs/tdq/models/registry/index.json`; `Edit` `docs/tdq/token-budget.json`, `scripts/defaults/token-budget.json`, `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json` qua `token_budget.py` & `sync_plugin_scripts.py`
  - Trước → Sau: 4 tệp ref mới chưa có trong `token-budget.json`, các node registry cũ lệch AST SHA-256/span sau sửa Rust/Rule/Skill → Đo token thật, đồng bộ 3 bản lock, làm mới span/AST & `sync-master`
  - Tiêu chí chấp nhận (EARS): KHI chạy `token_budget.py --kiem` và `tdq_archify.py status --json`, HỆ THỐNG PHẢI trả `0` findings, `status == "current"`, `coverage_gaps == []`, `spine_errors == []` và `index.html < 260,000 B`
  - Logic cốt lõi: Chạy `token_budget.py`, chép sang `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`, chạy `sync_plugin_scripts.py`, cập nhật `sources`/`span_binding` trong `registry/nodes/` (kèm `plugins/tdq-workflow-agy/scripts/tdq_bench.py` ở `life_multi_agent.json`) rồi `tdq archify sync-master`
  - Ca góc hiểm & Assert: Xóa sạch `.pyc`/`__pycache__` trước khi kiểm `sync_plugin_scripts.py --check` · `assert status["status"] == "current" and html_bytes < 260_000`

- [x] **T3.2** (e28m) Biên dịch Rust release 3 OS (Windows local, Linux `ubuntu-100-95`, macOS `mbair`), đồng bộ `bin/` & `plugins/tdq-workflow-agy/bin/` (`<= 4.5 MB`, SHA-256 1-1, `100755`), chạy `agy plugin validate --strict` & xác nhận `0 .pyc` — Test: `agy plugin validate --strict plugins/tdq-workflow-agy && py -3 -B -X utf8 -m pytest tests/test_rust_parity_doc_lint.py tests/test_tdq_frontdoor.py tests/test_rust_dispatch_parity.py -q`
  - Req: `§2#7 & #9, §4, §6 Q7 & Q9` · Ngoài phạm vi: Không tự `git push`, không bỏ sót tarball tạm `/tmp/tdq-build*` trên máy build từ xa
  - Chạm: `bin/tdq-dispatch.exe`, `bin/tdq-dispatch-linux-x86_64`, `bin/tdq-dispatch-darwin-arm64`, `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`, `plugins/tdq-workflow-agy/bin/tdq-dispatch-linux-x86_64`, `plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64`
  - Cần: `T3.1`
  - Giao tiếp: Consumes: `hooks/rust/tdq-dispatch/src/**`, `scripts/defaults/token-budget.json` | Produces: 3-OS release binaries (`<= 4,718,592 B`, `100%` SHA-256 parity, `100755`)
  - Neo & Công cụ: `Bash` build `--release --locked` trên Windows, Linux (`ubuntu-100-95`), macOS (`mbair`) và kiểm `agy plugin validate --strict plugins/tdq-workflow-agy`
  - Trước → Sau: 3 binary `bin/` chưa chứa `R19`, `bench` passthrough và bản vá hook `T2.2` → Cả 3 OS vượt `cargo test --locked`, khớp SHA-256 1-1, `validate --strict` `exit 0`
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất build và đồng bộ 3 OS, HỆ THỐNG PHẢI đạt `cargo clippy` `0` cảnh báo, `cargo test` `100%` PASS trên 3 OS, kích thước `<= 4,718,592 B`, `0 .pyc` và `agy plugin validate --strict` `exit 0`
  - Logic cốt lõi: Kiểm tra magic bytes (`MZ`, `\x7fELF`, `\xcf\xfa\xed\xfe`), đặt `git update-index --chmod=+x` cho bản Linux/macOS, đồng bộ 2 thư mục `bin/`, chạy ngay parity tests Python ↔ Rust
  - Ca góc hiểm & Assert: Dùng `py -3 -B -X utf8` mọi lệnh Python để không sinh `__pycache__` trong plugin · `assert bin_sha == plugin_sha and size_bytes <= 4_718_592`

**Xong P3 khi**: 3 bản `token-budget.json` `0` findings, `docs/architecture/index.html < 260,000 B` ở trạng thái `current`, `3` binary OS khớp SHA-256 (`<= 4.5 MB`) và `agy plugin validate --strict` trả `exit 0`.

## Cụm song song
- **Wave 1 (3 luồng song song, `Workspace: branch`):** `T1.1` (`plugins/tdq-workflow-agy/rules/*.md`) || `T1.2` (`4` tệp `references/*.md` + mirror LF) || `T1.3` (`doc_lint.py` R19 + `tdq_bench.py` + `tests/test_doc_lint_r19.py`) — `0` tệp trùng, `0` xung đột TCAS.
- **Wave 2 (2 luồng song song, `Workspace: branch`):** `T2.1` (`skills/`, `agents/`, `plugin.json`, `hooks.json`, `agy_manifests.py`) || `T2.2` (`hooks/rust/tdq-dispatch/src/**/*.rs`) — `0` tệp trùng, tách hoàn toàn `.md`/manifest vs `.rs`.
- **Wave 3 & Wave 4 (tuần tự hội tụ ở Coordinator + QC `ultra`):** `T3.1` (Token lock + Registry + `sync-master`) → `T3.2` (3-OS build + `agy validate`) → `T4.1` (`TDQ_LOG=1/0`) → `T4.2` (`test_core_behavior_recovery.py`, full `pytest -n 8 --dist=loadgroup`, `tdq-qc-tester` + Red-Team `tdq-reviewer`).

## Luật file nóng
- `plugins/tdq-workflow-agy/scripts/doc_lint.py` & `scripts/doc_lint.py`: thuộc sở hữu duy nhất của `T1.3` ở Wave 1; `T2.2` chỉ đọc hợp đồng R19 để viết Rust parity ở Wave 2.
- `plugins/tdq-workflow-agy/hooks.json` & `tools/patches/agy_manifests.py`: thuộc sở hữu duy nhất của `T2.1` ở Wave 2; đồng bộ `|ask_question` khớp chính xác với nhánh `handle_ask_tool` của `T2.2`.
- `docs/tdq/token-budget.json`, `scripts/defaults/token-budget.json`, `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`, `docs/tdq/models/registry/**` và `bin/tdq-dispatch*`: chỉ cập nhật một lần duy nhất sau khi hợp nhất Wave 1–2 tại `T3.1` và `T3.2`.

## P4 — Log & test bắt buộc

- [x] **T4.1** (e8m) Log service bật mặc định (`TDQ_LOG=1/0` cho Python `doc_lint.py`/`tdq_bench.py` và Rust `tdq lint`/`tdq bench`/`PreToolUse`) — Test: `py -3 -B -X utf8 -m pytest tests/test_tdq_log_rust_cli.py tests/test_doc_lint_r19.py -q`
  - Req: `§4, §6 Q5 & Q9` · Ngoài phạm vi: `GIỮ NGUYÊN` chuẩn timestamp ISO-8601 stderr và không xuất `TDQ_LOG=0` ra môi trường phiên chạy `pytest`
  - Chạm: `tests/test_tdq_log_rust_cli.py`
  - Cần: `T3.2`
  - Giao tiếp: Consumes: `bin/tdq-dispatch*`, `plugins/tdq-workflow-agy/scripts/{doc_lint,tdq_bench}.py` | Produces: ca kiểm chứng `TDQ_LOG=1` có ISO-8601 stderr và `TDQ_LOG=0` im lặng 0 B cho `lint` & `bench`
  - Neo & Công cụ: `Edit` `tests/test_tdq_log_rust_cli.py`
  - Trước → Sau: Chưa có kiểm log cho `tdq bench` và `R19` qua `tdq lint` → Phủ cả Python lẫn Rust front-door `tdq` với 3 mức `TDQ_LOG` (unset/`1`/`0`)
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq lint` hoặc `tdq bench` với `TDQ_LOG=0`, `stderr` PHẢI rỗng `0 B`; khi bật mặc định/`TDQ_LOG=1`, `stderr` có dòng ISO-8601 và `stdout` giữ sạch JSON/kết quả
  - Logic cốt lõi: Bổ sung kiểm tra `tdq lint` trên spec có/không đạt R19 và `tdq bench --help` qua `isolated_tdq_env` trong `tests/test_tdq_log_rust_cli.py`
  - Ca góc hiểm & Assert: Lệnh lỗi với `TDQ_LOG=0` vẫn chỉ in thông báo lỗi chuẩn, không trộn log debug · `assert muted.stderr == "" and len(enabled.stderr) > 0`

- [x] **T4.2** (e22m) Viết `tests/test_core_behavior_recovery.py`, chạy trọn bộ `pytest -n 8 --dist=loadgroup`, kiểm `tdq archify status <= 45 ms`, `0 .pyc` & QC `ultra` (`tdq-qc-tester` + Red-Team `tdq-reviewer`) — Test: `py -3 -B -X utf8 -m pytest tests/test_core_behavior_recovery.py -q && py -3 -B -X utf8 -m pytest -n 8 --dist=loadgroup --tb=short -q`
  - Req: `§2#9-10, §6 Q1-Q10` · Ngoài phạm vi: `GIỮ NGUYÊN` 100% test sẵn có không skip/nới assertion; không tự commit/push
  - Chạm: `tests/test_core_behavior_recovery.py`
  - Cần: `T4.1`
  - Giao tiếp: Consumes: toàn bộ đầu ra P1–P3 + `plugins/tdq-workflow-agy/bin/tdq-dispatch*` | Produces: bộ regression tests `test_core_behavior_recovery.py` + hồ sơ QC `docs/tdq/qc/2026-12-01-1546-restore-tdq-core-behavior.md`
  - Neo & Công cụ: `Write` `tests/test_core_behavior_recovery.py`
  - Trước → Sau: Chưa có bộ test hợp nhất bảo vệ 5 trụ cột khôi phục hành vi → Bao phủ `AGENTS.md` LF `<= 2,500 B`, 4 refs `<= 3,500` tok, `report-template.md` fix, R19 parity Py↔Rust, `tdq bench`, `reset_stop_streak`, `Stop --deep-only` (continuation/`qc`/subagent `[~]` vs `[>]`), `[TDQ:ASK]` theo pha
  - Tiêu chí chấp nhận (EARS): KHI chạy `pytest -n 8 --dist=loadgroup --tb=short -q`, `100%` test PHẢI PASS với `0 .pyc`, `tdq archify status` `<= 45 ms`, và cả `tdq-qc-tester` lẫn `tdq-reviewer` kết luận `PASS`
  - Logic cốt lõi: Gọi thật binary `tdq-dispatch` và Python scripts qua `subprocess` trên `tmp_path` cô lập (không mock lõi), dùng `py -3 -B -X utf8` giữ `0 .pyc`
  - Ca góc hiểm & Assert: Không đặt `TDQ_LOG=0` ngoài subprocess test; kiểm parity 1:1 lỗi R19 Python vs Rust · `assert rust_r19_rc == py_r19_rc == 1 and pyc_count == 0`
  - Dùng: `tdq-qc-report`
  - Để: Chạy QC mức `ultra` (kèm `tdq-qc-tester` + Red-Team `tdq-reviewer`), ghi bằng chứng tươi vào `docs/tdq/qc/` và xuất báo cáo 2 vùng + Archify HTML
  - Ra: `docs/tdq/qc/2026-12-01-1546-restore-tdq-core-behavior.md`, `docs/tdq/reports/2026-12-01-1546-restore-tdq-core-behavior.md`, `docs/tdq/reports/2026-12-01-1546-restore-tdq-core-behavior.html`
  - Kiểm: `py -3 -B -X utf8 -m pytest -n 8 --dist=loadgroup --tb=short -q`
  - Không dùng cho: Không mở công việc mới ngoài 10 hạng mục DoD của Spec

**Xong P4 khi**: `test_core_behavior_recovery.py` và trọn bộ `pytest -n 8 --dist=loadgroup` pass 100%, `0 .pyc`, `tdq archify status` đạt `current` (`<= 45 ms`), và cả `tdq-qc-tester` lẫn Red-Team `tdq-reviewer` đều ký `PASS`.

## QC vòng 1 — fix

- [x] **QC1.1** (e20m) Vá bảo mật `agent_role` ở `protocol.rs`, phát trực tiếp `[TDQ:ASK]` trên `HostKind::Agy`, sửa `tdq_bench.py` (`<= 50` LOC & `soul.md`) + `manifest.json`, và build lại Rust 3 OS — Test: `cargo clippy --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --all-targets -- -D warnings && cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`
  - Req: `#53#1-2, #53#5, §6 Q5-Q7` · Ngoài phạm vi: `GIỮ NGUYÊN` `version == "2.1.0"`, `5` entries / `3` events ở `hooks.json`
  - Chạm: `hooks/rust/tdq-dispatch/src/protocol.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs`, `hooks/rust/tdq-dispatch/src/events/pre_invocation.rs`, `hooks/rust/tdq-dispatch/src/events/user_prompt_submit.rs`, `plugins/tdq-workflow-agy/scripts/tdq_bench.py`, `scripts/tdq_bench.py`, `plugins/tdq-workflow-agy/manifest.json`, `tests/test_core_behavior_recovery.py`, `bin/tdq-dispatch.exe`, `bin/tdq-dispatch-linux-x86_64`, `bin/tdq-dispatch-darwin-arm64`, `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`, `plugins/tdq-workflow-agy/bin/tdq-dispatch-linux-x86_64`, `plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64`
  - Cần: `T4.2`
  - Giao tiếp: Consumes: `#53` Red-Team PoCs | Produces: `HookPayload::effective_agent_type()`, `HookDecision::allow_inject()`, 3-OS SHA parity binaries
  - Neo & Công cụ: `Edit` `protocol.rs` tại `HookPayload`, `HookDecision`; `Edit` `pre_tool_use.rs` tại `emit_ask_soft_remind()`; `Edit` `tdq_bench.py` tại `_do_mot_luot()`
  - Trước → Sau: Gửi trùng `agent_type`+`agent_role` gây fail-open, AGY `[TDQ:ASK]` bị kẹt dead-letter, `_do_mot_luot` 52 dòng → Khóa chặt 2 trường riêng, phát `allow`+`injectSteps` trực tiếp, hàm `<= 45` LOC, rebuild 3 OS
  - Tiêu chí chấp nhận (EARS): KHI gửi đồng thời `agent_type`+`agent_role` hoặc gọi `ask_question` ở `implement`/`qc` trên AGY, HỆ THỐNG PHẢI từ chối role cấm và phát `[TDQ:ASK]` trực tiếp từ `PreToolUse`
  - Logic cốt lõi: Tách `agent_role` thành trường riêng + `effective_agent_type()`; trả `HookDecision::allow_inject()` kèm `append_turn_row` cho AGY; tách helper `_do_mot_luot` và sửa path `soul.md`
  - Ca góc hiểm & Assert: `ask_question` lần 2 trong cùng `sid` phải im lặng (`already_reminded`) · `assert "[TDQ:ASK]" in json.dumps(agy_out) and agy_out["decision"] == "allow"`

- [x] **QC1.2** (e18m) Vá `test_rust_parity_doc_lint.py` cho `smoke-e2e`, `tdq_meta_gate.py` (`i18n_check` `soul.md`/`spec-template.md` + `archify_model.py`), `hooks.json` `--profile guided`, 4 refs & sync toàn bộ — Test: `py -3 -B -X utf8 scripts/tdq_meta_gate.py && py -3 -B -X utf8 scripts/tdq_test.py smoke-e2e --changed`
  - Req: `#52#1-2, #53#3-4, #53#6, §6 Q1-Q4 & Q8-Q9` · Ngoài phạm vi: `GIỮ NGUYÊN` Soul chữ ký gốc và `5` entries / `3` events của `hooks.json`
  - Chạm: `tests/test_rust_parity_doc_lint.py`, `scripts/i18n_check.py`, `hooks/rust/tdq-dispatch/src/cli/scanners.rs`, `plugins/tdq-workflow-agy/hooks.json`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/soul.md`, `plugins/tdq-workflow-agy/skills/tdq-spec/references/spec-template.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/analyze-research.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/build-quality.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/governance-addons.md`, `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/report-template.md`, `skills/tdq-deep/references/soul.md`, `skills/tdq-spec/references/spec-template.md`, `skills/tdq-deep/references/analyze-research.md`, `skills/tdq-deep/references/build-quality.md`, `skills/tdq-deep/references/governance-addons.md`, `skills/tdq-qc-report/references/report-template.md`
  - Cần: `QC1.1`
  - Giao tiếp: Consumes: `#52` & `#53` findings | Produces: `tdq_meta_gate` `PASS (4/4)`, `smoke-e2e --changed` `0 failed`, synced locks & Master Portal `current`
  - Neo & Công cụ: `Edit` `test_rust_parity_doc_lint.py`, `i18n_check.py`, `scanners.rs`, `hooks.json`, 6 tệp ref + mirror LF
  - Trước → Sau: `smoke-e2e` lỗi `127` trong `HOME` cô lập, `tdq_meta_gate` lỗi 97 i18n, `hooks.json` thiếu `--profile guided`, TOC/pointer lệch → Sạch `4/4` gate, `0 failed`, đồng bộ 100%
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq_meta_gate.py` và `tdq_test.py smoke-e2e --changed`, HỆ THỐNG PHẢI trả `PASS (4/4 checks)` và `0 failed` với `0 .pyc`
  - Logic cốt lõi: Ưu tiên `plugins/tdq-workflow-agy/bin` + `TDQ_PLUGIN_ROOT` trong `_resolve_rust_bin`; sửa đếm backtick CommonMark trong `i18n_check`; dùng 4 dấu backtick ở `spec-template.md` + `<!-- i18n-allow -->` ở `soul.md`; đồng bộ `--profile guided` và TOC `report-template.md`
  - Ca góc hiểm & Assert: Giữ nguyên `i18n_check` 0 lỗi cho cả Rust CLI và Python fallback · `assert meta_rc == 0 and smoke_rc == 0`

## Definition of Done
- [x] Q1 `AGENTS.md <= 2,500 B` raw LF, tổng always-on `<= 5,000 B`, `5` skills, `4` agents, `5` hook entries / `3` events — `py -3 -B -X utf8 -m pytest tests/test_agy_v2_budget.py -q`
- [x] Q2 4 tệp tham chiếu mới dưới `skills/tdq-deep/references/` đạt `<= 3,500` token/tệp & `<= 500` dòng, `token_budget.py --kiem` `0` findings trên 3 bản lock, mirror LF 1-1 — `py -3 -B -X utf8 scripts/token_budget.py --kiem`
- [x] Q3 Giữ nguyên `SKILL_LINE_LIMITS` (`tdq-deep/spec/qc <= 100 L`, `tdq-plan/setup <= 132 L`), `doc_lint.py` `0` lỗi trên cả `plugins/tdq-workflow-agy/rules` & `skills`, `i18n_check.py` `0` lỗi — `py -3 -B -X utf8 scripts/doc_lint.py plugins/tdq-workflow-agy/rules plugins/tdq-workflow-agy/skills && py -3 -B -X utf8 scripts/i18n_check.py plugins/tdq-workflow-agy/rules plugins/tdq-workflow-agy/skills plugins/tdq-workflow-agy/agents`
- [x] Q4 Luật `doc_lint` `R19` tương đồng 1:1 giữa Python `doc_lint.py` và Rust `tdq lint` (bắt spec `>= 2026-12-01-1546` thiếu `§1b` `Research`/`Interview` hoặc còn `§7` mở, bỏ qua spec cũ) — `py -3 -B -X utf8 -m pytest tests/test_doc_lint_r19.py tests/test_rust_parity_doc_lint.py -q`
- [x] Q5 Passthrough `tdq bench` gọi trực tiếp `tdq_bench.py` từ plugin & Rust CLI trả `exit 0`; `100%` tệp lõi không thiếu hụt (`coverage_gaps = []`) — `.\plugins\tdq-workflow-agy\bin\tdq-dispatch.exe tdq bench --help && py -3 -B -X utf8 scripts/tdq_archify.py status --json`
- [x] Q6 Phanh Rust O(1): `edit/session` gọi `reset_stop_streak`, `Stop --deep-only` chặn `continuation_active`/`subagent [~]`/`qc` Q-box tới `streak <= 2`, `ask_question` nhắc `[TDQ:ASK]` ở `implement`/`qc` & im lặng ở `analyze`/`spec`/`plan`, giữ `5` entries / `3` events — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`
- [x] Q7 `cargo clippy --all-targets -- -D warnings` `0` cảnh báo, `cargo test --locked` `100%` PASS trên 3 OS (Win/Linux/macOS), binary `<= 4.5 MB` khớp SHA-256 1-1 giữa `bin/` & `plugins/tdq-workflow-agy/bin/` với mode `100755` — `cargo clippy --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --all-targets -- -D warnings`
- [x] Q8 `docs/architecture/index.html < 260,000 B`, `tdq archify status` trả `current`, `coverage_gaps = []`, trung vị `<= 45 ms` trên Windows — `.\plugins\tdq-workflow-agy\bin\tdq-dispatch.exe tdq archify status --json`
- [x] Q9 Trọn bộ `pytest -n 8 --dist=loadgroup --tb=short -q` `100%` PASS (gồm `test_core_behavior_recovery.py`), `sync_plugin_scripts.py --check` `0` drift, `agy plugin validate --strict` PASS, `0 .pyc` — `py -3 -B -X utf8 scripts/sync_plugin_scripts.py --check && agy plugin validate --strict plugins/tdq-workflow-agy && py -3 -B -X utf8 -m pytest -n 8 --dist=loadgroup --tb=short -q`
- [x] Q10 QC độc lập mức `ultra`: `tdq-qc-tester` và Red-Team `tdq-reviewer` đều kết luận `PASS`, xác minh `report-template.md:16-21` và luồng thực tế trong `docs/tdq/qc/2026-12-01-1546-restore-tdq-core-behavior.md` — kiểm biên bản QC độc lập của 2 tác nhân
