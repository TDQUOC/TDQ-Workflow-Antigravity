# BÁO CÁO — Full MCP Access Across All Projects & Windows Tailscale Proxy (v2.8.1)

Ngày: 2026-12-15 · Mã yêu cầu: 2026-12-15-0014-full-mcp-access (20 mục Plan & QC tick đủ: T1.1..T3.2, Q1..Q6, QC1.1..QC1.4) · Domain: code-build · Persona: Principal Systems & Security Architect · Confidence: High
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Bản nâng cấp giúp công cụ trình duyệt mở toàn bộ ổ đĩa hiện có, chạy mượt nhiều cửa sổ và không mất cấu hình khi cập nhật. Hệ thống hỗ trợ thư mục có ký tự đặc biệt, giữ công cụ gọn dưới 64 ký tự và thêm cầu nối tài liệu cục bộ trên Windows. Quá trình kiểm định độc lập vượt qua đủ 12 tiêu chí nghiệm thu, 229 ca kiểm thử Python và 240 ca kiểm thử Rust.

**Trước request (trạng thái/flow):** Trước đây tiện ích chỉ cấp quyền thư mục tạm nên bị chặn khi đổi ổ đĩa, lỗi với ký tự đặc biệt trên Windows, mất cấu hình khi cập nhật và kẹt khóa khi mở nhiều cửa sổ.

**Sau request (trạng thái/flow):** Quyền truy cập được tách sang hồ sơ cá nhân độc lập, tự quét ổ đĩa, xử lý khóa đồng bộ và bổ sung cầu nối tài liệu Windows:
- **Mở toàn bộ ổ đĩa và bảo toàn sau cập nhật:** Hồ sơ cá nhân độc lập giúp tự cấp quyền mọi ổ đĩa đang gắn mà không bị ghi đè khi nâng cấp tiện ích.
- **An toàn ký tự đặc biệt và chạy nhiều cửa sổ:** Chạy trực tiếp trình thực thi an toàn cho tên thư mục có dấu đặc biệt và tự chuyển sang hồ sơ cô lập khi trình duyệt đang mở.
- **Giữ dưới 64 ký tự và dọn khóa kẹt:** Nhóm công cụ chuẩn giữ gọn dưới ngưỡng giới hạn, trong khi máy chủ bộ nhớ được tách sang hồ sơ cá nhân kèm dọn khóa mồ côi.
- **Cấp quyền nhiều máy chủ và cầu nối Windows:** Tách chuẩn từng tên máy chủ ở cả hai nền tảng và chạy máy chủ web nội bộ theo tiền tố cho mạng nội bộ Tailscale trên Windows.

```mermaid
flowchart LR
    UserCfg["Hồ sơ quyền cá nhân"] --> Launcher["Bộ khởi chạy trình duyệt"]
    Project["Dự án bất kỳ trên mọi ổ đĩa"] --> Launcher
    Launcher -->|"Quét ổ đĩa và kiểm tra khóa đồng bộ"| Browser["Trình duyệt Chrome"]
    Updater["Trình cài đặt và cập nhật"] -->|"Giữ nguyên cấu hình cá nhân"| UserCfg
    PolicyCLI["Công cụ cấp quyền máy chủ"] -->|"Lưu từng tên máy chủ hợp lệ"| Trust["Kho tin cậy chung"]
    WindowsProxy["Cầu nối tài liệu cục bộ"] -->|"Phục vụ theo tiền tố an toàn"| Tailnet["Xem trước qua Tailscale"]
```

**Đã test gì / Phương pháp kiểm chứng:** Chạy kiểm định 3 vòng mức Ultra (`tdq-reviewer` Red-Team + `tdq-qc-tester` độc lập) sau toàn bộ thay đổi Wave 1–3 và bản vá `QC1.1..QC1.4`: `cli verify --all --json` (`12/12` mục `M1..M6` & `Q1..Q6`), 12 suite pytest vùng chạm (bộ 12 suite theo prompt & bộ 12 suite theo Plan Q1/T3.2), toàn bộ unit + integration test Rust `cargo test --locked`, `tdq_simulate_verify.py` sandbox 6 tầng, `i18n_check.py`, `token_budget.py`, `sync_plugin_scripts.py --check`, `tdq_archify.py status`, `smoke-e2e --changed`, đo SHA-256 parity hai chiều `bin/` ↔ `plugins/tdq-workflow-agy/bin/` và `scripts/` ↔ `plugins/tdq-workflow-agy/scripts/`, cùng các probe thực địa HTTP `--prefix`, symlink `.git`/`.TDQ-RUNTIME`, Rust forwarding, `TDQ_LOG=0` và `mcp approve`.
**Kết quả test / Kết quả kiểm chứng:** Đạt `VERDICT: PASS` (0 phát hiện `CRITICAL`/`HIGH`/`MEDIUM`/`LOW` còn tồn sau `QC1.4` và bản hardened `TDQ_PREVIEW_HOST`): `cli verify --all --json` đạt `12/12 PASS` (`ok=true, failed=0, worktree_diff_sha256="4905b3ed4a9d70b08139c04b339855ee02e80b11bd1eda6245c479e59b071731"`); bộ 12 suite pytest Prompt đạt `229 passed in 22.32s` (`47 passed` ở `test_tdq_doc_server.py`); bộ 12 suite Plan Q1/T3.2 đạt `224 passed, 11 subtests passed in 19.21s`; Rust `cargo test --locked` đạt `240 passed` (`234 lib + 6 bin`); `tdq_simulate_verify` `core_gate=PASS (5.619s–7.116s, T1..T6 PASS)`; `i18n_check`: `0` dòng Việt ở `24` file; `token_budget`: `checked=15 findings=0`; `sync_plugin_scripts --check`: `0 drift item(s)`; `tdq_archify`: `status="current" (132/132, gaps=0, spine_errors=0)`; `0` `.pyc` trong `plugins/tdq-workflow-agy/`; `TDQ_LOG=0`: `0 B` stderr.
**Đầu ra:** `hooks/rust/tdq-dispatch/src/cli/{scanners.rs,doc_cmd.rs}`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/{v2_policy.rs,mcp_policy.rs,tests.rs}`, `bin/`, `plugins/tdq-workflow-agy/bin/`, `scripts/`, `plugins/tdq-workflow-agy/scripts/` (`tdq_mcp_launcher.mjs`, `tdq_devtool_mcp.py`, `tdq_setup.py`, `tdq_simulate_verify.py`, `tdq_doc_server.py`, `mcp_policy.py`, `defaults/mcp-policy.default.json`), `install.py`, `tools/{install_agy_plugin.py,patches/agy_launchers.py}`, `tests/` và `docs/tdq/qc/2026-12-15-0014-full-mcp-access.md` · **Tạo tác:** `docs/tdq/artifacts/2026-12-15-0014-full-mcp-access/` · **Archify / Hologram HTML:** `docs/tdq/reports/2026-12-15-0014-full-mcp-access.html`
**Giới hạn:**
- `smoke-e2e --changed` (`uv run --with pytest --with pytest-xdist --with pillow`): đạt `182 passed, 1 failed`, điểm trượt duy nhất nằm ở `tests/test_rust_parity_doc_lint.py::test_parity_repo_skills_and_changelog` do dòng `CHANGELOG.md:7-11` vi phạm `[R5]` có sẵn trên `dev@b73b5b2b` (nhánh này không chạm `CHANGELOG.md`).
- `tdq plan --check-all`: ghi nhận 1 cảnh báo `L172 [T3.2]: missing symbol pytest` do `pytest` là công cụ chạy qua `uv --with`, không phải symbol định nghĩa trong `tests/test_tdq_mcp_full_access.py` (`check_wave` đạt `errors=0`).
- Biên dịch chéo `tdq-dispatch.exe` (`4,817,408 B`) và các nhánh `win32` của `tdq_mcp_launcher.mjs` / `tdq_doc_server.py` được kiểm chứng trên macOS bằng target Windows GNU, parity SHA-256 và mock `platform="win32"` (chưa chạy thực địa trên phần cứng Windows thật; `tdq-dispatch-linux-x86_64` giữ nguyên bản gốc trên macOS).
**Lệch spec chờ duyệt:**
- `#1 [cho] SCOPE`: ngưỡng `declared Chạm:`, đo `docs/architecture/` → chọn giữ (`tdq archify sync-master` ở `T3.1` đồng bộ `docs/architecture/` song hành `docs/tdq/models/registry/`).
- `#2 [cho] SCOPE`: ngưỡng `declared Chạm:`, đo `tests/test_rust_parity_mcp_budget.py` → chọn giữ (bổ sung test parity `approve --server a,b` và tool tier Chrome v1.16.0 ở `T1.4`/`T1.5`).
- `#3 [cho] SCOPE`: ngưỡng `declared Chạm:`, đo `tests/test_install_caveman.py` → chọn giữ (khôi phục `sys.path` sau import `PLUGIN_SCRIPTS` để không nhiễm chéo khi chạy nhiều suite pytest).
- `#4 [cho] SCOPE`: ngưỡng `declared Chạm:`, đo `install.py` → chọn giữ (đã khai báo ở Plan `T2.1` & Spec `§2b`; bị lược ở spec-ledger extractor do không có dấu `/`).
- `#5 [cho] SCOPE`: ngưỡng `declared Chạm:`, đo `graphify-out/` → chọn giữ (tệp cache đồ thị cục bộ có sẵn từ 2026-12-11).
**Git:** chưa commit (đang nằm trên nhánh `feat/full-mcp-access` tách từ `dev@0903218d`; commit `7952f321` chứa Wave 1, phần working tree chứa Wave 2 + sửa `QC1.1..QC1.4`)

## Thời gian
```text
Request `2026-12-15-0014-full-mcp-access` · lane full · opened at 2026-12-15T00:14:29+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| analyze | 13 min | 11 min [partial] | 55s [partial] | — [unavailable] | 11 min [partial] | 2 min [partial] | 1 |
| spec | 9 min | 8 min [partial] | 1 min [partial] | — [unavailable] | 8 min [partial] | 1 min [partial] | 2 |
| plan | 5 min | 3 min [partial] | 1 min [partial] | — [unavailable] | 3 min [partial] | 3 min [partial] | 2 |
| implement | 30 min | 30 min [partial] | 4 min [partial] | — [unavailable] | 30 min [partial] | 0s [partial] | 1 |
| qc | 1h 50min | 1h 50min [partial] | 10 min [partial] | — [unavailable] | 1h 50min [partial] | 8s [partial] | 1 |
| report | 0s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| Total | 2h 48min | 2h 42min [partial] | 18 min [partial] | — [unavailable] | 2h 42min [partial] | 6 min [partial] |  |

Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
- api_request_seconds: missing_pairs,unreadable_or_uncertain_source
- tool_call_seconds: unreadable_or_uncertain_source
- background_job_seconds: schema_has_no_confirmed_lifecycle
- observed_union_seconds: missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
- unattributed_seconds: wall_minus_observed_union;missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
MD/Code ratio: 0.19x (spec 142L + plan 222L / code 1910L)

## Agent Role Telemetry

No agent role telemetry recorded yet.
```

## Thân PR
**Tóm tắt:** Cấp quyền Chrome DevTools MCP ổn định xuyên suốt mọi dự án và mọi ổ đĩa qua cấu hình cá nhân `~/.tdq/chrome-devtools.json`, đồng bộ `tdq mcp approve` đa server, mở khóa đa cửa sổ `isolated_when_locked` và bổ sung cầu nối HTTP `--prefix` cho Tailscale Serve trên Windows. · **Trước/Sau:** Xem sơ đồ Archify tại `docs/tdq/reports/2026-12-15-0014-full-mcp-access.html` và báo cáo QC Ultra tại `docs/tdq/qc/2026-12-15-0014-full-mcp-access.md`. · **Đã kiểm:** `cli verify --all --json` (`12/12 PASS`), `229` & `224` pytest suites (`0 failed`), `cargo test --locked` (`240 passed`), `tdq_simulate_verify.py` (`core_gate=PASS`), `sync_plugin_scripts.py --check` (`0 drift`), `i18n_check.py` (`0`), `token_budget.py` (`0`), `tdq_archify.py status` (`current 132/132`) và `0` `.pyc`. · **Rủi ro hồi quy:** Đã khóa bằng test parity `Rust↔Python` (`test_tdq_doc_server.py`, `test_rust_parity_mcp_budget.py`), test `&`/`!` + khóa đồng bộ đa cửa sổ (`test_agy_launcher_v2.py`), test cài đặt không phá cấu hình cá nhân (`test_tdq_mcp_full_access.py`, `test_install_agy_v2.py`) và test cô lập host/user-site (`test_tdq_setup.py`).
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-15-0014-full-mcp-access.manifest.json -->
<!-- manifest_digest: de33c05f37dd42a25e7a816f45025df953ac3e2f31e659a63b0e4e461ada3444 -->
<!-- tdq-archify-binding:end -->