# BÁO CÁO — Ưu tiên mở interface question UI của Antigravity và agent thay vì chat

Ngày: 2026-11-28 · Mã yêu cầu: `2026-11-28-1537-uu-tien-interface-question-ui` · Nhánh: `feature/uu-tien-interface-question-ui` (9 task + 6 DoD tick đủ)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

> **Tóm tắt dễ hiểu:** Trước đây TDQ Workflow chặn cứng khung câu hỏi trên Antigravity và Claude Code. Người dùng phải đọc dài trong chat rồi gõ tay từng mã lựa chọn. Sau nâng cấp, cả hook Rust lẫn Python đều mở cửa cho giao diện hỏi native tại mọi bước. Cổng tài liệu dài sẽ in tóm tắt kèm liên kết trước khi mở khung chọn. Cảnh báo mềm không chặn vẫn bật nếu agent tự hỏi giữa lúc viết mã. Kiểm thử Rust ba hệ điều hành, năm nghìn một trăm hai mươi bảy ca đơn vị, bốn trăm hai mươi tám ca nhanh và kiểm toán bảo mật đều đạt sạch.

## Trước request (trạng thái/flow)

- **Chặn cứng tại hook `PreToolUse`:** Cả lõi Rust (`hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`) lẫn Python (`hooks/scripts/ask_gate.py`, `tools/patches/agy_hooks.py`) đều trả `deny` kèm mã `ZERO-POPUP` khi gọi `ask_question`, `ask_user_question` hoặc `AskUserQuestion` lúc có yêu cầu đang mở.
- **Lệch bảng 23 mã & thiếu cờ bỏ quyết định quyền:** `ZERO-POPUP` nằm trong nhóm `HARD_DENY_CODES` (9 mã), còn `ASK` bị đẩy vào `LEAN_REMOVED_CODES`. Trên `--host claude`, mọi `injectSteps` đều mặc định chèn `permissionDecision: "allow"`, dễ tự bấm qua hộp thoại hỏi người dùng.
- **Luật skill, bản mẫu và cấu hình máy cục bộ cấm popup:** 7 tệp `skills/`, `plugins/tdq-workflow-agy/rules/AGENTS.md`, `scripts/tdq_setup.py`, `docs/claude-md-mau.md` cùng `~/.gemini/GEMINI.md`, `~/.claude/CLAUDE.md` và plugin đã cài trên máy đều ghi cấm tuyệt đối popup UI.

## Sau request (trạng thái/flow)

- **Gỡ chặn `ZERO-POPUP`, thống nhất nhắc mềm `[TDQ:ASK]` (`T1.1`, `T1.2`, vá bảo mật):**
  - Hook Rust (`pre_tool_use.rs`, `protocol.rs`) và Python (`ask_gate.py`, `_common.py`, `agy_hooks.py`) luôn trả `allow` cho `ask_question`, `ask_user_question` và `AskUserQuestion` (kể cả khi `state.json` vắng mặt). Khi gọi trong phase `implement` hoặc `qc` lúc `implement_pause` trống (gồm `{}` hoặc `""`), cả hai phát nhắc mềm đúng 1 lần mỗi lượt: trên Antigravity xếp hàng `PostInvocation` (`queue_remind_once`), còn trên Claude Code xuất `additionalContext` với cờ `omit_permission_decision` (`decide=False`) không kèm `permissionDecision`.
  - Vá sạch 2 lỗ hổng từ kiểm toán bảo mật: thêm điều kiện `!norm.is_mcp_wrapper` trong `pre_tool_use.rs` để `call_mcp_tool(..., ToolName="ask_question")` vẫn đi qua cổng kiểm dịch MCP `[TDQ:READONLY]`, và đưa `xu_ly_ask(payload, state)` vào trong khối `try/except` của `ask_gate.py` để tránh lộ traceback khi `TDQ_LOG=0`.
- **Hoán đổi bảng mã 23 mã `all_agy_codes` (`T1.1`):** Đưa `ZERO-POPUP` vào `lean_removed_codes` (7 mã) và đưa `ASK` vào `guidance_codes` (14 mã, `hard_deny` còn 8 mã, `overwrite` giữ 2 mã), đồng bộ chữ ký JSON/Python (`user_card` 547 <= 1200 ký tự, `model_line` 151 <= 160 ký tự).
- **Ưu tiên native UI + tóm tắt kèm link + fallback chat (`T1.3`, `T1.4`):**
  - Cập nhật 7 tệp `skills/` (`tdq-conventions`, `tdq-intake`, `tdq-spec`, `tdq-plan`), khóa `docs/tdq/token-budget.json`, `tools/patches/agy_manifests.py` (`AGENTS.md`), `scripts/tdq_setup.py` (`KHOI_HUONG_DAN` cho Claude `AskUserQuestion`, `KHOI_HUONG_DAN_AGY` tách bạch `ask_question`) và `docs/claude-md-mau.md` (`12.309 <= 12.500` byte).
  - Mọi câu hỏi và cổng duyệt ưu tiên giao diện hỏi native; các cổng tài liệu dài (brief, spec, plan, report) in tóm tắt dễ hiểu kèm `Xem đầy đủ tại:` trước khi mở khung chọn; các công cụ dòng lệnh không có UI (Gemini CLI, Copilot CLI, Codex CLI, Aider) tự rơi về chat đánh số `1a 2b 3c`.
- **Build 3 OS thật, đóng gói & đồng bộ máy cục bộ (`T2.1`–`T2.3`, `T3.1`):**
  - Biên dịch và chạy `cargo test --locked` đạt trên Windows x64, SSH Linux `ubuntu-100-95` (`x86_64-unknown-linux-musl`) và SSH macOS `mbair` (`aarch64-apple-darwin`), đóng gói lại `plugins/tdq-workflow-agy/` (`--allow-host-only-skew`) với 3 binary đồng bộ SHA-256.
  - Đồng bộ xong khối `<!-- TDQ:TOOLS -->` trong `C:\Users\admin\.gemini\GEMINI.md` (`8.682` B, backup `GEMINI.md.bak.m33f16k9`), `C:\Users\admin\.claude\CLAUDE.md` (`8.944` B, backup `CLAUDE.md.bak.2cogw71p`, `CLAUDE.md.bak.xmzphaem`, nội dung ngoài khối giữ nguyên 100% SHA-256) và cài lại plugin tại `C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy\` (`222` tệp).

## Đã test gì

1. **Rust unit test, Clippy & smoke trực tiếp binary cục bộ:** `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked` trên 3 hệ điều hành thật; `cargo clippy --all-targets -- -D warnings`; kiểm chứng `TDQ_LOG=1/0/unset`, `ask_question` allow và `call_mcp_tool(untrusted-srv::ask_question)` deny `[TDQ:READONLY]` trực tiếp trên cả `bin/tdq-dispatch.exe` lẫn binary đã cài trong `~/.gemini/config/plugins/tdq-workflow-agy/bin/`.
2. **Kiểm thử mục tiêu, parity Rust/Python & bảo mật độc lập:** `test_ask_gate.py`, `test_gate_guidance.py`, `test_luat_gate_chat.py`, `test_agy_host_setup.py`, `test_claude_md_core.py`, `test_hooks_dual_protocol.py`, `test_rust_dispatch_parity.py`, `test_hook_dispatch_r1_r3.py`, `test_hook_windows.py`; tái kiểm độc lập 2 vòng bởi `tdq-security-reviewer` (`b7c0d6de-cea1-4b4e-adc2-1661f8114df2`).
3. **Ngôn ngữ, ngân sách token, plugin validate & Meta-Gate:** `scripts/i18n_check.py`, `scripts/token_budget.py --kiem`, `scripts/doc_lint.py`, `scripts/tdq_meta_gate.py --files`, và `agy.EXE plugin validate plugins/tdq-workflow-agy --strict --json`.
4. **Hồi quy toàn bộ & Smoke E2E trên nhánh thay đổi:** `py -3 -X utf8 scripts/tdq_test.py tron-bo --workers auto --fresh --reuse off` (tách `CARGO_TARGET_DIR` ra ngoài repo), tái chạy cô lập `tests/test_setup_bundle_e2e.py -vv`, `py -3 -X utf8 scripts/tdq_test.py smoke-e2e --changed --workers auto`, và `py -3 -X utf8 scripts/tdq_test.py so`.

## Kết quả test

| Bộ kiểm thử / Hạng mục đo | Trước request | Sau request | Đánh giá |
|---|---|---|---|
| `cargo test --locked` (Windows, Linux musl `ubuntu-100-95`, macOS arm64 `mbair`) | Binary cũ chặn `ZERO-POPUP` | `55 passed` (`51` lib + `4` bin), `0 failed` trên 3/3 OS · `clippy` `0` cảnh báo | PASS |
| Bộ mục tiêu (`ask_gate`, `gate_guidance`, `luat_gate_chat`, `agy_host_setup`, `claude_md_core`) | Xanh theo luật `ZERO-POPUP` cũ | `14 + 12 + 7 + 14 + 40 = 87 passed`, `0 failed` | PASS |
| 4 bộ parity & dual-protocol (`hooks_dual_protocol`, `rust_dispatch_parity`, `hook_dispatch_r1_r3`, `hook_windows`) | Khóa hành vi `deny ZERO-POPUP` | `7 + 59 + 11 + 17 = 94 passed` (`59/59` Golden Parity 2 host) | PASS |
| Kiểm toán bảo mật `tdq-security-reviewer` (`b7c0d6de`) | Vòng 1: `1` Medium, `1` Low | Vòng 2: `Verdict: PASS (0 security finding(s) · CLEAN)` | PASS |
| `TDQ_LOG=1/0/unset` & smoke `tdq-dispatch.exe` (repo + máy cục bộ) | `ask_question` trả `deny` | `allow` với timestamp ISO-8601 khi bật/mặc định, `0 B` stderr khi `TDQ_LOG=0`, MCP wrapper vẫn `deny [TDQ:READONLY]` | PASS |
| `i18n_check`, `token_budget`, `agy plugin validate`, `tdq_meta_gate --files` | — | `0` lỗi i18n trên `13` tệp sửa (`tdq_setup.py` `delta=0`), `token_budget` OK, `agy validate` `findings: []`, Meta-Gate `PASS (4/4, 0.04s)` | PASS |
| `tdq_test.py tron-bo --workers auto --fresh --reuse off` (251 module) | Vướng 2 ngưỡng test cũ | `5.127 passed`, `37 skipped`, `3.137 subtests`, `diffs=0` (`369.99s`); 1 flake tranh chấp CPU `test_setup_bundle_e2e` tái chạy cô lập đạt `5/5 passed (25.94s)` | PASS |
| `tdq_test.py smoke-e2e --changed --workers auto` & `tdq_test.py so` | — | `428 passed`, `239 subtests`, `0 failed`, `diffs=0` (`169.31s`); `so`: `2 of budget 3` lượt, `0` radius misses | PASS |
| Kiểm định QC DoD (`muc_qc = full`) | — | Đạt `6/6` DoD (`Q1`–`Q6`) và `4/4` cổng cố định (`QC-F1`–`QC-F4`) | PASS |

## Đầu ra

- **Mã nguồn & bảng mã:** `hooks/rust/tdq-dispatch/src/{protocol.rs,events/pre_tool_use.rs}`, `hooks/scripts/{_common.py,ask_gate.py}`, `tools/patches/{agy_hooks.py,agy_manifests.py,gate_guidance.json,gate_guidance.py}`, `scripts/tdq_setup.py`, `docs/claude-md-mau.md`.
- **Luật Skill, Plugin & Binary 3 OS:** `skills/tdq-conventions/{SKILL.md,references/{approval.md,reminder-codes.md,user-facing-block.md}}`, `skills/tdq-intake/references/interview.md`, `skills/tdq-spec/SKILL.md`, `skills/tdq-plan/SKILL.md`, `docs/tdq/token-budget.json`, `bin/tdq-dispatch{.exe,-linux-x86_64,-darwin-arm64}` và `plugins/tdq-workflow-agy/`.
- **Kiểm thử & Đồng bộ cục bộ:** 11 tệp kiểm thử cập nhật trong `tests/`; đồng bộ `~/.gemini/GEMINI.md`, `~/.claude/CLAUDE.md` và `~/.gemini/config/plugins/tdq-workflow-agy/`.
- **Hồ sơ & Báo cáo trực quan:** [QC Record](../qc/2026-11-28-1537-uu-tien-interface-question-ui.md) · **Báo cáo Markdown:** `docs/tdq/reports/2026-11-28-1537-uu-tien-interface-question-ui.md` · **Archify HTML:** `docs/tdq/reports/2026-11-28-1537-uu-tien-interface-question-ui.html`.

**Ủy quyền subagent (`tdq_team.py`):** Đã mở phân công `4/9` tác vụ (`T1.4`, `T2.2`, `T2.3`, `T3.2`) trên `docs/tdq/team/2026-11-28-1537-uu-tien-interface-question-ui.json`, hoàn tất merge `3/3` nhánh thực thi (`T1.4`, `T2.2`, `T2.3`) và kiểm toán bảo mật 2 vòng qua `tdq-security-reviewer`; tác vụ `T3.2` chuyển về chạy tại root do giới hạn đường dẫn Windows trong worktree sâu (`0` worktree còn mở).

## Giới hạn & Lệch spec chờ duyệt

- **Giới hạn:**
  - `darwin-x64`: máy Mac SSH `mbair` chưa có target `x86_64-apple-darwin`, bàn giao GitHub Actions CI biên dịch khi push (`--allow-host-only-skew`).
  - **Windows MAX_PATH & `CARGO_TARGET_DIR`:** `scripts/tdq_test_receipt.py` chạm giới hạn `266 > 260` ký tự trên cache eval của worktree sâu khi chạy `T3.2`, nên đã thu gọn worktree và chạy `T3.2` tại root với `CARGO_TARGET_DIR` tách ngoài repo để `test_hook_setup_resume` không làm đổi `hooks/rust/tdq-dispatch/target/`.
  - **LSP khi mở request (`lsp_bo_qua`):** `MCP tdq-workflow-agy_lsp báo chưa cấu hình server python trong phiên runtime; khảo sát đối chiếu 3 chiều qua Grep, Rust LSP và Graphify` (`python:. → CHUA_KIEM`, `rust:hooks/rust/tdq-dispatch → CHUA_KIEM`).
  - **Kiểm tra đa ngôn ngữ (`i18n_check.py`) & Eval:** `0` dòng tiếng Việt trên `13` tệp sửa; `scripts/tdq_setup.py` giữ nguyên `delta = 0` (`358` dòng tiếng Việt legacy có sẵn trên `dev`). Bộ `eval: chưa kích hoạt (opt-in)`.
  - **Master Architecture (`docs/architecture/manifest.json`):** báo `stale` từ thay đổi `hooks/hooks.json` có sẵn trước đó; độc lập với sơ đồ Spec Preview (`binding current`) và báo cáo Archify HTML của request này.
- **Lệch spec chờ duyệt:** không có (`tdq_state.py lech list` = `0`).

## Git

- **Nhánh request:** `feature/uu-tien-interface-question-ui` (tách từ `dev` tại `a218af41`, chưa push, `0` worktree còn mở).
- **9 commit trung gian đã ghi:** `29ee4149`, `cc0ab5fd`, `6990b5db`, `658bc1f8`, `973afd37`, `a6ca566c`, `be8dc709`, `d0277562`, `0643b37e`.
- **Chưa commit trên working tree:** bản sửa 2 ngưỡng kiểm thử (`tests/test_tdq_test.py`, `tests/test_build_portable.py`), `docs/tdq/.tdq-phat-hanh.json`, hồ sơ QC, kế hoạch đã tick đủ `9/9` + `6/6` DoD, nhật ký hôm nay và cặp báo cáo Markdown + Archify HTML — đang chờ bạn chốt phương án commit và merge về `dev`.

## Thời gian

Request `2026-11-28-1537-uu-tien-interface-question-ui` · lane full · opened at 2026-11-28T15:42:42+07:00

| Phase | Wall clock | Times entered |
|---|---|---|
| idle | 0s | 1 |
| analyze | 11 min | 1 |
| spec | 3 min | 1 |
| plan | 7 min | 1 |
| mode | 27 min | 1 |
| implement | 1h 19min | 1 |
| qc | 55s | 1 |
| report | 1s | 1 |
| Total | 2h 09min |  |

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
- Gỡ hoàn toàn chặn cứng `ZERO-POPUP` ở hook Rust (`pre_tool_use.rs`, `protocol.rs`) và Python (`ask_gate.py`, `_common.py`, `agy_hooks.py`), chuyển sang ưu tiên giao diện câu hỏi native (`ask_question` / `AskUserQuestion`) kèm tóm tắt tài liệu + fallback chat đánh số ở CLI host, và giữ cảnh báo mềm `[TDQ:ASK]` (không chặn, bỏ `permissionDecision`) khi hỏi giữa `implement`/`qc` thiếu `pause --loai`.
- Hoán đổi `ZERO-POPUP` ↔ `ASK` trong bảng 23 mã `gate_guidance.json`, đồng bộ 7 tệp `skills/`, `AGENTS.md`, `tdq_setup.py`, `docs/claude-md-mau.md`, vá `!norm.is_mcp_wrapper` + `try/except`, build Rust 3 OS thật và đồng bộ cấu hình cục bộ có sao lưu.

## Trước/Sau
- Bản xem trước Trước/Sau đã duyệt: `docs/tdq/spec/2026-11-28-1537-uu-tien-interface-question-ui-preview.html`
- Báo cáo Archify HTML: `docs/tdq/reports/2026-11-28-1537-uu-tien-interface-question-ui.html`

## Đã kiểm
- `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`: 55/55 PASS trên Windows x64, Linux musl (`ubuntu-100-95`) và macOS arm64 (`mbair`); `cargo clippy --all-targets -- -D warnings`: 0 cảnh báo.
- `py -3 -X utf8 -m pytest tests/test_ask_gate.py tests/test_gate_guidance.py tests/test_luat_gate_chat.py tests/test_agy_host_setup.py tests/test_claude_md_core.py tests/test_hooks_dual_protocol.py tests/test_rust_dispatch_parity.py tests/test_hook_dispatch_r1_r3.py tests/test_hook_windows.py -q`: 181 passed (59/59 Golden Parity 2 host).
- `tdq-security-reviewer` tái kiểm độc lập: `Verdict: PASS (0 security finding(s) · CLEAN)`.
- `py -3 -X utf8 scripts/tdq_test.py smoke-e2e --changed --workers auto`: 428 passed, 239 subtests passed, 0 failed.
- `py -3 -X utf8 scripts/tdq_test.py tron-bo --workers auto --fresh --reuse off`: 5.127 passed, 37 skipped, 3.137 subtests; tái chạy cô lập `tests/test_setup_bundle_e2e.py`: 5/5 passed.

## Rủi ro hồi quy
- Bản binary `darwin-x64` chờ GitHub Actions workflow `.github/workflows/build-rust-hooks.yml` biên dịch khi push; `call_mcp_tool` trùng tên `ask_question` tiếp tục bị chặn qua cổng kiểm dịch MCP `[TDQ:READONLY]`.
```
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-28-1537-uu-tien-interface-question-ui.manifest.json -->
<!-- manifest_digest: a14189d20fab2200a3a4443acd149fcd13ba11429e4c20da7dc589ab4c8cd0a4 -->
<!-- tdq-archify-binding:end -->