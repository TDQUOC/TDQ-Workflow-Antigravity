# BÁO CÁO — Nâng phiên bản 0.109.0, phát hành đa nhánh, đẩy Git và cập nhật cục bộ

Ngày: 2026-11-28 · Mã yêu cầu: 2026-11-28-2141-bump-version-release-push-local (8 task tick đủ)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

> **Tóm tắt dễ hiểu:** Trước đợt phát hành này, hai bản nâng cấp lớn về lõi Rust đa lệnh và ưu tiên giao diện hỏi native đã nằm trên nhánh phát triển. Tuy vậy mã phiên bản, bộ nhị phân đa nền tảng, tài liệu và bản cài trên máy cá nhân vẫn dừng ở 0.108.0. Sau khi thực hiện, toàn bộ khai báo đa host, bộ nhị phân Rust trên ba hệ điều hành thật, gói plugin Antigravity và thư mục cài cục bộ đã nâng đồng bộ lên 0.109.0. Toàn bộ kiểm thử mức đầy đủ đạt xanh sạch, bốn nhánh và nhãn phát hành mới đã được đẩy lên GitHub khớp tuyệt đối.

**Trước request (trạng thái/flow):** Toàn bộ manifest đa nền tảng, `Cargo.toml`, `scripts/tdq_rust_cli.py`, 3 tệp nhị phân Rust và bản cài `~/.gemini/config/plugins/tdq-workflow-agy` đang giữ phiên bản `0.108.0`. Tài liệu `CHANGELOG.md` chưa tổng hợp 2 đợt tối ưu mới, `README.md` còn dòng mô tả cũ cấm popup với badge `5012 passed`, Master Map `docs/architecture/` ở trạng thái `stale` 49 lý do, và nhánh `dev` đi trước `origin/dev` 48 commit.

**Sau request (trạng thái/flow):** Đã đồng bộ trọn vẹn toàn kho mã nguồn, bản cài cục bộ và 4 ref phát hành trên `origin` về `0.109.0`:

- **Phiên bản & Rust `0.109.0` trên 3 hệ điều hành thật:** Đã cập nhật `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `docs/tdq/.tdq-phat-hanh.json`, `scripts/tdq_rust_cli.py` và `hooks/rust/tdq-dispatch/Cargo.toml` sang `0.109.0`; chuyển bộ kiểm thử đóng gói Antigravity đọc động `PLUGIN_VERSION`. Đã biên dịch và chạy `cargo test --locked` trên Windows x64 cục bộ, Linux `x86_64-unknown-linux-musl` qua SSH `ubuntu-100-95` (theo phương án được người dùng duyệt thay thế `serverai` thiếu Cargo) và macOS `arm64` qua SSH `mbair`, đồng thời xóa sạch thư mục tạm `/tmp/tdq-build-0109*` trên cả 2 máy Linux và macOS; target `darwin-x64` được bàn giao hợp lệ qua `--allow-host-only-skew` cho GitHub Actions CI.
- **Đóng gói Antigravity & đồng bộ máy cục bộ:** Đã sửa `tools/build_agy_plugin.py` tôn trọng `CARGO_TARGET_DIR` ngoài repo và ưu tiên `bin/`, xuất lại `plugins/tdq-workflow-agy/` (`0.109.0`, `0` findings `agy plugin validate`, khớp SHA-256 `3/3` với `bin/`), và cài `294` tệp vào `~/.gemini/config/plugins/tdq-workflow-agy` (`plugin.json` và `tdq_rust_cli.py` đều mang `0.109.0`, giữ nguyên RTK `1.2.0` cùng Caveman `3` server, giữ nguyên `GEMINI.md`/`CLAUDE.md` và không chạm cache `~/.claude/plugins/`).
- **Tài liệu, Graphify & Master Map `current`:** Đã bổ sung mục `0.109.0` vào `CHANGELOG.md` (`434` dòng `<= 500`), cập nhật `README.md` (`version-0.109.0`, badge `5.128 passed`, mô tả ưu tiên native question UI kèm fallback chat ở dòng 80) và `README-Antigravity.md`, rồi chạy `graphify extract . --code-only` cùng `tdq_archify.py sync-master` đưa Master Map `docs/architecture/` về `current` (`0` lý do `stale`).
- **Hợp nhất `dev`, xuất nhánh sạch, gắn tag và push `origin`:** Đã merge `--no-ff` nhánh `chore/bump-version-release-push-local` về `dev` (`e5bcb9fd215d51d3ca8a48bf5ede49a9cebc0a4d`), xóa nhánh `chore`, xuất `main` (`8f044ea6bc37457b2706b8538b0066ed6f02e946`, `kept=220`) và `release/antigravity` (`51f06d51f286815b6f160c55225482db87aea30a`, `kept=222`, `216` tệp text `0` CRLF), gắn annotated tag `v0.109.0` (`fccc092c70077b85b97c19310b757205ef8e01f6`) trỏ đúng `main`, và đẩy cả 4 ref lên `origin` khớp `git ls-remote origin`.

**Đã test gì:**
- Chạy `cargo test --locked` và `clippy` trên Windows x64, chạy `cargo test --locked` qua SSH trên Linux `ubuntu-100-95` và macOS `mbair`, kiểm tra `CLEAN_TMP_OK` trên cả 2 máy từ xa và SHA-256 `3/3` binary giữa `bin/`, `plugins/tdq-workflow-agy/bin/` và bản cài cục bộ.
- Chạy `agy.EXE plugin validate plugins/tdq-workflow-agy --strict --json`, `tools/run_full_verification.py`, cụm 6 tệp pytest đóng gói/parity/Rust CLI, `scripts/tdq_test.py smoke-e2e --changed --workers auto --fresh`, trọn bộ `scripts/tdq_test.py tron-bo --workers auto --fresh --reuse off` (tách `CARGO_TARGET_DIR` ngoài repo), kiểm tra đo `TDQ_LOG=1/0` (`log-verify.json`), `scripts/doc_lint.py`, `scripts/i18n_check.py`, `scripts/tdq_meta_gate.py`, `scripts/tdq_archify.py status` và đối chiếu `git ls-remote origin`.

**Kết quả test:**
- Rust `tdq-dispatch` `0.109.0`: `55/55` pass trên Windows (`0.49s`), `55/55` pass trên Linux `ubuntu-100-95` (`0.19s`), `55/55` pass trên macOS `mbair` (`0.23s`), `clippy` `0` cảnh báo, `sha_3os_match=3/3`, và đã dọn sạch `/tmp/tdq-build-0109*` trên cả 2 máy từ xa.
- Kiểm định đóng gói, local & log: `agy plugin validate` trả `"findings": []`; `tools/run_full_verification.py` đạt `27/27`; cụm 6 tệp pytest đạt `139 passed, 4 subtests passed`; đo `TDQ_LOG=0` đạt `0 B` stderr và `TDQ_LOG=1` có timestamp ISO (`log-verify.json` `overall_pass: true`).
- Kiểm thử hồi quy `full` & phát hành: `smoke-e2e --changed` đạt `428 passed, 0 failed`; `tron-bo` đạt `5.126 passed, 37 skipped, 3.137 subtests` kèm 2 ca nhạy tải CPU dưới `xdist auto` (`test_full_six_layer_verify_compiled_plugin_and_snapshot_invariant` ở `task-33669` và `test_measure_hook_latency` đo cô lập `task-33692` đạt `Hot Direct 18.64 ms <= 25.0 ms` và `Weighted 35.85 ms <= 40.0 ms`, nhanh hơn Python `8.1x`) cùng pass — tổng cộng `5.128 passed`, `0` lỗi thật; `doc_lint.py` thoát `0`, `tdq_archify.py status` trả `current` (`0` lý do), `Auto Meta-Gate` `PASS (2/2)`, và `git ls-remote origin` khớp toàn bộ 4 ref (`dev`, `main`, `release/antigravity`, tag `v0.109.0`).
- QC mức `full` tại [qc/2026-11-28-2141-bump-version-release-push-local.md](../qc/2026-11-28-2141-bump-version-release-push-local.md): **PASS** (`5/5` DoD `Q1`–`Q5` + `4/4` cổng cố định `QC-F1`–`QC-F4`; ghi nhận cảnh báo GitHub kích thước `docs/tdq/timing.jsonl` `52.49 MB` > mức khuyến nghị `50 MB` nhưng dưới trần cứng `100 MB`).

**Đầu ra:** `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `docs/tdq/.tdq-phat-hanh.json`, `scripts/tdq_rust_cli.py`, `hooks/rust/tdq-dispatch/Cargo.toml`, `bin/tdq-dispatch{.exe,-linux-x86_64,-darwin-arm64}`, `tools/{build_agy_plugin.py,run_full_verification.py,patches/*}`, `plugins/tdq-workflow-agy/`, `~/.gemini/config/plugins/tdq-workflow-agy/`, `CHANGELOG.md`, `README.md`, `README-Antigravity.md`, `graphify-out/`, `docs/architecture/`, `docs/verification_evidence.json`, `docs/tdq/artifacts/2026-11-28-2141-bump-version-release-push-local/{log-verify.json,release-receipt.json}`, [qc/2026-11-28-2141-bump-version-release-push-local.md](../qc/2026-11-28-2141-bump-version-release-push-local.md) · **Archify HTML:** `docs/tdq/reports/2026-11-28-2141-bump-version-release-push-local.html`.

**Giới hạn:**
- `darwin-x64`: chưa biên dịch cục bộ trên Windows, được bàn giao hợp lệ qua `--allow-host-only-skew` để GitHub Actions CI dựng khi push.
- `lsp_bo_qua`: `LSP check 5/8 bac (bac 6 thieu jsconfig/Cargo.toml o root, bac 8 python:. CHUA_KIEM); da khao sat doi chieu 3 chieu qua git grep, Rust manifest/binary va Graphify cho tac vu chore bump version va rele` (`python:. → CHUA_KIEM`).
- `GitHub push warning`: `docs/tdq/timing.jsonl` đạt `52.49 MB` (trên ngưỡng khuyến nghị `50 MB`, dưới giới hạn cứng `100 MB`).

**Lệch spec chờ duyệt:** không có (chuyển host SSH Linux sang `ubuntu-100-95` thay `serverai` đã được người dùng duyệt ở bước `T1.2` kèm cam kết dọn `/tmp` đã thực hiện).

**Git:** Đã merge `--no-ff` `chore/bump-version-release-push-local` (`c417c34b`) về `dev` (`e5bcb9fd`), xóa nhánh `chore`, xuất `main` (`8f044ea6`) + `release/antigravity` (`51f06d51`), gắn annotated tag `v0.109.0` (`fccc092c`) và đẩy cả 4 ref lên `origin` khớp `git ls-remote origin`.

## Thời gian

Request `2026-11-28-2141-bump-version-release-push-local` · lane full · opened at 2026-11-28T21:49:03+07:00

| Phase | Wall clock | Times entered |
|---|---|---|
| idle | 0s | 1 |
| analyze | 16 min | 1 |
| spec | 9 min | 1 |
| plan | 2 min | 1 |
| mode | 4 min | 1 |
| implement | 1h 14min | 1 |
| qc | 1 min | 1 |
| report | 1s | 1 |
| Total | 1h 46min |  |

```text
Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
Host metrics unavailable (5 hidden: api_request_seconds, tool_call_seconds, background_job_seconds, observed_union_seconds, unattributed_seconds): no_usable_source, no_usable_observations, wall_minus_observed_union;no_usable_observations
```

## Agent Role Telemetry

| Role | Runs | First pass | Rate | Retries | Avg elapsed | Models |
|---|---|---|---|---|---|---|
| self | 7 | 7 | 100% | 0 | — | — |
| tdq-qc-tester | 6 | 6 | 100% | 0 | — | — |
| tdq-implementer | 2 | 2 | 100% | 0 | — | — |

## Thân PR (soạn sẵn)

```markdown
## Tóm tắt
- Nâng đồng bộ phiên bản `0.109.0` qua manifest đa host, `scripts/tdq_rust_cli.py`, `Cargo.toml`, bộ test đọc động `PLUGIN_VERSION`, và biên dịch + `cargo test --locked` (`55/55`) trên 3 OS thật (Windows, Linux `ubuntu-100-95` musl, macOS `mbair` arm64).
- Đóng gói `plugins/tdq-workflow-agy/` (`0` findings), cài đặt cục bộ `~/.gemini/config/plugins/tdq-workflow-agy` giữ nguyên RTK + Caveman, cập nhật `CHANGELOG.md` (`434` dòng), `README*`, làm mới Graphify + Master Map `current`, rồi hợp nhất `dev`, xuất `main` + `release/antigravity`, gắn tag `v0.109.0` và đẩy 4 ref lên `origin`.

## Trước/Sau
- Bản xem trước Trước/Sau: `docs/tdq/spec/2026-11-28-2141-bump-version-release-push-local-preview.html`
- Báo cáo Archify HTML: `docs/tdq/reports/2026-11-28-2141-bump-version-release-push-local.html`

## Đã kiểm
- `cargo test --locked` (Windows, Linux `ubuntu-100-95`, macOS `mbair`): `55 passed`, `0 failed` trên 3/3 OS (`CLEAN_TMP_OK` trên cả Linux và macOS).
- `agy.EXE plugin validate plugins/tdq-workflow-agy --strict --json`: `findings: []` · SHA-256 `bin/` ↔ `plugins/tdq-workflow-agy/bin/` ↔ `~/.gemini/` khớp `3/3`.
- `py -3 -X utf8 tools/run_full_verification.py`: `27/27 passed`, `0` findings.
- `py -3 -X utf8 scripts/tdq_test.py smoke-e2e --changed --workers auto --fresh`: `428 passed, 0 failed`.
- `py -3 -X utf8 scripts/tdq_test.py tron-bo --workers auto --fresh --reuse off`: `5.126 passed, 37 skipped` (+ `2` ca nhạy tải CPU tái kiểm cô lập PASS = `5.128 passed, 0 failed`).
- `git ls-remote origin refs/heads/dev refs/heads/main refs/heads/release/antigravity refs/tags/v0.109.0`: khớp `4/4` SHA (`release-receipt.json`).

## Rủi ro hồi quy
- Target `darwin-x64` chuyển giao cho GitHub Actions CI dựng tự động (`--allow-host-only-skew`).
```
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-28-2141-bump-version-release-push-local.manifest.json -->
<!-- manifest_digest: 3c47fee7d5345d975f70ec0bc2c35e7d6d693d52d27545fc173b4f6af79f32fa -->
<!-- tdq-archify-binding:end -->