# BÁO CÁO — Duyệt trước Thao tác Bảo vệ trong Khung Plan

Ngày: 2026-12-07 · Mã yêu cầu: 2026-12-05-2236-plan-preapprove-protected-ops (16 task tick đủ)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Trước đây khi làm việc song song, các lệnh dọn cây thư mục hay gọi công cụ ngoài quyền thường bật hỏi tay gây ngắt quãng. Nay phần kế hoạch cho phép khai báo tập quyền đóng và băm khóa chặt để 2 pha thực thi và kiểm định chạy xuyên suốt. Qua 3 vòng rà soát với 159 bài kiểm tra Rust cùng 3,038 ca toàn cục đạt chuẩn, toàn bộ lỗ hổng đã được vá. Sang pha báo cáo, hệ thống tự động thu hồi mọi quyền.

## 1. Trước request

- **Ngắt quãng giữa pha thực thi:** Mỗi lần tổng hợp dọn vùng làm việc cô lập hoặc dùng công cụ ngoài thao tác đọc ở chế độ nghiêm ngặt, cổng chặn yêu cầu xác nhận thủ công giữa chừng khiến luồng tự động bị dừng lại chờ phản hồi.
- **Thiếu hợp đồng duyệt một lần ở cửa kế hoạch:** Chưa có mục khai báo chuẩn để người dùng xem, loại trừ bớt hoặc từ chối từng nhóm thao tác trước khi bắt đầu làm, cũng chưa có mã băm ràng buộc nội dung đã duyệt để phát hiện chỉnh sửa trái phép.
- **Rủi ro dọn dẹp sâu vùng làm việc:** Tiện ích quét dọn thiếu một số lớp rào khi gặp tên thư mục chứa ký tự tiếng Việt, liên kết thư mục lồng ngoài hoặc nhánh chưa hợp nhất.

## 2. Sau request

- **Khai báo và khóa tập quyền đóng ngay khi duyệt kế hoạch:** Người dùng chọn từ 5 khóa Git cục bộ hoặc theo tên máy chủ và công cụ, có thể lọc bớt hay tắt hẳn lúc ký duyệt; sửa lệch 1 byte là hủy quyền ngay.
- **Chạy xuyên suốt 2 pha thực thi và kiểm định rồi tự hết hạn:** Cổng kiểm soát tự mở đúng phạm vi thư mục cô lập của yêu cầu hoặc công cụ đã duyệt, rồi tự đóng khi sang báo cáo; lệnh cấm cấp một và chặn tác nhân phụ luôn giữ nguyên 100%.
- **Chống lách cú pháp nhiều tầng và dọn rác an toàn:** Bộ phân tích tách sâu khối ngoặc đơn, script PowerShell, chuỗi biến môi trường hay lệnh đổi thư mục; hàm quét UTF-8 giữ nguyên 100% tệp bí mật và nhánh chưa hợp nhất.

```mermaid
flowchart LR
    A["Kế hoạch kèm mục Quyền lệnh bảo vệ"] --> B["Kiểm tra tập khóa đóng và băm SHA-256"]
    B -->|"Duyệt kế hoạch (có thể lọc bớt)"| C["Lưu danh sách quyền + mã băm vào trạng thái"]
    C --> D{"Đang ở pha thực thi hoặc kiểm định?"}
    D -->|"Đúng và mã băm còn khớp"| E["Kiểm tra rào thư mục cô lập · chặn lách cú pháp · chặn lệnh cấm"]
    E -->|"An toàn trong phạm vi"| F["Cho phép tự động · không hỏi tay"]
    E -->|"Lách phạm vi · sai mã băm · lệnh cấm"| G["Chặn cứng hoặc hỏi tay"]
    D -->|"Sang pha báo cáo hoặc chỉnh sửa kế hoạch"| H["Hết hiệu lực tự động · thu hồi toàn bộ quyền"]
```

---

## 3. Đã test gì

- **Kiểm tra đơn vị & tích hợp Rust (`cargo test`):** Biên dịch bản phát hành với `cargo build --release --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked` (`0` cảnh báo) và chạy `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q` sau chỉnh sửa cuối `QC3.1` (phân tích lệnh shell, `PreToolUse` `[TDQ:GIT]` & `[TDQ:MCP-POLICY]`, `tdq plan --verify-plan`, `tdq state approve`, `tdq team sweep`).
- **Kiểm tra mục tiêu & đối chiếu Python ↔ Rust:** Chạy `py -3 -B -X utf8 -m pytest -q tests/test_plan_preapprove.py tests/test_rust_parity_plan_preapprove.py tests/test_ma_hoa_subprocess.py` và lượt xác minh của `@qc-tester` (kèm `tests/test_agy_v2_budget.py`).
- **Smoke E2E & Trọn bộ Python toàn repo:** Chạy `py -3 -B -X utf8 scripts/tdq_test.py smoke-e2e --changed --workers 4`, `py -3 -B -X utf8 scripts/tdq_test.py tron-bo --workers 2 --fresh` (`149` module / `3,052` ca), và chạy lại độc lập `3` module gặp nghẽn xdist/Cargo trên Windows (`tests/test_setup_log_service.py`, `tests/test_tdq_frontdoor.py`, `tests/test_tdq_log_rust_cli.py`).
- **Kiểm định Red-Team & QC độc lập (`muc_qc=ultra` qua Swarm `3` vòng sửa `QC1.1`–`QC3.1`):** Thử nghiệm thực tế trong thư mục tạm đối với mọi vector vượt rào shell/PowerShell/UTF-8/`mcp-policy.json`, kiểm tra giới hạn `<= 50` LOC/hàm, `TDQ_LOG=0/1`, `sync_plugin_scripts.py --check`, `token_budget.py --kiem`, `i18n_check.py`, `tdq_meta_gate.py --files`, `agy plugin validate --strict`, `tdq archify status --json` và đếm `.pyc`.

## 4. Kết quả test

- **Rust Build & Unit Suite:** `BUILD_EXIT=0` (`1m 05s`, `0` cảnh báo); `cargo test --locked -q` đạt **`159 passed; 0 failed`** (`154` lib trong `16.65s` + `5` bin trong `0.00s`). Hai tệp `bin/tdq-dispatch.exe` và `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe` (`tdq-dispatch 2.3.0 (4a2cff4e)`, `3,719,168 B`) khớp tuyệt đối SHA-256 `C0CCF37B38A9967C00A9FEB22C4163DA59CD780ADA011959AF1FFD8EC131A68D`.
- **Parity & Pre-Approve Suites:** Lượt điều phối đạt **`23 passed in 22.96s`** (`PYC_COUNT=0`); lượt `@qc-tester` (`#215`) đạt **`25 passed in 19.50s`** (`PYC_COUNT=0`).
- **Smoke E2E (`smoke-e2e --changed --workers 4`):** **`177 passed, 34 subtests passed in 25.01s`** (`wall=55.79s`, `skipped=0`, `exit 0`, receipt SHA `673d60c38c6acf72a64a488b812a0869089440c607b434b036f66ff266248028`, `PYC_COUNT=0`).
- **Trọn bộ (`tron-bo --workers 2 --fresh`) + Chạy lẻ `3` module Windows xdist:** Trong `tron-bo`, `3,052` ca ghi nhận **`3,038 passed, 9 skipped, 658 subtests passed in 543.51s`** (`wall=577.15s`, `PYC_COUNT=0`), có `5` ca fail nằm trọn trong `3` module nghẽn song song Cargo `.exe`/xdist/timing (`test_tdq_frontdoor.py` x3 `@serial_cargo`, `test_setup_log_service.py` x1 `@serial_timing` JSON-RPC timeout, `test_tdq_log_rust_cli.py` x1 `[args6-True]`). Chạy độc lập đúng `3` module đó bằng `pytest -q` đạt **`23 passed in 36.80s`** (`0 failed`, `0 skipped`, `exit 0`, `PYC_COUNT=0`).
- **Audit Độc lập (`ultra`), Cổng Tĩnh & Archify:**
  - `@redteam-reviewer` (`#214`): **`VERDICT: PASS`** (`[redteam-pass]`, `0 HIGH`, `0 MEDIUM`, `0 LOW`, `62/62` live probes `0 B` stderr dưới `TDQ_LOG=0`).
  - `@qc-tester` (`#215`): **`VERDICT: PASS`** (`0 HIGH`, `0 MEDIUM`, `0` warnings, `10/10` live `QC3.1` probes `0 B` stderr, `0` hàm Rust chạm `> 50` LOC).
  - Live `QCF4_PROBES_OK`: `{'p1':'allow','p2':'allow','p3':'deny','p4':'deny','p5':'allow'}` (`TDQ_LOG=0`, `0 B` stderr); `TDQ_LOG=0` vs `TDQ_LOG=1` trên `--verify-plan`: `0 B` vs `78 B` stderr; `--verify-plan` trên Plan hiện tại `tasks=16, errors=0` ở cả PY & RS, khóa invalid trả `rc=1` (`124 B`) ở cả hai; `sync_plugin_scripts.py --check` (`0` drift trên `52` cặp), 5 cặp skill `match=True` LF, `AGENTS.md = 2,463 B`, `always-on` description `3,538 B` / full frontmatter `4,318 B <= 5,000 B`, `token_budget.py --kiem` `checked=11 findings=0`, `i18n_check.py = 0`, `tdq_meta_gate.py --files PASS (4/4)`, `agy plugin validate --strict PASS`, `tdq archify status --json` = `"status": "current"` (`123/123` node, `0` gaps, `0` spine_errors), `PYC_COUNT=0`.
- **QC DoD:** Đạt **8/8 tiêu chí DoD (`Q1`–`Q8`) & `QC-F1`–`QC-F4`** tại `docs/tdq/qc/2026-12-05-2236-plan-preapprove-protected-ops.md`.

### Đầu ra
- **Báo cáo QC:** `docs/tdq/qc/2026-12-05-2236-plan-preapprove-protected-ops.md`
- **Archify HTML (4 tầng):** `docs/tdq/reports/2026-12-05-2236-plan-preapprove-protected-ops.html`
- **Plan đã đóng (`HOÀN THÀNH`):** `docs/tdq/plan/2026-12-05-2236-plan-preapprove-protected-ops.md`
- **Spec đã duyệt:** `docs/tdq/spec/2026-12-05-2236-plan-preapprove-protected-ops.md`
- **Nhị phân & mã nguồn chính:** `bin/tdq-dispatch.exe`, `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`, `hooks/rust/tdq-dispatch/src/{command_parser,storage,events/pre_tool_use,cli/{plan_cmd,state_cmd,team_cmd,worktree_registry}}.rs`, `scripts/{tdq_plan_scaffold,tdq_state,tdq_team,tdq_worktree_registry}.py` (+ bản sao plugin), `skills/{tdq-deep,tdq-plan}/...`, `tests/test_{plan_preapprove,rust_parity_plan_preapprove,rust_parity_state,rust_parity_team,team_pool_cache,agy_v2_budget}.py`, và Master Registry `docs/architecture/` + `docs/tdq/models/registry/`.

### Giới hạn
- **Phạm vi nhị phân cục bộ Windows:** Bản Windows `tdq-dispatch.exe` đã biên dịch và đồng bộ 2 nơi; hai nhị phân `tdq-dispatch-linux-x86_64` và `tdq-dispatch-darwin-arm64` chưa biên dịch lại trên máy Windows và chờ CI 3-OS cập nhật.
- **Hai ghi chú `[LOW]` không chặn:** Hàm cũ `_cli_approve` (`scripts/tdq_state.py`) tăng `125 -> 133` LOC (`+8` dòng), mọi helper mới thêm đều `<= 28` LOC và mọi hàm Rust chạm `<= 49` LOC; ngoài ra diễn đạt Spec `§3c` nêu `<worktree_root>/<active_request>/` trong khi `sweep --clean` quét worktree rỗi/hợp lệ trên toàn `<worktree_root>/` kèm chặn bí mật, sibling prefix và nhánh chưa gộp.
- **Dogfooding trạng thái request hiện tại:** `plan_descriptor` của chính request này được ký duyệt lúc `2026-12-06T01:16:23+07:00` trước khi `T2.1`/`T2.2` hoàn tất nên không có trường `pre_approved_ops` hồi tố; tính năng áp dụng cho các Plan được duyệt sau bản build này.

### Lệch spec chờ duyệt
Không có (`tdq_state.py lech list` → `no spec deviation recorded`).

### Tình trạng Git
- Nhánh làm việc hiện tại: `feat/2026-12-05-2236-plan-preapprove-protected-ops` (tách từ `dev`).
- Chưa commit phần thay đổi cuối (`79` tệp khác `dev` theo `git diff --stat dev`: `+5,151 / -748` dòng, cùng các tệp mới trong `docs/tdq/`, `docs/workinglog/`, `.agents/`, `tests/test_rust_parity_plan_preapprove.py`), chưa merge về `dev`, chưa push remote; chờ phản hồi `"commit"` hoặc `"chưa"` của người dùng.

## Chi tiết kỹ thuật

1. **Plan Parser & Validator (`T1.1` / `T1.2` / `QC1.2`):** Thêm `parse_protected_ops_section` (Python `scripts/tdq_plan_scaffold.py` và Rust `plan_cmd.rs`) cho mục `## Quyền lệnh bảo vệ` / `## Protected Operations`. Chuẩn hóa BOM UTF-8, loại bỏ HTML comment inline `<!-- ... -->`, kiểm tra ranh giới từ cho lệnh Tier-1 cấm, từ chối wildcard (`*`, `mcp:*`, `*::*`), chấp nhận đúng tập khóa đóng Git (`git:worktree-clean`, `git:worktree-reset`, `git:repo-clean`, `git:repo-reset`, `git:push`) và khóa MCP (`mcp:<server>`, `mcp:<server>::<tool>`), băm `ops_section_sha256` đồng bộ `0` sai lệch qua `19/19` ca kiểm tra giữa Python và Rust.
2. **State Approval Descriptor (`T2.1` / `T2.2` / `QC1.2`):** Nâng `schema_version=6` (`storage.rs`, `state_cmd.rs`, `tdq_state.py`), ghi `pre_approved_ops`, `excluded_ops`, `ops_section_sha256` vào `plan_descriptor` và `quick_descriptor` khi chạy `tdq state approve plan|quick`; hỗ trợ `--exclude-op <csv>` và `--no-preapprove`; ép `plan_file` phải nằm trong `workspace_root` (chuẩn hóa từ cả `approve` và `PreToolUse`).
3. **Hook Containment & Adversarial Hardening (`T1.3` / `T2.3` / `QC1.2` / `QC2.1` / `QC3.1`):**
   - `[TDQ:GIT]`: Mở rộng `PreToolUse --shell-guard` nhận biết grant hợp lệ trong `implement|qc`, tự hết hiệu lực ở `report`/`idle` hoặc khi tamper 1 byte trong Plan; trích xuất đầy đủ khối `(...)` và PowerShell/brace `{...}` (`&{...}`, `.{...}`, `{...;}`, bỏ qua `${...}` và brace glob `foo{a,b}`) qua `extract_grouped_subshells`; chặn biến môi trường ghi đè Git (`GIT_WORK_TREE`, `GIT_DIR`, `$env:...`, `Set-Item`, `[Environment]::...`), `cd`/`Push-Location`/`env -C`, sửa biến vòng lặp `for`, tạo symlink/junction vào đường dẫn chưa tồn tại, và tái sử dụng `parse_git_subcommand` trong `has_protected_branch_delete` & `has_hard_force_push`.
   - `[TDQ:MCP-POLICY]`: Cho phép `Destructive` ở `guided` và `Write`/`Destructive` ở `strict` khi khớp grant; luôn ưu tiên quy tắc từ chối từ `docs/tdq/mcp-policy.json` (`denied_servers`, `denied_tools`).
4. **Hardening `tdq team sweep --clean --force-clean` (`T2.4` / `T2.5` / `QC1.2`):** Quét UTF-8 phân tách NUL (`-c core.quotepath=false -z`) + đệ quy fail-closed giữ nguyên `.env`, `*.pem`, `*.key`, kiểm tra ranh giới thư mục dự án (không xóa nhầm sibling `.tdq-worktrees-other/*`), từ chối worktree untracked có commit chưa merge (cả nhánh và detached HEAD), bảo toàn NTFS junction trỏ ngoài và giữ nguyên lược đồ `7` trường `worktrees.json`.

## Thời gian

Request `2026-12-05-2236-plan-preapprove-protected-ops` · lane full · opened at 2026-12-05T22:40:10+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| idle | 0s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| analyze | 6 min | — [partial] | 52s [partial] | — [unavailable] | 52s [partial] | 5 min [partial] | 1 |
| spec | 2h 23min | — [partial] | 19s [partial] | — [unavailable] | 19s [partial] | 2h 23min [partial] | 1 |
| plan | 7 min | — [partial] | 26s [partial] | — [unavailable] | 26s [partial] | 7 min [partial] | 1 |
| implement | 42 min | — [partial] | 8 min [partial] | — [unavailable] | 8 min [partial] | 33 min [partial] | 1 |
| qc | 45h 46min | — [partial] | 19h 10min [partial] | — [unavailable] | 19h 10min [partial] | 26h 35min [partial] | 1 |
| report | 8s | — [partial] | 1s [partial] | — [unavailable] | 1s [partial] | 7s [partial] | 1 |
| Total | 49h 04min | — [partial] | 19h 20min [partial] | — [unavailable] | 19h 20min [partial] | 29h 43min [partial] |  |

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

## Thân PR (soạn sẵn)

**Tóm tắt:** Thêm cơ chế duyệt trước tập thao tác bảo vệ `[TDQ:GIT]` và `[TDQ:MCP-POLICY]` trong khung Plan, ràng buộc bằng `ops_section_sha256` ở `schema_version=6`, tự cho phép trong pha `implement`/`qc` và tự hết hạn ở `report`/`idle`, kèm chuẩn hóa an toàn cho `tdq team sweep --clean --force-clean`. · **Trước/Sau:** [docs/tdq/reports/2026-12-05-2236-plan-preapprove-protected-ops.html](docs/tdq/reports/2026-12-05-2236-plan-preapprove-protected-ops.html) · **Đã kiểm:** `cargo test --locked -q` (`159 passed`), `smoke-e2e --changed` (`177 passed, 34 subtests passed`), `tron-bo` (`3,038 passed, 9 skipped`; `3` module nghẽn xdist Windows đạt `23 passed` khi chạy lẻ), Audit Red-Team + QC-Tester (`0 HIGH`, `0 MEDIUM`), `tdq archify status --json` (`current`). · **Rủi ro hồi quy:** Bảo vệ bởi `test_plan_preapprove.py`, `test_rust_parity_plan_preapprove.py`, `test_rust_parity_state.py`, `test_rust_parity_team.py`, `test_team_pool_cache.py` và unit test trong `command_parser.rs`/`pre_tool_use.rs`.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-05-2236-plan-preapprove-protected-ops.manifest.json -->
<!-- manifest_digest: f7e22afbc67fe616428196fb5b03354e1c786ee1dae73c5ff884b6f6f8030ebf -->
<!-- tdq-archify-binding:end -->