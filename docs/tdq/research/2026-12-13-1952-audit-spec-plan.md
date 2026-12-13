# Báo cáo Nghiên cứu Chuyên sâu: Kiểm toán Hệ thống Spec & Plan (`TDQ v2.6.1`) & Kiến trúc Đề xuất **TDQ SDD 2.0**

- **Ngày:** `2026-12-13` · **Mã yêu cầu:** `2026-12-13-1952-audit-spec-plan` · **Baseline:** `TDQ-Workflow-Antigravity v2.6.1` (`ff64d588`)
- **Lane:** `full` · **Work kind:** `investigate` (100% Read-Only — 0 file mã nguồn bị sửa) · **Domain:** `deep-research` · **Persona:** `Principal Research & Root-Cause Lead` · **Mức QC:** `ultra`
- **Phương pháp điều phối:** Deep Research Swarm 4 worker chạy song song trên `gemini-4-hydrogen-xhigh` (`prompt-spec-auditor`, `engine-sdd-auditor`, `corpus-data-auditor`, `sota-sdd-architect`) + điều phối viên (`gemini-4-neon-xhigh`) đối chứng trực tiếp mã nguồn và kiểm định chéo 4 shard.
- **Quy ước độ tin cậy (`QC-RES`):** `[Verified]` = quan sát trực tiếp từ mã nguồn, dữ liệu corpus, lệnh thật hoặc nguồn sơ cấp 2025–2026; `[Inferred]` = suy luận kỹ thuật rút ra trực tiếp từ dữ liệu `[Verified]`; `[Disputed]` = quan điểm/quy định mâu thuẫn giữa các tài liệu hoặc nguồn độc lập.

---

## Tóm tắt Điều hành (BLUF)

1. **Nghịch lý "Phình chữ — Tụt chất lượng vòng 1" (`[Verified]`):** Giữa giai đoạn `2026-08..10` (pre-v2) và `2026-12-08..13` (`v2.4.2–v2.6.1`), số từ trung vị của Spec tăng **`+151%`** (`2,018.5 -> 5,074.5` từ) và Plan (luồng `full`) tăng **`+194%`** (`1,645.0 -> 4,833.0` từ), số dòng/task tăng gấp đôi (`9.9 -> 20.0`) trong khi số task giảm (`15.0 -> 12.0`). Thời gian trước khi viết dòng code đầu tiên (`analyze + spec + plan + mode`) chiếm trung vị **`37.2` phút** (`47.8` phút trong tháng 12) — **nhiều hơn cả thời gian code `implement` (`28.4` phút)**. Thế nhưng tỷ lệ rớt QC vòng 1 không giảm mà tăng vọt: **`14 / 15` (`93.3%`)** yêu cầu Deep gần nhất (`12 / 12 = 100%` các lượt `build`) đều **FAIL QC vòng 1**.
2. **4 lỗ hổng cưỡng chế nghiêm trọng làm "vô hiệu hóa ngầm" bộ luật SDD (`[Verified]`):**
   - **Lỗi vỡ mẫu — parser (`EV-P01`, CRITICAL):** `skills/tdq-plan/references/plan-template.md:61` viết nhãn `- Chạm / Sinh ra:`, trong khi toàn bộ 6 parser (`scripts/doc_lint.py:842`, `doc_lint_cmd.rs:1501`, `scripts/tdq_team.py:194`, `team_cmd.rs:264`, `plan_cmd.rs:367`, `scripts/tdq_state.py:3192`) chỉ nhận `Chạm:`/`Sinh ra:`. Kết quả: trên chính Plan `2026-12-13-1633` vừa làm, **10/10 task bị đọc ra `0` file**, tự động tắt toàn bộ `R15-Full` và `Ownership Map` mà vẫn trả `exit 0`.
   - **Tụt lùi Hook V2 (`EV-E01`, CRITICAL):** `hooks.json` gọi `handle_edit_guard_v2` (`pre_tool_use.rs:3355-3399`), hàm này **không hề gọi** `check_tick_gates` (kiểm `[~]` / 8-edit streak) hay `record_edit_observations`, bỏ qua mọi chỉnh sửa trong `docs/` (cho phép sửa lén Spec/Plan sau khi duyệt), và bỏ chết hai hàm rào vùng worktree trong Python (`ngoai_vung_khai`, `canh_bao_lach_luat` có `0` nơi gọi).
   - **Giả mạo trạng thái & chuyển pha không kiểm cổng (`EV-E02`, `EV-E03`, CRITICAL):** `tdq state set` (`state_cmd.rs:2656`, `tdq_state.py:4170`) chỉ kiểm 12 khóa và thả rỗng `_ => {}`, cho phép shell gán thẳng `spec_approved=true` / `plan_approved=true`; `approve` mặc định (không `--strict`) cho qua file thiếu thành `"legacy-unverified"`; khi `eval_enabled` tắt, `set phase=implement|qc|report` kiểm **0 điều kiện** (không kiểm đã duyệt, task mở, file QC hay `lech_spec`); và `--bo-qua-archify` ở pha `spec` vô tình tắt luôn cổng kiểm Report Archify ở `phase=idle` (`state_cmd.rs:2301`).
   - **Đứt gãy chuỗi truy vết Spec → Plan → Code → Test (`EV-E04`, HIGH):** `approve spec` không chạy full `doc_lint`; `approve plan` không chạy `plan --check-all` hay `doc_lint --pair`; `check_merge_gates` không đối chiếu `git diff` với `Chạm:`; Rust `storage.rs` thiếu `spec_sha256` drift parity; và `38.5%` (`5/13`) lượt báo `"không lệch spec"` thực chất có sai lệch ngầm giữa Spec và Báo cáo cuối.
3. **Lãng phí diễn giải lặp 2–3 lần & cạn kiệt ngân sách Prompt (`[Verified]`):** Bộ ba `Brief + Spec + Plan` (N=15 Deep gần nhất) nặng trung vị **`9,867` từ** (`p90 = 12,162` từ); **`56.9%`** từ khóa nội dung xuất hiện `>= 2` lần và **`26.7%`** xuất hiện cả 3 tài liệu (nhưng trùng 4-gram nguyên văn chỉ `6.7%` → LLM đốt token để **paraphrase lại cùng một nội dung 2–3 lần** qua `B0 <-> §3b <-> Dùng:`, `§6 <-> Plan DoD`, `§2c <-> Trước vs Sau`). Cùng lúc đó, `AGENTS.md` đã chạm **`2,452 / 2,500 B` (`98.1%`)** và 9/14 file `references/*.md` vượt `80%` trần `3,500` token.
4. **Định vị so với chuẩn SOTA SDD 2025–2026 (`[Verified]` về dữ kiện ngành · `[Inferred]` về đánh giá so sánh):** Đồng thuận ngành 2025–2026 (Böckeler Oct 2025 `SRC-08`, Thoughtworks Radar Vol. 33 Nov 2025 `SRC-09`, Eberhardt Nov 2025 `SRC-10`, RedMonk `SRC-11`, OpenSpec `SRC-16,24`, AWS Kiro GA + PBT `SRC-14,15`, Anthropic `feature_list.json` `SRC-18`, cùng cú mở rộng/chuyển trọng tâm sang Agent Skills Registry có chấm điểm bảo mật Snyk của Tessl năm 2026 `SRC-17,22,23`) bác bỏ cả **Spec-First dùng một lần** (sinh "thác nước bằng Markdown" & mục rữa sau khi code) lẫn **Spec-as-Source thuần túy**, hội tụ về **Risk-Tiered, Living Spec-Anchored SDD**. So sánh từ năng lực đã kiểm chứng (`[Inferred]`): TDQ `v2.6.1` **vượt mặt bằng ngành** ở 5 mảng (Hook Rust O(1), Two-Hat `CONSULT->GON` + `L0` + `R20 A1..A5`, static `--check-all`, Zone-1 `R16/R18` + `Archify BA`, Master Architecture Registry), nhưng **tụt lại ở 4 mảng cốt lõi**: chưa có Living Behavioral Specs (`OpenSpec` delta merge), EARS bị đẩy trễ sang Plan và thiếu mẫu `IF`/`WHILE`, dấu tick `[x]` thiếu sổ cái bằng chứng test máy kiểm (`feature_list.json`), và sao chép Constitution (`§4`/`§5`) lặp lại ở mọi Spec/Plan.
5. **Kiến trúc đề xuất — TDQ SDD 2.0 ("Living Delta-Anchored SDD") (`[Inferred]`):** Đề xuất lộ trình nâng cấp 3 đợt **`P0` (Vá ngay — Khóa lỗ hổng & Gỡ nghẽn) -> `P1` (Kiến trúc lại — Sổ cái Spec Ledger, EARS ở Spec, Cắt 35% lặp chữ, Khóa `Chạm:` ở Rust) -> `P2` (Living Delta Specs + PBT + Telemetry chống phình)**, giữ nguyên **100%** kỷ luật bất biến của hệ thống (`AGENTS.md <= 2,500 B`, `references/*.md <= 3,500` token, `hooks.json` đúng 3 event / 5 entry, `state.json` `schema_version = 6`).

---

## 1. Ma trận Nghiên cứu (`Research Matrix`)

| Trụ cột kiểm toán | Worker phụ trách | Tập dữ liệu / Nguồn kiểm chứng | Phương pháp kiểm tra | Kết luận chính | Độ tin cậy |
|---|---|---|---|---|---|
| **Shard 1 — Prompt, Rules & Templates** | `prompt-spec-auditor` | 20 file rules/skills/templates (`1,612` dòng, `153,229 B`) + `doc_lint.py` + `token-budget.json` + Plan `12-13-1633` | Kiểm toán byte/token, ma trận trùng lặp khái niệm, đối chiếu nhãn template vs parser thực tế | Phát hiện lỗi vỡ parser `Chạm / Sinh ra:` (`EV-P01`), 7 mâu thuẫn nội bộ (`C1..C7`), 9/14 refs >80% trần, lặp 3–7× | `[Verified]` (điều phối viên spot-check `plan-template.md:61`, `doc_lint.py:842`) |
| **Shard 2 — SDD Enforcement Engine** | `engine-sdd-auditor` | Rust `hooks/rust/tdq-dispatch/src/{main,storage,events/*,cli/*}.rs`, `hooks.json`, Python `scripts/{doc_lint,tdq_state,tdq_archify,tdq_plan_scaffold,tdq_team,tdq_rust_cli}.py` | Static control-flow audit từng hook, từng cổng `state set`/`approve`/`phase`, đối chiếu Rust vs Python & 10 luật `R8..R21` | Phát hiện tụt lùi `handle_edit_guard_v2` (`EV-E01`), giả mạo `state set` (`EV-E02`), chuyển pha rỗng & lỗi kép `archify_bo_qua` (`EV-E03`), đứt truy vết & `DELEGATE_EXIT=20` | `[Verified]` (điều phối viên spot-check `pre_tool_use.rs:3355`, `state_cmd.rs:2301,2467,2656`) |
| **Shard 3 — Empirical Corpus & Fidelity** | `corpus-data-auditor` | **221** Specs, **298** Plans (**220** paired), **271** Briefs, **217** QCs, **232** Reports, **233** `timing.jsonl` | Script `python3 -B` đo xu hướng theo 5 giai đoạn (`2026-07` → `2026-12-13`), Jaccard/Containment/4-gram trên N=15 cặp Deep, đọc thủ công 15 bộ Spec+Plan+QC+Report | Chứng minh Nghịch lý Phình chữ (`+151%` Spec / `+194%` Plan words), `56.9%` lặp `>=2x`, Pre-code `37.2m > implement 28.4m`, `14/15` (`93.3%`) FAIL QC R1, `85.7%` lỗi edge/security, `38.5%` lệch spec ngầm | `[Verified]` |
| **Shard 4 — SOTA 2025–2026 SDD Standards** | `sota-sdd-architect` + `coordinator` | **24** nguồn sơ cấp & độc lập (`sources.jsonl`: ISO 29148, EARS 2009, MADR v4, Oxide RFD, Adzic Manning 2011, C4, Spec Kit, AWS Kiro GA+PBT, OpenSpec + CodeMySpec 2026, Tessl + Snyk 2026, Anthropic, Cursor, Claude Code, Böckeler, Thoughtworks Radar Vol. 33, Eberhardt, RedMonk) | Đối chiếu chuẩn hóa đa nguồn (`>= 2` nguồn độc lập cho các luận điểm ngành; dẫn trực tiếp nguồn gốc sơ cấp cho chuẩn đơn lẻ), ma trận so sánh 8 chiều với TDQ `v2.6.1`, thiết kế kiến trúc SDD 2.0 | Xác lập vị thế TDQ dẫn đầu 5 mảng / tụt lại 4 mảng; chứng minh **Living Delta-Anchored SDD** là chuẩn thắng 2026 | `[Verified]` (dữ kiện chuẩn & đối thủ) · `[Inferred]` (phán quyết so sánh & kiến trúc mục tiêu) |

---

## 2. Kết quả Kiểm toán Tổng hợp theo 3 Trục Đánh giá

### 2.1 Trục 1 — Chất lượng Kỹ thuật & Kỷ luật Cưỡng chế (Real Enforcement vs Prompt Theater)

#### A. Các lỗi "Hỏng ngầm" & Lỗ hổng Bypass Cấp CRITICAL `[Verified]`

| Mã | Lỗi / Lỗ hổng | Vị trí mã nguồn chính xác | Tác động thực tế đã kiểm chứng |
|---|---|---|---|
| **EV-P01** | **Template Plan lệch nhãn parser (`- Chạm / Sinh ra:`)** | `skills/tdq-plan/references/plan-template.md:61` vs `scripts/doc_lint.py:842`, `doc_lint_cmd.rs:1501`, `scripts/tdq_team.py:194`, `team_cmd.rs:264`, `plan_cmd.rs:367`, `tdq_state.py:3192` | `cham_paths()` chỉ khớp tiền tố `chạm:`/`cham:`. Mọi Plan chép từ mẫu đều bị parse ra `[]` (`0` file) → `has_code=False` → **tắt ngầm `R15-Full`, `Ownership Map` và kiểm tra va chạm file**. Đã tái hiện thật trên `docs/tdq/plan/2026-12-13-1633-interview-2-0-plain-chat.md`: 10/10 task `T1.1..T4.2` trả `0` file, thiếu `- Logic cốt lõi:` vẫn `doc_lint = 0 lỗi` và `tdq plan --check-all = exit 0`. |
| **EV-E01** | **Tụt lùi Hook Edit Guard V2 & Hàng rào Worktree chết** | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:3355-3399` vs `:1630-1724`; `scripts/tdq_team.py:3199-3300` | `hooks.json` chạy `--profile guided --edit-guard` vào `handle_edit_guard_v2`, hàm này **không gọi** `check_tick_gates` (khóa thiếu task `[~]` / chuỗi 8 edit) hay `record_edit_observations`, miễn trừ toàn bộ thư mục `docs/` (cho sửa Spec/Plan đã duyệt mà không báo động), và bỏ chết hoàn toàn `ngoai_vung_khai` / `canh_bao_lach_luat` (`0` nơi gọi). |
| **EV-E02** | **Giả mạo trạng thái qua `tdq state set` & `approve` không `--strict`** | `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs:2614-2659, 3169-3216`; `scripts/tdq_state.py:4135-4172`; `pre_tool_use.rs:6702` | `validate_set_field` chỉ kiểm 12 khóa rồi `_ => {}`. Vì `--shell-guard` cho phép chạy `tdq_state.py`, agent có thể gán thẳng `spec_approved=true`, `plan_approved=true`, `quick_approved=true`, `archify_bo_qua=...` qua shell. Ngoài ra `approve` mặc định (thiếu `--strict`) chỉ in `warn_log` khi thiếu file rồi gắn nhãn `"legacy-unverified"` và **cho qua**. |
| **EV-E03** | **Chuyển pha rỗng & Lỗi kép `archify_bo_qua`** | `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs:2291-2316, 2467-2503`; `scripts/tdq_state.py:3327-3353` | Khi `eval_enabled` tắt (mặc định), `set phase=implement`, `qc`, `report` kiểm **0 điều kiện** (không kiểm `plan_approved`, task mở, `docs/tdq/qc/<slug>.md`, DoD, hay `lech_spec` đang chờ). Thêm vào đó, `check_report_before_idle` (`L2301`) bỏ qua kiểm Report Archify hễ `archify_bo_qua != null` mà không kiểm `cong == "report"` — khiến `--bo-qua-archify` ở pha `spec` tắt luôn cổng Report Archify ở `phase=idle`. |
| **EV-E04** | **Đứt gãy truy vết giữa các cổng + `Stop` tự cộng lượt phỏng vấn** | `state_cmd.rs:2920-3025, 3274-3301`; `team_cmd.rs:2713-2751`; `storage.rs:19-48, 131-171, 830-863`; `stop_streak.rs:285, 303-305` | (1) `approve spec` chỉ chạy R14 + preview, bỏ qua R8/R10/R11/R16/R18/R19/R20; (2) `approve plan` chỉ chạy R15 + Ops hash, bỏ qua `plan --check-all` & `doc_lint --pair` (`§1c#M<k>`/`§3b`); (3) `check_merge_gates` không đối chiếu `git diff` với `Chạm:`; (4) Rust `storage.rs` không có `spec_sha256`/`spec_drifted` (lệch parity với Python `tdq_state.py:1458`); (5) `stop_streak.rs:285, 303-305` tăng `analyze_chat_turns` ở **mọi** lượt Stop không terminal trong `analyze` dù chưa có hỏi-đáp với user; (6) `parse_dod_q_checkbox` chỉ tìm `- [x] Qn` trong `plan_file`, bỏ sót bảng `§6` của Spec. |

#### B. Đánh giá 10 luật Lint `R8..R21` & Ma sát Kỹ thuật Rust/Python `[Verified]`

- **Cưỡng chế thật vững chắc:** `resolve_active_plan_grants` băm `ops_section_sha256` chống sửa lén `## Protected Ops` (`pre_tool_use.rs:3626`), `Archify verify` kiểm SHA-256 chuỗi `doc -> manifest -> artifact -> sources` (`archify_status.rs:877-1000`), và `PreToolUse` chặn cứng `ask_question` (`pre_tool_use.rs:2674-2707`).
- **Luật mang tính "rạp hát" hoặc dễ lách:**
  - `R10` (`doc_lint_cmd.rs:791-821`) chỉ kiểm tra tiêu đề `## 2b.` tồn tại (mục trống vẫn PASS, không đối chiếu `Chạm:`).
  - `R11` (`L833-871`) chỉ chặn đường dẫn test Python (`test_*.py`, `-k`), bỏ lọt `.test.ts`, `cargo test`, `*_test.go`.
  - `R14` (`L1077-1312`) bị lách nếu đổi tiêu đề `## 6.` thành `## Definition of Done`, đồng thời gây lỗi giả "bẫy đếm không đơn vị" (ép ghi số đo trước vô nghĩa cho điều kiện cấu trúc `>= 2` cột).
  - `R15` (`L85-100, 1784-1835`) bỏ sót `.sh`, `.sql`, `.html`, `.css`, `.svelte`, `.vue`, `.kt`, `.swift`, `.md` khỏi `EXT_CODE` và bỏ lọt `assert bool(x)` / `len(x) > -1`.
  - `R18` (`L2840-2845`) bỏ qua kiểm tra câu sáo rỗng hễ câu chứa bất kỳ chữ số `\d+` nào; bỏ qua mọi dòng bảng `|` (`doc_lint.py:2353`).
  - `R19` (`L3849`) bỏ qua đối chiếu chéo Brief R21 nếu Spec ghi `Interview | BỎ | scope clear`.
  - `R20` (`L3411-3625`) chấp nhận bất kỳ từ khóa đơn lẻ nào (`"update"`, `"timeout"`) cho `safety_regex`, và chỉ kiểm truy vết `§1c <-> Plan` khi chạy tay `--pair`/`--check-all`.
- **Chi phí `DELEGATE_EXIT = 20` & Lệch Rust/Python:** `cmd_init` (`state_cmd.rs:2130`) đẩy về Python trên mọi repo có mã nguồn; `plan_cmd.rs:935` parse Python bằng regex trong khi `tdq_plan_scaffold.py` dùng AST (`ast.parse`); `--evidence-kind planned` tạo Catch-22 trên dự án Greenfield (file chưa tồn tại → nguồn rỗng) lẫn Brownfield (file chung đổi 1 dòng khác → preview bị đánh `stale`); `finish_cmd.rs:1196` bỏ qua trạng thái `stale` của Master Archify (`docs/architecture/manifest.json`).

---

### 2.2 Trục 2 — Độ gọn, Dư thừa Khái niệm & Kinh tế Thời gian (Empirical Corpus)

#### A. Xu hướng Phình chữ qua 5 Giai đoạn (`N = 221` Specs, `N = 220` Full-Lane Paired Plans) `[Verified]`

| Giai đoạn | Spec `N` | Spec Từ `med / p90` | Spec Dòng `med` | Paired Plan `N` | Plan Từ `med / p90` | Tasks `med` | Dòng/Task `med` | `Ownership` / `EARS` | Plan có `QC1.1` fix |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `2026-07` (bootstrap) | 10 | `1,725.5 / 2,835` | `136.5` | 10 | `1,540.5 / 2,116` | `23.5` | `4.1` | `0% / 0%` | `40.0%` (4) |
| `2026-08..10` (pre-v2) | 130 | `2,018.5 / 3,250` | `151.0` | 129 | `1,645.0 / 2,904` | `15.0` | `9.9` | `0% / 0%` | `23.3%` (30) |
| `2026-11` (v2.0) | 68 | `3,459.0 / 4,803` | `188.5` | 68 | `3,293.0 / 5,032` | `9.0` | `20.6` | `63.2% / 58.8%` | `33.8%` (23) |
| `2026-12-01..07` (v2.1–2.4) | 9 | `3,748.0 / 4,597` | `186.0` | 9 | `4,738.0 / 5,146` | `11.0` | `19.8` | `100% / 100%` | `66.7%` (6) |
| `2026-12-08..13` (v2.4.2–2.6.1) | 4 | **`5,074.5 / 5,814`** | `199.5` | 4 | **`4,833.0 / 5,590`** | `12.0` | **`20.0`** | **`100% / 100%`** | **`75.0%`** (3)* |
| **Biến động `08..10` → `12-08..13`** | — | **`+151%`** | `+32%` | — | **`+194%`** | `-20%` | **`+102%`** | `0% → 100%` | **`+51.7 pts`** |

*\*Ghi chú kiểm chứng `[Verified]`: Trong `2026-12`, có thêm 3 lượt rớt QC vòng 1 nhưng **quên ghi `QC1.1` vào Plan**, nên tỷ lệ rớt QC vòng 1 thật của `2026-12-08..13` là **`4 / 4 = 100%`**. Trong khi đó, `Brief` (`N = 271`) giữ gọn dần từ `97` dòng (`2026-07..10`) xuống `57` dòng (`1,043` từ trong `12-08..13`). Chỉ có Spec & Plan phình 2.5×–3×.*

#### B. Đo lường Lặp Nội dung 2×–3× (`N = 15` Yêu cầu Deep gần nhất) `[Verified]`

- **Tổng khối lượng đọc trước khi code (`Brief + Spec + Plan`):** Trung vị **`9,867` từ** (`p75 = 11,351.5`, `p90 = 12,161.6`, đỉnh `13,576` từ trên `2026-12-08-2113`; ví dụ `2026-12-13-1633` = `521` dòng / `82.7 KB` trước dòng code 1).
- **Mức độ lặp khái niệm (paraphrase):**
  - **`56.9%`** từ khóa nội dung duy nhất xuất hiện trong `>= 2` tài liệu; **`26.7%`** xuất hiện trong cả **3 tài liệu** (`Brief`, `Spec`, `Plan`).
  - Độ bao phủ `Brief -> Spec` = **`86.4%`**, `Brief -> Plan` = **`73.7%`**, `Spec -> Plan` = **`65.5%`**, Jaccard `J(Spec, Plan) = 0.510`.
  - Tuy nhiên trùng cụm 4 từ nguyên văn (4-gram `>= 2` tài liệu) chỉ là **`6.7%`** → bằng chứng trực tiếp cho thấy LLM tốn lượng lớn token để **diễn giải lại (paraphrase)** cùng một thông tin 2–3 lần!
- **Các cặp mục lặp cố định & Tỷ trọng "nghi thức" (`[Verified]`):**
  - `Brief B0 <-> Spec §3b` (`J = 0.477`) rồi nở tiếp lần 3 thành khối 5 dòng `Dùng / Để / Ra / Kiểm / Không dùng cho` trong Plan (`190` từ med = `3.9%` Plan).
  - `Spec §6 <-> Plan Definition of Done` (`J = 0.439`, viết lại nguyên vẹn mọi dòng `Q1..Qn` — `349` từ med = `7.3%` Plan).
  - `Spec §2c <-> Plan Thiết kế Trước vs Sau` (`J = 0.407`, `213` từ med = `4.5%` Plan), rồi nhắc lần 3 trong dòng `Trước → Sau:` của từng task!
  - Tổng hợp tỷ trọng cấu trúc (`[Verified]` trên các mục đo được): tổng 5 trung vị mục nghi thức ngoài phần thực thi task chiếm **`~29.2%`** Plan (`Header/ToC 6.6%`, `Model/Rules/Protected Ops 6.9%`, `Trước vs Sau 4.5%`, `DoD 7.3%`, thẻ `Dùng: 3.9%`), còn **`24.5%`** Spec (`1,018` từ med) là `§3c + §3d`. Từ phân rã đó, ước tính khoảng **`~40%+`** Spec là phần lặp lại sự kiện từ Brief hoặc khung tĩnh thay vì tiêu chí kiểm chứng thực thi (`[Inferred]` từ bảng phần trăm mục đã đo `[Verified]` ở `shard-3:135-137`).
- **Sức ép trần ngân sách Prompt (`[Verified]`):** `AGENTS.md` = **`2,452 / 2,500 B` (`98.1%`, chỉ còn 48 B!)**; 9/14 file `references/*.md` vượt `80%` trần `3,500` token (`analyze-research.md` `3,361`, `presentation-standards.md` `3,301`, `spec-template.md` `3,201`, `soul.md` `3,178`, `swarm-orchestration.md` `3,133`, `qc.md` `3,094`, `plan-template.md` `3,056`); trong khi `domain-deep-workflow.md` (`5,621 B`) nằm ngoài kiểm tra ngân sách (`token_budget.py:52`) và nhồi câu dài/chữ ghép `1,100–1,500` ký tự/dòng để lách trần `35` dòng/task.

#### C. Kinh tế Thời gian (`docs/tdq/timing.jsonl`, `N = 143` Full Builds hoàn chỉnh) `[Verified]`

| Chỉ số Thời gian | Trung vị (`med`) | `p75` | `p90` | Ý nghĩa vận hành |
|---|---:|---:|---:|---|
| **Pre-Code (`analyze + spec + plan + mode`)** | **`37.2` phút** (`47.8m` T12) | `76.8m` | `216.0m` | **Vượt thời gian code `implement`!** |
| **`implement`** | `28.4` phút (`38.5m` T12) | `79.5m` | `155.9m` | Chỉ bằng `0.76×` thời gian chuẩn bị tài liệu |
| **`qc`** | `9.0` phút (`25.3m` T12) | `24.1m` | `49.5m` | Tăng `3.8×` so với mốc `6.6m` ở `2026-08..10` (`2.8×` so với `9.0m` toàn kỳ) do rework QC R1 `93.3%` |
| **Tỷ trọng `Pre / (Pre + Imp + QC)`** | **`45.2%`** (`48.0%` T12) | `68.0%` | `85.9%` | Gần nửa tổng chu trình xây dựng nằm trước dòng code 1 |
| **Tỷ trọng thời gian model thuần (`model_giay`, `N=42`)** | **`35.1%`** (`15.8m`) | `42.1%` | `51.4%` | Ngay cả bỏ thời gian chờ người duyệt, 1/3 compute đốt vào tiền mã hóa |
| **Đơn ca mới nhất (`2026-12-13-1633`, `idle = 1.1m`)** | `Spec = 577s` API | `Plan = 165s` API | `Analyze = 184s` API | Một mình bước viết **Spec tốn gấp `3.5×` Plan** và `3.1×` Analyze! |

*(Ghi chú so sánh `[Verified]`: Luồng `Quick` [`N=44`] chỉ mất trung vị `18.0m` non-idle với `16.2%` pre-code; 3 lượt `investigate` tinh gọn `2026-12-08..11` bỏ qua Spec/Plan hoàn thành `analyze` trong `11.8–19.1m`, so với `181–442m` khi ép `investigate` qua đủ 2 cổng Spec + Plan.)*

---

### 2.3 Trục 3 — Độ trung thực Thực thi Spec ↔ Plan ↔ Code ↔ QC (`N = 15` Deep gần nhất) `[Verified]`

- **Tỷ lệ FAIL QC vòng 1:** **`14 / 15` (`93.3%`)** (trong đó **`12 / 12 = 100%`** các yêu cầu `build` rớt vòng 1; chỉ `2026-12-03-2228` `investigate` PASS vòng 1). Có `2/15` lượt phải sửa `>= 2` vòng (`2026-12-11-0127` 3 vòng; `2026-12-05-2236` rớt **3 vòng liên tiếp** mới qua vòng 4).
- **Phân bố Nguyên nhân gốc rễ (trên `N = 14` lượt FAIL vòng 1 — mỗi lượt có thể thuộc nhiều nhóm):**

| Nhóm nguyên nhân gốc rễ | Số lượt dính (`N=14`) | Tỷ lệ | Các lỗi điển hình đã kiểm chứng |
|---|---:|---:|---|
| **1. Ca góc hiểm, Bảo mật Red-Team & Lệch Parity (`E`)** | **12 / 14** | **`85.7%`** | Bypass shell/PS/symlink/injection (`[TDQ:SYSTEM]`, `../escape`, `env -C`, `allow R21`), lệch biên Rust↔Python (`lstrip`, `bool` như `int`, ghi không atomic), hàm vượt `50` LOC |
| **2. Vệ sinh Mirror, Đóng gói & Lint (`M`)** | **9 / 14** | **`64.3%`** | Lệch hash 3 bản `token-budget.json`, sót `.pyc`/`__pycache__`, câu >40 từ (`R5`), `R17`, lỗi `i18n_check`, lệch CRLF/LF |
| **3. Sót Neo/Bề mặt hoặc Test cũ trong Plan (`P`)** | **7 / 14** | **`50.0%`** | Bỏ sót `gate_guidance`, `hooks.json`, `manifest.json`, `agy_manifests.py:90`, quên lên kế hoạch cập nhật test cũ bị ảnh hưởng |
| **4. Thiếu sót hoặc Ngưỡng sai từ Spec (`S`)** | **4 / 14** *(5 tính cả baseline)* | **`28.6%`** | Nhầm vùng `sweep --clean`, ngưỡng `<= 25ms` chưa đo thật (`34.49ms`), sai số baseline (`4,096` vs `5,063 B`, `124` vs `123` file) |

- **Lệch đồng bộ Plan & Lệch Spec ngầm (`[Verified]`):**
  - **`21.4%` (`3 / 14`)** lượt rớt QC vòng 1 (`12-08-1231`, `12-02-0129`, `12-01-0029`) chạy sửa `QC1.1` nhưng **không hề cập nhật task `QC1.1` vào file Plan**.
  - Trên toàn corpus **`217`** QC Report, `lech_spec` chính thức chỉ được ghi **`8 / 217` (`3.7%`)** lần (`2 / 15 = 13.3%` trong mẫu Deep gần nhất). Tuy nhiên trong **`13`** lượt tuyên bố *"không có lệch spec"*, có tới **`5 / 13` (`38.5%`)** mang sai lệch thực tế chưa được ghi nhận (`12-13-1633` Linux binary & `AGENTS.md` 2,452B vs 2,400B; `12-05-2236` `sweep --clean` path & fn 133 LOC; `12-01-1546` baseline 123 vs 124 file & `i18n`; `12-01-1116` Python `archify status --json` exit 2 mất parity; `11-29-2353` 2 hàm 78 & 53 LOC vượt Spec `§4`).

---

## 3. Sổ đăng ký Mâu thuẫn (`Contradiction Register`)

### 3.1 Mâu thuẫn Nội bộ Repo (`C1..C7`) `[Verified]`

| Mã | Mâu thuẫn | Nguồn xung đột chính xác | Trạng thái & Tác động |
|---|---|---|---|
| **C1** | Template `Chạm / Sinh ra:` vs Parser `Chạm:` | `plan-template.md:61` vs `doc_lint.py:842`, `doc_lint_cmd.rs:1501`, `team_cmd.rs:264`, `plan_cmd.rs:367` | `[Verified]` CRITICAL — tắt ngầm `R15-Full` & `Ownership Map` trên toàn bộ Plan mới. |
| **C2** | Tam giác mâu thuẫn trần dòng `# QUICK` (`40` vs `60` vs `65`) + thiếu template | `ROW_QUICK` `40L` (`state_cmd.rs:201`) vs `SKILL.md:45` `60L` vs `session_start.rs:212` `65L` + `ROW_QUICK` còn ghi `muc_qc=off` / `"anything to add?"` | `[Verified]` HIGH — khiến `# QUICK` (`12-13-1817`) chép nhầm khung 14 dòng EARS (`49L > 40L`). |
| **C3** | Luật `soul.md` cấm nén luật bậc 1–2 vs Trần byte/token/35 dòng | `soul.md:117-120` vs `AGENTS.md` `2,452/2,500 B`, `plan-template.md:58` (`35L/task`), `domain-deep-workflow.md` (`5,621 B` uncapped) | `[Verified]` HIGH — ép nhồi dòng đơn 1,100–1,500 ký tự để qua lint, làm hại khả năng review. |
| **C4** | `R16` (`6/100w`) vs `R18` (`3/100w`) + `§1` trong Zone 1 + bỏ qua bảng `\|` + `ROW_REPORT` | `doc_lint.py:1949` vs `:2133, 2165, 2353`; `report-template.md:58` vs `state_cmd.rs:161` (`"10-20 lines recommended"`) | `[Verified]` HIGH — đặt `§1` (phạm vi) vào Zone 1 buộc tác giả viết lại phạm vi kỹ thuật lần 2 trong `§3`, còn bảng `|` lọt đường dẫn thô. |
| **C5** | `tdq-spec/SKILL.md:21` kêu vẽ Hologram cho Data/Quant/Design vs `ROW_INV_SPEC` cấm vẽ preview cho `investigate` | `tdq-spec/SKILL.md:21` + `expert-personas.md:26,28,35` vs `state_cmd.rs:255,269`; cộng `tdq_archify.py:3114` gộp mất tên module `<mod5> & Peers` | `[Verified]` MEDIUM-HIGH — chỉ dẫn mâu thuẫn trên non-code; sơ đồ BA mất module khi `§2b > 5`. |
| **C6** | `PRE-SPEC-UX-AUDIT` (`L3`/`ultra`) chỉ là lời nhắc trên giấy | `tdq-spec/SKILL.md:20` vs vắng bóng trong `domain-deep-workflow.md`, `ROW_SPEC`, `§1b`, `approve spec` | `[Verified]` MEDIUM-HIGH — `L3` không lưu trong `state.json`, không biên nhận, `approve spec` không kiểm. |
| **C7** | Từ vựng `BẮT BUỘC` vs `INCLUDED` & Swarm `workspace:"share"` | `spec-template.md:48` vs `tdq-spec/SKILL.md:16`, `doc_lint.py:2988`; `<swarm_worker>` tool prompt vs `AGENTS.md:19` | `[Verified]` LOW-MEDIUM — lệch ngôn ngữ mẫu và gây thử lại công cụ khi worker lỡ dùng `share`. |

### 3.2 Căng thẳng Kiến trúc trong Chuẩn SOTA 2025–2026 (`T1..T4`) `[Disputed]` → `[Inferred]`

| Mã | Hai cực quan điểm SOTA | Bằng chứng đa nguồn | Hướng giải quyết cho TDQ SDD 2.0 `[Inferred]` |
|---|---|---|---|
| **T1** | **Spec-as-Source (biên dịch spec ra code)** vs **Chủ nghĩa hoài nghi Markdown** | Tessl 2025 (`SRC-17`) vs Böckeler (`SRC-08`), Eberhardt (`SRC-10`: `2,577L` MD cho `689L` code, 3.5h review vẫn lọt bug), và bước mở rộng sang Agent Skills Registry có quét bảo mật Snyk của Tessl năm 2026 (`SRC-22,23`) | Chọn **Spec-Anchored** cho *hợp đồng hành vi gọn* (`docs/tdq/specs/`) + Plan chiến thuật nhẹ; **không** chạy theo Spec-as-Source biên dịch lại code. |
| **T2** | **Kỷ luật đầy đủ upfront** vs **Tránh "dùng búa tạ đập hạt đậu"** | Spec Kit / Kiro (`SRC-12`, `SRC-14`) vs Thoughtworks Radar Vol. 33 (`SRC-09`: cảnh báo *"waterfall in Markdown"*) | Giữ chặt **4 tầng rủi ro của TDQ (`L0 0ms -> L1 -> L2/L3`)** nhưng cắt 35% nội dung lặp giữa Brief/Spec/Plan. |
| **T3** | **Markdown dễ đọc cho người** vs **JSON chặt cho máy kiểm** | OpenSpec / Spec Kit (`SRC-12`, `SRC-16`) vs Anthropic `feature_list.json` (`SRC-18`: LLM dễ làm hỏng/tick khống checklist Markdown) | **Ghép hai bề mặt:** giữ Zone 1 tự nhiên + Archify BA cho người đọc, ghép với sổ cái máy `.tdq-runtime/spec-ledger-<slug>.json` cho máy cưỡng chế. |
| **T4** | **Living Spec luôn khớp code** vs **Thuế đồng bộ lần 3 (Third Reconciliation Tax)** | OpenSpec `archive` merge (`SRC-16`) vs RedMonk (`SRC-11`: issue tracker vs spec cũ vs code thật) | Chỉ lưu **hành vi quan sát từ bên ngoài (EARS + Oracle)** trong `docs/tdq/specs/<cap>.md`; không lưu chi tiết nội bộ (để `tdq archify sync-master` lo qua AST). |

---

## 4. Đối chứng Đa nguồn & So sánh Chuẩn SOTA SDD 2025–2026 (`Source Triangulation`)

Các luận điểm ngành trọng tâm (phê phán Spec-First, xu hướng Living Delta Specs, chuyển dịch của Tessl sang Agent Skills Registry) được đối chứng chéo từ `>= 2` nguồn độc lập Tier 1–2 (`docs/tdq/artifacts/2026-12-13-1952-audit-spec-plan/sources.jsonl`, 24 nguồn có URL & ngày, 0 link chết). Các đặc tả chuẩn đơn lẻ hoặc tính năng riêng của từng công cụ (ISO 29148, EARS IEEE RE 2009, C4 Model, Anthropic `feature_list.json`) được dẫn trực tiếp từ nguồn gốc sơ cấp (`[Verified — Single-Origin]`).

### 4.1 Chuẩn Nền tảng về Yêu cầu & Kiến trúc

- **ISO/IEC/IEEE 29148:2018** (`SRC-01`, `[Verified — Single-Origin]`): 9 thuộc tính yêu cầu đơn lẻ (cần thiết, đúng tầng, không mơ hồ, đầy đủ, **đơn nguyên — singular**, khả thi, kiểm chứng được, chính xác, đúng khuôn) và **truy vết hai chiều** (lên mục tiêu người dùng, xuống thiết kế/code/test).
- **EARS (Mavin et al., IEEE RE 2009)** (`SRC-02`, bản mục lục cùng bài báo `SRC-03`, `[Verified — Single-Origin]`): Trật tự ngữ pháp thời gian nghiêm ngặt trên **5 mẫu cơ bản + Complex**: `Ubiquitous` (luôn đúng), `Event-driven` (`When`), `State-driven` (`While`), `Optional` (`Where`), **`Unwanted behavior` (`If <lỗi>, then <hệ thống phải>`)**. TDQ hiện chỉ dùng 1 mẫu (`KHI...`) và đặt trễ ở Plan thay vì Spec `§1c` (`[Verified]`) — **giả thuyết kỹ thuật `[Inferred]`**: việc thiếu yêu cầu tường minh cho nhánh `If-Unwanted` & `While-State` ngay tại cổng duyệt Spec là một nguyên nhân góp phần khiến `85.7%` lỗi QC R1 rơi vào ca góc hiểm và bảo mật.
- **ADR / MADR v4 / Oxide RFD** (`SRC-04`, `SRC-05`, `SRC-06`, `[Verified]` đa nguồn): Quyết định kiến trúc dạng docs-as-code với vòng đời rõ (`Discussion -> Published -> Committed/Merged -> Superseded`) và cấu trúc `Drivers -> Options -> Outcome -> Consequences`.
- **Specification by Example (Gojko Adzic, Manning 2011, `SRC-21`) + Property-Based Testing (AWS Kiro GA, `SRC-15`) & C4 Model (`SRC-07`, `[Verified — Single-Origin]`)**: Tách rõ ví dụ cụ thể (`Given-When-Then`) khỏi bất biến phổ quát (`Property Oracle` chạy hàng trăm đầu vào ngẫu nhiên) và phân tầng zoom cấu trúc (`Context -> Container -> Component -> Code`).

### 4.2 Bảng So sánh TDQ `v2.6.1` với 5 Hệ thống SOTA 2025–2026 (`[Verified]` dữ kiện từng cột · `[Inferred]` cột Phán quyết)

| Chiều so sánh | GitHub Spec Kit (`SRC-12,13`) | AWS Kiro GA (`SRC-14,15`) | OpenSpec (`SRC-16,24`) | Cursor / Claude Plan (`SRC-19,20`) | TDQ `v2.6.1` (Hiện tại) | Phán quyết cho TDQ `[Inferred]` |
|---|---|---|---|---|---|---|
| **Cưỡng chế runtime** | Slash prompt | IDE hooks + steering | CLI validate | Read-only Plan mode | **Rust O(1) `tdq-dispatch`** (3 events / 5 entries) | **TDQ DẪN ĐẦU** *(sau khi vá `EV-E01..E03`)* |
| **Phân tầng rủi ro & Khám phá** | Nặng (dễ thành waterfall) | Cứng nhắc cả trên bug nhỏ | Nhẹ (`proposal.md`) | Hỏi nhanh theo phiên | **Two-Hat `CONSULT->GON` + `L0 0ms` + `R20 A1..A5`** | **TDQ DẪN ĐẦU** |
| **Vòng đời Spec (First vs Anchored)** | Spec-First | Spec-First | **Spec-Anchored** (`specs/` + `changes/` delta -> `archive`) | Plan tạm thời | Kiến trúc Living (`kien-truc.md`), **nhưng Spec hành vi vẫn Spec-First dùng một lần** | **TDQ TỤT LẠI OpenSpec** |
| **Ngữ pháp Yêu cầu (EARS / ISO 29148)** | User story văn xuôi | **EARS ngay tại `requirements.md`** | `ADDED/MODIFIED` + GWT `Scenario:` | Markdown tự do | Chỉ 1 mẫu EARS ở Plan; Spec `§1c` là văn xuôi lỏng | **TDQ TỤT LẠI Kiro & OpenSpec** |
| **Oracle thực thi & Bằng chứng xong** | Checklist | **PBT Correctness Properties** | Kiểm kịch bản GWT | Test thủ công | `R14`/`R15` tốt, nhưng `[x]` thiếu sổ cái máy (`Anthropic SRC-18`), thiếu PBT | **TDQ TỤT LẠI Kiro & Anthropic** |
| **Tách Constitution & ADR** | `.specify/memory/constitution.md` | `.kiro/steering/` theo scope | `config.yaml` | `CLAUDE.md` | Có `kien-truc.md`, nhưng `§4` & `Quy tắc` vẫn chép tay lặp lại | **TDQ TỤT LẠI Spec Kit / Kiro** |
| **Chống mệt mỏi Review** | Kém (`2.5k–4.8kL` MD) | Kém trên việc nhỏ | Tốt (delta gọn) | Tốt | **Hai mặt:** Zone 1 `R16/R18` + `Archify BA` (`<=6` node) mạnh về trực quan cho người đọc (`[Inferred]`), **nhưng Zone 2 lặp 2–3× (`9.9k` từ)** | **CẦN CẮT LẶP ZONE 2** |
| **Khóa phạm vi `Chạm:` khi code** | Không | Wave tasks | Không | Không | Mạnh trước khi code (`--check-all`), **rỗng trong lúc code & merge** | **MẠNH TIỀN KỲ, HỔNG THỰC THI** |

---

## 5. Kiến trúc Đề xuất: **TDQ SDD 2.0 ("Living Delta-Anchored SDD")** & Lộ trình `P0 / P1 / P2`

**Ràng buộc bất biến hiện hành (`[Verified]` tại repo v2.6.1) — Mục tiêu tuân thủ 100% cho SDD 2.0 (`[Inferred — Design Constraint]`):** `AGENTS.md <= 2,500 B` · Always-on `<= 5,000 B` · mọi `references/*.md <= 3,500` token · `hooks.json` giữ đúng **3 events / 5 entries** · `state.json` giữ **`schema_version = 6`** (sổ cái máy nằm trong `docs/tdq/.tdq-runtime/`) · giữ nguyên hai lớp ngôn ngữ `vi`/`en` (`R16`/`R18` + `Archify BA`).

```mermaid
flowchart LR
  subgraph L1["Tầng 1: Neo Sống của Dự án (SSOT — Đọc theo ID, 0 chép lại)"]
    K["docs/kien-truc.md (Constitution K-1..Kn + Đã chốt ADRs)"]
    R["Master Archify Registry (AST / C4)"]
    LS["docs/tdq/specs/<cap>.md (Living Behavioral EARS + Oracles)"]
  end
  subgraph L2["Tầng 2: Delta Gọn Theo Yêu Cầu (-35% từ lặp)"]
    B["Brief (Biên nhận Discovery R21)"] --> S["Spec (Zone 1 + Archify BA | Zone 2 Delta + §1c EARS 5-mẫu + §3 MADR-lite)"]
    S --> P["Plan (DAG + Ownership Map + Chạm: + Test: + Req: §1c#M<k>)"]
  end
  subgraph L3["Tầng 3: Sổ cái Máy kiểm (schema_version=6)"]
    SL[".tdq-runtime/spec-ledger-<slug>.json (M<k>/Q<n> -> allowed_files, test_cmd, exit_0_receipt)"]
  end
  subgraph L4["Tầng 4: Thực thi & Vòng khép kín"]
    H["Rust PreToolUse O(1) (Check tick + Chạm: + chống sửa lén Spec/Plan)"]
    Q["QC + Red-Team + Pre-QC Hygiene Sweep (0 .pyc, token-budget, R5/i18n)"]
  end
  L1 -.->|Tham chiếu ID| L2
  P -->|approve plan / --check-all| SL
  SL --> H --> Q
  Q -->|P2: tdq spec sync + sync-master| L1
```

### Lộ trình Nâng cấp Hợp nhất (`P0 / P1 / P2`) `[Inferred]`

| Đợt | Mã | Hạng mục cụ thể & Bề mặt tác động | Lỗ hổng giải quyết | KPI đo được |
|---|---|---|---|---|
| **P0** *(Vá ngay — Khóa hổng & Gỡ nghẽn)* | **P0.1** | **Vá lỗi vỡ parser `Chạm / Sinh ra:`:** Sửa `plan-template.md:61` về `- Chạm:` và mở rộng parser Rust/Python chấp nhận cả `Chạm / Sinh ra:` để tương thích ngược. | `EV-P01`, `C1` | `100%` task mới & cũ trích đúng danh sách file; `R15-Full` hoạt động thật. |
| **P0** | **P0.2** | **Khóa 4 lỗ hổng Engine CRITICAL (bảo toàn `quick` / `investigate` / tick `[~]`):** (a) Cấm ghi các khóa chỉ-đọc (`*_approved`, `*_sha256`, `archify_bo_qua`, `lech_spec`...) qua `tdq state set`, đồng thời cung cấp cờ miễn trừ chính thống (`approve spec --bo-qua-archify` & `set phase=idle --bo-qua-archify --ly-do "..."`) và bật mặc định `--strict` cho `approve`; (b) Vá lỗi kép `archify_bo_qua` (`cong == "report"`); (c) Khóa `set phase=implement\|qc\|report\|idle` kiểm thật approval, task mở, file QC, `lech_spec` **nhưng miễn trừ rõ cho luồng `quick` (`quick_approved`, không cần Spec) và `work_kind=investigate` (cho phép `analyze -> qc -> report` không qua `implement`)**; (d) Đưa `check_tick_gates`, `record_edit_observations` & chống sửa lén Spec/Plan vào `handle_edit_guard_v2` + đồng bộ `spec_sha256` vào Rust `storage.rs` (**chuẩn hóa Plan hash bỏ qua đổi dấu `[ ]/[~]/[x]` và khối `## QC vòng N` để không tự deadlock khi tick task hoặc sửa QC**). | `EV-E01`, `EV-E02`, `EV-E03`, `EV-E04` | `0` đường giả mạo trạng thái; `0` pha bị nhảy cóc; `0` deadlock khi tick `[~]`/`QCn.1`; Rust/Python drift parity `100%`. |
| **P0** | **P0.3** | **Khử 6 mâu thuẫn tài liệu & giải phóng trần Prompt:** Thống nhất `# QUICK <= 60L` + thêm `quick-template.md` 25L; cắt `domain-deep-workflow.md` (`5,621 B -> <= 2,200 B`) & đưa `rules/*.md` vào budget gate; kéo `AGENTS.md` về `<= 2,150 B`; sửa `ROW_REPORT`, `ROW_QUICK`, `tdq-spec/SKILL.md:21`, `BẮT BUỘC -> INCLUDED`, nhắc `PRE-SPEC-UX-AUDIT` trong `ROW_SPEC` & `§1b`; dừng tự tăng `analyze_chat_turns` vô điều kiện ở `stop_streak.rs:285, 303-305`. | `EV-P02`, `EV-P03`, `C2..C7` | `AGENTS.md` dư `>= 350 B`; `0` mâu thuẫn luật; `quick` không phình sang 14 dòng EARS. |
| **P0** | **P0.4** | **Pre-QC Deterministic Hygiene Sweep (`tdq finish --pre-qc`):** Gom thành 1 lệnh nhanh chạy cuối `implement` trước khi vào `qc`: xóa `.pyc`, đồng bộ 3 bản `token-budget.json`, kiểm `R5`/`R17`/`i18n`/CRLF. | `EV-D04` (`64.3%` lượt rớt QC R1 do vệ sinh cơ học) | Giảm `>= 60%` lỗi cơ học ở QC R1 ngay lập tức. |
| **P1** *(Kiến trúc lại — SDD Chặt & Gọn)* | **P1.1** | **Cắt 35% lặp chữ Brief → Spec → Plan & Kế thừa Constitution:** Gỡ `## Mục lục` thủ công (28L), thay sao chép `§4`/`§5` bằng ID Constitution `K-1..Kn` trong `docs/kien-truc.md`, bỏ bảng `Trước vs Sau` lặp ở Plan (link về `Spec §2c`), nén thẻ `Dùng:` xuống 2 dòng; thống nhất `R16`/`R18` (`<= 3/100w`) và đưa ranh giới kỹ thuật `§1` sang Zone 2. | `EV-D01`, `EV-D02`, `EV-D03`, `C4` | Giảm bộ ba Brief+Spec+Plan từ `~9,867` xuống `<= 6,500` từ (`-35%`); rút `spec-template.md` (`3,201 -> <= 2,500` tok) & `plan-template.md` (`3,056 -> <= 2,500` tok) trong khi các ref khác vẫn giữ `<= 3,500` tok. |
| **P1** | **P1.2** | **Đưa EARS 5 mẫu + Bảng Bất biến lên Spec `§1c`/`§3c` & MADR-lite `§3`:** Nâng `§1c` chứa `KHI / KHI ĐANG / NẾU LỖI (IF-Unwanted) -> PHẢI` + loại Oracle (`Example-GWT / Property / Metric`); bắt buộc `>= 1` dòng `IF-Unwanted`/`WHILE-State` trên `A2`/`A4`; thêm biên nhận `PRE-SPEC-UX-AUDIT` trong `§1b`. | `EV-D04` (`85.7%` lỗi edge/security), `EV-S03` | `100%` Spec `A2`/`A4` khóa ca lỗi & trạng thái biên trước khi duyệt Spec. |
| **P1** | **P1.3** | **Sổ cái Máy kiểm `.tdq-runtime/spec-ledger-<slug>.json`, lệnh ghi `tdq verify` & Khóa `Chạm:` tại Hook + Merge:** (a) Gắn `doc_lint` full vào `approve spec`, gắn `doc_lint --pair` + `plan --check-all` + kiểm `§2b ⊇ Chạm:` vào `approve plan`; (b) Sinh `spec-ledger-<slug>.json` (`M<k>`/`Q<n>` -> `allowed_files`, `test_cmd`, `exit_0_receipt: null`); (c) **Bổ sung luồng ghi biên nhận xác thực qua `tdq test` và lệnh CLI mới `tdq verify <M<k>\|Q<n>>` (chạy đúng `test_cmd` đã khóa hash trong sổ cái, từ chối ghi đè `--cmd` tùy ý; không cần `PostToolUse` hook mới — giữ nguyên `hooks.json` 3 events / 5 entries)**; (d) Trong `handle_edit_guard_v2` (O(1)) và `team_cmd.rs:check_merge_gates`, kiểm file sửa / `git diff` phải nằm trong `Chạm:`/`tests/` trừ khi có `lech add --kind scope`; (e) Khóa `set phase=report` đòi `exit_0_receipt` thật (miễn trừ `investigate` dùng biên nhận `QC-RES`/`QC-I`); (f) Mở rộng `R15` `EXT_CODE` + `R14` structural invariants + gỡ `DELEGATE_EXIT=20` khỏi `cmd_init`. | `EV-E04`, `EV-E05`, `EV-S03` | `0` tick `[x]` khống không có biên nhận `tdq test`/`tdq verify`; `0` sửa lan file ngoài `Chạm:` không khai báo. |
| **P2** *(Living Spec-Anchored SDD)* | **P2.1** | **Living Behavioral Specs (`docs/tdq/specs/<cap>.md`) + `tdq spec sync`:** Áp dụng mô hình OpenSpec `archive`: cuối `report`, `tdq spec sync` tự gộp delta `ADDED/MODIFIED/REMOVED` của `§1c` + `lech_spec` vào `docs/tdq/specs/<cap>.md`, đề cử quyết định `§3` MADR lên `docs/kien-truc.md ## Đã chốt`, đánh dấu Spec yêu cầu là `MERGED`, và lưu bảng truy vết `M<k> -> Diff -> Test` trong `qc/<slug>.md`. | `EV-D04` (`38.5%` lệch spec ngầm), `EV-S03` | Chấm dứt Spec dùng một lần; `0%` lệch ngầm giữa Spec và sản phẩm cuối. |
| **P2** | **P2.2** | **PBT Oracle Scaffolding (`A2`/`A3`/`A4`), Cải tiến Archify `planned` & Telemetry chống phình:** Khi `§1c` gắn `Oracle: Property`, tự tạo stub `Hypothesis`/`proptest`/`fast-check`; hợp nhất parser Python trong Rust (`plan_cmd.rs` + `team_cmd.rs`); sửa `--evidence-kind planned` băm theo module gốc ổn định; lưu `md_to_code_ratio` vào `timing.jsonl` (cảnh báo khi `> 2.5×`). | `EV-E05`, `EV-S03`, `SRC-10,15` | Kiểm thử bất biến tự động trên hàng trăm đầu vào + đo ROI Spec/Code liên tục. |

### Đề xuất có căn cứ (Grounded Recommendation) `[Inferred]`

- **Khuyến nghị triển khai trước:** **Bắt đầu bằng `P0` + `P1` trong 2 đợt kế tiếp (hoặc gộp `P0` thành 1 bản vá khẩn `v2.6.2` trước, rồi `P1` thành `v2.7.0`, giữ `P2` làm đợt `v2.8.0`).**
- **Căn cứ định lượng:**
  - Chỉ riêng **`P0`** (rủi ro hồi quy rất thấp, không đổi format Spec/Plan cũ) đã vá ngay lỗi vỡ parser `Chạm / Sinh ra:` đang làm tắt `R15-Full` hôm nay, đóng toàn bộ 4 lỗ hổng cưỡng chế CRITICAL ở Rust/Python, và xử lý nhóm lỗi vệ sinh cơ học đang gây **`64.3%`** thất bại QC vòng 1.
  - **`P1`** giải quyết trực tiếp 2 nỗi đau lớn nhất từ dữ liệu thực nghiệm: cắt **`~35%`** khối lượng chữ lặp (`9,867 -> <= 6,500` từ, rút ngắn 37–48 phút pre-code) và đánh thẳng vào **`85.7%`** lỗi edge/security ở QC vòng 1 nhờ EARS `IF-Unwanted`/`WHILE-State` ở Spec + Sổ cái `spec-ledger` + khóa `Chạm:`.
  - **`P2`** mang lại bước nhảy lên **Spec-Anchored SDD** ngang OpenSpec + Kiro PBT, nhưng nên chạy *sau* khi `P0+P1` đã làm sạch parser, rút gọn mẫu Spec/Plan và khóa xong sổ cái thực thi để tránh tự động hóa việc đồng bộ một cấu trúc Spec đang bị phình chữ.

---

## 6. Kết luận đã kiểm chứng & Giới hạn còn lại (`Verified Conclusions & Limits`)

- **Giới hạn đã nhận diện minh bạch (`[Verified]`):**
  1. `v2` telemetry trong `docs/tdq/timing.jsonl` có cờ `quality="partial"` ở 18 bản ghi do cơ chế gán transcript cửa sổ dự án (`unreadable_or_uncertain_source`), vì vậy mọi kết luận kinh tế thời gian đã được đối chứng chéo trên cả 3 chỉ số độc lập: thời gian treo tường không tính `idle` (`N=143`), thời gian `Pre / (Pre+Imp+QC)` (`N=143`), và thời gian model thuần `model_giay` (`N=42` bản ghi `v1`).
  2. Giai đoạn `2026-12-08..13` mới có `N = 4` cặp Spec+Plan `full` (và `5` Plan tổng cộng), do đó phân tích xu hướng luôn trình bày cùng `2026-12-01..07` (`N=9`), `2026-11` (`N=68`) và mẫu sâu `N = 15` Deep gần nhất để tránh kết luận từ cỡ mẫu nhỏ.
  3. Phiên kiểm toán tuân thủ tuyệt đối chế độ Read-Only (`3A` / `work_kind=investigate`): **0 file mã nguồn, rule, skill, script, hook hay test nào bị chỉnh sửa**.
- **Tạo tác kiểm chứng chi tiết (`docs/tdq/artifacts/2026-12-13-1952-audit-spec-plan/`):**
  - `shard-1-prompt-templates.md` · `shard-2-sdd-engine.md` · `shard-3-empirical-corpus.md` · `shard-4-sota-sdd.md`
  - `sources.jsonl` (24 nguồn SOTA Tier 1–2 có URL & ngày) · `evidence.jsonl` (15 bản ghi bằng chứng liên kết 4 shard)
