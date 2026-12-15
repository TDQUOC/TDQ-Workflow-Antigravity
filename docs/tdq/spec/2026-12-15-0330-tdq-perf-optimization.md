# SPEC — Tối ưu hiệu năng TDQ Workflow giữ nguyên chuẩn & chất lượng

Ngày: 2026-12-15 · Bản: 1.0 · Brief: ../brief/2026-12-15-0330-tdq-perf-optimization.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: build · Domain: code-build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** TDQ hiện chậm đi vì chạy kiểm chứng lặp nhiều lần theo thứ tự nối đuôi. Chỉ một sửa đổi nhỏ cũng làm mất hiệu lực kết quả cũ trên toàn kho mã, kèm bật công cụ ngoài qua mạng và lệch bản cài trên nhiều hệ điều hành. Đợt vá này gộp kiểm chứng chạy song song, dùng cache biên dịch riêng theo nhánh và ghim công cụ cục bộ. Đồng thời hệ thống sẽ biên dịch và nhúng đủ bản chạy Rust cho macOS, Linux lẫn Windows vào bản phát hành, giữ nguyên mọi hàng rào chất lượng.

## 1. Mục tiêu & phạm vi
- **Mục tiêu:** Rút ngắn đáng kể tổng thời gian thực thi toàn chu trình (từ trung vị `184.6m` ở `v2.7–v2.8` hướng về ngưỡng `<= 60m` cho request `full` thông thường) bằng cách triệt tiêu thao tác lặp ở `tdq verify`, `tdq_test`, build Rust đa nhánh, `tdq_graphify`, MCP launcher, `rtk` và các pha `approve`/`qc`, đồng thời sửa bug `analyze_chat_turns == 0` trên transcript Antigravity.
- **Trong phạm vi (`P0 + P1 + P2` + Multi-OS Release Embedding):** Khử trùng lặp và chạy song song an toàn trong `verify_cmd.rs`/`storage.rs`/`tdq_verify.py` (kèm fail-closed diff hash trong git repo ở `verify_cmd.rs:323`, `gates.rs:485`, `tdq_state_gates.py:1078`); băm vùng ảnh hưởng (`cone`) cho `M<k>` và khóa cứng toàn kho cho `Q<n>`; đồng bộ version & giảm `exit 20` trong `tdq_rust_cli.py`/`cli/mod.rs`; sửa `stop_streak.rs` nhận diện `source="MODEL"`/`PLANNER_RESPONSE`; ghim cache local bin trong `tdq_mcp_launcher.mjs` & `caveman_config.py` (giữ `plugins/tdq-workflow-agy/mcp_config.json` unwrapped theo `build_agy_plugin.py`); sửa `.graphifyignore` và `query`/`status` trong `tdq_graphify.py`; bật `--workers auto` mặc định + fallback mượt ở `tdq_test.py:1570` + gộp pass thu thập + offload `>32 KB` qua `tdq_ccr`; tích hợp `sccache` + `SCCACHE_NO_DAEMON=1` + `SCCACHE_DIR` RW đồng bộ hai phía `sandbox.rs` & `scripts/tdq_sandbox.py` và `worktree.rs`; sửa `guards.rs:1460` truyền đúng `workspace_root` (thay `state_root`) để miễn `[TDQ:TICK]` đa nhánh chỉ khi `workspace_root != state_root` và `check_cham_scope_guard` rời rạc theo worker; tái sử dụng receipt trong `qc.md` + điền sẵn `Mode thực thi:` trong `tdq-plan`/`approve.rs`; tắt `rtk` nén test luôn cả ở `implement` (`rtk.rs:142`) + đồng bộ `.tdq-worktrees` với `rtk_integration.py`; thêm guard `cfg!(windows)`/`win32` + cache Tailscale 60s ở cả `doc_cmd.rs:657` & `tdq_doc_server.py:1351` và cache `tdq_lsp.py` `doctor` TTL; cuối cùng biên dịch native và nhúng đủ 4 binary Rust (`darwin-arm64`, `darwin-x64`, `linux-x86_64`, `tdq-dispatch.exe`) + `bin-versions.json` + `SHA256SUMS` vào `bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `plugins/tdq-workflow-agy/bin/` và release (không `--allow-host-only-skew`), kèm chạy simulation test thực tế trên macOS, Linux Tailscale (`100.67.252.79`) và Windows 11 Tailscale (`100.70.184.78`).
- **NGOÀI phạm vi:** Không chia sẻ chung một thư mục build Rust toàn cục giữa các nhánh song song; không bỏ kiểm tra trọn bộ ở cổng `Q<n>`; không nới lỏng `spec-ledger`, `Chạm:` hay bất biến `K-1..K-5`; hoãn cơ chế `pytest-testmon` tự động sang hậu bản phát hành này.

## 1b. Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ | Đã tổng hợp chuẩn SOTA (`cargo-nextest`, `sccache`, Turborepo/Bazel, `pytest-xdist`, Anthropic Context Eng & MCP) trong `docs/tdq/research/2026-12-15-0330-tdq-perf-optimization.md` |
| Interview | BỎ | Miễn `--no-ask-reason followup` vì Vòng 1 đã chốt `1a 2a 3đúng 4 tự lùi mượt` trong chat; bug `Stop` hook chưa đọc `PLANNER_RESPONSE` nằm trong `M2` |
| PRE-SPEC-UX-AUDIT | CÓ | PASS (2 vòng rà soát `tdq-reviewer`, đóng đủ 5 lỗi CRIT/HIGH/MED trước render Archify) |
| QC độc lập (agent) | CÓ | `muc_qc=ultra` — thay đổi chạm lõi `PreToolUse`, `verify`, `sandbox`, `state_cmd`, launcher đa HĐH |

## 1c. Hoàn chỉnh MVP
Archetype: A3 pipeline-cli
| ID | Hạng mục | Trạng thái | Tiêu chí EARS (5 mẫu: Luôn/KHI/KHI ĐANG/NẾU LỖI/NƠI -> PHẢI) | Oracle (Example-GWT/Property/Metric) | Đối chiếu |
|---|---|---|---|---|---|
| M1 | Khử trùng lặp, idempotency receipt & DAG song song `tdq verify` | INCLUDED | KHI chạy kiểm chứng toàn bộ (`--all`), PHẢI băm `git_head` và diff một lần, tái sử dụng receipt idempotency (`cmd_sha256`, `sandbox`, `git_head`, diff hash khớp — fail-closed nếu thiếu diff hash trong `.git`), và chạy mỗi subcommand đúng một lần (song song lệnh chỉ đọc, tuần tự lệnh ghi, hỗ trợ `--serial` rollback). | Metric: `run_verify_all` giảm >= 50% số lệnh con thực thi trên Plan nhiều `M<k>`; Property: `SPE-6` guardrail cấm `--cmd`, cấm cone trên `Q<n>`, và thiếu diff hash luôn `exit 1`. | §2#1, §2#2 |
| M2 | Đồng bộ version, giảm `exit 20` & vá đếm lượt Antigravity `Stop` | INCLUDED | KHI `tdq_rust_cli` kiểm tra phiên bản từ thư mục plugin hoặc khi `Stop` đọc transcript dạng `source="MODEL"`, PHẢI đọc đúng `plugin.json` tại `PLUGIN_ROOT`, thực thi trực tiếp các CLI nội bộ ổn định (`graphify status`, `doc url` tĩnh, `domains`) và tăng `analyze_chat_turns` khi tin nhắn cuối thuộc lượt khám phá. | Metric: `tdq cli` tránh fallback Python `31.2ms` giữ độ trễ `<= 5ms`; Example-GWT: Given transcript `PLANNER_RESPONSE` có bảng Markdown When Stop fires Then `analyze_chat_turns == 1`. | §2#3, §2#4 |
| M3 | Ghim MCP local bin & bỏ wrapper Node lồng | INCLUDED | KHI khởi động MCP server (`chrome-devtools`, `tavily-primary`) mà không truyền cờ nâng cấp mạng, PHẢI phân giải và chạy trực tiếp binary trong cache `~/.npm/_npx/.../.bin` dưới một tiến trình wrapper đơn tại `tdq_mcp_launcher.mjs` & `caveman_config.py` (giữ `plugins/tdq-workflow-agy/mcp_config.json` unwrapped theo `build_agy_plugin.py`), NẾU thiếu cache mới tự lùi mượt sang `npx -y @latest` kèm giữ nguyên bảo vệ ký tự `&`/`!` trên Windows. | Metric: thời gian khởi chạy MCP check giảm từ `577.7ms` xuống `<= 150ms` trên máy đã cache; Portability check `0` lỗi. | §2#5 |
| M4 | Lọc `.graphifyignore` & fast-stat trong `tdq_graphify.py` | INCLUDED | Luôn áp dụng mẫu loại trừ `.graphifyignore` cùng `docs/`, `target/`, `.tdq-worktrees/`, `plugins/` trong bước quét đầu vào, dùng pre-check `(size, mtime_ns)` trước SHA-256, và cập nhật mọi caller `query` để chỉ cảnh báo nhẹ khi drift mềm trừ khi có `--strict`. | Metric: `tdq_graphify.py status` giảm từ `1.988s` (băm cả `docs/`) xuống `<= 0.5s` và không còn báo stale giả khi chỉ sửa tài liệu `docs/tdq/`. | §2#6 |
| M5 | Mặc định `pytest -n auto`, fallback mượt & offload `>32 KB` | INCLUDED | KHI chạy `tdq_test` (`vung-cham`, `smoke-e2e`, `tron-bo`), PHẢI mặc định `--workers auto` (`min(6, cpu_count)`) tôn trọng `@pytest.mark.xdist_group`, gộp lượt `--collect-only`, dùng `.venv`/`pytest` sẵn có, bọc đầu ra `>32 KB` qua `tdq_ccr`, NẾU thiếu `pytest-xdist` tại bước kiểm điều kiện PHẢI tự lùi mượt sang `1` luồng kèm log chuẩn thay vì báo lỗi `ERROR`. | Property: chạy song song hoặc fallback không làm mất case inventory hay hỏng `result.json` digest (`red->green`) và output `>32 KB` không tràn ngữ cảnh. | §2#7 |
| M6 | Cache `sccache` in-process, sandbox RW hai phía & đa `[~]` worktree | INCLUDED | KHI mở worktree hoặc chạy Swarm `branch`, PHẢI cấp `target/` riêng từng khoang kết hợp `RUSTC_WRAPPER=sccache` + `SCCACHE_BASEDIRS` + `SCCACHE_NO_DAEMON=1`, mở RW `SCCACHE_DIR` đồng bộ hai phía Rust/Python sandbox (hoặc bỏ `RUSTC_WRAPPER` khi thiếu), sửa lỗi truyền nhầm `state_root` thành `workspace_root` ở `guards.rs` và chỉ miễn `doing_count > 1` khi `workspace_root != state_root` với `Chạm:` per-worker không chồng chéo. | Property: 0 dùng chung `CARGO_TARGET_DIR` toàn cục giữa nhánh song song; Seatbelt không kẹt IPC daemon `sccache`; `check_cham_scope_guard` chặn mọi sửa chéo file giữa worker. | §2#8, §2#9 |
| M7 | Băm cone `M<k>` (cấm trên `Q<n>`), gom QC `ultra` & `Mode` | INCLUDED | KHI xác minh `M<k>` hoặc chuyển pha `plan -> implement -> qc`, PHẢI kiểm tra `cone_diff_sha256` (`allowed_files` + test liên quan + hub lõi) cho `M<k>` trong khi CẤM TUYỆT ĐỐI cone trên `Q<n>` (luôn giữ global `worktree_diff_sha256` theo `SPE-6`), điền sẵn gợi ý `Mode thực thi:` ở `plan` và truyền verified receipts vào `tdq-qc-tester`/`tdq-reviewer` chạy song song. | Example-GWT: Given sửa 1 dòng file thuộc `M2` When kiểm tra ledger Then receipt `M1` vẫn hợp lệ nhưng `Q1` bắt buộc verify lại; `Q<n>` cone luôn bị từ chối. | §2#1, §2#2, §2#10 |
| M8 | Tắt `rtk` cho test fail ở `implement`, fast-path `&&` & cache Tailscale/LSP | INCLUDED | NƠI thực thi lệnh kiểm thử ở cả `implement` và `qc`, PHẢI bỏ qua nén `rtk` cho test runner bất kể vai trò (đồng bộ `.tdq-worktrees` giữa Rust/Python; log `>32 KB` xử lý trong `tdq_test`/`tdq_verify` qua `tdq_ccr`), mở rộng rewrite `&&`, khóa `detect_windows_tailscale_path_mounts` ở cả `doc_cmd.rs` & `tdq_doc_server.py` theo `windows`/`win32` + cache 60s, và thêm TTL cache cho `tdq_lsp.py doctor`. | Metric: giảm `rtk rewrite` `50ms` trên cặp lệnh `&&`, bỏ quét Windows trên macOS ở cả Rust lẫn Python, và giảm lặp `tdq_lsp check` (`1.376s`). | §2#11, §2#12 |
| M9 | Tự động chọn test theo đồ thị coverage (`pytest-testmon`) | DEFERRED | Dự kiến sau `v2.9.0`: khi tách ổn định `.testmondata` theo từng worker `xdist` mới bổ sung để tránh bỏ sót phụ thuộc động ở fixture Python. | Metric: 0 case miss trên suite `test_tdq_runner_integration.py`. | — |
| M10 | Build đa HĐH, nhúng 4 binary Rust vào release & simulation Mac/Linux/Win | INCLUDED | KHI đóng gói phát hành, PHẢI biên dịch và xác thực magic+version+`bin-versions.json`+`SHA256SUMS` cho cả 4 binary Rust (`darwin-arm64`, `darwin-x64`, `linux-x86_64` trên máy Tailscale Linux `100.67.252.79`, `tdq-dispatch.exe` trên Tailscale Windows 11 `100.70.184.78`), nhúng đủ vào `bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `plugins/tdq-workflow-agy/bin/` và `build_agy_plugin.py` không dùng `--allow-host-only-skew`, đồng thời chạy simulation test end-to-end trên cả 3 HĐH nhằm giảm tối đa `rc=20`/Python fallback. | Metric: `4/4` target binary khớp phiên bản phát hành (`0` lệch `2.4.0`/`2.8.0`), `tdq_simulate_verify.py` & hook/CLI/MCP/Tailscale simulation trên Mac/Linux/Win đạt `0` lỗi và `0` fallback bất thường. | §2#13 |

## 2. Đầu ra cụ thể
| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Bộ khử trùng lặp, reuse & DAG song song trong verify | `hooks/rust/tdq-dispatch/src/cli/verify_cmd.rs`, `hooks/rust/tdq-dispatch/src/storage.rs` | `cargo test --locked` pass case dedup, fresh skip, `--serial`, `--no-cache`, fail-closed diff |
| 2 | Băm cone `M<k>` (giữ toàn kho `Q<n>`) & auto-settle mode | `hooks/rust/tdq-dispatch/src/cli/state_cmd/{gates.rs,approve.rs}`, `scripts/tdq_verify.py`, `scripts/tdq_state_gates.py` | Parity test Rust/Python pass cho `M<k>` cone + `Q<n>` global + hub invalidation |
| 3 | Sửa `_read_expected_version` & giảm `exit 20` CLI dispatch | `scripts/tdq_rust_cli.py`, `hooks/rust/tdq-dispatch/src/cli/{mod.rs,scanners.rs,doc_cmd.rs}` | Probe với `2.8.x` trả `rc=0` trong `<= 5ms` từ thư mục plugin lẫn repo |
| 4 | Nhận diện transcript Antigravity `source="MODEL"` trong `Stop` | `hooks/rust/tdq-dispatch/src/events/stop_streak.rs` | Unit test giả lập `PLANNER_RESPONSE` tăng `analyze_chat_turns >= 1` |
| 5 | Ghim local bin cached MCP & bỏ nested wrapper | `scripts/tdq_mcp_launcher.mjs`, `scripts/caveman_config.py`, `plugins/tdq-workflow-agy/mcp_config.json` (verify unwrapped) | Micro-bench cached bin `<= 150ms`; fallback `npx` khi cache miss; test Win `&`/`!` pass; `check_bundle_portability` pass |
| 6 | Sửa lọc `.graphifyignore` & fast-stat cache | `scripts/tdq_graphify.py` | `tdq_graphify.py status` bỏ qua `docs/`/`target/` và chạy `<= 0.5s` |
| 7 | `pytest -n auto` mặc định, fallback `:1570` & offload `>32 KB` `tdq_ccr` | `scripts/tdq_test.py` | Test fallback mượt ở `:1570` khi thiếu `xdist`, nhóm `xdist_group` và bọc `>32 KB` qua `tdq_ccr` |
| 8 | `sccache` in-process (`SCCACHE_NO_DAEMON=1`) & Sandbox RW hai phía | `hooks/rust/tdq-dispatch/src/cli/team_cmd/worktree.rs`, `hooks/rust/tdq-dispatch/src/sandbox.rs`, `scripts/tdq_sandbox.py`, `scripts/tdq_team.py` | Test parity Rust/Python sandbox chứa `SCCACHE_DIR` + `SCCACHE_NO_DAEMON=1`, slot không dùng chung `target/` |
| 9 | Sửa truyền `workspace_root` & miễn `[TDQ:TICK]` + `Chạm:` per-worker | `hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs` | Unit test truyền đúng `workspace_root` (`:1460`), worktree ngoài `.tdq-worktrees/` chỉ được sửa đúng `Chạm:` rời rạc |
| 10 | Batch `ultra` QC receipt reuse & pre-fill Plan mode | `skills/tdq-qc-report/references/qc.md`, `skills/tdq-plan/SKILL.md`, `skills/tdq-plan/references/plan-template.md` | `doc_lint` & `i18n_check` exit `0` trên toàn bộ skill/template |
| 11 | Tắt `rtk` nén test luôn (cả `implement`) + đồng bộ `.tdq-worktrees` & `&&` | `hooks/rust/tdq-dispatch/src/events/pre_tool_use/rtk.rs`, `scripts/rtk_integration.py` | Parity test bỏ qua `pytest` ở mọi role, `.tdq-worktrees` khớp giữa Py/Rust, rewrite `&&` pass 100% |
| 12 | Guard `windows`/`win32` + cache Tailscale 60s & `tdq_lsp doctor` TTL | `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs`, `scripts/tdq_doc_server.py`, `scripts/tdq_lsp.py`, `scripts/tdq_setup.py`, `plugins/tdq-workflow-agy/` | Unit test `doc_cmd.rs:657` & `tdq_doc_server.py:1351` không quét Win trên Mac, cache 60s & TTL LSP pass; sync plugin |
| 13 | Build đa HĐH, nhúng 4 binary Rust + `bin-versions.json` & simulation test trên Mac/Linux/Win | `bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `plugins/tdq-workflow-agy/bin/`, `tools/build_agy_plugin.py`, `tools/patches/`, `scripts/tdq_simulate_verify.py` | `build_agy_plugin.py` pass không `--allow-host-only-skew` với `4/4` target (`darwin-arm64`, `darwin-x64`, `linux-x86_64`, `tdq-dispatch.exe`) + `SHA256SUMS`; simulation & unit test PASS trên Mac, Linux (`100.67.252.79`), Win (`100.70.184.78`) |

## 2b. Ranh giới module
| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào |
|---|---|---|---|
| Verify Engine & Storage | `hooks/rust/tdq-dispatch/src/cli/verify_cmd.rs`, `hooks/rust/tdq-dispatch/src/storage.rs`, `scripts/tdq_verify.py` | `gates.rs`, `sandbox.rs`, `anti_hang.rs` | §2#1, §2#2 |
| State Gates & Lifecycle | `hooks/rust/tdq-dispatch/src/cli/state_cmd/gates.rs`, `hooks/rust/tdq-dispatch/src/cli/state_cmd/approve.rs`, `scripts/tdq_state_gates.py` | `storage.rs`, `doc_lint_cmd` | §2#2 |
| Rust Hook Guards & CLI Dispatch | `hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/rtk.rs`, `hooks/rust/tdq-dispatch/src/events/stop_streak.rs`, `hooks/rust/tdq-dispatch/src/cli/mod.rs`, `hooks/rust/tdq-dispatch/src/sandbox.rs`, `scripts/tdq_sandbox.py`, `scripts/tdq_rust_cli.py`, `scripts/rtk_integration.py` | `protocol.rs`, `storage.rs` | §2#3, §2#4, §2#8, §2#9, §2#11 |
| MCP & Tool Launchers | `scripts/tdq_mcp_launcher.mjs`, `scripts/tdq_graphify.py`, `scripts/tdq_lsp.py`, `scripts/tdq_setup.py`, `scripts/tdq_doc_server.py`, `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs`, `scripts/caveman_config.py`, `plugins/tdq-workflow-agy/mcp_config.json` | `utf8_io.py`, `tdq_rust_cli.py` | §2#5, §2#6, §2#12 |
| Test Runner & Worktree Pool | `scripts/tdq_test.py`, `scripts/tdq_team.py`, `hooks/rust/tdq-dispatch/src/cli/team_cmd/worktree.rs` | `tdq_test_process.py`, `tdq_test_receipt.py` | §2#7, §2#8 |
| Workflow Guidance & Packaging | `skills/tdq-qc-report/references/qc.md`, `skills/tdq-plan/SKILL.md`, `skills/tdq-plan/references/plan-template.md`, `plugins/tdq-workflow-agy/`, `bin/`, `tools/build_agy_plugin.py`, `tools/install_agy_plugin.py`, `hooks/rust/tdq-dispatch/prebuilt/`, `scripts/tdq_simulate_verify.py` | `docs/tdq/models/registry/`, `.github/workflows/build-rust-hooks.yml` | §2#10, §2#12, §2#13 |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc
```mermaid
flowchart LR
  Init["Mở phiên & Công cụ"] --> Dispatch["Chạy Rust trực tiếp không fallback chậm"]
  Init --> MCP["Khởi động MCP từ gói đã lưu cục bộ"]
  Init --> Graph["Quét đồ thị bỏ qua tài liệu thừa"]
  Dispatch --> Work["Làm việc song song theo từng khoang nhánh"]
  Work --> Build["Biên dịch Rust dùng chung cache và target riêng"]
  Work --> Verify["Gom kiểm chứng trùng chạy song song phần chỉ đọc"]
  Verify --> Cone["Kiểm tra đổi thay theo vùng riêng và khóa toàn kho ở bước cuối"]
  Cone --> QC["Kiểm định độc lập tập trung ca biên không chạy lặp thừa"]
```
Bảng tóm tắt thay đổi luồng chính:
| Khía cạnh | Trước | Sau |
|---|---|---|
| Luồng kiểm chứng và công cụ | Chạy tuần tự lặp lệnh, băm toàn kho mỗi bước, gọi công cụ ngoài qua mạng và rẽ chậm về Python | Băm trạng thái một lần, gộp lệnh trùng, dùng bộ nhớ đệm biên dịch chia sẻ an toàn và chạy thẳng công cụ cục bộ |

## 3. Cách tiếp cận & lý do
- **Delta:** `MODIFIES verify_cmd`, `MODIFIES state_gates`, `MODIFIES pre_tool_use`, `MODIFIES stop_streak`, `MODIFIES tdq_test`, `MODIFIES tdq_graphify`, `MODIFIES tdq_mcp_launcher`, `MODIFIES tdq_rust_cli`, `MODIFIES worktree_sandbox`
- **Drivers:** Dữ liệu thực đo từ 236 request cho thấy phần tốn thời gian nhất nằm ở chuỗi kiểm chứng lặp, test đơn luồng, build nguội đa nhánh, `exit 20` fallback do lệch bản cài và vòng lặp kiểm định chồng chéo, trong khi vẫn bắt buộc bảo toàn chuẩn `K-1..K-5`, `SPE-6`, `Chạm:` và tự lùi mượt nếu thiếu tool ngoài.
- **Options & Outcome (MADR-lite):**
  1. Chọn **tách `target/` theo slot worktree + `RUSTC_WRAPPER=sccache` (`SCCACHE_BASEDIRS`)** thay vì **dùng chung một `CARGO_TARGET_DIR` toàn cục**, vì chuẩn Cargo/sccache chứng minh trỏ chung `CARGO_TARGET_DIR` giữa các `git worktree` song song gây tranh chấp `.cargo-lock` và nhiễm chéo `.rlib` (trừ khi bật flag unstable).
  2. Chọn **cone invalidation có danh sách hub lõi bắt buộc cho `M<k>` + global `worktree_diff_sha256` cho `Q<n>`** thay vì **global hash toàn bộ hoặc testmon SQLite ép buộc**, vì giúp cắt chạy lại thừa ở `M<k>` mà giữ 100% bảo đảm tích hợp toàn kho ở cổng `Q<n>`.
  3. Chọn **ghim binary cached `~/.npm/_npx/.../.bin/*` có cờ `--upgrade-mcp` và fallback mượt sang `npx`** thay vì **luôn gọi `npx -y @latest`**, vì giảm ~`480ms` mỗi lần bật MCP và tránh phụ thuộc mạng khi khởi động.
- **Consequences:** Cần đồng bộ parity đầy đủ giữa Rust và Python (`K-1`), cập nhật Master Registry Archify (`K-5`), biên dịch native và nhúng đủ 4 binary Rust (`darwin-arm64`, `darwin-x64`, `linux-x86_64`, `tdq-dispatch.exe`) + `bin-versions.json` + `SHA256SUMS` qua macOS + máy Tailscale Linux (`100.67.252.79`) + máy Tailscale Windows (`100.70.184.78`), chạy simulation test thực tế trên cả 3 máy và đồng bộ plugin cài cục bộ khi bàn giao. Tuyệt đối không lưu thông tin xác thực SSH vào repo hay log.

## 3b. Năng lực & công cụ
| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report`, `tdq-setup` | `plugin:tdq-workflow-agy` | NỀN | Bộ khung điều phối TDQ xuyên suốt vòng đời request |
| `swarm` | `builtin` | DÙNG | Điều phối tác tử nghiên cứu và thi công song song theo nhánh tách biệt |
| `swarm_pane` | `builtin` | DÙNG | Cập nhật Overview UI trong suốt phiên chạy Swarm |
| `chrome-devtools` | `plugin:chrome-devtools-plugin` | DÙNG | Kiểm tra Archify BA preview HTML và báo cáo trực quan |
| `inspect-in-devtools` | `plugin:chrome-devtools-plugin` | DÙNG | Soi chi tiết DOM/layout trên Archify HTML khi cần ở pha đóng gói |
| `Khác (20)` (`a11y-debugging`, `cookie-debugging`, `debug-optimize-lcp`, `memory-leak-debugging`, `troubleshooting`, `google-antigravity-sdk` + 14 built-in khác) | `plugin` / `builtin` | KHÔNG | `khác lĩnh vực` (xem chi tiết từng tên tại Brief) |

## 3c. Giải thuật & Xử lý cốt lõi
- **Bước `verify --all` DAG:** 1) Tính `(git_head, global_diff)` một lần duy nhất; 2) Kiểm tra hợp lệ receipt sẵn có cho `M<k>` (theo `cone_diff_sha256` gồm `allowed_files` + test liên kết + hub) và `Q<n>` (theo `global_diff`), bỏ qua entry đã đạt; 3) Chuẩn hoá và khử trùng lặp subcommand con trong tập `entries` còn lại (`cmd_sha256`, `cwd`, `sandbox`); 4) Phân loại subcommand chỉ đọc (`test`, `lint`, `check`) chạy trên pool song song có giới hạn (`--serial` để tắt), subcommand build/ghi chạy tuần tự có thứ tự; 5) Ghi nguyên tử kết quả + receipt tới mọi entry chia sẻ cùng subcommand.
- **Bước `tdq_graphify` & `tdq_mcp_launcher`:** Đọc `.graphifyignore` một lần bằng chuẩn match thư mục/glob + loại `OUTPUT_DIRS` (`docs`, `target`, `.tdq-worktrees`, `plugins`), pre-check `(size, mtime_ns)` chỉ băm SHA-256 file đổi. Ở `tdq_mcp_launcher`, quét `~/.npm/_npx/*/node_modules/.bin/<bin>` khớp tên gói trước khi fallback `npx` (trừ khi truyền `--upgrade-mcp`).
- **Bước `stop_streak` & `guards`:** Ở `read_transcript_last_assistant_text`, bổ sung nhánh đọc dòng JSONL có `source == "MODEL"` và `type == "PLANNER_RESPONSE"`, trích `response`/`content`/`text` tương đương `"role": "assistant"`. Ở `check_tick_gates`, bỏ qua khóa `doing_count > 1` khi `workspace_root != state_root` và file sửa nằm đúng `Chạm:` rời rạc của worker đó.
- **Hợp đồng:** Time $O(F + U)$ với $F$ là số file trong phạm vi cho phép (loại bỏ hàng nghìn file `docs/`) và $U$ là số lệnh con duy nhất thay vì $\sum M_k$; Space $O(U + N_{entries})$. **Ca góc hiểm:** Nếu hai nhánh song song không khai báo `Chạm:` rời rạc -> `check_cham_scope_guard` fail-closed từ chối; nếu `sccache` hoặc `pytest-xdist` vắng trên máy -> tự lùi mượt về biên dịch/chạy tuần tự kèm 1 dòng log stderr chuẩn (`TDQ_LOG=0` tôn trọng).

| Trạng thái/Đầu vào | Điều kiện (Guard) | Kết quả | Xử lý an toàn |
|---|---|---|---|
| `verify --all` có `--cmd` hoặc sửa tay receipt | Kiểm tra `SPE-6` (`cmd_sha256` + `spec_ledger_sha256`) | Từ chối `exit 1` | Fail-closed không cấp receipt |
| Worktree nhánh ngoài `.tdq-worktrees/` sửa code | `workspace_root != state_root` & file nằm trong `Chạm:` | Cho phép mở đa `[~]` | Nếu chồng chéo `Chạm:` chặn ngay ở merge/scope |
| Cache `~/.npm/_npx` thiếu hoặc hỏng bin | Kiểm tra file thực thi tồn tại & trả lỗi khởi chạy | Tự lùi sang `npx -y @latest` | In 1 dòng cảnh báo stderr (không crash) |
| Máy thiếu `sccache` hoặc `pytest-xdist` | Probe `command -v` / `importlib.util.find_spec` | Tự lùi sang `cargo`/1-worker | Ghi log lý do theo `TDQ_LOG`, giữ nguyên kết quả exit |

## 3d. Mental Model cho Fresher Dev
- **Ẩn dụ:** Thay vì mỗi người tự dựng kho vật liệu riêng rồi mỗi lần nghiệm thu lại kiểm tra lại cả công trường từ đầu, hệ thống gom bài kiểm tra trùng tên vào một lượt chạy chung, chia khoang làm việc riêng nhưng dùng chung bộ nhớ đệm biên dịch an toàn.
- **Thuật ngữ:** Kiểm chứng theo vùng ảnh hưởng: chỉ chạy lại kiểm tra liên quan phần vừa sửa, vẫn khóa toàn bộ ở bước chốt cuối.

## 4. Yêu cầu bắt buộc
- Tuân thủ nghiêm `K-3`: mỗi hàm thêm hoặc tách mới `<= 50` dòng vật lý (`cyc <= 10`, `cog <= 15`), bất biến mặc định, không nuốt lỗi, `TDQ_LOG=0` tắt log stderr giữ `stdout` JSON tinh khiết, viết test `red -> green` trước khi sửa code và chạy đầy đủ parity Rust/Python (`K-1`).

## 5. Ràng buộc & rủi ro
- Trích Hiến chương `docs/kien-truc.md`: chạm **`K-1`** (parity Rust/Python giữa `verify_cmd.rs`/`tdq_verify.py`, `rtk.rs`/`rtk_integration.py`, `gates.rs`/`tdq_state_gates.py`, `sandbox.rs`/`tdq_sandbox.py`, `doc_cmd.rs`/`tdq_doc_server.py`, đồng bộ 6 bề mặt LF), **`K-2`** (chỉ `tdq state` ghi state, giữ `plugins/tdq-workflow-agy/hooks.json` 3 events / 5 entries, mở rộng an toàn đọc transcript `source="MODEL"` trong `stop_streak.rs` & sửa truyền `workspace_root` cho `[TDQ:TICK]` worktree trong `guards.rs`), **`K-3`** (clean code + TDD + `TDQ_LOG`), **`K-4`** (giữ trần dung lượng `AGENTS.md <= 2,500 B`, `rules <= 2,200 B`, `i18n_check.py`), **`K-5`** (cập nhật Master Registry Archify cho các hub `verify_cmd.rs`, `tdq_verify.py`, `gates.rs`, `tdq_state_gates.py`, `guards.rs`, `sandbox.rs`, `tdq_sandbox.py` và tách Zone 1/Zone 2).
- **Ràng buộc `SPE-6`:** Cấm tuyệt đối dùng cone diffing trên các mục `Q<n>`; mọi receipt trong `.git` bắt buộc có `worktree_diff_sha256`/`cone_diff_sha256` non-empty (fail-closed `exit 1` nếu `None`), khớp `cmd_sha256`, `git_head` và `sandbox`.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Trỏ chung `CARGO_TARGET_DIR` khi Swarm chạy song song | Đụng khóa `.cargo-lock`, nhiễm chéo `.rlib` giữa các nhánh | Cấm dùng chung `CARGO_TARGET_DIR`; dùng `target/` riêng theo slot + `RUSTC_WRAPPER=sccache` (`SCCACHE_BASEDIRS`) |
| Cone diff của `M<k>` bỏ sót phụ thuộc bắc cầu hoặc làm rỗng diff trong `.git` | Chứng nhận `M<k>` xanh giả khi sửa module lõi | Cấm tuyệt đối cone trên `Q<n>` (`SPE-6`), bắt buộc fail-closed nếu thiếu diff hash, và gộp test liên quan + danh sách hub (`Cargo.toml`, `plugins/tdq-workflow-agy/hooks.json`, `storage.rs`, `tdq_state.py`, `guards.rs`, `gates.rs`, `tdq_verify.py`, `tdq_state_gates.py`, `sandbox.rs`, `tdq_sandbox.py`) vào cone của `M<k>` |
| Song song hoá `pytest -n auto` đụng tài nguyên chia sẻ | Test flake chéo file tạm hoặc port | Giữ mặc định `--dist=loadgroup`, gắn `@pytest.mark.xdist_group` cho suite chia sẻ state, cho phép `--workers 1` |
| Ghim MCP binary cũ không tự nhận bản vá mới | Chạy lệch phiên bản server MCP ngoài | Cung cấp cờ `--upgrade-mcp` tường minh và tự lùi sang `npx` nếu bin biến mất |
| Thiếu `sccache`/`xdist`/`pytest` trên máy người dùng mới | Lỗi `command not found` khi triển khai | Probe khả dụng trước khi bật, tự lùi mượt về `cargo`/serial kèm 1 dòng cảnh báo |

## 6. QC & Definition of Done
| # | Hạng mục | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Khử trùng & tăng tốc `tdq verify --all` | `verify --all` không chạy trùng subcommand, giữ `SPE-6` fail-closed, giảm `>= 40%` tổng thời gian chạy lại giả lập | `cargo test --locked -q`: `6.79s` (bị nhân `10-13x` ở plan lớn, `verify` mất `193-1,168s`/lượt trong `timing.jsonl`/`otel-spans.jsonl`) | Giữ cờ `--serial` / `--no-cache` nếu DAG gây race trên môi trường đặc biệt |
| Q2 | Sửa đồng bộ phiên bản & `Rust CLI` không `rc=20` | `tdq cli --expect-version` từ repo & plugin đều đạt `rc=0 <= 10ms`; plugin cục bộ khớp bản phát hành | Rust bin `2.8.1` = `3.0ms` vs drift `2.8.0` -> `rc=20` (`2.6ms`) + Python fallback `31.2ms` (`10x` chậm hơn) | Giữ `TDQ_RUST_CLI=0` fallback về Python nếu binary không tương thích OS |
| Q3 | Ghim MCP cached bin bỏ nested `npx` | Khởi chạy kiểm tra `--version` qua launcher cục bộ `<= 150ms`, fallback `npx` khi thiếu cache, giữ Win `&`/`!` | `npx -y chrome-devtools-mcp@latest --version`: `577.7ms` vs cached `.bin`: `97.6ms` (`5.9x`) | Chuyển về `npx -y @latest` qua `--upgrade-mcp` hoặc khi thiếu `.bin` |
| Q4 | Sửa `tdq_graphify.py` & TTL cache `tdq_lsp.py` | `tdq_graphify.py status` lọc `.graphifyignore`/`docs/` đạt `<= 0.5s` và không stale khi chỉ sửa `docs/tdq/`; `tdq_lsp check` lặp dùng cache TTL đạt `<= 0.4s` (`--fresh` chạy lại) | `tdq_graphify.py status`: `1.988s` (`stale=True` khi đổi doc); `tdq_lsp.py check`: `1.376s` | Cảnh báo fallback `LSP -> Grep` khi graph thực sự cũ hơn mã nguồn; `--fresh` ép probe LSP trực tiếp |
| Q5 | Test `-n auto` + `rtk`/`tdq_ccr`, `sccache`/worktree, `Stop`, `Tailscale`, mục tiêu `timing` | `tdq_test` hỗ trợ `-n auto` + fallback `1` worker + offload `>32 KB` qua `tdq_ccr`; `rtk` tắt nén test luôn ở `implement` + sync `.tdq-worktrees`; `sandbox` RW `SCCACHE_DIR` + `SCCACHE_NO_DAEMON=1`; `stop_streak` tăng turn từ `PLANNER_RESPONSE`; `doc_cmd.rs`/`tdq_doc_server` khóa `win32` + cache Tailscale 60s; mô phỏng chuẩn full chu trình `<= 60m` | `v2.7–v2.8` median `184.6m` (`qc` đỉnh `110.7m`, `target/` `7.9 GB`, `workers=1`, `analyze_chat_turns == 0` trên AGY); thiếu `sccache`/`xdist` trên hệ thống (`command -v` rỗng) | Tự lùi mượt về `workers=1`, `cargo` thường, `rtk` skip test + `tdq_ccr`, hoặc ghi `lech add` nếu môi trường thiếu tool đo benchmark |
| Q6 | Build, nhúng 4 binary Rust vào release & simulation thực tế trên Mac / Linux (`100.67.252.79`) / Win (`100.70.184.78`) | `build_agy_plugin.py` (bỏ `--allow-host-only-skew`) xác thực đủ `4/4` target (`darwin-arm64`, `darwin-x64`, `linux-x86_64`, `tdq-dispatch.exe`) + `bin-versions.json` + `SHA256SUMS`; `cargo test`, `tdq_simulate_verify.py`, hook/CLI/MCP/Tailscale simulation PASS thực tế trên cả Mac, Linux & Windows với `0` `rc=20` version drift | Hiện thiếu `tdq-dispatch-darwin-x64` và `bin-versions.json`; `tdq-dispatch-linux-x86_64` kẹt bản cũ `Dec 8` (`2.4.0`), `plugins` local lệch `2.8.0` vs `2.8.1` | Nếu 1 target phụ (ví dụ `linux-musl` vs `gnu`) cần gói tĩnh, build trực tiếp trên `100.67.252.79` hoặc `rustup target add` và kiểm tra khả năng chạy chéo bằng test thực địa trên node đích |

DoD: Toàn bộ `cargo test --locked`, `tdq test tron-bo`, `tdq test smoke-e2e --changed`, `python3 -B -X utf8 scripts/tdq_meta_gate.py`, `python3 -B -X utf8 scripts/i18n_check.py`, `tdq archify verify`, `build_agy_plugin.py` nhúng đủ 4 binary Rust (`darwin-arm64`, `darwin-x64`, `linux-x86_64`, `tdq-dispatch.exe`) + `bin-versions.json` + `SHA256SUMS` vào release, simulation test thực tế trên macOS + Linux (`100.67.252.79`) + Windows (`100.70.184.78`) và đồng bộ plugin cục bộ đều PASS với `0` `.pyc`.

## 7. Câu hỏi còn mở
(RỖNG — không còn câu hỏi mở.)
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-15-0330-tdq-perf-optimization-preview.manifest.json -->
<!-- manifest_digest: ccd75ec28047c8b9cfce0594d00df6e140fdeb7088597a26de55d4bf0c16149b -->
<!-- tdq-archify-binding:end -->