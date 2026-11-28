# SPEC — Tối ưu hóa Rust và toàn hệ thống TDQ-Workflow (Nhóm 1 + 2 + 3)

Ngày: 2026-11-28 · Bản: 1.0 · Brief: ../brief/2026-11-28-1257-toi-uu-rust-va-he-thong-tdq.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Chế độ: full · Loại: build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Trước đây, mọi hook Antigravity chịu thuế 62 mili-giây từ lớp bọc Node, lệnh shell bị đẩy sang nhánh chậm gấp 13 lần và lệnh đo thời gian mất gần 24 giây do lỗi Python. Đợt nâng cấp này vá 4 lỗi Python, gỡ lớp bọc Node lúc cài đặt và khóa đồng bộ 4 binary trên CI. Đồng thời `tdq-dispatch` trở thành 1 binary đa lệnh phục vụ cả Antigravity lẫn Claude Code. Kết quả là hệ thống phản hồi nhanh gấp nhiều lần, giảm lịch sử từ 57 MB xuống dưới 1 MB và giữ fallback Python an toàn.

## Mục lục

- 1. Mục tiêu & phạm vi
- 1b. Lộ trình
- 2. Đầu ra cụ thể
- 2b. Ranh giới module
- 2c. Luồng hoạt động & Sơ đồ kiến trúc
- 3. Cách tiếp cận & lý do
- 3b. Năng lực & công cụ
- 3c. Giải thuật & Xử lý cốt lõi
- 3d. Mental Model cho Fresher Dev
- 4. Yêu cầu bắt buộc
- 5. Ràng buộc & rủi ro
- 6. QC & Definition of Done
- 7. Câu hỏi còn mở

## 1. Mục tiêu & phạm vi

- **Mục tiêu:** Triển khai đồng bộ cả 3 nhóm đề xuất từ báo cáo nghiên cứu `docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.md` nhằm rút ngắn độ trễ tầng hook Antigravity và Claude Code, loại bỏ các lỗi thuật toán Python chậm bất thường, mở rộng `tdq-dispatch` thành 1 multi-call binary Rust phục vụ cả hook lẫn các lệnh CLI đọc/quét/băm lặp cao, đồng thời khắc phục lỗ hổng lệch phiên bản binary chéo OS trên CI và thu gọn tệp lịch sử `docs/tdq/timing.jsonl`.
- **Trong phạm vi:**
  - **Nhóm 1 (Tiền đề Python, Gỡ Node launcher & Khóa CI 4 OS):**
    - Vá 4 lỗi thuật toán trong `scripts/tdq_transcript.py`, `scripts/tdq_transcript_cache.py` và `scripts/tdq_timing.py` (lọc `mtime >= started_at`, bổ sung trích `_projects` cho Antigravity, bỏ băm SHA-256 và log spam khi `cache=off`, cắt đường dẫn nguồn bị loại thành `rejected_counts`), đồng thời nén gọn `docs/tdq/timing.jsonl` từ 57 MB xuống dưới 1 MB vẫn giữ nguyên 100% chỉ số thời gian lịch sử.
    - Vá 3 nút thắt Python: bỏ `find_shadow_states()` trên nhánh đọc `get`/`next` của `scripts/tdq_state.py`; thêm kiểm tra nhanh byte > 127 trước `tokenize` trong `scripts/i18n_check.py`; thêm bộ nhớ đệm chỉ mục AST theo `(path, mtime, size)` cho `scripts/tdq_test.py`.
    - Chuyên biệt hóa `hooks.json` tại `install.py`, `tools/install_agy_plugin.py` và `scripts/tdq_setup.py`: chạy smoke-test binary bản địa rồi viết lại lệnh hook cục bộ gọi thẳng `bin\tdq-dispatch.exe` hoặc `./bin/tdq-dispatch` thay cho `node scripts/tdq_hook_launcher.mjs` (giữ bản gói phân phối portable nguyên Node launcher và fallback an toàn khi smoke-test lỗi).
    - Nâng cấp `.github/workflows/build-rust-hooks.yml` (4 target gồm `darwin-x64`, `Swatinem/rust-cache@v2`, chạy kiểm thử đối xứng `pytest` trên 3 OS) và `tools/build_agy_plugin.py` (kiểm khớp version/hash nghiêm ngặt cho 4/4 OS ở chế độ CI/release, kèm cờ `--allow-host-only-skew` có cảnh báo rõ khi dựng cục bộ 1 OS; hỗ trợ build/test native macOS/Linux qua SSH nếu có sẵn kết nối).
  - **Nhóm 2 (Mở rộng Rust Multi-call `tdq-dispatch` & Dual-Host Claude Code):**
    - Tối ưu nội bộ `tdq-dispatch`: byte-prefix guards + `(?-u)` cho 34/39 regex thuần ASCII, 1-pass `ParsedCommand` (bỏ lặp `strip_powershell_herestrings` 9–10× và bỏ gọi thừa `collect_git_policy_violations` lần 2), `InvocationContext` (đọc `state.json`/`config.json` tối đa 1 lần, giảm 2× `canonicalize`, `OnceLock` cho MCP/domain JSON), bỏ ghi khóa `reset_stop_streak` khi `count == 0`, dừng sớm `find_project_ancestor` ngay khi thấy `.git`, và lọc bỏ WindowsApps stub trong `execute_python_fallback`.
    - Triệt tiêu các nhánh `DelegatePython` nóng: đưa RTK `command_gate` fast-path (giảm `git status` từ 198,8 ms xuống `<= 25 ms`), `read_gate` > 2 KB (vá luôn cảnh báo lặp dải >= 70%), `PostToolUse` subagent, `subagent_dispatch_gate`, `lsp_gate` (`blast_radius` và kiểm bảng `.tdq-lsp-module.json` cho `start_lsp`), `pre_tool_use.rs:1504` (`[TDQ:TEAM]`), nhánh `Stop` active (nối lại `evaluate_open_plan_stop`), fast-path `search_gate` đọc `.tdq-search.jsonl`, và bỏ delegate `edit_file` trong `docs/` cho leader ở chế độ `subagent`.
    - Mở rộng `tdq-dispatch` thành 1 multi-call binary (bổ sung cờ `--version` nhúng phiên bản/git-hash, và nhánh `cli <subcmd>`): `cli state-get`, `cli state-next` (chỉ đọc `schema_version == 6`, rơi về Python khi khác schema/lỗi), `cli mcp-policy`, `cli domains-route`, `cli i18n-check`, `cli token-budget`, `cli ccr`, `cli archify-hash`. Gắn Python shim minh bạch (tắt qua `TDQ_RUST_CLI=0`) trong các script tương ứng để giữ 0 thay đổi trong `skills/`.
    - Nối host Claude Code (`hooks/hooks.json`) vào `tdq-dispatch --host claude` (thêm bộ xuất `hookSpecificOutput` trong `protocol.rs`, giữ nguyên hành vi nhắc/chặn đặc thù của Claude Code và fallback 100% Python khi thiếu binary hoặc `TDQ_HOOK_ENGINE=python`), đồng thời mở ngân sách nhánh `main` tại `scripts/build_portable.py` để đóng gói trực tiếp binary Rust đa nền tảng vào thư mục `bin/` của nhánh `main`.
  - **Nhóm 3 (Kiến trúc & Vệ sinh hệ thống):**
    - Xóa mã chết `hooks/rust/tdq-dispatch/src/events/session_start.rs` (giữ `SessionStart` ở Python theo ranh giới H4) và nối sử dụng thật `evaluate_open_plan_stop` trong `stop_streak.rs`.
    - Gom các lời gọi `git` trong `scripts/tdq_meta_gate.py` để giảm phí khởi tạo tiến trình `git.exe` trên Windows.
    - Dọn sạch các tệp `.lock` / `.tmp` tồn đọng cũ trong `docs/tdq/` không thuộc phiên đang chạy.
- **NGOÀI phạm vi:**
  - Không xây dựng kiến trúc dịch vụ nền Daemon (Named Pipe / Unix Socket) — chấp nhận sàn tạo tiến trình Windows ~7,2–7,8 ms ở chế độ one-shot.
  - Không chuyển 13 script lõi đã chốt ở ranh giới Python (`tdq_state.py` nhánh ghi, `tdq_setup.py`, `tdq_team.py`, `tdq_archify.py` phần render HTML, `tdq_eval.py`, `tdq_test.py` phần điều phối pytest, `tdq_plan_scaffold.py`, `tdq_lsp.py`, `build_portable.py`, `tdq_checkportable.py`, `rtk_integration.py`, `tdq_simulate_verify.py`, `tdq_paperclip_bridge.py`).
  - Không kéo `tree-sitter` hoặc `clap` vào `Cargo.toml`; không tách binary thứ 2 `tdq-cli`.
  - Không sử dụng thêm mô hình AI; không tự ý `git push` lên kho từ xa khi chưa có yêu cầu.

## 1b. Lộ trình

Chép từ brief mục `### Lộ trình`. User duyệt spec là duyệt luôn lộ trình này.

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| analyze | CÓ | Đã đối chiếu 52 bằng chứng từ báo cáo nghiên cứu, xác minh LSP Rust và phỏng vấn chốt 5 quyết định thiết kế |
| spec + Archify BA preview | CÓ | Chốt ranh giới module §2b, hợp đồng §3c, ngưỡng R14 có đo trước và sơ đồ Trước/Sau Archify HTML |
| plan | CÓ | Chia rõ từng pha theo vùng file nóng (`tdq-dispatch`, Python core, installers/CI, `main` portable) để chạy song song an toàn |
| implement (Red → Green) | CÓ | Triển khai lần lượt Nhóm 1 (vá Python, dọn `timing.jsonl`, gỡ Node launcher, CI/packaging) → Nhóm 2 (mở rộng Rust `tdq-dispatch` multi-call + `--host claude` + CLI shims) → Nhóm 3 (dọn mã chết, gom `git` ở `tdq_meta_gate`, build & parity) |
| review bảo mật (`tdq-security-reviewer`) | CÓ | Kiểm tra độc lập diff bảo mật của byte-prefix guards, RTK fast-path, `read_gate`, `lsp_gate`, và `--host claude` |
| qc (`full`) | CÓ | Chạy `DoD`, `Auto Meta-Gate`, `cargo test --locked`, Golden Parity, `smoke-e2e --changed`, `tdq_test.py tron-bo` và đối chiếu `QC-F1..F4` |
| qc độc lập (`tdq-qc-tester` / runtime test) | BỎ | User chọn `muc_qc=full` (không chạy `ultra` runtime test treo phiên) |
| report | CÓ | Xuất báo cáo MD + Archify HTML kèm số đo Trước → Sau thực tế trên máy Windows, rồi hỏi commit |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Bộ vá 4 lỗi Python timing/transcript + `timing.jsonl` đã nén gọn | `scripts/tdq_transcript.py`, `scripts/tdq_transcript_cache.py`, `scripts/tdq_timing.py`, `docs/tdq/timing.jsonl` | `tdq_timing.py show` chạy dưới 500 ms trên kho AGY hiện tại, `docs/tdq/timing.jsonl` dưới 1 MB và bảo toàn đủ 202 bản ghi lịch sử |
| 2 | Bộ tối ưu Python (`tdq_state`, `i18n_check`, `tdq_test`, `tdq_meta_gate`) + lớp shim ủy quyền Rust (`TDQ_RUST_CLI=0`) | `scripts/tdq_state.py`, `scripts/i18n_check.py`, `scripts/tdq_test.py`, `scripts/tdq_meta_gate.py`, `scripts/tdq_ccr.py`, `scripts/mcp_policy.py`, `scripts/tdq_domains.py`, `scripts/token_budget.py`, `scripts/archify_artifacts.py` | Không còn duyệt `find_shadow_states` ở `get`/`next`; shim ủy quyền sang Rust khi khớp version và trả kết quả đồng nhất 100% khi tắt bằng `TDQ_RUST_CLI=0` |
| 3 | Trình cài đặt gỡ lớp bọc Node sau smoke-test binary bản địa | `install.py`, `tools/install_agy_plugin.py`, `scripts/tdq_setup.py` | Bản `hooks.json` cài cục bộ gọi thẳng `tdq-dispatch.exe` / `./bin/tdq-dispatch` khi binary pass smoke-test và giữ fallback an toàn khi thiếu binary |
| 4 | Crate `tdq-dispatch` mở rộng multi-call (`--version`, `--host claude`, `cli <subcmd>`, tối ưu nội bộ & port các cold-path nóng) | `hooks/rust/tdq-dispatch/` và `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe` | `cargo test --locked` và `cargo clippy` xanh, Golden Parity 23/23 mã AGY xanh, ngưỡng độ trễ Rust PASS, không còn mã chết `session_start.rs` |
| 5 | Kết nối Claude Code qua `tdq-dispatch --host claude` + ngân sách nhánh `main` kèm binary `bin/` | `hooks/hooks.json`, `scripts/tdq_claude_hook_launcher.mjs`, `scripts/build_portable.py`, `bin/` | Claude Code thực thi nhánh nóng qua Rust `hookSpecificOutput` khi có binary và rơi về Python 100% khi tắt hoặc thiếu binary; kiểm tra cấu trúc nhánh `main` PASS |
| 6 | Nâng cấp CI 4 nền tảng, kiểm khớp version binary & dọn rác `.lock`/`.tmp` | `.github/workflows/build-rust-hooks.yml`, `tools/build_agy_plugin.py`, `docs/tdq/` | Workflow CI khai báo đủ 4 target + `Swatinem/rust-cache@v2` + `pytest` parity; `build_agy_plugin.py` từ chối lệch version ở chế độ strict và hỗ trợ `--allow-host-only-skew` |

## 2b. Ranh giới module

Xây dựng từ tham chiếu thực tế của Rust LSP (`RouteOutcome`, `collect_git_policy_violations`, `get_runtime_dir`) và Graphify (`tdq_state` 46 tệp phụ thuộc 2 bước); 0 đường dẫn bị trùng giữa hai module:

| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào |
|---|---|---|---|
| `M1-timing-compact` | `scripts/tdq_transcript.py`, `scripts/tdq_transcript_cache.py`, `scripts/tdq_timing.py`, `docs/tdq/timing.jsonl` | không | #1 |
| `M2-python-core-fast` | `scripts/tdq_state.py`, `scripts/i18n_check.py`, `scripts/tdq_test.py`, `scripts/tdq_meta_gate.py`, `scripts/tdq_ccr.py`, `scripts/mcp_policy.py`, `scripts/tdq_domains.py`, `scripts/token_budget.py`, `scripts/archify_artifacts.py`, `scripts/tdq_rust_cli.py` | `M5-rust-cli-multicall` (tùy chọn qua shim, có fallback Python) | #2 |
| `M3-launcher-setup` | `install.py`, `tools/install_agy_plugin.py`, `scripts/tdq_setup.py` | `M4-rust-internal-hooks` | #3 |
| `M4-rust-internal-hooks` | `hooks/rust/tdq-dispatch/Cargo.toml`, `hooks/rust/tdq-dispatch/Cargo.lock`, `hooks/rust/tdq-dispatch/build.rs`, `hooks/rust/tdq-dispatch/src/lib.rs`, `hooks/rust/tdq-dispatch/src/main.rs`, `hooks/rust/tdq-dispatch/src/protocol.rs`, `hooks/rust/tdq-dispatch/src/command_parser.rs`, `hooks/rust/tdq-dispatch/src/storage.rs`, `hooks/rust/tdq-dispatch/src/lock.rs`, `hooks/rust/tdq-dispatch/src/events/` | không | #4 |
| `M5-rust-cli-multicall` | `hooks/rust/tdq-dispatch/src/cli/` | `M4-rust-internal-hooks` (`storage`, `lock`, `protocol`) | #4 |
| `M6-dualhost-claude` | `hooks/hooks.json`, `scripts/tdq_claude_hook_launcher.mjs` | `M4-rust-internal-hooks` (`--host claude`) | #5 |
| `M7-packaging-ci` | `.github/workflows/build-rust-hooks.yml`, `tools/build_agy_plugin.py`, `scripts/build_portable.py`, `plugins/tdq-workflow-agy/`, `bin/` | `M1`–`M6` | #5, #6 |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

Sơ đồ Trước/Sau tương tác Archify HTML (đã render và kiểm định binding): `docs/tdq/spec/2026-11-28-1257-toi-uu-rust-va-he-thong-tdq-preview.html` (manifest: `docs/tdq/spec/2026-11-28-1257-toi-uu-rust-va-he-thong-tdq-preview.manifest.json`).

Sơ đồ Mermaid phụ trợ cho luồng thực thi sau nâng cấp:

```mermaid
flowchart LR
    subgraph Hosts["Hai Host được hỗ trợ"]
        AGY["Google Antigravity (hooks.json cục bộ gọi thẳng binary)"]
        CC["Claude Code (hooks/hooks.json -> launcher mỏng -> --host claude)"]
    end

    subgraph RustBin["1 Multi-call Binary: tdq-dispatch (4 OS)"]
        FastHook["Nhánh Hook: Zero-Regex-Waste + InvocationContext + RTK/read/lsp/subagent/Stop"]
        FastCLI["Nhánh CLI: state-get/next, mcp-policy, domains-route, i18n, token-budget, ccr, archify-hash"]
        Proto["Serializer 2 Host: AGY 2.0 JSON & Claude hookSpecificOutput"]
    end

    subgraph PyLayer["Tầng Python (Fallback 100% + 13 Script lõi)"]
        PyShim["Python Shims (TDQ_RUST_CLI=0 -> chạy Python gốc)"]
        PyFixed["Python đã vá: tdq_timing (<0.5s), tdq_state ghi, tdq_test AST cache, tdq_meta_gate"]
        PyCold["8 nhánh Hook lạnh ít chạy (SessionStart, PreInvocation mới, SubagentStop)"]
    end

    AGY --> FastHook
    CC --> FastHook
    FastHook --> Proto
    FastHook -->|"8 nhánh lạnh"| PyCold
    PyShim -->|"khớp version"| FastCLI
    PyShim -->|"TDQ_RUST_CLI=0 / thiếu binary"| PyFixed
```

Cơ chế hiện tại vs Sau nâng cấp (bảng đối chiếu phụ trợ cho Archify HTML):

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Đường chạy hook Antigravity | `node tdq_hook_launcher.mjs` (+62 ms) → `tdq-dispatch` → biên dịch lạnh 14–15 regex + 19 nhánh `DelegatePython` (RTK đẩy `git status` thành 198,8 ms) | Gọi thẳng `tdq-dispatch` (~7–15 ms), byte-prefix guards + `InvocationContext` (~0,5 ms nội bộ), RTK/read/lsp/subagent/Stop chạy trực tiếp trong Rust |
| Đường chạy hook Claude Code | 17 lệnh Python qua shell `||`, mỗi `Bash`/`LSP` tạo 3 tiến trình Python (276–374 ms); nhánh `main` không có binary (chạm trần 161/161) | Gọi `tdq-dispatch --host claude` (1 tiến trình Rust ~15 ms) kèm fallback 100% Python; nhánh `main` mở ngân sách đóng gói `bin/` |
| Tầng CLI Python & Lịch sử | `tdq_timing.py show` 23,68s + `timing.jsonl` 57 MB; `tdq_state get` 205,7 ms (shadow walk 100 ms); `i18n_check` 635 ms; `tdq_test` 2,69s; `tdq_meta_gate` 3 lệnh `git` | `tdq_timing.py show` < 0,5s + `timing.jsonl` < 1 MB; `tdq_state` bỏ shadow walk ở nhánh đọc + shim Rust < 15 ms; `i18n`/`ccr`/`archify-hash` qua Rust; `tdq_test` có cache AST; `tdq_meta_gate` gom `git` |
| Đóng gói CI & Đa nền tảng | 3/4 binary (thiếu `darwin-x64`), Linux/macOS cũ 9 commit bảo mật vì chỉ kiểm 4 byte magic, không Cargo cache, không `pytest` parity trên CI | 4/4 binary khóa version/hash ở chế độ strict, `Swatinem/rust-cache@v2`, `pytest` parity trên 3 OS, hỗ trợ `--allow-host-only-skew` cho dev 1 OS + SSH build Mac/Linux khi cần |

## 3. Cách tiếp cận & lý do

- **Chọn:** Triển khai tuần tự nhưng phân chia module rời rạc theo mô hình **1 multi-call binary `tdq-dispatch`** với lớp Python shim minh bạch (`scripts/tdq_rust_cli.py`), giữ nguyên 100% đường dẫn lệnh trong `skills/` và bảo toàn đường thoát Python (`TDQ_HOOK_ENGINE=python`, `TDQ_RUST_CLI=0`).
- **Điểm mới so với hiện trạng:**
  - Hợp nhất tầng tăng tốc CLI vào ngay binary `tdq-dispatch` hiện hành kèm cơ chế kiểm soát phiên bản `--version` (tránh lặp 4× dung lượng runtime và giảm nửa bề mặt lệch bản chéo OS).
  - Bổ sung bộ xuất JSON chuẩn Claude Code (`--host claude`) ngay trong `protocol.rs` để một lõi luật duy nhất phục vụ đồng thời cả Antigravity lẫn Claude Code.
  - Sửa tận gốc 4 lỗi thuật toán Python ở `tdq_transcript`/`tdq_timing` trước thay vì viết lại mù sang Rust.
- **Vì:** Dựa trực tiếp trên kết quả kiểm chứng 52 bằng chứng từ `docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.md` và quyết định thiết kế đã chốt cùng người dùng (`1a 2b 3a 4a 5a`).
- **Đã loại:**
  - Tách thêm binary `tdq-cli` thứ 2 — loại vì nhân đôi dung lượng 4 OS (~18–23 MB so với ~9,6–12,8 MB) và tăng gấp đôi rủi ro lệch bản CI khi chưa dùng `tree-sitter`.
  - Dùng `RegexSet` cho nhánh điều kiện one-shot — loại vì biên dịch cả nhánh không chạy, gây phản tác dụng.
  - Xây dựng tiến trình nền Daemon Named Pipe/Unix Socket — loại theo lựa chọn `1a` để tránh rủi ro quản lý vòng đời tiến trình đa OS.

## 3b. Năng lực & công cụ

Chép từ brief mục `### Năng lực dùng được`. Ưu tiên MCP-First: dùng Rust LSP (`tdq-workflow-agy_lsp` đã đạt bậc 8 trên `hooks/rust/tdq-dispatch`) kết hợp Graphify và ripgrep khi sửa mã.

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| tdq-intake | plugin:tdq-workflow-agy | NỀN | mở request, kiểm kê công cụ, khảo sát 3 chiều và phỏng vấn chốt thiết kế |
| tdq-spec | plugin:tdq-workflow-agy | NỀN | lập đặc tả kiến trúc, ranh giới module §2b và Archify BA preview |
| tdq-plan | plugin:tdq-workflow-agy | NỀN | chia kế hoạch từng đợt theo vùng file và ngưỡng kiểm thử |
| tdq-build | plugin:tdq-workflow-agy | NỀN | triển khai Red → Green, QC và báo cáo cuối |
| tdq-conventions | plugin:tdq-workflow-agy | NỀN | chuẩn mã sạch, 6 ký hiệu, trình bày 2 tầng |
| tdq-setup | plugin:tdq-workflow-agy | NỀN | kiểm chứng 8 bậc công cụ và cập nhật luồng setup gỡ lớp bọc Node |
| tdq-status | plugin:tdq-workflow-agy | NỀN | theo dõi trạng thái pipeline |
| tdq-check-status | plugin:tdq-workflow-agy | NỀN | khôi phục phiên nếu gián đoạn |
| tdq-checkportable | plugin:tdq-workflow-agy | NỀN | kiểm chứng gói portable sau build |
| tdq-lean | plugin:tdq-workflow-agy | NỀN | soi mã chết (`session_start.rs`, `evaluate_open_plan_stop`) và chống phình to |
| tdq-browser-research | plugin:tdq-workflow-agy | NỀN | sẵn sàng tra cứu khi cần |
| tdq-browser-test | plugin:tdq-workflow-agy | NỀN | kiểm thử trực quan nếu cần |
| Đã xét 47 skill khác | user/plugin/built-in | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi

### Bảng Hợp đồng & Chữ ký lõi (Contract Signatures)

- Python shim & helpers:
  - `resolve_rust_cli_binary(repo_root: Path | None = None) -> Path | None` (`scripts/tdq_rust_cli.py`)
  - `try_run_rust_cli(subcmd: str, args: list[str], stdin_text: str | None = None, expected_version: str | None = None) -> tuple[int, str, str] | None` (`scripts/tdq_rust_cli.py`)
  - `compact_timing_jsonl(path: Path) -> dict[str, int]` (`scripts/tdq_timing.py`)
  - `smoke_test_rust_binary(bin_path: Path) -> bool` (`install.py` & `tools/install_agy_plugin.py`)
  - `verify_binary_version(path: Path, expected_version: str, target_os: str, host_os: str) -> tuple[bool, str]` (`tools/build_agy_plugin.py`)
- Rust multi-call & hook core:
  - `pub struct InvocationContext` (`hooks/rust/tdq-dispatch/src/storage.rs` — cache `state.json`, `config.json`, `workspace_root` tối đa 1 lần đọc mỗi tiến trình)
  - `pub struct ParsedCommand<'a>` (`hooks/rust/tdq-dispatch/src/command_parser.rs` — phân tích 1 lượt, tách `stripped`, `parts`, `first_token`, cờ nhận diện ASCII nhanh)
  - `pub fn to_claude_json(&self, event_name: &str) -> String` (`hooks/rust/tdq-dispatch/src/protocol.rs` — xuất chuẩn `hookSpecificOutput` / `decision: block` / text cho Claude Code)
  - `pub fn dispatch_cli(args: &[String], workspace_root: &Path) -> i32` (`hooks/rust/tdq-dispatch/src/cli/mod.rs` — xử lý `state-get`, `state-next`, `mcp-policy`, `domains-route`, `i18n-check`, `token-budget`, `ccr`, `archify-hash`)

### Từng bước giải thuật (Step-by-step Execution Logic)

1. **Bước 1 — Vá thuật toán Python (`M1`, `M2`):**
   - Trong `tdq_transcript.py`: lọc tệp ứng viên theo `mtime >= started_at - 60s` trước khi mở tệp; trích `workspace_root`/`cwd` của bản ghi `AGY_TYPES` vào `_projects` để cơ chế dừng sớm và chọn nguồn hoạt động đúng; loại bỏ lệnh `_decode_double_json` thừa ở dòng 600; bỏ qua bước đọc toàn bộ byte + băm SHA-256 + log `miss` khi `TranscriptCache.directory is None` (`cache="off"`).
   - Trong `tdq_timing.py`: khi ghi `docs/tdq/timing.jsonl`, chỉ lưu tối đa danh sách nguồn `accepted` và bảng đếm `rejected_counts` theo lý do thay cho mảng hàng nghìn tệp bị bác bỏ; chạy `compact_timing_jsonl` nén tệp 57 MB hiện hành về `< 1 MB`.
   - Trong `tdq_state.py`: bỏ gọi `find_shadow_states()` trên các lệnh chỉ đọc (`get`, `next`, `modes`, `lech list`) và giữ nguyên trên lệnh ghi (`init`, `set`, `approve`, `status`). Trong `i18n_check.py`, kiểm tra `isascii()` theo tệp trước khi chạy `tokenize`. Trong `tdq_test.py`, lưu chỉ mục import/AST vào `.tdq-ast-cache.json` khóa theo `(rel_path, mtime_ns, size)`. Trong `tdq_meta_gate.py`, tránh gọi lặp `git` khi không có `nhanh_goc` hoặc gộp kiểm tra commit message/status hiệu quả.
2. **Bước 2 — Chuyên biệt hóa launcher & khóa CI (`M3`, `M7`):**
   - Trong `install.py`, `tools/install_agy_plugin.py` và `scripts/tdq_setup.py`: chạy `smoke_test_rust_binary` (truyền `{}` với `--event PostInvocation`, kiểm `rc == 0` và stdout parse ra JSON `{}`), thành công thì thay `node scripts/tdq_hook_launcher.mjs --event` bằng lệnh gọi binary bản địa trực tiếp trong `hooks.json` cục bộ.
   - Thêm `build.rs` trong `hooks/rust/tdq-dispatch` nhúng `CARGO_PKG_VERSION` và `TDQ_GIT_SHA` vào cờ `--version`. Trong `tools/build_agy_plugin.py`, bắt buộc kiểm khớp magic header + version trên binary host và đối chiếu bảng `bin-versions.json` / `SHA256SUMS` ở chế độ strict (mặc định trên CI/release), cho phép `--allow-host-only-skew` in cảnh báo rõ khi dựng cục bộ 1 OS trên Windows.
3. **Bước 3 — Tối ưu nội bộ & Mở rộng Multi-call `tdq-dispatch` (`M4`, `M5`, `M6`):**
   - Áp dụng **byte-prefix guard** (kiểm tra byte/chuỗi con ASCII không phân biệt hoa thường bằng `memchr`/quét lát trước khi gọi `OnceLock<Regex>`) + cờ `(?-u)` cho 34/39 regex thuần ASCII; xây `ParsedCommand` 1 lượt duy nhất; tái dùng `InvocationContext` cho `state.json`/`config.json`; bỏ `reset_stop_streak` khi tệp chưa có hoặc `count == 0`; `break` ngay khi gặp `.git` trong `find_project_ancestor`.
   - Port trực tiếp vào `tdq-dispatch`: RTK `command_gate` (đọc cache/probe `rtk` + chạy `rtk rewrite` trực tiếp khi cần, chỉ đẩy `grep`/`rg`/`findstr` về Python), `read_gate` (> 2 KB + kiểm trùng dải >= 70% trên `.tdq-read.jsonl`), `PostToolUse` subagent, `subagent_dispatch_gate`, `lsp_gate` (`blast_radius` + đọc `.tdq-lsp-module.json`), `pre_tool_use.rs:1504`, `Stop` active (`evaluate_open_plan_stop`), `search_gate` fast-path (khi cửa sổ `.tdq-search.jsonl` đã có tầng khái niệm), và bypass `in_docs` cho leader ở `subagent` mode. Xóa tệp chết `session_start.rs`.
   - Thêm nhánh `cli <subcmd>` (`lexopt` + `ignore` + `memchr`/`sha2` sẵn có) cho 8 lệnh nóng (`state-get`, `state-next`, `mcp-policy`, `domains-route`, `i18n-check`, `token-budget`, `ccr`, `archify-hash`) và bộ xuất `--host claude` cho `hooks/hooks.json` kèm launcher/fallback 100% Python.

### Độ phức tạp tính toán

- **Thời gian (Time Complexity):**
  - Hook `PreToolUse(run_command)` sau tối ưu: $O(L)$ với $L$ là độ dài chuỗi lệnh (1 lượt tách token + kiểm tiền tố byte, 0 biên dịch regex ở >90% lệnh thường).
  - `tdq_timing.py show` sau vá lọc `mtime`: $O(K)$ với $K \ll N$ là số tệp sửa trong cửa sổ request hiện tại (~50 tệp thay vì $N = 6.429$ tệp toàn lịch sử máy).
  - `cli i18n-check` / `cli archify-hash`: $O(B)$ tuyến tính theo tổng số byte tệp quét bằng `memchr`/`sha2`.
- **Không gian (Space Complexity):** $O(L + S)$ — 1 bản sao `state.json` (~4 KB) + `config.json` (<1 KB) trong `InvocationContext`, và không giữ toàn bộ mảng nguồn bị loại trong bộ nhớ hay đĩa của `timing.jsonl`.

### Các ca góc hiểm (Edge Cases & Defensive Handling)

- **Chống âm tính giả bảo mật ở byte-prefix guard:** Mọi bộ lọc nhanh phải so khớp không phân biệt hoa thường (`to_ascii_lowercase` trên bản sao ngắn hoặc quét ASCII CI) và giữ nguyên cảnh báo với lệnh vỏ bọc `cmd /c`, `pwsh -EncodedCommand`, `sh -c`, chuỗi nối `&&`/`;`/`|`.
- **An toàn `schema_version` ở `cli state-get/next`:** Nếu `state.json` thiếu, JSON hỏng, hoặc `schema_version != 6`, Rust trả mã thoát đặc biệt (ví dụ exit `20`) để Python shim tự rơi về `tdq_state.py` gốc (fail-safe 100%, không tự ghi đè hay đoán trạng thái).
- **Lệch phiên bản giữa shim Python và binary Rust:** Python shim đối chiếu nhanh mã phiên bản (hoặc cờ `TDQ_RUST_CLI=0`); nếu binary cũ hơn hoặc lỗi chạy, lập tức rơi về thực thi Python gốc và ghi 1 dòng log `stderr` (tắt được bằng `TDQ_LOG=0`).
- **Tương thích Windows/POSIX ở `hooks/hooks.json` và `install.py`:** Trên máy thiếu binary hoặc binary không khớp kiến trúc, `hooks/hooks.json` và `tdq_claude_hook_launcher.mjs` tự rơi về `py -3`/`python3` mà không bao giờ treo hay trả lỗi exit khác 0 ngoài ý muốn.

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ trực quan (Analogy):** Hãy hình dung TDQ-Workflow là một siêu thị có 2 cửa thanh toán (Antigravity và Claude Code). Trước đây, cửa Antigravity dù đã có máy quét mã vạch siêu nhanh (Rust) nhưng vẫn bắt khách đi qua bàn ghi giấy tay trước cửa (Node launcher +62 ms), thấy mặt hàng phổ biến như `git` lại đẩy sang quầy thủ công (RTK cold-path), còn mỗi lần quét máy lại phải khởi động lại toàn bộ từ điển ngôn ngữ (biên dịch 14 regex lạnh). Ở kho sau, nhân viên kiểm kê (`tdq_timing`) đang mở lại toàn bộ 6.429 thùng hàng cũ từ năm ngoái chỉ để đếm doanh thu hôm nay. Đợt nâng cấp này vừa dẹp bàn ghi giấy, dạy máy quét nhận diện ngay mặt hàng quen thuộc, lắp thêm máy quét cho cửa Claude Code, vừa sửa sổ kiểm kê chỉ mở đúng thùng hàng hôm nay.
- **Thuật ngữ dự án (Glossary):**
  - `Byte-prefix guard`: Phép kiểm tra chuỗi con/ký tự ASCII siêu nhẹ (vài nano-giây) đặt trước `OnceLock<Regex>` để tránh khởi tạo bộ máy regex nặng khi câu lệnh hoàn toàn không liên quan.
  - `InvocationContext`: Cấu trúc dữ liệu sống trong suốt 1 lần chạy tiến trình `tdq-dispatch`, giữ bản đọc duy nhất của `state.json` và `config.json` thay vì mở lại đĩa nhiều lần.
  - `Python Shim`: Lớp bọc mỏng ngay trong `scripts/*.py` tự chuyển việc sang `tdq-dispatch cli <subcmd>` khi binary sẵn sàng và rơi về mã Python gốc khi tắt `TDQ_RUST_CLI=0` hoặc thiếu binary.
  - `Cross-OS Binary Skew`: Tình trạng binary Windows đã cập nhật bản vá mới nhưng binary Linux/macOS vẫn là bản cũ do thiếu bước đối chiếu phiên bản khi đóng gói.

## 4. Yêu cầu bắt buộc

- **Log service bật mặc định:** Mọi lệnh CLI mới/sửa đổi (`scripts/tdq_rust_cli.py`, `tdq-dispatch cli ...`, `scripts/tdq_claude_hook_launcher.mjs`, `tools/build_agy_plugin.py`) đều ghi log có timestamp ISO-8601 ra `stderr` mặc định, tắt được hoàn toàn qua biến môi trường `TDQ_LOG=0`.
- Không placeholder, không `TODO` stub, không bỏ qua lỗi im lặng; eval chỉ chạy khi người dùng yêu cầu và kích hoạt (`opt-in`).
- Mỗi module M1–M7 đều có unit test riêng chạy được bằng một lệnh và kiểm thử đối xứng Rust–Python; mọi hành vi mới đi qua chu trình Red → Green.
- Tuân thủ 5 nguyên tắc SOLID, độ phức tạp `cyc <= 10` / `cog <= 15`, hàm `<= 50` dòng và bộ luật Python + Rust trong `skills/tdq-build/references/rules/`.

## 5. Ràng buộc & rủi ro

Ràng buộc kiến trúc phải giữ (chép nguyên văn từ `docs/kien-truc.md`):
- "`hooks/` được gọi `scripts/`; `scripts/` **không** được import `hooks/` — hook chạy trong tiến trình của Claude Code, kéo ngược sẽ buộc CLI phụ thuộc môi trường hook." — chạm ở `scripts/tdq_rust_cli.py`, `scripts/tdq_state.py`, `scripts/tdq_meta_gate.py`.
- "`skills/` chỉ được **nhắc tên lệnh** của `scripts/`, cấm chép nội dung script vào skill — hai bản chép tay sẽ lệch nhau và không có phép kiểm nào bắt được." — giữ nguyên 0 thay đổi nội dung script trong `skills/`.
- "Chỉ `scripts/tdq_state.py` được ghi `docs/tdq/state.json`; mọi nơi khác chỉ đọc qua CLI." — chạm ở `hooks/rust/tdq-dispatch/src/cli/` (`state-get` và `state-next` chỉ đọc 100%, không bao giờ ghi `state.json`).
- "File code MỚI bắt buộc nằm trong `scripts/` hoặc `hooks/` — thư mục khác bị `.graphifyignore` loại nên đồ thị không thấy. Ngoại lệ duy nhất: adapter của host" — mọi mã nguồn mới chỉ đặt trong `scripts/` và `hooks/rust/tdq-dispatch/src/` (cùng thư mục phát hành `bin/`).
- Giữ đủ 23/23 mã AGY (`all_agy_codes`), `schema_version=6`, giữ 100% tương thích 2 host Antigravity & Claude Code và đường thoát Python (`TDQ_HOOK_ENGINE=python`, `TDQ_RUST_CLI=0`).
- **Tải/cài đặt gói mới:** Crate Rust bổ sung tối giản (`lexopt`, `ignore`) nằm trong `Cargo.toml`/`Cargo.lock` khi `cargo build` (cần mạng crates.io nếu chưa có trong cargo cache, không cài thêm phần mềm hệ thống ngoài hay mô hình AI; nếu cần SSH sang máy macOS/Linux chỉ dùng cấu hình sẵn có được người dùng cho phép).

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Thêm `lexopt`/`ignore` vào `Cargo.toml` làm phình binary hoặc ảnh hưởng ngưỡng `hot_direct <= 25 ms` | Chạm trần hiệu năng hook hoặc chậm CI | Chỉ thêm đúng 2 crate thuần Rust nhẹ (`lexopt` 0 dep, `ignore` tái dùng `regex`/`memchr`), chạy benchmark độ trễ ngay sau build |
| Byte-prefix guard hoặc RTK fast-path bỏ sót biến thể bypass lệnh nguy hiểm | Hồi quy bảo mật ở `PreToolUse` | Viết bộ test đối kháng (hoa/thường, `cmd /c`, `pwsh -enc`, nối chuỗi `;`/`&&`), chạy toàn bộ Golden Parity và mời `tdq-security-reviewer` rà soát độc lập |
| Nén `docs/tdq/timing.jsonl` làm hỏng parser đọc lịch sử cũ | Mất dữ liệu thống kê cũ hoặc gãy `tdq_timing.py` | Sao lưu kiểm chứng tổng số bản ghi (`202` dòng), chỉ cắt mảng `sources` bị loại thành `rejected_counts`, kiểm thử đọc lại 100% dòng bằng `tdq_timing.py` |
| Thay đổi ngân sách nhánh `main` đóng gói `bin/` làm đỏ kiểm thử release | Gãy luồng phát hành nhánh `main` cho Claude Code | Cập nhật minh bạch danh sách phê duyệt thư mục `bin/` trong `scripts/build_portable.py` và bộ kiểm thử portable, xác minh `--sinh-main` sạch |
| Máy cục bộ Windows không tự biên dịch được bản native Linux/macOS | Lệch phiên bản giữa Windows và Linux/macOS trước khi chạy CI | Kiểm chứng xây dựng Windows thực + nâng cấp CI 4 OS; tận dụng SSH máy Mac/Linux nếu có sẵn host và kết nối thành công, hoặc ghi rõ vào mục Giới hạn ở report |

## 6. QC & Definition of Done

Mức QC đã chốt với người dùng: **`full`** (`DoD` + trọn bộ unit test + `smoke-e2e --changed` + `cargo test --locked` + Golden Parity 23 mã AGY + kiểm tra ràng buộc kiến trúc & clean code + review bảo mật nhẹ).

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Vá 4 lỗi `tdq_timing`/`tdq_transcript` & nén `timing.jsonl` | `tdq_timing.py show` trên kho hiện tại hoàn tất dưới 1000 ms (không còn spam 12.848 dòng miss khi `cache=off`); `docs/tdq/timing.jsonl` nhỏ hơn 2 MB và giữ đủ 100% số dòng bản ghi lịch sử hợp lệ JSON | Đo gốc ngày 2026-11-28: `tdq_timing.py show` = 23.678,68 ms (`--host claude` = 110,23 ms); `timing.jsonl` = 57,02 MB (202 dòng) | Nếu cửa sổ request hiện tại vẫn có nhiều tệp AGY > 100 MB khiến Python tốn > 1000 ms, giới hạn đọc đuôi/đầu metadata tối đa 64 KB mỗi tệp không thuộc phiên hiện tại và ghi nhận mức đo thực vào báo cáo |
| Q2 | Tối ưu Python cốt lõi (`tdq_state`, `i18n_check`, `tdq_test`, `tdq_meta_gate`) & dọn rác | `tdq_state.py get phase` chạy thuần Python (`TDQ_RUST_CLI=0`) dưới 140 ms (không gọi `find_shadow_states`); `tdq_test.py` có cache AST; `tdq_meta_gate.py` giảm lệnh `git` thừa và PASS; không còn tệp `.lock`/`.tmp` mồ côi cũ trong `docs/tdq/` | Đo gốc ngày 2026-11-28: `tdq_state get` = 205,73 ms (`find_shadow_states` = 100,09 ms); `tdq_test` full radius = 2.688,25 ms; `tdq_meta_gate` = 301,08 ms (`git` = 204 ms) | Nếu nền Windows dao động làm bản thuần Python vượt 140 ms, xác minh trực tiếp bằng đo nội bộ in-process `find_shadow_states` không chạy (0 lần gọi) và lưu số đo wall-clock thực |
| Q3 | Gỡ lớp bọc Node tại cài đặt & hiệu năng nhánh nóng `tdq-dispatch` | Trình cài đặt viết lại `hooks.json` cục bộ gọi thẳng binary bản địa khi smoke-test PASS (và fallback sạch khi lỗi); độ trễ `tdq-dispatch.exe` trên máy Windows đạt `hot_direct <= 25 ms`, `hot_shell <= 32 ms`, `weighted_ms <= 40 ms`, và nhánh `run_command` nội bộ (`echo hi`) giảm từ 7,2 ms xuống dưới 2,0 ms | Đo gốc ngày 2026-11-28: Node launcher `read_file` = 69,00 ms vs Rust trực tiếp = 7,35 ms; `run_command echo hi` nội bộ = 7,22 ms; `git status` RTK cold = 198,77 ms | Nếu trên Windows có nhiễu Windows Defender làm wall-clock vượt biên tạm thời, đối chiếu giá trị trung vị 7 lượt và trường `ms=` nội bộ từ `TDQ_LOG=1`, ghi nhận độ lệch nếu có bằng `lech add` |
| Q4 | Triệt tiêu các cold-path nóng + mở rộng 8 lệnh `cli` multi-call & Python shim | Toàn bộ `cargo test --locked`, bộ đối xứng Golden Parity 23/23 mã AGY và kiểm thử `read_gate` overlap 70%, RTK fast-path, `lsp_gate`, `subagent_dispatch_gate`, `Stop` active, `cli state-get/next`, `mcp-policy`, `domains-route`, `i18n-check`, `token-budget`, `ccr`, `archify-hash` đều PASS; kết quả Rust khớp 100% bản Python khi bật `TDQ_RUST_CLI=0`; tốc độ `tdq_state.py get phase` qua shim Rust đạt dưới 50 ms | Đo gốc ngày 2026-11-28: `tdq_state get` = 205,73 ms; `i18n_check` = 634,76 ms; `mcp_policy` = 91,09 ms; `tdq_ccr` 55 KB = 156,96 ms | Nếu Python shim vẫn mất phí khởi tạo Python ~45 ms khi gọi qua `scripts/tdq_state.py`, chứng minh tốc độ gọi trực tiếp `tdq-dispatch.exe cli state-get` đạt dưới 20 ms và giữ shim làm lớp tương thích ngược an toàn |
| Q5 | Kết nối host Claude Code (`--host claude`) & đóng gói nhánh `main` | `tdq-dispatch --host claude` xuất đúng JSON `hookSpecificOutput` / `decision: block` / text cho các sự kiện Claude Code; `hooks/hooks.json` chạy qua Rust khi có binary và fallback 100% Python khi thiếu binary hoặc `TDQ_HOOK_ENGINE=python`; luồng tạo nhánh `main` đóng gói `bin/` và vượt qua toàn bộ kiểm thử portable | Đo gốc ngày 2026-11-28: Claude Code chạy 17 lệnh Python (`edit_gate` = 121,13 ms, `Bash` = 296–374 ms); nhánh `main` 0 binary ở 161/161 tệp | Nếu một sự kiện phức tạp của Claude Code (như `SessionStart` hoặc `UserPromptSubmit`) chưa đạt tương đương 100% trong Rust, giữ nguyên ủy quyền sự kiện đó về script Python gốc và ghi rõ vào báo cáo |
| Q6 | Khóa CI 4 nền tảng, kiểm khớp version binary, log `TDQ_LOG=1/0` & bảo mật | `.github/workflows/build-rust-hooks.yml` có đủ 4 target + cache Cargo + `pytest` parity; `tools/build_agy_plugin.py` từ chối sai lệch version ở chế độ strict và pass ở `--allow-host-only-skew`; toàn bộ thành phần mới hỗ trợ `TDQ_LOG=1/0`; rà soát độc lập bởi `tdq-security-reviewer` không còn lỗi mức Cao/Trung bình chưa vá; trọn bộ unit test và `Auto Meta-Gate` PASS | Đo gốc ngày 2026-11-28: 3/4 binary trên đĩa, Linux/macOS lệch 9 commit; trọn bộ test gốc 5.037 passed / 0 failed | Nếu không kết nối SSH được tới máy Mac/Linux trong phiên này, giữ 3 binary non-Windows ở trạng thái chờ CI build lại khi push, ghi rõ vào mục Giới hạn và kiểm chứng đầy đủ cơ chế strict version trên unit test |

**DoD:** Toàn bộ 6 đầu ra trong §2 hoàn chỉnh trên đĩa; 6/6 hạng mục Q1–Q6 cùng 4 cổng cố định `QC-F1`–`QC-F4` (ở mức `full`, gồm `cargo test --locked`, Golden Parity, `smoke-e2e --changed`, `tdq_test.py tron-bo` và `Auto Meta-Gate`) đều PASS; đánh giá bảo mật `tdq-security-reviewer` sạch lỗi Cao/Trung bình; nhật ký làm việc và cặp báo cáo MD + Archify HTML hoàn tất.

## 7. Câu hỏi còn mở
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-28-1257-toi-uu-rust-va-he-thong-tdq-preview.manifest.json -->
<!-- manifest_digest: 8f47b0ce601bd8e0a19c6ad985d56249d31d570c96fea639d7acc066823d10b3 -->
<!-- tdq-archify-binding:end -->