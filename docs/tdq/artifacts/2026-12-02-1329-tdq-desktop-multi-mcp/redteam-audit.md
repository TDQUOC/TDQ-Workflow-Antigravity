# Biên bản Phản biện Red-Team Độc lập (`T3.1` — `tdq-reviewer`)

Ngày: 2026-12-02 · Request: `2026-12-02-1329-tdq-desktop-multi-mcp` · Reviewer: `redteam-reviewer` (`gemini-4-neon-xhigh`, chỉ-đọc 100%)
Kết luận cuối cùng: **`VERDICT: PASS`** (`REDTEAM_VERDICT: PASS` sau Vòng 2 — `0 HIGH`, `0 MEDIUM`, `11/11` mục Vòng 1 đã đóng sạch)

---

## Vòng 1 — Phát hiện đối kháng (`#118`)

- **Kết luận Vòng 1:** **`REDTEAM_VERDICT: FAIL`** (`5 HIGH`, `3 MEDIUM`, `3 LOW`) — kiểm toán thực chất, không rubber-stamp.
- **Trục PASS ngay ở Vòng 1:** Trục 5 (Ngân sách `AGY-Native v2.2.0`: `AGENTS.md = 2,463 B <= 2,500 B`, `always-on = 3,538 B <= 5,000 B`, `5` skills, `hooks.json = 5` entries / `3` events) và Trục 6 (Toàn vẹn chỉ-đọc `0` diff mã sản phẩm, `0 .pyc`, `0` PII đường dẫn cá nhân).

### Danh sách phát hiện Vòng 1 đã giao `QC1.1`
- **`[H1]`** Lỗ hổng vượt cổng `Destructive` qua `desktop_act(action="batch", commands_json)` & bỏ sót `6/9` hành động phá hủy trong bản vá policy (`research.md:138`, `shard-4:30-32,78-84`).
- **`[H2]`** Phân loại thấp `desktop_launch` (thực thi binary tùy ý + args) là `Write` và `desktop_observe(screenshot, output_path)` / `trace_export(out)` (ghi tệp tùy ý) là `Read`.
- **`[H3]`** Sai sự thật runtime ở `EV-S3-12` (`Verified`): `[TDQ:SEARCH]` (`pre_tool_use.rs:1740`) và `[TDQ:DOC]` (`:2126`) không được đấu dây trong `hooks.json:13-41` ở AGY v2.2.0 (`queue_pending_reminder` không có sự kiện xả).
- **`[H4]`** Thiếu tệp trọng yếu **`tools/patches/agy_manifests.py:90`** (được `tools/build_agy_plugin.py:583` gọi khi build plugin) đang gán matcher hẹp sẽ ghi đè `hooks.json:33` và làm `--mcp-guard` bỏ lọt `desktop_*` & Facade tools.
- **`[H5]`** Cổng PASS tự mâu thuẫn `Facade schema <= 4,096 B` ở `shard-4:154,189` trái ngược số đo thật `5,063 B` từ `Sim-A`.
- **`[M1]`** `EV-S1-03` gộp `run_command -> WinSta0\exebox-*` (`Verified`) với `stdio MCP -> WinSta0\Default` (chưa probe live tiến trình MCP) cùng nhãn `Verified`.
- **`[M2]`** `Sim-D` Workflow #3 thiếu `1,266` tok Facade + `81.5 ms` launcher, bỏ qua cold-start `start_lsp` & chấm điểm tay; `Sim-B` test Rust v2 qua Python mirror thay vì gọi thẳng binary `tdq-dispatch.exe`.
- **`[M3]`** Lệch cờ CLI (`--with-desktop`/`--desktop-raw` vs `--with-agent-desktop`/`--desktop-mode`), lệch slot smoke (`T6` vs `T7`/`T6b`), và sai dòng trích dẫn `shard-1:72` (`pre_tool_use.rs:30-33` -> đúng `:346-348`).
- **`[L1..L3]`** Tách rõ nhận định `Inferred` khỏi số đo `Verified` ở `EV-S3-10` & `EV-S4-15`; chuẩn hóa mọi chuỗi `exebox-*` thành `exebox-<REDACTED_ID>`; ghi quy tắc tên server gạch nối `agent-desktop` (`pre_tool_use.rs:1003`) vào `shard-4` §3.2.

---

## Vòng 2 — Tái kiểm độc lập sau `QC1.1` (`#122`)

- **Kết luận Vòng 2:** **`VERDICT: PASS`** (`REDTEAM_VERDICT: PASS`, `0 HIGH`, `0 MEDIUM`, `11/11` mục Vòng 1 đã đóng hoàn toàn).

| Mã | Mức | Trạng thái | Bằng chứng xác minh trực tiếp (`#122`) |
|---|---|---|---|
| **`H1`** | `HIGH` | **ĐÃ ĐÓNG** | `sim/bench_sim.py:63-68` đủ `10/10` destructive (`22 read / 43 write / 10 destructive = 75`); `shard-4:30-33,78-85` & `research.md:63,66,140-141` ép `action=="batch"` -> `Destructive` + parse đệ quy `commands_json` fail-closed ở cả `pre_tool_use.rs` & `tdq_desktop_facade_mcp.mjs`. |
| **`H2`** | `HIGH` | **ĐÃ ĐÓNG** | `desktop_launch` / `desktop_window(action="launch")` nâng lên `Destructive` (`ask` + allowlist); `desktop_observe(screenshot)` chỉ `Read` khi không có `output_path` — có `output_path` hoặc `trace_export(out)` nâng lên `Write` & khóa trong `${AGENT_DESKTOP_HOME}`/`docs/tdq/artifacts/`. |
| **`H3`** | `HIGH` | **ĐÃ ĐÓNG** | `evidence.jsonl:43` (`EV-S3-12`), `shard-3:246`, `research.md:126` đính chính đúng runtime `AGY v2.2.0`: chỉ `SessionStart --silent-on-idle` (`[TDQ:NEXT]`) & `PreToolUse` (`--edit-guard`, `--shell-guard`, `--mcp-guard`) nối trong `hooks.json:1-52`; `[TDQ:SEARCH]` & `[TDQ:DOC]` là mã v1 chưa đấu dây. |
| **`H4`** | `HIGH` | **ĐÃ ĐÓNG** | Bổ sung file **`#19` `tools/patches/agy_manifests.py:90`** (`tools/build_agy_plugin.py:583`) đồng bộ matcher `"mcp_.*|call_mcp_tool"` + test parity ở Phase A & `T7` (`shard-4:48,87,158,191`, `EV-S4-17` `Verified`, `research.md:7,142,150,155`). |
| **`H5`** | `HIGH` | **ĐÃ ĐÓNG** | Gỡ sạch `4,096 B` & `~2,500 B` (`0` hit); thống nhất số đo thật `5,063 B` (`-88.12%`, name list `60 B` `-96.03%`) và cổng PASS **`<= 6,000 B`** (`<= 1,500` tok gồm Tool Use Examples). |
| **`M1`** | `MEDIUM` | **ĐÃ ĐÓNG** | Tách `EV-S1-03` (`Verified`, `run_command -> WinSta0\exebox-<REDACTED_ID>`) khỏi `EV-S1-15` (`Inferred`, `stdio MCP -> WinSta0\Default`) + gắn tiêu chí live MCP `WinSta0` probe vào Phase B. |
| **`M2`** | `MEDIUM` | **ĐÃ ĐÓNG** | `_probe_rust_binary_v2` (`bench_sim.py:622-654`, `33` LOC) chạy trực tiếp `tdq-dispatch.exe --event PreToolUse --mcp-guard --profile strict` trên `8` tool thật -> `all_match_mirror=True` (`EV-S2-16` `Verified`); Workflow #3 cộng đủ `1,266` tok Facade + `launcher_ms` -> `4,325` tok (`-59.95%`, `1.92×`, `Q=94.1`) kèm caveats warm LSP & rubric. |
| **`M3`** | `MEDIUM` | **ĐÃ ĐÓNG** | Chuẩn hóa cờ `--with-agent-desktop --desktop-mode facade|native`, slot smoke **`T3 + T7` (giữ nguyên `T6`)**, sửa `shard-1:72` -> `pre_tool_use.rs:346-348`. |
| **`L1`–`L3`** | `LOW` | **ĐÃ ĐÓNG** | Tách sạch `confidence` (`EV-S3-10` `Verified`, `EV-S4-15` `Inferred`); `0` raw `exebox-` ID; quy tắc tên server gạch nối `agent-desktop` (`pre_tool_use.rs:1003`) tại `shard-4:31,32,76-77` & `research.md:139`. |

### Kết quả tái kiểm toán 6 trục (Vòng 2)
1. **`confidence` & Truy vết `[EV-*]` (`QC-I4`):** **PASS** — `evidence.jsonl` có **`66/66`** bản ghi duy nhất (`53 Verified`, `9 Inferred`, `2 Single-source`, `2 Unverified`); `research.md` (`165` dòng `<= 500`) trích đủ `66/66` (`missing=[]`, `uncited=[]`); `doc_lint.py` Rust & `TDQ_RUST_CLI=0` đều `0` vi phạm (`exit 0`).
2. **Mô phỏng `sim/`:** **PASS** — `bench_sim.py` có `45` hàm, max `39` LOC (`<= 50`), `0` `except: pass`, `host_mutated=False`, `tdq_khong_cham_may=True`, `pii_redacted=True`, `rust_binary_v2_live.all_match_mirror=True` (`8/8`).
3. **Ngân sách `AGY-Native v2.2.0`:** **PASS** — `AGENTS.md = 2,463 B <= 2,500 B` (dư `37 B`), `always-on = 3,538 B <= 5,000 B`, `5` plugin skills (`655 B`), `4` agents (`420 B`), `hooks.json = 5` entries / `3` events (`1,253 B`).
4. **Toàn vẹn chỉ-đọc, `0 .pyc` & sạch `PII` (`Q4`):** **PASS** — `git status --porcelain -- plugins hooks scripts skills tests .github == ""`, `0 .pyc` & `0 __pycache__`, `0` PII và `0` raw `exebox-` ID.

### Lưu ý nhỏ không chặn `PASS` (`LOW`)
- Câu chữ phụ ở `shard-4:41` (`vì đã nén 94%...`) và `shard-1:118` (`cắt > 90%`) sẽ được chuẩn hóa theo số đo chính thức **`88.12%` payload / `96.03%` name list** trong báo cáo cuối `reports/*.md`. Dao động thời gian tường `4.1 ms` ở Workflow #3 khi chạy tươi `bench_sim.py` (`7,599.6 ms` vs `7,595.5 ms`) là dao động bình thường của `launcher_ms`, còn mọi kích thước byte, số đếm kiểm toán và token (`4,325 tok / -59.95% / 1.92×`) bất biến 100%.
