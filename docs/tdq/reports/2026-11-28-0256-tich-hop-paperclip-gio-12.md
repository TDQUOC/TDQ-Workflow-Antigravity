# BÁO CÁO — Tích hợp các cơ chế tương thích từ Paperclip và mở rộng Domain Pack (Giỏ 1 + Giỏ 2)

Ngày: 2026-11-28 · Mã yêu cầu: 2026-11-28-0256-tich-hop-paperclip-gio-12 (11/11 task và 6/6 DoD tick đủ)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

> **Tóm tắt dễ hiểu:** Trước đây, hệ thống chỉ có 4 gói lĩnh vực, cấu hình công cụ ngoài dễ bị ghi đè trắng và bản tóm tắt chưa che khóa. Sau nâng cấp Python, Rust và vòng vá bảo mật, hệ thống có 8 gói lĩnh vực, 6 cấu hình chỉ đọc và cảnh báo bàn giao tự động. Toàn bộ 5037 bài kiểm thử Python và 46 bài Rust đều đạt xanh, không lỗi.

**Trước request (trạng thái/flow):**
Bản `v0.108.0` chỉ có 4 gói lĩnh vực mặc định (`code-build`, `research-rca`, `pm-ba-content`, `ops-checklist`), `_read_pack_file` không kiểm kiểu dữ liệu và mọi ca hòa điểm rơi về `code-build`. Cấu hình `mcp-policy.json` ghi đè toàn bộ mảng `trusted_servers`/`read_prefixes`/`write_prefixes` làm mất máy chủ mặc định và chưa có lệnh `preset`. Bản tóm tắt `tdq_ccr.py` cùng tệp `.txt` của Rust `storage.rs` chưa che khóa JSON/JWT/Digest/homeDir hay quét Prompt Injection, còn `subagent_stop.py` chỉ ghi log `_info` khi trợ lý writer bàn giao lỗi hoặc thiếu `test_result`.

**Sau request (trạng thái/flow):**
- **8 gói lĩnh vực đồng bộ Python–Rust (`M1` + `M5`):** Thêm 4 gói thuần ASCII (`security`, `devops`, `designer`, `cto`) nhúng đồng bộ trong `scripts/defaults/domains/` và Rust `EMBEDDED_DOMAIN_PACKS`, giữ nguyên toàn bộ 10 câu định tuyến gốc; bổ sung kiểm kiểu từng trường hỗ trợ `partial override`, giải hòa `priority` (`priority_tie_break`), lệnh CLI `validate`/`init-pack` và kiểm kiểu trong Rust `merge_domain_pack_obj`.
- **Chính sách MCP cộng dồn & 6 preset chỉ đọc (`M2` + `M5`):** Hỗ trợ 3 khóa `append_trusted_servers`, `append_read_prefixes`, `append_write_prefixes` (fail-closed `corrupt=True` khi sai kiểu) đồng bộ Python–Rust cùng lệnh `mcp_policy.py preset` cho 6 plugin Marketplace (`sonarqube`, `orca-security`, `harness`, `arize`, `figma`, `stripe`). Sau vòng kiểm toán bảo mật (`QC1.1`), kiểm tra lệnh phá hủy chạy trước nhánh tin cậy, nhánh mặc định `read` giới hạn cho `baseline_trusted & trusted` lấy thuần từ `EMBEDDED_MCP_POLICY_JSON` nên mọi lệnh phá hủy/ghi (`drop_table`, `exec_cmd`, `refund_payment`, `create_invoice`) đều bị chặn `[TDQ:READONLY]` tới khi `approve`.
- **Che secret chống ReDoS & Prompt Injection Guard (`M3` + `M5`):** Giữ nguyên 100% byte gốc `.raw` SHA-256 ở `tdq_ccr.py`, mở rộng `setup_status.mask_secrets` + `mask_home_paths` (JSON/escaped-JSON, compound Authorization/Digest, JWT, PEM, homeDir) kèm giới hạn quantifier loại bỏ ReDoS bậc 3 (đo thực tế `"-key"*2000` giảm từ `5.09s` xuống `0.0067s`), quét 4 mẫu Prompt Injection trước khi che (`input_redaction_mismatch`, cảnh báo `[UNTRUSTED-CONTENT-WARNING: ...]`) và đồng bộ 9 regex che khóa `OnceLock<Vec<Regex>>` trong Rust `storage.rs::check_and_store_ccr`.
- **Claim-vs-Proof ở `SubagentStop` & Đóng gói AGY Windows (`M4` + `M6`):** `subagent_stop.py` tự ghi bản ghi Blackboard `needs_verify` và phát ngữ cảnh `[TDQ:BLACKBOARD]` khi writer dừng ở trạng thái khác `failed`/`blocked` (kể cả giả mạo `"ok"`) mà thiếu phiếu bàn giao hợp lệ hoặc thiếu `test_result`, giữ nguyên `23` mã `all_agy_codes` và biên dịch lại `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe` Windows.

**Phân bổ đội (Team Mode):** 5/7 task gốc giao trợ lý chạy song song qua worktree riêng (`T1.1`, `T1.2`, `T1.3`, `T2.2`, `T3.1`), 2/7 task Leader giữ do chạm luật/hook (`T1.4`, `T2.1`); bổ sung 1 lượt kiểm toán độc lập `tdq-security-reviewer` và 4 task vá vòng QC (`QC1.1`–`QC1.4`), dọn sạch 0 worktree mở.

**Đã test gì:**
- Unit & contract tests từng cụm (`Q1`–`Q4`): `tests/test_tdq_domains.py`, `tests/test_mcp_policy.py`, `tests/test_setup_status.py` (gồm benchmark chống ReDoS), `tests/test_tdq_ccr.py`, `tests/test_codex_run.py`, `tests/test_agent_upgrade_mvp.py`, `tests/test_read_gate.py`.
- Rust & Parity & Đóng gói (`Q5`): `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`, `cargo clippy --locked --all-targets`, `tools/build_agy_plugin.py`, `tests/test_rust_dispatch_parity.py`, `tests/test_setup_bundle_e2e.py`, `tests/test_build_portable.py`.
- Kiểm định toàn cục (`Q6`, `QC-F1`–`QC-F4`): `scripts/tdq_meta_gate.py`, `scripts/i18n_check.py`, `ruff check --select F,E,B`, kiểm AST chiều dài hàm (`<= 50` dòng) & import `hooks/`, đánh giá bảo mật `tdq-security-reviewer`, `scripts/tdq_test.py smoke-e2e --changed` và trọn bộ `scripts/tdq_test.py tron-bo --workers auto --fresh --reuse off`.

**Kết quả test:**
- `Auto Meta-Gate`: **PASS (3/3 checks, 0.29s)** (`doc_lint` 0 lỗi, `i18n_check` 0 lỗi trên 18 file, `git_co_author` 0 lỗi).
- `Q1`–`Q4`: `test_tdq_domains.py` **18/18 OK** (`max_fn=37L`), `test_mcp_policy.py` **17/17 OK** (`max_fn=38L`), `test_setup_status.py + test_tdq_ccr.py + test_codex_run.py` **125 passed / 2 skipped / 89 subtests** (`-key*2000`: `0.0067s`), `test_agent_upgrade_mvp.py + test_read_gate.py` **52 passed / 45 subtests**.
- `Q5`: `cargo test --locked` **46 passed / 0 failed** (`cargo clippy` 0 lỗi, 0 cảnh báo ở file sửa), `build_agy_plugin.py` **OK** (`py=93`, `mjs=3`, `md=22`, `ref_md=68`), `pytest parity + bundle + portable` **103 passed / 4 subtests** (`len(AGY_CODES) == 23`).
- `Q6` & `QC-F1`: `tdq_test.py smoke-e2e --changed` **419 passed / 239 subtests / 0 failed** (`302.03s`); `tdq_test.py tron-bo --workers auto --fresh --reuse off` **5037 passed / 38 skipped / 3134 subtests / 0 failed** (`cases=5075`, `324.71s`, `tdq_test.py so`: `1/2` lượt full-suite, `0` radius misses).
- QC tổng thể: **PASS 6/6 DoD và 4/4 hạng mục cố định** (xem chi tiết tại [docs/tdq/qc/2026-11-28-0256-tich-hop-paperclip-gio-12.md](../qc/2026-11-28-0256-tich-hop-paperclip-gio-12.md)).

**Đầu ra:** `scripts/defaults/domains/{security,devops,designer,cto}.json`, `scripts/tdq_domains.py`, `scripts/mcp_policy.py`, `scripts/setup_status.py`, `scripts/tdq_ccr.py`, `hooks/scripts/subagent_stop.py`, `hooks/rust/tdq-dispatch/src/{events/pre_tool_use.rs,storage.rs}`, `plugins/tdq-workflow-agy/` (gồm `bin/tdq-dispatch.exe` Windows mới) và 7 file kiểm thử tương ứng · **Archify HTML:** `docs/tdq/reports/2026-11-28-0256-tich-hop-paperclip-gio-12.html`

**Giới hạn:**
1. Ba tệp thực thi Rust cho Linux và macOS (`plugins/tdq-workflow-agy/bin/tdq-dispatch-linux-x86_64`, `tdq-dispatch-darwin-arm64`, `tdq-dispatch-darwin-x64`) giữ nguyên bản có sẵn trên đĩa và sẽ được CI `.github/workflows/build-rust-hooks.yml` biên dịch lại sau khi người dùng cho phép push; `muc_qc=full` không chạy live runtime test (`4a`).
2. Yêu cầu mở qua cờ bỏ qua LSP Python (`lsp_bo_qua`): lý do `"Python LSP chưa cấu hình trên máy (no server configured for language python); dùng Rust LSP (hooks/rust/tdq-dispatch), Graphify và ripgrep"`, trạng thái module lúc khởi tạo gồm `javascript:. -> HET_HAN`, `python:. -> CHUA_KIEM`, `rust:hooks/rust/tdq-dispatch -> HET_HAN`.

**Lệch spec chờ duyệt:** không có

**Git:** Các commit mở đường và gộp worktree trên nhánh `feature/tich-hop-paperclip-gio-12`: `58cc319a` (`T1.4`), `a40380b8` (`T1.1`), `01080d68` (`T1.2`), `b889f026` (`T1.3`), `f430f6ac` (`T2.1`), `1261ebe1` (`T2.2`), `3739e084` (nhật ký trước gộp `T3.1`), `df5deee2`/`603be0ad` (`T3.1`). Toàn bộ bản vá vòng QC (`QC1.1`–`QC1.4`), bản biên dịch `tdq-dispatch.exe` sau vá và tài liệu QC/báo cáo/Archify hiện nằm trên working tree chờ xác nhận commit của người dùng (chưa push).

## Thời gian

```text
Request `2026-11-28-0256-tich-hop-paperclip-gio-12` · lane full · opened at 2026-11-28T02:58:47+07:00

| Phase | Wall clock | Times entered |
|---|---|---|
| idle | 0s | 1 |
| analyze | 12 min | 1 |
| spec | 3 min | 1 |
| plan | 11 min | 1 |
| mode | 2 min | 1 |
| implement | 33 min | 1 |
| qc | 29 min | 1 |
| report | 1s | 1 |
| Total | 1h 29min |  |

Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
Host metrics unavailable (5 hidden: api_request_seconds, tool_call_seconds, background_job_seconds, observed_union_seconds, unattributed_seconds): no_usable_source, no_usable_observations, wall_minus_observed_union;no_usable_observations

## Agent Role Telemetry

| Role | Runs | First pass | Rate | Retries | Avg elapsed | Models |
|---|---|---|---|---|---|---|
| self | 7 | 7 | 100% | 0 | — | — |
| tdq-qc-tester | 6 | 6 | 100% | 0 | — | — |
| tdq-implementer | 2 | 2 | 100% | 0 | — | — |
```

## Thân PR (soạn sẵn)

**Tóm tắt:** Tích hợp trọn vẹn Giỏ 1 và Giỏ 2 tương thích Paperclip vào TDQ Workflow (Python + Rust `tdq-dispatch` + bản đóng gói AGY Windows): mở rộng 8 gói Domain Pack mặc định có kiểm kiểu và `priority`, bổ sung `append_*` + 6 preset chỉ đọc cho `mcp_policy`, nâng cấp che secret chống ReDoS kèm 4 mẫu Prompt Injection trên stdout CCR (giữ nguyên `.raw` SHA-256) và tự ghi Blackboard `needs_verify` ở `SubagentStop`.

**Trước/Sau:** [docs/tdq/spec/2026-11-28-0256-tich-hop-paperclip-gio-12-preview.html](../spec/2026-11-28-0256-tich-hop-paperclip-gio-12-preview.html) và báo cáo trực quan [docs/tdq/reports/2026-11-28-0256-tich-hop-paperclip-gio-12.html](2026-11-28-0256-tich-hop-paperclip-gio-12.html).

**Đã kiểm:**
- `py -3 -X utf8 tools/build_agy_plugin.py` → `OK` (`ast_checked_py=93`, `mjs_checked=3`, `md_checked_budget=22`, `ref_md_checked_budget=68`)
- `py -3 -X utf8 scripts/tdq_meta_gate.py` → `Auto Meta-Gate: PASS (3/3 checks, 0.29s)`
- `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked` → `46 passed, 0 failed`
- `py -3 -X utf8 -m pytest tests/test_rust_dispatch_parity.py tests/test_setup_bundle_e2e.py tests/test_build_portable.py -q` → `103 passed, 4 subtests passed`
- `py -3 -X utf8 scripts/tdq_test.py smoke-e2e --changed` → `419 passed, 239 subtests passed, 0 failed`
- `py -3 -X utf8 scripts/tdq_test.py tron-bo --workers auto --fresh --reuse off` → `5037 passed, 38 skipped, 3134 subtests passed, 0 failed`

**Rủi ro hồi quy:**
- Định tuyến 10 câu gốc của 4 gói nền và fallback hòa điểm `"investigate bug" -> code-build` được giữ bởi `tests/test_tdq_domains.py` (18/18 OK).
- Quyền fast-path của các máy chủ nền (`tdq-lsp`, `chrome-devtools`) và hợp đồng chặn ghi/phá hủy trên preset ngoài được giữ đồng bộ giữa Python và Rust bởi `tests/test_mcp_policy.py` (17/17 OK), Rust unit tests (46 passed) và `tests/test_rust_dispatch_parity.py` (59 passed, `len(AGY_CODES) == 23`).
- Tính toàn vẹn SHA-256 của tệp `.raw` (gồm dữ liệu nhị phân `\x00` và UTF-8 lỗi) cùng hợp đồng cũ của `tdq_codex.mask_secrets` được giữ bởi `tests/test_tdq_ccr.py`, `tests/test_setup_status.py` và `tests/test_codex_run.py` (125 passed).
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-28-0256-tich-hop-paperclip-gio-12.manifest.json -->
<!-- manifest_digest: 299eaf55e21c3be6cc9a374c0ef4cd9dd895b7463f64af091dc4ae16936e41e5 -->
<!-- tdq-archify-binding:end -->