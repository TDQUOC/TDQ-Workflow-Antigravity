# BÁO CÁO — Tối ưu hóa 3 pha Analyze / Spec / Plan của TDQ Workflow (Đợt 1–3: P0–P2)

Ngày: 2026-12-08 · Mã yêu cầu: 2026-12-08-2113-optimize-analyze-spec-plan-p0-p2 (12 task + 5 fix QC tick đủ)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Ba pha đầu của TDQ Workflow trước đây tốn nhiều thời gian chờ, chép lặp tài liệu và hay gặp lỗi ngầm. Bản nâng cấp hoàn tất cả ba đợt tối ưu bằng lõi Rust kết hợp kiểm tra chặt hơn và ngoại lệ an toàn cho Swarm. Kết quả thực tế cắt thời gian kiểm tra ngôn ngữ còn hơn một giây và tăng tốc sinh thẻ kế hoạch hơn một trăm lần.

**Trước request (trạng thái/flow):** Ba pha đầu tốn gần ba mươi phút và hơn một nghìn dòng tài liệu trước khi viết mã. Quy trình cũ hay dừng hỏi chọn chế độ thừa, chẩn đoán ngôn ngữ hai lần, băm cả nghìn tệp bản vẽ, cắt vòng lặp im lặng và chặn tổng quan Swarm.

**Sau request (trạng thái/flow):** Toàn bộ mười một hạng mục thuộc ba đợt tối ưu đã hoàn thiện, đồng bộ đủ sáu bề mặt mã nguồn và vượt qua kiểm toán độc lập mức nâng cao.

```mermaid
flowchart LR
    A["Phân tích nhanh (LSP 1.16 giây, mở tổng quan Swarm)"] --> B["Đặc tả gọn (Bản vẽ tổng quan kế thừa sang báo cáo)"]
    B --> C["Duyệt thẳng bằng lõi Rust (không trượt bản cũ)"]
    C --> D["Kế hoạch 1 lệnh kiểm và tự nhận chế độ đề xuất"]
    D --> E["Triển khai Swarm an toàn và Báo cáo đo đủ thời gian"]
```

- **Đợt một — Lõi tin cậy và duyệt một nhịp:** Chặn lỗi rơi xuống bản dựng cũ và dọn bản dựng thừa. Bước duyệt kế hoạch tự nhận chế độ đề xuất khi không ghi đè, còn luồng làm nhanh bỏ vẽ sơ đồ thừa và lời hỏi chạy nhóm.
- **Đợt một — Lõi Rust, bản vẽ gọn và kiểm tra ngôn ngữ:** Toàn bộ bước duyệt chạy thẳng bằng lõi Rust. Bản vẽ nháp chỉ theo dõi tệp liên quan kèm chuẩn hóa xuống dòng, còn kiểm tra ngôn ngữ chỉ chạy một lần trong khoảng một phẩy mười sáu giây.
- **Đợt hai — Giảm lặp tài liệu và dọn hướng dẫn:** Thêm bản vẽ nháp gọn ở bước đặc tả kế thừa thẳng mã định danh sang báo cáo cuối. Giảm hơn bốn mươi phần trăm dung lượng hướng dẫn lặp mà vẫn giữ chuẩn trình bày tự nhiên và dọn hồ sơ kiến trúc.
- **Đợt hai — Gộp kiểm tra kế hoạch, siết lỗi và đo lường:** Sinh thẻ bằng lõi Rust nhanh hơn một trăm lần và gộp kiểm tra kế hoạch vào một lệnh. Chặn ngay vòng lặp phụ thuộc cùng lệnh kiểm thử đối phó theo mốc mới, và phục hồi đo thời gian chờ AI.
- **Đợt ba — Hoàn thiện chạy nhóm Swarm và mô phỏng:** Mở ngoại lệ bảo mật bốn lớp cho phép điều phối viên ghi tổng quan Swarm từ pha phân tích và bật cổng điều phối phụ trong năm mục. Bổ sung dòng lệnh đồ thị và nâng cấp bộ mô phỏng hàng đợi sáu luồng.

**Đã test gì:**
- Chạy trọn bộ bài kiểm thử lõi Rust (`cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q`) và rà soát tĩnh nghiêm ngặt (`cargo clippy --all-targets -- -D warnings`).
- Ba kiểm toán viên Swarm độc lập mức `ultra` (`g-p0-core`, `g-p1-docs-plan`, `g-p15-p2-hooks`) chạy lại 38 module pytest đối xứng Python↔Rust với bản chạy mới `bin/tdq-dispatch-darwin-arm64`, kèm kiểm thử tấn công bảo mật đường dẫn `plan.json` (symlink, `..`, vai trò worker), CRLF vs tệp nhị phân `\0`, vòng lặp `Cần:`, `Test:` giả, và đồng bộ 6 bề mặt.
- Chạy `agy plugin validate --strict plugins/tdq-workflow-agy`, `scripts/tdq_simulate_verify.py` (6 tầng cô lập `T1..T6`), `scripts/sync_plugin_scripts.py --check`, `scripts/token_budget.py --kiem`, `scripts/i18n_check.py`, `scripts/doc_lint.py`, `TDQ_LOG=0` trên 11 lệnh Rust + Python, và `tdq archify sync-master` + `tdq archify status --json`.
- Tái kiểm toàn bộ 5 phát hiện ở vòng QC 1 (`QC1.1..QC1.5`: `_norm` đường dẫn tuyệt đối, log lỗi đọc candidate, dọn 24 `.pyc` tồn đọng, rút gọn `handle_pre_tool_use_with_options` xuống 36 dòng, tách 2 câu dài trong `docs/kien-truc.md`) sau khi biên dịch lại bản `darwin-arm64`.

**Kết quả test:**
- Rust: `167` lib + `5` bin = `172 passed; 0 failed`; `cargo clippy --all-targets -- -D warnings`: `0` cảnh báo.
- Kiểm toán độc lập 3 cụm pytest (`ultra`): `292 + 418 + 306` = `1,016` ca passed (`+ 57 passed` `test_bench.py` chạy đơn lẻ), tái kiểm sau vòng sửa QC 1 đạt `83 passed in 5.16s` (`NORM_PARITY_OK`, `doc_lint docs/kien-truc.md = 0` lỗi, `PYC_COUNT = 0`).
- Đo tươi Before → After: `tdq_lsp.py check` giảm `5,174 ms` → `1,158 ms` (`-77.6%`, `1x doctor`, `6/8 ĐẠT`, `3/3 smoke`); `tdq plan --emit-cards --summary` giảm `687.9 ms` (`25.6 KB`) → `4.87 ms` (`990 B`, `141x` nhanh hơn); `tdq plan --check-all` = `76.62 ms`; `state approve`/`set plan_file` = `0` lần delegate Python (`rc != 20`); `domain-deep-workflow.md` giảm `7,558 B` → `4,124 B` (`-45.4%`), `tdq-deep/SKILL.md` giảm `6,221 B` → `4,056 B` (`-34.8%`), `AGENTS.md = 2,484 B`; AGY `timing show` phục hồi `api_request_seconds` (`54 min` tổng, `39 min` implement / `0s` unattributed) + `user_gate_seconds` (`2 min`) + `0` rò rỉ `role_telemetry`; `tdq bench simulate --mac-dinh --swarm-hooks` tính đúng `12/12` task (`123.0m` vs `273.0m`).
- Đóng gói & Cổng kiến trúc: `agy plugin validate --strict` PASS (`skills 5, agents 4, rules 11, hooks 3, mcpServers 3`), `tdq_simulate_verify.py` PASS `6/6` tầng (`5.755s`), `sync_plugin_scripts --check` `0` lệch, `diff -rq skills/ plugins/tdq-workflow-agy/skills/` `0` lệch, `i18n_check.py` tầng 1–2 (`53` file) `0` lỗi, `token_budget.py --kiem` `12/12` PASS, `TDQ_LOG=0` = `0 B` stderr trên `11/11` lệnh, Master Registry `123/123` `current` (`0` gaps, `0` spine errors).
- **QC PASS:** `11/11` DoD (`Q1..Q11`) + `QC-F1..F4` PASS (`docs/tdq/qc/2026-12-08-2113-optimize-analyze-spec-plan-p0-p2.md`).

**Đầu ra:**
- Lõi Rust (`hooks/rust/tdq-dispatch/src/{cli/{state_cmd,doc_lint_cmd,archify_status,ccr_hash,config_cmd,plan_cmd,finish_cmd,skill_cmd,timing_cmd},events/pre_tool_use}.rs`) + binary `bin/tdq-dispatch-darwin-arm64` & `plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64`
- 18 script Python đồng bộ `plugins/tdq-workflow-agy/scripts/` ↔ `scripts/` (`0` drift) + `plugins/tdq-workflow-agy/hooks.json` + `tdq-config.json`
- Luật, kỹ năng, mẫu, agent & công cụ: `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `skills/tdq-{deep,spec,plan}/**` ↔ `plugins/tdq-workflow-agy/skills/**`, `agents/tdq-explorer.md`, `docs/kien-truc.md`, `tools/patches/{agy_manifests,skills_and_agents}.py`, `scripts/skill_tokens.py`, `docs/tdq/token-budget.json` (+ 2 bản `defaults/`), Master Portal `docs/architecture/` (`123/123 current`)
- **Archify HTML:** `docs/tdq/reports/2026-12-08-2113-optimize-analyze-spec-plan-p0-p2.html` (kế thừa 8/8 `node_id` từ `preview-drilldown.json`)

**Giới hạn:**
- Lúc mở yêu cầu đã bỏ qua cổng LSP `init` (`--bo-qua-lsp`) vì sửa lỗi báo sai của chính công cụ kiểm tra ngôn ngữ là hạng mục `P0-5` trong yêu cầu này (sau khi sửa, `tdq_lsp.py check` đạt `6/8 ĐẠT` và `3/3 smoke` trong `1.16s`).
- Chỉ biên dịch mới bản chạy Rust cho `macOS arm64` trong kho mã; bản chạy `Windows x64` và `Linux x86_64 musl` chờ workflow CI 3-OS khi đẩy mã lên remote; chưa tự cài đè plugin toàn máy trước khi người dùng duyệt commit.
- `CHANGELOG.md` còn 5 câu dài `> 40` từ tồn tại từ `dev@eecd91cf` (ngoài phạm vi yêu cầu này); 2 bài kiểm thử đặc thù Windows trong `tests/test_install_agy_v2.py` không chạy trên macOS.

**Lệch spec chờ duyệt:** không có

**Git:** 9 commit triển khai theo từng cụm trên nhánh `feat/2026-12-08-2113-optimize-analyze-spec-plan-p0-p2` (cộng các thay đổi `T3.2` đồng bộ 6 bề mặt, QC1 fix, QC và báo cáo chưa commit — chờ người dùng duyệt `"commit"` hoặc `"chưa"`).

## Thời gian
Request `2026-12-08-2113-optimize-analyze-spec-plan-p0-p2` · lane full · opened at 2026-12-08T21:13:34+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| idle | 0s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| analyze | 16 min | 1 min [partial] | 3 min [partial] | — [unavailable] | 4 min [partial] | 12 min [partial] | 1 |
| spec | 39 min | 8s [partial] | 1 min [partial] | — [unavailable] | 1 min [partial] | 37 min [partial] | 1 |
| plan | 4 min | 3 min [partial] | 2 min [partial] | — [unavailable] | 3 min [partial] | 52s [partial] | 1 |
| implement | 39 min | 39 min [partial] | 5 min [partial] | — [unavailable] | 39 min [partial] | 0s [partial] | 1 |
| qc | 12 min | 11 min [partial] | 2 min [partial] | — [unavailable] | 12 min [partial] | 10s [partial] | 1 |
| report | 0s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| Total | 1h 49min | 54 min [partial] | 13 min [partial] | — [unavailable] | 59 min [partial] | 50 min [partial] |  |

Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
- api_request_seconds: missing_pairs,unreadable_or_uncertain_source
- tool_call_seconds: unreadable_or_uncertain_source
- background_job_seconds: schema_has_no_confirmed_lifecycle
- observed_union_seconds: missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
- unattributed_seconds: wall_minus_observed_union;missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
User gate wait (`ask_question`): 2 min

## Agent Role Telemetry

No agent role telemetry recorded yet.

## Thân PR (soạn sẵn)
**Tóm tắt:** Triển khai trọn bộ 3 đợt tối ưu (`P0-1`..`P2-1`) cho 3 pha `analyze`/`spec`/`plan` của TDQ Workflow trên lõi Rust, Python CLI, bộ luật/kỹ năng và Swarm hooks với mốc tương thích `2026-12-08-2113`. · **Trước/Sau:** `docs/tdq/reports/2026-12-08-2113-optimize-analyze-spec-plan-p0-p2.html` · **Đã kiểm:** `cargo test --locked` (`172 passed`), `cargo clippy --all-targets -- -D warnings` (`0` cảnh báo), 3 kiểm toán viên `ultra` (`1,016` pytest passed + vòng sửa QC1 `83 passed`), `agy plugin validate --strict`, `tdq_simulate_verify.py` (`6/6` PASS), `sync_plugin_scripts --check` (`0` drift), `token_budget.py --kiem` (`12/12`), Master Registry (`123/123 current`), `PYC_COUNT=0`. · **Rủi ro hồi quy:** Khóa chặt bằng mốc `OPT_V242_MOC = "2026-12-08-2113"`, kiểm thử đối xứng trực tiếp `tdq-dispatch cli` (`rc != 20`) và kiểm thử bảo mật đường dẫn 4 đoạn cho ngoại lệ Swarm `plan.json`.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-08-2113-optimize-analyze-spec-plan-p0-p2.manifest.json -->
<!-- manifest_digest: a9dcdf1e3f230f35ec12bdb8f4cbf452a7ffcb82dea9d7cc80e6cdcefd3f9e4d -->
<!-- tdq-archify-binding:end -->