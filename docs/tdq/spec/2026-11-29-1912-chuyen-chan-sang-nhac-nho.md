# SPEC — Kiểm kê cơ chế chặn cứng TDQ Workflow và đề xuất chuyển sang nhắc nhở & hướng dẫn

Ngày: 2026-11-29 · Bản: 1.0 · Brief: ../brief/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Chế độ: full · Work kind: investigate · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Hiện tại TDQ Workflow đặt nhiều chốt chặn cứng ở hook Rust, hook Python, bộ lọc MCP ngoài và lệnh CLI, gây gián đoạn khi dùng công cụ bên thứ ba như Roblox Studio. Yêu cầu này không sửa mã nguồn mà kiểm kê toàn bộ điểm chặn, phân tích giới hạn của từng host và so sánh ba phương án chuyển sang nhắc nhở kèm hướng dẫn. Kết quả là báo cáo đối chiếu đủ bằng chứng dòng mã và bản trực quan HTML để bạn chốt hướng trước khi chỉnh sửa thật.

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

- **Mục tiêu:** Lập danh mục đầy đủ 100% các điểm chặn cứng (`deny` / `block` / `exit 1-2` từ chối hành động) đang tồn tại trong toàn bộ TDQ Workflow, phân loại nguyên nhân ma sát thực tế (đặc biệt trên Antigravity và MCP bên thứ ba), so sánh 3 phương án kiến trúc chuyển sang `reminder` & `instruct`, và đề xuất 1 phương án khuyến nghị kèm bản đồ chuyển đổi cụ thể theo từng điểm chặn.
- **Trong phạm vi:**
  - Toàn bộ hook Rust trong `hooks/rust/tdq-dispatch/src/` (`pre_tool_use.rs`, `stop_streak.rs`, `pre_invocation.rs`, `post_invocation.rs`, `protocol.rs`, `cli/`).
  - Toàn bộ hook Python fallback trong `hooks/scripts/` (`edit_gate.py`, `bash_gate.py`, `stop_gate.py`, `agy_pretooluse_gate.py`, `agy_stop_gate.py`, `codex_edit_gate.py`, `lsp_gate.py`, `search_gate.py`, `read_gate.py`, `ask_gate.py`, `command_gate.py`, `doc_file_gate.py`, `subagent_stop.py`, `_common.py`).
  - Hệ thống MCP Quarantine & cấu hình P0 (`scripts/mcp_policy.py`, `scripts/defaults/mcp-policy.default.json`, `scripts/tdq_config.py`).
  - Các cổng chặn ở tầng CLI (`scripts/tdq_state.py`, `scripts/doc_lint.py`).
  - Khác biệt giao thức hook giữa 3 host: Antigravity, Claude Code và Codex (khả năng bơm `additionalContext`/`systemMessage` khi `allow` vs bắt buộc `deny`).
  - So sánh 3 phương án thiết kế (`Mềm toàn phần` · `Cân bằng giữ chốt an toàn tối thiểu` · `Chặn có lối thoát nhanh`) và đề xuất 1 phương án khuyến nghị kèm lộ trình triển khai cho request tiếp theo.
- **NGOÀI phạm vi:**
  - Tuyệt đối **không sửa bất kỳ tệp mã nguồn, hook, script, test hay binary nào** trong repo (`hooks/`, `scripts/`, `plugins/`, `tests/`, `skills/`).
  - Không thay đổi cấu hình cục bộ hay máy `haolt`.
  - Không thực thi build Rust hay publish nhánh `main`.

## 1b. Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Nghiên cứu hoàn toàn nội bộ trên mã nguồn TDQ Workflow (hooks Rust/Python, MCP policy, CLI và adapter các host có sẵn trong repo) |
| Interview | CÓ | Đã hoàn tất 1 vòng chốt định hướng 3 phương án, phạm vi toàn hệ thống và mức QC `full` |
| Phân tách subagent khảo sát (`implement`) | CÓ | Tách 3 trục đọc độc lập (Rust `tdq-dispatch` + host protocol / Python fallback hooks + CLI gates / `mcp_policy` + config + `docs/kien-truc.md`) để kiểm kê 100% điểm chặn không sót |
| QC bằng chứng (`QC-I1..I4`) | CÓ | Người dùng chốt `muc_qc=full` — đối chiếu 100% trích dẫn `path:line`, gắn nhãn độ tin cậy và kiểm `git diff` không chạm mã nguồn |
| Báo cáo + Archify HTML (`report`) | CÓ | Đầu ra cốt lõi của request: `docs/tdq/reports/<slug>.md` + bản trực quan `docs/tdq/reports/<slug>.html` |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Sổ bằng chứng chuẩn hóa (mọi phát hiện có `[EV-xxx]` và `path:line`) | `docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/evidence.jsonl` và các shard `*.md` | 100% `[EV-xxx]` trích dẫn trong báo cáo đều tồn tại trong `evidence.jsonl` và khớp dòng thực trên đĩa |
| 2 | Báo cáo kiểm kê & đề xuất thiết kế (4 phần chuẩn + ma trận điểm chặn + so sánh 3 phương án + đề xuất khuyến nghị + lộ trình nâng cấp) | `docs/tdq/reports/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md` | Đủ 100% nhóm cổng trong phạm vi (Rust, Python, MCP, CLI, 3 host), đủ 3 phương án + 1 khuyến nghị, gắn nhãn độ tin cậy `QC-I4`, vượt qua `doc_lint.py` |
| 3 | Báo cáo trực quan Archify HTML (render ở phase `report` theo `investigate-mode.md`) | `docs/tdq/reports/2026-11-29-1912-chuyen-chan-sang-nhac-nho.html` | Tệp tồn tại, dung lượng > 0, liên kết sạch từ báo cáo Markdown |
| 4 | Biên bản QC bằng chứng `QC-I1..I4` | `docs/tdq/qc/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md` | Pass đủ 4 hạng mục `QC-I1`, `QC-I2`, `QC-I3` (đối chiếu phản biện trong phạm vi `full`), `QC-I4` và `git diff --name-only` chỉ nằm trong `docs/` |

## 2b. Ranh giới module

BỎ — `Work kind: investigate` (theo `skills/tdq-conventions/references/investigate-mode.md`, request khảo sát & đề xuất không chỉnh sửa mã nguồn nên bỏ bảng ranh giới module sửa code `§2b`; phạm vi đọc kiểm kê chia thành 3 trục độc lập được chốt ở plan).

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

Miễn bản xem trước HTML Archify trước khi duyệt spec theo `investigate-mode.md`; bản Archify HTML sẽ được xuất một lần duy nhất ở phase `report`. Sơ đồ Mermaid dưới đây mô tả luồng chuyển đổi tư duy kiểm soát mà báo cáo sẽ phân tích và đối chiếu:

```mermaid
flowchart LR
    Call["Lời gọi Tool / MCP / Lệnh CLI"] --> Hook["Hook PreToolUse / Stop / CLI Gate"]
    Hook --> Now["Hiện trạng: Trả deny / block (chặn cứng)"]
    Now --> Friction["Agent bị dừng đột ngột, đòi user chạy lệnh thủ công"]
    Hook --> Prop["Đề xuất: Phân tầng rủi ro"]
    Prop --> Soft["Cổng quy trình & MCP ngoài -> allow + Reminder/Instruct"]
    Prop --> Hard["Tùy phương án: Ranh giới an toàn cốt lõi hoặc opt-in strict"]
    Soft --> Smooth["Agent tự điều chỉnh theo chỉ dẫn, không đứt luồng"]
```

| Khía cạnh | Hiện trạng (Trước) | Thiết kế hướng tới trong đề xuất (Sau) |
|---|---|---|
| Cách phản hồi của hook | Nhiều cổng quy trình, tìm kiếm, MCP ngoài và Stop trả `deny`/`block` cứng | Chuyển đa số cổng sang `allow` kèm `additionalContext` / `systemMessage` (`reminder` + `instruct` hành động cụ thể) |
| Trải nghiệm với MCP bên thứ ba (Roblox, Unity…) | Bị chặn lẻ từng `server::tool`, agent không được tự `approve` | Rà soát cơ chế tin cậy theo server / cấu hình mềm mặc định / nhắc cảnh báo thay vì chặn cứng |
| Điểm mù giữa các host | Rust + Python fallback + 3 host (AGY, Claude Code, Codex) phân mảnh luật chặn | Thống nhất một ma trận phân loại cổng duy nhất và ghi rõ giới hạn giao thức từng host |

## 3. Cách tiếp cận & lý do

- **Chọn:** Kiểm kê toàn hệ thống theo mô hình **Tier 2 (`3` trục đọc độc lập song song, `no_worktree`, `scoped-write` vào `docs/tdq/artifacts/<slug>/`)** trong phase `implement`:
  - **Trục 1 — Rust `tdq-dispatch` & giao thức đa host:** Đọc toàn bộ điểm `deny_with_block` / `block` / `decision` trong `hooks/rust/tdq-dispatch/src/` và đối chiếu định dạng trả về hỗ trợ `reminder`/`instruct` của Antigravity, Claude Code và Codex.
  - **Trục 2 — Python fallback hooks & CLI gates:** Kiểm kê toàn bộ `hooks/scripts/*.py` (`edit_gate`, `bash_gate`, `stop_gate`, `agy_*`, `codex_*`, `lsp_gate`, `search_gate`, `read_gate`, `ask_gate`, `subagent_stop`, `_common`) và các cổng chặn CLI (`tdq_state.py`, `doc_lint.py`).
  - **Trục 3 — MCP Quarantine P0, lịch sử thiết kế & ma trận 3 phương án:** Phân tích sâu `mcp_policy.py`, `mcp-policy.default.json`, `tdq_config.py`, đối chiếu lịch sử quyết định trong `docs/kien-truc.md` (`2026-07-29` → `2026-10-08`), và đánh giá rủi ro/lợi ích cho từng phương án.
- **Vì:** Tách 3 trục rời giúp không tràn ngữ cảnh một agent, mỗi phát hiện đều gắn mã `[EV-xxx]` với `path:line` đối chiếu thẳng trên đĩa, đảm bảo độ phủ 100% trước khi tổng hợp 3 phương án so sánh và 1 đề xuất khuyến nghị.
- **Đã loại:**
  - *Đọc lướt một chiều rồi đề xuất chung chung* — loại vì dễ bỏ sót sự chênh lệch giữa bản Rust `tdq-dispatch` và bản Python fallback (nơi một số chốt chỉ có ở Rust hoặc ngược lại).
  - *Sửa code ngay trong request này* — loại vì người dùng đã yêu cầu rõ "trả ra báo cáo và đề xuất chưa thay đổi gì ở đây".

## 3b. Năng lực & công cụ

Phán quyết chép nguyên văn từ brief `### Năng lực dùng được`:

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-intake`, `tdq-conventions`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-setup`, `tdq-status`, `tdq-lean` | `plugin:tdq-workflow-agy` / `plugin:tdq-workflow` | NỀN | Khung vận hành pipeline TDQ (`full + investigate`) và phân tích độ gọn |
| Đã xét 34 skill khác (gồm 19 skill ẩn trên đĩa + built-in như `gdocs`, `gdrive`, `chrome-devtools`, `gemini-api-*`, …) | user/plugin/built-in | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi

Quy trình tổng hợp kiểm kê và ra quyết định phân tầng cổng trong phase `implement`:

- **Từng bước giải thuật (Step-by-step Execution Logic):**
  1. **Bước 1 (Thu thập & chuẩn hóa điểm chặn):** Quét toàn bộ hàm phát quyết định chặn (`deny`, `block`, `permissionDecision`, `exit != 0` từ chối hành động) trên 3 trục (Rust, Python/CLI, MCP/Config), ghi mỗi điểm chặn thành bản ghi có `id`, `file:line`, `event`, `mã [TDQ:*]`, `điều kiện kích hoạt`, `host chịu ảnh hưởng`, `lối thoát hiện có` vào `evidence.jsonl`.
  2. **Bước 2 (Đối chiếu chéo Rust ↔ Python ↔ Host):** Ghép cặp từng điểm chặn giữa Rust `tdq-dispatch` và Python fallback để phát hiện trùng lặp, lệch hành vi, và khả năng trả về `allow + reminder/instruct` trên từng host (Antigravity, Claude Code, Codex).
  3. **Bước 3 (Phân loại rủi ro & chấm điểm ma sát):** Phân mỗi điểm chặn vào 4 nhóm: (a) Phá hủy dữ liệu / bảo mật cứng, (b) Toàn vẹn trạng thái & ranh giới quyền subagent, (c) Kỷ luật quy trình (search, phase, tick, worklog), (d) Tương tác MCP bên thứ ba; chấm mức ma sát thực tế và khả năng thay thế bằng `reminder`/`instruct`.
  4. **Bước 4 (Tổng hợp 3 phương án & đề xuất khuyến nghị):** Dựng bảng ánh xạ đầy đủ từng điểm chặn dưới 3 phương án (`Mềm toàn phần` / `Cân bằng giữ chốt an toàn tối thiểu` / `Chặn có lối thoát nhanh`), chỉ rõ ưu/nhược điểm, tác động tới `docs/kien-truc.md` (`## Đã chốt`), và lộ trình nâng cấp từng bước cho request triển khai sau.
- **Độ phức tạp tính toán:**
  - Thời gian: $O(F + G)$ với $F$ là tổng số tệp hook/script trong phạm vi (~35 tệp) và $G$ là số điểm chặn trích xuất (~25–45 cổng) — đọc có giới hạn dòng và phân tách 3 trục song song.
  - Không gian: $O(G)$ — lưu trữ sổ bằng chứng `evidence.jsonl` và 3 shard Markdown ngắn gọn trong `docs/tdq/artifacts/<slug>/`.
- **Các ca góc hiểm (Edge Cases & Defensive Handling):**
  - *Host không hỗ trợ bơm ngữ cảnh khi `allow` (như ghi chú về Codex `PreToolUse` trong `docs/kien-truc.md`):* Phải kiểm chứng trực tiếp trong adapter Codex và ghi rõ phương án dự phòng theo từng host thay vì giả định đồng nhất.
  - *Lệch hành vi giữa Rust `tdq-dispatch` và Python fallback:* Ghi tách cột `Rust` và `Python` trong bảng kiểm kê để đề xuất sau sửa đồng bộ cả hai lớp.
  - *Bằng chứng trích dẫn sai dòng hoặc thiếu đối chiếu:* Kiểm tự động `QC-I1` + đọc đối chiếu `QC-I2` trước khi chốt báo cáo.

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ trực quan (Analogy):** Hãy hình dung TDQ Workflow giống một **hệ thống giao thông trong nhà xưởng**: hiện tại rất nhiều ngã rẽ đều đặt **barie khóa cứng** bắt công nhân dừng xe xuống xin chìa khóa quản đốc (như chặn mọi công cụ ghi của Roblox Studio). Đề xuất mới nhằm rà soát lại toàn bộ xưởng: chỗ nào chỉ cần **biển báo + vạch chỉ đường rõ ràng (`reminder` & `instruct`)** để công nhân tự đi đúng làn, và chỗ nào thực sự nguy hiểm mới cần barie (hoặc chỉ hạ barie khi xưởng bật chế độ kiểm soát nghiêm ngặt).
- **Thuật ngữ dự án (Glossary):**
  - `Hard block (deny / block)`: Hook từ chối thực thi lời gọi tool hoặc chặn kết thúc lượt, buộc agent phải dừng hoặc đi đường vòng.
  - `Reminder / Instruct`: Hook vẫn trả `allow` (cho chạy) nhưng bơm tin nhắn hệ thống (`additionalContext` / `systemMessage`) nhắc luật và chỉ dẫn bước tiếp theo để agent tự tuân thủ.
  - `MCP Quarantine (P0)`: Cơ chế cách ly mặc định trong `mcp_policy.py` và `tdq-dispatch` chặn các tool MCP không thuộc danh sách đọc thuần hoặc `trusted_servers` gốc cho tới khi người dùng tự chạy lệnh `approve`.
  - `Hot path Rust (tdq-dispatch)`: Chương trình Rust biên dịch sẵn xử lý hook trong vài mili-giây trước khi rơi về Python fallback.

## 4. Yêu cầu bắt buộc

- Log service bật mặc định: **BỎ** — request này thuộc loại `investigate` (chỉ khảo sát, báo cáo và đề xuất kiến trúc; không tạo hay chỉnh sửa mã nguồn chạy được).
- Không placeholder, không TODO stub, không bịa số liệu hay đường dẫn không có trên đĩa; eval chỉ chạy khi người dùng yêu cầu và đồng ý.
- Kiểm chứng độc lập cho sản phẩm tài liệu theo `QC-I1..I4` (mức `full`), có thể kiểm lại bằng lệnh `doc_lint.py` và đối chiếu `evidence.jsonl` + `git diff --name-only`.
- Mọi thay đổi trong nhánh `docs/chuyen-chan-sang-nhac-nho` chỉ được phép nằm dưới `docs/`.

## 5. Ràng buộc & rủi ro

Ràng buộc kiến trúc phải giữ (chép từ `docs/kien-truc.md`):
- `hooks/` được gọi `scripts/`; `scripts/` không được import `hooks/` — áp dụng làm ràng buộc khi thiết kế phương án đề xuất ở báo cáo.
- `2026-07-29: hook chỉ nhắc và kiểm bằng hiệu ứng thật, không trả deny vì lý do "chưa duyệt"` — mốc tham chiếu lịch sử khi đối chiếu các điểm chặn phát sinh sau này (`2026-10-03`, `2026-10-08`, P0 MCP Quarantine).
- `2026-08-14: skills/tdq-conventions/references/soul.md là luật gốc đứng trên mọi luật; đổi soul phải có user duyệt` — mọi đề xuất đổi nguyên tắc đều phải ghi rõ điểm cần user duyệt trước khi triển khai ở request sau.
- `2026-10-14: mô hình 2 nhánh dev và main` — nhánh hiện tại mở từ `dev` (`docs/chuyen-chan-sang-nhac-nho`), không chạm `main`.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Bỏ sót điểm chặn nằm sâu trong Rust `pre_tool_use.rs` hoặc cổng CLI ít gặp | Báo cáo thiếu, sau này sửa vẫn còn chỗ chặn bất ngờ | Quét đồng thời bằng Grep toàn diện (`deny`/`block`/`exit`) + phân tách 3 trục đọc độc lập + đối chiếu chéo Rust ↔ Python |
| Hạ quá tay một chốt an toàn thực sự mà không cảnh báo rõ | Người dùng chọn phương án mềm mà không lường hết tác dụng phụ (như sửa nhầm `state.json` hay chạy lệnh hủy diệt) | Bắt buộc phân tích rõ ma trận rủi ro / đánh đổi cho cả 3 phương án trong báo cáo |
| Lỡ chạm file ngoài `docs/` trong quá trình khảo sát | Vi phạm cam kết "chưa thay đổi gì ở đây" và kích hoạt failsafe code QC | Mọi subagent dùng `Worktree: none` + `scoped-write` giới hạn trong `docs/tdq/artifacts/<slug>/`; kiểm `git diff --name-only` ở `QC-I1` |

## 6. QC & Definition of Done

Mức QC đã chốt với người dùng: **`full`** (áp dụng khung kiểm chứng tài liệu điều tra `QC-I1..I4` theo `investigate-mode.md`).

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | `QC-I1` — Toàn vẹn bằng chứng & ranh giới file | 100% mã `[EV-xxx]` trong báo cáo tồn tại trong `evidence.jsonl`; 100% trích dẫn `path:line` tồn tại trên đĩa; 0 placeholder; `git diff --name-only dev` chỉ chứa file dưới `docs/` | — | Bổ sung/sửa trích dẫn thiếu, hoàn tác ngay nếu có file ngoài `docs/` |
| Q2 | `QC-I2` — Đối chiếu nguồn trực tiếp (Focused Grounding) | 100% các cặp phát hiện trọng yếu (`Claim <-> path:line`) khớp đúng nội dung thực trong mã nguồn Rust, Python, MCP policy và CLI (0 suy diễn vô căn cứ) | — | Đọc lại trực tiếp dòng nguồn, hiệu chỉnh hoặc hạ bậc phát hiện sai lệch |
| Q3 | `QC-I3` — Phản biện rủi ro & kiểm tra ca góc hiểm đa host | Mỗi điểm chặn đề xuất hạ xuống `reminder`/`instruct` đều nêu rõ rủi ro nếu hạ + khác biệt thực tế giữa Antigravity, Claude Code và Codex | — | Bổ sung phân tích đối chứng và cột giới hạn theo host vào báo cáo |
| Q4 | `QC-I4` & `doc_lint` — Nhãn độ tin cậy & chuẩn tài liệu | Mọi phát hiện lớn gắn nhãn `Verified` / `Single-source` / `Inferred` / `Unverified`; `doc_lint.py` pass exit 0 cho brief, spec, plan, report; xuất thành công Archify HTML ở phase `report` | — | Sửa định dạng tài liệu đến khi `doc_lint.py` thoát 0 và HTML hợp lệ |

**DoD:** Hoàn thành đủ 4 đầu ra ở §2 (`evidence.jsonl`, báo cáo Markdown 4 phần chuẩn + ma trận toàn bộ điểm chặn + so sánh 3 phương án + 1 đề xuất khuyến nghị, Archify HTML, biên bản QC `QC-I1..I4`), toàn bộ Q1–Q4 đạt PASS, và không có bất kỳ thay đổi mã nguồn nào ngoài `docs/`.

## 7. Câu hỏi còn mở

_(Trống — mọi điểm về định hướng 3 phương án, phạm vi toàn hệ thống và mức QC `full` đã được chốt với người dùng.)_
