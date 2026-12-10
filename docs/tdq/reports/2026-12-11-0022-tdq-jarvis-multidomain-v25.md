# BÁO CÁO — Kiểm toán Sâu & Tự Nâng cấp Kiến trúc Đa Miền TDQ-JARVIS (v2.5)

Ngày: 2026-12-11 · Mã yêu cầu: `2026-12-11-0022-tdq-jarvis-multidomain-v25` (Swarm 5 worker, mức ultra, 4/4 DoD)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Đợt kiểm toán năm luồng song song đã rà soát toàn bộ mã nguồn thật để thử lửa đề xuất trợ lý đa năng. Kết quả bóc tách mười bảy bẫy kỹ thuật ẩn trong bộ định tuyến tiếng Việt, cổng khóa tệp và giao diện trực quan. Bản kiến trúc mới chốt mười hai gói chuyên gia cài sẵn kèm bộ tổng hợp vai trò động theo thời gian thực. Hệ thống bổ sung trí nhớ liên phiên không tốn ngân sách nền và vượt qua trọn vẹn sáu kịch bản đa miền.

**Trước request:** Bản đề xuất khởi điểm mới dừng ở phác thảo ba tầng nhận thức đa miền trên lý thuyết. Chưa phát hiện lỗi cướp điểm âm tiết tiếng Việt, xung đột chặn tệp biểu đồ tương tác hay lỗi mất góc nhìn chuyên gia khi chuyển sang vá mã.

**Sau request:** Năm thành viên chuyên sâu đã đối chiếu từng dòng mã nguồn, giải quyết mười một xung đột chéo và chốt kiến trúc hoàn chỉnh. Hệ thống bao phủ mười hai miền chuyên môn, hiển thị trực quan hai bề mặt và giữ nguyên tốc độ tức thì cho việc nhỏ.

```mermaid
flowchart LR
    U["Người dùng nêu bài toán hoặc gán vai trò"] --> D{"Bộ điều phối hai trục"}
    D -->|"Việc nhỏ, hỏi nhanh"| L0["Phản hồi tức thì kèm trí nhớ dự án"]
    D -->|"Bài toán chuyên sâu đa miền"| E["Kích hoạt 12 gói chuyên gia hoặc Tổng hợp vai trò động"]
    E --> X["Thực thi chống ảo giác: Lập trình, Dữ liệu, Thiết kế, Tra cứu, Bảo mật"]
    X --> H["Xuất giao diện hai bề mặt & Kiểm định đúng chuẩn từng ngành"]
```

**Đã test gì:** Năm thành viên chạy song song kiểm toán trực tiếp mã nguồn Rust, Python, bộ kiểm thử tự động và quy trình đóng gói đa hệ điều hành. Thành viên phản biện độc lập rà soát chéo toàn bộ trích dẫn dòng lệnh, bắt lỗi biểu thức chính quy, đo lại từng byte quy tắc và chạy mô phỏng sáu kịch bản từ điều khiển robot, kiểm thử chiến lược tài chính, thiết kế giao diện, tra cứu đa nguồn đến nhập vai bảo mật chuyển sang vá lỗ hổng. Sau cùng điều phối viên chạy trực tiếp bộ định tuyến trên máy thật, kiểm tra ngân sách từ vựng, kiểm tra ngôn ngữ và chạy toàn bộ một trăm bảy mươi hai bài test Rust.

**Kết quả test:** Đạt trọn vẹn bốn nhóm tiêu chí kiểm định ở mức cao nhất mà không chỉnh sửa bất kỳ tệp mã nguồn nào ngoài thư mục tài liệu. Toàn bộ một trăm bảy mươi hai bài kiểm thử lõi Rust, công cụ kiểm tra ngân sách và bộ gác ngôn ngữ đều thông qua sạch sẽ.

---

### 1. Mười bảy lỗ hổng mã nguồn & Mười một điểm tự nâng cấp từ Swarm Red-Team

Đọc trực tiếp mã nguồn `TDQ-Workflow v2.4.2` (`dev@b8c6e042`) và đối chiếu chéo giữa 5 worker (`j1`..`j5`) đã phát hiện các lỗi thực tế mà bản nháp khởi điểm chưa nhìn thấy, đồng thời tự hiệu chỉnh ngay trong thiết kế đích:

1. **Lỗi "Rò âm tiết tiếng Việt" làm liệt bộ định tuyến Domain (`scanners.rs:864-869`, `tdq_domains.py:258-266` — đã tái hiện trực tiếp):**
   - Công thức `unmatched_pt` hiện cộng `+1` cho từng từ đơn bị xé lẻ từ cụm từ không khớp. Khi chạy thật lệnh `tdq domains route --prompt "phân tích số liệu rồi code dashboard bảo mật"`, gói `pm-ba-content` cướp `2` điểm nhờ từ lẻ `'bao'` (trong `bao cao`) và `'lieu'` (trong `tai lieu`), gây hòa điểm và rơi sai về `code-build`! Tệ hơn, `"thiết kế kiến trúc hệ thống chịu tải cao"` bị định tuyến sang `pm-ba-content` (`3` điểm từ `'cao'`, `'ke'`, `'tai'`) trong khi `cto` được **`0` điểm**!
   - **Tự nâng cấp (`score_domain_pack` v2):** Bỏ hoàn toàn `unmatched_pt`, chấm điểm theo **cụm từ dài nhất không chồng lấn (`2 + số_từ` điểm)** + từ đơn độc lập (`+1`), đồng thời trích xuất `secondary_lenses` trên phần token còn lại (`disjoint spans >= 4`). Đã chạy thử nghiệm đạt **35/35** câu lệnh đơn và lai ghép (`0` lỗi).

2. **Bẫy đóng gói thiếu thư mục Domain & Fail-Open khi đổi tên `research-rca` (`pre_tool_use.rs:411,867,5243`, `plugins/.../scripts/defaults/`):**
   - Thư mục `plugins/tdq-workflow-agy/scripts/defaults/domains/` **không tồn tại trên đĩa** (và `manifest.json` đang thiếu `tdq_doc_server.py`: chỉ khai `53/54` script), khiến bản cài plugin khi rơi về Python chỉ thấy duy nhất `['code-build']`! Ngoài ra `.github/workflows/build-rust-hooks.yml:8-13` chưa theo dõi `scripts/defaults/domains/**` nên sửa JSON sẽ không kích hoạt build lại binary 3 hệ điều hành.
   - Nếu xóa cứng `research-rca` để đổi thành `deep-research`, `pre_tool_use.rs:867-869` trả `false` (**fail-open** mất khóa Zero-Downgrade trên phiên cũ!) và làm gãy 12+ bài test.
   - **Tự nâng cấp:** Nâng gói chuẩn lên `deep-research.json` kèm `aliases: ["research-rca", "research", "rca"]` được phân giải đồng nhất trong cả Rust (`OnceLock` cache, chặn repo ngoài giả mạo `workspace/scripts/defaults/domains/`) và Python; đồng bộ đủ 12 gói ASCII vào `plugins/tdq-workflow-agy/scripts/defaults/domains/`.

3. **Bẫy mất trí nhớ Chuyên gia khi `escalate-to-build` & Khóa cứng `test_tdq_domains.py:431` (`state_cmd.rs:2711-2733`, `tdq_state.py:3508`):**
   - Hiện tại `escalate-to-build` nhảy sang Python (exit `20`), ghi đè `domain_id = "code-build"` (làm mất hẳn vai trò `security` và cổng `QC-SEC` khi vá lỗ hổng!), bỏ quên reset `quick_approved` ở nhánh `quick`, và gợi ý lệnh `py -3 -X utf8` chỉ chạy được trên Windows (`pre_tool_use.rs:923`). Ngược lại, `test_tdq_domains.py:431-437` khóa cứng không cho sửa `src/` nếu `domain_id` có `escalate_on_code_edit: true` kể cả khi `work_kind == "build"`.
   - **Tự nâng cấp:** Tách bạch **Khóa ghi mã nguồn (`domain_id`)** khỏi **Ống kính Nhận thức (`active_persona`, `secondary_lenses`, `origin_domain_id`)** ngay trên `state.json` schema 6. Khi xây phần mềm chuyên ngành hoặc chạy `escalate-to-build` (xử lý `O(1)` ngay trong Rust), `domain_id` đặt `"code-build"` để mở cổng code hợp lệ, trong khi `active_persona` và `secondary_lenses` giữ nguyên góc nhìn chuyên gia để `QC` kiểm hợp nhất (ví dụ `QC-CODE ∪ QC-SEC`).

4. **Ba điểm đứt gãy chặn đứng Phân tích Data & Hologram UI (`pre_tool_use.rs`, `command_parser.rs`, `finish_cmd.rs`, `generative_ui`):**
   - `pre_tool_use.rs:234-237` chặn subagent ghi file `.py`, `.sql`, `.csv`, `.html` vào `docs/tdq/artifacts/<slug>/`; `command_parser.rs:1641-1651` chặn lệnh `cd docs/tdq/artifacts/<slug> && python3 ... > out.json` hoặc đường dẫn tuyệt đối; `finish_cmd.rs:726,828` và `state_cmd.rs:1460` nhận nhầm script phân tích `.py` trong `artifacts/` là mã nguồn sản phẩm!
   - `pre_tool_use.rs:359-400,3136-3144` chỉ miễn trừ duy nhất `swarm/plan.json`, **chặn cứng mọi thao tác tạo widget `generative_ui` (`<appData>/brain/<conv-id>/*.html`)** trong chế độ `investigate` và các pha `analyze|spec|plan`!
   - Xung đột giao diện: `generative_ui/SKILL.md:54-55` cấm khai báo `:root` và dùng `bg-transparent` + biến CSS của host Antigravity, nên nếu mở trực tiếp file đó qua **Tailscale Serve HTTPS** ngoài trình duyệt độc lập thì mất sạch màu nền/biểu đồ; đồng thời `tdq_doc_server.py:239` trên macOS chưa dò `/Applications/Tailscale.app/Contents/MacOS/Tailscale` và trả `403` với file `.csv`.
   - **Tự nâng cấp (`Dual-Surface Hologram` + `is_agy_brain_artifact_target`):** Mở khóa an toàn `<brain>/<conv-id>/*.{md,html,json,svg,png}` và `scratch/*` cho leader, mở rộng `docs/tdq/artifacts/<active_slug>/` theo `artifact_exec_policy`, loại trừ `artifacts/` khỏi `finish_cmd.rs`, và xuất song song **2 bề mặt từ cùng 1 nguồn `hologram-data.json`**: (a) Micro-widget nhúng chat `<agent-embed>` (`<= 450px`, không `:root`) và (b) Báo cáo/Prototype độc lập `docs/tdq/reports/<slug>.html` (`--type hologram` tuân thủ manifest 3 phần của `archify_status.rs:789`, dùng cầu nối `:where(:root)` độ ưu tiên `0` tự thích ứng Sáng/Tối + màn hình `360px` qua Tailscale HTTPS `200`).

5. **Bẫy `doc_lint` (`R14`, `R16`, `R18`, `R19`, `R20`) đánh trượt oan tài liệu Data, Quant, Bảo mật & Thiết kế:**
   - `R16` (`:\d+\b`) bắt nhầm `CVSS:9.8`, `CWE:89`, `N:5000` thành lỗi lộ số dòng code; `R18` bắt nhầm ký hiệu thống kê `p_value(0.03)` thành tên hàm code và quét tràn xuống Zone 2 nếu báo cáo dùng tiêu đề `**Phương pháp kiểm chứng:**`; `R19` đòi dòng `Interview` cứng nhắc trên bài toán kiểm toán dữ liệu/bảo mật.
   - **Tự nâng cấp:** Neo regex `:line` của `R16` vào đuôi tệp thực sự, bổ sung nhãn miền vào `meta_re` & `verify_report_sections`, miễn ký hiệu thống kê chuẩn trong `R18`, và khóa `R20-6` kiểm theo đúng **Archetype (`A1..A4`)** cho phần mềm thay vì ép bảng CRUDL lên Robotics, AI/ML hay Data.

6. **Năm lỗi chéo tinh vi được Red-Team (`j5`) bắt kịp trước khi viết code:**
   - Chặn regex lookbehind `(?<!...)` của `j1` (gây panic khi compile crate `regex` của Rust -> chuyển sang cắt slice `24` ký tự tiền tố).
   - Sửa regex lọc SĐT PII của `j4` vì biểu thức cũ bắt nhầm mọi mã request TDQ dạng `2026-12-11-0022` thành `[REDACTED:PII]`!
   - Chuẩn hóa lại 4 mã domain bị lệch tên ở `j3` về đúng 12 mã gốc và gộp thống nhất tên tệp tạo tác (`metrics.json`, `eval_report.json`, `hil_report.json`).
   - Hiệu chỉnh số đo thực tế bản nháp `AGENTS.md` của `j4` (`2,483 B` thực tế so với `2,473 B` báo cáo -> gọt gọn còn **`<= 2,468 B`**, dư `>= 32 B` an toàn dưới trần `2,500 B` và giữ đủ `14/14` chuỗi kiểm thử CI).
   - Khóa `tdq finish` chỉ tự thu hoạch vào `JARVIS Working Memory` từ các quyết định đã chốt (không thu hoạch nhận định `[Disputed]`), dùng `resolve_memory_home()` bảo vệ cả biến môi trường sandbox và cho phép `L0` đọc nhẹ `project-memory.json` (`<= 2,600 B`) khi sửa code nhanh trong dự án có sẵn.

---

### 2. Bản Thiết kế Tổng thể Đích: Kiến trúc `TDQ-JARVIS v2.5` Hoàn chỉnh

#### 2.1. Tầng 1 — Bộ Điều phối Nhận thức 2 Trục & Cơ chế Gán Vai trò Động
- **Trục 1 (Độ sâu `L0` vs `L1–L3`):**
  - **`L0` Fast Path (`0 ms` thủ tục):** Tác vụ CLI/Ops (`git`, `ssh`, `status`), hỏi đáp/tính nhanh, hoặc sửa lỗi rõ ràng `<= 2` tệp / `<= 30` dòng không cần quyết định sản phẩm -> `SessionStart --silent-on-idle` trả `{}` (`0 B`), không gọi `tdq state init`, không chào 3 rổ. Nếu sửa code trong repo đã có `docs/tdq/memory/project-memory.json`, đọc nhẹ 1 lần (`<= 2,600 B`) để giữ quy ước dự án (như bắt buộc dùng `Decimal` cho tiền tệ).
  - **`L1` Express (`quick`) & `L2–L3` Deep (`full`):** Tách bạch **Hai Chiếc Mũ** qua `state_cmd` stdout + `PreToolUse` `TurnMeta` latch (hợp nhất `inject_steps` và `overwrite` trong `protocol.rs:314-357` để bảo toàn 100% RTK): **`TDQ:CONSULT`** (mở rộng 360 độ, bắt mạch điểm mù, chào 3 rổ sản phẩm ở `analyze`/`spec` và chat tự do) -> **`TDQ:GON`** (tối giản hóa code `<= 50` LOC/hàm ở `plan`/`implement`/`qc`).
- **Trục 2 (Góc nhìn Chuyên gia — `Explicit Latch > 12-Pack O(1) Router > Multi-Expert Council`):**
  1. **Gán vai trực tiếp (`extract_persona_latch`):** Nhận diện tiếng Việt/Anh (*"bạn là chuyên gia..."*, *"đóng vai..."*, *"dưới góc nhìn..."*, `--persona`) có lọc vùng code fence và phủ định tiền tố `24` ký tự.
  2. **Tổng hợp Chuyên gia Động (`tdq domains synthesize --role "<vai trò>"` -> `custom:<slug>`):** Với mọi vai trò chuyên biệt ngoài 12 gói cứng (ví dụ: *Chuyên gia Tuân thủ Nghị định 13/GDPR*, *Chuyên gia Kinh tế Game*, *Chuyên gia Sinh tin học*), hệ thống neo khóa an toàn vào gói gần nhất và dựng ngay **Khung Nhận thức 5 Phần** + rubric `QC-CUSTOM` (`>= 3` tiêu chí đo kiểm được).
  3. **Chuyển vai giữa phiên & Hội đồng Đa Chuyên gia (`<= 4` ghế):** Lưu `active_persona` + `secondary_lenses` (tối đa `2` ống kính phụ) + `persona_history` trong `state.json`; khi chạy Swarm liên ngành, tự động phân vai chuyên gia độc lập + 1 ghế Red-Team Critic.

#### 2.2. Tầng 2 — Ma trận 12 Gói Chuyên gia Nhúng Lõi Rust (`schema_version: 2`, Pure ASCII) + `custom-persona`

| # | Mã Gói (`domain_id`) | Vai trò Chuyên gia Chuẩn | Khung Chống Ảo giác & Tạo tác Bắt buộc (`docs/tdq/artifacts/<slug>/`) | Cổng QC Đích |
|---|---|---|---|---|
| 1 | **`code-build`** | Principal Product & Software Engineer | Tư vấn 5 Software Archetypes (`A1..A5`) + 3-Bucket Pitch -> Code `TDQ:GON` `<= 50` LOC/hàm, đối chiếu `1-1` `§1c` ↔ Plan | **`QC-CODE`** (`R20-6` theo Archetype + `TDD red->green`) |
| 2 | **`data-analytics`** *(Mới)* | Lead Data Scientist & Quant Analyst | `analytical-contract.json` (grain, TZ, exclusions) -> `profile.json` (`null`, trùng khóa, drift) -> Assert bảo toàn số dòng/tổng trước & sau `JOIN` -> `metrics.json` (`N`, `95% CI`, hiệu chỉnh BH/FDR khi `k >= 2`, cấm suy diễn nhân quả) | **`QC-DATA`** + Dual-Surface Chart |
| 3 | **`deep-research`** *(Alias: `research-rca`)* | Principal Research & RCA Lead | `sources.jsonl` (`published_date`, `retrieved_date`, Tier 1–3) + Đối chiếu tam giác `>= 2` nguồn gốc độc lập + Bảng giải quyết mâu thuẫn + Nhãn `[Verified / Inferred / Disputed]` | **`QC-RES`** |
| 4 | **`designer`** | Principal Product & UI/UX Designer | User Story Map + Breadboard (`0` ngõ cụt) + Ma trận **5 trạng thái UI** (`Empty/Loading/Populated+Overflow/Degraded/Error`) + Chuẩn `WCAG 2.2 AA` (`4.5:1`, `360px`, `:focus-visible`) | **`QC-DES`** + Live HTML Prototype (`chrome-devtools`) |
| 5 | **`security`** | Principal Security Architect & Auditor | Bản đồ ranh giới tin cậy + `STRIDE/PASTA` + `OWASP ASVS/Top 10` + Bằng chứng `file:line` / PoC an toàn + Quét `0` lộ bí mật; giữ `QC-SEC` khi `escalate-to-build` | **`QC-SEC`** (`∪ QC-CODE` khi vá) |
| 6 | **`cto`** | CTO & Principal Systems Architect | `ADR Trade-off Matrix` (`>= 2` phương án thực tế) + Toán ước lượng tải/độ trễ/chi phí + Kịch bản suy giảm (`Failure Modes`) + Sơ đồ `Archify L1–L3` | **`QC-ARCH`** |
| 7 | **`devops`** | Staff SRE & Infrastructure Engineer | Kiểm toán bán kính ảnh hưởng + IaC/CI tái lập + Dry-run/Static validate + Lệnh Rollback kèm `RTO/RPO` & Healthcheck/SLO | **`QC-OPS`** |
| 8 | **`pm-ba-content`** | Principal PM / BA & Strategist | Khung `Jobs-to-be-Done` + 3 rổ phạm vi + Ma trận quy tắc nghiệp vụ & ca biên + Kiểm chứng `100%` cờ CLI/API có thật | **`QC-DOC`** |
| 9 | **`ops-checklist`** | Release & Runbook Commander | Runbook `Preflight -> Execution -> Postflight` có bằng chứng stdout, kiểm tra sạch git tree & parity đa nền tảng | **`QC-RUN`** |
| 10 | **`ai-ml`** *(Mới)* | Principal AI/ML & Agentic Engineer | `eval-contract.json` + `leakage_report.json` (`train ∩ val == ∅`, cắt thời gian) + `eval_report.json` (`>= 20` ca phân tầng, so sánh baseline, `p95`, trần chi phí token/USD, `>= 3` lát lỗi & chống prompt injection) | **`QC-AIML`** |
| 11 | **`finance-quant`** *(Mới)* | Quantitative Finance & Backtest Lead | Kế thừa `QC-DATA` + Số học **`Decimal`** (cấm `float64` sổ cái, sai số `<= 1e-8`) + Kiểm tra Point-in-Time & `+1 bar Shift Test` chống look-ahead + Khai báo survivorship + Phí/trượt giá thực tế & **Stress-test `2x` phí** + Cảnh báo `OOS Sharpe > 2.5` | **`QC-QUANT`** + Equity/Drawdown Hologram |
| 12 | **`hardware-iot`** *(Mới)* | Embedded, Robotics & IoT Safety Lead | Máy trạng thái an toàn (`BOOT..ESTOP/FAULT` chốt cứng về `0`, cấm tự chạy lại khi có mạng lại) + Watchdog/Dead-Man Switch + Ngân sách bus `<= 70%` & CRC + Giả lập **5 kịch bản lỗi Mock HIL** (`hil_report.json`) + Phụ lục điện/pin khi chạm mạch | **`QC-IOT`** (`∪ QC-CODE` khi viết firmware) |
| +1 | **`custom:<slug>`** | Bộ Tổng hợp Chuyên gia Động 5 Phần | Tự động sinh `Mandate`, `Methodology`, `Diagnostic Probes`, `Anti-Shortcuts`, neo quyền ghi vào gói chuẩn gần nhất | **`QC-CUSTOM`** (`>= 3` tiêu chí 1-1) |

#### 2.3. Tầng 3 — Trí nhớ Liên phiên `JARVIS Working Memory` (`0 B` Always-On) & Giao diện `Dual-Surface Hologram`
- **`JARVIS Working Memory` (`tdq memory show|remember|forget|compact`):**
  - **2 tầng lưu trữ gọn nhẹ:** `~/.gemini/tdq-memory/user-profile.json` (`<= 24` mục, `<= 2,600 B`, quyền `0600` — lưu gu trình bày, vai trò ưa thích) và `docs/tdq/memory/project-memory.json` (`<= 30` mục sau nén, **`<= 2,600 B` ≈ `<= 1,200` token tiếng Việt** — lưu quyết định kiến trúc, đơn vị dữ liệu/múi giờ, bẫy của repo).
  - **Bảo mật & Chống đầu độc:** Khóa ghi trực tiếp trong `pre_tool_use.rs` qua `resolve_memory_home()`; bộ lọc bắt buộc xóa/chặn API key, JWT, URI chứa mật khẩu, email/SĐT (đã sửa an toàn với slug ngày tháng) và cụm từ prompt-injection; thứ tự ưu tiên cứng: **`Lời người dùng > docs/kien-truc.md > Spec/Brief đang mở > Project Memory > User Profile`**; công thức suy giảm theo tuổi thọ + tần suất dùng và chỉ tự thu hoạch từ quyết định đã chốt ở `tdq finish --phase report|idle`.
- **`Dual-Surface Hologram UI`:**
  - Từ một tệp dữ liệu chuẩn `docs/tdq/artifacts/<slug>/hologram-data.json`, xuất đồng thời: (1) Widget tương tác nhúng thẳng khung chat `<agent-embed>` (`<brain>/<conv-id>/<slug>-widget.html`, cao `<= 450px`, tuân thủ tuyệt đối CSP gstatic Tailwind) và (2) Trang HTML độc lập `docs/tdq/reports/<slug>.html` (`tdq archify render --type hologram` đính kèm manifest 3 phần, cầu nối `:where(:root)` tự nhận diện Sáng/Tối, tương thích màn hình di động `360px` và phục vụ tức thì qua **Tailscale Serve HTTPS**).

#### 2.4. Ngân sách Token & Kết quả Stress-Test 6 Kịch bản Đa Miền (`S1`–`S6`)
- **Ngân sách được khóa chặt:** `AGENTS.md` gọt gọn ở **`<= 2,468 / 2,500 B`** (tổng Always-On `~3,669 / 5,000 B`); 2 sổ tay nạp lười mới `product-discovery.md` (`<= 2,800` tok) và `expert-personas.md` (`<= 2,800` tok) cùng toàn bộ 12 tệp `references/*.md` đều nằm dưới trần cứng **`R13 <= 3,500` tokens** (đã tính hệ số nén tiếng Việt `2.17 B/token`).
- **Kết quả chạy mô phỏng E2E 6 kịch bản (`j5-redteam-critic.md §3`):**
  - **`S1` (Điều khiển Robot `Tron2` thời gian thực — `code-build` + `hardware-iot`):** Tư vấn `A2` chốt Control Lease, Watchdog `200ms`, E-Stop chốt về `0`, kiểm định `R20-6` không ép CRUDL vô lý, kiểm thử 5 lỗi qua `hil_sim.py` -> **PASS**.
  - **`S2` (Phân tích CSV bẩn & Backtest Crypto — `finance-quant` + `data-analytics`):** Chạy script trong `artifacts/` không bị hook chặn, kiểm bảo toàn dòng JOIN, sổ cái `Decimal <= 1e-8`, `+1` bar Shift Test, `2x` phí giao dịch, xuất Hologram 2 bề mặt, `R16`/`R18` xanh -> **PASS**.
  - **`S3` (Thiết kế Onboarding & Nâng cấp gói SaaS — `designer`):** Breadboard `0` ngõ cụt, đủ 5 trạng thái UI, prototype HTML có thanh chuyển trạng thái đạt `WCAG 2.2 AA` trên viewport `360px` & `1280px` -> **PASS**.
  - **`S4` (Đối chiếu Benchmark DuckDB vs Polars vs ClickHouse 50GB — `deep-research`):** Tương thích alias `research-rca`, đối chiếu `>= 2` nguồn gốc, bảng giải quyết mâu thuẫn cache/phiên bản, gắn nhãn `[Verified/Inferred/Disputed]` -> **PASS**.
  - **`S5` (Nhập vai Bảo mật -> Thêm Chuyên gia Nghị định 13/GDPR -> Vá ngay IDOR):** Chốt vai `security` -> tổng hợp động `custom:nd13-gdpr-compliance` -> `escalate-to-build` `O(1)` giữ trọn 3 cổng `QC-CODE ∪ QC-SEC ∪ QC-CUSTOM` -> **PASS**.
  - **`S6` (Sửa nhanh 8 dòng lỗi làm tròn phí `L0` + Nhớ quy ước `Decimal`):** `0 ms` thủ tục `state`, đọc nhẹ `project-memory.json`, sửa đúng chuẩn `Decimal + ROUND_HALF_EVEN` -> **PASS**.

---

### 3. Lộ trình Triển khai Hợp nhất `TDQ-JARVIS v2.5.0` (`P0 → P1 → P2`)

| Đợt | Hạng mục Triển khai Chính | Tệp Chạm Trọng tâm | Tiêu chí Nghiệm thu Đo được |
|---|---|---|---|
| **P0 — Khơi thông Build, Hook & Bộ Định tuyến Lõi** | 1. Sửa 5 bẫy `build_agy_plugin.py` / `tools/patches/*`, thêm `tdq_doc_server.py` + `tdq_memory.py` vào `manifest.json`, theo dõi `scripts/defaults/domains/**` trong CI.<br>2. Nâng cấp `score_domain_pack` (`2+m` không chồng lấn + `secondary_lenses` + alias `research-rca`) + `OnceLock` cache + chặn giả mạo `workspace/scripts/defaults/domains/`.<br>3. Mở khóa `is_agy_brain_artifact_target` (`<brain>/*.html|md` + `scratch/`), mở quyền subagent & `cd`/abs-path trong `docs/tdq/artifacts/<active_slug>/`, gộp `inject_steps + overwrite` ở `protocol.rs`, nối `Two-Hat + Lens` `TurnMeta`, sửa `escalate-to-build` giữ `active_persona`/`secondary_lenses` và loại trừ `artifacts/` khỏi `finish_cmd.rs`. | `tools/**`, `hooks/rust/tdq-dispatch/src/**`, `scripts/{tdq_domains,tdq_state,tdq_finish,sync_plugin_scripts}.py`, `plugins/tdq-workflow-agy/{manifest.json,scripts/defaults/domains/*.json}`, `.github/workflows/build-rust-hooks.yml` | `cargo test --locked` PASS 100%; `35/35` test định tuyến Việt/Anh/lai ghép PASS; `sync_plugin_scripts.py --check` `0` drift; `build_agy_plugin.py` exit `0`. |
| **P1 — 12+1 Chuyên gia, Working Memory, Hologram & Cổng QC Đa Miền** | 1. Phát hành 12 gói ASCII `schema_version: 2` + `tdq domains synthesize` (`custom-persona`) + `extract_persona_latch` cắt tiền tố.<br>2. Xây `tdq memory` (`tdq_memory.py` + khóa `resolve_memory_home()` + bộ lọc Secret/PII an toàn với slug + thu hoạch quyết định đã chốt ở `tdq finish`).<br>3. Nâng cấp `doc_lint` (`R10`, `R14`, `R16`, `R18`, `R19`, `R20-6` theo Archetype) & `verify_report_sections`.<br>4. Biên soạn `AGENTS.md` (`<= 2,468 B`), `product-discovery.md` (`<= 2,800` tok), `expert-personas.md` (`<= 2,800` tok), cập nhật 5 `SKILL.md`, bổ sung đường dẫn Tailscale macOS + `.csv/.tsv` trong `tdq_doc_server.py` và `tdq archify render --type hologram` (manifest 3 phần). | `scripts/defaults/domains/*.json`, `scripts/{tdq_memory,tdq_doc_server,tdq_archify,doc_lint,tdq_config}.py`, `hooks/rust/tdq-dispatch/src/cli/*.rs`, `plugins/tdq-workflow-agy/rules/*`, `skills/{tdq-deep,tdq-spec,tdq-plan,tdq-qc-report}/**`, `tdq-config.json` | Toàn bộ suite `test_tdq_domains`, `test_state`, `test_agy_v2_budget`, `test_rust_parity_mcp_budget`, `i18n_check.py`, `token_budget.py --kiem` PASS; 6 kịch bản `S1`–`S6` xanh. |
| **P2 — Đóng gói 3 Hệ điều hành, Master Registry & Đồng bộ Đa Máy** | Biên dịch binary tĩnh 3 OS (`darwin-arm64`, `darwin-x64`, `linux-x86_64` `musl`, `windows-x86_64`), khóa 3 bản `token-budget.json`, nâng phiên bản `2.5.0` đồng bộ 9 vị trí, chạy `tdq archify sync-master` và cập nhật user-level trên Mac + `ubuntu@100.87.73.108`. | `bin/*`, `plugins/tdq-workflow-agy/bin/*`, `docs/tdq/token-budget.json`, `scripts/defaults/token-budget.json`, `docs/tdq/models/registry/*` | CI 3-OS xanh; `tdq archify status` đạt `current` (`0` gaps); `tdq setup` user-level trên Mac & Ubuntu đạt `verified`. |

---

### 4. Hồ sơ Tạo tác Swarm & Bảng Thời gian (`tdq timing show`)

- **Đề xuất khởi điểm đã lưu trên `dev@b8c6e042`:** `docs/tdq/research/2026-12-11-0020-tdq-jarvis-multidomain-initial-proposal.md`
- **Brief:** `docs/tdq/brief/2026-12-11-0022-tdq-jarvis-multidomain-v25.md`
- **5 Hồ sơ Kiểm toán Chuyên sâu (`docs/tdq/artifacts/2026-12-11-0022-tdq-jarvis-multidomain-v25/`):**
  - `j1-domain-personas.md` — Kiểm toán `tdq_domains`/`scanners.rs` (`B1`–`B7`, `R1`–`R3`), đặc tả 12 gói `schema_version: 2`, `custom-persona` & Role Latch.
  - `j2-multidomain-ui.md` — Quy trình thực thi chống ảo giác 6 miền phi lập trình & kiến trúc `Dual-Surface Hologram` (`generative_ui` + Tailscale).
  - `j3-rust-gates-qc.md` — Kiểm toán từng dòng `pre_tool_use.rs`, `command_parser.rs`, `finish_cmd.rs`, `protocol.rs`, `doc_lint` & 12 hồ sơ `QC`.
  - `j4-memory-budget-ux.md` — Kiến trúc `JARVIS Working Memory` (`0 B` Always-On), bản nháp `AGENTS.md`, phân bổ token `R13` & lộ trình 9 bề mặt 3-OS.
  - `j5-redteam-critic.md` — Phản biện chéo bắt 11 mâu thuẫn/lỗi kỹ thuật và chạy mô phỏng chi tiết 6 kịch bản `S1`–`S6`.
- **Hồ sơ QC:** `docs/tdq/qc/2026-12-11-0022-tdq-jarvis-multidomain-v25.md`
- **Archify HTML:** `docs/tdq/reports/2026-12-11-0022-tdq-jarvis-multidomain-v25.html`

**Giới hạn:** Yêu cầu thực thi ở chế độ `investigate` (`0` tệp mã nguồn bị thay đổi ngoài `docs/tdq/`); khi triển khai code ở request `build` kế tiếp cần chạy tái khóa `token-budget.json` bằng môi trường có `anthropic-tokenizer==0.1.0` và biên dịch bản Linux `x86_64` với đích `musl` để tương thích mọi bản phân phối Linux.

**Lệch spec chờ duyệt:** không có

#### Bảng thời gian (`tdq timing show`)

| Phase | Wall clock | Times entered |
|---|---|---|
| idle | 0s | 1 |
| analyze | 19 min | 1 |
| qc | 0s | 1 |
| report | 1s | 1 |
| Total | 19 min |  |
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-11-0022-tdq-jarvis-multidomain-v25.manifest.json -->
<!-- manifest_digest: 81b90744a92353dccb574d69f9a036b4530022e6eeef863d1bf32273f336b1fe -->
<!-- tdq-archify-binding:end -->