import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

const UNSAFE_BATCH_CHARS_RE = /[&|<>^%\r\n]/;
const SHRINK_METHODS = new Set(["tools/list", "prompts/list", "resources/list"]);
const DROP_SCHEMA_KEYS = new Set(["$schema", "title", "examples", "example", "$comment"]);
const PROPERTY_MAP_KEYS = new Set(["properties", "patternProperties", "$defs", "definitions"]);
const VERBATIM_SCHEMA_KEYS = new Set(["const", "default", "enum"]);
const CONSTRAINT_RE = /(?:\b(?:not|never|only|must|cannot|required|default|const|warning|deprecated)\b|\b\w+n't\b|\$ref)/i;
const SENT_SPLIT_RE = /(?<!e\.g)(?<!i\.e)(?<!etc)(?<!vs)(?<=[.!?])\s+(?=[A-Z0-9`"'(\[])/;
const PAREN_EG_RE = /\s*\((?:e\.g\.|for example|such as)(?=[\W_])[^)]*\)/gi;
const LEAD_FILLER_RE = /^(?:(?:This tool|Use this(?:\s+tool)?\s+to|Allows you to|Enables you to|Used to|In order to)\s+)+/i;
const FILLER_WORD_RE = /\b(?:please|simply|just|basically|actually|essentially|generally|typically|usually)\b\s*/gi;

function logEnabled() {
  return process.env.TDQ_LOG !== "0";
}

function logInfo(message) {
  if (!logEnabled()) return;
  const stamp = new Date().toISOString().slice(0, 19);
  process.stderr.write(`[${stamp}] tdq_mcp_launcher: ${message}\n`);
}

export function isWindowsAppsStub(execPath) {
  return String(execPath || "").toLowerCase().includes("windowsapps");
}

function parseSemverTuple(name) {
  const match = /^v?(\d+)\.(\d+)\.(\d+)/.exec(String(name || ""));
  if (!match) return [0, 0, 0];
  return [Number(match[1]), Number(match[2]), Number(match[3])];
}

function compareSemverDesc(a, b) {
  const pa = parseSemverTuple(a);
  const pb = parseSemverTuple(b);
  for (let i = 0; i < 3; i += 1) {
    if (pb[i] !== pa[i]) return pb[i] - pa[i];
  }
  return String(b).localeCompare(String(a));
}

function selectPathApi(home, platform) {
  if (platform !== "win32" && !/^[A-Za-z]:/.test(String(home || ""))) {
    return path.posix;
  }
  return path;
}

function collectNvmNodeDirs(home, platform, pathApi) {
  const nvmRoot = pathApi.join(home, ".nvm", "versions", "node");
  try {
    const versions = fs
      .readdirSync(nvmRoot, { withFileTypes: true })
      .filter((entry) => entry.isDirectory())
      .map((entry) => entry.name)
      .sort(compareSemverDesc);
    if (versions.length === 0) return [];
    const latestDir = pathApi.join(nvmRoot, versions[0]);
    const binDir = pathApi.join(latestDir, "bin");
    if (platform === "win32" && !fs.existsSync(binDir)) return [latestDir];
    return [binDir];
  } catch {
    return [];
  }
}

function collectFnmDirs(home, platform, envVars, pathApi) {
  const bases = [pathApi.join(home, ".local", "share", "fnm"), pathApi.join(home, ".fnm")];
  if (platform === "win32" && envVars?.LOCALAPPDATA) {
    bases.push(pathApi.join(envVars.LOCALAPPDATA, "fnm"));
  }
  const dirs = [];
  for (const base of bases) {
    dirs.push(pathApi.join(base, "aliases", "default", "bin"));
    if (platform === "win32") dirs.push(pathApi.join(base, "aliases", "default"));
    dirs.push(base);
  }
  return dirs;
}

function dedupeDirs(dirs, platform) {
  const seen = new Set();
  const out = [];
  const win32 = platform === "win32";
  for (const dir of dirs) {
    if (!dir) continue;
    const key = win32 ? dir.toLowerCase() : dir;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(dir);
  }
  return out;
}

function buildUserBinDirs(homeDir, platform, envVars) {
  const home = homeDir || os.homedir();
  const pathApi = selectPathApi(home, platform);
  const dirs = [pathApi.join(home, ".local", "bin"), pathApi.join(home, ".cargo", "bin")];
  if (platform === "win32" && envVars?.USERPROFILE) {
    dirs.push(pathApi.join(envVars.USERPROFILE, ".local", "bin"));
    dirs.push(pathApi.join(envVars.USERPROFILE, ".cargo", "bin"));
  }
  dirs.push(...collectFnmDirs(home, platform, envVars, pathApi));
  dirs.push(...collectNvmNodeDirs(home, platform, pathApi));
  if (platform !== "win32") {
    dirs.push("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin");
  }
  return dedupeDirs(dirs, platform);
}

function readEnvPath(envVars, platform) {
  if (!envVars || typeof envVars !== "object") return "";
  if (platform !== "win32") return String(envVars.PATH || "");
  const parts = [];
  for (const [key, val] of Object.entries(envVars)) {
    if (key.toLowerCase() === "path" && typeof val === "string" && val) {
      parts.push(val);
    }
  }
  return parts.join(";");
}

function stripPathKeys(envVars, platform) {
  if (platform !== "win32") return;
  for (const key of Object.keys(envVars)) {
    if (key.toLowerCase() === "path") delete envVars[key];
  }
}

function candidateBinDirs(
  envPath = process.env.PATH || "",
  homeDir = os.homedir(),
  platform = process.platform,
  envVars = process.env
) {
  const sep = platform === "win32" ? ";" : ":";
  const existing = String(envPath || "").split(sep).filter(Boolean);
  const userDirs = buildUserBinDirs(homeDir, platform, envVars);
  if (platform === "win32") {
    const appsIdx = existing.findIndex((dir) => isWindowsAppsStub(dir));
    if (appsIdx >= 0) {
      return dedupeDirs(
        [...existing.slice(0, appsIdx), ...userDirs, ...existing.slice(appsIdx)],
        platform
      );
    }
  }
  return dedupeDirs([...existing, ...userDirs], platform);
}

export function expandUserPath(
  envPath = process.env.PATH || "",
  homeDir = os.homedir(),
  platform = process.platform,
  envVars = process.env
) {
  const sep = platform === "win32" ? ";" : ":";
  return candidateBinDirs(envPath, homeDir, platform, envVars).join(sep);
}

export function resolveAgentLspCommand(
  envPath = process.env.PATH || "",
  homeDir = os.homedir(),
  platform = process.platform
) {
  const exeName = platform === "win32" ? "agent-lsp.exe" : "agent-lsp";
  for (const dir of candidateBinDirs(envPath, homeDir, platform)) {
    const candidate = path.join(dir, exeName);
    try {
      if (fs.statSync(candidate).isFile()) return candidate;
    } catch {}
  }
  return exeName;
}

function findRealExecutable(cmd, envPath, platform, rejectFn) {
  const sep = platform === "win32" ? ";" : ":";
  const exts = platform === "win32" ? [".exe", ".cmd", ".bat", ""] : [""];
  for (const dir of String(envPath || "").split(sep)) {
    if (!dir) continue;
    for (const ext of exts) {
      const candidate = path.join(dir, ext && !cmd.endsWith(ext) ? `${cmd}${ext}` : cmd);
      if (rejectFn && rejectFn(candidate)) continue;
      try {
        if (fs.statSync(candidate).isFile()) return candidate;
      } catch {}
    }
  }
  return null;
}

export function resolvePythonSpec(
  platform = process.platform,
  envPath = process.env.PATH || "",
  overrideSpec = null
) {
  if (overrideSpec) {
    if (typeof overrideSpec === "string") return { command: overrideSpec, prefix: [] };
    return {
      command: String(overrideSpec.command || overrideSpec.cmd || ""),
      prefix: Array.isArray(overrideSpec.prefix) ? [...overrideSpec.prefix] : [],
    };
  }
  const candidates =
    platform === "win32"
      ? [
          { cmd: "py", prefix: ["-3"] },
          { cmd: "python3", prefix: [] },
          { cmd: "python", prefix: [] },
        ]
      : [
          { cmd: "python3", prefix: [] },
          { cmd: "python", prefix: [] },
        ];
  if (envPath) {
    for (const cand of candidates) {
      const hit = findRealExecutable(cand.cmd, envPath, platform, isWindowsAppsStub);
      if (hit) return { command: hit, prefix: cand.prefix };
    }
  }
  return platform === "win32"
    ? { command: "py", prefix: ["-3"] }
    : { command: "python3", prefix: [] };
}

function defaultPluginDataDir(env, homeDir) {
  const home = homeDir || env?.HOME || env?.USERPROFILE || os.homedir();
  return path.join(home, ".gemini", "antigravity", "plugin_data", "tdq-workflow-agy");
}

export function resolveSecretsEnvPath(env = process.env, homeDir = os.homedir()) {
  const stateDir = String(env?.TDQ_SETUP_STATE_DIR || "").trim();
  if (stateDir) return path.join(stateDir, "secrets.env");
  if (env?.TDQ_KHONG_CHAM_MAY !== "1") {
    const pluginData = String(env?.PLUGIN_DATA || "").trim();
    if (pluginData) return path.join(pluginData, "secrets.env");
  }
  return path.join(defaultPluginDataDir(env, homeDir), "secrets.env");
}

function unescapeDoubleQuoted(raw) {
  return raw.replace(/\\(["\\ntr])/g, (_, ch) => {
    if (ch === "n") return "\n";
    if (ch === "r") return "\r";
    if (ch === "t") return "\t";
    return ch;
  });
}

export function parseSecretsEnv(content) {
  const out = {};
  for (const rawLine of String(content || "").split(/\r?\n/)) {
    let line = rawLine.trim();
    if (!line || line.startsWith("#")) continue;
    if (line.startsWith("export ")) line = line.slice(7).trimStart();
    const eqIdx = line.indexOf("=");
    if (eqIdx <= 0) continue;
    const key = line.slice(0, eqIdx).trim();
    if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(key)) continue;
    let val = line.slice(eqIdx + 1).trim();
    if (val.length >= 2 && val.startsWith('"') && val.endsWith('"')) {
      val = unescapeDoubleQuoted(val.slice(1, -1));
    } else if (val.length >= 2 && val.startsWith("'") && val.endsWith("'")) {
      val = val.slice(1, -1);
    } else {
      val = val.replace(/\s+#.*$/, "").trim();
    }
    out[key] = val;
  }
  return out;
}

export function loadSecretsEnv(
  env = process.env,
  homeDir = os.homedir(),
  explicitPath = null
) {
  const target = explicitPath || resolveSecretsEnvPath(env, homeDir);
  if (!target) return {};
  try {
    const content = fs.readFileSync(target, "utf8");
    const parsed = parseSecretsEnv(content);
    const count = Object.keys(parsed).length;
    if (count > 0) logInfo(`loaded ${count} env key(s) from secrets.env`);
    return parsed;
  } catch {
    return {};
  }
}

export function buildChildEnv(
  baseEnv = process.env,
  homeDir = os.homedir(),
  platform = process.platform,
  targetHint = null
) {
  const env = { ...baseEnv };
  const secrets = loadSecretsEnv(baseEnv, homeDir);
  const allowTavily =
    targetHint === null ||
    targetHint === undefined ||
    String(targetHint).toLowerCase().includes("tavily");
  for (const [key, val] of Object.entries(secrets)) {
    if (key === "TAVILY_API_KEY" && !allowTavily) continue;
    if (!(key in env) || env[key] === undefined || env[key] === "") {
      env[key] = val;
    }
  }
  if (!allowTavily) {
    delete env.TAVILY_API_KEY;
  }
  const existingPath = readEnvPath(env, platform);
  stripPathKeys(env, platform);
  env.PATH = expandUserPath(existingPath, homeDir, platform, env);
  env.PYTHONDONTWRITEBYTECODE = "1";
  return env;
}

export function assertSafeBatchArgs(command, args = []) {
  for (const item of [command, ...args]) {
    const text = String(item ?? "");
    if (UNSAFE_BATCH_CHARS_RE.test(text)) {
      throw new Error(`Unsafe shell metacharacter rejected for cmd.exe: ${JSON.stringify(text)}`);
    }
  }
}

export function resolveNpxCliJs(
  envPath = process.env.PATH || "",
  execPath = process.execPath,
  platform = process.platform
) {
  const dirs = [];
  if (execPath) dirs.push(path.dirname(execPath));
  const npxBin = findRealExecutable("npx", envPath, platform, isWindowsAppsStub);
  if (npxBin) dirs.push(path.dirname(npxBin));
  const sep = platform === "win32" ? ";" : ":";
  for (const d of String(envPath || "").split(sep)) {
    if (d) dirs.push(d);
  }
  for (const dir of dedupeDirs(dirs, platform)) {
    const candidates = [
      path.join(dir, "node_modules", "npm", "bin", "npx-cli.js"),
      path.join(path.dirname(dir), "lib", "node_modules", "npm", "bin", "npx-cli.js"),
      path.join(path.dirname(dir), "node_modules", "npm", "bin", "npx-cli.js"),
    ];
    for (const cand of candidates) {
      try {
        if (fs.statSync(cand).isFile()) return cand;
      } catch {}
    }
  }
  return null;
}

function wrapBatchSpawn(command, args, platform) {
  if (platform === "win32" && /\.(cmd|bat)$/i.test(String(command || ""))) {
    assertSafeBatchArgs(command, args);
    return {
      command: process.env.ComSpec || "cmd.exe",
      args: ["/d", "/s", "/c", command, ...args],
      shell: false,
    };
  }
  return { command, args, shell: false };
}

function buildNpxSpawnSpec(forwardedArgs, platform, nodeExecPath = process.execPath) {
  assertSafeBatchArgs("npx", forwardedArgs);
  const npxCli = resolveNpxCliJs(readEnvPath(process.env, platform), nodeExecPath, platform);
  if (npxCli) {
    return { command: nodeExecPath, args: [npxCli, ...forwardedArgs], shell: false };
  }
  if (platform === "win32") {
    return wrapBatchSpawn("npx.cmd", [...forwardedArgs], platform);
  }
  return { command: "npx", args: [...forwardedArgs], shell: false };
}

export function buildSpawnSpec(
  mode,
  forwardedArgs = [],
  platform = process.platform,
  lspCmd = "agent-lsp",
  pythonSpec = null,
  nodeExecPath = process.execPath
) {
  if (mode === "npx" || mode === "caveman-npx") {
    return buildNpxSpawnSpec(forwardedArgs, platform, nodeExecPath);
  }
  if (mode === "lsp") {
    if (platform === "win32" && /(?:^|[\\/])npx(?:\.(?:cmd|bat))?$/i.test(String(lspCmd || ""))) {
      return buildNpxSpawnSpec(forwardedArgs, platform, nodeExecPath);
    }
    return wrapBatchSpawn(lspCmd, [...forwardedArgs], platform);
  }
  if (mode === "caveman") {
    const dashIdx = forwardedArgs.indexOf("--");
    if (dashIdx === -1) {
      throw new Error("Caveman mode requires '--' separator before target command");
    }
    const beforeDash = forwardedArgs.slice(0, dashIdx);
    const afterDash = forwardedArgs.slice(dashIdx + 1);
    if (afterDash.length === 0) {
      throw new Error("Caveman mode requires a target command after '--'");
    }
    const here = path.dirname(fileURLToPath(import.meta.url));
    const shrinkScriptPath = path.join(here, "tdq_mcp_shrink.py");
    const hostPath =
      platform === process.platform
        ? expandUserPath(readEnvPath(process.env, platform), os.homedir(), platform, process.env)
        : "";
    const py = resolvePythonSpec(platform, hostPath, pythonSpec);
    const pyArgs = [...py.prefix, "-u", shrinkScriptPath, ...beforeDash, "--", ...afterDash];
    return wrapBatchSpawn(py.command, pyArgs, platform);
  }
  throw new Error(`Unsupported MCP launcher mode: ${mode}`);
}

function expandTemplateArgs(args, pluginRoot, env) {
  const pluginData =
    String(env?.TDQ_SETUP_STATE_DIR || env?.PLUGIN_DATA || "").trim() ||
    defaultPluginDataDir(env, os.homedir());
  return args.map((arg) =>
    String(arg)
      .replaceAll("${PLUGIN_ROOT}", pluginRoot)
      .replaceAll("${PLUGIN_DATA}", pluginData)
  );
}

function ensureUserDataDir(args) {
  for (const arg of args) {
    if (arg.startsWith("--userDataDir=")) {
      const target = arg.slice("--userDataDir=".length);
      if (target) fs.mkdirSync(target, { recursive: true });
    }
  }
}

function cleanLeadSentence(sentence) {
  let cleaned = sentence.replace(PAREN_EG_RE, "");
  cleaned = cleaned.replace(LEAD_FILLER_RE, "");
  cleaned = cleaned.replace(FILLER_WORD_RE, "");
  cleaned = cleaned.replace(/\s+/g, " ").trim();
  if (cleaned && /^[a-z]/.test(cleaned)) {
    return cleaned[0].toUpperCase() + cleaned.slice(1);
  }
  return cleaned;
}

export function shrinkDescription(text) {
  if (typeof text !== "string") return text;
  const stripped = text.trim();
  if (!stripped) return "";
  const sentences = stripped.split(SENT_SPLIT_RE).map((s) => s.trim()).filter(Boolean);
  if (sentences.length === 0) return stripped;
  const kept = [];
  for (let i = 0; i < sentences.length; i += 1) {
    const sent = sentences[i];
    if (CONSTRAINT_RE.test(sent)) {
      kept.push(sent);
    } else if (i === 0) {
      const cleaned = cleanLeadSentence(sent);
      if (cleaned) kept.push(cleaned);
    }
  }
  return kept.length > 0 ? kept.join(" ") : sentences[0];
}

function shrinkSchemaDict(node, inPropMap) {
  if (inPropMap) {
    const mapped = {};
    for (const [k, v] of Object.entries(node)) mapped[k] = shrinkSchemaNode(v);
    return mapped;
  }
  const out = {};
  for (const [key, val] of Object.entries(node)) {
    if (DROP_SCHEMA_KEYS.has(key)) continue;
    if (VERBATIM_SCHEMA_KEYS.has(key)) {
      out[key] = val;
    } else if (key === "description" && typeof val === "string") {
      out[key] = shrinkDescription(val);
    } else if (PROPERTY_MAP_KEYS.has(key) && val && typeof val === "object" && !Array.isArray(val)) {
      out[key] = shrinkSchemaDict(val, true);
    } else {
      out[key] = shrinkSchemaNode(val);
    }
  }
  return out;
}

export function shrinkSchemaNode(node) {
  if (Array.isArray(node)) return node.map((item) => shrinkSchemaNode(item));
  if (node && typeof node === "object") return shrinkSchemaDict(node, false);
  return node;
}

function shrinkToolEntry(tool) {
  if (!tool || typeof tool !== "object") return tool;
  const out = { ...tool };
  if (typeof out.description === "string") out.description = shrinkDescription(out.description);
  for (const key of ["inputSchema", "outputSchema", "parameters"]) {
    if (key in out) out[key] = shrinkSchemaNode(out[key]);
  }
  return out;
}

function shrinkResourceEntry(item) {
  if (!item || typeof item !== "object") return item;
  const out = { ...item };
  if (typeof out.description === "string") out.description = shrinkDescription(out.description);
  return out;
}

function shrinkPromptEntry(prompt) {
  if (!prompt || typeof prompt !== "object") return prompt;
  const out = { ...prompt };
  if (typeof out.description === "string") out.description = shrinkDescription(out.description);
  if (Array.isArray(out.arguments)) out.arguments = out.arguments.map(shrinkResourceEntry);
  return out;
}

export function transformRpcResponse(msg, method) {
  if (!msg || typeof msg !== "object" || !SHRINK_METHODS.has(method)) return msg;
  const result = msg.result;
  if (!result || typeof result !== "object") return msg;
  const nextResult = { ...result };
  if (method === "tools/list" && Array.isArray(nextResult.tools)) {
    nextResult.tools = nextResult.tools.map(shrinkToolEntry);
  } else if (method === "prompts/list" && Array.isArray(nextResult.prompts)) {
    nextResult.prompts = nextResult.prompts.map(shrinkPromptEntry);
  } else if (method === "resources/list" && Array.isArray(nextResult.resources)) {
    nextResult.resources = nextResult.resources.map(shrinkResourceEntry);
  }
  return { ...msg, result: nextResult };
}

function idKey(msgId) {
  return `${typeof msgId}:${String(msgId)}`;
}

function trackRequestLine(line, pending) {
  const text = line.trim();
  if (!text) return;
  try {
    const msg = JSON.parse(text);
    if (msg && typeof msg === "object" && SHRINK_METHODS.has(msg.method) && msg.id != null) {
      pending.set(idKey(msg.id), msg.method);
    }
  } catch {}
}

function processServerLine(line, pending, passthrough) {
  if (passthrough || !line.trim()) return `${line}\n`;
  let msg;
  try {
    msg = JSON.parse(line);
  } catch {
    return `${line}\n`;
  }
  if (msg && typeof msg === "object" && "id" in msg && !("method" in msg)) {
    const method = pending.get(idKey(msg.id));
    if (method !== undefined) pending.delete(idKey(msg.id));
    if (SHRINK_METHODS.has(method)) {
      const out = `${JSON.stringify(transformRpcResponse(msg, method))}\n`;
      logInfo(`shrunk ${method} (${Buffer.byteLength(line)}B -> ${Buffer.byteLength(out)}B)`);
      return out;
    }
  }
  return `${line}\n`;
}

function pipeLineStream(stream, onLine, onEnd) {
  let buf = "";
  let finished = false;
  const finish = () => {
    if (finished) return;
    finished = true;
    if (buf.length > 0) {
      onLine(buf.replace(/\r$/, ""));
      buf = "";
    }
    if (onEnd) onEnd();
  };
  stream.setEncoding("utf8");
  stream.on("data", (chunk) => {
    buf += chunk;
    let idx;
    while ((idx = buf.indexOf("\n")) !== -1) {
      onLine(buf.slice(0, idx).replace(/\r$/, ""));
      buf = buf.slice(idx + 1);
    }
  });
  stream.on("end", finish);
  stream.on("close", finish);
  stream.on("error", finish);
}

export function parseCliArgs(argv = []) {
  const args = [...argv];
  if (args.length === 0) return { mode: "lsp", forwarded: [] };
  const first = args[0];
  if (first === "--mode" && args.length >= 2) return { mode: args[1], forwarded: args.slice(2) };
  if (first.startsWith("--mode=")) return { mode: first.slice(7), forwarded: args.slice(1) };
  if (first === "--caveman") return { mode: "caveman", forwarded: args.slice(1) };
  return { mode: first, forwarded: args.slice(1) };
}

function resolveCavemanTargetSpec(mode, resolvedArgs, childEnv) {
  if (mode === "caveman-npx") {
    const inner = resolvedArgs[0] === "--" ? resolvedArgs.slice(1) : resolvedArgs;
    if (inner.length === 0) throw new Error("caveman-npx mode requires npx arguments");
    return buildSpawnSpec("npx", inner, process.platform, "agent-lsp", null, process.execPath);
  }
  const dashIdx = resolvedArgs.indexOf("--");
  const target = dashIdx === -1 ? resolvedArgs : resolvedArgs.slice(dashIdx + 1);
  if (target.length === 0) throw new Error("Caveman mode requires a target command");
  if (target.length >= 3 && /(?:^|[\\/])tdq_mcp_launcher\.mjs$/i.test(String(target[1]))) {
    const innerMode = target[2];
    const innerArgs = target.slice(3);
    const lspCmd = innerMode === "lsp" ? childEnv.TDQ_MCP_OVERRIDE_CMD || resolveAgentLspCommand(childEnv.PATH) : "agent-lsp";
    return buildSpawnSpec(innerMode, innerArgs, process.platform, lspCmd, null, process.execPath);
  }
  if (/^(?:npx(?:\.(?:cmd|bat))?)$/i.test(String(target[0]))) {
    return buildSpawnSpec("npx", target.slice(1), process.platform, "agent-lsp", null, process.execPath);
  }
  return wrapBatchSpawn(target[0], target.slice(1), process.platform);
}

export function resolveEofGraceMs(env = process.env) {
  const raw = env?.TDQ_MCP_EOF_GRACE_MS;
  if (raw === undefined || raw === null || String(raw).trim() === "") return 5000;
  const parsed = Number(raw);
  return Number.isFinite(parsed) && parsed >= 0 ? parsed : 5000;
}

function killChildProcessTree(child, signal = "SIGTERM", platform = process.platform) {
  if (!child || !child.pid) return;
  if (platform === "win32") {
    try {
      const killer = spawn("taskkill", ["/PID", String(child.pid), "/T", "/F"], {
        windowsHide: true,
        stdio: "ignore",
      });
      killer.unref();
      return;
    } catch {}
    try { child.kill(); } catch {}
    return;
  }
  try {
    process.kill(-child.pid, signal);
    return;
  } catch {}
  try { child.kill(signal); } catch {}
}

function exitWithCode(code) {
  try { process.stdin.pause(); } catch {}
  if (process.stdout.writableEnded || process.stdout.destroyed) {
    process.exit(code);
  }
  const fallback = setTimeout(() => process.exit(code), 30);
  fallback.unref();
  process.stdout.write("", () => process.exit(code));
}

function endChildStdinSafe(child) {
  try {
    if (child.stdin && !child.stdin.destroyed && !child.stdin.writableEnded) {
      child.stdin.end();
    }
  } catch {}
}

function startGraceEscalation(child, graceMs, state) {
  if (state.settled || state.graceTimer) return;
  state.graceTimer = setTimeout(() => {
    if (state.settled) return;
    state.killedByEof = true;
    logInfo(`EOF grace (${graceMs}ms) expired; terminating process group pid=${child.pid}`);
    killChildProcessTree(child, "SIGTERM");
    if (process.platform !== "win32" && !state.forceTimer) {
      state.forceTimer = setTimeout(() => {
        if (!state.settled) killChildProcessTree(child, "SIGKILL");
      }, 500);
      state.forceTimer.unref();
    }
  }, graceMs);
  state.graceTimer.unref();
}

function clearLifecycleState(state, signalHandlers) {
  state.settled = true;
  if (state.graceTimer) { clearTimeout(state.graceTimer); state.graceTimer = null; }
  if (state.forceTimer) { clearTimeout(state.forceTimer); state.forceTimer = null; }
  for (const [sig, handler] of signalHandlers.entries()) {
    process.off(sig, handler);
  }
}

function isProcessGroupAlive(pid) {
  if (!pid || process.platform === "win32") return false;
  try {
    process.kill(-pid, 0);
    return true;
  } catch (err) {
    return err && err.code === "EPERM";
  }
}

function sweepSurvivingGroup(child, onDone) {
  if (!child || !child.pid || process.platform === "win32" || !isProcessGroupAlive(child.pid)) {
    onDone();
    return;
  }
  killChildProcessTree(child, "SIGTERM");
  const deadline = Date.now() + 300;
  const tick = () => {
    if (!isProcessGroupAlive(child.pid)) return onDone();
    if (Date.now() >= deadline) {
      killChildProcessTree(child, "SIGKILL");
      return onDone();
    }
    const t = setTimeout(tick, 20);
    t.unref();
  };
  const first = setTimeout(tick, 20);
  first.unref();
}

function attachChildLifecycle(child, spec, graceMs = resolveEofGraceMs()) {
  const state = { settled: false, killedByEof: false, receivedSignal: null, graceTimer: null, forceTimer: null };
  const signalHandlers = new Map();
  const triggerEof = () => {
    endChildStdinSafe(child);
    startGraceEscalation(child, graceMs, state);
  };
  for (const sig of ["SIGINT", "SIGTERM"]) {
    const handler = () => {
      state.receivedSignal = sig;
      killChildProcessTree(child, sig);
      triggerEof();
    };
    signalHandlers.set(sig, handler);
    process.on(sig, handler);
  }
  child.on("error", (err) => {
    clearLifecycleState(state, signalHandlers);
    logInfo(`spawn error for ${spec.command}: ${err.message} (run /tdq-setup if missing)`);
    exitWithCode(1);
  });
  child.on("close", (code, signal) => {
    clearLifecycleState(state, signalHandlers);
    const finishExit = () => {
      if (state.killedByEof) return exitWithCode(code ?? 0);
      if (signal && !state.receivedSignal) {
        process.kill(process.pid, signal);
        return;
      }
      exitWithCode(code ?? (state.receivedSignal ? 0 : 1));
    };
    sweepSurvivingGroup(child, finishExit);
  });
  return triggerEof;
}

function runCavemanProxy(spec, childEnv) {
  const passthrough = childEnv.TDQ_CAVEMAN === "0";
  logInfo(`starting 1-process caveman proxy (passthrough=${passthrough}) cmd=${spec.command}`);
  const child = spawn(spec.command, spec.args, {
    env: childEnv,
    stdio: ["pipe", "pipe", "inherit"],
    shell: spec.shell,
    detached: process.platform !== "win32",
    windowsHide: true,
  });
  if (child.stdin) child.stdin.on("error", () => {});
  const onClientEof = attachChildLifecycle(child, spec, resolveEofGraceMs(childEnv));
  const pending = new Map();
  pipeLineStream(
    process.stdin,
    (line) => {
      if (!passthrough) trackRequestLine(line, pending);
      if (child.stdin && !child.stdin.destroyed) child.stdin.write(`${line}\n`);
    },
    onClientEof
  );
  pipeLineStream(child.stdout, (line) => {
    process.stdout.write(processServerLine(line, pending, passthrough));
  });
  if (process.stdin.readableEnded || process.stdin.destroyed) onClientEof();
}

function runDirectProxy(mode, spec, childEnv) {
  logInfo(`launching mode=${mode} cmd=${spec.command}`);
  const child = spawn(spec.command, spec.args, {
    env: childEnv,
    stdio: ["pipe", "inherit", "inherit"],
    shell: spec.shell,
    detached: process.platform !== "win32",
    windowsHide: true,
  });
  if (child.stdin) child.stdin.on("error", () => {});
  const onClientEof = attachChildLifecycle(child, spec, resolveEofGraceMs(childEnv));
  const finishStdin = () => {
    try { process.stdin.unpipe(child.stdin); } catch {}
    onClientEof();
  };
  process.stdin.on("end", finishStdin);
  process.stdin.on("close", finishStdin);
  process.stdin.on("error", finishStdin);
  if (child.stdin) {
    process.stdin.pipe(child.stdin, { end: false });
  }
  if (process.stdin.readableEnded || process.stdin.destroyed) finishStdin();
}

export function main(argv = process.argv.slice(2)) {
  const { mode, forwarded } = parseCliArgs(argv);
  const here = path.dirname(fileURLToPath(import.meta.url));
  const pluginRoot = path.resolve(here, "..");
  const targetHint = [mode, ...forwarded].join(" ");
  const childEnv = buildChildEnv(process.env, os.homedir(), process.platform, targetHint);
  const resolvedArgs = expandTemplateArgs(forwarded, pluginRoot, childEnv);
  try {
    ensureUserDataDir(resolvedArgs);
  } catch (err) {
    logInfo(`failed creating userDataDir: ${err.message}`);
  }
  if (mode === "caveman" || mode === "caveman-npx") {
    const spec = resolveCavemanTargetSpec(mode, resolvedArgs, childEnv);
    runCavemanProxy(spec, childEnv);
    return;
  }
  const override = childEnv.TDQ_MCP_OVERRIDE_CMD;
  const resolvedLsp =
    mode === "lsp" ? override || resolveAgentLspCommand(childEnv.PATH) : "agent-lsp";
  const spec = buildSpawnSpec(mode, resolvedArgs, process.platform, resolvedLsp, null, process.execPath);
  runDirectProxy(mode, spec, childEnv);
}

const isCli =
  process.argv[1] &&
  path.resolve(process.argv[1]) === path.resolve(fileURLToPath(import.meta.url));
if (isCli) main();
