# QC — Rà soát chất lượng và tối ưu TDQ-Workflow-Antigravity v2.0.0

Ngày: 2026-11-29 · Plan: ../plan/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.md (Vòng 1)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mức QC: ultra · Work kind: investigate

## Dev Behavior QC Card

- **Luồng mục tiêu:** Kiểm toán chỉ-đọc 1 vòng `TDQ-Workflow-Antigravity v2.0.0` trên 3 lớp (`repo root` · `plugins/tdq-workflow-agy/` · `~/.gemini/config/plugins/tdq-workflow-agy/`) qua 4 Shard song song (`T1.1`–`T1.4`), hợp nhất `evidence.jsonl` (`T2.1`) và phản biện Red-Team độc lập (`T2.2`).
- **Kết quả tổng thể:** **PASS (`Q1`–`Q4` và `QC-I1..I4` mức `ultra`)** · Zero-edit ngoài `docs/` xác nhận sạch (`git diff --name-only dev` chỉ chứa `docs/tdq/**`, `0 .pyc` ở plugin và bản cài local).

## Bảng kết quả QC & DoD (`Q1`–`Q4`)

| # | Hạng mục kiểm | Lệnh / Phương thức kiểm chứng | Kết quả thực tế | Trạng thái |
|---|---|---|---|---|
| Q1 (`QC-I1`) | Toàn vẹn bằng chứng `[EV-*]` | `tdq_team.py evidence merge` + kiểm `evidence.jsonl` (`26` bản ghi từ 4 shard, `0` placeholder, đủ `source` thật) | `26/26` bản ghi hợp lệ (`s1`: 9, `s2`: 6, `s3`: 6, `s4`: 5) | **PASS** |
| Q2 (`QC-I2` & `QC-I4`) | Đối chiếu snapshot thô `raw/*.txt` & gán nhãn tin cậy | Đọc trực tiếp `raw/EV-S1-01..08.txt`, `EV-S2-01..05.txt`, `EV-S3-01..06.txt`, `EV-S4-01..07.txt` + kiểm nguồn Rust `storage.rs:623,677` & `stop_streak.rs:295` | 100% phát hiện `P0`/`P1`/`OPT-High` khớp `raw/` và mang nhãn `Verified` \| `Inferred` rõ ràng | **PASS** |
| Q3 (`QC-I3` Red-Team `ultra`) | Phản biện độc lập toàn bộ `P0`/`P1`/`OPT-High` | Subagent `tdq-reviewer` (`75346e33`, host read-only) đối chiếu 4 báo cáo shard + `evidence-log.md` + tài liệu chính thức AGY (`antigravity.google/docs`) | **Bỏ 1 false-positive** (`call_mcp_tool`), **hạ mức 6 mục** (`2 P0→P1`, `4 P1→P2`), **bổ sung 1 P1 sót** (`Stop [>]`), chốt **`3` P0 · `15` P1 · `11` P2 · `7` OPT-High** | **PASS** |
| Q4 (`Phạm vi & Tài liệu`) | Ranh giới chỉ đọc, `doc_lint` & Archify HTML | `git diff --name-only dev` ngoài `docs/` = rỗng; `.pyc` = `0`; `doc_lint.py` trên Spec/Plan/QC/Report; `tdq_archify.py verify` | Chỉ chạm `docs/tdq/**`; `0 .pyc`; `doc_lint.py` exit `0`; Archify HTML báo cáo xác minh ở `T3.1` | **PASS** |

## Biên bản Phản biện Red-Team (`tdq-reviewer`, mức `ultra`)

1. **Giữ nguyên `3` P0 (`Verified`):**
   - `P0-1` (`82774331e67d`, `c3d177f5f8fc`): `plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64` và `tdq-dispatch-linux-x86_64` vẫn ở bản `0.111.0`, làm gãy hook/CLI v2.0.0 trên macOS và Linux.
   - `P0-2` (`9e2851911f04`): `install.py:181-186` fallback sang `scripts/tdq_hook_launcher.mjs` và `hooks/scripts/dispatch.py` đã bị xóa nếu kiểm binary native thất bại.
   - `P0-3` (`9e732f5a93bc`): `try_rtk_rewrite` (`pre_tool_use.rs:1458,1565`, `command_parser.rs:678`) làm mất ngoặc kép biến `$env:FOO="a b"` và tách `2>&1` tại `&`, gây lỗi cú pháp PowerShell và rewrite nhầm `ls -Force 2>&1` sang `rtk`.
2. **Hạ `2` P0 xuống P1 (`Verified`):**
   - `P1-1` (`c3d177f5f8fc`, `bb8ab6921e68`): `bin/tdq-dispatch.exe` (`0.111.0`) đứng trước `plugins/tdq-workflow-agy/bin/` trong `tdq_rust_cli.py:94` → hạ từ P0 xuống **P1** vì Python vẫn fail-safe và hoàn thành lệnh (không gây mất dữ liệu), dù gây cảnh báo `version mismatch` và mất đường nhanh Rust từ `scripts/`.
   - `P1-2` (`f524ce8d0ef1`): Thiếu **Approval UX Contract** ở `AGENTS.md`, `tdq-deep/SKILL.md:22`, `tdq-spec/SKILL.md:24`, `tdq-plan/SKILL.md:24`, `tdq-qc-report/SKILL.md:31`, `report-template.md:48` (`AskUserQuestion`) → hạ từ P0 xuống **P1** do là lỗi hướng dẫn prompt/UX (không làm hỏng dữ liệu), nhưng xếp đầu **Đợt 1** để xử lý ngay.
3. **Xác nhận `12` P1 từ 4 Shard + bổ sung `1` P1 phát hiện thực địa (`15` P1 tổng):**
   - Giữ P1 cho `S1 Q-02..04, Q-06, Q-07`, `S2 Q-S2-04 (=S4 P1#4)`, `S2 Q-S2-05 (=S3 Q2)`, `S2 Q-S2-06`, `S3 Q5`, `S3 Q6`, `S4 P1#3`, `S4 P1#5`. Lưu ý ở `S1 Q-03`: riêng việc không kiểm `sha256` MCP schema là do payload PreToolUse của AGY không gửi schema; nhưng 4 lệch còn lại (`docs/tdq/mcp-policy.json` bị bỏ qua, `type_text` thành `Read`, thiếu `defaults/mcp-policy.default.json` trong plugin, `quarantined_tools` chết) vẫn đủ giữ mức P1.
   - **Bổ sung P1 bị sót (`Verified` thực địa):** `stop_streak.rs:295` và `storage.rs:623,677` (`handle_stop_deep_only`) chỉ miễn trừ `[TDQ:UNFINISHED]` khi kế hoạch có dấu `[>]` (`dispatched_count > 0`), bỏ qua `[~]` và các subagent chạy nền bất đồng bộ — trong khi dấu `[>]` chưa hề được tài liệu hóa trong `SKILL.md` hay `plan-template.md`, gây chặn nhầm turn cha đang chờ subagent.
4. **Hạ `4` P1 xuống P2 & Loại `1` False Positive (`Verified`):**
   - **Loại (`DROP`):** Nhận định ở `S3 Q3` rằng thiếu `call_mcp_tool` / `inheritMcp` làm subagent mất quyền LSP MCP là **false positive** — thực tế `tdq-explorer` vẫn gọi trực tiếp công cụ MCP hợp lệ theo `subagents.md`.
   - **Hạ P1 → P2 (`4` mục):** `S1 Q-05` (`tdq_setup_probe.mjs` `archify: not_found` chỉ xảy ra trong sandbox `_sandbox_env`), `S2 Q-S2-07 (=S3 Q7)` (`manifest.json` cũ không được `agy` đọc + `README`/`doc_lint`/`[TDQ:DOD]`), `S3 Q4` (`${PLUGIN_ROOT}` rỗng trong `run_command` là quy ước viết docs), và phần còn lại của `S3 Q3` (thiếu `mainAgent: false` và cấp `edit_file` cho `tdq-explorer`).
5. **Xác nhận `7` OPT-High (`Verified` sau gộp trùng):**
   - `OPT-1` (RTK spawn `42.8–55.5 ms` cho mọi candidate gồm `py -3 -c`), `OPT-2` (Caveman + `tdq_mcp_launcher.mjs` 5–6 process), `OPT-3` (52 script nhân bản `scripts/` ↔ `plugins/.../scripts/` + 14 `hooks/scripts/*.py` + `soul.md` trùng), `OPT-4` (tinh gọn 4 reference sát trần 95–99% và `domain-deep-workflow.md`), `OPT-5` (định tuyến `model: flash` cho `tdq-explorer`), `OPT-6` (`tdq_timing.py` `2.1s–3.5s` quét `83.57 MB` transcript live), `OPT-7` (`tdq_state.py next` tốn `+94 ms` rơi `rc=20`).

## Kết luận

**PASS (mức `ultra`)** — Toàn bộ phát hiện đã qua đối chiếu chéo và gạn lọc false positive; sẵn sàng lập Báo cáo tổng hợp + Archify HTML ở `T3.1` và in đầy đủ danh sách ra chat trước cổng chốt.
