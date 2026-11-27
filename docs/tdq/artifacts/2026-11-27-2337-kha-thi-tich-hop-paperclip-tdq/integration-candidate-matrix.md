# MA TRẬN ỨNG VIÊN TÍCH HỢP — Paperclip & Lộ trình Domain Pack vào TDQ Workflow

Ngày: 2026-11-28 · Mã yêu cầu: `2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq`
Hợp nhất chứng cứ: `evidence.jsonl` (`19` bản ghi từ `s1`–`s3`) · Tiêu chí `2a`: giữ `schema_version=6`, `23` mã AGY, thuần Python stdlib + Rust `tdq-dispatch`, `0` DB ngoài, `0` vỡ `5049` test.

> **Tóm tắt dễ hiểu:** Năm hạng mục nhỏ chạy bằng thư viện chuẩn Python có thể gom sạch vào một lần nâng cấp kế tiếp vì không đụng Rust hay cơ sở dữ liệu ngoài. Ba phần cần biên dịch lại Rust đa nền tảng hoặc cài công cụ ngoài nên tách sang đợt riêng. Bốn cơ chế phụ thuộc OpenRouter, PostgreSQL hay Cloud TestOps được loại bỏ dứt khoát.

---

## 1. Bảng chấm điểm toàn bộ ứng viên (`12` hạng mục)

| Mã | Hạng mục & Nguồn gốc | Giá trị | Độ khó | Rủi ro | File dự kiến chạm ở TDQ | Rust / `5049` test | Phân nhóm | Bằng chứng |
|---|---|---|---|---|---|---|---|---|
| **A1** | Schema validation + `priority` tie-break (`Pha A` Domain Pack) | Cao | Thấp | Thấp | `scripts/tdq_domains.py`, `tests/test_tdq_domains.py` | Không chạm Rust · `0` vỡ test (bảo toàn `priority=0`) | **Tích hợp ngay** | `[bb46e7c1bd3b]`, `[6b81253a4389]` |
| **A2** | Nạp động pack `security`/`devops` qua `docs/tdq/domains/` (`Pha B`) | Cao | Thấp | Thấp | `scripts/tdq_domains.py` (CLI preset), `docs/tdq/domains/*.json`, `tests/test_tdq_domains.py` | Không chạm Rust (`merge_domain_pack_dir` có sẵn) | **Tích hợp ngay** | `[4bee43ce6d93]`, `[47bc0ec07882]` |
| **A3** | Helper gộp `docs/tdq/mcp-policy.json` giữ nguyên baseline (`Pha C`) | Cao | Thấp | Thấp | `scripts/mcp_policy.py`, `tests/test_mcp_policy.py` | Không chạm Rust (`merge_policy_override` giữ nguyên) | **Tích hợp ngay** | `[afd9e715d27e]`, `[ea28d7b15322]` |
| **B1** | Prompt Injection regex + `input_redaction_mismatch` + mở rộng che secret ở log/`tdq_ccr` | Rất cao | Trung bình | Thấp | `scripts/tdq_ccr.py`, `scripts/setup_status.py`, `tests/test_tdq_ccr.py`, `tests/test_setup_status.py` | Không chạm Rust · giữ `.raw` lossless & `23` mã AGY | **Tích hợp ngay** | `[a4871631cb21]`, `[8d449080eab3]`, `[ac0474607bb4]`, `[f23d7ef92c1d]` |
| **B2** | Chốt **Claim-vs-Proof** khi `SubagentStop` (handoff lỗi tự ghi Blackboard + nhắc Leader) | Trung bình | Thấp | Thấp | `hooks/scripts/subagent_stop.py`, `tests/test_agent_upgrade_mvp.py` | Không chạm Rust · giữ `23` mã AGY | **Tích hợp ngay** | `[62cb8bf11fc0]`, `[e6e1440416f3]` |
| **C1** | Đồng bộ che secret ở `storage.rs::check_and_store_ccr` + khóa `append_*` trên `pre_tool_use.rs` | Trung bình | Cao | Trung bình | `hooks/rust/tdq-dispatch/src/storage.rs`, `src/events/{pre,post}_tool_use.rs`, `tests/test_rust_dispatch_parity.py` | Cần rebuild Rust `4` target qua CI `build-rust-hooks.yml` | **Tách đợt / Opt-in** | `[8dc7584eae30]`, `[47bc0ec07882]` |
| **C2** | Nhúng cứng thêm pack mới vào `scripts/defaults/domains/` | Thấp | Cao | Trung bình | `scripts/defaults/domains/*.json`, `pre_tool_use.rs`, `test_tdq_domains.py`, `test_build_portable.py` | Phá khóa `DOMAIN_IDS`, `APPROVED_RELEASE_DOCS` và cần rebuild Rust `4` target | **Tách đợt / Opt-in** | `[47bc0ec07882]` |
| **C3** | Nối plugin Marketplace ngoài (`sonarqube`, `orca-security`, `arize-skills`, `figma`, `semrush`, `stripe`) | Cao theo ngành | Thấp | Thấp | Chỉ cấu hình dự án `docs/tdq/mcp-policy.json` (từng lệnh `approve`) | `0` sửa code · tùy chọn user cài plugin | **Tách đợt / Opt-in** | `[afa5f9e5dbc8]` |
| **D1** | Tầng phân loại OpenRouter (`prompt-injection-prevention.ts`) | Thấp ở CLI | Cao | Cao | Cần DB, bảng `costEvents`, khóa OpenRouter trả phí và HTTP `10s` | Vi phạm trực tiếp ràng buộc `2a` (`0` DB, `0` API ngoài) | **Loại** | `[d7bb159f2635]` |
| **D2** | PostgreSQL `issueWatchdogs` daemon & subtree scanner (`TASK-WATCHDOG`) | Thấp | Rất cao | Cao | Cần DB Postgres, worker nền; trùng cơ chế `stop_streak` trên `plan_sha` của `stop_gate.py` | Vi phạm `2a` (`0` DB) · trùng chức năng sẵn có | **Loại** | `[1c726334b4d4]`, `[7d0ce0872c46]` |
| **D3** | `evals.md` Daytona/Chromium 244-YAML TestOps & `agent-instruction-revisions` | Thấp | Cao | Trung bình | Trùng `tdq_eval_contract.py` + `tdq_skill_eval.py`; bản thân Paperclip đã deprecate bảng revision | Lệ thuộc Daytona/Cloud; `agent-instruction-revisions` lỗi thời | **Loại** | `[938c1c11b2bc]`, `[abcb48eb6493]` |
| **D4** | Coordinator Chat Web UI & AES-GCM `signToolArguments` gateway | Không hợp CLI | Rất cao | Trung bình | Trùng `tdq_ccr.py` (compact) và vô nghĩa với CLI đơn người dùng cục bộ | Ngoài mô hình CLI + Git của TDQ | **Loại** | `[afa5f9e5dbc8]`, `[a4871631cb21]` |

---

## 2. Phương án cấu trúc request `feature` kế tiếp (nếu user chọn mở)

Nếu mở `1` request `feature` (ví dụ `nang-cap-domain-redaction-prompt-guard`), phần lớn công việc tách thành `4` task song song không đụng file nóng ngay Đợt 1:

1. **Wave 1 (`4` task tách rời hoàn toàn vùng `Chạm:`):**
   - **`T1.1` (`A1` + `A2`):** Bổ sung schema check tương thích partial override + `priority` (mặc định `0`) + lệnh CLI sinh pack dự án `docs/tdq/domains/{security,devops}.json` trong `scripts/tdq_domains.py`; bổ sung unit test tại `tests/test_tdq_domains.py` (giữ mỗi hàm `<= 50` dòng, không import `hooks`).
   - **`T1.2` (`A3`):** Bổ sung CLI/hàm `trust-server` / `apply-preset` trong `scripts/mcp_policy.py` hợp nhất `_load_baseline()` với `docs/tdq/mcp-policy.json` dưới khóa `acquire_sidecar_lock` để thêm MCP ngoài không làm mất server mặc định; bổ sung test tại `tests/test_mcp_policy.py`.
   - **`T1.3` (`B2`):** Cập nhật `hooks/scripts/subagent_stop.py` kiểm tra điều kiện `handoff_valid == False` hoặc thiếu `test_result` khi `status == "done"` → ghi Blackboard và phát ngữ cảnh nhắc Leader thay vì chỉ `_info(...)`; kiểm qua `tests/test_agent_upgrade_mvp.py`.
   - **`T1.4` (`B1`):** Mở rộng `mask_secrets` (JSON secret escaped, JWT, compound Authorization, homeDir/username) trong `scripts/setup_status.py` và bổ sung bước quét `4` regex Prompt Injection + logic `input_redaction_mismatch` (quét bản gốc trước, che bản tóm tắt sau, **giữ nguyên `.raw` SHA-256 lossless**) trên `tdq_ccr.summarize_file`; kiểm qua `tests/test_tdq_ccr.py` và `tests/test_setup_status.py`.
2. **Wave 2 (Kiểm tra đóng gói & toàn bộ bộ test):**
   - Đồng bộ bản plugin AGY bằng `tools/build_agy_plugin.py` (chỉ sync script/hook Python, **0 biên dịch Rust**).
   - Chạy `tdq_test.py tron-bo` + `tests/test_rust_dispatch_parity.py` để xác nhận giữ nguyên `23` mã AGY, `schema_version=6` và `5049+` test xanh.

---

## 3. Rủi ro còn mở & lưu ý triển khai

- **False-positive Prompt Guard trên mã nguồn / test (`B1`):** Tuyệt đối không chặn cứng file đọc nội bộ repo (`doc/prompt-injection-prevention.md:22-24`); chỉ gắn nhãn `[UNTRUSTED-CONTENT-WARNING]` lên tóm tắt dữ liệu ngoài (`dom`, `log` bên thứ 3, MCP dump) và vẫn giữ đầy đủ file `.raw` trong `.tdq-runtime/ccr/` để phục hồi nếu cần.
- **Tương thích ngược `APPROVED_RUNTIME_MODULES` (`[ea28d7b15322]`):** Không tạo thêm file `.py` mới trong `scripts/` để tránh phải cập nhật danh sách module cho phép của `tests/test_build_portable.py`. Nếu sau này cần đưa bất kỳ phần nào sang Rust (`C1`–`C2`), phải gom thành request riêng có bước chạy CI `build-rust-hooks.yml`.
