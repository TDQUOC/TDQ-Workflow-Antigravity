# BRIEF — Triển khai Toàn diện Kiến trúc Đa Miền TDQ-JARVIS (`TDQ-Workflow v2.5.0`)

Ngày: 2026-12-11 · Slug: `2026-12-11-0127-tdq-jarvis-v25-build` · Lane: `full` · Work kind: `build`
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Nguyên văn
> "Commit và mở request deep swarm triển khai v2.5"
(Bối cảnh liên tiếp: Đã commit và merge báo cáo kiểm toán Swarm `2026-12-11-0022-tdq-jarvis-multidomain-v25` vào `dev@b295c440`. Nay mở luồng `build` Deep Swarm để hiện thực hóa toàn bộ kiến trúc `TDQ-JARVIS v2.5.0` đã thẩm định: sửa 17 bẫy đóng gói/hook/router, phát hành 12 gói chuyên gia chuẩn `schema_version: 2` + `custom-persona`, xây dựng tầng `JARVIS Working Memory` `0 B` Always-On, tích hợp `Dual-Surface Hologram UI`, nâng cấp `doc_lint` `R10/R14/R16/R18/R19/R20-6` và 13 hồ sơ QC đa miền, cập nhật `soul.md` sang Hai Chiếc Mũ, đồng bộ Master Registry và cài đặt xác thực `v2.5.0` user-level trên cả Mac `arm64` lẫn máy chủ `ubuntu@100.87.73.108`.)

- **Mục tiêu:** Triển khai trọn gói cả 3 đợt `P0 + P1 + P2` lên phiên bản `TDQ-Workflow v2.5.0` đạt 100% parity Rust ↔ Python, vượt qua trọn bộ unit/parity/smoke-e2e tests + 6 kịch bản đa miền `S1`–`S6`, đồng bộ sạch 6 bề mặt + Master Registry (`0` gaps), và cài đặt xác thực user-level trên cả máy Mac hiện tại lẫn máy chủ `ubuntu@100.87.73.108`.
- **Ràng buộc:** Tuân thủ nghiêm ngặt Clean Code (`<= 50` LOC/hàm, `TDQ_LOG=0` tắt stderr, không nuốt lỗi, `TDD red->green`), `AGENTS.md <= 2,500 B` (mục tiêu `<= 2,468 B`), mọi `references/*.md` dưới trần `R13 <= 3,500` tokens, mọi worker chính của Swarm chạy trên `gemini-4-hydrogen-xhigh` (concurrent writers dùng `workspace: "branch"`), không tự ý `git push` lên GitHub trước cổng `commit` cuối.

## Hiểu & kiến thức
- Touch table vùng file triển khai (kế thừa kiểm toán thực chứng từ `2026-12-10-2348` và `2026-12-11-0022`):

| Vùng file chạm | Phát hiện qua lớp nào (Grep/LSP/Graphify) | Tác động & quan hệ |
|---|---|---|
| `tools/build_agy_plugin.py`, `tools/patches/{cli_fixes_a,common_utils,skills_and_agents,agy_manifests}.py`, `.github/workflows/build-rust-hooks.yml`, `plugins/tdq-workflow-agy/manifest.json` | `Grep` + `Read` | Sửa 5 bẫy đóng gói, đồng bộ manifest (`tdq_doc_server.py`, `tdq_memory.py`), theo dõi `scripts/defaults/domains/**` trong CI |
| `scripts/defaults/domains/*.json` (12 tệp) + mirror `plugins/tdq-workflow-agy/scripts/defaults/domains/*.json`, `scripts/tdq_domains.py`, `hooks/rust/tdq-dispatch/src/cli/scanners.rs` | `LSP` + `Grep` | Nâng cấp 12 gói ASCII `schema_version: 2`, alias `research-rca -> deep-research`, thuật toán chấm cụm từ `2+m` không chồng lấn + `secondary_lenses`, `tdq domains synthesize`, `extract_persona_latch` |
| `hooks/rust/tdq-dispatch/src/{events/{pre_tool_use,session_start},protocol,storage,command_parser}.rs`, `hooks/rust/tdq-dispatch/src/cli/{state_cmd,finish_cmd,passthrough,mod}.rs`, `scripts/{tdq_state,tdq_finish,tdq_memory,sync_plugin_scripts}.py` | `LSP` + `Grep` | Hub #1 & #3: Mở khóa `is_agy_brain_artifact_target` & `artifacts/<active_slug>/`, gộp `inject_steps + overwrite`, nối `Two-Hat + Active Lens`, giữ ống kính khi `escalate-to-build`, xây `tdq memory` + khóa `resolve_memory_home()` |
| `hooks/rust/tdq-dispatch/src/cli/{doc_lint_cmd,plan_cmd,config_cmd,doc_cmd}.rs`, `scripts/{doc_lint,tdq_plan_scaffold,tdq_config,tdq_doc_server,tdq_archify}.py`, `tdq-config.json` | `LSP` + `Grep` | Hub #2 & #5: Nâng cấp `R10/R14/R16/R18/R19` đa miền, cài `R20-6` theo Archetype & đối chiếu `1-1` `§1c#M<k>`, thêm `--type hologram` (manifest 3 phần), bổ sung đường dẫn Tailscale macOS & `.csv/.tsv/.webp` |
| `skills/tdq-deep/references/{soul,product-discovery,expert-personas,analyze-research,interview,governance-addons}.md`, `skills/{tdq-deep,tdq-spec,tdq-plan,tdq-qc-report}/**`, `agents/tdq-reviewer.md`, `plugins/tdq-workflow-agy/{rules,skills,agents}/**`, `docs/{kien-truc.md,tdq/models/registry/**}` | `Read` + `Grep` | Cập nhật `soul.md` Hai Chiếc Mũ (đã được user duyệt), `AGENTS.md <= 2,468 B`, 2 sổ tay nạp lười `<= 2,800` tok, khóa 3 bản `token-budget.json`, bump `2.5.0` & `tdq archify sync-master` |

- Thiết kế đã chốt: Triển khai theo kiến trúc hợp nhất tại `docs/tdq/reports/2026-12-11-0022-tdq-jarvis-multidomain-v25.md` và `docs/tdq/artifacts/2026-12-11-0022-tdq-jarvis-multidomain-v25/j5-redteam-critic.md`.

### Năng lực dùng được
| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `swarm_pane` | `builtin` | DÙNG | Quản lý `.system_generated/swarm/plan.json` cho Swarm UI Overview xuyên suốt các pha |
| `generative_ui` | `builtin` | DÙNG | Chuẩn đối chiếu & kiểm thử thực tế bề mặt inline `<agent-embed>` của kiến trúc Dual-Surface Hologram ở pha QC (`S2`/`S3`) |
| `tdq-deep` | `plugin:tdq-workflow-agy` | NỀN | Điều phối vòng đời `build` Deep Path & Swarm |
| `tdq-spec` | `plugin:tdq-workflow-agy` | NỀN | Khảo sát `R14`, soạn Spec & xuất Archify BA Preview |
| `tdq-plan` | `plugin:tdq-workflow-agy` | NỀN | Chia đợt Ready-Queue, gán quyền lệnh bảo vệ & benchmark Plan |
| `tdq-qc-report` | `plugin:tdq-workflow-agy` | NỀN | Thực thi QC mức `ultra`, `tdq archify sync-master` & báo cáo 4 phần |
| `tdq-setup` | `plugin:tdq-workflow-agy` | DÙNG | Xác thực cài đặt user-level `v2.5.0` trên Mac `arm64` và `ubuntu@100.87.73.108` |
| Đã xét `21` skill khác | `builtin` / `plugin` | KHÔNG | `khác lĩnh vực` |

### Phạm vi đã chốt
- **Mặt CHỌN:** Triển khai trọn gói E2E cả 3 đợt `P0 + P1 + P2` lên `v2.5.0` (sửa bẫy đóng gói/hooks, thuật toán định tuyến tiếng Việt `2+m`, 12 gói chuyên gia ASCII `schema_version: 2` + `custom-persona`, tầng `JARVIS Working Memory` 2 cấp, `Dual-Surface Hologram`, `doc_lint` `R10–R20-6` & 13 cổng QC đa miền, cập nhật `soul.md` Hai Chiếc Mũ, đồng bộ Master Registry, biên dịch & cài đặt xác thực user-level trên Mac `arm64` và `ubuntu@100.87.73.108`).
- **Mặt LOẠI:** Không tự động đẩy mã nguồn lên máy chủ Git từ xa trước khi người dùng xác nhận ở cổng bàn giao cuối cùng; không bật kênh công khai ra Internet cho máy chủ xem trước nội bộ.
- **Bối cảnh:** Hệ thống CLI + Hook Rust/Python đa nền tảng (`macOS arm64`, `Linux x86_64` tại `ubuntu@100.87.73.108`, tương thích Windows), ngân sách cứng `AGENTS.md <= 2,500 B` / `R13 <= 3,500` tokens, độ trễ hook `< 15 ms`, giai đoạn sản phẩm đang chạy thực tế (`live users` trên 2 máy).
- **Mức đầu tư suy ra:** `đầy đủ` — vì thay đổi chạm cả 5 nút `Hub` trung tâm trong `docs/kien-truc.md`, tệp gốc `soul.md`, cổng bảo vệ thực thi và bản cài đặt user-level trên 2 máy (`muc_qc=ultra`).

### Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Đã hoàn tất nghiên cứu web & kiểm toán sâu ở 2 request liền kề `2026-12-10-2348` và `2026-12-11-0022` |
| Interview | CÓ | Đã chốt 4 quyết định triển khai cốt lõi (`P0+P1+P2`, duyệt đổi `soul.md`, cài Mac + Ubuntu, `muc_qc=ultra`) |
| QC độc lập (agent) | CÓ | `muc_qc=ultra` bắt buộc chạy kiểm thử thực chiến `S1`–`S6`, `tdq-qc-tester` và `tdq-reviewer` Red-Team |

## Hỏi đáp
- **Round 1 (`2026-12-11T01:41+07:00`, `ask_question`):**
  - Quy mô triển khai (`Q1`): `(Recommended) Triển khai trọn gói cả 3 đợt P0 + P1 + P2 lên bản hoàn chỉnh v2.5.0 trong request này (dọn bẫy đóng gói/hook, 12+1 chuyên gia, Working Memory, Dual-Surface Hologram, 13 cổng QC đa miền, đồng bộ Master Registry & nâng version 2.5.0)`.
  - Duyệt cập nhật `soul.md` (`Q2`): `(Recommended) Đồng ý cập nhật điều khoản TDQ:GON trong tệp gốc soul.md sang cơ chế Hai Chiếc Mũ (tư vấn mở rộng 360 độ ở pha phân tích/đặc tả, chỉ siết tối giản Build Less Than Asked khi lập kế hoạch & viết code)`.
  - Đích biên dịch & cài đặt (`Q3`): `(Recommended) Cài & xác thực user-level v2.5.0 trên cả máy Mac này (arm64) LẪN máy chủ Ubuntu (ubuntu@100.87.73.108, biên dịch binary Linux x86_64) ngay trong pha triển khai/QC; việc push GitHub chờ bạn chốt ở cổng commit cuối`.
  - Mức QC (`Q4`): `(Recommended) ultra — Chạy trọn bộ unit/parity test Rust + Python + smoke-e2e + chạy kiểm thử thực tế 6 kịch bản đa miền (Code/IoT, Data/Quant, Design, Research, Security Pivot, L0) + kiểm định độc lập bởi tdq-qc-tester & tdq-reviewer Red-Team`.
  - Swarm opt-in: Người dùng chỉ định trực tiếp trong yêu cầu (`"Commit và mở request deep swarm triển khai v2.5"`).
