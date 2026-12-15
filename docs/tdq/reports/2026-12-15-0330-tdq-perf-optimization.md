# BÁO CÁO — Tối ưu hiệu năng TDQ Workflow giữ nguyên chuẩn & chất lượng

Ngày: 2026-12-15 · Mã yêu cầu: 2026-12-15-0330-tdq-perf-optimization (22 mục Plan & QC tick đủ: T1.1..T5.2, QC1.1..QC2.4, Q1..Q6) · Domain: code-build · Persona: Principal Systems Performance & Release Engineer · Confidence: High
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Đợt nâng cấp tháo nút thắt làm quy trình kiểm tra chạy chậm sau bản trước đó bằng bản chạy gốc nhanh trên từng máy. Hệ thống khử lượt kiểm tra trùng, phân luồng song song thông minh và khóa phạm vi mà không hạ chuẩn bảo mật. Bộ 4 bản chạy cho macOS, Linux và Windows đều đã biên dịch, nhúng đủ và đạt sạch trên máy thật.

**Trước request (trạng thái/flow):** Các lượt kiểm tra lặp lại nhiều bước trùng nhau, một sửa đổi nhỏ làm mất hiệu lực toàn bộ kết quả cũ, công cụ hỗ trợ hay khởi động chậm qua mạng và gói cài đặt lệch bản giữa các hệ điều hành.

**Sau request (trạng thái/flow):** Hệ thống gộp và chạy song song kiểm chứng, cô lập dấu vân tay thay đổi theo từng vùng tính năng, ghim công cụ chạy cục bộ và đồng bộ trọn bộ bản chạy đa nền tảng:
- **Khởi động nhanh và đếm lượt chuẩn:** Bản chạy gốc phản hồi chỉ trong vài mili-giây không bị đẩy lùi về Python, đồng thời bộ đếm lượt của trợ lý nhận diện đúng định dạng hội thoại mới để nhắc gọn ngữ cảnh.
- **Công cụ mở rộng và đồ thị mã siêu nhẹ:** Bộ khởi chạy công cụ trình duyệt và tìm kiếm ưu tiên bản nhị phân cài sẵn tại máy thay vì kiểm tra bản mới qua mạng, còn chỉ mục đồ thị mã bỏ qua kho tài liệu lưu trữ nên đọc trạng thái trong chưa đầy nửa giây.
- **Tách luồng song song và kiểm tra thông minh:** Các nhánh thực thi tách khoang tự động tái sử dụng bộ nhớ đệm biên dịch chung mà vẫn khóa chéo từng file, bộ kiểm chứng gộp lệnh trùng và bộ chạy kiểm thử tự phân đa luồng hoặc lùi về một luồng khi thiếu gói hỗ trợ.
- **Khóa phạm vi tách biệt và đóng gói đa hệ điều hành:** Quy chuẩn tổng vẫn kiểm toàn kho, còn từng tiêu chí riêng chỉ chạy lại khi vùng mã liên quan thay đổi. Đủ bốn bản chạy cho macOS, Linux và Windows đã biên dịch và kiểm chứng trên máy thật.

```mermaid
flowchart LR
    CodeChange["Thay đổi mã nguồn"] --> ScopeCheck["Kiểm tra vùng ảnh hưởng"]
    ScopeCheck -->|"Đúng vùng nhánh nhỏ"| ConeReuse["Giữ nguyên kết quả nhánh sạch"]
    ScopeCheck -->|"Chạm lõi hoặc tiêu chí tổng"| DedupDag["Gộp lệnh trùng và chạy song song"]
    DedupDag --> MultiTest["Bộ kiểm thử đa luồng tự lùi mượt"]
    MultiTest --> PackOS["Đóng gói 4 bản chạy Mac Linux Win"]
    PackOS -->|"Thử nghiệm thực địa 3 máy"| Ready["Sẵn sàng phát hành"]
```

**Đã test gì / Phương pháp kiểm chứng:** Kiểm định 3 vòng mức Ultra (`tdq-reviewer` Red-Team + `tdq-qc-tester` độc lập ở `92c2f236`), phản biện độc lập diff hậu-vá `8c247723` (`tdq-reviewer`), chạy toàn bộ `cli verify --all --serial --timeout 600` (`15/15` mục `M1..M8, M10, Q1..Q6` tại `b32913f0`), biên dịch & chạy test Rust `cargo test --locked` trên cả 3 HĐH thật (macOS, Tailscale Linux `100.67.252.79`, Tailscale Windows 11 `100.70.184.78`), mô phỏng 6 lớp `tdq_simulate_verify.py` trên cả 3 HĐH, `tools/build_agy_plugin.py --verify` (`4/4` target), cài đặt plugin cục bộ (`tools/install_agy_plugin.py`), `sync_plugin_scripts.py --check`, `cli archify status`, `tdq_meta_gate.py --files`, `i18n_check.py skills/ agents/`, `tdq_test.py tron-bo` & `smoke-e2e --changed`, cùng đo `TDQ_LOG=0/1` và kiểm sạch `0 .pyc` / `0` daemon pytest rò rỉ.
**Kết quả test / Kết quả kiểm chứng:** Đạt `VERDICT: PASS` (Vòng 3 + Phụ lục hậu-vá `8c247723`; `0` CRIT/HIGH/MED):
- `cli verify --all --serial --timeout 600` tại `b32913f0`: đạt `15/15 PASS` (`M1..M8, M10, Q1..Q6` đều `exit=0`, thu thập receipt SHA-256 hợp lệ trên `git_head=b32913f0`, bao gồm `cargo test --locked`, `tron-bo`, `smoke-e2e --changed`, `build_agy_plugin --verify`, `tdq_simulate_verify --json`, `tdq_meta_gate --files` và `i18n_check skills/ agents/`).
- Kiểm thử Rust & hồi quy hậu-vá (`8c247723`): `259/259` Rust tests pass trên macOS (`253 lib + 6 bin`), `259/259` trên Linux `100.67.252.79`, `258/258` trên Windows 11 `100.70.184.78`; `141 passed, 24 subtests passed` (`93.54s`) cho 4 suite Python (`test_sdd2_p1_ledger.py`, `test_rust_dispatch_parity.py`, `test_tdq_test.py`, `test_plugin_scripts_parity.py`); tiền-QC `tron-bo --fresh` đạt `3,363` ca (`3,333 pass, 30 skip, 0 fail`) và `smoke-e2e --changed --fresh` `186/186` ở `92c2f236` (chạy lại ở `b32913f0` qua `M1/M5/M10`).
- Mô phỏng & nhúng `4/4` binary đa HĐH tại `8c247723`/`b32913f0`: `targets_verified=4` khớp byte 3 nơi (`bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `plugins/tdq-workflow-agy/bin/`), cài local `2.8.1 (8c247723)` (`0 .pyc`), `tdq_simulate_verify.py` đạt `core_gate=PASS (T1..T6 PASS)` trên macOS (`3.633s`, `21` pytest), Linux `100.67.252.79` (`1.193s`, `15` pytest) và Windows 11 `100.70.184.78` (`5.734s`, `15` pytest).
- Sức khỏe kho & tài liệu: `sync_plugin_scripts --check` `0 drift`; `cli archify status` `current (132/132, gaps=0, spine_errors=0)`; `0` daemon `tdq_doc_server` rò rỉ; `0 .pyc` ở repo lẫn `~/.gemini/config/plugins/tdq-workflow-agy`; `TDQ_LOG=0` xuất `0 B` stderr.
**Đầu ra:** `hooks/rust/tdq-dispatch/src/cli/{mod.rs,verify_cmd.rs,doc_cmd.rs,state_cmd/{gates.rs,approve.rs,tests.rs},team_cmd/{mod.rs,worktree.rs,tests.rs}}`, `hooks/rust/tdq-dispatch/src/{storage.rs,sandbox.rs}`, `hooks/rust/tdq-dispatch/src/events/{stop_streak.rs,session_start.rs,pre_invocation.rs,pre_tool_use/{guards.rs,rtk.rs,swarm_scope.rs,tests.rs}}`, `plugins/tdq-workflow-agy/{scripts/,bin/}`, `scripts/` (`tdq_rust_cli.py`, `tdq_mcp_launcher.mjs`, `caveman_config.py`, `tdq_graphify.py`, `tdq_sandbox.py`, `tdq_team.py`, `rtk_integration.py`, `tdq_doc_server.py`, `tdq_lsp.py`, `tdq_setup.py`, `tdq_setup_state.py`, `tdq_verify.py`, `tdq_test.py`, `tdq_test_process.py`, `tdq_state_gates.py`, `tdq_ccr.py`, `tdq_simulate_verify.py`, `defaults/token-budget.json`), `tools/{build_agy_plugin.py,install_agy_plugin.py,patches/{agy_launchers.py,agy_manifests.py}}`, `bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `skills/{tdq-qc-report/references/qc.md,tdq-plan/{SKILL.md,references/plan-template.md}}`, `tests/`, `docs/{architecture/,kien-truc.md,tdq/qc/2026-12-15-0330-tdq-perf-optimization.md}`, `CHANGELOG.md` · **Tạo tác:** `docs/tdq/artifacts/2026-12-15-0330-tdq-perf-optimization/` · **Archify / Hologram HTML:** `docs/tdq/reports/2026-12-15-0330-tdq-perf-optimization.html`
**Giới hạn:**
- `M9` được giữ ở trạng thái `DEFERRED` theo đúng phạm vi Spec đã duyệt (`§1c#M9` không kích hoạt ở yêu cầu này).
- Phản biện `tdq-reviewer` trên commit vá `8c247723` ghi nhận `0 CRIT/HIGH/MED` và `3 LOW` chưa làm phiền vận hành: hai hàm test (`verify_cmd.rs:1213-1303` và `test_sdd2_p1_ledger.py:1015-1071`) dài hơn `50` dòng, `test_sdd2_p1_ledger.py` dùng `python3` trong test đa shell, và `tdq_test.py:1087` chưa dùng `os.path.normcase` khi so sánh khác hoa/thường ổ đĩa Windows.
- Ở môi trường Linux và Windows không thiết lập `TAVILY_API_KEY`, kiểm chứng phụ `optional_addons.tavily_primary` và `chrome_devtools` ở trạng thái `SKIPPED` (`core_gate=PASS`, đủ 6 lớp `T1..T6`).
- Ba lựa chọn chuẩn `lech #18..#20` đang chờ user xác nhận giữ nguyên: `tdq_lsp check` đo SLA `<= 0.4s` trên tầng cache `bac3`/`chay_kiem` còn `smoke_graphify` vẫn chạy thật không cache; `Q6` nghiệm thu qua `tdq_meta_gate --files` và `i18n_check skills/ agents/` vì legacy tiếng Việt ở `scripts/` và docs lịch sử; các file bổ sung từ Ultra QC Rounds 1–2 mở rộng ngoài `Chạm:` ban đầu.
**Lệch spec chờ duyệt:** `./bin/tdq-dispatch-darwin-arm64 cli state lech list` (`20` mục `[cho]`):
- `#1 [cho] SCOPE`: `hooks/rust/tdq-dispatch/src/events/pre_tool_use/tests.rs` — cập nhật assertion `tests.rs:2093-2095` cho `T1.5` (`rtk` bỏ nén test ở `implement`).
- `#2 [cho] SCOPE`: `hooks/rust/tdq-dispatch/src/cli/state_cmd/tests.rs` — cập nhật `state_cmd/tests.rs:451-456` tuân thủ `SPE-6` fail-closed ở `T3.1`.
- `#3 [cho] SCOPE`: `tools/patches/agy_launchers.py` — giữ `MCP_LAUNCHER_MJS` khớp từng byte với `T1.2` `scripts/tdq_mcp_launcher.mjs`.
- `#4 [cho] SCOPE`: `scripts/defaults/token-budget.json` — đồng bộ 3 chiều với `docs/tdq/token-budget.json` sau sửa `T3.2`.
- `#5 [cho] Q6`: `hooks/rust/tdq-dispatch/src/events/pre_invocation.rs` — test gọi `handle_pre_invocation_with_flag(false)` tránh đọc nhầm cờ máy Windows.
- `#6 [cho] Q6`: `hooks/rust/tdq-dispatch/src/events/session_start.rs` — test gọi helper cô lập `host_blocked=false` tránh đọc cờ máy Windows.
- `#7 [cho] Q6`: `scripts/tdq_setup_state.py` — xử lý `*SID` / `COMPUTERNAME` trong `_windows_principal` cho phiên OpenSSH Windows (`USERDOMAIN=WORKGROUP`).
- `#8 [cho] Q6`: `scripts/tdq_test_process.py` — truyền `cmd /S /C` raw string trong `_BOOTSTRAP` Windows khớp parity `verify_cmd.rs`.
- `#9 [cho] Q6`: `docs/architecture/` — đồng bộ Master Archify (`T4.1`) song hành `docs/tdq/models/registry/index.json`.
- `#10 [cho] Q6`: `bin/` — nhúng `SHA256SUMS`, `bin-versions.json` và đủ `4/4` bản nhị phân Rust đa HĐH (`T4.2`).
- `#11 [cho] Q6`: `hooks/rust/tdq-dispatch/prebuilt/` — staging đủ `4/4` bản nhị phân Rust cho `build_agy_plugin --verify` (`T4.2`).
- `#12 [cho] Q6`: `docs/kien-truc.md` — tách 2 câu changelog v2.8.0/v2.8.1 vượt `40` từ tại L69-70 để `doc_lint R5` pass.
- `#13 [cho] Q6`: `CHANGELOG.md` — tách 4 câu changelog v2.8.0 vượt `40` từ tại L15,17-19 để `test_rust_parity_doc_lint` pass.
- `#14 [cho] SCOPE`: `hooks/rust/tdq-dispatch/src/cli/team_cmd/mod.rs` — đấu nối cờ `--reuse` cho `cmd_clean` (Ultra QC Round 1).
- `#15 [cho] SCOPE`: `scripts/tdq_ccr.py` — fallback mặc định `docs/tdq/cache/ccr` cho `tdq_ccr.py retrieve <id>` (Ultra QC Round 1).
- `#16 [cho] SCOPE`: `hooks/rust/tdq-dispatch/src/cli/team_cmd/tests.rs` — bổ sung unit test cho `team clean --reuse` (Ultra QC Round 1).
- `#17 [cho] SCOPE`: `tools/patches/agy_manifests.py` — giữ nguyên timeout `10s`/`15s` khi sinh `hooks.json` ở Ultra QC Round 1.
- `#18 [cho] Q4`: giữ `smoke_graphify` chạy thật không cache (tránh fake smoke theo `soul.md`), khóa SLA `<= 0.4s` ở `bac3` & `chay_kiem` TTL cache.
- `#19 [cho] Q6`: nghiệm thu qua `tdq_meta_gate --files`, `i18n_check skills/ agents/` và `finish --pre-qc` vì `scripts/` và docs lịch sử còn chuỗi Việt trước mốc `R21`.
- `#20 [cho] SCOPE`: `hooks/rust/tdq-dispatch/src/events/pre_tool_use/swarm_scope.rs` — ưu tiên `.git` common-dir trước `TDQ_PROJECT_DIR` trong `resolve_state_root` (QC Vòng 2).
**Git:** đã commit các đợt triển khai trên nhánh `feat/tdq-perf-optimization` tới `8c247723` (vá DAG & `.venv`) và `b32913f0` (`4/4` binary + Archify + QC addendum); báo cáo và tạo tác pha `report` đang giữ trên cây làm việc chờ duyệt `lech_spec` và lệnh `"commit"` hoặc `"chưa"`.

## Thời gian
```text
Request `2026-12-15-0330-tdq-perf-optimization` · lane full · opened at 2026-12-15T03:30:50+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| analyze | 21 min | 16 min [partial] | 2 min [partial] | — [unavailable] | 16 min [partial] | 5 min [partial] | 1 |
| spec | 41 min | 19 min [partial] | 2 min [partial] | — [unavailable] | 19 min [partial] | 22 min [partial] | 3 |
| plan | 3 min | 3 min [partial] | 17s [partial] | — [unavailable] | 3 min [partial] | 0s [partial] | 3 |
| implement | 10h 47min | 10h 33min [partial] | 7h 52min [partial] | — [unavailable] | 10h 33min [partial] | 14 min [partial] | 2 |
| qc | 6h 40min | 3h 22min [partial] | 23 min [partial] | — [unavailable] | 3h 22min [partial] | 3h 17min [partial] | 2 |
| report | 1s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| Total | 18h 32min | 14h 34min [partial] | 8h 20min [partial] | — [unavailable] | 14h 34min [partial] | 3h 58min [partial] |  |

Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
- api_request_seconds: missing_pairs,unreadable_or_uncertain_source
- tool_call_seconds: unreadable_or_uncertain_source
- background_job_seconds: schema_has_no_confirmed_lifecycle
- observed_union_seconds: missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
- unattributed_seconds: wall_minus_observed_union;missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source

## Agent Role Telemetry

No agent role telemetry recorded yet.
```

## Thân PR
**Tóm tắt:** Tối ưu toàn diện hiệu năng `tdq-workflow` (`2.8.1`) từ tầng Rust CLI, MCP launcher/Graphify/LSP TTL, worktree `sccache`/Sandbox, `rtk`/Tailscale, `tdq verify` DAG + cone diff `SPE-6` đến `tdq_test -n auto`, đồng thời biên dịch nhúng đủ `4/4` bản nhị phân Rust cho macOS/Linux/Windows và kiểm thử thực địa trên cả 3 hệ điều hành. · **Trước/Sau:** Xem sơ đồ Archify tại `docs/tdq/reports/2026-12-15-0330-tdq-perf-optimization.html` và nhật ký QC tại `docs/tdq/qc/2026-12-15-0330-tdq-perf-optimization.md`. · **Đã kiểm:** `cli verify --all --serial --timeout 600` (`15/15 PASS` tại `b32913f0`), `cargo test --locked` (`259/259` Mac & Linux, `258/258` Windows), `141 passed + 24 subtests` pytest hậu-vá, `tron-bo --fresh` (`3,363` ca, `0 fail`), `smoke-e2e --changed --fresh` (`186/186`), `build_agy_plugin --verify` (`4/4` target), `tdq_simulate_verify.py` (`core_gate=PASS` trên 3 HĐH), `cli archify status` (`current 132/132`), `sync_plugin_scripts --check` (`0 drift`), `0 .pyc`. · **Rủi ro hồi quy:** Khóa chặt bằng test đơn vị và parity `Rust↔Python` (`verify_cmd.rs`, `test_sdd2_p1_ledger.py`, `test_tdq_test.py`, `test_v280_phases_sandbox.py`, `test_tdq_simulate_verify.py`) kèm kiểm chứng 3 máy thật qua Tailscale.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-15-0330-tdq-perf-optimization.manifest.json -->
<!-- manifest_digest: 5e7b515887bed41dfd1126916bc7260a8ac7febdf5f760c29eb9d1938ef45a22 -->
<!-- tdq-archify-binding:end -->