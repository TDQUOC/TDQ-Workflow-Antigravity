# Trục 3 — Kiểm kê 82 CLI Python, Tần suất gọi thực, Benchmark chuẩn hóa & `cProfile` RCA `tdq_timing.py show` (Giả thuyết H3)

Ngày đo: 2026-11-28 · Môi trường: Windows · Request: `2026-11-28-1153-research-toi-uu-rust-tdq`
Số liệu thô: `bench-cli.json` · Bằng chứng có trích dòng: `axis3-cli-bench.ev.jsonl`

> **Tóm tắt dễ hiểu:** Trước khi đo, 82 script Python trong `scripts/` bị gom chung thành nhận định "CLI Python chậm nên chuyển sang Rust", nổi bật nhất là `tdq_timing.py show` mất ~23,7 giây. Sau khi phân loại đủ 82 tệp (`57,383 LOC`), chạy 26 kịch bản benchmark chuẩn hóa trên Windows và mổ `cProfile`, ta tách bạch rõ 3 nguyên nhân khác hẳn nhau: (1) hơn 99% độ trễ `23,68s` của `tdq_timing.py show` là do 4 lỗi thuật toán Python quét 6.429 tệp Antigravity (`1,06 GB`) rồi loại bỏ sạch 100%, không phải CPU-bound thuần cần Rust; (2) gần một nửa thời gian của `tdq_state.py get phase` (`205,73 ms`) bị nuốt bởi `find_shadow_states()` duyệt 940 thư mục thừa (`100,09 ms`) trong khi đọc JSON chỉ mất `0,44 ms`; và (3) `67,8%` thời gian của `tdq_meta_gate.py` (`301,08 ms`) là phí gọi `git.exe` 3 lần. Kết quả: Giả thuyết H3 được **xác nhận có điều kiện** — Rust mang lại ROI rất cao cho nhóm CLI tần suất dày đặc / quét tệp thuần (`tdq_state` fast-read, `i18n_check`, `doc_lint`, `token_budget`, `tdq_ccr`, `mcp_policy`/`tdq_domains`, và băm SHA-256 của `archify_artifacts`), nhưng bắt buộc phải sửa các lỗi thuật toán Python trước ở `tdq_timing`/`tdq_transcript`, `tdq_state`, `i18n_check` và `tdq_test`.

---

## 1. Kiểm kê toàn bộ 82 tệp `scripts/*.py` & Tần suất gọi thực

Kiểm kê trực tiếp trên đĩa ngày 2026-11-28 xác nhận đúng **82 tệp `.py`** với tổng **`57,383 LOC`**, trong đó **62 tệp** có entrypoint CLI (`__main__`) và **20 tệp** là thư viện nội bộ (`tdq_transcript.py`, `search_rules.py`, `archify_registry.py`, `archify_artifacts.py`, `tdq_ten_lenh.py`, v.v.).

### 1.1 Phân loại 6 nhóm chức năng (82/82 tệp — 57,383 LOC)

| Nhóm chức năng | Số tệp | Tổng LOC | Tỷ trọng LOC | Các tệp lớn / trọng yếu đại diện | Toàn bộ thành viên trong nhóm |
|---|---:|---:|---:|---|---|
| **1. State/Routing** | 10 | 7,743 | 13,5% | `tdq_state.py` (3,800), `tdq_domains.py` (695), `tdq_checkstatus.py` (695), `tdq_config.py` (494) | `tdq_state.py`, `tdq_domains.py`, `tdq_checkstatus.py`, `tdq_config.py`, `tdq_lease.py` (435), `caveman_config.py` (423), `skill_inventory.py` (349), `tdq_finish.py` (349), `skill_router.py` (343), `tdq_ten_lenh.py` (160) |
| **2. Lint/Guard/Security** | 13 | 5,295 | 9,2% | `doc_lint.py` (1,735), `mcp_policy.py` (849), `tdq_mcp_shrink.py` (409), `tdq_meta_gate.py` (377) | `doc_lint.py`, `mcp_policy.py`, `tdq_mcp_shrink.py`, `tdq_meta_gate.py`, `skill_tokens.py` (361), `doc_index.py` (314), `doc_dup.py` (239), `tdq_vungfile.py` (234), `i18n_check.py` (192), `token_budget.py` (175), `luat_phan_loai.py` (153), `kiem_no_marker.py` (138), `scan_block_symbols.py` (119) |
| **3. Timing/Transcript/Telemetry** | 7 | 4,198 | 7,3% | `token_audit.py` (953), `tdq_transcript.py` (895), `tdq_timing.py` (754), `tdq_ccr.py` (670) | `token_audit.py`, `tdq_transcript.py`, `tdq_timing.py`, `tdq_ccr.py`, `context_surface.py` (518), `step_audit.py` (213), `tdq_transcript_cache.py` (195) |
| **4. Search/AST/Archify** | 12 | 11,901 | 20,7% | `tdq_archify.py` (2,100), `search_rules.py` (1,423), `archify_artifacts.py` (1,235), `tdq_plan_scaffold.py` (1,175) | `tdq_archify.py`, `search_rules.py`, `archify_artifacts.py`, `tdq_plan_scaffold.py`, `archify_registry.py` (1,129), `archify_portal.py` (1,079), `tdq_lsp.py` (1,021), `archify_model.py` (867), `archify_delivery.py` (837), `lsp_module.py` (631), `search_replay.py` (295), `tdq_graphify.py` (109) |
| **5. Team/Test/Eval** | 16 | 15,501 | 27,0% | `tdq_team.py` (3,316), `tdq_eval.py` (1,922), `tdq_test.py` (1,836), `tdq_simulate_verify.py` (1,372) | `tdq_team.py`, `tdq_eval.py`, `tdq_test.py`, `tdq_simulate_verify.py`, `tdq_runtime_bench.py` (987), `tdq_bench.py` (833), `tdq_vision_diff.py` (725), `tdq_skill_eval.py` (717), `tdq_test_receipt.py` (657), `tdq_eval_hosts.py` (584), `tdq_eval_contract.py` (569), `tdq_test_result.py` (519), `tdq_test_process.py` (402), `tdq_test_report.py` (383), `tdq_test_manifest.py` (348), `tdq_worktree_registry.py` (331) |
| **6. Build/Setup/Portable/Misc** | 24 | 12,745 | 22,2% | `tdq_setup.py` (3,230), `rtk_integration.py` (1,049), `build_portable.py` (930), `tdq_codex.py` (904) | `tdq_setup.py`, `rtk_integration.py`, `build_portable.py`, `tdq_codex.py`, `tdq_checkportable.py` (747), `tdq_setup_state.py` (729), `setup_status.py` (643), `claude_export.py` (622), `tdq_paperclip_bridge.py` (540), `tdq_devtool_mcp.py` (443), `canvas_a4_rebuild.py` (383), `check_canvas_layout.py` (339), `tdq_codex_mcp.py` (333), `tdq_harvest.py` (264), `setup_status_render.py` (251), `plugin_tiers.py` (213), `canvas_move_block.py` (210), `tdq_knowledge.py` (198), `tdq_readiness.py` (192), `canvas_a4_ch4_ch7.py` (176), `canvas_draw.py` (125), `utf8_io.py` (109), `canvas_layout_apply.py` (61), `tdq_no.py` (54) |
| **Tổng cộng** | **82** | **57,383** | **100,0%** | — | Đủ 82/82 tệp, 0 trùng lặp, 0 bỏ sót |

### 1.2 Tần suất tham chiếu thực tế & Độ biến động mã nguồn (`git log` churn)

Quét trên `skills/` (101 mục), `hooks/` (tính cả Python `import` không kèm `.py`), `docs/workinglog/` (90 ngày lịch sử), 10 báo cáo gần nhất trong `docs/tdq/reports/`, và số commit sửa từng tệp trong `git log` cho thấy sự phân hóa Pareto cực rõ:

| Script | LOC | `MAIN` | Refs `skills/` | Tệp `hooks/` chạm | Refs `workinglog/` (90 ngày) | TB/báo cáo (10 report gần) | `git` commits (churn) | Nhận định bề mặt sử dụng |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `tdq_state.py` | 3,800 | 1 | 91 | 18 | 103 | 1,3 | **78** | Nóng số 1 ở cả CLI lẫn hook; churn cao nhất → chỉ nên đưa nhánh **read-only** (`get`/`next`) sang Rust, giữ nhánh ghi phức tạp ở Python |
| `doc_lint.py` | 1,735 | 1 | 14 | 1 | 98 | 1,9 | **43** | Chạy lặp ở `spec`, `plan`, `qc`, `report` và bên trong `tdq_finish` + `tdq_meta_gate`; churn cao → cần tách quy tắc dữ liệu hoặc parity test chặt |
| `tdq_team.py` | 3,316 | 1 | 31 | 4 | 13 | 0,7 | 25 | Điều phối worktree/git/plan (lệ thuộc git + logic nghiệp vụ động) → giữ Python |
| `tdq_test.py` | 1,836 | 1 | 11 | 0 | 7 | **2,4** | 15 | Chạy nhiều nhất trong phase `implement`/`qc`; phần lớn thời gian nằm ở `pytest` + AST radius (`ban_kinh`) |
| `tdq_archify.py` | 2,100 | 1 | 16 | 0 | 0 | 0,8 | 8 | Gọi 1–2 lần/request (`render` + `verify`); phần nặng ở `verify` là `archify_artifacts.check_manifest` SHA-256 |
| `tdq_checkstatus.py` | 695 | 1 | 20 | 0 | 1 | 0,0 | 7 | Chỉ chạy khi khôi phục phiên bị đứt (`tdq-check-status`), không nằm trên đường nóng mỗi turn |
| `tdq_lsp.py` | 1,021 | 1 | 12 | 2 | 24 | 0,2 | 19 | Chạy 1 lần khi kiểm tra setup/LSP |
| `tdq_finish.py` | 349 | 1 | 10 | 2 | 18 | 0,3 | 13 | Bộ gộp cuối turn (gọi `doc_lint`, `tdq_state`, `token_budget`, `graphify`) |
| `tdq_setup.py` | 3,230 | 1 | 13 | 3 | 0 | 0,1 | **44** | Chỉ chạy lúc cài đặt máy mới; churn rất cao → giữ Python |
| `mcp_policy.py` | 849 | 1 | 1 | 3 (8 refs) | 2 | 1,0 | **4** | Chạy từ hook khi kiểm tra công cụ MCP; churn cực thấp (4 commit) → rất lý tưởng cho Rust |
| `search_rules.py` | 1,423 | 0 | 1 | 5 | 3 | 0,0 | 19 | Thư viện thuần dùng bởi hook kiểm soát tìm kiếm (AGY đã có bản Rust `command_parser.rs`) |
| `tdq_timing.py` | 754 | 1 | 6 | 2 | 5 | 0,3 | 7 | Gọi lúc `status`/`show`/`close` và tự động trong `tdq_state.py init` (`_dong_so_request_cu`) |
| `tdq_meta_gate.py` | 377 | 1 | 1 | 0 | 1 | 1,1 | 2 | Gọi ở cuối `qc`/`report`; bản thân chỉ gom `git` + `doc_lint` + `i18n_check` + `token_budget` |
| `i18n_check.py` | 192 | 1 | 0 | 0 | 1 | 0,8 | 4 | Chạy bên trong `tdq_meta_gate` và test; code gọn 192 dòng, churn cực thấp (4 commit) |
| `tdq_domains.py` | 695 | 1 | 1 | 1 | 1 | 0,9 | **2** | Chạy ở `intake` + kiểm tra chuyển pha/chỉnh sửa trong hook; churn thấp (2 commit) |
| `tdq_ccr.py` | 670 | 1 | 2 | 1 | 0 | 0,5 | **3** | Nén/khôi phục file >32 KB bằng SHA-256 + tóm tắt định dạng; churn thấp (3 commit) |
| `token_budget.py` | 175 | 1 | 0 | 0 | 0 | 0,6 | 3 | Chạy bên trong `tdq_finish` và `tdq_meta_gate`; chỉ 175 LOC, churn thấp |

---

## 2. Benchmark chuẩn hóa trên Windows (26 kịch bản)

Tất cả lệnh đo được chạy chỉ đọc trên Windows bằng `py -3 -X utf8` với **1 lượt làm nóng (warmup) + 5 lượt đo** lấy trung vị (`median_ms`); riêng `tdq_timing.py show` (> 10 giây) chạy **1 warmup + 3 lượt đo** kèm `cProfile` theo đúng Spec §6 Q3.

- **Mốc khởi tạo tiến trình Python rỗng (`python_baseline`):** `45,27 ms` (`min 44,45 ms`, `max 47,65 ms`).
- **Mốc khởi tạo binary Rust đối chứng trên cùng máy (`tdq-dispatch.exe` hot path từ baseline analyze):** `~7,4–8,9 ms` wall-clock (`0,62 ms` nội bộ Rust). Do đó, mỗi lần gọi CLI đơn lẻ nếu chuyển từ Python sang Rust tiết kiệm tối thiểu **`~37 ms`** phí spawn ngay cả trước khi tính tối ưu tính toán.

### Bảng phân rã Spawn Overhead vs Xử lý thuần vs Chi phí cộng dồn mỗi request

| # | Kịch bản (`name`) | Median (ms) | Min–Max (ms) | Phí Python spawn (ms) | Xử lý/I/O thuần (`med - 45,27`) | Ước tính gọi / full request | Tổng chờ / request (ms) | Tiết kiệm ước tính nếu sang Rust / sửa gốc | Ghi chú mổ xẻ nội bộ (`Verified`) |
|---|---|---:|---:|---:|---:|---:|---:|---|---|
| 1 | `python_baseline` (`-c pass`) | **45,27** | 44,45–47,65 | 45,27 | 0,00 | — | — | — | Mốc khởi tạo `py -3 -X utf8` trên Windows |
| 2 | `tdq_timing_show` (default `auto`) | **23.678,68** | 23.566,87–24.582,05 | 45,27 | **23.633,41** | 1–2 | **23.679–47.357** | **~23.500 ms/lần** (chủ yếu nhờ **sửa 4 lỗi Python**) | Quét 6.424–6.436 tệp (`1,09 GB`), nhận 0 nguồn (`no_usable_source`) |
| 3 | `tdq_test_impact_plan_full_radius` (`--ep-tron-bo`) | **2.688,25** | 2.596,21–2.795,10 | 45,27 | **2.642,98** | 1–2 | **2.688–5.376** | **~2.400 ms/lần** (cache AST Python hoặc Rust parser) | `ban_kinh` AST-parse lại toàn bộ 249 tệp test (`2.459,74 ms` in-process) |
| 4 | `tdq_archify_verify` | **841,69** | 823,04–874,86 | 45,27 | **796,42** | 1–2 | **842–1.683** | **~750 ms/lần** (Rust parallel SHA-256 `rayon`+`sha2`) | `check_manifest` mất `650,03 ms` băm tuần tự 1.076 tệp; `check_binding` chỉ `4,41 ms` |
| 5 | `tdq_meta_gate_all` (`--all`) | **711,40** | 677,98–757,32 | 45,27 | **666,13** | 0–1 | **0–711** | **~500 ms/lần** (nhờ tăng tốc `i18n_check` bên dưới) | Bị chi phối bởi `i18n_check` (`~453 ms` tokenize) |
| 6 | `i18n_check_repo` (`scripts hooks skills`) | **634,76** | 627,17–662,95 | 45,27 | **589,49** | 1–2 | **635–1.270** | **~610 ms/lần** (Rust `< 25 ms`; sửa Python tiết kiệm ngay `157,5 ms`) | `453,07 ms` ở `tokenize.generate_tokens` trên 103 tệp `.py` (54 tệp 0 chữ Việt!) |
| 7 | `tdq_checkstatus_report` | **382,89** | 375,88–435,18 | 45,27 | **337,62** | 0–1 | **0–383** | Thấp (lệ thuộc `git` + chỉ chạy khi khôi phục) | `thu_thap` = `317,21 ms` (gọi `git` + kiểm tra shadow states) |
| 8 | `tdq_test_impact_plan_direct` (`phase=implement`) | **343,86** | 332,78–363,09 | 45,27 | **298,59** | 3–6 | **1.032–2.063** | **~280 ms/lần** (Rust regex/path scan hoặc cache) | Chọn 89/249 module test theo nhánh direct |
| 9 | `tdq_meta_gate_changed` (default) | **301,08** | 300,64–302,01 | 45,27 | **255,81** | 1–2 | **301–602** | **~80–90 ms/lần** nếu vẫn spawn `git.exe` (67,8% là `git`!) | `_git_changed_files` = `150,92 ms` + `_check_co_authored_by` = `53,08 ms` = `204,00 ms` |
| 10 | `tdq_state_next` | **287,23** | 271,92–316,45 | 45,27 | **241,96** | **6–12** | **1.723–3.447** | **~260 ms/lần** (`1,5–3,1 s`/req nếu sang Rust + bỏ shadow walk) | `find_shadow_states` = `100,09 ms` + `render_next` = `61,84 ms` + import `~40 ms` |
| 11 | `doc_lint_reports_199` (199 tệp) | **214,77** | 210,89–217,34 | 45,27 | **169,50** | 0–1 | **0–215** | **~185 ms/lần** (Rust `< 30 ms`) | Chỉ `~0,85 ms/tệp` sau khởi động |
| 12 | `tdq_state_get_phase` | **205,73** | 204,29–208,38 | 45,27 | **160,46** | **10–20** | **2.057–4.115** | **~195 ms/lần** (`2,0–3,9 s`/req nếu sang Rust; sửa Python cứu ngay `100 ms/lần`) | `find_shadow_states` duyệt **940 thư mục** (`100,09 ms`); `load + get` thật chỉ **`0,44 ms`**! |
| 13 | `archify_registry_ast_hash` (lib, 3.800 LOC) | **172,61** | 161,26–195,46 | 45,27 | **127,34** | 0–5 | **0–863** | **~150 ms/lần** nếu dùng Rust `tree-sitter` native | Parse AST Python của `tdq_state.py` (`3.800 LOC`) |
| 14 | `doc_lint_skills_79` (79 tệp) | **160,32** | 158,33–166,00 | 45,27 | **115,05** | 1–2 | **160–321** | **~140 ms/lần** (Rust `< 20 ms`) | Quét toàn bộ 79 tài liệu `skills/` |
| 15 | `tdq_ccr_summarize_55kb` (55,5 KB JSONL) | **156,96** | 153,39–159,56 | 45,27 | **111,69** | 1–4 | **157–628** | **~140 ms/lần** (Rust SHA-256 + streaming summary `< 15 ms`) | Nén & lưu `docs/tdq/.tdq-search.jsonl` (`55.542 bytes`) vào temp store |
| 16 | `skill_router_query` (BM25) | **135,76** | 134,69–139,48 | 45,27 | **90,49** | 0–1 | **0–136** | Không đáng chuyển (prototype chưa nối hook, chạy 1 lần) | Nạp `skill-index.json` + import 6 module Python |
| 17 | `tdq_ccr_retrieve_55kb` (55,5 KB JSONL) | **119,16** | 115,13–131,42 | 45,27 | **73,89** | 1–3 | **119–357** | **~108 ms/lần** (Rust `< 10 ms`) | Đọc file + xác minh SHA-256 |
| 18 | `tdq_timing_show_claude` (`--host claude`) | **110,23** | 106,55–114,40 | 45,27 | **64,96** | — | — | Đối chứng: **nhanh hơn 214,8x** so với `tdq_timing_show` mặc định | Chứng minh khi bỏ quét 6.429 tệp AGY, `tdq_timing.py` chạy chỉ `110 ms` |
| 19 | `tdq_domains_route` | **108,09** | 106,81–110,35 | 45,27 | **62,82** | 2–5 | **216–540** | **~98 ms/lần** (Rust `< 10 ms`, chia sẻ trực tiếp với hook) | Nạp domain packs JSON + khớp từ khóa |
| 20 | `tdq_transcript_discover` (lib) | **100,91** | 97,79–115,10 | 45,27 | **55,64** | 1 | **101** | Gộp vào tối ưu `tdq_transcript` | Quét metadata `limit=5` mới nhất (`_sort_newest_paths`) |
| 21 | `tdq_timing_roles` | **98,40** | 96,29–116,38 | 45,27 | **53,13** | 1–2 | **98–197** | **~88 ms/lần** (gộp nếu port `tdq_timing`) | Tổng hợp 15 dòng `.tdq-agent-telemetry.jsonl` |
| 22 | `skill_inventory_filter` (`--loc rust`) | **98,16** | 97,39–100,88 | 45,27 | **52,89** | 1 | **98** | Thấp (chạy 1 lần ở `intake`) | Quét frontmatter skill |
| 23 | `mcp_policy_check` (`_ mcp_foo`) | **91,09** | 89,33–93,21 | 45,27 | **45,82** | **5–20** (hook) | **455–1.822** | **~83 ms/lần** (`0,4–1,7 s`/req khi gọi trong hook MCP!) | `rc=1` (deny đúng kỳ vọng); 100% logic JSON + SHA-256 đơn giản |
| 24 | `doc_lint_single` (1 tệp spec) | **90,26** | 87,28–90,76 | 45,27 | **44,99** | **4–8** | **361–722** | **~80 ms/lần** (`0,3–0,6 s`/req) | Chi phí bị chi phối bởi startup + nạp 1.735 LOC `doc_lint.py` |
| 25 | `token_budget_check` (`--kiem`) | **85,65** | 82,95–113,17 | 45,27 | **40,38** | 2–4 | **171–343** | **~75 ms/lần** (gộp vào bộ lint Rust) | Chỉ 175 LOC, logic đếm ký tự/dòng thuần túy |
| 26 | `search_rules_classify_100` (lib, 100 calls) | **68,45** | 65,14–79,13 | 45,27 | **23,18** | — | — | Tính thuần Python chỉ **`65,09 µs/lần`** (100% spawn-bound) | Trên AGY đã có bản Rust `command_parser.rs`; chậm chỉ khi Claude Code spawn Python |

**Phát hiện đặc biệt về `tdq_state.py get phase` (`205,73 ms`) — "Kẻ trộm độ trễ thầm lặng":**
Mổ nội bộ trực tiếp cho thấy phân bổ chính xác của một lệnh `tdq_state.py get phase`:
- Khởi tạo tiến trình Python: **`45,27 ms`** (`22,0%`)
- Nạp module `tdq_state.py` (`3.800 LOC`) + `tdq_ten_lenh` + `utf8_io`: **`~40,6 ms`** (`19,7%`, đo `import tdq_state` tổng `85,84 ms`)
- **`find_shadow_states(cwd)` (`scripts/tdq_state.py:479-498`, gọi vô điều kiện ở dòng `3537` trong `cli()`):** **`100,09 ms`** (`48,7%`) — duyệt **`940` thư mục** trên toàn repo bằng `os.walk` ngay cả khi người dùng chỉ chạy `get phase`!
- Thực thi `resolve_project_dir() + load() + state.get('phase')`: chỉ **`0,436 ms`** (`0,2%`!)
- Suy ra: riêng việc sửa Python (chỉ chạy `find_shadow_states` ở lệnh ghi hoặc kiểm tra định kỳ, không chạy trên `get`/`next`) đã cắt ngay **`~100 ms/lần`** (`-48,7%`); còn chuyển nhánh `get`/`next` sang Rust sẽ cắt tiếp cả phí Python startup lẫn import `3.800 LOC`, hạ xuống **`~8–12 ms`** (nhanh hơn **17–25x**).

---

## 3. Phân tích nguyên nhân gốc (RCA) `tdq_timing.py show` (~23,68 giây)

Chạy `py -3 -X utf8 -m cProfile -s cumtime scripts/tdq_timing.py show` ghi nhận **76.440.121 lời gọi hàm** trong **`48,581 giây`** (chạy thường không profiler đạt trung vị **`23.678,68 ms`**, 3 lượt: `23.566,87 / 23.678,68 / 24.582,05 ms`, tăng từ `21.556,6 ms` ở bước `analyze` do kho log AGY trên máy tiếp tục phình thêm).

### 3.1 Top 25 hàm từ `cProfile` (`cumtime`)

| Hạng | `ncalls` | `tottime (s)` | `cumtime (s)` | % tổng | Vị trí (`file:line(func)`) |
|---:|---:|---:|---:|---:|---|
| 1 | 32/1 | 0,000 | 48,581 | 100,0% | `{built-in method builtins.exec}` |
| 2 | 1 | 0,002 | 48,581 | 100,0% | `tdq_timing.py:1(<module>)` |
| 3 | 1 | 0,000 | 48,541 | 99,9% | `tdq_timing.py:716(main)` |
| 4 | 1 | 0,097 | 48,539 | 99,9% | `tdq_timing.py:503(tong_hop)` |
| 5 | 1 | 0,120 | **48,441** | **99,7%** | `tdq_transcript.py:523(read_transcripts)` |
| 6 | 6.424 | 0,525 | **47,771** | **98,3%** | `tdq_transcript.py:405(_read_source)` |
| 7 | 6.424 | 0,073 | 35,526 | 73,1% | `tdq_transcript_cache.py:130(read)` |
| 8 | 6.424 | 0,046 | 31,575 | 65,0% | `tdq_transcript_cache.py:163(_parse_current)` |
| 9 | 6.424 | 1,485 | 30,928 | 63,7% | `tdq_transcript.py:173(_parse_selected_snapshot)` |
| 10 | 437.625 | 1,790 | 21,975 | 45,2% | `tdq_transcript.py:150(_normalize_line)` |
| 11 | **1.312.872** | **5,224** | **13,777** | **28,4%** | `tdq_transcript.py:230(_apply_delta)` |
| 12 | 437.393 | 0,452 | **6,469** | **13,3%** | `json/__init__.py:304(loads)` |
| 13 | 437.393 | 0,704 | 5,867 | 12,1% | `json/decoder.py:340(decode)` |
| 14 | 881.674 | 1,543 | 5,020 | 10,3% | `tdq_transcript.py:369(_selection_rejection)` |
| 15 | 437.393 | 4,453 | 4,504 | 9,3% | `json/decoder.py:351(raw_decode)` |
| 16 | 427.401 | 1,028 | 4,504 | 9,3% | `tdq_transcript.py:580(_read_agy)` |
| 17 | 888.098 | 1,991 | 3,033 | 6,2% | `tdq_transcript.py:122(_new_source)` |
| 18 | 865.026 | 1,449 | 2,907 | 6,0% | `tdq_transcript.py:137(_normalized_delta)` |
| 19 | **1.130.226** | 1,413 | 2,903 | 6,0% | `tdq_transcript.py:67(parse_timestamp)` |
| 20 | 1.327.808 | 0,891 | 2,894 | 6,0% | `{method 'extend' of 'list' objects}` |
| 21 | 565.109 | 0,930 | 2,893 | 6,0% | `tdq_transcript.py:277(_mark)` |
| 22 | 881.674 | 0,829 | 2,792 | 5,7% | `tdq_transcript.py:364(_metadata_conflicts)` |
| 23 | 2.200.970 | 1,147 | 2,602 | 5,4% | `collections/__init__.py:676(Counter.update)` |
| 24 | 14.650.973 | 2,380 | 2,380 | 4,9% | `{method 'get' of 'dict' objects}` |
| 25 | 1.746.703 | 0,920 | 2,092 | 4,3% | `{built-in method builtins.any}` |

*(Chi tiết thêm ngoài Top 25: `tdq_transcript_cache.py:73(_entry)` `1,436s` gồm `Path.resolve()` `1,256s`; `_read_bytes` `1,231s`; `_identity`/`nt.stat` 19.272 lần `0,788s`; `_hashlib.openssl_sha256` 6.425 lần `0,626s`; `_log` 12.848 dòng stderr `0,414s`; `_decode_double_json` 216.669 lần `0,239s`.)*

### 3.2 Kết luận mổ xẻ: 4 lỗi thuật toán/thiết kế Python chồng chéo + 1 lỗi dây chuyền

Điều trớ trêu nhất từ kết quả chạy thực: `tdq_timing.py show` đốt **23,68 giây** đọc **`1,09 GB`** (`1.140.557.382 bytes`) qua **`6.424–6.432` tệp** rồi in ra: **`Host metrics unavailable ...: no_usable_source`** — chấp nhận đúng **0/6.424 nguồn**! Cụ thể có **4 lỗi thuật toán Python** tạo nên nút thắt này:

1. **Lỗi #1 — Quét toàn bộ lịch sử Antigravity trên toàn máy không lọc `mtime >= started_at` (`scripts/tdq_transcript.py:103-119`, `544-549`, `560-565`):**
   `_agy_directories` (`tdq_transcript.py:560-565`) glob tất cả `~/.gemini/antigravity/brain/*/.system_generated/logs` của mọi cuộc hội thoại từ trước đến nay, rồi `_walk_jsonl` (`78-88`) thu gom mọi tệp `.jsonl` kể cả `transcript_full.jsonl` (tệp lớn nhất `82,52 MB`, `transcript.jsonl` lớn nhất `55,00 MB`). Tổng khối lượng phải duyệt mỗi lần gọi: **`6.429` tệp AGY (`1.058,12 MB`) + `3` tệp Codex (`29,60 MB`) = `6.432` tệp (`1.087,72 MB`)**. Nếu chỉ lọc theo `mtime >= started_at` (`2026-11-28T11:54:51+07:00`), số tệp giảm ngay từ `6.436` xuống còn **`50` tệp** (`-99,2%` số tệp).
2. **Lỗi #2 — Không trích xuất `_projects` cho bản ghi AGY khiến cơ chế dừng sớm vô hiệu và 100% tệp AGY bị loại bỏ ở cuối (`scripts/tdq_transcript.py:270-272`, `369-379`, `390-402`):**
   Trong `_read_metadata` (`270-272`), nhánh `AGY_TYPES` chỉ điền `_hosts` và `_sessions`, hoàn toàn **không điền `_projects`**. Vì `projects` luôn rỗng, biểu thức `projects.difference({project})` trong `_selection_rejection` (`375`) luôn trả rỗng (falsy), nên vòng lặp `_parse_selected_snapshot` (`173-184`) **không bao giờ dừng sớm** mà giải mã sạch **`437.625` dòng** của toàn bộ 6.424 tệp AGY. Sau khi tốn 23 giây giải mã xong, `_select_source` (`398-401`) kiểm tra `if not projects or not sessions:` và bác bỏ **100%** tệp AGY với lý do `missing_metadata`! Bằng chứng trực tiếp trong dòng cuối `docs/tdq/timing.jsonl` (dòng 202): `6.328` AGY `rejected/missing_metadata` + `59` `unavailable/unrecognized_schema` + `3` Codex `rejected/project_mismatch` = **0 accepted**.
3. **Lỗi #3 — Kiến trúc delta 2 vòng cấp phát và parse kép theo từng dòng (`scripts/tdq_transcript.py:122-184`, `230-237`, `405-419`, `580-604`):**
   Ngay cả khi `--transcript-cache=off` (mặc định tại `tdq_timing.py:711`), mỗi dòng JSONL vẫn tạo **2 dict `_new_source`** (`888.098` lần = `3,033s`), chuyển `datetime` sang chuỗi ISO trong `_normalized_delta` (`865.026` lần = `2,907s`), rồi `_apply_delta` bị gọi **3 lần mỗi dòng** (1 lần ở `_parse_selected_snapshot:181` + 2 lần ở `_read_source:416,419` = **`1.312.872` lần**, **`13,777s` = 28,4% tổng thời gian**, buộc `parse_timestamp` chạy **`1.130.226` lần**!). Hơn nữa tại `tdq_transcript.py:600`, `_ = _decode_double_json(...)` giải mã Double-JSON **`216.669` lần** rồi vứt bỏ hoàn toàn kết quả! Trong toàn bộ `48,581s`, bản thân `json.loads` chỉ chiếm **`6,469s` (13,3%)** — hơn **65%** là rác cấp phát đối tượng Python.
4. **Lỗi #4 — `TranscriptCache.read` vẫn đọc hết đĩa, băm SHA-256 `1,09 GB`, gọi `Path.resolve()` và in `12.848` dòng log kể cả khi `cache="off"` (`scripts/tdq_transcript_cache.py:130-175`, `scripts/tdq_transcript.py:513-520`):**
   Khi `self.directory is None` (`cache="off"`), `TranscriptCache.read` vẫn đọc toàn bộ bytes (`_read_bytes`, `1,231s`), tính `openssl_sha256` trên `1,09 GB` (`0,626s`), gọi `Path.resolve()` → `nt._getfinalpathname` (`6.424` lần = `1,436s`), gọi `nt.stat` 3 lần/tệp (`19.272` lần = `0,788s`), và in 6.424 dòng `transcript-cache: miss` + 6.424 dòng `_public_sources` (`0,414s`).
5. **Hiệu ứng dây chuyền nghiêm trọng — Phình to `docs/tdq/timing.jsonl` lên `57,02 MB` (`scripts/tdq_timing.py:529`, `649-683`):**
   Do `tong_hop` lưu toàn bộ mảng `sources` (gồm cả `6.390` tệp bị loại) vào mỗi bản ghi khi `close`, 3 dòng gần nhất của `docs/tdq/timing.jsonl` phình tới **`1,95–1,99 MB` MỖI DÒNG** (`202` dòng tổng **`57.023.629 bytes` / `54,38 MiB`**). Kéo theo `da_dong_so()` (`tdq_timing.py:649-670`) phải đọc & `json.loads` cả 57 MB này, tốn **`479,19 ms`** mỗi lần `close` hoặc `tdq_state.py init`!

**Phân ranh giới dứt khoát giữa Sửa Python vs Cần Rust ở `tdq_timing`:**
- **Phép chạy đối chứng (`tdq_timing.py show --host claude`):** Chỉ mất **`110,23 ms`** (nhanh hơn **214,8x**!) — chứng minh dứt khoát phần lớn 23,68 giây là **lỗi thuật toán Python**, KHÔNG phải do Python thiếu tốc độ để tính bảng timing.
- **Tuy nhiên, Rust vẫn có giá trị thực ở tầng dưới (Giỏ 2/3):** Ngay cả sau khi lọc `mtime >= started_at`, cửa sổ của riêng request hiện tại vẫn chứa **`50` tệp AGY tổng `143,56 MB`** (nhiều tệp `transcript.jsonl`/`transcript_full.jsonl` lớn `13–82 MB`). Khi lỗi metadata AGY được sửa để thực sự đọc các tệp hợp lệ cỡ 50–150 MB này, Python `json.loads` vẫn sẽ tốn ~1–3 giây, trong khi bộ phân tích JSONL streaming bằng Rust (`serde_json` + `memchr` không tạo DOM toàn dòng) xử lý 150 MB trong `< 100 ms`.

---

## 4. Xếp hạng ứng viên CLI: Chuyển sang Rust vs Sửa thuật toán Python vs Giữ lại Python

| Nhóm quyết định | Ứng viên CLI / Module | Độ trễ hiện tại (ms) | Tác nhân chi phối | Hành động khuyến nghị | Mức ưu tiên & Lý do định lượng |
|---|---|---:|---|---|---|
| **A. Ứng viên Rust ROI cao nhất** | `tdq_state` (**read-only**: `get`, `next`) | 205,73 / 287,23 | Spawn (`45 ms`) + import (`41 ms`) + shadow walk (`100 ms`) | Port `get`/`next` sang Rust (giữ ghi ở Python) + xóa shadow walk thừa trên bản Python fallback | **Top 1 (Giỏ 1–2):** Chạy 16–32 lần/request → cứu **`3,5–7,0 giây/request`**; hợp đồng đọc `state.json` v6 đã có sẵn trong `tdq-dispatch/src/storage.rs`! |
| **A. Ứng viên Rust ROI cao nhất** | `i18n_check` + `token_budget` + `doc_lint` (core rules) | 634,76 / 85,65 / 90–215 | `i18n`: `tokenize` (`453 ms`); `doc_lint`/`token_budget`: spawn + quét 79–199 `.md` | Gộp thành lệnh kiểm tra tĩnh trong Rust (ưu tiên `i18n_check` + `token_budget` trước vì ít churn 3–4 commits; `doc_lint` theo sau với parity test) | **Top 2 (Giỏ 2):** Cứu `~0,9–2,0 giây/request` ở `qc`/`finish`/`meta-gate`; riêng `i18n_check` giảm `635 ms → < 25 ms` (>25x) |
| **A. Ứng viên Rust ROI cao nhất** | `mcp_policy` (`check`) & `tdq_domains` (`route`/`check-edit`) | 91,09 / 108,09 | 100% Python spawn + import (`45–60 ms`) | Port sang Rust dùng chung với `tdq-dispatch` hook (xóa cold-path MCP/domain) | **Top 3 (Giỏ 1–2):** Churn cực thấp (`2–4 commits`), logic JSON + SHA-256 + keyword thuần, gọi lặp nhiều trong hook |
| **A. Ứng viên Rust ROI cao nhất** | `tdq_ccr` (`ingest`/`summarize`/`retrieve`) | 156,96 / 119,16 (55 KB) | Spawn + SHA-256 + quét JSONL/DOM lớn (>32 KB–MB) | Port sang Rust (`sha2` đã có sẵn trong `Cargo.toml`!) | **Top 4 (Giỏ 2):** Churn rất thấp (`3 commits`), độ lợi tăng tuyến tính khi file offload đạt 1–10 MB |
| **A. Ứng viên Rust ROI cao nhất** | `archify_artifacts` (`source_fingerprint` / `check_manifest`) | 841,69 (`650 ms` hash) | Băm SHA-256 tuần tự `1.076` tệp + `Path.resolve()` | Đưa tác vụ băm `source_fingerprint` sang Rust (`sha2` + song song) hoặc gọi từ CLI Rust | **Top 5 (Giỏ 2–3):** Giảm `650 ms → < 40 ms` (~16x), ít biến động luật |
| **B. Bắt buộc sửa thuật toán Python TRƯỚC** | `tdq_timing` + `tdq_transcript` + `tdq_transcript_cache` | **23.678,68** (+ `479 ms` `da_dong_so`) | **4 lỗi thuật toán Python** (quét 6.429 tệp AGY / 1,09 GB rồi vứt 100%) | **Bước 1 (Python):** Lọc `mtime >= started_at`, sửa `_projects` AGY / chỉ đọc session hiện tại, bỏ cache/SHA-256 & double-delta khi `cache=off`, không ghi 6.390 nguồn bị loại vào `timing.jsonl`. **Bước 2 (Rust sau):** Streaming JSONL reader nếu vẫn cần đọc >100 MB | **Cứu ~23,5 giây ngay lập tức bằng bản vá Python gọn**; chuyển mù sang Rust mà bê nguyên 4 lỗi sẽ vẫn chậm và sai logic |
| **B. Bắt buộc sửa thuật toán Python TRƯỚC** | `tdq_test` (`ban_kinh` AST radius) | 343,86 / **2.688,25** | Parse lại `ast.parse` 249 tệp test mỗi lần (`2,46s`), không cache | **Bước 1 (Python):** Cache chỉ mục AST/import theo `(path, mtime, size)` giảm `2,69s → ~80 ms`. Không cần viết bộ parser Python AST bằng Rust | Giảm >30x trong Python mà không mang gánh nặng parser Python AST vào Rust |
| **C. Giữ lại ở Python (ROI thấp / lệ thuộc ngoài)** | `tdq_meta_gate` (vỏ điều phối) | 301,08 (changed) | **`204,00 ms` (67,8%) là 3 lệnh `git.exe`** trên Windows | Giữ vỏ Python (hoặc gom thành 1 lệnh git + gọi linter Rust bên dưới) | Port vỏ điều phối sang Rust không xóa được phí `git.exe` trên Windows nếu không kéo thêm `git2`/`gix` nặng |
| **C. Giữ lại ở Python** | `tdq_checkstatus`, `skill_router`, `skill_inventory`, `tdq_setup`, `tdq_team`, `tdq_eval`, `tdq_archify` render, nhóm `canvas_*` | 98–383 (chạy 0–1 lần) | Ít chạy, churn cao (`tdq_setup` 44, `tdq_team` 25), điều phối git/template/UI | Giữ nguyên Python 100% | Tránh parity drift và phình binary vô ích |

---

## 5. Phán quyết Giả thuyết H3, Phản biện rủi ro (`QC-I3`) & Độ tin cậy (`QC-I4`)

- **Phán quyết H3 — XÁC NHẬN CÓ ĐIỀU KIỆN (PARTIALLY CONFIRMED):** `[Verified]`
  - **Phần ĐÚNG của H3:** Đúng là chỉ một nhóm nhỏ (~8–10 trong 82 script) chiếm tuyệt đại đa số tổng thời gian chờ CLI cộng dồn mỗi request, và việc chuyển các CLI đọc/lint/băm có tần suất cao sang Rust (`tdq_state` fast-read, `i18n_check`, `token_budget`, `doc_lint` cốt lõi, `mcp_policy`, `tdq_domains`, `tdq_ccr`, `archify_artifacts` hashing) tiết kiệm thực đo từ **`~5–10 giây/request`** (chưa kể xóa cold-path hook).
  - **Phần CẦN ĐIỀU CHỈNH của H3:** Giả định coi `tdq_timing.py show` (`23,68s`) là đại diện của "CLI nặng CPU cần Rust" bị **bác bỏ một phần** — `cProfile` chứng minh **>99%** độ trễ `23,68s` đến từ 4 lỗi thuật toán Python (quét 6.429 tệp AGY `1,06 GB` rồi loại 100%). Tương tự, `48,7%` độ trễ của `tdq_state.py get` là lỗi quét 940 thư mục thừa (`find_shadow_states`), `67,8%` của `tdq_meta_gate` là 3 tiến trình `git.exe`, và `2,69s` của `tdq_test` là thiếu cache AST. **Nguyên tắc kỹ thuật rút ra:** *Sửa lỗi thuật toán Python trước, chỉ chuyển sang Rust phần còn lại thật sự bị chặn bởi Python startup overhead (`45,27 ms/lần`) hoặc CPU quét/băm/parse quy mô lớn.*
- **Phản biện rủi ro & Ngoại lệ (`QC-I3`):**
  1. **Rủi ro parity drift ở `doc_lint.py` (43 commits) và `tdq_state.py` (78 commits):** Nếu port toàn bộ 1.735 dòng `doc_lint` hoặc 3.800 dòng `tdq_state` sang Rust, mỗi lần sửa luật nghiệp vụ phải sửa 2 nơi. *Cách giảm:* Chỉ port nhánh `read-only` ổn định (`tdq_state get/next` dựa trên `schema_version=6` có sẵn trong `tdq-dispatch/src/storage.rs`) và các linter ổn định nhất (`i18n_check`, `token_budget`, `mcp_policy`, `tdq_domains`, `tdq_ccr`) trước khi xét `doc_lint`.
  2. **Nhiễu đo đạc trên Windows (`Single-source` môi trường máy hiện tại):** Các số đo `median_ms` phản ánh máy Windows hiện tại với kho `~/.gemini/antigravity/brain/` có 6.429 tệp (1,06 GB). Trên máy mới ít log, `tdq_timing.py show` sẽ nhanh hơn tỷ lệ thuận — nhưng chính điều đó càng chứng minh độ phức tạp $O(\text{tổng lịch sử máy})$ không có chặn trên là lỗi thuật toán cần sửa khẩn cấp.
  3. **Bẫy tối ưu hóa cục bộ (`tdq_test` và `tdq_meta_gate`):** Chuyển `tdq_meta_gate.py` sang Rust mà vẫn gọi 3 tiến trình con `git.exe` chỉ giảm được ~30% (từ `301 ms` xuống `~210 ms`); tương tự, `tdq_test.py` phần lớn thời gian thực tế nằm ở chạy `pytest`, không phải bước lập kế hoạch `344 ms` ở `phase=implement`.
- **Tổng hợp nhãn độ tin cậy (`QC-I4`):**
  - Toàn bộ số liệu kiểm kê 82 tệp (`57.383 LOC`), 26 kịch bản benchmark trong `bench-cli.json`, kết quả `cProfile` (`76,44M` calls / `48,581s`), và các phép đo mổ nội bộ (`find_shadow_states` `100,09 ms`, `tokenize` `453,07 ms`, `git` `204,00 ms`, `check_manifest` `650,03 ms`, `da_dong_so` `479,19 ms`): **`Verified`**.
  - Con số "Ước tính số lượt gọi mỗi full request" (tổng hợp từ quy trình `skills/` + `docs/workinglog/` + 10 báo cáo gần nhất): **`Inferred`** (tùy độ dài từng request thực tế).
