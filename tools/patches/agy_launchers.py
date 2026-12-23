"""Generate zero-dependency multi-OS Node.js launchers for Antigravity hooks and MCP."""
import os
import stat
from pathlib import Path

from .common_utils import write_utf8

HOOK_LAUNCHER_MJS = """import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

const BINARY_BY_TARGET = Object.freeze({
  "win32:x64": "tdq-dispatch.exe",
  "darwin:arm64": "tdq-dispatch-darwin-arm64",
  "darwin:x64": "tdq-dispatch-darwin-x64",
  "linux:x64": "tdq-dispatch-linux-x86_64",
});

function logEnabled() {
  return process.env.TDQ_LOG !== "0";
}

function logInfo(message) {
  if (!logEnabled()) return;
  const stamp = new Date().toISOString().slice(0, 19);
  process.stderr.write(`[${stamp}] tdq_hook_launcher: ${message}\\n`);
}

export function resolveBinaryName(platform = process.platform, arch = process.arch) {
  return BINARY_BY_TARGET[`${platform}:${arch}`] ?? null;
}

export function isWindowsAppsStub(execPath) {
  return String(execPath || "").toLowerCase().includes("windowsapps");
}

export function selectPythonFallback(platform = process.platform) {
  if (platform === "win32") {
    return [
      { cmd: "py", prefix: ["-3", "-X", "utf8"] },
      { cmd: "python", prefix: ["-X", "utf8"] },
    ];
  }
  return [
    { cmd: "python3", prefix: ["-X", "utf8"] },
    { cmd: "python", prefix: ["-X", "utf8"] },
  ];
}

function resolveExecutableOnPath(cmd, envPath, platform) {
  const sep = platform === "win32" ? ";" : ":";
  const exts = platform === "win32" ? [".exe", ".cmd", ".bat", ""] : [""];
  for (const dir of String(envPath || "").split(sep)) {
    if (!dir) continue;
    for (const ext of exts) {
      const candidate = path.join(dir, cmd.endsWith(ext) ? cmd : `${cmd}${ext}`);
      try {
        if (fs.statSync(candidate).isFile()) return candidate;
      } catch {}
    }
  }
  return null;
}

function tryBinary(binPath, args, pluginRoot, platform) {
  if (platform !== "win32") {
    try {
      fs.chmodSync(binPath, 0o755);
    } catch {}
  }
  const res = spawnSync(binPath, args, {
    cwd: pluginRoot,
    env: { ...process.env, PLUGIN_ROOT: pluginRoot },
    stdio: "inherit",
    windowsHide: true,
  });
  if (!res.error && typeof res.status === "number") return res.status;
  logInfo(`rust binary failed (${res.error?.code || "error"}), trying fallback`);
  return null;
}

function tryPythonDispatch(dispatchScript, args, pluginRoot, platform) {
  if (!fs.existsSync(dispatchScript)) {
    logInfo(`dispatch script missing at ${dispatchScript}`);
    return null;
  }
  const env = { ...process.env, PLUGIN_ROOT: pluginRoot };
  for (const cand of selectPythonFallback(platform)) {
    const resolved = resolveExecutableOnPath(cand.cmd, process.env.PATH, platform);
    if (!resolved || isWindowsAppsStub(resolved)) continue;
    logInfo(`using python fallback via ${resolved}`);
    const res = spawnSync(resolved, [...cand.prefix, dispatchScript, ...args], {
      cwd: pluginRoot,
      env,
      stdio: "inherit",
      windowsHide: true,
    });
    if (!res.error && typeof res.status === "number") return res.status;
  }
  return null;
}

export function main(argv = process.argv.slice(2)) {
  const here = path.dirname(fileURLToPath(import.meta.url));
  const pluginRoot = path.resolve(here, "..");
  const primary = resolveBinaryName();
  const binNames = [primary, process.platform === "win32" ? null : "tdq-dispatch"]
    .filter((v, i, arr) => v && arr.indexOf(v) === i);

  for (const name of binNames) {
    const binPath = path.join(pluginRoot, "bin", name);
    if (!fs.existsSync(binPath)) continue;
    const rc = tryBinary(binPath, argv, pluginRoot, process.platform);
    if (rc !== null) return rc;
  }

  const pyRc = tryPythonDispatch(
    path.join(pluginRoot, "hooks", "scripts", "dispatch.py"),
    argv,
    pluginRoot,
    process.platform
  );
  if (pyRc !== null) return pyRc;

  logInfo("no hook runtime available; returning fail-open {}");
  process.stdout.write("{}\\n");
  return 0;
}

const isCli =
  process.argv[1] &&
  path.resolve(process.argv[1]) === path.resolve(fileURLToPath(import.meta.url));
if (isCli) process.exit(main());
"""

MCP_LAUNCHER_MJS = r"""import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

const UNSAFE_BATCH_CHARS_RE = /[&|<>^%!\r\n]/;
const NPX_BOOL_FLAGS = new Set([
  "-y",
  "--yes",
  "-q",
  "--quiet",
  "--no",
  "--no-install",
  "--prefer-offline",
  "--offline",
  "--ignore-existing",
]);
const NPX_VALUE_FLAGS = new Set(["-p", "--package"]);
const NPX_ABORT_FLAGS = new Set(["-c", "--call"]);
const NON_REGISTRY_SPEC_RE = /^(?:\.|\/|[A-Za-z]:|file:|git\+)|:\/\//;
const SHRINK_METHODS = new Set(["tools/list", "prompts/list", "resources/list"]);
const DROP_SCHEMA_KEYS = new Set(["$schema", "title", "examples", "example", "$comment"]);
const PROPERTY_MAP_KEYS = new Set(["properties", "patternProperties", "$defs", "definitions"]);
const VERBATIM_SCHEMA_KEYS = new Set(["const", "default", "enum"]);
const CONSTRAINT_RE = /(?:\b(?:not|never|only|must|cannot|required|default|const|warning|deprecated)\b|\b\w+n't\b|\$ref)/i;
const SENT_SPLIT_RE = /(?<!e\.g)(?<!i\.e)(?<!etc)(?<!vs)(?<=[.!?])\s+(?=[A-Z0-9`"'(\[])/;
const PAREN_EG_RE = /\s*\((?:e\.g\.|for example|such as)(?=[\W_])[^)]*\)/gi;
const LEAD_FILLER_RE = /^(?:(?:This tool|Use this(?:\s+tool)?\s+to|Allows you to|Enables you to|Used to|In order to)\s+)+/i;
const FILLER_WORD_RE = /\b(?:please|simply|just|basically|actually|essentially|generally|typically|usually)\b\s*/gi;

const DEFAULT_CHROME_EXTRA_ARGS = Object.freeze([
  "--acceptInsecureCerts",
  "--experimentalIncludeAllPages",
  "--categoryNetworkMocks",
  "--categoryExtensions",
  "--experimentalVision",
  "--no-usage-statistics",
]);
const SUPPORTED_WORKSPACE_MODES = new Set([
  "all_drives",
  "safe_drives_plus_cwd",
  "scoped",
  "cwd",
]);
const SUPPORTED_PROFILE_MODES = new Set(["shared", "isolated", "isolated_when_locked"]);
const BANNED_CHROME_FLAGS = new Set([
  "--memorydebugging",
  "--memory-debugging",
  "--allowunrestrictedpaths",
  "--allow-unrestricted-paths",
]);
const WORKSPACE_FLAG_NAMES = new Set(["--workspace", "--filesystemRoot", "--filesystem-root"]);
const EXTERNAL_BROWSER_FLAGS = new Set([
  "--browserurl",
  "--browser-url",
  "--wsendpoint",
  "--ws-endpoint",
  "--autoconnect",
  "--auto-connect",
]);

const MULTI_VALUE_FLAGS = new Set(["--chromeArg", "--chrome-arg"]);

function logEnabled(env = process.env) {
  return process.env.TDQ_LOG !== "0" && env?.TDQ_LOG !== "0";
}

function logInfo(message, env = process.env) {
  if (!logEnabled(env)) return;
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

function pathApiFor(samplePath, platform) {
  const raw = String(samplePath || "");
  if (/^[A-Za-z]:|^\\\\/.test(raw) || raw.includes("\\")) return path.win32;
  if (platform === "win32" && !raw.startsWith("/")) return path.win32;
  return platform === "win32" ? path : path.posix;
}

function selectPathApi(home, platform) {
  return pathApiFor(home, platform);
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

function collectFnmBases(home, platform, envVars, pathApi) {
  const bases = [pathApi.join(home, ".local", "share", "fnm"), pathApi.join(home, ".fnm")];
  if (platform !== "win32") return bases;
  for (const key of ["APPDATA", "LOCALAPPDATA"]) {
    const root = envVars?.[key];
    if (root) bases.push(pathApiFor(root, platform).join(root, "fnm"));
  }
  return bases;
}

function collectFnmDirs(home, platform, envVars, pathApi) {
  const dirs = [];
  for (const base of collectFnmBases(home, platform, envVars, pathApi)) {
    const pApi = pathApiFor(base, platform);
    dirs.push(pApi.join(base, "aliases", "default", "bin"));
    if (platform === "win32") dirs.push(pApi.join(base, "aliases", "default"));
    dirs.push(base);
  }
  return dirs;
}

function collectWinNodeDirs(home, envVars) {
  const dirs = [];
  const add = (base, ...parts) => {
    if (base) dirs.push(pathApiFor(base, "win32").join(base, ...parts));
  };
  add(envVars?.NVM_HOME);
  add(envVars?.NVM_SYMLINK);
  add(envVars?.APPDATA, "npm");
  add(envVars?.USERPROFILE || home, "scoop", "shims");
  add(envVars?.LOCALAPPDATA, "Volta", "bin");
  add(envVars?.USERPROFILE || home, ".volta", "bin");
  add(envVars?.ProgramFiles || envVars?.PROGRAMFILES, "nodejs");
  add(envVars?.["ProgramFiles(x86)"], "nodejs");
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

function buildUserBinDirs(homeDir, platform, envVars = process.env) {
  const home = homeDir || os.homedir();
  const pathApi = selectPathApi(home, platform);
  const dirs = [pathApi.join(home, ".local", "bin"), pathApi.join(home, ".cargo", "bin")];
  if (platform === "win32" && envVars?.USERPROFILE) {
    const upApi = pathApiFor(envVars.USERPROFILE, platform);
    dirs.push(upApi.join(envVars.USERPROFILE, ".local", "bin"));
    dirs.push(upApi.join(envVars.USERPROFILE, ".cargo", "bin"));
  }
  dirs.push(...collectFnmDirs(home, platform, envVars, pathApi));
  dirs.push(...collectNvmNodeDirs(home, platform, pathApi));
  if (platform === "win32") {
    dirs.push(...collectWinNodeDirs(home, envVars));
  } else {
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
    const pApi = pathApiFor(dir, platform);
    for (const ext of exts) {
      const candidate = pApi.join(dir, ext && !cmd.endsWith(ext) ? `${cmd}${ext}` : cmd);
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

function detectHostKind(env = process.env) {
  const explicit = String(env?.TDQ_HOST || "").trim().toLowerCase();
  if (explicit === "claude" || explicit === "codex" || explicit === "agy") return explicit;
  if (String(env?.CLAUDE_PLUGIN_ROOT || env?.CLAUDE_PLUGIN_DATA || "").trim()) return "claude";
  if (
    String(
      env?.CODEX_PLUGIN_ROOT ||
        env?.CODEX_HOME ||
        env?.CODEX_THREAD_ID ||
        env?.CODEX_TOOL_CALL_ID ||
        ""
    ).trim()
  ) {
    return "codex";
  }
  return "agy";
}

export function resolvePluginRoot(env = process.env) {
  for (const key of ["PLUGIN_ROOT", "CLAUDE_PLUGIN_ROOT", "CODEX_PLUGIN_ROOT"]) {
    const val = String(env?.[key] || "").trim();
    if (val) return val;
  }
  const here = path.dirname(fileURLToPath(import.meta.url));
  return path.resolve(here, "..");
}

function defaultHostPluginDataDir(env = process.env, homeDir = os.homedir()) {
  const home = homeDir || env?.HOME || env?.USERPROFILE || os.homedir();
  const pApi = selectPathApi(home, process.platform);
  const host = detectHostKind(env);
  if (host === "claude" || host === "codex") {
    return pApi.join(home, ".tdq", "plugin-data", host);
  }
  return pApi.join(home, ".gemini", "antigravity", "plugin_data", "tdq-workflow-agy");
}

export function defaultPluginDataDir(env = process.env, homeDir = os.homedir()) {
  for (const key of ["PLUGIN_DATA", "CLAUDE_PLUGIN_DATA", "CODEX_PLUGIN_DATA", "TDQ_SETUP_STATE_DIR"]) {
    const val = String(env?.[key] || "").trim();
    if (val) return val;
  }
  return defaultHostPluginDataDir(env, homeDir);
}

export function resolveSecretsEnvPath(env = process.env, homeDir = os.homedir()) {
  const stateDir = String(env?.TDQ_SETUP_STATE_DIR || "").trim();
  if (stateDir) return path.join(stateDir, "secrets.env");
  if (env?.TDQ_KHONG_CHAM_MAY !== "1") {
    const pluginData = String(env?.PLUGIN_DATA || env?.CLAUDE_PLUGIN_DATA || env?.CODEX_PLUGIN_DATA || "").trim();
    if (pluginData) return path.join(pluginData, "secrets.env");
  }
  return path.join(defaultHostPluginDataDir(env, homeDir), "secrets.env");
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

function pushDirWithRealpath(dirs, target, isFile, platform) {
  if (!target) return null;
  const dir = isFile ? pathApiFor(target, platform).dirname(target) : target;
  dirs.push(dir);
  try {
    const real = fs.realpathSync(target);
    if (isFile && /npx-cli\.js$/i.test(real) && fs.statSync(real).isFile()) return real;
    dirs.push(isFile ? pathApiFor(real, platform).dirname(real) : real);
  } catch {}
  return null;
}

function findNpxCliInDir(dir, platform) {
  const pApi = pathApiFor(dir, platform);
  const parent = pApi.dirname(dir);
  const candidates = [
    pApi.join(dir, "node_modules", "npm", "bin", "npx-cli.js"),
    pApi.join(parent, "lib", "node_modules", "npm", "bin", "npx-cli.js"),
    pApi.join(parent, "node_modules", "npm", "bin", "npx-cli.js"),
  ];
  for (const cand of candidates) {
    try {
      if (!fs.statSync(cand).isFile()) continue;
      return fs.lstatSync(cand).isSymbolicLink() ? fs.realpathSync(cand) : cand;
    } catch {}
  }
  return null;
}

function collectEnvPathDirs(envPath, platform) {
  const dirs = [];
  const sep = platform === "win32" ? ";" : ":";
  for (const d of String(envPath || "").split(sep)) {
    if (d) pushDirWithRealpath(dirs, d, false, platform);
  }
  return dirs;
}

export function resolveNpxCliJs(
  envPath = process.env.PATH || "",
  execPath = process.execPath,
  platform = process.platform
) {
  const execDirs = [];
  pushDirWithRealpath(execDirs, execPath, true, platform);
  for (const dir of dedupeDirs(execDirs, platform)) {
    const hit = findNpxCliInDir(dir, platform);
    if (hit) return hit;
  }
  const npxDirs = [];
  const npxBin = findRealExecutable("npx", envPath, platform, isWindowsAppsStub);
  const directNpx = pushDirWithRealpath(npxDirs, npxBin, true, platform);
  if (directNpx) return directNpx;
  npxDirs.push(...collectEnvPathDirs(envPath, platform));
  for (const dir of dedupeDirs(npxDirs, platform)) {
    const hit = findNpxCliInDir(dir, platform);
    if (hit) return hit;
  }
  return null;
}

function wrapBatchSpawn(command, args, platform, cwd = process.cwd(), envVars = process.env) {
  if (platform === "win32" && /\.(cmd|bat)$/i.test(String(command || ""))) {
    assertSafeBatchArgs(command, args);
    return {
      command: envVars?.ComSpec || process.env.ComSpec || "cmd.exe",
      args: ["/d", "/s", "/c", command, ...args],
      shell: false,
      cwd,
    };
  }
  return { command, args, shell: false, cwd };
}

function quoteWinCmdArg(raw) {
  const s = String(raw ?? "");
  if (s.includes('"') || s.endsWith("\\")) {
    throw new Error(`Unsafe quote or trailing backslash in cmd.exe arg: ${JSON.stringify(s)}`);
  }
  return !s || /[\s\t]/.test(s) ? `"${s}"` : s;
}

export function prepareBatchExecution(spec, platform = process.platform) {
  const baseArgs = Array.isArray(spec?.args) ? spec.args : [];
  if (
    platform === "win32" &&
    spec?.shell === false &&
    /(?:^|[\\/])cmd(?:\.exe)?$/i.test(String(spec?.command || "")) &&
    baseArgs.length >= 4 &&
    String(baseArgs[0]).toLowerCase() === "/d" &&
    String(baseArgs[1]).toLowerCase() === "/s" &&
    String(baseArgs[2]).toLowerCase() === "/c"
  ) {
    assertSafeBatchArgs(baseArgs[3], baseArgs.slice(4));
    const cmdLine = baseArgs.slice(3).map(quoteWinCmdArg).join(" ");
    return {
      args: ["/d", "/s", "/c", `"${cmdLine}"`],
      windowsVerbatimArguments: true,
    };
  }
  return { args: baseArgs, windowsVerbatimArguments: false };
}

export function buildNpxSpawnSpec(
  forwardedArgs,
  platform = process.platform,
  nodeExecPath = process.execPath,
  envVars = process.env,
  cwd = process.cwd()
) {
  const { args: cleanArgs } = stripUpgradeMcpFlag(forwardedArgs);
  const npxCli = resolveNpxCliJs(readEnvPath(envVars, platform), nodeExecPath, platform);
  if (npxCli) {
    return { command: nodeExecPath, args: [npxCli, ...cleanArgs], shell: false, cwd };
  }
  if (platform === "win32") {
    return wrapBatchSpawn("npx.cmd", [...cleanArgs], platform, cwd, envVars);
  }
  return { command: "npx", args: [...cleanArgs], shell: false, cwd };
}

function stripUpgradeMcpFlag(args = []) {
  let upgradeMcp = false;
  const cleaned = [];
  for (const raw of args) {
    const text = String(raw ?? "");
    if (text === "--upgrade-mcp") {
      upgradeMcp = true;
    } else {
      cleaned.push(text);
    }
  }
  return { upgradeMcp, args: cleaned };
}

function hasInjectedMockNpxCli(nodeExecPath, platform) {
  if (!nodeExecPath) return false;
  const pApi = pathApiFor(nodeExecPath, platform);
  const dir = pApi.dirname(nodeExecPath);
  const parent = pApi.dirname(dir);
  const pairs = [
    [pApi.join(dir, "node_modules", "npm", "bin", "npx-cli.js"), pApi.join(dir, "node_modules", "npm", "package.json")],
    [pApi.join(parent, "lib", "node_modules", "npm", "bin", "npx-cli.js"), pApi.join(parent, "lib", "node_modules", "npm", "package.json")],
    [pApi.join(parent, "node_modules", "npm", "bin", "npx-cli.js"), pApi.join(parent, "node_modules", "npm", "package.json")],
  ];
  for (const [cliPath, pkgPath] of pairs) {
    try {
      if (fs.statSync(cliPath).isFile() && !fs.existsSync(pkgPath)) return true;
    } catch {}
  }
  return false;
}

function splitPackageSpec(spec) {
  const raw = String(spec || "").trim();
  if (!raw || NON_REGISTRY_SPEC_RE.test(raw)) return null;
  const scoped = raw.startsWith("@");
  const atIdx = raw.indexOf("@", scoped ? 1 : 0);
  const pkgName = atIdx > 0 ? raw.slice(0, atIdx) : raw;
  if (scoped && !pkgName.includes("/")) return null;
  const requestedVersion = atIdx > 0 ? raw.slice(atIdx + 1) : "";
  const defaultBin = scoped ? pkgName.split("/")[1] : pkgName;
  return { pkgName, requestedVersion, defaultBin };
}

function readPkgFlagToken(args, idx) {
  const tok = String(args[idx] ?? "");
  if (tok.startsWith("--package=")) return { spec: tok.slice(10), step: 1 };
  if (tok.startsWith("-p=")) return { spec: tok.slice(3), step: 1 };
  if (NPX_VALUE_FLAGS.has(tok) && idx + 1 < args.length) {
    return { spec: String(args[idx + 1] ?? ""), step: 2 };
  }
  return null;
}

function isAbortNpxToken(tok) {
  return tok === "--" || NPX_ABORT_FLAGS.has(tok) || tok.startsWith("--call=");
}

function isFlagNpxToken(tok) {
  return NPX_BOOL_FLAGS.has(tok) || tok.startsWith("-");
}

function resolveParsedNpxTarget(explicitPkg, tok, restArgs) {
  const parsed = splitPackageSpec(explicitPkg === null ? tok : explicitPkg);
  if (!parsed) return null;
  const binName = explicitPkg ? tok : parsed.defaultBin;
  return { ...parsed, binName, toolArgs: restArgs };
}

function parseNpxPackageArgs(args) {
  let explicitPkg = null;
  for (let i = 0; i < args.length; i += 1) {
    const tok = String(args[i]);
    if (isAbortNpxToken(tok)) return null;
    const pkgFlag = readPkgFlagToken(args, i);
    if (pkgFlag) {
      if (explicitPkg !== null) return null;
      explicitPkg = pkgFlag.spec;
      i += pkgFlag.step - 1;
      continue;
    }
    if (isFlagNpxToken(tok)) continue;
    return resolveParsedNpxTarget(explicitPkg, tok, args.slice(i + 1));
  }
  return null;
}

function resolveCacheHome(envVars, options) {
  if (options.homeDir) return options.homeDir;
  if (envVars?.HOME) return envVars.HOME;
  if (envVars?.USERPROFILE) return envVars.USERPROFILE;
  return envVars === process.env ? os.homedir() : "";
}

function appendWinCacheDirs(dirs, home, platform, envVars) {
  for (const key of ["LOCALAPPDATA", "APPDATA"]) {
    const base = envVars?.[key];
    if (base) dirs.push(pathApiFor(base, platform).join(base, "npm-cache", "_npx"));
  }
  if (home) dirs.push(pathApiFor(home, platform).join(home, "npm-cache", "_npx"));
}

function resolveNpxCacheDirs(platform, envVars, options) {
  const dirs = [];
  const customCache = envVars?.npm_config_cache ?? envVars?.NPM_CONFIG_CACHE;
  if (customCache) dirs.push(pathApiFor(customCache, platform).join(customCache, "_npx"));
  const home = resolveCacheHome(envVars, options);
  if (platform === "win32") appendWinCacheDirs(dirs, home, platform, envVars);
  if (home) dirs.push(pathApiFor(home, platform).join(home, ".npm", "_npx"));
  return dedupeDirs(dirs, platform);
}

function readOptionalJson(filePath) {
  if (!fs.existsSync(filePath)) return { state: "missing", data: null };
  try {
    const parsed = JSON.parse(fs.readFileSync(filePath, "utf8"));
    const ok = parsed && typeof parsed === "object" && !Array.isArray(parsed);
    return ok ? { state: "ok", data: parsed } : { state: "corrupt", data: null };
  } catch {
    return { state: "corrupt", data: null };
  }
}

function matchesNpxPkgList(npxPkgs, pkgName, requestedVersion) {
  if (!Array.isArray(npxPkgs)) return false;
  const exact = requestedVersion ? `${pkgName}@${requestedVersion}` : "";
  for (const item of npxPkgs) {
    const entry = String(item || "");
    if (exact && entry === exact) return true;
    if (!exact && (entry === pkgName || entry.startsWith(`${pkgName}@`))) return true;
  }
  return false;
}

function hasRootDep(rootPkg, pkgName) {
  const deps = rootPkg.dependencies;
  const optDeps = rootPkg.optionalDependencies;
  return Boolean((deps && pkgName in deps) || (optDeps && pkgName in optDeps));
}

function matchesRootCacheManifest(rootPkg, parsedPkg, checkVersion) {
  if (!rootPkg) return false;
  const npxPkgs = rootPkg._npx?.packages;
  if (!hasRootDep(rootPkg, parsedPkg.pkgName) && !matchesNpxPkgList(npxPkgs, parsedPkg.pkgName, "")) {
    return false;
  }
  const reqVer = parsedPkg.requestedVersion;
  if (!checkVersion || !reqVer || reqVer === "latest") return true;
  return matchesNpxPkgList(npxPkgs, parsedPkg.pkgName, reqVer);
}

function resolvePkgBinField(meta, parsedPkg) {
  if (meta.bin === undefined) return null;
  if (typeof meta.bin === "string") {
    return parsedPkg.binName === parsedPkg.defaultBin ? meta.bin : false;
  }
  if (meta.bin && typeof meta.bin === "object" && !Array.isArray(meta.bin)) {
    const hit = meta.bin[parsedPkg.binName];
    return typeof hit === "string" && hit ? hit : false;
  }
  return false;
}

function isCacheVersionSatisfied(meta, rootPkg, parsedPkg) {
  const reqVer = parsedPkg.requestedVersion;
  if (!reqVer || reqVer === "latest") return true;
  if (String(meta.version || "") === reqVer) return true;
  return matchesNpxPkgList(rootPkg?._npx?.packages, parsedPkg.pkgName, reqVer);
}

function validateInnerPkg(pkgDir, rootRes, parsedPkg, pApi) {
  const innerRes = readOptionalJson(pApi.join(pkgDir, "package.json"));
  if (innerRes.state === "corrupt") return null;
  if (innerRes.state === "missing") {
    if (!matchesRootCacheManifest(rootRes.data, parsedPkg, true)) return null;
    return { version: "", binRel: null, pkgDir: null };
  }
  const meta = innerRes.data;
  if (meta.name !== parsedPkg.pkgName || !isCacheVersionSatisfied(meta, rootRes.data, parsedPkg)) return null;
  const binRel = resolvePkgBinField(meta, parsedPkg);
  return binRel === false ? null : { version: String(meta.version || ""), binRel, pkgDir };
}

function inspectCacheHashDir(hashDir, parsedPkg, pApi) {
  const rootRes = readOptionalJson(pApi.join(hashDir, "package.json"));
  if (rootRes.state === "corrupt") return null;
  if (rootRes.state === "ok" && !matchesRootCacheManifest(rootRes.data, parsedPkg, false)) return null;
  const pkgDir = pApi.join(hashDir, "node_modules", ...parsedPkg.pkgName.split("/"));
  return validateInnerPkg(pkgDir, rootRes, parsedPkg, pApi);
}

function isValidExecutableFile(filePath, platform) {
  try {
    const st = fs.statSync(filePath);
    if (!st.isFile() || st.size <= 0) return false;
    if (platform !== "win32" && (st.mode & 0o111) === 0) return false;
    const mode = platform === "win32" ? fs.constants.R_OK : fs.constants.R_OK | fs.constants.X_OK;
    fs.accessSync(filePath, mode);
    return true;
  } catch {
    return false;
  }
}

function resolveJsEntryFromPackage(pkgMatch, pApi) {
  if (!pkgMatch.binRel || !pkgMatch.pkgDir || !/\.(?:c|m)?js$/i.test(pkgMatch.binRel)) return null;
  const resolved = pApi.resolve(pkgMatch.pkgDir, pkgMatch.binRel);
  const rel = pApi.relative(pkgMatch.pkgDir, resolved);
  if (!rel || rel.startsWith("..") || pApi.isAbsolute(rel)) return null;
  return isValidExecutableFile(resolved, "win32") ? resolved : null;
}

function buildWinCachedBinSpec(binDir, pkgMatch, parsedPkg, nodeExecPath, envVars, cwd, pApi) {
  const exeCand = pApi.join(binDir, `${parsedPkg.binName}.exe`);
  if (isValidExecutableFile(exeCand, "win32")) {
    return { command: exeCand, args: [...parsedPkg.toolArgs], shell: false, cwd };
  }
  for (const ext of [".cmd", ".bat"]) {
    const cmdCand = pApi.join(binDir, `${parsedPkg.binName}${ext}`);
    if (!isValidExecutableFile(cmdCand, "win32")) continue;
    const jsEntry = resolveJsEntryFromPackage(pkgMatch, pApi);
    if (jsEntry) {
      return { command: nodeExecPath, args: [jsEntry, ...parsedPkg.toolArgs], shell: false, cwd };
    }
    return wrapBatchSpawn(cmdCand, [...parsedPkg.toolArgs], "win32", cwd, envVars);
  }
  return null;
}

function listCacheHashDirs(cacheDir, pApi) {
  try {
    return fs
      .readdirSync(cacheDir, { withFileTypes: true })
      .filter((entry) => entry.isDirectory())
      .map((entry) => {
        const full = pApi.join(cacheDir, entry.name);
        try {
          return { path: full, mtimeMs: fs.statSync(full).mtimeMs };
        } catch {
          return { path: full, mtimeMs: 0 };
        }
      });
  } catch {
    return [];
  }
}

function resolveCachedBinFromHash(hashDir, parsedPkg, platform, nodeExecPath, envVars, cwd, pApi) {
  const pkgMatch = inspectCacheHashDir(hashDir, parsedPkg, pApi);
  if (!pkgMatch) return null;
  const binDir = pApi.join(hashDir, "node_modules", ".bin");
  if (platform === "win32") {
    return buildWinCachedBinSpec(binDir, pkgMatch, parsedPkg, nodeExecPath, envVars, cwd, pApi);
  }
  const posixCand = pApi.join(binDir, parsedPkg.binName);
  if (!isValidExecutableFile(posixCand, platform)) return null;
  return { command: posixCand, args: [...parsedPkg.toolArgs], shell: false, cwd };
}

function resolveCachedNpxSpawnSpec(parsedPkg, platform, nodeExecPath, envVars, cwd, options = {}) {
  const candidates = [];
  for (const cacheDir of resolveNpxCacheDirs(platform, envVars, options)) {
    const pApi = pathApiFor(cacheDir, platform);
    for (const dirInfo of listCacheHashDirs(cacheDir, pApi)) {
      const pkgMatch = inspectCacheHashDir(dirInfo.path, parsedPkg, pApi);
      if (pkgMatch) candidates.push({ ...dirInfo, version: pkgMatch.version, pApi });
    }
  }
  candidates.sort((a, b) => compareSemverDesc(a.version, b.version) || b.mtimeMs - a.mtimeMs);
  for (const cand of candidates) {
    const spec = resolveCachedBinFromHash(cand.path, parsedPkg, platform, nodeExecPath, envVars, cwd, cand.pApi);
    if (spec) {
      logInfo(`resolved cached mcp bin ${spec.command} for ${parsedPkg.pkgName}`, envVars);
      return spec;
    }
  }
  if (candidates.length > 0) {
    logInfo(`cached mcp bin unusable for ${parsedPkg.pkgName}; falling back to npx`, envVars);
  }
  return null;
}

function buildCachedOrNpxSpawnSpec(
  forwardedArgs,
  platform = process.platform,
  nodeExecPath = process.execPath,
  envVars = process.env,
  cwd = process.cwd(),
  options = {}
) {
  const stripped = stripUpgradeMcpFlag(forwardedArgs);
  const upgradeMcp = Boolean(
    options.upgradeMcp || stripped.upgradeMcp ||
    envVars?.TDQ_UPGRADE_MCP === "1" || envVars?.TDQ_MCP_UPGRADE === "1"
  );
  const parsedPkg = parseNpxPackageArgs(stripped.args);
  if (upgradeMcp && parsedPkg) {
    logInfo(`bypassing mcp bin cache (--upgrade-mcp) for ${parsedPkg.pkgName}`, envVars);
  } else if (parsedPkg && !hasInjectedMockNpxCli(nodeExecPath, platform)) {
    const cached = resolveCachedNpxSpawnSpec(parsedPkg, platform, nodeExecPath, envVars, cwd, options);
    if (cached) return cached;
  }
  return buildNpxSpawnSpec(stripped.args, platform, nodeExecPath, envVars, cwd);
}

function buildCavemanPythonSpec(forwardedArgs, platform, pythonSpec, envVars, cwd) {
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
      ? expandUserPath(readEnvPath(envVars, platform), os.homedir(), platform, envVars)
      : "";
  const py = resolvePythonSpec(platform, hostPath, pythonSpec);
  const pyArgs = [...py.prefix, "-u", shrinkScriptPath, ...beforeDash, "--", ...afterDash];
  return wrapBatchSpawn(py.command, pyArgs, platform, cwd, envVars);
}

export function buildSpawnSpec(
  mode,
  forwardedArgs = [],
  platform = process.platform,
  lspCmd = "agent-lsp",
  pythonSpec = null,
  nodeExecPath = process.execPath,
  envVars = process.env,
  cwd = process.cwd(),
  options = {}
) {
  if (mode === "npx" || mode === "caveman-npx") {
    return buildCachedOrNpxSpawnSpec(forwardedArgs, platform, nodeExecPath, envVars, cwd, options);
  }
  if (mode === "lsp") {
    if (platform === "win32" && /(?:^|[\\/])npx(?:\.(?:cmd|bat))?$/i.test(String(lspCmd || ""))) {
      return buildCachedOrNpxSpawnSpec(forwardedArgs, platform, nodeExecPath, envVars, cwd, options);
    }
    return wrapBatchSpawn(lspCmd, [...forwardedArgs], platform, cwd, envVars);
  }
  if (mode === "caveman") {
    return buildCavemanPythonSpec(forwardedArgs, platform, pythonSpec, envVars, cwd);
  }
  throw new Error(`Unsupported MCP launcher mode: ${mode}`);
}

function defaultChromeDevtoolsConfig() {
  return {
    workspace_mode: "all_drives",
    workspaces: [],
    extra_args: [...DEFAULT_CHROME_EXTRA_ARGS],
    profile_mode: "isolated_when_locked",
  };
}

function isBannedChromeFlag(arg) {
  const text = String(arg || "").trim();
  const flag = (text.split("=")[0] || "").toLowerCase();
  return BANNED_CHROME_FLAGS.has(flag);
}

function normalizeStringList(items, excludeFn = null) {
  const out = [];
  for (const item of items) {
    const val = String(item ?? "").trim();
    if (val && (!excludeFn || !excludeFn(val))) out.push(val);
  }
  return out;
}

function normalizeChromeDevtoolsConfig(raw, env = process.env, homeDir = os.homedir()) {
  const base = defaultChromeDevtoolsConfig();
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return base;
  if (SUPPORTED_WORKSPACE_MODES.has(raw.workspace_mode)) base.workspace_mode = raw.workspace_mode;
  if (SUPPORTED_PROFILE_MODES.has(raw.profile_mode)) base.profile_mode = raw.profile_mode;
  if (Array.isArray(raw.workspaces)) {
    base.workspaces = normalizeStringList(expandTemplateArgs(raw.workspaces, "", env, homeDir));
  }
  if (Array.isArray(raw.extra_args)) {
    const expanded = expandTemplateArgs(raw.extra_args, "", env, homeDir);
    base.extra_args = normalizeStringList(expanded, isBannedChromeFlag);
  }
  return base;
}

function resolveChromeConfigPath(env, homeDir) {
  const override = String(env?.TDQ_CHROME_DEVTOOLS_CONFIG ?? "").trim();
  if (override === "0") return "";
  if (override) return expandTemplateString(override, "", env, homeDir);
  const home = homeDir || env?.HOME || env?.USERPROFILE || os.homedir();
  return pathApiFor(home, process.platform).join(home, ".tdq", "chrome-devtools.json");
}

export function loadChromeDevtoolsConfig(env = process.env, homeDir = os.homedir()) {
  const cfgPath = resolveChromeConfigPath(env, homeDir);
  if (!cfgPath) return defaultChromeDevtoolsConfig();
  try {
    const parsed = JSON.parse(fs.readFileSync(cfgPath, "utf8"));
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      return normalizeChromeDevtoolsConfig(parsed, env, homeDir);
    }
    logInfo(`invalid chrome-devtools config at ${cfgPath}, using defaults`, env);
  } catch (err) {
    const reason = err?.code === "ENOENT" ? "missing" : err?.message ?? "unreadable";
    logInfo(`chrome-devtools config ${reason} (${cfgPath}), using defaults`, env);
  }
  return defaultChromeDevtoolsConfig();
}

function statExistsDir(target, statFn) {
  if (!target) return false;
  try {
    const st = statFn(target);
    return st !== false && (typeof st?.isDirectory !== "function" || st.isDirectory());
  } catch {
    return false;
  }
}

export function resolveAvailableDrives(platform = process.platform, statFn = fs.statSync) {
  if (platform !== "win32") return statExistsDir("/", statFn) ? ["/"] : [];
  const drives = [];
  for (let code = 65; code <= 90; code += 1) {
    const letter = String.fromCharCode(code);
    if (statExistsDir(`${letter}:\\`, statFn)) drives.push(`${letter}:/`);
  }
  return drives;
}

function collectUserSafeDirs(homeDir, platform, statFn) {
  if (!homeDir) return [];
  const pApi = pathApiFor(homeDir, platform);
  const out = [];
  for (const sub of ["Downloads", "Desktop", "Documents"]) {
    const dir = pApi.join(homeDir, sub);
    if (statExistsDir(dir, statFn)) out.push(dir);
  }
  return out;
}

function resolveSafeDrives(drives, options, statFn) {
  const env = options.env ?? process.env;
  const platform = options.platform ?? process.platform;
  const sysLetter = String(env?.SystemDrive ?? "C:").replace(/[:\\/]+$/, "").toUpperCase();
  const sysRoot = platform === "win32" ? `${sysLetter}:/` : "/";
  const nonSys = drives.filter((d) => (platform === "win32" ? d.toUpperCase() !== sysRoot : d !== sysRoot));
  const home = options.homeDir ?? env?.USERPROFILE ?? env?.HOME ?? os.homedir();
  return [...nonSys, ...collectUserSafeDirs(home, platform, statFn)];
}

function resolveConfiguredWorkspaces(config, options) {
  const platform = options.platform ?? process.platform;
  const cwd = options.cwd ?? process.cwd();
  const statFn = options.statFn ?? fs.statSync;
  const tail = cwd ? [cwd] : [];
  if (config.workspace_mode === "cwd") return tail;
  const existingCustom = config.workspaces.filter((ws) => statExistsDir(ws, statFn));
  if (config.workspace_mode === "scoped") return [...existingCustom, ...tail];
  const drives = resolveAvailableDrives(platform, statFn);
  if (config.workspace_mode === "safe_drives_plus_cwd") {
    return [...resolveSafeDrives(drives, options, statFn), ...existingCustom, ...tail];
  }
  return [...drives, ...existingCustom, ...tail];
}

function normalizeWorkspaceKey(rawPath, platform) {
  let text = String(rawPath || "").trim();
  if (!text) return "";
  if (platform === "win32" || /^[A-Za-z]:/.test(text)) {
    text = text.replace(/\\/g, "/");
    if (!/^[A-Za-z]:\/$/.test(text)) text = text.replace(/\/+$/, "");
    return text.toLowerCase();
  }
  return text !== "/" ? text.replace(/\/+$/, "") : text;
}

function readFlagArgAt(args, idx, matchFn) {
  const arg = String(args[idx] ?? "");
  const eqIdx = arg.indexOf("=");
  if (eqIdx > 0 && matchFn(arg.slice(0, eqIdx))) {
    return { matched: true, value: arg.slice(eqIdx + 1).trim(), consumedNext: false };
  }
  if (matchFn(arg) && idx + 1 < args.length) {
    const nextVal = String(args[idx + 1] ?? "").trim();
    const takeNext = Boolean(nextVal) && !nextVal.startsWith("--");
    return { matched: true, value: takeNext ? nextVal : "", consumedNext: takeNext };
  }
  return { matched: matchFn(arg), value: "", consumedNext: false };
}

function collectExistingWorkspaces(args, platform) {
  const seen = new Set();
  const isWsFlag = (flag) => WORKSPACE_FLAG_NAMES.has(flag);
  for (let i = 0; i < args.length; i += 1) {
    const hit = readFlagArgAt(args, i, isWsFlag);
    if (hit.value) {
      const key = normalizeWorkspaceKey(hit.value, platform);
      if (key) seen.add(key);
    }
    if (hit.consumedNext) i += 1;
  }
  return seen;
}

function appendWorkspaceArgs(targetArgs, workspaces, platform) {
  const seen = collectExistingWorkspaces(targetArgs, platform);
  for (const ws of workspaces) {
    const key = normalizeWorkspaceKey(ws, platform);
    if (!key || seen.has(key)) continue;
    seen.add(key);
    targetArgs.push(`--workspace=${ws}`);
  }
}

function collectExistingFlagTokens(targetArgs) {
  const existing = new Set();
  for (const arg of targetArgs) {
    const text = String(arg ?? "");
    existing.add(text);
    const eqIdx = text.indexOf("=");
    if (eqIdx > 0) existing.add(text.slice(0, eqIdx));
  }
  return existing;
}

function appendExtraArgs(targetArgs, extraArgs) {
  const existing = collectExistingFlagTokens(targetArgs);
  for (const flag of extraArgs) {
    if (!flag || isBannedChromeFlag(flag)) continue;
    const eqIdx = flag.indexOf("=");
    const name = eqIdx > 0 ? flag.slice(0, eqIdx) : flag;
    const singleKeyMatch = eqIdx > 0 && !MULTI_VALUE_FLAGS.has(name) && existing.has(name);
    if (existing.has(flag) || singleKeyMatch) continue;
    existing.add(flag);
    targetArgs.push(flag);
  }
}

function isChromeDevtoolsTarget(args) {
  return Array.isArray(args) && args.some((a) => String(a || "").toLowerCase().includes("chrome-devtools-mcp"));
}

function splitTargetArgs(args) {
  const dashIdx = args.indexOf("--");
  if (dashIdx !== -1 && isChromeDevtoolsTarget(args.slice(dashIdx + 1))) {
    return { prefix: args.slice(0, dashIdx + 1), target: args.slice(dashIdx + 1) };
  }
  return { prefix: [], target: [...args] };
}

function hasExternalBrowserArg(args) {
  for (const raw of args) {
    const text = String(raw ?? "");
    const eqIdx = text.indexOf("=");
    const flag = (eqIdx === -1 ? text : text.slice(0, eqIdx)).toLowerCase();
    if (EXTERNAL_BROWSER_FLAGS.has(flag)) return true;
  }
  return false;
}

function isUserDataDirFlag(flag) {
  return flag === "--userDataDir" || flag === "--user-data-dir";
}

function extractUserDataDir(args) {
  let found = "";
  for (let i = 0; i < args.length; i += 1) {
    const hit = readFlagArgAt(args, i, isUserDataDirFlag);
    if (hit.value) found = hit.value;
    if (hit.consumedNext) i += 1;
  }
  return found;
}

function stripUserDataDirArgs(args) {
  const out = [];
  for (let i = 0; i < args.length; i += 1) {
    const hit = readFlagArgAt(args, i, isUserDataDirFlag);
    if (hit.matched) {
      if (hit.consumedNext) i += 1;
      continue;
    }
    out.push(args[i]);
  }
  return out;
}

function isDevToolsActivePortValidSync(dir, pApi, fsMod) {
  try {
    const raw = fsMod.readFileSync(pApi.join(dir, "DevToolsActivePort"), "utf8");
    const lines = String(raw || "").split(/\r?\n/).map((l) => l.trim());
    const port = Number(lines[0]);
    return Number.isInteger(port) && port >= 1 && port <= 65535 && String(lines[1] || "").startsWith("/");
  } catch {
    return false;
  }
}

function isPidAlive(pid, killFn) {
  if (!Number.isInteger(pid) || pid <= 0) return false;
  try {
    killFn(pid, 0);
    return true;
  } catch (err) {
    return err?.code === "EPERM";
  }
}

function probeWin32LockSync(dir, pApi, fsMod) {
  const lockFile = pApi.join(dir, "lockfile");
  let fd = null;
  try {
    fd = fsMod.openSync(lockFile, "r+");
    return false;
  } catch (err) {
    if (err?.code === "ENOENT") return false;
    if (err?.code === "EBUSY" || err?.code === "EACCES" || err?.code === "EPERM") {
      return true;
    }
    return false;
  } finally {
    if (fd !== null) {
      try { fsMod.closeSync(fd); } catch {}
    }
  }
}

function readSingletonLockPid(lockPath, st, fsMod) {
  if (!st || typeof st.isSymbolicLink !== "function" || !st.isSymbolicLink()) return null;
  try {
    const target = fsMod.readlinkSync(lockPath);
    const match = /-(\d+)$/.exec(String(target ?? ""));
    return match ? Number(match[1]) : null;
  } catch {
    return null;
  }
}

function probePosixLockSync(dir, pApi, fsMod, killFn) {
  const lockPath = pApi.join(dir, "SingletonLock");
  let st;
  try {
    st = fsMod.lstatSync(lockPath);
  } catch {
    return false;
  }
  const pid = readSingletonLockPid(lockPath, st, fsMod);
  if (pid !== null && !isPidAlive(pid, killFn)) {
    try { fsMod.unlinkSync(lockPath); } catch {}
    return false;
  }
  if (pid === null) {
    return isDevToolsActivePortValidSync(dir, pApi, fsMod);
  }
  return true;
}

export function isUserDataDirLockedSync(dir, platform = process.platform, ops = null) {
  if (!dir) return false;
  const fsMod = ops?.fsMod || fs;
  const killFn = ops?.killFn || process.kill.bind(process);
  const pApi = pathApiFor(dir, platform);
  if (platform === "win32") return probeWin32LockSync(dir, pApi, fsMod);
  return probePosixLockSync(dir, pApi, fsMod, killFn);
}

function applyChromeProfileIsolation(targetArgs, config, options) {
  if (hasExternalBrowserArg(targetArgs)) return targetArgs;
  const profileMode = config.profile_mode;
  const platform = options.platform || process.platform;
  const lockProbeFn = options.lockProbeFn || isUserDataDirLockedSync;
  const userDataDir = extractUserDataDir(targetArgs);
  const locked =
    profileMode === "isolated_when_locked" && userDataDir
      ? Boolean(lockProbeFn(userDataDir, platform))
      : false;
  if (profileMode !== "isolated" && !locked) return targetArgs;
  if (locked) {
    logInfo(`userDataDir locked (${userDataDir}), switching chrome-devtools to --isolated`, options.env);
  }
  const stripped = stripUserDataDirArgs(targetArgs);
  if (!stripped.includes("--isolated")) stripped.push("--isolated");
  return stripped;
}

export function injectChromeDevtoolsArgs(resolvedArgs = [], options = {}) {
  if (!isChromeDevtoolsTarget(resolvedArgs)) return [...resolvedArgs];
  const env = options.env || process.env;
  if (env?.TDQ_CHROME_DEVTOOLS_CONFIG === "0") return [...resolvedArgs];
  const platform = options.platform || process.platform;
  const homeDir = options.homeDir || os.homedir();
  const config = options.config || loadChromeDevtoolsConfig(env, homeDir);
  const { prefix, target } = splitTargetArgs(resolvedArgs);
  const workspaces = resolveConfiguredWorkspaces(config, { ...options, env, homeDir, platform });
  appendWorkspaceArgs(target, workspaces, platform);
  appendExtraArgs(target, config.extra_args);
  const finalTarget = applyChromeProfileIsolation(target, config, { ...options, env, platform });
  return [...prefix, ...finalTarget];
}

function expandTemplateString(text, pluginRoot, env, homeDir) {
  const root = String(pluginRoot || "").trim() || resolvePluginRoot(env);
  const data = defaultPluginDataDir(env, homeDir);
  return String(text ?? "")
    .replaceAll("${PLUGIN_ROOT}", root)
    .replaceAll("${CLAUDE_PLUGIN_ROOT}", root)
    .replaceAll("${CODEX_PLUGIN_ROOT}", root)
    .replaceAll("${PLUGIN_DATA}", data)
    .replaceAll("${CLAUDE_PLUGIN_DATA}", data)
    .replaceAll("${CODEX_PLUGIN_DATA}", data);
}

export function expandTemplateArgs(args, pluginRoot = "", env = process.env, homeDir = os.homedir()) {
  return args.map((arg) => expandTemplateString(arg, pluginRoot, env, homeDir));
}

function ensureUserDataDir(args) {
  const target = extractUserDataDir(args);
  if (target) fs.mkdirSync(target, { recursive: true });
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

function extractTopUpgradeFlag(argv) {
  let upgradeMcp = false;
  const args = [];
  let afterDash = false;
  for (const item of argv) {
    const tok = String(item ?? "");
    if (tok === "--") afterDash = true;
    if (tok === "--upgrade-mcp" && !afterDash) {
      upgradeMcp = true;
    } else {
      args.push(tok);
    }
  }
  return { args, upgradeMcp };
}

export function parseCliArgs(argv = []) {
  const { args, upgradeMcp } = extractTopUpgradeFlag(argv);
  if (args.length === 0) return { mode: "lsp", forwarded: [], upgradeMcp };
  const first = args[0];
  if (first === "--mode" && args.length >= 2) return { mode: args[1], forwarded: args.slice(2), upgradeMcp };
  if (first.startsWith("--mode=")) return { mode: first.slice(7), forwarded: args.slice(1), upgradeMcp };
  if (first === "--caveman") return { mode: "caveman", forwarded: args.slice(1), upgradeMcp };
  return { mode: first, forwarded: args.slice(1), upgradeMcp };
}

export function resolveCavemanTargetSpec(
  mode,
  resolvedArgs,
  childEnv = process.env,
  cwd = process.cwd(),
  options = {}
) {
  const platform = options.platform ?? process.platform;
  const nodeExecPath = options.nodeExecPath ?? process.execPath;
  if (mode === "caveman-npx") {
    const inner = resolvedArgs[0] === "--" ? resolvedArgs.slice(1) : resolvedArgs;
    if (inner.length === 0) throw new Error("caveman-npx mode requires npx arguments");
    return buildSpawnSpec("npx", inner, platform, "agent-lsp", null, nodeExecPath, childEnv, cwd, options);
  }
  const dashIdx = resolvedArgs.indexOf("--");
  const prefixFlags = dashIdx === -1 ? { upgradeMcp: false } : stripUpgradeMcpFlag(resolvedArgs.slice(0, dashIdx));
  const mergedOpts = prefixFlags.upgradeMcp ? { ...options, upgradeMcp: true } : options;
  const target = dashIdx === -1 ? resolvedArgs : resolvedArgs.slice(dashIdx + 1);
  if (target.length === 0) throw new Error("Caveman mode requires a target command");
  if (target.length >= 3 && /(?:^|[\\/])tdq_mcp_launcher\.mjs$/i.test(String(target[1]))) {
    const innerMode = target[2];
    const innerArgs = target.slice(3);
    const lspCmd = innerMode === "lsp" ? childEnv.TDQ_MCP_OVERRIDE_CMD || resolveAgentLspCommand(childEnv.PATH) : "agent-lsp";
    return buildSpawnSpec(innerMode, innerArgs, platform, lspCmd, null, nodeExecPath, childEnv, cwd, mergedOpts);
  }
  if (/^(?:npx(?:\.(?:cmd|bat))?)$/i.test(String(target[0]))) {
    return buildSpawnSpec("npx", target.slice(1), platform, "agent-lsp", null, nodeExecPath, childEnv, cwd, mergedOpts);
  }
  return wrapBatchSpawn(target[0], target.slice(1), platform, cwd, childEnv);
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
  logInfo(`starting 1-process caveman proxy (passthrough=${passthrough}) cmd=${spec.command}`, childEnv);
  const execSpec = prepareBatchExecution(spec);
  const child = spawn(spec.command, execSpec.args, {
    cwd: spec.cwd || process.cwd(),
    env: childEnv,
    stdio: ["pipe", "pipe", "inherit"],
    shell: spec.shell,
    detached: process.platform !== "win32",
    windowsHide: true,
    windowsVerbatimArguments: execSpec.windowsVerbatimArguments,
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
  logInfo(`launching mode=${mode} cmd=${spec.command}`, childEnv);
  const execSpec = prepareBatchExecution(spec);
  const child = spawn(spec.command, execSpec.args, {
    cwd: spec.cwd || process.cwd(),
    env: childEnv,
    stdio: ["pipe", "inherit", "inherit"],
    shell: spec.shell,
    detached: process.platform !== "win32",
    windowsHide: true,
    windowsVerbatimArguments: execSpec.windowsVerbatimArguments,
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

function ensureNodeDirOnPath(childEnv, nodeExecPath, platform) {
  const nodeDir = nodeExecPath ? pathApiFor(nodeExecPath, platform).dirname(nodeExecPath) : "";
  if (!nodeDir || isWindowsAppsStub(nodeDir)) return;
  const sep = platform === "win32" ? ";" : ":";
  const parts = String(childEnv.PATH || "").split(sep).filter(Boolean);
  const key = platform === "win32" ? nodeDir.toLowerCase() : nodeDir;
  if (!parts.some((d) => (platform === "win32" ? d.toLowerCase() : d) === key)) {
    childEnv.PATH = [nodeDir, ...parts].join(sep);
  }
}

export function main(argv = process.argv.slice(2)) {
  const { mode, forwarded, upgradeMcp } = parseCliArgs(argv);
  const targetHint = [mode, ...forwarded].join(" ");
  const childEnv = buildChildEnv(process.env, os.homedir(), process.platform, targetHint);
  const pluginRoot = resolvePluginRoot(childEnv);
  ensureNodeDirOnPath(childEnv, process.execPath, process.platform);
  const spawnCwd = process.cwd();
  const expandedArgs = expandTemplateArgs(forwarded, pluginRoot, childEnv, os.homedir());
  const resolvedArgs = injectChromeDevtoolsArgs(expandedArgs, {
    env: childEnv,
    homeDir: os.homedir(),
    platform: process.platform,
    cwd: spawnCwd,
  });
  try {
    ensureUserDataDir(resolvedArgs);
  } catch (err) {
    logInfo(`failed creating userDataDir: ${err.message}`, childEnv);
  }
  const spawnOpts = { homeDir: os.homedir(), upgradeMcp, platform: process.platform, nodeExecPath: process.execPath };
  if (mode === "caveman" || mode === "caveman-npx") {
    const spec = resolveCavemanTargetSpec(mode, resolvedArgs, childEnv, spawnCwd, spawnOpts);
    runCavemanProxy(spec, childEnv);
    return;
  }
  const override = childEnv.TDQ_MCP_OVERRIDE_CMD;
  const resolvedLsp =
    mode === "lsp" ? override || resolveAgentLspCommand(childEnv.PATH) : "agent-lsp";
  const spec = buildSpawnSpec(mode, resolvedArgs, process.platform, resolvedLsp, null, process.execPath, childEnv, spawnCwd, spawnOpts);
  runDirectProxy(mode, spec, childEnv);
}

const isCli =
  process.argv[1] &&
  path.resolve(process.argv[1]) === path.resolve(fileURLToPath(import.meta.url));
if (isCli) main();
"""


def _write_executable_script(path: Path, content: str) -> Path:
    """Write script UTF-8 cleanly and mark 0755 on POSIX."""
    write_utf8(path, content)
    if os.name != "nt":
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def generate_launchers(plugin_root: Path) -> list[Path]:
    """Write tdq_hook_launcher.mjs and tdq_mcp_launcher.mjs into plugin_root/scripts/."""
    scripts_dir = Path(plugin_root) / "scripts"
    return [
        _write_executable_script(scripts_dir / "tdq_hook_launcher.mjs", HOOK_LAUNCHER_MJS),
        _write_executable_script(scripts_dir / "tdq_mcp_launcher.mjs", MCP_LAUNCHER_MJS),
    ]
