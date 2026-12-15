# BÁO CÁO — Nâng cấp SDD 2.0 Quản trị Lệch Spec 2 Làn & Backup Hub Cô lập

Ngày: 2026-12-16 · Mã yêu cầu: 2026-12-15-2334-sdd2-2lane-lech-governance (16 mục Plan + QC Vòng 1–3 & 7/7 DoD tick đủ: T1.1..T4.2, QC1.1..QC3.2, Q1..Q7) · Domain: code-build · Persona: Principal SDD Governance & Systems Security Architect · Confidence: High
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Đợt nâng cấp tách rạch ròi tệp phát sinh sạch lúc kiểm định khỏi lỗi lệch thiết kế thật để không còn cảnh báo giả hàng loạt. Tệp lõi quan trọng được sao lưu cô lập và hoàn tác tức thì đúng một tệp nếu bạn từ chối. Bộ kiểm tra kế hoạch bắt lỗi lệnh gãy từ sớm, khóa chặt bằng chứng dự phòng và đồng bộ trọn bộ bản chạy đa nền tảng.

**Trước request (trạng thái/flow):** Tệp nhật ký kiểm thử sạch và tệp phụ phát sinh bị gom chung vào một rổ lệch thiết kế, khiến cuối mỗi đợt người dùng phải duyệt hàng loạt mục nhiễu hành chính.

**Sau request (trạng thái/flow):** Hệ thống tách bạch vùng sạch khỏi tệp lõi, thêm cơ chế sao lưu cô lập theo từng tệp và tiền kiểm lệnh trước lúc khóa kế hoạch:
- **Phân loại hai làn và kênh cảnh báo riêng:** Đường dẫn đi qua bộ phân loại bốn tầng với bảy lớp chống giả mạo và tách tệp sạch sang kênh cảnh báo không chặn, chỉ buộc dừng khi thật sự có lệch chờ duyệt.
- **Sao lưu cô lập và hoàn tác một tệp:** Khi cần chạm tệp lõi lúc kiểm định, hệ thống sao lưu riêng vào nhánh tách biệt và cho phép hoàn tác nguyên trạng đúng một tệp mà không làm mất việc đang sửa dở.
- **Tiền kiểm kế hoạch và niêm phong lệnh dự phòng:** Mọi lệnh kiểm chứng gãy cú pháp bị bắt ngay trước lúc khóa kế hoạch, còn bước dự phòng chỉ được chạy đúng lệnh đã niêm phong từ đầu.
- **Nhắc tiến độ trực tiếp và đóng gói đa máy:** Mỗi lần đánh dấu xong đầu việc, hệ thống báo ngay tỷ lệ hoàn thành kèm phần mới mở, đồng thời bốn bản chạy đều vượt qua kiểm thử thực tế trên macOS, Linux và Windows.

```mermaid
flowchart LR
    EditReq["Yêu cầu sửa tệp ở pha QC"] --> Classify["Bộ phân loại 4 tầng & 7 lớp bảo vệ"]
    Classify -->|"Log hoặc test sạch"| WarnLog["Ghi kênh scope-warnings không chặn"]
    Classify -->|"Chạm tệp Hub trọng yếu"| BackupHub["Sao lưu cô lập & mở khóa theo ID"]
    BackupHub -->|"User từ chối (lech bac)"| Rollback["Hoàn tác 1 tệp + xóa receipt + lùi implement"]
    BackupHub -->|"User duyệt (lech duyet)"| VerifyGate["verify --waiver khớp sha256 dự phòng"]
    VerifyGate --> CloseGate["Cổng idle & report kiểm 0 lệch chờ"]
```

**Đã test gì / Phương pháp kiểm chứng:** Kiểm định độc lập 3 vòng mức Ultra (`tdq-reviewer` + `tdq-qc-tester`), bổ sung đợt vá Vòng 3 (`QC3.1` + `QC3.2`) và hai lượt kiểm chứng song song chỉ-đọc cuối cùng (`48f88c10` + `30424525`), chạy `cli verify --all --serial --json` (`14/14` mục `M1..M7, Q1..Q7` tại `a78e5944`), `cargo test --locked` (`267` Rust tests), `tdq_test.py tron-bo` (`3,377` test cases), `tdq_test.py smoke-e2e --changed` (`186` tests), `tdq_simulate_verify.py --json`, `tools/build_agy_plugin.py --verify` (`4/4` nhị phân), smoke thực địa trên macOS, Tailscale Linux (`100.67.252.79`) và Tailscale Windows (`100.70.184.78`), `sync_plugin_scripts.py --check`, `scripts/tdq_archify.py status`, `cli plan --check-all`, `TDQ_LOG=0` và quét `0 .pyc`.
**Kết quả test / Kết quả kiểm chứng:** Đạt `PASS toàn bộ` (2 verifier cuối `tdq-qc-tester` + `tdq-reviewer` đều `PASS`, `0` blocking defects):
- `cli verify --all --serial --json` tại `HEAD=a78e59448d2ccc8f8abc97fa91abd883d120c161`: đạt `14/14 PASS` (`M1..M7, Q1..Q7` đều `exit=0`, `global_diff_sha256=ddc75cd22e987f88bd46cb978a91a083d838a2eb227e67ab99bd354cc8543890`).
- **Rust & Pytest:** `cargo test --locked` đạt `261` unit + `6` binary = `267 passed; 0 failed` (`5.78s` trong `M1`/`M6`, `6.66s` kiểm chứng lại); `tdq_test.py tron-bo` qua `M1/M4/M6` đạt `3,347 passed, 30 skipped, 674 subtests passed in 131.81s`; `smoke-e2e --changed` đạt `186 passed, 34 subtests passed in 15.80s`; `tdq_simulate_verify.py --json` đạt `core_gate=PASS` (`elapsed_sec=7.408`).
- **Đa hệ điều hành & đóng gói `4/4` nhị phân (`tdq-dispatch 2.8.1 (a78e5944)`):** `build_agy_plugin.py --verify` đạt `targets_verified=4`, `shasum -a 256 -c SHA256SUMS` `OK` ở cả `bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `plugins/tdq-workflow-agy/bin/`; smoke thực địa macOS (`MAC_QC32_SMOKE_OK`), Linux (`100.67.252.79`, `LINUX_QC32_SMOKE_OK`) và Windows (`100.70.184.78`, `WIN_QC32_SMOKE_OK`, giữ quyền `100755`).
- **Parity, Archify & vệ sinh kho:** `sync_plugin_scripts --check` `0 drift`; `tdq_archify.py status` `current` (`132/132`, `gaps=0`, `spine_errors=0`); `cli plan --check-all` `tasks=16 errors=0`; `token_budget --kiem` `findings=0`; `i18n_check skills/ agents/` `0` dòng Việt trong `24` file; `TDQ_LOG=0` `0 B` stderr; `pyc=0` toàn kho.

| Nhị phân | Target triple | `--version` | SHA-256 |
|---|---|---|---|
| `tdq-dispatch-darwin-arm64` | `aarch64-apple-darwin` | `tdq-dispatch 2.8.1 (a78e5944)` | `8c8fcd848f8f1b1a9d486fc75d399dd048a12e834a740d68617a06a6374bd1a7` |
| `tdq-dispatch-darwin-x64` | `x86_64-apple-darwin` | `tdq-dispatch 2.8.1 (a78e5944)` | `2ac525cbb1badc3438b57c936b43c3af5405326c18ececdaacbdcef11da6471b` |
| `tdq-dispatch-linux-x86_64` | `x86_64-unknown-linux-musl` | `tdq-dispatch 2.8.1 (a78e5944)` | `773a9838419d32eed8bf9c58289309d8fbe59ef3a780d5af0b1a5b4678738a9e` |
| `tdq-dispatch.exe` | `x86_64-pc-windows-msvc` | `tdq-dispatch 2.8.1 (a78e5944)` | `4681f27eeaedfbd97a0458a1d48f6f6c68a40504e64d2f11e4012d68e9af680d` |

**Đầu ra:** `hooks/rust/tdq-dispatch/src/storage.rs`, `hooks/rust/tdq-dispatch/src/cli/{plan_cmd.rs,verify_cmd.rs,state_cmd/{approve.rs,gates.rs,lifecycle.rs,schema.rs,tests.rs}}`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/{guards.rs,mod.rs,swarm_scope.rs,tests.rs,v2_policy.rs}`, `plugins/tdq-workflow-agy/{scripts/,bin/,skills/tdq-deep/references/build-quality.md}`, `scripts/{tdq_plan_scaffold.py,tdq_state_gates.py,tdq_state_io.py,tdq_state_lifecycle.py,tdq_state_render.py,tdq_verify.py,defaults/token-budget.json}`, `skills/tdq-deep/references/build-quality.md`, `bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `tests/{test_plan_tick.py,test_rust_dispatch_parity.py,test_sdd2_2lane_classification.py,test_sdd2_p0_guards.py,test_state_plan_v2_gate.py,test_tdq_log_rust_cli.py}`, `docs/{architecture/,tdq/models/registry/,tdq/token-budget.json,tdq/qc/2026-12-15-2334-sdd2-2lane-lech-governance.md}` · **Tạo tác:** `docs/tdq/artifacts/2026-12-15-2334-sdd2-2lane-lech-governance/` · **Archify HTML:** `docs/tdq/reports/2026-12-15-2334-sdd2-2lane-lech-governance.html`
**Giới hạn:**
- `CORE_HUB_FILES` giữ `41` đường dẫn = `40` tệp liệt kê rõ trong Spec §3c cộng thêm `"Cargo.toml"` tương thích ngược theo unit test hiện hữu ở `hooks/rust/tdq-dispatch/src/storage.rs`; các module ngoài phạm vi Spec thuộc R15 plan-lint/team (`scripts/tdq_team.py`, `scripts/doc_lint.py`, `hooks/rust/tdq-dispatch/src/cli/{team_cmd/mod.rs,doc_lint_cmd.rs}`) được giữ nguyên định dạng gạch đầu dòng `-`.
- Thư mục nháp chưa theo dõi git phát sinh từ đợt trước (`docs/tdq/artifacts/2026-12-14-1611-tdq-v280-upgrade-eval/eval/live_smoke_runs/`) đã được dọn sạch trước khi vào `qc`; khuyến nghị bổ sung mẫu `docs/tdq/artifacts/**/live_smoke_runs/` vào `.gitignore` để tránh lọt rác untracked ở các đợt sau.
- Trong `cli verify --all --serial` lần 1 dưới tải `pytest -n auto`, `tron-bo` gặp nhiễu thời gian ở `test_tdq_runtime_bench.py` và `test_compute_host_session_fingerprint_real_and_fast` (`66.7ms > 60ms`), đạt `11/14`; chạy lại trên máy nhàn rỗi đạt `14/14 PASS`. Ngoài ra, 5 tệp test chạy `cargo build` chung `target/debug/tdq-dispatch` không nên chạy song song với tiến trình biên dịch nền bên ngoài để tránh race `unlink`.
- Kiểm chứng cuối `tdq-qc-tester` ghi nhận `lech_item_id_eq` và `_cli_lech_decide` đã được kiểm chứng bằng đọc mã và regression tổng, chưa tách unit test âm tính riêng cho `lech duyet`/`bac` với `bool`/`null`.
**Lệch spec chờ duyệt:** `0` (`cli state lech list`: `no spec deviation recorded`).
**Git:** chưa commit (dừng trên nhánh `feat/sdd2-2lane-lech-governance` theo điểm dừng `4A`, chờ bạn duyệt `"commit"` hoặc `"chưa"`).

## Thời gian
```text
Request `2026-12-15-2334-sdd2-2lane-lech-governance` · lane full · opened at 2026-12-15T23:34:13+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| analyze | 11 min | 5 min [partial] | 29s [partial] | — [unavailable] | 5 min [partial] | 5 min [partial] | 1 |
| spec | 27 min | 24 min [partial] | 3 min [partial] | — [unavailable] | 24 min [partial] | 3 min [partial] | 1 |
| plan | 14 min | 14 min [partial] | 1 min [partial] | — [unavailable] | 14 min [partial] | 0s [partial] | 1 |
| implement | 1h 20min | 1h 20min [partial] | 11 min [partial] | — [unavailable] | 1h 20min [partial] | 0s [partial] | 1 |
| qc | 2h 22min | 2h 22min [partial] | 22 min [partial] | — [unavailable] | 2h 22min [partial] | 5s [partial] | 1 |
| report | 1s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| Total | 4h 34min | 4h 26min [partial] | 38 min [partial] | — [unavailable] | 4h 26min [partial] | 8 min [partial] |  |

Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
- api_request_seconds: missing_pairs,unreadable_or_uncertain_source
- tool_call_seconds: unreadable_or_uncertain_source
- background_job_seconds: schema_has_no_confirmed_lifecycle
- observed_union_seconds: missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
- unattributed_seconds: wall_minus_observed_union;missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
Chat interview wait: 5 min (1 turn(s))
MD/Code ratio: 0.05x (spec 151L + plan 216L / code 6770L)

## Agent Role Telemetry

No agent role telemetry recorded yet.
```

## Thân PR
**Tóm tắt:** Nâng cấp SDD 2.0 quản trị `lech_spec` theo cơ chế 2 làn (bộ phân loại 4 tầng với `CORE_HUB_FILES` và 7 lớp chống giả mạo, kênh `scope-warnings.jsonl` 9 khóa không chặn, sao lưu Hub cô lập qua `GIT_INDEX_FILE` kèm rollback nguyên tử `lech bac`, tiền kiểm khô `plan --check-all`, niêm phong `fallback_cmd_sha256` chuẩn `K-2`, xung tiến độ `[TDQ:PROGRESS]` và đóng gói `4/4` nhị phân Rust cho macOS/Linux/Windows tại `a78e5944`). · **Trước/Sau:** Xem báo cáo trực quan Archify HTML tại `docs/tdq/reports/2026-12-15-2334-sdd2-2lane-lech-governance.html` và hồ sơ QC Ultra tại `docs/tdq/qc/2026-12-15-2334-sdd2-2lane-lech-governance.md`. · **Đã kiểm:** `cli verify --all --serial --json` (`14/14 PASS`), `cargo test --locked` (`267/267` macOS + smoke Linux `100.67.252.79` & Windows `100.70.184.78`), `tdq_test.py tron-bo` (`3,347 passed, 30 skipped, 674 subtests`), `smoke-e2e --changed` (`186 passed`), `tdq_simulate_verify.py` (`core_gate=PASS`), `build_agy_plugin.py --verify` (`4/4` target), `sync_plugin_scripts.py --check` (`0 drift`), `tdq_archify.py status` (`current 132/132`), `TDQ_LOG=0` (`0 B`), `0 .pyc`. · **Rủi ro hồi quy:** Khóa chặt bởi 3 vòng kiểm định Ultra, bộ kiểm thử parity Rust/Python và smoke đa HĐH, có danh sách `Giới hạn` ghi nhận rõ ranh giới `41` `CORE_HUB_FILES` và ngoại lệ lịch sử R15.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-15-2334-sdd2-2lane-lech-governance.manifest.json -->
<!-- manifest_digest: 71d65879d0c25d49c06009abb2302ee5442727d4635ea56c9bf93a973bbf5039 -->
<!-- tdq-archify-binding:end -->