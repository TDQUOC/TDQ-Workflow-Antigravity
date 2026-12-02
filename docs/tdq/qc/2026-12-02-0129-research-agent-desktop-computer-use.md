# QC — Nghiên cứu Chi tiết agent-desktop và So sánh Hệ sinh thái Computer Use Plugins

Ngày: 2026-12-02 · Plan: `docs/tdq/plan/2026-12-02-0129-research-agent-desktop-computer-use.md` (Vòng 1 → Vá `QC1.1`–`QC1.2` → Vòng 2)
Soul: chất lượng > runtime > context cost · luật gốc: `skills/tdq-deep/references/soul.md`

---

## Dev Behavior QC Card

- **Loại việc (`work_kind`):** `investigate` · **Mức QC (`muc_qc`):** `full` (`QC-I1..I4` + `DoD Q1–Q5`)
- **Diễn tiến kiểm định:**
  - **Vòng 1:** **`FAIL`** — Trượt `Q4` (thiếu cụm `'Native A11y'` trong `shard-4`) và trượt `QC-I4` (`65/65` bản ghi bị gắn `"Verified"` cả cho dữ liệu web thứ cấp và changelog chưa chạy cục bộ).
  - **Vòng 2 (sau bản vá `QC1.1`–`QC1.2`):** **`PASS`** — Toàn bộ `Q1`–`Q5` và `QC-I1..I4` đều đạt tươi trên nguồn đã vá (`Q6` giữ nguyên trạng thái `CHỜ T3.2`, đủ điều kiện mở khóa `T3.2`).

| Hạng mục | Mô tả kiểm tra | Vòng 1 | Vòng 2 | Đo thực tế Vòng 2 / Tóm tắt bằng chứng |
|---|---|---|---|---|
| `Q1` | Đủ `4/4` shard + `evidence.jsonl` >= 44 dòng, 0 trùng ID, `confidence` thuộc enum | `PASS` | `PASS` | `Q1_OK 65` (`exit=0`): `65` bản ghi (`EV-S1: 17`, `EV-S2: 20`, `EV-S3: 12`, `EV-S4: 16`), `0` trùng ID, enum hợp lệ |
| `Q2` | `shard-1` & `shard-2` đủ `PlatformAdapter`, 6 member, 5 chặng, 3 OS & delta `1.0.2`/`1.1.0`/`1.3.1` | `PASS` | `PASS` | `Q2_OK` (`exit=0`): `shard-1` (`192` dòng) & `shard-2` (`82` dòng) đủ cấu trúc + delta `1.0.2`/`1.1.0`/`v1.3.1` (+ note `1.4.0`) |
| `Q3` | Đo thực nghiệm Windows chỉ-đọc >= 6 bench, `mutating_commands_run == 0`, che PII | `PASS` | `PASS` | `Q3_OK 17` (`exit=0`): `17` benchmark trong `win-bench.json`, `mutating_commands_run=0`, `pii_redacted=True`, `0` PII `users\admin`/`users/admin` |
| `Q4` | `shard-4` đối chiếu 4 nhóm đối thủ, 8 trục, 3 hướng tích hợp (lệnh oracle DoD) | `FAIL` | `PASS` | `Q4_OK` (`exit=0`): `shard-4-competitors-integration.md` (`188` dòng) đã bổ sung chính xác `'Native A11y'` (dòng `16, 17, 38, 53`), đủ 6 từ khóa DoD `Q4` |
| `Q5` | Toàn vẹn chỉ-đọc: thư mục sản phẩm sạch, repo `agent-desktop` không dirty | `PASS` | `PASS` | `Q5_OK ['?? .codex/', '?? graphify-out/']` (`exit=0`): `0` sửa đổi ở `plugins/hooks/scripts/skills/tests/.github`, `status -uno == ''` trên `agent-desktop` |
| `Q6` | Xuất `reports/*.{md,html,manifest.json}`, `archify verify`, `tdq_meta_gate` | `CHỜ T3.2` | `CHỜ T3.2` | Hạng mục đóng gói của `T3.2`; kiểm `doc_lint.py` trên `research.md` & `qc.md` đạt `0 violation(s)` (Rust + Python fallback) |
| `QC-I1` | Truy vết 1-1 thẻ `[EV-*]` trong `research/*.md` <-> `evidence.jsonl` | `PASS` | `PASS` | `TRACE_EXPANDED`: `122` cụm `[EV-S*]` trong `research.md` (`141` dòng) mở rộng dải `..` khớp đúng `65/65` ID (`missing=[]`, `uncited=[]`) |
| `QC-I2` | Kiểm chứng chéo trực tiếp `path:line` trong mã nguồn `agent-desktop` / TDQ & phần vừa vá | `PASS` | `PASS` | Khớp mã `agent-desktop` (`Cargo.toml`, `src/cli/mod.rs`, `crates/ffi/src/lib.rs`, `crates/linux/src/adapter.rs`, `snapshot.rs`, `chain.rs`, `delivery_semantics.rs`, `refs/`, `command_host/`, `FINDINGS.md`), `win-bench.json`, mã TDQ và 100% phần sửa Vòng 2 |
| `QC-I3` | Kiểm tra phản biện ngược, caveat `shard-2:11`, `Cache.GetItems` & rà quét PII `11/11` tệp | `PASS` | `PASS` | Đủ phản chứng, caveat `shard-2:11` tại `research.md:5,60,114,123` & `shard-4:16,42,71`, tách biệt `Cache.GetItems` ở `shard-4:41`, `0` PII trên `11/11` tệp |
| `QC-I4` | Kỷ luật gán nhãn `confidence` & `verified` + `SHARD_PARITY` giữa `evidence.jsonl` & `shard-1..4.ev.jsonl` | `FAIL` | `PASS` | `SHARD_PARITY_EXACT True 65 65`; `Verified: 53 (True)`, `Single-source: 11 (False)`, `Unverified: 1 (False)`; `FLAG_MISMATCH=[]` |

---

## Bằng chứng

### 1. Kết quả chạy lệnh kiểm định tươi Vòng 2 (`DoD Q1–Q5`, `QC-I1`, `QC-I4`, `PII_SCAN`, `doc_lint`, `.pyc`)

Thực thi độc lập sau bản vá `#101` với `$env:PYTHONDONTWRITEBYTECODE="1"`, `py -3 -B -X utf8` trên PowerShell 5.1:

```text
Q1_OK 65
Q1_exit=0
Q2_OK
Q2_exit=0
Q3_OK 17
Q3_exit=0
Q4_OK
Q4_exit=0
Q5_OK ['?? .codex/', '?? graphify-out/']
Q5_exit=0
TRACE_EXPANDED rows=65 groups=122 cited=65 missing=[] uncited=[]
shard-1.ev.jsonl 17 {'Verified': 17} {True: 17}
shard-2.ev.jsonl 20 {'Verified': 19, 'Single-source': 1} {True: 19, False: 1}
shard-3.ev.jsonl 12 {'Verified': 12} {True: 12}
shard-4.ev.jsonl 16 {'Single-source': 10, 'Verified': 5, 'Unverified': 1} {False: 11, True: 5}
SHARD_PARITY_EXACT True 65 65
CONF_COUNTS {'Verified': 53, 'Single-source': 11, 'Unverified': 1}
VERIFIED_COUNTS {True: 53, False: 12}
FLAG_MISMATCH []
PII_SUMMARY_NONZERO_CHECK_DONE res_hits 0 0 0
PYC 0 PYCACHE 0
```

- **Kiểm tra `doc_lint.py` trên `research.md` và `qc.md`:**
  - Rust default: `0 violation(s) total, exit 0`.
  - Python fallback (`TDQ_RUST_CLI=0`, đã gỡ biến môi trường ngay sau đó): `0 violation(s) total, exit 0`.
- **Kiểm tra lệnh `Test:` của `T3.1` (`plan:139`):** Thoát `0` (`T3_1_TEST_SYNTAX_OK`), xác nhận có đủ `'QC-I1'..'QC-I4'`, `'PASS'`, sản phẩm sạch (`r1 == ''`), `agent-desktop` không dirty (`u1 == ''` và `u2 <= {'?? .codex/', '?? graphify-out/'}`), và `doc_lint.py` sạch.
- **Rác bytecode trong `plugins/tdq-workflow-agy/`:** `PYC 0 PYCACHE 0`.

### 2. Kiểm định Nghiên cứu Chuyên sâu (`QC-I1..I4`) Vòng 2

#### `QC-I1` — Truy vết 1-1 `[EV-*]` <-> `evidence.jsonl` (`PASS`)
- `docs/tdq/research/2026-12-02-0129-research-agent-desktop-computer-use.md` (`141` dòng `<= 500`) chứa `122` cụm trích dẫn `[EV-S*]` (bao gồm các dải `..` như `EV-S1-05..07`, `EV-S4-04..08`).
- Mở rộng toàn bộ dải khớp `1-1` đúng `65/65` bản ghi trong `evidence.jsonl` (`EV-S1-01..17`, `EV-S2-01..20`, `EV-S3-01..12`, `EV-S4-01..16`), `missing=[]`, `uncited=[]`.

#### `QC-I2` — Kiểm chứng chéo mã nguồn, số đo thô & nội dung vừa vá (`PASS`)
- **Mã nguồn `agent-desktop` (`1.0.2`, đối chiếu trực tiếp):**
  - `Cargo.toml:1-68`: workspace 6 member (`core`, `macos`, `windows`, `linux`, `ffi`, `src`), Rust edition `2024`, MSRV `1.89`, `version = "1.0.2"`, profiles `release`/`ci`/`release-ffi`.
  - `src/cli/mod.rs:33-175`: `enum Commands` (`34-169`) có đúng `60` subcommands (`56` vận hành + `4` held-input `KeyDown`, `KeyUp`, `MouseDown`, `MouseUp`).
  - `crates/ffi/src/lib.rs:1-45`: `deny(clippy::unwrap_used, clippy::expect_used)` (L1), `#[cfg(panic = "abort")] compile_error!(...)` (L35-38), `LAST_ERROR` (L28-33); `crates/ffi/src/commands/snapshot.rs:40-115` xác nhận parity gap `ad_snapshot` (`window_id: None`, `skeleton: false`, `root_ref: None`).
  - `crates/linux/src/adapter.rs:1-55`: `LinuxAdapter` giữ `SharedBus`, `ObservationOps`, định tuyến tray `target_of` -> `crate::tree::observe_tree`.
  - `crates/windows/src/actions/chain.rs:100-135`, `crates/core/src/actions/delivery_semantics.rs:1-60`, `crates/core/src/refs/mod.rs:1-30`, `crates/core/src/refs/refs_store.rs:1-30`, `src/command_host/mod.rs:1-120`, `probes/linux/FINDINGS.md:60-80,425-450,590-608`, `probes/windows/FINDINGS.md:55-140`: khớp nguyên văn cơ chế đã tổng hợp trong `shard-1` và `shard-2`.
- **Số đo Windows (`win-bench.json`):** `356` dòng, `17` bài đo `<APPDATA_NPM>\node_modules\agent-desktop\bin\agent-desktop-win32-x64.exe`, `mutating_commands_run = 0`, `pii_redacted = true`; kiểm tra mẫu cuối `lines 301-356` khớp `shard-3:71-79` (`skills get desktop` median `15.69 ms`, `7,385 B`, `1,847 est. tokens`; `snapshot --max-depth 2` `45.64 ms` `INTERNAL`; `snapshot -i --surface taskbar` `46.22 ms` `WINDOW_NOT_FOUND`).
- **Thông số TDQ-Workflow (`EV-S4-14..16`):**
  - `tests/test_agy_v2_budget.py:40-100` & đo trực tiếp `plugins/tdq-workflow-agy/`: `AGENTS.md = 2,463 B` (`<= 2,500 B`), `skills` desc `= 655 B`, `agents` desc `= 420 B`, tổng always-on `= 3,538 B` (`<= 5,000 B`).
  - `hooks/rust/tdq-dispatch/Cargo.toml:1-26` (`7` crates, `opt-level = "s"`, `lto = true`, `panic = "abort"`); binary `plugins/tdq-workflow-agy/bin/`: `3,169,488 B` (`darwin-arm64`), `3,585,024 B` (`tdq-dispatch.exe`), `4,154,664 B` (`linux-x86_64`); `passthrough.rs:1-50`, `pre_tool_use.rs:1185-1245`, `storage.rs:950-990` khớp nguyên văn.
- **Xác nhận phần sửa sau bản vá Vòng 2:**
  - `shard-4-competitors-integration.md` (`1-188`): bổ sung đúng `'Native A11y'` (L16, L17, L38, L53), sửa L41 tách rõ `Cache.GetItems trên Linux probe; adapter production dùng D-Bus đồng thời`, gắn caveat `shard-2:11` tại L16, L42, L71 và gắn `Single-source` / `Unverified` ở L17, L18, L25, L26, L74.
  - `shard-1-arch-pipeline.md:3` và `shard-2-pros-cons-os-limits.md:3,73`: đã chuẩn hóa toàn bộ thành `<AGENT_DESKTOP_REPO>` / `<APPDATA_NPM>`.
  - `research.md:1-141`: đã gắn caveat `shard-2:11` cạnh `~84%` (L5, L60, L114, L123) và gắn nhãn `(Single-source)` / `(Unverified)` tại bảng 3 phiên bản (L72-79) và phần đối thủ (L113-116, L123).

#### `QC-I3` — Phản biện ngược & rà quét PII `11/11` tệp (`PASS`)
- `research.md` (`dòng 29, 34, 61, 66-67, 71-79, 102`) trình bày đầy đủ phản chứng (Linux production không dùng `Cache.GetItems`, parity gap FFI `ad_snapshot` / `ad_close_app` / `ad_drag`, UIPI nuốt `SendInput`, GTK4 `role 61`, sandbox `WinSta0\exebox-<REDACTED_ID>`, `PERM_DENIED` khi trộn quyền trên `AGENT_DESKTOP_HOME`, và caveat `shard-2:11` cho mức `~84%` token).
- Quét `PII_SCAN` trên toàn bộ **`11/11` tệp** (`shard-1..4.md`, `shard-1..4.ev.jsonl`, `win-bench.json`, `evidence.jsonl`, `research.md`): **`0` lần xuất hiện** `users\admin`, `users/admin`, `appdata\roaming`.

#### `QC-I4` — Kỷ luật gán nhãn `confidence` & `SHARD_PARITY` (`PASS`)
- **`SHARD_PARITY_EXACT True 65 65`:** `evidence.jsonl` trùng khớp tuyệt đối từng dòng và từng trường với hợp nhất của `shard-1..4.ev.jsonl`; `FLAG_MISMATCH = []` (`verified == (confidence == "Verified")` trên `65/65` dòng).
- **Phân bố `confidence` sau vá Vòng 2:**
  - **`Verified` (`verified: true`): `53`** (`EV-S1-01..17` [17], `EV-S2-01..19` [19], `EV-S3-01..12` [12], `EV-S4-02`, `EV-S4-03`, `EV-S4-14`, `EV-S4-15`, `EV-S4-16` [5]) — toàn bộ đều từ đọc mã nguồn Rust/TDQ cục bộ, `FINDINGS.md`, hoặc chạy đo trực tiếp trên Windows CLI `1.1.0`.
  - **`Single-source` (`verified: false`): `11`** (`EV-S2-20` cho delta `v1.3.1`/`1.4.0` changelog chưa chạy cục bộ; `EV-S4-01` cho số sao/npm & mô phỏng `~84%` kèm caveat `shard-2:11`; `EV-S4-04..09`, `EV-S4-11..13` cho benchmark/stars đối thủ từ tài liệu/arXiv/search web chưa tự chạy trên máy này, tách rõ `vendor-reported ~95%` ở `EV-S4-05` và thứ cấp `Claude 4.6/Opus 66%-72.7%` ở `EV-S4-09`).
  - **`Unverified` (`verified: false`): `1`** (`EV-S4-10`, tách rõ mốc `38.1%` công bố đầu `Single-source` khỏi mức `"frontier 2026 tiers 72.6%-74.2% OSWorld"` chưa có benchmark sơ cấp kiểm chứng độc lập).

---

## Lệch spec chờ duyệt

- Không còn lệch spec hay lỗ hổng kiểm định chưa xử lý từ Vòng 1: `QC1.1` và `QC1.2` đã được vá triệt để và xác nhận tươi trong Vòng 2.
- `Q6` giữ trạng thái `CHỜ T3.2` theo đúng phân chia nhiệm vụ trong Plan (`reports/*.{md,html,manifest.json}` và `tdq_meta_gate.py` do `T3.2` thực thi).

---

## Kết luận

- **Kết quả QC Vòng 2 (`T3.1`):** **`PASS`** (`Q1`, `Q2`, `Q3`, `Q4`, `Q5`, `QC-I1`, `QC-I2`, `QC-I3`, `QC-I4` đều **`PASS`**; `doc_lint.py` `0 violation(s)` trên cả Rust lẫn Python fallback; `0 .pyc` / `0 __pycache__`; thư mục sản phẩm & repo `agent-desktop` nguyên vẹn chỉ-đọc).
- Đủ điều kiện mở khóa chuyển sang **`T3.2`** (`docs/tdq/reports/2026-12-02-0129-research-agent-desktop-computer-use.{md,html,manifest.json}` và khóa `Q6`).
