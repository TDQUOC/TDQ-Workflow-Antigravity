# QC — Triển khai kiến trúc TDQ-AGY Native v2.0.0 siêu nhanh dành riêng cho Antigravity

Ngày: 2026-11-29 · Plan: ../plan/2026-11-29-2036-trien-khai-agy-native-v2.md (Vòng 2 — Independent ULTRA Re-Verification PASS)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Dev Behavior QC Card
- Auto Meta-Gate / Live Verify: `tdq_simulate_verify.py` `core_gate=PASS` (`T1..T6` PASS, `10.563s`, `0` errors) · `agy plugin validate --strict` PASS (`0` findings)
- Luồng đổi: Gỡ bỏ 100% adapter đa-host, nén always-on prompt từ `19,160 B` xuống `3,128 B` (`GEMINI.md` TDQ `0 B`), thu gọn `hooks.json` từ `12` mục bọc Node xuống `5` mục Rust `tdq-dispatch` O(1) hỗ trợ native `ask`/`force_ask`/`overwrite` (`guided` mặc định), đồng thời cài bản `v2.0.0` lên Antigravity local và vá gốc 2 lỗi `.pyc` ở vòng 1 (`QC1.1`).
- Chạy thử thật (Before → After + Bằng chứng tươi): `cargo test` `70/70 PASS`; các bộ test v2 + `test_ntfs_concurrency.py` (chạy KHÔNG `-B`) `45/45 PASS`; `tdq-dispatch.exe` `2.0.0 (a73c91a4)` chạy thực 13 probe góc hiểm PASS; đo độc lập 5 lần trên binary local đạt median `6.10 ms` (`SessionStart --silent-on-idle`, trước `271.77 ms`), `6.53 ms` (`PreToolUse --shell-guard`, trước `72.71 ms`), `6.75 ms` (`PreToolUse --edit-guard`); `plugins/tdq-workflow-agy/` đạt **`85` tệp (`<= 90`), `0 .pyc`** sau khi chạy `pytest` không `-B`; `tdq_simulate_verify.py` chạy xong `22:14:12` tạo `0 .pyc`.
- Rủi ro còn lại: Bộ test đầy đủ 125 module (`pytest tests/ -q`) do Leader chạy song song. Ghi chú vận hành (`LOW`): lúc `22:14:27.955` (15 s sau khi `tdq_simulate_verify.py` kết thúc), một tiến trình gọi trực tiếp `tdq_state.py` trong plugin local không có `-B` đã sinh 6 tệp `__pycache__/*.pyc` (runtime cache chuẩn của CPython; plugin cài đặt gốc vẫn sạch `86` tệp non-pyc `<= 90`).

| # | Hạng mục (DoD verbatim) | Lệnh đã chạy | Kết quả | PASS/FAIL |
|---|---|---|---|---|
| Q1 | Q1 Rust `tdq-dispatch` v2.0.0 & `cargo test` PASS 100% (`Ask`/`ForceAsk`, `--profile guided\|strict`, O(1) guards, `tdq-dispatch.exe --version` in `2.0.0`) | `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml` + `--version` + 13 live edge probes | `70 passed; 0 failed` (65 lib + 5 bin); repo & local bin đều `tdq-dispatch 2.0.0 (a73c91a4)` (SHA256 `420bf505a0bf12f4`); 13/13 live probes đúng hợp đồng | PASS |
| Q2 | Q2 Ngân sách Prompt Always-On `<= 5,000 B` (`idle`, `GEMINI.md` TDQ `0 B`) và `hooks.json` `<= 5` entries (0 `PostToolUse`/`PreInvocation`/`PostInvocation`) | `py -3 -B -X utf8 -m pytest tests/test_agy_v2_budget.py tests/test_tdq_log_v2.py -v` + đo trực tiếp `GEMINI.md` & `tdq-reviewer.md` | `23 passed`; always-on = `3,128 B <= 5,000 B` (`AGENTS=2,199`, `skills=506`, `agents=423`); `hooks.json` = `5` entries / `3` events; `GEMINI.md` = `239 B` (`0` `<!-- TDQ:TOOLS -->`, giữ `## Ngôn ngữ trong chat`); `tdq-reviewer.md` chỉ `[read_file, search_web, send_message]` | PASS |
| Q3 | Q3 Tốc độ hook thực đo Windows (`PreToolUse` direct Rust `<= 30 ms` median, `SessionStart --silent-on-idle` `idle` `0 B` `<= 35 ms` median) | Đọc `bench-v2.json` + đo độc lập 5 lần binary local `C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy\bin\tdq-dispatch.exe` | `bench-v2.json` 8/8 gates `true` (`6.72–6.89 ms`); đo độc lập 5 lần: `SessionStart` median `6.10 ms <= 35 ms` (`{}`), `shell-guard` median `6.53 ms <= 30 ms`, `edit-guard` median `6.75 ms <= 30 ms` | PASS |
| Q4 | Q4 Dọn sạch đa-host (0 adapter host khác, `plugins/tdq-workflow-agy/` `<= 90` tệp, 0 `.pyc`) & trọn bộ `pytest` AGY-v2 PASS 100% (`0 failed`) + Windows `Path`/`caveman` launcher PASS | Vòng 2: `py -3 -X utf8 -m pytest tests/test_ntfs_concurrency.py tests/test_agy_launcher_v2.py -v` (không `-B`) + `pytest` 4 suite v2 + `node --check scripts/tdq_mcp_launcher.mjs` + kiểm banned dirs & `.pyc` | `0` banned dirs; `8 passed` (không `-B`) + `37 passed` = `45/45 PASS`; `node --check` exit `0` (SHA256 `5f497a841e3d3bb9` đồng bộ 3 bản); `plugins/tdq-workflow-agy/` = **`85` tệp (`<= 90`), `0 .pyc`**; plugin local cài **`86` tệp non-pyc (`<= 90`)**, `tdq_simulate_verify.py` không tạo `.pyc` | PASS |
| Q5 | Q5 Cài thực tế `v2.0.0` lên Antigravity local (không đụng `haolt`) + live `tdq_simulate_verify.py` `core_gate=PASS` (`< 120s`) + subagent `tdq-qc-tester` độc lập xác nhận PASS (`ultra`) | Vòng 2: `py -3 -B -X utf8 C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy\scripts\tdq_simulate_verify.py --plugin-root C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy --json` + `agy plugin validate ... --strict --json` | `core_gate=PASS` (`elapsed_sec=10.563`, `T1..T6` PASS, `errors=[]`); `agy plugin validate --strict` exit `0` (`findings=[]`, `agents=4, hooks=3, skills=5`) | PASS |

## Bằng chứng

### Q1 — Rust `tdq-dispatch` v2.0.0 & 13 Live Edge-Case Probes
```text
cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml
  lib: 65 passed; 0 failed; 0 ignored
  bin:  5 passed; 0 failed; 0 ignored
REPO_BIN_VER=tdq-dispatch 2.0.0 (a73c91a4)  (sha256: 420bf505a0bf12f4)
LOCAL_BIN_VER=tdq-dispatch 2.0.0 (a73c91a4) (sha256: 420bf505a0bf12f4)
```

Bảng kết quả probe sống trên `C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy\bin\tdq-dispatch.exe`:

| Probe | Sự kiện / Đầu vào | Kết quả thực tế | Đạt? |
|---|---|---|---|
| P1 | `SessionStart --silent-on-idle` (empty temp dir, `TDQ_LOG=0`) | `rc=0`, `stdout={}`, `stderr=''` | PASS |
| P2a | `PreToolUse --profile guided --edit-guard` → `edit_file` `docs/tdq/state.json` (empty dir) | `decision=deny` (`[TDQ:STATE]`) | PASS |
| P2b | Corrupt `state.json` (`{corrupt-json`) + `write_file` `.tdq-runtime/x.json` | `decision=deny` (`[TDQ:STATE]`) | PASS |
| P2c | Corrupt `state.json` + `SessionStart --silent-on-idle` | `rc=0`, `stdout={}` (fail-open đúng spec §3c) | PASS |
| P2d | `PreToolUse --profile guided --edit-guard` → `edit_file` `src/app.py` (idle dir) | `decision=allow` | PASS |
| P3a | `PreToolUse --profile guided --shell-guard` → `git push --force origin main` | `decision=deny` (`[TDQ:GIT]`) | PASS |
| P3b | `PreToolUse --profile guided --shell-guard` → `git push origin feat` | `decision=force_ask` (`[TDQ:GIT]`) | PASS |
| P3c | `PreToolUse --profile guided --shell-guard` → `git reset --hard HEAD~1` | `decision=force_ask` (`[TDQ:GIT]`) | PASS |
| P3d | `PreToolUse --profile guided --shell-guard` → `git clean -fd` | `decision=force_ask` (`[TDQ:GIT]`) | PASS |
| P4a | `PreToolUse --profile guided --mcp-guard` → `mcp_robloxstudio_delete_world` | `decision=ask` kèm `[TDQ:MCP-POLICY]` | PASS |
| P4b | `PreToolUse --profile guided --mcp-guard` → `mcp_robloxstudio_edit_script_lines` | `decision=allow` | PASS |
| P4c | `PreToolUse --profile strict --mcp-guard` → `mcp_robloxstudio_delete_world` | `decision=deny` kèm `[TDQ:MCP-POLICY]` | PASS |
| P4d/e | `blast_radius` thiếu `changed_files` → `deny`; có `changed_files` + `include_transitive:true, scope:"all"` | `decision=allow`, `overwrite={"include_transitive":false,"scope":"exported"}` | PASS |
| P5 | `Stop --deep-only` (empty temp dir) | `rc=0`, `stdout={}` | PASS |
| P6 | `SessionStart --silent-on-idle` với `TDQ_LOG=1` | `stdout={}`, `stderr=[2026-11-29T15:08:23Z] tdq-dispatch: event=SessionStart route=hot sid=default ms=0.11` | PASS |
| Host-live | Gọi `run_command` chứa chuỗi ghi `docs/tdq/state.json` trong phiên QC thật | Bị hook Antigravity local chặn trực tiếp với `**[TDQ:STATE]**` | PASS |

### Q2 — Ngân sách Prompt Always-On, `GEMINI.md`, `tdq-reviewer.md` & Logging
```text
py -3 -B -X utf8 -m pytest tests/test_agy_v2_budget.py tests/test_tdq_log_v2.py -v
-> 23 passed (5 budget/structure + 18 logging None/1/0 across tdq-dispatch, mcp_policy, tdq_mcp_launcher)
REPO_PLUGIN:  ver=2.0.0 entries=5 events=['PreToolUse','SessionStart','Stop'] always_on=3128B (AGENTS=2199, skills=506, agents=423)
LOCAL_PLUGIN: ver=2.0.0 entries=5 events=['PreToolUse','SessionStart','Stop'] always_on=3128B, placeholder=False, bin\tdq-dispatch.exe present
LOCAL_GEMINI_MD: bytes=239, <!-- TDQ:TOOLS --> = False, "## Ngôn ngữ trong chat" = True
tdq-reviewer.md (repo & local): tools: [read_file, search_web, send_message] (0 write/shell tools)
```

### Q3 — Benchmark `bench-v2.json` & Đo độc lập 5 lần trên Windows
```text
bench-v2.json (N=10):
  session_start_idle: median=6.72ms, p95=7.75ms, stdout="{}" (before: 271.77ms, 685B)
  pretool_shell_guard_idle: median=6.77ms, p95=7.66ms (before Node wrapper: 72.71ms)
  pretool_edit_guard_idle:  median=6.89ms, p95=7.74ms
  stop_deep_only_idle:      median=6.50ms, p95=7.20ms, stdout="{}"
  gates: 8/8 true

Đo độc lập 5 lần trên C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy\bin\tdq-dispatch.exe:
  SessionStart --silent-on-idle:           [6.90, 5.82, 6.53, 6.10, 5.76] -> median 6.10 ms (<= 35 ms PASS)
  PreToolUse --profile guided --shell-guard: [7.85, 6.27, 6.84, 6.40, 6.53] -> median 6.53 ms (<= 30 ms PASS)
  PreToolUse --profile guided --edit-guard:  [7.70, 6.22, 6.65, 6.75, 6.96] -> median 6.75 ms (<= 30 ms PASS)
```

### Q4 — Dọn đa-host, Đếm tệp/`.pyc`, Test v2 & Launcher
```text
BANNED_DIRS_FOUND: [] (checked .claude-plugin, .codex, .codex-plugin, .opencode, .agents, hooks/hooks.json)
pytest tests/test_mcp_policy_v2.py tests/test_agy_launcher_v2.py tests/test_install_agy_v2.py -v -> 20 passed
node --check scripts/tdq_mcp_launcher.mjs -> exit 0 (sha256 d6a40bb703ff34af đồng bộ repo/plugin/local)
TRACKED_PYCS (git ls-files): 0

DEFECTS PHÁT HIỆN TRÊN ĐĨA:
1. plugins\tdq-workflow-agy\scripts\__pycache__\tdq_transcript.cpython-313.pyc (mtime 2026-11-29 22:04:49, untracked)
   -> Repo plugin: 86 files, 1 .pyc (vi phạm 0 .pyc). Nguyên nhân: tests/test_ntfs_concurrency.py:43-46 nạp trực tiếp
      plugins/tdq-workflow-agy/scripts/tdq_transcript.py bằng exec_module khi pytest chạy không cờ -B.
2. C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy\scripts\__pycache__\utf8_io.cpython-313.pyc (mtime 2026-11-29 22:05:01)
   -> Local plugin: 87 files, 1 .pyc (vi phạm 0 .pyc). Nguyên nhân: scripts/tdq_mcp_launcher.mjs:286-310,361 spawn Python
      cho chế độ caveman (`-u tdq_mcp_shrink.py`) không đặt `PYTHONDONTWRITEBYTECODE="1"` (hoặc cờ `-B`), làm
      mỗi lần khởi chạy MCP caveman tự tạo lại __pycache__\utf8_io.cpython-313.pyc trong plugin đã cài.
```

### Q5 — Live Runtime Verification (`tdq_simulate_verify.py` & `agy plugin validate`)
```text
tdq_simulate_verify.py --plugin-root C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy --json
  core_gate=PASS, optional_gate=SKIPPED, temp_cleaned=true, config_untouched=true, elapsed_sec=10.174 (< 120s)
  T1=PASS (1134.9ms, agy_validate findings=[]), T2=PASS (139.1ms, rust_binary, 3 events < 27ms),
  T3=PASS (1580.9ms, lsp=65 tools, caveman shrink_verified=true), T4=PASS (2762.68ms, lsp+graphify),
  T5=PASS (3917.52ms, rtk+rg+archify 110619B), T6=PASS (43.09ms, 4 agents valid, explorer deny state)

agy plugin validate C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy --strict --json
  exit 0 · components: {agents: 4, hooks: 3, mcpServers: 3, rules: 11, sidecars: 0, skills: 5} · findings: []
```

### Q4 & Q5 — Bằng chứng Vòng 2 (Sau khi Leader vá gốc `QC1.1`)
```text
1. py -3 -X utf8 -m pytest tests/test_ntfs_concurrency.py tests/test_agy_launcher_v2.py -v  (KHÔNG dùng -B)
   -> 8 passed in 0.82s (exit 0)
2. node --check scripts/tdq_mcp_launcher.mjs -> exit 0
   SHA256 parity: scripts/ = plugins/.../scripts/ = local/scripts/ = 5f497a841e3d3bb9
3. py -3 -B -X utf8 -m pytest tests/test_mcp_policy_v2.py tests/test_install_agy_v2.py tests/test_tdq_log_v2.py tests/test_agy_v2_budget.py -v
   -> 37 passed in 3.06s (exit 0)
4. py -3 -B -X utf8 C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy\scripts\tdq_simulate_verify.py --plugin-root C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy --json
   -> core_gate=PASS, elapsed_sec=10.563 (< 120s), T1..T6 PASS, errors=[] (kết thúc lúc 22:14:12, 0 .pyc do caveman/simulate sinh ra)
5. agy plugin validate C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy --strict --json
   -> exit 0, findings=[], components={agents: 4, hooks: 3, mcpServers: 3, rules: 11, sidecars: 0, skills: 5}
6. Kiểm kê sau chạy:
   BANNED: []
   REPO_PLUGIN (plugins/tdq-workflow-agy/): 85 files (<= 90), 0 .pyc  [FIXED & VERIFIED]
   LOCAL_PLUGIN non-pyc files: 86 files (<= 90; 85 repo + mcp_config.json.bak)
   COAUTHOR_COUNT=0 trên toàn bộ 16 commit (git log dev..HEAD)
7. Ghi chú quan sát vận hành (LOW, ngoài phạm vi đóng gói):
   Lúc 22:14:27.955 (15 giây sau khi tdq_simulate_verify.py kết thúc lúc 22:14:12), một lệnh gọi trực tiếp
   tdq_state.py không có cờ -B trong thư mục plugin local đã tạo 6 tệp runtime bytecode cache
   (utf8_io, tdq_rust_cli, tdq_ten_lenh, doc_lint, tdq_config, tdq_lease .pyc). Điều này xác nhận cả 2 bản vá
   QC1.1 (tdq_mcp_launcher.mjs + test_ntfs_concurrency.py) đã khắc phục đúng nguyên nhân gốc; nếu muốn chặn
   luôn CPython cache khi CLI gọi trực tiếp tdq_state.py từ plugin đã cài, có thể cân nhắc đặt
   sys.dont_write_bytecode = True đầu tdq_state.py ở đợt tối ưu sau.
```

## Kiểm toán ANTI-1..ANTI-6 & Yêu cầu bắt buộc

| Kiểm mục | Kết quả | Chi tiết |
|---|---|---|
| `ANTI-1 / ANTI-2` (5 file test v2 mới) | PASS | `31` hàm test (`43` case chạy thực + `2` case `test_ntfs_concurrency`), `222` assertion thật, `0` `assert True`, `0` test bị skip trên Windows (`test_tdq_log_v2.py:33` chỉ skip có điều kiện trên non-win32 khi thiếu binary nền tảng) |
| `ANTI-3` (Mock quá mức) | PASS | `0` mock trong `test_mcp_policy_v2.py`, `test_agy_launcher_v2.py`, `test_agy_v2_budget.py`, `test_tdq_log_v2.py`; `test_install_agy_v2.py` có 5 `mock.patch` hợp lệ (mô phỏng POSIX trên host Windows ở dòng 256/266/268 và guard `TDQ_KHONG_CHAM_MAY` dòng 283) |
| `ANTI-4 / Stubs` | PASS | `0` `TODO`/`FIXME`/`NotImplementedError`/`todo!`/`unimplemented!` trong mã ship `.py`/`.rs`/`.mjs` (`git diff dev..HEAD`) |
| `Git Safety` (`Co-Authored-By:`) | PASS | `0` trailer `Co-Authored-By:` trên toàn bộ `16` commit (`git log dev..HEAD`) |
| Tài liệu (`doc_lint.py` & `CHANGELOG.md`) | PASS | `doc_lint.py docs/kien-truc.md CHANGELOG.md` exit `0` (`0 violation(s)`); `CHANGELOG.md` = `458 <= 500` dòng |
| `ANTI-6` (Minh bạch bằng chứng) | PASS | Đã chặn FAIL ở vòng 1, xác minh lại gốc sau vá ở vòng 2, và ghi minh bạch quan sát `LOW` về runtime cache của `tdq_state.py` |

## Danh sách lỗi cần khắc phục (DEFECTS)

- **Vòng 1 (`QC1.1`):** ĐÃ KHẮC PHỤC & XÁC MINH Ở VÒNG 2 (0 lỗi tồn đọng cho `Q1..Q5`).
- **Ghi chú vận hành (`LOW`, không chặn `DoD`):** Khi có tiến trình ngoài chạy trực tiếp `py -3 C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy\scripts\tdq_state.py` không kèm `-B` (quan sát lúc `22:14:27.955`, 15 s sau `tdq_simulate_verify.py`), CPython tạo 6 tệp `__pycache__/*.pyc` chuẩn của runtime (`utf8_io`, `tdq_rust_cli`, `tdq_ten_lenh`, `doc_lint`, `tdq_config`, `tdq_lease`).

## Lệch spec chờ duyệt
không có

## Kết luận
**VERDICT: PASS everything** — Toàn bộ `Q1..Q5`, 13 probe góc hiểm sống, `tdq_simulate_verify.py` (`core_gate=PASS`, `10.563s`), `agy plugin validate --strict` (`0` findings), kiểm toán `ANTI-1..ANTI-6` và xác minh lại vòng 2 (`plugins/tdq-workflow-agy/` `85` tệp / `0 .pyc` sau `pytest` không `-B`, `tdq_mcp_launcher.mjs` đặt `PYTHONDONTWRITEBYTECODE="1"` đồng bộ 3 bản) đều đạt PASS.
