# SPEC — Tích hợp Tư duy Antigravity Swarm và Cổng Hỏi Bật Chủ động vào `TDQ-Workflow`

Ngày: 2026-12-03 · Bản: 1.0 · Brief: ../brief/2026-12-03-1818-tdq-swarm-integration.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Trước đây quy trình chỉ chạy đa tác tử kiểu bảng tin khi người dùng tự gõ lệnh kích hoạt và chưa đồng bộ các mẫu phối hợp hiện đại vào bộ luật chuẩn. Yêu cầu này bổ sung câu hỏi bật bảng tin ngay lúc mở việc cùng tài liệu vận hành chuẩn và cấu hình chọn mô hình linh hoạt theo từng vai trò. Nhờ đó hệ thống tận dụng được sức mạnh hợp tác đa tác tử có kiểm soát mà vẫn giữ ngữ cảnh nền gọn nhẹ.

## Mục lục

- 1. Mục tiêu & phạm vi
- 1b. Lộ trình
- 2. Đầu ra cụ thể
- 2b. Ranh giới module
- 2c. Luồng hoạt động & Sơ đồ kiến trúc
- 3. Cách tiếp cận & lý do
- 3b. Năng lực & công cụ
- 3c. Giải thuật & Xử lý cốt lõi
- 3d. Mental Model cho Fresher Dev
- 4. Yêu cầu bắt buộc
- 5. Ràng buộc & rủi ro
- 6. QC & Definition of Done
- 7. Câu hỏi còn mở

## 1. Mục tiêu & phạm vi
- **Mục tiêu:** Đưa khả năng hỏi bật chủ động chế độ hợp tác bảng tin và các nguyên lý điều phối tinh gọn từ Swarm vào bộ kỹ năng chuẩn cùng tệp cấu hình của quy trình, giúp nâng chất lượng đầu ra trên các tác vụ vừa và lớn mà không làm tăng dung lượng phần luôn nạp.
- **Trong phạm vi:**
  - Bổ sung câu hỏi chọn bật chế độ hợp tác bảng tin ngay đầu vòng phỏng vấn của luồng chuyên sâu và luồng nhanh, bỏ qua hoàn toàn luồng gọn; khi người dùng đồng ý thì duy trì hợp tác xuyên suốt từ khảo sát đến báo cáo.
  - Xây dựng tài liệu quy chuẩn vận hành học hỏi từ Swarm nạp theo nhu cầu: tham chiếu số bài đăng, bàn giao ngang hàng người viết với người kiểm, tách vai trò điều phối và nhân bản ngữ cảnh ấm.
  - Quy chuẩn hóa thêm việc đổi mô hình tại chỗ khi hết hạn mức, ngủ chờ không tốn chi phí, đóng phiên yên lặng và tách vùng làm việc riêng cho người ghi song song.
  - Bổ sung khối cấu hình cho Swarm vào tệp cấu hình chuẩn và bộ đọc cấu hình hai ngôn ngữ với mặc định người làm và giám sát dùng dòng mô hình hiệu năng cao Hydrogen còn người lập kế hoạch và kiểm định kế thừa mô hình đang dùng.
  - Cập nhật tài liệu lập kế hoạch, tài liệu kiểm định chất lượng và sổ đăng ký kiến trúc tổng để duy trì độ phủ toàn hệ thống ở mức hiện hành.
- **NGOÀI phạm vi:**
  - Không bổ sung chế độ Swarm thành một giá trị mới trong danh sách chế độ thi hành của trình quản lý trạng thái và bộ đo tốc độ hai nhánh để bảo toàn tương thích ngược toàn bộ lược đồ trạng thái hiện hữu.
  - Không sửa mã bộ lọc hook kiểm soát ghi tệp ngoài thư mục tài liệu cho bảng tổng quan hay bộ lọc điều phối tác tử con trong đợt này, chỉ ghi chú rõ cách xử lý an toàn khi gặp rào chắn ở pha điều tra hoặc trước khi thi công.

## 1b. Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Toàn bộ giao thức và quy tắc Antigravity Swarm được đọc trực tiếp từ kỹ năng dựng sẵn trên máy (`native_swarm`, `swarm_pane`) và mã nguồn cục bộ |
| Interview | CÓ | Đã chạy vòng phỏng vấn `ask_question` 4 câu (`A1`–`A4`) để chốt phạm vi lõi, thời điểm hỏi ở `full`/`quick`, cấu hình mặc định Hydrogen/inherit và `muc_qc = full` |
| QC độc lập (agent) | BỎ | Người dùng chốt `muc_qc = full` tại `A4`: chạy đủ DoD, toàn bộ unit/parity test Python & Rust (`cargo test --locked`, `pytest`), `smoke-e2e --changed` (`< 60s`) và Master Portal `tdq archify status` |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Tài liệu quy chuẩn Swarm nạp theo nhu cầu (`0 B` always-on) | `plugins/tdq-workflow-agy/skills/tdq-deep/references/swarm-orchestration.md` (đồng bộ `skills/tdq-deep/references/swarm-orchestration.md`) | Đủ 8 mẫu Swarm (`#seq`, `@name` P2P, Coordinator delegate, `fork`, `model` switch, `plan.json` + `Screenshot:`, `swarm_wait` + `[done]`, `branch` vs `inherit`), quy tắc kích hoạt opt-in hợp lệ, `< 24,000 B`, `i18n_check` 0 lỗi |
| 2 | Cổng hỏi bật Swarm đầu pha `analyze`/`quick_analyze` & dẫn nối luật/kỹ năng | `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `plugins/tdq-workflow-agy/skills/{tdq-deep/SKILL.md,tdq-deep/references/interview.md,tdq-deep/references/build-quality.md,tdq-deep/references/governance-addons.md,tdq-plan/SKILL.md,tdq-plan/references/plan-template.md,tdq-qc-report/references/qc.md}` (đồng bộ `skills/`) | Có câu hỏi opt-in Swarm trong `interview.md` (`full`/`quick`, trừ Fast Path), dẫn nối sang `swarm-orchestration.md`, `AGENTS.md` giữ nguyên `2,463 B` (`+0 B`), cổng kiểm ngân sách v2.2.0 PASS, `skills/` khớp 100% |
| 3 | Cấu hình `"swarm"` linh hoạt trong `tdq-config.json` & Dual-Track `tdq_config.py` / `config_cmd.rs` | `tdq-config.json`, `plugins/tdq-workflow-agy/tdq-config.json`, `plugins/tdq-workflow-agy/scripts/tdq_config.py` (sync `scripts/tdq_config.py`), `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs`, `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe` (`bin/tdq-dispatch.exe`) | `tdq config show --json` Python vs Rust khớp 100%, `resolve_swarm_config` & `resolve_swarm_role_model` trả đúng mặc định Hydrogen (`worker`/`explorer`/`integrator`/`monitor`) và `inherit` (`planner`/`plan_verifier`/`qc_tester`/`redteam_reviewer`), cho phép project override & `TDQ_SWARM_ASK_ON_OPEN` |
| 4 | Bộ unit & parity test mới cho cấu hình & quy chuẩn Swarm | Bộ test đơn vị cho cấu hình/quy chuẩn Swarm + bộ test đối chiếu parity Python ↔ Rust `tdq config` (chi tiết tên file khóa trong Plan) | Test mới chạy `red -> green`, trọn bộ pytest + `cargo test --locked` PASS, `sync_plugin_scripts.py --check` `0 drift` |
| 5 | Đồng bộ Master Architecture Registry & Portal | `docs/tdq/models/registry/{index.json,nodes/*.json}` + `docs/architecture/{index.html,manifest.json}` (qua `tdq archify sync-master`) | `tdq archify status --json` trả `status=current`, `coverage_gaps=[]`, `spine_errors=[]` |

## 2b. Ranh giới module

| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào |
|---|---|---|---|
| Cấu hình mặc định & bộ đọc Python | `tdq-config.json`, `plugins/tdq-workflow-agy/tdq-config.json`, `plugins/tdq-workflow-agy/scripts/tdq_config.py`, `scripts/tdq_config.py` | Không (stdlib Python + `utf8_io.py`) | 3, 4 |
| Bộ đọc cấu hình Rust CLI | `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs`, `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`, `bin/tdq-dispatch.exe` | `tdq-config.json` (JSON contract đồng bộ với `tdq_config.py`) | 3, 4 |
| Luật `model_decision` & Kỹ năng TDQ | `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `plugins/tdq-workflow-agy/skills/{tdq-deep,tdq-plan,tdq-qc-report}/**`, `skills/{tdq-deep,tdq-plan,tdq-qc-report}/**` | Cấu hình `"swarm"` (chỉ tham chiếu CLI `tdq config show`, không nhúng code) | 1, 2, 4 |
| Master Registry & Kiểm thử | `docs/tdq/models/registry/**`, `docs/architecture/**` + bộ kiểm thử đơn vị và parity Python/Rust | 3 module trên | 4, 5 |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

```mermaid
sequenceDiagram
    autonumber
    actor User as Người dùng
    participant Lead as Tác tử điều phối
    participant Cfg as Bộ đọc cấu hình
    participant Board as Bảng tin Swarm
    participant Workers as Đội tác tử thực thi và kiểm định

    User->>Lead: Mở yêu cầu chuyên sâu hoặc nhanh
    Lead->>Cfg: Đọc cấu hình bật hỏi và bảng mô hình theo vai trò
    Lead->>User: Hỏi có muốn bật bảng tin Swarm không cùng vòng phỏng vấn
    alt Người dùng chọn CÓ
        User-->>Lead: Đồng ý chạy với Swarm
        Lead->>Board: Mở bảng tin và gắn mô hình theo cấu hình từng vai trò
        Lead->>Workers: Giao các nhánh độc lập bằng thẻ ngắn và vùng nhánh riêng
        Workers->>Board: Trao đổi theo số thứ tự bài đăng và bàn giao chéo người viết với người kiểm
        Board-->>Lead: Đánh thức khi hoàn tất để tổng hợp và xuất báo cáo
    else Người dùng chọn KHÔNG
        User-->>Lead: Chạy luồng tiêu chuẩn
        Lead->>Lead: Tiếp tục quy trình thông thường không gọi công cụ bảng tin
    end
```

HTML Trước/Sau theo chuẩn Archify BA bốn tầng là nội dung chính; bảng dưới bổ trợ đối chiếu nhanh:

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Kích hoạt chế độ bảng tin | Chỉ chạy khi người dùng tự gõ lệnh kích hoạt ở đầu phiên chat, quy trình chưa chủ động hỏi | Chủ động hỏi người dùng ngay vòng phỏng vấn đầu ở luồng chuyên sâu và luồng nhanh; tuyệt đối không tự bật nếu chưa được đồng ý |
| Cách phối hợp đa tác tử | Phụ thuộc chép tóm tắt dài qua lại giữa người điều phối và từng tác tử con, chưa có bàn giao chéo tự nhiên | Áp dụng tham chiếu theo số thứ tự bài đăng, bàn giao trực tiếp giữa người viết và người kiểm, nhân bản ngữ cảnh ấm và đổi mô hình không mất hội thoại |
| Quản trị mô hình theo vai trò | Quy tắc chọn mô hình chỉ nằm trong tệp nội bộ chưa theo dõi ở một kho duy nhất | Đưa thành khối cấu hình chính thức dùng chung cho mọi dự án, mặc định Hydrogen cho người làm và kế thừa cho lập kế hoạch cùng kiểm định |

## 3. Cách tiếp cận & lý do
- **Chọn:** Tích hợp **opt-in có sự đồng ý rõ của người dùng** ngay đầu `analyze`/`quick_analyze` (`ask_question`) kết hợp tài liệu tham chiếu nạp theo nhu cầu `skills/tdq-deep/references/swarm-orchestration.md` (`0 B` vào `always-on`) và khối `"swarm"` trong `tdq-config.json` (đồng bộ Python `tdq_config.py` + Rust `config_cmd.rs`) — Vì:
  1. Tuân thủ tuyệt đối luật công cụ `swarm` của Antigravity (*chỉ gọi khi user gõ `/swarm`, có skill đọc được chỉ dẫn rõ, hoặc đã có swarm đang chạy; không bao giờ tự mở không hỏi*).
  2. Bảo toàn 100% trần ngân sách `AGY-Native v2.2.0` (`AGENTS.md = 2,463 B <= 2,500 B`, `always-on = 3,538 B <= 5,000 B`, đúng `5` plugin skills).
  3. Giữ tương thích ngược 100% với `state.json` schema `v6`, `implement_mode = "subagent"`, `tdq bench`, `tdq team` và `pre_tool_use.rs`.
- **Đã loại:**
  - *Thêm skill thứ 6 (`tdq-swarm`) hoặc thêm chỉ dẫn vào `AGENTS.md`*: bị chặn cứng bởi cổng kiểm ngân sách `v2.2.0` (`AGENTS.md` chỉ còn `37 B` đệm và khóa đúng 5 skill).
  - *Tự động kích hoạt Swarm ngầm không hỏi người dùng*: vi phạm luật opt-in nghiêm ngặt của công cụ `swarm` và gây tốn quota bất ngờ trên tác vụ nhỏ.
  - *Thêm enum `swarm` vào `VALID_MODES` & sửa `pre_tool_use.rs`*: đã bị loại rõ trong `A1` (`Mặt LOẠI`) để tránh phình phạm vi và giữ ổn định state schema v6.

## 3b. Năng lực & công cụ

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report` | `plugin:tdq-workflow-agy` | NỀN | Bộ kỹ năng điều phối Deep Path `build` và kiểm định mức `full` |
| `agy-customizations` | `builtin` | DÙNG | Xác nhận vị trí nạp tiến bộ (`model_decision` rule, `references/*.md`, `tdq-config.json`) không vỡ trần `always-on` (đầu ra §2 #1, #2) |
| `swarm_pane` | `builtin` | DÙNG | Chuẩn hóa hướng dẫn `plan.json` Overview (`goal`, `tasks`, `threads`) và dòng `Screenshot:` trong `swarm-orchestration.md` (đầu ra §2 #1) |
| `swarm_monitor`, `swarm_narrator` | `builtin` | KHÔNG | khác lĩnh vực (quy tắc hệ thống cấm coordinator nạp trực tiếp) |
| Đã xét 31 skill khác (`antigravity-guide`, `chrome-devtools`, `run-workflow`, `plugin`, ...) | `builtin` / `plugin` | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi
- **Bước 1 — Đọc và hợp nhất cấu hình `"swarm"` (Python `tdq_config.py` <-> Rust `config_cmd.rs`):**
  1. Khởi tạo `DEFAULT_CONFIG["swarm"]` với `ask_on_open: true`, `ask_lanes: ["full", "quick"]`, `strict_opt_in: true`, `role_models` (`worker: "gemini-4-hydrogen-high"`, `worker_complex: "gemini-4-hydrogen-xhigh"`, `explorer: "gemini-4-hydrogen-high"`, `integrator: "gemini-4-hydrogen-xhigh"`, `monitor: "gemini-4-hydrogen-high"`, `planner: "inherit"`, `plan_verifier: "inherit"`, `qc_tester: "inherit"`, `redteam_reviewer: "inherit"`), và `workspace_policy` (`concurrent_writers: "branch"`, `readers_verifiers_integrator: "inherit"`).
  2. Hợp nhất theo thứ tự ưu tiên `env > project (docs/tdq/config.json | tdq-config.json) > plugin (tdq-config.json) > defaults` qua `_deep_merge` / `deep_merge_map`.
  3. Chuẩn hóa kiểu boolean fail-closed cho `swarm.ask_on_open` và `swarm.strict_opt_in` (cảnh báo ISO-8601 stderr nếu cấu hình sai kiểu, giữ nguyên giá trị trước), áp dụng biến môi trường `TDQ_SWARM_ASK_ON_OPEN` (chuỗi `0/false/no/off` hoặc `1/true/yes/on`).
  4. Cung cấp hàm Python `resolve_swarm_config(cwd=None)` và `resolve_swarm_role_model(role, complex_task=False, cwd=None)`: ánh xạ alias vai trò (`w*` -> `worker`/`worker_complex`, `tdq-explorer` -> `explorer`, `tdq-qc-tester` -> `qc_tester`, `tdq-reviewer` -> `redteam_reviewer`); nếu giá trị là `"inherit"` hoặc rỗng -> trả `"inherit"` (lúc gọi `swarm{action:"add"}` để trống trường `model`).
- **Bước 2 — Luồng hỏi bật Swarm khi mở request (`interview.md` + `tdq-deep/SKILL.md` + `swarm-orchestration.md`):**
  1. Ngay khi vào `analyze` (`full`) hoặc `quick_analyze` (`quick`), tác tử đọc cấu hình `swarm.ask_on_open` (mặc định `true`). Nếu cuộc trò chuyện chưa có Swarm đang chạy và `ask_on_open == true` và lane thuộc `ask_lanes` (không bao giờ hỏi ở Fast Path), gộp 1 câu hỏi opt-in rõ ràng vào vòng `ask_question` đầu tiên: *"Bạn có muốn chạy request này với Antigravity Swarm (bảng tin đa tác tử song song cho chất lượng cao hơn, tốn thêm quota) không?"* (lựa chọn A `(Recommended)` trên việc lớn/đa module: `Có — bật Antigravity Swarm xuyên suốt analyze -> implement -> qc -> report`, lựa chọn B: `Không — chạy luồng TDQ tiêu chuẩn`).
  2. Ghi nguyên văn câu trả lời vào `Brief ## Hỏi đáp`.
  3. Nếu người dùng chọn **CÓ** (hoặc đã tự gõ `/swarm`), tác tử đọc `skills/tdq-deep/references/swarm-orchestration.md` + `native_swarm` + `swarm_pane`, kích hoạt Swarm xuyên suốt `analyze` (read-only explorers `workspace:"inherit"`) -> `spec`/`plan` (Planner `inherit`) -> `implement` (khi duyệt Plan ghi `--mode subagent`, concurrent writers `workspace:"branch"` + verifier `inherit`) -> `qc` (`qc-tester` / `redteam-reviewer` `inherit`) -> `report` (`integrator` + đóng `[done]` không có `@` để yên `monitor` + gắn dòng `open_board`).
  4. Nếu người dùng chọn **KHÔNG**, tuyệt đối không gọi bất kỳ hành động `swarm` nào (`status`/`models`/`add`/`title`), tiếp tục bằng `main` hoặc `invoke_subagent` bình thường.
- **Bước 3 — 8 Nguyên lý Swarm chuẩn hóa trong `swarm-orchestration.md`:**
  1. Coordinator điều phối, không viết code nặng inline; dùng `swarm_wait{since}` ngủ 0 token.
  2. Tham chiếu `#seq` thay vì chép dán báo cáo giữa các worker.
  3. `@name` là chuông đánh thức, không CC thừa; bàn giao ngang hàng `author <-> verifier` (1 verifier cho 2–4 author; verifier chỉ báo lỗi, author tự sửa để 0 trùng file).
  4. Nhân bản ngữ cảnh ấm `fork` khi tách hướng điều tra hoặc thay worker; gom lô đồng nhất bằng `tasks`/`n` khi phù hợp.
  5. Đổi model tại chỗ `swarm{action:"model"}` khi cạn quota/capacity (không `kill` + `add` mất ngữ cảnh; báo rõ cho người dùng lý do đổi).
  6. Bảng model/effort đọc từ `tdq-config.json` `swarm.role_models` (mặc định Hydrogen cho worker/explorer/integrator/monitor, `inherit` cho planner/QC/Red-Team; tôn trọng ghi đè của user trong Plan `## Phân bổ Model & Effort`).
  7. Cô lập workspace (`branch` cho concurrent writers, land + verify trước `kill`; `inherit` cho readers/verifiers/`monitor`/`integrator`), kèm lưu ý bản sao `branch` không chứa tệp untracked `docs/tdq/state.json` / `brief`/`spec`/`plan` nên phải truyền đủ đường dẫn tuyệt đối hoặc hợp đồng trong brief/`#seq`.
  8. UI Overview `swarm_pane` (`plan.json` + dòng `Screenshot:` khi đổi giao diện, kèm lưu ý bỏ qua an toàn nếu hook `[TDQ:APPROVE]` chặn ghi ngoài `docs/` ở `analyze`/`investigate` — tuyệt đối không vượt rào hook) và đóng phiên sạch bằng 1 dòng `[done] <tóm tắt>` (không có `@`) + dòng `open_board` nguyên văn.
- **Độ phức tạp:** Tra cấu hình & ánh xạ vai trò $O(K)$ theo số khóa cấu hình ($K < 30$), bộ nhớ $O(K)$, thời gian thực thi `< 5 ms`.
- **Ca góc hiểm:**
  - `swarm.ask_on_open` hoặc `TDQ_SWARM_ASK_ON_OPEN` nhận giá trị sai kiểu (vd. `"maybe"`, `123`) -> ghi cảnh báo ISO-8601 stderr (tắt bằng `TDQ_LOG=0`), giữ giá trị hợp lệ trước đó (`true`), không crash.
  - `swarm.role_models` bị thiếu vai trò hoặc ghi đè bằng chuỗi rỗng/không phải chuỗi -> fallback an toàn về mặc định của vai trò đó (`gemini-4-hydrogen-high` cho worker, `inherit` cho QC/planner).
  - Người dùng gọi `/swarm` trực tiếp ở prompt đầu -> nhận diện Swarm đã được user chủ động bật, không hỏi lặp thừa câu "có muốn bật Swarm không?".
  - Chạy trên môi trường không hỗ trợ công cụ `swarm` (hoặc user tắt) -> lùi êm về luồng `main` / `invoke_subagent` mà không gãy quy trình.

## 3d. Mental Model cho Fresher Dev
- **Ẩn dụ:** Hãy xem tác tử điều phối như nhạc trưởng, còn bảng tin Swarm là bản tổng phổ chung. Nhạc trưởng luôn hỏi trước xem buổi diễn có bật dàn nhạc không rồi mới phân công từng nhóm phối hợp qua số trang chung.
- **Thuật ngữ:**
  - `Kích hoạt chủ động có xin phép`: hệ thống chỉ mở đội đa tác tử sau khi người dùng gật đầu rõ ràng ở đầu yêu cầu, tránh tốn tài nguyên ngoài ý muốn.
  - `Tham chiếu số bài đăng`: thay vì chép lặp lại cả đoạn báo cáo dài sang tác tử khác, chỉ cần nhắc đúng số thứ tự bài đăng trên bảng tin chung.
  - `Bàn giao ngang hàng`: người kiểm định báo thẳng lỗi cho người viết sửa thay vì đùn đẩy qua người điều phối hoặc hai người cùng sửa một tệp.

## 4. Yêu cầu bắt buộc
- `tdq_config.py` và `config_cmd.rs` phát log cảnh báo chuẩn ISO-8601 ra `stderr` khi gặp giá trị cấu hình sai kiểu, tắt sạch hoàn toàn khi đặt `TDQ_LOG=0`, và giữ `stdout` JSON thuần 100%.
- Toàn bộ hàm thêm/sửa trong `tdq_config.py` và `config_cmd.rs` `<= 50` dòng (`cyc <= 10`, `cog <= 15`), không có placeholder/TODO, không nuốt lỗi, `encoding="utf-8"`.
- Mọi tệp trong `plugins/tdq-workflow-agy/{rules,skills,scripts}` tuân thủ `scripts/i18n_check.py` (tiếng Anh chuẩn, chỉ dùng `<!-- i18n-allow -->` cho tiêu đề/chuỗi khung canon).
- Đồng bộ 100% không lệch giữa: `plugins/tdq-workflow-agy/scripts/tdq_config.py` -> `scripts/tdq_config.py`, `tdq-config.json` <-> `plugins/tdq-workflow-agy/tdq-config.json`, `plugins/tdq-workflow-agy/skills/` <-> `skills/`, và biên dịch lại `tdq-dispatch.exe` (`plugins/tdq-workflow-agy/bin/tdq-dispatch.exe` & `bin/tdq-dispatch.exe`).
- Cập nhật `docs/tdq/models/registry/` và chạy `tdq archify sync-master` bảo đảm `0 coverage_gaps` và `0 spine_errors`.

## 5. Ràng buộc & rủi ro
Các ràng buộc kiến trúc bắt buộc từ `docs/kien-truc.md`:
- `hooks/` được gọi `scripts/`; `scripts/` không import `hooks/` — chạm ở `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs` và `scripts/tdq_config.py` (chỉ chia sẻ hợp đồng JSON `tdq-config.json`, không phụ thuộc chéo).
- `skills/` không chép code vào thân skill, chỉ nhắc tên lệnh CLI của `scripts/` — chạm ở `skills/tdq-deep/references/swarm-orchestration.md`, `skills/tdq-deep/SKILL.md`, `skills/tdq-plan/SKILL.md`, `skills/tdq-qc-report/references/qc.md`.
- Chỉ `scripts/tdq_state.py` được ghi `docs/tdq/state.json` — không chạm `tdq_state.py` hay `state.json` schema.
- `2026-11-29 AGY-Native v2.0.0`: giữ nguyên `AGENTS.md <= 2,500 B` (hiện `2,463 B`), tổng `always-on <= 5,000 B` (hiện `3,538 B`), cố định `5` plugin skills, `4` agents, `hooks.json <= 5` entries trên `3` events — khóa bởi cổng kiểm ngân sách `AGY-Native v2.2.0`.
- Mô hình 2 nhánh `dev`/`main`, làm trên nhánh `feat/tdq-swarm-integration`, `0 .pyc` / `0 __pycache__` trong `plugins/tdq-workflow-agy/`.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Lệch JSON giữa `tdq_config.py` (Python) và `config_cmd.rs` (Rust `tdq-dispatch.exe`) | Bộ test parity thất bại hoặc hành vi sai giữa bản Rust và fallback Python | Cập nhật đồng thời cả `tdq_config.py` và `config_cmd.rs`, biên dịch lại `tdq-dispatch.exe` và mở rộng kiểm parity trực tiếp trên khóa `swarm` |
| Lệch đồng bộ giữa `skills/` và `plugins/tdq-workflow-agy/skills/` hoặc quên `sync_plugin_scripts.py` | Plugin cài đặt thiếu tài liệu mới hoặc parity script trượt | Khóa đồng bộ 2 chiều trong Plan & DoD `Q4`, chạy `sync_plugin_scripts.py --check` và so SHA-256 trọn bộ `skills/` + `tdq-config.json` |
| Thêm tệp tài liệu mới gây thiếu độ phủ Master Architecture Portal (`coverage_gaps`) hoặc vi phạm `i18n_check.py` | Trượt cổng `QC-F3` / `tdq_meta_gate.py` | Chạy `i18n_check.py` trên mọi tệp chạm, cập nhật `docs/tdq/models/registry/` và chạy `tdq archify sync-master` + `tdq archify status --json` ở `Q5` |
| Binary Rust Linux/macOS trong `bin/` chưa được biên dịch lại trên máy Windows cục bộ | Nếu CI 3-OS chưa chạy, binary `linux`/`darwin` giữ bản mặc định cũ (vẫn đọc đúng khóa `"swarm"` từ `tdq-config.json` qua `deep_merge_map`, chỉ thiếu env override `TDQ_SWARM_ASK_ON_OPEN` cho đến khi CI build 3-OS) | Ghi rõ giới hạn bản build Windows-local trong báo cáo và đảm bảo `tdq-config.json` chứa đủ khóa `"swarm"` để binary cũ trên Linux/macOS vẫn hợp nhất JSON đầy đủ |

## 6. QC & Definition of Done

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Ngân sách `AGY-Native v2.2.0` & cấu trúc plugin | `AGENTS.md <= 2,500 B` (`+0 B`), `always-on <= 5,000 B` (`+0 B`), đúng `5` skills, `4` agents, `<= 5` hooks entries; bộ kiểm ngân sách và parity plugin PASS `100%` | `AGENTS.md = 2,463 B`, `always-on = 3,538 B`, kiểm ngân sách + parity script đạt `10 passed in 5.76s` | Chuyển toàn bộ nội dung chi tiết sang `skills/tdq-deep/references/swarm-orchestration.md` (`0 B` always-on) |
| Q2 | Cấu hình `"swarm"` & Parity Python ↔ Rust (`tdq_config.py` ↔ `config_cmd.rs`) | `tdq config show --json` Python và `tdq-dispatch.exe` khớp 100% khóa `swarm` (mặc định Hydrogen cho worker/explorer/integrator/monitor, `inherit` cho planner/QC/Red-Team); project override & `TDQ_SWARM_ASK_ON_OPEN` hoạt động; `TDQ_LOG=0` sạch stderr; bộ test đơn vị/parity cấu hình + `cargo test --locked` PASS | Kiểm parity config + timing hiện đạt `6 passed in 4.80s`; chưa có khóa `swarm` trong `tdq-config.json` | Rà lại bảng `default_config_value()` & `merge_config_layer` trong `config_cmd.rs` rồi biên dịch lại `tdq-dispatch.exe` |
| Q3 | Quy chuẩn học hỏi từ Swarm & Cổng hỏi bật chủ động (`full`/`quick`, trừ Fast Path) | `swarm-orchestration.md` đủ 8 mẫu (`#seq`, `@name`, delegate, `fork`, `model`, `plan.json`+`Screenshot:`, `swarm_wait`+`[done]`, `branch` vs `inherit`), `< 24,000 B`; `interview.md`, `tdq-deep/SKILL.md`, `domain-deep-workflow.md`, `tdq-plan`, `qc.md` đầy đủ cổng hỏi opt-in; `i18n_check.py` `0` lỗi | `0` tệp `swarm-orchestration.md`, `0` câu hỏi opt-in Swarm trong `interview.md` (`85` dòng) và `tdq-deep` (`43` dòng) | Bổ sung mục thiếu hoặc gắn `<!-- i18n-allow -->` đúng chuẩn cho chuỗi tiếng Việt canon |
| Q4 | Đồng bộ kho song song & không rò `.pyc` | `sync_plugin_scripts.py --check` = `0 drift`; SHA-256 `skills/` == `plugins/tdq-workflow-agy/skills/`; `tdq-config.json` == `plugins/tdq-workflow-agy/tdq-config.json`; `bin/tdq-dispatch.exe` == `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`; `0 .pyc` / `0 __pycache__` trong `plugins/tdq-workflow-agy/` | `sync_plugin_scripts --check` = `0 drift`; `skills/` và `tdq-config.json` đang khớp `100%` | Chạy `sync_plugin_scripts.py` và đồng bộ lại cặp tệp lệch rồi tái kiểm |
| Q5 | Toàn bộ bộ test hồi quy, Smoke E2E, Meta-Gate & Master Architecture Portal | `tdq test tron-bo` PASS; `tdq test smoke-e2e --changed` (`< 60s`) PASS; `tdq_meta_gate.py` PASS; `agy plugin validate --strict plugins/tdq-workflow-agy` PASS; `tdq archify status --json` = `status=current`, `coverage_gaps=[]`, `spine_errors=[]` | `tdq archify status --json` = `current`, `required=123`, `covered=123`, `gaps=0`, `spine_errors=0` | Cập nhật `docs/tdq/models/registry/` + chạy `tdq archify sync-master` cho đến khi `0 gaps`, `0 spine_errors` |

DoD: Hoàn tất đủ 5 đầu ra §2, vượt qua toàn bộ `Q1`–`Q5` với bằng chứng chạy tươi (`pytest`, `cargo test --locked`, `i18n_check.py`, `sync_plugin_scripts.py --check`, `smoke-e2e --changed`, `tdq_meta_gate.py`, `agy plugin validate --strict`, `tdq archify status = current`), `0 .pyc` và báo cáo 2 vùng kèm Archify Drill-Down HTML đạt `status=current`.

## 7. Câu hỏi còn mở

(Không có — toàn bộ phạm vi, thời điểm hỏi bật Swarm, chính sách model mặc định và mức kiểm định `full` đã được chốt tại `docs/tdq/brief/2026-12-03-1818-tdq-swarm-integration.md` mục `## Hỏi đáp`.)
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-03-1818-tdq-swarm-integration-preview.manifest.json -->
<!-- manifest_digest: d0950bf7e51cf872772013fc0fc8ac39305d91da9186404991f0b76da2f3e6e9 -->
<!-- tdq-archify-binding:end -->