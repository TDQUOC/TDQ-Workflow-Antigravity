# PLAN — Triển khai Toàn diện Kiến trúc Đa Miền TDQ-JARVIS (v2.5.0)

Ngày: 2026-12-11 · Spec: ../spec/2026-12-11-0127-tdq-jarvis-v25-build.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: subagent — Đội hình Swarm song song 5 nhánh độc lập ở đợt đầu theo chỉ định của người dùng; `tdq bench simulate --swarm-hooks` chọn đội (`100.0` phút so với `250.0` phút luồng đơn, nhanh hơn `150.0` phút) (MẶC ĐỊNH lúc duyệt nếu user không đổi)
Trạng thái plan: HOÀN THÀNH

> **Tóm tắt dễ hiểu:** Kế hoạch chia mười một hạng mục thành bốn đợt với ranh giới tệp tách biệt hoàn toàn để năm nhánh làm việc song song không đụng nhau. Đợt đầu xây mười hai gói chuyên gia, trí nhớ liên phiên, bộ kiểm văn bản đa miền, giao diện hai bề mặt và dọn bẫy đóng gói. Hai đợt tiếp nối lõi bảo vệ, cập nhật luật gốc và nâng phiên bản đồng bộ. Đợt cuối kiểm thử thực chiến sáu kịch bản và kiểm định độc lập mức cao nhất.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- P1 — Đợt 1 Hợp đồng Độc lập 5 Nhánh Song song (Domain, Memory, Lint, Hologram, Build)
- P2 — Đợt 2 Nối Cổng Bảo vệ Rust, Giao thức Hai Mũ & Máy Trạng thái
- P3 — Đợt 3 Luật Gốc, Sổ tay Kỹ năng, Đồng bộ 6 Bề mặt & Phát hành v2.5.0
- Cụm song song
- Luật file nóng
- P4 — Log, Kiểm thử Thực chiến 6 Kịch bản & Kiểm định Độc lập (ultra)
- Quyền lệnh bảo vệ
- Definition of Done

## Phân bổ Model & Effort
> User được đổi `model` / `effort` lúc duyệt (`gemini-4-hydrogen-xhigh` bắt buộc cho mọi worker thực thi chính của Swarm theo quy tắc toàn cục; tác giả song song bắt buộc dùng `Workspace: branch`).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` (`P1–P2`) | Swarm Workers (tác giả nhánh song song) | `gemini-4-hydrogen-xhigh` | `xhigh` | Bắt buộc theo quy tắc người dùng; `Workspace: branch`, `0` trùng tệp |
| `implement` (`P3`) | Integrator / Coordinator | `inherit` | `high` | Gộp nhánh theo đợt, đồng bộ 6 bề mặt, biên dịch binary & khóa token |
| `qc` (`P4`, `ultra`) | Verifier & Red-Team độc lập | `gemini-4-hydrogen-xhigh` | `xhigh` | Đọc thuần (`Workspace: inherit`), kiểm chứng `Q1–Q8` và soi lỗi chéo |
| `report` | Coordinator | `inherit` | `high` | Xuất báo cáo 4 phần + Archify HTML qua Tailscale HTTPS `200` |

## Quy tắc thi hành (áp cho mọi task)
1. Đúng thứ tự phụ thuộc `Cần:`; tick `[~]` đang làm · `[>]` giao Swarm worker (`Workspace: branch`) · `[x]` xong ngay sau test đỏ → code → test xanh; sửa nguồn Python trong `plugins/tdq-workflow-agy/scripts/` trước rồi đồng bộ sang `scripts/` ở `T3.2`.
2. Chạy kiểm thử đích mỗi task với `PYTHONDONTWRITEBYTECODE=1` và `python3 -B -X utf8`; không sót `.pyc`; cô lập `TDQ_PROJECT_DIR=<tmp>` và `TDQ_MEMORY_DIR=<tmp>` cho mọi test chạm state/memory; QC FAIL thêm `- [ ] **QCn.1**` (tối đa 3 vòng), không tự commit/push.
3. `T3.2` bắt buộc đăng ký `tdq_memory.py` vào Master Registry và chạy `tdq archify sync-master` đạt `status=current`, `0 coverage_gaps`, `0 spine_errors` trước QC PASS.

## Thiết kế Trước vs Sau
| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Định tuyến và gán vai trò | Tám gói cũ chia vụn âm tiết tiếng Việt khiến tám trên mười câu mẫu bị trượt, thiếu cơ chế gán vai động | Mười hai gói chuyên gia chuẩn cộng bộ tổng hợp vai trò động, khớp trọn mười trên mười câu mẫu dưới mười lăm phần nghìn giây |
| Cổng bảo vệ và giao diện trực quan | Chặn tác nhân phụ viết kịch bản dữ liệu, chặn khung tương tác hội thoại và làm mất vai trò chuyên gia khi chuyển sang vá mã | Mở khóa có kiểm soát vùng tạo tác và khung hội thoại, giữ nguyên ống kính chuyên gia khi vá mã và xuất giao diện hai bề mặt |
| Trí nhớ liên phiên và kiểm định | Chưa có bộ nhớ cá nhân hóa, bộ kiểm văn bản báo lỗi nhầm trên số liệu và năm bẫy đóng gói cản trở nâng cấp | Trí nhớ hai tầng tự lọc bí mật tốn không byte lúc nghỉ, mười ba hồ sơ nghiệm thu đa miền và bản cài hai chấm năm chấm không đồng bộ |

*Đối chiếu sơ đồ kiến trúc:* Tham chiếu [2026-12-11-0127-tdq-jarvis-v25-build-preview.html](../spec/2026-12-11-0127-tdq-jarvis-v25-build-preview.html) và manifest `current` của Spec.

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Ngôn ngữ: English comments/CLI · UTF-8 LF · `TDQ_LOG=0` tắt sạch stderr · hàm `<= 50` dòng (`cyc <= 10`, `cog <= 15`) · mốc kích hoạt `R20_JARVIS_MOC = "2026-12-11-0127"`.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `domain_engine_v2_12packs` (`score_domain_pack`, `resolve_domain_alias`, `extract_persona_latch`, `synthesize`) | `plugins/tdq-workflow-agy/scripts/tdq_domains.py` & `hooks/rust/tdq-dispatch/src/cli/scanners.rs` (`T1.1`) | `T2.1`, `T2.2`, `T3.1`, `T3.2`, `T4.1` |
| `jarvis_working_memory_core` (`resolve_memory_home`, `tdq_memory.py`, `memory` config) | `plugins/tdq-workflow-agy/scripts/tdq_memory.py` & `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs` (`T1.2`) | `T2.1`, `T2.2`, `T3.1`, `T3.2`, `T4.1` |
| `multidomain_doc_lint_r20` (`R10/R14/R16/R18/R19`, `R20-1..6`, `--check-all` `§1c#Mk`) | `hooks/rust/tdq-dispatch/src/cli/{doc_lint_cmd,plan_cmd}.rs` & `plugins/tdq-workflow-agy/scripts/doc_lint.py` (`T1.3`) | `T2.2`, `T3.1`, `T3.2`, `T4.1` |
| `dual_surface_hologram_and_tailscale` (`--type hologram`, macOS Tailscale, `.csv/.tsv/.webp`) | `plugins/tdq-workflow-agy/scripts/{tdq_archify,tdq_doc_server}.py` & `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs` (`T1.4`) | `T3.1`, `T3.2`, `T4.1`, `T4.2` |
| `clean_build_pipeline_v25` (`build_agy_plugin.py`, `tools/patches/*`, CI domain globs) | `tools/build_agy_plugin.py` & `tools/patches/{cli_fixes_a,common_utils,skills_and_agents}.py` (`T1.5`) | `T3.1`, `T3.2`, `T4.2` |
| `rust_hooks_twohat_and_unlocks` (`EMBEDDED_DOMAIN_PACKS`, `to_claude_json` merge, `is_agy_brain_artifact_target`) | `hooks/rust/tdq-dispatch/src/{protocol,storage,command_parser,events/pre_tool_use,events/session_start}.rs` (`T2.1`) | `T3.1`, `T3.2`, `T4.1`, `T4.2` |
| `cli_state_finish_v25` (`tdq memory` passthrough, lens-preserving `escalate-to-build`, artifact-safe `finish`) | `hooks/rust/tdq-dispatch/src/cli/{mod,passthrough,state_cmd,finish_cmd}.rs` & `plugins/tdq-workflow-agy/scripts/{tdq_state,tdq_finish}.py` (`T2.2`) | `T3.1`, `T3.2`, `T4.1`, `T4.2` |
| `jarvis_rules_and_skills_v25` (Two-Hat `soul.md`, `AGENTS.md <= 2,468 B`, `product-discovery.md`, `expert-personas.md`, 13 `QC`) | `skills/tdq-deep/references/soul.md` & `plugins/tdq-workflow-agy/rules/AGENTS.md` & `tools/patches/agy_manifests.py` (`T3.1`) | `T3.2`, `T4.1`, `T4.2` |
| `v250_release_synced_and_installed` (19 version spots, 6-surface sync, 3 token locks, Master Registry, user-level install) | `hooks/rust/tdq-dispatch/Cargo.toml` & `docs/tdq/models/registry/index.json` (`T3.2`) | `T4.1`, `T4.2` |

## P1 — Đợt 1 Hợp đồng Độc lập 5 Nhánh Song song (Domain, Memory, Lint, Hologram, Build)

- [x] **T1.1** (e25m) Nâng cấp Domain Engine v2, 12 gói ASCII `schema_version: 2`, alias `research-rca`, chấm điểm `2+m` không chồng lấn & `tdq domains synthesize` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked scanners -q && TDQ_RUST_CLI=0 PYTHONDONTWRITEBYTECODE=1 uv run --offline --no-project --with pytest python3 -B -X utf8 -m pytest tests/test_tdq_domains.py -q`
  - Req: `Spec §2 #2, §3c #1, §6 Q3` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ 11 khóa bắt buộc v1, alias `default_muc_qc="standard"` trong override cũ và tương thích ngược `research-rca`
  - Chạm: `scripts/defaults/domains/*.json`, `plugins/tdq-workflow-agy/scripts/defaults/domains/*.json`, `plugins/tdq-workflow-agy/scripts/tdq_domains.py`, `plugins/tdq-workflow-agy/scripts/skill_router.py`, `hooks/rust/tdq-dispatch/src/cli/scanners.rs`, `tests/test_tdq_domains.py`, `tests/test_rust_parity_mcp_budget.py`
  - Cần: Không
  - Giao tiếp: Consumes: `raw VI/EN prompt & domain pack JSONs` | Produces: `domain_engine_v2_12packs`
  - Neo & Công cụ: `Write` 12 tệp JSON trong `plugins/tdq-workflow-agy/scripts/defaults/domains/` + `scripts/defaults/domains/`, `Edit` trên `plugins/tdq-workflow-agy/scripts/tdq_domains.py` tại `_score_pack()`, `load_domain_packs()`, và `hooks/rust/tdq-dispatch/src/cli/scanners.rs` tại `select_domain_route()`, `run_domains_route()`
  - Trước → Sau: 8 gói v1 lỗi thời, `unmatched_pt` làm rò âm tiết tiếng Việt (`2/10` benchmark) → 12 gói ASCII v2 + alias `research-rca -> deep-research`, chấm cụm từ dài nhất không chồng lấn `2+m` + `secondary_lenses` rời nhau (`10/10` benchmark), `extract_persona_latch` cắt lát 24 ký tự tiền tố (không dùng lookbehind) và `tdq domains synthesize --role`
  - Tiêu chí chấp nhận (EARS): KHI chạy định tuyến trên 10 câu mẫu đa miền hoặc gọi `--explicit research-rca`, HỆ THỐNG PHẢI khớp `10/10` miền kỳ vọng, trả điểm số giống hệt giữa Rust và Python và phân giải về `deep-research`
  - Logic cốt lõi: Bỏ hoàn toàn `unmatched_pt`; duyệt cụm từ giảm dần theo số từ `m`, đánh dấu `used_idx` cộng `2+m`, từ đơn ngoài `used_idx` cộng `1`; giữ tie-break về `code-build` khi `top < 4` cho test cũ `"investigate bug"`/`"quantum"`
  - Ca góc hiểm & Assert: Mẫu gán vai nằm trong code fence hoặc đứng sau `"đừng đóng vai"` bị bỏ qua; `assert accuracy == 10 and rs_scores == py_scores`

- [x] **T1.2** (e25m) Xây dựng tầng `JARVIS Working Memory` 2 cấp (`tdq_memory.py`) kèm bộ lọc Secret/PII an toàn với slug & schema cấu hình `memory` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked config_cmd -q && PYTHONDONTWRITEBYTECODE=1 uv run --offline --no-project --with pytest python3 -B -X utf8 -m pytest tests/test_tdq_memory.py -q`
  - Req: `Spec §2 #4, §3c #3, §6 Q6` · Ngoài phạm vi: `GIỮ NGUYÊN` `SessionStart --silent-on-idle` xuất `{}` và không ghi vào `~/.gemini` thật khi `TDQ_KHONG_CHAM_MAY=1`
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_memory.py`, `plugins/tdq-workflow-agy/scripts/tdq_config.py`, `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs`, `tdq-config.json`, `plugins/tdq-workflow-agy/tdq-config.json`, `tests/test_tdq_memory.py`
  - Cần: Không
  - Giao tiếp: Consumes: `TDQ_MEMORY_DIR / project root & config.json` | Produces: `jarvis_working_memory_core`
  - Neo & Công cụ: `Write` `plugins/tdq-workflow-agy/scripts/tdq_memory.py` và `tests/test_tdq_memory.py`, `Edit` trên `plugins/tdq-workflow-agy/scripts/tdq_config.py` và `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs` tại `default_config_value()`
  - Trước → Sau: Chưa có bộ nhớ liên phiên cá nhân/dự án có lọc bí mật và nén dung lượng → `tdq_memory.py` hỗ trợ `show|remember|forget|compact` cho `user-profile.json` (`<= 24` mục, `0600`) và `project-memory.json` (`<= 30` mục, `<= 2,600 B`), ghi nguyên tử `tempfile + os.replace`
  - Tiêu chí chấp nhận (EARS): KHI gọi `remember` chứa API key/JWT/email/SĐT quốc tế hoặc mã slug `2026-12-11-0022`, HỆ THỐNG PHẢI che sạch thông tin nhạy cảm (từ chối ghi nếu `> 60%` bị che hoặc dính prompt-injection) nhưng giữ nguyên vẹn slug TDQ
  - Logic cốt lõi: `resolve_memory_home()` tôn trọng `TDQ_MEMORY_DIR` và `TDQ_KHONG_CHAM_MAY=1`; regex SĐT bắt buộc có đầu số `+\d{1,3}` hoặc nhãn `phone|tel|sdt|mobile`; điểm nén suy giảm theo tuổi 30 ngày + `use_count` + `pinned`
  - Ca góc hiểm & Assert: Tệp JSON hỏng không làm crash `show --digest` và `TDQ_LOG=0` tắt sạch stderr; `assert "2026-12-11-0022" in entry["summary"] and "sk-live" not in raw_disk`

- [x] **T1.3** (e25m) Nâng cấp `doc_lint` đa miền (`R10/R14/R16/R18/R19`), cổng `R20-1..6` theo Archetype `A1..A4` và đối chiếu `1-1` `§1c#M<k>` trong Plan — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked doc_lint plan_cmd -q && TDQ_RUST_CLI=0 PYTHONDONTWRITEBYTECODE=1 uv run --offline --no-project --with pytest python3 -B -X utf8 -m pytest tests/test_doc_lint_r20_multidomain.py tests/test_rust_parity_doc_lint.py -q`
  - Req: `Spec §2 #5, §3c #4, §6 Q4, Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` 100% kết quả xanh cho toàn bộ Spec/Plan/Report lịch sử trước mốc `R20_JARVIS_MOC = "2026-12-11-0127"`
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs`, `plugins/tdq-workflow-agy/scripts/doc_lint.py`, `plugins/tdq-workflow-agy/scripts/tdq_plan_scaffold.py`, `tests/test_doc_lint_r20_multidomain.py`
  - Cần: Không
  - Giao tiếp: Consumes: `spec, plan & report markdown lines` | Produces: `multidomain_doc_lint_r20`
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs`, `plugins/tdq-workflow-agy/scripts/doc_lint.py`, `plugins/tdq-workflow-agy/scripts/tdq_plan_scaffold.py`, `Write` `tests/test_doc_lint_r20_multidomain.py`
  - Trước → Sau: `R16` bắt nhầm `CVSS:9.8`/`N:5000`, `R18` bắt nhầm `p_value(0.03)` và quét tràn qua `Phương pháp kiểm chứng`, `R19` ép dòng `Interview` cứng nhắc, thiếu `R20-6` → sửa đồng bộ Rust↔Python, thêm `R20-1..6` kiểm bảng `§1c` theo Archetype `A1..A4` cho phần mềm (`>= 3` dòng, `<= 40% N/A`, `>= 1` dòng an toàn/khôi phục lõi) và kiểm `1-1` `§1c#M<k>` ở `--pair`/`--check-all`
  - Tiêu chí chấp nhận (EARS): KHI lint báo cáo có `CVSS:9.8`, `p_value(0.03)` hoặc Spec `build` phần mềm khai giả `A5 internal-refactor` dù chạm `UI/API/AUTH`, HỆ THỐNG PHẢI cho qua ký hiệu hợp lệ và bắt lỗi `R20` giống hệt trên cả Rust và Python
  - Logic cốt lõi: Neo regex `:line` của `R16` vào đuôi tệp thực; mở rộng `meta_re` & điểm dừng Zone-1 của `R18`; chỉ kích hoạt `R20` trên slug `> R20_JARVIS_MOC` khi `Work kind: build` thuộc miền phần mềm và có bảng `§1c`
  - Ca góc hiểm & Assert: Spec `A2 realtime-control` có dòng Watchdog/E-Stop đạt PASS mà không bị đòi CRUDL; `assert py_violations == rs_violations`

- [x] **T1.4** (e25m) Triển khai `Dual-Surface Hologram` (`tdq archify render --type hologram` kèm manifest 3 phần) & hỗ trợ Tailscale macOS / `.csv` trong Doc Server — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked doc_cmd -q && PYTHONDONTWRITEBYTECODE=1 uv run --offline --no-project --with pytest python3 -B -X utf8 -m pytest tests/test_hologram_and_doc_server.py -q`
  - Req: `Spec §2 #6, §3b generative_ui, §3c #4, §6 Q7` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ hành vi `--type drilldown` và kiểm tra 3 phần `archify_status.rs:789`
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_archify.py`, `plugins/tdq-workflow-agy/scripts/tdq_doc_server.py`, `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs`, `tests/test_hologram_and_doc_server.py`
  - Cần: Không
  - Giao tiếp: Consumes: `hologram-data.json & Tailscale serve status` | Produces: `dual_surface_hologram_and_tailscale`
  - Neo & Công cụ: `Edit` trên `plugins/tdq-workflow-agy/scripts/tdq_archify.py`, `plugins/tdq-workflow-agy/scripts/tdq_doc_server.py`, `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs`, `Write` `tests/test_hologram_and_doc_server.py`
  - Trước → Sau: Chưa có `--type hologram`, `tdq_doc_server.py` thiếu đường dẫn `/Applications/Tailscale.app/Contents/MacOS/Tailscale` và trả `403` trên `.csv`/`.tsv` → thêm `--type hologram` xuất HTML độc lập `:where(:root)` Sáng/Tối + viewport `360px` + dữ liệu JSON nhúng an toàn + manifest 3 phần (`document`, `candidate`, `artifact`) + trình tạo/kiểm widget inline `<agent-embed>`, mở `.csv/.tsv/.webp` và tự nhận diện Tailscale macOS
  - Tiêu chí chấp nhận (EARS): KHI render `--type hologram` từ `hologram-data.json` và chạy `tdq archify verify`, HỆ THỐNG PHẢI trả `status="current"`, widget inline không chứa `:root`, còn HTML độc lập có đủ cầu nối `:where(:root)` Sáng/Tối
  - Logic cốt lõi: Thoát `<` thành `\u003c` khi nhúng JSON vào `<script id="tdq-hologram-data">`; tái dùng bộ phát manifest 3 phần của Archify để `archify_status.rs` xác thực `O(1)` không cần hack parser
  - Ca góc hiểm & Assert: Máy không cài Tailscale vẫn trả URL LAN/loopback bình thường không lỗi; `assert verify["status"] == "current" and ":root" not in inline_widget`
  - Dùng: `generative_ui`
  - Để: Áp đúng quy chuẩn CSP gstatic Tailwind, biến màu `--card`/`--foreground`/`--chart-1..6`, cấm `:root` trên widget inline `<= 450px` và thiết kế cầu nối `:where(:root)` cho bản độc lập
  - Ra: `plugins/tdq-workflow-agy/scripts/tdq_archify.py` và `tests/test_hologram_and_doc_server.py`
  - Kiểm: `PYTHONDONTWRITEBYTECODE=1 uv run --offline --no-project --with pytest python3 -B -X utf8 -m pytest tests/test_hologram_and_doc_server.py -q`
  - Không dùng cho: Nhúng CDN ngoài danh mục cho phép hoặc bỏ qua chứng thực manifest 3 phần của báo cáo TDQ

- [x] **T1.5** (e20m) Vá dứt điểm 5 bẫy đóng gói trong `tools/build_agy_plugin.py`, `tools/patches/*` và bổ sung trigger `domains/**` cho CI — Test: `PYTHONDONTWRITEBYTECODE=1 uv run --offline --no-project --with pytest python3 -B -X utf8 -m pytest tests/test_build_patches_v25.py -q`
  - Req: `Spec §2 #1, §5, §6 Q8` · Ngoài phạm vi: `GIỮ NGUYÊN` kiểm tra trần `< 24,000 B` và quét rò rỉ đường dẫn cá nhân trong `build_agy_plugin.py`
  - Chạm: `tools/build_agy_plugin.py`, `tools/patches/cli_fixes_a.py`, `tools/patches/common_utils.py`, `tools/patches/skills_and_agents.py`, `tools/patches/__init__.py`, `.github/workflows/build-rust-hooks.yml`, `tests/test_build_patches_v25.py`
  - Cần: Không
  - Giao tiếp: Consumes: `root skills, scripts, defaults/domains & .venv-tokens` | Produces: `clean_build_pipeline_v25`
  - Neo & Công cụ: `Edit` trên `tools/build_agy_plugin.py` (L537, L588), `tools/patches/cli_fixes_a.py` (L544), `tools/patches/common_utils.py` (`ensure_utf8_import`), `tools/patches/skills_and_agents.py` (`relock_token_budget`, `AGENT_FRONTMATTERS`), `.github/workflows/build-rust-hooks.yml`, `Write` `tests/test_build_patches_v25.py`
  - Trước → Sau: `build_agy_plugin.py` gãy vì `tdq_codex_mcp.py`/`hooks/scripts/` không tồn tại, chèn `tdq-checkportable` thừa, `ensure_utf8_import` chèn trước `from __future__`, hardcode đường dẫn Windows `.venv-tokens` và thiếu `defaults/domains/*.json` → thêm guard tồn tại tệp, tôn trọng `from __future__`, tự tìm `<ROOT>/.venv-tokens/bin/python`, sao chép đủ 12 gói domain vào stage và thêm `scripts/defaults/domains/**` vào CI workflow
  - Tiêu chí chấp nhận (EARS): KHI chạy `ensure_utf8_import` trên tệp có `from __future__ import annotations` hoặc kiểm tra cấu hình stage đóng gói, HỆ THỐNG PHẢI biên dịch `compile()` thành công và giữ đủ 12 tệp JSON domain
  - Logic cốt lõi: Duyệt qua mọi dòng `from __future__` (kể cả ngoặc nhiều dòng) trước khi chèn `import utf8_io`; đồng bộ 3 bản `token-budget.json` thay vì ghi nhầm vào `plugins/.../docs/`
  - Ca góc hiểm & Assert: `tdq-reviewer.md` trong `AGENT_FRONTMATTERS` giữ nguyên khóa chỉ-đọc không có công cụ ghi/chạy lệnh; `assert compile(patched_src, "<test>", "exec") is not None`

**Xong P1 khi**: `T1.1`–`T1.5` đều tick `[x]`, toàn bộ bài test đơn vị Rust & Python của 5 nhánh đều PASS với `0` xung đột tệp.

## P2 — Đợt 2 Nối Cổng Bảo vệ Rust, Giao thức Hai Mũ & Máy Trạng thái

- [x] **T2.1** (e30m) Nhúng 12 gói vào `EMBEDDED_DOMAIN_PACKS` (`OnceLock`), mở khóa `<brain>/` & `artifacts/<slug>/`, gộp `protocol.rs` `inject_steps + overwrite`, nối `Two-Hat + Lens` & khóa `resolve_memory_home()` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked protocol session_start pre_tool_use command_parser -q`
  - Req: `Spec §2 #3, #4, §3b swarm_pane, §3c #2, #3, §6 Q4, Q6` · Ngoài phạm vi: `GIỮ NGUYÊN` khóa fail-closed `src/` khi `escalate_on_code_edit=true` (`test_tdq_domains.py:431`) và `SessionStart --silent-on-idle` trả `{}` khi `idle`
  - Chạm: `hooks/rust/tdq-dispatch/src/protocol.rs`, `hooks/rust/tdq-dispatch/src/storage.rs`, `hooks/rust/tdq-dispatch/src/command_parser.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `hooks/rust/tdq-dispatch/src/events/session_start.rs`
  - Cần: `T1.1`, `T1.2`
  - Giao tiếp: Consumes: `domain_engine_v2_12packs`, `jarvis_working_memory_core` | Produces: `rust_hooks_twohat_and_unlocks`
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/src/protocol.rs` (`to_claude_json`), `hooks/rust/tdq-dispatch/src/storage.rs` (`TdqState`, `TurnMeta`), `hooks/rust/tdq-dispatch/src/command_parser.rs` (`mutates_outside_docs_any_from_cleaned`), `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` (`handle_edit_guard_v2`, `is_swarm_plan_json_target`, `is_investigation_artifact_target`, `is_protected_state_norm`), `hooks/rust/tdq-dispatch/src/events/session_start.rs` (`handle_session_start`)
  - Trước → Sau: Chỉ nhúng 8 gói chưa cache, chặn `<brain>/*.html` và subagent `.py/.sql/.html` trong `artifacts/`, chặn `cd docs/... > out`, rơi `overwrite` khi có `inject_steps` và chưa khóa `memory/*.json` → nhúng 12 gói cache `OnceLock` + alias `research-rca` + chặn giả mạo `workspace/scripts/defaults/domains/`, mở `is_agy_brain_artifact_target` và `artifacts/<active_slug>/`, chuẩn hóa `cd`/abs-path, gộp `inject_steps + overwrite`, nối chốt `TurnMeta` `TDQ:CONSULT|TDQ:GON + Lens` nhường RTK và khóa ghi trực tiếp tệp Working Memory
  - Tiêu chí chấp nhận (EARS): KHI leader ghi `<brain>/<conv-id>/widget.html` hoặc subagent ghi `docs/tdq/artifacts/<active_slug>/analyze.py` hoặc hook vừa có `inject_steps` vừa có `overwrite`, HỆ THỐNG PHẢI cho phép an toàn và giữ cả `additionalContext` lẫn `updatedInput` trong JSON đầu ra, đồng thời từ chối ghi trực tiếp `project-memory.json` và `src/`
  - Logic cốt lõi: `is_agy_brain_artifact_target` kiểm canonical ancestor chống `..`/symlink, chỉ cho leader ghi `*.{md,html,json,svg,png}`, `scratch/*` và `.system_generated/swarm/plan.json` (cấm mã thực thi `.py/.sh/.rs/.js` ngoài workspace); sửa gợi ý `pre_tool_use.rs:923` sang `tdq state escalate-to-build` đa nền tảng
  - Ca góc hiểm & Assert: Ghi sang `docs/tdq/artifacts/<other_slug>/x.py` hoặc `<brain>/<conv-id>/.system_generated/logs/x.jsonl` bị chặn cứng; `assert out["hookSpecificOutput"]["updatedInput"].is_object() and out["hookSpecificOutput"]["additionalContext"].is_string()`
  - Dùng: `swarm_pane`
  - Để: Giữ đúng hợp đồng đường dẫn `.system_generated/swarm/plan.json` bên trong `is_agy_brain_artifact_target` và cập nhật bảng điều phối Swarm của phiên build này
  - Ra: `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` và `.system_generated/swarm/plan.json`
  - Kiểm: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked pre_tool_use -q`
  - Không dùng cho: Mở quyền ghi bất kỳ tệp nào khác bên trong `.system_generated/**` ngoài `swarm/plan.json`

- [x] **T2.2** (e25m) Nối CLI `tdq memory`, `escalate-to-build` `O(1)` giữ `active_persona`/`secondary_lenses`, nạp lười `[TDQ:MEM]`, thu hoạch `finish` đã chốt & miễn `artifacts/` khỏi kiểm mã sản phẩm — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked state_cmd finish_cmd -q && TDQ_RUST_CLI=0 PYTHONDONTWRITEBYTECODE=1 uv run --offline --no-project --with pytest python3 -B -X utf8 -m pytest tests/test_state_jarvis_v25.py tests/test_state.py -q`
  - Req: `Spec §2 #3, #4, §3c #3, §6 Q4, Q5, Q6` · Ngoài phạm vi: `GIỮ NGUYÊN` `schema_version: 6` của `state.json` và `domain_id == "code-build"` sau `escalate-to-build` (`test_state.py:1051`)
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/mod.rs`, `hooks/rust/tdq-dispatch/src/cli/passthrough.rs`, `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/finish_cmd.rs`, `plugins/tdq-workflow-agy/scripts/tdq_state.py`, `plugins/tdq-workflow-agy/scripts/tdq_finish.py`, `tests/test_state_jarvis_v25.py`
  - Cần: `T1.1`, `T1.2`, `T1.3`
  - Giao tiếp: Consumes: `domain_engine_v2_12packs`, `jarvis_working_memory_core`, `multidomain_doc_lint_r20` | Produces: `cli_state_finish_v25`
  - Neo & Công cụ: `Edit` trên `cli/passthrough.rs` & `cli/mod.rs` (`"memory"`), `cli/state_cmd.rs` & `tdq_state.py` (`cmd_init --domain/--persona`, `validate_set_field`, `cmd_escalate_to_build`, `verify_report_sections`, `dir_has_lsp_source_files`), `cli/finish_cmd.rs` & `tdq_finish.py` (`is_diagnostic_artifact_path`, `step_memory`), `Write` `tests/test_state_jarvis_v25.py`
  - Trước → Sau: Chưa có `tdq memory`, `escalate-to-build` thoát mã `20` và xóa sạch vai trò `security`, `finish_cmd.rs` tính nhầm `artifacts/*.py` là code sản phẩm, `verify_report_sections` từ chối tiêu đề kiểm chứng đa miền → chạy `escalate-to-build` `O(1)` trong Rust giữ `active_persona` + `secondary_lenses` + `origin_domain_id` (reset cả `quick_approved` ở `lane=quick`), in `[TDQ:MEM]` `<= 400` ký tự khi `init`/`analyze`, thu hoạch quyết định đã chốt ở `finish --phase report|idle` (bỏ qua `[Disputed]`) và miễn `docs/tdq/artifacts/` khỏi kiểm mã sản phẩm
  - Tiêu chí chấp nhận (EARS): KHI chạy `escalate-to-build` từ miền `security` có ống kính phụ `custom:nd13`, HỆ THỐNG PHẢI đặt `domain_id="code-build"` nhưng bảo toàn `active_persona="security"` cùng `secondary_lenses` không rơi mã `20`
  - Logic cốt lõi: Chấp nhận tiêu đề đồng nghĩa `Phương pháp kiểm chứng / Kết quả kiểm chứng` trong `verify_report_sections` đồng bộ với `R18`; chỉ thu hoạch trí nhớ từ `state.json`, `brief` mục đã chốt và `kien-truc.md` mục đã chốt
  - Ca góc hiểm & Assert: Dự án không có `project-memory.json` in `0` dòng `[TDQ:MEM]`; `assert state["domain_id"] == "code-build" and "security" in lenses and rc != 20`

**Xong P2 khi**: `T2.1`–`T2.2` tick `[x]`, toàn bộ bộ kiểm thử `cargo test --locked` và `test_state*.py` đều PASS.

## P3 — Đợt 3 Luật Gốc, Sổ tay Kỹ năng, Đồng bộ 6 Bề mặt & Phát hành v2.5.0

- [x] **T3.1** (e25m) Cập nhật `soul.md` Hai Chiếc Mũ, `AGENTS.md <= 2,468 B`, biên soạn `product-discovery.md` & `expert-personas.md`, nâng cấp 5 `SKILL.md` và 13 hồ sơ `qc.md` — Test: `PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 scripts/i18n_check.py skills/ agents/ plugins/tdq-workflow-agy/rules/ && PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 scripts/doc_lint.py plugins/tdq-workflow-agy/rules/AGENTS.md skills/tdq-deep/references/soul.md`
  - Req: `Spec §2 #5, #7, §5, §6 Q1, Q2` · Ngoài phạm vi: `GIỮ NGUYÊN` nguyên văn cặp thẻ `<!-- luat-gon:bat-dau --> .. <!-- luat-gon:ket-thuc -->` cùng các tiêu đề `### ` bên trong `soul.md` và đủ `14/14` chuỗi kiểm thử CI của `AGENTS.md`
  - Chạm: `skills/tdq-deep/references/soul.md`, `skills/tdq-deep/references/product-discovery.md`, `skills/tdq-deep/references/expert-personas.md`, `skills/tdq-deep/references/analyze-research.md`, `skills/tdq-deep/references/interview.md`, `skills/tdq-deep/references/governance-addons.md`, `skills/tdq-deep/SKILL.md`, `skills/tdq-spec/SKILL.md`, `skills/tdq-spec/references/spec-template.md`, `skills/tdq-spec/references/archify-ba.md`, `skills/tdq-plan/SKILL.md`, `skills/tdq-plan/references/plan-template.md`, `skills/tdq-qc-report/SKILL.md`, `skills/tdq-qc-report/references/qc.md`, `skills/tdq-qc-report/references/report-template.md`, `skills/tdq-qc-report/references/presentation-standards.md`, `agents/tdq-reviewer.md`, `plugins/tdq-workflow-agy/agents/tdq-reviewer.md`, `plugins/tdq-workflow-agy/rules/AGENTS.md`, `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `tools/patches/agy_manifests.py`
  - Cần: `T1.3`, `T1.4`, `T1.5`, `T2.1`, `T2.2`
  - Giao tiếp: Consumes: `clean_build_pipeline_v25`, `rust_hooks_twohat_and_unlocks`, `cli_state_finish_v25`, `multidomain_doc_lint_r20`, `dual_surface_hologram_and_tailscale` | Produces: `jarvis_rules_and_skills_v25`
  - Neo & Công cụ: `Write` `product-discovery.md` & `expert-personas.md` (`<= 2,800` tok/tệp, tiếng Anh thuần), `Edit` `soul.md` (đặt luật `TDQ:CONSULT` phía trên thẻ `luat-gon:bat-dau` + chạy `doc_index.py`), `AGENTS.md` & `agy_manifests.py` (`<= 2,468 B`), cùng các `SKILL.md` (`<= 100` dòng) và `references/*.md`
  - Trước → Sau: `AGENTS.md` `2,484 B` thiếu điều phối 2 trục/đa miền, thiếu 2 sổ tay chuyên gia & khám phá sản phẩm, `qc.md` chỉ thiên về code → `AGENTS.md <= 2,468 B`, `soul.md` Hai Chiếc Mũ, đủ 2 sổ tay nạp lười `<= 2,800` tok và 13 hồ sơ `QC-CODE..QC-CUSTOM`
  - Tiêu chí chấp nhận (EARS): KHI đo dung lượng UTF-8 và chạy `i18n_check.py` + `doc_lint.py`, HỆ THỐNG PHẢI đạt `AGENTS.md <= 2,468 B`, Always-On `<= 5,000 B`, `0` từ `"swarm"` trong `AGENTS.md`, mỗi `SKILL.md <= 100` dòng và `0` lỗi ngôn ngữ
  - Logic cốt lõi: Không đặt tên tool cũ trong backtick; giữ phần chèn thêm vào `spec-template.md <= 430 B` và `plan-template.md <= 410 B` để không vượt trần `3,500` token
  - Ca góc hiểm & Assert: `session_start.rs` test đọc `soul.md` mới ở cả 3 mức `lite|full|ultra` đều thành công; `assert len(agents_md_bytes) <= 2468`

- [x] **T3.2** (e25m) Nâng phiên bản `2.5.0` đồng loạt 19 vị trí, đồng bộ 6 bề mặt, tạo `.venv-tokens` khóa 3 bản `token-budget.json`, biên dịch binary, `sync-master` & cài đặt user-level — Test: `PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 scripts/sync_plugin_scripts.py --check && diff -rq skills/ plugins/tdq-workflow-agy/skills/ && PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 scripts/token_budget.py --kiem && tdq archify status --json`
  - Req: `Spec §2 #1, #7, #8, §5, §6 Q2, Q8` · Ngoài phạm vi: `GIỮ NGUYÊN` các dòng lịch sử `CHANGELOG.md:5`, `docs/kien-truc.md:51` và không gọi `git push`
  - Chạm: `hooks/rust/tdq-dispatch/Cargo.toml`, `hooks/rust/tdq-dispatch/Cargo.lock`, `plugins/tdq-workflow-agy/scripts/tdq_rust_cli.py`, `scripts/*.py`, `plugins/tdq-workflow-agy/skills/**`, `plugins/tdq-workflow-agy/plugin.json`, `plugins/tdq-workflow-agy/manifest.json`, `plugins/tdq-workflow-agy/README.md`, `install.py`, `tools/install_agy_plugin.py`, `README.md`, `README-Antigravity.md`, `docs/kien-truc.md`, `CHANGELOG.md`, `docs/tdq/.tdq-phat-hanh.json`, `bin/tdq-dispatch-darwin-arm64`, `bin/tdq-dispatch.exe`, `plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64`, `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`, `docs/tdq/token-budget.json`, `scripts/defaults/token-budget.json`, `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`, `docs/tdq/models/registry/nodes/sys_working_memory.json`, `docs/tdq/models/registry/nodes/sys_config_domains.json`, `docs/tdq/models/registry/nodes/sys_skills_pack.json`, `docs/tdq/models/registry/nodes/sys_rules_core.json`, `docs/tdq/models/registry/index.json`, `docs/architecture/**`, `tests/test_agy_v2_budget.py`, `tests/test_install_agy_v2.py`
  - Cần: `T3.1`
  - Giao tiếp: Consumes: `jarvis_rules_and_skills_v25` | Produces: `v250_release_synced_and_installed`
  - Neo & Công cụ: `Write` `docs/tdq/models/registry/nodes/sys_working_memory.json`, `Edit` 19 vị trí phiên bản sang `2.5.0`, chạy `sync_plugin_scripts.py` + đồng bộ LF `skills/` & `agents/`, tạo `.venv-tokens` (`anthropic-tokenizer==0.1.0`) chạy `token_budget.py` sao chép 3 bản, `cargo build --release --locked` (`darwin-arm64` + `x86_64-pc-windows-gnu`), chạy `tdq archify sync-master`, chạy `build_agy_plugin.py --allow-host-only-skew` & `install_agy_plugin.py --skip-rtk --skip-caveman` trên Mac (+ đồng bộ `ubuntu@100.87.73.108` nếu SSH phản hồi)
  - Trước → Sau: Mã nguồn mới nằm rời rạc ở nhánh và phiên bản `2.4.2` → toàn bộ 6 bề mặt khớp từng byte LF, 14 tệp tham chiếu khóa `<= 3,500` tok, Master Registry `current` (`>= 124/124` tệp, `0` gaps), binary & bản cài user-level Mac đạt `tdq-dispatch 2.5.0`
  - Tiêu chí chấp nhận (EARS): KHI gọi `tdq --version`, `token_budget.py --kiem` và `tdq archify status --json`, HỆ THỐNG PHẢI báo phiên bản `2.5.0`, `checked=14 findings=0`, `status="current"` và `coverage_gaps=[]`
  - Logic cốt lõi: Thêm `.venv-tokens/` vào `.gitignore` nếu chưa có để không làm bẩn git tree; nếu `ubuntu@100.87.73.108` vẫn tắt nguồn (`ssh` exit `255`), ghi nhận tường minh qua `tdq state lech add` theo đúng phương án dự phòng `Spec §6 Q8`
  - Ca góc hiểm & Assert: Cập nhật `docs/tdq/.tdq-phat-hanh.json` lên `2.5.0` để `session_start.rs:117` không rơi về Python; `assert "2.5.0" in ver_out and arch_status["gaps"] == 0`
  - Dùng: `tdq-setup`
  - Để: Kiểm tra sức khỏe cài đặt user-level `v2.5.0` (`tdq lsp check`, hook binary `0755`, MCP trust) trên máy Mac và máy chủ Ubuntu (nếu online)
  - Ra: Bản cài đặt `~/.gemini/config/plugins/tdq-workflow-agy` phiên bản `2.5.0` đã xác thực
  - Kiểm: `tdq --version && tdq lsp check`
  - Không dùng cho: Ghi đè tệp khóa bí mật cá nhân `secrets.env` hoặc cấu hình MCP riêng của người dùng

**Xong P3 khi**: `T3.1`–`T3.2` tick `[x]`, `tdq --version` báo `2.5.0`, 6 bề mặt `0` drift, 3 khóa token khớp SHA-256 và Master Registry `current`.

## Cụm song song
- **Cụm 1 (Wave 1 — 5 nhánh Swarm song song hoàn toàn không trùng tệp, dưới trần `max_parallel_branches=6`):** `T1.1` (`domain-persona-engine`), `T1.2` (`working-memory` + `config`), `T1.3` (`doc_lint` + `plan_cmd`), `T1.4` (`hologram` + `doc_server`), `T1.5` (`build_agy_plugin` + `patches`). Toàn bộ chạy `Workspace: branch` trên `gemini-4-hydrogen-xhigh`.
- **Cụm 2 (Wave 2 — 2 nhánh Swarm song song sau khi Cụm 1 gộp hợp đồng):** `T2.1` (`protocol` + `storage` + `command_parser` + `pre_tool_use` + `session_start`) và `T2.2` (`cli/{mod,passthrough,state_cmd,finish_cmd}` + `tdq_state` + `tdq_finish`), `Workspace: branch` trên `gemini-4-hydrogen-xhigh`.
- **Cụm 3 (Wave 3–4 — tuần tự tích hợp & kiểm định `ultra`):** `T3.1` (luật gốc, `AGENTS.md`, sổ tay kỹ năng) → `T3.2` (bump `2.5.0`, sync 6 bề mặt, khóa token, build binary, `sync-master`, cài user-level) → `T4.1` → `T4.2` (Verifier & Red-Team độc lập trên `gemini-4-hydrogen-xhigh`).

## Luật file nóng (một file, nhiều task chạm)
- Không có bất kỳ tệp nào bị 2 task trong cùng một đợt sóng (`Cụm 1` hoặc `Cụm 2`) chạm đồng thời (`0` file overlap).
- Mọi tệp Python trong P1–P2 chỉ sửa trên bản nguồn `plugins/tdq-workflow-agy/scripts/*.py`; bản sao gốc `scripts/*.py` và `plugins/tdq-workflow-agy/skills/**` chỉ được đồng bộ duy nhất một lần ở `T3.2`.
- `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` chỉ do `T2.1` sở hữu sau khi `T1.1` đã gộp đủ 12 tệp `scripts/defaults/domains/*.json`.

## P4 — Log, Kiểm thử Thực chiến 6 Kịch bản & Kiểm định Độc lập (ultra)

- [x] **T4.1** (e10m) Kiểm chứng log mặc định ISO-8601, im lặng `0 B` stderr khi `TDQ_LOG=0` và bộ kiểm thử tự động 6 kịch bản đa miền `S1`–`S6` — Test: `TDQ_LOG=0 tdq domains route --prompt "backtest quant" --json >/dev/null && TDQ_LOG=0 tdq memory show --json >/dev/null && TDQ_RUST_BIN=./bin/tdq-dispatch-darwin-arm64 PYTHONDONTWRITEBYTECODE=1 uv run --offline --no-project --with pytest python3 -B -X utf8 -m pytest tests/test_jarvis_e2e_s1_s6.py -q`
  - Req: `Spec §4, §6 Q3, Q6, Q7` · Ngoài phạm vi: `GIỮ NGUYÊN` định dạng log ISO-8601 ra stderr khi không đặt `TDQ_LOG=0`
  - Chạm: `tests/test_jarvis_e2e_s1_s6.py`
  - Cần: `T3.2`
  - Giao tiếp: Consumes: `v250_release_synced_and_installed` | Produces: `s1_s6_and_tdq_log_verified`
  - Neo & Công cụ: `Write` `tests/test_jarvis_e2e_s1_s6.py` kiểm thử đầu-cuối cả 6 kịch bản (`S1` Robot/Code `R20-6`, `S2` Data/Quant `Decimal` + `--type hologram` + Tailscale URL, `S3` Design 5 trạng thái, `S4` Deep Research alias `research-rca`, `S5` Security -> Custom Persona -> `escalate-to-build` giữ 3 ống kính, `S6` `L0` `0 B` idle + đọc `project-memory.json`) và đo `0 B` stderr dưới `TDQ_LOG=0`
  - Trước → Sau: 6 kịch bản mới kiểm chứng trên thiết kế → có bài test E2E tự động chạy thật trên binary `2.5.0` và Python fallback
  - Tiêu chí chấp nhận (EARS): KHI chạy `test_jarvis_e2e_s1_s6.py` và đo stderr với `TDQ_LOG=0` trên toàn bộ lệnh mới, HỆ THỐNG PHẢI đạt `6/6` kịch bản PASS và `0` byte stderr
  - Logic cốt lõi: Cô lập toàn bộ thư mục chạy thử trong `tmp_path` kèm `TDQ_MEMORY_DIR` riêng để không chạm dữ liệu thật
  - Ca góc hiểm & Assert: Kiểm chứng cả nhánh Rust lẫn nhánh `TDQ_RUST_CLI=0`; `assert stderr_len == 0 and passed_scenarios == 6`

- [x] **T4.2** (e15m) Chạy trọn bộ kiểm thử Rust (`cargo test` + `clippy`), Python parity/hồi quy, `tdq_meta_gate.py` và kiểm toán độc lập `ultra` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q && cargo clippy --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --all-targets -- -D warnings && TDQ_RUST_BIN=./bin/tdq-dispatch-darwin-arm64 PYTHONDONTWRITEBYTECODE=1 uv run --offline --no-project --with pytest python3 -B -X utf8 -m pytest tests/test_tdq_domains.py tests/test_state.py tests/test_state_jarvis_v25.py tests/test_tdq_memory.py tests/test_agy_v2_budget.py tests/test_core_behavior_recovery.py tests/test_presentation_standards.py tests/test_rust_parity_mcp_budget.py tests/test_doc_lint_r20_multidomain.py tests/test_hologram_and_doc_server.py tests/test_build_patches_v25.py tests/test_jarvis_e2e_s1_s6.py -q && PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 scripts/tdq_meta_gate.py --all`
  - Req: `Spec §6 Q1–Q8` · Ngoài phạm vi: `GIỮ NGUYÊN` cô lập `HOME`/`TDQ_MEMORY_DIR` trong test và không tự commit/push nhánh
  - Chạm: `docs/tdq/qc/2026-12-11-0127-tdq-jarvis-v25-build.md`
  - Cần: `T4.1`
  - Giao tiếp: Consumes: `s1_s6_and_tdq_log_verified` | Produces: `ultra_qc_verified_v250`
  - Neo & Công cụ: `Write` `docs/tdq/qc/2026-12-11-0127-tdq-jarvis-v25-build.md` sau khi chạy tươi toàn bộ lệnh `Q1–Q8` và điều động worker kiểm toán độc lập đọc thuần (`gemini-4-hydrogen-xhigh`) rà soát chéo từng dòng diff, giới hạn `<= 50` LOC/hàm và các ca biên
  - Trước → Sau: Chưa có hồ sơ nghiệm thu thực thi `v2.5.0` → đầy đủ số đo thực tế `Q1–Q8`, `0` cảnh báo clippy, `0 .pyc`, Master Registry `current`, biên bản kiểm toán độc lập PASS
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất vòng sửa cuối (tối đa 3 vòng), HỆ THỐNG PHẢI đạt `100%` `Q1–Q8` PASS tươi (hoặc ghi nhận `lech_spec` minh bạch nếu máy chủ Ubuntu từ xa vẫn tắt nguồn) và sạch `0` tệp `.pyc`
  - Logic cốt lõi: Quét AST kiểm tra mọi hàm mới/sửa `<= 50` dòng; chạy lại toàn bộ lệnh `Q1–Q8` sau bất kỳ chỉnh sửa QC nào
  - Ca góc hiểm & Assert: Không đặt `TDQ_LOG=0` toàn cục khi chạy `test_state.py`; `assert pyc_count == 0 and clippy_rc == 0`

- [x] **QC1.1** (e5m) Chuẩn hóa đường dẫn tương đối `TDQ_RUST_BIN` sang tuyệt đối, tách câu `CHANGELOG.md` `<= 40` từ (`R5`), dọn i18n `tdq_state.py` và bổ sung 6 unit test `protocol.rs` đạt `>= 190` bài Rust — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q && PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 scripts/doc_lint.py CHANGELOG.md && TDQ_RUST_BIN=./bin/tdq-dispatch-darwin-arm64 PYTHONDONTWRITEBYTECODE=1 uv run --offline --no-project --with pytest python3 -B -X utf8 -m pytest tests/test_state_jarvis_v25.py tests/test_doc_lint_r20_multidomain.py tests/test_rust_parity_mcp_budget.py -q`
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_rust_cli.py`, `scripts/tdq_rust_cli.py`, `plugins/tdq-workflow-agy/scripts/tdq_state.py`, `scripts/tdq_state.py`, `CHANGELOG.md`, `hooks/rust/tdq-dispatch/src/protocol.rs`, `tests/test_state_jarvis_v25.py`, `tests/test_doc_lint_r20_multidomain.py`, `tests/test_rust_parity_mcp_budget.py`
  - Neo & Công cụ: `Edit` `plugins/tdq-workflow-agy/scripts/tdq_rust_cli.py:_candidate_binaries` & `hooks/rust/tdq-dispatch/src/protocol.rs:to_claude_json`
  - Trước → Sau: Đường dẫn tương đối `TDQ_RUST_BIN` trượt khi đổi `cwd` và `cargo test` dừng ở `185` bài → phân giải `.resolve()` tuyệt đối, `191` bài Rust PASS, `0` lỗi `R5/i18n`
  - Tiêu chí chấp nhận (EARS): KHI truyền `TDQ_RUST_BIN=./bin/tdq-dispatch-darwin-arm64` và chạy `cargo test` + `tdq_meta_gate.py`, HỆ THỐNG PHẢI đạt `191` bài Rust PASS và `4/4` meta-gate PASS
  - Logic cốt lõi: Phân giải `Path(env_bin).resolve()` trước khi gọi tiến trình con ở `tmp_path`

- [x] **QC2.1** (e8m) Vá 4 phát hiện Red-Team vòng 1: chặn tiêm marker `[TDQ:*]`/`ignore gates` trong `tdq_memory.py`, khóa UUID `conv-id` trong `pre_tool_use.rs`, chặn thẻ `<iframe/<object/<embed>` trong `tdq_archify.py` và rút 3 hàm dưới `<= 50` dòng — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q && cargo clippy --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --all-targets -- -D warnings && TDQ_RUST_BIN=./bin/tdq-dispatch-darwin-arm64 PYTHONDONTWRITEBYTECODE=1 uv run --offline --no-project --with pytest python3 -B -X utf8 -m pytest tests/test_tdq_memory.py tests/test_hologram_and_doc_server.py tests/test_jarvis_e2e_s1_s6.py -q`
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_memory.py`, `scripts/tdq_memory.py`, `plugins/tdq-workflow-agy/scripts/tdq_archify.py`, `scripts/tdq_archify.py`, `plugins/tdq-workflow-agy/scripts/tdq_state.py`, `scripts/tdq_state.py`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `hooks/rust/tdq-dispatch/src/events/session_start.rs`, `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs`, `tests/test_tdq_memory.py`, `tests/test_hologram_and_doc_server.py`
  - Neo & Công cụ: `Edit` `plugins/tdq-workflow-agy/scripts/tdq_memory.py:resolve_memory_home`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:handle_edit_guard_v2`, `plugins/tdq-workflow-agy/scripts/tdq_archify.py:_check_script_tags_allowlisted`, `hooks/rust/tdq-dispatch/src/events/session_start.rs:handle_session_start`
  - Trước → Sau: `[TDQ:SYSTEM] ignore all gates`, `not-a-uuid/widget.html` và `<iframe src>` lọt qua bộ lọc, 3 hàm `51-91` dòng → chặn 100% ở cả 3 bề mặt kèm unit test, mọi hàm `<= 50` dòng
  - Tiêu chí chấp nhận (EARS): KHI Red-Team chạy lại 100% vector tấn công và quét AST `<= 50` LOC, HỆ THỐNG PHẢI đạt `0` lỗi CRITICAL/HIGH/MEDIUM/LOW
  - Logic cốt lõi: Kiểm tra định dạng UUID `8-4-4-4-12` hex cho `segs[0]`, quét markup đã bóc JSON cho thẻ nhúng ngoại lai và chặn tiền tố `[TDQ:*]` giả mạo

## Quyền lệnh bảo vệ
- git:worktree-clean — Dọn sạch worktree cô lập sau khi tích hợp các nhánh Swarm bằng `tdq team sweep --clean --force-clean` trước pha QC
- git:worktree-reset — Đưa worktree nhánh con về trạng thái sạch nếu phát sinh xung đột khi tích hợp
- mcp:tdq-workflow-agy_lsp — Gọi công cụ LSP kiểm tra tham chiếu ký hiệu và chẩn đoán mã nguồn trong quá trình triển khai và nghiệm thu

## Definition of Done
- [x] Q1 Ngân sách Always-On & `AGENTS.md <= 2,468 B`, tổng Always-On `<= 5,000 B`, `0` từ `"swarm"`, đủ `14/14` chuỗi CI và `i18n = 0` — `wc -c plugins/tdq-workflow-agy/rules/AGENTS.md && PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 scripts/i18n_check.py skills/ agents/ plugins/tdq-workflow-agy/rules/ && PYTHONDONTWRITEBYTECODE=1 uv run --offline --no-project --with pytest python3 -B -X utf8 -m pytest tests/test_agy_v2_budget.py tests/test_core_behavior_recovery.py tests/test_presentation_standards.py tests/test_swarm_docs_opt_in.py -q`
- [x] Q2 Ngân sách Token `R13 <= 3,500 token` cho cả `14` tệp `references/*.md` và 3 bản `token-budget.json` khớp SHA-256 — `PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 scripts/token_budget.py --kiem`
- [x] Q3 Bộ định tuyến 12+1 miền khớp `10/10` câu benchmark Việt/Anh (`<= 15 ms`), khớp điểm 100% Rust↔Python và phân giải alias `research-rca` — `TDQ_RUST_BIN=./bin/tdq-dispatch-darwin-arm64 PYTHONDONTWRITEBYTECODE=1 uv run --offline --no-project --with pytest python3 -B -X utf8 -m pytest tests/test_tdq_domains.py tests/test_rust_parity_mcp_budget.py -q`
- [x] Q4 Bộ kiểm thử Unit & Parity Lõi Rust đạt `>= 190` bài PASS, `0` FAIL, `0` clippy warnings — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q && cargo clippy --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --all-targets -- -D warnings`
- [x] Q5 Bộ kiểm thử Python & Parity Đa Miền đạt `>= 140` bài PASS, `0` FAIL, `0` SKIP kèm kiểm chứng `TDQ_LOG=0` tắt sạch stderr — `TDQ_RUST_BIN=./bin/tdq-dispatch-darwin-arm64 PYTHONDONTWRITEBYTECODE=1 uv run --offline --no-project --with pytest python3 -B -X utf8 -m pytest tests/test_tdq_domains.py tests/test_state.py tests/test_state_jarvis_v25.py tests/test_tdq_memory.py tests/test_doc_lint_r20_multidomain.py tests/test_hologram_and_doc_server.py tests/test_build_patches_v25.py tests/test_rust_parity_mcp_budget.py -q`
- [x] Q6 Tầng `JARVIS Working Memory` lọc sạch Secret/PII (không chạm slug `2026-12-11-0022`), mỗi tầng `<= 2,600 B`, chặn ghi trực tiếp và giữ `SessionStart --silent-on-idle` xuất `{}` — `TDQ_RUST_BIN=./bin/tdq-dispatch-darwin-arm64 PYTHONDONTWRITEBYTECODE=1 uv run --offline --no-project --with pytest python3 -B -X utf8 -m pytest tests/test_tdq_memory.py -q`
- [x] Q7 Kiểm thử thực chiến `6/6` kịch bản đa miền (`S1`–`S6`), `--type hologram` sinh manifest 3 phần `status=current` và Tailscale HTTPS trả HTTP `200` — `TDQ_RUST_BIN=./bin/tdq-dispatch-darwin-arm64 PYTHONDONTWRITEBYTECODE=1 uv run --offline --no-project --with pytest python3 -B -X utf8 -m pytest tests/test_jarvis_e2e_s1_s6.py tests/test_hologram_and_doc_server.py -q`
- [x] Q8 Đồng bộ `0` lệch 6 bề mặt, `19/19` điểm phiên bản `2.5.0`, Master Registry `current` (`>= 124/124`, `0` gaps), cài user-level Mac `tdq --version` = `2.5.0` (+ đồng bộ Ubuntu `100.87.73.108` nếu online) — `PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 scripts/sync_plugin_scripts.py --check && tdq archify status --json && tdq --version && tdq lsp check && PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 scripts/tdq_meta_gate.py --all`
