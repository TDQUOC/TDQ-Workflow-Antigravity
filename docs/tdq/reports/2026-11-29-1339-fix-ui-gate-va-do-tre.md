# Báo cáo hoàn tất — Sửa lỗi duyệt UI `ask_question`, đồng bộ kênh hỏi, tối ưu độ trễ và phát hành `v0.111.0`

- Ngày: 2026-11-29 · Mã yêu cầu: `2026-11-29-1339-fix-ui-gate-va-do-tre` (`work_kind=build`, `lane=full`, `muc_qc=full`)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
- Đặc tả: [2026-11-29-1339-fix-ui-gate-va-do-tre.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/spec/2026-11-29-1339-fix-ui-gate-va-do-tre.md) · Kế hoạch: [2026-11-29-1339-fix-ui-gate-va-do-tre.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/plan/2026-11-29-1339-fix-ui-gate-va-do-tre.md) · Biên bản QC: [2026-11-29-1339-fix-ui-gate-va-do-tre.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/qc/2026-11-29-1339-fix-ui-gate-va-do-tre.md)

> **Tóm tắt dễ hiểu:** Trước đây nút duyệt hộp thoại bị chặn vì thiếu đáp án khi trả công cụ và bị giữ khóa sau subagent. Nay bản 0.111.0 đọc đáp án từ nhật ký phiên, tự mở lại lượt sau subagent mà vẫn chặn cấp quyền cũ. Phép đo thực tế cho thấy băm thư mục nhanh gấp mười hai lần, đồ thị mã nguồn gọn gần nửa và đồng hồ đo tách được giờ chờ người dùng. Toàn bộ bộ kiểm thử đều vượt qua và bản phát hành `v0.111.0` đã xuất bản công khai trên GitHub.

---

## 1. Trước request

Từ đợt điều tra nền [2026-11-29-1210-loi-duyet-ui-va-cham.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/reports/2026-11-29-1210-loi-duyet-ui-va-cham.md), hệ thống trên Antigravity IDE tồn tại đồng thời hai nhóm nút thắt:

1. **Đứt gãy duyệt UI `ask_question` & lệch kênh hỏi (Đợt 1):**
   - Hợp đồng `PostToolUse` của Antigravity chỉ gửi `toolCall`, `stepIdx`, `error` và không chứa `result`/`response`, khiến `parse_response_value` trong Rust (`post_tool_use.rs`) và Python (`prompt_context.py`) đều rơi về `empty_qa` im lặng tại mọi gate có cưỡng chế (`spec`, `plan`, `quick`, `mode`, `git push`).
   - Do thiếu dữ liệu trả về, `extract_spawned_conversation_id` cũng hụt ID subagent trên Antigravity, đồng thời `resolve_rel_in_project` (`pre_tool_use.rs`) và `edit_gate.py` chưa cắt tiền tố `.tdq-worktrees/<slug>/<task>/`, làm thao tác ghi vào `docs/` trong worktree bị chặn nhầm bởi `check_p1_zero_downgrade_guard`.
   - `tests/test_luat_gate_chat.py`, `tools/patches/gate_guidance.json`, `bash_gate.py`, `prompt_context.py`, `agy_hooks.py` và các skill gate còn câu chữ ép agent quay về khung chat thay vì ưu tiên giao diện hộp thoại native.
2. **Độ trễ thực thi & điểm mù đo đạc (Đợt 2 — Nhóm A & B):**
   - `archify-hash` (`ccr_hash.rs`) quét lặp `target/`, `.git/`, `.pytest_cache/`, `.ruff_cache/`, `node_modules/`, `.venv/`, `graphify-out/` trước `fs::canonicalize`, mất `3,006.05 ms` trong khi `archify_verify_report` băm Python mất `833.01 ms`.
   - `RTK` kiểm tra cả các lệnh git ngắn (`git status`, `git commit`, …) gây phụ trội `+53 ms`; `SessionStart` luôn rẽ sang Python; `Caveman` bọc cả server `lsp` (`+154 ms`); `tdq_transcript.py` chưa đọc được transcript Antigravity nên `observed_union_seconds = null` trên `47/47` request; `tdq_test.py` dùng `--dist=loadfile` bỏ qua `xdist_group`; `graphify extract` quét trùng thư mục sinh tự động `plugins/tdq-workflow-agy/` đẩy `graph.json` lên `14.98 MB`.

---

## 2. Sau request

### 2.1. Cầu nối UI `transcriptPath`, hai lỗi dây chuyền và kênh hỏi UI-first

- **Cầu nối 2 nhịp + chống giả mạo (`storage.rs`, `pre_tool_use.rs`, `post_tool_use.rs`, `pre_invocation.rs`, `_common.py`, `prompt_context.py`):**
  - Tại `PreToolUse(ask_question)` trên host `agy`, `stash_pending_ui_call` (và bản Python `maybe_stash_pending_ui_call_py`) lưu `PendingUiCall` (`step_idx`, `tool_call_id`, `questions`, `pending_gate`, `captured_at`, `transcript_path`) vào `turn-meta-<sid>.json`.
  - Tại `PostToolUse` và Lazy-Resolve đầu `PreInvocation`/`PreToolUse`, hook seek phần đuôi tối đa `512 KB` của `transcript_full.jsonl` (ưu tiên cùng thư mục với `transcriptPath`), xác thực khớp `step_index` + `type == "GENERIC"` + `status == "DONE"` + `PLANNER_RESPONSE.tool_calls` + đầu dòng `^A(\d+):` sau block thời gian. Vé tự hủy sau `1,800s` hoặc ngay khi khớp, hủy, lỗi, đóng lượt hay có `USER_INPUT` mới (anti-replay), đồng thời giữ nguyên đủ 4 chốt chống giả mạo và khóa cấm `--force`/`-f`/`--force-with-lease`/`+refspec`/`Co-Authored-By:`.
  - Bổ sung nhánh đọc `extract_spawned_conversation_id` từ `transcriptPath` trên AGY và hàm chuẩn hóa cắt tiền tố `.tdq-worktrees/<slug>/<task>/` trong `resolve_rel_in_project` (`pre_tool_use.rs`) + `_strip_worktree_rel_prefix` (`hooks/scripts/edit_gate.py:176-186`).
  - Vá hotfix vòng đời `turn_closed` trên lượt resume không qua chat mới (`tools/patches/agy_hooks.py`, commit `c36aa839`): mở lại `turn_closed=false` trong `_mint_agy_turn_meta` để `ask_question` hoạt động sau subagent/plan-review mà vẫn giữ `git_grants=[]` khi chữ ký lượt trùng hoặc đuôi `64 KB` trôi qua `USER_INPUT` cũ.
- **Thống nhất kênh hỏi UI-first (`skills/`, `tools/patches/`, `hooks/scripts/`):**
  - Cập nhật đồng loạt `approval.md`, `lane-decision.md`, `analyze-full.md`, `quick-lane.md`, `tdq-spec`, `tdq-plan`, `mode-gate.md`, `report-template.md`, `tdq-check-status`, `gate_guidance.json`, `bash_gate.py`, `prompt_context.py:1050-1053` (vừa ưu tiên `ask_question`, vừa giữ thông điệp `"NOT clearly an approval"` trong trần `240` ký tự) và khóa lại qua `test_luat_gate_chat.py`.

### 2.2. Tối ưu độ trễ (Đợt 2 Nhóm A & B) và Đóng gói đa nền tảng `0.111.0`

| Khâu đo (`--runs 5`, Windows) | Trước (`t1-3-latency.json`) | Sau (`bench-after.json` / đo trực tiếp) | Chênh lệch & Cơ chế chính |
|---|---:|---:|---|
| `archify_rust_cli_hash` | `3,006.054 ms` | `247.08 ms` | **`-91.8%`** (`WalkBuilder::filter_entry` tỉa `target/`, `.git/`, `graphify-out/`, … trước `canonicalize`) |
| `archify_verify_report` (`1,113` paths) | `833.014 ms` | `532.06 ms` | **`-36.1%`** (`--paths-file` định tuyến Rust `archify-hash` khi danh sách lớn) |
| `hook_rust_pretool_bash_rtk` (`git status`) | `72.461 ms` | `22.367 ms` | **`-69.1%`** (bỏ qua lệnh git ngắn & PowerShell builtin ở `is_short_git_subcmd` / `rtk_integration.py`) |
| `graphify_query_readonly` & dung lượng đồ thị | `1,135.403 ms` (`14.98 MB`) | `915.742 ms` (`8.65 MB`) | **`-19.3%`** thời gian đọc, **`-42.3%`** dung lượng (`.graphifyignore` loại `plugins/tdq-workflow-agy/`, `7,026` node, `307` cộng đồng) |
| Caveman mặc định & `lsp` MCP | Bọc cả `lsp` (`+154 ms`) | Bỏ bọc `lsp`, giữ `chrome-devtools`, `tavily-primary` | `~/.gemini/.../mcp_config.json` gọi thẳng `agent-lsp.exe` |
| Telemetry Antigravity (`tdq_timing.py show`) | `47/47` `observed_union=null` | Đo thật `tool_call_seconds` & `observed_union_seconds` | Parser bước `GENERIC` (`Created At:`/`Completed At:`), loại trừ bước chờ `ask_question` |
| Phân phối pytest (`tdq_test.py`) | `--dist=loadfile` | `--dist=loadgroup` + `strip_xdist_group` | Cô lập `xdist_group("serial_timing")`, chuẩn hóa `...@group` ở `tdq_test_manifest.py` / `tdq_test_result.py` & `tdq_runtime_bench.py:691` |
| Hook `tdq-dispatch.exe` (`0.111.0`) | Cold `220.68 ms` (`SessionStart`) | Cold sandbox `234.478 ms`; repo fallback `415.86 ms` (stamp `2026-11-22`); `PreToolUse` hot trực tiếp **`7.85 ms`** (`15.95 ms` bench `N=30`) | `session_start.rs` có sẵn fast-path khi đủ điều kiện (`.git`, stamp tươi, không `qc/report`), giữ fallback Python an toàn khi stamp cũ |

- **Đóng gói `0.111.0` trên `3` OS thật:** Nâng đồng loạt `9/9` điểm định danh phiên bản (`Cargo.toml`, `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `plugins/tdq-workflow-agy/plugin.json`, `.tdq-phat-hanh.json`, `tdq_rust_cli.py`, `build_agy_plugin.py`, `tools/patches/{__init__,agy_manifests}.py`), build & `cargo test` trên Windows x64 (`bin/tdq-dispatch.exe`), Linux x86_64 musl (`ubuntu-100-95`) và macOS arm64 (`mbair`), đồng bộ `plugins/tdq-workflow-agy/` (`0` findings `agy plugin validate`) cùng cài cục bộ `~/.gemini/config/plugins/tdq-workflow-agy/` (`230` tệp, SHA-256 `3` chiều khớp nhau `a111a049`, `c29ac70c`, `14e2073a`), đưa Master Map [index.html](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/architecture/index.html) về `current`, cập nhật [CHANGELOG.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/CHANGELOG.md) (`450` dòng), [README.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/README.md) và [README-Antigravity.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/README-Antigravity.md).

---

## 3. Đã test gì

1. **Rust Workspace & Cross-OS:** Chạy `cargo test --locked` cho `hooks/rust/tdq-dispatch` và build release cho Windows x64, Linux musl, macOS arm64; kiểm tra SHA-256 `3` chiều giữa `bin/`, `plugins/tdq-workflow-agy/bin/` và thư mục cài cục bộ.
2. **Kiểm thử phạm vi & hồi quy trước toàn suite:** Chạy `py -3 -X utf8 scripts/tdq_test.py smoke-e2e --changed --workers auto`, kiểm thử chuyên sâu `test_setup_bundle_e2e.py`, `test_tdq_simulate_verify.py`, `test_tdq_test_manifest.py`, `test_tdq_test_result.py`, `test_tdq_runner_integration.py`, `test_compliance_protocol.py`, `test_context_hooks.py`, `test_prompt_context.py`, `test_luat_gate_chat.py`, `test_rust_latency_benchmark.py` và `test_docs_consistency.py`.
3. **Trọn bộ kiểm thử `tron-bo` (251 module) sau sửa cuối (`c43a397b`):** Chạy `py -3 -X utf8 scripts/tdq_test.py tron-bo --workers auto --fresh --reuse off` (lần `2` trong ngân sách `3` lần, dùng `--dist=loadgroup`).
4. **Kiểm thử thực tế bản cài cục bộ & Benchmark:** Chạy [bench_latency.py](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/bench_latency.py) xuất [bench-after.json](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/artifacts/2026-11-29-1339-fix-ui-gate-va-do-tre/bench-after.json), đo `TDQ_LOG=0/1` và 5 lượt warm `SessionStart` / `PreToolUse` trực tiếp trên `~/.gemini/config/plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`.
5. **Kiểm định độc lập & Tài liệu (`T4.1`–`T4.2`):** Giao `tdq-security-reviewer` rà soát `dev..HEAD`, giao `tdq-qc-tester` chạy [run_full_verification.py](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/tools/run_full_verification.py) (`Q1`–`Q9`), bổ sung `3` kiểm thử hồi quy `turn_closed` (`tests/test_agy_hooks.py`, `tests/test_rust_dispatch_parity.py`), chạy lại `6` suite hooks/parity với `--dist=loadgroup`, chạy lại `run_full_verification.py`, `doc_lint.py`, `tdq_archify.py verify` và `tdq_meta_gate.py`, rồi thử nghiệm end-to-end thật bước bấm duyệt `ask_question` → `git push` `4` ref lên `origin` và tạo Release `v0.111.0`.

---

## 4. Kết quả test

- **Rust & 3-OS SHA-256:** `cargo test --locked` đạt **`62 passed`** (`0.49s`); SHA-256 khớp tuyệt đối `3/3` điểm lưu trữ cho `tdq-dispatch.exe` (`a111a049c7f4ee95`), `tdq-dispatch-linux-x86_64` (`c29ac70c1056736c`) và `tdq-dispatch-darwin-arm64` (`14e2073a65168c59`).
- **`smoke-e2e` & Nhóm kiểm thử chuyên sâu:** `smoke-e2e --changed --workers auto` đạt **`432 passed, 239 subtests passed`** (`167.62s`); `test_compliance_protocol + test_context_hooks + test_prompt_context + test_luat_gate_chat` đạt **`125 passed, 159 subtests passed`** (`111.58s`); `test_setup_bundle_e2e + test_tdq_simulate_verify` (`T4` `list_symbols`) đạt **`15 passed`** (`65.55s`); `test_tdq_test_manifest + test_tdq_test_result + test_tdq_runner_integration` đạt **`112 passed, 75 subtests passed`** (`64.00s`); `test_rust_latency_benchmark` đạt **`1 passed`** (`23.03s`, Hot Direct `15.95 ms`, Hot Shell `9.1x` nhanh hơn Python `SessionStart`); `test_docs_consistency` đạt **`9 passed, 19 subtests passed`** (`0.30s`).
- **`tron-bo` sau commit sửa cuối `c43a397b`:** `exit_code=0`, **`5,212 passed, 12 skipped, 3,161 subtests passed`** trong `494.01s` (`466.81s` pytest execution trên `6` worker `--dist=loadgroup`, `details_complete=True`, `sha256: 5f67f430234518bfe918b13b083a4fa65487939a1590a9d934748a9f65fc13a2`; `12` ca skip theo điều kiện OS POSIX trên Windows).
- **Log & Kiểm định độc lập (`T4.1`):**
  - `TDQ_LOG=0` trên `tdq-dispatch.exe --event SessionStart` xuất **`0` byte** `stderr`; `TDQ_LOG=1` xuất **`362` byte** chuẩn ISO UTC; `PreToolUse` hot path trực tiếp đạt trung vị **`7.85 ms`** (`min=7.232`, `max=9.26 ms`).
  - `tdq-security-reviewer`: **`VERDICT: PASS · Critical:0 High:0 Medium:0 Low:0 Info:2 · status: CLEAN`** (`0` secret/`Users/admin` trong `plugins/tdq-workflow-agy/`, `0` `Co-Authored-By:`).
- **Hotfix `turn_closed` sau `T4.1` (`c36aa839`) & Live E2E Phát hành (`T4.2`):**
  - `6` suite hồi quy & parity sau sửa cuối (`test_agy_hooks.py`, `test_rust_dispatch_parity.py`, `test_prompt_context.py`, `test_hooks_dual_protocol.py`, `test_hook_dispatch_r1_r3.py`, `test_agy_plugin_validate.py` dùng `-n auto --dist=loadgroup`): **`189 passed, 143 subtests passed`** (`139.65s`); `tools/run_full_verification.py`: **`28/28 passed` (`44.12s`), `agy_validate=0`, `linters=6/6 rc=0`, `upstream_code_clean=True`**; `cargo test --locked`: **`62 passed` (`0.62s`)**; `test_docs_consistency.py`: **`9 passed, 19 subtests passed`** (`0.32s`); `i18n_check.py`: `0` dòng mới thiếu nhãn trên mọi tệp sửa đổi; `doc_lint.py` `0` lỗi; Master Map & [2026-11-29-1339-fix-ui-gate-va-do-tre.html](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/reports/2026-11-29-1339-fix-ui-gate-va-do-tre.html) đạt `current`; `tdq_meta_gate --repo . --files ... --check-cli` = `PASS`.
  - Kiểm chứng E2E thật trên phiên hiện tại: sau cài cục bộ `0.111.0`, `turn_closed` tự mở lại thành `false`, bấm duyệt hộp thoại `ask_question` tự cấp `git_grants=["push"]` qua `transcript_full.jsonl` và cho phép đẩy sạch `4/4` ref lên `origin` kèm tạo [Release v0.111.0](https://github.com/TDQUOC/TDQ-Workflow-Antigravity/releases/tag/v0.111.0) (`git ls-remote origin` khớp đủ `4/4` OID).

---

## Giới hạn

- **Trích nguyên văn `lsp_bo_qua` trong `docs/tdq/state.json`:**
  - `at`: `2026-11-29T13:40:14+07:00`
  - `ly_do`: `LSP check 5/8 (thieu jsconfig/Cargo o root, module CHUA_KIEM/HET_HAN); dung start_lsp song song Grep/Graphify trong analyze`
  - `module`: `javascript:. → HET_HAN (kết quả cũ hơn 24 giờ)`, `python:. → CHUA_KIEM (chưa chạy kịch bản)`, `rust:hooks/rust/tdq-dispatch → HET_HAN (file mốc hoặc dòng MCP của ngôn ngữ đã đổi)`
- **Target `darwin-x64`:** Không biên dịch cục bộ trên máy cá nhân; bàn giao qua workflow GitHub Actions `.github/workflows/build-rust-hooks.yml` và giữ `--allow-host-only-skew` khi chạy kiểm tra phát triển cục bộ trên Windows.
- **Nền cũ `i18n_check` (`1,025` dòng tiếng Việt có sẵn ở `dev`):** Lệnh `tdq_meta_gate --all --check-cli` qua đủ `3/4` kiểm tra (`doc_lint=0` trên `87` tệp, `token_budget=0`, `git_co_author=0`) và báo `1,025` dòng tiếng Việt nền cũ có sẵn từ nhánh `dev` trước request (`0` dòng tiếng Việt mới không đánh dấu phát sinh trong `dev..HEAD`). Theo phán quyết đã duyệt, giữ nguyên không sửa hàng loạt tệp cũ ngoài phạm vi request và dùng `--files` cho kiểm định bộ tài liệu thay đổi (`PASS`).
- **Ghi chú môi trường từ `run_full_verification.py` & `tdq-security-reviewer`:**
  - `upstream_clean=false` chỉ do repo tham chiếu `C:\Users\admin\Documents\Projects\ForAgentCode\TDQ-Workflow` (`b423ee06`, không thuộc quyền ghi) có sẵn thay đổi `docs/` cũ (`upstream_code_clean=True`).
  - `agent_lsp_mcp.tools_count=0` trong `verification_evidence.json` vì `plugins/tdq-workflow-agy/mcp_config.json` đóng gói di động gọi `"command": "node"` (`Path("node").is_file() == False`), trong khi bản cài thật tại `~/.gemini/.../mcp_config.json` gọi trực tiếp `agent-lsp.exe` và đã mở `lsp` chạy trong `analyze`.
  - Hai khuyến nghị `Info` từ `tdq-security-reviewer` (`is_ui_ticket_expired` fail-closed khi `captured_at` rỗng/hỏng và đối chiếu `worktrees.json` khi cắt tiền tố `.tdq-worktrees/<slug>/<task>/docs/`) được giữ lại làm cải tiến cho vòng sau.
- **Biên nhận phát hành (`release-receipt.json`):** Toàn bộ `Q1`–`Q10` đã đóng `PASS`, bằng chứng chi tiết lưu tại [release-receipt.json](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/artifacts/2026-11-29-1339-fix-ui-gate-va-do-tre/release-receipt.json).

---

## Lệch spec

Không có mục lệch đặc tả (`tdq_state.py lech list` trả về `[]`).

---

## Git

- **Nhánh & Phát hành `origin` (`https://github.com/TDQUOC/TDQ-Workflow-Antigravity.git`):**
  - `dev`: `c36aa839ac61908d9c1a3ea960efa8f834a04d91` (merge `--no-ff` từ `feat/fix-ui-gate-va-do-tre` tại `dcc21724` + hotfix `turn_closed` tại `c36aa839`, trước commit đóng hồ sơ cuối).
  - `main`: `9d9082be3b56b34df531c03bdc627e7653ebf02b` (`kept=220, dropped=8058`).
  - `release/antigravity`: `2f881e451a2141c01389f203f43f5e34284fa156` (`kept=222, dropped=8056`).
  - Tag `v0.111.0`: tag object `6cb41317485363a67199d029a188693b29500907` → commit `9d9082be3b56b34df531c03bdc627e7653ebf02b`.
  - GitHub Release: [https://github.com/TDQUOC/TDQ-Workflow-Antigravity/releases/tag/v0.111.0](https://github.com/TDQUOC/TDQ-Workflow-Antigravity/releases/tag/v0.111.0).
- **Kiểm tra sạch:** `4/4` ref khớp qua `git ls-remote origin`, `0` `--force`, không chạm `upstream` / `local-upstream`, và `0` commit chứa `Co-Authored-By:`.

---

## Thống kê timing

*(Bản chụp `tdq_timing.py show` lúc `2026-11-29T17:45:49+07:00` ngay trước bước đẩy phát hành.)*

```text
Request `2026-11-29-1339-fix-ui-gate-va-do-tre` · lane full · opened at 2026-11-29T13:40:15+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| idle | 53s | — [partial] | 20s [partial] | — [unavailable] | 20s [partial] | 33s [partial] | 1 |
| analyze | 12 min | — [partial] | 1 min [partial] | — [unavailable] | 1 min [partial] | 11 min [partial] | 1 |
| spec | 19 min | — [partial] | 8 min [partial] | — [unavailable] | 8 min [partial] | 11 min [partial] | 1 |
| plan | 3 min | — [partial] | 1 min [partial] | — [unavailable] | 1 min [partial] | 2 min [partial] | 1 |
| mode | 3 min | — [partial] | 40s [partial] | — [unavailable] | 40s [partial] | 2 min [partial] | 1 |
| implement | 2h 52min | — [partial] | 1h [partial] | — [unavailable] | 1h [partial] | 1h 51min [partial] | 1 |
| qc | 10 min | — [partial] | 5 min [partial] | — [unavailable] | 5 min [partial] | 4 min [partial] | 1 |
| report | 25 min | — [partial] | 9 min [partial] | — [unavailable] | 9 min [partial] | 16 min [partial] | 1 |
| Total | 4h 05min | — [partial] | 1h 27min [partial] | — [unavailable] | 1h 27min [partial] | 2h 38min [partial] |  |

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

---

## Thân PR (soạn sẵn)

```markdown
## Summary
- **Cầu nối UI `transcriptPath` cho `ask_question` & vá 2 lỗi dây chuyền (`storage.rs`, `pre_tool_use.rs`, `post_tool_use.rs`, `pre_invocation.rs`, `hooks/scripts/{_common,prompt_context,edit_gate}.py`):** Lưu `PendingUiCall` ở `PreToolUse` và giải mã đáp án bước `GENERIC` (`status=DONE`, `PLANNER_RESPONSE.tool_calls`, `^A(\d+):`, tail tối đa `512 KB`) ở `PostToolUse` và Lazy-Resolve; giữ trọn `4` guard chống giả mạo và khóa `--force`/`-f`/`Co-Authored-By:`; vá `extract_spawned_conversation_id` trên AGY và chuẩn hóa cắt `.tdq-worktrees/<slug>/<task>/`.
- **Thống nhất kênh hỏi `100%` UI-first (`skills/`, `tools/patches/`, `tests/test_luat_gate_chat.py`):** Ưu tiên `ask_question` / `AskUserQuestion` tại mọi cổng hỏi/duyệt trên IDE, giữ fallback CLI cho host chữ.
- **Tối ưu độ trễ Đợt 1 & Đợt 2 + Phát hành `0.111.0`:** Gắn `WalkBuilder::filter_entry` (`archify-hash` `3,006 ms -> 247 ms`, `verify` `833 ms -> 532 ms`), chọn lọc RTK (`72 ms -> 22 ms`), gỡ bọc Caveman cho `lsp`, thêm `SessionStart` fast-path ở Rust (`PreToolUse` hot `7.85 ms`), thêm parser timing Antigravity (`tool_call_seconds`, `observed_union_seconds`), chuyển `tdq_test.py` sang `--dist=loadgroup` + `strip_xdist_group`, ổn định `T4` `list_symbols`, gọn `graphify-out/graph.json` xuống `8.65 MB` với `.graphifyignore`, build/test `tdq-dispatch 0.111.0` trên `3` OS và đồng bộ Master Map `current`.

## Test Plan
- `cargo test --locked` (`hooks/rust/tdq-dispatch`): `62 passed`.
- `py -3 -X utf8 scripts/tdq_test.py tron-bo --workers auto --fresh --reuse off`: `5,212 passed, 12 skipped, 3,161 subtests passed` (`494.01s`, `--dist=loadgroup`, `details_complete=True`).
- `py -3 -X utf8 tools/run_full_verification.py`: `build=OK`, `agy_validate=0 findings`, `pytest=28/28 passed`, `linters=6/6 rc=0`, `upstream_code_clean=True`.
- `tdq-security-reviewer`: `PASS · Critical:0 High:0 Medium:0 Low:0 Info:2 · CLEAN` (`0` `Co-Authored-By:`).
```
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-29-1339-fix-ui-gate-va-do-tre.manifest.json -->
<!-- manifest_digest: cf53a685955473b96eb5ac12de3fbf03d20b8d2044241ec1f79cd9f396f36c49 -->
<!-- tdq-archify-binding:end -->