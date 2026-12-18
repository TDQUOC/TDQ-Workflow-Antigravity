# PLAN — Nghiên cứu chuẩn trình bày súc tích, thân thiện và dễ hiểu cho Antigravity trong TDQ-Workflow

Ngày: 2026-12-18 · Spec: ../spec/2026-12-18-0500-research-friendly-concise-ai-presentation.md (bản 1.1, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: subagent — Mô phỏng `tdq bench mo-phong --mac-dinh --he-so-agent 1.5` đạt `T_team = 58.0 phút` vs `T_main = 60.0 phút` (`Winner: đội`, chênh lệch `2.0 phút`, `3/5` giao subagent cho `T1.1`/`T3.1`/`T3.2` & `2/5` giữ trên điều phối viên có MCP `tavily-primary`) (MẶC ĐỊNH lúc duyệt nếu user không đổi; user được đổi qua `--mode`)
Trạng thái plan: CHỜ DUYỆT <!-- i18n-allow -->

> **Tóm tắt dễ hiểu:** Kế hoạch chia đợt nghiên cứu thành ba chặng rõ ràng và hoàn toàn chỉ đọc, giữ nguyên mã nguồn hệ thống. Chặng đầu kiểm tra nguyên nhân gốc trong quy trình hiện tại song song với tìm kiếm các chuẩn viết súc tích, thân thiện ngoài kho. Chặng hai tổng hợp quy tắc cho cả người mới lẫn chuyên gia cùng năm cặp ví dụ tiếng Việt Trước và Sau. Chặng cuối kiểm định độc lập mức nghiêm ngặt nhất rồi báo cáo đầy đủ ngay trong chat.

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> Không mở Swarm mới (user không yêu cầu `/swarm` ở lượt này); Wave 1 chạy song song `T1.1` (`tdq-explorer`, `workspace: "inherit"`) và `T1.2` (Điều phối viên + `tavily-primary`), Wave 2 điều phối viên tổng hợp, Wave 3 chạy kiểm định độc lập `ultra` (`tdq-qc-tester` + `tdq-reviewer`) rồi xuất báo cáo, tất cả dùng mặc định `inherit`. User có thể đổi `model` / `effort` hoặc mode lúc duyệt plan.

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` (Wave 1: `T1.1` || `T1.2`) | `tdq-explorer` (`workspace: "inherit"`) + Điều phối viên/`tavily-primary` | `inherit` | `high` | Chia đôi đọc-chỉ: kiểm toán mã nguồn TDQ song song nghiên cứu chuẩn ngoài kho |
| `implement` (Wave 2: `T2.1`) | Điều phối viên + `tavily-primary` | `inherit` | `high` | Hợp nhất chứng cứ, lập Bảng Mâu thuẫn 2 chiều, bộ luật kép và `5/5` mẫu tiếng Việt |
| `qc` (Wave 3: `T3.1`) | `tdq-qc-tester` + `tdq-reviewer` (Red-Team) | `inherit` | `xhigh` | Kiểm định độc lập `QC-RES` (`ultra`), rà URL sống, đối tượng kép và ranh giới chỉ-đọc |
| `report` (Wave 3: `T3.2`) | Điều phối viên + `tdq-explorer` | `inherit` | `high` | Xuất báo cáo Markdown, giao diện HTML Drilldown, Tailscale nội bộ và trình bày đủ trong chat |

## Thiết kế Trước vs Sau
Đối chiếu `Spec §2c`:

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Định vị nguyên nhân | Chưa rõ độ cứng đến từ công cụ nén dòng lệnh, hook hay luật nền | Có bản đồ nguyên nhân theo từng dòng tệp, tách rõ điểm khởi phát và điểm biểu hiện |
| Căn cứ chuẩn ngoài kho | Thiếu chuẩn quốc tế được đối chiếu chéo để cân bằng ngắn gọn và ấm áp | Đủ mười nguồn uy tín trở lên, mỗi luận điểm ngoài kho có từ hai nguồn độc lập |
| Khung trình bày theo đối tượng | Ép ngắn hoặc nhiều ký hiệu kỹ thuật khiến người mới khó nắm, chuyên gia mất nhịp | Bộ luật đối tượng kép giúp người mới hiểu ngay mà chuyên gia vẫn quét nhanh trong vài giây |
| Bộ mẫu tham chiếu tiếng Việt | Chưa có cặp đối chiếu cụ thể cho năm bối cảnh hội thoại thực tế | Đủ năm cặp Trước và Sau tiếng Việt bám sát báo cáo thật và gắn thẻ rõ phần suy luận |

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Bất biến chỉ-đọc (`Work kind: investigate`): `0` chỉnh sửa đối với mã nguồn vận hành, `rules/`, `skills/`, `hooks/`, `scripts/` hoặc template ngoài `docs/tdq/` và `docs/workinglog/`; giữ nguyên `K-1..K-5` (`schema_version=6`, `hooks.json 3/5`, tách Zone 1/2); chạy Python với `-B` (`0 .pyc`), `TDQ_LOG=0` khi parse JSON; **100% luận điểm** gắn thẻ `[Verified]`/`[Inferred]`/`[Disputed]`; mọi luận điểm ngoài kho có `>= 2` nguồn `Tier 1/2` độc lập và `http_status == 200`.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `shard1_tdq_rca(md, ev)` (`rtk`/`caveman`/`AGENTS.md`/hook/`R16-R18`/`reports/`, Point-of-Commitment vs Manifestation) | `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/shards/shard-1-tdq-rca.md`, `shard-1.ev.jsonl` (`T1.1`) | `T2.1`, `T3.1`, `T3.2` |
| `shard2_sota_standards(sources, md, ev)` (`>= 10` nguồn `Tier 1/2`, `>= 2` nguồn/luận điểm, `http_status==200`, `version_cutoff`, phản chứng) | `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/sources.jsonl`, `shards/shard-2-sota-standards.md`, `shards/shard-2.ev.jsonl` (`T1.2`) | `T2.1`, `T3.1`, `T3.2` |
| `synthesized_research_and_vi_templates(ev, res, tpl)` (Bảng Mâu thuẫn 2 chiều, Bộ luật Newbie+Master, `5/5` Trước/Sau, Ma trận Tác động) | `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/evidence.jsonl`, `docs/tdq/research/2026-12-18-0500-research-friendly-concise-ai-presentation.md`, `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/reference-templates-vi.md` (`T2.1`) | `T3.1`, `T3.2` |
| `verified_ultra_qc(qc_md)` (`QC-RES` `ultra`: `0 CRIT/HIGH/MED`, `0` link chết, `0` diff ngoài `docs/tdq/`) | `docs/tdq/qc/2026-12-18-0500-research-friendly-concise-ai-presentation.md` (`T3.1`) | `T3.2` |
| `verified_final_report(dd, md, html, man)` (Báo cáo `.md`, Drilldown HTML `current`, Tailscale `HTTP 200`, tóm tắt đầy đủ trong chat) | `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/report-drilldown.json`, `docs/tdq/reports/2026-12-18-0500-research-friendly-concise-ai-presentation.{md,html,manifest.json}` (`T3.2`) | Kết thúc request |

## P1 — Wave 1: Kiểm toán Mã nguồn TDQ & Nghiên cứu Chuẩn Quốc tế (2 nhánh đọc-chỉ song song)
<!-- i18n-allow: Per-Task Mini-Spec (<= 30 lines/task, cap 35) -->

- [x] **T1.1** (e12m) Shard 1 (`Kiểm toán RCA nội bộ TDQ-Workflow`): Đọc-chỉ kiểm chứng chuỗi tạo giọng văn gồm `rtk_integration.py`, `rtk.rs`, `caveman_config.py`, `tdq_mcp_shrink.py`, `AGENTS.md`, `domain-deep-workflow.md`, `soul.md`, `presentation-standards.md`, `interview.md`, `product-discovery.md`, `session_start.rs`, `pre_tool_use/mod.rs`, `vi_prose.rs`, `gate_guidance.json` và tối thiểu `3` báo cáo `docs/tdq/reports/*.md` gần đây; tách bạch rõ Point-of-Commitment vs Manifestation kèm `file:line`, khẳng định ranh giới `rtk`/`caveman` (chỉ nén CLI/MCP) so với thủ phạm gây văn phong cứng/khó hiểu và gắn thẻ epistemic `100%` — Test: `TDQ_LOG=0 python3 -B -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/shards'); md=p.joinpath('shard-1-tdq-rca.md').read_text('utf-8'); rows=[json.loads(x) for x in p.joinpath('shard-1.ev.jsonl').read_text('utf-8').splitlines() if x.strip()]; ver=[r for r in rows if r.get('status')=='[Verified]']; assert len(ver)>=10 and all(k in md for k in ('rtk','caveman','AGENTS.md','presentation-standards.md','vi_prose.rs','Point-of-Commitment'))"`
  - Req: `§1c#M1` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ mã nguồn, `rules/`, `skills/`, `hooks/`, `scripts/`, không suy đoán `file:line` khi chưa đọc file
  - Chạm: `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/shards/shard-1-tdq-rca.md`, `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/shards/shard-1.ev.jsonl`
  - Sinh ra: `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/shards/shard-1-tdq-rca.md`, `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/shards/shard-1.ev.jsonl`
  - Cần: Không
  - Giao tiếp: Consumes: `plugins/tdq-workflow-agy/{rules,scripts,skills}/**`, `hooks/rust/tdq-dispatch/src/**`, `tools/patches/gate_guidance.json`, `docs/tdq/reports/*.md` | Produces: `shard1_tdq_rca(md, ev)`
  - Neo & Công cụ: Gọi `tdq-explorer` (`workspace: "inherit"`, `no_worktree + evidence`) đọc trực tiếp và trích dẫn `file:line` thật
  - Trước → Sau: Chưa tách rạch ròi vai trò `rtk`/`caveman` vs rule/hook/linter → Hồ sơ RCA nội bộ `>= 10` mục `[Verified]` chỉ rõ điểm phát sinh và điểm biểu hiện
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T1.1`, HỆ THỐNG PHẢI tách bạch Point-of-Commitment vs Manifestation bằng `file:line` thật, khẳng định đúng ranh giới `rtk`/`caveman` và gắn `100%` thẻ `[Verified/Inferred/Disputed]`
  - Logic cốt lõi: Kiểm tra cả ba tầng: nạp ngữ cảnh nền (`AGENTS.md`, `session_start.rs`, `gate_guidance.json`), định hình phản hồi (`presentation-standards.md`), và cổng kiểm chữ (`vi_prose.rs`, `rtk`/`tdq_mcp_shrink.py`).
  - Ca góc hiểm & Assert: Phân biệt rõ luật chỉ ép trên tệp `.md` (`R16`/`R18`) so với hiệu ứng lây nhiễm phong cách điện tín lên chat trực tiếp · `assert len(ver) >= 10`
  - Dùng: `tdq-explorer`
  - Để: Khảo sát sâu chỉ-đọc toàn bộ hệ thống rule, hook, `rtk`/`caveman`, `R16`/`R18` và mẫu báo cáo thật | Ra: `shard-1-tdq-rca.md` và `shard-1.ev.jsonl` | Kiểm: Test kiểm `>= 10` `[Verified]` và đủ từ khóa RCA PASS | Không dùng cho: Không tìm nguồn web bên ngoài hoặc sửa mã nguồn TDQ

- [x] **T1.2** (e14m) Shard 2 (`Nghiên cứu Chuẩn Quốc tế, UX Writing & Giọng AI Đa nguồn`): Truy xuất qua `tavily-primary` (dự phòng `search_web`) tối thiểu `10` nguồn `Tier 1/2` trên `4` trục (`ISO 24495-1`/`plainlanguage.gov`/`GOV.UK`; `NNg` Progressive Disclosure/Inverted Pyramid/`Diátaxis`; `Google Material/Conversation Design` & `Microsoft`/`Mailchimp` Voice-Tone; kỹ thuật điều khiển giọng/độ ngắn LLM của Anthropic/OpenAI); bảo đảm `>= 2` nguồn `Tier 1/2` độc lập cho **từng luận điểm ngoài kho**, kiểm chứng live `http_status == 200`, ghi `version_cutoff`, chứng cứ bác bỏ, mâu thuẫn giữa các nguồn ngoài và gắn thẻ epistemic `100%` — Test: `TDQ_LOG=0 python3 -B -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation'); srcs=[json.loads(x) for x in p.joinpath('sources.jsonl').read_text('utf-8').splitlines() if x.strip()]; ev=[json.loads(x) for x in p.joinpath('shards/shard-2.ev.jsonl').read_text('utf-8').splitlines() if x.strip()]; req={'title','url','origin','tier','date','version_cutoff','summary','http_status'}; assert len(srcs)>=10 and all(req<=set(s) and s.get('http_status')==200 for s in srcs) and len({s['origin'] for s in srcs})>=2 and len(ev)>=8"`
  - Req: `§1c#M2` · Ngoài phạm vi: `GIỮ NGUYÊN` mã nguồn, tuyệt đối không đưa nguồn link chết, nguồn blog yếu không thuộc `Tier 1/2` hoặc gộp trích dẫn thiếu đối chiếu
  - Chạm: `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/sources.jsonl`, `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/shards/shard-2-sota-standards.md`, `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/shards/shard-2.ev.jsonl`
  - Sinh ra: `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/sources.jsonl`, `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/shards/shard-2-sota-standards.md`, `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/shards/shard-2.ev.jsonl`
  - Cần: Không
  - Giao tiếp: Consumes: Tài liệu chính thống ngoài kho qua `tavily-primary` và xác thực HTTP | Produces: `shard2_sota_standards(sources, md, ev)`
  - Neo & Công cụ: Dùng `tavily-primary` (`search`/`extract`) và kiểm tra live `HTTP 200` bằng Python/curl cho mọi URL trước khi chốt `sources.jsonl`
  - Trước → Sau: Mới có khung tham khảo sơ khởi thiếu kiểm chứng URL và đối chiếu phản biện → Sổ nguồn `>= 10` tài liệu `Tier 1/2` sống `100%` kèm bằng chứng bác bỏ và mâu thuẫn chuẩn
  - Tiêu chí chấp nhận (EARS): LUÔN bảo đảm mỗi luận điểm chuẩn ngoài kho có `>= 2` `origin` `Tier 1/2` khác nhau, `http_status == 200`, đủ `version_cutoff` và `100%` gắn `[Verified/Inferred/Disputed]`
  - Logic cốt lõi: Thu thập song song nguồn chuẩn ngôn ngữ công quyền (`ISO 24495-1`, `GOV.UK`, `plainlanguage.gov`), chuẩn UX đọc lướt (`NNg`, `Google`, `Microsoft`) và chuẩn prompt giọng điệu AI, đối chiếu điểm xung đột như độ dài cố định vs ngữ cảnh hóa.
  - Ca góc hiểm & Assert: Loại ngay URL redirect 403/404/paywall và ghi nhận rõ giới hạn phiên bản (`version_cutoff`) với hướng dẫn prompt LLM · `assert len(srcs) >= 10 and len(ev) >= 8`
  - Dùng: `tavily-primary` (mcp)
  - Để: Tìm kiếm và trích xuất nội dung gốc chuẩn quốc tế đa nguồn về Plain Language, UX Writing và AI Voice | Ra: `sources.jsonl`, `shard-2-sota-standards.md`, `shard-2.ev.jsonl` | Kiểm: Test JSONL schema, `http_status==200` và `>= 8` bản ghi PASS | Không dùng cho: Không khảo sát nội bộ TDQ thay cho `T1.1`

**Xong P1 khi**: Cả `T1.1` và `T1.2` hoàn tất `5` tệp tách rời không trùng ghi, PASS mọi assertion tự kiểm và giữ `0` sửa đổi ngoài `docs/tdq/`.

## P2 — Wave 2: Tổng hợp Bộ luật Kép, Mâu thuẫn 2 Chiều & 5/5 Mẫu Tiếng Việt

- [x] **T2.1** (e14m) Hợp nhất chứng cứ, xây Bảng Mâu thuẫn 2 chiều, Bộ luật Newbie+Master, `5/5` Mẫu Tiếng Việt & Ma trận Tác động: Hợp nhất `shard-1.ev.jsonl` + `shard-2.ev.jsonl` thành `evidence.jsonl` không trùng ID; viết `docs/tdq/research/2026-12-18-0500-research-friendly-concise-ai-presentation.md` đủ `RCA`, chuẩn SOTA, **Bảng Mâu thuẫn 2 chiều** (xung đột giữa các nguồn ngoài lẫn xung đột với luật TDQ hiện hành), **Bộ luật đối tượng kép** (mở đầu dễ hiểu cho Newbie mà không giảng giải lê thê làm loãng mật độ quét của Master), **Ma trận Tác động** (`Áp dụng gì → Giải quyết nút nào → Cải thiện cụ thể cho Newbie & Master`); biên soạn `reference-templates-vi.md` phủ `5/5` bối cảnh chat (`1A`) kèm `5/5` cặp Trước → Sau lấy từ nguồn thật (`docs/tdq/reports/*.md`, `gate_guidance.json`, mẫu `WRONG` trong `presentation-standards.md`) và gắn `[Inferred]` cho ngữ cảnh `L0`/tiến độ không lưu vết; pass `tdq lint` trên `research/*.md` — Test: `TDQ_LOG=0 python3 -B -c "import json,pathlib,subprocess; p=pathlib.Path('docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation'); ev=[json.loads(x) for x in p.joinpath('evidence.jsonl').read_text('utf-8').splitlines() if x.strip()]; ids=[r['id'] for r in ev]; res=pathlib.Path('docs/tdq/research/2026-12-18-0500-research-friendly-concise-ai-presentation.md').read_text('utf-8'); tpl=p.joinpath('reference-templates-vi.md').read_text('utf-8'); assert len(ids)==len(set(ids)) and len(ev)>=18 and all(k in res for k in ('Verified','Mâu thuẫn','Ma trận','Newbie','Master')) and all(k in tpl for k in ('Trước','Sau','[Inferred]')); subprocess.run(['tdq','lint','docs/tdq/research/2026-12-18-0500-research-friendly-concise-ai-presentation.md'],check=True)"`
  - Req: `§1c#M3, §1c#M4, §1c#M5` · Ngoài phạm vi: `GIỮ NGUYÊN` mã nguồn TDQ, cấm viết mẫu tiếng Anh dịch thô hoặc giảng giải dài dòng làm phình khối quét cho Master
  - Chạm: `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/evidence.jsonl`, `docs/tdq/research/2026-12-18-0500-research-friendly-concise-ai-presentation.md`, `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/reference-templates-vi.md`
  - Sinh ra: `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/evidence.jsonl`, `docs/tdq/research/2026-12-18-0500-research-friendly-concise-ai-presentation.md`, `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/reference-templates-vi.md`
  - Cần: `T1.1, T1.2`
  - Giao tiếp: Consumes: `shard1_tdq_rca(md, ev)`, `shard2_sota_standards(sources, md, ev)` | Produces: `synthesized_research_and_vi_templates(ev, res, tpl)`
  - Neo & Công cụ: Tổng hợp trên điều phối viên, kiểm tra bổ sung nguồn nếu phát hiện khoảng trống qua `tavily-primary` và chạy `tdq lint`
  - Trước → Sau: Hai nhánh chứng cứ rời → Bộ hồ sơ nghiên cứu toàn diện kèm Bộ luật kép, Bảng Mâu thuẫn 2 chiều, Ma trận Tác động và `5/5` mẫu Trước/Sau tiếng Việt tự nhiên
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T2.1`, HỆ THỐNG PHẢI hợp nhất `>= 18` bằng chứng không trùng ID, phủ `5/5` bối cảnh `1A` kèm `[Inferred]` đúng quy ước và đạt `tdq lint` exit `0`
  - Logic cốt lõi: Kết cấu mỗi mẫu `Sau` theo 3 lớp mềm: Câu chốt ấm áp `1-2` dòng cho Newbie thấy ngay kết quả → Nhóm ý gãy gọn hoặc bảng đối chiếu cho Master quét 3 giây → Lối mở sâu tùy chọn.
  - Ca góc hiểm & Assert: Phân tích rõ mâu thuẫn giữa giới hạn từ cơ học (`<= 35` từ/câu, `<= 3` backtick) với việc ép nén danh từ khiến câu mất tự nhiên · `assert len(ids) == len(set(ids)) and len(ev) >= 18`
  - Dùng: `tavily-primary` (mcp)
  - Để: Bổ sung hoặc kiểm chéo nguồn chuẩn nếu phát sinh câu hỏi mới khi lập Bảng Mâu thuẫn 2 chiều | Ra: `evidence.jsonl`, `research/*.md`, `reference-templates-vi.md` | Kiểm: Test JSONL + nội dung + `tdq lint` exit `0` PASS | Không dùng cho: Không tự ý sửa `AGENTS.md` hoặc `presentation-standards.md`

**Xong P2 khi**: `T2.1` PASS kiểm tra hợp nhất chứng cứ, đủ `5/5` mẫu Trước/Sau tiếng Việt, Bảng Mâu thuẫn 2 chiều, Ma trận Tác động và `tdq lint` `0` lỗi.

## Cụm song song
- **Wave 1 (`2` luồng đọc-chỉ song song, `no_worktree + evidence`, `0` trùng tệp ghi):** `T1.1` (`tdq-explorer`, `workspace: "inherit"`, `shard-1*`) || `T1.2` (Điều phối viên + `tavily-primary`, `sources.jsonl` + `shard-2*`).
- **Wave 2 (`T2.1`):** Điều phối viên hợp nhất `evidence.jsonl`, `research/*.md` và `reference-templates-vi.md`.
- **Wave 3 (`T3.1` → `T3.2`):** Kiểm định độc lập `QC-RES` `ultra` (`tdq-qc-tester` + `tdq-reviewer`, `workspace: "inherit"`), sau đó xuất Báo cáo cuối, Archify HTML, Tailscale Serve nội bộ và trình bày đầy đủ trong chat.

## Luật file nóng (một file, nhiều task chạm)
- `0` tệp xung đột ghi giữa các tác vụ song song: Wave 1 ghi hoàn toàn tách biệt (`shard-1*` vs `sources.jsonl`/`shard-2*`); mỗi tệp ở Wave 2 và Wave 3 chỉ có đúng một chủ ghi; toàn bộ kho mã nguồn sản phẩm bị khóa chỉ-đọc `100%`.

## P3 — Log & Kiểm định Bắt buộc (QC Ultra `T3.1` & Báo cáo Cuối `T3.2`)

Log & Unit test: BỎ — Thuần điều tra chỉ đọc (`Work kind: investigate`), không chỉnh sửa mã nguồn runtime sản phẩm.

- [x] **T3.1** (e10m) Kiểm định độc lập mức `ultra` (`tdq-qc-tester` & `tdq-reviewer` song song, `workspace: "inherit"`): `tdq-qc-tester` rà sống `HTTP 200` toàn bộ `sources.jsonl`, kiểm tra `>= 2` `origin` `Tier 1/2` cho **từng luận điểm ngoài kho**, xác thực `100%` thẻ `[Verified/Inferred/Disputed]`, đối soát `git status --porcelain` & `git diff` xác nhận `0` chỉnh sửa ngoài `docs/tdq/`, `0 .pyc`, và chạy `tdq lint`; `tdq-reviewer` phản biện tính tự nhiên tiếng Việt trên `5/5` mẫu Trước/Sau, kiểm tra độ đậm thông tin cho Master (không bị giảng giải dài dòng), tính đầy đủ của Bảng Mâu thuẫn 2 chiều và rà chống bịa đặt `file:line`; xử lý triệt để mọi lỗi `CRIT/HIGH/MED` và ghi `docs/tdq/qc/2026-12-18-0500-research-friendly-concise-ai-presentation.md` — Test: `TDQ_LOG=0 python3 -B -c "import pathlib,subprocess; qc=pathlib.Path('docs/tdq/qc/2026-12-18-0500-research-friendly-concise-ai-presentation.md').read_text('utf-8'); dirty=subprocess.check_output(['git','status','--porcelain','--','hooks','plugins','scripts','skills','rules','tests','.github','tools'],text=True).strip(); pyc=[x for x in pathlib.Path('scripts').rglob('*.pyc')]+list(pathlib.Path('plugins').rglob('*.pyc')); assert dirty=='' and not pyc and all(k in qc for k in ('QC-RES','Q1','Q4','PASS')); subprocess.run(['tdq','lint','docs/tdq/qc/2026-12-18-0500-research-friendly-concise-ai-presentation.md'],check=True)"`
  - Req: `§1c#M1, §1c#M2, §1c#M3, §1c#M4, §1c#M5` · Ngoài phạm vi: `GIỮ NGUYÊN` mã nguồn sản phẩm, chỉ ghi biên bản QC tại `docs/tdq/qc/2026-12-18-0500-research-friendly-concise-ai-presentation.md`
  - Chạm: `docs/tdq/qc/2026-12-18-0500-research-friendly-concise-ai-presentation.md`
  - Sinh ra: `docs/tdq/qc/2026-12-18-0500-research-friendly-concise-ai-presentation.md`
  - Cần: `T2.1`
  - Giao tiếp: Consumes: `synthesized_research_and_vi_templates(ev, res, tpl)` | Produces: `verified_ultra_qc(qc_md)`
  - Neo & Công cụ: Gọi song song `tdq-qc-tester` và `tdq-reviewer`, sau đó hợp nhất biên bản `QC-RES` (`ultra`) và tái kiểm nếu phát sinh chỉnh sửa
  - Trước → Sau: Bản tổng hợp vừa viết xong → Hồ sơ `QC-RES` (`ultra`) xác nhận `VERDICT: PASS`, `0 CRIT/HIGH/MED`, `0` link chết và `0` diff ngoài vùng cho phép
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T3.1`, HỆ THỐNG PHẢI đạt `Q1..Q4` & `QC-RES` `PASS`, `0` lỗi giọng văn sượng hoặc giảng giải dư thừa cho Master, `0` diff ngoài `docs/tdq/` và `tdq lint` exit `0`
  - Logic cốt lõi: Nếu `tdq-reviewer` đánh giá mẫu tiếng Việt nào còn máy móc hoặc thiếu mật độ quét cho Master, phải chỉnh lại ở `reference-templates-vi.md` / `research/*.md` rồi tái kiểm định trước khi chốt `PASS`.
  - Ca góc hiểm & Assert: Soi kỹ từng `file:line` của `T1.1` trên đĩa thật và kiểm lại `http_status == 200` thực tế · `assert dirty == '' and not pyc and 'PASS' in qc`
  - Dùng: `tdq-qc-tester`
    - Để: Kiểm chứng live HTTP 200 toàn bộ URL nguồn, `>= 2` nguồn/luận điểm, `0` diff ngoài `docs/tdq/` và `0 .pyc` | Ra: `qc/2026-12-18-0500-research-friendly-concise-ai-presentation.md` | Kiểm: Test `QC-RES`/`PASS`, sạch git & `.pyc`, `tdq lint` PASS | Không dùng cho: Không chỉnh sửa mã nguồn hệ thống
  - Dùng: `tdq-reviewer`
    - Để: Phản biện tính tự nhiên tiếng Việt `5/5` mẫu, mật độ quét cho Master, Bảng Mâu thuẫn 2 chiều và rà chống bịa đặt `file:line` | Ra: Phán quyết `VERDICT: PASS` (`0 CRIT/HIGH/MED`) | Kiểm: `0` lỗi giọng văn hoặc ảo giác trích dẫn PASS | Không dùng cho: Không viết thay báo cáo cuối

- [x] **T3.2** (e10m) Xuất Báo cáo Cuối, Archify Drilldown HTML, Tailscale Serve & Trình bày Đầy đủ Trong Chat: Soạn `docs/tdq/reports/2026-12-18-0500-research-friendly-concise-ai-presentation.md` (đủ `Trước request`/`Sau request`/`Đã test`/`Kết quả test`, bản đồ RCA, chuẩn áp dụng, ví dụ Trước/Sau nổi bật và Ma trận Tác động), tạo `report-drilldown.json`, render `.html` và `.manifest.json` qua `tdq archify render`, kiểm chứng `tdq archify verify` == `current`, `tdq lint` exit `0`, `scripts/tdq_meta_gate.py --files` PASS, gắn tuyến nội bộ `tailscale serve --bg --set-path /tdq-workflow-reports/2026-12-18-0500-research-friendly-concise-ai-presentation.html http://127.0.0.1:18470/docs/tdq/reports/2026-12-18-0500-research-friendly-concise-ai-presentation.html` trả `HTTP 200` (tuyệt đối không bật `funnel`), kiểm chứng `0` lỗi hiển thị rồi trình bày đầy đủ kết quả nghiên cứu ngay trong chat — Test: `TDQ_LOG=0 python3 -B -c "import pathlib,subprocess; rp=pathlib.Path('docs/tdq/reports/2026-12-18-0500-research-friendly-concise-ai-presentation.md').read_text('utf-8').lower(); assert all(h in rp for h in ('trước request','sau request','đã test','kết quả test')); subprocess.run(['tdq','lint','docs/tdq/reports/2026-12-18-0500-research-friendly-concise-ai-presentation.md'],check=True); subprocess.run(['tdq','archify','verify','--document','docs/tdq/reports/2026-12-18-0500-research-friendly-concise-ai-presentation.md','--manifest','docs/tdq/reports/2026-12-18-0500-research-friendly-concise-ai-presentation.manifest.json'],check=True); subprocess.run(['python3','-B','-X','utf8','scripts/tdq_meta_gate.py','--files','docs/tdq/reports/2026-12-18-0500-research-friendly-concise-ai-presentation.md'],check=True)"`
  - Req: `§1c#M5` · Ngoài phạm vi: `GIỮ NGUYÊN` mã nguồn vận hành; không tự `git commit` và tuyệt đối không bật `tailscale funnel`
  - Chạm: `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/report-drilldown.json`, `docs/tdq/reports/2026-12-18-0500-research-friendly-concise-ai-presentation.md`, `docs/tdq/reports/2026-12-18-0500-research-friendly-concise-ai-presentation.html`, `docs/tdq/reports/2026-12-18-0500-research-friendly-concise-ai-presentation.manifest.json`
  - Sinh ra: `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/report-drilldown.json`, `docs/tdq/reports/2026-12-18-0500-research-friendly-concise-ai-presentation.md`, `docs/tdq/reports/2026-12-18-0500-research-friendly-concise-ai-presentation.html`, `docs/tdq/reports/2026-12-18-0500-research-friendly-concise-ai-presentation.manifest.json`
  - Cần: `T2.1, T3.1`
  - Giao tiếp: Consumes: `synthesized_research_and_vi_templates(ev, res, tpl)`, `verified_ultra_qc(qc_md)` | Produces: `verified_final_report(dd, md, html, man)`
  - Neo & Công cụ: Dùng `tdq-explorer` rà soát lần cuối mọi trích dẫn/link trên đĩa trước khi đóng gói báo cáo, chạy `tdq archify` và phục vụ `tailscale serve` nội bộ
  - Trước → Sau: Hồ sơ nghiên cứu kỹ thuật tách rời → Báo cáo tổng kết dễ hiểu + HTML Drilldown phục vụ qua Tailscale và trình bày súc tích, thân thiện trực tiếp trong chat
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T3.2`, HỆ THỐNG PHẢI đạt `tdq lint` exit `0`, `tdq archify verify` `current`, `tdq_meta_gate.py --files` PASS, Tailscale Serve `HTTP 200` và trả kết quả trọn vẹn ngay trong chat
  - Logic cốt lõi: Tự thực hành đúng bộ chuẩn mới trong báo cáo chat cuối: mở đầu Newbie hiểu ngay trong 5 giây, bảng RCA/Ma trận Tác động gọn cho Master quét nhanh, kèm đủ ví dụ Trước → Sau tiếng Việt.
  - Ca góc hiểm & Assert: Luôn xuất `.html` rồi mới ký kiểm `manifest.json`; không để backtick/code thô tràn vào Zone 1 báo cáo · `assert all(h in rp for h in ('trước request','sau request','đã test','kết quả test'))`
  - Dùng: `tdq-explorer`
  - Để: Xác thực lần cuối mọi đường dẫn và trích dẫn đưa vào báo cáo + HTML drilldown khớp đúng tệp thực tế | Ra: Báo cáo `.md`, `.html`, `.manifest.json` và `report-drilldown.json` | Kiểm: Test báo cáo + `tdq lint` + `archify verify` + `tdq_meta_gate.py` PASS | Không dùng cho: Không chỉnh sửa bất kỳ tệp hệ thống nào ngoài `docs/tdq/`

**Xong P3 khi**: `T3.1` ký `PASS` (`0 CRIT/HIGH/MED`) và `T3.2` xuất đủ Báo cáo, HTML `current`, Tailscale Serve `HTTP 200` cùng phần trình bày đầy đủ trong chat.

## Quyền lệnh bảo vệ
- mcp:tdq-workflow-agy_tavily-primary — Tìm kiếm và trích xuất tài liệu chuẩn quốc tế đa nguồn về Plain Language, UX Writing và giọng AI theo Spec §3b

## Definition of Done
- [x] Q1 Kiểm toán RCA TDQ kèm bằng chứng `file:line`, Point-of-Commitment vs Manifestation tách bạch `rtk`/`caveman`/`AGENTS.md`/hook/`presentation-standards.md`/`vi_prose.rs` và `100%` thẻ epistemic — `TDQ_LOG=0 python3 -B -c "import json,pathlib; ev=[json.loads(x) for x in pathlib.Path('docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/evidence.jsonl').read_text('utf-8').splitlines() if x.strip()]; res=pathlib.Path('docs/tdq/research/2026-12-18-0500-research-friendly-concise-ai-presentation.md').read_text('utf-8'); assert len([r for r in ev if r.get('status')=='[Verified]'])>=10 and all(k in res for k in ('Point-of-Commitment','Manifestation','rtk','caveman'))"`
- [x] Q2 Sổ nguồn `>= 10` nguồn `Tier 1/2` đủ trường schema, `>= 2` nguồn độc lập/luận điểm ngoài kho, `version_cutoff`, phản chứng, mâu thuẫn ngoài và `0` link chết — `TDQ_LOG=0 python3 -B -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation'); srcs=[json.loads(x) for x in p.joinpath('sources.jsonl').read_text('utf-8').splitlines() if x.strip()]; req={'title','url','origin','tier','date','version_cutoff','summary','http_status'}; assert len(srcs)>=10 and all(req<=set(s) and s.get('http_status')==200 for s in srcs) and len({s['origin'] for s in srcs})>=2"`
- [x] Q3 Bộ luật đối tượng kép (Newbie + Master), Bảng Mâu thuẫn 2 chiều, `5/5` mẫu Trước/Sau tiếng Việt (gắn `[Inferred]` cho `L0`/tiến độ) và Ma trận Tác động — `TDQ_LOG=0 python3 -B -c "import pathlib; tpl=pathlib.Path('docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/reference-templates-vi.md').read_text('utf-8'); res=pathlib.Path('docs/tdq/research/2026-12-18-0500-research-friendly-concise-ai-presentation.md').read_text('utf-8'); assert all(k in tpl for k in ('Trước','Sau','[Inferred]')) and all(k in res for k in ('Mâu thuẫn','Ma trận','Newbie','Master'))"`
- [x] Q4 Ranh giới chỉ-đọc `0` diff ngoài `docs/tdq/`, `0 .pyc`, `QC-RES` `PASS`, `tdq lint` `0` lỗi và Archify Drilldown HTML `current` — `TDQ_LOG=0 python3 -B -c "import pathlib,subprocess; dirty=subprocess.check_output(['git','status','--porcelain','--','hooks','plugins','scripts','skills','rules','tests','.github','tools'],text=True).strip(); qc=pathlib.Path('docs/tdq/qc/2026-12-18-0500-research-friendly-concise-ai-presentation.md').read_text('utf-8'); assert dirty=='' and not list(pathlib.Path('scripts').rglob('*.pyc')) and 'PASS' in qc; subprocess.run(['tdq','lint','docs/tdq/reports/2026-12-18-0500-research-friendly-concise-ai-presentation.md'],check=True); subprocess.run(['tdq','archify','verify','--document','docs/tdq/reports/2026-12-18-0500-research-friendly-concise-ai-presentation.md','--manifest','docs/tdq/reports/2026-12-18-0500-research-friendly-concise-ai-presentation.manifest.json'],check=True)"`
