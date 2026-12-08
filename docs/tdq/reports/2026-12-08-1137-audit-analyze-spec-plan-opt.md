# BÁO CÁO — Đánh giá Chất lượng & Tốc độ Phase Analyze, Spec và Plan (TDQ-Workflow v2.4.0)

Ngày: 2026-12-08 · Mã yêu cầu: `2026-12-08-1137-audit-analyze-spec-plan-opt` (điều tra Swarm 5 worker · `4/4` DoD)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Ba pha đầu của quy trình có kỷ luật chất lượng khá tốt nhờ rào chống đoán mò và khóa lệnh bảo vệ. Tuy nhiên, hệ thống chưa tối ưu về tốc độ và chi phí ngữ cảnh. Ba pha này chiếm gần ba mươi phần trăm thời gian làm việc vì còn cổng chọn chế độ ẩn và băm toàn kho khi nháp đặc tả. Ngoài ra còn có lỗi lặp nội dung và lệnh rơi về mã Python chậm. Báo cáo tổng hợp đủ bằng chứng kèm mười một cải tiến chia làm ba đợt ưu tiên.

**Trước request (trạng thái/flow):** Chưa có đánh giá định lượng riêng cho ba pha phân tích, đặc tả và lập kế hoạch trên kiến trúc Antigravity v2.4.0. Các điểm nghẽn trước đây mới nhìn tổng quát, chưa tách rõ phần chờ người dùng, phần công cụ và phần lặp ngữ cảnh.

**Sau request (trạng thái/flow):** Đã hoàn tất kiểm toán bằng năm worker Swarm song song, đo trực tiếp nhật ký thời gian, benchmark CLI và đối chiếu mã nguồn Python với Rust.

- **Về chất lượng:** Kỷ luật chốt phạm vi, phân vùng tóm tắt và khóa lệnh bảo vệ hoạt động tốt. Vẫn còn kẽ hở bỏ qua vòng lặp phụ thuộc, kiểm thử giả lập thô, tài liệu kiến trúc cũ và lỗi lint tiếng Anh.
- **Về tốc độ và token:** Lõi Rust chạy chỉ vài chục mili-giây nhưng bị chậm bởi cổng chọn chế độ ẩn, kiểm tra ngôn ngữ chạy trùng hai lần, băm nghìn tệp cho bản nháp và sơ đồ JSON cồng kềnh.

```mermaid
flowchart LR
    A["Pha Analyze: Sửa rơi mã 20 và kiểm LSP 5 giây"] --> B["Pha Spec: Thu gọn JSON 32 KB và băm theo phạm vi"]
    B --> C["Pha Plan: Gộp cổng Mode và 5 lượt kiểm R15"]
    C --> D["Lộ trình P0-P2: Giữ chất lượng, cắt mạnh độ trễ và token"]
```

**Đã test gì:** Phân tích toàn bộ `225` dòng `docs/tdq/timing.jsonl` (`85` bản ghi v2: `73 full`, `12 quick`; nhóm `>= 2026-11-29` gồm `18 full`); chạy benchmark trực tiếp `tdq-dispatch 2.4.0` so với `TDQ_RUST_CLI=0` trên macOS arm64; tái lập thực nghiệm các lỗi tại `tdq_rust_cli.py`, `tdq_lsp.py check`, `tdq skill --match --files`, `tdq archify verify`, `doc_lint` và `state_cmd.rs`; đồng thời để `w5-critic` kiểm chứng chéo toàn bộ số liệu của 4 worker `w1`–`w4`.

**Kết quả test:** Đạt **`4/4` DoD (`QC-I1`–`QC-I4`)** mức `full` tại [2026-12-08-1137-audit-analyze-spec-plan-opt.md](file:///Users/tdq/Documents/TDQ-Workflow-Antigravity/docs/tdq/qc/2026-12-08-1137-audit-analyze-spec-plan-opt.md):

### 1. Kết luận tổng quan: Đã tối ưu nhất chưa?
**Chưa.** Kiến trúc **đạt mức khá–tốt về kỷ luật chất lượng**, nhưng **chưa tối ưu về tốc độ thực thi thực tế, chi phí token đầu ra và độ đồng bộ giữa Python ↔ Rust**:
- **Số liệu thời gian thực (`docs/tdq/timing.jsonl`, `N=18` full gần đây `>= 2026-11-29` | `N=73` toàn v2 full):**
  - Nhóm gần đây (`N=18`): `analyze` trung vị **`460.5s` (`7.7m`)**, `spec` **`758.0s` (`12.6m`, tăng `+30%` so với `583s` lịch sử)**, `plan` **`381.5s` (`6.4m`)**, `mode` (khi xuất hiện, `n=4`) **`458.5s` (`7.6m`)** — tổng 3 pha đầu (`ASP`) trung vị **`1,796.0s` (`29.9m`)**, chiếm **`21.6%` thời gian non-idle**. Tính trên cả `N=73` bản ghi v2 full, `ASP` trung vị là **`2,498.0s` (`41.6m` / `29.2%` non-idle)**.
  - Trên Antigravity (`N=15`), **tool wait** của 3 pha đầu tăng lên `107s + 112s + 121s = 340s` (`5.7m`), cao gấp `1.7x–5.2x` so với Claude Code (`22.5s / 21.6s / 70.6s`). Phần còn lại (`54%–78%`) bị gộp vào `unattributed` do cả `17/17` phiên AGY đều lỗi `api_request_seconds = null` (`missing_pairs` giữa `USER_INPUT` và `PLANNER_RESPONSE`) và thời gian chờ user ở các cổng duyệt.
- **Chi phí soạn thảo tài liệu trước khi viết 1 dòng code (`analyze + spec + plan`):** Tốn **`1,079–1,625` dòng (`93.6–140.8 KB`, ~`24k–35k` output tokens)** across 4 file (`brief`, `spec`, `preview-drilldown.json`, `plan`), trong đó riêng `preview-drilldown.json` trung bình **`715` dòng / `32.4 KB`** (~`7.4k` tokens, nặng hơn cả `spec.md` `~6.8k` tokens) và **4/6** bản `report-drilldown.json` sau đó viết lại từ đầu (`0` `node_id` dùng chung).

### 2. Những phát hiện kỹ thuật quan trọng (có tái lập thực tế)
1. **`[CRITICAL]` `scripts/tdq_rust_cli.py:237-266` rơi im lặng về binary cũ và trả `{}` (`exit 0`):** Khi `tdq-dispatch 2.4.0` trả `DELEGATE_EXIT = 20` để nhờ Python xử lý, vòng lặp `try_run_rust_cli` tiếp tục chạy xuống candidate #3 (`hooks/rust/tdq-dispatch/target/release/tdq-dispatch`, bản cũ 24/11) với `single_spawn=True` (bỏ qua check `--version`), khiến các lệnh như `python3 scripts/tdq_state.py init` (khi repo có code), `set phase=idle`, `set plan_file`, `approve spec/plan` in ra `{}` và thoát `0` mà **không hề cập nhật trạng thái hay chạy gate**.
2. **Rust `state_cmd.rs` bỏ không nhiều cổng đã code sẵn trong Rust:** `approve spec` (`state_cmd.rs:2025,2326`) và `approve plan` (`state_cmd.rs:1713,2321`) luôn trả `exit 20` về Python dù `doc_lint_cmd.rs` đã có sẵn `R14` và `R15` bằng Rust, và `archify_status.rs` đã hỗ trợ manifest scoped. Điều này cũng làm `test_rust_parity_plan_preapprove.py` vô tình chạy Python thay vì Rust!
3. **`tdq_lsp.py check` mất `4.94–5.17s` và hay fail giả (`rc=3`):** Chạy `agent-lsp doctor` **2 lần** (`2.50s + 2.23s = 4.74s`, chiếm `94.1%` tổng thời gian); Rung 2 bỏ qua `~/.gemini` khi máy có `~/.claude`; Rung 6 chỉ tìm `Cargo.toml` ở gốc repo thay vì gốc module và quét nhầm `plugins/` + `docs/` vào `javascript:.`; `smoke_lsp` chạy `doctor` không lọc theo ngôn ngữ repo nên fail theo `jdtls` (Java).
4. **Cổng `phase="mode"` ẩn & xung đột Express (`quick`):**
   - `ROW_PLAN` (`state_cmd.rs:106`) bảo không hỏi mode trong Plan gate (trái với `tdq-plan/SKILL.md:26`), khiến hễ user duyệt ngắn gọn không ghi `main`/`subagent` là phát sinh thêm phase `mode` (**`15/15` request trước R17 tốn `305.0s` trung vị; `4/18` request gần đây tốn `458.5s` trung vị**).
   - Ở `quick`: `approve quick` (`build`) bí mật bắt buộc phải có `plan/<slug>-flow.html` (`--type flow` tại `state_cmd.rs:2028-2055`) dù skill không nhắc tới, thiếu kiểm tra `R14`, đồng thời `swarm.ask_lanes` vẫn bật hỏi Swarm trên cả `quick`.
5. **Xung đột & khoảng trống bộ lint / Plan:**
   - `tdq-spec/SKILL.md:10` bắt chép nguyên văn `Mặt LOẠI` từ Brief vào Spec `§1` (Zone 1), đụng trực tiếp giới hạn `<= 3` backtick/100 từ của `R18` (3/5 brief tháng 12 đạt `11.1–16.7` backtick/100 từ).
   - `68.1%` số dòng `§3b` (`291/427` dòng `NỀN`/`KHÔNG`) chỉ chép lại từ Brief mà không có consumer phía sau; `§2b` (`R10`) bị `tdq plan --from-spec` bỏ qua (chỉ đọc `§3c`); `_r19_has_file_waiver` khớp nhầm cả comment nằm trong backtick; `R8/R10/R16/R19` gãy với Spec `--lang en`.
   - `tdq plan --emit-cards` (`688 ms`, `25.6 KB`) vẫn chạy Python, hỏng khi `§3c` là văn xuôi, và gộp mọi `--files` vào một thẻ `T1.1` nếu chưa có file plan nháp; `check_wave` tự cắt vòng lặp `Cần:` trong im lặng thay vì báo lỗi; `tdq_bench.py` (`462–513 ms`) bỏ qua `(eNm)` và vẫn tính phí barie theo wave thay vì `Ready-Queue cap=6`.
   - `tdq archify verify` khi stale do khác biệt `CRLF/LF` (`manifest.json`) in ra tới **`146.6–149.4 KB` (~`37k` tokens)** vào stdout.
   - `hooks/rust/.../pre_tool_use.rs:3062-3068` chặn ghi Swarm UI `plan.json` ở pha `analyze`/`plan` (`[TDQ:APPROVE]`), và `docs/kien-truc.md` / `tools/patches/agy_manifests.py` đã lỗi thời nghiêm trọng so với v2.4.0.

### 3. Lộ trình 11 cải tiến đề xuất (xếp hạng P0 → P2)

| Nhóm | Hạng mục tối ưu & Vùng chạm chính | Lợi ích Chất lượng | Lợi ích Tốc độ / Token | Rủi ro / Công sức |
|---|---|---|---|---|
| **P0-1** | **Chặn fallthrough `DELEGATE_EXIT=20` trong `tdq_rust_cli.py` & dọn `target/release/` cũ** (`scripts/tdq_rust_cli.py` + bản sao plugin) | **Rất cao:** Dứt điểm lỗi `{}` exit `0` bỏ qua state & gate khi gọi qua Python | Giảm process probe thừa trên lệnh delegate | Rất thấp / Nhỏ (~10 dòng, không cần build Rust) |
| **P0-2** | **Gộp hẳn `phase="mode"` vào Plan Gate & sửa drift `approve quick` (`--type flow`, `Swarm`, `R14`)** (`state_cmd.rs`, `tdq_state.py`, `tdq-config.json`, `skills/`) | **Cao:** Xóa mâu thuẫn `ROW_PLAN` vs `SKILL.md`, hết kẹt `approve quick` & thêm `R14` nhẹ cho `quick` | **Tiết kiệm 1 vòng chat (`~305–459s` trung vị)** khi duyệt Plan + bỏ 1 lần render flow & prompt Swarm trên `quick` | Thấp / Nhỏ–Vừa (cần build Rust 3 OS) |
| **P0-3** | **Nối thẳng Rust `R14`, `R15`, `archify_status` trong `state_cmd.rs`** (`state_cmd.rs`, `doc_lint_cmd.rs`, `archify_status.rs` + test parity) | **Cao:** Kích hoạt thật Rust `compute_preapprove_fields` & kiểm tra `document_path`, sửa lệch múi giờ UTC | Loại bỏ Python cold-start ở mọi lần `set plan_file`, `approve spec/plan/quick` | Thấp / Vừa (hàm Rust đã có sẵn) |
| **P0-4** | **Khoanh vùng manifest `--evidence-kind planned`, chuẩn hóa `\r\n->\n`, loại `.venv*`/`.tdq-runtime`, giới hạn stdout `verify`** (`tdq_archify.py`, `archify_artifacts.py`, `archify_status.rs`) | **Cao:** Dứt điểm báo `stale` giả vì CRLF giữa Windows/macOS (`919` lỗi giả) | Xóa manifest nháp `191–282 KB`, giảm `-321 ms`/lần hash, chặn burst **`149 KB` (~37k tokens)** | Thấp / Nhỏ–Vừa |
| **P0-5** | **Sửa `tdq_lsp.py check` chạy `doctor` 2 lần & fail giả Rung 2/6/`smoke_lsp`** (`tdq_lsp.py`, `lsp_module.py`, `tdq_setup.py`, `config_cmd.rs`) | **Cao:** Khôi phục cổng LSP thật thay vì phải dùng `--bo-qua-lsp` ở mọi request | Rút `tdq_lsp.py check` từ **`5.17s -> ~0.3–2.6s` (`-4.74s`)** | Thấp–Vừa / Vừa |
| **P1-1** | **Thu gọn `preview-drilldown.json` (`L1–L2`) & tái sử dụng sang `report-drilldown.json`** (`archify-ba.md`, `archify_portal.py`, `archify_registry.py`) | **Trung bình–Cao:** Sửa link chết `Archify SKILL.md`, giữ liên thông `node_id` Spec → Report | Tiết kiệm **`~4k–8k` output tokens + `1–2` lượt sửa** mỗi Spec | Vừa / Vừa |
| **P1-2** | **Giảm trùng lặp `brief ↔ spec ↔ plan` & sửa lỗi `Mặt LOẠI`/R8/R10/R16/R18/R19/i18n** (`tdq-spec`, `tdq-plan`, `doc_lint.py`, `doc_lint_cmd.rs`) | **Cao:** Hết kẹt `Mặt LOẠI` vs R18, hết tự miễn R19 trong backtick, hỗ trợ Spec `--lang en` | Cắt `68.1%` dòng `§3b` thừa, bỏ bảng lặp `§1b`/`§2b`/Plan Before-After (`~2k–4k` tokens) | Vừa / Vừa–Cao |
| **P1-3** | **Rút gọn `domain-deep-workflow.md` + `tdq-deep/SKILL.md`, cập nhật `docs/kien-truc.md` & `tools/patches/`** (`rules/`, `skills/`, `docs/`, `tools/patches/`, `skill_tokens.py`) | **Cao (An toàn):** Sửa mâu thuẫn thứ tự tìm kiếm `LSP` vs `Grep`, chặn `build_agy_plugin.py` ghi đè rule v1 hỏng plugin | Giảm `~6–8 KB` (`~1.8k–2.5k` tokens) ngữ cảnh trùng lặp | Thấp–Vừa / Vừa |
| **P1-4** | **Gộp Step 3–5 Plan + port `--files`/`--emit-cards` sang Rust + siết `check_wave`/`Ownership Map`/`Test:`** (`plan_cmd.rs`, `finish_cmd.rs`, `tdq_plan_scaffold.py`, `doc_lint*`) | **Cao:** `check_wave` báo fail khi `Cần:` có vòng lặp, hỗ trợ `Interface:`, bắt `Test: \`true\`` | Gộp `6–8` lệnh xuống `2–3` (hoãn `team assign/wave`, `finish` bỏ re-lint & hash repo); `--emit-cards` `688ms -> <30ms` | Vừa / Vừa–Cao |
| **P1-5** | **Sửa `tdq skill --match --files` leak, ghép cặp API AGY, `_matches_slug` & `STATE.md`** (`skill_cmd.rs`, `skill_inventory.py`, `tdq_transcript.py`, `timing_cmd.rs`, `tdq_timing.py`, `state_cmd.rs`) | **Cao:** Hết đôn giả `tdq-deep`, đo được `api_request_seconds` thật trên AGY (`17/17` đang null), chặn rò `role_telemetry` Nov-21 | Giảm nhiễu B0 và sửa thrashing cache khi Swarm chạy song song | Thấp–Vừa / Vừa |
| **P2-1** | **Mở ngoại lệ Swarm `plan.json`, nối `handle_subagent_dispatch`, thêm CLI `tdq_graphify` & nâng cấp `tdq_bench` (`(eNm)` + `Ready-Queue`)** (`pre_tool_use.rs`, `hooks.json`, `tdq_bench.py`, `tdq_graphify.py`, `tdq-explorer.md`) | **Trung bình:** Swarm `plan.json` ghi được trong `analyze`/`plan`; `tdq bench` phản ánh đúng `Ready-Queue cap=6` | Hết retry hook thừa & bỏ trễ `513 ms` Python `bench` | Vừa / Vừa |

**Đầu ra:**
- Báo cáo phân tích: `docs/tdq/reports/2026-12-08-1137-audit-analyze-spec-plan-opt.md`
- Hồ sơ QC: `docs/tdq/qc/2026-12-08-1137-audit-analyze-spec-plan-opt.md`
- Brief: `docs/tdq/brief/2026-12-08-1137-audit-analyze-spec-plan-opt.md`
- 5 bản ghi chứng cứ Swarm: `docs/tdq/artifacts/2026-12-08-1137-audit-analyze-spec-plan-opt/{w1-telemetry,w2-analyze,w3-spec,w4-plan,w5-critic}.md`
- **Archify HTML:** `docs/tdq/reports/2026-12-08-1137-audit-analyze-spec-plan-opt.html`

**Giới hạn:** Request thuộc diện `investigate` (chỉ đọc, đo đạc và kiểm chứng; `0` tệp mã nguồn bị sửa); miễn cổng LSP khi `init` (`lsp_bo_qua` ghi nhận cho 3 module `javascript:.`, `python:.`, `rust:hooks/rust/tdq-dispatch`). Lưu ý số liệu `Agent Role Telemetry` bên dưới vẫn mang 15 dòng legacy `2026-11-20..21` do lỗi `_matches_slug` đã chỉ ra ở mục `P1-5`, và `api_request_seconds` hiển thị thiếu do lỗi `missing_pairs` trên AGY đã chỉ ra ở mục `P1-5`.

**Lệch spec chờ duyệt:** không có

**Git:** Đang trên nhánh `investigate/2026-12-08-1137-audit-analyze-spec-plan-opt` (tách từ `dev@8acd89bd`), chưa commit, chỉ có các tệp trong `docs/tdq/`.

## Thời gian
Request `2026-12-08-1137-audit-analyze-spec-plan-opt` · lane full · opened at 2026-12-08T11:37:27+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| idle | 0s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| analyze | 12 min | — [partial] | 30s [partial] | — [unavailable] | 30s [partial] | 11 min [partial] | 1 |
| qc | 0s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| Total | 12 min | — [partial] | 30s [partial] | — [unavailable] | 30s [partial] | 11 min [partial] |  |

Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
- api_request_seconds: missing_pairs,unreadable_or_uncertain_source;no_confirmed_span_in_window
- tool_call_seconds: unreadable_or_uncertain_source
- background_job_seconds: schema_has_no_confirmed_lifecycle
- observed_union_seconds: missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
- unattributed_seconds: wall_minus_observed_union;missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source

## Agent Role Telemetry

| Role | Runs | First pass | Rate | Retries | Avg elapsed | Models |
|---|---|---|---|---|---|---|
| self | 7 | 7 | 100% | 0 | — | — |
| tdq-qc-tester | 6 | 6 | 100% | 0 | — | — |
| tdq-implementer | 2 | 2 | 100% | 0 | — | — |

## Thân PR (soạn sẵn)
**Tóm tắt:** Kiểm toán chất lượng, độ trễ và chi phí token của 3 pha `analyze`, `spec`, `plan` (bao gồm Express `quick_analyze`) trên TDQ-Workflow v2.4.0 bằng Swarm 5 worker và lập lộ trình 11 cải tiến `P0`–`P2`. · **Trước/Sau:** [docs/tdq/reports/2026-12-08-1137-audit-analyze-spec-plan-opt.html](docs/tdq/reports/2026-12-08-1137-audit-analyze-spec-plan-opt.html) · **Đã kiểm:** `timing.jsonl` (`225` bản ghi), benchmark `tdq-dispatch 2.4.0` vs `TDQ_RUST_CLI=0`, tái lập `tdq_rust_cli.py {}`, `tdq_lsp.py check`, `tdq skill --match`, `tdq archify verify`, `doc_lint` & `tdq_meta_gate` (`4/4` DoD PASS). · **Rủi ro hồi quy:** `0` (`investigate` chỉ đọc, chưa chỉnh sửa mã nguồn).
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-08-1137-audit-analyze-spec-plan-opt.manifest.json -->
<!-- manifest_digest: be4b9a7639e5bcf6c3cac8805b339c93cd0fd7685f8a39f7265f9764558c6ece -->
<!-- tdq-archify-binding:end -->