# SPEC — Triển khai Toàn diện Kiến trúc Đa Miền TDQ-JARVIS (v2.5.0)

Ngày: 2026-12-11 · Bản: 1.0 · Brief: ../brief/2026-12-11-0127-tdq-jarvis-v25-build.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Hiện tại bộ khung làm việc thiên lệch về viết mã và định tuyến tiếng Việt chỉ đúng hai trên mười câu mẫu. Nhiều cổng bảo vệ cũng chặn nhầm tác vụ phân tích số liệu hoặc thiết kế giao diện. Bản nâng cấp này đưa vào mười hai gói chuyên gia cài sẵn kèm bộ tổng hợp vai trò động. Hệ thống bổ sung trí nhớ liên phiên không tốn ngân sách nền, giao diện hai bề mặt và cài đặt thực tế cho người dùng.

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
- Mục tiêu: Nâng cấp hệ thống lên bản hai chấm năm chấm không đạt chuẩn trợ lý nhận thức đa miền. Nâng độ chính xác định tuyến lên mười trên mười câu chuẩn trong dưới mười lăm phần nghìn giây, giữ quy tắc nền gọn nhẹ và vượt qua sáu kịch bản thực chiến.
- Trong phạm vi:
  - Dọn dẹp năm bẫy đóng gói và đồng bộ sáu bề mặt tệp quy tắc, kỹ năng, tác nhân phụ và cấu hình mặc định của tiện ích.
  - Cập nhật luật gốc sang cơ chế Hai Chiếc Mũ theo sự đồng thuận của người dùng: mở rộng tư vấn toàn diện lúc khám phá bài toán và siết tối giản mã nguồn lúc xây dựng.
  - Sửa thuật toán chấm điểm cụm từ tiếng Việt và tiếng Anh không chồng lấn, phát hành mười hai gói chuyên gia chuẩn kèm bí danh tương thích ngược và bộ tổng hợp vai trò chuyên gia động theo thời gian thực.
  - Mở khóa an toàn cho khu vực tạo tác dữ liệu của tác nhân phụ và thư mục giao diện tương tác hội thoại, giữ nguyên góc nhìn chuyên gia khi chuyển từ kiểm toán sang sửa mã.
  - Xây dựng tầng trí nhớ liên phiên hai cấp có bộ lọc thông tin nhạy cảm, chi phí nền bằng không lúc nghỉ và tự động thu hoạch các quyết định đã chốt.
  - Tích hợp giao diện trực quan hai bề mặt kết hợp khung nhúng hội thoại và trang báo cáo độc lập phục vụ qua mạng nội bộ bảo mật, đi kèm mười ba hồ sơ nghiệm thu thích ứng theo từng miền.
  - Đồng bộ bản đồ kiến trúc tổng thể, nâng phiên bản đồng loạt tại mười chín vị trí đang hoạt động và cài đặt xác thực cấp người dùng trên máy Mac cùng lộ trình đồng bộ máy chủ Ubuntu.
- NGOÀI phạm vi: Không tự động đẩy mã nguồn lên kho lưu trữ từ xa trước khi người dùng xác nhận ở cổng bàn giao cuối cùng, và không mở cổng truy cập công khai ra mạng bên ngoài cho máy chủ xem trước tài liệu nội bộ.

## 1b. Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Đã hoàn tất khảo sát web và hai đợt kiểm toán mã nguồn sâu năm luồng liền trước trên kho mã hiện tại |
| Interview | CÓ | Đã chốt trọn gói ba đợt triển khai, duyệt cập nhật tệp luật gốc Hai Chiếc Mũ, đích cài đặt hai máy và mức kiểm định cao nhất |
| QC độc lập (agent) | CÓ | Mức kiểm định cao nhất yêu cầu tác nhân kiểm thử độc lập, tác nhân phản biện đọc-thuần và chạy thật sáu kịch bản đa miền |

## 2. Đầu ra cụ thể
| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Bộ đóng gói & CI sạch 5 bẫy | `tools/build_agy_plugin.py`, `tools/patches/{cli_fixes_a,common_utils,skills_and_agents,agy_manifests}.py`, `.github/workflows/build-rust-hooks.yml`, `plugins/tdq-workflow-agy/manifest.json` | `python3 tools/build_agy_plugin.py --allow-host-only-skew` exit `0`; `sync_plugin_scripts.py --check` `0` drift; `manifest.json` đủ `tdq_doc_server.py` & `tdq_memory.py` |
| 2 | Domain Engine v2 + 12 Gói ASCII + Custom Synthesizer | `scripts/defaults/domains/*.json` (12 tệp) + mirror `plugins/tdq-workflow-agy/scripts/defaults/domains/*.json`, `scripts/tdq_domains.py`, `hooks/rust/tdq-dispatch/src/cli/scanners.rs` | `12/12` gói pure-ASCII `schema_version: 2`, alias `research-rca -> deep-research`, định tuyến `10/10` câu benchmark Việt/Anh (`<= 15 ms`), `tdq domains synthesize` & `extract_persona_latch` chạy 100% parity Rust/Python |
| 3 | Mở khóa Hook an toàn, Giao thức Hai Mũ & Escalate giữ Lens | `hooks/rust/tdq-dispatch/src/{events/{pre_tool_use,session_start},protocol,storage,command_parser}.rs`, `hooks/rust/tdq-dispatch/src/cli/{state_cmd,finish_cmd}.rs`, `scripts/{tdq_state,tdq_finish}.py` | `protocol.rs` gộp `inject_steps + overwrite`; `is_agy_brain_artifact_target` mở `<brain>/*.{md,html}` & `scratch/`; subagent & `cd`/abs-path chạy được trong `docs/tdq/artifacts/<active_slug>/`; `escalate-to-build` `O(1)` giữ `active_persona` + `secondary_lenses` |
| 4 | Tầng `JARVIS Working Memory` (`0 B` Idle) | `scripts/tdq_memory.py` + mirror plugin, `hooks/rust/tdq-dispatch/src/cli/{passthrough,mod}.rs`, `pre_tool_use.rs` (`resolve_memory_home`), `tdq-config.json` | `tdq memory show\|remember\|forget\|compact` exit `0`; mỗi tầng `<= 2,600 B`; lọc sạch API key/PII mà không chạm slug `YYYY-MM-DD-HHMM`; `SessionStart --silent-on-idle` trả `{}` |
| 5 | `doc_lint` Đa Miền (`R10–R20-6`), Plan Trace & 13 Hồ sơ QC | `hooks/rust/tdq-dispatch/src/cli/{doc_lint_cmd,plan_cmd,config_cmd}.rs`, `scripts/{doc_lint,tdq_plan_scaffold,tdq_config}.py`, `skills/tdq-qc-report/references/qc.md` | `R16` không bắt nhầm `CVSS:9.8`/`N:5000`; `R18` nhận tiêu đề kiểm chứng & nhãn thống kê; `R20-6` khóa theo Archetype `A1..A4` + đối chiếu `1-1` `§1c#M<k>`; 13 hồ sơ `QC-CODE..QC-CUSTOM` hoạt động |
| 6 | Giao diện `Dual-Surface Hologram` & Tailscale macOS | `scripts/{tdq_archify,tdq_doc_server}.py`, `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs` | `tdq archify render --type hologram` sinh HTML `:where(:root)` Sáng/Tối + manifest 3 phần (`archify_status.rs` `status=current`); `tdq_doc_server.py` nhận `/Applications/Tailscale.app/Contents/MacOS/Tailscale` & `.csv/.tsv/.webp` |
| 7 | Luật gốc `soul.md` Hai Mũ, `AGENTS.md <= 2,468 B` & Sổ tay Nạp lười | `skills/tdq-deep/references/{soul,product-discovery,expert-personas,analyze-research,interview,governance-addons}.md`, `skills/{tdq-deep,tdq-spec,tdq-plan,tdq-qc-report}/**`, `agents/tdq-reviewer.md`, `plugins/tdq-workflow-agy/{rules,skills,agents}/**`, 3 bản `token-budget.json` | `AGENTS.md <= 2,468 B` (Always-On `<= 5,000 B`); toàn bộ `14` tệp `references/*.md` `<= 3,500` tok (khóa bằng `.venv-tokens` `anthropic-tokenizer==0.1.0`); `i18n_check.py` `0` lỗi |
| 8 | Phát hành `v2.5.0`, Master Registry & Cài đặt User-Level | 19 tệp phiên bản (`Cargo.toml`, `manifest.json`, `plugin.json`, `tdq-config.json`, `.tdq-phat-hanh.json`, ...), `bin/*`, `docs/tdq/models/registry/**`, `~/.gemini/config/plugins/tdq-workflow-agy/` (Mac + Ubuntu khi online) | `tdq archify status` đạt `current` (`124+/124+` tệp, `0` gaps/errors); `tdq --version` & binary đạt `2.5.0`; cài user-level Mac xanh + đồng bộ Ubuntu `100.87.73.108` ngay khi máy chủ phản hồi SSH |

## 2b. Ranh giới module
| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào |
|---|---|---|---|
| `rules-and-soul` | `skills/tdq-deep/references/soul.md`, `plugins/tdq-workflow-agy/rules/{AGENTS,domain-deep-workflow}.md`, `tools/patches/agy_manifests.py` | `build-and-sync` | 1, 7, 8 |
| `progressive-skills` | `skills/{tdq-deep,tdq-spec,tdq-plan,tdq-qc-report,tdq-setup}/**`, `agents/tdq-reviewer.md`, `plugins/tdq-workflow-agy/{skills,agents}/**` | `rules-and-soul`, `lint-and-budget` | 5, 7 |
| `domain-persona-engine` | `scripts/tdq_domains.py`, `scripts/defaults/domains/*.json`, `plugins/tdq-workflow-agy/scripts/defaults/domains/*.json`, `hooks/rust/tdq-dispatch/src/cli/scanners.rs` | `cli-and-state` | 2 |
| `rust-hook-guards` | `hooks/rust/tdq-dispatch/src/{protocol,storage,command_parser}.rs`, `hooks/rust/tdq-dispatch/src/events/{pre_tool_use,session_start}.rs` | `domain-persona-engine`, `working-memory` | 3, 4 |
| `cli-and-state` | `hooks/rust/tdq-dispatch/src/cli/{mod,passthrough,state_cmd,finish_cmd,config_cmd}.rs`, `scripts/{tdq_rust_cli,tdq_state,tdq_finish,tdq_config,skill_router}.py`, `tdq-config.json` | `domain-persona-engine`, `working-memory`, `lint-and-budget` | 3, 4, 8 |
| `working-memory` | `scripts/tdq_memory.py`, `plugins/tdq-workflow-agy/scripts/tdq_memory.py` | `cli-and-state` | 4 |
| `lint-and-budget` | `hooks/rust/tdq-dispatch/src/cli/{doc_lint_cmd,plan_cmd}.rs`, `scripts/{doc_lint,tdq_plan_scaffold,token_budget,skill_tokens,doc_index,i18n_check}.py`, `docs/tdq/token-budget.json`, `scripts/defaults/token-budget.json` | `domain-persona-engine` | 5, 7 |
| `hologram-and-archify` | `scripts/{tdq_archify,tdq_doc_server}.py`, `hooks/rust/tdq-dispatch/src/cli/{archify_status,doc_cmd}.rs`, `docs/tdq/models/{master.model.json,registry/**}`, `docs/architecture/**` | `cli-and-state` | 6, 8 |
| `build-and-sync` | `tools/{build_agy_plugin,install_agy_plugin}.py`, `tools/patches/{cli_fixes_a,common_utils,skills_and_agents}.py`, `scripts/sync_plugin_scripts.py`, `install.py`, `.github/workflows/build-rust-hooks.yml`, `tests/test_*.py` | Tất cả module trên | 1, 7, 8 |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

```mermaid
sequenceDiagram
    autonumber
    actor User as Người dùng
    participant Router as Bộ điều phối Hai Trục
    participant Lens as Gói Chuyên gia & Trí nhớ
    participant Guard as Cổng Bảo vệ & Thực thi
    participant Hologram as Giao diện Hai Bề mặt & Nghiệm thu
    User->>Router: Gửi yêu cầu hoặc gán vai trò chuyên gia
    Router->>Lens: Phân loại độ sâu và chọn hoặc tổng hợp khung chuyên gia
    Lens-->>Router: Trả về khung tư vấn, quy ước dự án và chính sách tệp
    Router->>Guard: Bật mũ Tư vấn ở đầu phễu rồi chuyển sang mũ Tối giản khi xây dựng
    Guard->>Hologram: Chạy kiểm chứng dữ liệu, mã nguồn và xuất giao diện trực quan
    Hologram-->>User: Trả kết quả đã nghiệm thu kèm liên kết xem trực tiếp
```

Bản xem trước trực quan Trước và Sau là tài liệu đối chiếu chính; bảng dưới tóm tắt sự chuyển dịch cốt lõi:

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Định tuyến & Nhập vai | Tám gói cũ bị ngắt dây, chia vụn âm tiết tiếng Việt chỉ đúng hai trên mười câu mẫu | Mười hai gói chuyên gia chuẩn cộng bộ tổng hợp vai trò động, khớp chính xác mười trên mười câu mẫu |
| Tư duy Tư vấn & Thực thi | Luật tối giản áp lên mọi bước khiến việc phân tích và gợi ý sản phẩm bị cụt | Hai Chiếc Mũ rõ ràng: mở rộng tư vấn toàn diện lúc đầu, siết gọn mã nguồn lúc lập trình |
| Tác vụ Phi lập trình & Giao diện | Chặn tác nhân phụ viết kịch bản dữ liệu, chặn tạo khung tương tác trong hội thoại | Mở khóa an toàn vùng tạo tác, xuất song song khung tương tác hội thoại và trang độc lập qua mạng nội bộ |
| Trí nhớ & Nghiệm thu | Không có trí nhớ cá nhân hóa liên phiên; bộ kiểm văn bản báo lỗi nhầm trên số liệu và bảo mật | Trí nhớ hai tầng tự lọc bí mật tốn không byte lúc nghỉ; mười ba hồ sơ nghiệm thu đúng chuẩn từng ngành |

## 3. Cách tiếp cận & lý do
- Chọn: **Nâng cấp đồng bộ trên lõi Rust + Python hiện có, tách Khóa quyền ghi (`domain_id`) khỏi Ống kính nhận thức (`active_persona`, `secondary_lenses`), lưu Trí nhớ liên phiên JSON 2 tầng nạp lười (`<= 2,600 B`) và xuất Hologram 2 bề mặt từ `hologram-data.json`** — Vì: Bảo toàn 100% tương thích ngược với schema 6 của `state.json`, `test_tdq_domains.py:431`, `test_state.py:1051`, `archify_status.rs:789` và trần cứng `AGENTS.md <= 2,500 B` / `R13 <= 3,500` tokens (đã kiểm chứng tại `2026-12-11-0022`).
- Đã loại:
  - *Đổi cứng `research-rca` thành `deep-research` không kèm alias hoặc đổi `domain_id` khi `escalate-to-build` sang tên khác `code-build`* — Vì: Gây lỗi fail-open mất khóa Zero-Downgrade ở `pre_tool_use.rs:867` và phá vỡ 15+ bài kiểm thử hồi quy hiện hữu.
  - *Dùng chung 1 tệp HTML duy nhất cho cả `<agent-embed>` lẫn Tailscale Serve* — Vì: `generative_ui` cấm khai báo `:root` và bắt buộc `bg-transparent`, làm hỏng hoàn toàn màu nền và độ tương phản khi mở độc lập ngoài trình duyệt.
  - *Tiêm trí nhớ liên phiên vào `SessionStart --silent-on-idle` hoặc dùng regex SĐT không neo ngữ cảnh* — Vì: Phá vỡ cam kết `0 B` lúc nghỉ (`test_rust_dispatch_parity.py:49`) và xóa nhầm mã request `YYYY-MM-DD-HHMM`.
- Chi tiết loại trừ kỹ thuật (từ `Mặt LOẠI`): Không chạy `git push` tự động trong pha `implement`/`qc`; không gọi `tailscale funnel`; không sửa các mục lịch sử trong `CHANGELOG.md:5`, `docs/kien-truc.md:51` và các báo cáo `docs/tdq/` cũ.

## 3b. Năng lực & công cụ
Phán quyết chỉ nhận `DÙNG` / `KHÔNG` (+ 1 trong 4 lý do đóng) / `NỀN`; ưu tiên MCP-First (liệt kê các mục `DÙNG` + 1 dòng tóm tắt `NỀN/KHÔNG` dẫn về Brief).

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `swarm_pane` | `builtin` | DÙNG | Cập nhật `.system_generated/swarm/plan.json` hiển thị tiến độ các đợt worker Swarm trong pha `implement` và `qc` |
| `generative_ui` | `builtin` | DÙNG | Kiểm chứng chuẩn cấu trúc HTML/Tailwind/biến CSS của bề mặt inline `<agent-embed>` trong bài test Hologram |
| `tdq-setup` | `plugin:tdq-workflow-agy` | DÙNG | Kiểm tra cài đặt user-level `v2.5.0` và trạng thái sẵn sàng của hệ thống sau khi đóng gói plugin |
| Đã xét 25 skill khác | `plugin` / `builtin` | NỀN/KHÔNG | khác lĩnh vực (chi tiết trong Brief `../brief/2026-12-11-0127-tdq-jarvis-v25-build.md`) |

## 3c. Giải thuật & Xử lý cốt lõi
- **Từng bước (Step-by-step):**
  1. **Định tuyến & Gán vai trò (`scanners.rs` + `tdq_domains.py`):** Chuẩn hóa ASCII không dấu `raw[0..n]`. Bước 1a: `extract_persona_latch` bỏ qua khối code fence, tìm mẫu gán vai Việt/Anh và kiểm tra cắt lát `24` ký tự phía trước không chứa từ phủ định (`khong`, `dung`, `not`, `never`). Bước 1b: Nếu không có latch tường minh, chạy `score_domain_pack` duyệt cụm từ của từng gói theo thứ tự giảm dần độ dài `m`: hễ khớp `raw[i..i+m]` chưa nằm trong `used_idx` thì cộng `2 + m` điểm và đánh dấu `used_idx`; sau đó các vị trí lẻ còn trống khớp từ đơn được cộng `1` điểm (tuyệt đối không cộng âm tiết lẻ từ cụm từ trượt). Bước 1c: Chọn gói thắng cuộc (phân giải `aliases` như `research-rca -> deep-research`), tính điểm các gói còn lại trên tập chỉ số ngoài `winner_used_idx` để lấy tối đa `2` `secondary_lenses` có điểm `>= 4` cùng cờ `code_intent_detected`. Nếu vai trò gán tường minh không khớp 12 gói, `tdq domains synthesize` sinh gói `custom:<slug>` neo `escalate_on_code_edit` theo gói chuẩn gần nhất.
  2. **Giao thức Hai Mũ + Ống kính & Mở khóa Tạo tác (`session_start.rs`, `pre_tool_use.rs`, `command_parser.rs`, `protocol.rs`):** Trong `soul.md`, đặt luật Mũ 1 (`TDQ:CONSULT`) nằm ngoài cặp thẻ `<!-- luat-gon:bat-dau --> .. <!-- luat-gon:ket-thuc -->` để bộ lọc `filter_gon_law_body` giữ nguyên thang 7 bậc cho `TDQ:GON`. Hàm `compute_hat(state)` trả `CONSULT` khi ở `analyze|spec` hoặc đang chờ cổng duyệt, trả `GON` khi ở `plan|implement|qc|report` đã qua cổng. `to_claude_json` gộp đồng thời `additionalContext` (`inject_steps`) và `updatedInput` (`overwrite`) vào cùng một `hookSpecificOutput`; `TurnMeta` chỉ tiêm 1 dòng nhắc khi chữ ký `(req, hat, lens_sig)` đổi và `overwrite.is_none()`. Hàm `is_agy_brain_artifact_target` mở quyền ghi cho leader vào `<brain>/<conv-id>/*.{md,html,json,svg,png}`, `scratch/*` và `.system_generated/swarm/plan.json` (chặn mọi đuôi mã thực thi và `.system_generated/**` khác); `is_investigation_artifact_target` và `command_parser.rs` mở cho `docs/tdq/artifacts/<active_slug>/` theo `artifact_exec_policy` và chuẩn hóa tiền tố `cd`/đường dẫn tuyệt đối.
  3. **Trí nhớ Liên phiên & Chuyển pha Giữ Lens (`tdq_memory.py`, `state_cmd.rs`, `finish_cmd.rs`):** `resolve_memory_home()` xét `TDQ_MEMORY_DIR -> TDQ_KHONG_CHAM_MAY -> GEMINI_CONFIG_DIR -> HOME/.gemini/tdq-memory` và khóa ghi trực tiếp trong `is_protected_state_norm`. Khi `remember` hoặc `tdq finish --phase report|idle` thu hoạch từ nguồn đã chốt (`state.json`, `brief` mục đã chốt, `kien-truc.md` mục đã chốt — bỏ qua `[Disputed]`), bộ lọc quét khóa bí mật/PII (dùng regex SĐT neo đầu số quốc tế hoặc nhãn `phone/sdt/tel` để không chạm slug `YYYY-MM-DD-HHMM`) và chống prompt-injection, tính điểm suy giảm $\text{score}(e) = c \cdot 0.5^{\text{age}/30} + \min(u, 5)\cdot 0.08 + 0.35\cdot \mathbb{1}[\text{pinned}]$, cắt gọn dưới `30` mục / `2,600 B` bằng ghi nguyên tử `tempfile + os.replace`. Khi gọi `escalate-to-build`, thực thi `O(1)` trong Rust: đặt `domain_id="code-build"`, `work_kind="build"`, `downgrade_locked=true`, lưu `origin_domain_id` và giữ nguyên `active_persona` + nối miền gốc vào `secondary_lenses`.
  4. **Cổng Kiểm văn bản Đa Miền & Hologram Hai Bề Mặt (`doc_lint_cmd.rs`, `doc_lint.py`, `tdq_archify.py`, `tdq_doc_server.py`):** Sửa `R16` chỉ bắt `:line` khi đi sau tên tệp có đuôi hợp lệ và miễn giới hạn dấu chấm giữa trên dòng metadata `Domain:/Persona:`; sửa `R18` dừng đúng ở tiêu đề `Phương pháp kiểm chứng` / `Phát hiện chi tiết` (đồng bộ `verify_report_sections`) và miễn ký hiệu thống kê; sửa `R19` nhận dòng grounding đặc thù miền; cài `R20-6` kiểm `§1c` (`>= 3` dòng, `<= 40% N/A`, `>= 1` dòng an toàn/khôi phục bắt buộc theo Archetype `A1..A4`) và đối chiếu `1-1` `Req: §1c#M<k>` ở `plan_cmd.rs` / `tdq_plan_scaffold.py`. Bổ sung `tdq archify render --type hologram` sinh HTML độc lập gắn `:where(:root)` Sáng/Tối + manifest 3 phần (`document`, `candidate`, `artifact`) tương thích `archify_status.rs`.
- **Độ phức tạp:** Định tuyến Domain & Persona Latch đạt Time $O(P \cdot K \cdot L)$ với $P = 12$ gói hằng số nhúng trong `OnceLock` (tương đương $O(L)$ tuyến tính theo độ dài câu lệnh $L$), Space $O(L)$; nén Trí nhớ Liên phiên đạt Time $O(N \log N)$ với $N \le 40$, Space $O(N)$.
- **Ca góc hiểm:**
  - Câu lệnh chứa ví dụ gán vai nằm trong khối markdown ```` ``` ```` hoặc câu phủ định (*"đừng đóng vai chuyên gia bảo mật"*): bộ lọc code-fence và cắt lát `24` ký tự tiền tố bỏ qua chính xác, không khóa nhầm vai trò.
  - Máy chủ từ xa `ubuntu@100.87.73.108` đang tắt nguồn/offline trong lúc chạy build (`ssh` timeout `exit 255`): đóng gói và xác thực hoàn chỉnh trên Mac với `--allow-host-only-skew` + biên dịch chéo `windows-x86_64`/`darwin-x64` khả dụng cục bộ, kiểm lại kết nối SSH ở `qc` và ghi nhận minh bạch qua `tdq state lech add` nếu máy chủ vẫn chưa bật nguồn (tuyệt đối không treo tiến trình vô hạn hay giả mạo kết quả cài đặt từ xa).
  - Tệp `project-memory.json` bị hỏng JSON hoặc chứa chuỗi vượt `60%` nội dung bị che bí mật: `remember` từ chối ghi (fail-closed `exit 1`), còn `show --digest` bỏ qua tệp hỏng an toàn và ghi cảnh báo vào stderr (tắt khi `TDQ_LOG=0`).

## 3d. Mental Model cho Fresher Dev
- **Ẩn dụ:** Hệ thống mới giống như bộ trợ lý của kỹ sư trưởng: việc nhỏ phản xạ tức thì không thủ tục. Với dự án lớn, hệ thống mời đúng chuyên gia vào tư vấn chỗ khuyết trước, rồi giao xưởng làm gọn nhất và chiếu kết quả lên cả khung trò chuyện lẫn trang báo cáo.
- **Thuật ngữ:**
  - Hai Chiếc Mũ: Chế độ chuyển đổi tư duy tự động giúp mở rộng góc nhìn tư vấn toàn diện lúc phân tích đề bài nhưng siết chặt sự tối giản khi bắt tay viết mã nguồn.
  - Khóa Quyền Ghi và Ống Kính Chuyên Gia: Cách tách riêng chiếc chìa khóa mở cửa thư mục mã nguồn khỏi bộ tiêu chuẩn chuyên môn để khi chuyển từ kiểm toán bảo mật sang sửa lỗi thì hệ thống mở cửa sửa mã nhưng vẫn giữ nguyên kỷ luật kiểm định bảo mật.
  - Giao Diện Hai Bề Mặt: Cách xuất cùng một bộ dữ liệu chuẩn thành hai bản hiển thị song song gồm khung tương tác nhỏ gọn ngay trong cuộc trò chuyện và trang báo cáo đầy đủ mở độc lập trên mọi trình duyệt.

## 4. Yêu cầu bắt buộc
- Mọi module Python/Rust mới hoặc cập nhật (`tdq_memory.py`, `tdq_domains.py`, `tdq_archify.py`, `tdq-dispatch`) bật log chẩn đoán ISO-8601 ra `stderr` theo mặc định và tắt hoàn toàn khi đặt `TDQ_LOG=0`; giữ `stdout` thuần JSON khi truyền cờ `--json`.
- Không để lại bất kỳ placeholder/TODO stub nào; mọi hàm mới hoặc chỉnh sửa giữ quy mô `<= 50` LOC/hàm (`cyc <= 10`, `cog <= 15`), không nuốt ngoại lệ, tuân thủ `rules/lang-python.md` và `rules/lang-rust.md`.
- Viết bài kiểm thử `red -> green` thực chất cho từng tính năng mới (chấm điểm định tuyến `10/10`, alias `research-rca`, `extract_persona_latch`, `is_agy_brain_artifact_target`, `escalate-to-build` giữ lens, `protocol.rs` gộp `inject_steps + overwrite`, `tdq_memory.py` lọc bí mật/slug-safe PII, `R16/R18/R19/R20-6`, `--type hologram`), chạy được bằng một lệnh qua `cargo test --locked` và `uv run --offline --no-project --with pytest`.
- Tuyệt đối không đặt tên công cụ kiểu cũ trong cặp dấu backtick (như `Read`, `Write`, `Edit`, `Grep`, `Task`) bên trong các tệp `skills/**/*.md` mới để tránh bị `skills_and_agents.py` biến đổi ngoài ý muốn; toàn bộ 12 tệp `domains/*.json` giữ 100% ký tự ASCII thuần và LF.

## 5. Ràng buộc & rủi ro
Ràng buộc kiến trúc phải giữ (chép từ `docs/kien-truc.md`):
- `hooks/rust/tdq-dispatch/` và `scripts/` giữ 100% parity hành vi CLI; `scripts/` **không** được import từ bên ngoài luồng CLI độc lập và `plugins/tdq-workflow-agy/scripts/` phải giữ 0 drift LF với `scripts/` — chạm ở `scanners.rs`/`tdq_domains.py`, `state_cmd.rs`/`tdq_state.py`, `finish_cmd.rs`/`tdq_finish.py`, `doc_lint_cmd.rs`/`doc_lint.py`, `passthrough.rs`/`tdq_memory.py`.
- 6 bề mặt đồng bộ (`skills/`, `plugins/tdq-workflow-agy/skills/`, `agents/`, `plugins/tdq-workflow-agy/agents/`, `scripts/`, `plugins/tdq-workflow-agy/scripts/`) luôn khớp từng byte LF; `skills/` chỉ nhắc tên lệnh `tdq <group>`, cấm chép code script vào skill — chạm ở toàn bộ tệp skill, agent, script và `tools/build_agy_plugin.py`.
- Chỉ `tdq state` (`hooks/rust/tdq-dispatch/src/cli/state_cmd.rs` và `scripts/tdq_state.py`) được ghi `docs/tdq/state.json` và `docs/tdq/STATE.md` (schema 6); mọi nơi khác chỉ đọc qua CLI — chạm ở các trường mở rộng tùy chọn schema 6 (`active_persona`, `secondary_lenses`, `origin_domain_id`, `domain_source`).
- File code mới bắt buộc nằm trong `hooks/rust/tdq-dispatch/`, `scripts/` (kèm mirror `plugins/tdq-workflow-agy/scripts/`), hoặc `tools/`; đổi module kiến trúc lõi, CLI, hook, rule/skill phải cập nhật `docs/tdq/models/registry/` (`tdq archify sync-master`) — chạm ở `scripts/tdq_memory.py` và `docs/tdq/models/registry/nodes/sys_working_memory.json`.
- `soul.md` (nay tại `skills/tdq-deep/references/soul.md`) là luật gốc đứng trên mọi luật; đổi soul phải có user duyệt — đã được user duyệt tường minh tại Round 1 (`Q2`) của Brief và giữ nguyên vẹn cặp thẻ `<!-- luat-gon:bat-dau --> .. <!-- luat-gon:ket-thuc -->`.
- Ngôn ngữ chia 3 tầng — luật trong `skills/`, `agents/`, chú thích/docstring và chuỗi máy viết TIẾNG ANH; tài liệu user đọc viết theo `doc_lang` (mặc định `vi`). `scripts/i18n_check.py` gác tầng 1–2 — chạm ở mọi tệp `.rs`, `.py`, `.json`, `SKILL.md`, `references/*.md`, `rules/*.md`.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Máy chủ `ubuntu@100.87.73.108` hiện đang offline trên Tailscale (`ssh` exit `255`, lần cuối online cách đây 3 giờ) | Không thể biên dịch trực tiếp binary `linux-x86_64` trên Ubuntu hoặc chạy cài đặt từ xa nếu máy chủ chưa bật lại | Biên dịch `darwin-arm64`, `darwin-x64` (`rustup target add x86_64-apple-darwin`) và `windows-x86_64` (`x86_64-w64-mingw32-gcc`) ngay trên Mac, cài & xác thực user-level Mac trước; thử lại SSH Ubuntu ở cuối `implement`/`qc` — nếu online thì build & cài ngay, nếu vẫn tắt nguồn thì ghi nhận qua `tdq state lech add` kèm gói cài sẵn sàng đồng bộ 1 lệnh |
| Môi trường Mac hiện chưa có `.venv-tokens` chứa `anthropic-tokenizer==0.1.0` | `scripts/token_budget.py` từ chối ước lượng xấp xỉ và thoát mã `3` khi tái khóa 14 tệp `references/*.md` | Khởi tạo `.venv-tokens` bằng `uv venv .venv-tokens && uv pip install --python .venv-tokens/bin/python anthropic-tokenizer==0.1.0` ngay đầu đợt P1 và sửa `skills_and_agents.py:159` tự nhận diện `<ROOT>/.venv-tokens/bin/python` |
| Ngưỡng mật độ token tiếng Việt cao (`2.17–2.30 B/token`) ở `spec-template.md` (`2,995` tok) và `plan-template.md` (`3,039` tok) | Bổ sung hướng dẫn đa miền quá dài sẽ vượt trần cứng `R13 <= 3,500` tokens | Giới hạn phần chèn thêm vào `spec-template.md` `<= 430 B` và `plan-template.md` `<= 410 B`; đặt bảng chi tiết vào 2 tệp tiếng Anh `product-discovery.md` và `expert-personas.md` (`<= 2,800` tok/tệp) |
| Chạy `sync_plugin_scripts.py` sai chiều ghi đè ngược từ `plugins/` về `scripts/` | Mất thay đổi mới nếu sửa ở `scripts/` trước rồi chạy `sync_plugin_scripts.py` | Luôn cập nhật đồng bộ từ nguồn chuẩn và kiểm chứng hai chiều bằng `sync_plugin_scripts.py --check` + `build_agy_plugin.py` |

## 6. QC & Definition of Done
Mọi ngưỡng số BẮT BUỘC có `Đo trước` và `Dự phòng nếu trượt` (R14).

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Ngân sách Always-On & `AGENTS.md` | `AGENTS.md <= 2,468 B` (trần cứng `<= 2,500 B`), tổng Always-On `<= 5,000 B`, `0` từ `"swarm"`, giữ đủ `14/14` chuỗi kiểm thử CI và `i18n_check.py` trả `0` dòng lỗi | `AGENTS.md = 2,484 B` (dư `16 B`); tổng Always-On `= 3,559 B`; `i18n = 0` lỗi trên `32` tệp | Rút gọn cụm từ giải thích phụ trong `AGENTS.md` nhưng giữ nguyên 14 chuỗi bắt buộc và ngưỡng `<= 2` tệp / `<= 30` dòng |
| Q2 | Ngân sách Token `R13` & 3 bản khóa `token-budget.json` | Toàn bộ `14` tệp `skills/*/references/*.md` đạt `<= 3,500 token` (2 tệp mới `<= 2,800 token`) và `< 24,000 B`; cả 3 bản `token-budget.json` khớp SHA-256 từng byte LF; `token_budget.py --kiem` thoát mã `0` | `12` tệp tổng `31,415 token`, cao nhất `presentation-standards.md = 3,196 token` (`10,632 B`); `.venv-tokens` hiện `0` tệp trên Mac | Tạo `.venv-tokens` cài `anthropic-tokenizer==0.1.0` qua `uv`; nếu tệp nào vượt `3,500 token` thì tách bảng ví dụ sang sổ tay phụ thay vì nới trần |
| Q3 | Độ chính xác & Độ trễ Bộ định tuyến 12+1 Miền | Đạt `10/10` (`100%`) trên tập 10 câu benchmark đa miền Việt/Anh, khớp điểm tuyệt đối `100%` giữa Rust và Python, phân giải đúng alias `research-rca -> deep-research`, độ trễ CLI Rust trung vị `<= 8 ms` (tối đa `<= 15 ms`) | Đạt `2/10` (`20%`) trên 10 câu benchmark; độ trễ CLI `tdq` trung vị `3.71 ms` (tối đa `6.93 ms`), Rust binary `2.97 ms`, Python `58.50 ms` | Tinh chỉnh trọng số cụm từ `2+m` và bộ từ khóa ASCII đồng bộ ở cả `scanners.rs` lẫn `tdq_domains.py` tới khi đạt `10/10` mà không gãy 25 câu test cũ |
| Q4 | Bộ kiểm thử Unit & Parity Lõi Rust | `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked` đạt `>= 190` bài test PASS, `0` FAIL trong thời gian `<= 15 s` (bao phủ `EMBEDDED_DOMAIN_PACKS = 12`, `Two-Hat`, `protocol.rs` merge, `is_agy_brain_artifact_target`, `escalate-to-build`, `resolve_memory_home`, `R16/R18/R19/R20-6`) | `172` bài test PASS (`167` lib + `5` bin), `0` FAIL trong `4.75 s` | Sửa dứt điểm logic hoặc kiểu dữ liệu Rust bị lệch trước khi biên dịch bản release; tuyệt đối không xóa hay bỏ qua test cũ |
| Q5 | Bộ kiểm thử Python & Parity Đa Miền | Chạy `uv run --offline --no-project --with pytest` kèm `TDQ_RUST_BIN` đạt `0` FAIL, `0` SKIP trên toàn bộ 6 bộ test cốt lõi hiện có cộng bộ test mới (`>= 140` bài test PASS trong `<= 25 s`), kiểm chứng `TDQ_LOG=0` tắt sạch `stderr` | `116` bài test PASS (`66` subtests), `0` FAIL trong `10.00 s` khi gắn `TDQ_RUST_BIN` (thiếu biến bị skip `10` bài) | Luôn truyền `TDQ_RUST_BIN` trỏ tới binary `2.5.0` vừa biên dịch và chạy `test_state.py` ở chế độ mặc định không ép `TDQ_LOG=0` toàn cục |
| Q6 | Tầng `JARVIS Working Memory` & Chống rò rỉ | `tdq memory show\|remember\|forget\|compact` đạt `100%` test: mỗi tầng `<= 2,600 B` (`<= 30` mục dự án, `<= 24` mục cá nhân), chặn `100%` ghi trực tiếp qua hook, che `100%` mẫu API key/JWT/email/SĐT thật với `0` lần nhận nhầm slug `2026-12-11-0022`, `SessionStart --silent-on-idle` xuất đúng `2 B` (`{}`) | `0` tệp `tdq_memory.py` hiện có; `SessionStart --silent-on-idle` xuất `2 B` (`{}`) | Siết biểu thức chính quy SĐT theo đầu số quốc tế hoặc tiền tố nhãn liên lạc và gọi `compact()` cưỡng bức ngay trước khi ghi đĩa |
| Q7 | Nghiệm thu Thực chiến 6 Kịch bản Đa Miền (`S1`–`S6`) & Hologram | Chạy kịch bản kiểm thử tự động mô phỏng đủ `6/6` luồng (`S1` Robot/Code `R20-6`, `S2` Data/Quant `Decimal` + Hologram, `S3` Design 5 trạng thái, `S4` Deep Research đối chiếu nguồn, `S5` Security + Custom Persona -> Escalate giữ 3 cổng QC, `S6` `L0` `0 ms`); `tdq archify render --type hologram` sinh manifest 3 phần `status=current` và Tailscale HTTPS trả HTTP `200` | `0/6` kịch bản đa miền có test tự động đầu-cuối; `--type hologram` chưa tồn tại; Tailscale Serve đang hoạt động `11` tuyến HTTP `200` | Nếu trình duyệt hoặc mạng ngoại vi gặp trễ, xác minh cấu trúc DOM/CSS `:where(:root)`, manifest `archify verify` và mã HTTP `200` trực tiếp qua máy chủ cục bộ `127.0.0.1` + tuyến Tailscale nội bộ |
| Q8 | Đồng bộ Master Registry, Đóng gói `v2.5.0` & Cài đặt Mac + Ubuntu | Đồng bộ `0` byte lệch giữa 6 bề mặt; `19/19` vị trí phiên bản lên `2.5.0`; `tdq archify sync-master` & `tdq archify status` đạt `current` với `>= 124/124` tệp (`0` gaps, `0` spine errors); cài user-level Mac (`~/.gemini/config/plugins/tdq-workflow-agy`) đạt `tdq --version` = `2.5.0` & `tdq lsp check` ĐẠT; đồng bộ và cài user-level trên `ubuntu@100.87.73.108` nếu SSH kết nối được | Master Registry `123/123` tệp (`75` nút, `0` gaps); Mac đang chạy `2.4.2`; `ubuntu@100.87.73.108` hiện offline (`ssh` thoát mã `255`, offline 3 giờ trước) | Trên Mac biên dịch `darwin-arm64`, `darwin-x64` (`rustup target add x86_64-apple-darwin`) và `windows-x86_64` (`mingw32-gcc`), đóng gói cài đặt xác thực ngay; kiểm lại SSH `100.87.73.108` ở `qc` — nếu vẫn tắt nguồn thì ghi nhận chính thức bằng `tdq state lech add` kèm lệnh đồng bộ một bước khi máy chủ bật lại |

DoD: Toàn bộ `Q1..Q8` đạt PASS bằng lệnh chạy tươi sau chỉnh sửa cuối cùng, kiểm định độc lập bởi `tdq-qc-tester` và `tdq-reviewer` ở mức `ultra` không còn lỗi chặn, `tdq_meta_gate.py` đạt PASS, `0` tệp `.pyc` tồn đọng, và báo cáo 4 phần kèm Archify HTML trả HTTP `200` qua Tailscale Serve.

## 7. Câu hỏi còn mở
(Không có — mọi quyết định phạm vi, cập nhật luật gốc và đích triển khai đã được chốt rõ trong vòng phỏng vấn.)
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-11-0127-tdq-jarvis-v25-build-preview.manifest.json -->
<!-- manifest_digest: 29cae396c26b6a2536e6e833819837c07eec474c8f67bdaa1967cd1d79a5809d -->
<!-- tdq-archify-binding:end -->