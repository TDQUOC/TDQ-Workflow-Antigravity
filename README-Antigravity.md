# TDQ-Workflow-Antigravity

Hệ sinh thái đóng gói và phân phối **TDQ-Workflow (`v2.10.0` — nhánh phát hành `release/antigravity`)** chạy **Native** trên **Google Antigravity** (`Windows`, `macOS`, `Linux`) với `5` hooks Rust O(1) trên `3` sự kiện, `4` Subagents, `5` Progressive Skills và Two-Tier Rules.

## Cài đặt nhanh trên mọi máy (Windows / macOS / Linux)

Trên bất kỳ máy nào đã cài `agy` (Antigravity CLI), `Python >= 3.10` và `Node.js >= 18`:

```bash
# Cách 1: Cài trực tiếp từ nhánh phát hành bằng agy CLI
agy plugin install https://github.com/TDQUOC/TDQ-Workflow-Antigravity/tree/release/antigravity
agy plugin enable tdq-workflow-agy

# Cách 2: Cài qua One-Click Installer (giữ cấu hình cá nhân khi thêm --skip-rtk --skip-caveman)
py -3 -B -X utf8 install.py
```

- **Hooks & MCP đa nền tảng:** `hooks.json` gọi trực tiếp binary Rust `tdq-dispatch 2.10.0` (`SessionStart --silent-on-idle`, 3 `PreToolUse` guards, `Stop --deep-only`). `mcp_config.json` chạy qua `node ${PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs` bọc Caveman thuần Node ESM `1` tiến trình và `${PLUGIN_DATA}/chrome-devtools-profile`, không còn đường dẫn cứng máy cá nhân.
- **Thiết lập & Kiểm định:** Chạy `py -3 -B scripts/tdq_setup.py --setupfully` → restart Antigravity → `py -3 -B scripts/tdq_simulate_verify.py` (`core_gate=PASS`), `py -3 -B scripts/tdq_lsp.py check` cho LSP/Graphify và `py -3 -B scripts/mcp_policy.py approve --server <name>` để tin cậy MCP server cấp người dùng.
- **Cập nhật phiên bản mới:** Chạy lại `py -3 -B -X utf8 install.py --update` (hoặc `agy plugin install` từ `release/antigravity`) để đồng bộ gói mới nhất về `~/.gemini/config/plugins/tdq-workflow-agy`.

## Cấu Trúc Workspace & Lệnh Kiểm Chứng (PowerShell)

- **`plugins/tdq-workflow-agy/`** — Gói plugin AGY-Native (`plugin.json`, `hooks.json`, `mcp_config.json`, `manifest.json`, `rules/`, `skills/`, `agents/`, `scripts/`, `bin/`) đóng vai trò nguồn chân lý cho `scripts/` qua `scripts/sync_plugin_scripts.py`.
- **`tools/build_agy_plugin.py`** & **`tools/install_agy_plugin.py`** — Biên dịch/cài đặt gói plugin và đối chiếu đồng bộ đa OS.

```powershell
# 1. Đồng bộ script từ plugins/tdq-workflow-agy/scripts/ sang scripts/
py -3 -B -X utf8 scripts/sync_plugin_scripts.py

# 2. Kiểm định nghiêm ngặt Antigravity & chạy bộ kiểm thử toàn repo
agy.EXE plugin validate plugins/tdq-workflow-agy --strict --json
py -3 -B -X utf8 -m pytest -n auto --dist=loadgroup --tb=short -q

# 3. Cài đặt cục bộ an toàn (bảo toàn RTK & Caveman hiện có)
py -3 -B -X utf8 install.py --skip-rtk --skip-caveman
```
