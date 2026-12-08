# BÁO CÁO — Chuẩn Trình bày Tự nhiên Tự động & Mở rộng Theo Mục cho TDQ-Workflow

Ngày: 2026-12-08 · Mã yêu cầu: `2026-12-08-1231-natural-chat-presentation-standards` (`7/7` task tick đủ · `6/6` DoD)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Trước đây quy trình chỉ kiểm tra độ dễ đọc trên tệp lưu trữ chứ chưa có quy chuẩn chuyển ngữ cho tin nhắn chat. Do đó người dùng vẫn hay phải nhắn nhờ giải thích lại. Đợt nâng cấp này bổ sung bộ sáu chuẩn trình bày tự nhiên và khuôn mở rộng theo mục vào luật, kỹ năng và mẫu tài liệu. Toàn bộ kiểm thử hợp đồng, kiểm tra ngôn ngữ, khóa ngân sách và Bản đồ Kiến trúc Tổng thể đều đạt chuẩn.

**Trước request (trạng thái/flow):** Các tệp luật và kỹ năng mới chỉ nhắc chung chung yêu cầu viết tự nhiên nên khi trình bày trong chat, AI vẫn dễ chép nguyên văn tên tệp, mã cờ và mã luật nội bộ. Người dùng cũng thiếu danh sách chủ đề gợi ý ở cuối để hỏi sâu theo nhu cầu.

**Sau request (trạng thái/flow):** Đã xây dựng một nguồn chuẩn trình bày thống nhất và gắn đồng bộ vào cả năm ngữ cảnh trình bày chính của quy trình.

- **Tự động chuyển ngữ sang đời thường:** Áp dụng quy trình bốn bước từ kết luận lên đầu, dịch thuật ngữ sang tác động đo được, gom ba đến năm nhóm ý kèm sơ đồ và luôn nêu rõ giới hạn quan trọng.
- **Khối gợi ý mở rộng hai lớp ở cuối tin nhắn:** Luôn đính kèm ba đến năm mục đánh số bám sát nội dung vừa trình bày; khi người dùng nhắn số mục, AI giải thích dễ hiểu trước và chỉ mở chi tiết mã nguồn khi được hỏi sâu.
- **Khóa chất lượng tự động không sửa mã linter:** Bổ sung bộ kiểm thử hợp đồng mới, cập nhật khóa ngân sách token và đồng bộ Bản đồ Kiến trúc Tổng thể với không lỗi và không lệch bản sao plugin.

```mermaid
flowchart LR
    A["Báo cáo, đặc tả hoặc kế hoạch kỹ thuật"] --> B["Kết luận lên đầu và dịch thuật ngữ"]
    B --> C["Ba đến năm nhóm ý kèm sơ đồ trực quan"]
    C --> D["Khối ba đến năm mục gợi ý mở rộng"]
    D --> E["Khung chat tự nhiên kèm đường dẫn hồ sơ"]
    E -->|"Người dùng nhắn số mục"| F["Giải thích dễ hiểu trước, mở chi tiết kỹ thuật khi hỏi"]
```

**Đã test gì:**
- Thiết lập nền kiểm thử TDD Đỏ trước khi viết nội dung (`4 failed`) rồi triển khai xanh (`tests/test_presentation_standards.py`) và chạy cùng 8 module hồi quy liên quan (`test_agy_v2_budget.py`, `test_doc_lint_r16.py`, `test_doc_lint_r18.py`, `test_doc_lint_r19.py`, `test_i18n_check.py`, `test_tdq_log_v21_trinh_bay.py`, `test_tdq_timing_budget.py`, `test_token_budget_lock.py`) qua `uv run --with pytest python3 -B -X utf8 -m pytest`.
- Chạy `scripts/token_budget.py` (tạo khóa 12 tệp bằng `anthropic-tokenizer==0.1.0` qua `uv run`), `scripts/token_budget.py --kiem`, `scripts/sync_plugin_scripts.py --check`, `diff -rq skills plugins/tdq-workflow-agy/skills`, `scripts/i18n_check.py`, `agy plugin validate plugins/tdq-workflow-agy --strict --json`, `scripts/tdq_meta_gate.py`, `tdq archify sync-master` + `tdq archify status --json` và đếm `.pyc`.

**Kết quả test:** Đạt **`6/6` DoD (`Q1`–`Q6`)** mức `full` tại `docs/tdq/qc/2026-12-08-1231-natural-chat-presentation-standards.md`:
- **Kiểm thử hợp đồng & hồi quy (9 module):** **`101 passed, 5 skipped, 0 failed` trong `3.06s`** (gồm `4/4` ca hợp đồng mới chuyển từ Đỏ → Xanh).
- **Meta-Gate & Linter (`QC1.1` đã vá 3 câu R5 > 40 từ):** `tdq_meta_gate.py` đạt **`PASS (4/4 checks, 0.06s)`** — `doc_lint` `24` tệp `0` lỗi, `i18n_check` `18` tệp `0` lỗi, `token_budget` `0` lỗi, `git_co_author` `0` lỗi.
- **Ngân sách & Đồng bộ Plugin:** `AGENTS.md = 2,484 B` (`<= 2,500 B`), `always-on = 3,559 B` (`<= 5,000 B`), `presentation-standards.md = 3,196` tokens (`<= 3,500`), `12/12` tệp khóa token PASS, `diff -rq skills plugins/tdq-workflow-agy/skills = 0` drift, `sync_plugin_scripts --check = 0` drift, `agy plugin validate --strict = 0` findings, `PYC_COUNT = 0`.
- **Master Architecture Registry:** `tdq archify status --json` đạt **`status = "current"`, `required = 123`, `covered = 123`, `coverage_gaps = []`, `spine_errors = []`**.

**Đầu ra:**
- Nguồn chuẩn trình bày gốc: `skills/tdq-qc-report/references/presentation-standards.md` (+ bản sao `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/presentation-standards.md`)
- Luật nền: `plugins/tdq-workflow-agy/rules/AGENTS.md`, `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`
- 4 skill & 3 template (đồng bộ 2 cây `skills/` & `plugins/tdq-workflow-agy/skills/`): `tdq-deep/SKILL.md`, `tdq-spec/SKILL.md`, `tdq-plan/SKILL.md`, `tdq-qc-report/SKILL.md`, `tdq-qc-report/references/report-template.md`, `tdq-spec/references/spec-template.md`, `tdq-plan/references/plan-template.md`
- Khóa ngân sách & kiểm thử: `docs/tdq/token-budget.json`, `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`, `scripts/defaults/token-budget.json`, `tests/test_presentation_standards.py`
- Master Architecture Portal: `docs/tdq/models/registry/nodes/sys_skills_qc_setup.json`, `docs/tdq/models/registry/nodes/sys_rules_core.json`, `docs/tdq/models/registry/index.json`, `docs/architecture/index.html`, `docs/architecture/manifest.json`
- Nghiên cứu, Brief, Spec, Plan & QC: `docs/tdq/{research,brief,spec,plan,qc}/2026-12-08-1231-natural-chat-presentation-standards.md`
- **Archify HTML:** `docs/tdq/reports/2026-12-08-1231-natural-chat-presentation-standards.html`

**Giới hạn:**
- Chưa cài đè bản cập nhật mới từ `plugins/tdq-workflow-agy/` ra thư mục plugin user-level cá nhân (`~/.gemini/config/plugins/tdq-workflow-agy`) vì nằm ngoài phạm vi request; sau khi duyệt commit có thể chạy `python3 -B -X utf8 tools/install_agy_plugin.py --with-caveman --with-rtk` để cập nhật toàn máy.
- Mở request với `--bo-qua-lsp` (vì lỗi nhận diện giả `javascript:.` trên repo plugin/docs và phạm vi chỉ đụng luật/skill/template/test hợp đồng).
- Không sửa mã nguồn `scripts/doc_lint.py` hay Rust `hooks/rust/tdq-dispatch/` theo phạm vi đã chốt; bài test `tests/test_rust_parity_mcp_budget.py` ngoài phạm vi vẫn vướng bản build `target/release/tdq-dispatch` cũ từ 24/11 (đã ghi nhận tại backlog `P0-1`).

**Lệch spec chờ duyệt:** không có

**Git:** Chưa commit (đang trên nhánh `feat/2026-12-08-1231-natural-chat-presentation-standards` tách từ `dev`, chờ xác nhận `"commit"` hoặc `"chưa"`).

## Thời gian
Request `2026-12-08-1231-natural-chat-presentation-standards` · lane full · opened at 2026-12-08T12:31:17+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| idle | 0s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| analyze | 5 min | — [partial] | 1 min [partial] | — [unavailable] | 1 min [partial] | 3 min [partial] | 1 |
| spec | 4 min | — [partial] | 2 min [partial] | — [unavailable] | 2 min [partial] | 2 min [partial] | 1 |
| plan | 3 min | — [partial] | 1 min [partial] | — [unavailable] | 1 min [partial] | 2 min [partial] | 1 |
| implement | 4 min | — [partial] | 1 min [partial] | — [unavailable] | 1 min [partial] | 3 min [partial] | 1 |
| qc | 2 min | — [partial] | 48s [partial] | — [unavailable] | 48s [partial] | 1 min [partial] | 1 |
| report | 0s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| Total | 18 min | — [partial] | 6 min [partial] | — [unavailable] | 6 min [partial] | 11 min [partial] |  |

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
**Tóm tắt:** Bổ sung bộ 6 chuẩn trình bày tự nhiên tự động (`TDQ-PRES-1..6`), quy trình chuyển đổi 4 bước, bảng dịch thuật ngữ và khối gợi ý mở rộng 3–5 mục đánh số (kèm giải thích 2 lớp) vào Luật, 4 Skill và 3 Template của TDQ-Workflow, đồng bộ plugin, khóa ngân sách token và Master Architecture Portal. · **Trước/Sau:** [docs/tdq/reports/2026-12-08-1231-natural-chat-presentation-standards.html](docs/tdq/reports/2026-12-08-1231-natural-chat-presentation-standards.html) · **Đã kiểm:** `pytest` 9 module (`101 passed, 5 skipped`), `tdq_meta_gate.py` (`PASS 4/4`), `token_budget.py --kiem` (`12/12`), `sync_plugin_scripts.py --check` (`0 drift`), `agy plugin validate --strict` (`0 findings`), `tdq archify status --json` (`current`, `0 gaps`, `0 spine_errors`), `PYC_COUNT=0`. · **Rủi ro hồi quy:** Bảo vệ bởi `tests/test_presentation_standards.py`, `tests/test_agy_v2_budget.py` và `tests/test_doc_lint_r16/r18/r19.py`; không đụng mã nguồn linter Python/Rust.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-08-1231-natural-chat-presentation-standards.manifest.json -->
<!-- manifest_digest: d9bd0fb012f86749268b46c569827f4d374603dd04700230e64f32c69dbfd3ac -->
<!-- tdq-archify-binding:end -->