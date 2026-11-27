# BRIEF — Phân tích khả năng mở rộng nhiều nhánh và full lĩnh vực từ Paperclip

Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

## Nguyên văn

> mở request check và phân tích xem có thể mở thêm nhiều nhánh nữa, full nhánh của paperclip không?

- **Mục tiêu:** Kiểm tra và phân tích tính khả thi kỹ thuật, kiến trúc và ranh giới thực tế của việc mở rộng TDQ Workflow từ 4 Domain Pack hiện tại (`code-build`, `ops-checklist`, `pm-ba-content`, `research-rca`) lên nhiều lĩnh vực hơn, cụ thể là đối chiếu toàn bộ các nhánh/lĩnh vực của Paperclip để xem nhóm nào mở rộng sạch được, nhóm nào cần thêm skill/MCP, và nhóm nào không nên ôm vào TDQ.
- **Phạm vi bước đầu:** Khảo sát mã nguồn nội bộ (`scripts/tdq_domains.py`, `scripts/defaults/domains/*.json`, `scripts/skill_router.py`, `scripts/tdq_paperclip_bridge.py`, `hooks/`), đối chiếu với hồ sơ nghiên cứu Paperclip đã có trong repo (`docs/tdq/artifacts/*paperclip*`, `docs/tdq/reports/*paperclip*`) và tài liệu/repo Paperclip nếu cần; chưa chỉnh sửa mã nguồn trong bước phân tích (`work_kind=investigate`, `domain_id=research-rca`).
- **Điểm chưa rõ cần làm rõ ở pha phân tích:**
  - Người dùng muốn "full nhánh của Paperclip" theo nghĩa nào: toàn bộ vai trò/phòng ban vận hành doanh nghiệp (Marketing, Sales, Finance, Support, Legal, HR, Design, Product, Ops, Engineering) hay toàn bộ năng lực/tính năng điều phối của Paperclip (org chart, approvals, governance, adapters, multi-company, heartbeat)?
  - Kỳ vọng đầu ra dừng ở mức báo cáo đánh giá khả thi kèm bảng phân tầng + lộ trình khuyến nghị, hay chuẩn bị luôn đặc tả/kế hoạch triển khai cho đợt mở rộng kế tiếp?
  - Tiêu chí ưu tiên khi mở rộng: giữ lõi TDQ nhẹ và thuần stdlib/markdown, hay chấp nhận kéo thêm bộ skill và MCP ngoài cho từng ngành?

## Hiểu & kiến thức

### Năng lực dùng được

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-intake`, `tdq-conventions`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-status`, `tdq-setup`, `tdq-check-status`, `tdq-lean`, `tdq-checkportable` | `plugin:tdq-workflow-agy` | NỀN | Khung vận hành workflow TDQ (`full` + `investigate` + `ultra`) |
| `search_marketplace` (tool tích hợp) | `built-in` | DÙNG | Tra cứu plugin/MCP/skill ngoài tương ứng cho từng vai trò theo lựa chọn `3c` |
| Đã xét 40+ skill khác (`tdq-browser-research`, `tdq-browser-test`, Google Workspace, Gemini API, `a11y-debugging`, `generative_ui`, `plugin`…) | `user/plugin/built-in` | KHÔNG | khác lĩnh vực |

### Các "nhánh" của Paperclip đo được trên mã nguồn

- **12 vai trò agent** tại `packages/shared/src/constants.ts:53-66`: `ceo`, `cto`, `cmo`, `cfo`, `security`, `engineer`, `designer`, `pm`, `qa`, `devops`, `researcher`, `general`.
- **3 đội mẫu đóng gói** tại `packages/teams-catalog/catalog/bundled/`: `company-defaults/core-exec-team` (CEO, CTO, QA), `product/product-design` (UX Designer), `software-development/product-engineering` (CTO, QA, Senior Coder).
- **Kho skill 11 nhóm** tại `packages/skills-catalog/catalog/`: bundled `docs`, `paperclip-operations` (5), `product` (2), `quality`, `software-development`; optional `browser`, `content` (2), `finance` (`ramp`), `product` (`design-critique`), `research` (0 skill thật), `software-development`.
- **12 adapter agent** tại `packages/adapters/`: `claude-local`, `codex-local`, `cursor-cloud`, `cursor-local`, `gemini-local`, `grok-local`, `hermes`, `hermes-gateway`, `kimi-local`, `openclaw-gateway`, `opencode-local`, `pi-local`.

### Cơ chế mở rộng phía TDQ đo được

| Vùng chạm | Phát hiện qua | Tác động & quan hệ |
|---|---|---|
| `scripts/tdq_domains.py:127-135` `load_domain_packs` | Grep + đọc mã | Nạp mọi `*.json` trong `scripts/defaults/domains/` rồi gộp đè từ `docs/tdq/domains/` của dự án → thêm pack mới KHÔNG cần sửa Python |
| `scripts/tdq_domains.py:87-102` `_read_pack_file` | Đọc mã | Chỉ bắt buộc `domain_id`; thiếu schema kiểm khóa khác → pack sai chính tả vẫn nạp im lặng |
| `scripts/tdq_domains.py:224-242` `_select_best_pack` | Đọc mã | Chấm điểm từ khóa; hòa điểm → rơi về `code-build` → càng nhiều pack trùng từ khóa càng dễ hòa |
| `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:300-303` | Grep | Rust nhúng cứng 4 pack mặc định bằng `include_str!`; thêm pack MẶC ĐỊNH buộc biên dịch lại Rust đa nền tảng |
| `pre_tool_use.rs:631-697` + test `:2310` | Grep + test | Rust cũng đọc pack đè trong `docs/tdq/domains/` lúc chạy → pack dự án được khóa sửa code đồng nhất mà không cần build lại |
| `tests/test_tdq_domains.py` (32 chỗ), `test_state.py` (14), `test_skill_router.py` (10) | Grep đếm | Test khóa đúng 4 pack mặc định → thêm vào defaults phải cập nhật test |

### Phạm vi & Quyết định đã chốt

- **Định nghĩa "full nhánh Paperclip" (`1a`):** Xét đủ 12 vai trò agent chuẩn của Paperclip (`ceo`, `cto`, `cmo`, `cfo`, `security`, `engineer`, `designer`, `pm`, `qa`, `devops`, `researcher`, `general`) để đánh giá từng vai trò có thành Domain Pack của TDQ được không.
- **Đích đầu ra (`2a`):** Báo cáo khả thi kèm bảng phân tầng 3 nhóm (mở sạch được / cần thêm skill hoặc MCP / không nên ôm) và lộ trình đề xuất; **không sửa mã nguồn** của TDQ hay Paperclip (`work_kind=investigate`).
- **Ràng buộc mở rộng (`3c`):** Chấp nhận đề xuất kéo thêm skill hoặc MCP ngoài cho từng ngành (ưu tiên tra cứu công cụ thực trong phiên và Agent Marketplace catalog, đánh giá cùng chính sách bảo mật `mcp_policy.py`).
- **Mức QC (`4c`):** `ultra` — gồm toàn bộ cổng `QC-I1..I4` cộng vòng kiểm chứng phản biện độc lập (`tdq-qc-tester`).
- **Ràng buộc kiến trúc (`docs/kien-truc.md`):** Chỉ ghi trạng thái qua `scripts/tdq_state.py`; không đụng bất kỳ file mã nguồn nào trong `scripts/`, `hooks/`, `plugins/`, `tools/`, `tests/` và kho Paperclip.
- **Phương án đã loại:** (1) Chỉ xét 3 đội mẫu/11 nhóm skill mà bỏ qua 12 vai trò (`1b`); (2) Nâng sang luồng `build` sửa code ngay trước khi chốt phân tầng (`2c`); (3) Khóa cứng chỉ dùng công cụ nội bộ không xét MCP/skill ngoài (`3a`).

### 4 giả thuyết cần kiểm chứng (`H1`–`H4`)

- **H1 (Độ phủ 12 vai trò trên lõi TDQ hiện có):** Nhóm vai trò kỹ thuật & sản phẩm quanh phần mềm (`engineer`, `qa`, `devops`, `security`, `pm`, `researcher`, `cto`) có nền sẵn từ 4 Domain Pack + 8 agent + 12 skill TDQ, trong khi nhóm ngoài code (`cmo`, `cfo`, `designer`, `ceo`, `general`) thiếu công cụ chuyên môn hoặc nằm ngoài phạm vi quản trị 1-request của TDQ.
- **H2 (Điểm nghẽn kỹ thuật khi mở từ 4 → 12+ Domain Pack):** Bộ nạp động `docs/tdq/domains/` chạy được trên cả Python và Rust, nhưng bộ định tuyến từ khóa (`_select_best_pack`), thiếu schema kiểm lỗi (`_read_pack_file`), cơ chế hòa điểm rơi về `code-build` và nhúng tĩnh 4 pack trong Rust (`pre_tool_use.rs:300-303`) sẽ tạo điểm gãy nếu mở rộng ồ ạt mà không nâng cấp hạ tầng pack.
- **H3 (Lấp khoảng trống bằng Skill & MCP ngoài theo `3c`):** Các vai trò `designer`, `cmo`, `pm`, `cfo`, `security` có thể nâng tính thực chiến rõ rệt khi ghép Domain Pack với MCP/Skill ngoài (Marketplace + plugin đã cài) dưới kiểm soát `mcp_policy.py`, nhưng vẫn có trần cứng với các cơ chế chạy nền đa công ty 24/7 của Paperclip (`ceo`, heartbeat, org chart DB).
- **H4 (Phân tầng 3 nhóm & lộ trình an toàn):** Toàn bộ 12 vai trò có thể phân rạch ròi thành 3 tầng hành động (Mở sạch được / Mở khi ghép Skill-MCP ngoài / Không nên ôm vào lõi TDQ, đi qua `tdq_paperclip_bridge.py`) kèm đề xuất lộ trình nâng cấp từng bước không làm vỡ `schema_version=6` và `23` mã cổng AGY.

### Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| `analyze` (B0 + khảo sát nông + phỏng vấn 1 vòng) | CÓ | Khung bất biến — đã đo nguồn thật 2 kho và chốt đủ `1a 2a 3c 4c` |
| `spec` (Đặc tả điều tra `investigate`, miễn Archify preview) | CÓ | Khung bất biến — chốt 4 giả thuyết `H1`–`H4`, 4 đầu ra và cổng `Q1`–`Q5`; miễn preview trước duyệt theo `investigate-mode.md:13` |
| `plan` (Kế hoạch 4 shard điều tra đọc-chỉ `S1`–`S4`) | CÓ | Khung bất biến — chia 4 shard `Worktree: none` với ngân sách tool rõ ràng và ranh giới viết `scoped-write` |
| `implement` (Khảo sát sâu 2 kho + tra Marketplace + viết báo cáo & đề xuất) | CÓ | Khung bất biến — kiểm chứng sâu 12 vai trò, điểm gãy routing/Rust, hệ MCP/skill ngoài, hợp nhất `evidence.jsonl` và soạn báo cáo 2 tầng |
| `qc` (`QC-I1..I4` mức `ultra` + `tdq-qc-tester` độc lập) | CÓ | Theo lựa chọn `4c` (`muc_qc=ultra`) — tự động kiểm 100% `[EV]`/`path:line`, đối chiếu nguyên văn `L2` và chạy vòng Red-Team độc lập bằng `tdq-qc-tester` |
| `report` (Chốt MD + dựng Archify HTML + xác minh & hỏi commit) | CÓ | Khung bất biến — xuất cặp báo cáo trực quan và hỏi commit/merge |

### Ghi chú pha phân tích

- Bước nghiên cứu web (B3) bỏ qua: toàn bộ mã nguồn Paperclip và TDQ nằm sẵn trên đĩa; việc tra cứu plugin/MCP ngoài ở `implement` dùng trực tiếp `search_marketplace` và cấu hình thực của phiên.
- Đã đọc đầy đủ `docs/kien-truc.md` trước khi chốt ràng buộc.

## Hỏi đáp

### Vòng 1 (đã chốt)

1. **"Full nhánh của Paperclip" hiểu theo nghĩa nào?** → `1a`: Theo 12 vai trò agent (`ceo`, `cto`, `cmo`, `cfo`, `security`, `engineer`, `designer`, `pm`, `qa`, `devops`, `researcher`, `general`) — xét từng vai trò xem có thành domain pack của TDQ được không.
2. **Request này nên dừng ở đâu?** → `2a`: Báo cáo khả thi kèm bảng phân tầng (mở sạch được / cần thêm skill hoặc MCP / không nên ôm) và lộ trình đề xuất, không sửa code.
3. **Ràng buộc khi mở rộng?** → `3c`: Chấp nhận đề xuất kéo thêm skill hoặc MCP ngoài cho từng ngành.
4. **Mức QC?** → `4c`: `ultra` — gồm toàn bộ `QC-I1..I4` kèm vòng kiểm chứng phản biện độc lập bởi `tdq-qc-tester`.
- **Ghi chú thêm của người dùng:** "và request này cho báo cáo và đề xuất nha".
