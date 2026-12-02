# BRIEF — Nghiên cứu Chi tiết `agent-desktop` và So sánh Hệ sinh thái Computer Use Plugins

Ngày: 2026-12-02 · Slug: `2026-12-02-0129-research-agent-desktop-computer-use` · Lane: `full` · Work kind: `investigate` · Nhánh: `research/agent-desktop-computer-use` (`nhanh_goc`: `dev`)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Nguyên văn

- *"/swarm okay bây giờ mở request resreach internet và resreach chi tiết C:\Users\admin\Documents\agent-desktop và cho tôi kiến trúc, pipeline, list đầy đủ ưu điểm và nhược điểm của nó, và cũng so nó với những computer use plugin khác có gì hơn và có gì thua và report đầy đủ dễ hiểu ra chat cho tôi"*
- **Phân rã mục tiêu & yêu cầu bắt buộc:**
  1. Nghiên cứu chi tiết mã nguồn tại `C:\Users\admin\Documents\agent-desktop` (tuyệt đối chỉ-đọc, không sửa tệp nào trong kho mục tiêu) để làm rõ kiến trúc crate/FFI/adapters, luồng pipeline end-to-end (`observe -> ref -> actionability -> dispatch -> verify -> envelope`), điểm nghẽn và toàn bộ ưu/nhược điểm.
  2. Nghiên cứu trên Internet về `vercel-labs/agent-desktop` (đối chiếu bản local `1.0.2` với bản phát hành công khai `v1.3.1`) và so sánh đa trục với các Computer Use plugins/frameworks khác (Native A11y MCP/CLI, Vision GUI Agents, Hybrid UIA+Vision, và Browser-boundary tools).
  3. Đo thực nghiệm chỉ-đọc không xâm lấn trên máy Windows hiện tại nếu sẵn sàng binary/cargo (kiểm tra `version`, `status`, `list-apps`, đo thời gian và dung lượng snapshot trên một cửa sổ, không thực hiện thao tác click/gõ phá trạng thái) và xuất báo cáo hai vùng dễ hiểu kèm Archify Drill-Down HTML.

## Hiểu & kiến thức

- **Nguồn khảo sát ban đầu (`/swarm` Hydrogen `ad-recon` `#73` + `cu-web-recon` `#74`):**
  - **Mã nguồn nội bộ (`docs/tdq/artifacts/2026-12-02-0129-research-agent-desktop-computer-use/recon-agent-desktop.md`):** Kho `C:\Users\admin\Documents\agent-desktop` mang phiên bản `1.0.2` (`Cargo.toml:10`, Rust 2024, Apache-2.0), tổ chức theo workspace 6 member (`crates/core`, `crates/macos`, `crates/windows`, `crates/linux`, `crates/ffi`, `src/`) với ranh giới đảo ngược phụ thuộc nghiêm ngặt qua trait `PlatformAdapter`. Lõi không nhúng LLM, dùng cây trợ năng OS (`AXUIElement`, `CUIAutomation8` UIA COM, `zbus` AT-SPI2 + X11/Mutter RemoteDesktop), cơ chế ref gắn snapshot `@snapshot_id:eN` (`1 MiB` refmap cap, max `128` snapshot), auto-wait `5000 ms`, `InteractionLease`, 5-point hit-test + occlusion gate, headless theo mặc định (`--headed` tùy chọn) và JSON envelope v2.5.
  - **Nguồn Internet (`docs/tdq/artifacts/2026-12-02-0129-research-agent-desktop-computer-use/recon-computer-use-web.md`):** `vercel-labs/agent-desktop` đạt ~`28,000+` sao GitHub, npm mới nhất `v1.3.1` (~`54.7k` lượt tải/tuần), giảm ~`84%` token so với vòng lặp chụp màn hình (~`273` token snapshot vùng vs `1,036–1,800+` token/ảnh) nhưng mù với `<canvas>`/WebGL/game/UI tự vẽ và bị giới hạn bởi Chromium lazy A11y, Wayland isolation, Windows UIPI/UAC Secure Desktop và macOS TCC. Các nhóm đối chiếu chính gồm Native A11y MCP/CLI (`Windows-MCP`, `terminator`, `Peekaboo`, `macos-ui-automation-mcp`, `Macuse`, `DesktopCommanderMCP`, `nut.js`/`PyAutoGUI`), Vision GUI Agents (Anthropic `computer-use`, OpenAI `CUA`, ByteDance `UI-TARS-desktop`), Hybrid (Microsoft `OmniParser v2` + `UFO2`), và Browser-boundary (`Playwright MCP`, `chrome-devtools-mcp`, `browser-use`).

| Vùng tài nguyên chạm | Phát hiện qua lớp nào | Tác động & quan hệ |
|---|---|---|
| `C:\Users\admin\Documents\agent-desktop\crates\**`, `src\**`, `probes\**`, `docs\solutions\**` | Recon `ad-recon` (read-only) | Đối tượng phân tích kiến trúc, pipeline, giới hạn OS và benchmark nội bộ; tuyệt đối không chỉnh sửa |
| `docs/tdq/artifacts/2026-12-02-0129-research-agent-desktop-computer-use/` | Artifact workspace | Nơi chứa các shard thu thập chứng cứ, kết quả đo thực nghiệm Windows và JSON Drill-Down |
| `docs/tdq/{brief,spec,plan,research,qc,reports}/2026-12-02-0129-research-agent-desktop-computer-use.*` | Pipeline hồ sơ `tdq-deep` | Hồ sơ nghiên cứu theo chuẩn TDQ `investigate`, báo cáo 2 vùng và Archify Drill-Down HTML |

### Năng lực dùng được

| Kỹ năng (`tdq skill --match`) | Phán quyết (`B0`) | Lý do |
|---|---|---|
| `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report` | `NỀN` | Bộ kỹ năng điều phối chuẩn của TDQ Deep Path `investigate` |
| `migrate-agent-settings`, `run-workflow`, `google-antigravity-sdk`, `gemini-api-cli`, `gemini-api-dev` | `KHÔNG` | `khác lĩnh vực` — nhiệm vụ là điều tra nghiên cứu kiến trúc và đối sánh hệ sinh thái Computer Use |

### Phạm vi đã chốt

- **Mặt CHỌN:**
  1. Toàn bộ kiến trúc (Workspace/Crates/Trait Inversion/FFI ABI v6/Platform Adapters macOS–Windows–Linux) và Pipeline end-to-end (Ingress -> Policy -> Observation -> Ref Lifecycle -> Actionability -> Headless/Headed Dispatch -> Post-Action Verify -> JSON v2.5) của `agent-desktop`.
  2. Danh sách đầy đủ, trung thực mọi ưu điểm, nhược điểm, điểm nghẽn và ranh giới bảo mật/OS (kèm đối chiếu chênh lệch giữa bản local `1.0.2` và bản công khai `v1.3.1`).
  3. So sánh đa trục (hơn/thua/khi nào chọn cái nào) với đủ 4 nhóm đối thủ Computer Use (`Native A11y MCP/CLI`, `Vision Agents`, `Hybrid UIA+Vision`, `Browser-boundary`) và đánh giá hướng tận dụng/tích hợp cho Google Antigravity & `TDQ-Workflow`.
  4. Đo thực nghiệm chỉ-đọc, không xâm lấn trên máy Windows hiện tại (`version`, `status`, `list-apps`, độ trễ & kích thước/token snapshot một cửa sổ nếu đã có binary/cargo khả dụng; không thao tác click/gõ làm thay đổi trạng thái desktop).
- **Mặt LOẠI:**
  - Không sửa đổi bất kỳ mã nguồn, cấu hình hay tệp nào bên trong `C:\Users\admin\Documents\agent-desktop`.
  - Không sửa mã sản phẩm trong `plugins/`, `hooks/`, `scripts/`, `skills/` của `TDQ-Workflow-Antigravity` (chỉ xuất hồ sơ nghiên cứu `docs/tdq/` ở chế độ `work_kind=investigate`).
  - Không thực hiện bất kỳ thao tác điều khiển GUI phá hoại hoặc nhập liệu thật làm thay đổi cửa sổ/dữ liệu trên máy người dùng khi đo thực nghiệm.
- **Bối cảnh:** Nghiên cứu R&D cục bộ trên Windows kết hợp chứng cứ đa OS từ codebase và Internet; mức QC `full`.
- **Mức đầu tư suy ra:** đầy đủ — vì phạm vi bao quát cả mã nguồn đa OS, đối chiếu 4 nhóm đối thủ Internet, đánh giá tích hợp hệ sinh thái và đo kiểm thực nghiệm không xâm lấn trên Windows.

### Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ | Yêu cầu gốc đòi hỏi điều tra trực tiếp Internet (đối thủ 2025–2026, benchmark OSWorld, release v1.3.1) kết hợp phân tích sâu mã nguồn local |
| Interview | CÓ | Đã thực hiện `ask_question` làm rõ mục tiêu ứng dụng, 4 nhóm đối thủ so sánh, phạm vi đo thực nghiệm Windows và `muc_qc` |
| QC độc lập (agent) | BỎ | Người dùng chọn `muc_qc = full` tại vòng phỏng vấn (`A4`) |

## Hỏi đáp

- **Vòng 1 (`2026-12-02T01:42:04+07:00` — `ask_question` 4 câu hỏi):**
  - *Câu 1 (Mục tiêu ứng dụng chính):* Người dùng chọn `(Recommended) Toàn diện: vừa hiểu sâu kiến trúc/pipeline, vừa đánh giá hướng tích hợp cho Antigravity & TDQ-Workflow`. -> Bao gồm thêm phần đánh giá khả năng tích hợp (CLI vs C FFI vs Skill/Companion) cho Antigravity & `TDQ-Workflow`.
  - *Câu 2 (Nhóm đối thủ so sánh — multi-select):* Người dùng chọn **cả 4 lựa chọn**: (1) Đủ 3 nhóm `Native A11y/MCP` + `Vision Agents` + `Hybrid`, (2) MCP/CLI Plugins cho Coding Agents, (3) Đối đầu A11y Tree thuần vs Vision/Pixel thuần, (4) Ranh giới Browser vs Desktop (`Playwright MCP`, `chrome-devtools-mcp`, `browser-use`). -> Chạy điều tra sâu đầy đủ cả 4 trục so sánh này.
  - *Câu 3 (Đo thực nghiệm chỉ-đọc trên máy Windows):* Người dùng chọn `(Recommended) Có — chạy đo nhanh không xâm lấn trên máy Windows này (version, status, list-apps, tốc độ & token snapshot thật trên 1 cửa sổ, tuyệt đối không click/gõ phá) nếu đã có binary/cargo sẵn`. -> Chạy thêm pha đo chỉ-đọc an toàn trên Windows và đối chiếu local `1.0.2` vs web `v1.3.1`.
  - *Câu 4 (Mức QC `muc_qc`):* Người dùng chọn `(Recommended) full`. -> Đặt `muc_qc=full` (`QC-I1..I4` + `doc_lint` + `tdq_meta_gate.py`), miễn vòng `ultra` độc lập.
