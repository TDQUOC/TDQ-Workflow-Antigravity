# PLAN — Phân tích khả năng mở rộng nhiều nhánh và full 12 vai trò từ Paperclip cho TDQ Workflow

Ngày: 2026-11-27 · Spec: ../spec/2026-11-27-1955-mo-rong-full-domain-paperclip.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Mode thực thi: main — kết quả đo `tdq_bench.py simulate` chọn `main` với chênh lệch 0.0 phút (`main` 12.2 phút vs `team` 12.3 phút ở hệ số agent 1.5, 4 đợt); nếu chọn `subagent` vẫn chạy song song được `T1.1`–`T1.3` ở Đợt 1 (ĐỀ XUẤT, user chốt lúc duyệt)
Trạng thái plan: HOÀN THÀNH · Work kind: investigate

> **Tóm tắt dễ hiểu:** Kế hoạch chia việc phân tích thành ba đợt chỉ đọc mã nguồn nên không làm thay đổi sản phẩm. Đợt một chạy song song ba nhánh khảo sát mười hai vai trò Paperclip, điểm nghẽn định tuyến của TDQ và danh mục công cụ ngoài từ Marketplace. Đợt hai tổng hợp bảng phân tầng ba nhóm kèm lộ trình nâng cấp. Đợt ba kiểm chứng phản biện độc lập mức ultra và dựng báo cáo kèm sơ đồ trực quan.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành (áp cho mọi task)
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)
- P1 — Khảo sát sâu 3 trục đọc-chỉ song song (H1–H3)
- P2 — Hợp nhất bằng chứng, ma trận 12 vai trò và bản thảo báo cáo 2 tầng (H4)
- P3 — Log & kiểm chứng bắt buộc mức ultra (QC-I1..I4)
- Cụm song song
- Luật file nóng (một file, nhiều task chạm)
- Definition of Done

## Phân bổ Model & Effort

> User được quyền đổi `type model` hoặc `effort` lúc duyệt plan. Thang model: [subagent-tuning.md](../../plugins/tdq-workflow-agy/skills/tdq-conventions/references/subagent-tuning.md).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` (`T1.1`, `T1.2`) | `tdq-explorer` (điều tra read-only + ghi shard artifact) | `inherit` | `high` | Không cần worktree (`Worktree: none`), chỉ ghi vào đúng file shard `s1.md`/`s2.md` |
| `implement` (`T1.3`, `T2.1`, `T2.2`) | Leader (tra `search_marketplace`, hợp nhất chứng cứ, lập ma trận & báo cáo) | `inherit` | `xhigh` | Leader gọi trực tiếp `search_marketplace`, tổng hợp đủ 12 vai trò và soạn báo cáo chuẩn `R16` |
| `qc` (`T3.1`) | Leader + `tdq-qc-tester` độc lập (`muc_qc=ultra`) | `inherit` | `xhigh` | Chạy đối chiếu `QC-I1..I4` và giao `tdq-qc-tester` phản biện Red-Team 4 giả thuyết `H1`–`H4` |
| `report` | Leader (Archify HTML + verify) | `inherit` | `medium` | Xuất cặp báo cáo MD + Archify HTML một lần duy nhất |

## Quy tắc thi hành (áp cho mọi task)

1. Thứ tự phase là thứ tự phụ thuộc — không đảo (`P1` → `P2` → `P3`).
2. Mỗi task: đánh `[~]` (hoặc `[>]` khi giao subagent) trước khi bắt đầu; đổi sang `[x]` ngay khi tiêu chí kiểm đạt, cấm gộp tick cuối lượt.
3. Mọi task chỉ đọc kho `C:/Users/admin/Documents/paperclip` và mã nguồn `TDQ-Workflow-Antigravity`; chỉ ghi vào file tài liệu khai tại `Chạm:`.
4. Mọi phát hiện kỹ thuật phải lưu bằng chứng vào `docs/tdq/artifacts/2026-11-27-1955-mo-rong-full-domain-paperclip/` qua `py -3 -X utf8 scripts/tdq_team.py evidence add --shard <id> ...`.
5. QC FAIL → thêm task fix `QCn.x` vào mục QC của file này, sửa xong kiểm lại đến khi PASS.
6. Không commit hoặc push cho đến khi user yêu cầu rõ.
7. Tuân thủ đủ 6 mã cấm cơ học (`ANTI-1` đến `ANTI-6`), `doc_lint.py` exit `0` và `Work kind: investigate`.

## Thiết kế Trước vs Sau

| Khía cạnh | Hiện trạng (Trước) | Đích phân tích & đề xuất (Sau) |
|---|---|---|
| Độ phủ 12 vai trò Paperclip | Mới biết 4 Domain Pack TDQ và danh sách tên 12 vai trò trong Paperclip | Có ma trận đối chiếu tận gốc 12/12 vai trò, phân rõ 3 nhóm hành động kèm độ tin cậy |
| Hạ tầng pack & hệ MCP ngoài | Mới nhận diện sơ rủi ro hòa điểm/Rust, chưa có bản đồ Skill/MCP ngoài theo ngành | Có chứng cứ thực nghiệm về điểm gãy 12+ pack, danh mục plugin Marketplace khớp từng vai trò và lộ trình nâng cấp |

*Đối chiếu sơ đồ kiến trúc:* Spec `2026-11-27-1955-mo-rong-full-domain-paperclip.md` miễn bản xem trước Archify trước duyệt theo `investigate-mode.md:13`; WBS ánh xạ 1–1 tới 4 đầu ra §2 và 5 cổng kiểm §6 của spec đã duyệt.

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)

- Ràng buộc chung: `0` sửa đổi trong `C:/Users/admin/Documents/paperclip` và `0` sửa đổi ngoài `docs/` trong `TDQ-Workflow-Antigravity` · Mọi trích dẫn gắn `path:line` thật hoặc đầu ra công cụ có ghi nhận · Báo cáo tiếng Việt (`doc_lang=vi`), giữ nguyên tên kỹ thuật.

| Hợp đồng / Ký hiệu (§2 & §3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| Bằng chứng `S1` (12 vai trò Paperclip thực chất vs 4 pack + 8 agent + 12 skill TDQ) | `docs/tdq/artifacts/2026-11-27-1955-mo-rong-full-domain-paperclip/s1.md` (`T1.1`) | `T2.1`, `T2.2`, `T3.1` |
| Bằng chứng `S2` (độ chịu tải `tdq_domains`, `skill_router`, `pre_tool_use.rs`, mô phỏng hòa điểm 12 pack) | `docs/tdq/artifacts/2026-11-27-1955-mo-rong-full-domain-paperclip/s2.md` (`T1.2`) | `T2.1`, `T2.2`, `T3.1` |
| Bằng chứng `S3` (hệ Skill/MCP ngoài theo `3c`, `mcp_policy.py` và `tdq_paperclip_bridge.py`) | `docs/tdq/artifacts/2026-11-27-1955-mo-rong-full-domain-paperclip/s3.md` (`T1.3`) | `T2.1`, `T2.2`, `T3.1` |
| Đối chiếu `S4` + Phụ lục ma trận 12 vai trò & lộ trình nâng cấp | `docs/tdq/artifacts/2026-11-27-1955-mo-rong-full-domain-paperclip/s4.md`, `role-domain-matrix-and-roadmap.md` (`T2.1`) | `T2.2`, `T3.1` |
| Báo cáo 2 tầng + Archify HTML + biên bản QC `ultra` | `docs/tdq/reports/2026-11-27-1955-mo-rong-full-domain-paperclip.md`, `.html`, `docs/tdq/qc/2026-11-27-1955-mo-rong-full-domain-paperclip.md` (`T2.2`, `T3.1`) | User & cổng `Q1`–`Q5` |

## P1 — Khảo sát sâu 3 trục đọc-chỉ song song (H1–H3)

- [x] **T1.1** (e10m) Shard `S1`: Kiểm chứng thực chất 12 vai trò agent của Paperclip (`ceo`, `cto`, `cmo`, `cfo`, `security`, `engineer`, `designer`, `pm`, `qa`, `devops`, `researcher`, `general`) qua `constants.ts`, `teams-catalog`, `skills-catalog`, `server/src/` và đối chiếu 1–1 với 4 Domain Pack, 8 agent và 12 skill hiện có của TDQ (`H1`) — Test: `py -3 -c "import pathlib; t=pathlib.Path('docs/tdq/artifacts/2026-11-27-1955-mo-rong-full-domain-paperclip/s1.md').read_text(encoding='utf-8'); assert 'H1' in t and all(r in t for r in ('ceo','cto','cmo','cfo','security','engineer','designer','pm','qa','devops','researcher','general'))"`
  - Req: `§1, §2#1-2, §5` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ mã nguồn cả hai kho (chỉ đọc)
  - Chạm: `docs/tdq/artifacts/2026-11-27-1955-mo-rong-full-domain-paperclip/s1.md` (tạo mới)
  - Cần: Không
  - Giao tiếp: Consumes: `C:/Users/admin/Documents/paperclip/{packages/shared/src/constants.ts,packages/teams-catalog,packages/skills-catalog,server/src}` và `TDQ/{scripts/defaults/domains,agents,skills}` | Produces: `s1.md` + shard chứng cứ `s1.ev.jsonl`
  - Neo & Công cụ: `read_file` có dải dòng và `rg` chỉ đọc trên hai kho; `write_file` tạo `s1.md`; `tdq_team.py evidence add --shard s1`
  - Trước → Sau: Mới biết danh sách 12 tên vai trò trong `AGENT_ROLES` → Có hồ sơ chứng cứ chỉ rõ từng vai trò trong Paperclip có thật những prompt/skill/service nào và TDQ hiện phủ tới đâu
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `S1`, HỆ THỐNG PHẢI ghi tối thiểu 6 bằng chứng `path:line` vào `s1.ev.jsonl`, kiểm chứng đủ 12/12 vai trò và tách bạch vai trò có logic thật với vai trò khung rỗng trong Paperclip
  - Logic cốt lõi: Đọc `AGENT_ROLES` và tìm mọi chỗ xử lý role trong `server/src/` và `teams-catalog`/`skills-catalog`; kiểm kê 8 agent `agents/*.md`, 12 skill `plugins/tdq-workflow-agy/skills/` và 4 Domain Pack của TDQ; lập bảng ánh xạ từng vai trò
  - Ca góc hiểm & Assert: Không đồng nhất tên enum `cmo`/`cfo`/`general` với năng lực thực thi hoàn chỉnh nếu thiếu skill/logic tương ứng · `assert len(s1_ev_rows) >= 6 and 'H1' in s1_text`

- [x] **T1.2** (e10m) Shard `S2`: Kiểm tra độ chịu tải kiến trúc hạ tầng Domain Pack TDQ (`tdq_domains.py`, `skill_router.py`, `tdq_state.py`, `edit_gate.py`, `pre_tool_use.rs`, `build_portable.py`, test suite) và chạy mô phỏng chỉ đọc (trong bộ nhớ) kịch bản 12 pack để đo tỷ lệ hòa điểm từ khóa và sai lệch parity Python–Rust (`H2`) — Test: `py -3 -c "import pathlib; t=pathlib.Path('docs/tdq/artifacts/2026-11-27-1955-mo-rong-full-domain-paperclip/s2.md').read_text(encoding='utf-8'); assert 'H2' in t and '_select_best_pack' in t and 'pre_tool_use.rs' in t"`
  - Req: `§1, §2#1-2, §3c, §5` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ mã nguồn `scripts/`, `hooks/`, `tests/` (mô phỏng chạy thuần trong bộ nhớ hoặc thư mục tạm hệ thống ngoài repo)
  - Chạm: `docs/tdq/artifacts/2026-11-27-1955-mo-rong-full-domain-paperclip/s2.md` (tạo mới)
  - Cần: Không
  - Giao tiếp: Consumes: `scripts/tdq_domains.py`, `scripts/skill_router.py`, `scripts/tdq_state.py`, `hooks/scripts/edit_gate.py`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `scripts/build_portable.py`, `tests/test_tdq_domains.py` | Produces: `s2.md` + shard chứng cứ `s2.ev.jsonl`
  - Neo & Công cụ: `read_file` có dải dòng, `rg` và lệnh Python chỉ đọc mô phỏng `_select_best_pack` trên bộ 12 pack giả lập trong RAM; `write_file` tạo `s2.md`; `tdq_team.py evidence add --shard s2`
  - Trước → Sau: Mới biết sơ bộ có rủi ro hòa điểm và Rust `include_str!` → Có số đo thực tế tỷ lệ hòa điểm/rơi nhầm `code-build`, danh sách điểm khóa cứng trong test/build/Rust và yêu cầu nâng cấp kiến trúc pack
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `S2`, HỆ THỐNG PHẢI ghi tối thiểu 6 bằng chứng `path:line` vào `s2.ev.jsonl` kèm số đo cụ thể từ kịch bản mô phỏng 12 pack trên `_select_best_pack` và đối chiếu parity Python–Rust
  - Logic cốt lõi: Đọc hết luồng `load_domain_packs`, `_read_pack_file`, `_select_best_pack`, `skill_router` boost `1.25`, `edit_gate.py`, `pre_tool_use.rs` và `build_portable.py`; chạy mô phỏng `>= 12` prompt đa ngành trên bộ 12 pack trong RAM để đo tỷ lệ khớp đúng vs hòa điểm rơi về `code-build`
  - Ca góc hiểm & Assert: Tuyệt đối không tạo file rác trong `docs/tdq/domains/` hoặc sửa bất kỳ file test nào khi mô phỏng · `assert len(s2_ev_rows) >= 6 and 'H2' in s2_text`

- [x] **T1.3** (e10m) Shard `S3`: Rà soát công cụ có sẵn trong phiên + tra cứu Agent Marketplace cho từng vai trò ngoài lõi kỹ thuật (`designer`, `cmo`, `cfo`, `pm`, `security`, `devops`, `ceo`), đồng thời kiểm tra cơ chế `mcp_policy.py` và `tdq_paperclip_bridge.py` để xác định ranh giới ghép ngoài an toàn (`H3`) — Test: `py -3 -c "import pathlib; t=pathlib.Path('docs/tdq/artifacts/2026-11-27-1955-mo-rong-full-domain-paperclip/s3.md').read_text(encoding='utf-8'); assert 'H3' in t and 'Marketplace' in t and 'mcp_policy' in t and 'tdq_paperclip_bridge' in t"`
  - Dùng: `search_marketplace` (tool tích hợp)
  - Để: tra cứu plugin và MCP server chính thức trên Agent Marketplace cho từng vai trò ngoài lõi kỹ thuật (`designer`, `cmo`, `cfo`, `pm`, `security`, `devops`, `ceo`)
  - Ra: `docs/tdq/artifacts/2026-11-27-1955-mo-rong-full-domain-paperclip/s3.md` và `s3.ev.jsonl`
  - Kiểm: `py -3 -c "import pathlib; t=pathlib.Path('docs/tdq/artifacts/2026-11-27-1955-mo-rong-full-domain-paperclip/s3.md').read_text(encoding='utf-8'); assert 'H3' in t and 'Marketplace' in t and 'mcp_policy' in t"`
  - Không dùng cho: tự cài đặt plugin/MCP mới hay sửa cấu hình MCP cá nhân
  - Req: `§1, §2#1-2, §3b, §5` · Ngoài phạm vi: `GIỮ NGUYÊN` cấu hình plugin/MCP hiện có trên máy
  - Chạm: `docs/tdq/artifacts/2026-11-27-1955-mo-rong-full-domain-paperclip/s3.md` (tạo mới)
  - Cần: Không
  - Giao tiếp: Consumes: `search_marketplace`, danh sách skill/plugin hiện có trong phiên, `scripts/mcp_policy.py`, `scripts/tdq_paperclip_bridge.py` | Produces: `s3.md` + shard chứng cứ `s3.ev.jsonl`
  - Neo & Công cụ: `search_marketplace` cho từng cụm ngành (design, marketing/CRM, finance/analytics, PM/issue, cloud/devops/security); `read_file` trên `mcp_policy.py` và `tdq_paperclip_bridge.py`; `write_file` tạo `s3.md`; `tdq_team.py evidence add --shard s3`
  - Trước → Sau: Chưa có bản đồ ánh xạ công cụ ngoài cho từng vai trò theo lựa chọn `3c` → Có danh mục plugin/MCP thật từ Marketplace gắn theo từng vai trò cùng đánh giá cơ chế kiểm soát `mcp_policy.py` và ranh giới ủy quyền cho Paperclip qua `tdq_paperclip_bridge.py`
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `S3`, HỆ THỐNG PHẢI ghi tối thiểu 6 bằng chứng vào `s3.ev.jsonl` (gồm kết quả tra cứu Marketplace thực tế + trích dẫn `mcp_policy.py` và `tdq_paperclip_bridge.py`), không bịa tên plugin không có trong kết quả tra cứu
  - Logic cốt lõi: Gọi `search_marketplace` theo 3–4 nhóm từ khóa ngành; ghi nhận tên + catalog-id thật; đọc `mcp_policy.py` (mode `balanced`, quarantine tool ghi mới) và `tdq_paperclip_bridge.py` (1 chiều CLI) để chốt ranh giới an toàn
  - Ca góc hiểm & Assert: Chỉ đề xuất plugin có thật từ `search_marketplace` hoặc đã cài trong phiên; tuyệt đối không gọi lệnh cài plugin · `assert len(s3_ev_rows) >= 6 and 'H3' in s3_text`

**Xong P1 khi**: Đủ 3 shard `s1.md`, `s2.md`, `s3.md` và `s1..s3.ev.jsonl`, tổng cộng `>= 18` bằng chứng thật khớp nguồn.

## P2 — Hợp nhất bằng chứng, ma trận 12 vai trò và bản thảo báo cáo 2 tầng (H4)

- [x] **T2.1** (e10m) Hợp nhất `evidence.jsonl` (`tdq_team.py evidence merge`), soạn shard `S4` (`H4`) và xuất phụ lục `role-domain-matrix-and-roadmap.md` phân tầng đủ 12/12 vai trò Paperclip vào 3 nhóm kèm chấm điểm Giá trị/Độ khó/Rủi ro, đề xuất Skill/MCP ngoài và lộ trình nâng cấp từng pha — Test: `py -3 -X utf8 scripts/doc_lint.py docs/tdq/artifacts/2026-11-27-1955-mo-rong-full-domain-paperclip/role-domain-matrix-and-roadmap.md`
  - Req: `§1, §2#1-3, §3, §3c` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ mã nguồn sản phẩm
  - Chạm: `docs/tdq/artifacts/2026-11-27-1955-mo-rong-full-domain-paperclip/s4.md` (tạo mới), `docs/tdq/artifacts/2026-11-27-1955-mo-rong-full-domain-paperclip/role-domain-matrix-and-roadmap.md` (tạo mới)
  - Cần: `T1.1`, `T1.2`, `T1.3`
  - Giao tiếp: Consumes: `s1.md..s3.md`, `s1..s3.ev.jsonl` | Produces: `evidence.jsonl`, `evidence-log.md`, `s4.md`, `role-domain-matrix-and-roadmap.md`
  - Neo & Công cụ: `tdq_team.py evidence merge`; `write_file` tạo `s4.md` và `role-domain-matrix-and-roadmap.md`; `doc_lint.py`
  - Trước → Sau: Chứng cứ còn tách rời ở 3 shard → Có sổ bằng chứng hợp nhất và bảng phân tầng đủ 12/12 vai trò vào 3 nhóm (Mở sạch được / Cần thêm Skill hoặc MCP / Không nên ôm) cùng lộ trình kiến trúc cụ thể
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T2.1`, HỆ THỐNG PHẢI hợp nhất sạch `evidence.jsonl`, đủ 12/12 vai trò kèm điểm Giá trị/Độ khó/Rủi ro, nhãn độ tin cậy, danh mục Skill/MCP ngoài cụ thể và lộ trình nâng cấp vượt `doc_lint.py` exit `0`
  - Logic cốt lõi: Hợp nhất `s1..s3.ev.jsonl` và bổ sung chứng cứ tổng hợp `s4`; lập bảng 12 vai trò với bằng chứng `[EV-xxx]`; xây dựng lộ trình 3 giai đoạn (hạ tầng schema + giải hòa điểm routing + nạp pack động Rust → mở nhóm pack kỹ thuật & sản phẩm → ghép gói mở rộng Skill/MCP ngoài & giữ ranh giới bridge)
  - Ca góc hiểm & Assert: Không để vai trò nào thiếu trích dẫn `[EV-xxx]` hoặc thiếu giải thích vì sao nằm ở tầng đó · `assert rc == 0 and all(r in matrix for r in ('ceo','cto','cmo','cfo','security','engineer','designer','pm','qa','devops','researcher','general'))`

- [x] **T2.2** (e8m) Soạn bản thảo báo cáo tổng hợp 2 tầng (`docs/tdq/reports/2026-11-27-1955-mo-rong-full-domain-paperclip.md`) và tệp ứng viên Archify (`bao-cao.archify.md`) — Test: `py -3 -X utf8 scripts/doc_lint.py docs/tdq/reports/2026-11-27-1955-mo-rong-full-domain-paperclip.md`
  - Req: `§2#4, §4, §6` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ mã nguồn sản phẩm
  - Chạm: `docs/tdq/reports/2026-11-27-1955-mo-rong-full-domain-paperclip.md` (tạo mới), `docs/tdq/artifacts/2026-11-27-1955-mo-rong-full-domain-paperclip/bao-cao.archify.md` (tạo mới)
  - Cần: `T2.1`
  - Giao tiếp: Consumes: `s1.md..s4.md`, `evidence.jsonl`, `role-domain-matrix-and-roadmap.md`, `tdq_timing.py show` | Produces: báo cáo MD 2 tầng + candidate Archify MD
  - Neo & Công cụ: `write_file` tạo report MD và `bao-cao.archify.md`; `doc_lint.py`
  - Trước → Sau: Chưa có tài liệu báo cáo và đề xuất cuối cùng cho người dùng → Có báo cáo 2 tầng dễ đọc (Tầng 1 tóm tắt dễ hiểu + kết luận trả lời thẳng + bảng phân tầng gọn + đề xuất lộ trình; Tầng 2 đầy đủ dẫn chứng `[EV-xxx]`, kết luận `H1`–`H4`, nhãn tin cậy và bảng timing)
  - Tiêu chí chấp nhận (EARS): KHI chạy `doc_lint.py` trên báo cáo, HỆ THỐNG PHẢI trả `0` vi phạm (bao gồm `R16`, `R12`, `R6 <= 500` dòng) và tệp `bao-cao.archify.md` có đầy đủ sơ đồ Trước/Sau và phân tầng 3 nhóm đạt chuẩn readability
  - Logic cốt lõi: Viết phần mở đầu dễ hiểu 10–15 giây; trình bày rõ 4 mục Trước/Sau/Đã test/Kết quả và 3 nhóm phân tầng 12 vai trò kèm đề xuất cụ thể; giữ bảng chi tiết ở phụ lục `role-domain-matrix-and-roadmap.md`; bọc `tdq_timing.py show` đúng chuẩn `R12`
  - Ca góc hiểm & Assert: Giữ mỗi sơ đồ Archify `<= 4` node/hàng với nhãn ngắn `<= 30` ký tự tránh lỗi `desktop-readability` · `assert rc == 0 and line_count <= 500`

**Xong P2 khi**: Báo cáo MD và phụ lục ma trận đều qua `doc_lint.py` exit `0`, `evidence.jsonl` đầy đủ và `bao-cao.archify.md` sẵn sàng render.

## P3 — Log & kiểm chứng bắt buộc mức ultra (QC-I1..I4)

Log: BỎ — Request này thuộc `work_kind=investigate`, không tạo hoặc sửa mã nguồn chạy được.

- [x] **T3.1** (e8m) Chạy kiểm chứng toàn diện mức `ultra` (`QC-I1..I4`, `Q1`–`Q5`): chạy script kiểm 100% `[EV]`/`path:line` và `0` sửa code, giao `tdq-qc-tester` độc lập thực hiện đối chiếu nguyên văn `L2` + phản biện Red-Team 4 giả thuyết `H1`–`H4`, ghi biên bản `docs/tdq/qc/2026-11-27-1955-mo-rong-full-domain-paperclip.md` và dựng/xác minh Archify HTML báo cáo — Test: `py -3 -X utf8 scripts/tdq_archify.py verify --document docs/tdq/reports/2026-11-27-1955-mo-rong-full-domain-paperclip.md --manifest docs/tdq/reports/2026-11-27-1955-mo-rong-full-domain-paperclip.manifest.json`
  - Req: `§2#4, §6 Q1-Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ mã nguồn sản phẩm
  - Chạm: `docs/tdq/reports/2026-11-27-1955-mo-rong-full-domain-paperclip.html` (tạo mới), `docs/tdq/qc/2026-11-27-1955-mo-rong-full-domain-paperclip.md` (tạo mới)
  - Cần: `T2.2`
  - Giao tiếp: Consumes: `bao-cao.archify.md`, report MD, `role-domain-matrix-and-roadmap.md`, `evidence.jsonl` | Produces: report HTML + manifest + biên bản QC `ultra` có xác nhận độc lập từ `tdq-qc-tester`
  - Neo & Công cụ: Script Python kiểm `QC-I1`; `invoke_subagent` gọi `tdq-qc-tester` độc lập kiểm `QC-I2`/`QC-I3`; `tdq_archify.py render --type explainer` + `verify`
  - Trước → Sau: Chưa có kiểm định máy và phản biện độc lập cho báo cáo → Xác nhận `100%` `[EV]` và `path:line` tồn tại thật, `tdq-qc-tester` độc lập nghiệm thu `H1`–`H4`, `0` file mã nguồn bị sửa và Archify HTML đạt `current`
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T3.1`, HỆ THỐNG PHẢI ghi biên bản QC với `5/5` cổng `Q1`–`Q5` đạt `PASS` (kèm kết quả đối chiếu độc lập của `tdq-qc-tester`) và `tdq_archify.py verify` trả `"status": "current"`
  - Logic cốt lõi: Chạy script `QC-I1` kiểm tra tự động mọi `[EV]`/`path:line` và `git diff` hai kho; giao `tdq-qc-tester` phản biện độc lập; nếu có lỗi thực tế thì sửa ngay và kiểm lại; render + verify Archify HTML sau lần sửa MD cuối cùng
  - Ca góc hiểm & Assert: Luôn render lại Archify HTML sau bất kỳ chỉnh sửa nào ở báo cáo MD để hash manifest khớp `100%` · `assert verify_json['status'] == 'current' and verify_json['binding']['valid'] is True`

**Xong P3 khi**: `5/5` hạng mục `Q1`–`Q5` đạt `PASS` (có biên bản `tdq-qc-tester` độc lập) và Archify HTML báo cáo đạt `current`.

## Cụm song song

- **Đợt 1 (chạy song song 3 trục đọc-chỉ, `Chạm:` hoàn toàn tách rời):**
  - `T1.1` (`tdq-explorer`, `Worktree: none`) → `s1.md`
  - `T1.2` (`tdq-explorer`, `Worktree: none`) → `s2.md`
  - `T1.3` (Leader gọi `search_marketplace`, `Worktree: none`) → `s3.md`
- **Đợt 2 (hội tụ tuần tự trên Leader):** `T2.1` → `T2.2`.
- **Đợt 3 (QC `ultra` trên Leader + `tdq-qc-tester` độc lập):** `T3.1`.

## Luật file nóng (một file, nhiều task chạm)

Không có file nóng trong toàn bộ kế hoạch: cả 6 task `T1.1`–`T3.1` đều có đường dẫn `Chạm:` tách rời 100%, không xảy ra xung đột ghi song song. Sổ bằng chứng `evidence.jsonl` chỉ ghi qua `tdq_team.py evidence add --shard <id>` (khóa file an toàn) và hợp nhất một lần ở `T2.1`.

## Definition of Done

Trỏ về §6 của spec `2026-11-27-1955-mo-rong-full-domain-paperclip.md` (`muc_qc=ultra`):

- [x] Q1 `QC-I1` Grounding tự động (`100%` `[EV]` ID trong `evidence.jsonl`, `100%` `path:line` tồn tại trên đĩa, `0` placeholder) — chạy script Python kiểm tra `evidence.jsonl` và biên dòng trên `docs/tdq/reports/2026-11-27-1955-mo-rong-full-domain-paperclip.md` và `role-domain-matrix-and-roadmap.md`
- [x] Q2 `QC-I2` Đối chiếu nguyên văn (`L2` xác minh trực tiếp mã nguồn `C:/Users/admin/Documents/paperclip`, `TDQ-Workflow-Antigravity` và đầu ra `search_marketplace`) — ghi nhận đối chiếu trong `docs/tdq/qc/2026-11-27-1955-mo-rong-full-domain-paperclip.md`
- [x] Q3 `QC-I3` Kiểm chứng phản biện Red-Team độc lập (`ultra` — `tdq-qc-tester`) cho đủ 4 giả thuyết `H1`–`H4` kèm phản ví dụ và ca hòa điểm — lưu biên bản nghiệm thu độc lập của `tdq-qc-tester` trong `docs/tdq/qc/2026-11-27-1955-mo-rong-full-domain-paperclip.md`
- [x] Q4 `QC-I4` Phủ đủ 12/12 vai trò Paperclip, nhãn độ tin cậy và tài liệu sạch lỗi — `py -3 -X utf8 scripts/doc_lint.py docs/tdq/reports/2026-11-27-1955-mo-rong-full-domain-paperclip.md docs/tdq/artifacts/2026-11-27-1955-mo-rong-full-domain-paperclip/role-domain-matrix-and-roadmap.md`
- [x] Q5 Bảo toàn mã nguồn `0` file sửa & Archify HTML báo cáo đạt `current` — `git -C C:/Users/admin/Documents/paperclip status --porcelain` rỗng, `git diff --name-only dev -- scripts/ hooks/ plugins/ tools/ tests/` rỗng, và `py -3 -X utf8 scripts/tdq_archify.py verify --document docs/tdq/reports/2026-11-27-1955-mo-rong-full-domain-paperclip.md --manifest docs/tdq/reports/2026-11-27-1955-mo-rong-full-domain-paperclip.manifest.json` trả `current`
