# QC — Full MCP Access Across All Projects & Windows Tailscale Proxy (v2.8.1)

Ngày: 2026-12-15 · Plan: ../plan/2026-12-15-0014-full-mcp-access.md (Kiểm định Độc lập Ultra — Vòng 3)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Dev Behavior QC Card
- Luồng đổi: Xác nhận trọn vẹn Round 3 (`QC1.4`, kèm vá cuối `TDQ_PREVIEW_HOST` ở `test_tdq_doc_server.py:932`) cùng `QC1.1..QC1.3` trên nền `7952f321` + working tree, đóng dứt điểm advisory `LOW` từ Vòng 2 (chặn hậu-resolve symlink nội bộ tới `.git`/`.tdq-runtime` trả `403`), đồng bộ `--prefix` trên cả Rust `doc_cmd.rs` lẫn Python `tdq_doc_server.py` (`try_reuse_running` từ chối reuse proxy có `prefix`, `ensure_server` không kết thúc proxy sống, `status`/`url --no-start` giữ `/vlog`), và biên dịch lại binary `darwin-arm64` + `.exe`.
- Chạy thử thật (Bằng chứng tươi sau chỉnh sửa cuối `test_tdq_doc_server.py:932`):
  - `PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python -m pytest tests/test_tdq_doc_server.py -q` → exit `0` (`47 passed in 2.67s`; `test_rust_doc_cmd_prefix_no_reuse_status_and_url_parity`: `0.57s`).
  - `PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python -m pytest <12 suites prompt> -q` → exit `0` (`229 passed in 23.86s`, `0` failed).
  - `PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python -m pytest <12 suites Plan Q1/T3.2> -q` → exit `0` (`224 passed, 11 subtests passed in 19.21s`, `0` failed).
  - `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked` → exit `0` (`234 lib + 6 bin = 240 passed in 4.96s`).
  - `PYTHONDONTWRITEBYTECODE=1 ./bin/tdq-dispatch-darwin-arm64 cli verify --all --json` → exit `0` (`ok=true`, `passed=12/12`, `failed=0`: `M1..M6` & `Q1..Q6` cùng `worktree_diff_sha256="4905b3ed4a9d70b08139c04b339855ee02e80b11bd1eda6245c479e59b071731"`).
  - `tdq_simulate_verify.py --json` (`core_gate="PASS"`, `5.619s`, `T1..T6 PASS`), `i18n_check.py` (`0` lines in `24` files), `token_budget.py --check` (`checked=15 findings=0`), `sync_plugin_scripts.py --check` (`0 drift`), `tdq_archify.py status --json` (`status="current"`, `132/132`, `gaps=0`, `spine_errors=0`).
  - Probes độc lập `QC1.4` + `TDQ_PREVIEW_HOST=127.0.0.1`: symlink nội bộ tệp/thư mục tới `.git/*.json` và `.TDQ-RUNTIME/*` trả `403`; Rust `cli doc status` & `url --no-start` trả `/vlog` (`resolved_source="env"`, `host_matches=true`); Rust `cli doc ensure` trả `rc=20` & Python `ensure_server` không giết proxy `/vlog` đang chạy (`200` trước/sau); `TDQ_LOG=0` `0 B` stderr, `TDQ_LOG=1` chuẩn log; `0` `.pyc` trong `plugins/tdq-workflow-agy/`.
- Ghi nhận không chặn (Non-blocking advisories):
  1. `smoke-e2e --changed` (Vòng 2): `182 passed, 1 failed` (`tests/test_rust_parity_doc_lint.py::test_parity_repo_skills_and_changelog`), trượt duy nhất do `CHANGELOG.md:7,9,10,11` (`[R5]` có sẵn trên `dev@b73b5b2b`; `git diff 0903218d -- CHANGELOG.md = 0` dòng), `0` hồi quy trên file đã sửa.
  2. `cli plan --check-all`: `tasks=14 errors=1` tại `L172 [T3.2]: missing symbol pytest` (`pytest` là công cụ `uv --with`, không phải symbol định nghĩa trong `tests/test_tdq_mcp_full_access.py`; `check_wave -> errors=0`).
  3. `cli mcp approve` chưa hỗ trợ cờ `--dry-run` (`rc=2`); parity thật đã được kiểm qua `TDQ_USER_MCP_POLICY` cô lập (`~/.tdq/mcp-policy.json` giữ nguyên SHA-256 `e69947dc...`).
  4. `tdq-dispatch.exe` và nhánh `win32` của `tdq_mcp_launcher.mjs` kiểm qua binary marker (`4,817,408` B) + mô phỏng `platform="win32"` trên macOS (`tdq-dispatch-linux-x86_64` giữ nguyên bản gốc trên macOS).

| # | Hạng mục | Lệnh đã chạy | Kết quả | PASS/FAIL |
|---|---|---|---|---|
| Q1 | 12 suites pytest (Prompt & Plan) + `0 .pyc` | `PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python -m pytest <12 suites> -q` + `find plugins/tdq-workflow-agy -name '*.pyc'` | `test_tdq_doc_server`: `47 passed (2.67s)`; Prompt suites: `229 passed (23.86s)`; Plan Q1/T3.2 suites: `224 passed, 11 subtests passed (19.21s)`; `0` `.pyc` trong `plugins/` | PASS |
| Q2 | Rust `tdq-dispatch` tests & binary parity | `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked && shasum -a 256 bin/tdq-dispatch* plugins/tdq-workflow-agy/bin/tdq-dispatch*` | `234 lib + 6 bin = 240 passed (4.96s)`; `darwin-arm64` (`167a6e9a...`) & `.exe` (`9e569f9c...`) khớp SHA-256 + symbol `QC1.4` | PASS |
| Q3 | Launcher `&`/`!` Windows (`npx-cli.js` vs `.cmd`) + lock probe | `pytest tests/test_agy_launcher_v2.py -q` + `node --input-type=module` probes `QC1.2` | `NODE_QC_POST_14=PASS` (`npx-cli.js` `shell=false` với `&`/`!`; `.cmd` reject `&`/`!`; POSIX `pid===null` -> `DevToolsActivePort`) | PASS |
| Q4 | SSOT `agy_launchers.py` & 6 bề mặt | `PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 scripts/sync_plugin_scripts.py --check` + SHA-256 7 cặp file | `0 drift item(s)`; `7/7` file `scripts/` khớp SHA-256 100% với `plugins/tdq-workflow-agy/scripts/` | PASS |
| Q5 | Parity `tdq mcp approve --server a,b` & Chrome v1.16.0 | Rust vs Python `mcp approve --server figma,supabase --json` (`TDQ_USER_MCP_POLICY` cô lập) | `MCP_PARITY_POST_14=PASS` (`servers=["figma","supabase"]`; `~/.tdq/mcp-policy.json` giữ nguyên SHA `e69947dc...`) | PASS |
| Q6 | Sandbox 6-tier, i18n, token budget, Archify, `QC1.4` Proxy, `TDQ_LOG`, `verify --all` | `tdq_simulate_verify.py`, `i18n_check.py`, `token_budget.py`, `tdq_archify.py status`, `QC14_PROBES`, `cli verify --all --json` | `simulate_verify` `core_gate=PASS (5.619s)`; `i18n=0`; `token_budget=0`; `archify=current (132/132, gaps=0)`; `QC14_PROBES=PASS`; `TDQ_PREVIEW_HOST` `host_matches=true`; `cli verify --all`: `12/12 PASS (4905b3ed...)` | PASS |

## Truy vết Spec §1c (M1..M6)
| M<k> | Plan Task(s) | Changed File(s) | Verified By Command + Result |
|---|---|---|---|
| M1 | `T1.1`, `T1.3`, `T3.2` | `scripts/tdq_mcp_launcher.mjs`, `plugins/tdq-workflow-agy/scripts/tdq_mcp_launcher.mjs`, `scripts/tdq_devtool_mcp.py`, `plugins/tdq-workflow-agy/scripts/tdq_devtool_mcp.py`, `tests/test_agy_launcher_v2.py`, `tests/test_tdq_mcp_full_access.py` | `cli verify M1` `rc=0`; `229` & `224` pytest PASS; `TDQ_LOG=0` `0 B` stderr |
| M2 | `T1.1`, `QC1.2`, `T3.2` | `scripts/tdq_mcp_launcher.mjs`, `plugins/tdq-workflow-agy/scripts/tdq_mcp_launcher.mjs`, `tests/test_agy_launcher_v2.py` | `cli verify M2` `rc=0`; `NODE_QC_POST_14=PASS` (`npx-cli.js` `&`/`!` `shell=false` + explicit `cwd`; `.cmd` reject `&`/`!`) |
| M3 | `T1.2`, `QC1.2`, `T3.1` | `scripts/tdq_mcp_launcher.mjs`, `plugins/tdq-workflow-agy/scripts/tdq_mcp_launcher.mjs`, `tools/patches/agy_launchers.py`, `tests/test_agy_launcher_v2.py` | `cli verify M3` `rc=0`; `sync_plugin_scripts.py --check` `0 drift`; `MIRROR_PARITY` SHA-256 khớp |
| M4 | `T1.3`, `T2.1`, `T2.2`, `QC1.3`, `T3.1`, `T3.2` | `scripts/tdq_devtool_mcp.py`, `install.py`, `tools/install_agy_plugin.py`, `scripts/tdq_setup.py`, `scripts/tdq_simulate_verify.py`, mirrors `plugins/`, `tests/test_tdq_mcp_full_access.py`, `tests/test_install_agy_v2.py`, `tests/test_tdq_setup.py`, `tests/test_tdq_simulate_verify.py` | `cli verify M4` `rc=0`; `INSTALL_DRY_AND_SCAN_POST_14=PASS`; `tdq_simulate_verify` `core_gate=PASS (5.619s)` |
| M5 | `T1.4`, `T1.5`, `T3.1`, `T3.2` | `hooks/rust/tdq-dispatch/src/cli/scanners.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/{v2_policy.rs,mcp_policy.rs,tests.rs}`, `scripts/mcp_policy.py`, `scripts/defaults/mcp-policy.default.json`, mirrors `plugins/`, `tests/test_mcp_policy_v2.py`, `tests/test_rust_parity_mcp_budget.py` | `cli verify M5` `rc=0`; `cargo test --locked` `240 passed`; `MCP_PARITY_POST_14=PASS` |
| M6 | `T1.6`, `QC1.1`, `QC1.4`, `T2.1`, `T3.2` | `scripts/tdq_doc_server.py`, `plugins/tdq-workflow-agy/scripts/tdq_doc_server.py`, `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs`, `scripts/tdq_setup.py`, `plugins/tdq-workflow-agy/scripts/tdq_setup.py`, `tests/test_tdq_doc_server.py`, `tests/test_tdq_setup.py` | `cli verify M6` `rc=0`; `QC14_PROBES=PASS` + `SYMLINK_DIR_PROBES=PASS` + `RUST_FWD_QC14_STATUS_URL_ENSURE=PASS` + `PY_CLI_QC14_PARITY=PASS` + `PY_API_ENSURE_NON_KILL=PASS` |

## Bằng chứng

### Q1 & Q2 — Pytest Suites, `cli verify --all`, Rust Tests & Binary Parity (Vòng 3)
```text
$ PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python -m pytest tests/test_tdq_doc_server.py -q
47 passed in 2.67s (exit 0; test_rust_doc_cmd_prefix_no_reuse_status_and_url_parity 0.57s with TDQ_PREVIEW_HOST=127.0.0.1)

$ PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python -m pytest tests/test_agy_launcher_v2.py tests/test_tdq_doc_server.py tests/test_hologram_and_doc_server.py tests/test_rust_parity_skill_doc.py tests/test_mcp_policy_v2.py tests/test_rust_parity_mcp_budget.py tests/test_install_agy_v2.py tests/test_tdq_setup.py tests/test_tdq_simulate_verify.py tests/test_caveman_agy_launcher.py tests/test_install_caveman.py tests/test_tdq_mcp_full_access.py -q
229 passed in 23.86s (exit 0)

$ PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python -m pytest tests/test_agy_launcher_v2.py tests/test_caveman_agy_launcher.py tests/test_install_caveman.py tests/test_install_agy_v2.py tests/test_mcp_policy_v2.py tests/test_rust_parity_mcp_budget.py tests/test_tdq_mcp_shrink.py tests/test_agy_v2_budget.py tests/test_tdq_doc_server.py tests/test_tdq_setup.py tests/test_tdq_simulate_verify.py tests/test_tdq_mcp_full_access.py -q
224 passed, 11 subtests passed in 19.21s (exit 0; sequential uncontended run)

$ PYTHONDONTWRITEBYTECODE=1 ./bin/tdq-dispatch-darwin-arm64 cli verify --all --json
{"all":true,"failed":0,"git_head":"7952f321521e49885b52fd41620f3b799a4912d7","ok":true,"passed":12,"total":12}
M1..M6 & Q1..Q6 all exit=0, timed_out=false, worktree_diff_sha256=4905b3ed4a9d70b08139c04b339855ee02e80b11bd1eda6245c479e59b071731

$ cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked
test result (lib): 234 passed; 0 failed (4.96s) | test result (bin): 6 passed; 0 failed (0.00s) -> 240 passed

$ shasum -a 256 bin/tdq-dispatch* plugins/tdq-workflow-agy/bin/tdq-dispatch*
167a6e9a66c5b17323f8dd886320c89562bbdb4ffa0ed8562e599a659ebfe173  bin/tdq-dispatch-darwin-arm64 == plugins/.../bin/tdq-dispatch-darwin-arm64
9e569f9cdc0f6d01eaf533bec0fb45db188dbafe1ce7469776d8c700187a3368  bin/tdq-dispatch.exe == plugins/.../bin/tdq-dispatch.exe (4,817,408 B)
b3e15fa98fbb41910b5ebddcf8e6a5dde6ecc578d0758a789e6351a3d6857fbb  bin/tdq-dispatch-linux-x86_64 == plugins/.../bin/tdq-dispatch-linux-x86_64 (unchanged on macOS)
```

### Q3, Q4 & Q5 — Launcher, Mirror Parity & MCP Policy Parity
```text
$ PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 scripts/sync_plugin_scripts.py --check
[2026-12-15T02:47:03] sync_plugin_scripts: check completed: 0 drift item(s)
MIRROR_PARITY 7/7 SHA-256 exact match (tdq_doc_server.py=707a1430..., tdq_mcp_launcher.mjs=1eb9f771..., tdq_setup.py=d44b4ea8...)
NODE_QC_POST_14=PASS | MCP_PARITY_POST_14=PASS (~/.tdq/mcp-policy.json SHA256 unchanged: e69947dc210a0a42de59a72902e2bdbc41cbdcfa59790ed0d2e86dfe0e8d57fb)
```

### Q6 & `QC1.4` — Symlink Guards, Rust Forwarding, Sandbox, Logs & Clean Code
```text
$ QC1.4 probes (file & directory symlinks -> .git/*.json & .TDQ-RUNTIME/* + Rust status/url/ensure + Python non-kill)
QC14_PROBES=PASS (/vlog/git_link.json=403, /vlog/docs/docs_git_link.json=403, cli doc status/url include /vlog, cli doc ensure rc=20, ensure_server leaves live /vlog server at 200)
SYMLINK_DIR_PROBES: {'sub_git_json': 403, 'sub_rt_json': 403, 'docs_sub_rt_json': 403}
DOCS_INTERNAL_SYMLINK_403=PASS | PY_CLI_QC14_PARITY=PASS | PY_API_ENSURE_NON_KILL=PASS | RUST_FWD_QC14_STATUS_URL_ENSURE=PASS

$ PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 plugins/tdq-workflow-agy/scripts/tdq_simulate_verify.py --plugin-root plugins/tdq-workflow-agy --json
core_gate="PASS" | optional_gate="SKIPPED" | temp_cleaned=true | config_untouched=true | elapsed_sec=5.619 | T1..T6 PASS
$ TDQ_LOG=0 TDQ_PREVIEW_HOST=127.0.0.1 Rust & Python doc status --json -> host_matches=true, resolved_host="127.0.0.1", resolved_source="env", 0 B stderr
$ PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 scripts/i18n_check.py skills/ agents/ -> 0 Vietnamese line(s) in 24 file(s)
$ PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 scripts/token_budget.py --check -> checked=15 findings=0
$ PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 scripts/tdq_archify.py status --json -> status="current", required=132, covered=132, gaps=0, spine_errors=0
$ TDQ_LOG_0_AND_1_PARITY=PASS (0 B stderr on TDQ_LOG=0; ISO-8601 stderr on TDQ_LOG=1 for both Python & Rust doc status)
$ AST & Anti-Shortcut Audit: DOC_SERVER_PY_OVER_50=[], DOC_CMD_RS_TOUCHED_OVER_50=[], test_tdq_doc_server.py test_fns=26 fake_assert_true=[]
$ find plugins/tdq-workflow-agy -name '*.pyc' -o -name '__pycache__' -> 0 files / 0 dirs
$ ./bin/tdq-dispatch-darwin-arm64 cli plan --check-all docs/tdq/plan/2026-12-15-0014-full-mcp-access.md -> verify_plan tasks=14 errors=1 (L172 [T3.2]: missing symbol `pytest`), check_wave errors=0
```

## Lệch spec chờ duyệt
`python3 -B -X utf8 scripts/tdq_state.py lech list` ghi nhận 5 mục `--kind scope` (`#1..#5` `[cho]`):
- `#1` `docs/architecture/` (`tdq archify sync-master` ở `T3.1`)
- `#2` `tests/test_rust_parity_mcp_budget.py` (parity CLI `approve --server a,b` & tool tiers Chrome v1.16.0)
- `#3` `tests/test_install_caveman.py` (khôi phục `sys.path` cách ly `scripts/` khi chạy nhiều suite pytest)
- `#4` `install.py` (đã khai báo ở Plan `T2.1` & Spec `§2b`)
- `#5` `graphify-out/` (tệp cache cục bộ có sẵn từ 2026-12-11)

## Kết luận
VERDICT: PASS — ĐẠT toàn bộ tiêu chí `M1..M6` và `Q1..Q6` ở Kiểm định Độc lập Ultra Vòng 3 (`QC1.4` đóng dứt điểm advisory `LOW` về symlink nội bộ tới `.git`/`.tdq-runtime` và đồng bộ `--prefix` Rust↔Python; `cli verify --all` `12/12` `rc=0`, `229` + `224` pytest `0` lỗi, `240` Rust tests `rc=0`, `0` drift 6 bề mặt, `0` `.pyc` dưới `plugins/tdq-workflow-agy/`, `tdq_simulate_verify` `core_gate=PASS`, `tdq_archify` `current 132/132`, và toàn bộ probe bảo mật + `TDQ_LOG=0` đạt).
