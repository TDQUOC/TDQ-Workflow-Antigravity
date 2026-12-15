# PLAN — Tối ưu hiệu năng TDQ Workflow giữ nguyên chuẩn & chất lượng

Ngày: 2026-12-15 · Spec: ../spec/2026-12-15-0330-tdq-perf-optimization.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: subagent — Đề xuất chạy song song Swarm theo nhánh tách biệt (`tdq team` + `bench mo-phong`, cắt thời gian nối đuôi nhờ các đợt file rời rạc) (MẶC ĐỊNH lúc duyệt nếu user không đổi)
Trạng thái plan: HOÀN THÀNH

> **Tóm tắt dễ hiểu:** Kế hoạch chia việc làm 5 đợt rõ ràng theo từng vùng file tách biệt để các nhánh chạy song song an toàn. Ba đợt đầu vá tốc độ từ lớp khởi động, bộ nhớ đệm, đồ thị, hộp cát đến gom kiểm chứng và chạy test đa luồng. Hai đợt cuối biên dịch nhúng đủ 4 bản chạy Rust cho macOS, Linux và Windows, chạy mô phỏng thực tế trên cả 3 hệ điều hành rồi nghiệm thu trọn bộ.

## Phân bổ Model & Effort
> User được đổi `model` / `effort` lúc duyệt (`worker` chính của Swarm mặc định `gemini-4-hydrogen-xhigh`, `monitor` thích ứng nhẹ `gemini-4-carbon-low`/`gemini-4-hydrogen-high`, `qc_tester`/`redteam_reviewer` dùng `inherit`).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `plan` | Planner / Verifier | `inherit` | `xhigh` | Kiểm tra DAG, hợp đồng và 1-1 `§1c` trước khi duyệt |
| `implement` | Swarm Workers (`worker`) | `gemini-4-hydrogen-xhigh` | `xhigh` | Mỗi writer giữ `workspace: "branch"` và `Chạm:` rời rạc |
| `implement` | Monitor / Integrator | `gemini-4-carbon-low` / `gemini-4-hydrogen-xhigh` | `low` / `xhigh` | `monitor` nhẹ cảnh báo treo; `integrator` trên `inherit` |
| `qc / report` | `tdq-qc-tester`, `tdq-reviewer` | `inherit` | `xhigh` | Kiểm định độc lập mức `ultra` + xác thực đa HĐH |

## Thiết kế Trước vs Sau
Đối chiếu với bản xem trước kiến trúc đã duyệt: chuyển từ kiểm chứng nối đuôi băm toàn kho và lệch bản đa máy sang chạy thẳng bản nhị phân đồng bộ cả 4 đích, gộp lệnh kiểm chứng trùng và chạy test đa luồng tự lùi mượt, giữ nguyên khóa toàn kho cho tiêu chí chốt cuối.

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Tuân thủ Hiến chương `K-1..K-4` (`docs/kien-truc.md`: parity Rust/Python, single-writer, `<= 50` LOC/hàm, `TDQ_LOG=0`, giữ `plugins/tdq-workflow-agy/hooks.json` 3 events / 5 entries và `schema_version = 6`, không dùng chung `CARGO_TARGET_DIR` giữa các nhánh song song).

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `_read_expected_version` & `read_transcript_last_assistant_text` | `scripts/tdq_rust_cli.py`, `stop_streak.rs` (`T1.1`) | `tests/test_tdq_rust_cli.py`, `T4.2` |
| `resolveCavemanTargetSpec` & `wrap_mcp_config` | `scripts/tdq_mcp_launcher.mjs`, `caveman_config.py` (`T1.2`) | `tests/test_caveman_agy_launcher.py`, `T4.1` |
| `input_files` & `_query_graph` | `scripts/tdq_graphify.py` (`T1.3`) | `tests/test_tdq_graphify.py`, `T5.2` |
| `handle_edit_guard_v2_with_state` & `collect_sandbox_rw_dirs` | `guards.rs`, `sandbox.rs`, `tdq_sandbox.py`, `worktree.rs` (`T1.4`) | `T2.1`, `T3.1`, `tests/test_v280_phases_sandbox.py` |
| `should_skip_segment`, `detect_windows_tailscale_path_mounts`, `run_doctor_probe` | `rtk.rs`, `rtk_integration.py`, `doc_cmd.rs`, `tdq_doc_server.py`, `tdq_lsp.py` (`T1.5`) | `T4.2`, `tests/test_rtk_integration.py` |
| `run_verify_all` DAG & `compute_cone_diff_sha256` | `verify_cmd.rs`, `storage.rs`, `tdq_verify.py` (`T2.1`) | `T3.1` (`gates.rs`, `tdq_state_gates.py`), `T3.2` |
| `_validate_pytest_prereqs` & `_worker_count` | `scripts/tdq_test.py` (`T2.3`) | `T3.2`, `T4.2`, `T5.2` |
| `_stage_rust_binaries` & `bin-versions.json` | `tools/build_agy_plugin.py`, `plugins/tdq-workflow-agy/` (`T4.1`, `T4.2`) | `T5.2`, `DoD Q6` |

## P1 — Sửa nền CLI, MCP, Graphify, Guard worktree/sandbox & RTK/Tailscale/LSP
- [x] **T1.1** (e12m) Sửa đọc phiên bản plugin, giảm `exit 20` và vá đếm lượt Antigravity `Stop` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -- dispatch stop_streak && uv run pytest tests/test_tdq_rust_cli.py -q`
  - Req: `§1c#M2` · Ngoài phạm vi: `GIỮ NGUYÊN` fallback an toàn khi `TDQ_RUST_CLI=0`
  - Chạm: `scripts/tdq_rust_cli.py`, `hooks/rust/tdq-dispatch/src/cli/mod.rs`, `hooks/rust/tdq-dispatch/src/events/stop_streak.rs`, `tests/test_tdq_rust_cli.py`
  - Cần: Không
  - Giao tiếp: Consumes: `PLUGIN_ROOT/plugin.json`, `PLANNER_RESPONSE` JSONL | Produces: `_read_expected_version` chuẩn, `analyze_chat_turns` đếm đúng lượt AGY
  - Neo & Công cụ: Edit `scripts/tdq_rust_cli.py` tại `_read_expected_version` & `try_forward_to_rust_cli`; `cli/mod.rs` tại `dispatch_native_group`; `stop_streak.rs` tại `read_transcript_last_assistant_text`
  - Trước → Sau: Bỏ qua `PLUGIN_ROOT/plugin.json`, `PLANNER_RESPONSE` trả `None` → đọc chuẩn `plugin.json`, `single_spawn=True`, parse `source=="MODEL"`
  - Tiêu chí chấp nhận (EARS): KHI `Stop` đọc transcript dạng `PLANNER_RESPONSE` hoặc CLI gọi từ `PLUGIN_ROOT`, HỆ THỐNG PHẢI ghi `analyze_chat_turns >= 1` và chạy Rust trong `<= 5ms`
  - Logic cốt lõi: Sửa danh sách manifest ở `_read_expected_version`; bổ sung nhánh `source == "MODEL"` + `type == "PLANNER_RESPONSE"` trong `stop_streak.rs`
  - Ca góc hiểm & Assert: Dòng JSONL không có `response` hay câu hỏi không được tăng nhầm · `assert turns == 1`

- [x] **T1.2** (e10m) Ghim MCP binary trong cache cục bộ & gọn hóa wrapper `caveman` — Test: `node --check scripts/tdq_mcp_launcher.mjs && uv run pytest tests/test_caveman_agy_launcher.py tests/test_tdq_mcp_full_access.py -q`
  - Req: `§1c#M3` · Ngoài phạm vi: `GIỮ NGUYÊN` `plugins/tdq-workflow-agy/mcp_config.json` unwrapped tại nguồn và sanitize `&`/`!` Windows
  - Chạm: `scripts/tdq_mcp_launcher.mjs`, `scripts/caveman_config.py`, `tests/test_caveman_agy_launcher.py`, `tests/test_tdq_mcp_full_access.py`
  - Cần: Không
  - Giao tiếp: Consumes: `~/.npm/_npx/*/node_modules/.bin/*` | Produces: Direct cached bin spawn trong 1 tiến trình hoặc fallback `npx`
  - Neo & Công cụ: Edit `scripts/tdq_mcp_launcher.mjs` tại `resolveCavemanTargetSpec` & `buildSpawnSpec`; `scripts/caveman_config.py` tại `_wrap_server_entry`
  - Trước → Sau: Gọi lồng 2 tiến trình `node` + `npx -y @latest` (~`577ms`) → ưu tiên cached `.bin/*` trong 1 tiến trình (`<= 150ms`), `--upgrade-mcp` mới gọi `npx`
  - Tiêu chí chấp nhận (EARS): KHI khởi động MCP không có `--upgrade-mcp` và tìm thấy `.bin/*` cục bộ, HỆ THỐNG PHẢI chạy thẳng binary đó và lùi mượt về `npx` nếu thiếu
  - Logic cốt lõi: Quét `~/.npm/_npx/*/node_modules/.bin` theo tên gói trước `resolveNpxCliJs`; gọn hóa args ở `caveman_config.py` khi bọc user `~/.gemini/config/mcp_config.json`
  - Ca góc hiểm & Assert: Cache `.bin` hỏng hoặc Windows `.cmd` có `&` · `assert elapsed_ms <= 150`

- [x] **T1.3** (e8m) Lọc `.graphifyignore` và pre-check `(size, mtime_ns)` trong `tdq_graphify.py` — Test: `uv run pytest tests/test_tdq_graphify.py tests/test_bac_graphify.py -q`
  - Req: `§1c#M4` · Ngoài phạm vi: `GIỮ NGUYÊN` từ chối `stale` khi truyền `--strict`
  - Chạm: `scripts/tdq_graphify.py`, `tests/test_tdq_graphify.py`, `tests/test_bac_graphify.py`
  - Cần: Không
  - Giao tiếp: Consumes: `.graphifyignore`, danh sách `OUTPUT_DIRS` | Produces: `freshness()` nhanh `<= 0.5s`, `query` cảnh báo mềm thay vì `exit 1`
  - Neo & Công cụ: Edit `scripts/tdq_graphify.py` tại `OUTPUT_DIRS`, `input_files`, `_fingerprint`, `_query_graph`
  - Trước → Sau: Băm SHA-256 cả `7,205` file `docs/` mất `1.988s` và luôn báo `stale` → lọc `.graphifyignore` + loại `docs/`/`target/`/`.tdq-worktrees/`/`plugins/`, dùng `(size, mtime_ns)` trước SHA-256
  - Tiêu chí chấp nhận (EARS): KHI sửa tài liệu trong `docs/tdq/`, HỆ THỐNG PHẢI giữ trạng thái Graphify `fresh` và `status` hoàn tất `<= 0.5s`
  - Logic cốt lõi: Parse mẫu `.graphifyignore`; so khớp stat cache trước khi đọc byte SHA-256; trả kết quả kèm `stale_warning` ở `_query_graph` trừ khi `--strict`
  - Ca góc hiểm & Assert: File đổi kích thước trong cùng giây hoặc `--strict` · `assert out.stale is False`

- [x] **T1.4** (e12m) Sửa truyền `workspace_root`, miễn `[TDQ:TICK]` đa nhánh rời `Chạm:` & thêm `sccache` + Sandbox RW hai phía — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -- guards sandbox worktree && uv run pytest tests/test_v280_phases_sandbox.py tests/test_plan_tick.py -q`
  - Req: `§1c#M6` · Ngoài phạm vi: `CẤM` dùng chung một `CARGO_TARGET_DIR` toàn cục giữa các nhánh song song
  - Chạm: `hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs`, `hooks/rust/tdq-dispatch/src/sandbox.rs`, `hooks/rust/tdq-dispatch/src/cli/team_cmd/worktree.rs`, `scripts/tdq_sandbox.py`, `scripts/tdq_team.py`, `tests/test_v280_phases_sandbox.py`, `tests/test_plan_tick.py`
  - Cần: Không
  - Giao tiếp: Consumes: `workspace_root`, `state_root`, `SCCACHE_DIR` | Produces: `apply_doc_code_and_tick_gates` nhận đúng root, per-slot `target/` + `SCCACHE_NO_DAEMON=1`, sandbox RW
  - Neo & Công cụ: Edit `guards.rs` tại `handle_edit_guard_v2_with_state` (`:1460`), `check_cham_scope_guard` & `check_tick_gates`; `sandbox.rs` & `tdq_sandbox.py`; `worktree.rs` & `tdq_team.py`
  - Trước → Sau: Truyền nhầm `state_root`, khóa `[~]` ở worktree Swarm, Seatbelt chặn `sccache` IPC → truyền đúng `workspace_root`, miễn `[~]` khi `workspace_root != state_root` + `Chạm:` rời rạc, mở RW `SCCACHE_DIR` + `SCCACHE_NO_DAEMON=1` (lùi mượt nếu thiếu `sccache`)
  - Tiêu chí chấp nhận (EARS): KHI hai nhánh worktree có `Chạm:` rời rạc mở đa `[~]`, HỆ THỐNG PHẢI cho phép sửa đúng vùng của mình và chặn ngay nếu sửa chéo file
  - Logic cốt lõi: Tách `per_worker_allowed_files`; inject `SCCACHE_NO_DAEMON=1` + `SCCACHE_BASEDIRS` trên Rust & Python sandbox hoặc gỡ `RUSTC_WRAPPER` khi `--sandbox` không có `SCCACHE_DIR`
  - Ca góc hiểm & Assert: Máy chưa cài `sccache` hoặc sửa đè file ngoài `Chạm:` worker · `assert decision == Allow` khi hợp lệ & `Deny` khi chéo file
  - Dùng: `swarm`
    - Để: Điều phối đa nhánh tách khoang `workspace: "branch"` không đụng khóa `[TDQ:TICK]` | Ra: Quy chuẩn phân tách `Chạm:` và truyền `workspace_root` | Kiểm: `cargo test --locked guards` | Không dùng cho: Gộp chung `CARGO_TARGET_DIR`

- [x] **T1.5** (e10m) Đồng bộ `rtk` bỏ nén test ở `implement`, fast-path `&&` & guard/cache Tailscale + `tdq_lsp` TTL — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -- rtk doc && uv run pytest tests/test_rtk_integration.py tests/test_tdq_doc_server.py tests/test_tdq_lsp.py -q`
  - Req: `§1c#M8` · Ngoài phạm vi: `GIỮ NGUYÊN` nén `rtk` cho build, cài gói và `rtk recall`
  - Chạm: `hooks/rust/tdq-dispatch/src/events/pre_tool_use/rtk.rs`, `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs`, `scripts/rtk_integration.py`, `scripts/tdq_doc_server.py`, `scripts/tdq_lsp.py`, `scripts/tdq_setup.py`, `tests/test_rtk_integration.py`, `tests/test_tdq_doc_server.py`, `tests/test_tdq_lsp.py`
  - Cần: `T1.4`
  - Giao tiếp: Consumes: Shell tokens, `sys.platform`, `doctor` scope | Produces: Parity Py/Rust `rtk`, cache Tailscale 60s, guard `windows`/`win32`, `tdq_lsp` TTL
  - Neo & Công cụ: Edit `rtk.rs` (`:142`, `:313`) & `rtk_integration.py`; `doc_cmd.rs` (`:657`) & `tdq_doc_server.py` (`:1351`); `tdq_lsp.py` & `tdq_setup.py`
  - Trước → Sau: `rtk` nén test fail ở `implement`, Rust/Py lệch `python -m pytest`/`.tdq-worktrees`, `doc_cmd`/`tdq_doc_server` quét Win trên Mac, `doctor` chạy lặp → đồng bộ bypass test ở mọi role, rewrite cặp `&&` trực tiếp, cache Tailscale 60s + `cfg!(windows)`/`win32`, TTL cache cho `tdq_lsp check` (`--fresh` bỏ cache)
  - Tiêu chí chấp nhận (EARS): NƠI chạy lệnh test thất bại ở `implement`, HỆ THỐNG PHẢI giữ nguyên thông báo lỗi gốc và không gọi logic Tailscale Windows trên macOS/Linux
  - Logic cốt lõi: Bỏ điều kiện `audit_role` cho `is_test_runner_invocation`; đồng bộ `.tdq-worktrees`; memoize `doctor` theo fingerprint ngôn ngữ với TTL ngắn
  - Ca góc hiểm & Assert: Lệnh có pipe/redirect phức tạp hoặc cờ `--fresh` · `assert win_mounts == []` trên Mac/Linux

## P2 — Khử trùng lặp Verify DAG & Test Runner đa luồng
- [x] **T2.1** (e14m) Khử trùng lặp subcommand, reuse receipt hợp lệ, DAG song song & fail-closed diff trong `tdq verify` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked verify && uv run pytest tests/test_rust_dispatch_parity.py tests/test_sdd2_p1_ledger.py -q`
  - Req: `§1c#M1` · Ngoài phạm vi: `CẤM` cho phép `--cmd` hoặc cone diff trên mục `Q<n>` (`SPE-6`)
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/verify_cmd.rs`, `hooks/rust/tdq-dispatch/src/storage.rs`, `scripts/tdq_verify.py`, `tests/test_rust_dispatch_parity.py`, `tests/test_sdd2_p1_ledger.py`
  - Cần: `T1.4`
  - Giao tiếp: Consumes: `spec-ledger.json`, `sandbox` (`T1.4`) | Produces: `compute_cone_diff_sha256`, dedup DAG + `--serial`/`--no-cache`, offload `>32 KB` qua `tdq_ccr`
  - Neo & Công cụ: Edit `verify_cmd.rs` tại `run_single_entry` (`:323`) & `run_verify_all`; `storage.rs` tại `extract_plan_ledger_spec`; `scripts/tdq_verify.py`
  - Trước → Sau: Chạy lại lặp 10-13x `cargo test` tuần tự, gọi diff `N` lần và bỏ qua khi diff `None` → băm `(git_head, global_diff)` 1 lần, fail-closed trong `.git` nếu diff `None`, bỏ qua receipt còn hiệu lực, gộp subcommand trùng và chạy song song read-only
  - Tiêu chí chấp nhận (EARS): KHI `verify --all` chạy trên plan có nhiều `M<k>` trùng lệnh, HỆ THỐNG PHẢI thực thi mỗi subcommand duy nhất một lần và ghi nhận đủ receipt hợp lệ
  - Logic cốt lõi: Phân tách subcommand ghi vs chỉ đọc; khóa `SPE-6` kiểm `cmd_sha256` + `sandbox` + `git_head` + `diff_sha256`; bọc log `>32 KB` qua `tdq_ccr`
  - Ca góc hiểm & Assert: Lệnh mutator hoặc `--serial`/`--no-cache` hoặc diff lỗi `None` trong `.git` · `assert rc == 1` khi thiếu diff hash

- [x] **T2.3** (e12m) Mặc định `pytest -n auto`, lùi mượt `:1570`, gộp collect & bọc `>32 KB` qua `tdq_ccr` — Test: `uv run pytest tests/test_tdq_test.py tests/test_tdq_runner_integration.py -q`
  - Req: `§1c#M5` · Ngoài phạm vi: `GIỮ NGUYÊN` `result.json` digest và trường `details_complete`
  - Chạm: `scripts/tdq_test.py`, `tests/test_tdq_test.py`, `tests/test_tdq_runner_integration.py`
  - Cần: Không
  - Giao tiếp: Consumes: Môi trường `.venv`/`pytest`/`xdist` | Produces: Chạy song song mặc định khi có `xdist`, tự lùi 1 luồng khi thiếu, offload output lớn
  - Neo & Công cụ: Edit `scripts/tdq_test.py` tại `_worker_count` (`:1116`), `_collect_and_execute` (`:1325`) & `_validate_pytest_prereqs` (`:1570`)
  - Trước → Sau: Mặc định `workers=1`, báo `ERROR` ngay nếu thiếu `xdist`, luôn spawn 2 pass collect+exec → mặc định `"auto"` có probe `xdist` tự lùi mượt về `1` kèm 1 dòng log, gắn `@pytest.mark.xdist_group` cho ca chia sẻ, tái sử dụng `.venv`/`pytest` và offload `>32 KB` qua `tdq_ccr`
  - Tiêu chí chấp nhận (EARS): NẾU máy không có `pytest-xdist` khi dùng mặc định `--workers auto`, HỆ THỐNG PHẢI tự chuyển về `1` luồng và chạy đủ suite không lỗi
  - Logic cốt lõi: Probe `find_spec("xdist")` trước khi lỗi ở `:1570`; cache case inventory kết hợp chạy trực tiếp khi `fresh`/`no-receipt`
  - Ca góc hiểm & Assert: Truyền tường minh `--workers 4` khi thiếu `xdist` vs chế độ `auto` · `assert auto_fallback_rc == 0`

## P3 — Cone Diff `M<k>` (khóa toàn kho `Q<n>`), Pre-fill Mode & Tài liệu QC/Plan
- [x] **T3.1** (e12m) Băm `cone_diff_sha256` cho `M<k>`, khóa cứng `Q<n>` toàn kho & điền/suy luận `Mode thực thi:` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -- gates approve && uv run pytest tests/test_state_plan_v2_gate.py tests/test_mode_phase.py -q`
  - Req: `§1c#M7` · Ngoài phạm vi: `CẤM` nới lỏng `Q<n>` khỏi global `worktree_diff_sha256` hoặc bỏ `phase="mode"` khi thực sự chưa đặt ở cả 3 nguồn
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/state_cmd/gates.rs`, `hooks/rust/tdq-dispatch/src/cli/state_cmd/approve.rs`, `scripts/tdq_state_gates.py`, `tests/test_state_plan_v2_gate.py`, `tests/test_mode_phase.py`
  - Cần: `T2.1`
  - Giao tiếp: Consumes: `storage.rs` (`T2.1`) cone hash & hub list | Produces: Cổng `phase=report` phân biệt cone `M<k>` vs global `Q<n>` fail-closed
  - Neo & Công cụ: Edit `gates.rs` (`:485`, `:542`), `approve.rs` (`:525`, `:584`) & `tdq_state_gates.py` (`:1078`)
  - Trước → Sau: Sửa 1 file tài liệu/test của `M2` vô hiệu hóa mọi `M1..Mn`, missing diff bị bỏ qua ở `:498` → `M<k>` kiểm `cone_diff_sha256` (gồm hub lõi + test liên quan), `Q<n>` bắt buộc `worktree_diff_sha256` toàn kho và thiếu diff trong `.git` bị chặn ngay
  - Tiêu chí chấp nhận (EARS): KHI sửa file thuộc `M2`, HỆ THỐNG PHẢI giữ nguyên tính hợp lệ receipt của `M1` (nếu không chạm hub) và ép xác minh lại toàn bộ `Q<n>`
  - Logic cốt lõi: Kiểm tra danh sách hub cố định (`Cargo.toml`, `hooks.json`, `storage.rs`, `tdq_state.py`, `guards.rs`, `gates.rs`, `tdq_verify.py`, `tdq_state_gates.py`, `sandbox.rs`, `tdq_sandbox.py`); suy luận `Mode thực thi:` nếu có ngữ cảnh Swarm rõ
  - Ca góc hiểm & Assert: Thay đổi hub lõi buộc vô hiệu hóa toàn bộ `M1..Mn` · `assert is_q_entry_cone_rejected is True`

- [x] **T3.2** (e8m) Cập nhật hướng dẫn batch `ultra` QC & pre-fill `Mode thực thi:` trong `skills/` — Test: `python3 -B -X utf8 scripts/i18n_check.py skills/ agents/ && ./bin/tdq-dispatch-darwin-arm64 cli lint skills/tdq-qc-report/references/qc.md skills/tdq-plan/SKILL.md`
  - Req: `§1c#M7` · Ngoài phạm vi: `GIỮ NGUYÊN` bắt buộc chạy tươi `tron-bo` + `smoke-e2e` sau lần sửa code cuối
  - Chạm: `skills/tdq-qc-report/references/qc.md`, `skills/tdq-plan/SKILL.md`, `skills/tdq-plan/references/plan-template.md`, `tests/test_doc_lint.py`
  - Cần: `T2.1`, `T2.3`
  - Giao tiếp: Consumes: Verified receipts từ `tdq verify` / `tdq_test` | Produces: Quy tắc truyền receipt sang `tdq-qc-tester`/`tdq-reviewer` và pre-fill `Mode`
  - Neo & Công cụ: Edit `skills/tdq-qc-report/references/qc.md`, `skills/tdq-plan/SKILL.md`, `skills/tdq-plan/references/plan-template.md`
  - Trước → Sau: Coordinator và `tdq-qc-tester` cùng chạy lại trọn bộ test khi mã không đổi thêm → tái sử dụng SHA-bound receipt để QC tập trung ca biên & phản biện song song
  - Tiêu chí chấp nhận (EARS): KHI kết thúc `implement` đã có verified `tron-bo`/`verify` khớp `git_head` và diff cuối, `tdq-qc-tester` PHẢI nhận receipt thay vì chạy lặp toàn bộ nếu không sửa thêm code
  - Logic cốt lõi: Thêm quy tắc kiểm tra fresh digest trước khi tái sử dụng ở `qc.md`; cập nhật hướng dẫn suy luận `Mode` ở `tdq-plan` giữ trần token `<= 24 KB`
  - Ca góc hiểm & Assert: Xuất hiện 1 edit mới ở pha QC buộc reset chạy lại tươi toàn bộ · `assert i18n_rc == 0`

## P4 — Đóng gói 4 Binary Rust đa HĐH, Archify Master & Simulation Mac/Linux/Windows
- [x] **T4.1** (e12m) Nâng cấp đóng gói 4 binary Rust (`no skew`), đồng bộ Master Archify & kiểm chứng UI HTML — Test: `uv run pytest tests/test_tdq_simulate_verify.py tests/test_build_patches_v25.py tests/test_plugin_scripts_parity.py -q`
  - Req: `§1c#M10` · Ngoài phạm vi: `GIỮ NGUYÊN` `mcp_config.json` unwrapped tại nguồn (`_check_unwrapped_mcp_servers`)
  - Chạm: `tools/build_agy_plugin.py`, `tools/install_agy_plugin.py`, `scripts/tdq_simulate_verify.py`, `docs/tdq/models/registry/index.json`, `tests/test_tdq_simulate_verify.py`, `tests/test_build_patches_v25.py`, `tests/test_plugin_scripts_parity.py`
  - Cần: `T1.1`, `T1.2`, `T1.3`, `T1.4`, `T1.5`, `T2.3`, `T3.1`, `T3.2`
  - Giao tiếp: Consumes: Toàn bộ module đã sửa từ P1-P3 | Produces: Bộ tạo `bin-versions.json` + `SHA256SUMS` cho 4 đích, Archify `current`
  - Neo & Công cụ: Edit `tools/build_agy_plugin.py` (`_stage_rust_binaries`), `tools/install_agy_plugin.py`, `scripts/tdq_simulate_verify.py`, chạy `tdq archify sync-master`
  - Trước → Sau: Thiếu `darwin-x64`, `linux-x86_64` kẹt bản cũ `2.4.0`, bỏ qua check chéo HĐH → sinh và kiểm bắt buộc đủ `4/4` target + `bin-versions.json` + `SHA256SUMS` + Archify Master `current`
  - Tiêu chí chấp nhận (EARS): KHI đóng gói bản phát hành chuẩn, `build_agy_plugin.py` PHẢI từ chối nếu thiếu hoặc lệch phiên bản bất kỳ binary nào trong 4 hệ điều hành/kiến trúc
  - Logic cốt lõi: Thêm tiện ích tạo `bin-versions.json` hợp nhất và xác thực magic+SHA256 của cả 4 target; cập nhật nút mới vào `docs/tdq/models/registry/`
  - Ca góc hiểm & Assert: Thiếu `bin-versions.json` hoặc sai magic byte ELF/PE/Mach-O · `assert verify_4_targets is True`
  - Dùng: `chrome-devtools` (mcp)
    - Để: Kiểm tra Archify HTML & Master Portal sau đồng bộ đạt `0` lỗi console/network | Ra: Xác nhận hiển thị desktop/mobile sạch | Kiểm: `take_snapshot` + console check `0` error | Không dùng cho: Sửa logic backend
  - Dùng: `inspect-in-devtools` (mcp)
    - Để: Rà layout/DOM tương tác trên Archify BA/Master HTML khi cần soi chi tiết node | Ra: Ghi nhận kiểm tra DOM trực tiếp | Kiểm: `0` node đứt kết nối | Không dùng cho: Kiểm thử CLI thuần

- [x] **T4.2** (e15m) Build native & nhúng đủ 4 binary Rust, đồng bộ 6 bề mặt và chạy simulation trên Mac + Linux (`100.67.252.79`) + Windows (`100.70.184.78`) — Test: `python3 -B -X utf8 tools/build_agy_plugin.py --verify && python3 -B -X utf8 scripts/tdq_simulate_verify.py --json`
  - Req: `§1c#M10` · Ngoài phạm vi: `CẤM` ghi tài khoản/mật khẩu SSH vào kho mã hay log
  - Chạm: `bin/tdq-dispatch-darwin-arm64`, `bin/tdq-dispatch-linux-x86_64`, `bin/tdq-dispatch.exe`, `plugins/tdq-workflow-agy/`
  - Sinh ra: `bin/tdq-dispatch-darwin-x64`, `hooks/rust/tdq-dispatch/prebuilt/bin-versions.json`
  - Cần: `T4.1`
  - Giao tiếp: Consumes: Mã Rust & Python cuối cùng trên nhánh feat | Produces: `4/4` binary bản mới nhúng đủ + kết quả simulation Pass trên Mac, Linux & Windows 11
  - Neo & Công cụ: Build `darwin-arm64` + `darwin-x64` tại Mac, build `linux-x86_64` tại Tailscale `100.67.252.79`, build `tdq-dispatch.exe` tại Tailscale `100.70.184.78`, chạy `tools/build_agy_plugin.py`
  - Trước → Sau: Phiên bản `linux-x86_64` cũ và bản máy local `2.8.0` lệch repo → cả `4/4` target đồng bộ phiên bản mới, simulation Mac/Linux/Win đạt `0` lỗi `rc=20`, sync plugin cục bộ
  - Tiêu chí chấp nhận (EARS): KHI chạy simulation trên Mac, Linux và Windows 11 với bộ binary vừa nhúng, HỆ THỐNG PHẢI đạt `rc=0` từ Rust CLI (`<= 10ms`) và tự lùi mượt khi vắng `sccache`/`xdist`
  - Logic cốt lõi: Đồng bộ 6 bề mặt (`skills/`, `agents/`, `scripts/`, `plugins/tdq-workflow-agy/`), chép binary & metadata SHA256, chạy test mô phỏng qua Tailscale SSH sạch credential
  - Ca góc hiểm & Assert: Biến môi trường Windows `&`/`!`, đường dẫn Linux glibc vs musl, máy thiếu `sccache` · `assert cross_os_sim_ok == 3`
  - Dùng: `swarm_pane`
    - Để: Giữ bảng Overview Swarm hiển thị tiến độ các luồng build & simulation đa HĐH | Ra: Trạng thái mục tiêu & thread rõ ràng | Kiểm: `plan.json` khớp worker hoạt động | Không dùng cho: Ghi thay bảng trạng thái của TDQ

## P5 — Log & test bắt buộc
- [x] **T5.1** (e6m) Kiểm chứng dịch vụ log (`TDQ_LOG=1/0`) qua mọi CLI Rust/Python mới sửa — Test: `uv run pytest tests/test_tdq_log_rust_cli.py tests/test_tdq_log_v2.py -q`
  - Req: `§1c#M2, §1c#M8` · Ngoài phạm vi: `GIỮ NGUYÊN` stdout JSON tinh khiết khi `TDQ_LOG=1` và `0 B` stderr khi `TDQ_LOG=0`
  - Chạm: `tests/test_tdq_log_rust_cli.py`, `tests/test_tdq_log_v2.py`
  - Cần: `T4.2`
  - Giao tiếp: Consumes: Binary & script sau tích hợp `T4.2` | Produces: Bằng chứng `stderr` ISO-8601 chuẩn & `TDQ_LOG=0` sạch
  - Neo & Công cụ: Chạy test kiểm tra chuẩn nhật ký ở cả hai chế độ bật và tắt log qua CLI Rust lẫn Python
  - Trước → Sau: Thay đổi mới chưa qua kiểm tra nhiễu stdout → chứng minh `0` ký tự rác lẫn vào stdout JSON
  - Tiêu chí chấp nhận (EARS): KHI đặt `TDQ_LOG=0`, MỌI lệnh mới sửa PHẢI xuất `0 B` trên `stderr` và JSON hợp lệ trên `stdout`
  - Logic cốt lõi: Quét toàn bộ lệnh chạm từ `M1..M10` ở cả hai chế độ `TDQ_LOG=0` và `1`
  - Ca góc hiểm & Assert: Cảnh báo fallback `sccache`/`xdist` phải đi ra `stderr`, không rò sang `stdout` · `assert len(stderr_when_off) == 0`

- [x] **T5.2** (e10m) Chạy trọn bộ hồi quy đa tầng, meta-gate, i18n, Archify & kiểm chứng 0 `.pyc` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked && python3 -B -X utf8 scripts/tdq_test.py tron-bo && python3 -B -X utf8 scripts/tdq_test.py smoke-e2e --changed && python3 -B -X utf8 scripts/tdq_meta_gate.py --files skills/tdq-qc-report/references/qc.md skills/tdq-plan/SKILL.md skills/tdq-plan/references/plan-template.md docs/tdq/spec/2026-12-15-0330-tdq-perf-optimization.md docs/tdq/plan/2026-12-15-0330-tdq-perf-optimization.md && python3 -B -X utf8 scripts/i18n_check.py skills/ agents/`
  - Req: `§1c#M1, §1c#M5, §1c#M10` · Ngoài phạm vi: `CẤM` bỏ qua hoặc sửa mock thay vì test thật
  - Chạm: `tests/test_core_behavior_recovery.py`, `tests/test_rust_parity_team.py`
  - Cần: `T5.1`
  - Giao tiếp: Consumes: Trọn bộ kho mã và 4 binary phát hành từ `T4.2` | Produces: Chứng nhận xanh 100% trước khi vào pha QC `ultra`
  - Neo & Công cụ: Chạy `cargo test --locked`, `tdq test tron-bo`, `smoke-e2e --changed`, `tdq_meta_gate.py`, `i18n_check.py`, kiểm `0 .pyc`
  - Trước → Sau: Rời rạc từng test đơn lẻ → nghiệm thu đồng bộ toàn bộ parity Rust/Python, cổng `K-1..K-5` và hiệu năng đo lại
  - Tiêu chí chấp nhận (EARS): KHI chạy toàn bộ bộ kiểm thử cuối, TẤT CẢ phải thoát `0` với `0 .pyc`
  - Logic cốt lõi: Thu thập chứng cứ tươi phục vụ `Q1..Q6` và làm đầu vào sạch cho `tdq-qc-tester`/`tdq-reviewer`
  - Ca góc hiểm & Assert: Lệch byte LF giữa `scripts/` và `plugins/` hoặc sót binary `x64`/`linux` · `assert pyc_count == 0`

## Cụm song song
- **Wave 1 (5 nhánh Swarm độc lập hoàn toàn `Workspace: branch`):** `T1.1`, `T1.2`, `T1.3`, `T1.4`, `T2.3` (`Chạm:` 100% không giao nhau và sạch TCAS).
- **Wave 2 (2 nhánh độc lập `Workspace: branch`):** `T1.5` (sau `T1.4` để tránh TCAS wildcard import `pre_tool_use`), `T2.1` (sau `T1.4`).
- **Wave 3 (2 nhánh độc lập `Workspace: branch`):** `T3.1` (sau `T2.1`), `T3.2` (sau `T2.1`, `T2.3`).
- **Wave 4 (tuần tự trên nhánh tích hợp / host phối hợp):** `T4.1` -> `T4.2` (build & simulation Mac + Linux `100.67.252.79` + Win `100.70.184.78`, đồng bộ `plugins/tdq-workflow-agy/` & 4 binaries).
- **Wave 5 (tuần tự nghiệm thu cuối):** `T5.1` -> `T5.2`.

## Luật file nóng (một file, nhiều task chạm)
- `plugins/tdq-workflow-agy/` (mirror LF 6 bề mặt + `bin/`): gán **duy nhất `T4.2`** sau khi Wave 1–3 đã land sạch về nhánh tích hợp để tuyệt đối tránh xung đột merge.
- `hooks/rust/tdq-dispatch/src/storage.rs`: chỉ **`T2.1`** sở hữu chỉnh sửa ở Wave 2; **`T3.1`** (`gates.rs`) chạy ở Wave 3 chỉ tiêu thụ hàm của `T2.1`.
- `hooks/rust/tdq-dispatch/src/sandbox.rs` & `scripts/tdq_sandbox.py`: chỉ **`T1.4`** sửa ở Wave 1; **`T2.1`** chạy ở Wave 2 chỉ sử dụng.
- `tests/` các tệp thử nghiệm được chia rẽ hoàn toàn theo từng cặp `(task, file)` ở cả 5 đợt.

## Quyền lệnh bảo vệ
- git:worktree-clean — Dọn worktree cô lập trước pha QC bằng `tdq team sweep --clean --force-clean`
- git:worktree-reset — Đưa worktree trong phạm vi yêu cầu về trạng thái sạch khi xử lý xung đột
- mcp:tdq-workflow-agy_lsp — Tra cứu tham chiếu biểu tượng `find_references`/`list_symbols` trên mã nguồn Rust và Python
- mcp:tdq-workflow-agy_chrome-devtools — Kiểm tra trực quan Archify HTML & Master Portal không có lỗi console/network

## QC vòng 1
- [x] **QC1.1** (e5m) Vá `related_tests` vào `compute_cone_diff_sha256` & `path_in_cone` ở Rust lẫn Python — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked gates verify storage && PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest --with pytest-xdist python3 -B -X utf8 -m pytest tests/test_sdd2_p1_ledger.py tests/test_rust_dispatch_parity.py -q`
  - Req: `§1c#M1, §1c#M7` · Chạm: `hooks/rust/tdq-dispatch/src/storage.rs`, `hooks/rust/tdq-dispatch/src/cli/verify_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/state_cmd/gates.rs`, `scripts/tdq_verify.py`, `scripts/tdq_state_gates.py`
  - Trước → Sau: `related_tests` chưa ghép vào cone → sửa `Test:` không trùng stem cũng vô hiệu `cone_diff_sha256` đúng `SPE-6`
  - Assert: `assert c_a1 != c_a0` khi sửa `tests/custom_suite.py`
- [x] **QC1.2** (e5m) Khép chặt `resolve_external_worker_allowed_files` fail-closed & chặn `TDQ_TASK_ID` env bypass, vá `--reuse` cho `clean` & chuẩn `hooks.json` POSIX — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked guards team_cmd`
  - Req: `§1c#M6, §1c#M10` · Chạm: `hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/tests.rs`, `hooks/rust/tdq-dispatch/src/cli/team_cmd/mod.rs`, `hooks/rust/tdq-dispatch/src/cli/team_cmd/worktree.rs`, `plugins/tdq-workflow-agy/hooks.json`
  - Trước → Sau: Worktree không rõ task trả về union `[~]` → ép `Vec::new()` fail-closed khi `doing.len() > 1 || strict_sdd2`; `clean --reuse` thu hồi slot rảnh
  - Assert: `assert_eq!(d.decision, DecisionKind::Deny)` trên `src/a.rs` lẫn `src/b.rs`
- [x] **QC1.3** (e5m) Vá quoting `cmd /d /s /c` Windows ở `tdq_team.py` & `tdq_mcp_launcher.mjs` (`prepareBatchExecution`) — Test: `node --check scripts/tdq_mcp_launcher.mjs && PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest python3 -B -X utf8 -m pytest tests/test_caveman_agy_launcher.py tests/test_team_pool_cache.py tests/test_build_patches_v25.py -q`
  - Req: `§1c#M3, §1c#M6` · Chạm: `scripts/tdq_team.py`, `scripts/tdq_mcp_launcher.mjs`, `tools/patches/agy_launchers.py`
  - Trước → Sau: Nhiều token có ngoặc kép gãy trên `cmd.exe` Windows → bọc verbatim `cmd /d /s /c "<cmd>"`
  - Assert: `assert winPrep["windowsVerbatimArguments"] is True`
- [x] **QC1.4** (e5m) Vá `_PosixGroup` macOS `EPERM` (`cleanup_complete=False`), song song `smoke_ba_tang`, dọn 4 dòng i18n `scripts/` & fallback `tdq_ccr retrieve` — Test: `PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest --with pytest-xdist python3 -B -X utf8 -m pytest -n 6 tests/test_tdq_test_process.py tests/test_tdq_runner_integration.py tests/test_tdq_runtime_bench.py tests/test_tdq_ccr.py -q`
  - Req: `§1c#M4, §1c#M5, §1c#M10` · Chạm: `scripts/tdq_test_process.py`, `scripts/tdq_setup.py`, `scripts/tdq_lsp.py`, `scripts/tdq_ccr.py`
  - Trước → Sau: `os.killpg(0)` ném `PermissionError` dưới `-n 6` → kiểm ps table trước khi FAIL và khắc phục rớt `tron-bo`
  - Assert: `assert group.verify(deadline=1.0) is True` khi tiến trình đã thoát
- [x] **QC1.5** (e10m) Build lại `4/4` binary Rust ở commit vá, kiểm chứng giả lập Mac + Linux + Windows, đồng bộ plugin & chạy QC Vòng 2 — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked && python3 -B -X utf8 tools/build_agy_plugin.py --verify && python3 -B -X utf8 scripts/tdq_simulate_verify.py --json`
  - Req: `§1c#M10` · Chạm: `bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `plugins/tdq-workflow-agy/`
  - Trước → Sau: Bản binary cũ `eaa00098` thiếu vá QC1.1/QC1.2 → nhúng đủ 4 binary mới kiểm chứng 3 HĐH & 0 `.pyc`
  - Assert: `assert targets_verified == 4 and status == "PASS"`

## QC vòng 2
- [x] **QC2.1** (e5m) Vá `_PosixGroup.stop` diệt đủ thành viên `pgid` khi `EPERM`, `_posix_ps_snapshot` fail-closed (`None`), dọn docstring tiếng Việt `tdq_setup.py:533`, và teardown daemon `doc` trong `test_tdq_log_*` — Test: `PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest python3 -B -X utf8 -m pytest tests/test_tdq_test_process.py tests/test_tdq_setup.py tests/test_tdq_log_rust_cli.py tests/test_tdq_log_v21_trinh_bay.py -q`
  - Req: `§1c#M4, §1c#M5, §1c#M10` · Chạm: `scripts/tdq_test_process.py`, `scripts/tdq_setup.py`, `tests/test_tdq_test_process.py`, `tests/test_tdq_log_rust_cli.py`, `tests/test_tdq_log_v21_trinh_bay.py`
  - Trước → Sau: `killpg EPERM` bỏ sót cháu & `ps` lỗi trả `[]`; test log làm rò rỉ 19 daemon `tdq_doc_server` → diệt cả `pgid`, fail-closed `None`, dọn sạch daemon sau test
  - Assert: `assert group.verify(deadline=1.0) is False` khi `_posix_ps_snapshot` trả `None`
- [x] **QC2.2** (e5m) Khóa `.git` common-dir trước `TDQ_PROJECT_DIR`, bắt buộc `sessions`/`worktrees` khi `strict_sdd2`, giữ `/` trong `related_tests` và ràng buộc `related_tests` vào ledger/cone — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked && PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest --with pytest-xdist python3 -B -X utf8 -m pytest tests/test_sdd2_p1_ledger.py tests/test_rust_dispatch_parity.py -q`
  - Req: `§1c#M1, §1c#M6, §1c#M7` · Chạm: `hooks/rust/tdq-dispatch/src/events/pre_tool_use/swarm_scope.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/tests.rs`, `hooks/rust/tdq-dispatch/src/storage.rs`, `scripts/tdq_verify.py`, `tests/test_sdd2_p1_ledger.py`
  - Trước → Sau: Worktree lạ giả mạo nhánh `.git` qua mặt guard; `related_tests` mất `/` thư mục & chưa khóa trong `core_sha` → khóa fail-closed và băm đồng bộ Rust/Python
  - Assert: `assert res.decision == "deny"` trên worktree chưa đăng ký khi `strict_sdd2` bật
- [x] **QC2.3** (e5m) Chặn `"`/`\` cuối trong `quoteWinCmdArg`, thêm `/D` + kiểm `in_use` + `write_md` ở `worktree.rs`, fallback `.tdq-runtime/ccr` ở `tdq_ccr.py` & đồng bộ `plugins/tdq-workflow-agy/scripts/` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked team_cmd && node --check scripts/tdq_mcp_launcher.mjs && PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest python3 -B -X utf8 -m pytest tests/test_caveman_agy_launcher.py tests/test_tdq_ccr.py -q`
  - Req: `§1c#M3, §1c#M5, §1c#M6` · Chạm: `scripts/tdq_mcp_launcher.mjs`, `tools/patches/agy_launchers.py`, `hooks/rust/tdq-dispatch/src/cli/team_cmd/worktree.rs`, `hooks/rust/tdq-dispatch/src/cli/team_cmd/tests.rs`, `scripts/tdq_ccr.py`, `tests/test_caveman_agy_launcher.py`, `tests/test_tdq_ccr.py`
  - Trước → Sau: `quoteWinCmdArg` cho `"`/`\` cuối, `worktree.rs` thiếu `/D`/`in_use`/`write_md`, `tdq_ccr` chỉ fallback `cache/ccr` → vá đồng bộ và test đầy đủ
  - Assert: `assert "Unsafe" in err_msg` khi truyền trailing backslash vào `quoteWinCmdArg`
- [x] **QC2.4** (e10m) Build lại `4/4` binary Rust sau vá Vòng 2, kiểm chứng Mac + Linux + Windows, cài lại plugin cục bộ, chạy `tron-bo --fresh` và hoàn tất QC Vòng 3 — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked && python3 -B -X utf8 tools/build_agy_plugin.py --verify && python3 -B -X utf8 scripts/tdq_simulate_verify.py --json`
  - Req: `§1c#M10` · Chạm: `bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `plugins/tdq-workflow-agy/`
  - Trước → Sau: Nhị phân Vòng 1 thiếu bản vá QC2.2/QC2.3 → build lại đủ 4/4 binary, kiểm simulation 3 HĐH và đạt VERDICT: PASS Vòng 3
  - Assert: `assert targets_verified == 4 and status == "PASS"`

## Definition of Done
- [x] Q1 Khử trùng lặp & tăng tốc `tdq verify --all`, không chạy lặp subcommand, giữ `SPE-6` fail-closed — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked verify && uv run pytest tests/test_sdd2_p1_ledger.py -q`
- [x] Q2 Sửa đồng bộ phiên bản (`_read_expected_version`) & `tdq cli --expect-version` `<= 10ms` không `rc=20`, vá `PLANNER_RESPONSE` `Stop` — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -- dispatch stop_streak && uv run pytest tests/test_tdq_rust_cli.py -q`
- [x] Q3 Ghim MCP cached bin cục bộ (`<= 150ms`), giữ `mcp_config.json` unwrapped tại nguồn & bảo vệ `&`/`!` Windows — `node --check scripts/tdq_mcp_launcher.mjs && uv run pytest tests/test_caveman_agy_launcher.py tests/test_tdq_mcp_full_access.py -q`
- [x] Q4 Lọc `.graphifyignore`/`docs/` trong `tdq_graphify.py` (`<= 0.5s`) & TTL cache `tdq_lsp.py` (`<= 0.4s`) — `uv run pytest tests/test_tdq_graphify.py tests/test_tdq_lsp.py -q`
- [x] Q5 Test `-n auto` + fallback `1` worker + `rtk` bypass test fail + `tdq_ccr` `>32 KB`, `sccache`/worktree `[~]` & Tailscale cache/guard — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -- guards sandbox rtk doc && uv run pytest tests/test_tdq_test.py tests/test_rtk_integration.py tests/test_tdq_doc_server.py -q`
- [x] Q6 Nhúng đủ `4/4` binary Rust (`darwin-arm64`, `darwin-x64`, `linux-x86_64`, `tdq-dispatch.exe`) + `bin-versions.json` + `SHA256SUMS` vào release (không `--allow-host-only-skew`), simulation PASS trên Mac + Linux (`100.67.252.79`) + Windows (`100.70.184.78`) & đồng bộ plugin cục bộ `0 .pyc` — `python3 -B -X utf8 tools/build_agy_plugin.py --verify && python3 -B -X utf8 scripts/tdq_simulate_verify.py --json && python3 -B -X utf8 scripts/tdq_meta_gate.py --files skills/tdq-qc-report/references/qc.md skills/tdq-plan/SKILL.md skills/tdq-plan/references/plan-template.md docs/tdq/spec/2026-12-15-0330-tdq-perf-optimization.md docs/tdq/plan/2026-12-15-0330-tdq-perf-optimization.md && python3 -B -X utf8 scripts/i18n_check.py skills/ agents/`
