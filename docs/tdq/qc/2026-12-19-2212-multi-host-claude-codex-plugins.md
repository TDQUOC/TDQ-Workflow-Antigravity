# Biên bản kiểm định QC độc lập (Ultra) — Đa host Claude Code & Codex CLI

Ngày: 2026-12-19 · Yêu cầu: `2026-12-19-2212-multi-host-claude-codex-plugins` · Mức QC: `ultra` · Vòng 3: **ĐẠT (VERDICT: PASS)**

> **Tóm tắt dễ hiểu:** Sau 3 vòng kiểm định độc lập, toàn bộ mã nguồn Rust, lớp chạy công cụ chung, hai gói plugin mới cho Claude Code và Codex CLI cùng trình cài đặt đa nền tảng đều đạt chuẩn. Các lỗi ở vòng trước gồm khóa `MultiEdit`, hook bảo vệ người dùng và tùy chọn Caveman đi kèm Chrome DevTools đã được sửa triệt để và kiểm chứng chạy thật. Toàn bộ bộ kiểm thử tự động, kiểm chuẩn văn bản và rà quét an toàn đều vượt qua.

## 1. Bảng kết quả kiểm chứng DoD Vòng 3 (`Q1..Q7`)

| Hạng mục | Lệnh kiểm tra độc lập (`PYTHONDONTWRITEBYTECODE=1`) | Kết quả ghi nhận sau chỉnh sửa cuối | Phán quyết |
|---|---|---|---|
| **Q1** | `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked` | Unit `264 passed`, binary `6 passed`, doc `0` (`0 failed`); `MultiEdit edits[]` khóa kế hoạch, `apply_patch` kèm khóa cũ vẫn chặn, `Stop`/`SubagentStop` trả `{}` sạch | **PASS** |
| **Q2** | `.venv/bin/python3 -B -m pytest -q tests/test_claude_plugin_bundle.py && claude plugin validate --strict --json claude-plugin/` | `5 passed` (`10 passed in 1.79s` khi gộp `Q2+Q3`); `claude plugin validate` trả `success=True`, `0` errors, `0` warnings, `5` skills, `4` agents; `doc_lint.py` `0` lỗi (`lech #46`) | **PASS** (waiver `lech #46`) |
| **Q3** | `.venv/bin/python3 -B -m pytest -q tests/test_codex_plugin_bundle.py` | `5 passed` (`codex-cli 0.179.0` marketplace add/list/add PASS, `tdq-reviewer.toml` `sandbox_mode = "read-only"`, Rust `--host codex` smoke); `config.toml.template` sạch cảnh báo (`lech #4`) | **PASS** (waiver `lech #4`) |
| **Q4** | `pytest` (`test_multi_host_builder`, `test_agy_v2_budget`, `test_plugin_scripts_parity`), `build_multi_host_plugins.py --check`, `sync_plugin_scripts.py --check`, `token_budget.py --kiem`, `i18n_check.py`, `doc_lint.py` | `16 passed in 0.16s`; `0 drift item(s)`; `kiem checked=16 findings=0`; `0 Vietnamese line(s) in 108 file(s)`; `doc_lint.py` `65` tệp (`skills` 3 host + spec + plan) = `0 violation(s)` | **PASS** |
| **Q5** | `pytest` (`test_multi_host_mcp_launcher`, `test_multi_host_addons`, `test_multi_host_setup`, `test_caveman_setup`) + probe sống `with_caveman=True, with_full_mcp=True` | `32 passed in 2.86s` (`test_multi_host_setup.py`: `6 passed in 0.87s`); kiểm thử thật không mock trên cả `claude` và `codex` (cả API lẫn CLI `--apply-manifest --json` với `TDQ_LOG=0`) đều bọc `chrome-devtools`, bật `caveman.json`, giữ `.truoc-tdq.bak` và trả `0 B` stderr | **PASS** |
| **Q6** | `tools/build_agy_plugin.py --verify && tools/build_multi_host_plugins.py --verify-bins && scripts/tdq_archify.py status` | `targets_verified: 4`; `dirs_verified: 5, targets: 4` khớp `SHA256SUMS`; `archify status=current`, `required=134 covered=134 gaps=0 spine_errors=0` (`lech #3`) | **PASS** (waiver `lech #3`) |
| **Q7** | `pytest` (`test_multi_host_security_hygiene`, `test_agy_launcher_v2`, `test_build_patches_v25`, `test_archify_master_coverage`) + trọn bộ `13` suite + `tdq_verify --all` | `47 passed in 11.06s`; trọn bộ `13` suite: `105 passed in 15.79s`; `tdq_verify.py --all`: `15/15` exit `0`; `0` `.pyc` toàn kho ngoài venv; `TDQ_LOG=0` ra `0 B` stderr; `0` secret/IP riêng/đường dẫn cá nhân; di sản nguyên vẹn | **PASS** |

## 2. Xác nhận đóng toàn bộ lỗi từ Vòng 1 & Vòng 2

- **Lỗi Vòng 1 (`#1..#8`):** Đều đã được sửa và kiểm chứng đạt từ Vòng 2, tiếp tục xanh ở Vòng 3 sau đợt chỉnh sửa cuối (`scripts/tdq_setup_hosts.py` và `tests/test_multi_host_setup.py`).
- **Lỗi `HIGH` Vòng 2 (`tdq_setup_hosts.py:360` — `_apply_caveman_addon`):**
  - Đã tách thành `_apply_caveman_addon(host, home)` (`scripts/tdq_setup_hosts.py:334-344`), truyền thẳng `list[str]` từ `caveman_config.wrap_mcp_config(...)` vào `enable_caveman(approve=True, wrapped_servers=wrapped, ...)` và kiểm tra fail-closed `if not state.get("ok")`.
  - Kiểm chứng không mock trên thư mục `$HOME` cô lập cho cả `claude` và `codex` (với `with_caveman=True, with_full_mcp=True`):
    - `apply_host_setup("claude", ...)` trả `ok=True`, bọc `chrome-devtools` trong `.claude.json`, bật `.tdq/caveman.json` (`enabled=True`), giữ `user_custom` và tạo `.claude.json.truoc-tdq.bak`.
    - `apply_host_setup("codex", ...)` và `tdq_setup.py --host codex --apply-manifest --with-caveman --with-full-mcp --json` (`TDQ_LOG=0`) trả `ok=True`, `0 B` stderr, giữ comment người dùng + bật `multi_agent_v2 = true` + bọc `chrome-devtools` trong `.codex/config.toml`.
  - Mọi hàm trong `scripts/tdq_setup_hosts.py` đạt `<= 50` dòng (`AST` sạch), đồng bộ khớp byte LF sang cả `3` gói plugin (`sync_plugin_scripts.py --check` = `0 drift`).

## 3. Chứng cứ tổng hợp & Ngoại lệ đã ghi nhận

- **Ngoại lệ `lech_spec` hợp lệ trong `docs/tdq/state.json`:**
  - `#3` (`Q6`): `tdq-dispatch-linux-x86_64` giữ bản xác minh `2.10.0 (800a1d01)` đồng bộ cả `5` thư mục `bin/` (`darwin-arm64`, `darwin-x64`, `tdq-dispatch.exe` biên dịch mới tại `d954c20c`).
  - `#4` (`Q3`): Máy test Windows thiếu gói phụ thuộc tùy chọn `@openai/codex-win32-x64` (đã test `codex 0.179.0` trên macOS và `tdq_hook_exec.mjs --host codex` trên Windows).
  - `#46` (`Q2`): Bỏ `claude-plugin/CLAUDE.md` để đạt `claude plugin validate --strict --json` (`0` errors, `0` warnings).
- **Vệ sinh mã & bảo mật:** `0` tệp `.pyc` ngoài `.venv*`/`target`; `0` secret, IP riêng hoặc đường dẫn `/Users/...`; `claude-export/`, `portable_src/`, `.claude/settings.json` còn nguyên vẹn.

**VERDICT: PASS**
