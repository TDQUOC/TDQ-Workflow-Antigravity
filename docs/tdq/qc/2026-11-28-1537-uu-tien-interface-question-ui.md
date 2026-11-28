# QC — Ưu tiên mở interface question UI của Antigravity và agent thay vì chat

Ngày: 2026-11-28 · Plan: [2026-11-28-1537-uu-tien-interface-question-ui.md](../plan/2026-11-28-1537-uu-tien-interface-question-ui.md) (Vòng 1) · Mức QC: `full`
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

> **Tóm tắt dễ hiểu:** Toàn bộ chín tác vụ triển khai và sáu hạng mục nghiệm thu đều đã kiểm chứng đạt chuẩn mức đầy đủ. Cả hook Rust và Python nay luôn mở cửa cho khung câu hỏi native trên Antigravity lẫn Claude Code, chỉ nhắc nhẹ không chặn khi agent hỏi lúc đang lập trình hoặc kiểm thử mà chưa báo tạm dừng. Ba hệ điều hành thật biên dịch sạch và năm nghìn một trăm hai mươi bảy ca kiểm thử cùng toàn bộ kiểm tra nhanh nhánh thay đổi và kiểm toán bảo mật đều vượt qua.

## Dev Behavior QC Card

- **Auto Meta-Gate:** `PASS (4/4 checks, 0.04s)` qua `scripts/tdq_meta_gate.py --files` cho `spec`, `plan` và 7 tệp `skills/`; kiểm trên `plugins/tdq-workflow-agy` đạt `PASS (1/1 checks, 0.00s)`; chạy không lọc toàn repo chỉ báo `3/4` do 358 dòng tiếng Việt legacy có sẵn từ `dev` trong `scripts/tdq_setup.py` (`delta = 0`).
- **Luồng đổi:** Trước đây mọi lời gọi `ask_question` hoặc `AskUserQuestion` đều bị `PreToolUse` chặn cứng với mã `ZERO-POPUP` và buộc trao đổi tay trong chat. Sau nâng cấp, `PreToolUse` luôn cho phép công cụ hỏi trên mọi host; khi ở pha `implement` hoặc `qc` mà `implement_pause` rỗng thì phát nhắc mềm không chặn `[TDQ:ASK]` (Claude giữ nguyên không gửi `permissionDecision`, Antigravity xếp hàng `PostInvocation`), còn host dòng lệnh không có khung hỏi tự động rơi về chat đánh số.
- **Chạy thử thật (Before → After + Bằng chứng tươi):** `bin/tdq-dispatch.exe --event PreToolUse` và bản cài đặt tại `C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy\bin\tdq-dispatch.exe` cùng trả `{"decision":"allow"}` cho `ask_question` (có log ISO-8601 khi `TDQ_LOG=1` hoặc chưa đặt biến, stderr rỗng khi `TDQ_LOG=0`) và trả `deny [TDQ:READONLY]` cho `call_mcp_tool(untrusted-srv::ask_question)`; bộ Rust đạt `55/55` trên 3 OS; `tron-bo` đạt `5.127 passed, 37 skipped, 3.137 subtests passed, source diffs=0` (1 flake tranh chấp CPU `test_setup_bundle_e2e` chạy cô lập đạt `5/5 passed in 25.94s`); `smoke-e2e --changed --workers auto` đạt `428 passed, 239 subtests passed, 0 failed (169.31s)`; tái kiểm bảo mật `tdq-security-reviewer` (`b7c0d6de`) đạt `PASS (0 security finding(s) · CLEAN)`.
- **Rủi ro còn lại:** Bản binary `darwin-x64` chưa biên dịch cục bộ vì máy Mac SSH chỉ có target `arm64`, bàn giao GitHub Actions CI khi push (`--allow-host-only-skew`); `tdq_test_receipt.py` gặp giới hạn Windows MAX_PATH (`266 > 260` ký tự) khi hash cache eval trong worktree sâu nên `T3.2` chạy xác minh trực tiếp tại root repo với `CARGO_TARGET_DIR` tách ngoài repo.

| # | Hạng mục | Lệnh đã chạy | Kết quả | PASS/FAIL |
|---|---|---|---|---|
| Q1 | Hành vi `PreToolUse` cho phép UI và nhắc mềm `[TDQ:ASK]` 2 host + log | `py -3 -X utf8 -m pytest tests/test_ask_gate.py tests/test_rust_dispatch_parity.py -q` + smoke `bin/tdq-dispatch.exe` (`TDQ_LOG=1/0/unset`) | `test_ask_gate.py` `14 passed`; `test_rust_dispatch_parity.py` `59 passed`; cả repo binary & installed binary đều allow im lặng ngoài `implement`/`qc`, nhắc mềm 1 lần `[TDQ:ASK]` không `permissionDecision`, stderr rỗng khi `TDQ_LOG=0` | PASS |
| Q2 | Bảng 23 mã `all_agy_codes` (`ASK` ↔ `ZERO-POPUP`) & plugin AGY | `py -3 -X utf8 -m pytest tests/test_gate_guidance.py tests/test_hooks_dual_protocol.py -q` + `agy.EXE plugin validate plugins/tdq-workflow-agy --strict --json` + `tdq_meta_gate.py --repo plugins/tdq-workflow-agy` | `test_gate_guidance.py` `12 passed`; `test_hooks_dual_protocol.py` `7 passed`; 8 `hard_deny`, 2 `overwrite`, 14 `guidance` (có `ASK`: `user_card=547<=1200`, `model_line=151<=160`), 7 `lean_removed` (`ZERO-POPUP`); `agy validate` `"findings": []`; `meta-gate` PASS | PASS |
| Q3 | 7 tệp `skills/` + `AGENTS.md`, `i18n_check.py`, `token_budget.py` | `py -3 -X utf8 -m pytest tests/test_luat_gate_chat.py -q` + `scripts/i18n_check.py <13 tệp sửa>` + `scripts/token_budget.py --kiem` | `test_luat_gate_chat.py` `7 passed`; `0 Vietnamese line(s) in 13 file(s)`; `token_budget.py --kiem` thoát 0 trên root và plugin (`user-facing-block=3398`, `approval=1384`, `reminder-codes=1767`, `interview=1655` <= 3500); `SKILL.md` đạt trần dòng (`209/209`, `99/100`, `123/132`) | PASS |
| Q4 | Khối ghim toàn cục `tdq_setup.py`, `claude-md-mau.md` & 3 tệp cục bộ | `py -3 -X utf8 -m pytest tests/test_agy_host_setup.py tests/test_claude_md_core.py -q` + script đối chiếu `~/.gemini/GEMINI.md`, `~/.claude/CLAUDE.md`, plugin đã cài | `test_agy_host_setup.py` `14 passed`; `test_claude_md_core.py` `40 passed`; `docs/claude-md-mau.md` = `12309 B <= 12500 B`; `GEMINI.md` (`8682 B`) chỉ chứa `ask_question`, `CLAUDE.md` (`8944 B`) chỉ chứa `AskUserQuestion`, phần ngoài `TDQ:TOOLS` giữ nguyên SHA256 kèm `.bak.*` | PASS |
| Q5 | Build Rust 3 OS thật, `clippy` & SHA256 sync `bin/` ↔ plugin AGY | `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked` + `cargo clippy --all-targets -- -D warnings` + SSH Linux/macOS + `build_agy_plugin.py --allow-host-only-skew` | Windows (`0.46s`), SSH Linux musl `ubuntu-100-95` (`0.18s`), SSH macOS `mbair` (`0.22s`) cùng `55 passed, 0 failed`; `clippy: No issues found`; 3 binary khớp SHA256 (`3043bd0d9c10`, `950e173c7f01`, `ed1331c2178f`); `darwin-x64` bàn giao CI | PASS |
| Q6 | Hồi quy toàn hệ thống `tron-bo` & `smoke-e2e --changed` | `tdq_test.py tron-bo --workers auto --fresh --reuse off` + `pytest tests/test_setup_bundle_e2e.py -vv` + `tdq_test.py smoke-e2e --changed --workers auto` | `tron-bo`: `5127 passed, 37 skipped, 3137 subtests, diffs=0`; 1 flake `test_setup_bundle_e2e` tái chạy cô lập đạt `5 passed in 25.94s`; `smoke-e2e --changed`: `428 passed, 239 subtests, 0 failed (169.31s)` | PASS |
| QC-F1 | Auto Meta-Gate, `smoke-e2e`, `tron-bo` sau sửa cuối và `tdq_test.py so` | `tdq_meta_gate.py --files <9 tệp>` + `smoke-e2e --changed --workers auto` + `tron-bo` + `tdq_test.py so` | `Auto Meta-Gate: PASS (4/4 checks, 0.04s)`; `smoke-e2e`: `428 passed (169.31s)`; `tron-bo`: `5127 passed` + isolated `5/5 passed`; `so`: `full-suite runs: 2 of budget 3, radius misses: 0` (partial/unavailable do chưa chạy `vung-cham`) | PASS |
| QC-F2 | Đối chiếu vùng chạm M1–M5 ↔ các module kiểm thử | Đối chiếu `git diff --name-only dev` với kết quả `tron-bo`, `smoke-e2e`, `cargo test` và kiểm tra cục bộ | Đủ 100% file nguồn/cấu hình thuộc M1–M5 có unit, dual-protocol, parity và E2E test phủ (`test_ask_gate=14`, `test_gate_guidance=12`, `test_luat_gate_chat=7`, `test_agy_host_setup=14`, `test_claude_md_core=40`, `test_hooks_dual_protocol=7`, `test_rust_dispatch_parity=59`, `test_hook_dispatch_r1_r3=11`, `test_hook_windows=17`, `test_tdq_test=106`, `test_build_portable=40`, `test_agy_plugin_validate=11`); đã cập nhật 2 ngưỡng cũ ở `test_tdq_test.py` (`nhac<=5`, `mods<=11`) và `test_build_portable.py` (`APPROVED_RELEASE_DOCS`) | PASS |
| QC-F3 | Ràng buộc kiến trúc Spec §5 (`docs/kien-truc.md`) | Kiểm tra AST import `scripts/` → `hooks/`, `ask_gate.py` chỉ đọc `state.json`, `i18n_check.py`, `decide=False`/`omit_permission_decision`, nhánh `dev` | `QC_F3_BOUNDARY_OK`: 0 import từ `scripts/` sang `hooks/`, `ask_gate.py` không ghi `state.json`, giữ tách ngôn ngữ 3 tầng (`i18n_check` 0 lỗi mới), `TDQ:ASK` luôn non-blocking trên cả 2 host | PASS |
| QC-F4 | Clean Code, bảo mật độc lập & không placeholder | Đo AST/Rust độ dài hàm sửa/mới + `tdq-security-reviewer` (`b7c0d6de`) tái kiểm `a218af41..be8dc709` | Mọi hàm thêm/sửa `<= 19` dòng (`can_nhac=10`, `xu_ly_ask=19`, `main=9`, `_patch_ask_gate=3`, `inject_no_decide=7`, `has_active_pause=9`, `log_ask_gate=6`, `emit_ask_soft_remind=19`, `handle_ask_tool=16`), 0 lặp mã, `try/except` bọc đủ `xu_ly_ask`, `!norm.is_mcp_wrapper` chặn bypass MCP quarantine; `tdq-security-reviewer`: `PASS (0 security finding(s) · CLEAN)` | PASS |

## Bằng chứng

### Q1 & Q2 — Hành vi 2 host, 23 mã AGY & kiểm định bảo mật
```text
BIN_SYNC tdq-dispatch.exe: 3043bd0d9c10
BIN_SYNC tdq-dispatch-linux-x86_64: 950e173c7f01
BIN_SYNC tdq-dispatch-darwin-arm64: ed1331c2178f
SMOKE_repo_bin_OK: log1=[2026-11-28T10:41:50Z] tdq-dispatch: event=PreToolUse route=hot sid=qc
SMOKE_installed_bin_OK: log1=[2026-11-28T10:41:50Z] tdq-dispatch: event=PreToolUse route=hot sid=qc
USER_CARD_LEN: 547 MODEL_MD_LEN: 547 MODEL_LINE_LEN: 151 MODEL_SUM_LEN: 151 -> Q2_ENTRY_OK
tdq-security-reviewer (b7c0d6de): Verdict PASS (0 security finding(s) · status: CLEAN)
  - Đã vá Medium pre_tool_use.rs:2131 (!norm.is_mcp_wrapper) + unit test MCP wrapper READONLY
  - Đã vá Low ask_gate.py:68-77 (bọc xu_ly_ask vào try/except tránh lộ traceback khi TDQ_LOG=0)
```

### Q3, Q4 & Q5 — Luật skill, khối ghim cục bộ & build Rust 3 OS
```text
NO_POPUP_BAN_IN_SKILLS_RULES_OK
0 Vietnamese line(s) in 13 file(s) (skills/ rules/ hooks/scripts/ tools/patches/)
tdq_setup_i18n: dev=358 head=358 delta=0
Auto Meta-Gate: PASS (4/4 checks, 0.04s) --files spec, plan, 7 skills
agy.EXE plugin validate plugins/tdq-workflow-agy --strict --json -> "findings": []
GEMINI_OK: True bytes: 8682 (OUTSIDE_G_EQ: True, bak GEMINI.md.bak.m33f16k9)
CLAUDE_OK: True bytes: 8944 (OUTSIDE_C_EQ: True, bak CLAUDE.md.bak.2cogw71p/xmzphaem)
cargo test --locked -> 55 passed (51 lib + 4 bin) on Windows (0.46s), Linux ubuntu-100-95 (0.18s), macOS mbair (0.22s)
cargo clippy --all-targets -- -D warnings -> cargo clippy: No issues found
```

### Q6 & QC-F1 — Toàn bộ Python & Smoke-E2E
```text
tron-bo --workers auto --fresh --reuse off (receipt a483dd7a2ddf4635a4a36fc0ce344776):
  tests_run=5165, pass=5127, skip=37, fail=1, subtests=3137, diffs=0, wall=369.99s
  Flake duy nhất: test_setup_bundle_e2e.py::test_e2e_compiled_post_restart_simulate_verify (T4 lsp_semantic khi chạy song song)
  Tái chạy cô lập tests/test_setup_bundle_e2e.py -vv -> 5 passed in 25.94s
smoke-e2e --changed --workers auto (receipt 61710fd014e1462386f5217f71db5f76):
  428 passed, 239 subtests passed, 0 failed, details_complete=True, diffs=0, wall=169.31s
tdq_test.py so -> request: 2026-11-28-1537-uu-tien-interface-question-ui | full-suite runs: 2 of budget 3 | radius misses: 0
```

## Lệch spec chờ duyệt
không có

## Kết luận
PASS toàn bộ
