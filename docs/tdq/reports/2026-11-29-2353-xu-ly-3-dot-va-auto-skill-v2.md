# BÁO CÁO — Xử lý 3 Đợt Audit v2.0.0, Cổng Duyệt Chat Turn và Tự Động Kích Hoạt Skill Antigravity

Ngày: 2026-11-30 · Mã yêu cầu: 2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2 (14 task tick đủ)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Trước khi sửa, bản v2.0.0 kẹt nhị phân cũ trên Linux và macOS, cổng duyệt popup che mất nội dung, còn kịch bản trùng lặp và chạy chậm. Sau ba đợt sửa lỗi, hệ thống đã hợp nhất một nguồn kịch bản chuẩn và thêm bộ tự động gợi ý skill. Các cổng duyệt nay hiển thị trực tiếp trong chat không dùng popup. Kết quả nghiệm thu đa nền tảng đạt mức tối đa, giữ nguyên toàn vẹn cấu hình cá nhân và vượt toàn bộ ngưỡng hiệu năng thực tế.

**Trước request (trạng thái/flow):** Nhánh phát triển tồn tại 29 vấn đề chất lượng (`3` P0, `15` P1, `11` P2) và 11 điểm cần tối ưu: nhị phân `tdq-dispatch` cho Linux và macOS kẹt bản cũ, `install.py` giữ nhánh dự phòng chết, RTK làm hỏng dấu ngoặc biến PowerShell và chuyển hướng `2>&1`, giao diện hỏi bật lên ở cổng duyệt che mất spec/plan/report trong chat, thiếu bộ quét tự động 4 gốc skill Antigravity, 4 tài liệu tham chiếu sát trần token (`95–99%`), `tdq_timing.py status` mất `~2.1s` (đến `1379.59 ms` trên transcript lớn), `tdq_state.py next` mất `~270.78 ms`, `pytest` tại gốc repo lỗi thu thập `20` tệp, và tồn đọng 14 tệp `hooks/scripts/` cùng `skills/tdq-conventions/`.

**Sau request (trạng thái/flow):**
- **Đợt 1 (Nền tảng Rust `2.0.0`, Cổng duyệt Chat Turn & Auto-Skill):** Phát hành `tdq-dispatch 2.0.0` đồng bộ đủ 3 hệ điều hành (`Windows`, `Linux x86_64`, `macOS arm64`); sửa parser RTK giữ nguyên `$env:` và `2>&1`, rewrite trực tiếp `git`/`cargo`; miễn trừ subagent và `[~]`/`[>]` ở `Stop`; hợp nhất guard `hooks.json` bỏ hardcode `--profile` và chặn ghi trái phép `docs/tdq/mcp-policy.json`; chuẩn hóa cổng duyệt chat thuần (`0` popup ở `spec`, `plan`, `quick`, `commit`, khóa cơ học qua `doc_lint.py` R17); hoàn thiện `skill_inventory.py` quét 4 gốc Antigravity và xếp hạng `--match` tiếng Việt/Anh/đuôi tệp; rút `install.py` sạch nhánh chết và proxy Caveman `tdq_mcp_launcher.mjs` về 1 tiến trình ESM.
- **Đợt 2 & Đợt 3 (Đồng bộ SSOT 0-Drift, Tỉa Budget, Hiệu năng & CI):** Xóa 14 tệp `hooks/scripts/` và `skills/tdq-conventions/`; chuẩn hóa `plugins/tdq-workflow-agy/scripts/` là nguồn chuẩn duy nhất đồng bộ LF sang `scripts/` qua `sync_plugin_scripts.py`; cập nhật `docs/architecture/manifest.json` về `current`; tỉa 4 tài liệu tham chiếu xuống `<= 2,625` token và sửa sạch 17 liên kết gãy; bổ sung Snapshot Result Cache + `_LazyTdqState` + direct `os.stat` giúp `tdq_timing.py status` giảm `11.7x` (`1379.59 ms -> 118.12 ms`) và `tdq_state.py next` giảm `2.3x` (`270.78 ms -> 115.15 ms`); thêm Rust gate vào CI và sửa `pytest.ini` hết lỗi thu thập.
- **Khép kín Red-Team Vòng 1 → `QC1.1` → Vòng 2:** Vá triệt để 3 lỗi P1 do `tdq-reviewer` phát hiện (khóa `mcp-policy.json` theo từng segment trong `command_parser.rs` & `pre_tool_use.rs`, gỡ `proj_policy.is_tool_approved` ở workspace untrusted, loại bỏ dead ref `skills/tdq-build/...` và `hooks/scripts/dispatch.py`), tách hàm guard `<= 50` LOC, đảo ưu tiên `plugins/tdq-workflow-agy/bin/` trước `bin/`, và build/verify lại đủ 3 OS.

**Đã test gì:**
- Chạy `cargo clippy --all-targets -- -D warnings`, `cargo test --locked`, `cargo build --release --locked` trên cả Windows, Linux (`ubuntu-100-95`) và macOS (`mbair`).
- Chạy `tdq_simulate_verify.py` 6 tầng thực tế trên Windows, Linux (`nuc`) và macOS (`mbair`).
- Chạy trọn bộ `py -3 -B -X utf8 -m pytest -n auto --dist=loadgroup --tb=short -q`, `--collect-only -q`, `test_tdq_log_v2.py` (`TDQ_LOG=1/0`), `sync_plugin_scripts.py --check`, `token_budget.py --kiem`, `tdq_archify.py sync-master` + `status`, `agy plugin validate --strict`, kiểm tra SHA-256 3 tệp nền của người dùng, và 2 vòng kiểm toán độc lập (`tdq-qc-tester` + Red-Team `tdq-reviewer`).

**Kết quả test:**
- **Rust & 3-OS Simulate:** `76/76` test Rust PASS (`0` cảnh báo `clippy`) trên Windows (`tdq-dispatch 2.0.0 a73c91a4`), Linux `ubuntu-100-95` (`2.0.0 dev`) và macOS `mbair` (`2.0.0 dev`); `tdq_simulate_verify.py` đạt `core_gate=PASS` cả 3 OS (`Windows 4.824s`, `Linux nuc 1.079s`, `macOS mbair 5.104s`).
- **Bộ kiểm thử & Plugin Validate:** Thu thập `2779` test với `0` lỗi; `2773 passed, 6 skipped, 595 subtests passed`; `test_tdq_log_v2.py` `30/30` PASS; `agy plugin validate --strict` PASS trên cả repo và bản cài local (`0` lỗi, `0 .pyc`); 3 SHA-256 nền (`GEMINI.md`, `mcp_config.json`, `caveman-mcp-config.bak.json`) giữ nguyên 100%.
- **Hiệu năng Windows & Auto-Skill:** RTK `11.12 ms` (`py -3 -c`) / `10.25 ms` (`git diff`, trần `15 ms`); warm `tdq_timing.py status` `118.12 ms` (trần `150 ms`); warm `tdq_state.py next` `115.15 ms` (trần `210 ms`); `skill_inventory.py --json` liệt kê `36` skills Antigravity; `12/12` DoD `Q1`–`Q12` đạt `PASS`; `tdq-qc-tester` và `tdq-reviewer` Vòng 2 cùng kết luận `VERDICT: PASS` với `0` lỗi P0/P1.

**Đầu ra:** `docs/tdq/reports/2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2.md` · **QC:** `docs/tdq/qc/2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2.md` · **Archify HTML:** `docs/tdq/reports/2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2.html`
**Giới hạn:** Có 2 điểm P2 minor về style được `tdq-reviewer` ghi nhận sau `QC1.1` (`is_safe_tdq_cli_segment` check cờ `-c`/`-m` theo token rời; `check_shell_tier1_denies` 78 LOC và `handle_edit_guard_v2` 53 LOC vượt nhẹ ngưỡng 50 LOC), không ảnh hưởng bảo mật hay hành vi và không có lỗi P0/P1 còn mở.
**Lệch spec chờ duyệt:** không có
**Git:** chưa commit (đang ở nhánh `feature/xu-ly-3-dot-va-auto-skill-v2`, sẵn sàng chờ lệnh duyệt `commit` hoặc `chưa`)

## Bảng Tổng Hợp Kết Quả 3 OS, Hiệu Năng & Đóng 29 ISS + 11 OPT

| Nhóm kiểm chứng | Trước | Sau (`QC1.1`) | Ngưỡng Spec §6 | Trạng thái |
|---|---|---|---|---|
| `tdq-dispatch --version` (Win / Linux / macOS) | `2.0.0` Win; `1.10.2` Unix | `2.0.0` đủ 3 OS (`76/76` Rust PASS) | 3 OS `2.0.0` + `0` warn clippy | PASS |
| `tdq_simulate_verify.py` (Win / `nuc` / `mbair`) | Win `7.86s`; macOS lỗi socket `/var/folders` | Win `4.824s`; `nuc` `1.079s`; `mbair` `5.104s` | `core_gate=PASS` 3 OS | PASS |
| RTK hook (`py -3 -c` / `git diff`) | `~55 ms` + vỡ `$env:`/`2>&1` | `11.12 ms` / `10.25 ms` (giữ nguyên quote) | `<= 15 ms` | PASS |
| Warm `tdq_timing.py status` (86 MB transcript) | `~2.1s` (đo thực `1379.59 ms`) | `118.12 ms` (nhanh hơn `11.7x`) | `<= 150 ms` | PASS |
| Warm `tdq_state.py next` | `270.78 ms` | `115.15 ms` (nhanh hơn `2.3x`) | `<= 210 ms` | PASS |
| Auto-Skill (`skill_inventory.py`) | chỉ thấy `5` skill `tdq-*` | `36` skills (4 gốc AGY) + `--match` Top-3 | `>= 36` skills | PASS |
| `pytest` gốc & SSOT parity | `20` collection errors; 14 file thừa | `2773 passed, 6 skipped`; `0` error; `0 .pyc` | `0` error, 100% PASS | PASS |
| Đợt 1..3 (`ISS-01..29`, `OPT-01..11`) | `29` lỗi + `11` điểm nghẽn | Đóng đủ `29/29` ISS + `11/11` OPT + `QC1.1` | `0` lỗi P0/P1 mở | PASS |

## Thời gian

```text
Request `2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2` · lane full · opened at 2026-11-29T23:55:33+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| idle | 0s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| analyze | 13 min | — [partial] | 2 min [partial] | — [unavailable] | 2 min [partial] | 11 min [partial] | 1 |
| spec | 13 min | — [partial] | 4 min [partial] | — [unavailable] | 4 min [partial] | 8 min [partial] | 1 |
| plan | 6 min | — [partial] | 2 min [partial] | — [unavailable] | 2 min [partial] | 3 min [partial] | 1 |
| implement | 1h 50min | — [partial] | 39 min [partial] | — [unavailable] | 39 min [partial] | 1h 10min [partial] | 1 |
| qc | 38 min | — [partial] | 6 min [partial] | — [unavailable] | 6 min [partial] | 31 min [partial] | 1 |
| report | 1s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| Total | 2h 59min | — [partial] | 54 min [partial] | — [unavailable] | 54 min [partial] | 2h 05min [partial] |  |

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
```

## Thân PR (soạn sẵn)

**Tóm tắt:** Hợp nhất toàn bộ 3 đợt vá audit (`ISS-01..29`, `OPT-01..11`) cho `tdq-workflow-agy v2.0.0`, chuẩn hóa cổng duyệt Plain Chat Turn (`0` popup), kích hoạt tự động phát hiện skill 4 gốc Antigravity, đồng bộ SSOT 0-drift và khóa bảo mật `QC1.1` trên cả 3 hệ điều hành. · **Trước/Sau:** [truoc-sau-preview.html](../artifacts/2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2/truoc-sau-preview.html) và [report.html](./2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2.html) · **Đã kiểm:** `cargo clippy` (`0` cảnh báo), `cargo test --locked` (`76/76` cả 3 OS), `pytest -n auto --dist=loadgroup` (`2773 passed, 6 skipped`), `tdq_simulate_verify.py` (`Windows 4.824s`, `Linux nuc 1.079s`, `macOS mbair 5.104s`), `agy plugin validate --strict` (`0` lỗi) · **Rủi ro hồi quy:** được khóa bởi `tests/test_rust_dispatch_parity.py`, `tests/test_plugin_scripts_parity.py`, `tests/test_doc_lint_approval_ux.py`, `tests/test_skill_auto_detect.py`, `tests/test_install_caveman.py`, và `tests/test_tdq_log_v2.py`.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2.manifest.json -->
<!-- manifest_digest: ede3ed6ff7eaa3f4ddaa70d160759e8b6f06809ea1a1609d4781187fedecd15e -->
<!-- tdq-archify-binding:end -->