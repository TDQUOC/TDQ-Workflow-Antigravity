# BÁO CÁO — Khả thi Mở Request Tích hợp Các Cơ chế Tương thích từ Paperclip vào TDQ Workflow

Ngày: 2026-11-28 · Mã yêu cầu: 2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq (6 task tick đủ, `work_kind=investigate`)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

> **Tóm tắt dễ hiểu:** Chúng ta hoàn toàn có thể mở một yêu cầu nâng cấp tiếp theo để đưa phần nhẹ và hữu ích nhất từ Paperclip cùng gói lĩnh vực mới vào TDQ Workflow. Toàn bộ năm hạng mục lõi chạy trực tiếp trên các kịch bản Python sẵn có. Nhờ vậy hệ thống giữ nguyên lõi Rust đa nền tảng, không cần cơ sở dữ liệu ngoài và không làm hỏng bộ kiểm thử hiện hành. Các cơ chế phụ thuộc OpenRouter, cơ sở dữ liệu Postgres hay môi trường đám mây bị loại bỏ dứt khoát.

**Trước request (trạng thái/flow):** Đã có `P0`–`P2` tích hợp trong TDQ `v0.108.0` và lộ trình mở rộng Domain Pack Pha A–C từ yêu cầu trước, nhưng chưa thẩm định chi tiết điểm va chạm với bộ kiểm định đóng gói `APPROVED_RUNTIME_MODULES`/Rust đa OS và chưa đánh giá nhóm cơ chế an toàn mới của Paperclip (`Prompt Injection Guard`, `Secret Redaction`, `Task Watchdog`, `Evals`) cùng cập nhật GitHub sau mốc `2026-11-17`.
**Sau request (trạng thái/flow):** Hoàn tất rà soát mã nguồn hai kho (`TDQ-Workflow-Antigravity` + `C:/Users/admin/Documents/paperclip`), tra cứu web GitHub/Antigravity/Marketplace tới `2026-11-28`, hợp nhất `19` bằng chứng vào `evidence.jsonl` và phân loại toàn bộ `12` ứng viên theo đúng ràng buộc `2a`:
- **Trả lời thẳng câu hỏi "Có mở 1 request tích hợp những cái có thể vào TDQ Workflow được không?":** **CÓ — nên mở đúng `1` request `feature` thuần Python stdlib cho `5` hạng mục lõi (`A1`–`A3`, `B1`–`B2`)**, giữ nguyên `schema_version=6`, `23` mã AGY, `0` DB ngoài, `0` rebuild Rust `4` target OS và `0` phá vỡ `5049` test:
  1. **`A1`–`A2` (Domain Pack `Pha A–B` trong `scripts/tdq_domains.py`):** Thêm validate tương thích partial override (`[bb46e7c1bd3b]`), thêm `priority` giữ mặc định `0` cho `4` pack nền để không vỡ fallback `"investigate bug"` (`[6b81253a4389]`), và nạp động pack `security`/`devops` vào `docs/tdq/domains/` mà Rust `pre_tool_use.rs:689-692` đã hỗ trợ sẵn (`[4bee43ce6d93]`, `[47bc0ec07882]`).
  2. **`A3` (External `mcp_policy.py` `Pha C`):** Thêm lệnh CLI/hàm hợp nhất baseline `_load_baseline()` với `docs/tdq/mcp-policy.json` dưới `acquire_sidecar_lock` để khi mở server ngoài không vô tình xóa mất danh sách mặc định (`[afd9e715d27e]`, `[ea28d7b15322]`).
  3. **`B1` (Secret Redaction + Prompt Injection Advisory trên `tdq_ccr.py` & `setup_status.py`):** Mở rộng che JSON secret escaped, JWT, compound `Authorization` và username/homeDir (`[f23d7ef92c1d]`) trên stdout tóm tắt; cài `4` regex Prompt Injection + bất biến `input_redaction_mismatch` quét nguyên văn trước khi che (`[a4871631cb21]`, `[8d449080eab3]`) dưới dạng cảnh báo cho dữ liệu ngoài (`dom`/`log`/MCP), **giữ nguyên `.raw` SHA-256 lossless** (`[ac0474607bb4]`) và giữ nguyên `23` mã AGY (`[8dc7584eae30]`).
  4. **`B2` (Claim-vs-Proof nhẹ tại `hooks/scripts/subagent_stop.py`):** Khi writer khai `done` mà `handoff_valid == False` hoặc thiếu `test_result`, tự động ghi cảnh báo Blackboard và phát ngữ cảnh cho Leader thay vì chỉ log `_info` âm thầm (`[62cb8bf11fc0]`, `[e6e1440416f3]`).
- **Tách đợt sau / Opt-in (`C1`–`C3`):** Đồng bộ Rust `storage.rs` + `pre_tool_use.rs` (`4` target CI `build-rust-hooks.yml`), nhúng cứng vào `scripts/defaults/domains/`, và tự cài plugin Marketplace (`sonarqube`, `orca-security`, `harness-antigravity`, `arize-skills`, `[afa5f9e5dbc8]`).
- **Loại bỏ dứt điểm (`D1`–`D4`):** Tầng OpenRouter LLM Classifier (`[d7bb159f2635]`), PostgreSQL `issueWatchdogs` daemon trùng `stop_gate.py`/`stop_streak.rs` (`[1c726334b4d4]`, `[7d0ce0872c46]`), Daytona/Chromium TestOps & `agent-instruction-revisions` đã `superseded` (`[938c1c11b2bc]`, `[abcb48eb6493]`), cùng Web Chat UI & AES-GCM tool signing gateway.
**Đã test gì:** Đối chiếu mã nguồn thật trên `TDQ-Workflow-Antigravity` và `C:/Users/admin/Documents/paperclip`; kiểm tra web GitHub/Antigravity (`search_web`) + Marketplace (`search_marketplace`) ngày `2026-11-28`; kiểm tra tự động `QC-I1`/`QC-I2` trên `19` bằng chứng trong `evidence.jsonl`; chạy `doc_lint.py`, `tdq_meta_gate.py`, kiểm `git diff` hai kho và xác minh Archify HTML.
**Kết quả test:** `19/19` bằng chứng khớp `100%` biên dòng thật và token trích dẫn trên đĩa (`missing=0`, `0` placeholder); `doc_lint.py` đạt `0` vi phạm; `tdq_meta_gate.py` đạt `PASS (2/2 checks)`; `git diff` mã nguồn rỗng ở cả `TDQ-Workflow-Antigravity` lẫn `paperclip`; Archify HTML báo cáo đạt `current`.
**Đầu ra:** `docs/tdq/artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/{s1,s2,s3,s4}.md`, `evidence.jsonl`, `evidence-log.md`, `integration-candidate-matrix.md`, `bao-cao.archify.md`, `docs/tdq/research/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md`, `docs/tdq/qc/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md` · **Archify HTML:** `docs/tdq/reports/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.html`
**Giới hạn:** Request thuộc `work_kind=investigate` mức `muc_qc=full` (không chạy `tdq-qc-tester` độc lập theo lựa chọn `4a`), không sửa mã nguồn và không cài plugin lên máy cá nhân; kết luận về cấu trúc Wave 1 kế tiếp đạt `Verified` theo kiểm tra tĩnh, riêng thực thi bộ test mới sẽ kiểm chứng khi mở request `feature`.
**Lệch spec chờ duyệt:** không có
**Git:** chưa commit (nhánh `docs/kha-thi-tich-hop-paperclip-tdq`, `0` thay đổi mã nguồn ở cả hai repository)

---

## Tầng 2 — Tổng hợp Kiểm chứng & Cấu trúc Request Build Đề xuất

### 1. Kết luận 4 giả thuyết (`H1`–`H4`)

| Giả thuyết | Kết luận | Tin cậy | Tóm tắt bằng chứng cốt lõi |
|---|---|---|---|
| **H1 (Domain Pack & `mcp_policy` `Pha A–C`)** | **Xác nhận** | `Verified` | Nạp động qua `docs/tdq/domains/` chạy sẵn ở cả Python lẫn Rust (`[4bee43ce6d93]`), tránh `3` khóa cứng của `scripts/defaults/domains/` (`[47bc0ec07882]`). Schema check phải mở cửa cho partial override (`[bb46e7c1bd3b]`), `priority=0` giữ nguyên fallback `"investigate bug"` (`[6b81253a4389]`), và `mcp_policy.py` cần helper hợp nhất baseline trước khi ghi mảng (`[afd9e715d27e]`). |
| **H2 (Prompt Injection & Secret Redaction)** | **Xác nhận một phần** | `Verified` | Lõi `4` regex (`[a4871631cb21]`) và rào `input_redaction_mismatch` (`[8d449080eab3]`) + mở rộng che khóa/username (`[f23d7ef92c1d]`) mang về sạch bằng Python trên `tdq_ccr.summarize_file` và `setup_status.mask_secrets`, **giữ nguyên `.raw` lossless** (`[ac0474607bb4]`) và `23` mã AGY (`[8dc7584eae30]`). Bỏ OpenRouter/DB (`[d7bb159f2635]`). |
| **H3 (Watchdog, Evals & Web/Marketplace)** | **Xác nhận phân rạch** | `Verified` | `stop_gate.py`/`stop_streak.rs` đã có `plan_sha` chống kẹt vòng lặp (`[7d0ce0872c46]`), bỏ daemon Postgres `issueWatchdogs` (`[1c726334b4d4]`), bỏ Daytona TestOps & revision lỗi thời (`[938c1c11b2bc]`, `[abcb48eb6493]`), chỉ giữ chốt Claim-vs-Proof nhẹ ở `subagent_stop.py` (`[62cb8bf11fc0]`, `[e6e1440416f3]`). Web xác nhận bản clone `2026-11-17` khớp `v2026.1117.0` (`[afa5f9e5dbc8]`). |
| **H4 (Cấu trúc 1 request `feature` kế tiếp)** | **Xác nhận** | `Verified` | Cả `5` hạng mục `A1`–`A3`, `B1`–`B2` chỉ sửa các script sẵn có trong `APPROVED_RUNTIME_MODULES` (`[ea28d7b15322]`), tách sạch thành `4` task Wave 1 không đụng file nóng và `0` biên dịch lại Rust `4` OS (`integration-candidate-matrix.md`). |

### 2. Ma trận quyết định nhanh & lộ trình đề xuất cho request `feature`

- **Wave 1 (`4` task song song, `0` file nóng):**
  - `T1.1` (`scripts/tdq_domains.py` + `tests/test_tdq_domains.py`): Schema check + `priority` + preset `security`/`devops` ra `docs/tdq/domains/`.
  - `T1.2` (`scripts/mcp_policy.py` + `tests/test_mcp_policy.py`): Helper hợp nhất baseline với `docs/tdq/mcp-policy.json` dưới sidecar lock.
  - `T1.3` (`hooks/scripts/subagent_stop.py` + `tests/test_agent_upgrade_mvp.py`): Claim-vs-Proof tự ghi Blackboard và nhắc Leader khi `handoff_valid=False`.
  - `T1.4` (`scripts/setup_status.py`, `scripts/tdq_ccr.py` + `tests/test_tdq_ccr.py`, `tests/test_setup_status.py`): Che secret mở rộng + `4` regex Prompt Injection & `input_redaction_mismatch` trên tóm tắt dữ liệu ngoài, giữ `.raw` nguyên vẹn.
- **Wave 2:** Chạy `tools/build_agy_plugin.py` đồng bộ gói Python và chạy `tdq_test.py tron-bo` (`5049+` test).
- Chi tiết đầy đủ từng hạng mục, file chạm và bảng chấm điểm `12` ứng viên xem tại [integration-candidate-matrix.md](../artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/integration-candidate-matrix.md) và [hồ sơ web research](../research/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md).

## Thời gian

```text
Request `2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq` · lane full · opened at 2026-11-27T23:56:03+07:00

| Phase | Wall clock | Times entered |
|---|---|---|
| idle | 0s | 1 |
| analyze | 1h 03min | 1 |
| spec | 1 min | 1 |
| plan | 2 min | 1 |
| mode | 6 min | 1 |
| implement | 14 min | 1 |
| qc | 24s | 1 |
| Total | 1h 26min |  |

Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
Host metrics unavailable (5 hidden: api_request_seconds, tool_call_seconds, background_job_seconds, observed_union_seconds, unattributed_seconds): no_usable_source, no_usable_observations, wall_minus_observed_union;no_usable_observations

## Agent Role Telemetry

| Role | Runs | First pass | Rate | Retries | Avg elapsed | Models |
|---|---|---|---|---|---|---|
| self | 7 | 7 | 100% | 0 | — | — |
| tdq-qc-tester | 6 | 6 | 100% | 0 | — | — |
| tdq-implementer | 2 | 2 | 100% | 0 | — | — |
```

## Thân PR (soạn sẵn)

**Tóm tắt:** Báo cáo nghiên cứu khả thi và phương án cấu trúc request `feature` tích hợp `5` cơ chế tương thích thuần Python stdlib từ Paperclip cùng lộ trình Domain Pack `Pha A–C` vào TDQ Workflow `v0.108.0` (`work_kind=investigate`, `0` sửa mã nguồn).
**Trước/Sau:** `docs/tdq/reports/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.html`
**Đã kiểm:**
- Hợp nhất `19` bằng chứng `path:line`/URL trong `evidence.jsonl` qua `tdq_team.py evidence merge` và đối chiếu `L2` `19/19` khớp nguyên văn đĩa
- `py -3 -X utf8 scripts/doc_lint.py` trên báo cáo chính, ma trận ứng viên, hồ sơ research và biên bản QC (`0 violation(s)`)
- `py -3 -X utf8 scripts/tdq_meta_gate.py` (`PASS`) và `py -3 -X utf8 scripts/tdq_archify.py verify` xác minh Archify HTML đạt `current`
**Rủi ro hồi quy:** Không có — chỉ thêm tài liệu nghiên cứu và báo cáo dưới `docs/tdq/`, `git diff` mã nguồn rỗng trên cả hai repository.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.manifest.json -->
<!-- manifest_digest: c792700e87fc8371a6a14519f92412c3f3e6bef37f0606953901f585d187fae5 -->
<!-- tdq-archify-binding:end -->