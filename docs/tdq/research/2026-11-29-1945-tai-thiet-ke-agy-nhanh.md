# Research T1.3 — AI Systems Architecture & Prompt/Harness Engineering (2025–2026)

> **Task**: `T1.3` (`work_kind=investigate`) · **Request**: `2026-11-29-1945-tai-thiet-ke-agy-nhanh` · **Retrieved**: `2026-11-29`
> **Evidence Shard**: [`t1-3-ai-prompt-research.ev.jsonl`](../artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/t1-3-ai-prompt-research.ev.jsonl) (`EV-W01`–`EV-W11`)

## Tóm tắt dễ hiểu

Nghiên cứu từ các nguồn kỹ thuật chuẩn 2025–2026 (Manus, Anthropic, Google Gemini API, OpenAI, ICLR 2025, arXiv IFScale) hội tụ về 4 nguyên lý trực tiếp giải thích vì sao các coding agent harness rườm rà chạy chậm và hay quên luật — đồng thời chỉ ra kiến trúc tối ưu cho bản tái thiết kế **TDQ-Workflow-Antigravity (TDQ-AGY)**:

1. **Giữ prefix tĩnh tuyệt đối để bảo vệ KV-Cache**: Mọi biến đổi nhỏ ở đầu prompt (như hook bơm `[TDQ:NEXT]` thay đổi theo phase, timestamp, hay đổi thứ tự tool) phá vỡ prefix cache từ token bị đổi trở đi, khiến TTFT tăng vọt và mất mức giảm 75%–95% chi phí input.
2. **Cắt mạnh số lượng luật always-on để tránh "Curse of Instructions"**: Độ tuân thủ đồng thời $N$ luật suy giảm theo hàm mũ $(\text{acc})^N$; trên ngưỡng dày đặc, model rơi vào primacy bias và bỏ sót âm thầm các luật nằm cuối.
3. **Progressive Disclosure cho cả Skill lẫn Tool MCP**: Chỉ nạp mục lục nhẹ (~100 token/skill) ở khởi động; tải thân `SKILL.md`, `references/`, và schema tool MCP (`defer_loading`) hoàn toàn theo nhu cầu thực tế.
4. **Harness tối giản 2 tốc độ & Hook im lặng khi hợp lệ**: Tách rạch ròi giữa **luật xác định (deterministic hooks)** chỉ chặn/in lỗi khi vi phạm và **hướng dẫn xác suất (prompt)** giữ cực gọn; đi thẳng fast path cho tác vụ nhỏ và chỉ bật quy trình sâu + state JSON khi tác vụ dài hoặc rủi ro cao.

---

## Tổng hợp truy vấn & Nguồn đã xác minh

| # | Query (`search_web` / Docs MCP) | Canonical URL (đã xác minh từ redirect) | Góc nghiên cứu | Evidence ID |
|---|---|---|---|---|
| Q1 | `"Context Engineering for AI Agents" Manus KV-cache prefix stability` | https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus | 1. Context & KV-Cache | `EV-W01` |
| Q2 | `Anthropic "Effective context engineering for AI agents" prompt caching` | https://www.anthropic.com/research/effective-context-engineering-for-ai-agents | 1. Context & KV-Cache | `EV-W02` |
| Q3 | `Google Gemini API context caching implicit caching prefix stability prompting guide` + `gemini_get_doc(caching.md)` | https://developers.googleblog.com/gemini-2-5-models-now-support-implicit-caching/ · https://aistudio.google.com/docs/caching | 1. Context & KV-Cache | `EV-W03` |
| Q4 | `LLM instruction following degradation number of instructions system prompt bloat study 2025` + `"IFScale" OR "Curse of Instructions" arxiv 2025` | https://openreview.net/forum?id=R6q67CDBCH | 2. Instruction Dilution | `EV-W04` |
| Q5 | `"IFScale" OR "Curse of Instructions" arxiv 2025 paper instruction following degradation exact findings` | https://arxiv.org/abs/2507.11538 | 2. Instruction Dilution | `EV-W05` |
| Q6 | `Anthropic "Agent Skills" progressive disclosure MCP tool search tool loading` | https://agentskills.io/home | 3. Progressive Disclosure | `EV-W06` |
| Q7 | `Anthropic "Agent Skills" progressive disclosure MCP tool search tool loading` | https://www.anthropic.com/research/advanced-tool-use | 3. Progressive Disclosure | `EV-W07` |
| Q8 | `Anthropic "Building effective agents" OR "Effective harnesses for long-running agents" coding agent` | https://www.anthropic.com/research/building-effective-agents | 4. Minimal-Harness Design | `EV-W08` |
| Q9 | `Anthropic "Building effective agents" OR "Effective harnesses for long-running agents" coding agent` | https://www.anthropic.com/research/effective-harnesses-for-long-running-agents | 4. Minimal-Harness Design | `EV-W09` |
| Q10 | `"Claude Code" best practices OR OpenAI "practical guide to building agents" deterministic hooks vs prompt instructions` | https://code.claude.com/docs/en/best-practices | 4. Minimal-Harness Design | `EV-W10` |
| Q11 | `"Claude Code" best practices OR OpenAI "practical guide to building agents" deterministic hooks vs prompt instructions` | https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf | 4. Minimal-Harness Design | `EV-W11` |

---

## Góc 1 — Context Engineering & KV-Cache Prefix Stability

### 1.1 Manus: Context Engineering for AI Agents (`EV-W01`)
- **Nguồn**: https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus
- **Phát hiện chính**:
  - Trong vòng lặp coding/production agent, tỷ lệ token đầu vào/đầu ra rất lệch (khoảng **100:1**) do liên tục nối thêm tool output và lịch sử quan sát; do đó tỷ lệ trúng KV-cache là yêu cầu kiến trúc cốt lõi quyết định TTFT và chi phí.
  - Prefix caching đòi hỏi **khớp chính xác từng byte từ token 0**. Chỉ một token thay đổi ở đầu prompt (ví dụ timestamp thay đổi theo giây ở đầu system prompt) lập tức hủy toàn bộ cache phía sau, làm tăng vọt độ trễ prefill và chi phí API (có thể tới ~10 lần so với cache hit).
  - Bối cảnh phải tăng trưởng **chỉ-nối-thêm (append-only)** với tuần tự hóa JSON xác định (deterministic key order). Thêm/bớt định nghĩa tool giữa chừng phá cache (Manus giữ cố định danh sách tool ở prefix và kiểm soát bằng logit masking), đồng thời đẩy bộ nhớ lớn ra hệ thống tệp thay vì sửa đổi các khối lịch sử cũ.
- **Hàm ý thiết kế cho TDQ-AGY**:
  - Cấm bơm nội dung động (như timestamp, phase hiện tại, slug request, checklist thay đổi từng lượt) vào phần đầu prompt hoặc `SessionStart`/`PreInvocation` nếu host ghép chúng vào prefix ổn định.
  - Giữ các rule tĩnh và danh sách tool bất biến tuyệt đối trong suốt phiên; chỉ đưa trạng thái động về cuối hoặc đọc từ file trên đĩa khi cần.

### 1.2 Anthropic: Effective Context Engineering for AI Agents (`EV-W02`)
- **Nguồn**: https://www.anthropic.com/research/effective-context-engineering-for-ai-agents
- **Phát hiện chính**:
  - Mục tiêu cốt lõi của Context Engineering là **tìm tập token nhỏ nhất nhưng giàu tín hiệu nhất** tối đa hóa xác suất đạt kết quả mong muốn, chống lại *context rot* (suy giảm độ chính xác truy xuất khi cửa sổ đầy nhiễu).
  - Tách ngữ cảnh thành 2 lớp: **Static Context** (system prompt, định nghĩa tool cốt lõi, tài liệu tham chiếu ổn định — đặt ở đầu để cache) và **Dynamic Context** (trạng thái tác vụ hiện tại, kết quả truy xuất, hội thoại gần nhất — cô lập ở cuối).
  - Với Anthropic prompt caching: cache write tốn ~1.25x (TTL 5 phút) hoặc ~2.0x (TTL 1 giờ), nhưng cache read chỉ tốn **0.1x** (giảm 90%), hòa vốn ngay từ lần tái sử dụng thứ 2.
- **Hàm ý thiết kế cho TDQ-AGY**:
  - Rút gọn toàn bộ rule luôn nạp (`AGENTS.md`, `user_global`) về một lớp Static Context siêu đặc, không chứa trạng thái phiên, không lặp lại nội dung đã có trong skill.
  - Mọi thông tin biến đổi theo lượt phải nằm ở cuối context hoặc chỉ tồn tại trong file đĩa (`state.json`, artifact shards).

### 1.3 Google Gemini API: Implicit Caching & Prefix Stability (`EV-W03`)
- **Nguồn**: https://developers.googleblog.com/gemini-2-5-models-now-support-implicit-caching/ · https://aistudio.google.com/docs/caching · Gemini API Official Guide (`gemini-api-guides/caching.md`)
- **Phát hiện chính**:
  - **Implicit caching** bật mặc định trên Gemini 2.5 trở lên (bao gồm Gemini 3 và Gemini 4), tự động giảm giá input (tới **75%–95%** tùy dòng model) khi prefix trùng khớp đạt ngưỡng tối thiểu (**2.048 token** với Gemini 2.5; **4.096 token** với Gemini 3 và Gemini 4).
  - Yêu cầu giữ cấu trúc `[Static Instructions / Tool Declarations cố định thứ tự / Large Context] + [Dynamic Query]`. Mọi thay đổi ở đầu prompt (khoảng trắng, ngày giờ, ID phiên, hoặc đổi cấu hình `thinking` giữa chừng) đều làm mất cache hit.
  - Trên **Gemini 4** trong vòng lặp multi-turn/agent: hệ thống cache toàn bộ request trước đó khi lượt mới thêm tối thiểu **2.050 token** (tính cả output, thought và kết quả tool); nếu phần thêm nhỏ hơn, hệ thống chỉ re-process lại phần đuôi 2.050 token. Có thể đo trực tiếp bằng `usage.total_cached_tokens`.
- **Hàm ý thiết kế cho TDQ-AGY**:
  - Antigravity chạy trực tiếp trên dòng Gemini hỗ trợ implicit caching. Bất kỳ hook TDQ nào in ra thông điệp động lặp lại ở mỗi `PreInvocation` vừa làm phình cửa sổ ngữ cảnh vừa gây nhiễu/phá ổn định tiền tố.
  - Phải thiết kế hook theo nguyên tắc **im lặng trên đường hợp lệ (silent-on-happy-path)** và giữ thứ tự tool/rule bất biến 100%.

---

## Góc 2 — Instruction Dilution & Prompt Bloat

### 2.1 "Curse of Instructions" — ICLR 2025 / ManyIFEval (`EV-W04`)
- **Nguồn**: https://openreview.net/forum?id=R6q67CDBCH
- **Phát hiện chính**:
  - Xác suất tuân thủ đồng thời toàn bộ $n$ chỉ dẫn độc lập suy giảm theo quy luật nhân tích lũy:
    $$\text{Prompt-level Accuracy}(n) = (\text{Instruction-level Accuracy}(n))^n$$
  - Do độ chính xác trên từng chỉ dẫn giảm dần khi $n$ tăng, lũy thừa $n$ tạo ra **suy giảm theo hàm mũ** ở mức prompt. Thậm chí với chỉ **10 ràng buộc đồng thời** trên ManyIFEval, các model mạnh như GPT-4o từng tụt xuống còn ~15% tỷ lệ đạt toàn phần.
  - Biến nhân quả chính là **số lượng chỉ dẫn riêng biệt cạnh tranh nhau**, không chỉ độ dài token thuần túy.
- **Hàm ý thiết kế cho TDQ-AGY**:
  - Kiến trúc TDQ hiện tại nạp chồng chéo hàng chục quy tắc luôn bật (6-symbol whitelist, 7-rung ladder, 3-tier search, git attribution, working log, hook reminder codes, formatting blocks, MCP-first...). Việc nhồi 25–40 ràng buộc độc lập vào mọi lượt chắc chắn kích hoạt "Curse of Instructions", khiến model vừa suy nghĩ lâu hơn vừa hay quên luật quan trọng.
  - **Ngân sách luật always-on đề xuất**: giữ lớp luôn nạp ở mức tối đa **5–10 bất biến lõi (hard invariants)** không mâu thuẫn nhau; mọi luật theo pha phải chuyển sang nạp đúng pha hoặc chuyển thành kiểm tra bằng mã (hook/validator).

### 2.2 IFScale Benchmark — arXiv:2507.11538 (`EV-W05`)
- **Nguồn**: https://arxiv.org/abs/2507.11538
- **Phát hiện chính**:
  - Đánh giá 20 model hàng đầu từ mức ít đến **500 chỉ dẫn đồng thời**; ngay cả reasoning model mạnh nhất cũng chỉ đạt khoảng **68% accuracy** ở mật độ cực đại.
  - Phân loại 3 đường cong suy giảm: **Threshold Decay** (reasoning models như Gemini reasoning / OpenAI o-series giữ chuẩn cao đến một điểm gãy rồi sụp nhanh kèm phương sai lớn), **Linear Decay** (GPT-4.1 / Claude Sonnet giảm đều tuyến tính), và **Exponential Decay** (tụt sớm ngay từ mật độ thấp).
  - Quanh mốc **150–200 chỉ dẫn**, **primacy bias** chiếm ưu thế: model tuân thủ các luật ở đầu prompt và **bỏ sót hoàn toàn (omission errors)** các luật nằm giữa hoặc cuối prompt.
- **Hàm ý thiết kế cho TDQ-AGY**:
  - Các luật ở cuối `AGENTS.md` hoặc cuối `SKILL.md` dài (như cập nhật working log, tick checkbox plan, kiểm chứng cuối cùng) có nguy cơ bị bỏ sót âm thầm cao nhất khi phiên chạy dài.
  - Phải rút ngắn `SKILL.md` theo từng pha, đặt luật bất biến quan trọng nhất ở đầu, và thay các nhắc nhở dài ở cuối bằng kiểm tra xác định ở cổng hoàn tất (stop/commit validator).

---

## Góc 3 — Progressive Disclosure cho Agent Skills & Tools

### 3.1 Agent Skills & 3-Stage Progressive Disclosure (`EV-W06`)
- **Nguồn**: https://agentskills.io/home
- **Phát hiện chính**:
  - Chuẩn Agent Skills đóng gói tri thức quy trình trong thư mục chứa `SKILL.md` theo 3 tầng mở dần:
    1. **Discovery (Khởi động)**: chỉ nạp metadata cực nhẹ (tên skill + 1 dòng mô tả, khoảng **~100 token/skill**).
    2. **Activation**: chỉ đọc phần thân `SKILL.md` khi yêu cầu người dùng khớp skill.
    3. **Execution**: chỉ đọc `references/`, `assets/` hoặc chạy `scripts/` đúng lúc thực thi cần tới.
- **Hàm ý thiết kế cho TDQ-AGY**:
  - TDQ-AGY đã có cấu trúc `skills/tdq-*/SKILL.md`, nhưng hiện bị phản tác dụng do: (a) quá nhiều skill nhỏ rời rạc làm phình danh mục Discovery, và (b) `AGENTS.md` + `user_global` sao chép trước nội dung skill vào mọi lượt.
  - Hợp nhất các skill trùng lặp/ít dùng, rút gọn mô tả Discovery xuống 1 câu sắc gọn, và giữ thân mỗi `SKILL.md` tinh gọn (đẩy bảng mẫu, tài liệu chi tiết vào `references/`).

### 3.2 Anthropic: Advanced Tool Use & Deferred Tool Search (`EV-W07`)
- **Nguồn**: https://www.anthropic.com/research/advanced-tool-use
- **Phát hiện chính**:
  - Nạp trước toàn bộ JSON schema từ nhiều MCP server dễ tiêu tốn hàng chục nghìn token, tăng độ trễ prefill và làm giảm độ chính xác khi chọn tool.
  - Cơ chế **Tool Search / Lazy Loading** (`defer_loading: true` kết hợp tìm kiếm BM25/regex theo nhu cầu) cho phép agent truy cập thư viện tool lớn mà không làm phình ngữ cảnh và không làm vỡ prefix cache.
- **Hàm ý thiết kế cho TDQ-AGY**:
  - Bề mặt tool MCP của `tdq-workflow-agy_lsp` hiện khai báo rất nhiều tool (~45+ tên tool Lazy) cộng thêm các script CLI phụ trợ. Cần giữ cơ chế lazy-loading, đánh giá cắt bỏ/gộp các tool trùng lặp hoặc ít dùng, và giữ mô tả tham số cực ngắn để giảm nhiễu chọn tool.

---

## Góc 4 — Minimal-Harness Coding Agent Design (2025–2026)

### 4.1 Anthropic: Building Effective Agents (`EV-W08`)
- **Nguồn**: https://www.anthropic.com/research/building-effective-agents
- **Phát hiện chính**:
  - Nguyên tắc số 1: **bắt đầu từ thiết kế đơn giản nhất**, tránh framework cồng kềnh nhiều tầng trừu tượng. Các hệ thống thành công nhất kết hợp các mẫu đơn giản (chaining, routing, parallelization, evaluator-optimizer).
  - Phân biệt rõ **Workflow** (luồng code xác định trước cho tác vụ có cấu trúc lặp lại) và **Agent** (LLM tự chủ gọi tool linh hoạt). Giao diện tool phải sạch, trả dữ liệu có cấu trúc thay vì khối text dài.
- **Hàm ý thiết kế cho TDQ-AGY**:
  - Bỏ ràng buộc cứng "mọi prompt — kể cả câu hỏi hay sửa 1 dòng — đều phải chạy qua `tdq-intake` + khởi tạo state + đổi nhánh".
  - Thiết kế **bộ định tuyến 2 tốc độ (Fast Path vs Deep Path)**: câu hỏi, tra cứu, sửa nhỏ cục bộ chạy trực tiếp trong 1 lượt không tạo file state; chỉ bật Deep Path (`spec -> plan -> implement -> qc -> report`) khi tác vụ đa file, kiến trúc lớn, hoặc rủi ro cao.

### 4.2 Anthropic: Effective Harnesses for Long-Running Agents (`EV-W09`)
- **Nguồn**: https://www.anthropic.com/research/effective-harnesses-for-long-running-agents
- **Phát hiện chính**:
  - Với tác vụ kéo dài qua nhiều phiên/cửa sổ ngữ cảnh, agent gặp bài toán **shift-change** (quên việc đã làm, khám phá lại codebase, tuyên bố xong sớm).
  - Giải pháp là kiến trúc 2 vai (**Initializer** tạo cấu trúc khởi đầu + **Coding Agent** xử lý từng tính năng rời rạc), dùng **bộ nhớ xác định ngoài ngữ cảnh** (Git history + tệp tiến độ **JSON** thay vì Markdown tự do vì LLM ít làm hỏng cấu trúc JSON hơn) và vòng phản hồi kiểm chứng thật (unit test + browser/E2E test).
- **Hàm ý thiết kế cho TDQ-AGY**:
  - Xác nhận giá trị cốt lõi của TDQ cho **Deep Path**: `state.json`, git isolation, và vòng kiểm chứng QC/test thật là hoàn toàn đúng chuẩn 2025–2026 — nhưng chỉ nên kích hoạt cho tác vụ dài/đa phiên, tuyệt đối không áp đặt lên tác vụ ngắn để tránh độ trễ nghi thức (ceremony tax).

### 4.3 Claude Code Best Practices: Deterministic Hooks vs Probabilistic Prompts (`EV-W10`)
- **Nguồn**: https://code.claude.com/docs/en/best-practices
- **Phát hiện chính**:
  - Chỉ dẫn ngôn ngữ tự nhiên trong `CLAUDE.md` / `AGENTS.md` mang tính **xác suất (gợi ý, không phải đảm bảo)** và tự suy yếu khi context dài ra; chúng chỉ nên dùng cho định hướng kiến trúc, quy ước và ngữ cảnh onboarding.
  - Các ranh giới bắt buộc (an toàn git, bảo vệ bí mật, lint/test bắt buộc, chặn lệnh phá hoại) phải đặt trong **deterministic runtime hooks** — thực thi tự động bằng mã và cưỡng chế bằng exit code, không bao giờ bị LLM "quên". Kết hợp giữ sạch context (`/compact`, `/clear`) và cô lập bằng Git worktree.
- **Hàm ý thiết kế cho TDQ-AGY**:
  - Loại bỏ tình trạng "vừa viết luật bằng văn xuôi trong prompt, vừa bơm banner nhắc nhở bằng hook mỗi lượt".
  - Chuyển toàn bộ bất biến cứng sang hook xác định **chỉ phát ra thông báo khi phát hiện vi phạm (fail-closed, zero-output on pass)**; giữ `AGENTS.md` cực gọn chỉ như bản đồ định hướng.

### 4.4 OpenAI: A Practical Guide to Building Agents (`EV-W11`)
- **Nguồn**: https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf
- **Phát hiện chính**:
  - Khuyến nghị tăng độ phức tạp từng bước: bắt đầu bằng single-agent tối giản và chỉ mở rộng sang multi-agent khi biên độ tác vụ thực sự đòi hỏi.
  - Phân rã tác vụ lớn thành các bước nhỏ kiểm chứng được gắn với tool xác định; thiết kế **tool guardrails** (kiểm tra schema, quyền, giới hạn retry/circuit breaker) ở tầng harness thay vì trông chờ lời dặn trong prompt.
- **Hàm ý thiết kế cho TDQ-AGY**:
  - Mặc định chạy single-agent trên Fast Path và tác vụ vừa; chỉ kích hoạt multi-agent Shard+Merge hoặc subagent chuyên biệt cho Deep Path có nhiều trục song song rõ ràng.
  - Mọi giới hạn an toàn và kiểm chứng chuyển vào lớp guardrail/validator nhẹ thay vì tăng số dòng prompt.

---

## Ma trận tổng hợp thiết kế đề xuất cho TDQ-AGY thế hệ mới

| Trục kiến trúc | Anti-pattern hiện tại gây chậm/nặng | Chuẩn 2025–2026 đã chứng minh | Hành động thiết kế cho TDQ-AGY |
|---|---|---|---|
| **Prefix & KV-Cache** | Hook bơm `[TDQ:NEXT]` / `[TDQ:GON]` lặp đi lặp lại mỗi `PreInvocation` | Prefix byte-stable từ token 0; dynamic data ở cuối hoặc trên đĩa (`EV-W01`, `EV-W02`, `EV-W03`) | Hook im lặng tuyệt đối khi hợp lệ; bỏ bơm banner mỗi lượt; chỉ xuất tín hiệu khi chuyển pha hoặc có lỗi vi phạm |
| **Rule Budget** | Nhồi hàng chục quy tắc chồng chéo giữa `user_global`, `AGENTS.md`, `tdq-conventions` | Giới hạn chặt số chỉ dẫn đồng thời để tránh Curse of Instructions & Primacy Bias (`EV-W04`, `EV-W05`) | Cắt lớp always-on xuống <= 8 bất biến lõi; gộp/xóa trùng lặp giữa `user_global` và `AGENTS.md` |
| **Skills & MCP Surface** | Nhiều skill trùng lặp + nội dung skill bị copy sẵn vào rule gốc | 3-stage Progressive Disclosure + Deferred Tool Loading (`EV-W06`, `EV-W07`) | Giữ Discovery cực gọn (~100 token/skill), nạp thân `SKILL.md` theo pha, giữ MCP tools lazy và tinh giản tool ít dùng |
| **Execution Routing** | Mọi prompt đều qua `tdq-intake` + init state + gate | 2 tốc độ: Fast Path tối giản vs Deep Path có JSON state + E2E QC (`EV-W08`, `EV-W09`, `EV-W11`) | Mở Zero-Ceremony Fast Path cho Q&A/sửa nhỏ; giữ full pipeline cho tác vụ phức tạp/đa phiên |
| **Enforcement Model** | Trông chờ LLM nhớ hàng loạt luật văn xuôi rồi nhắc lại bằng banner | Tách rạch ròi Deterministic Hooks (cưỡng chế cứng) vs Prompt (định hướng nhẹ) (`EV-W10`, `EV-W11`) | Chuyển bất biến cứng (git safety, secret check, state schema) sang hook xác định im lặng; bỏ văn xuôi dư thừa trong prompt |
