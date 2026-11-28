# BRIEF — Tích hợp các cơ chế tương thích từ Paperclip và mở rộng Domain Pack (Giỏ 1 + Giỏ 2)

Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

## Nguyên văn

> commit và mở requst handle cả giỏ 1 + giỏ 2 giúp tôi

*(Ngữ cảnh liền trước: user vừa duyệt báo cáo khả thi `2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq` và xác nhận muốn mở một request triển khai thật gộp cả Giỏ 1 và Giỏ 2.)*

**Đọc bước đầu:**
- **Mục tiêu:** Triển khai đồng bộ vào `TDQ-Workflow-Antigravity` (`v0.108.0`, nhánh `feature/tich-hop-paperclip-gio-12` tách từ `dev`) toàn bộ 5 hạng mục thuần Python stdlib của **Giỏ 1** (`A1`–`A3`, `B1`–`B2`) cùng toàn bộ **Giỏ 2** (`C1` đồng bộ Rust `append_*` + che secret ở `storage.rs::check_and_store_ccr`, `C2` nhúng 4 default Domain Pack mới `security`, `devops`, `designer`, `cto` lên tổng 8 gói mặc định, `C3` lệnh `mcp_policy.py preset` cho 6 plugin Marketplace đã kiểm chứng), vẫn giữ nguyên `schema_version=6`, `23` mã AGY, `0` DB ngoài và `0` vỡ bộ `5049` test.
- **Lý do bỏ qua vòng phạm vi tổng quát (Tier 1 Scope Round):** Phạm vi Giỏ 1 + Giỏ 2, 12 ứng viên và ràng buộc `2a` đã chốt từ báo cáo `2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md` ngay trước khi mở request.
- **Lý do bỏ qua bước tra cứu web lặp lại (Step 3):** Hồ sơ `docs/tdq/research/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md` vừa kiểm chứng Paperclip `v2026.1117.0` và Agent Marketplace ngày `2026-11-28`; đợt này thuần triển khai nội bộ, không còn ẩn số ngoài.

---

## Hiểu & kiến thức

### Năng lực dùng được

Phân vân → DÙNG. Kiểm kê ngày 2026-11-28: 42 skill trên đĩa (`skill_inventory.py --loc` giữ 23, ẩn 19), cộng skill built-in trong context. Không xoá bảng này kể cả khi không có dòng DÙNG nào.

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-intake`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-conventions`, `tdq-setup`, `tdq-status`, `tdq-check-status`, `tdq-checkportable`, `tdq-lean` | `plugin:tdq-workflow` / `plugin:tdq-workflow-agy` | NỀN | Quy trình lõi đang vận hành request này |
| Đã xét 19 skill khác trên đĩa và toàn bộ skill built-in/plugin khác | user/plugin/built-in | KHÔNG | khác lĩnh vực |

### Tam Giác Khảo Sát 3 Chiều & Bản đồ vùng chạm

- **Kiến trúc & Toolchain đã kiểm chứng (`docs/kien-truc.md`, `Cargo.toml`):**
  - Luật tầng: `hooks/` được gọi `scripts/`, cấm chiều ngược lại; mọi hàm trong `tdq_domains.py` & `mcp_policy.py` bị khóa `<= 50` dòng (`test_tdq_domains.py:83-90`, `test_mcp_policy.py:61-68`).
  - Toolchain trên máy Windows hiện tại: `cargo 1.99.0`, `rustc 1.99.0`; `hooks/rust/tdq-dispatch/Cargo.toml:9-12` đã có sẵn `serde`, `serde_json`, `regex = "1.10"`, `sha2 = "0.10"` (không cần thêm crate ngoài, giữ `--locked`).
  - Đóng gói đa OS (`tools/build_agy_plugin.py:103-145`, `.github/workflows/build-rust-hooks.yml:14-62`): máy Windows tự compile `tdq-dispatch.exe`; 3 binary Linux/macOS chờ CI `Build Rust Hook Binaries` sau khi push.
  - Phòng chống vỡ định tuyến 4 pack nền (`test_tdq_domains.py:178-228`): giữ `priority=0` mặc định cho 4 pack gốc để `"investigate bug"` giữ `ambiguous_tie_fallback -> code-build`; từ khóa 4 pack mới (`security`, `devops`, `designer`, `cto`) phải tách bạch hoàn toàn với 10 câu kiểm thử gốc (đặc biệt `cto` không giành `"đánh giá kiến trúc"`/`"architecture"` của `research-rca`, `devops` không giành `"release"`/`"packaging"`/`"runbook"` của `ops-checklist`).

| Vùng file chạm | Phát hiện qua lớp nào (Grep/LSP/Graphify) | Tác động & quan hệ |
|---|---|---|
| `scripts/tdq_domains.py` & `scripts/defaults/domains/*.json` | Grep + Graphify | Được gọi bởi `tdq_state.py:3220,3248`, `skill_router.py:38,236`, `tdq_paperclip_bridge.py:38,301`, `edit_gate.py:158`; khóa hàm `<= 50` dòng và partial override. |
| `scripts/mcp_policy.py` & `scripts/defaults/mcp-policy.default.json` | Grep + Graphify | Được gọi bởi `lsp_gate.py:158,172`; P0 unlock ở `bash_gate.py:959,980` và `pre_tool_use.rs:402` chỉ giữ `approve\|reset`. |
| `scripts/tdq_ccr.py` & `scripts/setup_status.py` | Grep + Graphify | `setup_status.mask_secrets` dùng chung với `tdq_codex.py:35`; `tdq_ccr.py` phải giữ `.raw` SHA-256 lossless. |
| `hooks/scripts/subagent_stop.py` | Grep + Graphify | Gọi từ `stop_gate.py:268-269`, `hooks/hooks.json:107,127,148`, `tdq_simulate_verify.py:658`. |
| `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` | Grep + Rust LSP (`find_references`: `EMBEDDED_DOMAIN_PACKS` 2 refs, `merge_policy_override` 2 refs) | Nhúng tĩnh `EMBEDDED_DOMAIN_PACKS` (`L299-304`) và gộp override MCP (`L766-800`); giữ nguyên 23 mã `all_agy_codes`. |
| `hooks/rust/tdq-dispatch/src/storage.rs` & `events/post_tool_use.rs` | Grep + Rust LSP (`find_references`: `check_and_store_ccr` 5 refs) | `handle_post_tool_use` gọi `check_and_store_ccr` (`post_tool_use.rs:102`, `storage.rs:709-734`), dùng sẵn `regex = "1.10"`. |
| `plugins/tdq-workflow-agy/` & đóng gói | Grep | Đồng bộ gói AGY qua `tools/build_agy_plugin.py` + cập nhật whitelist 4 tệp JSON default mới (`0` thêm module Python runtime). |

### Quyết định đã chốt (`1b 2a 3a 4a 5a`)

- **Phạm vi Domain Pack (`1b`):** Nhúng cứng thêm 4 gói mặc định (`security`, `devops`, `designer`, `cto`) vào `scripts/defaults/domains/` (tổng 8 gói mặc định), đồng bộ `EMBEDDED_DOMAIN_PACKS` trong Rust, cập nhật kiểm định đóng gói/unit test, thêm validate schema tương thích partial override + `priority` (mặc định `0`) và lệnh CLI sinh/kiểm tra pack dự án trong `tdq_domains.py`.
- **Đồng bộ Rust `tdq-dispatch` (`2a`):**
  - Thêm cơ chế cộng dồn mảng (`append_trusted_servers`, `append_read_prefixes`, `append_write_prefixes`) trên cả Python `mcp_policy.py` và Rust `pre_tool_use.rs` (giữ nguyên tương thích ngược khóa ghi đè cũ).
  - Thêm bước che secret (Authorization Bearer/Basic, JSON secret keys, JWT, cờ CLI/env nhạy cảm) trước khi ghi `.txt` trong `storage.rs::check_and_store_ccr` dùng crate `regex` sẵn có.
  - Phía Python `tdq_ccr.py` giữ `100%` byte `.raw` lossless SHA-256 trong `ingest_bytes`/`retrieve_record`; chỉ áp dụng mở rộng che secret (`setup_status.mask_secrets` + JSON/JWT/homeDir) và quét 4 regex Prompt Injection + kiểm bất biến `input_redaction_mismatch` (quét nguyên văn trước, che bản tóm tắt sau) dưới dạng cảnh báo `[UNTRUSTED-CONTENT-WARNING]` lên stdout `summarize_file` cho dữ liệu ngoài. Giữ nguyên `23` mã AGY.
- **Claim-vs-Proof (`B2`):** Nâng cấp `hooks/scripts/subagent_stop.py` khi subagent writer khai `done` mà `handoff_valid == False` hoặc thiếu bằng chứng `test_result`: tự động ghi Blackboard (`tdq_team.blackboard_record`) và phát ngữ cảnh nhắc Leader kiểm tra lại.
- **Preset Marketplace & Binary Rust (`3a`):** Thêm lệnh `mcp_policy.py preset` hỗ trợ `list` và áp dụng 6 preset (`sonarqube`, `orca-security`, `harness`, `arize`, `figma`, `stripe` — mặc định chỉ mở quyền đọc qua `append_trusted_servers`, giữ nguyên `write_prefixes` qua `approve`); biên dịch và kiểm chứng `tdq-dispatch.exe` Windows local, 3 binary Linux/macOS để CI `build-rust-hooks.yml` build sau khi push.
- **Mức QC (`4a`):** `muc_qc=full` (DoD + trọn unit test `tdq_test.py tron-bo` + hồi quy vùng chạm + ràng buộc kiến trúc + clean code + `cargo test --locked`; không chạy runtime test và không chạy agent QC độc lập).

### Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Đã hoàn tất kiểm chứng Paperclip `v2026.1117.0` & Marketplace tại `docs/tdq/research/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md` ngày `2026-11-28` |
| Interview | CÓ | Đã hoàn tất Vòng 1 (`1b 2a 3a 4a 5a`), chốt sạch phạm vi Giỏ 1+2 và `muc_qc=full` |
| Archify BA preview (`spec`) | CÓ | Bắt buộc cho `lane=full`, `work_kind=build` trước cổng duyệt spec (`archify-ba.md`) |
| Spec + Plan | CÓ | Khung bất biến: chốt hợp đồng Python/Rust/Pack và tách Wave sạch trước khi sửa code |
| Implement + `cargo build` + `build_agy_plugin` | CÓ | Triển khai Giỏ 1 + Giỏ 2 theo từng task Red → Green và đồng bộ gói AGY Windows |
| QC mức `full` | CÓ | Theo chốt `4a`: DoD + trọn bộ `tdq_test.py tron-bo` + `cargo test --locked` + parity + clean code |
| QC độc lập (`tdq-qc-tester`) | BỎ | User chốt `4a` (`muc_qc=full`, chỉ bật ở `ultra`) |
| Report + Archify HTML | CÓ | Xuất cặp báo cáo MD 2 tầng + HTML trực quan và hỏi chốt commit |

---

## Hỏi đáp

### Vòng 1 — Đã chốt (`1b 2a 3a 4a 5a`)

1. **Số gói Domain Pack mặc định nhúng mới (`C2`)?** → **`1b`**: Nhúng thêm 4 gói (`security`, `devops`, `designer`, `cto`) lên tổng 8 gói mặc định kèm `EMBEDDED_DOMAIN_PACKS` trong Rust và đồng bộ test đóng gói.
2. **Mức đồng bộ Rust `tdq-dispatch` (`C1`)?** → **`2a`**: Đồng bộ cả 2 — thêm `append_*` cho `mcp_policy` trên cả Python + Rust và che secret trong `storage.rs::check_and_store_ccr` trước khi ghi `.txt`, giữ `.raw` Python lossless `100%` và giữ đúng `23` mã AGY.
3. **Bộ preset Marketplace (`C3`) & binary đa OS?** → **`3a`**: Lệnh `mcp_policy.py preset` cho 6 plugin (`sonarqube`, `orca-security`, `harness`, `arize`, `figma`, `stripe` — mặc định chỉ đọc), build + test bản Windows `tdq-dispatch.exe` local, 3 binary Linux/macOS để CI `build-rust-hooks.yml` build sau khi push.
4. **Mức QC (`5c`)?** → **`4a`**: `full` (DoD + trọn unit test + hồi quy vùng chạm + ràng buộc kiến trúc + clean code; không chạy runtime test).
5. **Bổ sung thêm?** → **`5a`**: Không, đủ rồi — chuyển sang viết spec ngay.
