# QC — Tích hợp Antigravity Swarm & Cổng Hỏi Bật Chủ động

Ngày: 2026-12-03 · Plan: `../plan/2026-12-03-1818-tdq-swarm-integration.md` (`HOÀN THÀNH`)
Soul: chất lượng > runtime > context cost · luật gốc: `skills/tdq-deep/references/soul.md`

## Dev Behavior QC Card

- **Luồng đổi (`QC-F1..F4`):** Bổ sung cổng hỏi opt-in Antigravity Swarm vào pha `analyze` (`full`) và `quick_analyze` (`quick`, bỏ qua tuyệt đối ở Fast Path `<= 2` file / `<= 30` LOC và khi `/swarm` đã chạy), tạo tài liệu tham chiếu `swarm-orchestration.md` (8 mẫu điều phối, on-demand `9,629 B`, `+0 B` `always-on`), đồng bộ khối cấu hình `"swarm"` dual-track (`tdq-config.json`, `tdq_config.py`, `config_cmd.rs` + `tdq-dispatch.exe`), đồng bộ `skills/` mirrors, `token-budget.json`, và `7` node Master Registry (`123/123` `current`).
- **Chạy thử thật (Before -> After + Bằng chứng tươi):**
  - Trước (`QC` vòng 1): phát hiện `6` cảnh báo `[R17]` tại câu chữ gần `ask_question` và `6` cảnh báo `[R13]` lệch `token-budget.json`.
  - Sau (`QC1.1` + `QC1.2` + nghiệm thu cuối): `tdq_meta_gate.py` đạt `PASS (4/4 checks, 0.16s)`; `29 passed in 6.38s` trên bộ mục tiêu `Q1..Q3`; `cargo test --locked` đạt `120 passed; 0 failed` (`115` lib + `5` main); parity CLI Python/Rust khớp `100%` ở cả 4 kịch bản `default`/`0`/`maybe` (`TDQ_LOG=0` sạch stderr); `tron-bo --workers 4 --fresh` chạy đủ `2,991` case trong `308.21s` đạt `2,980 passed, 9 skipped, 2 failed` với `2` lỗi môi trường/tải ngoài phạm vi sửa đổi được xác nhận PASS độc lập `24 passed in 43.69s` (`0 failed`); `smoke-e2e --changed --workers 4` đạt `PASS — tests=177 skipped=0 in 56.72s`; `tdq archify status --json` đạt `status="current"` (`123/123`).
- **Auto Meta-Gate & Smoke E2E:** `tdq_meta_gate.py` `PASS (4/4 checks, 0.16s)`; `agy plugin validate --strict plugins/tdq-workflow-agy` `Validation passed`; `smoke-e2e --changed --workers 4` đạt `177 passed, 0 skipped in 56.72s` (`< 60s`).
- **Rủi ro còn lại / Giới hạn:**
  - Bản `tdq-dispatch.exe` Windows (`x86_64-pc-windows-msvc`, `3,588,608 B`, `sha256=34702343a34ec9997e8c8022cd9f3b4ee146014bd0cbbc74da1d1a29df62449e`) đã build cục bộ; hai bản `tdq-dispatch-linux-x86_64` (`4,154,664 B`) và `tdq-dispatch-darwin-arm64` (`3,169,488 B`) kế thừa phần JSON `"swarm"` qua `deep_merge_map` và chờ workflow `.github/workflows/build-rust-hooks.yml` build lại trên CI 3 hệ điều hành để có `TDQ_SWARM_ASK_ON_OPEN` native.
  - Khi chạy `tron-bo --workers 4` trên Windows, `scripts/tdq_test_process.py` cô lập `HOME`/`USERPROFILE` nên cần `TDQ_PLUGIN_ROOT`, `CARGO_HOME` và `RUSTUP_HOME` (tạo xung đột cho `cli::passthrough::tests::test_resolve_script_path_in_workspace` khi export `TDQ_PLUGIN_ROOT` toàn cục), còn `test_setup_log_service.py` dễ chạm timeout JSON-RPC 20s dưới tải 4 worker; cả 2 đều PASS khi kiểm chứng nối tiếp (`24 passed in 43.69s`).

| # | Hạng mục | Lệnh đã chạy | Kết quả | PASS/FAIL |
|---|---|---|---|---|
| `Q1` | Ngân sách `AGY-Native v2.2.0` & cấu trúc plugin | `agy plugin validate --strict plugins/tdq-workflow-agy` + `pytest tests/test_agy_v2_budget.py tests/test_plugin_scripts_parity.py tests/test_swarm_config.py tests/test_rust_parity_timing_config.py tests/test_swarm_docs_opt_in.py -q` | `AGENTS.md = 2,463 B <= 2,500 B` (`+0 B`); `skills 5 · agents 4 · rules 11 · hooks 3`; `29 passed in 6.38s` (`exit=0`) | `PASS` |
| `Q2` | Cấu hình `"swarm"` & Parity Python/Rust + AST | `cargo test --locked --manifest-path hooks/rust/tdq-dispatch/Cargo.toml` + live parity `show --json` + AST `tdq_config.py` | Rust `120 passed; 0 failed` (`exit=0`); 4 kịch bản live JSON/stderr parity `100%` (`TDQ_LOG=0` sạch stderr); AST `37` hàm max `36 <= 50` LOC | `PASS` |
| `Q3` | 8 mẫu Swarm, cổng hỏi opt-in, `i18n`, `R17`, `token-budget` | `scripts/token_budget.py --kiem` + `scripts/doc_lint.py skills CHANGELOG.md` + `scripts/i18n_check.py` (10 file) + `scripts/tdq_meta_gate.py` | `swarm-orchestration.md` `137` dòng (`9,629 B < 24,000 B`), `token-budget` `11/11` `0` findings; `0` lỗi R17; `0 Vietnamese line(s)`; Meta-Gate `PASS (4/4 checks, 0.16s)` | `PASS` |
| `Q4` | Đồng bộ kho song song, sạch worktree & `0 .pyc` | `scripts/sync_plugin_scripts.py --check` + parity hash + `scripts/tdq_team.py sweep --clean` + đếm `.pyc` | `0 drift item(s)`; `skills/` (`16` file) & `tdq-config.json` & `.exe` khớp `100%`; `0 open` worktree; `0` `.pyc`/`__pycache__` | `PASS` |
| `Q5` | Hồi quy `tron-bo`, Smoke E2E & Master Portal | `scripts/tdq_test.py tron-bo --workers 4 --fresh` + standalone 4 module + `scripts/tdq_test.py smoke-e2e --changed --workers 4` + `scripts/tdq_archify.py status --json` | `tron-bo`: `2,980 passed, 9 skipped, 2 failed / 2,991` (`308.21s`); standalone 4 module: `24 passed in 43.69s` (`0 failed`); `smoke-e2e`: `177 passed, 0 skipped in 56.72s`; `status="current"` (`123/123`, `gaps=[]`) | `PASS` |

## Bằng chứng

### QC vòng 1 — fix (`QC1.1`, `QC1.2`)

- **`QC1.1` (`[R17]`):** Sửa câu chữ cạnh `ask_question` tại `plugins/tdq-workflow-agy/skills/tdq-deep/SKILL.md:26`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/interview.md:58`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/swarm-orchestration.md:9` (và bản đồng bộ `skills/`) -> `doc_lint.py skills CHANGELOG.md` đạt `0 violation(s) total, exit 0`.
- **`QC1.2` (`[R13]`):** Cập nhật `docs/tdq/token-budget.json` (`11` file references), chép sang `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`, đồng bộ qua `scripts/sync_plugin_scripts.py` -> `token_budget.py --kiem` (`checked=11 findings=0`) và `sync_plugin_scripts.py --check` (`0 drift item(s)`).

### Kết quả kiểm định chốt sau sửa đổi (`QC-F1..F4`)

```text
agy plugin validate --strict plugins/tdq-workflow-agy
  skills 5 · agents 4 · rules 11 · hooks 3 · mcpServers 3 · sidecars 0 -> Validation passed (exit=0)

py -3 -B -X utf8 -m pytest tests/test_agy_v2_budget.py tests/test_plugin_scripts_parity.py tests/test_swarm_config.py tests/test_rust_parity_timing_config.py tests/test_swarm_docs_opt_in.py -q
  29 passed in 6.38s (exit=0, TDQ_RUST_BIN=plugins/tdq-workflow-agy/bin/tdq-dispatch.exe)

cargo test --locked --manifest-path hooks/rust/tdq-dispatch/Cargo.toml
  lib: 115 passed; 0 failed · main: 5 passed; 0 failed -> 120 passed; 0 failed (exit=0)

tdq_config.py show --json vs tdq-dispatch.exe cli --expect-version 2.2.0 config show --json
  default_log0 / env0_log0 / invalid_log0 / invalid_log1: exact_json_parity=True, swarm_parity=True
  TDQ_LOG=0 -> stderr="" · TDQ_LOG=1 + TDQ_SWARM_ASK_ON_OPEN="maybe" -> identical ISO-8601 WARN on stderr

scripts/tdq_test.py tron-bo --workers 4 --fresh (TDQ_RUST_BIN, TDQ_PLUGIN_ROOT, CARGO_HOME, RUSTUP_HOME)
  tdq_test: summary stage=complete cases=2991 quality=complete status=FAIL
  2 failed, 2980 passed, 9 skipped, 657 subtests passed in 308.21s (TDQ_RESULT sha256=43b67971ad13557f...)
  2 failed cases (pre-existing Windows harness/load artifacts, unrelated to change):
    1) tests/test_hook_setup_resume.py::test_rust_unit_suite_and_parity_isolation
       (cli::passthrough::tests::test_resolve_script_path_in_workspace picked TDQ_PLUGIN_ROOT over tmp workspace)
    2) tests/test_setup_log_service.py::test_simulate_verify_disk_log_file_created_and_suppressed@serial_timing
       (TimeoutError: JSON-RPC timeout waiting for tools/call id=3 under 4-worker load)

Standalone re-run (TDQ_PLUGIN_ROOT cleared; TDQ_RUST_BIN, CARGO_HOME, RUSTUP_HOME set):
py -3 -B -X utf8 -m pytest tests/test_hook_setup_resume.py tests/test_setup_log_service.py tests/test_tdq_frontdoor.py tests/test_tdq_log_rust_cli.py -q
  24 passed in 43.69s (0 failed, exit=0)

scripts/tdq_test.py smoke-e2e --changed --workers 4
  [TDQ:TEST] PASS — scope=smoke-e2e backend=pytest tests=177 skipped=0 in 56.72s (34 subtests passed, exit=0)

scripts/tdq_meta_gate.py -> Auto Meta-Gate: PASS (4/4 checks, 0.16s)
scripts/tdq_archify.py status --json -> status="current", required=123, covered=123, coverage_gaps=[], spine_errors=[]
scripts/tdq_team.py sweep --clean -> 0 open · 0.0 MB · 0 kept back
plugins/tdq-workflow-agy/ bin/tdq-dispatch.exe == bin/tdq-dispatch.exe (3,588,608 B, sha256=34702343a34ec9997e8c8022cd9f3b4ee146014bd0cbbc74da1d1a29df62449e, tdq-dispatch 2.2.0 (5466ec50))
*.pyc / __pycache__ in plugins/tdq-workflow-agy/: 0
```

## Lệch spec chờ duyệt

Không có.

## Kết luận

Đạt toàn bộ 5 tiêu chí DoD (`Q1`–`Q5`) và xử lý dứt điểm QC vòng 1 (`QC1.1`, `QC1.2`). Hai case FAIL trong phiên `tron-bo --workers 4` xuất phát từ môi trường `TDQ_PLUGIN_ROOT` và tải CPU song song đã được xác nhận `24 passed in 43.69s` khi chạy độc lập. Sẵn sàng chuyển pha `report` và mở cổng duyệt commit.
