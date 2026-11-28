# SPEC — Tích hợp các cơ chế tương thích từ Paperclip và mở rộng Domain Pack (Giỏ 1 + Giỏ 2)

Ngày: 2026-11-28 · Bản: 1.0 · Brief: ../brief/2026-11-28-0256-tich-hop-paperclip-gio-12.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Chế độ: full · Loại: build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Đợt nâng cấp này đưa trọn bộ tính năng tương thích từ Paperclip và bốn gói lĩnh vực mới vào TDQ Workflow trên cả Python lẫn Rust. Hệ thống bổ sung kiểm lỗi gói lĩnh vực và phân quyền công cụ ngoài theo kiểu cộng dồn an toàn. Đầu ra tóm tắt tài liệu sẽ được che khóa bí mật kèm cảnh báo chèn lệnh, còn bàn giao từ trợ lý sẽ tự kiểm chứng đầy đủ. Mọi ràng buộc lõi và toàn bộ kiểm thử hiện hành đều được bảo toàn.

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

- **Mục tiêu:** Triển khai trọn vẹn 5 hạng mục Giỏ 1 (`A1`–`A3`, `B1`–`B2`) và 3 hạng mục Giỏ 2 (`C1`–`C3`) trên `TDQ-Workflow-Antigravity` (`v0.108.0`), mở rộng từ 4 lên 8 Domain Pack mặc định đồng bộ Python–Rust, hỗ trợ cộng dồn cấu hình MCP kèm 6 preset Marketplace, bảo vệ dữ liệu tóm tắt CCR/log bằng che secret nâng cao + cảnh báo Prompt Injection local và siết Claim-vs-Proof ở `SubagentStop` mà giữ nguyên `schema_version=6`, `23` mã AGY, `0` DB ngoài và `0` hồi quy trên toàn bộ bộ kiểm thử hiện có.
- **Trong phạm vi:**
  - `A1` + `C2` (`scripts/tdq_domains.py` + `scripts/defaults/domains/` + Rust `EMBEDDED_DOMAIN_PACKS`): validate kiểu trường tương thích partial override, trường `priority` (mặc định `0`) giải hòa điểm giữ nguyên 4 pack gốc, lệnh CLI sinh/kiểm tra pack dự án, và nhúng thêm 4 gói mặc định mới (`security.json`, `devops.json`, `designer.json`, `cto.json` — tổng 8 gói).
  - `A3` + `C1` phần policy + `C3` (`scripts/mcp_policy.py` + Rust `pre_tool_use.rs`): thêm 3 khóa cộng dồn mảng (`append_trusted_servers`, `append_read_prefixes`, `append_write_prefixes`) trên cả Python lẫn Rust; thêm lệnh CLI `mcp_policy.py preset` (`list` và áp dụng 6 preset `sonarqube`, `orca-security`, `harness`, `arize`, `figma`, `stripe` mặc định chỉ đọc, ghi qua `approve`) dưới sidecar lock.
  - `B1` + `C1` phần CCR (`scripts/setup_status.py`, `scripts/tdq_ccr.py`, Rust `storage.rs`): mở rộng `mask_secrets` (JSON secret keys kể cả dạng escaped, compound `Authorization`, JWT `eyJ...`, username/homeDir masking); áp dụng che khóa + 4 mẫu regex Prompt Injection + bất biến `input_redaction_mismatch` (quét nguyên văn trước, che bản tóm tắt sau, gắn `[UNTRUSTED-CONTENT-WARNING]` trên dữ liệu ngoài `dom`/`log`/`json`) vào stdout `tdq_ccr.summarize_file` mà **giữ nguyên `.raw` SHA-256 lossless**; đồng bộ che secret vào `storage.rs::check_and_store_ccr` trước khi ghi `.txt` bằng crate `regex` sẵn có.
  - `B2` (`hooks/scripts/subagent_stop.py`): khi writer subagent báo hoàn tất nhưng `handoff_valid == False` hoặc thiếu bằng chứng `test_result`, tự động ghi cảnh báo vào Blackboard (`tdq_team.blackboard_record`) và phát ngữ cảnh nhắc Leader kiểm tra lại (giữ nguyên `23` mã AGY).
  - Biên dịch và kiểm thử `tdq-dispatch.exe` trên Windows local, cập nhật đồng bộ bản gói plugin `plugins/tdq-workflow-agy/` qua `tools/build_agy_plugin.py` và bổ sung đầy đủ unit test + parity test.
- **NGOÀI phạm vi:**
  - Không tích hợp 4 mục Giỏ 3 đã loại bỏ: OpenRouter LLM Classifier / bảng accounting, PostgreSQL `issueWatchdogs` daemon, Daytona/Chromium TestOps & `agent-instruction-revisions`, Coordinator Web Chat UI / AES-GCM tool signing.
  - Không cài đặt plugin Marketplace hoặc tài khoản OAuth/API key lên máy cá nhân.
  - Không biên dịch chéo 3 binary Linux/macOS trên Windows (để CI `.github/workflows/build-rust-hooks.yml` build sau khi push).
  - Không thêm script Python mới vào danh sách runtime module của bộ đóng gói portable và không tăng `schema_version` hay thêm mã cổng AGY thứ 24.

## 1b. Lộ trình

Chép nguyên từ brief mục `### Lộ trình`:

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Đã hoàn tất kiểm chứng Paperclip `v2026.1117.0` & Marketplace tại `docs/tdq/research/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md` ngày `2026-11-28` |
| Interview | CÓ | Đã hoàn tất Vòng 1 (`1b 2a 3a 4a 5a`), chốt sạch phạm vi Giỏ 1+2 và `muc_qc=full` |
| Archify BA preview (`spec`) | CÓ | Bắt buộc cho `lane=full`, `work_kind=build` trước cổng duyệt spec |
| Spec + Plan | CÓ | Khung bất biến: chốt hợp đồng Python/Rust/Pack và tách Wave sạch trước khi sửa code |
| Implement + `cargo build` + `build_agy_plugin` | CÓ | Triển khai Giỏ 1 + Giỏ 2 theo từng task Red → Green và đồng bộ gói AGY Windows |
| QC mức `full` | CÓ | Theo chốt `4a`: DoD + trọn bộ unit test + `cargo test --locked` + parity + clean code |
| QC độc lập (`tdq-qc-tester`) | BỎ | User chốt `4a` (`muc_qc=full`, chỉ bật ở `ultra`) |
| Report + Archify HTML | CÓ | Xuất cặp báo cáo MD 2 tầng + HTML trực quan và hỏi chốt commit |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | 4 gói Domain Pack mặc định mới + nâng cấp `tdq_domains.py` (schema validate, `priority`, CLI `init-pack`/`validate`) | `scripts/defaults/domains/{security,devops,designer,cto}.json`, `scripts/tdq_domains.py` | 8 gói nạp đúng chuẩn ASCII, 10 câu định tuyến gốc giữ nguyên, 4 câu mới định tuyến trúng, partial override và hàm `<= 50` dòng qua kiểm thử |
| 2 | Hỗ trợ `append_*` + CLI `preset` 6 plugin Marketplace trong `mcp_policy.py` | `scripts/mcp_policy.py` | Áp dụng preset không làm mất `trusted_servers` gốc, giữ quyền ghi qua `approve`, hàm `<= 50` dòng qua kiểm thử |
| 3 | Nâng cấp che secret mở rộng + Prompt Injection Guard (`input_redaction_mismatch`) giữ `.raw` lossless | `scripts/setup_status.py`, `scripts/tdq_ccr.py` | Tóm tắt stdout che đủ JSON/JWT/Bearer/homeDir, gắn `[UNTRUSTED-CONTENT-WARNING]` khi phát hiện tiêm (kể cả ẩn trong trường secret), `retrieve_record` khôi phục đúng `100%` byte gốc SHA-256 |
| 4 | Chốt Claim-vs-Proof tự động ở `SubagentStop` | `hooks/scripts/subagent_stop.py` | Writer kết thúc với `handoff_valid=False` hoặc thiếu `test_result` tự ghi Blackboard và trả ngữ cảnh nhắc Leader mà không gãy telemetry |
| 5 | Đồng bộ Rust `tdq-dispatch` (8 `EMBEDDED_DOMAIN_PACKS`, `append_*` MCP policy, che secret trong `check_and_store_ccr`) + binary Windows | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `hooks/rust/tdq-dispatch/src/storage.rs`, `plugins/tdq-workflow-agy/` | `cargo test --locked` đạt `0` lỗi, `tools/build_agy_plugin.py` biên dịch và đóng gói `tdq-dispatch.exe` sạch, kiểm thử parity Python–Rust giữ đúng 23 mã AGY |
| 6 | Đồng bộ danh mục đóng gói portable và báo cáo hoàn tất | Danh mục `APPROVED_RELEASE_DOCS` trong kiểm thử đóng gói, `docs/tdq/reports/2026-11-28-0256-tich-hop-paperclip-gio-12.{md,html}` | Kiểm thử đóng gói portable và trọn bộ unit test toàn kho qua xanh, Archify HTML báo cáo đạt `current` |

## 2b. Ranh giới module

Xây dựng từ đối chiếu thực tế Grep + Rust LSP (`find_references` trên `EMBEDDED_DOMAIN_PACKS`, `merge_policy_override`, `check_and_store_ccr`) + Graphify:

| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào |
|---|---|---|---|
| **M1 — Domain Pack Engine** | `scripts/tdq_domains.py`, `scripts/defaults/domains/{security,devops,designer,cto}.json` | `tdq_config`, `utf8_io`, lazy `skill_router` (cấm import `hooks/`) | `#1`, `#6` |
| **M2 — MCP Policy & Presets** | `scripts/mcp_policy.py` | `tdq_config`, `tdq_lease`, `utf8_io` (cấm import `hooks/` hay `tdq_state`) | `#2` |
| **M3 — Redaction & CCR Guard** | `scripts/setup_status.py`, `scripts/tdq_ccr.py` | Stdlib `re`, `hashlib`, `json`, `os`, `utf8_io` (không import `hooks/`) | `#3` |
| **M4 — Subagent Claim Guard** | `hooks/scripts/subagent_stop.py` | `hooks/scripts/_common.py`, `scripts/tdq_state.py`, `scripts/tdq_team.py` | `#4` |
| **M5 — Rust Dispatcher Sync** | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `hooks/rust/tdq-dispatch/src/storage.rs` | Đọc nhúng từ **M1** (`scripts/defaults/domains/*.json`), đồng bộ luật từ **M2** và **M3**; dùng crate `serde`, `serde_json`, `regex`, `sha2` sẵn trong `Cargo.toml` | `#5` |
| **M6 — AGY Plugin Sync** | `plugins/tdq-workflow-agy/` (sinh tự động bằng `tools/build_agy_plugin.py`) | Tiêu thụ **M1**–**M5** ở bước đóng gói cuối | `#5`, `#6` |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

Bản xem trước trực quan Trước/Sau (`Archify BA`): [2026-11-28-0256-tich-hop-paperclip-gio-12-preview.html](2026-11-28-0256-tich-hop-paperclip-gio-12-preview.html).

```mermaid
sequenceDiagram
    autonumber
    actor User as Người dùng / Hook Event
    participant Py as Python CLI (domains/mcp/ccr/subagent_stop)
    participant Rust as Rust tdq-dispatch (pre_tool_use/storage)
    participant Disk as docs/tdq & .tdq-runtime/ccr

    User->>Py: Route prompt / Apply MCP preset / Summarize CCR
    Py->>Disk: Validate pack, merge append_* (lock), giữ .raw lossless
    Py-->>User: Domain trúng (8 pack) / Stdout đã che khóa + cảnh báo tiêm
    User->>Rust: PreToolUse / PostToolUse hook event
    Rust->>Disk: Đọc 8 pack + append_* MCP; che secret trước khi ghi .txt CCR
    Rust-->>User: Quyết định Parity (giữ nguyên 23 mã AGY)
```

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Domain Pack mặc định | 4 gói cố định; `_read_pack_file` không kiểm kiểu trường; mọi ca hòa điểm rơi về `code-build` | 8 gói mặc định (thêm `security`, `devops`, `designer`, `cto`) đồng bộ Rust; kiểm kiểu trường hỗ trợ partial override; `priority` phá hòa mà giữ fallback `priority=0` cho 4 gói gốc |
| Chính sách MCP ngoài | Ghi đè toàn bộ mảng `trusted_servers`/`read_prefixes`/`write_prefixes` làm mất server nền | Hỗ trợ `append_*` song song Python–Rust + lệnh `mcp_policy.py preset` cho 6 plugin chỉ đọc mặc định, giữ quyền ghi qua `approve` |
| Bảo vệ CCR, Log & Subagent | `tdq_ccr` và Rust `storage.rs` lưu/in thô chưa che JSON/JWT; chưa quét chèn lệnh; `subagent_stop` chỉ log `_info` khi handoff lỗi | Giữ `.raw` lossless ở Python; che khóa mở rộng + 4 regex tiêm với `input_redaction_mismatch` trên stdout tóm tắt; Rust `storage.rs` che secret bản `.txt`; `subagent_stop` tự ghi Blackboard và phát cảnh báo |

## 3. Cách tiếp cận & lý do

- **Chọn:** Nâng cấp trực tiếp trên các module sẵn có (`tdq_domains.py`, `mcp_policy.py`, `setup_status.py`, `tdq_ccr.py`, `subagent_stop.py`, `pre_tool_use.rs`, `storage.rs`), thêm 4 tệp JSON mặc định ASCII trong `scripts/defaults/domains/` và compile `tdq-dispatch.exe` trên Windows qua `tools/build_agy_plugin.py`.
- **Vì:** Giữ nguyên số lượng runtime script Python (không làm phình `APPROVED_RUNTIME_MODULES`), tận dụng sẵn crate `regex = "1.10"` trong `Cargo.toml` nên không thêm dependency ngoài (`--locked`), và giải quyết đồng thời cả 2 giỏ đã được kiểm chứng ở báo cáo `2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md`.
- **Đã loại:**
  - Tách module Python mới kiểu `tdq_prompt_guard.py` — vì phải mở rộng `APPROVED_RUNTIME_MODULES` và nhân thêm điểm kiểm đóng gói không cần thiết.
  - Sửa `tdq_ccr.ingest_bytes` để che thẳng vào tệp `.raw` — vì sẽ phá hợp đồng `100%` lossless SHA-256 của `retrieve_record`.
  - Bổ sung mã cổng thứ 24 cho Prompt Injection hay Claim-vs-Proof — vì vi phạm khóa `23` mã `all_agy_codes` trong kiểm thử parity.

## 3b. Năng lực & công cụ

Chép từ brief mục `### Năng lực dùng được`:

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-intake`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-conventions`, `tdq-setup`, `tdq-status`, `tdq-check-status`, `tdq-checkportable`, `tdq-lean` | `plugin:tdq-workflow` / `plugin:tdq-workflow-agy` | NỀN | Quy trình lõi đang vận hành request này |
| Đã xét 19 skill khác trên đĩa và toàn bộ skill built-in/plugin khác | user/plugin/built-in | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi

- **Từng bước giải thuật (Step-by-step Execution Logic):**
  1. **Validate & Route Domain Pack (`M1`):**
     - Đọc gói từ `defaults/domains/` rồi ghi đè từ `docs/tdq/domains/`.
     - Kiểm tra kiểu các trường có mặt (`bool` cho `allow_downgrade`/`escalate_on_code_edit`, `list[str]` cho `preferred_skills`/`keywords_*`, `int` cho `priority` mặc định `0`, enum `build|investigate` cho `default_work_kind`). Gói override một phần chỉ cần hợp lệ các trường nó khai; gói mới hoàn toàn thiếu trường hoặc sai kiểu thì ghi `WARN` và bỏ qua an toàn.
     - Khi chấm điểm `_select_best_pack`: tìm `top_score`; nếu `len(leaders) > 1`, so sánh `priority` (mặc định `0`). Nếu duy nhất 1 pack có `priority` cao nhất → chọn pack đó (`reason=priority_tie_break`); nếu vẫn hòa → trả `DEFAULT_DOMAIN_ID` (`ambiguous_tie_fallback`).
  2. **Hợp nhất `append_*` & Preset MCP (`M2` + `M5`):**
     - Sau khi áp ghi đè trực tiếp (`trusted_servers`, `read_prefixes`, `write_prefixes`), nếu có `append_trusted_servers`, `append_read_prefixes` hoặc `append_write_prefixes` (phải là mảng chuỗi), nối các phần tử chưa tồn tại (so sánh lowercase, giữ thứ tự ổn định) vào mảng kết quả. Nếu kiểu không phải mảng → trả cờ `corrupt=True` fail-closed.
     - Lệnh `mcp_policy.py preset <ten>` giữ khóa `acquire_sidecar_lock`, nạp `docs/tdq/mcp-policy.json`, thêm server của preset vào `append_trusted_servers` (không chạm `write_prefixes` nên thao tác ghi vẫn đòi `approve`) và ghi atomic.
  3. **Quét Prompt Injection trước — Che Secret sau (`M3` + `M5`):**
     - Trong `tdq_ccr.summarize_file`: lưu nguyên vẹn `raw` bytes vào `.raw` + SHA-256. Trước khi che secret, giải mã UTF-8 (`errors="replace"`) chạy 4 mẫu regex Prompt Injection (`ignore_previous_instructions`, `reveal_system_prompt`, `instruction_hijack`, `secret_exfiltration`) trên nguyên văn gốc; so sánh nguyên văn trước/sau che để đảm bảo nếu redaction làm ẩn chuỗi chứa mẫu tiêm (bất biến `input_redaction_mismatch`) thì vẫn ghi nhận đủ `findings`.
     - Che secret trên đoạn tóm tắt stdout (URL params, cờ CLI, biến `ENV=`, compound `Authorization Bearer/Basic`, JSON/escaped-JSON secret fields, chuỗi JWT `eyJ...`, và đường dẫn user home). Nếu phát hiện mẫu tiêm trên loại dữ liệu ngoài (`dom`, `log`, `json`, `jsonl`, `yaml`, `text`), chèn dòng `[UNTRUSTED-CONTENT-WARNING: <codes>]` vào đầu phần tóm tắt stdout (không thay đổi file `.raw`).
     - Trong Rust `storage.rs::check_and_store_ccr`: áp dụng bộ regex che secret biên dịch 1 lần (`OnceLock<Vec<Regex>>`) lên chuỗi đầu vào trước khi ghi tệp `.txt` cache vào `.tdq-runtime/ccr/`.
  4. **Claim-vs-Proof ở `SubagentStop` (`M4`):**
     - Khi writer role kết thúc với `status in ("done", "completed")` nhưng `not handoff_valid` hoặc `parsed.get("test_result")` rỗng: ghi bản ghi chẩn đoán lên Blackboard (`tdq_team.blackboard_record` với trạng thái `needs_verify`), cập nhật telemetry `handoff_valid=False`, và phát ngữ cảnh nhắc Leader kiểm tra lại (không đổi trạng thái `allow`/`deny` hay thêm mã AGY mới).
- **Độ phức tạp tính toán:**
  - Thời gian: $O(P \cdot K + N)$ với $P \le 20$ số pack, $K$ số từ khóa và $N$ độ dài chuỗi đầu vào CCR (regex tuyến tính không backtracking bậc mũ).
  - Không gian: $O(N)$ theo kích thước bản tóm tắt/payload đang xử lý; `OnceLock` ở Rust chỉ giữ bộ regex biên dịch cố định vài KB.
- **Các ca góc hiểm (Edge Cases & Defensive Handling):**
  - Gói JSON lỗi cú pháp hoặc sai kiểu trường: ghi `WARN` qua `_log` và bỏ qua gói lỗi, giữ nguyên 8 gói mặc định.
  - Chuỗi rỗng, `None`, byte nhị phân chứa `\x00` hoặc UTF-8 lỗi ở `tdq_ccr`: giữ nguyên nhánh `binary` và byte `.raw` không bị đụng chạm.
  - Tệp `docs/tdq/mcp-policy.json` chứa `append_trusted_servers` sai kiểu (ví dụ số/chuỗi thay vì mảng): fail-closed trả `corrupt=True` giống hành vi hiện tại trên cả Python và Rust.
  - Từ khóa 4 gói mới không được đụng chạm 10 câu kiểm thử gốc (đặc biệt `cto` không chiếm `"architecture"`/`"đánh giá kiến trúc"` của `research-rca`; `devops` không chiếm `"release"`/`"packaging"`/`"runbook"` của `ops-checklist`).

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ trực quan (Analogy):** Hãy hình dung hệ thống như cổng kiểm soát sân bay hai làn song song (Python là bộ phận kiểm tra hành lý chi tiết, Rust là cổng từ đi nhanh): ta bổ sung thêm 4 làn phân loại khách mới (8 làn tổng), chuyển danh sách khách ưu tiên từ "xóa sổ viết lại" sang "ghi thêm tên mới" (`append_*`), gắn máy soi phát hiện giấy tờ giả trước khi che thông tin cá nhân trên biên lai tóm tắt, và yêu cầu nhân viên giao ca phải nộp đủ biên bản kiểm tra thay vì chỉ gật đầu báo xong.
- **Thuật ngữ dự án (Glossary):**
  - `Partial override`: Tệp JSON đặt ở `docs/tdq/domains/` chỉ ghi đè vài trường của gói mặc định mà không cần chép lại toàn bộ 11 trường.
  - `input_redaction_mismatch`: Nguyên tắc kiểm tra chống kẻ xấu giấu câu lệnh tấn công bên trong giá trị của một trường mang tên `api_key` hay `token` rồi để lớp che khóa vô tình che mất dấu vết tấn công.
  - `Claim-vs-Proof`: Không mặc định tin trạng thái "done" tự khai của subagent khi phiếu bàn giao thiếu bằng chứng kiểm thử hợp lệ.

## 4. Yêu cầu bắt buộc

- Log service bật mặc định ở mọi module runtime sửa đổi (`TDQ_LOG=1`, timestamp ISO-8601 có múi giờ trên stderr, tắt sạch khi `TDQ_LOG=0`).
- Không placeholder, không TODO stub; eval chỉ chạy khi người dùng yêu cầu và đồng ý (`eval: chưa kích hoạt (opt-in)`).
- Mỗi thành phần có unit test riêng chạy được bằng một lệnh; giữ mọi hàm mới/sửa trong `tdq_domains.py` và `mcp_policy.py` `<= 50` dòng.
- Bám 5 nguyên tắc SOLID, 3 tầng ngôn ngữ (`scripts/`/`hooks/` bình luận và chuỗi máy tiếng Anh, tài liệu người dùng tiếng Việt) và quy tắc ngôn ngữ trong `skills/tdq-build/references/rules/`.

## 5. Ràng buộc & rủi ro

Ràng buộc kiến trúc phải giữ (trích nguyên văn từ `docs/kien-truc.md`):
- "`hooks/` được gọi `scripts/`; `scripts/` **không** được import `hooks/`" — chạm ở `scripts/tdq_domains.py`, `scripts/mcp_policy.py`, `scripts/tdq_ccr.py`, `scripts/setup_status.py`, `hooks/scripts/subagent_stop.py`.
- "Chỉ `scripts/tdq_state.py` được ghi `docs/tdq/state.json`; mọi nơi khác chỉ đọc qua CLI." — không chạm `tdq_state.py` ghi state trực tiếp.
- "File code MỚI bắt buộc nằm trong `scripts/` hoặc `hooks/`" — không tạo script runtime mới ngoài 4 file JSON cấu hình ở `scripts/defaults/domains/`.
- "ngôn ngữ chia 3 tầng — luật trong `skills/`, `agents/`, chú thích/docstring của `hooks/` + `scripts/` và chuỗi máy in ra đều viết TIẾNG ANH cố định" — kiểm bằng `i18n_check.py`.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Từ khóa của 4 gói mới (`security`, `devops`, `designer`, `cto`) tranh điểm với 4 gói nền | Làm lệch kết quả định tuyến cũ và làm đỏ kiểm thử | Tách hẳn bộ từ khóa đặc trưng cho 4 gói mới, giữ `priority=0` cho 4 gói nền và viết test hồi quy đủ cả 8 gói + câu hòa điểm |
| Bộ che secret mới che nhầm dữ liệu bình thường hoặc phá cấu trúc JSON/URL | Làm hỏng định dạng đầu ra của `setup_status` / `tdq_codex` / `tdq_ccr` | Giữ nguyên toàn bộ test cũ của `setup_status` và `tdq_codex`; chỉ che giá trị khớp pattern rõ (`Bearer/Basic`, JWT 3 đoạn có header base64url JSON, khóa mang từ khóa nhạy cảm) |
| 3 binary Rust Linux/macOS tạm trễ so với `tdq-dispatch.exe` Windows vừa build local | Người dùng Linux/macOS chưa có logic mới trước khi chạy CI | Ghi chú minh bạch trong báo cáo và chạy CI `Build Rust Hook Binaries` ngay khi user quyết định push |

## 6. QC & Definition of Done

Mức QC đã chốt với người dùng (`4a`): **`full`** (DoD + trọn bộ unit test + hồi quy vùng chạm + ràng buộc kiến trúc + clean code + `cargo test --locked`; không chạy runtime test và không gọi `tdq-qc-tester`).

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Domain Pack (`8` gói mặc định, schema check, `priority`) | Đủ `8` gói ASCII trong `scripts/defaults/domains/`, toàn bộ hàm `<= 50` dòng, `100%` câu định tuyến gốc + 4 gói mới đúng và partial override hoạt động | Hiện có `4` gói mặc định (`code-build`, `research-rca`, `pm-ba-content`, `ops-checklist`), chưa validate kiểu trường và chưa có `priority` | Điều chỉnh lại bộ từ khóa tách bạch nếu phát hiện va chạm định tuyến trước khi đóng QC |
| Q2 | MCP Policy `append_*` & `6` preset Marketplace (Python + Rust) | `append_trusted_servers`/`read_prefixes`/`write_prefixes` giữ nguyên phần tử baseline trên cả Python và Rust; lệnh `preset` hỗ trợ đủ `6` plugin chỉ đọc và khóa sidecar hoạt động | Hiện cả Python và Rust ghi đè nguyên mảng khi override; chưa có lệnh `preset` | Nếu phát hiện khác biệt thứ tự phần tử giữa Python/Rust, chuẩn hóa về loại trùng giữ thứ tự gốc |
| Q3 | Secret Redaction & Prompt Injection Guard (Python + Rust) | `tdq_ccr.retrieve_record` khôi phục `100%` byte `.raw` khớp SHA-256; stdout `summarize_file` che JSON/JWT/Bearer/homeDir và gắn cảnh báo khi có mẫu tiêm kể cả ẩn trong trường secret; Rust `check_and_store_ccr` che secret trước khi ghi `.txt` | Hiện `tdq_ccr.summarize_file` và Rust `check_and_store_ccr` có `0` regex che JSON/JWT và `0` mẫu quét Prompt Injection (`setup_status.mask_secrets` mới có `4` regex cơ bản) | Tinh chỉnh mẫu regex tránh backtracking hoặc false-positive rồi chạy lại toàn bộ ca góc hiểm |
| Q4 | Claim-vs-Proof ở `SubagentStop` | Writer dừng với `handoff_valid=False` hoặc thiếu `test_result` tự ghi 1 mục cảnh báo Blackboard và trả ngữ cảnh nhắc Leader; không gãy telemetry cũ | Hiện `subagent_stop.py` chỉ in log `_info` khi `handoff_valid=False` mà vẫn ghi nhận `done` im lặng | Rút gọn thông điệp ngữ cảnh dưới ngưỡng ký tự nếu vượt giới hạn hook |
| Q5 | Rust Build Windows, Parity `23` mã AGY & Đóng gói AGY | `cargo test --locked` đạt `0` lỗi; `tools/build_agy_plugin.py` biên dịch và đóng gói sạch `tdq-dispatch.exe`; kiểm thử parity Python–Rust xanh với đúng `23` mã `all_agy_codes` và `0` module Python mới ngoài whitelist | Hiện bản `v0.108.0` có `23` mã AGY, `4` pack nhúng trong Rust và `cargo 1.99.0` sẵn sàng trên Windows | Kiểm tra lại đồng bộ `EMBEDDED_DOMAIN_PACKS` và đường dẫn whitelist nếu `build_agy_plugin` hoặc kiểm thử đóng gói báo lệch |
| Q6 | Trọn bộ kiểm thử kho, Meta-Gate & Clean Code (`muc_qc=full`) | `tdq_meta_gate.py` đạt `PASS`, `tdq_test.py tron-bo` xanh `0` lỗi (từ nền `5049` test + test mới), `i18n_check.py` `0` lỗi, log `TDQ_LOG=1/0` đạt chuẩn | Nền `v0.108.0` đạt `5049` test (`5012` chạy, `37` bỏ qua, `0` lỗi) | Xử lý theo vòng fix QC (tối đa 3 vòng) nếu có ca hồi quy phát sinh |

DoD: Tất cả `Q1`–`Q6` đạt `PASS` kèm đầu ra lệnh thực tế trong biên bản QC `docs/tdq/qc/2026-11-28-0256-tich-hop-paperclip-gio-12.md`, báo cáo 2 tầng + Archify HTML xác minh `current`, và không để sót placeholder hay lỗi lint.

## 7. Câu hỏi còn mở

Không có — toàn bộ 5 câu Vòng 1 đã được người dùng chốt rõ bằng `1b 2a 3a 4a 5a`.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-28-0256-tich-hop-paperclip-gio-12-preview.manifest.json -->
<!-- manifest_digest: f8b048dea409aa6e69be87f76b805c4a2be62b13bb100b06b80072c92d10b340 -->
<!-- tdq-archify-binding:end -->