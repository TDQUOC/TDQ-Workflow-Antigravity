# QC — Tích hợp `agent-desktop` Add-on (`tdq setup`) và Định tuyến Kết hợp Đa MCP/Tools

Ngày: 2026-12-02 · Plan: `../plan/2026-12-02-1329-tdq-desktop-multi-mcp.md` (Vòng 2 sau `QC1.1`)
Soul: chất lượng > runtime > context cost · luật gốc: `skills/tdq-deep/references/soul.md`

## Dev Behavior QC Card

- Luồng đổi: `Work kind: investigate` (`muc_qc = ultra`, chỉ-đọc mã sản phẩm 100%) — thẩm định độc lập trọn bộ hồ sơ `shard-1..4`, sổ bằng chứng `evidence.jsonl` (`66` bản ghi), bộ mô phỏng không xâm lấn `sim/bench_sim.py` (`Sim-A..D`), hồ sơ tổng hợp `research/2026-12-02-1329-tdq-desktop-multi-mcp.md` (`165` dòng), và biên bản phản biện Red-Team `redteam-audit.md` của `tdq-reviewer` sau vòng vá `QC1.1`.
- Chạy thử thật (Before → After + Bằng chứng tươi):
  - Trước (`T3.1` Vòng 1 của `tdq-reviewer`): `REDTEAM_VERDICT: FAIL` (`5 HIGH`, `3 MEDIUM`, `3 LOW`).
  - Sau (`QC1.1` + `T3.1` Vòng 2 + kiểm định độc lập `T3.2` này): `Q1` (`Q1_OK 66`, exit `0`), `Q2` (`sim/bench_sim.py` chạy tươi dưới `TDQ_LOG=0`, `TDQ_KHONG_CHAM_MAY=1`, `timeout=120`: exit `0` trong `3.467s`, `stderr = 0 B`, `host_mutated = False`, `pii_redacted = True`, `75` tool audit, `rust_binary_v2_live = 8/8`, `facade_4_tools = 5,063 B / -88.12%`, `caveman = 42,111 B / -1.17%`, Workflow #3 `4,325 tok / -59.95% / 1.92x / Q=94.1`, AST `45` hàm / max `39` LOC `<= 50`), `Q3` (`Q3_OK`, exit `0`), `pytest tests/test_agy_v2_budget.py -q` (`5 passed in 0.07s`, exit `0`), `Q4` (`dirty = ''`, `0 .pyc`, `0 __pycache__`, `0` PII, `0` raw `exebox-` ID, exit `0`), `Q5` (`redteam-audit.md` `VERDICT: PASS` + `QC-I1..I4` `PASS`, exit `0`).
- Auto Meta-Gate & Smoke E2E: `scripts/doc_lint.py` trên `research/2026-12-02-1329-tdq-desktop-multi-mcp.md` và `qc/2026-12-02-1329-tdq-desktop-multi-mcp.md` đạt `0 violation(s) total, exit 0` ở cả Rust default lẫn Python fallback (`TDQ_RUST_CLI=0`, đã gỡ env); lệnh `T3.2 Test:` trong Plan thoát `0`; `Q6` (`reports/*.{md,html,manifest.json}`, `tdq archify verify`, `tdq_meta_gate.py`) nằm trong phạm vi `T3.3`.
- Rủi ro còn lại:
  - `EV-M-01` (`Unverified`): Hành vi và độ trễ runtime của `agent-desktop 1.4.0` (`--headed`) cùng Facade MCP trên macOS (AX/TCC) và Linux (AT-SPI/Wayland) chưa kiểm chứng thực nghiệm trong chu kỳ Windows-only này.
  - `EV-M-02` (`Unverified`): Độ trễ stdio và ca góc thực tế của proxy đề xuất `scripts/tdq_desktop_facade_mcp.mjs` (Phase C) chưa đo thực tế do `Work kind: investigate` cấm viết mã sản phẩm trước khi duyệt `build`.
  - Hai ghi chú `LOW` không chặn từ `tdq-reviewer` (`redteam-audit.md:49`): (1) Câu chữ phụ tại `shard-4:41` (`nén 94%`) và `shard-1:118` (`cắt > 90%`) cần đồng bộ hóa theo số đo chính thức **`88.12%` payload / `96.03%` name list** khi biên soạn báo cáo `T3.3`; (2) thời gian tường Workflow #3 dao động tự nhiên vài ms theo `launcher_ms` (`7,595.5 ms` → `7,597.6 ms` → `7,599.1 ms`) giữa các lượt chạy tươi `bench_sim.py`, còn toàn bộ kích thước byte, số đếm audit và token (`4,325 tok / -59.95% / 1.92x`) bất biến 100%.

| # | Hạng mục | Lệnh đã chạy | Kết quả | PASS/FAIL |
|---|---|---|---|---|
| `Q1` | Đủ `4/4` shard + `evidence.jsonl` (`>= 48` dòng, `0` trùng ID, đủ `4` mức `confidence`) | Lệnh `DoD Q1` (`plan:200`) + kiểm `SHARD_PLUS_META_PARITY` | `Q1_OK 66` (`exit=0`): `53 Verified`, `9 Inferred`, `2 Single-source`, `2 Unverified`; `FLAG_MISMATCH=[]`; parity `64 shard + 2 meta = 66` | `PASS` |
| `Q2` | Chạy tươi `sim/bench_sim.py` độc lập (`TDQ_LOG=0`, `< 120s`, `0` đụng host) | Lệnh `DoD Q2` (`plan:201`) + kiểm AST & các chỉ số `Sim-A..D` | `PLAN_Q2_EXACT_PASS` (`exit=0`, `3.467s`, `stderr=0 B`, `host_mutated=False`, `pii_redacted=True`, `75` tools, `8/8` live Rust, `5,063 B`, `42,111 B`, WF3 `4,325 tok`, max `39` LOC / `45` hàm) | `PASS` |
| `Q3` | Bao phủ `4` phương án add-on, `5` tầng multi-MCP, `3` bản vá TDQ + `#19` `agy_manifests.py:90` | Lệnh `DoD Q3` (`plan:202`) + đối chiếu nguồn + `pytest tests/test_agy_v2_budget.py -q` | `Q3_OK` (`exit=0`); `5 passed in 0.07s`; khớp trực tiếp `state_cmd.rs:188,195`, `agy_manifests.py:90`, `hooks.json:1-52`, `pre_tool_use.rs`, `tdq_mcp_launcher.mjs`, `tdq_simulate_verify.py` | `PASS` |
| `Q4` | Toàn vẹn chỉ-đọc (`0` sửa mã sản phẩm), `0` PII, `0` raw `exebox-` ID, `0 .pyc` | Lệnh `DoD Q4` (`plan:203`) + rà regex `exebox-` + kiểm `.pyc`/`__pycache__` | `Q4_PASS` (`exit=0`): `dirty=''`, `pyc=0`, `pycache=0`, `bad_pii=[]`, `0` raw `exebox-` ID trên toàn bộ `artifacts/`, `research/`, `qc/` | `PASS` |
| `Q5` | Kiểm định mức `ultra` (`tdq-reviewer` Red-Team + `tdq-qc-tester` độc lập) | Lệnh `DoD Q5` (`plan:204`) + đọc `redteam-audit.md` | `Q5_PASS` (`exit=0`): `redteam-audit.md` ghi nhận Vòng 1 (`5H/3M/3L`) → `QC1.1` → Vòng 2 `VERDICT: PASS` (`0H/0M`); `qc.md` đạt `VERDICT: PASS` | `PASS` |
| `Q6` | Đóng gói `reports/*.{md,html,manifest.json}`, `archify verify`, `tdq_meta_gate` | Kiểm trước `doc_lint.py` (Rust + `TDQ_RUST_CLI=0`) trên `research.md` & `qc.md` | `CHỜ T3.3` (`doc_lint.py` 2 file = `0 violation(s), exit 0` ở cả Rust lẫn Python fallback) | `CHỜ T3.3` |
| `QC-I1` | Truy vết 1-1 thẻ `[EV-*]` trong `research.md` ↔ `evidence.jsonl` | Regex `EV-[A-Z0-9-]+` đối chiếu tập ID `evidence.jsonl` | `res_lines=165 <= 500`, `cited=66`, `missing=[]`, `uncited=[]` | `PASS` |
| `QC-I2` | Kiểm chứng chéo trực tiếp `path:line` mã nguồn thật | Đọc trực tiếp `state_cmd.rs`, `agy_manifests.py`, `tdq_mcp_launcher.mjs`, `pre_tool_use.rs`, `tdq_simulate_verify.py`, `hooks.json` | 100% đường dẫn, số dòng, tên hàm và hành vi trích dẫn khớp nguyên văn mã nguồn thật | `PASS` |
| `QC-I3` | Phản biện ngược, tách `Measured` vs `Modeled`, toàn vẹn chỉ-đọc & sạch PII | Rà mục 5 `research.md`, `sim/bench_sim.py:900-919`, `git status` & quét PII | Nêu rõ giới hạn `EV-M-01`/`EV-M-02`, rubric gán tay, warm LSP, không có `--since`, rào UIPI; `0` PII & `0` diff sản phẩm | `PASS` |
| `QC-I4` | Kỷ luật gán nhãn `confidence` (`Verified`/`Single-source`/`Inferred`/`Unverified`) | Soát toàn bộ `66/66` dòng `evidence.jsonl` + cờ `verified` | `53 Verified (True)`, `9 Inferred (False)`, `2 Single-source (False)`, `2 Unverified (False)`, `FLAG_MISMATCH=[]`, không nâng khống | `PASS` |

## Bằng chứng

### Q1 & QC-I1 / QC-I4

Chạy tươi trên PowerShell 5.1 (`$env:PYTHONDONTWRITEBYTECODE="1"`, `py -3 -B -X utf8`):

```text
Q1_OK 66
QC_I1 res_lines=165 cited=66 missing=[] uncited=[]
CONF_COUNTS {'Verified': 53, 'Inferred': 9, 'Single-source': 2, 'Unverified': 2}
VERIFIED_COUNTS {True: 53, False: 13}
FLAG_MISMATCH []
shard-1.ev.jsonl 15 {'Verified': 12, 'Inferred': 3}
shard-2.ev.jsonl 16 {'Verified': 14, 'Inferred': 2}
shard-3.ev.jsonl 16 {'Verified': 12, 'Inferred': 2, 'Single-source': 2}
shard-4.ev.jsonl 17 {'Verified': 15, 'Inferred': 2}
SHARD_PLUS_META_PARITY True 64 2
Q1_exit=0
```

- Toàn bộ `66` bản ghi trong `evidence.jsonl` khớp 1-1 với `64` bản ghi trong `shard-1..4.ev.jsonl` cộng `2` bản ghi `meta` (`EV-M-01`, `EV-M-02`), được trích dẫn đủ `66/66` tại `docs/tdq/research/2026-12-02-1329-tdq-desktop-multi-mcp.md` (`165` dòng `<= 500`).
- Phân loại `confidence` trung thực: mọi ước lượng trọng số (`EV-S1-14`), suy luận `stdio MCP -> WinSta0\Default` (`EV-S1-15`), mô hình phân tích `Sim-D` (`EV-S2-13`, `EV-S2-14`), dự báo `+0 B` (`EV-S4-15`) đều giữ `Inferred` (`verified: false`); SOTA ngoài (`EV-S3-14`, `EV-S3-15`) giữ `Single-source` (`verified: false`); vùng chưa đo thực tế (`EV-M-01`, `EV-M-02`) giữ `Unverified` (`verified: false`).

### Q2 — Chạy tươi độc lập `sim/bench_sim.py` (`timeout=120`)

Thực thi lệnh DoD `Q2` với `TDQ_LOG=0`, `TDQ_KHONG_CHAM_MAY=1`, `PYTHONDONTWRITEBYTECODE=1`, `timeout=120`:

```text
PLAN_Q2_EXACT_PASS elapsed=3.467
PLAN_Q2_exit=0
host_mutated=False pii_redacted=True stderr_len=0
SIM_A_RAW:     tool_count=75, bytes=42609, tools_array_bytes=42412, est_tokens=10652, name_list_only_bytes=1510
SIM_A_CAVEMAN: tool_count=75, bytes=42111, saved_bytes=498, reduction_pct=1.17%
SIM_A_FACADE:  tool_count=4, actions_covered=75, bytes=5063, est_tokens=1266, name_list_only_bytes=60, reduction_pct_vs_raw=88.12%
SIM_B_PROBE:   winsta_name=WinSta0, desktop_name=exebox-<REDACTED_ID>, is_sandbox_desktop=True, enum_windows_count=0
SIM_B_AUDIT:   tools_audited=75, ground_truth={read:22, write:43, destructive:10}, v1_trusted_fn=53, v1_untrusted_downgrade=10, v2_fp_write=22, v2_missed_destructive=9
SIM_B_RUST_LIVE: tools_probed=8, all_match_mirror=True (7 tools -> Write/ask; desktop_sandbox_exec -> Destructive/deny)
SIM_C_SETUP:   exit_code=0, stderr_bytes=0, claude_debt_count=0, agent_desktop_present=False; simulate_verify_slots=6 (T1..T6)
SIM_C_ROUTING: prompt_count=10, live_skill_count=36, legacy_index_count=284, prompts_with_gaps=5
SIM_D_WF3:     naive(Q=29.2, 14600.0ms, 10800 tok) -> orchestrated_5layer(Q=94.1, 7599.1ms, 4325 tok [facade_schema=1266, launcher_ms=81.72])
               delta: +64.9 Q, 1.92x speedup, -6475 tok (-59.95%)
AST_CHECK:     fn_count=45, max_fn=('_probe_stdio_tools_list', 39) <= 50 LOC
```

### Q3 & QC-I2 — Đối chiếu mã nguồn thật & kiểm định ngân sách `v2.2.0`

```text
Q3_OK (Q3_exit=0)
py -3 -B -X utf8 -m pytest tests/test_agy_v2_budget.py -q
.....                                                                    [100%]
5 passed in 0.07s
PYTEST_BUDGET_exit=0
```

Các vị trí mã nguồn đối chiếu trực tiếp xác nhận khớp nguyên văn với hồ sơ nghiên cứu & `shard-1..4`:
- `tests/test_agy_v2_budget.py` & `plugins/tdq-workflow-agy/hooks.json:1-52`: `5 passed in 0.07s` xác nhận `AGENTS.md = 2,463 B <= 2,500 B`, `always-on = 3,538 B <= 5,000 B`, `5` plugin skills, `4` agents, và đúng `5` hook entries trên `3` events (`SessionStart --silent-on-idle`, `PreToolUse` `--edit-guard`/`--shell-guard`/`--mcp-guard` matcher `"mcp_.*|call_mcp_tool"` tại dòng `33`, `Stop --deep-only`).
- `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs:188,195`: chứa đúng `"grep is the last layer"` và `"grepping for a symbol with no LSP or graphify attempt first"`, xác thực mâu thuẫn với `AGENTS.md:21`.
- `tools/patches/agy_manifests.py:77-111` (dòng `90`): chứa đúng matcher hẹp `"mcp_.*(delete|remove|drop|destroy|purge|truncate|wipe|reset|deploy|push|exec|execute|run|start_lsp|blast_radius)|call_mcp_tool"` khác với `hooks.json:33`, xác thực phát hiện `H4` (`#19` trong blueprint `shard-4`).
- `scripts/tdq_mcp_launcher.mjs:386-424,650,693`: `buildSpawnSpec` chỉ chấp nhận `npx`, `caveman-npx`, `lsp`, `caveman` (dòng `423` ném lỗi với mode khác) và gắn cứng `windowsHide: true` tại dòng `650` và `693`.
- `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:346-348,1003,1024-1078,2657-2710,3265-3354`: xác nhận `DESTRUCTIVE_VERBS` thiếu `launch`/`close_app`/`batch`/`clipboard_clear`/`dismiss_*`/`session_gc`/`sandbox_rm`, `split_once('_')` tại `:1003`, `strip_tool_prefix_lower` không bóc `desktop_`, `classify_mcp_v2_tier` kiểm `words.first() in V2_READ_WORDS` gây false-positive `22/22` lệnh đọc, và `handle_mcp_guard_v2` duyệt `trusted` trước khi kiểm `tier`.
- `scripts/tdq_simulate_verify.py:1259-1322`: xác nhận đã tồn tại đủ `6` lớp `T1..T6` (`_run_t6_agents_and_subagent_hooks`), nên mở rộng `T3` + thêm `T7` là chính xác.

### Q4 & QC-I3 — Toàn vẹn chỉ-đọc, `0` PII, `0` raw `exebox-` ID, `0 .pyc`

- `git status --porcelain -- plugins hooks scripts skills tests .github` trả rỗng (`''`).
- `plugins/tdq-workflow-agy/`: `0` tệp `*.pyc`, `0` thư mục `__pycache__`.
- Quét toàn bộ tệp trong `docs/tdq/artifacts/2026-12-02-1329-tdq-desktop-multi-mcp/`, `docs/tdq/research/2026-12-02-1329-tdq-desktop-multi-mcp.md`, và `docs/tdq/qc/2026-12-02-1329-tdq-desktop-multi-mcp.md`: **`0` đường dẫn tài khoản cá nhân thật (`<USER_HOME>`)**, **`0` mã `exebox-` thô** (chỉ còn token ẩn danh `exebox-<REDACTED_ID>`, ký hiệu chung `exebox-*`, và hàm ẩn danh trong `bench_sim.py:175,484`).
- `scripts/doc_lint.py` trên `research/2026-12-02-1329-tdq-desktop-multi-mcp.md` và `qc/2026-12-02-1329-tdq-desktop-multi-mcp.md` trả `0 violation(s) total, exit 0` ở cả Rust default lẫn Python fallback (`TDQ_RUST_CLI=0`).

### Q5 — Đối chiếu Red-Team `tdq-reviewer` mức `ultra`

- Đọc trực tiếp `docs/tdq/artifacts/2026-12-02-1329-tdq-desktop-multi-mcp/redteam-audit.md`: xác nhận đầy đủ vòng kiểm toán đối kháng của `tdq-reviewer` (`redteam-reviewer`) — Vòng 1 `REDTEAM_VERDICT: FAIL` (`5 HIGH`: `H1..H5`, `3 MEDIUM`: `M1..M3`, `3 LOW`: `L1..L3`) → vá `QC1.1` → Vòng 2 **`VERDICT: PASS`** (`0 HIGH`, `0 MEDIUM`, `11/11` mục đã đóng hoàn toàn).

## Lệch spec chờ duyệt

không có (`py -3 -B -X utf8 scripts/tdq_state.py lech list` → `no spec deviation recorded`, `exit=0`).

## Kết luận

- **`VERDICT: PASS`** — Toàn bộ kiểm định độc lập mức `ultra` (`Q1`, `Q2`, `Q3`, `Q4`, `Q5` và `QC-I1`, `QC-I2`, `QC-I3`, `QC-I4`) đều đạt `PASS` với bằng chứng chạy tươi, khớp 1-1 với biên bản Red-Team `tdq-reviewer` (`VERDICT: PASS`), `doc_lint.py` đạt `0 violation(s)` trên cả Rust default lẫn Python fallback (`TDQ_RUST_CLI=0`), `0` PII, `0 .pyc`, và `0` sửa đổi mã sản phẩm.
- Đủ điều kiện mở khóa chuyển pha sang **`T3.3`** (xuất báo cáo 2 vùng `reports/*.md`, render & kiểm `tdq archify verify = current`, chạy `tdq_meta_gate.py` và khóa `Q6`).
