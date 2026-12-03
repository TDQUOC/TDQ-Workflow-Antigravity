# PLAN — Tích hợp Tư duy Antigravity Swarm và Cổng Hỏi Bật Chủ động vào TDQ-Workflow

Ngày: 2026-12-03 · Spec: ../spec/2026-12-03-1818-tdq-swarm-integration.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: subagent — đề xuất subagent kèm Antigravity Swarm (đo từ tdq_bench: T_team 12.3 phút vs T_main 18.3 phút, thắng 6.1 phút qua 4 wave, giữ schema v6 với implement_mode=subagent) (ĐỀ XUẤT, user chốt lúc duyệt)
Trạng thái plan: HOÀN THÀNH

> **Tóm tắt dễ hiểu:** Đợt việc này thêm cổng hỏi bật chế độ hợp tác bảng tin ngay đầu luồng chuyên sâu hoặc nhanh cùng tài liệu tám mẫu điều phối chuẩn. Cấu hình chọn mô hình linh hoạt theo vai trò được đồng bộ qua cả hai nhánh xử lý với mặc định hiệu năng cao cho người làm. Các gói việc chạy song song ở hai sóng đầu rồi hợp nhất vào cổng kiến trúc tổng trước khi kiểm định toàn bộ.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- P1 — Quy chuẩn Swarm, Cấu hình Python & Cổng Hỏi Bật
- P2 — Dual-Track Rust Config Parity & Bộ Test Hợp Đồng Tài Liệu
- P3 — Đồng Bộ Toàn Kho & Master Architecture Portal
- Cụm song song
- Luật file nóng
- P4 — Log & test bắt buộc
- Definition of Done

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> User được quyền đổi `model` hoặc `effort` lúc duyệt plan (`gemini-4-hydrogen-*` cho worker/explorer/integrator/monitor, `inherit` cho planner/QC/Red-Team).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` (`Wave 1–2`) | `worker` (`T1.1`, `T1.3`, `T1.4`, `T2.2`) | `gemini-4-hydrogen-high` | `high` | Chạy `Workspace: branch` song song |
| `implement` (`Wave 1–2`) | `worker_complex` (`T1.2`, `T2.1`) | `gemini-4-hydrogen-xhigh` | `xhigh` | Sửa cấu hình lõi Python/Rust, `Workspace: branch` |
| `implement / report` | `integrator` (`T3.1`, báo cáo) | `gemini-4-hydrogen-xhigh` | `xhigh` | Hợp nhất nhánh và đồng bộ Portal (`inherit`) |
| `implement / qc` | `monitor` (giám sát nền) | `gemini-4-hydrogen-high` | `high` | Canh stall, tự yên khi `[done]` (`inherit`) |
| `plan / qc` | `planner`, `qc-tester`, `redteam-reviewer` | `inherit` | `xhigh` | Leo thang `gemini-4-carbon-high` sau 2 lần fail |

## Quy tắc thi hành (áp cho mọi task)
1. Thứ tự phase là thứ tự phụ thuộc — không đảo.
2. Checkbox: `[ ]` chưa làm · `[~]` đang làm · `[>]` giao subagent (`Workspace: branch`) · `[x]` xong (test đỏ trước → code → test xanh → tick `[x]` ngay).
3. Chạy `tdq_test.py vung-cham` mỗi bước (trọn bộ ở QC); không để sót `.pyc`; test chạm state dùng `TDQ_PROJECT_DIR=<tmp>`.
4. QC FAIL → thêm `- [ ] **QCn.1**` (tối đa 3 vòng); tuân thủ `ANTI-1..ANTI-6`; không tự commit/push.
5. Cập nhật sổ đăng ký kiến trúc tổng, chạy `tdq archify sync-master` và xác nhận `0 coverage_gaps`, `0 spine_errors` qua `tdq archify status` trước QC PASS.

## Thiết kế Trước vs Sau
| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Kích hoạt bảng tin Swarm | Chỉ chạy khi người dùng gõ lệnh kích hoạt thủ công ở đầu phiên chat, quy trình chưa tự hỏi bật | Chủ động hỏi bật ngay đầu vòng phỏng vấn ở luồng chuyên sâu hoặc nhanh, bỏ qua hoàn toàn luồng gọn và tuyệt đối không tự chạy ngầm |
| Quy chuẩn phối hợp tác tử | Cách dùng số bài đăng, bàn giao chéo người viết với người kiểm và đổi mô hình chưa thành tài liệu chuẩn | Đóng gói đủ tám mẫu phối hợp vào tài liệu nạp theo nhu cầu giúp ngữ cảnh luôn nạp giữ nguyên mức tối thiểu |
| Cấu hình mô hình theo vai trò | Quy tắc chọn mô hình chỉ nằm rải rác cục bộ, chưa có khối cấu hình chuẩn hóa cho mọi dự án | Thiết lập khối cấu hình chuẩn đọc đồng bộ hai ngôn ngữ, mặc định dòng Hydrogen cho người làm và kế thừa cho lập kế hoạch cùng kiểm định |
| Độ phủ kiến trúc và kiểm định | Chưa có bài kiểm tự động cho quy chuẩn tài liệu, parity cấu hình mới và các nút đăng ký kiến trúc liên quan | Bổ sung kiểm định tự động đỏ sang xanh, biên dịch lại tệp thực thi cục bộ và đồng bộ cổng kiến trúc đạt trạng thái hiện hành |

*Đối chiếu sơ đồ kiến trúc:* Tham chiếu tệp xem trước kiến trúc và bản đối soát hiện hành của đặc tả đã duyệt.

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Ngôn ngữ: English comments/CLI/plugin files (`scripts/i18n_check.py`) · `encoding='utf-8'` · `TDQ_LOG=0` tắt sạch stderr · stdout JSON thuần · hàm `<= 50` dòng (`cyc <= 10`, `cog <= 15`) · giữ nguyên `AGENTS.md` (`2,463 B`) và `always-on` (`3,538 B`) · `0 .pyc` trong `plugins/tdq-workflow-agy/` · không chạm `state.json` schema hay `pre_tool_use.rs`.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| Tài liệu 8 mẫu Swarm + giao thức opt-in (`< 24,000 B`) | `plugins/tdq-workflow-agy/skills/tdq-deep/references/swarm-orchestration.md` (`T1.1`) | `T1.3`, `T1.4`, `T2.2`, `T3.1` |
| `DEFAULT_CONFIG["swarm"]`, `_SECTION_BOOL_KEYS["swarm"]`, `TDQ_SWARM_ASK_ON_OPEN`, `resolve_swarm_config()`, `resolve_swarm_role_model()` | `plugins/tdq-workflow-agy/tdq-config.json` & `plugins/tdq-workflow-agy/scripts/tdq_config.py` (`T1.2`) | `T2.1`, `T3.1`, `T4.1` |
| Cổng hỏi opt-in Swarm đầu `analyze`/`quick_analyze` (`ask_question`) | `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `tdq-deep/SKILL.md`, `interview.md` (`T1.3`) | `T1.4`, `T2.2`, `T3.1` |
| Dẫn nối vòng đời Swarm (`build-quality`, `governance-addons`, `tdq-plan`, `qc`) | `plugins/tdq-workflow-agy/skills/{tdq-deep,tdq-plan,tdq-qc-report}/**` (`T1.4`) | `T2.2`, `T3.1` |
| Rust `default_config_value()` `"swarm"`, `sec_keys`, `BOOL_ENV_OVERRIDES` | `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs` & `tdq-dispatch.exe` (`T2.1`) | `T3.1`, `T4.1`, `T4.2` |
| Master Architecture Registry & Portal (`0 gaps`, `0 spine_errors`) | `docs/tdq/models/registry/**` & `docs/architecture/**` (`T3.1`) | `T4.2` |

## P1 — Quy chuẩn Swarm, Cấu hình Python & Cổng Hỏi Bật
<!-- i18n-allow: Per-Task Mini-Spec <= 30 lines -->
- [x] **T1.1** (e10m) Soạn tài liệu tham chiếu nạp theo nhu cầu `swarm-orchestration.md` đủ 8 mẫu Swarm và giao thức opt-in, đồng bộ sang `skills/` — Test: `py -3 -B -X utf8 scripts/i18n_check.py plugins/tdq-workflow-agy/skills/tdq-deep/references/swarm-orchestration.md`
  - Req: `§2 #1, §3b, §3c Bước 3` · Ngoài phạm vi: `GIỮ NGUYÊN` `AGENTS.md` (`+0 B`) và không đọc `swarm_monitor`/`swarm_narrator`
  - Chạm: `plugins/tdq-workflow-agy/skills/tdq-deep/references/swarm-orchestration.md`, `skills/tdq-deep/references/swarm-orchestration.md`
  - Cần: `Không`
  - Giao tiếp: Consumes: `swarm_pane` + `native_swarm` rules | Produces: `references/swarm-orchestration.md` (`< 24,000 B`)
  - Neo & Công cụ: `Write` trên `plugins/tdq-workflow-agy/skills/tdq-deep/references/swarm-orchestration.md` rồi sao chép khớp byte sang `skills/`
  - Trước → Sau: Chưa có tài liệu quy chuẩn Swarm → Có tài liệu tiếng Anh `< 24,000 B` chuẩn 8 mẫu phối hợp và opt-in
  - Tiêu chí chấp nhận (EARS): KHI tác tử bật Swarm theo quy trình TDQ, HỆ THỐNG PHẢI cung cấp đủ 8 mẫu (`#seq`, `@name` P2P, delegate+`swarm_wait`, `fork`/`tasks`, `model` switch, `swarm.role_models`, `branch` vs `inherit` + lưu ý `docs/tdq/` untracked, `plan.json`+`Screenshot:`+cảnh báo skip `[TDQ:APPROVE]`+`[done]`+`open_board`)
  - Logic cốt lõi: Đưa hướng dẫn `plan.json` Overview (`goal`, `tasks`, `threads`) và `Screenshot:`; ghi rõ `implement_mode="subagent"` không sửa `VALID_MODES`
  - Ca góc hiểm & Assert: Lưu ý bỏ qua `plan.json` nếu hook `[TDQ:APPROVE]` chặn ở `analyze`/`investigate` · `assert len(path.read_bytes()) < 24000`
  - Dùng: `swarm_pane`
  - Để: Chuẩn hóa cấu trúc `plan.json` Overview (`goal`, `tasks`, `threads`) và dòng `Screenshot:` khi cập nhật giao diện Swarm UI
  - Ra: Mục hướng dẫn `swarm_pane` chuẩn bên trong `plugins/tdq-workflow-agy/skills/tdq-deep/references/swarm-orchestration.md`
  - Kiểm: `py -3 -B -X utf8 scripts/i18n_check.py plugins/tdq-workflow-agy/skills/tdq-deep/references/swarm-orchestration.md` exits `0`
  - Không dùng cho: Sửa hook `pre_tool_use.rs` hoặc gọi trực tiếp công cụ ghi `plan.json` trong lúc đang lập kế hoạch

- [x] **T1.2** (e12m) Thêm khối cấu hình `"swarm"` vào `tdq-config.json` & `tdq_config.py`, sync `scripts/tdq_config.py` và viết unit test `red -> green` — Test: `py -3 -B -X utf8 -m pytest tests/test_swarm_config.py tests/test_plugin_scripts_parity.py -q`
  - Req: `§2 #3 #4, §3c Bước 1, §4` · Ngoài phạm vi: `GIỮ NGUYÊN` `ROLE_DEFAULT_TIERS`, `resolve_model_for_role`, `state.json` schema
  - Chạm: `tdq-config.json`, `plugins/tdq-workflow-agy/tdq-config.json`, `plugins/tdq-workflow-agy/scripts/tdq_config.py`, `scripts/tdq_config.py`, `tests/test_swarm_config.py`
  - Cần: `Không`
  - Giao tiếp: Consumes: `swarm` config schema | Produces: `DEFAULT_CONFIG["swarm"]`, `resolve_swarm_config()`, `resolve_swarm_role_model()`
  - Neo & Công cụ: `Edit` trên `plugins/tdq-workflow-agy/scripts/tdq_config.py` tại `_SECTION_BOOL_KEYS` (L51-55), `_SECTION_BOOL_ENV_OVERRIDES` (L56-62), `DEFAULT_CONFIG` (L64-144), sau `resolve_model_for_role` (L450-485); `Edit` hai `tdq-config.json`; chạy `scripts/sync_plugin_scripts.py`; `Write` `tests/test_swarm_config.py`
  - Trước → Sau: Chưa có khóa `swarm` → Có đủ mặc định Hydrogen/inherit, `TDQ_SWARM_ASK_ON_OPEN`, hai hàm tra cứu `<= 50` dòng/hàm và parity plugin
  - Tiêu chí chấp nhận (EARS): KHI nạp cấu hình mặc định hoặc ghi đè từ dự án/`TDQ_SWARM_ASK_ON_OPEN`, HỆ THỐNG PHẢI hợp nhất đúng khóa `swarm` và ánh xạ `resolve_swarm_role_model` chuẩn theo vai trò
  - Logic cốt lõi: Thêm `("swarm", ("ask_on_open", "strict_opt_in"))` vào `_SECTION_BOOL_KEYS`; thêm `("TDQ_SWARM_ASK_ON_OPEN", "swarm", "ask_on_open")`; hỗ trợ alias `worker`/`worker_complex`/`explorer`/`integrator`/`monitor`/`planner`/`qc-tester`/`reviewer`
  - Ca góc hiểm & Assert: Giá trị `ask_on_open` hoặc role model rỗng/sai kiểu phát log ISO-8601 stderr (`TDQ_LOG=0` im) và fallback về mặc định · `assert resolve_swarm_role_model("qc-tester") == "inherit"`

- [x] **T1.3** (e8m) Gắn cổng hỏi bật Swarm chủ động ở `full`/`quick` (trừ Fast Path) vào rule `model_decision` và 2 file đầu luồng `tdq-deep`, giữ `+0 B` always-on — Test: `py -3 -B -X utf8 -m pytest tests/test_agy_v2_budget.py -q`
  - Req: `§2 #2, §3c Bước 2, §5` · Ngoài phạm vi: `GIỮ NGUYÊN` `AGENTS.md` (`2,463 B`), YAML frontmatter `description` mọi skill/agent
  - Chạm: `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/interview.md`, `skills/tdq-deep/SKILL.md`, `skills/tdq-deep/references/interview.md`
  - Cần: `Không`
  - Giao tiếp: Consumes: `swarm-orchestration.md` + `swarm.ask_on_open` | Produces: Opt-in `ask_question` trigger ở đầu `analyze`/`quick_analyze`
  - Neo & Công cụ: `Edit` trên `domain-deep-workflow.md` (Mục 1 L13), `tdq-deep/SKILL.md` (Mục 2 L25), `interview.md` (sau Mục 3 L53); gương khớp byte sang `skills/`
  - Trước → Sau: Chỉ chạy Swarm khi user tự gõ `/swarm` → Hỏi rõ bằng `ask_question` ở vòng đầu `full`/`quick`, bỏ qua nếu đã có `/swarm` hoặc `ask_on_open=false`
  - Tiêu chí chấp nhận (EARS): KHI mở request `full`/`quick` chưa bật `/swarm` và `swarm.ask_on_open=true`, HỆ THỐNG PHẢI hỏi opt-in Swarm ở `ask_question` đầu tiên và chỉ gọi `swarm` khi user chọn CÓ
  - Logic cốt lõi: Thêm mục **Opt-In Antigravity Swarm Trigger** trong `interview.md` (lựa chọn A CÓ / B KHÔNG, ghi vào `Brief ## Hỏi đáp`); dẫn nối gọn ở `tdq-deep/SKILL.md` và `domain-deep-workflow.md`
  - Ca góc hiểm & Assert: `always-on <= 5,000 B`, `AGENTS.md == 2,463 B`, `tdq-deep/SKILL.md` dưới trần dòng · `assert agents_bytes == 2463`
  - Dùng: `agy-customizations`
  - Để: Bảo đảm mọi luật kích hoạt chỉ đặt vào `model_decision` rule và `references/` nạp theo nhu cầu mà không làm phình phần always-on
  - Ra: `domain-deep-workflow.md` và `interview.md` tuân thủ ngân sách `always-on = 3,538 B <= 5,000 B`
  - Kiểm: `py -3 -B -X utf8 -m pytest tests/test_agy_v2_budget.py -q` PASS `100%`
  - Không dùng cho: Thêm skill thứ 6 hoặc mở rộng mô tả frontmatter của `AGENTS.md` / `SKILL.md`

- [x] **T1.4** (e8m) Cập nhật chỉ dẫn Swarm & bảng model linh hoạt trong các tài liệu quy hoạch, thực thi và QC, gương sang `skills/` — Test: `py -3 -B -X utf8 scripts/i18n_check.py plugins/tdq-workflow-agy/skills/tdq-plan/SKILL.md plugins/tdq-workflow-agy/skills/tdq-qc-report/references/qc.md`
  - Req: `§2 #2, §3c Bước 2–3, §4` · Ngoài phạm vi: `GIỮ NGUYÊN` YAML frontmatter `tdq-plan/SKILL.md` và ngưỡng dòng `<= 132`
  - Chạm: `plugins/tdq-workflow-agy/skills/tdq-deep/references/build-quality.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/governance-addons.md`, `plugins/tdq-workflow-agy/skills/tdq-plan/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-plan/references/plan-template.md`, `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/qc.md`, `skills/tdq-deep/references/build-quality.md`, `skills/tdq-deep/references/governance-addons.md`, `skills/tdq-plan/SKILL.md`, `skills/tdq-plan/references/plan-template.md`, `skills/tdq-qc-report/references/qc.md`
  - Cần: `Không`
  - Giao tiếp: Consumes: `swarm-orchestration.md` + `swarm.role_models` | Produces: Cross-references trong build/plan/qc/addons
  - Neo & Công cụ: `Edit` trên `build-quality.md` (Mục 4 L70-79), `governance-addons.md` (Mục 5 L88-101), `tdq-plan/SKILL.md` (Step 7 L25-27), `plan-template.md` (L31-38), `qc.md` (Mục `Execution steps` L25-34); gương byte-identical sang `skills/`
  - Trước → Sau: Tài liệu build/plan/qc chỉ nhắc `tdq team` và `model_ladder` cũ → Liên kết rõ tới `swarm-orchestration.md` và mặc định `swarm.role_models` (`Hydrogen` / `inherit`)
  - Tiêu chí chấp nhận (EARS): KHI người dùng bật Swarm xuyên suốt vòng đời, HỆ THỐNG PHẢI giữ chỉ dẫn nhất quán từ lúc lập Plan (`Phân bổ Model & Effort`), thực thi (`branch` + `#seq`), đến `qc` (`inherit` / `[done]`)
  - Logic cốt lõi: Bổ sung tham chiếu `references/swarm-orchestration.md` khi đang trong phiên Swarm và dẫn `tdq config show` cho cấu hình `swarm.role_models`
  - Ca góc hiểm & Assert: `i18n_check.py` `0` lỗi (gắn `<!-- i18n-allow -->` đúng chỗ cho tiêu đề tiếng Việt canon) · `assert len(tdq_plan_skill_lines) <= 132`

**Xong P1 khi**: Hoàn tất đủ 4 card Wave 1 (`T1.1..T1.4`), `test_swarm_config.py`, `test_plugin_scripts_parity.py`, `test_agy_v2_budget.py`, và `i18n_check.py` đều PASS `0` lỗi.

## P2 — Dual-Track Rust Config Parity & Bộ Test Hợp Đồng Tài Liệu
<!-- i18n-allow: Per-Task Mini-Spec <= 30 lines -->
- [x] **T2.1** (e12m) Đồng bộ khóa `"swarm"` vào Rust `config_cmd.rs`, build lại `tdq-dispatch.exe` vào cả `plugins/` & `bin/`, và mở rộng test parity Python ↔ Rust — Test: `py -3 -B -X utf8 -m pytest tests/test_rust_parity_timing_config.py -q`
  - Req: `§2 #3 #4, §3c Bước 1, §5` · Ngoài phạm vi: `GIỮ NGUYÊN` `pre_tool_use.rs` và `run_lease_cmd`/`run_lsp_cmd`
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs`, `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`, `bin/tdq-dispatch.exe`, `tests/test_rust_parity_timing_config.py`
  - Cần: `T1.2`
  - Giao tiếp: Consumes: `tdq-config.json` `"swarm"` schema từ `T1.2` | Produces: `tdq-dispatch.exe` + parity assertions cho `swarm`
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs` tại mảng env bool (L33-39), `default_config_value()` (L86-117), `merge_config_layer()` (L229-260), `apply_env_overrides()` (L276-306), `mod tests` (L1462-1504); chạy `cargo test --locked` và `cargo build --release --locked`; copy bản build sang `plugins/tdq-workflow-agy/bin/` và `bin/`; `Edit` trên `tests/test_rust_parity_timing_config.py` tại `_run_tdq` (L69-77) + test cuối (L345)
  - Trước → Sau: `config_cmd.rs` chưa có `"swarm"` và `TDQ_SWARM_ASK_ON_OPEN` → `tdq-dispatch.exe config show --json` khớp 100% JSON với Python `tdq_config.py`
  - Tiêu chí chấp nhận (EARS): KHI gọi `tdq config show --json` qua bản Rust hay Python (`TDQ_RUST_CLI=0`), HỆ THỐNG PHẢI trả về cùng đối tượng `"swarm"` dưới mặc định, project override và `TDQ_SWARM_ASK_ON_OPEN`
  - Logic cốt lõi: Thêm `("swarm", &["ask_on_open", "strict_opt_in"])` vào `sec_keys: [(&str, &[&str]); 4]`, thêm `TDQ_SWARM_ASK_ON_OPEN` vào `BOOL_ENV_OVERRIDES`, scrub biến này ở `_run_tdq`
  - Ca góc hiểm & Assert: Đặt `TDQ_RUST_BIN=plugins/tdq-workflow-agy/bin/tdq-dispatch.exe` tránh nhầm binary cũ trong `Temp\tdq_tgt_t33`; giá trị sai kiểu rơi về mặc định và ghi ISO-8601 stderr · `assert r_json["swarm"] == p_json["swarm"]`

- [x] **T2.2** (e6m) Viết bộ unit test hợp đồng tài liệu `tests/test_swarm_docs_opt_in.py` kiểm tra 8 mẫu Swarm, cổng opt-in, ngân sách và gương `skills/` — Test: `py -3 -B -X utf8 -m pytest tests/test_swarm_docs_opt_in.py tests/test_agy_v2_budget.py -q`
  - Req: `§2 #1 #2 #4, §6 Q1 Q3` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ file tài liệu ở Wave 1 (chỉ đọc để kiểm chứng)
  - Chạm: `tests/test_swarm_docs_opt_in.py`
  - Cần: `T1.1, T1.3, T1.4`
  - Giao tiếp: Consumes: Toàn bộ file docs/rules/skills từ `T1.1`, `T1.3`, `T1.4` | Produces: `tests/test_swarm_docs_opt_in.py`
  - Neo & Công cụ: `Write` trên `tests/test_swarm_docs_opt_in.py`
  - Trước → Sau: Chưa có kiểm định tự động cho quy chuẩn Swarm và cổng opt-in → Kiểm chứng tự động 8 mẫu, giới hạn byte `< 24,000 B`, gương `skills/` 100% và không tự chạy ngầm trên Fast Path
  - Tiêu chí chấp nhận (EARS): KHI chạy `pytest tests/test_swarm_docs_opt_in.py`, HỆ THỐNG PHẢI xác nhận đủ 8 từ khóa mẫu Swarm, luật opt-in chỉ hỏi ở `full`/`quick`, `AGENTS.md == 2,463 B` và bản sao `skills/` khớp SHA-256
  - Logic cốt lõi: Kiểm tra bằng Python stdlib (`hashlib`, `pathlib`) tất cả file chạm của `T1.1`, `T1.3`, `T1.4`
  - Ca góc hiểm & Assert: Bảo đảm cụm từ cấm tự động mở Swarm không xuất hiện thiếu điều kiện opt-in · `assert sha256(plugin_doc) == sha256(repo_doc)`

**Xong P2 khi**: `cargo test --locked`, `test_rust_parity_timing_config.py`, và `test_swarm_docs_opt_in.py` đều PASS `100%`.

## P3 — Đồng Bộ Toàn Kho & Master Architecture Portal
<!-- i18n-allow: Per-Task Mini-Spec <= 30 lines -->
- [x] **T3.1** (e8m) Kiểm tra parity toàn kho, sạch `.pyc`, cập nhật Master Registry (`docs/tdq/models/registry/`) và chạy `tdq archify sync-master` + `status` — Test: `py -3 -B -X utf8 scripts/tdq_archify.py status --json`
  - Req: `§2 #5, §4, §6 Q4 Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` cấu trúc nhánh cây `root_flows` và thư mục chưa theo dõi `.agents/`
  - Chạm: `docs/tdq/models/registry/nodes/sys_config_domains.json`, `docs/tdq/models/registry/nodes/rust_cli_wave3_orch.json`, `docs/tdq/models/registry/nodes/sys_rules_core.json`, `docs/tdq/models/registry/nodes/sys_skills_pack.json`, `docs/tdq/models/registry/index.json`, `docs/architecture/index.html`, `docs/architecture/manifest.json`
  - Cần: `T1.1, T1.2, T1.3, T1.4, T2.1, T2.2`
  - Giao tiếp: Consumes: Mọi thay đổi Wave 1–2 | Produces: Master Architecture Registry & Portal ở trạng thái `current`
  - Neo & Công cụ: `Edit` các node registry khớp `span_binding` và mô tả khóa `swarm` / opt-in; chạy `sync_plugin_scripts.py --check`, `tdq_archify.py sync-master`, `tdq_archify.py status --json`, `agy plugin validate --strict`
  - Trước → Sau: Metadata registry cũ có nguy cơ lệch dòng hoặc thiếu mô tả tính năng Swarm → Toàn bộ node phản ánh đúng hiện trạng, Portal tái sinh sạch `0 coverage_gaps` và `0 spine_errors`
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq archify status --json`, HỆ THỐNG PHẢI trả về `status == "current"`, `coverage_gaps == []`, `spine_errors == []` và `agy plugin validate --strict` PASS
  - Logic cốt lõi: Cập nhật chính xác `end_line` và tóm tắt trong `sys_config_domains.json`, `rust_cli_wave3_orch.json`, `sys_rules_core.json`, `sys_skills_pack.json` rồi `sync-master`
  - Ca góc hiểm & Assert: Dọn sạch mọi `__pycache__`/`.pyc` trong `plugins/tdq-workflow-agy/` trước khi xác nhận Q4 · `assert status["status"] == "current" and not status["coverage_gaps"]`

**Xong P3 khi**: `sync_plugin_scripts.py --check` (`0 drift`), `0 .pyc`, `agy plugin validate --strict` PASS và `tdq archify status --json` = `current`.

## Cụm song song
- **Wave 1 (4 nhánh song song độc lập, `Workspace: branch` cho Swarm workers):** `T1.1` (tài liệu `swarm-orchestration.md`), `T1.2` (cấu hình `"swarm"` & Python `tdq_config.py`), `T1.3` (cổng hỏi opt-in `domain-deep-workflow.md` + `tdq-deep/SKILL.md` + `interview.md`), `T1.4` (chỉ dẫn phụ trợ `build-quality` / `addons` / `tdq-plan` / `qc`). Mọi tập file `Chạm:` hoàn toàn rời nhau.
- **Wave 2 (2 nhánh song song độc lập, `Workspace: branch`):** `T2.1` (sau `T1.2`, Rust `config_cmd.rs` + build `tdq-dispatch.exe` + parity test) và `T2.2` (sau `T1.1, T1.3, T1.4`, unit test hợp đồng tài liệu).
- **Wave 3 (`Workspace: inherit` — `integrator`):** `T3.1` hợp nhất toàn bộ và đồng bộ Master Architecture Registry & Portal.
- **Wave 4 (`Workspace: inherit` — tuần tự):** `T4.1` -> `T4.2` kiểm log, chạy QC `full` và xuất báo cáo 2 vùng + Archify HTML.

## Luật file nóng (một file, nhiều task chạm)
- Đã kiểm toàn bộ DAG từ `T1.1` đến `T4.2`: có `0` file nóng (`Chạm:` của mọi task trong cùng một wave và giữa các wave viết mã đều gán một chủ ghi duy nhất; bản sao `scripts/` và `skills/` đi cùng chủ sở hữu bản gốc trong `plugins/tdq-workflow-agy/` ở ngay card đó).

## P4 — Log & test bắt buộc
<!-- i18n-allow: Per-Task Mini-Spec <= 30 lines -->
- [x] **T4.1** (e5m) Log service bật mặc định (`TDQ_LOG=0` tắt sạch stderr, `TDQ_LOG=1` xuất cảnh báo ISO-8601 stderr và giữ stdout JSON thuần 100% trên cả Python và Rust khi `TDQ_SWARM_ASK_ON_OPEN=maybe`) — Test: `py -3 -B -X utf8 -m pytest tests/test_swarm_config.py tests/test_rust_parity_timing_config.py -k "log or invalid" -q`
  - Req: `§4, §6 Q2` · Ngoài phạm vi: `GIỮ NGUYÊN` mã nguồn đã hợp nhất ở Wave 1–3
  - Chạm: `Không`
  - Cần: `T2.1, T3.1`
  - Giao tiếp: Consumes: `tdq_config.py` + `tdq-dispatch.exe` | Produces: Bằng chứng stderr/stdout sạch theo `TDQ_LOG=0|1`
  - Neo & Công cụ: Chạy `pytest` nhắm mục tiêu kiểm định log trên cả Python và `tdq-dispatch.exe`
  - Trước → Sau: Chưa kiểm cuối vòng tích hợp → Xác nhận chắc chắn `TDQ_LOG=0` im và `TDQ_LOG=1` phát đúng ISO-8601 stderr
  - Tiêu chí chấp nhận (EARS): KHI truyền `TDQ_SWARM_ASK_ON_OPEN=maybe` kèm `TDQ_LOG=0` hoặc `TDQ_LOG=1`, HỆ THỐNG PHẢI giữ stdout JSON hợp lệ và chỉ ghi stderr ISO-8601 khi `TDQ_LOG=1`
  - Logic cốt lõi: Kiểm tra không có traceback hay cảnh báo lọt vào stdout JSON
  - Ca góc hiểm & Assert: Đặt `TDQ_RUST_BIN=plugins/tdq-workflow-agy/bin/tdq-dispatch.exe` · `assert json.loads(stdout)["swarm"]["ask_on_open"] is True`

- [x] **T4.2** (e10m) Chạy trọn bộ kiểm định `muc_qc=full`, Smoke E2E (`< 60s`), `cargo test --locked`, `i18n_check.py`, `tdq_meta_gate.py`, ghi QC và xuất Báo cáo 2 vùng + Archify Drill-Down HTML — Test: `py -3 -B -X utf8 scripts/tdq_test.py tron-bo`
  - Req: `§2, §6 Q1–Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` git history (không tự commit/push)
  - Chạm: `docs/tdq/qc/2026-12-03-1818-tdq-swarm-integration.md`, `docs/tdq/reports/2026-12-03-1818-tdq-swarm-integration.md`, `docs/tdq/reports/2026-12-03-1818-tdq-swarm-integration.html`
  - Cần: `T4.1`
  - Giao tiếp: Consumes: Toàn bộ repo sau Wave 3 | Produces: Hồ sơ QC `full`, Báo cáo 2 vùng và HTML Drill-Down `status=current`
  - Neo & Công cụ: Chạy đầy đủ `QC-F1..F4`, `Q1..Q5`, `tdq_archify.py`; `Write` tạo mới `docs/tdq/qc/2026-12-03-1818-tdq-swarm-integration.md`, `docs/tdq/reports/2026-12-03-1818-tdq-swarm-integration.md`, `docs/tdq/reports/2026-12-03-1818-tdq-swarm-integration.html`; kết thúc qua `tdq_finish.py --phase report`
  - Trước → Sau: Chưa có biên bản QC và báo cáo cuối đợt → Đầy đủ bằng chứng chạy tươi sau lần sửa cuối, HTML `status=current` và cổng commit/merge sẵn sàng
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất thi công, HỆ THỐNG PHẢI vượt qua 100% test Python/Rust, `smoke-e2e --changed` (`< 60s`), `tdq_meta_gate`, `agy plugin validate --strict` và `tdq archify status` (`current`)
  - Logic cốt lõi: Sinh `report-drilldown.json` qua `tdq archify` và gắn `<!-- tdq-archify-binding -->` vào báo cáo trước khi kết thúc pha `report`
  - Ca góc hiểm & Assert: Chạy lại `tdq archify status --json` sau mọi chỉnh sửa cuối cùng · `assert status["status"] == "current"`

**Xong P4 khi**: `Q1`–`Q5` đều PASS với bằng chứng tươi, `docs/tdq/qc/2026-12-03-1818-tdq-swarm-integration.md` và báo cáo 2 vùng + HTML đạt `status=current`.

## Definition of Done
- [x] Q1 Ngân sách `AGY-Native v2.2.0` & cấu trúc plugin: `AGENTS.md <= 2,500 B` (`+0 B`), `always-on <= 5,000 B` (`+0 B`), đúng `5` skills, `4` agents, `<= 5` hooks entries; bộ kiểm ngân sách và parity plugin PASS `100%` — `py -3 -B -X utf8 -m pytest tests/test_agy_v2_budget.py tests/test_plugin_scripts_parity.py -q`
- [x] Q2 Cấu hình `"swarm"` & Parity Python ↔ Rust (`tdq_config.py` ↔ `config_cmd.rs`): `tdq config show --json` Python và `tdq-dispatch.exe` khớp 100% khóa `swarm` (mặc định Hydrogen cho worker/explorer/integrator/monitor, `inherit` cho planner/QC/Red-Team); project override & `TDQ_SWARM_ASK_ON_OPEN` hoạt động; `TDQ_LOG=0` sạch stderr; bộ test đơn vị/parity cấu hình + `cargo test --locked` PASS — `py -3 -B -X utf8 -m pytest tests/test_swarm_config.py tests/test_rust_parity_timing_config.py -q`
- [x] Q3 Quy chuẩn học hỏi từ Swarm & Cổng hỏi bật chủ động (`full`/`quick`, trừ Fast Path): `swarm-orchestration.md` đủ 8 mẫu (`#seq`, `@name`, delegate, `fork`, `model`, `plan.json`+`Screenshot:`, `swarm_wait`+`[done]`, `branch` vs `inherit`), `< 24,000 B`; `interview.md`, `tdq-deep/SKILL.md`, `domain-deep-workflow.md`, `tdq-plan`, `qc.md` đầy đủ cổng hỏi opt-in; `i18n_check.py` `0` lỗi — `py -3 -B -X utf8 -m pytest tests/test_swarm_docs_opt_in.py -q`
- [x] Q4 Đồng bộ kho song song & không rò `.pyc`: `sync_plugin_scripts.py --check` = `0 drift`; SHA-256 `skills/` == `plugins/tdq-workflow-agy/skills/`; `tdq-config.json` == `plugins/tdq-workflow-agy/tdq-config.json`; `bin/tdq-dispatch.exe` == `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`; `0 .pyc` / `0 __pycache__` trong `plugins/tdq-workflow-agy/` — `py -3 -B -X utf8 scripts/sync_plugin_scripts.py --check`
- [x] Q5 Toàn bộ bộ test hồi quy, Smoke E2E, Meta-Gate & Master Architecture Portal: `tdq test tron-bo` PASS; `tdq test smoke-e2e --changed` (`< 60s`) PASS; `tdq_meta_gate.py` PASS; `agy plugin validate --strict plugins/tdq-workflow-agy` PASS; `tdq archify status --json` = `status=current`, `coverage_gaps=[]`, `spine_errors=[]` — `py -3 -B -X utf8 scripts/tdq_archify.py status --json`

## QC vòng 1 — fix
- [x] **QC1.1** (e2m) Sửa 3 câu cảnh báo `[R17]` trong `tdq-deep/SKILL.md`, `interview.md`, `swarm-orchestration.md` (và gương `skills/`) để mệnh đề `ask_question` mang ngữ cảnh `interview clarification` và thay `confirmed` → `accepted` — Test: `py -3 -B -X utf8 scripts/tdq_meta_gate.py`
  - Chạm: `plugins/tdq-workflow-agy/skills/tdq-deep/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/interview.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/swarm-orchestration.md`, `skills/tdq-deep/SKILL.md`, `skills/tdq-deep/references/interview.md`, `skills/tdq-deep/references/swarm-orchestration.md`
  - Vị trí neo: L26, L58, L9 tương ứng
  - Trước → Sau: `[R17] 6 finding(s)` → `0 finding(s)`
  - Logic: Thêm từ khóa `interview clarification` vào mệnh đề chứa `ask_question` + `quick`, đổi `if confirmed` → `if accepted`
  - Tiêu chí: `tdq_meta_gate.py` exit `0`
- [x] **QC1.2** (e2m) Tái tạo `docs/tdq/token-budget.json` qua `token_budget.py` và đồng bộ `scripts/defaults/token-budget.json` để hết cảnh báo `[R13]` stale hash trên `references/*.md` — Test: `py -3 -B -X utf8 -m pytest tests/test_rust_parity_doc_lint.py -q`
  - Chạm: `docs/tdq/token-budget.json`, `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`, `scripts/defaults/token-budget.json`
  - Vị trí neo: `token_budget.py` `sinh_khoa()` L108-133
  - Trước → Sau: `[R13] token measurement is stale / no record` → `token_budget.py --kiem` và `doc_lint.py skills CHANGELOG.md` exit `0`
  - Logic: Chạy `token_budget.py` rồi copy khớp sang `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json` và chạy `sync_plugin_scripts.py`
  - Tiêu chí: `test_rust_parity_doc_lint.py` PASS `100%`
