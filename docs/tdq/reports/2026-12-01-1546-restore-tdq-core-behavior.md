# BÁO CÁO — Khôi phục Bộ lõi Hành vi TDQ Workflow (5 Trụ cột) Giữ Hiệu năng Cao

Ngày: 2026-12-01 · Mã yêu cầu: 2026-12-01-1546-restore-tdq-core-behavior (11 task tick đủ)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Bộ quy tắc và phanh tự động của quy trình làm việc đã được khôi phục đầy đủ năm trụ cột hành vi lõi mà vẫn giữ nguyên tốc độ nhanh. Giải pháp tách tài liệu chuyên sâu vào bốn tệp nạp đúng chặng, sửa rào hỏi đáp và vá bộ đếm dừng sớm trực tiếp trong lõi công cụ nhị phân. Nhờ vậy mọi bước phân tích, tra cứu, phỏng vấn và thi công liền mạch hoạt động ổn định trên cả ba hệ điều hành mà không phát sinh thêm chi phí.

**Trước request (trạng thái/flow):**
- Quy trình rút gọn làm rơi bước chuyển trạng thái phân tích, thiếu tuyên ngôn tra cứu mọi lúc và bỏ qua việc rà tài nguyên trước khi viết đặc tả.
- Hộp thoại hỏi người dùng bị cấm đoán cứng nhắc trong khi cảnh báo mềm khi hỏi giữa lúc thi công lại bị tắc thành mã chết.
- Bộ đếm dừng sớm không tự đặt lại khi tiếp tục làm và bỏ sót một số tình huống tiếp diễn khiến lượt thi công dễ bị cắt ngang.
- Gói phân phối thiếu công cụ ước lượng tiến độ, mẫu gộp nhánh bị thụt nhầm dòng và thiếu kiểm tra cấu trúc mục lộ trình cùng câu hỏi mở ở đặc tả mới.

**Sau request (trạng thái/flow):**
- **Chốt phân tích và tra cứu mọi lúc:** Khóa bước chuyển ngay sang phân tích sau khi khởi tạo yêu cầu và mở lại quyền tra cứu nhiều tầng xuyên suốt từ phân tích tới lập kế hoạch.
- **Tài liệu nạp đúng chặng và phỏng vấn hai tầng:** Gom hướng dẫn chuyên sâu vào bốn tệp gọn nhẹ chỉ nạp theo pha để không tốn ngữ cảnh cho việc nhỏ, hỗ trợ phỏng vấn tới hết điểm mơ hồ.
- **Thi công liền mạch và phanh siêu nhẹ:** Khôi phục luật chạy một mạch bốn ngoại lệ dừng, tự đặt lại bộ đếm dừng khi có thao tác tiếp diễn và phát thẳng cảnh báo hỏi trái pha.
- **Kiểm chuẩn đặc tả và gói công cụ đồng bộ:** Đóng gói lại công cụ ước lượng tiến độ, sửa mẫu gộp nhánh và bổ sung kiểm tra bảng lộ trình cùng mục câu hỏi mở trên cả hai lớp kiểm duyệt.
- **An toàn vai trò và biên dịch ba nền tảng:** Đóng khe hở tách hai trường vai trò khi nhận sự kiện, đồng bộ bộ đếm token, bản đồ kiến trúc và bộ nhị phân trên cả ba hệ điều hành.

```mermaid
flowchart LR
    U["Yêu cầu đầu vào"] --> G{"Nhỏ và đủ rõ?"}
    G -->|"Đủ rõ, không cần hỏi"| FP["Luồng nhanh một lượt (0 tốn thêm)"]
    G -->|"Còn mơ hồ hoặc quy mô lớn"| AN["Phân tích tài nguyên và tra cứu"]
    AN --> INT["Phỏng vấn hai tầng tới hết điểm mở"]
    INT --> SP["Đặc tả (vẫn tra cứu và kiểm bảng lộ trình)"]
    SP -->|"Duyệt đặc tả"| PL["Lập kế hoạch (mô phỏng tiến độ)"]
    PL -->|"Duyệt kế hoạch và chế độ"| IMP["Thi công liền mạch tới Báo cáo"]
    IMP -.->|"Hỏi trái pha giữa lúc làm"| ASK["Phát thẳng cảnh báo mềm vẫn chạy tiếp"]
```

**Kết quả & Tác động:**
- Quy trình phục hồi đủ năm trụ cột hành vi mà vẫn giữ tệp quy tắc luôn nạp gọn nhẹ dưới hai nghìn năm trăm byte và không làm tăng số điểm móc sự kiện.
- Toàn bộ kiểm tra tự động, bản đồ kiến trúc tổng thể và chứng nhận hai vòng của đội kiểm thử lẫn phản biện bảo mật đều đạt kết quả thông qua hoàn toàn.

---

**Đã test gì:**
- Kiểm tra ngân sách và đồng bộ cây kép (`tests/test_agy_v2_budget.py`, `tests/test_install_agy_v2.py`, `scripts/token_budget.py --kiem`, `scripts/sync_plugin_scripts.py --check`) cùng đối chiếu LF 1-1 trên `19/19` cặp `{skills,agents}/**`.
- Kiểm định linter đa tầng và parity `R19`: `scripts/tdq_meta_gate.py`, `scripts/doc_lint.py`, `scripts/i18n_check.py` (cả Rust CLI lẫn `TDQ_RUST_CLI=0`), `tests/test_doc_lint_r19.py`, `tests/test_rust_parity_doc_lint.py`, `tests/test_tdq_log_rust_cli.py`, và `tests/test_core_behavior_recovery.py`.
- Kiểm tra Rust và PoC đối kháng: `cargo clippy --all-targets -- -D warnings`, `cargo test --locked` trên Windows, Linux (`ubuntu-100-95`) và macOS (`mbair`), đối chiếu SHA-256/magic bytes/mode `100755`, PoC tách `agent_role` + `agent_type` trên `tdq-dispatch.exe`, PoC `[TDQ:ASK]` trực tiếp qua `PreToolUse` `injectSteps`, `tdq bench --help`, `tdq archify status --json`, và đo warm Windows `N=5`.
- Chạy `scripts/tdq_test.py smoke-e2e --changed`, trọn bộ `pytest -n 8 --dist=loadgroup --tb=short -q` (không xuất `TDQ_LOG=0`), `agy plugin validate --strict plugins/tdq-workflow-agy`, kiểm `0 .pyc` trước và sau `pytest`, cùng kiểm chứng `ultra` 2 vòng bởi `tdq-qc-tester` và `tdq-reviewer`.

**Kết quả test:**
- **QC Vòng 2 (tươi sau `QC1.1`–`QC1.2`, đạt 10/10 DoD `Q1`–`Q10` và `QC-F1`–`QC-F4`):**
- `tdq_meta_gate.py`: `PASS (4/4 checks, 0.28s)` (`doc_lint: 40 file(s) errors=0`, `i18n_check: 37 file(s) errors=0`, `token_budget: errors=0`, `git_co_author: errors=0`).
- `tdq_test.py smoke-e2e --changed`: `PASS` (`177 passed, 2801 deselected, 34 subtests passed`).
- Trọn bộ `pytest -n 8 --dist=loadgroup --tb=short -q` (không đặt `TDQ_LOG=0`, đo ở QC Vòng 2 `#60`): `2,972 passed, 6 skipped, 657 subtests passed in 169.51s`; riêng 4 suite cốt lõi chạy lại sau build là `25 passed in 5.99s`.
- `cargo clippy --all-targets -- -D warnings`: `0` cảnh báo; `cargo test --locked`: `119/119 passed` (`114` lib + `5` main) trên Windows, Linux và macOS; 3 binary OS khớp SHA-256 1-1 giữa `bin/` và `plugins/tdq-workflow-agy/bin/`:
  - `tdq-dispatch.exe`: `3,585,024 B`, magic `4d5a9000`, SHA-256 `609196567a198e16c1eacd310bbf4015c6d9a0f6247e58c493d34afdabd15302`
  - `tdq-dispatch-linux-x86_64`: `4,036,304 B`, magic `7f454c46`, SHA-256 `cf809116e5616e7b67a4fe095fdba3efea06e17a09980886881d50011616287d` (`100755`)
  - `tdq-dispatch-darwin-arm64`: `3,169,488 B`, magic `cffaedfe`, SHA-256 `79165353074ae8bf220caf4d3183eab18445ffc85f243b9e9ddff0ecc7ab1c30` (`100755`)
- Ngân sách, lint, sync & portal: `AGENTS.md = 2,463 B` (`0` CRLF), Always-on `= 3,538 B`; `token_budget.py --kiem` `checked=10 findings=0` (cả Rust lẫn `TDQ_RUST_CLI=0`, 3 lock khớp SHA-256 `cbd7390a...`); `sync_plugin_scripts.py --check` `0 drift`; `doc_lint.py` `0` lỗi (`26` file plugin); `i18n_check.py` `0` lỗi trên `29` tệp mới/sửa; `docs/architecture/index.html = 246,969 B` (`status="current"`, `required=123 covered=123`, `coverage_gaps=[]`, `spine_errors=[]`); warm Windows `N=5` đo `40.76 ms` ở QC Vòng 2 `#60` (tích hợp đo lại `7.49 ms`, đều `<= 45 ms`); `agy plugin validate --strict plugins/tdq-workflow-agy` `Validation passed` (`version "2.1.0"`, `5` skills, `4` agents, `11` rules, `3` hooks, `3` mcpServers); `0 .pyc` & `0 __pycache__`.
- QC độc lập `ultra`: `redteam-reviewer` (`CONCLUSION: PASS`, `#58`) và `qc-tester` (`VERDICT: PASS`, `#60`) đều ký đạt sau vòng sửa `QC1.1`–`QC1.2`.

**Đầu ra:**
- Luật & tài liệu quy trình: `plugins/tdq-workflow-agy/rules/{AGENTS,domain-deep-workflow,domain-mcp-first}.md`, 4 tệp `plugins/tdq-workflow-agy/skills/tdq-deep/references/{analyze-research,interview,build-quality,governance-addons}.md`, `soul.md`, 4 bộ `SKILL.md` & template, `agents/{tdq-explorer,tdq-reviewer}.md`, `plugin.json`, `hooks.json`, `manifest.json`, `tools/patches/agy_manifests.py`, và bản mirror LF 1-1 tại `skills/` & `agents/`.
- Python & Rust: `plugins/tdq-workflow-agy/scripts/{doc_lint,tdq_bench}.py` (synced `scripts/`), `scripts/i18n_check.py`, `hooks/rust/tdq-dispatch/src/{protocol,storage}.rs`, `cli/{doc_lint_cmd,mod,passthrough,scanners}.rs`, `events/{post_tool_use,pre_invocation,pre_tool_use,session_start,stop_streak,user_prompt_submit}.rs`, cùng 3 binary `bin/tdq-dispatch*` & `plugins/tdq-workflow-agy/bin/tdq-dispatch*`.
- Ngân sách, bản đồ & test: 3 bản `token-budget.json`, `docs/tdq/models/registry/` & `docs/architecture/`, `tests/{test_doc_lint_r19,test_core_behavior_recovery,test_tdq_log_rust_cli,test_rust_parity_doc_lint}.py`.
- Hồ sơ TDQ: `docs/tdq/spec/2026-12-01-1546-restore-tdq-core-behavior.md` (+ `-preview.html`), `docs/tdq/plan/2026-12-01-1546-restore-tdq-core-behavior.md`, `docs/tdq/qc/2026-12-01-1546-restore-tdq-core-behavior.md`, `docs/tdq/reports/2026-12-01-1546-restore-tdq-core-behavior.md` · **Archify HTML:** `docs/tdq/reports/2026-12-01-1546-restore-tdq-core-behavior.html`.

**Giới hạn:**
- `master.model.json` `required_globs` đếm thực tế `123/123` tệp lõi (thay vì `124/124` như ghi chú văn bản spec) và giữ `coverage_gaps = []`, `spine_errors = []`.
- Khi chạy `scripts/i18n_check.py` quét toàn bộ thư mục gốc plugin (`30` tệp), còn `1` dòng tiếng Việt có sẵn trên `dev` ở tệp không chạm trong đợt này (`plugins/tdq-workflow-agy/skills/tdq-spec/references/archify-ba.md:32`), trong khi toàn bộ `29/29` tệp còn lại và `tdq_meta_gate.py` đều đạt `0` lỗi (`PASS 4/4`).
- Các thay đổi sau Wave 2 đang ở working tree chưa commit trên `feat/restore-tdq-core-behavior`, chờ duyệt Commit Gate.

**Lệch spec chờ duyệt:**
- Không có (`no spec deviation recorded`).

**Git:**
- Nhánh: `feat/restore-tdq-core-behavior` (gốc `dev`) · Hiện trạng: `7` commit checkpoint cục bộ (`029721e4`..`3f942f24`) + phần cập nhật sau Wave 2 ở working tree chưa commit.
- Không `Co-Authored-By:`, chưa `git push`, và giữ nguyên phiên bản plugin `"2.1.0"`.

## Thời gian

Request `2026-12-01-1546-restore-tdq-core-behavior` · lane full · opened at 2026-12-01T15:47:36+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| idle | 0s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| analyze | 37s | — [partial] | 25s [partial] | — [unavailable] | 25s [partial] | 12s [partial] | 1 |
| spec | 1h 13min | — [partial] | 4 min [partial] | — [unavailable] | 4 min [partial] | 1h 08min [partial] | 1 |
| plan | 5h 03min | — [partial] | 38s [partial] | — [unavailable] | 38s [partial] | 5h 02min [partial] | 1 |
| implement | 60 min | — [partial] | 5 min [partial] | — [unavailable] | 5 min [partial] | 55 min [partial] | 1 |
| qc | 40 min | — [partial] | 2 min [partial] | — [unavailable] | 2 min [partial] | 38 min [partial] | 1 |
| report | 1s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| Total | 7h 57min | — [partial] | 12 min [partial] | — [unavailable] | 12 min [partial] | 7h 44min [partial] |  |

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

- **Tóm tắt:** Khôi phục năm trụ cột hành vi cốt lõi của TDQ Workflow (`Ambiguity Gate`, `Research Anytime`, phỏng vấn hai tầng, thi công E2E một mạch và chuẩn `TDQ:GON`) mà vẫn giữ `AGENTS.md = 2,463 B` LF, Always-on `= 3,538 B`, `5` skills, `4` agents và `5` hook entries / `3` events (`version "2.1.0"`). · **Trước/Sau:** [docs/tdq/reports/2026-12-01-1546-restore-tdq-core-behavior.html](docs/tdq/reports/2026-12-01-1546-restore-tdq-core-behavior.html) · **Đã kiểm:** `tdq_meta_gate.py` `PASS (4/4)`, `smoke-e2e --changed` `177 passed`, `pytest -n 8` `2,972 passed, 6 skipped` (QC Vòng 2), `cargo clippy` `0` cảnh báo, `cargo test --locked` `119/119` trên 3 OS, `agy plugin validate --strict` PASS (`0 .pyc`), `tdq archify status` `current` (`123/123`). · **Rủi ro hồi quy:** Khóa bởi `tests/test_core_behavior_recovery.py`, `tests/test_doc_lint_r19.py`, `tests/test_rust_parity_doc_lint.py`, `tests/test_tdq_log_rust_cli.py`, và 119 Rust unit tests.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-01-1546-restore-tdq-core-behavior.manifest.json -->
<!-- manifest_digest: 15e0c3abb1ece465ab6c6f9b79b7529aa4833e20f46b9a4ec974769a1244bd7a -->
<!-- tdq-archify-binding:end -->