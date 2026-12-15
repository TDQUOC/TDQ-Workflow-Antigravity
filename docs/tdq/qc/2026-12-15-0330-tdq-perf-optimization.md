# QC — Tối ưu hiệu năng TDQ Workflow giữ nguyên chuẩn & chất lượng

Ngày: 2026-12-15 · Plan: ../plan/2026-12-15-0330-tdq-perf-optimization.md (Kiểm định Độc lập Ultra — Vòng 1)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Đợt kiểm định độc lập cho thấy phần lớn tối ưu tốc độ đã chạy đúng như thiết kế. Bốn bản chạy Rust cho các hệ điều hành đã đồng bộ, khử trùng lặp kiểm chứng giảm một nửa số lệnh, cổng MCP dùng gói lưu sẵn dưới một phần năm giây và đồ thị mã nguồn bỏ qua tài liệu thừa. Tuy nhiên, kiểm định chưa thể cấp dấu đạt vì bộ kiểm thử toàn kho vẫn rớt hai bài kiểm tra độ bền tiến trình khi chạy song song mặc định, cổng kiểm tra tổng hợp trả mã lỗi khi chạy trần và lệnh kiểm tra kết nối ngôn ngữ lặp lại vẫn chậm hơn ngưỡng cho phép.

## Dev Behavior QC Card
- Luồng đổi: Xác minh độc lập toàn bộ `M1..M10` và `Q1..Q6` trên nhánh `feat/tdq-perf-optimization` tại commit `1f13e337` (so sánh trên nền `846f01d8`: `133` tệp thay đổi, không sửa mã nguồn/test/plan/state trong quá trình QC).
- Chạy thử thật (Bằng chứng tươi sau commit cuối `1f13e337`):
  - Rust `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked` → exit `0` (`248` lib + `6` bin = `254 passed, 0 failed` trong `6.01s`).
  - Các bộ `pytest` theo từng mục `Q1..Q6` → đều exit `0` khi chạy riêng theo nhóm (`16/16`, `24/24`, `28/28`, `26/26`, `54/54`, `231 passed / 7 skipped`, `83/83`, `25/25`, `15/15` tuần tự).
  - `tdq_test.py smoke-e2e --changed` (qua `uv run --offline --with ...`) → exit `0` (`186 passed, 34 subtests passed` trong `24.78s`, `workers=6`, `details_complete=True`).
  - `tdq_test.py tron-bo --fresh` (qua `uv run --offline --with ...`, `workers=6`) → **FAIL cả 2 lượt** (`1 failed, 3327 passed, 30 skipped` trong `145.51s` và `2 failed, 3326 passed, 30 skipped` trong `156.31s`).
- Auto Meta-Gate & Smoke E2E:
  - `tdq finish --pre-qc --json` → `ok=true, pyc=0, errors=[]`; `tdq plan --check-all` → `tasks=13 errors=0`; `sync_plugin_scripts.py --check` → `0 drift`; `token_budget.py --kiem` → `checked=15 findings=0`; `tdq_archify.py status --json` → `status="current"` (`132/132`, `gaps=0`, `spine_errors=0`); `build_agy_plugin.py --verify` → `targets_verified=4`; `tdq_simulate_verify.py --json` → `core_gate="PASS"` (`4.535s`, `T1..T6 PASS`); `i18n_check.py skills/ agents/` → `0 Vietnamese line(s) in 24 file(s)`.
  - `scripts/tdq_meta_gate.py` (lệnh trần không `--files`) → **FAIL** (`Auto Meta-Gate: FAIL (2/4 checks, 0.96s)`), chỉ đạt `4/4` khi truyền `--files` giới hạn vào `skills/` và tài liệu mới; `scripts/i18n_check.py` (không đối số) → exit `2`.
- Rủi ro còn lại:
  - Chưa chạy SSH trực tiếp tới máy Tailscale Linux và Windows trong pha QC độc lập (đã kiểm chứng bản nhị phân ELF/PE, SHA-256 4 chiều, Rosetta `darwin-x64` và các bộ test giả lập đa hệ điều hành cục bộ).
  - Đang có `13` mục `lech_spec` (`#1..#13` trạng thái `[cho]`) chưa duyệt ở pha `report`.

| # | Hạng mục | Lệnh đã chạy | Kết quả | PASS/FAIL |
|---|---|---|---|---|
| Q1 | Khử trùng & tăng tốc `tdq verify --all`, `SPE-6` fail-closed | `cargo test --locked verify` + `pytest tests/test_sdd2_p1_ledger.py tests/test_rust_dispatch_parity.py -q` + E2E probe | Rust `7/7`; `test_sdd2_p1_ledger`: `16/16` (`22.92s`); gộp Q1+parity: `24 passed, 2 subtests` (`28.82s`); E2E `4` entries → `2` subcmd (`50%` giảm), reuse `3/4` khi sửa ngoài cone, `--cmd` bị từ chối `rc=1` | PASS |
| Q2 | Sửa `_read_expected_version`, `Rust CLI <= 10ms` không `rc=20`, vá `PLANNER_RESPONSE` | `cargo test --locked dispatch stop_streak` + `pytest tests/test_tdq_rust_cli.py -v` + live CLI probe | Rust `dispatch`: `1/1`, `stop_streak`: `13/13`; Python: `28/28` (`5.97s`); `--version` repo `2.99ms` / plugin cài `2.59ms` (`2.8.1 (eaa00098)`); `state get` `2.73ms`; `doc url --no-start` `4.18ms`; `domains-route` `6.74ms`; `graphify status` `33.53ms`/`34.70ms`; `_read_expected_version` trả `2.8.1` | PASS |
| Q3 | Ghim MCP cached `.bin` (`<= 150ms`), `mcp_config.json` unwrapped, `&`/`!` Windows | `node --check scripts/tdq_mcp_launcher.mjs` + `pytest tests/test_caveman_agy_launcher.py tests/test_tdq_mcp_full_access.py -v` + cached `.bin` probe | `node --check` exit `0`; pytest `26/26` (`3.66s`); cached `chrome-devtools-mcp --version` `132.30ms` (`<= 150ms`); `plugins/tdq-workflow-agy/mcp_config.json` unwrapped; `~/.gemini/antigravity/mcp_config.json` không tồn tại | PASS |
| Q4 | Lọc `.graphifyignore`/`docs/` (`<= 0.5s`) & TTL cache `tdq_lsp.py` (`<= 0.4s`) | `pytest tests/test_tdq_graphify.py tests/test_tdq_lsp.py -q` + `tdq_graphify.py status --json` + `tdq_lsp.py check` | Pytest `54/54` (`0.77s`, + `test_bac_graphify.py`: `62/62`); `tdq_graphify status` `70.19ms` (`7.44ms` Rust / `58.89ms` Py với repo sạch đổi `docs/tdq/`); **LỖI Q4:** `tdq_lsp.py check` lặp mất `1092.76ms` (`> 0.4s` Spec SLA) do `chay_smoke` (`547.85ms`) + khởi động Python không cache, chưa ghi `lech` | FAIL |
| Q5 | `-n auto` + fallback `1` worker + `rtk` bypass + `tdq_ccr` + `sccache`/worktree + Tailscale + `tron-bo` | `cargo test --locked guards sandbox rtk doc` + `pytest` 6 bộ Q5 + `smoke-e2e --changed` + `tron-bo --fresh` | Rust `guards` `8`, `sandbox` `4`, `rtk` `12`, `doc` `32` (`56/56`); 6 bộ Q5: `231 passed, 7 skipped, 22 subtests` (`49.10s`); 10 bộ mở rộng: `347 passed, 7 skipped` (`123.66s`); `smoke-e2e`: `186 passed` (`24.78s`); **LỖI Q5:** `tron-bo --fresh` (`workers=6`) FAIL 2/2 lượt (`145.51s` & `156.31s`) ở `test_tdq_runtime_bench.py` và `test_tdq_runner_integration.py` | FAIL |
| Q6 | Nhúng `4/4` Rust binaries (`no skew`), `bin-versions.json`, `SHA256SUMS`, `meta_gate`, `i18n_check`, `0 .pyc` | `build_agy_plugin.py --verify` + `tdq_simulate_verify.py --json` + `sync_plugin_scripts.py --check` + `token_budget.py --kiem` + `tdq_archify.py status --json` + `tdq_meta_gate.py` + `i18n_check.py` + Q6 `pytest` + `0 .pyc` | `build_agy_plugin` `4/4 OK`; `tdq_simulate_verify` `core_gate=PASS` (`4.535s`); `sync_plugin_scripts` `0 drift`; `token_budget` `0`; `archify` `current 132/132`; `4/4` SHA-256 khớp 4 thư mục + Rosetta `darwin-x64` OK; Q6 pytest `83/83` (`19.65s`); `0 .pyc`; **LỖI Q6:** `tdq_meta_gate.py` trần FAIL (`2/4 checks`), `i18n_check.py` trần exit `2` | FAIL |

## Ma trận kiểm định `QC-F1..F5` (`QC-CODE`)
| Cổng | Phạm vi kiểm tra | Kết quả đo tươi | Trạng thái |
|---|---|---|---|
| `QC-F1` | `finish --pre-qc`, `cargo test --locked`, `smoke-e2e --changed`, `tron-bo`, `tdq_meta_gate.py`, `0 .pyc` | `pre-qc` `ok=true`; `cargo test` `254/254`; `smoke-e2e` `186/186` (`24.78s`); `0 .pyc`; **nhưng `tron-bo` FAIL 2/2 lượt & `tdq_meta_gate.py` trần FAIL (`2/4`)** | FAIL |
| `QC-F2` | Hồi quy từng module trong `Chạm:` (`tests/` parity + unit + live probes) | Mọi module đều có test trực tiếp PASS (`test_sdd2_p1_ledger`, `test_tdq_rust_cli`, `test_caveman_agy_launcher`, `test_tdq_graphify`, `test_tdq_lsp`, `test_v280_phases_sandbox`, `test_rtk_integration`, `test_tdq_doc_server`, `test_tdq_test`, `test_state_plan_v2_gate`, `test_mode_phase`, `test_doc_lint`, `test_build_patches_v25`, `test_tdq_simulate_verify`, `test_tdq_log_*`); riêng `test_tdq_runner_integration` & `test_tdq_runtime_bench` flaked/fail dưới `-n 6` | PARTIAL (FAIL ở `-n 6`) |
| `QC-F3` | Ràng buộc Spec `§5` (`K-1..K-5`, `SPE-6`, `hooks.json`, byte budget, Archify Master) | `hooks.json`: `3` events / `5` entries; `AGENTS.md` `2,120 B <= 2,500 B`; `rules/*.md` `<= 2,142 B <= 2,200 B`; `archify status` `current 132/132`, `gaps=0`, `spine_errors=0`; `SPE-6` khóa cone trên `Q<n>` và fail-closed thiếu diff | PASS |
| `QC-F4` | Clean code (`<= 50` LOC/fn mới), `TDQ_LOG=1/0`, anti-shortcut (`0` fake test), `0` `Co-Authored-By:` | `0` hàm sản phẩm thêm mới `> 50` LOC; `0` `assert True` giả trên `22` tệp test chạm; `TDQ_LOG=0` `0 B` stderr & JSON hợp lệ trên `stdout`, `TDQ_LOG=1` chuẩn ISO-8601; `0` `Co-Authored-By:` trên nhánh; **trừ `4` dòng tiếng Việt mới thiếu `i18n-allow` trong `tdq_lsp.py` & `tdq_setup.py`** | FAIL (i18n scripts) |
| `QC-F5` | Truy vết `M1..M10` (`R20-1..6`), SLA thực đo & `plan --check-all` | `plan --check-all` `tasks=13 errors=0`; `M1..M3, M6..M8, M10` đạt; `M4` (`tdq_lsp.py check` lặp `1.093s > 0.4s`) và `M5` (`tron-bo` `-n 6` rớt `2/2` lượt) chưa đạt trọn SLA/ổn định | FAIL |

## Truy vết Spec §1c (M1..M10)
| M<k> | Plan Task(s) | Changed File(s) | Verified By Command + Result |
|---|---|---|---|
| M1 | `T2.1` | `hooks/rust/tdq-dispatch/src/cli/verify_cmd.rs`, `hooks/rust/tdq-dispatch/src/storage.rs`, `scripts/tdq_verify.py`, `tests/test_sdd2_p1_ledger.py`, `tests/test_rust_dispatch_parity.py` | `cargo test --locked verify` (`7/7`); `pytest test_sdd2_p1_ledger.py` (`16/16`); live E2E `verify --all`: `4` entries → `2` subcmd (`50%` giảm), `--cmd` bị chặn `rc=1` |
| M2 | `T1.1` | `scripts/tdq_rust_cli.py`, `hooks/rust/tdq-dispatch/src/cli/mod.rs`, `hooks/rust/tdq-dispatch/src/events/stop_streak.rs`, `tests/test_tdq_rust_cli.py` | `cargo test --locked dispatch stop_streak` (`1` + `13`); `pytest test_tdq_rust_cli.py` (`28/28`); CLI `--version` `2.99ms`/`2.59ms`, `state get` `2.73ms`, `_read_expected_version` = `2.8.1` |
| M3 | `T1.2` | `scripts/tdq_mcp_launcher.mjs`, `scripts/caveman_config.py`, `tools/patches/agy_launchers.py`, `tests/test_caveman_agy_launcher.py`, `tests/test_tdq_mcp_full_access.py` | `node --check` exit `0`; `pytest` `26/26`; cached `chrome-devtools-mcp --version` `132.30ms`; `plugins/tdq-workflow-agy/mcp_config.json` unwrapped |
| M4 | `T1.3`, `T1.5` | `scripts/tdq_graphify.py`, `scripts/tdq_lsp.py`, `scripts/tdq_setup.py`, `tests/test_tdq_graphify.py`, `tests/test_bac_graphify.py`, `tests/test_tdq_lsp.py` | `pytest` `54/54` (`62/62` kèm `test_bac_graphify`); `graphify status` `70.19ms` (`7.44ms` Rust/`58.89ms` Py fresh khi sửa `docs/tdq/`); **nhưng `tdq_lsp.py check` lặp `1.093s > 0.4s`** |
| M5 | `T2.3` | `scripts/tdq_test.py`, `scripts/tdq_test_process.py`, `tests/test_tdq_test.py`, `tests/test_tdq_runner_integration.py`, `tests/test_tdq_test_process.py` | Unit `test_tdq_test.py` + `test_tdq_runner_integration.py` + `test_tdq_test_process.py` + `smoke-e2e` (`186/186`) PASS; **nhưng `tron-bo --fresh` (`-n 6`) FAIL 2/2 lượt** |
| M6 | `T1.4` | `hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs`, `hooks/rust/tdq-dispatch/src/sandbox.rs`, `hooks/rust/tdq-dispatch/src/cli/team_cmd/worktree.rs`, `scripts/tdq_sandbox.py`, `scripts/tdq_team.py`, `tests/test_v280_phases_sandbox.py`, `tests/test_plan_tick.py` | `cargo test --locked guards sandbox worktree` (`8 + 4 + 12 = 24/24`); `pytest test_v280_phases_sandbox.py test_plan_tick.py` PASS trong nhóm 10 bộ (`347 passed, 7 skipped`) |
| M7 | `T3.1`, `T3.2` | `hooks/rust/tdq-dispatch/src/cli/state_cmd/{gates.rs,approve.rs}`, `scripts/tdq_state_gates.py`, `skills/tdq-qc-report/references/qc.md`, `skills/tdq-plan/{SKILL.md,references/plan-template.md}`, `tests/test_state_plan_v2_gate.py`, `tests/test_mode_phase.py`, `tests/test_doc_lint.py` | `cargo test --locked gates approve` (`11 + 15 = 26/26`); `pytest` PASS; `i18n_check.py skills/ agents/` `0` lỗi; live Q1 cone giữ `M1..M3` khi sửa ngoài cone |
| M8 | `T1.5` | `hooks/rust/tdq-dispatch/src/events/pre_tool_use/rtk.rs`, `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs`, `scripts/rtk_integration.py`, `scripts/tdq_doc_server.py`, `tests/test_rtk_integration.py`, `tests/test_tdq_doc_server.py` | `cargo test --locked rtk doc` (`12 + 32 = 44/44`); live `PreToolUse` probe giữ nguyên `pytest tests/test_a.py -q` không bọc `rtk`, vẫn bọc `cargo build --release` |
| M9 | `—` | `—` (`DEFERRED` trong Spec `§1c`) | Ngoài phạm vi MVP theo Spec `§1c#M9` |
| M10 | `T4.1`, `T4.2`, `T5.1`, `T5.2` | `bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `plugins/tdq-workflow-agy/`, `tools/{build,install}_agy_plugin.py`, `tools/patches/agy_launchers.py`, `scripts/tdq_simulate_verify.py`, `docs/architecture/`, `docs/tdq/models/registry/` | `build_agy_plugin.py --verify` (`4/4`); `4/4` SHA-256 đồng nhất 4 nơi + Rosetta `darwin-x64` OK; `tdq_simulate_verify` `core_gate=PASS` (`4.535s`); `tdq_archify` `current 132/132`; **`tdq_meta_gate.py` trần FAIL & `tron-bo` FAIL** |

## Bằng chứng

### Q1 & Rust Full Crate — `cargo test --locked`, `test_sdd2_p1_ledger.py` & E2E Probe
```text
$ cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked
test result (lib): 248 passed; 0 failed; 0 ignored; 0 measured (6.01s)
test result (bin): 6 passed; 0 failed; 0 ignored; 0 measured (0.00s)
Targeted subsets: verify=7, dispatch=1, stop_streak=13, guards=8, sandbox=4, rtk=12, doc=32, gates=11, approve=15, worktree=12 (all ok, 0 failed)

$ PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest --with pytest-xdist python3 -B -X utf8 -m pytest tests/test_sdd2_p1_ledger.py -q
16 passed in 22.92s (exit 0)

$ PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest ... python3 -B -X utf8 -m pytest tests/test_sdd2_p1_ledger.py tests/test_rust_dispatch_parity.py -v
24 passed, 2 subtests passed in 28.82s (exit 0)

Live Q1 E2E Probe (temp git repo):
- Run1 (4 entries: M1/M2/M3 share cmd, Q1 cmd2): rc=0, 615.2ms, total=4, executed_subcommands=2 (calls.log=1, calls2.log=1)
- Run2 (idempotent reuse with dirty non-cone calls.log): rc=0, 342.8ms, reused_entries=3 (M1/M2/M3 cached=True), executed_subcommands=1 (Q1 global rerun)
- `--cmd` override: rc=1 ("Security refusal: --cmd override is forbidden in tdq verify")
```

### Q2, Q3, Q4 & `TDQ_LOG=0/1` Probes
```text
$ PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest ... python3 -B -X utf8 -m pytest tests/test_tdq_rust_cli.py -v
28 passed in 5.97s (exit 0)

$ ./bin/tdq-dispatch-darwin-arm64 --version -> tdq-dispatch 2.8.1 (eaa00098) (2.99ms, err_len=0)
$ ~/.gemini/config/plugins/tdq-workflow-agy/bin/tdq-dispatch --version -> tdq-dispatch 2.8.1 (eaa00098) (2.59ms, err_len=0)
$ arch -x86_64 ./bin/tdq-dispatch-darwin-x64 --version -> tdq-dispatch 2.8.1 (eaa00098)
$ ./bin/tdq-dispatch-darwin-arm64 cli --expect-version 2.8.1 state get phase -> rc=0, 2.73ms, err_len=0
$ ./bin/tdq-dispatch-darwin-arm64 cli --expect-version 2.8.1 doc url ... --no-start --json -> rc=0, 4.18ms, err_len=0
$ ./bin/tdq-dispatch-darwin-arm64 cli --expect-version 2.8.1 domains-route --prompt "fix rust bug" --json -> rc=0, 6.74ms, err_len=0
$ TDQ_LOG=0 ./bin/tdq-dispatch-darwin-arm64 cli --expect-version 2.8.1 graphify status --json -> rc=0, 33.53ms (repo) / 34.70ms (plugin), err_len=0, valid JSON
$ TDQ_LOG=1 ./bin/tdq-dispatch-darwin-arm64 cli --expect-version 2.8.1 graphify status --json -> rc=0, 34.67ms, stderr=[2026-12-15T08:29:43] tdq-dispatch cli graphify: status=stale ...

$ node --check scripts/tdq_mcp_launcher.mjs -> exit 0
$ PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest ... -m pytest tests/test_caveman_agy_launcher.py tests/test_tdq_mcp_full_access.py -v -> 26 passed in 3.66s
$ node scripts/tdq_mcp_launcher.mjs npx -y chrome-devtools-mcp@latest --version -> rc=0, 132.30ms, out='1.16.0' (~/.npm/_npx/.../.bin/chrome-devtools-mcp)

$ PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest ... -m pytest tests/test_tdq_graphify.py tests/test_tdq_lsp.py -q -> 54 passed in 0.77s (+ test_bac_graphify.py: 62 passed in 1.41s)
$ TDQ_LOG=0 python3 -B -X utf8 scripts/tdq_graphify.py status --json -> rc=0, 70.19ms, err_len=0 (fresh temp repo after docs/tdq/ edit: Rust 7.44ms stale=False, Py 58.89ms stale=False)
$ TDQ_LOG=0 python3 -B -X utf8 scripts/tdq_lsp.py check --fresh -> rc=0, 1095.10ms (bac3=312.90ms, chay_kiem=462.87ms)
$ TDQ_LOG=0 python3 -B -X utf8 scripts/tdq_lsp.py check -> rc=0, 1092.76ms (bac3=17.69ms, chay_kiem=156.73ms, chay_smoke=547.85ms)
```

### Q5 — Pytest Suites, `smoke-e2e --changed` & `tron-bo --fresh`
```text
$ PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest --with pytest-xdist python3 -B -X utf8 -m pytest tests/test_tdq_test.py tests/test_rtk_integration.py tests/test_tdq_doc_server.py tests/test_tdq_test_process.py tests/test_tdq_setup_state.py tests/test_v280_phases_sandbox.py -q
231 passed, 7 skipped, 22 subtests passed in 49.10s (exit 0)

$ PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest --with pytest-xdist ... python3 -B -X utf8 scripts/tdq_test.py smoke-e2e --changed
[TDQ:TEST] PASS — scope=smoke-e2e backend=pytest tests=186 skipped=0 in 24.78s (workers=6, details_complete=True)

$ PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest --with pytest-xdist ... python3 -B -X utf8 scripts/tdq_test.py tron-bo --fresh
Run 1 (15f15445): [TDQ:TEST] FAIL — scope=full tests=3358 skipped=30 in 145.51s (1 failed, 3327 passed: TestTdqRuntimeBenchAdapter::test_full_pytest_suite -> test_heartbeat_survives_kill_during_next_write cleanup_complete=False)
Run 2 (09468eb1, uncontended): [TDQ:TEST] FAIL — scope=full tests=3358 skipped=30 in 156.31s (2 failed, 3326 passed: RunnerIntegration::test_timeout_preserves_incomplete_and_cleanup cleanup_complete=False & test_runtime_all_scenarios_use_real_processes_and_persist_proof INVALID)
Standalone test_tdq_runtime_bench.py (task-160): 1 failed, 20 passed in 66.88s (join: Result does not prove complete PASS); re-run (task-180 & -n 6 task-197): 21 passed in 33.47s.
```

### Q6 — Packaging, 4-OS Binary SHA-256 Parity, Meta-Gates & `0 .pyc`
```text
$ python3 -B -X utf8 tools/build_agy_plugin.py --verify -> {"status":"OK","version":"2.8.1","targets_verified":4}
$ python3 -B -X utf8 scripts/tdq_simulate_verify.py --json -> core_gate="PASS", optional_gate="SKIPPED", temp_cleaned=true, config_untouched=true, elapsed_sec=4.535, T1..T6 PASS
$ python3 -B -X utf8 scripts/sync_plugin_scripts.py --check -> 0 drift item(s)
$ python3 -B -X utf8 scripts/token_budget.py --kiem -> checked=15 findings=0
$ python3 -B -X utf8 scripts/tdq_archify.py status --json -> status="current", required=132, covered=132, gaps=0, spine_errors=0
$ ./bin/tdq-dispatch-darwin-arm64 cli finish --pre-qc --json -> {"checks":{"crlf":true,"i18n":true,"pyc":true,"r5_r17":true,"token_budget":true},"cleaned_pyc":0,"errors":[],"ok":true}
$ ./bin/tdq-dispatch-darwin-arm64 cli plan --check-all docs/tdq/plan/2026-12-15-0330-tdq-perf-optimization.md -> tasks=13 errors=0
$ PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest ... -m pytest tests/test_plugin_scripts_parity.py tests/test_build_patches_v25.py tests/test_tdq_simulate_verify.py tests/test_tdq_log_rust_cli.py tests/test_tdq_log_v2.py -q -> 83 passed in 19.65s
$ PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest ... -m pytest tests/test_core_behavior_recovery.py tests/test_rust_parity_team.py tests/test_archify_master_coverage.py -q -> 25 passed in 14.38s
$ python3 -B -X utf8 scripts/tdq_meta_gate.py -> Auto Meta-Gate: FAIL (2/4 checks, 0.96s) [exit 1]
$ python3 -B -X utf8 scripts/tdq_meta_gate.py --files skills/tdq-qc-report/references/qc.md skills/tdq-plan/SKILL.md skills/tdq-plan/references/plan-template.md -> Auto Meta-Gate: PASS (4/4 checks, 0.00s)
$ python3 -B -X utf8 scripts/i18n_check.py skills/ agents/ -> 0 Vietnamese line(s) in 24 file(s) [exit 0]
$ python3 -B -X utf8 scripts/i18n_check.py -> Usage: ... [exit 2]
$ find . -path './hooks/rust/*/target' -prune -o -name '*.pyc' -print -> (empty, 0 files)

SHA-256 parity across bin/, hooks/rust/tdq-dispatch/prebuilt/, plugins/tdq-workflow-agy/bin/, ~/.gemini/config/plugins/tdq-workflow-agy/bin/:
- tdq-dispatch-darwin-arm64: 91e571510205705be44d296536523a20536cf53b10fe05b7c45dd329382986ef (Mach-O arm64)
- tdq-dispatch-darwin-x64:   9ebaaebf06661855dd14d7131f6e26c7d75000a09d9658721c50e39ecf35d045 (Mach-O x86_64)
- tdq-dispatch-linux-x86_64: abf982a129dc962ca3a3eae1c60d120ae64e7768c1888dac45d92775098fe8a5 (ELF static-pie x86_64 musl)
- tdq-dispatch.exe:          36f57e2147d57de5fe23338aaf69017b12294325061ea3c368f2a4338cf4993d (PE32+ x86_64 Windows)
- SHA256SUMS:                ab7b09fc198293836db4d10c2d12a0379a097004b4c424a5ff2dbc1c987f5
- bin-versions.json:         d8513d283b294aff5570dc38782b36260f1a5ce1c44a169651d596aeb2559587
```

## Danh sách lỗi phát hiện
1. `HIGH` — `tdq_test.py tron-bo` (`workers=6`) thất bại ở cả 2 lần chạy tươi (`1 failed` & `2 failed`), gồm `cleanup_complete=False` trong `~0.12-0.16s` khi dừng tiến trình lúc `timeout`/`cancelled` và `runtime-smoke INVALID` ở kịch bản `join` — Repro: `PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest --with pytest-xdist --with pillow --with tree-sitter --with tree-sitter-python --with tree-sitter-javascript --with tree-sitter-typescript --with tree-sitter-rust python3 -B -X utf8 scripts/tdq_test.py tron-bo --fresh` — `scripts/tdq_test_process.py:405-425,594-619`, `tests/test_tdq_runtime_bench.py:245-295`, `tests/test_tdq_runner_integration.py:139-145`.
2. `MEDIUM` — `tdq_meta_gate.py` trần trả mã lỗi `1` (`Auto Meta-Gate: FAIL (2/4 checks)`), `i18n_check.py` trần thoát `2`, và `T1.5` thêm 4 dòng tiếng Việt không có `i18n-allow` vào `scripts/` — Repro: `python3 -B -X utf8 scripts/tdq_meta_gate.py` và `python3 -B -X utf8 scripts/i18n_check.py scripts/tdq_lsp.py scripts/tdq_setup.py` — `scripts/tdq_meta_gate.py:259-289`, `scripts/tdq_lsp.py:677,1230,1236`, `scripts/tdq_setup.py:2088`.
3. `MEDIUM` — `tdq_lsp.py check` lặp lại mất `1092.76ms` (`> 0.4s` ngưỡng Spec `§6 Q4`) vì `chay_smoke` (`547.85ms`) chưa cache và chưa ghi `tdq state lech add` — Repro: `TDQ_LOG=0 python3 -B -X utf8 scripts/tdq_lsp.py check` — `scripts/tdq_lsp.py:1071-1102`.
4. `LOW` — `tdq_ccr.summarize_file()` in lệnh `retrieve` thiếu `--store-dir docs/tdq/cache/ccr` khi dùng bởi `tdq_test.py` (`Record not found` nếu chạy nguyên văn) — Repro: `python3 -B -X utf8 scripts/tdq_ccr.py retrieve <id>` — `scripts/tdq_ccr.py:582-585`, `scripts/tdq_test.py:1397`.

## Lệch spec chờ duyệt
`./bin/tdq-dispatch-darwin-arm64 cli state lech list` hiện ghi nhận `13` mục `--kind scope` (`#1..#13`, tất cả `[cho]`):
- `#1` `hooks/rust/tdq-dispatch/src/events/pre_tool_use/tests.rs` (cập nhật assertion bypass `rtk` ở `T1.5`)
- `#2` `hooks/rust/tdq-dispatch/src/cli/state_cmd/tests.rs` (`SPE-6` fail-closed ở `T3.1`)
- `#3` `tools/patches/agy_launchers.py` (giữ byte parity với `tdq_mcp_launcher.mjs`)
- `#4` `scripts/defaults/token-budget.json` (đồng bộ 3 chiều sau `T3.2`)
- `#5..#8` `pre_invocation.rs`, `session_start.rs`, `scripts/tdq_setup_state.py`, `scripts/tdq_test_process.py` (vá parity/ACL/quoting đa HĐH `Q6`)
- `#9..#11` `docs/architecture/`, `bin/`, `hooks/rust/tdq-dispatch/prebuilt/` (đóng gói `T4.1`/`T4.2`)
- `#12..#13` `docs/kien-truc.md`, `CHANGELOG.md` (tách câu `> 40` từ cho `doc_lint` `R5`)

## Kết luận
VERDICT: FAIL — Chưa đạt trọn vẹn DoD ở Kiểm định Độc lập Ultra Vòng 1: `Q1..Q3`, `M6..M8`, `M10` (đóng gói 4 binary Rust đa HĐH + SHA-256 + `tdq_simulate_verify` + `archify`), `smoke-e2e` (`186/186`), `cargo test --locked` (`254/254`), `TDQ_LOG=0/1` và `0 .pyc` đều đạt; nhưng `tdq test tron-bo` (`workers=6`) FAIL ở cả 2 lần chạy (`test_tdq_runtime_bench.py` & `test_tdq_runner_integration.py` với `cleanup_complete=False` / `join INVALID`), `tdq_meta_gate.py` trần FAIL (`2/4` checks + 4 dòng tiếng Việt mới trong `scripts/`), và `tdq_lsp.py check` lặp đạt `1.093s > 0.4s` chưa ghi `lech`.
