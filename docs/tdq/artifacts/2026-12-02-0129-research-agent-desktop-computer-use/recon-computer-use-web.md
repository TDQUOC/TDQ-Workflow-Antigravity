# Web Recon: `vercel-labs/agent-desktop` & Computer Use Ecosystem (2025–2026)

> **TDQ Investigation:** `2026-12-02-0129-research-agent-desktop-computer-use`
> **Worker:** `cu-web-recon`
> **Scope:** Public internet evidence (`search_web` queries, verified URLs, adoption metrics, benchmarks, limitations, and multi-axis comparison across accessibility-native, vision/GUI-model, and browser-boundary tools).

---

## 1. `vercel-labs/agent-desktop` Public Profile & Limitations

### 1.1 Query Log & Verified Facts

- **Query:** `"vercel-labs/agent-desktop" OR "agent-desktop" vercel github npm`
  - **Sources:**
    - GitHub Repo: https://github.com/vercel-labs/agent-desktop
    - Docs / Landing Page: https://agent-browser.dev/desktop
    - Supporting domains observed: `github.com`, `vercel.app`, `emergent.sh`, `tldr.tech`, `medium.com`
  - **Key Facts:**
    - Open-source Rust CLI and C FFI library (`libagent_desktop_ffi`) developed under **Vercel Labs** for cross-platform native desktop automation (macOS, Windows, Linux) without screenshot/pixel-matching loops.
    - Parses native OS accessibility trees into structured JSON with unique element references (`refs`), enabling an observe-act-verify loop.

- **Query:** `site:github.com/vercel-labs/agent-desktop OR "vercel-labs/agent-desktop" stars releases version` & `"agent-desktop" vercel github releases v0. OR npm weekly downloads` & `"agent-desktop" vercel "weekly downloads" OR "v1.1" OR "v1.2" OR "downloads" npm`
  - **Sources:**
    - GitHub Releases: https://github.com/vercel-labs/agent-desktop/releases
    - npm Package: https://www.npmjs.com/package/agent-desktop
    - Supporting domains observed: `github.com`, `npmjs.com`, `flaviocopes.com`, `medium.com`, `opensourcealternatives.to`, `agent-browser.dev`
  - **Key Facts & Metrics:**
    - **GitHub Stars:** ~**28,000+ stars**; **License:** Apache-2.0.
    - **npm Adoption:** ~**54,734 weekly downloads**; latest version observed **`v1.3.1`**.
    - **Origin & Release History:** Originally created under a personal namespace (Lahfir) earlier in 2026 and transferred to Vercel Labs around `v1.0.2`. `v1.0.0` shipped Oct 27–28, 2026, followed by `v1.0.1`, `v1.0.2`, `v1.1.0`, `v1.2`, and `v1.3.1` with native prebuilt binaries (x64/ARM64), C FFI library, and `gh attestation verify` build attestations.
    - **Packaging:** Distributed via `npm install -g agent-desktop` (postinstall maps lightweight Node launcher to native Rust binary), pnpm, Yarn, Bun, and Homebrew (`brew install agent-desktop`).

- **Query:** `"vercel-labs/agent-desktop" "Chris Tate" OR "ctate" OR "agent-browser" hacker news OR reddit feedback` & `"agent-desktop" vercel milliseconds OR "tokens" snapshot size vs screenshot`
  - **Sources:**
    - Supporting domains observed: `dev.to`, `ycombinator.com` (Hacker News), `reddit.com` (`r/ClaudeAI`, `r/ClaudeCode`), `agentconn.com`, `renderscreenshot.com`, `medium.com`
  - **Positioning & Design Philosophy:**
    - Positioned by Vercel's Chris Tate as *"agent-browser, for your whole computer"*.
    - **Zero bundled LLM:** Pure execution primitive (Rust CLI + C library) designed for shell-capable coding agents (Claude Code, Codex, OpenAI-based loops).
    - **Headless by default:** Interacts via OS accessibility actions without moving the physical cursor or stealing active window focus; `--headed` enables physical input fallback. Supports concurrent multi-agent sessions with independent tracking.
    - **Token & Speed Metrics:**
      - Vercel Labs benchmark example (Apple Maps region): ~**273 tokens** for regional A11y JSON snapshot vs. thousands for a screenshot.
      - Simulated multi-step task: ~**84% token reduction** (~**31K tokens** vs. ~**198K tokens** for screenshot-heavy loops).
      - Sub-millisecond Rust CLI argument routing; ~**100ms** for lightweight/cached queries via background daemon; default action/polling timeout `5000ms` (`--timeout-ms`).
  - **Community Feedback (HN & Reddit):**
    - *Praise:* Drastic token savings over screenshot loops, `@eN` ref ergonomics matching `agent-browser`, deterministic failure modes (`STALE_REF`, `AMBIGUOUS_TARGET`) instead of blind misclicks, and non-intrusive background operation.
    - *Criticism / Friction:* Hard dependency on app A11y exposure, privacy/transcript pollution (snapshots & clipboard capture sensitive user text into LLM context/logs), macOS permission onboarding, and Node launcher fallback if postinstall scripts are blocked.

- **Query:** `"agent-desktop" vercel labs limitations electron wayland accessibility UAC` & `"agent-desktop" vercel electron "--force-renderer-accessibility" OR "macOS" accessibility permission OR "canvas"`
  - **Sources:**
    - Supporting domains observed: `github.com`, `electronjs.org`, `bswen.com`, `medium.com`, `reddit.com`, `azukiazusa.dev`, `csdn.net`
  - **Known Limitations:**
    1. **Electron / CEF / Chromium Apps:** Renderer accessibility is lazy unless activated. Without activation, `agent-desktop` can fail with `ACTION_NOT_SUPPORTED: Renderer did not enable accessibility activation` or stop at the outer window frame. Workaround: launch with `--force-renderer-accessibility` (though sandboxed browsers like Arc on macOS may still restrict external A11y handshakes). Conversely, large Electron apps (VS Code, Slack, Discord, Notion) produce massive trees (thousands of nodes), requiring `snapshot --skeleton` followed by `snapshot --root <ref>`.
    2. **Canvas / WebGL / Games / Custom-Drawn UI:** HTML5 `<canvas>` (e.g., Figma), WebGL viewports, Unity/Unreal games, and custom-painted controls expose no semantic A11y nodes—appearing partially or completely blank (`no tree nodes = no refs`).
    3. **Linux Wayland Gaps:** Linux relies on AT-SPI2 over D-Bus (GTK/Qt bridges). Wayland isolates windows by design to prevent eavesdropping/keylogging; cross-app A11y tree access is fragmented and compositor-dependent (GNOME/KDE), breaking foreign-window inspection when restricted.
    4. **macOS Accessibility Permissions (TCC):** Terminal/host process (Terminal.app, iTerm2, Claude Code) must be explicitly granted **System Settings → Privacy & Security → Accessibility** (checked via `agent-desktop status` / `permissions --guide`).
    5. **Windows UAC & UIPI Integrity Levels:** Medium-integrity CLI processes cannot inspect or control High-integrity / elevated windows (Admin prompts, Task Manager, UAC dialogs) due to Windows User Interface Privilege Isolation (UIPI) and the isolated Winlogon **Secure Desktop**.

---

## 2. Competing Computer Use Plugins & Frameworks (2025–2026)

### 2A. Accessibility / Native OS MCP & CLI Plugins

| Tool | Query -> Verified URLs | Core Facts, Grounding & Metrics |
| :--- | :--- | :--- |
| **`Windows-MCP`** (`CursorTouch`) | `"CursorTouch/Windows-MCP" github stars tools features latency` & `"CursorTouch/Windows-MCP" UIA accessibility tree vs screenshot UAC permissions`<br>-> https://github.com/CursorTouch/Windows-MCP (`cursortouch.com`, `dev.to`) | **~12,300+ GitHub stars**. Python-based MCP server (`uvx windows-mcp`) for **Windows 10/11**. Uses Windows UIA (`comtypes`/`UIAutomation`) + optional screenshot/DOM mode (`use_dom=True` to strip browser chrome). Model-agnostic. Action latency **0.2–0.5s** typical (0.7–2.5s+ under load). Includes human-takeover safety gate. Blocked by Windows UIPI/Secure Desktop on UAC prompts (UIA returns 0 elements; screenshots capture admin window unless Secure Desktop is active, but `SendInput` fails silently). |
| **`Peekaboo`** (`openclaw` / `steipete`) | `"Peekaboo" steipete OR openclaw macos mcp accessibility screenshot` & `"openclaw/Peekaboo" OR "steipete/Peekaboo" github stars version swift`<br>-> https://github.com/openclaw/Peekaboo, https://peekaboo.sh/ (`steipete.me`, `npmjs.com`, `explainx.ai`) | **~5,000+ GitHub stars**. Built in **Swift** (with Node 22+ MCP wrapper `npx -y @steipete/peekaboo`; `brew install openclaw/tap/peekaboo`). **macOS 15+ (Sequoia)** only. **Hybrid grounding:** combines fast pixel-accurate screen/window capture (without stealing focus) with macOS AX tree inspection + an optional built-in agent loop (OpenAI, Anthropic, Gemini, Grok, Ollama). Requires both **Screen Recording** and **Accessibility** macOS permissions. |
| **`macos-ui-automation-mcp`** (`mb-dev`) | `"macos-ui-automation-mcp" OR "macuse-mcp" OR "DesktopCommanderMCP" github stars tools`<br>-> `github.com/mb-dev/macos-ui-automation-mcp` (`medium.com`) | **~34 GitHub stars**. **macOS** native MCP server inspecting apps via macOS AX accessibility layer with JSONPath query filtering ("Playwright-like" element filtering for native Mac apps). |
| **`Macuse`** (`macuse-app`) | `"macos-ui-automation-mcp" OR "macuse-mcp" OR "DesktopCommanderMCP" github stars tools`<br>-> https://github.com/macuse-app/macuse-mcp (`radutopala.com`, `mcp.so`) | **~45–46 GitHub stars**. Native **macOS** app + MCP server bridging Claude Desktop/Cursor/Raycast/Zed to system apps (Calendar, Mail, Notes, Reminders, Messages) and generic Mac UI with explicit user approval prompts. |
| **`DesktopCommanderMCP`** (`wonderwhy-er`) | `"macos-ui-automation-mcp" OR "macuse-mcp" OR "DesktopCommanderMCP" github stars tools`<br>-> https://github.com/wonderwhy-er/DesktopCommanderMCP (`desktopcommander.app`, `modelscope.ai`) | **~10,400–10,500+ GitHub stars**. Cross-platform **developer-environment** MCP (not a GUI automation tool): exposes terminal streaming, process `list`/`kill`, filesystem ops, and surgical diff-based code editing. |
| **`terminator`** (`mediar-ai`) | `"mediar-ai/terminator" github stars architecture rust` & `"mediar-ai/terminator" MCP server headless background UIA Windows macOS Linux`<br>-> https://github.com/mediar-ai/terminator (`useterminator.com`, `gitdiagram.com`) | **~1,600+ GitHub stars** (MIT). **Rust** core engine + TypeScript/Python SDKs + MCP server (`npx -y terminator-mcp-agent@latest`). Positioned as *"Playwright for Windows desktop"*. Uses native **Windows UIA** deterministically at near-CPU speed, running in background without hijacking mouse/keyboard; claims ~95% task reliability with LLM fallback only on unexpected states. **Windows** fully supported; macOS/Linux remain experimental/incomplete. |
| **`nut.js` & `PyAutoGUI`** | `"nut.js" OR "@nut-tree/nut-js" OR "PyAutoGUI" desktop automation comparison accessibility tree` & `"nut-tree/nut.js" github stars OR "asweigart/pyautogui" github stars`<br>-> `nutjs.dev`, `github.com/nut-tree/nut.js`, `github.com/asweigart/pyautogui` | **`PyAutoGUI` (~12.8k stars):** Python; pure pixel/coordinate + OpenCV/template matching (`locateOnScreen`); zero A11y tree support; steals physical mouse/keyboard; breaks on layout/DPI shifts. **`nut.js` (~2.9k stars):** Node/TS with prebuilt native N-API binaries; coordinates + image matching + A11y tree querying via `@nut-tree/element-inspector`; cross-platform (Win/macOS/Linux), hardware input focus-stealing by default. |

### 2B. Vision / Screenshot GUI Agents & Models

| System / Model | Query -> Verified URLs | Core Facts, Grounding & Benchmarks |
| :--- | :--- | :--- |
| **Anthropic `computer-use`** (`computer_20250124` -> `computer_20251124` -> `computer_toolset_20260801`) | `Anthropic "computer_20250124" OR "computer_20251124" Claude 4 token cost latency OSWorld` & `"Anthropic" "computer use" image tokens per screenshot` & `"Claude 3.7 Sonnet" OR "Claude Sonnet 4.5" "OSWorld" score`<br>-> `claude.com`, `anthropic.com`, `os-world.github.io` | **Grounding:** Pure pixel screenshots + coordinate actions (`left_click`, `type`, `zoom` added in `20251124`). Client-managed loop (VM/Docker/Xvfb).<br>**Token Cost:** Tool prompt overhead ~**466–499 tokens** + **735 tokens/tool**; image tokens = $\lceil w/28\rceil \times \lceil h/28\rceil$: **1,036 tokens** (1024×768) or **1,196 tokens** (1280×720) per screenshot (~1,000–1,800+ tokens/step compounding in history). Pricing (Claude 4/4.5/4.6): Sonnet **$3/$15** per 1M in/out; Opus 4.5/4.6 **$5/$25** (prompt caching cuts cache reads to 0.1×).<br>**OSWorld Scores:** Claude 3.5 Sonnet ~22%; Claude 3.7 Sonnet **35.9%**; Claude Sonnet 4.5 **61.4%** (OSWorld-Verified, 100 steps); Claude 4.6/Opus tiers **66%–72.7%** (approaching/matching ~72.36% human baseline). Throughput ~35–42 tok/s. |
| **OpenAI `CUA` / Operator / Responses API** (`computer-use-preview` & frontier tiers) | `OpenAI "computer_use_preview" OR "CUA" Responses API OSWorld score latency pricing` & `"OpenAI" "Operator" OR "computer-use-preview" OSWorld 38.1%`<br>-> `openai.com`, `browserbase.com` | **Grounding:** Vision-RL GUI coordinates + managed container/browser runtime or developer harness via **Responses API**.<br>**Pricing:** `computer-use-preview` ~**$3/$12** per 1M in/out tokens; newer tiers cited at ~$2/$10 (Sol) to $10/$50 (Astra).<br>**OSWorld Scores:** Initial CUA (`computer-use-preview` / Operator) **38.1%** on OSWorld (58.1% on WebArena); next-gen 2026 frontier tiers reported up to **72.6%–74.2%** on OSWorld. |
| **ByteDance `UI-TARS-desktop` & `UI-TARS-1.5 / 2.0`** | `ByteDance "UI-TARS-desktop" OR Microsoft "OmniParser v2" "UFO2" github` & `"UI-TARS-1.5" "UI-TARS-2" OSWorld score` & `"bytedance/UI-TARS-desktop" github stars`<br>-> https://github.com/bytedance/UI-TARS-desktop, https://github.com/bytedance/UI-TARS, https://arxiv.org/abs/2509.02544 | **GitHub Stars:** ~**29K–40K+ stars** (`UI-TARS-desktop`, Electron/TS app + **Agent TARS** CLI/Web UI + MCP support).<br>**Grounding:** Pure vision-native screenshot perception + spatial coordinate prediction (e.g., Qwen-VL backbone) + multi-turn RL ("System-2" CoT reasoning in 1.5; hybrid GUI + filesystem/terminal in 2.0, Sept 2025).<br>**OSWorld Scores:** UI-TARS-72B-DPO ~24.6%; **UI-TARS-1.5** **42.5%** (100 steps); **UI-TARS-2** **47.5%**. Self-hostable open-weights (no per-token API lock-in, GPU required). |
| **Microsoft `OmniParser v2` + `UFO2`** | `"OmniParser v2" OR "UFO2" Microsoft OSWorld ScreenSpot latency tokens` & `"UFO2" arxiv "2504.14603"`<br>-> https://github.com/microsoft/OmniParser, https://github.com/microsoft/UFO, https://arxiv.org/abs/2504.14603 | **`OmniParser v2`:** Screen parser converting screenshots into bounding boxes + icon descriptions (`icon_detect_v3` YOLOv9-E, MIT license). Latency reduced 60% vs v1: **0.6s/frame on A100**, **0.8s on RTX 4090**. Scores **39.6 on ScreenSpot Pro**.<br>**`UFO2` (Desktop AgentOS):** **Windows** multi-agent (`HostAgent` + `AppAgents`) using **Hybrid Control Detection (Windows UIA + OmniParser v2)**. Speculative multi-action execution cuts inference/token overhead by **up to 51.5%**. Scores **27.9%** on WAA and **28.6%** on OSWorld-W with GPT-4o (**32.7%** with `o1`), vs. Operator's 20.8% / 14.3%. |

### 2C. Browser-Focused / Hybrid Comparators (Browser Boundary vs. OS Desktop)

| Tool | Query -> Verified URLs | Core Facts, Grounding & Token Profile |
| :--- | :--- | :--- |
| **`Playwright MCP`** (`microsoft/playwright-mcp`) | `"playwright-mcp" OR "chrome-devtools-mcp" OR "browser-use" github mcp` & `"microsoft/playwright-mcp" accessibility snapshot vs "chrome-devtools-mcp" vs "browser-use" token cost` & `"playwright-mcp" github stars`<br>-> https://github.com/microsoft/playwright-mcp | **~40,400+ GitHub stars**. Cross-browser (Chromium, Firefox, WebKit). Uses **Playwright A11y tree text snapshots** (`[ref=e5]`)—conceptually identical to `agent-desktop`, but scoped strictly to browser pages. **Initial tool schema overhead:** ~**13.7K–17K tokens** (20+ MCP tools). **Gotcha:** Full page snapshots append to chat history sequentially, yielding **~$0.08–$0.35/task** and risking context bloat over 10+ step flows. Cannot touch native OS dialogs/apps outside browser. |
| **`chrome-devtools-mcp`** (`ChromeDevTools/chrome-devtools-mcp`) | `"chrome-devtools-mcp" github mcp` & `"chrome-devtools-mcp" github stars`<br>-> https://github.com/ChromeDevTools/chrome-devtools-mcp | **~58,000–59,000+ GitHub stars**. Official Chrome team MCP over Puppeteer/CDP (Chrome only). **Initial tool overhead:** ~**17K tokens**. Excels at live frontend debugging (network traces, console logs, performance profiles) rather than multi-app desktop tasks; verbose traces can spike token usage. |
| **`browser-use`** (`browser-use/browser-use`) | `"browser-use" vs "playwright-mcp" vs "computer use" desktop vs browser boundary` & `"browser-use" github stars`<br>-> https://github.com/browser-use/browser-use | **~122,300+ GitHub stars**. Autonomous Python web-agent framework (CDP + DOM/A11y reductions + optional vision screenshots) that **owns its own agent loop** (unlike stateless MCP primitives). Can run headless locally or in stealth cloud browsers; deep multi-step loops consume multi-million cumulative input tokens internally but isolate them from the host IDE context. Strictly browser-bound. |

---

## 3. Cross-Axis Comparison Matrix

| Axis | `vercel-labs/agent-desktop` | Native OS A11y MCP/CLI (`Windows-MCP`, `terminator`, `Peekaboo`) | Vision / Hybrid GUI Models (Anthropic CUA, OpenAI CUA, `UI-TARS`, `UFO2`/`OmniParser v2`) | Browser-Boundary Tools (`Playwright MCP`, `chrome-devtools-mcp`, `browser-use`) |
| :--- | :--- | :--- | :--- | :--- |
| **Grounding Mechanism** | **Pure OS A11y Tree** (`AXUIElement`, UIA, AT-SPI2) -> JSON `@eN` refs. | **OS A11y Tree** (`terminator`, `Windows-MCP`, `macos-ui-automation-mcp`); **Hybrid A11y + Screenshots** (`Peekaboo`, `Windows-MCP` optional). | **Pure Pixel Vision** (Anthropic/OpenAI CUA, `UI-TARS`); **Hybrid UIA + Vision** (`UFO2` + `OmniParser v2`). | **Browser DOM / A11y Tree / CDP** (`Playwright MCP` A11y snapshots; `chrome-devtools-mcp` CDP; `browser-use` DOM+Vision). |
| **Speed / Latency** | **Fastest:** Sub-ms Rust CLI routing; ~**100ms** cached daemon queries. | **Fast:** `terminator` near-CPU speed; `Windows-MCP` **0.2–0.5s** action latency (+ LLM turn time). | **Slowest:** 1–5s+ LLM VLM turn per step + 0.6–0.8s/frame if using `OmniParser v2`; multi-step wall time high (`UFO2` speculative multi-action helps). | **Fast-to-Medium:** Native CDP/Playwright ms-level execution; bottlenecked by LLM turn latency. |
| **Token Cost / Step** | **Lowest:** ~**273 tokens** regional snapshot; ~**84% fewer tokens** than screenshot loops (31K vs 198K). Zero MCP schema bloat (CLI/skill). | **Low-to-Moderate:** `Windows-MCP` UIA ~250–1,200 tokens/step; MCP tool schemas add fixed overhead. `Peekaboo` increases if screenshots enabled. | **Highest:** **1,036–1,800+ vision tokens/screenshot** + 1.2K prompt/tool overhead, compounding per turn unless pruned/cached (`UFO2` cuts ~51.5%). | **Moderate (with bloat risk):** `Playwright MCP` / `chrome-devtools-mcp` carry **13.7K–17K** initial schema tokens; snapshots accumulate in history. |
| **Headless vs. Focus Stealing** | **Headless A11y by default** (no cursor hijack/focus steal); `--headed` fallback steals focus. | `terminator`: **background/headless** UIA; `Peekaboo`: non-focus-stealing capture, physical input injection; `Windows-MCP` / `nut.js` / `PyAutoGUI`: **focus-stealing** input. | **Focus-stealing on live desktop** (virtual/physical mouse & keyboard events); typically isolated inside **Docker/Xvfb/VM/cloud sandboxes**. | **Headless browser** natively supported (isolated tab/context; zero desktop focus stealing). |
| **Custom / Canvas / Game UI** | **Blind** (returns blank/no nodes on `<canvas>`, WebGL, Unity/Unreal games, custom UI). | **Blind** for pure A11y (`terminator`, `macos-ui-automation-mcp`); **Partial/Supported** where vision/pixel fallback exists (`Peekaboo`, `nut.js`, `PyAutoGUI`). | **Full support** (sees any rendered pixel, games, Figma/canvas); `UI-TARS-2` explicitly supports gameplay. | **Weak/Blind** inside `<canvas>`/WebGL without JS/DOM hooks (same-origin DOM only; no OS apps). |
| **OS Coverage** | **Cross-platform:** macOS, Windows, Linux (X11 strong; Wayland limited). | **Mostly single-OS:** `Windows-MCP` & `terminator` (Win only/primary); `Peekaboo` / `Macuse` / `macos-ui-automation-mcp` (macOS only); `nut.js`/`PyAutoGUI` (Win/macOS/Linux). | **OS-agnostic** across Linux/Windows/macOS (VM/VNC/local); `UFO2` is **Windows-only**. | **OS-agnostic** (any OS running Chromium/Firefox/WebKit), **browser-only**. |
| **Determinism & Stale-Ref Handling** | **High:** Explicit snapshot-scoped `@snapshot_id:eN` refs fail safely with `STALE_REF` / `AMBIGUOUS_TARGET`. | **High in `terminator`** (Playwright-like UIA locators); moderate in `Windows-MCP` (safety gates); **Low** in coordinate tools (`PyAutoGUI`). | **Probabilistic:** Pixel coordinate drift/fat-fingering; no native stale-ref guard (`UFO2` mitigates via UIA binding + verification). | **High:** Playwright/CDP auto-waiting & element refs (`e1`, `e2`); stale elements caught at driver level. |
| **Security & Permissions** | Respects OS boundaries: requires **macOS Accessibility TCC**; blocked by **Windows UIPI/UAC Secure Desktop** & **Wayland** isolation. Risk: A11y/clipboard leaks PII into agent transcripts. | `Peekaboo`: requires **Screen Recording + Accessibility**; `Macuse`: explicit per-action approval; `Windows-MCP`: blocked by **UIPI/UAC**. | High risk on live host -> production deployments rely on **VM/container sandboxing** + human-in-the-loop confirmation (OpenAI CUA/Operator). | **Sandboxed to browser profile/origin**; safer against host OS takeover, though logged-in session cookies remain sensitive. |

---

## 4. Key Takeaways for TDQ Synthesis

1. **Where `agent-desktop` wins:** It uniquely combines **cross-platform OS coverage (macOS + Windows + Linux)**, **Rust CLI + C FFI speed (~100ms, zero MCP schema bloat)**, **~84% token savings vs. vision**, **headless A11y execution**, and **strict stale-ref safety (`STALE_REF`)**—matching `Playwright MCP`'s ref pattern at the OS layer.
2. **Where `agent-desktop` loses / hits hard walls:**
   - **Zero vision fallback:** Unlike `Peekaboo`, `UFO2`, or `UI-TARS`, `agent-desktop` cannot operate on `<canvas>`, WebGL, games, or Electron apps lacking `--force-renderer-accessibility`.
   - **OS security walls:** Blocked by Wayland cross-app isolation, Windows UIPI/UAC Secure Desktop, and requires manual macOS TCC Accessibility grants.
   - **Windows depth vs. `terminator` / `UFO2`:** On Windows-only workflows, `mediar-ai/terminator` offers Playwright-style semantic locators and `UFO2` adds hybrid UIA + `OmniParser v2` vision fallback with speculative multi-action batching.
   - **Browser boundary:** For web apps, `Playwright MCP` or `agent-browser` remains superior to OS-level A11y trees because browser DOM/CDP access avoids Electron/OS A11y gaps and exposes network/console state.
