# Shard 1 — Phẫu thuật Sâu 4 Pha Đầu (`Analysis`, `Interview`, `Spec`, `Plan` · `v2.7.0`, `dev@fef3b905`)

## Digest

Phẫu thuật đọc-chỉ `4` pha đầu trên `dev@fef3b905` ghi nhận **`16` bằng chứng `[MỚI]`** (`4`/pha) kèm **`4` neo `[KẾ THỪA]`** từ `mem-d1a7afe6`:
1. **`Analysis` (`EV-P1-01..05`):** `secondary_lenses` cắt cứng tối đa `2` nên nuốt thầm `"security"` (`state_cmd.rs:607-626`); leo thang `L0..L3` chỉ là luật chữ (`idle`/`quick` không kiểm file/LOC/auth); `Graphify` lệch 2 chế độ khiến `status` kẹt `stale` (`a962b827`) còn `query` không kiểm freshness; `tdq skill --match` gọi `agy plugin list` không timeout, rò cache về `.tdq-runtime/` gốc.
2. **`Interview` (`EV-P1-06..10`):** `analyze_chat_turns` đếm nhầm mọi `Stop` có `MARKER_KEYS`, bị reset khi mở request mới cùng `sid`, và `last_analyze_stop_ts` treo chưa flush khi rời `analyze` — lý giải `timing v2` chỉ có `4/95` dòng mang khóa này (`2/4` = `0`); `--no-ask-reason` + `R21` lọt skip giả/Q&A `22` ký tự và bỏ kiểm bảng 4 cột / `Góc nhìn đề xuất` / `7-Axis`.
3. **`Spec` (`EV-P1-11..15`):** `R14`/`R20` bỏ `0`/`1`, `p95`, `A1`/`A3`, `investigate` và không kiểm `§3c`; `§7` coi ngoặc đơn thiếu `?` là rỗng và back-edge không reset lượt; `Archify BA scaffold` bỏ `§1c`, bịa `line:1` cho file dự kiến và kẹt hash toàn tệp.
4. **`Plan` (`EV-P1-16..20`):** `check-all` lệch `approve plan` trên `4` cổng (`R15`, `§2b`, `Protected Ops`, `0`-ledger); `canonical_plan_sha256` bỏ hở đầu tệp trước `##` nhưng khóa cứng mọi `##` ngoài `[.]`; `phase=mode` và `preapprove` còn nhiều góc chết.

---

## 1. Pha `Analysis` (`EV-P1-01` .. `EV-P1-05`)

> **Nền `[KẾ THỪA]` (`1203` `EV-S1-01..03,05`, `EV-P1-05`):** Vẫn còn nguyên trạng `"nhung"` (`hardware-iot.json:40`) chiếm đoạt Prompt tiếng Việt, `cli/mod.rs:88-115` bỏ sót `"memory"` (`33.34 ms` fallback), `[TDQ:MEM]` bị mục `v2.6.1` `<agent-embed>` chiếm `400ch`, và tải tĩnh Pha 1 lên `59,619 B` (`17,754` R13 tok) do `tdq-deep/SKILL.md` (`8,233 B`) lọt khe `R13`.

### 1.1. Vì sao `secondary_lenses` mất `"security"` (`EV-P1-01`, `[MỚI]`, `[TDQ]`, `HIGH`)
- **Chặn trần cứng `2` thấu kính không cảnh báo:** Cả Rust (`state_cmd.rs:607-626`, `normalize_secondary_lenses`) lẫn Python (`tdq_state.py:298-314`, `_normalize_secondary_lenses`) đều duyệt danh sách đầu vào và `break` ngay khi `seen.len() >= 2` (`len(out) >= 2`). Khi gọi `tdq state set secondary_lenses=cto,code-build,security`, phần tử thứ 3 (`"security"`) bị **xóa thầm lặng** (`rc=0`, `0` cảnh báo stderr). Tương tự, `scanners.rs:1187` và `tdq_domains.py:470` cũng cắt `take(2)` / `[:2]`.
- **Thực chứng sống trên request hiện tại:** [spec/2026-12-14-1430-deep-phase-hang-audit.md:5](file:///Users/tdq/Documents/TDQ-Workflow-Antigravity/docs/tdq/spec/2026-12-14-1430-deep-phase-hang-audit.md#L5) khai báo `Secondary lenses: cto, code-build, security`, nhưng [state.json:96-99](file:///Users/tdq/Documents/TDQ-Workflow-Antigravity/docs/tdq/state.json#L96-L99) chỉ lưu `["cto", "code-build"]` — `"security"` biến mất hoàn toàn.
- **Thiếu kiểm chuẩn danh mục pack:** `validate_set_lens_field` (`state_cmd.rs:3137-3142`, `tdq_state.py:4505-4508`) chỉ kiểm kiểu chuỗi/mảng, không đối chiếu `load_domain_packs_rs` hay `resolve_domain_alias_rs` như `domain_id` (`state_cmd.rs:3090-3120`), nên chấp nhận cả tên lens giả hoặc alias chưa chuẩn hóa.

### 1.2. Cơ chế leo thang `L0 -> L1 -> L2 -> L3` (`EV-P1-02`, `[MỚI]`, `[TDQ]`, `HIGH`)
- **100% luật chữ, không có chốt máy chống tự hạ `L0` trên bài toán `auth`/đa module:**
  - `PreToolUse` (`pre_tool_use.rs:3578-3580`, `handle_edit_guard_v2`) trả `HookDecision::allow()` vô điều kiện hễ `active_req.is_empty() || effective_phase(state) == "idle"`. Không có bất kỳ bộ đếm số file (`> 2`), số dòng (`> 30` LOC) hay từ khóa nhạy cảm (`auth`/`payment`/multi-module) nào ép mở `init` (`L1/L2/L3`).
  - Khi đã `init` ở nhánh `quick` (`L1`), `run_approve_gates` cho `approve quick` (`state_cmd.rs:4068-4098`) chỉ chạy `check_brief_interview_gate` (`R21`), `R15` và `R14`; `doc_lint R20` (`doc_lint_cmd.rs:3622-3639`) bỏ qua các file ngoài `docs/tdq/spec/`. Do đó agent tự gắn `L0` hoặc ép `A4 auth` vào `quick` (`L1`) hoàn toàn không bị máy chặn (`product-discovery.md:7-10`, `SKILL.md:12,31` chỉ là nhắc chữ).

### 1.3. `Graphify` staleness hai chế độ & `query` mù (`EV-P1-03`, `[MỚI]`, `[TDQ]`, `MEDIUM`)
- **Lệch hai cơ chế provenance:** `finish_cmd.rs:939-959` (`step_graphify`) chạy `graphify extract . --code-only` (tạo [graphify-out/.graphify_build.json](file:///Users/tdq/Documents/TDQ-Workflow-Antigravity/graphify-out/.graphify_build.json#L1) `{"code_only": true}` ngày Dec 11), không bao giờ cập nhật `graphify-out/tdq-full-manifest.json`. Trong khi đó `tdq_graphify.py:11,15-18,97-113` kiểm `tdq-full-manifest.json` bằng cách băm toàn bộ `INPUT_SUFFIXES` gồm cả `.md`, `.json`, `.txt`, `.yaml`. Vì mọi request TDQ đều sửa `docs/tdq/`, `tdq graphify status --json` **vĩnh viễn `stale: true`** (đo thực tế trên `dev@fef3b905`: `generated_at: "2026-10-20T03:50:24.812166+00:00"`, `built_at_commit: "a962b82743b60ea7304ef641aaa4b9d5fe91a880"` — cũ gần 2 tháng).
- **`query` không kiểm freshness:** `_query_graph` / `_cmd_query` (`tdq_graphify.py:188-225,254-269`) không gọi `freshness()`, âm thầm trả node cũ của `a962b827` trong `analyze:recon`, còn `post_tool_use.rs:63-72` & `command_parser.rs:2006-2014` vẫn tính là đã khảo sát Graphify hợp lệ.

### 1.4. `tdq skill --match`, `domain-probes.json` & tải đầu pha (`EV-P1-04`, `[MỚI]`, `[TDQ]`, `MEDIUM`)
- **`tdq skill --match` thiếu timeout & rò cache:** `skill_cmd.rs:586-608` (`query_agy_plugins`) gọi `Command::new(agy_bin).args(["plugin", "list", "--json"]).output()` **không có timeout** (khác Python `skill_inventory.py:423-426` đặt `timeout=5`), ghi cache vào `.tdq-runtime/agy-plugins-cache.json` ở **thư mục gốc repo** thay vì `docs/tdq/.tdq-runtime/` (`skill_inventory.py:450` cũng vậy). Ngoài ra `--match` (`skill_cmd.rs:921-926`) ẩn toàn bộ `FRAMEWORK_SKILLS` trừ khi có `--include-framework`, còn `analyze-research.md:18` lại chỉ dẫn fallback bằng `--loc` (`filter_records` `L955-971`) vốn giữ lại cả các skill không khớp thuộc `workspace`/`plugin:tdq-workflow*`.
- **`domain-probes.json` ghi đè mù & tải pre-triage:** `scanners.rs:1633-1663,1693` (`tdq_domains.py:920-951`) ghi `docs/tdq/.tdq-runtime/domain-probes.json` không gắn `active_request`/`slug` và không có cờ `--no-write`; mọi lần gọi `tdq domains route` thử nghiệm đều ghi đè probe của request đang chạy (vốn được `pre_tool_use.rs:4509,4524` tiêm vào `[TDQ:CONSULT]`). Đồng thời `tdq-deep/SKILL.md:13-14,19,24` yêu cầu chạy `domains route` trước `init` và ép đọc `interview.md` + `product-discovery.md` (`14,465 B` / tổng `13.1–59.6 KB` ở Pha 0–1) trước khi xác định xong nhánh `L0` hay `L1`.

---

## 2. Pha `Interview` (`EV-P1-06` .. `EV-P1-10`)

> **Nền `[KẾ THỪA]` (`1203` `EV-S1-07,08`, `EV-P1-10`):** Vá `M2` (`stop_streak.rs:289-308`) đã chặn payload vỏ rỗng, nhưng `scripts/doc_lint.py:1342` vẫn sập `TypeError` trên Python `3.9.6` macOS và `R21` chưa lọc fence/bảng (`doc_lint_cmd.rs:3913-3976`).

### 2.1. Bốn lỗ hổng đếm `analyze_chat_turns` & `analyze_chat_wait_sec` (`EV-P1-06`, `[MỚI]`, `[TDQ]`, `HIGH`)
1. **Đếm giả lượt không hỏi (`stop_streak.rs:289-308,335-338`):** `has_interactive_stop_turn` tăng `analyze_chat_turns` trên **mọi** lượt `Stop` không `internal` khi `phase == "analyze"` có `MARKER_KEYS` (`response`, `message_id`, `last_assistant_message`...) hoặc `prompt` — kể cả lượt agent chỉ báo *"đang đọc file..."* mà không có câu hỏi hay bảng Markdown nào.
2. **Bỏ sót lượt khi thiếu `--deep-only` hoặc thiếu marker (`stop_streak.rs:224-266,322-340`):** Chỉ `handle_stop_deep_only` gọi `record_analyze_chat_turn`; đường `handle_stop_streak` chuẩn và subagent (`L327`) không bao giờ ghi, và nếu Host bỏ trống `MARKER_KEYS` khi `Stop`, `analyze_chat_turns` kẹt `0`.
3. **Ghi đè chéo request trên cùng `sid` (`stop_streak.rs:311-316`):** `turn-meta-<sid>.json` lưu duy nhất `analyze_request_slug` theo `session_id`; mở request thứ 2 trong cùng phiên sẽ reset `analyze_chat_turns = 0`, xóa sạch thống kê của request trước (`sum_analyze_chat_stats` tại `storage.rs:633` lọc đúng `meta.analyze_request_slug == slug`).
4. **Rò `last_analyze_stop_ts` chưa flush (`pre_tool_use.rs:2630-2662` vs `user_prompt_submit.rs:20-81` & `post_tool_use.rs:940-1028`):** `UserPromptSubmit` và `PostToolUse` không bao giờ cộng `analyze_chat_wait_sec`. Chỉ `PreToolUse` (`L4612 -> L2643`) mới flush khi `effective_phase(state) == "analyze"`. Nếu rời pha hoặc đóng phiên trước tool call kế tiếp, `last_analyze_stop_ts` bị treo vĩnh viễn — xác minh trực tiếp trong [turn-meta-b2de88d4](file:///Users/tdq/Documents/TDQ-Workflow-Antigravity/docs/tdq/.tdq-runtime/turn-meta-b2de88d4-1afa-4cd2-993a-7a646e294238.json) còn sót `"last_analyze_stop_ts":"2026-12-13T13:19:34Z"`.

### 2.2. Vì sao `timing v2` chỉ có `analyze_chat_turns` ở `4/95` dòng lịch sử (`EV-P1-07`, `[MỚI]`, `[TDQ]`, `HIGH`)
Kiểm tra trực tiếp `236` dòng [docs/tdq/timing.jsonl](file:///Users/tdq/Documents/TDQ-Workflow-Antigravity/docs/tdq/timing.jsonl) (`140` `v1` + `95` `v2` lịch sử tới `2031` + dòng `236` `1203`) cho thấy:
- **`91/95` dòng `v2` đầu (`lines 141-231`, đến `2026-12-11-0127`) hoàn toàn thiếu khóa `analyze_chat_turns`:** Vì trường này mới được thêm ở đợt `2026-12-13-1633` (`timing_cmd.rs:2050-2056`, `tdq_timing.py:851,1016-1041`) và không có cơ chế backfill từ transcript.
- **Chỉ `4/95` dòng lịch sử (`lines 232-235`; thành `5/96` nếu tính `1203` ở dòng `236`) có khóa này — và `2/4` mang giá trị `0 / 0.0`:**
  - Dòng `232` (`1633-interview-2-0-plain-chat`): `turns=0, wait=0.0` — self-bootstrap (giai đoạn `analyze` chạy trước khi binary mới có `record_analyze_chat_turn`; xác nhận ở [turn-meta-e5beae49](file:///Users/tdq/Documents/TDQ-Workflow-Antigravity/docs/tdq/.tdq-runtime/turn-meta-e5beae49-f654-4e82-b9dd-83c8583cca15.json) chỉ có `active_hat_req`, thiếu `analyze_request_slug`).
  - Dòng `233` (`1817-grounded-rec-v261`): `turns=0, wait=0.0` — chạy miễn trừ `--no-ask-reason followup` ([brief/1817:2](file:///Users/tdq/Documents/TDQ-Workflow-Antigravity/docs/tdq/brief/2026-12-13-1817-grounded-rec-v261.md#L2)).
  - Chỉ `2/95` (`2.1%`) lịch sử (`234` `1952`: `8 / 1204s`; `235` `2031`: `1 / 122s`, plus `236` `1203`: `1 / 193s`) có số lượt thực `> 0`.

### 2.3. Kẽ hở `--no-ask-reason` & thiếu kiểm chuẩn bảng 4 cột / `Góc nhìn đề xuất` / `7-Axis` (`EV-P1-08`, `EV-P1-09`, `[MỚI]`, `[TDQ]`)
- **Bypass 3 lớp với `--no-ask-reason` + `R21` (`EV-P1-08`, `HIGH`):**
  1. `parse_interview_skip` (`doc_lint_cmd.rs:3899-3911`, `state_cmd.rs:2766-2799`) chấp nhận mọi chuỗi `>= 20` ký tự sau `<!-- interview-skip: prd|deterministic|followup — ... -->` (chỉ chặn `8` từ rỗng như `tbd`, `todo`, `n/a`) mà **không kiểm tra** `## Nguyên văn` có PRD hay yêu cầu tất định thật hay không.
  2. Khi có tag `interview-skip`, `check_brief_r21_lines` (`doc_lint_cmd.rs:4032-4041`) **bỏ qua hoàn toàn `## Hỏi đáp`**, chỉ đếm `>= 2` dòng `>= 10` ký tự trong `### Giả định & Bẫy` (`r21_concrete_items` `L3966-3975`: viết 2 gạch đầu dòng sáo rỗng vẫn PASS).
  3. Ngay cả khi không skip, `r21_is_substantive_qa` (`doc_lint_cmd.rs:3978-4001`) duyệt cả câu rỗng ruột dài `22` ký tự có `?` + từ khóa chung như `- Q1: scope? user ok`, và dòng 1 chứa `<!-- doc-lint: allow R21 -->` (`L226,4018`) sẽ vô hiệu hóa `R21` trong `tdq lint` (chỉ `state_cmd.rs:2830` ép `enforce_always=true`).
- **Bảng 4 cột, `Góc nhìn đề xuất` & `Pre-mortem` vs `7-Axis` không có chốt máy (`EV-P1-09`, `MEDIUM`):**
  - `interview.md:34-36,44-54,58` và `product-discovery.md:22-24` quy định bảng 4 cột (`Lựa chọn | Được | Vỡ nếu | Ví dụ cụ thể`), `Góc nhìn đề xuất` có căn cứ, và `7-Axis Radar` (`Scope/Output/Data/Errors/Scale/Compat/Ops`), nhưng `doc_lint` (`doc_lint_cmd.rs:4004-4043`) hoàn toàn không kiểm tra: (a) `Góc nhìn đề xuất` có dẫn `file:line`/số đo hay chỉ cảm tính (luật `unjustified_recommend_without_why` nhắc ở [brief/1817:19](file:///Users/tdq/Documents/TDQ-Workflow-Antigravity/docs/tdq/brief/2026-12-13-1817-grounded-rec-v261.md#L19) chỉ nằm trong eval corpus tĩnh), và (b) `### Giả định & Bẫy` có phủ các trục `Errors/Scale/Compat/Ops` hay không (`R21` chỉ đòi 1 dòng bất kỳ; thực tế [brief/1430:36-45](file:///Users/tdq/Documents/TDQ-Workflow-Antigravity/docs/tdq/brief/2026-12-14-1430-deep-phase-hang-audit.md#L36-L45) chốt `Q1..Q3` mà không có ánh xạ `7-Axis`).

---

## 3. Pha `Spec` (`EV-P1-11` .. `EV-P1-15`)

> **Nền `[KẾ THỪA]` (`1203` `EV-S1-09..11`, `EV-P1-15`):** `tdq-spec/SKILL.md:14` vẫn xếp sai `§1` vào Zone 1; `R16`/`R18` dùng `split_whitespace()` thổi `1.4x–1.7x` tiếng Việt; `R20-7` và `PRE-SPEC-UX-AUDIT` bỏ `A1`/`A3`; `tdq_state.py:2925` fail-open Archify và đảo thứ tự cổng so với Rust.

### 3.1. Lỗ hổng `R14..R21` bỏ lọt Spec thiếu điều kiện biên / oracle (`EV-P1-11`, `EV-P1-12`, `[MỚI]`, `[TDQ]`)
- **`R14` & `R20-6`/`R20-7` dễ vượt qua (`EV-P1-11`, `HIGH`):**
  - **`R14` (`doc_lint_cmd.rs:1152-1162,1253-1289`):** Chỉ kiểm dòng bảng `^Q\d+$` trong `^##\s+6\.` (bỏ qua bullet hoặc heading không dấu chấm); loại trừ cứng số `0` và `1` (`!matches!(num.as_str(), "0" | "1")`); bỏ sót đơn vị `p95`/`p99`/`qps`/`rps`; và `L1283` chỉ đòi `v_do` chứa **bất kỳ 1 chữ số ASCII nào** (`"0"`, `"TBD 1"`, `"v2"` đều PASS `Đo trước`, còn `"retry"` PASS `Dự phòng`).
  - **`R20-6` & `R20-7` (`doc_lint_cmd.rs:3693-3715,3757-3790`):** `R20-6` chỉ khớp 1 từ khóa con trong `title + reason`, **không kiểm sự tồn tại của `§3c` hay bảng guard (`Trạng thái/Đầu vào | Điều kiện (Guard) | Kết quả | Xử lý an toàn`)**. `R20-7` chỉ chạy cho `A2`/`A4` (bỏ `A1`/`A3`/`A5`) và chỉ đòi `.any(...)` trên **1 dòng `INCLUDED` duy nhất** (các dòng `M2..Mn` còn lại có thể bỏ trống cột `Oracle` hoặc viết `TODO` vẫn PASS `doc_lint` vì `r20_check_rows` không kiểm `row.oracle`).
- **Miễn trừ toàn bộ `investigate` & non-code (`EV-P1-12`, `MEDIUM`):** `r14_loi` (`doc_lint_cmd.rs:1319`), `r19_requires_ux_audit` (`L3319-3341`), `r20_in_scope` (`L3633-3634`) và `check_spec_1c_traceability` (`L3848`) đều return sớm trên `is_investigate_doc` hoặc domain ngoài `SOFTWARE_R20_DOMAINS` — trái với kỳ vọng `tdq-spec/SKILL.md:16` về `§1c` domain-native khiến bảng `§1c` và ngưỡng `§6` trên `investigate` không có kiểm định tự động.

### 3.2. Kẽ hở `§7 back-edge` & Ma sát `Archify BA preview` (`EV-P1-13`, `EV-P1-14`, `[MỚI]`, `[TDQ]`)
- **`§7 back-edge` 2 kẽ hở (`EV-P1-13`, `MEDIUM`):** (1) `r19_is_empty_7_line` (`doc_lint_cmd.rs:3414`) xem mọi dòng bọc ngoặc đơn không có dấu `?` — ví dụ `(Chờ chốt fallback timeout trước khi viết Plan)` — là **rỗng (`PASS` `R19`)**; (2) Khi kích hoạt back-edge `spec -> analyze` (`tdq-spec/SKILL.md:17`), `state_cmd.rs:2774-2777,3002-3036` cho phép `tdq state set phase=analyze` không điều kiện và **không reset `analyze_chat_turns`**, nên agent có thể chạy ngay `set phase=spec` lại nhờ số lượt từ vòng cũ mà không cần hỏi lại câu hỏi `§7`.
- **`Archify BA preview` lệch cấu trúc & stale hash (`EV-P1-14`, `MEDIUM`):**
  - `tdq_archify.py:3224-3248` (`_parse_spec_modules`) chỉ quét `§2b`/`§3c`/`§2`, **bỏ qua hoàn toàn `§1c`** dù `archify-ba.md:15-16` yêu cầu ánh xạ 3 bucket `B3` vào `<= 6` `sub_flow.steps`.
  - `tdq_archify.py:3291,3367` bịa cứng `{"path": p, "line": 1, "end_line": 1}` cho mọi file ở `§2b` (kể cả file mới chưa tồn tại), mâu thuẫn trực tiếp với `archify-ba.md:13` (*"Never invent ... committed source lines for planned code"*); còn khi `§2b` rỗng, `L3370` bỏ luôn `sub_flow` khỏi `flow-overview`.
  - `state_cmd.rs:3688-3711` (`tdq_state.py:2888-2928`) kiểm `spec/<slug>-preview.manifest.json` băm toàn tệp `spec.md`, nên sửa bất kỳ dòng nào ở `§1c` hay `§6` (sau `PRE-SPEC-UX-AUDIT`) đều làm manifest thành `stale` (`Document digest mismatch`) và in gợi ý lệnh nội bộ `python3 scripts/tdq_archify.py render ...` (không chạy được trên repo ngoài).

---

## 4. Pha `Plan` (`EV-P1-16` .. `EV-P1-20`)

> **Nền `[KẾ THỪA]` (`1203` `EV-S2-01..07`, `EV-P1-20`):** `--emit-cards --from-spec` gãy khi thiếu `--files`; `team assign --plan` lỗi `RC=2`; `tcas_mode` chỉ đọc `.py` và Rust parse theo dòng lệch Python `ast.parse`; `.tdq-runtime/` tách đôi gốc vs `docs/tdq/`; `approve plan` đúc `spec-ledger` thừa cả cho `investigate` (xác minh sống tại [spec-ledger-1430](file:///Users/tdq/Documents/TDQ-Workflow-Antigravity/docs/tdq/.tdq-runtime/spec-ledger-2026-12-14-1430-deep-phase-hang-audit.json#L1-L45)); `tdq_bench` bỏ qua độ trễ Swarm.

### 4.1. `check-all` vs `approve plan` — lệch 4 cổng (`EV-P1-16`, `[MỚI]`, `[TDQ]`, `HIGH`)
Ngoài việc bỏ `check_spec_2b_covers_plan_cham` đã nêu ở `1203`, đối chiếu `plan_cmd::check_all` (`plan_cmd.rs:3519-3545`, `tdq_plan_scaffold.py:1936-1956`) với `run_approve_gates` (`state_cmd.rs:4014-4099`, `tdq_state.py:3140-3235`) lộ thêm **3 cổng lệch** khiến Plan PASS `--check-all` nhưng vẫn FAIL lúc `approve plan`:
1. **`R15` pre-approval (`state_cmd.rs:4090`):** `check-all` không gọi `r15_check_plan_file` (bỏ qua `ANTI-2` dummy test, `Ownership Map`, `<= 35` dòng/task, `Phân bổ Model & Effort`).
2. **`## Quyền lệnh bảo vệ` (`state_cmd.rs:4097`):** `check-all` không gọi `parse_protected_ops_section`, nên lỗi syntax/wildcard/Tier-1 chỉ nổ khi user đã duyệt và chạy `approve plan`.
3. **Sổ cái `0`-entry & `Spec:` vắng mặt:** `check-all` không kiểm `extract_plan_ledger_spec` (`entries.is_empty()` ở `state_cmd.rs:4017`) và dùng `Some(_) => {}` (`plan_cmd.rs:3541`) bỏ qua im lặng nếu đường dẫn `Spec:` không tồn tại trên đĩa.

### 4.2. `Quyền lệnh bảo vệ` (`preapprove`), `phase=mode` bounce & `team assign` (`EV-P1-17`, `EV-P1-19`, `[MỚI]`, `[TDQ]`, `MEDIUM`)
- **4 ma sát `preapprove` (`EV-P1-17`):**
  1. [plan-template.md:62-66](file:///Users/tdq/Documents/TDQ-Workflow-Antigravity/skills/tdq-plan/references/plan-template.md#L62-L66) đặt ví dụ mẫu `- mcp:<server> — ...`, bị `is_valid_protected_op_key` (`plan_cmd.rs:2656-2672`) từ chối nếu copy mà quên xóa dấu `< >`.
  2. `resolve_active_plan_grants` (`pre_tool_use.rs:3827-3859`) trả `None` **im lặng** khi `ops_section_sha256` lệch (không báo user rằng mục `Quyền lệnh bảo vệ` đã bị sửa sau duyệt).
  3. `check_shell_tier2_git` (`pre_tool_use.rs:4222-4232`) chặn mọi `role_opt.is_some()` trước khi kiểm `check_plan_preapproved_git`, khiến subagent không bao giờ dùng được `git:worktree-clean` dù đã pre-approve.
  4. `compute_ops_sha256` (`plan_cmd.rs:2727-2740`) chỉ băm danh sách gốc trong Plan, không băm kèm `pre_approved_ops_excluded` (`state_cmd.rs:3948`).
- **`phase=mode` bounce & `team assign` (`EV-P1-19`):** `read_plan_declared_mode` (`state_cmd.rs:3645-3669`) chỉ quét `60` dòng đầu và bắt token đầu tiên (`"main hoặc subagent"` → `"main"`). Nếu bounce vào `phase="mode"`, `record_approval_fields` (`L3959-3973`) đã bật `plan_approved=true` trước đó nên khi gọi lại `approve plan --mode ...`, `handle_already_approved` (`L3846-3860`) nhảy nhánh in `ℹ️ plan was already approved...` thay vì banner xác nhận chuẩn. Đồng thời trên thực địa [team/2026-12-14-1430.json:19-46](file:///Users/tdq/Documents/TDQ-Workflow-Antigravity/docs/tdq/team/2026-12-14-1430-deep-phase-hang-audit.json#L19-L46), `team_cmd.rs:495-496,786-787` vẫn ép `T1.2` và `T2.1` thành `tu_lam / mcp` dù đang chạy Swarm/subagent đọc-chỉ (`investigate`).

### 4.3. Rủi ro bất đối xứng của `canonical_plan_sha256` (`EV-P1-18`, `[MỚI]`, `[TDQ]`, `HIGH`)
Đối chiếu `canonical_plan_sha256_str` (`storage.rs:162-211,253-304`, `tdq_state.py:800-874`) với `check_approved_plan_edit` (`pre_tool_use.rs:3411-3457`):
- **Hở phần đầu trước `## ` đầu tiên (`storage.rs:275`):** `start = lines.iter().position(|l| l.starts_with("## ")).unwrap_or(0)` loại bỏ toàn bộ dòng `# PLAN`, `Spec:`, `Mode thực thi:`, `> **Tóm tắt dễ hiểu:**` khỏi digest — có thể sửa tự do các dòng này sau khi `plan_approved=true` mà không đổi `plan_sha256`.
- **Khóa cứng mọi mục `##` ngoài task checkbox (`storage.rs:283-301`, `pre_tool_use.rs:3428-3434`):** Từ `## ` đầu tiên trở đi, mọi sửa đổi ngoài việc đổi dấu `[ ]`/`[~]`/`[x]`/`[>]` ở đầu bullet hoặc thêm `## QC vòng <N>` cuối tệp (như cập nhật ghi chú ở `## Cụm song song`, `## Luật file nóng`, `**Xong P1 khi**:`, tick kiểu `[-]`, hoặc heading `## QC` không đúng mẫu `is_qc_round_heading` `L162-187`) đều làm lệch `canonical_plan_sha256`, bị `PreToolUse` chặn `[TDQ:APPROVE]` ngay lập tức và làm gãy `verify_ledger_against_state_and_plan` (`storage.rs:2654`) khi chuyển pha `report`.
