# PLAN — Tối ưu hóa Rust và toàn hệ thống TDQ-Workflow (Nhóm 1 + 2 + 3)

Ngày: 2026-11-28 · Spec: ../spec/2026-11-28-1257-toi-uu-rust-va-he-thong-tdq.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Mode thực thi: subagent — simulate cho đội 15,3 phút so với main 24,4 phút (chênh 9,1 phút ở hệ số agent 1,5; 12 task chia 5 đợt, 8 giao trợ lý, 4 leader giữ) (ĐÃ CHỐT: subagent)
Trạng thái plan: HOÀN THÀNH

> **Tóm tắt dễ hiểu:** Kế hoạch gồm 4 phase với 12 task tách rời ranh giới tệp để chạy song song an toàn. Phase 1 vá các lỗi chậm ở Python, nén lịch sử 57 MB và gỡ lớp bọc Node lúc cài đặt. Phase 2 tối ưu nội bộ và mở rộng `tdq-dispatch` thành 1 binary đa lệnh cho cả Antigravity lẫn Claude Code. Phase 3 và 4 nối shim Python, nâng cấp CI 4 nền tảng, đóng gói nhánh `main` và kiểm định toàn diện mức full.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành (áp cho mọi task)
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)
- P1 — Nhóm 1 (Giỏ 0): Vá lỗi Python, nén `timing.jsonl`, gỡ Node launcher & tạo shim
- P2 — Nhóm 2 (Rust Core & Hooks): Tối ưu nội bộ, port cold-path & 8 lệnh CLI multi-call
- P3 — Nối Python Shims, Dual-Host Claude Code & CI 4 OS / Đóng gói `main`
- Cụm song song
- Luật file nóng (một file, nhiều task chạm)
- P4 — Build release, Log & Kiểm thử bắt buộc
- Definition of Done

## Phân bổ Model & Effort

> User được quyền đổi `type model` hoặc `effort` lúc duyệt plan. Thang model: [subagent-tuning.md](../../tdq-conventions/references/subagent-tuning.md).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` (P1, P3) | Trợ lý triển khai Python / Install / CI (`tdq-implementer`) | `inherit` | `medium` | Chạy song song theo worktree rời nhau; leo thang `high` nếu gặp hồi quy phức tạp |
| `implement` (P2) | Trợ lý triển khai Rust core & multi-call (`tdq-implementer`) | `inherit` | `high` | Logic bảo mật `command_parser`, `pre_tool_use`, `protocol --host claude`, `cli/*` |
| `implement` (P4) | Build Windows (+ thử SSH Mac/Linux nếu sẵn sàng) & rà soát `tdq-security-reviewer` | `inherit` | `high` | Leader chạy build, benchmark và audit bảo mật độc lập |
| `qc` (`full`) | Chạy DoD Q1–Q6, `cargo test`, Parity 23 mã, `smoke-e2e --changed`, `tron-bo`, `Meta-Gate` | `inherit` | `high` | Mức `full` đã chốt (không dùng `tdq-qc-tester`) |
| `report` | Báo cáo MD + Archify HTML kèm số đo Trước → Sau thực tế | `inherit` | `medium` | Trình bày 2 tầng Layer 1 + Layer 2 |

## Quy tắc thi hành (áp cho mọi task)

1. Thứ tự phụ thuộc tuân theo `Cần:` và thứ tự phase — không đảo.
2. Mỗi task: đánh `[~]` (leader) hoặc `[>]` (subagent) khi bắt đầu → viết test đỏ trước → sửa/viết mã → test xanh (`tdq_test.py vung-cham` hoặc `cargo test`) → đánh `[x]` NGAY vào file này.
3. Mọi lệnh test chạm `state.json` phải đặt `TDQ_PROJECT_DIR=<thư mục tạm>` ngay trên chính lệnh đó; test cài đặt luôn bật `TDQ_KHONG_CHAM_MAY=1`.
4. QC FAIL → thêm task sửa gọn `QCn.x` vào mục QC của file này (không cần duyệt lại), lặp tối đa 3 vòng.
5. Không commit/push cho đến khi người dùng yêu cầu.
6. Tuân thủ 6 mã cấm cơ học (`ANTI-1` đến `ANTI-6`), hàm `<= 50` dòng (`cyc <= 10`, `cog <= 15`), log `TDQ_LOG=1/0`, và giữ 100% fallback Python.

## Thiết kế Trước vs Sau

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Hook Antigravity & Claude Code | AGY qua `node tdq_hook_launcher.mjs` (+62 ms), 19 `DelegatePython`, 14–15 Regex lạnh; Claude Code 17 Python hooks (3×/Bash = 374 ms) | AGY gọi thẳng binary cục bộ (~7–15 ms), Zero-Regex-Waste + `InvocationContext`, RTK/read/lsp/subagent/Stop trong Rust; Claude Code qua `--host claude` + fallback Python |
| Tầng CLI Python & Đóng gói 4 OS | `tdq_timing` 23,7s (`timing.jsonl` 57 MB), `tdq_state` shadow walk 100 ms, `i18n_check` 635 ms, `tdq_test` 2,69s; CI lệch 9 commit, `main` 0 binary | `tdq_timing` < 0,5s (`timing.jsonl` < 1 MB), 8 lệnh `cli` Rust + Python shim, `tdq_test` AST cache, `tdq_meta_gate` gom git; CI 4 OS khóa version + `main` đóng gói `bin/` |

*Đối chiếu sơ đồ kiến trúc:* Tham chiếu Archify BA preview đã duyệt tại `docs/tdq/spec/2026-11-28-1257-toi-uu-rust-va-he-thong-tdq-preview.html` và manifest `docs/tdq/spec/2026-11-28-1257-toi-uu-rust-va-he-thong-tdq-preview.manifest.json` (`status=current`). Mọi task P1–P4 ánh xạ 1-1 tới 7 module `M1`–`M7` ở Spec §2b và 6 đầu ra ở Spec §2.

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)

- Ngôn ngữ: English comments/CLI strings · `utf8_io` · `TDQ_LOG=0` tắt log · `TDQ_RUST_CLI=0` / `TDQ_HOOK_ENGINE=python` tắt nhánh Rust · giữ đủ 23/23 `all_agy_codes` · `schema_version=6` · chỉ `tdq_state.py` ghi `state.json`.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `compact_timing_jsonl(path)` | `scripts/tdq_timing.py` (`T1.1`) | `tests/test_timing.py`, `docs/tdq/timing.jsonl` |
| `resolve_rust_cli_binary`, `try_run_rust_cli` | `scripts/tdq_rust_cli.py` (`T1.4`) | `T3.1` (8 Python CLI shims) |
| `smoke_test_rust_binary(bin_path)` | `install.py`, `tools/install_agy_plugin.py` (`T1.3`) | `scripts/tdq_setup.py`, `T3.3` |
| `InvocationContext`, `ParsedCommand` | `hooks/rust/tdq-dispatch/src/{storage,command_parser}.rs` (`T2.1`) | `T2.2`, `T2.3` |
| `HookDecision::to_claude_json` (`--host claude`) | `hooks/rust/tdq-dispatch/src/protocol.rs` (`T2.2`) | `T3.2` (`hooks/hooks.json`, launcher) |
| `dispatch_cli(args, workspace_root)` | `hooks/rust/tdq-dispatch/src/cli/mod.rs` (`T2.3`) | `T3.1`, `T4.1` |
| `verify_binary_version` (`--allow-host-only-skew`) | `tools/build_agy_plugin.py` (`T3.3`) | `T4.1`, `.github/workflows/build-rust-hooks.yml` |

## P1 — Nhóm 1 (Giỏ 0): Vá lỗi Python, nén `timing.jsonl`, gỡ Node launcher & tạo shim

- [x] **T1.1** (e18m) Vá 4 lỗi thuật toán `tdq_transcript`/`tdq_transcript_cache`/`tdq_timing` & nén `docs/tdq/timing.jsonl` về dưới 1 MB — Test: `py -3 -X utf8 -m pytest tests/test_transcript.py tests/test_transcript_cache.py tests/test_timing.py -q`
  - Req: `Spec §1, §2 #1, §3c Bước 1, §6 Q1` · Ngoài phạm vi: `GIỮ NGUYÊN` lược đồ bảng hiển thị `tdq_timing.py show` và 202 chỉ số thời gian lịch sử
  - Chạm: `scripts/tdq_transcript.py`, `scripts/tdq_transcript_cache.py`, `scripts/tdq_timing.py`, `docs/tdq/timing.jsonl`, `tests/test_transcript.py`, `tests/test_transcript_cache.py`, `tests/test_timing.py`
  - Cần: `Không`
  - Giao tiếp: Consumes: `docs/tdq/timing.jsonl`, kho transcript AGY/Claude/Codex | Produces: `compact_timing_jsonl(path) -> dict[str, int]`, bản vá lọc `mtime` + `_projects` AGY + `cache=off` fast-path
  - Neo & Công cụ: Edit trên `scripts/tdq_transcript.py` tại `_agy_directories`/`_read_metadata`/`_parse_selected_snapshot`, `scripts/tdq_transcript_cache.py` tại `read`, `scripts/tdq_timing.py` tại `tong_hop`/`da_dong_so`
  - Trước → Sau: `tdq_timing.py show` 23,68s + `timing.jsonl` 57 MB + 12.848 dòng log miss → `< 1000 ms`, `timing.jsonl < 1 MB` (vẫn đủ 202 bản ghi), 0 spam log khi `cache=off`
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq_timing.py show` với `cache=off`, HỆ THỐNG PHẢI lọc tệp theo `mtime >= started_at - 60s`, không băm SHA-256 khi `directory is None`, không ghi mảng nguồn bị loại vào `timing.jsonl`, và hoàn tất `< 1000 ms`
  - Logic cốt lõi:
    - Lọc `stat.st_mtime >= started_epoch - 60` trong `_walk_jsonl` trước khi mở tệp; trích `workspace_root`/`cwd` của `AGY_TYPES` vào `_projects` và bỏ `_decode_double_json` thừa ở dòng 600.
    - Trong `TranscriptCache.read`: khi `self.directory is None` gọi thẳng parser không đọc toàn bộ byte hay băm SHA-256 hay in log `miss`.
    - Trong `tdq_timing.py`: lưu `rejected_counts` thay cho mảng `sources` bị loại; thêm `compact_timing_jsonl` và nén `docs/tdq/timing.jsonl` hiện tại.
  - Ca góc hiểm & Assert: Tệp JSONL có dòng hỏng, `started_at` null, tệp 0 byte · `assert compacted_size < 1_048_576 and line_count == old_line_count`

- [x] **T1.2** (e16m) Tối ưu Python cốt lõi: bỏ `find_shadow_states` khỏi nhánh đọc `tdq_state`, ASCII pre-check `i18n_check`, cache AST `tdq_test`, gom `git` ở `tdq_meta_gate` — Test: `py -3 -X utf8 -m pytest tests/test_state.py tests/test_i18n_check.py tests/test_tdq_test.py tests/test_meta_gate.py -q`
  - Req: `Spec §1, §2 #2, §3c Bước 1, §6 Q2` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ nhánh ghi `tdq_state.py` (`init`/`set`/`approve`/`pause`) và định dạng 1 dòng PASS/FAIL của `tdq_meta_gate.py`
  - Chạm: `scripts/tdq_state.py`, `scripts/i18n_check.py`, `scripts/tdq_test.py`, `scripts/tdq_meta_gate.py`, `tests/test_state.py`, `tests/test_i18n_check.py`, `tests/test_tdq_test.py`, `tests/test_meta_gate.py`
  - Cần: `Không`
  - Giao tiếp: Consumes: `docs/tdq/state.json`, cây `scripts/`/`tests/` | Produces: `tdq_state` nhánh đọc 0 shadow walk, `i18n_check` pre-check `isascii()`, `.tdq-ast-cache.json` trong `tdq_test`, `tdq_meta_gate` bỏ gọi git thừa
  - Neo & Công cụ: Edit trên `scripts/tdq_state.py` tại `cli()`, `scripts/i18n_check.py` tại `python_line_kinds()`, `scripts/tdq_test.py` tại `ban_kinh`, `scripts/tdq_meta_gate.py` tại `_git_changed_files`/`_check_co_authored_by`
  - Trước → Sau: `tdq_state get` 205,7 ms (shadow walk 100 ms), `i18n_check` 635 ms, `tdq_test` radius 2,69s, `tdq_meta_gate` 3 lệnh git → 0 shadow walk ở đọc, bỏ tokenize 54 file ASCII, cache AST theo `(mtime_ns, size)`, gom git tối thiểu
  - Tiêu chí chấp nhận (EARS): KHI gọi `tdq_state.py get`/`next`, HỆ THỐNG PHẢI không gọi `find_shadow_states`; KHI gọi `tdq_test` lần 2 trên file không đổi, HỆ THỐNG PHẢI dùng cache AST hợp lệ; mọi unit test liên quan PASS
  - Logic cốt lõi:
    - Tách tập `READ_ONLY_CMDS = {"get", "next", "modes", "lech"}` trong `tdq_state.cli()` để bỏ qua `find_shadow_states(root)`.
    - Trong `i18n_check.py`: kiểm `text.isascii()` trước `tokenize.generate_tokens` cho tệp `.py`.
    - Trong `tdq_test.py`: lưu cache đồ thị import/AST vào `docs/tdq/cache/ast-index.json` khóa theo `(rel, mtime_ns, size)` và kiểm cache invalidation khi đổi file.
    - Trong `tdq_meta_gate.py`: bỏ gọi `git diff` thừa khi `nhanh_goc` không đổi và tránh spawn `git log` khi không ở repo git hoặc không truyền commit mới.
  - Ca góc hiểm & Assert: Cache AST bị hỏng JSON (tự rebuild an toàn), tệp `.py` có ký tự tiếng Việt trong comment (không bị `isascii()` bỏ sót) · `assert calls_find_shadow == 0` trên `get`

- [x] **T1.3** (e14m) Chuyên biệt hóa `hooks.json` bỏ `node tdq_hook_launcher.mjs` tại install/setup sau `smoke_test_rust_binary` & dọn tệp `.lock`/`.tmp` rác cũ trong `docs/tdq/` — Test: `py -3 -X utf8 -m pytest tests/test_agy_launchers.py tests/test_agy_host_setup.py -q`
  - Req: `Spec §1, §2 #3, §2 #6, §3c Bước 2, §6 Q2–Q3` · Ngoài phạm vi: `GIỮ NGUYÊN` `plugins/tdq-workflow-agy/hooks.json` trong git vẫn dùng `node scripts/tdq_hook_launcher.mjs` để gói phân phối portable chạy được trên mọi OS
  - Chạm: `install.py`, `tools/install_agy_plugin.py`, `scripts/tdq_setup.py`, `tests/test_agy_launchers.py`, `tests/test_agy_host_setup.py`
  - Cần: `Không`
  - Giao tiếp: Consumes: bản cài cục bộ `hooks.json` và `bin/tdq-dispatch(.exe)` | Produces: `smoke_test_rust_binary(bin_path) -> bool`, viết lại `hooks.json` cục bộ gọi thẳng binary khi smoke-test PASS
  - Neo & Công cụ: Edit trên `install.py` tại `_adjust_hooks_for_platform`, `tools/install_agy_plugin.py` tại `_ensure_binary_executable_and_hooks`, `scripts/tdq_setup.py`
  - Trước → Sau: Trình cài đặt giữ nguyên bọc Node (+62 ms mọi hook) kể cả khi đã có binary bản địa → Smoke-test binary (`--event PostInvocation` với `{}` → `rc==0`, `{}`) thành công thì viết thẳng `bin\tdq-dispatch.exe` / `./bin/tdq-dispatch`, lỗi thì giữ Node/Python fallback
  - Tiêu chí chấp nhận (EARS): KHI binary bản địa vượt qua `smoke_test_rust_binary`, HỆ THỐNG PHẢI viết lại `hooks.json` đích sang gọi trực tiếp binary; KHI binary lỗi/thiếu, HỆ THỐNG PHẢI giữ fallback Node/Python an toàn; `TDQ_KHONG_CHAM_MAY=1` không chạm máy thật
  - Logic cốt lõi:
    - Cài đặt `smoke_test_rust_binary(bin_path)` chạy timeout 3s (bỏ qua spawn khi `TDQ_KHONG_CHAM_MAY=1` trừ khi truyền rõ binary thật trong `tmp_path`), kiểm `rc == 0` và stdout JSON `{}`.
    - Khi PASS: thay `"node scripts/tdq_hook_launcher.mjs --event"` bằng `"bin\\tdq-dispatch.exe --event"` (Windows) hoặc `"./bin/tdq-dispatch --event"` (POSIX).
    - Dọn các tệp `.lock` và `.tmp.*` mồ côi cũ ở các thư mục artifact/report đã đóng trong `docs/tdq/` (không đụng request đang mở).
  - Ca góc hiểm & Assert: Binary hỏng trả exit 1 hoặc sai kiến trúc (giữ fallback Node/Python); Windows `CREATE_NO_WINDOW` · `assert "bin\\tdq-dispatch.exe --event" in rendered_hooks`

- [x] **T1.4** (e15m) Tạo module Python shim dùng chung `scripts/tdq_rust_cli.py` có `TDQ_LOG=1/0`, `TDQ_RUST_CLI=0`, đối chiếu version binary — Test: `py -3 -X utf8 -m pytest tests/test_tdq_rust_cli.py -q`
  - Req: `Spec §2 #2, §3c Contract Signatures, §4 Log service, §5 Ràng buộc` · Ngoài phạm vi: `GIỮ NGUYÊN` bất biến `scripts/` không import `hooks/`
  - Chạm: `scripts/tdq_rust_cli.py`, `tests/test_tdq_rust_cli.py`
  - Cần: `Không`
  - Giao tiếp: Consumes: `bin/tdq-dispatch*`, `plugins/tdq-workflow-agy/bin/tdq-dispatch*`, `TDQ_RUST_CLI`, `TDQ_LOG` | Produces: `resolve_rust_cli_binary`, `try_run_rust_cli` trong `scripts/tdq_rust_cli.py`
  - Neo & Công cụ: tạo mới `scripts/tdq_rust_cli.py` và tạo mới `tests/test_tdq_rust_cli.py` bằng `write_file`
  - Trước → Sau: Chưa có lớp điều phối Python → Rust CLI thống nhất → Có 1 module shim duy nhất tự định vị binary theo OS/arch, kiểm version, xử lý mã thoát `20` (rơi về Python), log ISO-8601 tắt được qua `TDQ_LOG=0`
  - Tiêu chí chấp nhận (EARS): KHI `TDQ_RUST_CLI=0` hoặc binary thiếu/lệch version/trả mã `20`, `try_run_rust_cli` PHẢI trả `None` để caller chạy Python gốc; KHI binary hợp lệ trả `rc in (0, 1)`, PHẢI trả `(rc, stdout, stderr)` nguyên vẹn
  - Logic cốt lõi:
    - Tra cứu binary theo thứ tự: `TDQ_RUST_BIN` → `<repo>/bin/<target>` → `<repo>/plugins/tdq-workflow-agy/bin/<target>` → `<repo>/hooks/rust/tdq-dispatch/target/release/<bin>`.
    - Lưu cache kiểm tra `--version` trong phiên; mã thoát `20` từ Rust mang nghĩa "delegate back to Python" (ví dụ `schema_version != 6`).
    - Ghi log ISO-8601 ra `stderr` khi `TDQ_LOG != "0"` và im lặng hoàn toàn khi `TDQ_LOG=0`.
  - Ca góc hiểm & Assert: Binary bị lỗi OSError/timeout, `TDQ_LOG=0` im lặng tuyệt đối, Windows `CREATE_NO_WINDOW` · `assert try_run_rust_cli("state-get", ["phase"]) is None` khi `TDQ_RUST_CLI=0`

**Xong P1 khi**: Cả 4 task `T1.1`–`T1.4` đều `[x]`, `docs/tdq/timing.jsonl < 1 MB`, `tdq_timing.py show < 1000 ms`, toàn bộ test P1 xanh.

## P2 — Nhóm 2 (Rust Core & Hooks): Tối ưu nội bộ, port cold-path & 8 lệnh CLI multi-call

- [x] **T2.1** (e25m) Tối ưu nội bộ `tdq-dispatch`: Zero-Regex-Waste, `ParsedCommand` 1-pass, `InvocationContext`, `build.rs`/`--version`, dọn mã chết `session_start.rs`, lọc WindowsApps stub — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`
  - Req: `Spec §1 Nhóm 2 & 3, §2 #4, §3c Bước 2–3, §6 Q3` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ 23 mã AGY và hành vi chặn bảo mật của `command_parser`
  - Chạm: `hooks/rust/tdq-dispatch/Cargo.toml`, `hooks/rust/tdq-dispatch/Cargo.lock`, `hooks/rust/tdq-dispatch/build.rs`, `hooks/rust/tdq-dispatch/src/lib.rs`, `hooks/rust/tdq-dispatch/src/main.rs`, `hooks/rust/tdq-dispatch/src/command_parser.rs`, `hooks/rust/tdq-dispatch/src/storage.rs`, `hooks/rust/tdq-dispatch/src/lock.rs`, `hooks/rust/tdq-dispatch/src/events/mod.rs`, `hooks/rust/tdq-dispatch/src/events/session_start.rs`, `hooks/rust/tdq-dispatch/src/events/user_prompt_submit.rs`
  - Cần: `Không`
  - Giao tiếp: Consumes: `Cargo.toml` hiện hành | Produces: `InvocationContext`, `ParsedCommand`, `tdq-dispatch --version`, thêm `lexopt` + `ignore` vào `Cargo.toml`/`Cargo.lock`, xóa `session_start.rs`
  - Neo & Công cụ: Edit trên `Cargo.toml`, `command_parser.rs`, `storage.rs`, `main.rs`, `user_prompt_submit.rs`; tạo mới `hooks/rust/tdq-dispatch/build.rs` bằng Write; xóa mã chết `session_start.rs`
  - Trước → Sau: `run_command` nội bộ `7,2–8,0 ms` (14–15 Unicode Regex lạnh, 9–10× `strip_powershell_herestrings`, 4× đọc `state.json`, `reset_stop_streak` ghi mọi lượt) → nội bộ `< 2,0 ms`, có `--version`, bỏ mã chết `session_start.rs`
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq-dispatch --version`, HỆ THỐNG PHẢI in chuỗi version + git hash và exit 0; KHI chạy `run_command("echo hi")`, HỆ THỐNG PHẢI chỉ phân tích 1 lượt, 0 biên dịch regex không cần thiết, toàn bộ unit test Rust PASS
  - Logic cốt lõi:
    - Thêm `build.rs` xuất `TDQ_GIT_SHA` & `TDQ_BUILD_VERSION`; thêm `lexopt` và `ignore` vào `Cargo.toml` (khóa `Cargo.lock`).
    - Áp byte-prefix guard (ASCII case-insensitive) + `(?-u)` cho 34/39 regex ASCII; xây `ParsedCommand` 1-pass; thêm `InvocationContext` cache `state.json`/`config.json` 1 lần đọc; bỏ `reset_stop_streak` khi tệp chưa tồn tại hoặc `count == 0`; thêm `if git_root.is_some() { break; }` trong `find_project_ancestor`; lọc bỏ WindowsApps stub trong `execute_python_fallback`.
    - Gỡ `pub mod session_start;` và xóa tệp chết `src/events/session_start.rs`.
  - Ca góc hiểm & Assert: Lệnh có chữ hoa (`GRAPHIFY`, `PowerShell -EncodedCommand`, `CMD /C`) vẫn bị bắt đúng 100% không âm tính giả · `cargo test --locked` PASS 100%

- [x] **T2.2** (e28m) Port các nhánh `DelegatePython` nóng vào `tdq-dispatch` (RTK `command_gate`, `read_gate` > 2 KB + overlap 70%, `PostToolUse` subagent, `subagent_dispatch_gate`, `lsp_gate`, `pre_tool_use:1504`, `Stop` active, `search_gate` fast-path, leader `in_docs`) & thêm `--host claude` serializer — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`
  - Req: `Spec §1 Nhóm 2, §2 #4–#5, §3c Bước 3, §6 Q4–Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` 8 nhánh lạnh tần suất thấp (`SessionStart`, `SubagentStop`, `PreInvocation` mới/setup/compact, subagent `Stop`) vẫn trả `DelegatePython`
  - Chạm: `hooks/rust/tdq-dispatch/src/protocol.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs`, `hooks/rust/tdq-dispatch/src/events/stop_streak.rs`, `hooks/rust/tdq-dispatch/src/events/pre_invocation.rs`, `hooks/rust/tdq-dispatch/src/main.rs`, `tests/test_rust_dispatch_parity.py`
  - Cần: `T2.1`
  - Giao tiếp: Consumes: `InvocationContext`, `ParsedCommand` (`T2.1`) | Produces: `HookDecision::to_claude_json(event_name)`, cờ `--host claude|agy`, 9 nhánh hot-path Rust mới
  - Neo & Công cụ: Edit trên `protocol.rs`, `pre_tool_use.rs`, `post_tool_use.rs`, `stop_streak.rs`, `main.rs`, `tests/test_rust_dispatch_parity.py`
  - Trước → Sau: `git status` RTK rơi cold 198,8 ms, `read_file` > 2 KB rơi cold 95,8 ms, `PostToolUse` subagent rơi cold 106 ms, `Stop` active rơi cold 95 ms, `protocol.rs` chỉ xuất AGY → Chạy hot thuần Rust, hỗ trợ `--host claude` (`hookSpecificOutput`)
  - Tiêu chí chấp nhận (EARS): KHI chạy `PreToolUse` với `git status` (RTK bật), `read_file` > 2 KB, `PostToolUse` subagent, `lsp_gate`, `Stop` active, HỆ THỐNG PHẢI xử lý `route=hot` khớp 100% hành vi Python; KHI truyền `--host claude`, PHẢI xuất JSON `hookSpecificOutput` hợp lệ
  - Logic cốt lõi:
    - Tách RTK fast-path khỏi `needs_python_command_gate`: chỉ delegate Python khi là lệnh tìm kiếm `grep`/`rg`/`findstr`; gọi `rtk rewrite` trực tiếp từ Rust khi `TDQ_RTK != "0"` và binary `rtk` sẵn sàng.
    - Port `read_gate` (> 2 KB + ghi `.tdq-read.jsonl` + phát hiện trùng dải >= 70% kể cả `has_range`), `PostToolUse` subagent (`_handle_spawn_event`), `subagent_dispatch_gate`, `lsp_gate` (`blast_radius` + kiểm `.tdq-lsp-module.json`), `pre_tool_use:1504` (`[TDQ:TEAM]`), nối `evaluate_open_plan_stop` trong `stop_streak.rs`, fast-path `search_gate` khi `.tdq-search.jsonl` đã có tầng khái niệm trong cửa sổ 10, và bypass `in_docs` cho leader.
    - Thêm `HostKind::{Agy, Claude}` và `HookDecision::to_claude_json(&self, event_name: &str)` trong `protocol.rs` (giữ hành vi remind của `AskUserQuestion` và `decision: block` của `Stop`).
  - Ca góc hiểm & Assert: `rtk` không có trên máy (fail-open cho phép lệnh chạy), `stop_hook_active=true` (tránh lặp vô hạn), chuỗi nối `git status && rm -rf /` vẫn bị chặn `[TDQ:GIT]` · `cargo test --locked` PASS

- [x] **T2.3** (e25m) Bổ sung nhánh multi-call `hooks/rust/tdq-dispatch/src/cli/` cho 8 lệnh CLI nóng (`state-get`, `state-next`, `mcp-policy`, `domains-route`, `i18n-check`, `token-budget`, `ccr`, `archify-hash`) — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`
  - Req: `Spec §1 Nhóm 2, §2 #4, §3c Contract Signatures, §5 Đơn chủ ghi state.json, §6 Q4` · Ngoài phạm vi: `GIỮ NGUYÊN` cấm Rust ghi `docs/tdq/state.json` (mọi lệnh `state-*` chỉ đọc 100%)
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/mod.rs`, `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/scanners.rs`, `hooks/rust/tdq-dispatch/src/cli/ccr_hash.rs`, `hooks/rust/tdq-dispatch/src/lib.rs`, `hooks/rust/tdq-dispatch/src/main.rs`
  - Cần: `T2.2`
  - Giao tiếp: Consumes: `storage.rs`, `lock.rs`, `lexopt`, `ignore`, `memchr`, `sha2` | Produces: `dispatch_cli(args, workspace_root) -> i32` xử lý `tdq-dispatch cli <subcmd>`
  - Neo & Công cụ: tạo mới `hooks/rust/tdq-dispatch/src/cli/mod.rs`, `state_cmd.rs`, `scanners.rs`, `ccr_hash.rs` bằng `write_file`; nối `pub mod cli;` vào `lib.rs` và `main.rs`
  - Trước → Sau: `tdq-dispatch` chỉ xử lý `--event <Event>` → Nhận thêm `cli <subcmd>` tái sử dụng chung `storage`/`lock`/`sha2`/`regex`/`memchr`/`ignore` trong cùng 1 binary
  - Tiêu chí chấp nhận (EARS): KHI gọi `tdq-dispatch cli <subcmd>` với 8 lệnh nóng, HỆ THỐNG PHẢI trả stdout/exit code khớp 100% đặc tả Python; KHI `state.json` có `schema_version != 6` hoặc JSON hỏng, `state-get`/`state-next` PHẢI trả exit `20` để shim rơi về Python
  - Logic cốt lõi:
    - `state_cmd.rs`: `state-get <key>` và `state-next` chỉ đọc `schema_version == 6`; thiếu khóa/khác schema trả exit `20` (fail-safe).
    - `scanners.rs`: `mcp-policy`, `domains-route` (tái dùng dữ liệu nhúng), `i18n-check` (dùng `ignore` + `memchr` kiểm byte > 127 + bỏ qua `i18n-allow`), `token-budget` (đếm dòng/ký tự chuẩn).
    - `ccr_hash.rs`: `ccr` (`summarize`/`retrieve` dùng `sha2` + `ccr_secret_rules` giữ `.raw` lossless) và `archify-hash` (băm SHA-256 danh sách tệp/thư mục nguồn cho `check_manifest`).
  - Ca góc hiểm & Assert: Tệp nhị phân / UTF-8 lỗi trong `i18n-check`, tệp CCR rỗng hoặc có khóa bí mật, `TDQ_LOG=0` tắt log stderr · `cargo test --locked` PASS toàn bộ unit test `cli::*`

**Xong P2 khi**: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked` và `cargo clippy` đều PASS 0 cảnh báo/lỗi, mã chết `session_start.rs` đã gỡ.

## P3 — Nối Python Shims, Dual-Host Claude Code & CI 4 OS / Đóng gói `main`

- [x] **T3.1** (e16m) Gắn Python shim `tdq_rust_cli` vào 8 CLI (`tdq_state` `get`/`next`, `mcp_policy`, `tdq_domains`, `i18n_check`, `token_budget`, `tdq_ccr`, `archify_artifacts`) và kiểm đối xứng với `TDQ_RUST_CLI=0` — Test: `py -3 -X utf8 -m pytest tests/test_tdq_rust_cli.py tests/test_state.py tests/test_mcp_policy.py tests/test_tdq_domains.py tests/test_i18n_check.py tests/test_token_budget.py tests/test_tdq_ccr.py tests/test_archify_artifacts.py -q`
  - Req: `Spec §1 Nhóm 2, §2 #2, §3c Bước 3, §6 Q4` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ 13 script giữ lại ở Python và không sửa văn bản trong `skills/`
  - Chạm: `scripts/tdq_state.py`, `scripts/mcp_policy.py`, `scripts/tdq_domains.py`, `scripts/i18n_check.py`, `scripts/token_budget.py`, `scripts/tdq_ccr.py`, `scripts/archify_artifacts.py`, `tests/test_tdq_rust_cli.py`
  - Cần: `T1.2, T1.4, T2.3`
  - Giao tiếp: Consumes: `scripts/tdq_rust_cli.py` (`T1.4`), `tdq-dispatch cli <subcmd>` (`T2.3`) | Produces: Ủy quyền minh bạch Rust với fallback Python 100% qua `TDQ_RUST_CLI=0`
  - Neo & Công cụ: Edit vào entrypoint CLI của 7 script trên và bổ sung test đối xứng vào `tests/test_tdq_rust_cli.py`
  - Trước → Sau: 7 script chạy 100% Python thuần → Khi có binary khớp version, tự ủy quyền sang `tdq-dispatch cli <subcmd>`; khi `TDQ_RUST_CLI=0` hoặc binary trả mã `20`/thiếu, chạy nguyên Python gốc
  - Tiêu chí chấp nhận (EARS): KHI chạy cùng bộ đầu vào với `TDQ_RUST_CLI=1` và `TDQ_RUST_CLI=0`, HỆ THỐNG PHẢI trả kết quả stdout và exit code tương đương nhau trên cả 7 script
  - Logic cốt lõi:
    - Chèn nhánh `try_run_rust_cli(...)` gọn 5–8 dòng ở điểm vào `cli()`/`main()` của từng script (riêng `tdq_state.py` chỉ cho `get`/`next`; `archify_artifacts.py` cho `source_fingerprint`/`check_manifest` hash).
    - Không import `hooks/` ở bất kỳ script nào (giữ bất biến `docs/kien-truc.md:21`).
  - Ca góc hiểm & Assert: Tham số cờ lạ chưa có ở bản Rust → Rust trả exit `20` để Python tự xử lý liền mạch · `assert out_rust == out_python`

- [x] **T3.2** (e16m) Nối host Claude Code (`hooks/hooks.json` + `scripts/tdq_claude_hook_launcher.mjs`) qua `tdq-dispatch --host claude` kèm fallback 100% Python — Test: `py -3 -X utf8 -m pytest tests/test_claude_rust_hooks.py -q`
  - Req: `Spec §1 Nhóm 2, §2 #5, §3c Bước 3, §6 Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ script gốc trong `hooks/scripts/*.py` làm fallback an toàn 100%
  - Chạm: `hooks/hooks.json`, `scripts/tdq_claude_hook_launcher.mjs`, `tests/test_claude_rust_hooks.py`
  - Cần: `T2.2`
  - Giao tiếp: Consumes: `bin/tdq-dispatch* --host claude`, `hooks/scripts/*.py` | Produces: `scripts/tdq_claude_hook_launcher.mjs`, `hooks/hooks.json` hợp nhất matcher dùng Rust với fallback Python
  - Neo & Công cụ: tạo mới `scripts/tdq_claude_hook_launcher.mjs` và tạo mới `tests/test_claude_rust_hooks.py` bằng `write_file`; `edit_file` cập nhật `hooks/hooks.json`
  - Trước → Sau: `hooks/hooks.json` có 17 lệnh Python shell `||` (mỗi `Bash`/`LSP` sinh 3 Python = 276–374 ms) → Gọi qua `tdq_claude_hook_launcher.mjs` → `bin/tdq-dispatch --host claude` (1 binary ~15 ms) và tự rơi về đúng script Python gốc khi thiếu binary hoặc `TDQ_HOOK_ENGINE=python`
  - Tiêu chí chấp nhận (EARS): KHI chạy payload Claude Code (`PreToolUse`, `PostToolUse`, `Stop`) qua launcher với binary sẵn có, HỆ THỐNG PHẢI trả JSON `hookSpecificOutput`/`decision` chuẩn từ Rust; KHI đặt `TDQ_HOOK_ENGINE=python` hoặc xóa binary, PHẢI tự rơi về `hooks/scripts/*.py` cho kết quả tương đương
  - Logic cốt lõi:
    - `tdq_claude_hook_launcher.mjs` chọn binary theo `platform:arch` trong `${CLAUDE_PLUGIN_ROOT}/bin/`, gọi `tdq-dispatch --host claude --event <Event>`, hoặc rơi thẳng về script Python tương ứng (bỏ WindowsApps stub), hỗ trợ `TDQ_LOG=1/0`.
    - Gộp các matcher trùng `PreToolUse` (`Bash|PowerShell` + `Grep` + `Edit|Write...` + `Read` + `mcp__*` + `AskUserQuestion` + `Task|Agent...`) trong `hooks/hooks.json` để mỗi tool call chỉ tạo đúng 1 tiến trình hook.
  - Ca góc hiểm & Assert: Thiếu `node` trên máy đích (chuỗi fallback `|| python3 ... || py -3 ...` trong `hooks/hooks.json` vẫn giữ đường sống Python), `SessionStart`/`UserPromptSubmit` giữ hành vi text stdout chuẩn · `pytest tests/test_claude_rust_hooks.py` PASS

- [x] **T3.3** (e18m) Nâng cấp CI 4 OS (`.github/workflows/build-rust-hooks.yml`), kiểm khớp version binary ở `tools/build_agy_plugin.py` & mở ngân sách đóng gói `bin/` cho nhánh `main` — Test: `py -3 -X utf8 -m pytest tests/test_build_portable.py tests/test_agy_plugin_validate.py -q`
  - Req: `Spec §1 Nhóm 1 & 2, §2 #5–#6, §3c Bước 2, §6 Q5–Q6` · Ngoài phạm vi: `GIỮ NGUYÊN` cơ chế không đẩy nhánh tự động và kiểm tra lộ đường dẫn cục bộ `_LEAKED_PATH_NEEDLES`
  - Chạm: `.github/workflows/build-rust-hooks.yml`, `tools/build_agy_plugin.py`, `scripts/build_portable.py`, `tests/test_build_portable.py`, `tests/test_agy_plugin_validate.py`
  - Cần: `T1.3, T2.3, T3.2`
  - Giao tiếp: Consumes: `tdq-dispatch --version` (`T2.1`), `scripts/tdq_claude_hook_launcher.mjs` (`T3.2`) | Produces: `verify_binary_version` strict + `--allow-host-only-skew`, CI 4 OS + cache + `pytest` parity, nhánh `main` hỗ trợ `bin/`
  - Neo & Công cụ: Edit trên `.github/workflows/build-rust-hooks.yml`, `tools/build_agy_plugin.py`, `scripts/build_portable.py`, `tests/test_build_portable.py`, `tests/test_agy_plugin_validate.py`
  - Trước → Sau: CI thiếu cache & thiếu `pytest` parity; `build_agy_plugin.py` chỉ kiểm 4 byte magic dẫn tới lệch 9 commit; `main` lọc bỏ `bin/` và chạm trần `161/161` → CI đủ 4 target + cache + `pytest` parity; strict version lock 4/4 OS (+ `--allow-host-only-skew` dev cục bộ); `main` đóng gói minh bạch `bin/` + `tdq_rust_cli.py` + `tdq_claude_hook_launcher.mjs`
  - Tiêu chí chấp nhận (EARS): KHI chạy `build_agy_plugin.py` chế độ strict gặp binary lệch version hoặc thiếu `darwin-x64`, HỆ THỐNG PHẢI từ chối (exit != 0); KHI chạy `--allow-host-only-skew`, PHẢI in cảnh báo rõ và cho phép build dev; `test_build_portable.py` và `test_agy_plugin_validate.py` PASS
  - Logic cốt lõi:
    - Nâng `.github/workflows/build-rust-hooks.yml`: thêm `Swatinem/rust-cache@v2`, thêm bước chạy `pytest tests/test_rust_dispatch_parity.py` trên artifact 3 OS, sinh `SHA256SUMS` + `bin-versions.json`.
    - Trong `tools/build_agy_plugin.py`: thêm `verify_binary_version` đối chiếu version binary host và bảng `bin-versions.json` cho các binary cross-OS; chuyển `tdq-dispatch-darwin-x64` vào bắt buộc ở chế độ strict.
    - Trong `scripts/build_portable.py` & `tests/test_build_portable.py`: cho phép thư mục `bin/` (chỉ các tên binary Rust đã phê duyệt với quyền `100755`) và cập nhật `APPROVED_RUNTIME_MODULES` cho `tdq_rust_cli.py` & `tdq_claude_hook_launcher.mjs`.
  - Ca góc hiểm & Assert: Tệp rác không hợp lệ đặt trong `bin/` bị bộ lọc release từ chối (fail-closed) · `pytest tests/test_build_portable.py tests/test_agy_plugin_validate.py` PASS

**Xong P3 khi**: Toàn bộ 3 task `T3.1`, `T3.2`, `T3.3` đều `[x]` và mọi test shim, Claude Code hook, portable `main` và AGY validate đều PASS.

## Cụm song song

Plan chia thành 5 đợt dựa trên đồ thị phụ thuộc `Cần:`:
- **Đợt 1 (5 task song song hoàn toàn trên 5 vùng file rời nhau):** `T1.1`, `T1.2`, `T1.3`, `T1.4`, `T2.1` (tối đa `TRAN_SONG_SONG=4` slot mỗi lượt).
- **Đợt 2 (sau `T2.1`):** `T2.2` (port cold-path Rust + `--host claude`).
- **Đợt 3 (sau `T2.2` — 2 task song song):** `T2.3` (`src/cli/*`) và `T3.2` (Claude Code `hooks/hooks.json` + launcher).
- **Đợt 4 (sau `T1.2, T1.3, T1.4, T2.3, T3.2` — 2 task song song):** `T3.1` (gắn 7 Python shims) và `T3.3` (CI 4 OS + `build_agy_plugin.py` + `build_portable.py`).
- **Đợt 5 (barrier build & xác minh cuối):** `T4.1` → `T4.2`.

## Luật file nóng (một file, nhiều task chạm)

Các tệp có từ 2 task chạm đã được tuần tự hóa hoàn toàn bằng cạnh `Cần:` (0 tranh chấp trong cùng đợt):
- `hooks/rust/tdq-dispatch/src/main.rs` & `lib.rs`: `T2.1` → `T2.2` → `T2.3`.
- `scripts/tdq_state.py`, `scripts/i18n_check.py`: `T1.2` → `T3.1`.
- `tests/test_tdq_rust_cli.py`: `T1.4` → `T3.1` → `T4.2`.
- `tests/test_rust_dispatch_parity.py`: `T2.2` → `T4.1`.
- `tests/test_claude_rust_hooks.py`: `T3.2` → `T4.2`.
- Ghi chú tiến độ T4.2: hoàn tất vá 5/5 bảo mật (2 High, 3 Medium) + 4/4 Low + fixture `test_setup_bundle_e2e.py` + tối ưu WMI `tdq_rust_cli.py`; build & test xanh 3/3 OS (`53/53` Rust test trên Windows/Linux/macOS `d1f31d8d`), `pytest` `62/62` PASS, và `tdq-security-reviewer` tái kiểm `Verdict: PASS (0 Critical, 0 High, 0 Medium) · CLEAN`.

## P4 — Build release, Log & Kiểm thử bắt buộc

- [x] **T4.1** (e15m) Biên dịch release `tdq-dispatch.exe` (và kiểm tra SSH build Mac/Linux nếu host khả dụng), chạy `tools/build_agy_plugin.py`, đồng bộ `bin/`, chạy Golden Parity 23 mã & benchmark độ trễ — Test: `py -3 -X utf8 -m pytest tests/test_rust_dispatch_parity.py tests/test_rust_latency_benchmark.py tests/test_agy_release_e2e.py -q`
  - Req: `Spec §2 #4–#6, §6 Q3–Q6` · Ngoài phạm vi: `GIỮ NGUYÊN` không tự ý `git push` hay thay đổi cấu hình SSH của người dùng
  - Chạm: `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`, `bin/tdq-dispatch.exe`, `tests/test_rust_latency_benchmark.py`, `tests/test_rust_dispatch_parity.py`
  - Cần: `T1.1, T3.1, T3.2, T3.3`
  - Giao tiếp: Consumes: mã nguồn hoàn thiện từ `P1`–`P3` | Produces: binary release `tdq-dispatch.exe` mới nhất (đồng bộ `bin/` & `plugins/tdq-workflow-agy/bin/`), kết quả đo benchmark Trước → Sau thật
  - Neo & Công cụ: Shell chạy `cargo build --release --locked`, `tools/build_agy_plugin.py --allow-host-only-skew`, đồng bộ `bin/tdq-dispatch.exe` (tạo mới `bin/tdq-dispatch.exe`), và chạy pytest parity + benchmark
  - Trước → Sau: Binary cũ chưa có tối ưu nội bộ và nhánh `cli` → Binary release mới xác minh thực đo `hot_direct <= 25 ms`, `hot_shell <= 32 ms`, `weighted_ms <= 40 ms`, nội bộ `run_command < 2 ms` và 23/23 Golden Parity xanh
  - Tiêu chí chấp nhận (EARS): KHI chạy `pytest tests/test_rust_dispatch_parity.py tests/test_rust_latency_benchmark.py tests/test_agy_release_e2e.py`, HỆ THỐNG PHẢI PASS 100% không lỗi và xác minh `tdq-dispatch.exe --version` khớp bản mới
  - Logic cốt lõi:
    - Chạy `cargo build --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --release --locked` và `cargo clippy --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --all-targets`.
    - Kiểm tra `~/.ssh/config` chỉ đọc xem có host Mac/Linux được cấu hình sẵn hay không; nếu có và kết nối được thì build & test bổ sung, nếu không có thì dùng `--allow-host-only-skew` và ghi rõ vào báo cáo.
    - Đồng bộ `tdq-dispatch.exe` sang `plugins/tdq-workflow-agy/bin/` và `bin/`, chạy lại benchmark Trước → Sau thật trên Windows.
  - Ca góc hiểm & Assert: Không để lộ đường dẫn tuyệt đối cá nhân trong gói AGY; kiểm chứng `agy_plugin_validate` PASS · `pytest` exit 0

- [x] **T4.2** (e10m) Xác minh Log service (`TDQ_LOG=1/0`), chạy `tdq-security-reviewer` rà soát độc lập diff Rust/hook & xác minh unit test từng thành phần — Test: `py -3 -X utf8 -m pytest tests/test_tdq_rust_cli.py tests/test_claude_rust_hooks.py tests/test_rust_lock_safety.py -q`
  - Req: `Spec §4 Yêu cầu bắt buộc, §6 Q6` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ hành vi sản phẩm khi không có phát hiện bảo mật
  - Chạm: `tests/test_tdq_rust_cli.py`, `tests/test_claude_rust_hooks.py`
  - Cần: `T4.1`
  - Giao tiếp: Consumes: Toàn bộ diff của nhánh `feature/toi-uu-rust-va-he-thong-tdq` | Produces: Xác minh `TDQ_LOG=1/0` và báo cáo rà soát bảo mật `tdq-security-reviewer` sạch lỗi Cao/Trung bình
  - Neo & Công cụ: Gọi subagent `tdq-security-reviewer` đọc diff Rust/Python/hook + chạy `pytest` kiểm `TDQ_LOG=1/0` và lock safety
  - Trước → Sau: Chưa kiểm chứng chéo `TDQ_LOG=0` và bảo mật độc lập → Mọi thành phần mới im lặng khi `TDQ_LOG=0`, có timestamp ISO khi `TDQ_LOG=1`, và 0 lỗ hổng mức Cao/Trung bình còn mở
  - Tiêu chí chấp nhận (EARS): KHI chạy mọi CLI/launcher mới với `TDQ_LOG=0`, `stderr` PHẢI rỗng; KHI `TDQ_LOG=1`, `stderr` PHẢI chứa timestamp ISO-8601; `tdq-security-reviewer` báo 0 lỗi Cao/Trung bình chưa vá
  - Logic cốt lõi:
    - Kiểm thử `TDQ_LOG=1` và `TDQ_LOG=0` trên `tdq_rust_cli.py`, `tdq-dispatch.exe cli`, `tdq_claude_hook_launcher.mjs`, `build_agy_plugin.py`.
    - Mời `tdq-security-reviewer` soi kỹ byte-prefix guards, RTK rewrite, `read_gate`, `lsp_gate`, `--host claude`, `build_portable.py` `bin/` whitelist; nếu có phát hiện mức Cao/Trung bình thì vá ngay ở vòng fix trước QC.
  - Ca góc hiểm & Assert: Không để lỗi bảo mật bypass shell/path traversal lọt qua byte-prefix guard · `pytest` exit 0

**Xong P4 khi**: `T4.1` và `T4.2` đều `[x]`, release binary + AGY plugin + `bin/` đồng bộ, log service xanh, và rà soát bảo mật sạch lỗi.

## QC vòng 1 (vá phát hiện từ `tron-bo`)

- [x] **QC1.1** Ủy quyền `DELEGATE_EXIT` (20) trong `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs` khi `phase` không thuộc `VALID_PHASES` (như `"diagram"` cũ cần Python tự nâng về `"spec"`), rebuild & đồng bộ binary 3 OS — Test: `py -3 -X utf8 -m pytest tests/test_state_phase.py -q`
- [x] **QC1.2** Cập nhật hợp đồng `hooks/hooks.json` mới (16 mục hợp nhất qua `tdq_claude_hook_launcher.mjs`), `README.md`, `compiled_rust_bin` ưu tiên binary sẵn có khi chạy song song, và fallback `python_fallback` ở `test_tdq_simulate_verify.py` — Test: `py -3 -X utf8 -m pytest tests/test_search_observe.py tests/test_subagent_start.py tests/test_docs_consistency.py tests/test_sua_da_nen_tang.py tests/test_bao_cao_da_nen_tang.py tests/test_tdq_rust_cli.py tests/test_tdq_simulate_verify.py -q`

## Definition of Done

Trỏ về §6 của spec (`muc_qc = full`). Mỗi dòng tương ứng 1 hạng mục Q1–Q6 kèm lệnh kiểm chứng thực tế:

- [x] Q1 Vá 4 lỗi `tdq_timing`/`tdq_transcript` (< 1000 ms) và nén `docs/tdq/timing.jsonl` (< 2 MB, đủ số dòng lịch sử) — `py -3 -X utf8 -m pytest tests/test_transcript.py tests/test_transcript_cache.py tests/test_timing.py -q` và đo trực tiếp `tdq_timing.py show` + kích thước `docs/tdq/timing.jsonl`
- [x] Q2 Tối ưu Python cốt lõi (`tdq_state`, `i18n_check`, `tdq_test`, `tdq_meta_gate`) & dọn rác `.lock`/`.tmp` — `py -3 -X utf8 -m pytest tests/test_state.py tests/test_i18n_check.py tests/test_tdq_test.py tests/test_meta_gate.py -q`
- [x] Q3 Gỡ lớp bọc Node tại cài đặt & đạt ngưỡng độ trễ `tdq-dispatch.exe` (`hot_direct <= 25 ms`, `hot_shell <= 32 ms`, `weighted_ms <= 40 ms`, nội bộ `run_command < 2 ms`) — `py -3 -X utf8 -m pytest tests/test_agy_launchers.py tests/test_agy_host_setup.py tests/test_rust_latency_benchmark.py -q`
- [x] Q4 Triệt tiêu cold-path nóng + mở rộng 8 lệnh `cli` multi-call & Python shim đồng nhất 100% với `TDQ_RUST_CLI=0` — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked` và `py -3 -X utf8 -m pytest tests/test_rust_dispatch_parity.py tests/test_tdq_rust_cli.py -q`
- [x] Q5 Kết nối Claude Code (`--host claude`) kèm fallback Python 100% & đóng gói `bin/` vào nhánh `main` — `py -3 -X utf8 -m pytest tests/test_claude_rust_hooks.py tests/test_build_portable.py -q`
- [x] Q6 Khóa CI 4 OS, strict version lock, log `TDQ_LOG=1/0`, bảo mật `tdq-security-reviewer`, `Auto Meta-Gate`, `smoke-e2e --changed` và trọn bộ `tdq_test.py tron-bo` PASS — `py -3 -X utf8 scripts/tdq_meta_gate.py` và `py -3 -X utf8 scripts/tdq_test.py smoke-e2e --changed` và `py -3 -X utf8 scripts/tdq_test.py tron-bo --workers auto --fresh --reuse off`
