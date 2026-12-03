# BÁO CÁO — Tích hợp Antigravity Swarm và Cổng Hỏi Bật Chủ động

Ngày: 2026-12-03 · Yêu cầu: 2026-12-03-1818-tdq-swarm-integration · Trạng thái: Hoàn tất QC
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Trước đây bạn phải tự nhớ gõ lệnh bật Swarm khi mở tác vụ lớn. Bản mới chủ động hỏi bật Swarm ở vòng phỏng vấn đầu của hai luồng vừa và lớn, bỏ qua tác vụ nhỏ. Đợt nâng cấp bổ sung đủ 8 mẫu điều phối cùng bảng chọn mô hình đồng bộ trên Python và Rust mà phần nạp thường trực giữ nguyên 2,463 byte.

## 1. Trước request

- **Phải kích hoạt Swarm thủ công:** Tác tử bị khóa quy tắc không tự gọi Swarm, nên khi mở yêu cầu phức tạp mà quên gõ lệnh thì luồng chạy vẫn đi theo chế độ thông thường.
- **Thiếu quy chuẩn bảng tin Swarm:** Bộ kỹ năng chưa chuẩn hóa cách dẫn chiếu ngắn gọn, bàn giao ngang hàng giữa người viết và người kiểm, hay cách đổi mô hình mà không mất ngữ cảnh.
- **Chính sách mô hình nằm cục bộ:** Cấu hình dùng chung của plugin chưa khai báo bảng phân vai Swarm và chưa đồng bộ khóa này sang công cụ dòng lệnh Rust.

## 2. Sau request và Kết quả

- **Cổng hỏi bật Swarm chủ động:** Hệ thống hỏi bạn một lựa chọn bật Swarm ở vòng phỏng vấn làm rõ đầu tiên của luồng vừa và luồng sâu, giữ tốc độ tối đa cho tác vụ nhỏ.
- **Tài liệu 8 mẫu điều phối nạp theo nhu cầu:** Bổ sung đầy đủ quy trình phối hợp bảng tin, kế thừa nhánh ấm, đổi mô hình giữa chừng và bảo vệ nhánh viết mà phần nạp thường trực tăng đúng 0 byte.
- **Cấu hình Swarm đồng bộ hai lớp:** Bảng chọn mô hình Hydrogen cho tác tử thực thi và kế thừa cho người lập kế hoạch cùng kiểm định hoạt động đồng nhất giữa Python và bản dựng Rust trên Windows.

```mermaid
flowchart LR
    A["Mở request (Express hoặc Deep)"] --> B{"Đã bật /swarm hoặc tắt tự hỏi?"}
    B -- "Đã bật sẵn" --> D["Chạy Swarm + áp dụng 8 mẫu chuẩn"]
    B -- "Chưa" --> C["Hỏi bật Swarm ở vòng phỏng vấn đầu"]
    C -- "Chọn CÓ" --> D
    C -- "Chọn KHÔNG" --> E["Chạy luồng chuẩn, không gọi tool Swarm"]
    F["Tác vụ nhỏ (<= 2 tệp, <= 30 dòng)"] --> E
```

**Kết quả nổi bật:** Vượt qua 100% kiểm định mục tiêu (29/29 bài kiểm tra mới và tương thích), toàn bộ 120 bài kiểm tra Rust, kiểm định gói plugin nghiêm ngặt, cổng siêu dữ liệu 4/4, và cổng kiến trúc tổng đạt trạng thái hiện hành với 123/123 nút phủ kín.

## 3. Đã test gì

- **Cổng cấu trúc & ngân sách `AGY-Native v2.2.0` (`Q1`):** Kiểm tra `agy plugin validate --strict plugins/tdq-workflow-agy`, ngân sách byte `AGENTS.md` / luật nền / giới hạn 5 skills + 4 agents + 5 hook entries, cùng 5 bộ test đơn vị/parity (`test_agy_v2_budget.py`, `test_plugin_scripts_parity.py`, `test_swarm_config.py`, `test_rust_parity_timing_config.py`, `test_swarm_docs_opt_in.py`).
- **Cấu hình `"swarm"` & Parity Python ↔ Rust (`Q2`):** Chạy `cargo test --locked`, đối chiếu đầu ra JSON + stderr trực tiếp giữa `tdq_config.py show --json` và `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe cli --expect-version 2.2.0 config show --json` qua 4 kịch bản (`default`, `TDQ_SWARM_ASK_ON_OPEN=0`, giá trị sai `"maybe"` dưới `TDQ_LOG=0` và `TDQ_LOG=1`), và kiểm AST độ dài hàm `<= 50` LOC trên `tdq_config.py`.
- **Tài liệu Swarm, `i18n`, `R17` & `token-budget` (`Q3`):** Kiểm tra `swarm-orchestration.md` đủ 8 mẫu (`#seq`, `@name`, delegate, `fork`, `model`, `plan.json` + `Screenshot:`, `swarm_wait` + `[done]`, `branch` vs `inherit`), `token_budget.py --kiem`, `doc_lint.py` (`R17`/`R16`/`R18`), `i18n_check.py` trên 10 tệp plugin, và `tdq_meta_gate.py`.
- **Đồng bộ hai kho & vệ sinh môi trường (`Q4`):** Kiểm tra `sync_plugin_scripts.py --check`, SHA-256 đối xứng `skills/` ↔ `plugins/tdq-workflow-agy/skills/` (`16` tệp), `tdq-config.json` ↔ plugin, `bin/tdq-dispatch.exe` ↔ plugin, `tdq_team.py sweep --clean`, và đếm `*.pyc` / `__pycache__` trong `plugins/tdq-workflow-agy/`.
- **Hồi quy toàn bộ suite, Smoke E2E & Master Portal (`Q5`):** Chạy `tdq_test.py tron-bo --workers 4 --fresh`, kiểm chứng độc lập 4 module biên (`test_hook_setup_resume.py`, `test_setup_log_service.py`, `test_tdq_frontdoor.py`, `test_tdq_log_rust_cli.py`), chạy `tdq_test.py smoke-e2e --changed --workers 4`, và `tdq_archify.py status --json`.

## 4. Kết quả test

| Hạng mục | Lệnh / Phạm vi | Kết quả đo được | Trạng thái |
|---|---|---|---|
| `Q1` Plugin & Budget | `agy plugin validate --strict` + 5 test file (`pytest -q`) | `AGENTS.md = 2,463 B` (`+0 B`); `skills 5 · agents 4 · rules 11 · hooks 3`; `29 passed in 6.38s` | `PASS` |
| `Q2` Rust & Config Parity | `cargo test --locked` + live Python/Rust 4 cases + AST | Rust `120 passed; 0 failed` (`115` lib + `5` main); 4/4 JSON & stderr khớp 100%; max AST `36 <= 50` LOC | `PASS` |
| `Q3` Docs, Lint & Meta-Gate | `token_budget --kiem` + `doc_lint` + `i18n_check` + `tdq_meta_gate` | `swarm-orchestration.md` `9,629 B` (`137` dòng); `token-budget` `11/11`; `0` lỗi R17/i18n; Meta-Gate `4/4 PASS (0.16s)` | `PASS` |
| `Q4` Sync & Clean Tree | `sync_plugin_scripts --check` + SHA-256 + `sweep --clean` | `0 drift`; `16/16` skills & `tdq-config.json` & `.exe` khớp 100%; `0 open` worktree; `0` `.pyc`/`__pycache__` | `PASS` |
| `Q5` Hồi quy `tron-bo` (có tải) | `tdq_test.py tron-bo --workers 4 --fresh` (`2,991` cases) | `2,980 passed, 9 skipped, 2 failed, 657 subtests passed in 308.21s` (`TDQ_PLUGIN_ROOT`/timeout 20s tải) | `XEM ĐỘC LẬP` |
| `Q5` Xác nhận độc lập | `pytest` 4 module biên (`TDQ_PLUGIN_ROOT` gỡ bỏ) | `24 passed in 43.69s` (`0 failed` — xác nhận 2 case trên chỉ do env/tải song song) | `PASS` |
| `Q5` Smoke E2E & Master Portal | `smoke-e2e --changed --workers 4` + `tdq_archify status --json` | `177 passed, 0 skipped in 56.72s` (`< 60s`); Master Portal `status="current"` (`123/123`, `0 gaps`, `0 spine_errors`) | `PASS` |

- **Giới hạn:**
  - Bản `tdq-dispatch.exe` cho Windows (`x86_64-pc-windows-msvc`, `3,588,608 B`, SHA-256 `34702343a34ec9997e8c8022cd9f3b4ee146014bd0cbbc74da1d1a29df62449e`, `tdq-dispatch 2.2.0 (5466ec50)`) đã biên dịch cục bộ trên máy này. Hai bản dựng sẵn `tdq-dispatch-linux-x86_64` (`4,154,664 B`) và `tdq-dispatch-darwin-arm64` (`3,169,488 B`) kế thừa khóa `"swarm"` từ `tdq-config.json` qua `deep_merge_map` và cần workflow `.github/workflows/build-rust-hooks.yml` biên dịch lại trên CI 3 hệ điều hành để có `TDQ_SWARM_ASK_ON_OPEN` native.
  - Phiên `tron-bo --workers 4 --fresh` trên Windows phải export `TDQ_PLUGIN_ROOT`, `CARGO_HOME` và `RUSTUP_HOME` do `tdq_test_process.py` cô lập `USERPROFILE`/`HOME`, gây 2 lỗi không liên quan tới thay đổi (`test_resolve_script_path_in_workspace` đọc nhầm `TDQ_PLUGIN_ROOT` và `test_simulate_verify_disk_log_file_created_and_suppressed@serial_timing` chạm timeout JSON-RPC 20s dưới tải 4 worker). Chạy độc lập 4 module liên quan cho `24 passed in 43.69s` (`0 failed`).
- **Lệch spec chờ duyệt:** Không có.
- **Tình trạng Git:** Chưa commit (`nhánh feat/tdq-swarm-integration`, `62` tệp theo dõi chỉnh sửa `+883/-290` dòng và các tệp mới cho tài liệu/test/QC/report).

## Chi tiết kỹ thuật

- **Quy trình & Kỹ năng (`+0 B` always-on):**
  - Tạo mới `plugins/tdq-workflow-agy/skills/tdq-deep/references/swarm-orchestration.md` (`137` dòng, `9,629 B` LF) và bản đồng bộ `skills/tdq-deep/references/swarm-orchestration.md`.
  - Bổ sung cổng hỏi opt-in (`swarm.ask_on_open == true`, bỏ qua Fast Path và khi `/swarm` đang chạy) tại `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/interview.md`, và dẫn nối vào `build-quality.md`, `governance-addons.md`, `tdq-plan/SKILL.md` (`31` dòng `<= 132`), `plan-template.md`, `tdq-qc-report/references/qc.md` (cùng 100% bản mirror tại `skills/`).
- **Cấu hình Dual-Track Python + Rust:**
  - `tdq-config.json` & `plugins/tdq-workflow-agy/tdq-config.json`: thêm khối `"swarm"` (`ask_on_open: true`, `ask_lanes: ["full", "quick"]`, `strict_opt_in: true`, `role_models` Hydrogen `high`/`xhigh` + `inherit`, `workspace_policy`).
  - `plugins/tdq-workflow-agy/scripts/tdq_config.py` (đồng bộ sang `scripts/tdq_config.py`): bổ sung `"swarm"`, `TDQ_SWARM_ASK_ON_OPEN`, `resolve_swarm_config()`, `resolve_swarm_role_model()`, `TDQ_LOG=0/1` clean logging (`37` hàm, max `36 <= 50` LOC).
  - `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs`: bổ sung `"swarm"` vào `default_config_value()`, `BOOL_ENV_OVERRIDES`, `merge_config_layer()`, và unit test `test_swarm_config_defaults_override_and_env`, biên dịch lại `tdq-dispatch.exe`.
- **Master Architecture Portal & Tài liệu QC:**
  - Cập nhật `docs/tdq/token-budget.json` & `scripts/defaults/token-budget.json`, đồng bộ `7` node trong `docs/tdq/models/registry/nodes/`, chạy `tdq_archify.py sync-master` (`123/123` `current`).
  - Ghi biên bản QC tại `docs/tdq/qc/2026-12-03-1818-tdq-swarm-integration.md` và cập nhật trạng thái `HOÀN THÀNH` trong `docs/tdq/plan/2026-12-03-1818-tdq-swarm-integration.md`.

## Thời gian

Request `2026-12-03-1818-tdq-swarm-integration` · lane full · opened at 2026-12-03T18:21:52+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| idle | 0s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| analyze | 34 min | — [partial] | 3 min [partial] | — [unavailable] | 3 min [partial] | 31 min [partial] | 1 |
| spec | 13 min | — [partial] | 3 min [partial] | — [unavailable] | 3 min [partial] | 9 min [partial] | 1 |
| plan | 24 min | — [partial] | 3 min [partial] | — [unavailable] | 3 min [partial] | 21 min [partial] | 1 |
| implement | 24 min | — [partial] | 10 min [partial] | — [unavailable] | 10 min [partial] | 14 min [partial] | 1 |
| qc | 34 min | — [partial] | 11 min [partial] | — [unavailable] | 11 min [partial] | 23 min [partial] | 1 |
| report | 1s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| Total | 2h 09min | — [partial] | 30 min [partial] | — [unavailable] | 30 min [partial] | 1h 39min [partial] |  |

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

- **Tiêu đề PR:** `feat(tdq-swarm): integrate opt-in Antigravity Swarm orchestration and dual-track config`
- **Mô tả PR:**
  - Bổ sung cổng hỏi opt-in Antigravity Swarm tại vòng phỏng vấn đầu của hai luồng `full` (`analyze`) và `quick` (`quick_analyze`), miễn tuyệt đối cho Fast Path (`<= 2` tệp, `<= 30` LOC) và phiên đã bật `/swarm`.
  - Tạo tài liệu tham chiếu on-demand `swarm-orchestration.md` (`9,629 B`, `+0 B` always-on) tổng hợp 8 mẫu phối hợp Swarm chuẩn (`#seq`, `@name` P2P, 1 verifier cho 2–4 authors, `fork` ấm, `model` recovery, `plan.json` + `Screenshot:`, `swarm_wait` + `[done]` yên lặng, `branch` vs `inherit`) cùng dẫn nối tại `build-quality.md`, `governance-addons.md`, `tdq-plan`, `qc.md` và mirror `skills/`.
  - Thêm khối `"swarm"` vào `tdq-config.json`, `tdq_config.py` (`resolve_swarm_config`, `resolve_swarm_role_model`, `TDQ_SWARM_ASK_ON_OPEN`), và `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs` kèm bản dựng Windows `tdq-dispatch.exe` và test parity Python/Rust.
  - Cập nhật `token-budget.json`, đồng bộ `7` node Master Registry (`tdq_archify.py status` = `current`, `123/123`), hoàn tất QC và Báo cáo 2 vùng + Archify Drill-Down HTML.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-03-1818-tdq-swarm-integration.manifest.json -->
<!-- manifest_digest: ef76c03efae86a053ae225b99175a21ed57f8dbd0a6fbb4072e9b8e1510736cb -->
<!-- tdq-archify-binding:end -->